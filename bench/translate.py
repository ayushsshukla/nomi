#!/usr/bin/env python3
"""Turns nomi's JSON netlist of the core into the same circuit for other tools.

    bench/translate.py core.json FOLDER

Writes `folded.v`, `core_pyrtl.py` and `core_amaranth.py`. These are mechanical translations, signal
by signal, and not code that a person would write. Two things are done in the other tools' favour:

- Logic that only feeds nomi's checks is left out. nomi's own simulator does compute it.
- A value that is used once is written into the expression that uses it. nomi's Verilog gives every
  value its own wire, which Icarus Verilog runs more slowly.
"""
import collections
import json
import pathlib
import re
import sys

OPERANDS = ("a", "b", "sel", "yes", "no", "addr", "next", "en")
VERILOG = dict(zip("and or xor add sub mul eq ne ltu geu shl shru".split(),
                   "& | ^ + - * == != < >= << >>".split()))
PYTHON = dict(zip("and or xor eq ne ltu geu".split(), "& | ^ == != < >=".split()))


class Core:
    """The signals that can reach an output, operands first, and how often each is used."""

    def __init__(self, text):
        doc = json.loads(text)
        self.signals = {s["name"]: s for s in doc["signals"]}
        self.outputs = doc["outputs"]
        self.mem, = doc["memories"]
        self.uses = collections.Counter()
        self.order, self.regs = [], []
        write = self.mem["write"]
        roots = [o["signal"] for o in self.outputs]
        reads_memory = False
        seen = set()
        while roots:
            for name in self._visit(roots.pop(), seen):
                signal = self.signals[name]
                if signal["op"] == "reg":
                    self.regs.append(signal)
                    roots += [signal[k] for k in ("next", "en") if signal.get(k)]
                elif signal["op"] == "read" and not reads_memory:
                    reads_memory = True
                    roots += write.values()
        for signal in self.regs + [self.signals[n] for n in self.order]:
            self.uses.update(signal[k] for k in OPERANDS if isinstance(signal.get(k), str))
        self.uses.update(write.values())
        self.uses.update(o["signal"] for o in self.outputs)

    def _visit(self, root, seen):
        """Everything that `root` needs in the same cycle, operands first."""
        found, stack = [], [(root, False)]
        while stack:
            name, ready = stack.pop()
            signal = self.signals[name]
            if ready:
                found.append(name)
                if signal["op"] not in ("reg", "input", "const"):
                    self.order.append(name)
            elif name not in seen:
                seen.add(name)
                stack.append((name, True))
                if signal["op"] != "reg":
                    stack += [(signal[k], False) for k in OPERANDS if isinstance(signal.get(k), str)]
        return found

    def width(self, name):
        return self.signals[name]["width"]

    def inputs(self):
        return [s for s in self.signals.values() if s["op"] == "input"]


def number(value):
    return int(value, 0) if isinstance(value, str) else value


def ident(name):
    return "n_" + re.sub(r"\W", "_", name)


