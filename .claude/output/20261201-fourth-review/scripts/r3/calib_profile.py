"""Removal (E6): does the filled box carry on the scene's rows? Correlate the box's per-row mean luminance with the
per-row mean of the strip just left of the box (wall above, desk below), on real renders and on fakes."""
import pathlib, sys
import numpy as np
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a47d6c545a63f2813/probe/imagegen")
sys.path.insert(0, str(WT))
import checks

SCR = pathlib.Path("/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad")
root = pathlib.Path("/Users/alcatraz627/Code/local-models/probe/runs/imagegen")
MUG = [0.19, 0.455, 0.30, 0.39]


def profile(img):
    arr = checks.load_rgb(str(img)).astype(float).mean(-1)
    H, W = arr.shape
    x0, y0, x1, y1 = checks.box_px(MUG, W, H)
    pad = max(8, int(0.25 * (x1 - x0)))
    inside = arr[y0:y1, x0:x1].mean(1)
    left = arr[y0:y1, max(0, x0 - pad):x0].mean(1)
    r = np.corrcoef(inside, left)[0, 1] if inside.std() > 1e-6 else 0.0
    return r, inside.std(), left.std()


seen = set()
for img in sorted(root.rglob("E6__*.png")):
    if img.read_bytes() in seen:
        continue
    seen.add(img.read_bytes())
    r, si, sl = profile(img)
    print(f"real {str(img.relative_to(root)):54s} row-profile r {r:.3f}  rows std inside {si:.1f} left {sl:.1f}")
r, si, sl = profile(WT / "sources" / "desk.jpg")
print(f"source with the mug still there{'':24s} row-profile r {r:.3f}  rows std inside {si:.1f} left {sl:.1f}")
for name in ("X-meanfill-g3", "X-split-0.15", "X-split-0.85"):
    r, si, sl = profile(SCR / "fakes3" / f"{name}.png")
    print(f"fake {name:54s} row-profile r {r:.3f}  rows std inside {si:.1f} left {sl:.1f}")
