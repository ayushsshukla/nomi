#!/usr/bin/env python3
"""Runs recorded programs on the PyRTL translation of the core.

    bench/sim_pyrtl.py CORE_FOLDER FOLDER REPEATS [compiled|fast|plain]

The same work as the other testbenches: 128 KiB of memory that answers at once, and every write
compared. The memory and the comparison are part of the simulated design, so a compiled simulation
never has to come back to Python for them. Prints `ok CYCLES WRITES`, or `wrong`.
"""
import pathlib
import sys

import pyrtl

SIMULATORS = {"compiled": pyrtl.CompiledSimulation, "fast": pyrtl.FastSimulation, "plain": pyrtl.Simulation}
IMAGE_BITS, WRITE_BITS = 9, 11   # Most words in an image, and most writes, of one program.
STEPS = 5000                     # Steps between two looks at the result.


def read_programs(folder):
    for line in (folder / "list.txt").read_text().splitlines():
        name = line.split()[0]
        image = [int(w, 16) for w in (folder / f"{name}.hex").read_text().split()]
        writes = [[int(w, 16) for w in row.split()] for row in (folder / f"{name}.want").read_text().splitlines()]
        assert len(image) <= 1 << IMAGE_BITS and len(writes) <= 1 << WRITE_BITS
        yield image, [addr << 36 | strobes << 32 | data for addr, strobes, data in writes]


def rom(name, width, rows, index_bits):
    """A read-only memory with one block of 2**index_bits words for each program."""
    flat = {p << index_bits | i: word for p, row in enumerate(rows) for i, word in enumerate(row)}
    address = max(len(rows) - 1, 1).bit_length() + index_bits
    return pyrtl.RomBlock(width, address, lambda i: flat.get(i, 0), name, asynchronous=True)


def testbench(core, programs, repeats):
    """The core with its memory. `status` is, from the top: wrong, programs finished, cycles."""
    images = rom("images", 32, [image for image, _ in programs], IMAGE_BITS)
    wants = rom("wants", 68, [writes for _, writes in programs], WRITE_BITS)
    # Each word remembers the run that wrote it. A word from an older run counts as never written,
    # so nothing has to be cleared between runs.
    ram = pyrtl.MemBlock(16 + 32, 15, "ram", asynchronous=True)
    index_bits = max(len(programs) - 1, 1).bit_length()

    rst = pyrtl.Register(1, "resetting", reset_value=1)
    program = pyrtl.Register(index_bits, "program")
    finished = pyrtl.Register(16, "finished")
    seen = pyrtl.Register(WRITE_BITS + 1, "seen")
    cycles = pyrtl.Register(40, "cycles")
    wrong = pyrtl.Register(1, "wrong")

    ready, rdata = pyrtl.WireVector(1), pyrtl.WireVector(32)
    bus = core(rst, ready, rdata)
    addr, strobes = bus["mem_addr"], bus["mem_wstrb"]
    in_ram = ~pyrtl.or_all_bits(addr[17:])
    at = addr[2:17]
    slot = ram[at]
    first = pyrtl.select(pyrtl.or_all_bits(at[IMAGE_BITS:]), 0, images[pyrtl.concat(program, at[:IMAGE_BITS])])
    word = pyrtl.select(slot[32:] == finished + 1, slot[:32], first)
    ready <<= bus["mem_valid"]
    rdata <<= pyrtl.select(in_ram, word, 0)

    writes = bus["mem_valid"] & pyrtl.or_all_bits(strobes) & ~rst
    mask = pyrtl.concat_list([strobes[i].sign_extended(8) for i in range(4)])
    data = bus["mem_wdata"] & mask
    ram[at] <<= pyrtl.MemBlock.EnabledWrite(
        pyrtl.concat((finished + 1)[:16], word & ~mask | data), writes & in_ram)
    want = wants[pyrtl.concat(program, seen[:WRITE_BITS])]
    count = pyrtl.mux(program, *[pyrtl.Const(len(w), WRITE_BITS + 1) for _, w in programs],
                      **({} if len(programs) == 1 << index_bits else {"default": pyrtl.Const(0, WRITE_BITS + 1)}))
    differs = writes & ((want != pyrtl.concat(addr, strobes, data)) | (seen >= count))

    stops = bus["trap"] & ~bus["mem_valid"] & ~rst
    last = finished == repeats * len(programs)
    with pyrtl.conditional_assignment:
        with rst:
            rst.next |= last
        with stops:
            rst.next |= 1
            finished.next |= finished + 1
            program.next |= pyrtl.select(program == len(programs) - 1, 0, program + 1)
            seen.next |= 0
            wrong.next |= wrong | (seen != count)
        with pyrtl.otherwise:
            cycles.next |= cycles + 1
            wrong.next |= wrong | differs
            with writes:
                seen.next |= seen + 1
    status = pyrtl.Output(57, "status")
    status <<= pyrtl.concat(wrong, finished, cycles)
    return status


def main():
    if len(sys.argv) not in (4, 5):
        sys.exit(__doc__)
    sys.path.insert(0, sys.argv[1])
    from core_pyrtl import core
    programs, repeats = list(read_programs(pathlib.Path(sys.argv[2]))), int(sys.argv[3])
    status = testbench(core, programs, repeats)
    simulator = SIMULATORS[sys.argv[4] if len(sys.argv) == 5 else "compiled"]
    sim = simulator(tracer=pyrtl.SimulationTrace([status]))
    total, wrong, finished, cycles = repeats * len(programs), 0, 0, 0
    steps = [{}] * STEPS
    while finished < total and not wrong and cycles < 1_000_000 * total:
        if simulator is pyrtl.CompiledSimulation:
            sim.run(steps)
        else:
            for step in steps:
                sim.step(step)
        value = sim.inspect("status")
        wrong, finished, cycles = value >> 56, value >> 40 & 0xffff, value & (1 << 40) - 1
        sim.tracer.trace["status"].clear()
    if wrong or finished < total:
        print("wrong")
        sys.exit(1)
    print("ok", cycles, repeats * sum(len(writes) for _, writes in programs))


if __name__ == "__main__":
    main()