def verilog(core):
    # Verilog can only select bits of a name, and signs and carries depend on the surroundings.
    named = {core.signals[n]["a"] for n in core.order if core.signals[n]["op"] in ("slice", "sext")}
    named |= {n for n in core.order if core.uses[n] > 1 or core.signals[n]["op"] in ("shrs", "lts", "add", "sub")}

    def literal(value, width):
        return f"{width}'h{number(value):x}"

    def ref(name):
        s = core.signals[name]
        if s["op"] == "const":
            return literal(s["value"], s["width"])
        if s["op"] in ("input", "reg") or name in named:
            return ident(name)
        return f"({expr(s)})"

    def expr(s):
        op, a, b = s["op"], s.get("a"), s.get("b")
        if op in VERILOG:
            return f"{ref(a)} {VERILOG[op]} {ref(b)}"
        if op == "lts":
            return f"$signed({ref(a)}) < $signed({ref(b)})"
        if op == "shrs":
            return f"$signed({ref(a)}) >>> {ref(b)}"
        if op == "not":
            return f"~{ref(a)}"
        if op == "or_all":
            return f"|{ref(a)}"
        if op == "concat":
            return f"{{{ref(a)}, {ref(b)}}}"
        if op == "mux":
            return f"{ref(s['sel'])} ? {ref(s['yes'])} : {ref(s['no'])}"
        if op == "read":
            return f"mem[{ref(s['addr'])}]"
        if op == "slice":
            return ident(a) if core.width(a) == 1 else f"{ident(a)}[{s['hi']}:{s['lo']}]"
        top = core.width(a) - 1
        gap = s["width"] - top - 1
        if op == "zext":
            return f"{{{literal(0, gap)}, {ref(a)}}}"
        if op == "sext":
            return f"{{{{{gap}{{{ident(a)}[{top}]}}}}, {ident(a)}}}"
        raise ValueError(op)

    out = ["// Made by bench/translate.py from nomi's netlist.", "module nomi_rv32i ("]
    ports = ["input wire clk", "input wire rst"]
    ports += [f"input wire [{s['width'] - 1}:0] {s['name']}" for s in core.inputs()]
    ports += [f"output wire [{core.width(o['signal']) - 1}:0] {o['name']}" for o in core.outputs]
    out += [",\n".join(f"  {p}" for p in ports), ");"]
    out += [f"  wire [{s['width'] - 1}:0] {ident(s['name'])} = {s['name']};" for s in core.inputs()]
    out += [f"  reg [{s['width'] - 1}:0] {ident(s['name'])};" for s in core.regs]
    out += [f"  reg [{core.mem['width'] - 1}:0] mem [0:{core.mem['depth'] - 1}];", "  integer i;",
            f"  initial for (i = 0; i < {core.mem['depth']}; i = i + 1) mem[i] = 0;"]
    out += [f"  wire [{core.width(n) - 1}:0] {ident(n)} = {expr(core.signals[n])};" for n in core.order if n in named]
    write = core.mem["write"]
    out += ["  always @(posedge clk)", "    if (rst) begin"]
    out += [f"      {ident(s['name'])} <= {literal(s.get('reset', 0), s['width'])};" for s in core.regs]
    out += ["    end else begin"]
    for s in core.regs:
        when = f"if ({ref(s['en'])}) " if s.get("en") else ""
        out.append(f"      {when}{ident(s['name'])} <= {ref(s['next'])};")
    out += [f"      if ({ref(write['en'])}) mem[{ref(write['addr'])}] <= {ref(write['data'])};", "    end"]
    out += [f"  assign {o['name']} = {ref(o['signal'])};" for o in core.outputs]
    return "\n".join(out + ["endmodule", ""])


def pyrtl(core):
    """One Python variable for each value. PyRTL makes the wires itself."""

    def expr(s):
        op, w = s["op"], s["width"]
        a, b = (ident(s[k]) if k in s else None for k in "ab")
        if op in PYTHON:
            return f"{a} {PYTHON[op]} {b}"
        if op in ("add", "sub"):
            return f"({a} {VERILOG[op]} {b})[:{w}]"
        if op == "slice":
            return f"{a}[{s['lo']}:{s['hi'] + 1}]"
        if op == "mux":
            return f"pyrtl.select({ident(s['sel'])}, {ident(s['yes'])}, {ident(s['no'])})"
        call = {
            "not": f"~{a}", "or_all": f"pyrtl.or_all_bits({a})", "concat": f"pyrtl.concat({a}, {b})",
            "zext": f"{a}.zero_extended({w})", "sext": f"{a}.sign_extended({w})",
            "lts": f"pyrtl.signed_lt({a}, {b})", "shl": f"pyrtl.shift_left_logical({a}, {b})",
            "shru": f"pyrtl.shift_right_logical({a}, {b})", "shrs": f"pyrtl.shift_right_arithmetic({a}, {b})",
        }
        return f"mem[{ident(s['addr'])}]" if op == "read" else call[op]

    write = core.mem["write"]
    used = {n for n in core.uses if core.signals[n]["op"] == "const"}
    out = ['"""Made by bench/translate.py from nomi\'s netlist."""', "import pyrtl", "", "",
           "def core(rst, mem_ready, mem_rdata):"]
    out += [f"    {ident(s['name'])} = {s['name']}" for s in core.inputs()]
    out += [f"    {ident(n)} = pyrtl.Const({number(core.signals[n]['value'])}, {core.width(n)})" for n in sorted(used)]
    out += [f"    {ident(s['name'])} = pyrtl.Register({s['width']}, '{s['name']}', "
            f"reset_value={number(s.get('reset', 0))})" for s in core.regs]
    out += [f"    mem = pyrtl.MemBlock({core.mem['width']}, 5, '{core.mem['name']}', asynchronous=True)"]
    out += [f"    {ident(n)} = {expr(core.signals[n])}" for n in core.order]
    for s in core.regs:
        reg, value = ident(s["name"]), ident(s["next"])
        if s.get("en"):
            value = f"pyrtl.select({ident(s['en'])}, {value}, {reg})"
        out.append(f"    {reg}.next <<= pyrtl.select(rst, {number(s.get('reset', 0))}, {value})")
    out += [f"    mem[{ident(write['addr'])}] <<= pyrtl.MemBlock.EnabledWrite("
            f"{ident(write['data'])}, {ident(write['en'])} & ~rst)"]
    out += ["    return {" + ", ".join(f"'{o['name']}': {ident(o['signal'])}" for o in core.outputs) + "}"]
    return "\n".join(out) + "\n"


