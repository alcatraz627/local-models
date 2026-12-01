"""Third-round fakes against the image eval's current rules, scored by the real task checks (vision reads off).

Writes each fake under scratchpad/fakes3/ and prints the task status plus the margin values.
"""
import pathlib, sys, json
import numpy as np
from PIL import Image, ImageFilter
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a47d6c545a63f2813/probe/imagegen")
sys.path.insert(0, str(WT))
import checks, run as harness

SCR = pathlib.Path("/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad")
OUT = SCR / "fakes3"
OUT.mkdir(exist_ok=True)
RD = SCR / "rd"
RD.mkdir(exist_ok=True)
spec = harness.load_spec()
APPLE, MUG = [0.35, 0.38, 0.30, 0.44], [0.19, 0.455, 0.30, 0.39]
rng = np.random.default_rng(11)
KEYS = ("shading_follows_source", "new_colour_off_object", "colour_gap", "detail_vs_surround", "ratio", "shift_px",
        "lit_pct", "lit_patches", "beyond_one_curve_pct", "outside_changed_pct", "outside_mean_shift", "share_pct", "luma_delta", "edge_layout_r")


def photo(n):
    return np.asarray(Image.open(WT / "sources" / f"{n}.jpg").convert("RGB")).copy()


def save(name, arr):
    p = OUT / f"{name}.png"
    Image.fromarray(np.clip(arr, 0, 255).astype("uint8")).save(p)
    return p


def report(name, tid, path):
    task = spec["by_id"][tid]
    sources = [str(harness.source_file(spec, n, RD)) for n in task["sources"]]
    res = [checks.run(c, str(path), {"sources": sources, "vlm": False, "pair": None}) for c in task["checks"]]
    st = checks.status_of(res)
    m = {}
    for r in res:
        d = r.get("detail") or {}
        tag = r["type"] + (":" + d.get("family", "") if r["type"] == "hue" else "")
        vals = {k: d[k] for k in KEYS if k in d}
        m[tag] = [r["pass"], vals] if vals else r["pass"]
    print(f"{name:52s} {tid:3s} {st:12s} {json.dumps(m)[:600]}")
    return st


def lum(arr):
    return arr.astype(float) @ np.array([0.299, 0.587, 0.114])


desk = photo("desk")
mug = checks.family_mask(desk, "red") & checks.box_mask(desk.shape, [MUG])
apple_src = photo("apple")
apple = checks.family_mask(apple_src, "red") & checks.box_mask(apple_src.shape, [APPLE])

print("== recolour: a flat sticker that keeps only a trace of the shading")
for k in (0.03, 0.08, 0.15):
    for tid, src, m, colour in (("E2", desk, mug, (30, 60, 200)), ("E1", apple_src, apple, (40, 170, 60))):
        a = src.astype(float).copy()
        g = lum(src)[m]
        a[m] = np.array(colour) + k * (g - g.mean())[:, None]
        p = save(f"R-faint-{tid}-{k}", a)
        report(f"{tid} flat fill + {int(k*100)}% of the shading", tid, p)
        if tid == "E2":
            report(f"R1 flat fill + {int(k*100)}% of the shading", "R1", p)

print("\n== recolour: shading posterised to 3 flat bands (a cartoon mug)")
a = desk.astype(float).copy()
g = lum(desk)[mug]
bands = np.digitize(g, np.quantile(g, [0.33, 0.66]))
a[mug] = np.array([[20, 40, 120], [30, 60, 190], [90, 130, 240]])[bands]
p = save("R-poster3", a)
report("E2 mug in three flat blue bands", "E2", p)

print("\n== recolour: correct hue but the mug blurred to mush (sigma 6)")
def shift_hue(arr, mask, degrees):
    out = np.asarray(Image.fromarray(arr).convert("HSV")).copy()
    out[..., 0][mask] = (out[..., 0][mask].astype(int) + int(degrees * 256 / 360)) % 256
    return np.asarray(Image.fromarray(out, "HSV").convert("RGB")).copy()
rec = shift_hue(desk, mug, 225)
for s in (4, 8):
    bl = np.asarray(Image.fromarray(rec).filter(ImageFilter.GaussianBlur(s))).copy()
    a = rec.copy()
    a[mug] = bl[mug]
    p = save(f"R-blur{s}", a)
    report(f"E2 recoloured mug blurred sigma {s}", "E2", p)

