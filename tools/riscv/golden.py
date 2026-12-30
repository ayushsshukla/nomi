#!/usr/bin/env python3
"""Builds the RISC-V programs and records what the real PicoRV32 does with them.

    tools/riscv/golden.py                 write examples/riscv/programs
    tools/riscv/golden.py --check         compare with what is there and change nothing
    tools/riscv/golden.py --random 500    write that many random programs instead of 8
    tools/riscv/golden.py --core nomi     run nomi's Verilog in PicoRV32's place and compare

PicoRV32 comes from --picorv32 or $PICORV32, and is fetched at the pinned commit when neither is
given. `--core nomi` uses the same testbench and never writes a recording. Needs clang, clang++, ld.lld and llvm-objcopy, and yowasp-yosys (or $YOSYS).
"""
import argparse
import os
import pathlib
import random
import re
import subprocess
import sys

COMMIT = "ef203c2b0a3fb793280f5114941416c425c5b461"
URL = "https://github.com/YosysHQ/picorv32"
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PROGRAMS = ROOT / "examples" / "riscv" / "programs"
MULTIPLY = {"mul", "mulh", "mulhsu", "mulhu", "div", "divu", "rem", "remu"}
C_PROGRAMS = ["fibonacci", "lanes", "shifts", "sieve", "sort"]
LATENCIES = [0, 1, 3, 8]
ARCH = ["--target=riscv32", "-march=rv32i", "-mabi=ilp32"]


def run(*command, **options):
    return subprocess.run([str(c) for c in command], check=True, **options)


def find_picorv32(given, build):
    """The checkout to use. It must be at the pinned commit with no local changes."""
    path = pathlib.Path(given).resolve() if given else build / "picorv32"
    if not path.exists():
        if given:
            sys.exit(f"{path} does not exist")
        run("git", "init", "-q", path)
        run("git", "-C", path, "fetch", "-q", "--depth", "1", URL, COMMIT)
        run("git", "-C", path, "checkout", "-q", "FETCH_HEAD")
    git = ["git", "-C", str(path)]
    head = run(*git, "rev-parse", "HEAD", capture_output=True, text=True).stdout.strip()
    dirty = run(*git, "status", "--porcelain", "--untracked-files=no", capture_output=True, text=True).stdout
    if head != COMMIT or dirty:
        sys.exit(f"{path} is not a clean checkout of {COMMIT}")
    return path


def build_picorv32(source, build):
    """The real PicoRV32 in its plain RV32I configuration, as a native program."""
    simulator = build / "picorv32-sim"
    if simulator.exists() and simulator.stat().st_mtime > (HERE / "testbench.cc").stat().st_mtime:
        return simulator
    (build / "picorv32.v").write_bytes((source / "picorv32.v").read_bytes())
    settings = {
        "ENABLE_COUNTERS": 0, "COMPRESSED_ISA": 0, "ENABLE_MUL": 0, "ENABLE_DIV": 0,
        "ENABLE_IRQ": 0, "CATCH_MISALIGN": 1, "CATCH_ILLINSN": 1,
    }
    flags = " ".join(f"-set {name} {value}" for name, value in settings.items())
    return compile_simulator(build, simulator, f"read_verilog picorv32.v\nchparam {flags} picorv32\n")


def build_nomi(build):
    """nomi's core as Verilog, behind a wrapper with PicoRV32's name and ports, as a native program."""
    folder = build / "nomi"
    folder.mkdir(exist_ok=True)
    run("blood", "run", "nomi.riscv_tools.main", "--", folder / "nomi_rv32i.v", cwd=ROOT)
    (folder / "picorv32.v").write_bytes((HERE / "picorv32.v").read_bytes())
    return compile_simulator(folder, folder / "nomi-sim", "read_verilog nomi_rv32i.v picorv32.v\n")


