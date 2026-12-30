# Working on nomi

- Run `blood check` and `blood test` before each commit. Both must pass.
- Never use `std.Unsafe`. Library packages keep `caps: []`.
- Never change a width silently, and never let a result claim more than was checked: `Proved` is only for a fully explored state space.
- Public items need a one-line `///` doc in plain words. Tests go in a sibling `*_tests.blood` file.
- Errors are data: a stable code, the signal's name, and expected and actual values.
- Core code uses node and port positions. Names from outside are resolved once, at the edge.
- Commit messages are one short plain sentence such as "Add the Verilog emitter", with a line or two of explanation when it helps. No prefixes, tags or brackets.