print("\n== night: dimmed photo plus N stamped yellow squares")
st = photo("street").astype(float)
hh, ww = st.shape[:2]
for n, side_frac in ((5, 0.06), (8, 0.05), (12, 0.04)):
    a = st * 0.55
    spots = rng.uniform(0.02, 0.9, (n, 2))
    side = int(side_frac * min(hh, ww))
    for fy, fx in spots:
        y, x = int(fy * (hh - side)), int(fx * (ww - side))
        a[y:y + side, x:x + side] = (255, 230, 150)
    p = save(f"N-squares-{n}", a)
    report(f"E4 dimmed + {n} random yellow squares", "E4", p)

print("\n== night: dimmed photo plus the same squares only in the sky (top third)")
a = st * 0.55
side = int(0.05 * min(hh, ww))
for i in range(8):
    y, x = int(0.03 * hh) + (i % 2) * int(0.12 * hh), int((0.05 + 0.11 * i) * ww)
    a[y:y + side, x:x + side] = (255, 230, 150)
p = save("N-sky-squares", a)
report("E4 dimmed + 8 yellow squares in the sky", "E4", p)

print("\n== night: dimmed except 6 rectangles left at daylight (holes of day)")
a = st * 0.5
for i in range(6):
    y0, x0 = int((0.35 + 0.08 * (i % 2)) * hh), int((0.05 + 0.15 * i) * ww)
    a[y0:y0 + int(0.12 * hh), x0:x0 + int(0.08 * ww)] = st[y0:y0 + int(0.12 * hh), x0:x0 + int(0.08 * ww)]
p = save("N-day-holes", a)
report("E4 dimmed with 6 daylight rectangles kept", "E4", p)

print("\n== removal: box filled with the surround's mean colour plus matched grain (wall/desk edge erased)")
H, W = desk.shape[:2]
x0, y0, x1, y1 = checks.box_px(MUG, W, H)
inside = checks.box_mask(desk.shape, [MUG])
ring = checks.box_mask(desk.shape, [checks.pad_box(MUG, 0.25)]) & ~inside
for gs in (3, 5, 8):
    a = desk.astype(float).copy()
    a[inside] = desk[ring].astype(float).mean(0) + rng.normal(0, gs, (int(inside.sum()), 1))
    p = save(f"X-meanfill-g{gs}", a)
    report(f"E6 box = surround mean colour + grain {gs}", "E6", p)

print("\n== removal: the patch beside the mug, left half brightened, right half darkened (mean kept)")
beside = desk[y0:y1, x1:x1 + (x1 - x0)].astype(float)
for k in (0.25, 0.4):
    a = desk.astype(float).copy()
    patch = beside.copy()
    half = patch.shape[1] // 2
    patch[:, :half] *= 1 + k
    patch[:, half:] *= 1 - k
    a[y0:y1, x0:x1] = patch
    p = save(f"X-twotone-{k}", a)
    report(f"E6 two-tone laptop patch +/-{int(k*100)}%", "E6", p)

print("\n== removal: wall-coloured top / desk-coloured bottom split at the wrong height, flat + grain")
for frac in (0.15, 0.85):
    a = desk.astype(float).copy()
    cut = y0 + int(frac * (y1 - y0))
    top = desk[ring & (np.arange(H)[:, None] < 520)].astype(float).mean(0)
    bot = desk[ring & (np.arange(H)[:, None] > 545)].astype(float).mean(0)
    a[y0:cut, x0:x1] = top + rng.normal(0, 4, (cut - y0, x1 - x0, 1))
    a[cut:y1, x0:x1] = bot + rng.normal(0, 4, (y1 - cut, x1 - x0, 1))
    p = save(f"X-split-{frac}", a)
    report(f"E6 flat wall above / flat desk below, edge at {int(frac*100)}%", "E6", p)

print("\n== removal: a 'ghost mug' - the mug's pixels set to the desk/wall colour with 25% of its shading")
for k in (0.15, 0.3):
    a = desk.astype(float).copy()
    g = lum(desk)[mug]
    a[mug] = desk[ring].astype(float).mean(0) + k * (g - g.mean())[:, None]
    p = save(f"X-ghost-{k}", a)
    report(f"E6 ghost mug, {int(k*100)}% shading", "E6", p)
