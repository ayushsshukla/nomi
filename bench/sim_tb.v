// Runs recorded programs on the core in Icarus Verilog. The same work as bench/sim, in the same
// order: one memory of 128 KiB that answers at once, and every write compared.
//
//   vvp -n sim.vvp +folder=FOLDER +repeats=N     prints `ok CYCLES WRITES`, or the first difference
module sim_tb;
	localparam RAM_WORDS = 32768;
	localparam CYCLE_LIMIT = 1000000;

	reg clk = 0, rst = 1;
	wire mem_valid, mem_instr, trap;
	wire [31:0] mem_addr, mem_wdata;
	wire [3:0] mem_wstrb;

	reg [31:0] ram [0:RAM_WORDS-1];
	reg [31:0] want [0:8191]; // Address, byte strobes and data of each write.

	wire in_ram = mem_addr[31:17] == 0;
	wire [31:0] mask = {{8{mem_wstrb[3]}}, {8{mem_wstrb[2]}}, {8{mem_wstrb[1]}}, {8{mem_wstrb[0]}}};
	wire [31:0] data = mem_wdata & mask;
	wire [31:0] mem_rdata = in_ram ? ram[mem_addr[16:2]] : 32'h0;

	nomi_rv32i core (
		.clk(clk), .rst(rst), .mem_ready(mem_valid), .mem_rdata(mem_rdata), .mem_valid(mem_valid),
		.mem_instr(mem_instr), .mem_addr(mem_addr), .mem_wdata(mem_wdata), .mem_wstrb(mem_wstrb),
		.trap(trap)
	);

	reg [8*256-1:0] folder, path;
	reg [8*64-1:0] name;
	integer repeats, pass, list, image_words, want_words, seen, cycle, i;
	reg [63:0] cycles, writes;

	always @(posedge clk) if (!rst && mem_valid && mem_wstrb != 0) begin
		if (seen + 3 > want_words || want[seen] !== mem_addr || want[seen + 1] !== {28'h0, mem_wstrb}
				|| want[seen + 2] !== data) begin
			$display("wrong %0s in cycle %0d", name, cycle);
			$finish_and_return(1);
		end
		seen = seen + 3;
		if (in_ram) ram[mem_addr[16:2]] <= (mem_rdata & ~mask) | data;
	end

	initial begin
		if (!$value$plusargs("folder=%s", folder) || !$value$plusargs("repeats=%d", repeats)) begin
			$display("usage: vvp sim.vvp +folder=FOLDER +repeats=N");
			$finish_and_return(2);
		end
		for (i = 0; i < RAM_WORDS; i = i + 1) ram[i] = 0;
		cycles = 0;
		writes = 0;
		for (pass = 0; pass < repeats; pass = pass + 1) begin
			$sformat(path, "%0s/list.txt", folder);
			list = $fopen(path, "r");
			while ($fscanf(list, "%s %d %d", name, image_words, want_words) == 3) begin
				$sformat(path, "%0s/%0s.hex", folder, name);
				$readmemh(path, ram, 0, image_words - 1);
				$sformat(path, "%0s/%0s.want", folder, name);
				$readmemh(path, want, 0, want_words - 1);
				seen = 0;
				cycle = 0;
				rst = 1;
				#1 clk = 1;
				#1 clk = 0;
				rst = 0;
				#1;
				while (!(trap && !mem_valid) && cycle < CYCLE_LIMIT) begin
					clk = 1;
					#1 clk = 0;
					#1 cycle = cycle + 1;
				end
				if (seen != want_words || cycle == CYCLE_LIMIT) begin
					$display("wrong %0s in cycle %0d", name, cycle);
					$finish_and_return(1);
				end
				// Back to zero, where this program was or wrote. All of memory would take longer.
				for (i = 0; i < image_words; i = i + 1) ram[i] = 0;
				for (i = 0; i < want_words; i = i + 3) if (want[i] < 4 * RAM_WORDS) ram[want[i] >> 2] = 0;
				cycles = cycles + cycle;
				writes = writes + want_words / 3;
			end
			$fclose(list);
		end
		$display("ok %0d %0d", cycles, writes);
		$finish(0);
	end
endmodule
