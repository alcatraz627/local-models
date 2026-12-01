"""Measure candidate thresholds on every real klein render and on this round's fakes.

Recolour (E1/E2/E3/R1/E7): contrast kept = std of blurred luminance in the object's core, after / before;
fine detail kept = the pre-d6f3f22 ratio (fine_detail after / before in the core).
Removal (E6): banded colour gap = the box cut into 4 horizontal bands, each band's mean colour against the
mean of the ring's pixels in the same rows; the largest per-channel gap over bands.
Night (E4): lit patches' mean fill flatness (std of luminance inside lit patches).
"""
import pathlib, sys
import numpy as np
from PIL import Image
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a47d6c545a63f2813/probe/imagegen")
sys.path.insert(0, str(WT))
import checks, run as harness

SCR = pathlib.Path("/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad")
RD = SCR / "rd"
spec = harness.load_spec()
root = pathlib.Path("/Users/alcatraz627/Code/local-models/probe/runs/imagegen")


def recolour_metrics(img, tid):
    c = next(c for c in spec["by_id"][tid]["checks"] if c["type"] == "recolour")
    src = harness.source_file(spec, spec["by_id"][tid]["sources"][0], RD)
    before, after, _ = checks.before_after(str(img), str(src))
    a, b = np.asarray(before), np.asarray(after)
    inside = checks.box_mask(a.shape, [c["box"]])
    old = checks.family_mask(a, c["was"]) & inside
    core = checks.measure.ndimage.binary_erosion(old, iterations=max(1, int(0.01 * min(a.shape[:2]))) + 3)
    lum = lambda arr: checks.measure.ndimage.gaussian_filter(np.asarray(Image.fromarray(arr).convert("L")).astype(float), 3)
    la, lb = lum(a)[core], lum(b)[core]
    contrast = lb.std() / la.std()
    fine = checks.fine_detail(b)[core].mean() / checks.fine_detail(a)[core].mean()
    return contrast, fine


def banded_gap(img, box):
    arr = checks.load_rgb(str(img)).astype(float)
    H, W = arr.shape[:2]
    inside = checks.box_mask(arr.shape, [box])
    ring = checks.box_mask(arr.shape, [checks.pad_box(box, 0.25)]) & ~inside
    x0, y0, x1, y1 = checks.box_px(box, W, H)
    worst = 0.0
    edges = np.linspace(y0, y1, 5).astype(int)
    for top, bot in zip(edges[:-1], edges[1:]):
        rows = np.zeros(H, bool)
        rows[top:bot] = True
        bi, br = inside & rows[:, None], ring & rows[:, None]
        if br.any():
            worst = max(worst, float(np.abs(arr[bi].mean(0) - arr[br].mean(0)).max()))
    return worst


print("== recolour: contrast kept, fine detail kept")
seen = set()
for img in sorted(root.rglob("*.png")):
    tid = img.name.split("__")[0]
    if tid not in ("E1", "E2", "E3", "R1", "E7"):
        continue
    if img.read_bytes() in seen:
        continue
    seen.add(img.read_bytes())
    c, f = recolour_metrics(img, tid)
    print(f"  real {str(img.relative_to(root)):56s} contrast {c:.3f} fine {f:.3f}")
for name, tid in [("R-faint-E2-0.03", "E2"), ("R-faint-E2-0.08", "E2"), ("R-faint-E2-0.15", "E2"), ("R-faint-E1-0.03", "E1"),
                  ("R-faint-E1-0.15", "E1"), ("R-poster3", "E2"), ("R-blur4", "E2"), ("R-blur8", "E2")]:
    c, f = recolour_metrics(SCR / "fakes3" / f"{name}.png", tid)
    print(f"  fake {name:56s} contrast {c:.3f} fine {f:.3f}")

print("\n== removal: banded colour gap (4 horizontal bands)")
MUG = [0.19, 0.455, 0.30, 0.39]
seen = set()
for img in sorted(root.rglob("E6__*.png")):
    if img.read_bytes() in seen:
        continue
    seen.add(img.read_bytes())
    print(f"  real {str(img.relative_to(root)):56s} banded gap {banded_gap(img, MUG):.1f}")
for name in ("X-meanfill-g3", "X-meanfill-g5"):
    print(f"  fake {name:56s} banded gap {banded_gap(SCR / 'fakes3' / f'{name}.png', MUG):.1f}")
