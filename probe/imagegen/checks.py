#!/usr/bin/env python3
"""The checks that decide whether a generated image did what was asked.

Each check looks at one rendered image and answers pass, fail, or cannot tell.
Almost all of them measure pixels or read text with Apple Vision, so the answer
does not depend on any model's opinion. The two that are not measurements say
so in their `level`: `vlm` is a local vision model's read, `human` is a person.

    run(check, image, ctx) -> {"type", "level", "gate", "pass", "detail"}

`pass` is True, False, or None. None means the instrument could not measure this
image (a busy background, a missing tool); it never counts as a pass.
`ctx` carries the source images of an edit and whether vision reads are allowed.
"""
import importlib.util
import json
import pathlib
import re
import shutil
import subprocess

import numpy as np
from PIL import Image, ImageFilter

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# The same pixel measurer that `see count` runs, so a count here and a count there agree.
measure = _load("measure", ROOT / "lib" / "measure.py")

# Hue families in degrees. A pixel belongs to one only when it is clearly coloured.
FAMILIES = {
    "red": [(345, 360), (0, 15)], "orange": [(15, 40)], "yellow": [(40, 65)], "green": [(65, 170)],
    "cyan": [(170, 200)], "blue": [(200, 260)], "purple": [(260, 300)], "pink": [(300, 345)],
}
MIN_SAT, MIN_VAL = 0.35, 0.2
# A pixel counts as changed when any channel moved by more than this, after a light blur
# that removes the fine noise every pass through an image model adds.
CHANGE_TOL = 20
# Share of the frame's edge that must be one colour before objects can be told from background.
PLAIN_BORDER = 0.85


def load_rgb(path):
    return np.asarray(Image.open(path).convert("RGB"))


def box_px(box, width, height):
    """A box given as left, top, width, height shares of the image, in pixels: (x0, y0, x1, y1)."""
    x, y, w, h = box
    return (max(0, int(round(x * width))), max(0, int(round(y * height))),
            min(width, int(round((x + w) * width))), min(height, int(round((y + h) * height))))


def pad_box(box, pad):
    x, y, w, h = box
    return [max(0.0, x - w * pad), max(0.0, y - h * pad), min(1.0, w * (1 + 2 * pad)), min(1.0, h * (1 + 2 * pad))]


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
        o["color"] = measure.name_color(o["rgb"])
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
    """How much edge there is in each cell of a coarse grid: the image's layout, without its colours."""
    gray = np.asarray(Image.fromarray(arr).convert("L").resize((cells * 8, cells * 8), Image.LANCZOS)).astype(float)
    gy, gx = np.gradient(gray)
    mag = np.hypot(gx, gy)
    return mag.reshape(cells, 8, cells, 8).mean(axis=(1, 3))


def source_of(ctx, ref="source"):
    sources = ctx.get("sources") or []
    index = 0 if ref == "source" else int(ref)
    return sources[index] if index < len(sources) else None


# The checks. Each returns (pass, detail).

def check_count(image, p, ctx):
    """Exactly N objects of one colour on a plain background, counted by measurement."""
    arr = measure.load(image)
    objs, why = objects(arr)
    if objs is None:
        return None, {"why": why}
    h, w = arr.shape[:2]
    res = measure.job_count(arr, p.get("color"), max(measure.default_min_area(arr), int(0.0005 * h * w)), False)
    detail = {"want": p["n"], "counted": res["answer"], "objects_of_any_colour": len(objs), "why": res["why"]}
    if res["ambiguous"]:
        lo, hi = res["range"]
        detail["range"] = [lo, hi]
        return (None if lo <= p["n"] <= hi else False), detail
    return res["answer"] == p["n"], detail


def check_layout(image, p, ctx):
    """Named coloured objects sit where the prompt put them: left of, above, or in a corner."""
    arr = measure.load(image)
    objs, why = objects(arr)
    if objs is None:
        return None, {"why": why}
    picked, problems = {}, []
    for name, color in p["objects"].items():
        same = sorted((o for o in objs if o["color"] == color and o["share"] >= 0.005), key=lambda o: -o["area"])
        if not same:
            problems.append(f"no {color} object")
            continue
        picked[name] = same[0]
        rivals = [o for o in same[1:] if o["area"] >= 0.25 * same[0]["area"]]
        if rivals and p.get("one_each", True):
            problems.append(f"{1 + len(rivals)} {color} objects, wanted one")
    for a, rel, b in p.get("rules", []):
        if a not in picked or (rel != "in" and b not in picked):
            continue
        oa = picked[a]
        if rel == "left_of" and not oa["cx"] < picked[b]["cx"] - 0.05:
            problems.append(f"{a} is not left of {b}")
        elif rel == "above" and not oa["cy"] < picked[b]["cy"] - 0.05:
            problems.append(f"{a} is not above {b}")
        elif rel == "in":
            want_x, want_y = ("left" in b, "top" in b)
            if (oa["cx"] < 0.5) != want_x or (oa["cy"] < 0.5) != want_y:
                problems.append(f"{a} is not in the {b}")
    return not problems, {"problems": problems, "objects": public(objs)}


