"""Writes the C++ driver that connects a CXXRTL simulator to text files.

Usage: driver.py DUT.json > driver.cc

DUT.json comes from the Yosys command `write_json`, and the driver includes `dut.cc` from
`write_cxxrtl`. See cxxrtl.sh, which runs all the steps, for the file format.
"""

import json
import sys

RUNTIME = """\
#include "dut.cc"

#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

// CXXRTL keeps a port as a `value`, or as a `wire` when it has to remember it.
template<size_t N> uint64_t load(const cxxrtl::value<N> &v) { return v.template get<uint64_t>(); }
template<size_t N> uint64_t load(const cxxrtl::wire<N> &w) { return load(w.curr); }
template<size_t N> void store(cxxrtl::value<N> &v, uint64_t x) { v.template set<uint64_t>(x); }
template<size_t N> void store(cxxrtl::wire<N> &w, uint64_t x) { store(w.next, x); }

static void die(const std::string &why) {
    std::cerr << "driver: " << why << "\\n";
    std::exit(1);
}
"""

MAIN = """\
static std::vector<std::string> split(const std::string &line) {
    std::istringstream in(line);
    std::vector<std::string> words;
    for (std::string w; in >> w;) words.push_back(w);
    return words;
}

int main(int argc, char **argv) {
    if (argc != 2) die("usage: sim STIMULUS.txt");
    std::ifstream in(argv[1]);
    if (!in) die(std::string("cannot open ") + argv[1]);

    std::string line;
    if (!std::getline(in, line)) die("the stimulus file is empty");
    const std::vector<std::string> names = split(line);
    std::vector<int> column;
    for (const auto &name : names) {
        int at = find_input(name);
        for (int seen : column) if (seen == at) die("input given twice: " + name);
        column.push_back(at);
    }
    if (column.size() != INPUTS) die("the first line must name every input except clk and rst");

    Top top;
    set_clock(top, false);
    set_reset(top, true);
    top.step();
    set_clock(top, true);
    top.step();
    set_reset(top, false);

    std::cout << OUTPUT_NAMES << "\\n" << std::hex;
    for (size_t row = 2; std::getline(in, line); row++) {
        const std::vector<std::string> words = split(line);
        if (words.size() != column.size()) die("line " + std::to_string(row) + ": wrong number of values");
        for (size_t i = 0; i < words.size(); i++) {
            char *end = nullptr;
            const uint64_t x = std::strtoull(words[i].c_str(), &end, 16);
            if (*end != 0) die("line " + std::to_string(row) + ": not a hex number: " + words[i]);
            if (!set_input(top, column[i], x)) die("line " + std::to_string(row) + ": too wide for " + names[i]);
        }
        set_clock(top, false);
        top.step();
        print_outputs(top);
        set_clock(top, true);
        top.step();
    }
}
"""


def mangle(name):
    """The C++ member CXXRTL makes for a public Verilog name."""
    out = []
    for byte in name.encode():
        c = chr(byte)
        if c.isascii() and c.isalnum():
            out.append(c)
        else:
            out.append("__" if c == "_" else f"_{byte:02x}_")
    return "p_" + "".join(out)


def main():
    with open(sys.argv[1]) as f:
        modules = json.load(f)["modules"]
    tops = [m for m in modules if int(modules[m]["attributes"].get("top", "0"), 2)]
    if len(tops) != 1:
        sys.exit("driver.py: expected one top module")
    ports = modules[tops[0]]["ports"]

    inputs, outputs = [], []
    for name, port in ports.items():
        width = len(port["bits"])
        if width > 64:
            sys.exit(f"driver.py: port {name} is wider than 64 bits")
        if port["direction"] == "output":
            outputs.append(name)
        elif port["direction"] == "input":
            if name not in ("clk", "rst"):
                inputs.append((name, width))
        else:
            sys.exit(f"driver.py: port {name} is neither an input nor an output")

    print(RUNTIME)
    print(f"using Top = cxxrtl_design::{mangle(tops[0])};")
    print(f"static const size_t INPUTS = {len(inputs)};")
    print(f'static const char OUTPUT_NAMES[] = "{" ".join(outputs)}";\n')

    for fn, port in (("set_clock", "clk"), ("set_reset", "rst")):
        body = f"store(top.{mangle(port)}, on);" if port in ports else "(void)top; (void)on;"
        print(f"static void {fn}(Top &top, bool on) {{ {body} }}")

    print("\nstatic int find_input(const std::string &name) {")
    for i, (name, _) in enumerate(inputs):
        print(f'    if (name == "{name}") return {i};')
    print('    die("no such input: " + name);\n    return -1;\n}')

    print("\nstatic bool set_input(Top &top, int at, uint64_t x) {\n    switch (at) {")
    for i, (name, width) in enumerate(inputs):
        fits = "" if width == 64 else f"if (x >> {width}) return false; "
        print(f"    case {i}: {fits}store(top.{mangle(name)}, x); return true;")
    print("    }\n    (void)top; (void)x;\n    return false;\n}")

    print("\nstatic void print_outputs(Top &top) {")
    print("    std::cout")
    for i, name in enumerate(outputs):
        print(f"        << {chr(34) + ' ' + chr(34) + ' << ' if i else ''}load(top.{mangle(name)})")
    print('        << "\\n";\n    (void)top;\n}\n')
    print(MAIN, end="")


if __name__ == "__main__":
    main()
