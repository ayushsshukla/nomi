<p align="center"><img src="assets/logo.svg" alt="nomi, a red flea with a chisel for a mouth" width="180"></p>

<h1 align="center">nomi</h1>

<p align="center">Hardware you can prove, written in <a href="https://github.com/anomalyco/blood">Blood</a>.</p>

nomi is a library for designing and checking digital hardware. You describe a circuit once, and simulation, proof, equivalence checking, mutation testing and Verilog output all read the same compiled form.

> **Early days.** nomi is under construction, and Blood itself is pre-alpha.

```rust
let b = nomi.Builder.new("counter")
let en = b.input("en", 1)
let count = b.reg("count", 8)
let one = b.lit(1, 8)
let bumped = b.add(count, one)
b.drive_when(count, en, bumped)
b.output("q", count)
let circuit = nomi.elaborate(b.finish())?
```

## Build

nomi needs Blood 0.0.28 and Clang 16 or newer.

```sh
blood check
blood test
```

## Name

*Nomi* is Japanese for both a flea (蚤) and a chisel (鑿): a tiny blood-drinker that carves hardware.

## License

MIT