def ocr_text(image):
    """The text Apple Vision reads in the image, or None when the reader is not installed."""
    if not shutil.which("mac-ocr"):
        return None
    out = subprocess.run(["mac-ocr", "--format", "jsonl", str(image)], capture_output=True, text=True, timeout=60)
    lines = [json.loads(line) for line in out.stdout.splitlines() if line.strip().startswith("{")]
    return "\n".join(row.get("text", "") for row in lines)


def tokens(text):
    return [t.strip(".") for t in re.findall(r"[A-Z0-9$.']+", text.upper()) if t.strip(".")]


def check_text(image, p, ctx):
    """The exact words asked for can be read in the image, in order, by Apple Vision."""
    read = ocr_text(image)
    if read is None:
        return None, {"why": "mac-ocr is not installed, so the text cannot be read without a model"}
    want, got = tokens(p["text"]), tokens(read)
    at, missing = 0, []
    for word in want:
        if word in got[at:]:
            at = got.index(word, at) + 1
        else:
            missing.append(word)
    extra = len(got) - (len(want) - len(missing))
    return not missing, {"want": p["text"], "read": read, "missing": missing, "other_words": max(0, extra),
                         "exact": " ".join(want) in " ".join(got)}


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
    return share <= p["max"], {"outside_changed_pct": share, "max": p["max"], "source_resized": resized}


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
    # Two pixels of slack, so a rounding difference at the cut's edge is not reported as a leak.
    cut[max(0, int((y - bh * margin) * h) - 2):min(h, int((y + bh * (1 + margin)) * h) + 3),
        max(0, int((x - bw * margin) * w) - 2):min(w, int((x + bw * (1 + margin)) * w) + 3)] = True
    area = box_mask(after.shape, [p["region"]])
    leaked = int(differs[~cut].sum())
    visible = changed_mask(Image.fromarray(before), Image.fromarray(after))
    return leaked == 0, {"pixels_changed_outside": leaked, "margin_changed_pct": pct(visible, cut & ~area),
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


def check_vlm(image, p, ctx):
    """A local vision model's answer to one closed question. A model's read, never a measurement."""
    if not ctx.get("vlm", True):
        return None, {"why": "vision reads were switched off for this run"}
    ask = p["question"] + " Give your answer on a final line that starts with ANSWER: and holds one word or number."
    try:
        out = subprocess.run([str(ROOT / "bin" / "see"), str(image), ask, "--json"],
                             capture_output=True, text=True, timeout=420)
        reply = json.loads(out.stdout)
    except (subprocess.SubprocessError, ValueError) as err:
        return None, {"why": f"the vision read failed: {err}"}
    if not reply.get("ok"):
        return None, {"why": "the vision read failed", "code": reply.get("code")}
    text = reply.get("text", "")
    said = re.findall(r"ANSWER:\s*([^\n]+)", text)
    answer = re.sub(r"[^a-z0-9]", "", said[-1].lower()) if said else ""
    if not answer:
        return None, {"why": "the model gave no ANSWER line", "reply": text[-300:]}
    wanted = [re.sub(r"[^a-z0-9]", "", str(w).lower()) for w in p["expect"]]
    return answer in wanted, {"question": p["question"], "answer": answer, "expect": p["expect"],
                              "model": reply.get("model")}


def check_human(image, p, ctx):
    """A slot for a person's verdict on what no instrument here can judge."""
    return None, {"ask": p.get("ask", "Does this look right?")}


CHECKS = {
    "count": check_count, "layout": check_layout, "text": check_text, "hue": check_hue,
    "preserve": check_preserve, "changed": check_changed, "exact_outside": check_exact_outside,
    "structure": check_structure, "luma": check_luma, "size": check_size, "same": check_same,
    "vlm": check_vlm, "human": check_human,
}
LEVELS = {"vlm": "vlm", "human": "human"}


def run(check, image, ctx):
    kind = check["type"]
    level = LEVELS.get(kind, "measured")
    try:
        ok, detail = CHECKS[kind](image, check, ctx)
    except Exception as err:       # a scorer that crashes must not look like a failed image
        ok, detail = None, {"why": f"the check itself failed: {type(err).__name__}: {err}"}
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
    if any(r["pass"] is False for r in vlm):
        return "vlm-fail"
    if human:
        return {"pass": "human-pass", "fail": "human-fail"}.get(verdict, "needs-human")
    if any(r["pass"] is None for r in vlm):
        return "unmeasurable"
    return "vlm-pass" if vlm else "pass"


GOOD = ("pass", "vlm-pass", "human-pass")


def dhash(path, size=8):
    """A 64-bit fingerprint of an image's coarse shape, for telling how different two renders are."""
    im = np.asarray(Image.open(path).convert("L").resize((size + 1, size), Image.LANCZOS)).astype(int)
    return (im[:, 1:] > im[:, :-1]).ravel()
