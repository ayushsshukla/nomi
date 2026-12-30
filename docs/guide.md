# nomi for agents

nomi holds hardware circuits as data. You load a circuit, look at parts of it, patch it, run it, and ask whether its checks hold. Every signal has a name, and every answer is JSON.

## A circuit

```json
{"name": "counter",
 "signals": [
   {"name": "en", "width": 1, "op": "input"},
   {"name": "count", "width": 8, "op": "reg", "reset": 0, "next": "bumped", "en": "en"},
   {"name": "one", "width": 8, "op": "const", "value": 1},
   {"name": "bumped", "width": 8, "op": "add", "a": "count", "b": "one"}],
 "outputs": [{"name": "q", "signal": "count"}],
 "properties": [{"name": "small", "kind": "check", "signal": "ok"}]}
```

(`ok` would be one more 1-bit signal.) A register changes only at the clock edge. Everything else is computed in the same cycle. Widths never change silently: use `zext`, `sext`, `slice` and `concat`.

Operations and their fields:

- No operands: `input`, `const` (`value`)
- `reg` (`reset`, `next`, `en`, all optional), `read` (`mem`, `addr`)
- One operand `a`: `not` `neg` `and_all` `or_all` `xor_all` `zext` `sext`, and `slice` with `hi` and `lo`
- Two operands `a` and `b`: `and` `or` `xor` `add` `sub` `mul` `eq` `ne` `ltu` `lts` `geu` `ges` `shl` `shru` `shrs`, and `concat` with `a` as the high part
- `mux` (`sel`, `yes`, `no`)

A `check` must be 1 in every cycle, an `assume` limits the inputs, and a `cover` should be 1 in some cycle. Memories go in `memories`: `{"name", "width", "depth", "init", "write": {"en", "addr", "data"}}`. Numbers above 2^53 are written as text such as `"0xffffffffffffffff"`.

## Operations

- `load` puts a circuit under an `id` you choose. A circuit with mistakes is held too, with `ready: false`, so that you can patch it.
- `show` gives the ports, registers, memories and properties. With `signal` it gives one definition and its readers, and with `cone` also the signals that can affect it, looking back through that many clock edges.
- `patch` applies a list of edits to the revision in `base_rev`: `add_signal`, `replace_signal`, `rewire`, `remove_signal`, `rename`. All of them apply, or none.
- `elaborate` lists the mistakes that are left.
- `sim` runs from reset with your inputs and lists only the signals that change. It stops at the first broken `check` or `assume`.
- `check` finds out whether every `check` holds and every `cover` can be reached. It proves when it can and uses random runs when the inputs are too wide. `options` sets the engine, its limits, `choices` for the values an input may take, and `replay` for a `token` from an earlier answer.
- `equiv` compares the outputs of two loaded circuits with the same ports. An output with `valid_when` only has to agree while it is valid.
- `mutate` breaks the design in small ways and lists the changes that no check noticed. Each one is a gap in the checks.
- `emit` writes Verilog, a run as `vcd` or as a text `wave`, or a memory as `hex`.

A patch looks like this:

```json
{"id": "c", "base_rev": "9467c89ea4a0", "edits": [
  {"edit": "add_signal", "signal": {"name": "two", "width": 8, "op": "const", "value": 2}},
  {"edit": "rewire", "name": "bumped", "field": "b", "to": "two"}]}
```

## Answers

- `rev` names the exact circuit. A patch against an older one fails with `stale_rev`, which carries the current `rev`.
- `spec` is a hash of the properties and of the logic that only they use. While the circuit is valid, any patch or load that changes that part fails with `spec_locked`, and `path` lists what would change. If the design needs a constant that so far only a property uses, add your own copy. The lock does not cover design signals that a property looks at.
- A refusal has `problems`, all of them at once. Each has a stable `code`, the signal in `at`, `expected` and `actual`, and for `comb_loop` the loop in `path`. When there is only one sensible repair it is in `suggest`, ready to be used as an edit.
- A simulation that ends with `done` says that these inputs broke nothing. It proves nothing about other inputs, and nothing at all when `checks` is 0.
- A `violation` has `steps`, which you can give to `sim` or `emit` as they are, the values the check `reads` in the failing cycle, and signals and memories to `look_at`. Most of those are fine: they are only what the check depends on.
- `more` counts what a limit left out. Ask again with a larger `limit`, or for less.

