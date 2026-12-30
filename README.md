<p align="center"><img src="assets/logo.svg" alt="nomi, a red flea with a chisel for a mouth" width="180"></p>

<h1 align="center">nomi</h1>

<p align="center">Hardware you can prove, written in <a href="https://github.com/anomalyco/blood">Blood</a>.</p>

<p align="center"><img src="assets/demo.gif" alt="Claude drafts an arbiter with nomi. A check fails because one requester starves. One patch later all three checks are proved, and the Verilog is written. Then a RISC-V core makes the same bus writes as PicoRV32." width="820"></p>

<p align="center"><sub>Claude working with nomi. The results are real; waiting is cut and long output is trimmed.</sub></p>

nomi is a library for designing and checking digital hardware. You describe a circuit once, and simulation, proof, equivalence checking, mutation testing and Verilog output all read the same compiled form.

> **Early days.** nomi is 0.1, and Blood itself is pre-alpha. Expect both to change.

## What it does

| | |
|---|---|
| **Design** | A builder with explicit widths. All mistakes are reported at once, each with a signal name. |
| **Simulate** | About 470,000 cycles a second on a 1,000-node circuit, on one 2.3 GHz core. |
| **Prove** | Explores every reachable state of a small design and returns the shortest failing run. |
| **Compare** | Proves that two designs behave the same, or shows inputs that tell them apart. |
| **Test your checks** | Plants faults in a design and shows which ones your checks miss. |
| **Output** | Verilog, VCD, hex vectors and terminal waveforms. |
| **Work with agents** | One set of operations behind the library, the `nomi` command and an MCP server. |

nomi says `proved` only when it has explored every state. Anything less is `bounded` or `sampled`.

## How fast

**Change a RISC-V core and rerun its 37 instruction tests in 0.04 seconds.** That is 7 times faster than Icarus Verilog and 70 times faster than Verilator's quickest build, because there is nothing to compile: nomi loads the patched circuit and runs it.

<p align="center"><img src="assets/bench-edit.svg" alt="Seconds from changing the core to the last test result: nomi with the circuit patched 0.039, Icarus Verilog 0.29, nomi with the Blood source edited 0.57, Verilator 2.76 at O0 and 4.05 at O3" width="760"></p>

For long runs, use Verilator: once built, it simulates about 14 times faster than nomi. nomi can write the Verilog for it.

<p align="center"><img src="assets/bench-speed.svg" alt="Million clock cycles a second: Verilator 15.9, PyRTL 2.45, nomi 1.17, Icarus Verilog 0.12, Amaranth 0.01" width="760"></p>

<sub>Same core and programs in every tool, with every bus write checked. Medians on a shared 2.3 GHz Xeon server. [Method, versions and how to rerun](bench/README.md).</sub>

## A RISC-V core, checked against PicoRV32

[`examples/riscv`](examples/riscv) is an RV32I processor written in nomi. Its Verilog takes the place of [PicoRV32](https://github.com/YosysHQ/picorv32) in the same testbench, and makes identical bus writes on 78 programs, including PicoRV32's own 37 RV32I instruction tests.

It covers PicoRV32's plain RV32I configuration and its ten basic ports. It is not cycle-exact, and [its README](examples/riscv/README.md) lists every known difference.

## Example

```rust
fn counter() -> nomi.Netlist {
    let b = nomi.Builder.new("counter")
    let en = b.input("en", 1)
    let count = b.reg("count", 4)
    let last = b.eq_lit(count, 9)
    let bumped = b.add(count, b.lit(1, 4))
    b.drive_when(count, en, b.mux(last, b.lit(0, 4), bumped))
    b.check("stays_below_ten", b.ltu(count, b.lit(10, 4)))
    b.output("q", count)
    b.finish()
}

test "the counter stays below ten" {
    let report = nomi.check.prove(nomi.elaborate(counter())?)
    assert report.is_proved()
}
```

## Build

nomi needs Blood 0.0.28 and Clang 16 or newer.

```sh
blood test --release
blood build nomi_cli.main -o build/nomi
build/nomi --help
```

The Verilog comparisons also need Yosys (`pip install yowasp-yosys`).

## Where things are

| Folder | Contents |
|---|---|
| `pkg/nomi` | Netlists, elaboration and simulation |
| `pkg/check` | Proof, random testing, equivalence and mutation ([guide](docs/checking.md)) |
| `pkg/emit` | Verilog, VCD, hex and waveforms |
| `pkg/json` | The JSON circuit format ([reference](docs/format.md)) |
| `pkg/agent`, `pkg/mcp`, `apps/cli` | Operations, MCP server and command ([guide](docs/guide.md)) |
| `examples/circuits` | FIFOs, an arbiter, a Gray counter and a handshake register, all proved at small sizes |
| `examples/riscv` | The RV32I core |

## Name

*Nomi* is Japanese for both a flea (蚤) and a chisel (鑿): a tiny blood-drinker that carves hardware.

## License

MIT
