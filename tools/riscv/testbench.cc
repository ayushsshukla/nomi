// Runs a program on a core with PicoRV32's ports, and prints every write it makes on its memory
// bus. The same file is compiled with the real PicoRV32 and with nomi's core.
//
//   picorv32-sim program.hex [latency] [max-cycles]
//
// One line per accepted write: address, byte strobes, and data with unselected bytes cleared.
// The last line is `trap`, or `timeout` when the core was still running (exit code 1).
// Console text and the cycle count go to stderr.
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <string>
#include <vector>

#include "picorv32.cc"

static const uint32_t kRamBytes = 128 * 1024;
static const uint32_t kConsole = 0x10000000;

static uint32_t strobe_mask(uint32_t wstrb) {
	uint32_t mask = 0;
	for (int i = 0; i < 4; i++)
		if (wstrb >> i & 1) mask |= 0xffu << (8 * i);
	return mask;
}

int main(int argc, char **argv) {
	if (argc < 2) {
		fprintf(stderr, "usage: %s program.hex [latency] [max-cycles]\n", argv[0]);
		return 2;
	}
	uint32_t latency = argc > 2 ? strtoul(argv[2], nullptr, 0) : 0;
	uint64_t max_cycles = argc > 3 ? strtoull(argv[3], nullptr, 0) : 2000000;

	std::vector<uint32_t> ram(kRamBytes / 4, 0);
	std::ifstream image(argv[1]);
	if (!image) {
		fprintf(stderr, "cannot read %s\n", argv[1]);
		return 2;
	}
	std::string word;
	for (size_t at = 0; image >> word; at++) ram.at(at) = strtoul(word.c_str(), nullptr, 16);

	cxxrtl_design::p_picorv32 core;
	auto tick = [&] {
		core.p_clk.set<bool>(false);
		core.step();
		core.p_clk.set<bool>(true);
		core.step();
		// Outputs that are computed from registers only follow them in the next evaluation.
		core.step();
	};
	core.p_resetn.set<bool>(false);
	core.p_mem__ready.set<bool>(false);
	for (int i = 0; i < 4; i++) tick();
	core.p_resetn.set<bool>(true);

	std::string console;
	uint32_t waited = 0;
	uint64_t cycle = 0;
	// A write may still be waiting on the bus when `trap` rises, so let it finish.
	while (!core.p_trap.get<bool>() || core.p_mem__valid.get<bool>()) {
		if (cycle++ == max_cycles) {
			puts("timeout");
			return 1;
		}
		bool valid = core.p_mem__valid.get<bool>();
		bool ready = valid && waited == latency;
		waited = valid && !ready ? waited + 1 : 0;
		uint32_t rdata = 0;
		if (ready) {
			uint32_t addr = core.p_mem__addr.get<uint32_t>();
			uint32_t wstrb = core.p_mem__wstrb.get<uint32_t>();
			bool in_ram = addr < kRamBytes;
			if (wstrb) {
				uint32_t mask = strobe_mask(wstrb);
				uint32_t data = core.p_mem__wdata.get<uint32_t>() & mask;
				printf("%08x %x %08x\n", addr, wstrb, data);
				if (in_ram) ram[addr / 4] = (ram[addr / 4] & ~mask) | data;
				if (addr == kConsole) console += char(data);
			} else if (in_ram) {
				rdata = ram[addr / 4];
			}
		}
		core.p_mem__ready.set<bool>(ready);
		core.p_mem__rdata.set<uint32_t>(rdata);
		tick();
	}
	puts("trap");
	fprintf(stderr, "%llu cycles\n%s", (unsigned long long)cycle, console.c_str());
	return 0;
}
