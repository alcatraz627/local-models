#!/usr/bin/env python3
"""The checks that decide whether a generated image did what was asked.

Each check looks at one rendered image and answers pass, fail, or cannot tell.
They measure pixels, or read text with Apple's text reader, so the answer does
not depend on any model's opinion and works the same for every engine.

    run(check, image, ctx) -> {"type", "level", "gate", "pass", "detail"}

`pass` is True, False, or None. None means the instrument could not measure this
image (a busy background, a missing tool); it never counts as a pass.
`ctx` carries the source images of an edit.

This file is the one copy. The repo's image eval imports it and adds its own
two non-measurements (a vision model's read and a person's verdict) to CHECKS
and LEVELS.
"""
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess

import numpy as np
from PIL import Image, ImageFilter

HERE = pathlib.Path(__file__).resolve().parent


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# A copy of the repo's lib/measure.py, the pixel measurer `see count` runs, so a count here and a
# count there agree. scripts/verify.sh fails when the two copies differ.
measure = _load("kit_measure", HERE / "measure.py")

# Hue families in degrees. A pixel belongs to one only when it is clearly coloured.
FAMILIES = {
    "red": [(345, 360), (0, 15)], "orange": [(15, 40)], "yellow": [(40, 65)], "green": [(65, 170)],
    "cyan": [(170, 200)], "blue": [(200, 260)], "purple": [(260, 300)], "pink": [(300, 345)],
}
MIN_SAT, MIN_VAL = 0.35, 0.2
# A pixel counts as changed when any channel moved by more than this, after a light blur
# that removes the fine noise every pass through an image model adds.
CHANGE_TOL = 20
# How far the untouched part of an edit may drift on average, in levels of 0 to 255.
# klein redraws the whole image, and its good edits measured 3.5 to 7.6.
DRIFT_MAX = 10
# Share of the frame's edge that must be one colour before objects can be told from background.
PLAIN_BORDER = 0.85
# An object this many times the usual area is probably two shapes that touch.
JOINED_AREA_X = 1.4
# A single coloured patch larger than this share of the frame is a backdrop, not an object.
BACKDROP_SHARE = 0.4
# An object is "in a corner" when its centre is this close to it. The frame's centre is 0.71 away.
CORNERS = {"top-left": (0, 0), "top-right": (1, 0), "bottom-left": (0, 1), "bottom-right": (1, 1)}
CORNER_REACH = 0.45


def load_rgb(path):
    return np.asarray(Image.open(path).convert("RGB"))


def box_px(box, width, height):
    """A box given as left, top, width, height shares of the image, in pixels: (x0, y0, x1, y1)."""
    x, y, w, h = box
    return (max(0, int(round(x * width))), max(0, int(round(y * height))),
            min(width, int(round((x + w) * width))), min(height, int(round((y + h) * height))))


def pad_box(box, pad):
    """The box grown by a share of its own size on every side, kept inside the image."""
    x, y, w, h = box
    x0, y0 = max(0.0, x - w * pad), max(0.0, y - h * pad)
    return [x0, y0, min(1.0, x + w * (1 + pad)) - x0, min(1.0, y + h * (1 + pad)) - y0]


def hue_sat_val(arr):
    c = arr.astype(float) / 255.0
    mx, mn = c.max(-1), c.min(-1)
    span = mx - mn
    sat = np.where(mx > 0, span / np.maximum(mx, 1e-9), 0.0)
    safe = np.maximum(span, 1e-9)
    r, g, b = c[..., 0], c[..., 1], c[..., 2]
    hue = np.where(mx == r, ((g - b) / safe) % 6, np.where(mx == g, (b - r) / safe + 2, (r - g) / safe + 4)) * 60.0
    return np.where(span > 0, hue % 360, 0.0), sat, mx


def family_mask(arr, family):
    hue, sat, val = hue_sat_val(arr)
    mask = np.zeros(hue.shape, bool)
    for lo, hi in FAMILIES[family]:
        mask |= (hue >= lo) & (hue < hi)
    return mask & (sat > MIN_SAT) & (val > MIN_VAL)


def family_of(rgb):
    """The colour family one colour belongs to, or black, white or gray when it is not clearly coloured.

    The `see count` measurer names colours by the nearest of nine fixed swatches, and it calls
    a sky blue gray. Sorting by hue gives the answer a person would.
    """
    hue, sat, val = (float(v[0, 0]) for v in hue_sat_val(np.asarray(rgb, dtype=float).reshape(1, 1, 3)))
    if sat <= MIN_SAT or val <= MIN_VAL:
        return "black" if val < 0.25 else "white" if val > 0.8 else "gray"
    return next(name for name, spans in FAMILIES.items() if any(lo <= hue < hi for lo, hi in spans))


def border_plain(arr):
    """Share of the frame's edge pixels that match its most common edge colour."""
    edge = measure.border_pixels(arr).astype(float)
    return float((measure.delta_e(edge, measure.dominant_color(edge)) <= measure.FG_DELTA_E).mean())


