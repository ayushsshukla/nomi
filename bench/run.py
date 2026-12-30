#!/usr/bin/env python3
"""Compares nomi with other hardware tools on one RV32I core.

    bench/run.py [--runs 5]     measures everything, prints a table and writes bench/results.json

Every tool simulates the same core and runs the same programs, and every bus write is compared with
the recording made from PicoRV32. A run that prints anything but the expected totals stops the
benchmark. Needs blood, verilator, iverilog, clang, and Python with pyrtl and amaranth.
"""
import argparse
import json
import os
import pathlib
import re
import shutil
import statistics
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
PROGRAMS = ROOT / "examples" / "riscv" / "programs"
WORK = ROOT / "build" / "bench"
ALU = ROOT / "examples" / "riscv" / "alu.blood"
PLACE = '"branch_holds'          # A signal name in the core, which each edit changes.


def run(*command, cwd=ROOT):
    done = subprocess.run([str(c) for c in command], cwd=cwd, capture_output=True, text=True)
    if done.returncode:
        sys.exit(f"{command[0]} failed:\n{done.stdout[-2000:]}{done.stderr[-2000:]}")
    return done.stdout


def timed(job):
    start = time.perf_counter()
    result = job()
    return time.perf_counter() - start, result


def prepare(group):
    """The programs of one group, in the form that all the testbenches read."""
    folder = WORK / group
    folder.mkdir(parents=True, exist_ok=True)
    rows, writes = [], 0
    for name in (PROGRAMS / group / "names.txt").read_text().split():
        image = (PROGRAMS / group / f"{name}.hex").read_text().split()
        want = [row for row in (PROGRAMS / group / f"{name}.log").read_text().splitlines() if row != "trap"]
        (folder / f"{name}.hex").write_text("\n".join(image) + "\n")
        (folder / f"{name}.want").write_text("\n".join(want) + "\n")
        rows.append(f"{name} {len(image)} {3 * len(want)}")
        writes += len(want)
    (folder / "list.txt").write_text("\n".join(rows) + "\n")
    return folder, writes


def answer(text, writes, cycles=None):
    """Checks that a testbench saw every write, and returns its number of cycles."""
    word, *counts = text.split()[:3]
    if word != "ok" or int(counts[1]) != writes or cycles not in (None, int(counts[0])):
        sys.exit(f"a testbench gave the wrong answer: {text!r}, expected {writes} writes and {cycles} cycles")
    return int(counts[0])


def build_nomi(name="nomi-sim", *flags):
    run("blood", "build", *flags, "nomi.bench_sim.main", "-o", WORK / name)


def build_icarus(source):
    run("iverilog", "-g2012", "-o", WORK / "sim.vvp", source, HERE / "sim_tb.v")


def build_verilator(source, level, name):
    out = WORK / name
    shutil.rmtree(out, ignore_errors=True)
    run("verilator", "--cc", "--exe", "--build", "-j", os.cpu_count(), "-Wno-fatal", "--x-assign", "fast",
        "--x-initial", "fast", "--noassert", "-O3" if level else "-O0", "-CFLAGS", f"-O{level}",
        "--compiler", "clang", "-MAKEFLAGS", f"CXX=clang++ OPT_FAST=-O{level} OPT_SLOW=-O0 OPT_GLOBAL=-O{level}",
        "--top-module", "nomi_rv32i", "--Mdir", out, "-o", "sim", source, HERE / "sim_main.cc")


def edited(path, text, count):
    path.write_text(text.replace("n_result", f"n_result_{count}"))


def spread(times):
    return {"median": statistics.median(times), "min": min(times), "max": max(times)}


def version(*command):
    return re.search(r"\d+(\.\d+)+", run(*command)).group()


