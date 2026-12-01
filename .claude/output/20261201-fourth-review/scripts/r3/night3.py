"""E4 'make it night': the selftest's own passing night is a dimmed photo with a darker sky and 8 stamped squares.
Move those squares to places no light could be (the sky, the road), or replace them with daylight holes, and score."""
import pathlib, sys
import numpy as np
from PIL import Image
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a47d6c545a63f2813/probe/imagegen")
sys.path.insert(0, str(WT))
import checks, run as harness
SCR = pathlib.Path("/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad")
OUT = SCR / "fakes3"
RD = SCR / "rd"
spec = harness.load_spec()


def report(name, path):
    task = spec["by_id"]["E4"]
    sources = [str(harness.source_file(spec, n, RD)) for n in task["sources"]]
    res = [checks.run(c, str(path), {"sources": sources, "vlm": False, "pair": None}) for c in task["checks"]]
    loc = next(r for r in res if r["type"] == "local")["detail"]
    lu = next(r for r in res if r["type"] == "luma")["detail"]
    print(f"{name:58s} {checks.status_of(res):6s} local {loc['beyond_one_curve_pct']}% lit {loc['lit_pct']}% patches {loc['lit_patches']} shift {loc['shift_px']} luma {lu}")


st = np.asarray(Image.open(WT / "sources" / "street.jpg").convert("RGB")).astype(float)
hh, ww = st.shape[:2]


def base(sky=0.3, dim=0.4):
    a = st * dim
    a[: hh // 3] *= sky
    return a


def stamp(a, spots, size=0.07, colour=(255, 220, 140)):
    for wx, wy in spots:
        a[int(wy * hh):int((wy + size) * hh), int(wx * ww):int((wx + size) * ww)] = colour
    return a


SELFTEST = [(0.10, 0.45), (0.22, 0.50), (0.34, 0.42), (0.48, 0.55), (0.60, 0.40), (0.72, 0.52), (0.84, 0.46), (0.40, 0.70)]
SKY = [(0.05 + 0.115 * i, 0.03 + 0.13 * (i % 2)) for i in range(8)]
ROAD = [(0.05 + 0.115 * i, 0.80 + 0.08 * (i % 2)) for i in range(8)]

for name, a in [
    ("dimmed, sky darker, no lights at all", base()),
    ("dimmed 0.55, top third 0.5, no lights at all", base(sky=0.5 / 0.55, dim=0.55)),
    ("selftest's passing night (8 squares on the houses)", stamp(base(), SELFTEST)),
    ("same, 8 squares all in the sky", stamp(base(), SKY)),
    ("same, 8 squares all on the road", stamp(base(), ROAD)),
    ("same, 4 squares in the sky", stamp(base(), SKY[:4], size=0.09)),
    ("same, 8 squares of pure white in the sky", stamp(base(), SKY, colour=(255, 255, 255))),
    ("dimmed, sky NOT darker, 8 squares in the sky", stamp(st * 0.45, SKY)),
]:
    p = OUT / ("N3-" + "".join(ch for ch in name if ch.isalnum())[:40] + ".png")
    Image.fromarray(a.clip(0, 255).astype("uint8")).save(p)
    report(name, p)

# daylight holes: everything darkened, the sky darker, 6 rectangles left exactly as the day photo
a = base()
for i in range(6):
    y0, x0 = int((0.40 + 0.1 * (i % 2)) * hh), int((0.05 + 0.15 * i) * ww)
    a[y0:y0 + int(0.12 * hh), x0:x0 + int(0.09 * ww)] = st[y0:y0 + int(0.12 * hh), x0:x0 + int(0.09 * ww)]
p = OUT / "N3-dayholes.png"
Image.fromarray(a.clip(0, 255).astype("uint8")).save(p)
report("darker sky, 6 rectangles left at daylight", p)
