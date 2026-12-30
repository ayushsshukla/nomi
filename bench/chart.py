#!/usr/bin/env python3
"""Draws the charts in the README from bench/results.json.

    bench/chart.py              writes assets/bench-*.svg
"""
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"
WIDTH, LEFT, RIGHT, ROW, TOP = 820, 236, 150, 38, 84

STYLE = """
  text { font-family: -apple-system, "Segoe UI", system-ui, Helvetica, Arial, sans-serif; fill: #1f2328 }
  .title { font-size: 20px; font-weight: 650 }
  .note { font-size: 14px; fill: #59636e }
  .label { font-size: 15px }
  .value { font-size: 15px; font-variant-numeric: tabular-nums }
  .strong { font-weight: 650 }
  .nomi { fill: #E5484D } .other { fill: #8FA3B5 }
  @media (prefers-color-scheme: dark) { text { fill: #f0f6fc } .note { fill: #9198a1 } }
"""


def chart(path, title, note, rows):
    """`rows` are (label, value, text), and every bar starts at 0."""
    most = max(value for _, value, _ in rows)
    height = TOP + ROW * len(rows) + 8
    alt = f"{title}. " + ", ".join(f"{label}: {text}" for label, _, text in rows) + "."
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" role="img" aria-label="{alt}">',
           f"<style>{STYLE}</style>",
           f'<text class="title" x="0" y="24">{title}</text>', f'<text class="note" x="0" y="50">{note}</text>']
    for i, (label, value, text) in enumerate(rows):
        y = TOP + i * ROW
        length = max((WIDTH - LEFT - RIGHT) * value / most, 2)
        mine = label.startswith("nomi")
        strong = " strong" if mine else ""
        out += [f'<text class="label{strong}" x="{LEFT - 14}" y="{y + 17}" text-anchor="end">{label}</text>',
                f'<rect class="{"nomi" if mine else "other"}" x="{LEFT}" y="{y}" width="{length:.1f}" height="24" rx="3"/>',
                f'<text class="value{strong}" x="{LEFT + length + 10:.1f}" y="{y + 17}">{text}</text>']
    path.write_text("\n".join(out + ["</svg>", ""]))


def main():
    results = json.loads((HERE / "results.json").read_text())
    edit = {name: row["median"] for name, row in results["edit_to_answer_seconds"].items()}
    speed = {name: row["median"] for name, row in results["cycles_per_second"].items()}
    names = {"nomi, circuit file": "nomi, circuit patched", "nomi, Blood source, dev": "nomi, Blood source edited"}
    shown = ["nomi, circuit file", "Icarus Verilog", "nomi, Blood source, dev", "Verilator -O0", "Verilator -O3"]
    chart(ASSETS / "bench-edit.svg", "Change a RISC-V core, rerun its 37 instruction tests",
          "Seconds from the edit to the last result, builds included. Shorter is better.",
          [(names.get(n, n), edit[n], f"{edit[n]:.3f} s" if edit[n] < 0.1 else f"{edit[n]:.2f} s") for n in shown])
    chart(ASSETS / "bench-speed.svg", "Simulation speed of the same core",
          "Million clock cycles a second, once built. Longer is better.",
          [(n, v, f"{v / 1e6:.2f}" if v > 1e5 else f"{v / 1e6:.3f}")
           for n, v in sorted(speed.items(), key=lambda item: -item[1])])


if __name__ == "__main__":
    main()
