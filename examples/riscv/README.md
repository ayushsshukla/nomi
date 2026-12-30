# An RV32I processor in nomi

`build()` returns a core with the same native memory interface as
[PicoRV32](https://github.com/YosysHQ/picorv32) in its plain RV32I configuration (no counters,
compressed instructions, multiply, divide or interrupts).

```sh
blood test nomi.riscv --release          # run everything
tools/riscv/golden.py --check            # rebuild the recordings from the real PicoRV32
tools/riscv/golden.py --random 500       # record 500 random programs for `blood test` to use
```

`programs/` holds 78 programs and the bus writes PicoRV32 made while running each one: its own 37
RV32I instruction tests, 5 C programs, 28 cases around traps and 8 random programs. The tests run
the core on all of them with fast, slow and uneven memory, check the properties in every cycle, and
compare every write. They also run random instructions on the core and on a plain model of the
instruction set side by side, and compare all registers after each instruction.

## Where it differs from PicoRV32

- It takes a different number of cycles, and it does not fetch ahead.
- A misaligned store traps without writing. PicoRV32 first writes to the address rounded down, then
  traps. Four of the trap programs show this, and their tests expect exactly that one write less.
- There is no `resetn` input, look-ahead, coprocessor, interrupt or trace port.

Matching writes on these programs is strong evidence, not a proof, that the two cores agree.
