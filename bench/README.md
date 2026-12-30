# Benchmarks

How long hardware tools take to answer questions about one RISC-V core: the RV32I processor in [`examples/riscv`](../examples/riscv).

```sh
pip install pyrtl amaranth      # also needs blood, verilator, iverilog and clang
python3 bench/run.py            # about 6 minutes, writes bench/results.json
python3 bench/chart.py          # draws the charts in the main README
```

## Results

Medians of 5 runs (3 for Amaranth) on 2 virtual CPUs of a shared 2.3 GHz Intel Xeon server, with the lowest and highest.

| Change the core, rerun its 37 instruction tests | Seconds | Range |
|---|---|---|
| nomi, circuit patched | 0.039 | 0.035 to 0.046 |
| Icarus Verilog | 0.293 | 0.285 to 0.308 |
| nomi, Blood source, `--dev` build | 0.570 | 0.496 to 0.598 |
| nomi, Blood source, optimised build | 0.944 | 0.927 to 1.207 |
| Verilator, `-O0` | 2.755 | 2.061 to 2.939 |
| Verilator, `-O3` | 4.054 | 3.497 to 4.168 |

| Simulation, once built | Cycles a second | Range |
|---|---|---|
| Verilator | 15,900,000 | 14.8 to 18.6 million |
| PyRTL, compiled | 2,450,000 | 2.08 to 3.31 million |
| nomi | 1,170,000 | 1.11 to 1.25 million |
| Icarus Verilog | 124,000 | 104,000 to 160,000 |
| Amaranth | 9,600 | 9,100 to 12,500 |

The first table is 44,129 clock cycles of simulation. For runs of many millions of cycles, Verilator earns back its build time and wins clearly.

## What is measured

- **Same core.** `translate.py` turns nomi's netlist into Verilog, PyRTL and Amaranth, signal by signal. This is not how a person would write the core in those languages.
- **Same work.** Every testbench has 128 KiB of memory that answers at once. It runs the same programs and compares every bus write with the recording made from PicoRV32. A wrong write or a wrong number of cycles stops the benchmark. PyRTL's cycle count is not compared, because its testbench counts slightly differently.
- **Circuit patched** starts from the core as a circuit file, which is the form agents edit. A built nomi program loads it, checks it and runs the tests. The Verilog tools start from a changed Verilog file in the same way.
- **Blood source** starts from a changed line in the core's Blood code, and includes compiling and linking.
- **Simulation** leaves out starting up, by timing a short and a long run. The programs are the 5 C programs, repeated.

## In the other tools' favour

- The translations leave out the logic that only feeds nomi's checks. nomi computes it.
- The Verilog has fewer wires than the Verilog nomi writes, which helps Icarus.
- Verilator builds with 2 jobs, clang and no assertions, and is shown at two settings.
- PyRTL's memory and testbench are compiled with the core. nomi's testbench evaluates the core twice in each cycle with a memory request.

## Not measured

- How long it takes a person to write a core. Nothing here says that nomi is quicker to write.
- Chisel, Hardcaml, SpinalHDL, Clash and commercial simulators.
- Verilator with several simulation threads, or with profile-guided builds.
- Proof speed against other formal tools.
