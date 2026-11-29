#!/usr/bin/env python3
"""Model-free checks of the image-generation eval itself.

An eval is only worth trusting if each of its checks can fail. This draws small
pictures with known answers and proves that every check passes the right one,
fails the wrong one, and says "cannot tell" instead of guessing. It then runs the
harness end to end on the studio's stand-in engine. No model loads. Exit 0 = all passed.

    .venv/bin/python probe/imagegen/selftest.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))

import checks  # noqa: E402
import run as harness  # noqa: E402

TMP = pathlib.Path(tempfile.mkdtemp(prefix="imagegen-selftest-"))
RESULTS = []
RED, BLUE, GREEN, YELLOW = (220, 38, 38), (37, 99, 235), (22, 163, 74), (234, 179, 8)


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), str(detail)))


def picture(name, draw_fn, size=(400, 300), bg=(255, 255, 255)):
    im = Image.new("RGB", size, bg)
    draw_fn(ImageDraw.Draw(im))
    path = TMP / f"{name}.png"
    im.save(path)
    return path


def verdict(kind, image, sources=(), pair=None, **params):
    return checks.run({"type": kind, **params}, image, {"sources": [str(s) for s in sources], "vlm": False, "pair": pair})


def dots(n, color=RED):
    return lambda d: [d.ellipse((30 + 70 * i, 120, 80 + 70 * i, 170), fill=color) for i in range(n)]


# count
five = picture("five", dots(5))
check("count: five red dots pass as five", verdict("count", five, color="red", n=5)["pass"] is True)
check("count: five red dots fail as four", verdict("count", five, color="red", n=4)["pass"] is False)
check("count: five red dots are not five blue ones", verdict("count", five, color="blue", n=5)["pass"] is False)
rng = np.random.default_rng(7)
busy = TMP / "busy.png"
Image.fromarray(rng.integers(0, 255, (300, 400, 3), dtype=np.uint8)).save(busy)
check("count: a busy background is 'cannot tell', never a pass or a fail",
      verdict("count", busy, color="red", n=5)["pass"] is None)
blank = picture("blank", lambda d: None)
check("count: a blank image fails", verdict("count", blank, color="red", n=5)["pass"] is False)

# layout
left_right = picture("lr", lambda d: (d.rectangle((40, 100, 140, 200), fill=RED), d.ellipse((260, 100, 360, 200), fill=BLUE)))
rule = dict(objects={"cube": "red", "sphere": "blue"}, rules=[["cube", "left_of", "sphere"]])
check("layout: red left of blue passes", verdict("layout", left_right, **rule)["pass"] is True)
flipped = picture("rl", lambda d: (d.rectangle((260, 100, 360, 200), fill=RED), d.ellipse((40, 100, 140, 200), fill=BLUE)))
check("layout: red right of blue fails", verdict("layout", flipped, **rule)["pass"] is False)
only_red = picture("onlyred", lambda d: d.rectangle((40, 100, 140, 200), fill=RED))
check("layout: a missing object fails", verdict("layout", only_red, **rule)["pass"] is False)
two_red = picture("twored", lambda d: (d.rectangle((20, 100, 110, 190), fill=RED), d.rectangle((130, 100, 220, 190), fill=RED),
                                       d.ellipse((280, 100, 370, 190), fill=BLUE)))
check("layout: two of an object that was asked for once fails", verdict("layout", two_red, **rule)["pass"] is False)
corners = picture("corners", lambda d: (d.rectangle((20, 20, 90, 90), fill=YELLOW), d.rectangle((310, 210, 380, 280), fill=GREEN)))
corner_rule = dict(objects={"star": "yellow", "square": "green"}, rules=[["star", "in", "top-left"], ["square", "in", "bottom-right"]])
check("layout: objects in the asked corners pass", verdict("layout", corners, **corner_rule)["pass"] is True)
wrong_corners = picture("wrongcorners", lambda d: (d.rectangle((310, 20, 380, 90), fill=YELLOW), d.rectangle((310, 210, 380, 280), fill=GREEN)))
check("layout: an object in the wrong corner fails", verdict("layout", wrong_corners, **corner_rule)["pass"] is False)
stacked = picture("stacked", lambda d: (d.ellipse((150, 20, 250, 120), fill=BLUE), d.rectangle((150, 170, 250, 270), fill=RED)))
above = dict(objects={"circle": "blue", "square": "red"}, rules=[["circle", "above", "square"]])
check("layout: above passes when it is above", verdict("layout", stacked, **above)["pass"] is True)
check("layout: above fails when they are side by side", verdict("layout", left_right, **above)["pass"] is False)

# text, read by Apple Vision
font = ImageFont.load_default(size=96)
sign = picture("sign", lambda d: d.text((60, 90), "OPEN", fill=(0, 0, 0), font=font), size=(500, 300))
if shutil.which("mac-ocr"):
    check("text: OPEN is read as OPEN", verdict("text", sign, text="OPEN")["pass"] is True)
    check("text: OPEN is not CLOSED", verdict("text", sign, text="CLOSED")["pass"] is False)
    check("text: a blank image has no text", verdict("text", blank, text="OPEN")["pass"] is False)
    two = picture("two", lambda d: (d.text((30, 30), "DAILY", fill=(0, 0, 0), font=font), d.text((30, 160), "BREAD", fill=(0, 0, 0), font=font)), size=(500, 300))
    check("text: the right words in the wrong order fail", verdict("text", two, text="BREAD DAILY")["pass"] is False)
else:
    check("text: without mac-ocr the answer is 'cannot tell'", verdict("text", sign, text="OPEN")["pass"] is None)
check("text: tokens keep a price whole", checks.tokens('reads "$24.99" today.') == ["READS", "$24.99", "TODAY"])

# a scene, and edits of it
def scene(d):
    d.rectangle((0, 200, 400, 300), fill=(150, 110, 70))
    d.rectangle((60, 120, 140, 220), fill=RED)
    d.ellipse((250, 60, 330, 140), fill=GREEN)
    for i in range(0, 400, 20):
        d.line((i, 0, i, 40), fill=(90, 90, 90), width=2)


MUG = [0.15, 0.4, 0.2, 0.34]
before = picture("before", scene, bg=(200, 205, 210))


def edited(name, change):
    im = Image.open(before).copy()
    change(ImageDraw.Draw(im), im)
    path = TMP / f"{name}.png"
    im.save(path)
    return path


recoloured = edited("recoloured", lambda d, im: d.rectangle((60, 120, 140, 220), fill=BLUE))
brighter = edited("brighter", lambda d, im: im.paste(Image.eval(im, lambda v: min(255, v + 60))))
darker = edited("darker", lambda d, im: im.paste(Image.eval(im, lambda v: v // 3)))
one_pixel = edited("onepixel", lambda d, im: (d.rectangle((60, 120, 140, 220), fill=BLUE), im.putpixel((390, 290), (0, 0, 0))))

check("hue: the recoloured object is blue", verdict("hue", recoloured, family="blue", box=MUG, min=50)["pass"] is True)
check("hue: the untouched object is not blue", verdict("hue", before, family="blue", box=MUG, min=50)["pass"] is False)
check("hue: an upper limit catches colour that should be gone", verdict("hue", before, family="red", box=MUG, max=5)["pass"] is False)
check("preserve: an edit inside the box leaves the rest alone", verdict("preserve", recoloured, [before], boxes=[MUG], max=2)["pass"] is True)
check("preserve: a change across the whole image fails", verdict("preserve", brighter, [before], boxes=[MUG], max=2)["pass"] is False)
check("preserve: with no source it cannot tell", verdict("preserve", recoloured, [], boxes=[MUG], max=2)["pass"] is None)
check("changed: an edit that did nothing fails", verdict("changed", before, [before], box=MUG, min=5)["pass"] is False)
check("changed: a real edit passes", verdict("changed", recoloured, [before], box=MUG, min=5)["pass"] is True)
got = verdict("exact_outside", recoloured, [before], region=MUG)
check("exact_outside: a change kept inside the area passes with 0 pixels outside",
      got["pass"] is True and got["detail"]["pixels_changed_outside"] == 0, got["detail"])
got = verdict("exact_outside", one_pixel, [before], region=MUG)
check("exact_outside: one changed pixel far outside the area fails",
      got["pass"] is False and got["detail"]["pixels_changed_outside"] == 1, got["detail"])
small = TMP / "small.png"
Image.open(recoloured).resize((200, 150)).save(small)
check("exact_outside: a result of another size fails", verdict("exact_outside", small, [before], region=MUG)["pass"] is False)
check("structure: a darker copy keeps the layout", verdict("structure", darker, [before], min=0.6)["pass"] is True)
check("structure: an unrelated image does not", verdict("structure", busy, [before], min=0.6)["pass"] is False)
check("luma: a darker copy is darker", verdict("luma", darker, [before], max=-30)["pass"] is True)
check("luma: the same image is not darker", verdict("luma", before, [before], max=-30)["pass"] is False)
check("size: a same-sized result passes", verdict("size", recoloured, [before])["pass"] is True)
check("size: a smaller result fails", verdict("size", small, [before])["pass"] is False)
check("same: a picture equals itself", verdict("same", before, pair=str(before))["pass"] is True)
check("same: one pixel of difference is not the same", verdict("same", one_pixel, pair=str(recoloured))["pass"] is False)
check("a check that crashes is 'cannot tell', not a pass", verdict("count", TMP / "missing.png", color="red", n=1)["pass"] is None)
check("vlm: with reads off it cannot tell", verdict("vlm", before, question="?", expect=["yes"])["pass"] is None)


# status words
def row(level, ok, gate=True):
    return {"type": level, "level": level, "gate": gate, "pass": ok, "detail": {}}


status = checks.status_of
check("status: all measured gates pass -> pass", status([row("measured", True)]) == "pass")
check("status: a measured fail wins over everything", status([row("measured", False), row("vlm", True), row("human", None)]) == "fail")
check("status: a measured 'cannot tell' is unmeasurable", status([row("measured", None), row("vlm", True)]) == "unmeasurable")
check("status: a vision model can never produce a plain pass", status([row("measured", True), row("vlm", True)]) == "vlm-pass")
check("status: a vision model's no is vlm-fail", status([row("vlm", False)]) == "vlm-fail")
check("status: an advisory read does not decide", status([row("measured", True), row("vlm", False, gate=False)]) == "pass")
check("status: a human slot waits for a person", status([row("vlm", True), row("human", None)]) == "needs-human")
check("status: a recorded verdict is kept", status([row("human", None)], "fail") == "human-fail")
check("status: no gating check at all is unmeasurable", status([row("vlm", True, gate=False)]) == "unmeasurable")
check("needs-human and unmeasurable are not counted as usable",
      "needs-human" not in checks.GOOD and "unmeasurable" not in checks.GOOD)

# transitions between two runs
moves = [(("fail", "pass"), "fixed"), (("pass", "fail"), "regressed"), (("pass", "pass"), "holding"),
         (("fail", "fail"), "persisting"), (("fail", "unmeasurable"), "changed, still not usable"),
         ((None, "pass"), "new"), (("vlm-fail", "vlm-pass"), "fixed"), (("pass", "needs-human"), "regressed")]
for (a, b), want in moves:
    check(f"compare: {a} -> {b} is '{want}'", harness.transition(a, b) == want, harness.transition(a, b))

# the task file
spec = harness.load_spec()
ids = [t["id"] for t in spec["tasks"]]
check("tasks: every id is unique", len(ids) == len(set(ids)))
check("tasks: every check type exists", all(c["type"] in checks.CHECKS for t in spec["tasks"] for c in t["checks"]))
check("tasks: every task has a check that decides it", all(any(c.get("gate", True) for c in t["checks"]) for t in spec["tasks"]))
check("tasks: every source file is in the repo",
      all((HERE / s["file"]).is_file() for s in spec["sources"].values() if "file" in s))
check("tasks: every named source exists", all(s in spec["sources"] for t in spec["tasks"] for s in t.get("sources", [])))
boxes = [b for t in spec["tasks"] for c in t["checks"] for b in ([c[k] for k in ("box", "region") if k in c] + c.get("boxes", []))]
boxes += [t["area"] for t in spec["tasks"] if "area" in t]
check("tasks: every box sits inside the image", all(0 <= x and 0 <= y and x + w <= 1.001 and y + h <= 1.001 for x, y, w, h in boxes))
check("tasks: an area task checks the same area it marks",
      all(c["region"] == t["area"] for t in spec["tasks"] if "area" in t for c in t["checks"] if c["type"] == "exact_outside"))


class Args:
    set = stacks = tasks = classes = seeds = None


for name in spec["sets"]:
    args = Args()
    args.set = name
    jobs = harness.plan(spec, args)
    check(f"plan: set '{name}' sends no rework to a tool that cannot rework",
          all(not (j["task"]["kind"] == "edit" and spec["stacks"][j["stack"]]["path"] != "kit") for j in jobs) and jobs)
    check(f"plan: set '{name}' has no render twice", len({j["key"] for j in jobs}) == len(jobs))

# the harness, end to end, on the stand-in engine
run_dir = TMP / "run"
cmd = [sys.executable, str(HERE / "run.py"), "run", "--fake", "--tasks", "A2,X1", "--stacks", "kit-klein", "--seeds", "2",
       "--run-dir", str(run_dir)]
first = subprocess.run(cmd, capture_output=True, text=True)
rows = harness.read_rows(run_dir) if (run_dir / "results.jsonl").is_file() else {}
check("harness: a stand-in run writes one row per render", first.returncode == 0 and len(rows) == 4, first.stderr[-300:])
check("harness: a flat stand-in picture never passes", rows and all(r["status"] == "fail" for r in rows.values()),
      [r["status"] for r in rows.values()])
check("harness: every row names its image, and the image exists",
      rows and all(pathlib.Path(r["image"]).is_file() for r in rows.values()))
second = subprocess.run(cmd, capture_output=True, text=True)
check("harness: a second run draws nothing again", "4 already done, 0 to do" in second.stdout, second.stdout[:200])
check("harness: the run leaves a summary", (run_dir / "summary.md").is_file() and "A2" in (run_dir / "summary.md").read_text())
if rows:
    other = TMP / "run2"
    shutil.copytree(run_dir, other)
    flipped_rows = list(rows.values())
    flipped_rows[0] = dict(flipped_rows[0], status="pass")
    (other / "results.jsonl").write_text("".join(json.dumps(r) + "\n" for r in flipped_rows))
    cmp_out = subprocess.run([sys.executable, str(HERE / "run.py"), "compare", str(run_dir), str(other)], capture_output=True, text=True)
    check("harness: compare reports the one render that got fixed", "fixed: 1" in cmp_out.stdout and "persisting: 3" in cmp_out.stdout,
          cmp_out.stdout[:200] + cmp_out.stderr[-200:])
    back = subprocess.run([sys.executable, str(HERE / "run.py"), "compare", str(other), str(run_dir)], capture_output=True, text=True)
    check("harness: and the other way round it is a regression", "regressed: 1" in back.stdout, back.stdout[:200])

# `lm imagine` keeps a test run out of the person's history
probe_history = TMP / "history.jsonl"
probe_history.write_text(json.dumps({"ts": "2026-01-01T00:00:00Z", "prompt": "selftest-marker-row", "model": "klein", "steps": 4,
                                     "seed": 1, "output": "/nowhere.png", "bytes": 1024, "ms": 1000, "kind": "gen"}) + "\n")
shown = subprocess.run([str(ROOT / "bin" / "imagine"), "history"], capture_output=True, text=True,
                       env={**os.environ, "IMAGINE_HISTORY": str(probe_history)})
check("lm imagine reads the history file a test run points it at", "selftest-marker-row" in shown.stdout, shown.stderr[-200:])

shutil.rmtree(TMP, ignore_errors=True)
failed = [r for r in RESULTS if not r[1]]
for name, ok, detail in RESULTS:
    print(("ok   " if ok else "FAIL ") + name + ("" if ok or not detail else "  [" + detail[:200] + "]"))
print(f"{len(RESULTS) - len(failed)}/{len(RESULTS)} passed")
sys.exit(1 if failed else 0)
