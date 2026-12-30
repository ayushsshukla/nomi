#!/bin/sh
# Simulates a Verilog file with CXXRTL, which shares no code with nomi's own simulator.
#
# Usage: cxxrtl.sh FILE.v STIMULUS.txt [BUILD_DIR]
#
# STIMULUS.txt has one line of input port names, then one line per clock cycle with a hex value
# for each of them. `clk` and `rst` are left out: the driver runs the clock, and resets the
# design for one cycle first. A design with no inputs has empty lines instead.
#
# Prints the output port names, then the output values of each cycle in the same format, as they
# are just before the clock edge. With BUILD_DIR the simulator is kept there, and is built again
# only when FILE.v changes.
set -eu
[ $# -ge 2 ] && [ -f "$1" ] && [ -f "$2" ] || { echo "usage: cxxrtl.sh FILE.v STIMULUS.txt [BUILD_DIR]" >&2; exit 2; }

here=$(cd "$(dirname "$0")" && pwd)
if [ $# -ge 3 ]; then
    build=$3
    mkdir -p "$build"
else
    build=$(mktemp -d)
    trap 'rm -rf "$build"' EXIT
fi

if [ ! -x "$build/sim" ] || ! cmp -s "$1" "$build/dut.v"; then
    rm -f "$build/sim"
    cp "$1" "$build/dut.v"
    runtime=${CXXRTL_RUNTIME:-$(python3 -c 'import os, yowasp_yosys as y; print(os.path.join(os.path.dirname(y.__file__), "share/include/backends/cxxrtl/runtime"))')}
    # This Yosys is WebAssembly and only sees the current folder.
    (cd "$build" && yowasp-yosys -Q -T -p "read_verilog -sv dut.v; hierarchy -check -auto-top; proc; write_json dut.json; write_cxxrtl dut.cc" >yosys.log 2>&1) || {
        grep ERROR "$build/yosys.log" >&2 || cat "$build/yosys.log" >&2
        exit 1
    }
    python3 "$here/driver.py" "$build/dut.json" >"$build/driver.cc"
    # CXXRTL_NDEBUG: a read past the end of a memory is worked out even when the design discards
    # it, and the runtime would stop there. It gives 0 instead, so this simulator cannot show
    # that such a check is missing.
    "${CXX:-clang++}" -std=c++14 -O1 -DCXXRTL_NDEBUG -I "$runtime" -o "$build/sim.new" "$build/driver.cc"
    mv "$build/sim.new" "$build/sim"
fi
"$build/sim" "$2"
