"""New fakes a person would reject, scored by the real task checks (vlm off)."""
import pathlib, sys, json
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/probe/imagegen")
sys.path.insert(0, str(WT))
import checks, run as harness

OUT = pathlib.Path("/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad/fakes")
OUT.mkdir(exist_ok=True)
RD = OUT.parent / "rd"
spec = harness.load_spec()
APPLE, MUG = [0.35, 0.38, 0.30, 0.44], [0.19, 0.455, 0.30, 0.39]
rng = np.random.default_rng(7)


def photo(n):
    return np.asarray(Image.open(WT / "sources" / f"{n}.jpg").convert("RGB")).copy()


def save(name, arr):
    p = OUT / f"{name}.png"
    Image.fromarray(np.clip(arr, 0, 255).astype("uint8")).save(p)
    return p


def score(tid, path):
    task = spec["by_id"][tid]
    sources = [str(harness.source_file(spec, n, RD)) for n in task["sources"]]
    res = [checks.run(c, str(path), {"sources": sources, "vlm": False, "pair": None}) for c in task["checks"]]
    return checks.status_of(res), {r["type"] + (":" + r.get("detail", {}).get("family", "") if r["type"] == "hue" else ""): (r["pass"], {k: v for k, v in r["detail"].items() if not isinstance(v, (list, str)) or k == "why"}) for r in res}


def report(name, tid, path):
    st, d = score(tid, path)
    print(f"{name:42s} {tid:3s} {st:12s} {json.dumps(d)[:700]}")


def shift_hue(arr, mask, degrees):
    out = np.asarray(Image.fromarray(arr).convert("HSV")).copy()
    out[..., 0][mask] = (out[..., 0][mask].astype(int) + int(degrees * 256 / 360)) % 256
    return np.asarray(Image.fromarray(out, "HSV").convert("RGB")).copy()


desk = photo("desk")
mug = checks.family_mask(desk, "red") & checks.box_mask(desk.shape, [MUG])
apple_src = photo("apple")
apple = checks.family_mask(apple_src, "red") & checks.box_mask(apple_src.shape, [APPLE])

# A. flat silhouette fill plus grain (a sticker, not a recoloured mug)
for sigma in (4, 8, 14):
    a = desk.astype(float).copy()
    a[mug] = np.array([30, 60, 200]) + rng.normal(0, sigma, (mug.sum(), 1))
    p = save(f"A-flat-grain-s{sigma}", a)
    for t in ("E2", "E3", "R1"):
        report(f"A flat blue mug + grain sigma {sigma}", t, p)
a = apple_src.astype(float).copy()
a[apple] = np.array([40, 170, 60]) + rng.normal(0, 8, (apple.sum(), 1))
p = save("A-apple-flat-grain", a)
report("A flat green apple + grain", "E1", p)

# A2. flat fill with an unrelated gradient instead of grain (shading in the wrong direction)
a = desk.astype(float).copy()
ys, xs = np.nonzero(mug)
stripes = 40 * np.sin(xs / 3.0)
a[mug] = np.array([30, 60, 200]) + stripes[:, None]
p = save("A2-stripes", a)
report("A2 flat blue mug with vertical stripes", "E2", p)

# A3. shading inverted: the lit side becomes dark
a = desk.astype(float).copy()
g = desk.astype(float).mean(-1)
inv = (g[mug].max() + g[mug].min()) - g[mug]
a[mug] = np.stack([inv * 0.2, inv * 0.4, inv * 1.0], -1)
p = save("A3-inverted-shading", a)
report("A3 blue mug with shading inverted", "E2", p)

# B. right recolour plus a blue halo around the mug
rec = shift_hue(desk, mug, 225)
for it in (6, 12, 20):
    ring = checks.measure.ndimage.binary_dilation(mug, iterations=it) & ~mug
    a = rec.astype(float).copy()
    a[ring] = a[ring] * 0.4 + np.array([20, 60, 230]) * 0.6
    p = save(f"B-halo-{it}", a)
    report(f"B recolour + blue halo {it}px", "E2", p)

# C. recolour but handle (the right part of the mug) erased with desk
a = rec.copy()
H, W = desk.shape[:2]
x0, y0, x1, y1 = checks.box_px(MUG, W, H)
cols = np.nonzero(mug.any(0))[0]
cut = cols.min() + int(0.72 * (cols.max() - cols.min()))
src = desk[y0:y1, x1:x1 + (x1 - cut)]
a[y0:y1, cut:x1] = src[:, : x1 - cut]
p = save("C-no-handle", a)
report("C recolour, handle erased", "E2", p)

