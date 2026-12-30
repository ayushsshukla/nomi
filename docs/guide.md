# nomi for agents

nomi holds hardware circuits as data. You load a circuit, look at parts of it, patch it, and run it. Every signal has a name, and every answer is JSON.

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
- `more` counts what a limit left out. Ask again with a larger `limit`, or for less.

## Workflow

1. `load` the circuit and keep `rev` and `spec`.
2. `show` a signal with `cone` before you change it.
3. `patch` with small lists of edits, using the `rev` from the last answer.
4. If it is refused, nothing changed. Read `problems`, fix the edits, and send them again.
5. `sim` the case you care about.

## Command line

The same operations work on files: `nomi show c.json count` and `nomi sim c.json en=1:5 en=0:2`. `--json` prints the answers described above. Exit codes: 0 fine, 1 a check is broken, 2 the request or the circuit has mistakes, 3 the run ended without an answer. `nomi mcp` serves the operations over MCP.
