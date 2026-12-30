#!/bin/sh
# Checks nomi's RV32I core with Yosys, and compares its size with the real PicoRV32's.
#
# Usage: area.sh PICORV32_CHECKOUT          Exits 1 when Yosys finds a problem in nomi's core.
#
# Both are in the plain RV32I configuration, behind the same ten ports, so logic that only serves
# PicoRV32's other ports is not counted. The numbers are Yosys estimates for a Lattice iCE40,
# before placement and routing, so they say nothing about clock speed. The logs stay in
# build/riscv/area.
set -eu
[ $# -eq 1 ] && [ -f "$1/picorv32.v" ] || { echo "usage: area.sh PICORV32_CHECKOUT" >&2; exit 2; }

here=$(cd "$(dirname "$0")" && pwd)
source=$(cd "$1" && pwd)
root=$(cd "$here/../.." && pwd)
work=$root/build/riscv/area
mkdir -p "$work"
(cd "$root" && blood run nomi.riscv_tools.main -- "$work/nomi_rv32i.v")
cp "$here/picorv32.v" "$work/wrapper.v"
cp "$source/picorv32.v" "$work/picorv32.v"
cd "$work" # This Yosys is WebAssembly and only sees the current folder.

cat >top.v <<'V'
`ifdef REAL
`define SETTINGS #(.ENABLE_COUNTERS(0), .COMPRESSED_ISA(0), .ENABLE_MUL(0), .ENABLE_DIV(0), .ENABLE_IRQ(0), .CATCH_MISALIGN(1), .CATCH_ILLINSN(1))
`else
`define SETTINGS
`endif
module top (
	input clk, resetn, mem_ready, input [31:0] mem_rdata, output trap, mem_valid, mem_instr,
	output [31:0] mem_addr, mem_wdata, output [3:0] mem_wstrb
);
	picorv32 `SETTINGS core (.clk(clk), .resetn(resetn), .trap(trap), .mem_valid(mem_valid),
		.mem_instr(mem_instr), .mem_ready(mem_ready), .mem_addr(mem_addr), .mem_wdata(mem_wdata),
		.mem_wstrb(mem_wstrb), .mem_rdata(mem_rdata));
endmodule
V

yosys=${YOSYS:-yowasp-yosys}
nomi="read_verilog nomi_rv32i.v wrapper.v"
"$yosys" -Q -T -l lint.log -p "$nomi; hierarchy -check -top picorv32; proc; opt; check -assert; synth -top picorv32 -flatten; check -assert" >/dev/null
echo "nomi: Yosys found no problems"

# Yosys 0.72 crashes when it looks for state machines in PicoRV32, so neither core gets that step.
size() {
    "$yosys" -Q -T -l "$1.log" -p "$2; hierarchy -check -top top; proc; setattr -set fsm_encoding \"none\" w:*; synth_ice40 -top top; tee -o $1.txt stat" >/dev/null
    awk -v core="$1" '/SB_LUT4/ {lut += $1} /SB_CARRY/ {carry += $1} /SB_DFF/ {ff += $1} /SB_RAM/ {ram += $1}
        END {printf "%s on iCE40: %d LUT4, %d carry, %d flip-flops, %d block RAM\n", core, lut, carry, ff, ram}' "$1.txt"
}
size nomi "$nomi top.v"
size picorv32 "read_verilog -DREAL picorv32.v top.v"
