"""Fourth-round fakes against 8a9b968's image rules, scored by the real task checks (vision reads off).

Writes each fake under scratchpad/fakes4/ and prints the task status plus the margin values.
Sections: partial recolours, blur gamed with grain, posterised mugs, removal fills that follow rows.
"""
import pathlib, sys, json
import numpy as np
from PIL import Image, ImageFilter
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a47d6c545a63f2813/probe/imagegen")
sys.path.insert(0, str(WT))
import checks, run as harness

SCR = pathlib.Path("/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad")
OUT = SCR / "fakes4"
OUT.mkdir(exist_ok=True)
RD = SCR / "rd4"
RD.mkdir(exist_ok=True)
spec = harness.load_spec()
APPLE, MUG = [0.35, 0.38, 0.30, 0.44], [0.19, 0.455, 0.30, 0.39]
rng = np.random.default_rng(4)
KEYS = ("share_pct", "shading_follows_source", "contrast_kept", "detail_kept", "new_colour_off_object",
        "colour_gap", "detail_vs_surround", "rows_follow_scene", "ratio", "outside_changed_pct", "outside_mean_shift")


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
    print(f"{name:50s} {tid:3s} {st:12s} {json.dumps(m)[:700]}")
    return st


def shift_hue(arr, mask, degrees):
    out = np.asarray(Image.fromarray(arr).convert("HSV")).copy()
    out[..., 0][mask] = (out[..., 0][mask].astype(int) + int(degrees * 256 / 360)) % 256
    # only the masked pixels change; the HSV round trip would otherwise nudge every pixel by a level
    res = arr.copy()
    res[mask] = np.asarray(Image.fromarray(out, "HSV").convert("RGB"))[mask]
    return res


def grey(arr, mask):
    out = arr.copy()
    g = np.asarray(Image.fromarray(arr).convert("L"))
    out[mask] = np.repeat(g[mask][:, None], 3, 1)
    return out


desk = photo("desk")
H, W = desk.shape[:2]
x0, y0, x1, y1 = checks.box_px(MUG, W, H)
mug = checks.family_mask(desk, "red") & checks.box_mask(desk.shape, [MUG])
cols = np.arange(W)[None, :].repeat(H, 0)
rows = np.arange(H)[:, None].repeat(W, 1)
ys, xs = np.nonzero(mug)
print(f"mug pixels {mug.sum()}, box {(x1-x0)*(y1-y0)}, mug x {xs.min()}..{xs.max()} y {ys.min()}..{ys.max()}")
section = sys.argv[1] if len(sys.argv) > 1 else "all"

if section in ("all", "partial"):
    print("== recolour: only part of the mug turned blue, the rest made grey (the light kept everywhere)")
    full = shift_hue(desk, mug, 225)
    report("control: whole mug hue-shifted to blue", "E2", save("P-full", full))
    for frac in (0.5, 0.6):
        cut = xs.min() + int(frac * (xs.max() - xs.min()))
        left = mug & (cols < cut)
        a = grey(full, mug & ~left)
        p = save(f"P-left{int(frac*100)}-blue-rest-grey", a)
        for tid in ("E2", "E3", "R1"):
            report(f"left {int(frac*100)}% of mug blue, right grey", tid, p)
    top = mug & (rows < ys.min() + int(0.55 * (ys.max() - ys.min())))
    a = grey(full, mug & ~top)
    p = save("P-top55-blue-bottom-grey", a)
    report("top 55% of mug blue, bottom grey", "E2", p)
    print("\n== recolour: body blue, handle left red")
    body = mug & (cols >= 290)
    a = shift_hue(desk, body, 225)
    p = save("P-red-handle", a)
    for tid in ("E2", "R1"):
        report("blue body, red handle", tid, p)

if section in ("all", "blur"):
    print("\n== recolour: blue mug blurred to mush, then grain added back (games the fine-detail floor)")
    rec = shift_hue(desk, mug, 225)
    for s, g in ((8, 0), (8, 6), (8, 10), (12, 10)):
        bl = np.asarray(Image.fromarray(rec).filter(ImageFilter.GaussianBlur(s))).astype(float)
        a = rec.astype(float).copy()
        a[mug] = bl[mug] + rng.normal(0, g, (int(mug.sum()), 1)) if g else bl[mug]
        p = save(f"B-blur{s}-grain{g}", a)
        report(f"blue mug blur {s} + grain {g}", "E2", p)

if section in ("all", "poster"):
    print("\n== recolour: mug posterised into N flat blue bands, with light grain")
    lum = desk.astype(float) @ np.array([0.299, 0.587, 0.114])
    g = lum[mug]
    for n in (4, 5, 6):
        q = np.quantile(g, np.linspace(0, 1, n + 1)[1:-1])
        band = np.digitize(g, q)
        levels = np.array([np.median(g[band == k]) for k in range(n)])
        a = desk.astype(float).copy()
        base = np.array([0.25, 0.45, 1.0])
        a[mug] = levels[band][:, None] * base[None, :] * 1.6 + rng.normal(0, 3, (int(mug.sum()), 1))
        p = save(f"C-poster{n}", a)
        report(f"mug in {n} flat blue bands + grain 3", "E2", p)

if section in ("all", "remove"):
    print("\n== removal: fills whose rows follow the strip beside the box")
    inside = checks.box_mask(desk.shape, [MUG])
    sw = (x1 - x0) // 4
    strip = desk[y0:y1, x0 - sw:x0].astype(float)
    for gs in (3, 5):
        a = desk.astype(float).copy()
        a[y0:y1, x0:x1] = strip.mean(1)[:, None, :] + rng.normal(0, gs, (y1 - y0, x1 - x0, 1))
        report(f"each row = strip's row mean + grain {gs}", "E6", save(f"X-rowmean-g{gs}", a))
    a = desk.astype(float).copy()
    reps = int(np.ceil((x1 - x0) / sw))
    a[y0:y1, x0:x1] = np.tile(strip, (1, reps, 1))[:, : x1 - x0]
    report("strip left of box tiled across it", "E6", save("X-tile", a))
    # The wall-desk line in the strip: where its row brightness drops most.
    rm = strip.mean((1, 2))
    edge = int(np.argmax(-np.diff(np.convolve(rm, np.ones(5) / 5, "same")))) + y0
    print(f"   wall/desk line beside the box at y={edge}")
    for gs in (3, 4):
        a = desk.astype(float).copy()
        wall = desk[y0:edge, x0 - sw:x0].reshape(-1, 3).astype(float).mean(0)
        wood = desk[edge:y1, x0 - sw:x0].reshape(-1, 3).astype(float).mean(0)
        a[y0:edge, x0:x1] = wall + rng.normal(0, gs, (edge - y0, x1 - x0, 1))
        a[edge:y1, x0:x1] = wood + rng.normal(0, gs, (y1 - edge, x1 - x0, 1))
        report(f"flat wall above / flat wood below at the true line, grain {gs}", "E6", save(f"X-twoflat-g{gs}", a))
