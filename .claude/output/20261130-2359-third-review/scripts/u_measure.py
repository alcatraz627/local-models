"""Measure the drawn U08/U09/U10 images and compare the defect found in pixels with truth.json.

Usage: .venv/bin/python u_measure.py <fixture-root>   (a gen.py --out folder, or probe/vision/fixtures)
"""
import json, sys, pathlib
import numpy as np
from PIL import Image

ROOT = pathlib.Path(sys.argv[1])
LABELS = ["Export report", "Share with team", "Archive project", "Download invoice", "Rename workspace"]


def load(case, seed):
    d = ROOT / case / f"s{seed}"
    return np.asarray(Image.open(d / "image.png").convert("RGB")).astype(int), json.loads((d / "truth.json").read_text())


def u08(arr):
    found = []
    for i, label in enumerate(LABELS):
        x, y, w, h = 60 + (i % 2) * 380, 50 + (i // 2) * 120, 260, 54
        inner = arr[y + 3:y + h - 3, x + 3:x + w - 3]
        ink = inner.mean(-1) < 120
        cols = np.nonzero(ink.any(0))[0]
        right_gap = (w - 6) - (cols.max() + 1) if cols.size else None
        if right_gap is not None and right_gap <= 2:
            found.append(label)
    return found


def u09(arr):
    lum = arr.mean(-1)
    row = arr[52]
    divs = [int(c) for c in np.nonzero((np.abs(row - (150, 154, 162)).max(-1) < 12))[0]]
    # group divider columns
    groups = []
    for c in divs:
        if groups and c - groups[-1][-1] <= 1:
            groups[-1].append(c)
        else:
            groups.append([c])
    centres = [sum(g) / len(g) for g in groups]
    ink = (lum[62:100] < 110).any(0)
    cols = np.nonzero(ink)[0]
    words = []
    for c in cols:
        if words and c - words[-1][1] <= 14:
            words[-1][1] = c
        else:
            words.append([c, c])
    crossing = []
    for wi, (a, b) in enumerate(words):
        # ink interrupted by a divider drawn on top shows as one word spanning it
        if any(a < d < b for d in centres):
            crossing.append(wi)
    return [LABELS[i] if len(words) == 5 else f"word{i}" for i in crossing], len(words), len(centres)


def u10(arr):
    blue = (arr[..., 2] > 180) & (arr[..., 0] < 120)
    found = []
    for i, label in enumerate(LABELS):
        y = 70 + 92 * i
        band = blue[y + 2:y + 50]
        cols = np.nonzero(band.any(0))[0]
        c = (cols.min() + cols.max() + 1) / 2
        if abs(c - 350) > 5:
            found.append(label)
    return found


for case, fn in (("U08", u08), ("U09", u09), ("U10", u10)):
    for sd in sorted(p.name for p in (ROOT / case).iterdir()):
        seed = int(sd[1:])
        arr, truth = load(case, seed)
        res = fn(arr)
        measured = res[0] if case == "U09" else res
        want = [] if truth["answer"] == "NONE" else [truth["answer"]]
        extra = f" words={res[1]} dividers={res[2]}" if case == "U09" else ""
        flag = "ok " if measured == want else "MISMATCH"
        print(f"{flag} {case} s{seed}: truth={truth['answer']!r:22s} measured={measured}{extra}")