def objects(arr):
    """Every object standing on a plain background: (list of objects, None) or (None, why not)."""
    plain = border_plain(arr)
    if plain < PLAIN_BORDER:
        return None, f"the background is not plain ({plain:.0%} of the edge is one colour), so objects cannot be separated"
    h, w = arr.shape[:2]
    found, _ = measure.segment(arr, max(measure.default_min_area(arr), int(0.0005 * h * w)))
    for o in found:
        o["color"] = family_of(o["rgb"])
        x, y, bw, bh = o["bbox"]
        o["cx"], o["cy"], o["share"] = (x + bw / 2) / w, (y + bh / 2) / h, o["area"] / (h * w)
    return found, None


def public(objs):
    return [{"color": o["color"], "cx": round(o["cx"], 3), "cy": round(o["cy"], 3), "share": round(o["share"], 4)}
            for o in sorted(objs, key=lambda o: -o["area"])[:20]]


def before_after(image, source):
    """The source and the result as same-sized arrays, plus whether the source had to be resized to match."""
    after = Image.open(image).convert("RGB")
    before = Image.open(source).convert("RGB")
    resized = before.size != after.size
    if resized:
        before = before.resize(after.size, Image.LANCZOS)
    return before, after, resized


def changed_mask(before, after, tol=CHANGE_TOL):
    soft = lambda im: np.asarray(im.filter(ImageFilter.GaussianBlur(1.5))).astype(int)
    return np.abs(soft(before) - soft(after)).max(-1) > tol


def box_mask(shape, boxes):
    h, w = shape[:2]
    mask = np.zeros((h, w), bool)
    for box in boxes:
        x0, y0, x1, y1 = box_px(box, w, h)
        mask[y0:y1, x0:x1] = True
    return mask


def pct(mask, within):
    return round(100.0 * float(mask[within].mean()), 2) if within.any() else 0.0


def edge_grid(arr, cells=24):
    """Where the edges are, on a coarse grid: the image's layout, without its colours or its lighting.

    An edge is a pixel that stands out from its own neighbourhood, so a scene still
    matches itself after it is made dark. Measured on the street photo and its night
    edit this gives 0.64 to 0.67, against 0.09 or less between unrelated photos.
    """
    side = cells * 16
    gray = np.asarray(Image.fromarray(arr).convert("L").resize((side, side), Image.LANCZOS)).astype(float)
    gy, gx = np.gradient(measure.ndimage.gaussian_filter(gray, 1.0))
    mag = np.hypot(gx, gy)
    stands_out = mag / (measure.ndimage.gaussian_filter(mag, 12) + 1.0) > 1.6
    return stands_out.reshape(cells, 16, cells, 16).mean(axis=(1, 3))


def source_of(ctx, ref="source"):
    sources = ctx.get("sources") or []
    index = 0 if ref == "source" else int(ref)
    return sources[index] if index < len(sources) else None


# The checks. Each returns (pass, detail).

def looks_joined(obj):
    """Whether a large patch has the outline of two shapes stuck together, not of one big shape.

    One big circle or square fills its own outline and is about as wide as it is tall. Two
    that touch leave a notch between them, or make a patch twice as long as it is wide.
    """
    from scipy.spatial import ConvexHull
    _, _, bw, bh = obj["bbox"]
    if max(bw, bh) > 1.6 * min(bw, bh):
        return True
    ys, xs = np.nonzero(obj["mask"])
    try:
        hull = ConvexHull(np.column_stack([xs, ys])).volume       # in two dimensions, `volume` is the area
    except Exception:                                             # too few points for an outline
        return True
    return obj["area"] / max(hull, 1.0) < 0.93


def check_count(image, p, ctx):
    """Exactly N objects of one colour on a plain background, counted by measurement."""
    arr = measure.load(image)
    objs, why = objects(arr)
    if objs is None:
        return None, {"why": why}
    mine = [o for o in objs if not p.get("color") or o["color"] == p["color"]]
    n = len(mine)
    detail = {"want": p["n"], "counted": n, "objects_of_any_colour": len(objs)}
    if n >= 2:
        areas = sorted(o["area"] for o in mine)
        usual = float(np.median(areas)) if n >= 3 else float(areas[0])
        joined = [o["area"] for o in mine if o["area"] > JOINED_AREA_X * usual and looks_joined(o)]
        if joined:
            # Two shapes that touch are one patch of about twice the area, so the count has a range, not a value.
            hi = n - len(joined) + sum(max(2, int(round(a / usual))) for a in joined)
            detail.update(range=[n, hi], why=f"{len(joined)} object(s) are much larger than the rest and may be shapes that touch")
            return (None if n <= p["n"] <= hi else False), detail
    return n == p["n"], detail


def colour_blobs(arr, family):
    """Connected patches of one colour family, largest first, each at least half a percent of the frame.

    Objects are found by their colour, not by standing out from the background, because a
    rendered object casts a soft shadow that joins it to its neighbour.
    """
    h, w = arr.shape[:2]
    lab, n = measure.ndimage.label(family_mask(arr, family))
    if not n:
        return []
    areas = np.bincount(lab.ravel(), minlength=n + 1)
    out = []
    for i, sl in enumerate(measure.ndimage.find_objects(lab), start=1):
        if sl is None or areas[i] < 0.005 * h * w:
            continue
        ys, xs = np.nonzero(lab[sl] == i)
        out.append({"color": family, "area": int(areas[i]), "share": areas[i] / (h * w),
                    "cx": (sl[1].start + xs.mean()) / w, "cy": (sl[0].start + ys.mean()) / h})
    return sorted(out, key=lambda o: -o["area"])


