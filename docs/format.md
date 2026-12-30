# The JSON circuit format

A circuit is one JSON object. Signals refer to each other by name, and a signal may be used before it is listed.

```json
{
  "format": 1,
  "name": "counter",
  "signals": [
    {"name": "en", "width": 1, "op": "input"},
    {"name": "count", "width": 8, "op": "reg", "reset": 0, "next": "bumped", "en": "en"},
    {"name": "one", "width": 8, "op": "const", "value": 1},
    {"name": "bumped", "width": 8, "op": "add", "a": "count", "b": "one"}
  ],
  "outputs": [{"name": "q", "signal": "count"}]
}
```

`name` and `signals` are required. `format` is 1 when left out. `memories`, `outputs` and `properties` may be left out when empty. A field that is not listed here is refused.

## Signals

Every signal has a `name`, a `width` from 1 to 64, and an `op`:

| `op` | Fields | Result |
|---|---|---|
| `input` | | Driven from outside each cycle |
| `const` | `value` | A constant that fits the width |
| `reg` | `reset`, `next`, `en` (all optional) | `reset` after reset, then `next` on each clock edge where `en` is 1. No `en` means always, and no `next` means it keeps its value |
| `read` | `mem`, `addr` | A word of a memory, in the same cycle |
| `not` `neg` | `a` | Same width as `a` |
| `and_all` `or_all` `xor_all` | `a` | 1 bit |
| `and` `or` `xor` `add` `sub` `mul` | `a`, `b` | Same width as `a` and `b`, wrapping |
| `eq` `ne` `ltu` `lts` `geu` `ges` | `a`, `b` | 1 bit. `u` is unsigned and `s` is signed |
| `shl` `shru` `shrs` | `a`, `b` | `a` shifted by `b`, which may have any width |
| `slice` | `a`, `hi`, `lo` | Bits `hi` down to `lo`, both included |
| `concat` | `a`, `b` | `a` above `b` |
| `mux` | `sel`, `yes`, `no` | `yes` when `sel` is 1, otherwise `no` |
| `zext` `sext` | `a` | `a` widened with zeros, or with its top bit |

Widths never change silently: a mismatch is an error, not a cut.

## The other lists

- `memories`: `{"name", "width", "depth", "init", "write": {"en", "addr", "data"}}`. `init` holds the first words, and the rest start at 0. A memory without `write` never changes.
- `outputs`: `{"name", "signal", "valid_when"}`. With `valid_when`, the output means something only while that signal is 1.
- `properties`: `{"name", "kind", "signal"}`. A `check` must be 1 in every cycle, an `assume` limits the inputs, and a `cover` must be 1 in some cycle.

## Numbers

`value`, `reset`, `depth` and `init` hold up to 64 bits. They are written as plain numbers up to 2^53 - 1 and as text such as `"0xffffffffffffffff"` above that, because many JSON readers lose digits there. Both forms, and decimal text, are read for any value.

## Mistakes

Reading reports all the mistakes it can find together. Each has a stable code, a path such as `signals[3].next`, the item's name, and, for an unknown name, the closest existing name when there is only one.

Codes: `bad_json`, `bad_value`, `bad_format`, `unknown_op`, `unknown_field`, `missing_field`, `repeated_field`, `bad_width`, `unknown_signal`, `unknown_memory`.
