#!/usr/bin/env python3
"""Where does a challenger do worse than the incumbent, case by case?

The owner's rule for replacing a `see` model: the challenger must match the
incumbent on every case the incumbent passes. A higher total can hide a case the
incumbent handled and the challenger drops, so this lists those cases.

Decoding is deterministic and each seed is one image, so a one-item gap on a case
is one picture going the other way. It is listed apart as "one image apart" and
does not count as worse; only a gap of two items or more does.

Usage: dominance.py INCUMBENT CHALLENGER [CHALLENGER ...]   (model names as in report.json)
"""
import json
import sys
from pathlib import Path

GAP = 2


def compare(matrix, inc, ch):
    worse, better, close = [], [], []
    for cid, cell in matrix[inc].items():
        other = matrix[ch].get(cid)
        if other is None or other["n"] != cell["n"]:
            continue
        gap = other["pass"] - cell["pass"]
        label = f"{cid} {cell['pass']}/{cell['n']}->{other['pass']}/{other['n']}"
        if gap <= -GAP:
            worse.append(label)
        elif gap >= GAP:
            better.append(label)
        elif gap:
            close.append(label)
    return worse, better, close


def main():
    report = json.loads((Path(__file__).resolve().parent / "report.json").read_text())
    inc = sys.argv[1]
    for ch in sys.argv[2:]:
        worse, better, close = compare(report["matrix"], inc, ch)
        print(f"{ch} vs {inc}: worse on {len(worse)}, better on {len(better)} (gaps of {GAP}+ items)")
        print(f"  worse:  {', '.join(worse) or 'none'}")
        print(f"  better: {', '.join(better) or 'none'}")
        print(f"  one image apart, not counted: {', '.join(close) or 'none'}")


if __name__ == "__main__":
    main()
