#!/usr/bin/env python3
"""Proof that a generated image shows what its truth file says.

A vision case is only as good as its answer key. A generator bug that draws six
circles under a truth of seven makes every honest model look wrong and every
lucky one look right, and no scorer can notice, because the scorer only reads the
truth. Each proof here reads the picture back with a plain instrument (connected
pixels, a bar's measured height, Apple Vision text and the colour beside a label)
and compares that with the truth. A proof never reuses the generator's own layout
constants, so a drawing mistake cannot agree with itself.

    prove(case_id, folder) -> {"ok": True | False | None, "why": str}

`ok` is None when the instrument is missing (no mac-ocr). Cases without a proof
are listed by `unproved()`, so the gap stays visible.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage


def _rgb(folder, name="image.png"):
    return np.asarray(Image.open(Path(folder) / name).convert("RGB")).astype(int)


def _truth(folder):
    return json.loads((Path(folder) / "truth.json").read_text())


def _ocr(folder, name="image.png"):
    """Apple Vision's lines as (text, x0, y0, x1, y1) in pixels, top-left origin, or None without mac-ocr."""
    if not shutil.which("mac-ocr"):
        return None
    path = Path(folder) / name
    out = subprocess.run(["mac-ocr", "--format", "jsonl", str(path)], capture_output=True, text=True, timeout=60)
    w, h = Image.open(path).size
    lines = []
    for raw in out.stdout.splitlines():
        if not raw.strip().startswith("{"):
            continue
        for ob in json.loads(raw).get("observations", []):
            b = ob["boundingBox"]
            lines.append((ob["text"], b["x"] * w, b["y"] * h, (b["x"] + b["width"]) * w, (b["y"] + b["height"]) * h))
    return lines


def _norm(text):
    return re.sub(r"[^A-Z0-9$.+-]", "", text.upper())


def _blobs(mask, min_px=30):
    lab, n = ndimage.label(mask)
    if not n:
        return 0
    return int((np.bincount(lab.ravel())[1:] >= min_px).sum())


def _family(arr):
    """Per pixel: 'red', 'green', 'blue' when clearly that colour, else ''."""
    r, g, b = arr[..., 0], arr[..., 1], arr[..., 2]
    mx, mn = arr.max(-1), arr.min(-1)
    vivid = (mx - mn) > 80
    out = np.full(arr.shape[:2], "", dtype=object)
    out[vivid & (r == mx)] = "red"
    out[vivid & (g == mx)] = "green"
    out[vivid & (b == mx)] = "blue"
    return out


def _vivid(arr, hue):
    return _family(arr) == hue


def _row_lines(lines):
    return [(_norm(t).lstrip("."), t, x0, y0, x1, y1) for t, x0, y0, x1, y1 in lines if _norm(t)]


# ---- the proofs

def c01(folder):
    t, arr = _truth(folder), _rgb(folder)
    n = _blobs(arr.max(-1) < 100)
    return n == t["count"], f"{n} dark discs on the image, truth {t['count']}"


def c03(folder):
    t, arr = _truth(folder), _rgb(folder)
    fam = _family(arr)
    per = {c: _blobs(fam == c) for c in ("red", "green", "blue")}
    ok = per[t["color"]] == t["count"] and sum(per.values()) == t["total"]
    return ok, f"squares by colour {per}, truth {t['color']}={t['count']} of {t['total']}"


def _text_present(folder, want):
    lines = _ocr(folder)
    if lines is None:
        return None, "mac-ocr is not installed"
    read = _norm(" ".join(t for t, *_ in lines))
    return _norm(want) in read, f"Apple Vision read {read[:80]!r}, truth {want!r}"


def t01(folder):
    """The build ID: exactly the token Apple Vision reads after "Build ID:", not any text that contains the truth.

    The ID alphabet has no O or I, so Apple Vision reading 0 as O or 1 as I is folded back.
    """
    lines = _ocr(folder)
    if lines is None:
        return None, "mac-ocr is not installed"
    want = _norm(_truth(folder)["text"])
    for text, *_ in lines:
        m = re.search(r"BUILD\s*ID\W*([A-Z0-9-]+)", text.upper())
        if m:
            got = _norm(m.group(1)).replace("O", "0").replace("I", "1")
            return got == want, f"read {got!r} after Build ID, truth {want!r}"
    return False, "Apple Vision found no Build ID line"


def t03(folder):
    """Every word drawn, and nothing more: Apple Vision's tokens must equal the truth's tokens exactly."""
    lines = _ocr(folder)
    if lines is None:
        return None, "mac-ocr is not installed"
    got = " ".join(t for t, *_ in lines).upper().split()
    want = _truth(folder)["tokens"]
    return got == want, f"read {got}, truth {want}"


