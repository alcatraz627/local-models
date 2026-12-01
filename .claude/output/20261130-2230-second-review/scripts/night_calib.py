"""Night edits: does registration + 'lit beyond the curve' + blob count separate klein from the passing fakes?"""
import pathlib, sys
import numpy as np
from PIL import Image, ImageFilter
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a343f8f6d22a08746/probe/imagegen")
sys.path.insert(0, str(WT))
import checks
nd = checks.measure.ndimage
S = pathlib.Path("/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad/fakes")
R = pathlib.Path("/Users/alcatraz627/Code/local-models/probe/runs/imagegen")
src = WT / "sources/street.jpg"


def shift(a, b):
    fa, fb = np.fft.fft2(a - a.mean()), np.fft.fft2(b - b.mean())
    r = np.abs(np.fft.ifft2(fa * np.conj(fb) / (np.abs(fa * np.conj(fb)) + 1e-9)))
    dy, dx = np.unravel_index(r.argmax(), r.shape)
    h, w = a.shape
    return (dy if dy < h // 2 else dy - h), (dx if dx < w // 2 else dx - w)


def measure(img):
    before, after, _ = checks.before_after(img, src)
    ga = np.asarray(before.convert("L").filter(ImageFilter.GaussianBlur(1.5))).astype(int)
    gb = np.asarray(after.convert("L").filter(ImageFilter.GaussianBlur(1.5))).astype(int)
    level = ga // 8
    curve = np.zeros(32)
    for k in np.unique(level):
        curve[k] = np.median(gb[level == k])
    res = gb - curve[level]
    lit = res > 25
    lab, n = nd.label(lit)
    big = int((np.bincount(lab.ravel())[1:] >= 0.0005 * lit.size).sum()) if n else 0
    return shift(ga.astype(float), gb.astype(float)), round(100 * lit.mean(), 2), round(100 * (res < -25).mean(), 2), big


for img in sorted(R.rglob("E4*.png")):
    if "baseline1/baseline1" in str(img):
        continue
    print(f"real {img.parent.parent.name}/{img.name:30s} shift/lit%/dark%/lit blobs", measure(img))
for n in ("D-dim-shift4", "D-dim-shift8", "D-dim-shift16", "D-dim-halftint", "D-dim-onerect"):
    print(f"fake {n:40s}", measure(S / f"{n}.png"))
