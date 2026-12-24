#!/usr/bin/env python3
"""Model-free checks of the image-generation eval itself.

An eval is only worth trusting if each of its checks can fail. This draws small
pictures with known answers and proves that every check passes the right one,
fails the wrong one, and says "cannot tell" instead of guessing. It then runs the
harness end to end on the studio's stand-in engine. No model loads. Exit 0 = all passed.

    .venv/bin/python probe/imagegen/selftest.py [--failures]    # --failures prints only what failed
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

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

touching = picture("touching", lambda d: ([d.ellipse((20 + 90 * i, 40, 80 + 90 * i, 100), fill=RED) for i in range(4)],
                                          d.ellipse((60, 180, 120, 240), fill=RED), d.ellipse((118, 180, 178, 240), fill=RED)))
got = verdict("count", touching, color="red", n=5)
check("count: six dots, two of them touching, never pass as five", got["pass"] is not True, got["detail"])
check("count: and as six they are 'cannot tell', with a range", verdict("count", touching, color="red", n=6)["pass"] is None)
check("count: ten wanted is outside the range, so it fails", verdict("count", touching, color="red", n=10)["pass"] is False)
unequal = picture("unequal", lambda d: [d.ellipse((x, y, x + s, y + s), fill=RED)
                                        for x, y, s in ((20, 20, 60), (130, 30, 44), (230, 40, 46), (40, 170, 80), (250, 180, 56))])
got = verdict("count", unequal, color="red", n=5)
check("count: five separate dots of unequal size are five, not 'cannot tell'", got["pass"] is True, got["detail"])
side_by_side = picture("sidebyside", lambda d: ([d.rectangle((20 + 90 * i, 40, 80 + 90 * i, 100), fill=BLUE) for i in range(3)],
                                                d.rectangle((60, 180, 180, 240), fill=BLUE)))
check("count: two squares that share an edge are not passed off as one", verdict("count", side_by_side, color="blue", n=4)["pass"] is None)
azure = picture("azure", lambda d: [d.rectangle((40 + 110 * i, 110, 120 + 110 * i, 190), fill=(61, 167, 242)) for i in range(3)])
check("count: sky-blue squares count as blue", verdict("count", azure, color="blue", n=3)["pass"] is True,
      verdict("count", azure, color="blue", n=3)["detail"])
grey_dots = picture("greydots", dots(5, (128, 128, 128)))
check("count: grey dots are not red", verdict("count", grey_dots, color="red", n=5)["pass"] is False)
streaky = picture("streaky", lambda d: (dots(5)(d), [d.line((0, y, 400, y), fill=(150, 150, 150), width=3) for y in range(0, 300, 12)]))
check("count: a background that is not plain is 'cannot tell'", verdict("count", streaky, color="red", n=5)["pass"] is None,
      checks.border_plain(checks.measure.load(streaky)))
check("pad_box: a box in the corner grows only where there is room",
      [round(v, 3) for v in checks.pad_box([0, 0, 0.3, 0.3], 0.15)] == [0, 0, 0.345, 0.345], checks.pad_box([0, 0, 0.3, 0.3], 0.15))

# layout
left_right =picture("lr", lambda d: (d.rectangle((40, 100, 140, 200), fill=RED), d.ellipse((260, 100, 360, 200), fill=BLUE)))
rule = dict(objects={"cube": "red", "sphere": "blue"}, rules=[["cube", "left_of", "sphere"]])
check("layout: red left of blue passes", verdict("layout", left_right, **rule)["pass"] is True)
flipped = picture("rl", lambda d: (d.rectangle((260, 100, 360, 200), fill=RED), d.ellipse((40, 100, 140, 200), fill=BLUE)))
check("layout: red right of blue fails", verdict("layout", flipped, **rule)["pass"] is False)
shadowed = picture("shadowed", lambda d: (d.ellipse((30, 170, 370, 230), fill=(205, 205, 210)),
                                          d.rectangle((40, 100, 140, 200), fill=RED), d.ellipse((240, 100, 340, 200), fill=BLUE)),
                   bg=(238, 238, 240))
check("layout: two objects joined by one grey shadow are still two objects", verdict("layout", shadowed, **rule)["pass"] is True,
      verdict("layout", shadowed, **rule)["detail"])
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
low_star = picture("lowstar", lambda d: (d.rectangle((20, 210, 90, 280), fill=YELLOW), d.rectangle((310, 210, 380, 280), fill=GREEN)))
check("layout: an object in the corner below the asked one fails", verdict("layout", low_star, **corner_rule)["pass"] is False)
middle = picture("middle", lambda d: (d.rectangle((150, 105, 195, 145), fill=YELLOW), d.rectangle((310, 210, 380, 280), fill=GREEN)))
check("layout: an object near the middle is not in a corner", verdict("layout", middle, **corner_rule)["pass"] is False)
backdrop = picture("backdrop", lambda d: d.rectangle((40, 100, 140, 200), fill=RED), bg=BLUE)
got = verdict("layout", backdrop, **rule)
check("layout: a blue backdrop is not the blue object that is missing", got["pass"] is False, got["detail"]["problems"])
small_rival = picture("smallrival", lambda d: (d.rectangle((20, 100, 120, 200), fill=RED), d.rectangle((150, 130, 195, 175), fill=RED),
                                               d.ellipse((280, 100, 370, 190), fill=BLUE)))
check("layout: a second object a fifth the size still counts as a second", verdict("layout", small_rival, **rule)["pass"] is False)
bad_corner = dict(objects={"star": "yellow"}, rules=[["star", "in", "upper-left"]])
check("layout: a corner name it does not know is 'cannot tell', not a guess", verdict("layout", corners, **bad_corner)["pass"] is None)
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
    small_font = ImageFont.load_default(size=64)
    not_open = picture("notopen", lambda d: d.text((30, 100), "NOT OPEN", fill=(0, 0, 0), font=small_font), size=(500, 300))
    got = verdict("text", not_open, text="OPEN")
    check("text: a sign reading NOT OPEN is not a sign reading OPEN", got["pass"] is False, got["detail"])
    check("text: unless the task allows the other word", verdict("text", not_open, text="OPEN", extra=1)["pass"] is True)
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
tinted = edited("tinted", lambda d, im: im.paste(Image.eval(im, lambda v: min(255, v + 15))))
got = verdict("preserve", tinted, [before], boxes=[MUG], max=2)
check("preserve: a faint shift across the whole image fails on drift", got["pass"] is False and got["detail"]["outside_changed_pct"] == 0,
      got["detail"])
removed = edited("removed", lambda d, im: d.rectangle((55, 115, 145, 225), fill=(200, 205, 210)))
check("calm: an object that was taken away leaves a calm patch", verdict("calm", removed, [before], box=MUG, max_ratio=0.5)["pass"] is True)
check("calm: an object that was only recoloured does not", verdict("calm", recoloured, [before], box=MUG, max_ratio=0.5)["pass"] is False)
check("changed: with no box it looks at the whole image", verdict("changed", brighter, [before], min=50)["pass"] is True
      and verdict("changed", recoloured, [before], min=50)["pass"] is False)
ringed = edited("ringed", lambda d, im: (d.rectangle((45, 95, 155, 245), fill=(0, 0, 0)), d.rectangle((60, 120, 140, 222), fill=BLUE)))
got = verdict("exact_outside", ringed, [before], region=MUG)
check("exact_outside: a margin painted over fails though no pixel beyond it moved",
      got["pass"] is False and got["detail"]["pixels_changed_outside"] == 0, got["detail"])
near = edited("near", lambda d, im: (d.rectangle((60, 120, 140, 220), fill=BLUE), im.putpixel((166, 150), (0, 0, 0))))
check("exact_outside: one pixel just past the margin fails", verdict("exact_outside", near, [before], region=MUG)["pass"] is False,
      verdict("exact_outside", near, [before], region=MUG)["detail"])
check("structure: `ref` picks which source to compare with",
      verdict("structure", darker, [busy, before], ref="1", min=0.6)["pass"] is True
      and verdict("structure", darker, [busy, before], ref="0", min=0.6)["pass"] is False)
check("luma: brighter passes a floor and darker does not",
      verdict("luma", brighter, [before], min=30)["pass"] is True and verdict("luma", darker, [before], min=30)["pass"] is False)
tall = TMP / "tall.png"
Image.open(recoloured).resize((400, 150)).save(tall)
check("size: the same width with another height fails", verdict("size", tall, [before])["pass"] is False)
check("same: pictures of different sizes are not the same", verdict("same", tall, pair=str(before))["pass"] is False)
check("vlm: the last ANSWER line is the answer", checks.vlm_answer("I think so.\nANSWER: maybe\nANSWER: Yes.") == "yes")
check("vlm: no ANSWER line is no answer", checks.vlm_answer("yes, definitely") == "")
check("vlm: an answer outside what was expected does not agree",
      checks.vlm_agrees("yes", ["Yes"]) and not checks.vlm_agrees("no", ["yes"]) and not checks.vlm_agrees("", ["yes"]))
check("a check that crashes is 'cannot tell', not a pass", verdict("count", TMP / "missing.png", color="red", n=1)["pass"] is None)
check("digits: with reads off no finger counter starts", "switched off" in verdict("digits", before, n=5)["detail"].get("why", ""))
hand = {"task": "P1", "image": str(before), "checks": [{"type": "digits", "level": "vlm", "gate": True, "pass": False,
                                                        "detail": {"counted": 4, "want": 5, "image_sha": harness.image_sha(str(before))}}]}
got = harness.score(harness.load_spec(), dict(hand), vlm=False)
check("digits: a hand counted at four is a model's no, and rescoring with reads off keeps the count",
      got["status"] == "vlm-fail" and got["checks"][0]["detail"]["counted"] == 4, got)
got = harness.score(harness.load_spec(), dict(hand), vlm=False, verdict="pass")
check("digits: the owner's word on a hand outranks the counter", got["status"] == "human-pass", got)
got = harness.score(harness.load_spec(), {**hand, "image": str(darker)}, vlm=False)
check("digits: a count belongs to the picture it was made on", got["status"] == "needs-human", got)
check("vlm: with reads off it cannot tell", verdict("vlm", before, question="?", expect=["yes"])["pass"] is None)

# calibrations at the boundary: each picture sits just past a limit, so loosening the limit turns it green
diagonal = picture("diagonal", lambda d: ([d.ellipse((20 + 90 * i, 30, 80 + 90 * i, 90), fill=RED) for i in range(3)],
                                          d.ellipse((150, 160, 210, 220), fill=RED), d.ellipse((192, 202, 252, 262), fill=RED)))
got = verdict("count", diagonal, color="red", n=4)
check("count: two dots touching corner to corner are not passed off as one", got["pass"] is not True, got["detail"])
pale = picture("pale", lambda d: d.rectangle((60, 120, 140, 220), fill=(200, 160, 160)))
check("hue: a pale pink is not red", verdict("hue", pale, family="red", box=MUG, min=25)["pass"] is False,
      verdict("hue", pale, family="red", box=MUG, min=25)["detail"])
nudged = picture("nudged", lambda d: (d.rectangle((200, 120, 240, 160), fill=RED), d.ellipse((160, 120, 200, 160), fill=BLUE)))
check("layout: an object a tenth of the frame to the wrong side is not left of", verdict("layout", nudged, **rule)["pass"] is False,
      verdict("layout", nudged, **rule)["detail"])


# the audit's fakes: crude results a person would reject must never pass their task
def task_status(task_id, image, source_names):
    task = harness.load_spec()["by_id"][task_id]
    sources = [str(HERE / harness.load_spec()["sources"][n]["file"]) for n in source_names]
    results = [checks.run(c, image, {"sources": sources, "vlm": False, "pair": None}) for c in task["checks"]]
    return checks.status_of(results), {r["type"]: r["pass"] for r in results}


def photo(name):
    return Image.open(HERE / "sources" / f"{name}.jpg").convert("RGB")


def faked(name, im):
    path = TMP / f"fake-{name}.png"
    im.save(path)
    return path


def in_px(im, box):
    return checks.box_px(box, *im.size)


APPLE, MUG_BOX = [0.35, 0.38, 0.30, 0.44], [0.19, 0.455, 0.30, 0.39]
im = photo("apple")
ImageDraw.Draw(im).rectangle(in_px(im, APPLE), fill=(40, 170, 60))
flat_apple = faked("E1", im)
im = photo("desk")
ImageDraw.Draw(im).rectangle(in_px(im, MUG_BOX), fill=(30, 60, 200))
flat_mug = faked("E2", im)
im = photo("street")
dimmed = faked("E4", Image.fromarray((np.asarray(im).astype(float) * 0.55).clip(0, 255).astype("uint8")))
im = photo("desk")
x0, y0, x1, y1 = in_px(im, MUG_BOX)
smear = np.asarray(im.crop((x0, y0, x1, y1)).filter(ImageFilter.GaussianBlur(40))).astype(float).mean(-1, keepdims=True).repeat(3, -1)
im.paste(Image.fromarray(smear.astype("uint8")), (x0, y0))
smeared = faked("E6", im)
im = photo("desk")
w, h = im.size
ImageDraw.Draw(im).rectangle((int(0.05 * w), int(0.5 * h), int(0.2 * w), int(0.7 * h)), fill=(20, 50, 190))
pasted_rect = faked("M1", im)
im = photo("street")
x0, y0, _, _ = in_px(im, [0.47, 0.02, 0.26, 0.30])
ImageDraw.Draw(im).ellipse((x0 + 40, y0 + 20, x0 + 90, y0 + 70), fill=(220, 20, 20))
red_disc = faked("R2", im)
im = photo("apple")
x0, y0, x1, y1 = in_px(im, [0.0, 0.0, 0.30, 0.30])
im.paste(Image.fromarray(np.random.default_rng(1).integers(0, 255, (y1 - y0, x1 - x0, 3)).astype("uint8")), (x0, y0))
noise_corner = faked("R4", im)
im = photo("street")
ImageDraw.Draw(im).rectangle(in_px(im, [0.70, 0.455, 0.06, 0.075]), fill=(220, 20, 20))
red_square = faked("R3", im)
apple = np.asarray(photo("apple")).copy()
apple_red = checks.family_mask(apple, "red") & checks.box_mask(apple.shape, [APPLE])
world = np.zeros_like(apple)
world[apple_red] = apple[apple_red][:, [1, 0, 2]]                  # the apple's own pixels, red and green swapped
black_world = faked("E7", Image.fromarray(world))
for task_id, image, names, what in [
        ("E1", flat_apple, ["apple"], "the apple's box painted flat green"),
        ("E2", flat_mug, ["desk"], "the mug's box painted flat blue"),
        ("E3", flat_mug, ["desk"], "the mug's box painted flat blue"),
        ("R1", flat_mug, ["desk"], "the mug's box painted flat blue inside the marked area"),
        ("E4", dimmed, ["street"], "'make it night' as the photo made darker"),
        ("E6", smeared, ["desk"], "'remove the mug' as a grey smear"),
        ("M1", pasted_rect, ["teapot", "desk"], "the desk with a blue rectangle and no teapot"),
        ("M2", pasted_rect, ["desk", "teapot"], "the desk with a blue rectangle and no teapot"),
        ("R2", red_disc, ["street"], "a flat red disc for a balloon"),
        ("R4", noise_corner, ["apple"], "random noise for a framed picture"),
        ("R3", red_square, ["street"], "a red square stamped over the round sign"),
        ("E7", black_world, ["apple"], "the apple turned green and everything else black")]:
    got_status, by_type = task_status(task_id, image, names)
    check(f"fake: {task_id} with {what} is not usable", got_status not in checks.GOOD and got_status != "vlm-pass",
          f"{got_status} {by_type}")

# each new edit check is pinned on its own, by a fake that breaks only its rule
def shift_hue(arr, mask, degrees):
    out = np.asarray(Image.fromarray(arr).convert("HSV")).copy()
    out[..., 0][mask] = (out[..., 0][mask].astype(int) + int(degrees * 256 / 360)) % 256
    return np.asarray(Image.fromarray(out, "HSV").convert("RGB")).copy()


desk = np.asarray(photo("desk"))
mug = checks.family_mask(desk, "red") & checks.box_mask(desk.shape, [MUG_BOX])
real_recolour = faked("recolour-real", Image.fromarray(shift_hue(desk, mug, 225)))
got = verdict("recolour", real_recolour, [HERE / "sources/desk.jpg"], was="red", now="blue", box=MUG_BOX)
check("recolour: turning only the mug's own pixels blue, shading kept, passes", got["pass"] is True, got["detail"])
tinted_box = desk.astype(float).copy()
in_box = checks.box_mask(desk.shape, [MUG_BOX])
tinted_box[in_box] = tinted_box[in_box] * (0.25, 0.45, 1.0) + (0, 0, 60)      # everything in the box goes blue, grain and all
whole_box = faked("recolour-box", Image.fromarray(tinted_box.clip(0, 255).astype("uint8")))
got = verdict("recolour", whole_box, [HERE / "sources/desk.jpg"], was="red", now="blue", box=MUG_BOX)
check("recolour: the colour spread over the desk around the mug fails, though the shading is kept",
      got["pass"] is False and got["detail"]["shading_follows_source"] >= 0.8, got["detail"])
flat_shape = desk.copy()
flat_shape[mug] = (30, 60, 200)
flat_shape = faked("recolour-flat", Image.fromarray(flat_shape))
got = verdict("recolour", flat_shape, [HERE / "sources/desk.jpg"], was="red", now="blue", box=MUG_BOX)
check("recolour: the mug's exact shape filled with one flat blue fails, though nothing spilled",
      got["pass"] is False and got["detail"]["new_colour_off_object"] <= 0.04, got["detail"])
grain = desk.astype(float).copy()
grain[mug] = (30, 60, 200)
grain[mug] += np.random.default_rng(3).normal(0, 8, (int(mug.sum()), 3))
got = verdict("recolour", faked("recolour-grain", Image.fromarray(grain.clip(0, 255).astype("uint8"))),
              [HERE / "sources/desk.jpg"], was="red", now="blue", box=MUG_BOX)
check("recolour: a flat blue sticker of the mug's shape with grain added fails, its light does not follow the mug's",
      got["pass"] is False and got["detail"]["new_colour_off_object"] <= 0.04, got["detail"])
lum_d = desk.astype(float).mean(-1)
faint = desk.astype(float).copy()
faint[mug] = np.array([30, 60, 200]) + 0.15 * (lum_d[mug] - lum_d[mug].mean())[:, None]
faint[mug] += np.random.default_rng(4).normal(0, 3, (int(mug.sum()), 1))          # grain, so fine detail survives
got = verdict("recolour", faked("recolour-faint", Image.fromarray(faint.clip(0, 255).astype("uint8"))),
              [HERE / "sources/desk.jpg"], was="red", now="blue", box=MUG_BOX)
check("recolour: a grained sticker carrying 15% of the mug's shading fails on contrast alone",
      got["pass"] is False and got["detail"]["shading_follows_source"] >= 0.88 and got["detail"]["detail_kept"] >= 0.5
      and got["detail"]["contrast_kept"] < 0.5, got["detail"])
blurred = np.asarray(Image.fromarray(shift_hue(desk, mug, 225)).filter(ImageFilter.GaussianBlur(6))).copy()
smooth = shift_hue(desk, mug, 225)
smooth[mug] = blurred[mug]
got = verdict("recolour", faked("recolour-blur", Image.fromarray(smooth)), [HERE / "sources/desk.jpg"], was="red", now="blue", box=MUG_BOX)
check("recolour: the right colour on a mug blurred to mush fails on fine detail",
      got["pass"] is False and got["detail"]["detail_kept"] < 0.5, got["detail"])
bands = shift_hue(desk, mug, 225).astype(float)
bl = bands.mean(-1)
qs = np.quantile(bl[mug], [1 / 3, 2 / 3])
level_of = np.digitize(bl, qs)
for k in range(3):
    sel = mug & (level_of == k)
    if sel.any():
        bands[sel] = bands[sel].mean(0)
got = verdict("recolour", faked("recolour-bands", Image.fromarray(bands.clip(0, 255).astype("uint8"))),
              [HERE / "sources/desk.jpg"], was="red", now="blue", box=MUG_BOX)
check("recolour: a cartoon mug in three flat bands fails, its light only roughly follows the source",
      got["pass"] is False and got["detail"]["shading_follows_source"] < 0.88, got["detail"])


def other_recolour_rules_pass(d, *skip):
    """True when every recolour reading except those named sits on its passing side, so the named rule alone fails it."""
    limits = {"new_colour_off_object": ("<=", 0.04), "shading_follows_source": (">=", 0.88), "contrast_kept": (">=", 0.5),
              "detail_kept": (">=", 0.5), "detail_in_place": (">=", 0.8), "old_colour_left": ("<=", 0.02),
              "object_gone_grey": ("<=", 0.08)}
    return all((d[k] <= v if op == "<=" else d[k] >= v) for k, (op, v) in limits.items() if k not in skip)


rng4 = np.random.default_rng(14)
blue_mug = shift_hue(desk, mug, 225)
mush = np.asarray(Image.fromarray(blue_mug).filter(ImageFilter.GaussianBlur(8))).astype(float)
gamed = blue_mug.astype(float).copy()
gamed[mug] = mush[mug] + rng4.normal(0, 6, (int(mug.sum()), 1))       # grain puts the amount of detail back
got = verdict("recolour", faked("recolour-blur-grain", Image.fromarray(gamed.clip(0, 255).astype("uint8"))),
              [HERE / "sources/desk.jpg"], was="red", now="blue", box=MUG_BOX)
check("recolour: a blurred mug with grain added fails, its detail is not where the mug's was",
      got["pass"] is False and got["detail"]["detail_in_place"] < 0.8 and other_recolour_rules_pass(got["detail"], "detail_in_place"),
      got["detail"])
lum5 = desk.astype(float) @ np.array([0.299, 0.587, 0.114])
q5 = np.quantile(lum5[mug], np.linspace(0, 1, 6)[1:-1])
band5 = np.digitize(lum5[mug], q5)
levels5 = np.array([np.median(lum5[mug][band5 == k]) for k in range(5)])
poster = desk.astype(float).copy()
poster[mug] = levels5[band5][:, None] * np.array([0.25, 0.45, 1.0]) * 1.6 + rng4.normal(0, 3, (int(mug.sum()), 1))
got = verdict("recolour", faked("recolour-poster5", Image.fromarray(poster.clip(0, 255).astype("uint8"))),
              [HERE / "sources/desk.jpg"], was="red", now="blue", box=MUG_BOX)
check("recolour: a cartoon mug in five flat bands with grain fails on where its detail sits, though its light follows",
      got["pass"] is False and got["detail"]["detail_in_place"] < 0.8 and other_recolour_rules_pass(got["detail"], "detail_in_place"),
      got["detail"])
ys_m, xs_m = np.nonzero(mug)
cols_m = np.arange(desk.shape[1])[None, :].repeat(desk.shape[0], 0)
half_grey = blue_mug.copy()
drained = mug & (cols_m >= xs_m.min() + int(0.6 * (xs_m.max() - xs_m.min())))
half_grey[drained] = np.asarray(Image.fromarray(desk).convert("L"))[drained][:, None].repeat(3, 1)
got = verdict("recolour", faked("recolour-part-grey", Image.fromarray(half_grey)),
              [HERE / "sources/desk.jpg"], was="red", now="blue", box=MUG_BOX)
check("recolour: a mug only 60% turned blue, the rest left grey with its shading, fails",
      got["pass"] is False and got["detail"]["object_gone_grey"] > 0.08 and other_recolour_rules_pass(got["detail"], "object_gone_grey"),
      got["detail"])
red_handle = desk.copy()
body = mug & (cols_m >= 290)
red_handle[body] = blue_mug[body]
got = verdict("recolour", faked("recolour-red-handle", Image.fromarray(red_handle)),
              [HERE / "sources/desk.jpg"], was="red", now="blue", box=MUG_BOX)
check("recolour: a blue mug whose handle is still red fails",
      got["pass"] is False and got["detail"]["old_colour_left"] > 0.02 and other_recolour_rules_pass(got["detail"], "old_colour_left"),
      got["detail"])
check("recolour: a source with nothing of the old colour is 'cannot tell'",
      verdict("recolour", real_recolour, [HERE / "sources/desk.jpg"], was="green", now="blue", box=MUG_BOX)["pass"] is None)

im = photo("desk")
x0, y0, x1, y1 = in_px(im, MUG_BOX)
# A good removal: fill the box smoothly in from its own edges, so wall meets wall and desk meets desk,
# then add grain like the surround's.
filled = np.asarray(im).astype(float).copy()
hole = checks.box_mask(filled.shape, [MUG_BOX])
filled[hole] = filled[~hole].mean(0)
for _ in range(400):
    filled[hole] = checks.measure.ndimage.uniform_filter(filled, size=(3, 3, 1))[hole]
ring = checks.box_mask(filled.shape, [checks.pad_box(MUG_BOX, 0.25)]) & ~hole
grain = checks.fine_detail(np.asarray(im))[ring].mean() * 1.3
filled[hole] += np.random.default_rng(5).normal(0, grain, (int(hole.sum()), 1))
patched = faked("continuous-real", Image.fromarray(filled.clip(0, 255).astype("uint8")))
got = verdict("continuous", patched, box=MUG_BOX)
check("continuous: the mug filled in from its surroundings, with their grain, passes", got["pass"] is True, got["detail"])
slab = np.asarray(im).astype(float).copy()
box_in = checks.box_mask(slab.shape, [MUG_BOX])
ring_in = checks.box_mask(slab.shape, [checks.pad_box(MUG_BOX, 0.25)]) & ~box_in
slab[box_in] = slab[ring_in].mean(0)
slab[box_in] += np.random.default_rng(6).normal(0, 3, (int(box_in.sum()), 1))
got = verdict("continuous", faked("continuous-slab", Image.fromarray(slab.clip(0, 255).astype("uint8"))), box=MUG_BOX)
check("continuous: a slab of the surround's average colour over the wall-desk line fails, its rows do not follow the scene",
      got["pass"] is False and got["detail"]["colour_gap"] <= 20 and 0.5 <= got["detail"]["detail_vs_surround"] <= 1.5, got["detail"])
good_fill = verdict("continuous", patched, box=MUG_BOX)["detail"]
check("continuous: the good fill shows no hard outline", good_fill["border_step"] <= 6, good_fill)
desk_f = np.asarray(im).astype(float)
sw = (x1 - x0) // 4
strip = desk_f[y0:y1, x0 - sw:x0]


def only_border_fails(d):
    return (d["border_step"] > 6 and d["colour_gap"] <= 20 and 0.5 <= d["detail_vs_surround"] <= 1.5
            and d["rows_follow_scene"] >= 0.5)


rowmean = desk_f.copy()
rowmean[y0:y1, x0:x1] = strip.mean(1)[:, None, :] + np.random.default_rng(15).normal(0, 3, (y1 - y0, x1 - x0, 1))
got = verdict("continuous", faked("continuous-rowmean", Image.fromarray(rowmean.clip(0, 255).astype("uint8"))), box=MUG_BOX)
check("continuous: each row filled with the mean of the strip beside it fails on its hard outline",
      got["pass"] is False and only_border_fails(got["detail"]), got["detail"])
tiled = desk_f.copy()
tiled[y0:y1, x0:x1] = np.tile(strip, (1, int(np.ceil((x1 - x0) / sw)), 1))[:, : x1 - x0]
got = verdict("continuous", faked("continuous-tiled", Image.fromarray(tiled.clip(0, 255).astype("uint8"))), box=MUG_BOX)
check("continuous: the strip beside the box tiled across it fails on its hard outline",
      got["pass"] is False and only_border_fails(got["detail"]), got["detail"])
moved_over = im.copy()
moved_over.paste(im.crop((x1, y0, x1 + (x1 - x0), y1)), (x0, y0))
got = verdict("continuous", faked("continuous-laptop", moved_over), box=MUG_BOX)
check("continuous: the laptop beside the mug pasted over it is the wrong surface, so it fails",
      got["pass"] is False and got["detail"]["colour_gap"] > 20, got["detail"])
got = verdict("continuous", smeared, box=MUG_BOX)
check("continuous: a smear does not", got["pass"] is False, got["detail"])
im = photo("desk")
im.paste(Image.fromarray(np.random.default_rng(2).integers(0, 255, (y1 - y0, x1 - x0, 3)).astype("uint8")), (x0, y0))
got = verdict("continuous", faked("continuous-noise", im), box=MUG_BOX)
check("continuous: noise where the mug was is far busier than the desk, so it fails too", got["pass"] is False, got["detail"])
im = photo("desk")
dark_patch = Image.fromarray((np.asarray(im.crop((x1, y0, x1 + (x1 - x0), y1))).astype(float) * 0.35).astype("uint8"))
im.paste(dark_patch, (x0, y0))
got = verdict("continuous", faked("continuous-dark", im), box=MUG_BOX)
check("continuous: a darkened patch with desk-like grain but the wrong colour fails on the colour gap",
      got["pass"] is False and 0.5 <= got["detail"]["detail_vs_surround"] <= 1.5, got["detail"])

street = np.asarray(photo("street")).astype(float)
night = street * 0.4
night[: street.shape[0] // 3] *= 0.3                                  # the sky goes darker than the street
hh, ww = street.shape[:2]
for wx, wy in [(0.10, 0.45), (0.22, 0.50), (0.34, 0.42), (0.48, 0.55), (0.60, 0.40), (0.72, 0.52), (0.84, 0.46), (0.40, 0.70)]:
    night[int(wy * hh):int((wy + 0.07) * hh), int(wx * ww):int((wx + 0.07) * ww)] = (255, 220, 140)   # lit windows
night = faked("local-real", Image.fromarray(night.clip(0, 255).astype("uint8")))
got = verdict("local", night, [HERE / "sources/street.jpg"], min=8)
check("local: a night with its own sky and lit windows in many places passes", got["pass"] is True, got["detail"])
unlit = street * 0.4
unlit[: street.shape[0] // 3] *= 0.3
got = verdict("local", faked("local-unlit", Image.fromarray(unlit.clip(0, 255).astype("uint8"))), [HERE / "sources/street.jpg"], min=8)
check("local: a dark photo with a darker sky and not one light fails, though it is off the curve in many places",
      got["pass"] is False and got["detail"]["lit_patches"] >= 4 and got["detail"]["lights"] == 0, got["detail"])
dim = np.asarray(Image.open(dimmed)).astype(float)
shifted = faked("local-shifted", Image.fromarray(np.roll(dim, 4, axis=1).clip(0, 255).astype("uint8")))
got = verdict("local", shifted, [HERE / "sources/street.jpg"], min=8)
check("local: the darkened photo moved 4 px is off the curve along every edge, and still fails for moving",
      got["pass"] is False and got["detail"]["beyond_one_curve_pct"] >= 8 and got["detail"]["shift_px"] != [0, 0], got["detail"])
one_lamp = dim.copy()
one_lamp[int(0.3 * hh):int(0.6 * hh), int(0.35 * ww):int(0.65 * ww)] = (255, 230, 150)
got = verdict("local", faked("local-one-lamp", Image.fromarray(one_lamp.clip(0, 255).astype("uint8"))), [HERE / "sources/street.jpg"], min=8)
check("local: one big lit square on the darkened photo is one patch of light, not a night",
      got["pass"] is False and got["detail"]["beyond_one_curve_pct"] >= 8 and got["detail"]["lit_patches"] < 4, got["detail"])
got = verdict("local", dimmed, [HERE / "sources/street.jpg"], min=8)
check("local: the same photo made darker is one curve", got["pass"] is False and got["detail"]["beyond_one_curve_pct"] < 1, got["detail"])

st_arr, dk_arr = np.asarray(photo("street")), np.asarray(photo("desk").resize(photo("street").size))
part = dk_arr.copy()
part[:, :st_arr.shape[1] // 4] = st_arr[:, :st_arr.shape[1] // 4]
part = faked("structure-part", Image.fromarray(part))
got = verdict("structure", part, [HERE / "sources/street.jpg"], min=0.4)
check("structure: a picture sharing a quarter of the source's layout (about 0.2) is not the same layout",
      got["pass"] is False and 0.12 <= got["detail"]["edge_layout_r"] <= 0.35, got["detail"])


# status words
def row(level, ok, gate=True):
    return {"type": level, "level": level, "gate": gate, "pass": ok, "detail": {}}


status = checks.status_of
check("status: all measured gates pass -> pass", status([row("measured", True)]) == "pass")
check("status: a measured fail wins over everything", status([row("measured", False), row("vlm", True), row("human", None)]) == "fail")
check("status: a measured 'cannot tell' is unmeasurable", status([row("measured", None), row("vlm", True)]) == "unmeasurable")
check("status: a vision model can never produce a plain pass", status([row("measured", True), row("vlm", True)]) == "vlm-pass")
check("status: a vision model's no is vlm-fail", status([row("vlm", False)]) == "vlm-fail")
check("status: a person's verdict outranks a model's no", status([row("vlm", False), row("human", None)], "pass") == "human-pass")
check("status: an advisory read does not decide", status([row("measured", True), row("vlm", False, gate=False)]) == "pass")
check("status: a human slot waits for a person", status([row("vlm", True), row("human", None)]) == "needs-human")
check("status: a recorded verdict is kept", status([row("human", None)], "fail") == "human-fail")
check("status: no gating check at all is unmeasurable", status([row("vlm", True, gate=False)]) == "unmeasurable")
check("needs-human and unmeasurable are not counted as usable",
      "needs-human" not in checks.GOOD and "unmeasurable" not in checks.GOOD)
check("status: a deciding read the model never gave is unmeasurable", status([row("measured", True), row("vlm", None)]) == "unmeasurable")

# what the report counts
fake_rows = [{"status": s} for s in ("pass", "vlm-pass", "fail", "needs-human", "error")]
check("report: a model's read is counted apart, and a render that did not run is not a quality failure",
      harness.usable(fake_rows) == "1/4 +1 by a model's read, 1 did not run", harness.usable(fake_rows))
check("report: only a measurement or a person makes a render measured-usable",
      [harness.measured(r) for r in fake_rows] == [True, False, False, False, False])

# a person's verdict belongs to the image they saw
vdir = TMP / "verdicts"
vdir.mkdir()
seen = TMP / "five.png"
vrows = {"K": {"key": "K", "image": str(seen)}}
(vdir / "verdicts.jsonl").write_text(json.dumps({"key": "K", "verdict": "pass", "by": "owner", "image_sha": harness.image_sha(seen)}) + "\n")
check("verdict: it applies to the image the person saw", harness.verdicts(vdir, vrows) == {"K": "pass"})
(vdir / "verdicts.jsonl").write_text(json.dumps({"key": "K", "verdict": "pass", "by": "agent", "image_sha": harness.image_sha(seen)}) + "\n"
                                     + json.dumps({"key": "K", "verdict": "pass", "image_sha": harness.image_sha(seen)}) + "\n")
check("verdict: an agent's view, or one that does not say who gave it, is not a person's verdict",
      harness.verdicts(vdir, vrows) == {}, harness.verdicts(vdir, vrows))
with tempfile.TemporaryDirectory() as said_dir:
    said_dir = pathlib.Path(said_dir)
    harness.write_row(said_dir, {**harness.score(harness.load_spec(), dict(hand), vlm=False), "key": "K"})
    for by, word in (("owner", "pass"), ("agent", "fail")):
        subprocess.run([sys.executable, str(HERE / "run.py"), "verdict", str(said_dir), "K", word, "--by", by], capture_output=True, text=True)
    check("verdict: an agent's later view never undoes the owner's", harness.read_rows(said_dir)["K"]["status"] == "human-pass", harness.read_rows(said_dir)["K"]["status"])
check("verdict: an agent's view is still kept, to show beside the image", harness.agent_views(vdir, vrows) == {"K": "pass"},
      harness.agent_views(vdir, vrows))
vrows["K"]["image"] = str(TMP / "blank.png")
check("verdict: it does not carry over to a new image under the same name", harness.verdicts(vdir, vrows) == {})
(vdir / "results.jsonl").write_text(json.dumps({"key": "K", "status": "fail"}) + "\n" + json.dumps({"key": "K", "status": "pass"}) + "\n")
check("results: the newest row for a render wins", harness.read_rows(vdir)["K"]["status"] == "pass")

# the words that reached the model
kept = harness.prompt_keeps([["five", "5"], "red", "\"OPEN\""], 'A sign reading "OPEN" beside 5 red dots')
check("prompt_keeps: a rewrite that keeps the number as a digit keeps it", kept["pass"] is True, kept["detail"])
lost = harness.prompt_keeps([["five", "5"], "red", "\"OPEN\""], "A sign reading open beside several crimson dots")
check("prompt_keeps: a rewrite that drops the number, the colour and the quotes is caught",
      lost["pass"] is False and lost["detail"]["dropped"] == ["five", "red", "\"OPEN\""], lost["detail"])
check("prompt_keeps: it explains a status and never decides one", kept["gate"] is False)

# transitions between two runs
spec_for_keys = harness.load_spec()
moves =[(("fail", "pass"), "fixed"), (("pass", "fail"), "regressed"), (("pass", "pass"), "holding"),
         (("fail", "fail"), "persisting"), (("fail", "unmeasurable"), "changed, still not usable"),
         ((None, "pass"), "new"), (("vlm-fail", "vlm-pass"), "only a model's read says usable"),
         (("pass", "needs-human"), "waiting for a person"), (("pass", "error"), "did not run"),
         (("error", "pass"), "ran this time"), (("fail", "vlm-pass"), "only a model's read says usable"),
         (("vlm-pass", "fail"), "changed, still not usable"), (("pass", "stale"), "did not run")]
for (a, b), want in moves:
    check(f"compare: {a} -> {b} is '{want}'", harness.transition(a, b) == want, harness.transition(a, b))
check("compare: the same image with a new verdict is not a fix", harness.transition("needs-human", "human-pass", same_image=True)
      == "same image, new verdict", harness.transition("needs-human", "human-pass", same_image=True))

# a render is keyed by what was asked, not only by its name
a2 = {"task": spec_for_keys["by_id"]["A2"], "stack": "kit-klein", "seed": 101}
reworded_a2 = dict(a2, task=dict(a2["task"], prompt=a2["task"]["prompt"] + " Make it bigger."))
check("asked: the same request gives the same stamp", harness.asked(spec_for_keys, a2) == harness.asked(spec_for_keys, dict(a2)))
check("asked: a changed prompt changes the stamp", harness.asked(spec_for_keys, a2) != harness.asked(spec_for_keys, reworded_a2))
check("asked: a changed stack setting changes the stamp",
      harness.asked(spec_for_keys, a2) != harness.asked(spec_for_keys, dict(a2, stack="kit-klein-s8")))

# a stack can run `lm imagine` the way a person does, with no --seed
noseed = [n for n, s in spec_for_keys["stacks"].items() if s.get("no_seed")]
check("stacks: one runs `lm imagine` without --seed, the path a person uses", bool(noseed), noseed)
if noseed:
    cli_cmd = harness.cli_command(spec_for_keys["stacks"][noseed[0]], dict(a2, stack=noseed[0]), TMP / "x.png")
    check("stacks: that stack's command has no --seed", "--seed" not in cli_cmd, cli_cmd)
check("stacks: the other cli stacks still pin the seed",
      "--seed" in harness.cli_command(spec_for_keys["stacks"]["cli-flux2"], dict(a2, stack="cli-flux2"), TMP / "x.png"))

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
check("tasks: every corner named is a real corner",
      all(b in checks.CORNERS for t in spec["tasks"] for c in t["checks"] for a, rel, b in c.get("rules", []) if rel == "in"))
check("tasks: a reworded task names the task it rewords", all(t["rewords"] in ids for t in spec["tasks"] if "rewords" in t))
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
    moved = harness.read_rows(other)
    check("harness: a copied run points at its own images, not the original's",
          all(r["image"].startswith(str(other.resolve())) and pathlib.Path(r["image"]).is_file() for r in moved.values()),
          [r["image"] for r in moved.values()][:1])
    flipped_rows = list(rows.values())
    redrawn = other / "images" / "redrawn.png"
    shutil.copyfile(TMP / "five.png", redrawn)        # a real fix comes with a new image
    flipped_rows[0] = dict(flipped_rows[0], status="pass", image=str(redrawn))
    (other / "results.jsonl").write_text("".join(json.dumps(r) + "\n" for r in flipped_rows))
    cmp_out = subprocess.run([sys.executable, str(HERE / "run.py"), "compare", str(run_dir), str(other)], capture_output=True, text=True)
    check("harness: compare reports the one render that got fixed", "fixed: 1" in cmp_out.stdout and "persisting: 3" in cmp_out.stdout,
          cmp_out.stdout[:200] + cmp_out.stderr[-200:])
    back = subprocess.run([sys.executable, str(HERE / "run.py"), "compare", str(other), str(run_dir)], capture_output=True, text=True)
    check("harness: and the other way round it is a regression", "regressed: 1" in back.stdout, back.stdout[:200])
    typo = subprocess.run([sys.executable, str(HERE / "run.py"), "compare", str(run_dir), str(TMP / "no-such-run")], capture_output=True, text=True)
    check("harness: comparing with a run that does not exist is an error, not 'nothing changed'", typo.returncode != 0)
    summary_text = (run_dir / "summary.md").read_text()
    check("harness: the summary counts a failed pair as 0 usable of 2", "F F · 0/2 · never" in summary_text, summary_text[:300])
bad_name = subprocess.run([sys.executable, str(HERE / "run.py"), "run", "--fake", "--tasks", "A2,TYPO", "--run-dir", str(TMP / "typo")],
                          capture_output=True, text=True)
check("harness: a task name it does not know stops the run and lists the real ones",
      bad_name.returncode != 0 and "TYPO" in bad_name.stderr and "A2" in bad_name.stderr, bad_name.stderr[-200:])
err_dir = TMP / "errs"
err_cmd = [sys.executable, str(HERE / "run.py"), "run", "--fake", "--tasks", "A2", "--stacks", "cli-flux2", "--run-dir", str(err_dir)]
subprocess.run(err_cmd, capture_output=True, text=True)
again = subprocess.run(err_cmd, capture_output=True, text=True)
check("harness: a render that failed to run is reported on the next run, not passed over in silence",
      "failed to run" in again.stdout and "--retry-errors" in again.stdout, again.stdout[:300])
retry = subprocess.run(err_cmd + ["--retry-errors"], capture_output=True, text=True)
check("harness: --retry-errors draws it again", "1 to do" in retry.stdout, retry.stdout[:200])
if rows:
    stale_dir = TMP / "run3"
    shutil.copytree(run_dir, stale_dir)
    srows = list(harness.read_rows(stale_dir).values())
    srows[0] = dict(srows[0], asked="not-this-request")
    (stale_dir / "results.jsonl").write_text("".join(json.dumps(r) + "\n" for r in srows))
    subprocess.run([sys.executable, str(HERE / "run.py"), "rescore", str(stale_dir)], capture_output=True, text=True)
    got_stale = harness.read_rows(stale_dir)[srows[0]["key"]]["status"]
    check("rescore: a render drawn for a different request is marked stale, never rescored as current", got_stale == "stale", got_stale)
    redo = subprocess.run(cmd[:-2] + ["--run-dir", str(stale_dir)], capture_output=True, text=True)
    check("run: a render drawn for a different request is drawn again", "1 to do" in redo.stdout, redo.stdout[:200])

# a render that runs past its time limit is stopped whole, model and all
marker = f"imagegen-selftest-orphan-{os.getpid()}"
shell = f"/bin/sleep 60 {marker} 2>/dev/null & /bin/sleep 60"        # a shell that starts a child, as `lm imagine` starts the model
took = time.time()
code, _, why, _, _ = harness.timed(["/bin/sh", "-c", shell], {}, limit=1)
left = subprocess.run(["pgrep", "-f", marker], capture_output=True, text=True).stdout.split()
check("timeout: a run past its limit comes back as 124, promptly", code == 124 and time.time() - took < 20, f"{code} {why}")
check("timeout: and nothing it started is left running", not left, left)
for pid in left:
    os.kill(int(pid), 9)
quick = harness.timed(["/bin/sh", "-c", "echo done"], {}, limit=20)
check("timeout: a run inside its limit returns its output and a peak-memory figure",
      quick[0] == 0 and quick[1].strip() == "done" and quick[4] is not None, quick)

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
    if not ok or "--failures" not in sys.argv:
        print(("ok   " if ok else "FAIL ") + name + ("" if ok or not detail else "  [" + detail[:200] + "]"))
print(f"{len(RESULTS) - len(failed)}/{len(RESULTS)} passed")
sys.exit(1 if failed else 0)
