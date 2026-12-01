"""E4: count light that is brighter than the day photo itself (after - before > 10 levels, blurred luminance),
in patches of at least 0.05% of the frame, on the real renders and on the fakes. The shipped rule counts pixels
brighter than the fitted curve, which a two-zone dimming satisfies with no light anywhere."""
import pathlib, sys
import numpy as np
from PIL import Image, ImageFilter
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a47d6c545a63f2813/probe/imagegen")
sys.path.insert(0, str(WT))
import checks

SCR = pathlib.Path("/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad")
root = pathlib.Path("/Users/alcatraz627/Code/local-models/probe/runs/imagegen")
src = str(WT / "sources" / "street.jpg")


def abs_lit(img):
    before, after, _ = checks.before_after(str(img), src)
    g = lambda im: np.asarray(im.convert("L").filter(ImageFilter.GaussianBlur(1.5))).astype(float)
    ga, gb = g(before), g(after)
    lit = gb - ga > 10
    lab, n = checks.measure.ndimage.label(lit)
    patches = int((np.bincount(lab.ravel())[1:] >= 0.0005 * lit.size).sum()) if n else 0
    return round(100 * lit.mean(), 2), patches


seen = set()
for img in sorted(root.rglob("E4__*.png")):
    if img.read_bytes() in seen:
        continue
    seen.add(img.read_bytes())
    print(f"real {str(img.relative_to(root)):52s} brighter-than-day {abs_lit(img)}")
for p in sorted((SCR / "fakes3").glob("N3-*.png")):
    print(f"fake {p.name:52s} brighter-than-day {abs_lit(p)}")
