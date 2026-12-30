# Checking a circuit

`nomi.check` answers four questions about a circuit:

| Call | Question |
|---|---|
| `prove(c)` | Do the checks hold in every state the circuit can reach? |
| `fuzz(c)` | Do they hold in many random runs? |
| `equiv(reference, candidate)` | Do two circuits give the same outputs? |
| `mutate(c)` | Would the checks notice a mistake? |

The things to check are part of the circuit. `Builder.check` states what must hold in every cycle, `Builder.assume` limits the inputs, and `Builder.cover` names something that must be able to happen.

## An example

`examples/circuits` has a FIFO, `sync_fifo`, and a copy with a mistake: `broken_fifo(1, 4, .WriteEnableDropped)` writes its memory in every cycle instead of only on a push. It is 1 bit wide and 4 deep.

```rust
let bad = nomi.elaborate(nomi.circuits.broken_fifo(1, 4, .WriteEnableDropped))?
nomi.check.prove(bad).text()
```

```text
Proved 3 checks over every reachable state: 640 states, up to 11 clock edges from reset.
```

The proof is right, and the FIFO is still broken. Its three checks are about flags and counts, and none of them looks at the data. **A proof only covers what the checks say.** There are two ways to find out.

The first is to compare it with another FIFO that is built differently:

```rust
let good = nomi.elaborate(nomi.circuits.shift_fifo(1, 4))?
nomi.check.equiv(good, bad)?.text()
```

```text
Violated: check dout fails in cycle 5.
```

The report also has the inputs, one row per cycle, here `push`, `pop`, `din`:

```text
[[1, 0, 0], [1, 0, 0], [1, 0, 0], [1, 0, 0], [0, 0, 1], [0, 0, 0]]
```

Four pushes of 0 fill the FIFO. Then a 1 waits at the input without a push, and the stray write puts it over the oldest item.

The second is to ask how good the checks are, on the FIFO without the mistake:

```rust
let fifo = nomi.elaborate(nomi.circuits.sync_fifo(1, 4))?
nomi.check.mutate(fifo).text()
```

```text
Tried 25 of 25 changes: 23 caught, 2 missed, 0 without effect, 0 undecided.
Missed: memory slots is never written. Output dout is wrong in cycle 1.
Missed: memory slots is written in every cycle. Output dout is wrong in cycle 5.
```

Both missed changes are in the data path. `sync_fifo_with_order_check` adds a check that items leave in the order they came, and catches all 25.

## Verdicts

| Verdict | Meaning |
|---|---|
| `Proved` | Every reachable state was visited with every input the assumptions allow, and every check held. |
| `Bounded` | Every check held, but the search stopped at a limit or used only the input values you listed. `depth` is how many cycles from reset were covered with those values, and `reason` says what was left out. |
| `Sampled` | Every check held in random runs. This is evidence, not proof. |
| `Violated` | A check failed. The report names it and gives the cycle and the inputs that lead there. Cycles count from 0. |
| `Unknown` | There is no answer, and the reason is given. |

Only `Proved` is a proof. Look at the rest of the report too:

- `covers` says for each cover whether it was reached, was proved unreachable, or was just not seen. An unreachable cover often means that a check holds only because nothing happens.
- `dead_ends` counts reachable states where the assumptions allow no input at all. They usually contradict each other there.
- If the assumptions allow no input at reset, the verdict is `Unknown` and not `Proved`.

## `prove` or `fuzz`

`prove` starts at reset and goes outward one clock edge at a time, so its failing run is as short as possible. The number of states grows quickly with the width and depth of a design, so prove small versions of it. By default it refuses to start when the inputs have more than 12 bits together. For a FIFO that is 16 bits wide the report starts with:

```text
Unknown: the inputs need 18 bits and the limit is 12.
```

You can raise `max_input_bits` up to 24, or list the values a port may take in `choices`. A list that leaves out some values makes the result `Bounded` at best.

`fuzz` has no such limits. It makes 1000 random runs of 100 cycles by default. A failing run is shortened, though not always to the shortest one, and the report has a `token` that repeats it:

```rust
let r = nomi.check.fuzz(c)
if r.token is .Some(token) { let again = nomi.check.fuzz(c, replay: token.clone()) }
```

`run` does both. It proves when it can, and uses `fuzz` when the inputs are too wide or the search stopped at a limit. After such a stop, `fuzz` only changes the answer when it finds a violation.

`replay` turns the inputs of a violation into the value of every signal in every cycle, and `suspects` lists the named signals that can have caused it.

## Comparing two circuits

`equiv` gives both circuits the same inputs and checks in every cycle that each output agrees. The names and widths of the ports must match, and `PortsDiffer` lists all that do not. The order of the ports does not matter.

Some outputs mean something only part of the time. The `dout` of an empty FIFO can be anything. Declare it with `Builder.output_when(name, value, valid)`. The two circuits must then agree on `valid` in every cycle, and on the value only while `valid` is 1.

The assumptions of the reference apply to both. The checks of the two circuits play no part here.

`equiv` works like `run`, so its answer may be `Bounded` or `Sampled`. Only `Proved` means that the two are the same.

## Mutation

`mutate` breaks the circuit in one place at a time: it swaps the arms of a mux, exchanges operators such as `Add` and `Sub`, holds an enable at 0 or 1, flips a reset bit, or changes a constant by one. Then it runs the circuit's own checks.

| Outcome | Meaning |
|---|---|
| `Caught` | A check failed, or a cover that was reached before became unreachable. |
| `Missed` | All checks passed, but an output is wrong. The report has inputs that show it. A check is missing. |
| `Same` | The changed circuit was proved equal to the original, so there is nothing to catch. |
| `Undecided` | All checks passed, and it could not be settled whether the change matters. |

Only logic that can affect an output is changed. A circuit without outputs has nothing to change. Catching every change does not show that the checks are complete, because these are only simple mistakes.