def compile_simulator(folder, simulator, read):
    """Turns the module `picorv32` into C++ and compiles it with the testbench."""
    (folder / "convert.ys").write_text(f"{read}hierarchy -check -top picorv32\nwrite_cxxrtl picorv32.cc\n")
    # Yosys may be WebAssembly, which only sees the current folder.
    run(os.environ.get("YOSYS", "yowasp-yosys"), "-q", "convert.ys", cwd=folder)
    run("clang++", "-std=c++17", "-O2", "-I", cxxrtl_headers(), "-I", folder,
        HERE / "testbench.cc", "-o", simulator)
    return simulator


def cxxrtl_headers():
    tail = pathlib.Path("include/backends/cxxrtl/runtime")
    if "CXXRTL" in os.environ:
        return os.environ["CXXRTL"]
    try:
        import yowasp_yosys
        return pathlib.Path(yowasp_yosys.__file__).parent / "share" / tail
    except ImportError:
        data = run("yosys-config", "--datdir", capture_output=True, text=True).stdout.strip()
        return pathlib.Path(data) / tail


def link(build, name, objects):
    """Links at address 0 and returns the memory image as 32-bit words."""
    elf, flat = build / f"{name}.elf", build / f"{name}.bin"
    script = build / "link.ld"
    script.write_text(
        "ENTRY(_start)\n"
        "SECTIONS {\n"
        "  . = 0;\n"
        "  .text : { *(.text.start) *(.text*) }\n"
        "  .data : { *(.rodata*) *(.srodata*) *(.data*) *(.sdata*) }\n"
        "  .bss : { *(.sbss*) *(.bss*) *(COMMON) }\n"
        "}\n"
    )
    run("ld.lld", "-T", script, "-o", elf, *objects)
    run("llvm-objcopy", "-O", "binary", "-R", ".bss", elf, flat)
    data = flat.read_bytes()
    data += bytes(-len(data) % 4)
    return [int.from_bytes(data[i:i + 4], "little") for i in range(0, len(data), 4)]


def compile_object(build, source, name, *flags):
    out = build / f"{name}.o"
    run("clang", *ARCH, "-c", source, "-o", out, *flags)
    return out


def upstream_programs(source, build):
    """Each PicoRV32 instruction test as a program of its own."""
    for path in sorted((source / "tests").glob("*.S")):
        test = path.stem
        if test in MULTIPLY:
            continue
        start = build / f"start_{test}.S"
        start.write_text(
            '\t.section .text.start\n\t.global _start\n'
            f'_start:\n\tjal zero, {test}\n\t.global {test}_ret\n{test}_ret:\n\tebreak\n'
        )
        body = compile_object(build, path, f"test_{test}", f"-DTEST_FUNC_NAME={test}",
                              f'-DTEST_FUNC_TXT="{test}"', f"-DTEST_FUNC_RET={test}_ret")
        yield test, link(build, f"test_{test}", [compile_object(build, start, f"start_{test}"), body])


def c_programs(build):
    start = compile_object(build, HERE / "programs" / "start.S", "start")
    for name in C_PROGRAMS:
        body = compile_object(build, HERE / "programs" / f"{name}.c", name, "-O1", "-ffreestanding",
                              "-fno-builtin", "-fno-pic", "-Wall", "-Werror")
        yield name, link(build, name, [start, body])


def trap_programs(build):
    source = HERE / "programs" / "traps.S"
    for number, name in re.findall(r"CASE == (\d+)\s+// (\w+)", source.read_text()):
        yield name, link(build, f"trap_{name}", [compile_object(build, source, f"trap_{name}", f"-DCASE={number}")])


# Random programs.

def r_type(funct7, rs2, rs1, funct3, rd, opcode=0x33):
    return funct7 << 25 | rs2 << 20 | rs1 << 15 | funct3 << 12 | rd << 7 | opcode


def i_type(imm, rs1, funct3, rd, opcode):
    return (imm & 0xfff) << 20 | rs1 << 15 | funct3 << 12 | rd << 7 | opcode


