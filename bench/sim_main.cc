// Runs recorded programs on the Verilator model of the core. The same work as bench/sim, in the
// same order: one memory of 128 KiB that answers at once, and every write compared.
//
//   sim FOLDER REPEATS        prints `ok CYCLES WRITES`, or the first difference
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

#include "Vnomi_rv32i.h"
#include "verilated.h"

static const uint32_t kRamWords = 32768;
static const uint64_t kCycleLimit = 1000000;

struct Program {
	std::string name;
	std::vector<uint32_t> image, writes;
};

static std::vector<uint32_t> words(const std::string &path) {
	std::ifstream in(path);
	std::vector<uint32_t> out;
	std::string word;
	while (in >> word) out.push_back(strtoul(word.c_str(), nullptr, 16));
	return out;
}

// Runs one program from reset until the core traps. Returns false at the first wrong write.
static bool run(Vnomi_rv32i &core, const Program &p, uint64_t &cycle) {
	std::vector<uint32_t> ram(kRamWords, 0);
	std::copy(p.image.begin(), p.image.end(), ram.begin());
	core.rst = 1;
	core.mem_ready = 0;
	core.clk = 0;
	core.eval();
	core.clk = 1;
	core.eval();
	core.rst = 0;
	size_t seen = 0;
	for (cycle = 0; cycle < kCycleLimit; cycle++) {
		if (core.trap && !core.mem_valid) return seen == p.writes.size();
		core.mem_ready = core.mem_valid;
		core.mem_rdata = 0;
		if (core.mem_valid) {
			uint32_t addr = core.mem_addr, at = addr >> 2, strobes = core.mem_wstrb;
			if (strobes == 0) {
				if (at < kRamWords) core.mem_rdata = ram[at];
			} else {
				uint32_t mask = 0;
				for (int i = 0; i < 4; i++)
					if (strobes >> i & 1) mask |= 0xffu << (8 * i);
				uint32_t data = core.mem_wdata & mask;
				if (seen + 3 > p.writes.size() || p.writes[seen] != addr ||
				    p.writes[seen + 1] != strobes || p.writes[seen + 2] != data)
					return false;
				seen += 3;
				if (at < kRamWords) ram[at] = (ram[at] & ~mask) | data;
			}
		}
		core.clk = 0;
		core.eval();
		core.clk = 1;
		core.eval();
	}
	return false;
}

int main(int argc, char **argv) {
	if (argc != 3) {
		fprintf(stderr, "usage: sim FOLDER REPEATS\n");
		return 2;
	}
	std::string folder = argv[1], line;
	std::vector<Program> programs;
	std::ifstream list(folder + "/list.txt");
	while (std::getline(list, line)) {
		std::string name = line.substr(0, line.find(' '));
		programs.push_back({name, words(folder + "/" + name + ".hex"), words(folder + "/" + name + ".want")});
	}
	Vnomi_rv32i core;
	uint64_t cycles = 0, writes = 0;
	for (long left = strtol(argv[2], nullptr, 10); left > 0; left--)
		for (const Program &p : programs) {
			uint64_t took = 0;
			if (!run(core, p, took)) {
				printf("wrong %s in cycle %llu\n", p.name.c_str(), (unsigned long long)took);
				return 1;
			}
			cycles += took;
			writes += p.writes.size() / 3;
		}
	printf("ok %llu %llu\n", (unsigned long long)cycles, (unsigned long long)writes);
	return 0;
}
