#!/bin/sh
# Checks a Verilog file with Yosys, once as it is and once with FORMAL defined.
# Usage: lint.sh FILE.v          Exits 0 when both runs are clean.
set -eu
[ $# -eq 1 ] && [ -f "$1" ] || { echo "usage: lint.sh FILE.v" >&2; exit 2; }

# This Yosys is WebAssembly and only sees the current folder.
cd "$(dirname "$1")"
file=$(basename "$1")
log=$(mktemp)
trap 'rm -f "$log"' EXIT

for flags in "-sv" "-sv -formal"; do
    if ! yowasp-yosys -Q -T -p "read_verilog $flags \"$file\"; hierarchy -check -auto-top; proc; opt; check -assert" >"$log" 2>&1; then
        grep -E 'ERROR|Warning' "$log" >&2 || cat "$log" >&2
        echo "$file: failed with read_verilog $flags" >&2
        exit 1
    fi
    # Yosys always says so when it keeps a small memory as registers. That is not a mistake.
    if grep '^Warning' "$log" | grep -v 'Replacing memory .* with list of registers' >&2; then
        echo "$file: warnings with read_verilog $flags" >&2
        exit 1
    fi
done
echo "$file: ok"