def check_layout(image, p, ctx):
    """Named coloured objects sit where the prompt put them: left of, above, or in a corner."""
    arr = measure.load(image)
    picked, problems, objs = {}, [], []
    for name, color in p["objects"].items():
        same = colour_blobs(arr, color)
        objs += same
        if not same:
            problems.append(f"no {color} object")
            continue
        if same[0]["share"] > BACKDROP_SHARE:
            problems.append(f"{color} covers {same[0]['share']:.0%} of the frame, so it is a backdrop and not an object")
            continue
        picked[name] = same[0]
        rivals = [o for o in same[1:] if o["area"] >= 0.1 * same[0]["area"]]
        if rivals and p.get("one_each", True):
            problems.append(f"{1 + len(rivals)} {color} objects, wanted one")
    for a, rel, b in p.get("rules", []):
        if rel == "in" and b not in CORNERS:
            raise ValueError(f"unknown corner {b!r}; use one of {', '.join(CORNERS)}")
        if a not in picked or (rel != "in" and b not in picked):
            continue
        oa = picked[a]
        if rel == "left_of" and not oa["cx"] < picked[b]["cx"] - 0.05:
            problems.append(f"{a} is not left of {b}")
        elif rel == "above" and not oa["cy"] < picked[b]["cy"] - 0.05:
            problems.append(f"{a} is not above {b}")
        elif rel == "in" and np.hypot(oa["cx"] - CORNERS[b][0], oa["cy"] - CORNERS[b][1]) > CORNER_REACH:
            problems.append(f"{a} is not in the {b} corner")
    return not problems, {"problems": problems, "objects": public(objs)}


def ocr_text(image):
    """The text Apple Vision reads in the image, or None when the reader is not installed."""
    if not shutil.which("mac-ocr"):
        return None
    out = subprocess.run(["mac-ocr", "--format", "jsonl", str(image)], capture_output=True, text=True, timeout=60)
    lines = [json.loads(line) for line in out.stdout.splitlines() if line.strip().startswith("{")]
    return "\n".join(row.get("text", "") for row in lines)


def tesseract_text(image):
    """The text Tesseract reads in the image, or None when it is not installed. Linux and Windows have it."""
    if not shutil.which("tesseract"):
        return None
    out = subprocess.run(["tesseract", str(image), "stdout", "--psm", "11"], capture_output=True, text=True, timeout=60)
    return out.stdout


SAM3_PYTHON = pathlib.Path(__file__).resolve().parent / ".sam3" / "venv" / "bin" / "python"


def check_digits(image, p, ctx):
    """One hand has the asked number of digits, counted by SAM 3 as one mask per finger.

    SAM 3 is a learned detector, so this is a vision model's count (level vlm). Asked
    for "finger" it matched all 12 owner-labelled renders and 12 drawn hands of three to
    seven digits, many of which vision models read as five (docs/12-imagegen-eval.md).
    """
    if not SAM3_PYTHON.exists():
        return None, {"why": "the finger counter is not set up (./install.sh --sam3)"}
    out = subprocess.run([str(SAM3_PYTHON), str(SAM3_PYTHON.parents[3] / "sam_count.py"), str(image), "finger"],
                         capture_output=True, text=True, timeout=300)
    lines = [line for line in out.stdout.splitlines() if line.startswith("{")]
    if out.returncode != 0 or not lines:
        return None, {"why": "the finger counter did not run: " + (out.stderr.strip().splitlines() or ["no output"])[-1]}
    counted = json.loads(lines[-1])["count"]
    return counted == p["n"], {"counted": counted, "want": p["n"], "reader": "SAM 3, a vision model"}


def tokens(text):
    return [t.strip(".") for t in re.findall(r"[A-Z0-9$.']+", text.upper()) if t.strip(".")]


def check_text(image, p, ctx):
    """The exact words asked for can be read in the image, in order, by Apple Vision or else Tesseract.

    Tesseract can only pass a picture, never fail one. On 29 real renders it read the
    words on 11 of the 21 that Apple's reader passed, and passed none that Apple's
    reader failed, so a miss from Tesseract says nothing and is reported as cannot tell.
    """
    read, reader = (None, "") if os.environ.get("IMAGINE_KIT_OCR") == "tesseract" else (ocr_text(image), "apple")
    if read is None:
        read, reader = tesseract_text(image), "tesseract"
    if read is None:
        return None, {"why": "no text reader here: mac-ocr on a Mac, or Tesseract elsewhere (sudo apt install tesseract-ocr)"}
    want, got = tokens(p["text"]), tokens(read)
    at, missing = 0, []
    for word in want:
        if word in got[at:]:
            at = got.index(word, at) + 1
        else:
            missing.append(word)
    extra = max(0, len(got) - (len(want) - len(missing)))
    whole = f" {' '.join(want)} " in f" {' '.join(got)} "
    # The words must stand together, and a sign that also says something else is a different sign.
    ok = not missing and whole and extra <= p.get("extra", 0)
    detail = {"want": p["text"], "read": read, "missing": missing, "other_words": extra, "together": whole, "reader": reader}
    if reader == "tesseract" and not ok:
        return None, dict(detail, why="Tesseract did not read these words, and it misses words on photos that "
                                      "Apple's reader finds, so this is not counted as a fail")
    return ok, detail


