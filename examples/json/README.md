# Example circuits as JSON

| File | What it is |
|---|---|
| `sync_fifo.json` | A FIFO on a memory, 1 bit wide and 2 deep, with a check that items stay in order |
| `broken_fifo.json` | The same with one mistake: the memory is written in every cycle |
| `shift_fifo.json` | A FIFO built from a shift register. Its input `mark` does nothing and is only there so that it can be compared with the others |
| `rr_arbiter.json` | A round-robin arbiter for 3 requests, with checks that it is fair |

```sh
nomi check examples/json/sync_fifo.json
nomi check examples/json/broken_fifo.json
nomi equiv examples/json/sync_fifo.json examples/json/shift_fifo.json
```

The files are written from `examples/circuits` by `blood run nomi.examples_json.main`, and a test keeps them up to date.
