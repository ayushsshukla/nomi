// The nomi RV32I core behind the port names of PicoRV32, so it can take PicoRV32's place.
//
// These are the ports that the plain RV32I configuration uses. PicoRV32's look-ahead, coprocessor,
// interrupt and trace ports, and all of its parameters, do not exist here.
module picorv32 (
	input         clk,
	input         resetn,
	output        trap,
	output        mem_valid,
	output        mem_instr,
	input         mem_ready,
	output [31:0] mem_addr,
	output [31:0] mem_wdata,
	output [ 3:0] mem_wstrb,
	input  [31:0] mem_rdata
);
	nomi_rv32i core (
		.clk       (clk      ),
		.rst       (!resetn  ),
		.trap      (trap     ),
		.mem_valid (mem_valid),
		.mem_instr (mem_instr),
		.mem_ready (mem_ready),
		.mem_addr  (mem_addr ),
		.mem_wdata (mem_wdata),
		.mem_wstrb (mem_wstrb),
		.mem_rdata (mem_rdata)
	);
endmodule