def b01(folder):
    """The Units cell on Halvorsen's row: the number Apple Vision reads under the Units header, on that row."""
    t, lines = _truth(folder), _ocr(folder)
    if lines is None:
        return None, "mac-ocr is not installed"
    rows = _row_lines(lines)
    head = next((r for r in rows if r[0] == "UNITS"), None)
    name = next((r for r in rows if r[0] == _norm(t["row"])), None)
    if not head or not name:
        return False, "could not find the Units header or the row name"
    cy = (name[3] + name[5]) / 2
    cells = [r for r in rows if r[0].isdigit() and r[2] < head[4] + 20 and r[4] > head[2] - 20 and r[3] < cy < r[5]]
    got = cells[0][0] if cells else None
    return got == str(t["value"]), f"read {got!r} under Units on {t['row']}'s row, truth {t['value']}"


def g01(folder):
    """The Thu bar's top, converted to a value through the axis labels Apple Vision reads (0 and the highest tick)."""
    t, lines, arr = _truth(folder), _ocr(folder), _rgb(folder)
    if lines is None:
        return None, "mac-ocr is not installed"
    rows = _row_lines(lines)
    label = next((r for r in rows if r[0] == _norm(t["label"])), None)
    ticks = sorted(((int(r[0]), (r[3] + r[5]) / 2) for r in rows if r[0].isdigit() and r[4] < arr.shape[1] * 0.2),
                   key=lambda p: p[0])
    if not label or len(ticks) < 2:
        return False, "could not find the bar's label or two axis ticks"
    (v0, y0), (v1, y1) = ticks[0], ticks[-1]
    x = int((label[2] + label[4]) / 2)
    col = np.nonzero(_vivid(arr[:, x - 3:x + 4], "blue").any(axis=1))[0]
    if not len(col):
        return False, f"no bar above {t['label']}"
    value = v0 + (col.min() - y0) * (v1 - v0) / (y1 - y0)
    return abs(value - t["value"]) <= 1.5, f"{t['label']} bar measures {value:.1f}, truth {t['value']}"


def _states(folder, hue):
    """For each option label, whether a vivid patch of `hue` sits anywhere on its row.

    Apple Vision sometimes reads a checkbox as a bullet and folds it into the label's box,
    so the whole row is searched, not only the space beside the text.
    """
    lines, arr = _ocr(folder), _rgb(folder)
    if lines is None:
        return None
    mask = _vivid(arr, hue)
    states = {}
    for key, text, x0, y0, x1, y1 in _row_lines(lines):
        band = mask[max(0, int(y0) - 4):int(y1) + 4]
        states[re.sub(r"^[^A-Za-z0-9]+", "", text).strip()] = int(band.sum()) > 40
    return states


def u01(folder):
    t, states = _truth(folder), _states(folder, "blue")
    if states is None:
        return None, "mac-ocr is not installed"
    on = sorted(k for k, v in states.items() if v)
    return on == sorted(t["checked"]), f"filled boxes beside {on}, truth {t['checked']}"


def u04(folder):
    t, states = _truth(folder), _states(folder, "green")
    if states is None:
        return None, "mac-ocr is not installed"
    on = sorted(k for k, v in states.items() if v)
    return on == sorted(t["on"]), f"green toggles beside {on}, truth {t['on']}"


def u02(folder):
    """The disabled button is the one label whose button behind it is not blue."""
    t, lines, arr = _truth(folder), _ocr(folder), _rgb(folder)
    if lines is None:
        return None, "mac-ocr is not installed"
    blue = _vivid(arr, "blue")
    share = {text.strip(): float(blue[int(y0) - 10:int(y1) + 10, int(x0) - 20:int(x1) + 20].mean())
             for text, x0, y0, x1, y1 in lines}
    grey = sorted(k for k, v in share.items() if v < 0.2)
    return grey == [t["disabled"]], f"buttons that are not blue: {grey}, truth {t['disabled']}"


def u03(folder):
    """The selected tab is the one label drawn in blue ink."""
    t, lines, arr = _truth(folder), _ocr(folder), _rgb(folder)
    if lines is None:
        return None, "mac-ocr is not installed"
    blue = _vivid(arr, "blue")
    inked = sorted(text.strip() for text, x0, y0, x1, y1 in lines if blue[int(y0):int(y1), int(x0):int(x1)].sum() > 20)
    return inked == [t["selected"]], f"labels in blue ink: {inked}, truth {t['selected']}"


PROOFS = {"C01": c01, "C03": c03, "T01": t01, "T03": t03, "B01": b01, "G01": g01,
          "U01": u01, "U02": u02, "U03": u03, "U04": u04}


def prove(case_id, folder):
    fn = PROOFS.get(case_id)
    if fn is None:
        return {"ok": None, "why": "no proof for this case"}
    try:
        ok, why = fn(folder)
    except Exception as err:          # a proof that crashes proves nothing either way
        return {"ok": False, "why": f"the proof itself failed: {type(err).__name__}: {err}"}
    return {"ok": None if ok is None else bool(ok), "why": why}


def unproved(case_ids):
    return [c for c in case_ids if c not in PROOFS]