## Verdicts

| `verdict` | Meaning |
|---|---|
| `proved` | Holds in every reachable state, for every input the assumptions allow |
| `violated` | Fails, and `violation` shows how |
| `bounded` | Holds in every run of `held_cycles` cycles, or with the listed `choices`. `reason` says what stopped the search |
| `sampled` | Held in random runs. This is evidence, not proof |
| `unknown` | No answer. `reason` says why |

Only `proved` is a proof, and it covers only what the checks say. The verdict belongs to the `rev` and `spec` next to it. The search stops at the first violation, so the other checks are then `unknown`. Random runs may leave a cover `not_reached` that can be reached, but `unreachable` is proved. A cover that is `unreachable` often means that a check holds only because nothing happens.

## Workflow

1. `load` the circuit and keep `rev` and `spec`.
2. `show` a signal with `cone` before you change it.
3. `patch` with small lists of edits, using the `rev` from the last answer.
4. If it is refused, nothing changed. Read `problems`, fix the edits, and send them again.
5. `check` again. If it is not `proved`, say so, with the verdict you got.
6. `mutate` to find out what the checks do not cover.

## Example

`examples/json/broken_fifo.json` is a FIFO with one mistake. These are real answers, shortened where it says `...`. First load it as `fifo`:

```json
{"id":"fifo","rev":"da5d1db4e30b","spec":"1e4ded732e87","ready":true,"signals":77,"properties":8}
```

`check` with `{"id": "fifo"}` finds a run of 4 cycles in which an item changes while it waits:

```json
{"id":"fifo","rev":"da5d1db4e30b","spec":"1e4ded732e87","verdict":"violated","message":"Violated: check order_kept fails in cycle 3.",
...
"violation":{"name":"order_kept","cycle":3,"steps":[{"set":{"push":1,"mark":1},"cycles":1},{"set":{"mark":0},"cycles":1},{"set":{"push":0,"din":1},"cycles":1},{"set":{"din":0},"cycles":1}],
"reads":{"is_empty":0,"head":1,"order_value":0,"order_at_head":1},
...
```

Nothing is pushed after cycle 1, and `head` still changes. `show` with `{"id": "fifo", "signal": "slots"}` explains it: the write enable of the memory is `bug_always`, a constant 1.

```json
"write":{"en":"bug_always","addr":"wr_index","data":"din"}
```

The patch uses the `rev` from before and `[{"edit": "rewire", "name": "slots", "field": "en", "to": "do_push"}]`:

```json
{"id":"fifo","rev":"c64931b4004a","spec":"1e4ded732e87","ready":true,"signals":77,"properties":8}
```

`check` again. `spec` is the same as before, so this is the same question:

```json
{"id":"fifo","rev":"c64931b4004a","spec":"1e4ded732e87","verdict":"proved","message":"Proved 4 checks over every reachable state: 144 states, up to 7 clock edges from reset.",
...
```

Making the check weaker instead is refused. This is the answer to `[{"edit": "rewire", "name": "_70", "field": "b", "to": "_69"}]`:

```json
{"problems":[{"code":"spec_locked","at":"fifo",
...
```

## Command line

The same operations work on files. After a clone, try:

```sh
nomi check examples/json/broken_fifo.json
nomi equiv examples/json/sync_fifo.json examples/json/shift_fifo.json
nomi mutate examples/json/sync_fifo.json
nomi sim examples/json/sync_fifo.json push=1,din=1:2 push=0,pop=1:2
nomi emit examples/json/sync_fifo.json -o fifo.v
```

A step is the inputs to set, then a colon and the number of cycles. `--json` prints the answers described above. Exit codes:

- 0: proved, or done
- 1: violated, a cover that is proved to be out of reach, or a gap that `mutate` found
- 2: the request or the circuit has mistakes
- 3: neither a proof nor a violation. `--accept sampled` or `--accept bounded` turns that verdict into 0

A `sim` that ends without a broken check gives 0 and proves nothing. `nomi mcp` serves the operations over MCP.