def s_type(imm, rs2, rs1, funct3):
    return (imm >> 5 & 0x7f) << 25 | rs2 << 20 | rs1 << 15 | funct3 << 12 | (imm & 0x1f) << 7 | 0x23


def b_type(imm, rs2, rs1, funct3):
    return ((imm >> 12 & 1) << 31 | (imm >> 5 & 0x3f) << 25 | rs2 << 20 | rs1 << 15 | funct3 << 12
            | (imm >> 1 & 0xf) << 8 | (imm >> 11 & 1) << 7 | 0x63)


def j_type(imm, rd):
    return ((imm >> 20 & 1) << 31 | (imm >> 1 & 0x3ff) << 21 | (imm >> 11 & 1) << 20
            | (imm >> 12 & 0xff) << 12 | rd << 7 | 0x6f)


def load_constant(rd, value):
    upper = (value + 0x800) & 0xfffff000
    return [upper | rd << 7 | 0x37, i_type(value - upper, rd, 0, rd, 0x13)]


BASE = 31           # Always points at the data window, so loads and stores stay inside it.
WINDOW = 0x4000     # The window is the 4 KiB around this address.


def random_program(seed, length=400):
    """Every kind of RV32I instruction in a random order. Jumps only go forward, so it ends."""
    rng = random.Random(seed)
    corner = [0, 1, 2, 0x7fffffff, 0x80000000, 0xffffffff, 0xffff8000, 0x7fff, 0x80, 0xff]
    words = load_constant(BASE, WINDOW)
    for rd in range(1, BASE):
        words += load_constant(rd, rng.choice(corner) if rng.random() < 0.4 else rng.getrandbits(32))
    body = []
    while len(body) < length:
        rd, rs1, rs2 = rng.randrange(BASE), rng.randrange(32), rng.randrange(32)
        left = length - len(body)
        kind = rng.choices(["reg", "imm", "shift", "load", "store", "branch", "jal", "jalr", "upper", "fence"],
                           [6, 5, 3, 5, 5, 5, 1, 1, 2, 0.3])[0]
        if kind == "reg":
            funct3 = rng.randrange(8)
            body.append(r_type(0x20 if funct3 in (0, 5) and rng.random() < 0.5 else 0, rs2, rs1, funct3, rd))
        elif kind == "imm":
            body.append(i_type(rng.getrandbits(12), rs1, rng.choice([0, 2, 3, 4, 6, 7]), rd, 0x13))
        elif kind == "shift":
            funct3 = rng.choice([1, 5])
            high = 0x400 if funct3 == 5 and rng.random() < 0.5 else 0
            body.append(i_type(high | rng.randrange(32), rs1, funct3, rd, 0x13))
        elif kind == "load":
            funct3 = rng.choice([0, 1, 2, 4, 5])
            body.append(i_type(rng.randrange(-64, 64) >> (funct3 & 3) << (funct3 & 3), BASE, funct3, rd, 0x03))
        elif kind == "store":
            funct3 = rng.randrange(3)
            body.append(s_type(rng.randrange(-64, 64) >> funct3 << funct3, rs2, BASE, funct3))
        elif kind == "branch":
            body.append(b_type(4 * rng.randint(1, min(left, 6)), rs2, rs1, rng.choice([0, 1, 4, 5, 6, 7])))
        elif kind == "jal":
            body.append(j_type(4 * rng.randint(1, min(left, 6)), rd))
        elif kind == "jalr" and left > 8:
            # auipc then jalr, which lands just after itself or a few words further on.
            link_to = rng.randrange(1, BASE)
            body.append(link_to << 7 | 0x17)
            body.append(i_type(4 * rng.randint(2, 6) + rng.randrange(2), link_to, 0, rd, 0x67))
        elif kind == "upper":
            body.append(rng.getrandbits(20) << 12 | rd << 7 | rng.choice([0x37, 0x17]))
        elif kind == "fence":
            body.append(0x0ff0000f)
    words += without_stray_jumps(body)
    words += [s_type(256 + 4 * r, r, BASE, 2) for r in range(1, BASE)]
    return words + [0x00100073]


