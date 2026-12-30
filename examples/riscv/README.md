# An RV32I processor in nomi

`build()` returns a core with the same native memory interface as
[PicoRV32](https://github.com/YosysHQ/picorv32) in its plain RV32I configuration: no counters,
compressed instructions, multiply, divide or interrupts. `tools/riscv/picorv32.v` wraps its Verilog
in a module with PicoRV32's name and ports.

```sh
blood test nomi.riscv --release          # run everything in nomi's simulator
tools/riscv/golden.py --check            # record the real PicoRV32 again and compare
tools/riscv/golden.py --core nomi        # run nomi's Verilog in the same testbench and compare
tools/riscv/area.sh PICORV32_CHECKOUT    # Yosys checks and size estimates
```

`programs/` holds 78 programs and the bus writes PicoRV32 made while running each one: its own 37
RV32I instruction tests, 5 C programs, 28 cases around traps and 8 random programs.

## Results

| Comparison | Result |
|---|---|
| Writes in nomi's simulator, 3 memory speeds | identical for all 78 programs |
| Writes of the Verilog in CXXRTL, latencies 0, 1, 3 and 8 | identical for all 78 programs |
| The same two, once, with 500 other random programs | identical for all 500 |
| Order and addresses of data reads and writes, once, latency 1 | identical for 570 programs |
| Registers against a plain model of RV32I, after each instruction | equal in 200 random programs |
| 14 checks on random bus values, once | held for 30 million cycles |
| 14 checks on every run of 25 chosen instruction words, once | held for the first 17 cycles |

This is strong evidence, not a proof, that the two cores agree. The last row covers all runs of
those 17 cycles with those words only, which is about three instructions.

| Measured | nomi | PicoRV32 |
|---|---|---|
| Cycles for the 37 instruction tests, no waiting | 44129 | 36746 |
| Cycles for the 5 C programs, no waiting | 205741 | 217115 |
| iCE40 logic cells (LUT4) | 1390 | 1379 |
| iCE40 carry cells | 153 | 215 |
| iCE40 flip-flops | 264 | 465 |
| iCE40 block RAMs | 4 | 4 |

The sizes are Yosys 0.72 estimates before placement, without its state machine step, which crashes on
PicoRV32. Clock speed was not measured. nomi's core shifts in one step where PicoRV32, as configured
here, takes several cycles, and it does everything else in fewer registers. That may make it slower
to clock.

## Where it differs from PicoRV32

- It takes a different number of cycles, and `trap` rises only when the bus is quiet. PicoRV32 may
  raise it while a last request still waits.
- It does not fetch ahead, so it makes fewer instruction fetches. PicoRV32 fetches the next
  instruction before a store finishes. When a store overwrites the very next instruction, PicoRV32
  runs the old one and this core runs the new one. From the second instruction on, both run the new one.
- The wrapper has only `clk`, `resetn`, `trap`, `mem_valid`, `mem_instr`, `mem_ready`, `mem_addr`,
  `mem_wdata`, `mem_wstrb` and `mem_rdata`. It has no parameters, and none of these ports:
  `mem_la_read`, `mem_la_write`, `mem_la_addr`, `mem_la_wdata`, `mem_la_wstrb`, `pcpi_valid`,
  `pcpi_insn`, `pcpi_rs1`, `pcpi_rs2`, `pcpi_wr`, `pcpi_rd`, `pcpi_wait`, `pcpi_ready`, `irq`, `eoi`,
  `trace_valid` and `trace_data`.

A misaligned load, store or jump makes one request at the address rounded down and then traps, in both.
