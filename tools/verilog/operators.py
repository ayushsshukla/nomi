"""Works out the outputs of the `operators` sample in Python, for the inputs in a stimulus file.

Usage: operators.py STIMULUS.txt > expected.txt     (the format is described in cxxrtl.sh)

The rules come from the comments in pkg/nomi/ir.blood, not from the Verilog.
"""

import sys

WIDTHS = [1, 2, 7, 8, 33, 63, 64]
PATTERN = 0xA5A5_A5A5_A5A5_A5A5


def signed(x, w):
    return x - (1 << w) if x >> (w - 1) else x


def at_width(w, x, y, amount, sel):
    """The outputs for one width, in the order the sample declares them."""
    mask = (1 << w) - 1
    k = PATTERN & mask
    sx, sy, sk = signed(x, w), signed(y, w), signed(k, w)

    def shl(a, n):
        return 0 if n >= w else (a << n) & mask

    def shru(a, n):
        return 0 if n >= w else a >> n

    def shrs(a, n):
        return (a >> min(n, w)) & mask

    out = {
        "not": x ^ mask, "neg": (1 << w) - x & mask, "all": int(x == mask), "any": int(x != 0),
        "parity": bin(x).count("1") % 2,
        "and": x & y, "or": x | y, "xor": x ^ y,
        "add": (x + y) % (1 << w), "sub": (x - y) % (1 << w), "mul": (x * y) % (1 << w),
        "eq": int(x == y), "ne": int(x != y),
        "ltu": int(x < y), "lts": int(sx < sy), "geu": int(x >= y), "ges": int(sx >= sy),
        "shl": shl(x, y), "shru": shru(x, y), "shrs": shrs(sx, y),
        "shl3": shl(x, amount), "shru3": shru(x, amount), "shrs3": shrs(sx, amount),
        "mux": x if sel else y, "top": x >> (w - 1), "low": x & 1, "whole": x,
        "mid": x >> (w // 2), "mid_k": k >> (w // 2),
        "lts_k": int(sx < sk), "shrs_k": shrs(sk, amount),
        "neg_k": -k % (1 << w), "sub_k": (k - x) % (1 << w),
    }
    if w <= 32:
        out["concat"] = x << w | y
        out["concat_k"] = k << w | x
    if w < 64:
        out["zext"] = x
        out["sext"] = sx % (1 << 64)
        out["sext_k"] = sk % (1 << 64)
        out["zext1"] = x
        out["sext1"] = sx % (1 << (w + 1))
    return {f"{name}_{w}": value for name, value in out.items()}


class Storage:
    """The registers and memories of the sample."""

    def __init__(self):
        self.p, self.q, self.sum, self.still = 0x12, 0xFE, 3, 0x5A
        self.ram = [0x11, 0x22, 0, 0, 0]
        self.rom = [1, 0x1_FFFF_FFFF, 0x1_2345_6789]
        self.one = [0]
        self.full = [1, 2, 3, 4, 5, 6, 7, 8]

    def outputs(self, addr):
        def read(mem, at):
            return mem[at] if at < len(mem) else 0

        return {
            "p_out": self.p, "q": self.q, "sum": self.sum, "still": self.still,
            "ram_at": read(self.ram, addr), "rom_at": read(self.rom, addr & 3),
            "one_at": read(self.one, addr & 1),
            "full_at": read(self.full, addr),
        }

    def edge(self, sel, addr, data):
        self.p, self.q = self.q, self.p if sel else self.q
        if sel:
            self.sum = (self.sum + data) & 0xFF
            if addr < 5:
                self.ram[addr] = data
            if data & 1 == 0:
                self.one[0] = data >> 1 & 1
        if data & 1:
            self.full[addr] = data


def main():
    storage = Storage()
    with open(sys.argv[1]) as f:
        names = f.readline().split()
        for number, line in enumerate(f):
            given = dict(zip(names, (int(word, 16) for word in line.split())))
            amount, sel = given["amount"], given["sel"]
            want = {}
            for w in WIDTHS:
                want.update(at_width(w, given[f"x{w}"], given[f"y{w}"], amount, sel))
            want.update(storage.outputs(given["addr"]))
            storage.edge(sel, given["addr"], given["data"])
            if number == 0:
                print(*want)
            print(*(f"{value:x}" for value in want.values()))


if __name__ == "__main__":
    main()