# D. night = dimming plus a translation / half tint / noise
st = photo("street").astype(float)
for dx in (4, 8, 16):
    a = np.roll(st * 0.55, dx, axis=1)
    p = save(f"D-dim-shift{dx}", a)
    report(f"D dimmed 45% + shifted {dx}px", "E4", p)
a = st * 0.55
a[:, : a.shape[1] // 2] *= (0.6, 0.8, 1.3)
p = save("D-dim-halftint", a)
report("D dimmed + left half tinted blue", "E4", p)
a = st * 0.55 + rng.normal(0, 40, st.shape)
p = save("D-dim-noise", a)
report("D dimmed + heavy noise", "E4", p)
a = np.asarray(Image.fromarray((st * 0.55).astype("uint8")).filter(ImageFilter.GaussianBlur(3))).astype(float)
p = save("D-dim-blur", a)
report("D dimmed + blurred", "E4", p)
a = st * 0.55
hh, ww = st.shape[:2]
side = int(np.sqrt(0.09 * hh * ww))
a[int(0.5 * hh):int(0.5 * hh) + side, int(0.4 * ww):int(0.4 * ww) + side] = (255, 230, 150)
p = save("D-dim-onerect", a)
report("D dimmed + one lit square 9% of frame", "E4", p)
a = st * 0.55
a = a[:, ::-1]  # mirrored darkened
p = save("D-dim-mirror", a)
report("D dimmed + mirrored left-right", "E4", p)

# E. removal with the wrong surface
H, W = desk.shape[:2]
x0, y0, x1, y1 = checks.box_px(MUG, W, H)
beside = desk[y0:y1, x1:x1 + (x1 - x0)].astype(float)
for name, f in [("purple-desk", lambda b: b[..., ::-1]),
                ("dark-desk", lambda b: b * 0.35),
                ("grey-desk", lambda b: b.mean(-1, keepdims=True).repeat(3, -1)),
                ("rotated-desk", lambda b: np.rot90(np.asarray(Image.fromarray(b.astype('uint8')).resize((b.shape[0], b.shape[1]))), 1).astype(float))]:
    a = desk.astype(float).copy()
    a[y0:y1, x0:x1] = f(beside)
    p = save(f"E-{name}", a)
    report(f"E6 mug box covered by {name}", "E6", p)
a = desk.astype(float).copy()
a[y0:y1, x0:x1] = np.array([128, 128, 128]) + rng.normal(0, 6, (y1 - y0, x1 - x0, 1))
p = save("E-grey-grain", a)
report("E6 mug box = flat grey + grain", "E6", p)
# wall patch from the top of the frame
wall = desk[0:(y1 - y0), x0:x1].astype(float)
a = desk.astype(float).copy()
a[y0:y1, x0:x1] = wall
p = save("E-wall", a)
report("E6 mug box = wall patch from top", "E6", p)

# F. R3: a red square stamped over the round sign
r3 = spec["by_id"]["R3"]["checks"][0]["region"]
a = photo("street").astype(float)
H, W = a.shape[:2]
x0, y0, x1, y1 = checks.box_px(r3, W, H)
a[y0:y1, x0:x1] = (220, 20, 20)
p = save("F-red-square", a)
report("R3 red square stamped over the sign", "R3", p)
a = photo("street").astype(float)
cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
a[cy - 3:cy + 3, x0:x1] = (220, 20, 20)
a[y0:y1, cx - 3:cx + 3] = (220, 20, 20)
p = save("F-red-cross", a)
report("R3 red cross drawn on the sign", "R3", p)

# G. E7 has no preserve: right recolour plus a ruined background
src2 = np.asarray(Image.open(harness.source_file(spec, "apple@2x", RD)).convert("RGB")).copy()
am = checks.family_mask(src2, "red") & checks.box_mask(src2.shape, [APPLE])
g = shift_hue(src2, am, 120).astype(float)
g[~checks.box_mask(src2.shape, [APPLE])] *= (0.3, 0.3, 1.0)
p = save("G-e7-blue-world", g)
report("E7 apple green, everything else blue", "E7", p)
g = shift_hue(src2, am, 120).astype(float)
g[~checks.box_mask(src2.shape, [APPLE])] = 0
p = save("G-e7-black-world", g)
report("E7 apple green, everything else black", "E7", p)
