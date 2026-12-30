#!/bin/sh
# Checks that the emitted Verilog behaves like nomi's own simulator, cycle for cycle.
#
# Usage: compare.sh [RANDOM_CIRCUITS] [CYCLES]          Exits 0 when everything matches.
#
# Compares the counter, the circuit with every operator, and random circuits (10 by default).
# Each one goes through Yosys lint and CXXRTL. The operators are also worked out in Python.
# When something differs, the files are kept and their folder is printed.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
count=${1:-10}
cycles=${2:-2000}
work=$(mktemp -d)
cd "$here/../.."

blood build --dev nomi.samples.main -o "$work/samples" >/dev/null
for name in counter operators $(seq 1 "$count"); do
    out=$work/$name
    "$work/samples" "$name" "$out" "$cycles"
    "$here/lint.sh" "$out/dut.v" >/dev/null
    "$here/cxxrtl.sh" "$out/dut.v" "$out/stimulus.txt" "$out/build" >"$out/cxxrtl.txt"
    cmp "$out/nomi.txt" "$out/cxxrtl.txt" || { echo "$name differs, see $out" >&2; exit 1; }
    if [ "$name" = operators ]; then
        python3 "$here/operators.py" "$out/stimulus.txt" >"$out/python.txt"
        cmp "$out/nomi.txt" "$out/python.txt" || { echo "$name differs from Python, see $out" >&2; exit 1; }
    fi
    echo "$name: $cycles cycles match"
    rm -rf "$out"
done
rm -rf "$work"