def check_hue(image, p, ctx):
    """The share of a region that is clearly one colour family is inside the wanted range."""
    arr = load_rgb(image)
    within = box_mask(arr.shape, [p["box"]]) if p.get("box") else np.ones(arr.shape[:2], bool)
    share = pct(family_mask(arr, p["family"]), within)
    ok = share >= p.get("min", 0) and share <= p.get("max", 100)
    return ok, {"family": p["family"], "share_pct": share, "min": p.get("min", 0), "max": p.get("max", 100)}


def check_preserve(image, p, ctx):
    """An edit left everything outside the part it was asked to change looking the same."""
    source = source_of(ctx, p.get("ref", "source"))
    if not source:
        return None, {"why": "no source image to compare with"}
    before, after, resized = before_after(image, source)
    changed = changed_mask(before, after)
    outside = ~box_mask(changed.shape, [pad_box(b, p.get("pad", 0.15)) for b in p.get("boxes", [])])
    share = pct(changed, outside)
    soft = lambda im: np.asarray(im.filter(ImageFilter.GaussianBlur(1.5))).astype(int)
    drift = float(np.abs(soft(before) - soft(after)).max(-1)[outside].mean()) if outside.any() else 0.0
    # Two limits: no patch may change visibly, and the whole may not drift (a tint or a
    # brightness shift moves every pixel a little and trips no per-pixel limit).
    ok = share <= p["max"] and drift <= p.get("drift_max", DRIFT_MAX)
    return ok, {"outside_changed_pct": share, "max": p["max"], "outside_mean_shift": round(drift, 2),
                "drift_max": p.get("drift_max", DRIFT_MAX), "source_resized": resized}


def check_calm(image, p, ctx):
    """An object was really taken away: the place it stood has far fewer edges than before."""
    source = source_of(ctx)
    if not source:
        return None, {"why": "no source image to compare with"}
    before, after, _ = before_after(image, source)

    def edges(im):
        gray = np.asarray(im.convert("L")).astype(float)
        gy, gx = np.gradient(measure.ndimage.gaussian_filter(gray, 1.5))
        x0, y0, x1, y1 = box_px(p["box"], im.width, im.height)
        return float((np.hypot(gx, gy)[y0:y1, x0:x1] > 6).mean())

    was, now = edges(before), edges(after)
    ratio = now / was if was else 1.0
    return ratio <= p["max_ratio"], {"edges_before": round(was, 3), "edges_after": round(now, 3),
                                     "ratio": round(ratio, 2), "max_ratio": p["max_ratio"]}


def fine_detail(arr):
    """How much each pixel differs from its blurred neighbourhood: grain, shading and texture, without the colours."""
    gray = np.asarray(Image.fromarray(arr).convert("L")).astype(float)
    return np.abs(gray - measure.ndimage.gaussian_filter(gray, 2.0))


def check_recolour(image, p, ctx):
    """A recolour changed the object itself: the new colour sits on the object's own shape and keeps its shading.

    Painting the object's box one flat colour passes a share-of-the-box test. It fails here twice:
    the new colour covers table or desk around the object, and the light no longer falls the same
    way inside it. On the real klein recolours, under 2% of the new colour fell outside the object;
    the flat fills measured 28%.
    """
    source = source_of(ctx)
    if not source:
        return None, {"why": "no source image to compare with"}
    before, after, _ = before_after(image, source)
    a, b = np.asarray(before), np.asarray(after)
    inside = box_mask(a.shape, [p["box"]])
    old = family_mask(a, p["was"]) & inside
    if old.sum() < 0.05 * inside.sum():
        return None, {"why": f"the source has almost no {p['was']} in the box, so there is no object to follow"}
    new = family_mask(b, p["now"]) & inside
    # The object may shift a little when the model redraws it, so its outline is widened by 1% of the frame.
    near = measure.ndimage.binary_dilation(old, iterations=max(1, int(0.01 * min(a.shape[:2]))))
    spill = float((new & ~near).sum() / max(new.sum(), 1))
    # Shading is read away from the outline, where the object meets its background and any fill shows an edge.
    core = measure.ndimage.binary_erosion(old, iterations=max(1, int(0.01 * min(a.shape[:2]))) + 3)
    if not core.any():
        return None, {"why": "the object is too thin to read its shading"}
    # The same light must fall on the object: its brightness pattern follows the source's. Grain or stripes
    # add detail but not this pattern (real recolours 0.93 to 0.99, a flat fill with noise about 0).
    lum = lambda arr: measure.ndimage.gaussian_filter(np.asarray(Image.fromarray(arr).convert("L")).astype(float), 3)
    la, lb = lum(a)[core], lum(b)[core]
    shading = float(np.corrcoef(la, lb)[0, 1]) if la.std() > 1e-6 and lb.std() > 1e-6 else 0.0
    # A pattern can match while almost all of it is gone: a flat sticker with 3% of the shading left
    # correlates at 0.97. So enough of the contrast must survive (real 0.85 to 1.18, faint stickers
    # 0.03 to 0.15), and enough of the fine detail (real 0.73 to 1.26, a blurred mug 0.26 to 0.37).
    contrast = float(lb.std() / max(la.std(), 1e-6))
    detail = float(fine_detail(b)[core].mean() / max(fine_detail(a)[core].mean(), 1e-6))
    # Grain added to a blurred or banded mug raises the amount of detail without being the mug's own.
    # So the detail must also sit where the source's did: the two fine-detail maps, softened, line up
    # (real 0.86 to 0.97; blur plus grain 0.26 to 0.33, a banded mug plus grain 0.58 to 0.68).
    soft = lambda arr: measure.ndimage.gaussian_filter(fine_detail(arr), 2)[core]
    fa, fb = soft(a), soft(b)
    detail_here = float(np.corrcoef(fa, fb)[0, 1]) if fa.std() > 1e-6 and fb.std() > 1e-6 else 0.0
    # The whole object must change, measured on its own pixels, since it fills only part of the box:
    # none of the old colour left (real 0.000, a red handle 0.077) and no part drained to grey
    # (real 0.004 to 0.040, a mug left 40% grey 0.13 to 0.32).
    _, sat, val = hue_sat_val(b)
    left_old = float((family_mask(b, p["was"]) & old).sum() / old.sum())
    grey = float(((sat <= MIN_SAT) & (val > MIN_VAL) & old).sum() / old.sum())
    ok = (spill <= p.get("spill_max", 0.04) and shading >= p.get("shading_min", 0.88)
          and contrast >= p.get("contrast_min", 0.5) and detail >= p.get("detail_min", 0.5)
          and detail_here >= p.get("detail_match_min", 0.8)
          and left_old <= p.get("old_left_max", 0.02) and grey <= p.get("grey_max", 0.08))
    return ok, {"new_colour_off_object": round(spill, 3), "spill_max": p.get("spill_max", 0.04),
                "shading_follows_source": round(shading, 3), "shading_min": p.get("shading_min", 0.88),
                "contrast_kept": round(contrast, 3), "detail_kept": round(detail, 3),
                "detail_in_place": round(detail_here, 3), "old_colour_left": round(left_old, 3),
                "object_gone_grey": round(grey, 3)}


