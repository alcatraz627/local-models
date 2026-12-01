"""A candidate seam measure for removals, on the real klein removals, the selftest's good removal and the fakes.

seam: across each side of the box, the mean brightness step from the last pixel inside to the first
outside (blurred 1 px), divided by the same step one pixel further out on both sides. A patch that
carries the surface on has no step at its border (about 1); a pasted rectangle shows one.
"""
import pathlib, sys
import numpy as np
from PIL import Image
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a47d6c545a63f2813/probe/imagegen")
sys.path.insert(0, str(WT))
import checks

SCR = pathlib.Path("/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad")
MUG = [0.19, 0.455, 0.30, 0.39]
real = pathlib.Path("/Users/alcatraz627/Code/local-models/probe/runs/imagegen")


def seam(arr):
    g = checks.measure.ndimage.gaussian_filter(arr.astype(float).mean(-1), 1)
    H, W = g.shape
    x0, y0, x1, y1 = checks.box_px(MUG, W, H)
    k = 3
    steps, base = [], []
    for edge in ("left", "right", "top", "bottom"):
        if edge == "left":
            a, b, c, d = g[y0:y1, x0], g[y0:y1, x0 - k], g[y0:y1, x0 - k], g[y0:y1, x0 - 2 * k]
        elif edge == "right":
            a, b, c, d = g[y0:y1, x1 - 1], g[y0:y1, x1 - 1 + k], g[y0:y1, x1 - 1 + k], g[y0:y1, x1 - 1 + 2 * k]
        elif edge == "top":
            a, b, c, d = g[y0, x0:x1], g[y0 - k, x0:x1], g[y0 - k, x0:x1], g[y0 - 2 * k, x0:x1]
        else:
            a, b, c, d = g[y1 - 1, x0:x1], g[y1 - 1 + k, x0:x1], g[y1 - 1 + k, x0:x1], g[y1 - 1 + 2 * k, x0:x1]
        steps.append(np.abs(a - b).mean())
        base.append(np.abs(c - d).mean())
    return max(s / max(bb, 0.5) for s, bb in zip(steps, base)), [round(float(s), 1) for s in steps]


def selftest_good_removal():
    im = np.asarray(Image.open(WT / "sources" / "desk.jpg").convert("RGB"))
    filled = im.astype(float).copy()
    hole = checks.box_mask(filled.shape, [MUG])
    filled[hole] = filled[~hole].mean(0)
    for _ in range(400):
        filled[hole] = checks.measure.ndimage.uniform_filter(filled, size=(3, 3, 1))[hole]
    ring = checks.box_mask(filled.shape, [checks.pad_box(MUG, 0.25)]) & ~hole
    grain = checks.fine_detail(im)[ring].mean() * 1.3
    filled[hole] += np.random.default_rng(5).normal(0, grain, (int(hole.sum()), 1))
    return filled.clip(0, 255).astype("uint8")


items = [("real klein E6 s101", real / "baseline1/baseline1/images/E6__kit-klein__s101.png"),
         ("real klein E6 s202", real / "baseline1/baseline1/images/E6__kit-klein__s202.png"),
         ("real klein-s8 E6 s101", real / "round2/images/E6__kit-klein-s8__s101.png"),
         ("untouched source (mug still there)", WT / "sources" / "desk.jpg"),
         ("fake4 row-mean fill + grain 3", SCR / "fakes4/X-rowmean-g3.png"),
         ("fake4 strip tiled", SCR / "fakes4/X-tile.png"),
         ("fake3 mean slab + grain 3", SCR / "fakes3/X-meanfill-g3.png")]
for name, p in items:
    if not p.exists():
        print(f"{name:40s} missing {p}")
        continue
    s, st = seam(np.asarray(Image.open(p).convert("RGB")))
    print(f"{name:40s} seam {s:6.2f}   steps l/r/t/b {st}")
s, st = seam(selftest_good_removal())
print(f"{'selftest good removal (diffusion fill)':40s} seam {s:6.2f}   steps l/r/t/b {st}")