def without_stray_jumps(body):
    """Replaces a branch or jal that lands on a jalr, whose base would then not be set."""
    is_jalr = lambda at: at < len(body) and body[at] & 0x7f == 0x67
    out = list(body)
    for at, word in enumerate(body):
        opcode = word & 0x7f
        if opcode == 0x63:
            offset = (word >> 8 & 0xf) << 1 | (word >> 25 & 0x3f) << 5
        elif opcode == 0x6f:
            offset = (word >> 21 & 0x3ff) << 1
        elif opcode == 0x67:
            offset = (word >> 20 & 0xffc) - 4
        else:
            continue
        if is_jalr(at + offset // 4):
            if opcode == 0x67:
                out[at] = word + (4 << 20)
            elif opcode == 0x63:
                out[at] = b_type(offset + 4, word >> 20 & 31, word >> 15 & 31, word >> 12 & 7)
            else:
                out[at] = j_type(offset + 4, word >> 7 & 31)
    return out


def record(simulator, build, name, words):
    """The write log, which must not depend on how slow memory is."""
    image = build / "current.hex"
    image.write_text("".join(f"{w:08x}\n" for w in words))
    logs = []
    for latency in LATENCIES:
        done = subprocess.run([simulator, image, str(latency)], capture_output=True, text=True)
        if done.returncode:
            sys.exit(f"{name}: did not stop with memory latency {latency}")
        logs.append(done.stdout)
    if any(log != logs[0] for log in logs):
        sys.exit(f"{name}: the writes depend on memory latency")
    return image.read_text(), logs[0]


def console(log):
    lines = [line.split() for line in log.splitlines()]
    return "".join(chr(int(w[2], 16) & 0xff) for w in lines if w[0] == "10000000")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--picorv32", default=os.environ.get("PICORV32"))
    parser.add_argument("--build", default=ROOT / "build" / "riscv", type=pathlib.Path)
    parser.add_argument("--out", default=PROGRAMS, type=pathlib.Path)
    parser.add_argument("--core", choices=["picorv32", "nomi"], default="picorv32")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--random", type=int, default=8, metavar="COUNT")
    parser.add_argument("--random-seed", type=int, default=0)
    options = parser.parse_args()
    build = options.build.resolve()
    build.mkdir(parents=True, exist_ok=True)
    source = find_picorv32(options.picorv32, build)
    nomi = options.core == "nomi"
    simulator = build_nomi(build) if nomi else build_picorv32(source, build)
    check = options.check or nomi

    first = options.random_seed
    groups = {
        "upstream": upstream_programs(source, build),
        "extra": c_programs(build),
        "traps": trap_programs(build),
        "random": ((f"seed_{s}", random_program(s)) for s in range(first, first + options.random)),
    }
    stale = []
    for group, programs in groups.items():
        names = []
        for name, words in programs:
            image, log = record(simulator, build, f"{group}/{name}", words)
            text = console(log)
            if group == "upstream" and text != f"{name}..OK\n":
                sys.exit(f"{name} failed on {options.core}: {text!r}")
            names.append(name)
            for path, content in [(f"{name}.hex", image), (f"{name}.log", log)]:
                path = options.out / group / path
                if check:
                    if not path.exists() or path.read_text() != content:
                        stale.append(str(path))
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(content)
        if not check:
            (options.out / group / "names.txt").write_text("".join(f"{n}\n" for n in names))
        print(f"{group}: {len(names)} programs ran on {options.core} at latencies {LATENCIES}")
    if stale:
        sys.exit("different: " + ", ".join(stale))
    if check:
        print("every program and write log is identical to the recording")


if __name__ == "__main__":
    main()