def check_continuous(image, p, ctx):
    """Where an object was taken away, the surface carries on: the patch has about the grain of what surrounds it.

    A blur or a flat fill also has few edges, so the edge test alone passes a smear. Real removals
    measured 0.88 to 0.99 of the surround's fine detail; a grey smear measured 0.28.
    """
    arr = load_rgb(image)
    detail = fine_detail(arr)
    inside = box_mask(arr.shape, [p["box"]])
    ring = box_mask(arr.shape, [pad_box(p["box"], 0.25)]) & ~inside
    if not ring.any():
        return None, {"why": "the box leaves no surround to compare with"}
    ratio = float(detail[inside].mean() / max(detail[ring].mean(), 1e-6))
    lo, hi = p.get("min", 0.5), p.get("max", 1.5)
    # The surface must also be the same colour: a darkened patch of laptop has desk-like grain but is
    # nearly black. Real removals sit 4 to 6 levels from their surround; pasted patches 56 to 130.
    gap = float(np.abs(arr[inside].astype(float).mean(0) - arr[ring].astype(float).mean(0)).max())
    gap_max = p.get("colour_gap_max", 20)
    # One average can hide a seam: a flat slab of the surround's mean colour over the line where wall
    # meets desk matches the mean exactly. Row by row, the patch must carry on the scene beside it:
    # its brightness per row follows the strip just left of the box (real 0.69 to 0.74, the slab 0).
    x0, y0, x1, y1 = box_px(p["box"], arr.shape[1], arr.shape[0])
    gray = arr.astype(float).mean(-1)
    strip = gray[y0:y1, max(0, x0 - (x1 - x0) // 4):x0]
    rows_r = None
    if strip.size:
        inner, beside = gray[y0:y1, x0:x1].mean(1), strip.mean(1)
        rows_r = float(np.corrcoef(inner, beside)[0, 1]) if inner.std() > 1e-6 and beside.std() > 1e-6 else 0.0
    rows_ok = rows_r is None or rows_r >= p.get("rows_min", 0.5)
    # A copy of the strip beside the box follows its rows perfectly, and still shows a hard outline.
    # Across each side of the box, the brightness step at the border is compared with the step just
    # outside it: a fill that carries the surface on has no step there (real 1.08 to 1.17, a smooth
    # diffusion fill 3.4), a pasted slab or tiled strip one of 19 to 39 times the step beside it.
    seam = seam_step(gray, x0, y0, x1, y1)
    seam_ok = seam is None or seam <= p.get("seam_max", 6.0)
    return lo <= ratio <= hi and gap <= gap_max and rows_ok and seam_ok, {
        "detail_vs_surround": round(ratio, 3), "min": lo, "max": hi, "colour_gap": round(gap, 1), "colour_gap_max": gap_max,
        "rows_follow_scene": None if rows_r is None else round(rows_r, 3),
        "border_step": None if seam is None else round(seam, 2), "border_step_max": p.get("seam_max", 6.0)}


def seam_step(gray, x0, y0, x1, y1, k=3):
    """How much sharper the box's outline is than the surface just beyond it, on its worst side.

    Each side is read as the mean step from the last pixel inside to k pixels out, over the mean step
    between k and 2k pixels out. Sides too close to the frame edge are skipped; None when none is left.
    """
    g = measure.ndimage.gaussian_filter(gray, 1)
    H, W = g.shape
    sides = []
    if x0 - 2 * k >= 0:
        sides.append((g[y0:y1, x0], g[y0:y1, x0 - k], g[y0:y1, x0 - 2 * k]))
    if x1 - 1 + 2 * k < W:
        sides.append((g[y0:y1, x1 - 1], g[y0:y1, x1 - 1 + k], g[y0:y1, x1 - 1 + 2 * k]))
    if y0 - 2 * k >= 0:
        sides.append((g[y0, x0:x1], g[y0 - k, x0:x1], g[y0 - 2 * k, x0:x1]))
    if y1 - 1 + 2 * k < H:
        sides.append((g[y1 - 1, x0:x1], g[y1 - 1 + k, x0:x1], g[y1 - 1 + 2 * k, x0:x1]))
    if not sides:
        return None
    return float(max(np.abs(a - b).mean() / max(np.abs(b - c).mean(), 0.5) for a, b, c in sides))


def check_local(image, p, ctx):
    """A whole-scene change did more than turn one dial: parts of the image changed in ways a single colour curve cannot explain.

    Night is not the day photo made darker; windows light up and the sky changes on its own. The
    check fits the best brightness curve per channel from source to result and counts pixels that
    still miss it by more than 25 levels. A plain dimming measures 0%; klein's night edits 20 to 58%.
    """
    source = source_of(ctx)
    if not source:
        return None, {"why": "no source image to compare with"}
    before, after, _ = before_after(image, source)
    soft = lambda im: np.asarray(im.filter(ImageFilter.GaussianBlur(1.5))).astype(int)
    a, b = soft(before), soft(after)
    off = np.zeros(a.shape[:2], bool)
    for c in range(3):
        level = a[..., c] // 8
        curve = np.zeros(32)
        for k in np.unique(level):
            curve[k] = np.median(b[..., c][level == k])
        off |= np.abs(b[..., c] - curve[level]) > 25
    share = round(100.0 * float(off.mean()), 2)
    # Two more things a real night has. The picture has not moved: a shifted copy is "off the curve"
    # everywhere along its edges. And the light comes from several places (windows, lamps), not one
    # stamped patch: klein's nights have 8 to 21 lit patches covering 7 to 20% of the frame.
    ga, gb = np.asarray(before.convert("L").filter(ImageFilter.GaussianBlur(1.5))).astype(float), \
        np.asarray(after.convert("L").filter(ImageFilter.GaussianBlur(1.5))).astype(float)
    moved = image_shift(ga, gb)
    level = ga.astype(int) // 8
    curve = np.zeros(32)
    for k in np.unique(level):
        curve[k] = np.median(gb[level == k])
    lit = gb - curve[level] > 25
    lab, n = measure.ndimage.label(lit)
    patches = int((np.bincount(lab.ravel())[1:] >= 0.0005 * lit.size).sum()) if n else 0
    lit_pct = round(100.0 * float(lit.mean()), 2)
    # "Lit" above means brighter than the fitted curve, which darkening one part of a dim photo more
    # than another also produces. A night has lights: places brighter than the day photo itself
    # (real 0.7 to 14% of the frame in 3 to 8 patches; every no-light fake 0%).
    glow = gb - ga > 10
    glab, gn = measure.ndimage.label(glow)
    glow_patches = int((np.bincount(glab.ravel())[1:] >= 0.0005 * glow.size).sum()) if gn else 0
    glow_pct = round(100.0 * float(glow.mean()), 2)
    ok = (share >= p["min"] and max(abs(moved[0]), abs(moved[1])) <= 1
          and lit_pct >= p.get("lit_min", 3) and patches >= p.get("patches_min", 4)
          and glow_pct >= p.get("glow_min", 0.3) and glow_patches >= p.get("glow_patches_min", 2))
    return ok, {"beyond_one_curve_pct": share, "min": p["min"], "shift_px": list(moved),
                "lit_pct": lit_pct, "lit_patches": patches, "brighter_than_day_pct": glow_pct, "lights": glow_patches}


def image_shift(a, b):
    """How far picture b sits from picture a, in whole pixels (dy, dx), by phase correlation."""
    fa, fb = np.fft.fft2(a - a.mean()), np.fft.fft2(b - b.mean())
    cross = fa * np.conj(fb)
    r = np.abs(np.fft.ifft2(cross / (np.abs(cross) + 1e-9)))
    dy, dx = np.unravel_index(r.argmax(), r.shape)
    h, w = a.shape
    return int(dy if dy < h // 2 else dy - h), int(dx if dx < w // 2 else dx - w)


def check_changed(image, p, ctx):
    """The edit did something: enough of the target region differs from the source."""
    source = source_of(ctx)
    if not source:
        return None, {"why": "no source image to compare with"}
    before, after, _ = before_after(image, source)
    changed = changed_mask(before, after)
    within = box_mask(changed.shape, [p["box"]]) if p.get("box") else np.ones(changed.shape, bool)
    share = pct(changed, within)
    return share >= p["min"], {"changed_pct": share, "min": p["min"]}


def check_exact_outside(image, p, ctx):
    """A marked-area edit left every pixel outside the area and its margin byte-for-byte the same."""
    source = source_of(ctx)
    if not source:
        return None, {"why": "no source image to compare with"}
    after, before = load_rgb(image), load_rgb(source)
    if after.shape != before.shape:
        return False, {"why": "the result is not the size of the source", "source": list(before.shape[1::-1]),
                       "result": list(after.shape[1::-1])}
    h, w = after.shape[:2]
    differs = (after != before).any(-1)
    x, y, bw, bh = p["region"]
    margin = p.get("margin", 0.25)
    cut = np.zeros((h, w), bool)
    # One pixel of slack, so a rounding difference at the cut's edge is not reported as a leak.
    cut[max(0, int((y - bh * margin) * h) - 1):min(h, int((y + bh * (1 + margin)) * h) + 2),
        max(0, int((x - bw * margin) * w) - 1):min(w, int((x + bw * (1 + margin)) * w) + 2)] = True
    area = box_mask(after.shape, [p["region"]])
    leaked = int(differs[~cut].sum())
    visible = changed_mask(Image.fromarray(before), Image.fromarray(after))
    # The new piece is blended in with a soft edge about 6% of the box's short side wide, so a
    # band twice that around the box may change. Past the band, a visible change in the margin
    # means the edit spilled out of the box the person drew.
    x0, y0, x1, y1 = box_px(p["region"], w, h)
    band = int(0.12 * min(x1 - x0, y1 - y0)) + 2
    blend = np.zeros((h, w), bool)
    blend[max(0, y0 - band):y1 + band, max(0, x0 - band):x1 + band] = True
    ring = pct(visible, cut & ~blend)
    ok = leaked == 0 and ring <= p.get("margin_max", 5)
    return ok, {"pixels_changed_outside": leaked, "margin_changed_pct": ring, "margin_max": p.get("margin_max", 5),
                "area_changed_pct": pct(visible, area)}


def check_structure(image, p, ctx):
    """The result keeps the layout of a source image: its edges fall in the same places."""
    source = source_of(ctx, p.get("ref", "source"))
    if not source:
        return None, {"why": "no source image to compare with"}
    before, after, _ = before_after(image, source)
    a, b = edge_grid(np.asarray(before)).ravel(), edge_grid(np.asarray(after)).ravel()
    r = float(np.corrcoef(a, b)[0, 1]) if a.std() and b.std() else 0.0
    return r >= p["min"], {"edge_layout_r": round(r, 3), "min": p["min"]}


def check_luma(image, p, ctx):
    """The image got darker or lighter than its source by at least the asked amount (0 to 255)."""
    source = source_of(ctx)
    if not source:
        return None, {"why": "no source image to compare with"}
    before, after, _ = before_after(image, source)
    shift = float(np.asarray(after.convert("L")).mean() - np.asarray(before.convert("L")).mean())
    ok = shift <= p["max"] if "max" in p else shift >= p["min"]
    return ok, {"brightness_shift": round(shift, 1), **{k: p[k] for k in ("max", "min") if k in p}}


def check_size(image, p, ctx):
    """The result has the pixel size of the source it was made from."""
    source = source_of(ctx)
    if not source:
        return None, {"why": "no source image to compare with"}
    got, want = Image.open(image).size, Image.open(source).size
    return got == want, {"source": list(want), "result": list(got)}


def check_same(image, p, ctx):
    """Two renders of one request with one seed are the same picture, pixel for pixel."""
    other = ctx.get("pair")
    if not other:
        return None, {"why": "no second render to compare with"}
    a, b = load_rgb(image), load_rgb(other)
    same = a.shape == b.shape and bool((a == b).all())
    differing = None if a.shape != b.shape else round(100.0 * float((a != b).any(-1).mean()), 3)
    return same, {"pixels_differing_pct": differing}


def main_colour(image, box):
    """The colour family most of a box's clearly coloured pixels belong to, or None when few are coloured."""
    arr = load_rgb(image)
    inside = box_mask(arr.shape, [box])
    counts = {fam: int((family_mask(arr, fam) & inside).sum()) for fam in FAMILIES}
    best = max(counts, key=counts.get)
    return best if counts[best] > 0.05 * inside.sum() else None


def added_detail(image, source, box=None):
    """How the fine detail of the part an edit added compares with the textured rest of the picture.

    Something pasted in often looks wrong because it is smoother, or far busier,
    than the photo around it. Returns the ratio against the busier 40% of the
    scene, and the added part's share of the frame, or None with a reason when
    the edit added nothing small enough to compare (a restyle changes everything).
    An added part with exactly the scene's grain measures about 0.8, not 1.

    This is a note, not a verdict: its limits come from 9 renders across 3
    scenes (docs/12-imagegen-eval.md).
    """
    before, after, _ = before_after(image, source)
    moved = changed_mask(before, after)
    if box is not None:
        # A marked-area edit leaves everything outside its box untouched, so the added thing is inside it.
        # Without a box an image model redraws much of the picture and the largest change is often not the addition.
        moved &= box_mask(moved.shape, [box])
    lab, n = measure.ndimage.label(measure.ndimage.binary_opening(moved, iterations=2))
    if n == 0:
        return None, "nothing was added"
    sizes = measure.ndimage.sum(moved, lab, range(1, n + 1))
    obj = measure.ndimage.binary_fill_holes(lab == (1 + int(np.argmax(sizes))))
    share = float(obj.mean())
    if share > ADDED_SHARE_MAX or share < 0.0005:
        return None, f"the change covers {share:.0%} of the picture, so it is not one added thing"
    reach = max(6, int(0.04 * min(obj.shape)))
    scene = ~measure.ndimage.binary_dilation(obj, iterations=reach)
    gray = np.asarray(after.convert("L")).astype(float)
    fine = np.abs(gray - measure.ndimage.gaussian_filter(gray, 1.0))
    texture = measure.ndimage.gaussian_filter(fine, 4)
    busy = scene & (texture > np.percentile(texture[scene], 60))
    if busy.sum() < 100:
        return None, "the rest of the picture has no texture to compare with"
    return {"ratio": round(float(fine[obj].mean() / max(fine[busy].mean(), 1e-6)), 2), "share": round(share, 4)}, None


# An edit that changes more than this share of the frame is a restyle or relight, not one added thing.
ADDED_SHARE_MAX = 0.4
# The added part's detail against the scene's, outside which the kit notes that it may look pasted in.
# A balloon a person failed as not fitting measured 0.46 to 0.48; a matched grain measures about 0.8.
# A frame a person called too detailed measured 12.3, one they called better 9.2.
ADDED_SMOOTH_BELOW, ADDED_BUSY_ABOVE = 0.65, 10.0


def added_note(image, source, box):
    """One sentence when the part added inside a marked area stands out from the scene, else None."""
    got, _ = added_detail(image, source, box)
    if not got:
        return None
    if got["ratio"] < ADDED_SMOOTH_BELOW:
        return (f"The added part is smoother than the rest of the picture ({got['ratio']} of its detail), "
                "so it may look pasted in.")
    if got["ratio"] > ADDED_BUSY_ABOVE:
        return (f"The added part is far more detailed than the rest of the picture ({got['ratio']} times), "
                "so it may stand out.")
    return None


CHECKS = {
    "count": check_count, "layout": check_layout, "text": check_text, "hue": check_hue,
    "preserve": check_preserve, "changed": check_changed, "calm": check_calm, "exact_outside": check_exact_outside,
    "structure": check_structure, "luma": check_luma, "size": check_size, "same": check_same,
    "recolour": check_recolour, "continuous": check_continuous, "local": check_local, "digits": check_digits,
}
# How far each check type's result can be trusted. Only a deterministic instrument is "measured";
# a learned model (a VLM, or a detector such as a segmenter) is "vlm" at best, so it can never give a
# plain pass. Every check type must be listed, so a new one cannot become a measurement by omission.
LEVELS = {
    "count": "measured", "layout": "measured", "text": "measured", "hue": "measured",
    "preserve": "measured", "changed": "measured", "calm": "measured", "exact_outside": "measured",
    "structure": "measured", "luma": "measured", "size": "measured", "same": "measured",
    "recolour": "measured", "continuous": "measured", "local": "measured",
    "digits": "vlm",            # SAM 3 is a learned detector: its count is a model's read, never a measurement
}


if set(LEVELS) != set(CHECKS):
    raise RuntimeError(f"check types without a trust level: {sorted(set(CHECKS) ^ set(LEVELS))}")


def add_check(kind, fn, level):
    """Register a check type from outside this file, with how far it can be trusted."""
    CHECKS[kind] = fn
    LEVELS[kind] = level


def run(check, image, ctx):
    kind = check["type"]
    level = LEVELS[kind]
    try:
        ok, detail = CHECKS[kind](image, check, ctx)
    except Exception as err:       # a scorer that crashes must not look like a failed image
        ok, detail = None, {"why": f"the check itself failed: {type(err).__name__}: {err}", "crashed": True}
    return {"type": kind, "level": level, "gate": check.get("gate", True), "pass": ok, "detail": detail}


def status_of(results, verdict=None):
    """One word for a render, from its checks. Only measurements can produce a plain pass or fail.

    error         the render made no image (set by the caller, never here)
    fail          a measured check failed
    unmeasurable  a measured check could not read this image
    vlm-fail      measurements passed, a vision model's gating read said no
    vlm-pass      nothing measured failed, and the deciding read was a vision model's
    needs-human   every automatic check passed and a person has not judged it yet
    human-pass, human-fail   a person's recorded verdict
    pass          every gating check was a measurement and passed
    """
    gates = [r for r in results if r["gate"]]
    if not gates:
        return "unmeasurable"
    measured =[r for r in gates if r["level"] == "measured"]
    vlm = [r for r in gates if r["level"] == "vlm"]
    human = [r for r in gates if r["level"] == "human"]
    if any(r["pass"] is False for r in measured):
        return "fail"
    if any(r["pass"] is None for r in measured):
        return "unmeasurable"
    if any(r["pass"] is False for r in vlm) and not (human and verdict):
        return "vlm-fail"
    if human:
        return {"pass": "human-pass", "fail": "human-fail"}.get(verdict, "needs-human")
    if any(r["pass"] is None for r in vlm):
        return "unmeasurable"
    return "vlm-pass" if vlm else "pass"


# Usable on evidence a person can check. A vlm-pass is reported beside these and never counted with them.
GOOD = ("pass", "human-pass")