def main():
    options = argparse.ArgumentParser()
    options.add_argument("--runs", type=int, default=5)
    runs = options.parse_args().runs
    WORK.mkdir(parents=True, exist_ok=True)
    tests, test_writes = prepare("upstream")
    long, long_writes = prepare("extra")
    python = sys.executable

    build_nomi()
    run("blood", "build", "nomi.bench_netlist.main", "-o", WORK / "netlist")
    run(WORK / "netlist", WORK / "core.json")
    core = WORK / "core"
    run(python, HERE / "translate.py", WORK / "core.json", core)
    folded, copy = (core / "folded.v").read_text(), WORK / "edited.v"

    nomi_run = lambda folder, n: run(WORK / "nomi-sim", folder, n)
    icarus_run = lambda folder, n: run("vvp", "-n", WORK / "sim.vvp", f"+folder={folder}", f"+repeats={n}")
    verilator_run = lambda name: lambda folder, n: run(WORK / name / "sim", folder, n)
    pyrtl_run = lambda folder, n: run(python, HERE / "sim_pyrtl.py", core, folder, n)
    amaranth_run = lambda folder, n: run(python, HERE / "sim_amaranth.py", core, folder, n)

    test_cycles = answer(nomi_run(tests, 1), test_writes)
    long_cycles = answer(nomi_run(long, 1), long_writes)

    # 1. From a changed core to 37 passing instruction tests.
    original = ALU.read_text()
    assert PLACE in original and "n_result" in folded
    count = time.time_ns() // 1_000_000 % 1_000_000_000

    def nomi_file_job():
        answer(run(WORK / "nomi-sim", tests, 1, WORK / "edited.json"), test_writes, test_cycles)

    def nomi_job(name, *flags):
        def job():
            build_nomi(name, *flags)
            answer(run(WORK / name, tests, 1), test_writes, test_cycles)
        return job

    def icarus_job():
        build_icarus(copy)
        answer(icarus_run(tests, 1), test_writes, test_cycles)

    def verilator_job(level):
        def job():
            build_verilator(copy, level, f"edit{level}")
            answer(verilator_run(f"edit{level}")(tests, 1), test_writes, test_cycles)
        return job

    circuit = (WORK / "core.json").read_text()
    jobs = {"nomi, circuit file": nomi_file_job, "nomi, Blood source, dev": nomi_job("edit-dev", "--dev"),
            "nomi, Blood source": nomi_job("edit"), "Icarus Verilog": icarus_job, "Verilator -O0": verilator_job(0),
            "Verilator -O3": verilator_job(3)}
    edit = {name: [] for name in jobs}
    try:
        for _ in range(runs):
            for name, job in jobs.items():
                count += 1
                if name == "nomi, circuit file":
                    (WORK / "edited.json").write_text(circuit.replace(PLACE + '"', f'{PLACE}_{count}"'))
                elif name.startswith("nomi"):
                    ALU.write_text(original.replace(PLACE, f"{PLACE}_{count}"))
                else:
                    edited(copy, folded, count)
                edit[name].append(timed(job)[0])
            print("edit to answer:", {k: round(v[-1], 3) for k, v in edit.items()}, file=sys.stderr)
    finally:
        ALU.write_text(original)

    # 2. How many clock cycles of the core each simulator runs in a second.
    build_nomi()
    build_icarus(core / "folded.v")
    build_verilator(core / "folded.v", 3, "fast")
    speed = {}
    for name, job, few, many in (("Verilator", verilator_run("fast"), 20, 220), ("nomi", nomi_run, 2, 22),
                                 ("Icarus Verilog", icarus_run, 1, 9), ("PyRTL", pyrtl_run, 1, 41), ("Amaranth", amaranth_run, 1, 2)):
        rates = []
        for _ in range(runs if name != "Amaranth" else 3):
            # Two lengths, so that starting up does not count.
            short, text = timed(lambda: job(long, few))
            answer(text, few * long_writes, few * long_cycles if name != "PyRTL" else None)
            total, text = timed(lambda: job(long, many))
            answer(text, many * long_writes, many * long_cycles if name != "PyRTL" else None)
            rates.append((many - few) * long_cycles / (total - short))
        speed[name] = rates
        print("cycles a second:", name, [round(r) for r in rates], file=sys.stderr)

    cpu = re.search(r"model name\s*: (.*)", pathlib.Path("/proc/cpuinfo").read_text())
    results = {
        "machine": {"cpu": cpu.group(1) if cpu else "unknown", "cpus": os.cpu_count(), "system": os.uname().sysname},
        "versions": {
            "blood": version("blood", "--version"), "verilator": version("verilator", "--version"),
            "iverilog": version("iverilog", "-V"), "clang": version("clang", "--version"),
            "python": version(python, "--version"),
            "pyrtl": run(python, "-c", "import importlib.metadata as m; print(m.version('pyrtl'))").strip(),
            "amaranth": run(python, "-c", "import importlib.metadata as m; print(m.version('amaranth'))").strip(),
        },
        "runs": runs,
        "work": {"tests": {"programs": 37, "cycles": test_cycles, "writes": test_writes},
                 "long": {"programs": 5, "cycles": long_cycles, "writes": long_writes}},
        "edit_to_answer_seconds": {name: spread(times) for name, times in edit.items()},
        "cycles_per_second": {name: spread(rates) for name, rates in speed.items()},
    }
    (HERE / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    for title in ("edit_to_answer_seconds", "cycles_per_second"):
        print(f"\n{title.replace('_', ' ')}")
        for name, row in results[title].items():
            digits = 3 if row["median"] < 100 else 0
            print(f"  {name:26}{row['median']:>14,.{digits}f}   ({row['min']:,.{digits}f} to {row['max']:,.{digits}f})")


if __name__ == "__main__":
    main()
