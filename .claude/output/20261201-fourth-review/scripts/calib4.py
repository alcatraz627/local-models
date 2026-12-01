"""Candidate recolour measures, on every distinct real recolour render and on the fourth-round fakes.

coverage   share of the source object's pixels that are now the new colour family
leftover   share of the source object's pixels still in the old colour family
detail_r   spatial correlation of the fine-detail maps (source vs result) inside the object's core,
           after a sigma-2 blur, so grain added anywhere does not count as the source's own detail
"""
import pathlib, sys
import numpy as np
from PIL import Image
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a47d6c545a63f2813/probe/imagegen")
sys.path.insert(0, str(WT))
import checks, run as harness

SCR = pathlib.Path("/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad")
RD = SCR / "rd4"
spec = harness.load_spec()
root = pathlib.Path("/Users/alcatraz627/Code/local-models/probe/runs/imagegen")


def measure(img, tid):
    task = spec["by_id"][tid]
    p = next(c for c in task["checks"] if c["type"] == "recolour")
    src = str(harness.source_file(spec, task["sources"][0], RD))
    before, after, _ = checks.before_after(str(img), src)
    a, b = np.asarray(before), np.asarray(after)
    inside = checks.box_mask(a.shape, [p["box"]])
    old = checks.family_mask(a, p["was"]) & inside
    it = max(1, int(0.01 * min(a.shape[:2])))
    core = checks.measure.ndimage.binary_erosion(old, iterations=it + 3)
    cov = float((checks.family_mask(b, p["now"]) & old).sum() / old.sum())
    left = float((checks.family_mask(b, p["was"]) & old).sum() / old.sum())
    g = lambda x: checks.measure.ndimage.gaussian_filter(checks.fine_detail(x), 2)
    fa, fb = g(a)[core], g(b)[core]
    dr = float(np.corrcoef(fa, fb)[0, 1])
    # what the object's pixels that are not the new colour became: grey (unsaturated but lit) or dark
    _, sat, val = checks.hue_sat_val(b)
    greyish = float(((sat <= checks.MIN_SAT) & (val > checks.MIN_VAL) & old).sum() / old.sum())
    return cov, left, dr, greyish


rows = []
seen = set()
for img in sorted(root.rglob("*.png")):
    tid = img.name.split("__")[0]
    if tid not in ("E1", "E2", "E3", "R1", "E7"):
        continue
    h = img.read_bytes()
    if h in seen:
        continue
    seen.add(h)
    rows.append(("real " + img.name, *measure(img, tid)))
for name in ("P-full", "P-left60-blue-rest-grey", "P-top55-blue-bottom-grey", "P-red-handle",
             "B-blur8-grain6", "B-blur8-grain10", "B-blur12-grain10", "C-poster4", "C-poster5", "C-poster6"):
    rows.append(("fake " + name, *measure(SCR / "fakes4" / f"{name}.png", "E2")))
for name in ("R-faint-E2-0.15", "R-poster3", "R-blur4", "R-blur8"):
    p = SCR / "fakes3" / f"{name}.png"
    if p.exists():
        rows.append(("r3 fake " + name, *measure(p, "E2")))
print(f"{'image':52s} {'coverage':>9s} {'leftover':>9s} {'detail_r':>9s} {'grey':>9s}")
for n, c, l, d, g in rows:
    print(f"{n:52s} {c:9.3f} {l:9.3f} {d:9.3f} {g:9.3f}")
