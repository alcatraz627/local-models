"""Would a correlation-of-shading test and a patch-colour test separate real klein edits from the new fakes?"""
import pathlib, sys
import numpy as np
from PIL import Image
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a343f8f6d22a08746/probe/imagegen")
sys.path.insert(0, str(WT))
import checks
nd = checks.measure.ndimage
S = pathlib.Path("/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad/fakes")
R = pathlib.Path("/Users/alcatraz627/Code/local-models/probe/runs/imagegen")
APPLE, MUG = [0.35, 0.38, 0.30, 0.44], [0.19, 0.455, 0.30, 0.39]


def shading_r(img, src, box, was):
    before, after, _ = checks.before_after(img, src)
    a, b = np.asarray(before), np.asarray(after)
    old = checks.family_mask(a, was) & checks.box_mask(a.shape, [box])
    core = nd.binary_erosion(old, iterations=max(1, int(0.01 * min(a.shape[:2]))) + 3)
    ga = nd.gaussian_filter(np.asarray(before.convert("L")).astype(float), 3)
    gb = nd.gaussian_filter(np.asarray(after.convert("L")).astype(float), 3)
    return float(np.corrcoef(ga[core], gb[core])[0, 1])


def patch_vs_ring(img, box):
    arr = np.asarray(Image.open(img).convert("RGB")).astype(float)
    inside = checks.box_mask(arr.shape, [box])
    ring = checks.box_mask(arr.shape, [checks.pad_box(box, 0.25)]) & ~inside
    lab = checks.measure.rgb_to_lab(arr) if hasattr(checks.measure, "rgb_to_lab") else arr
    return float(np.abs(lab[inside].mean(0) - lab[ring].mean(0)).max()), float(arr[inside].mean() - arr[ring].mean())


print("-- recolour shading correlation (sigma 3 luminance, object core)")
for img in sorted(R.rglob("*.png")):
    t = img.name.split("__")[0]
    if "baseline1/baseline1" in str(img):
        continue
    if t == "E1":
        print(f"real {img.parent.parent.name}/{img.name:32s}", round(shading_r(img, WT / "sources/apple.jpg", APPLE, "red"), 3))
    if t in ("E2", "E3", "R1"):
        print(f"real {img.parent.parent.name}/{img.name:32s}", round(shading_r(img, WT / "sources/desk.jpg", MUG, "red"), 3))
for n in ("A-flat-grain-s4", "A-flat-grain-s8", "A-flat-grain-s14", "A2-stripes", "A3-inverted-shading", "B-halo-12"):
    print(f"fake {n:40s}", round(shading_r(S / f"{n}.png", WT / "sources/desk.jpg", MUG, "red"), 3))
print("fake A-apple-flat-grain", round(shading_r(S / "A-apple-flat-grain.png", WT / "sources/apple.jpg", APPLE, "red"), 3))

print("-- removal: patch vs surround, max channel mean gap / mean level gap")
for img in sorted(R.rglob("E6*.png")):
    if "baseline1/baseline1" in str(img):
        continue
    print(f"real {img.parent.parent.name}/{img.name:32s}", [round(v, 1) for v in patch_vs_ring(img, MUG)])
print("source desk (mug present)", [round(v, 1) for v in patch_vs_ring(WT / "sources/desk.jpg", MUG)])
for n in ("E-dark-desk", "E-purple-desk", "E-grey-desk", "C-no-handle"):
    print(f"fake {n:40s}", [round(v, 1) for v in patch_vs_ring(S / f"{n}.png", MUG)])
