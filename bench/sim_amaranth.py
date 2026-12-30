#!/usr/bin/env python3
"""Runs recorded programs on the Amaranth translation of the core.

    bench/sim_amaranth.py CORE_FOLDER FOLDER REPEATS

The same work as the other testbenches: 128 KiB of memory that answers at once, and every write
compared. Prints `ok CYCLES WRITES`, or `wrong` with the program.
"""
import pathlib
import sys

from amaranth.sim import Simulator


def read_programs(folder):
    for line in (folder / "list.txt").read_text().splitlines():
        name = line.split()[0]
        image = [int(w, 16) for w in (folder / f"{name}.hex").read_text().split()]
        writes = [tuple(int(w, 16) for w in row.split()) for row in (folder / f"{name}.want").read_text().splitlines()]
        yield name, image, writes


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    sys.path.insert(0, sys.argv[1])
    from core_amaranth import Core
    programs, repeats = list(read_programs(pathlib.Path(sys.argv[2]))), int(sys.argv[3])
    core = Core(split=True)
    total = [0, 0]

    async def bench(ctx):
        cycles = 0
        for name, image, writes in programs:
            ram = dict(enumerate(image))
            seen = 0
            while True:
                valid, trap, addr, strobes = ctx.get(core.mem_valid), ctx.get(core.trap), ctx.get(core.mem_addr), ctx.get(core.mem_wstrb)
                if trap and not valid:
                    break
                answer = 0
                if valid:
                    if strobes:
                        mask = sum(0xff << 8 * i for i in range(4) if strobes >> i & 1)
                        data = ctx.get(core.mem_wdata) & mask
                        if seen >= len(writes) or writes[seen] != (addr, strobes, data):
                            print("wrong", name)
                            sys.exit(1)
                        seen += 1
                        if addr >> 2 < 32768:
                            ram[addr >> 2] = ram.get(addr >> 2, 0) & ~mask | data
                    elif addr >> 2 < 32768:
                        answer = ram.get(addr >> 2, 0)
                ctx.set(core.mem_ready, valid)
                ctx.set(core.mem_rdata, answer)
                await ctx.tick()
                cycles += 1
            if seen != len(writes):
                print("wrong", name)
                sys.exit(1)
            total[1] += len(writes)
        total[0] += cycles

    # Each program needs a fresh reset, so each one gets its own run of the simulator.
    everything = programs
    sim = Simulator(core)
    sim.add_clock(1e-6)
    sim.add_testbench(bench)
    for _ in range(repeats):
        for program in everything:
            programs = [program]
            sim.run()
            sim.reset()
    print("ok", *total)


if __name__ == "__main__":
    main()