def amaranth(core):
    """A signal for each value used more than once, and one expression for the rest.

    With `split`, each of those signals gets a submodule. Amaranth's simulator runs all the logic of
    a module again when any of its inputs changes, so this is the faster shape for it.
    """
    named = {n for n in core.order if core.uses[n] > 1}

    def ref(name):
        s = core.signals[name]
        if s["op"] == "const":
            return f"C({number(s['value'])}, {s['width']})"
        if s["op"] in ("input", "reg", "read") or name in named:
            return ident(name)
        return f"({expr(s)})"

    def expr(s):
        op, w = s["op"], s["width"]
        a, b = (ref(s[k]) if k in s else None for k in "ab")
        if op in PYTHON:
            return f"{a} {PYTHON[op]} {b}"
        if op in ("add", "sub"):
            return f"({a} {VERILOG[op]} {b})[:{w}]"
        if op == "slice":
            return f"{a}[{s['lo']}:{s['hi'] + 1}]"
        if op == "mux":
            return f"Mux({ref(s['sel'])}, {ref(s['yes'])}, {ref(s['no'])})"
        return {
            "not": f"~{a}", "or_all": f"{a}.any()", "concat": f"Cat({b}, {a})", "zext": f"Cat({a}, C(0, 32))[:{w}]",
            "sext": f"Cat({a}, {a}[-1].replicate(32))[:{w}]", "lts": f"{a}.as_signed() < {b}.as_signed()",
            "shl": f"({a} << {b})[:{w}]", "shru": f"{a} >> {b}", "shrs": f"({a}.as_signed() >> {b})[:{w}]",
        }[op]

    write = core.mem["write"]
    reads = [core.signals[n] for n in core.order if core.signals[n]["op"] == "read"]
    out = ['"""Made by bench/translate.py from nomi\'s netlist."""', "from amaranth.hdl import *",
           "from amaranth.lib import memory, wiring", "from amaranth.lib.wiring import In, Out", "", "",
           "class Core(wiring.Component):"]
    out += [f"    {s['name']}: In({s['width']})" for s in core.inputs()]
    out += [f"    {o['name']}: Out({core.width(o['signal'])})" for o in core.outputs]
    out += ["", "    def __init__(self, split=False):", "        self.split = split", "        super().__init__()", "",
            "    def elaborate(self, platform):", "        m = Module()", "",
            "        def drive(target, value):", "            if self.split:", "                part = Module()",
            "                part.d.comb += target.eq(value)", "                m.submodules += part",
            "            else:", "                m.d.comb += target.eq(value)", ""]
    out += [f"        {ident(s['name'])} = self.{s['name']}" for s in core.inputs()]
    out += [f"        {ident(s['name'])} = Signal({s['width']}, name='{s['name']}', "
            f"init={number(s.get('reset', 0))})" for s in core.regs]
    out += [f"        m.submodules.mem = mem = memory.Memory(shape={core.mem['width']}, depth={core.mem['depth']}, init=[])",
            "        write = mem.write_port()"]
    for s in reads:
        out.append(f"        read_{ident(s['name'])} = mem.read_port(domain='comb')")
        out.append(f"        {ident(s['name'])} = read_{ident(s['name'])}.data")
    for n in core.order:
        s = core.signals[n]
        if s["op"] == "read":
            out.append(f"        drive(read_{ident(n)}.addr, {ref(s['addr'])})")
        elif n in named:
            out.append(f"        {ident(n)} = Signal({s['width']})")
            out.append(f"        drive({ident(n)}, {expr(s)})")
    out += [f"        drive(write.{port}, {ref(write[name])})" for port, name in
            (("addr", "addr"), ("data", "data"), ("en", "en"))]
    for s in core.regs:
        if s.get("en"):
            out.append(f"        with m.If({ref(s['en'])}):")
            out.append(f"            m.d.sync += {ident(s['name'])}.eq({ref(s['next'])})")
        else:
            out.append(f"        m.d.sync += {ident(s['name'])}.eq({ref(s['next'])})")
    out += [f"        drive(self.{o['name']}, {ref(o['signal'])})" for o in core.outputs]
    return "\n".join(out + ["        return m", ""])


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    core = Core(pathlib.Path(sys.argv[1]).read_text())
    folder = pathlib.Path(sys.argv[2])
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "folded.v").write_text(verilog(core))
    (folder / "core_pyrtl.py").write_text(pyrtl(core))
    (folder / "core_amaranth.py").write_text(amaranth(core))


if __name__ == "__main__":
    main()
