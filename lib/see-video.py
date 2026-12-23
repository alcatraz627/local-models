#!/usr/bin/env python3
"""Turns a screen recording into pictures that show whether it moves smoothly.

    see video <clip> [--json]

Someone who only sees still pictures cannot tell a freeze from a pause. This measures every frame,
then lays out an overview and every frame around each moment where the movement stops, steps, jolts or
suddenly changes. It measures; it does not judge: a burst is often an ordinary tab change. A control
that trails the pointer is not measured, so look for it in the overview. No model runs.

Exit 0 laid out, 2 bad usage, 10 the frame reader failed, 12 no such file or not a video.
"""
import argparse
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lib"))
import verbs  # noqa: E402
SOURCE, READER = ROOT / "lib" / "frame-scan.swift", ROOT / "outputs" / ".bin" / "frame-scan"
MOVES, BIG = 0.0001, 0.01     # share of the picture that counts as movement, and as a sudden change
LONGEST_S = 180
FONT = "/System/Library/Fonts/SFNSMono.ttf"


class Refusal(Exception):
    def __init__(self, code, message, exit_code):
        super().__init__(message)
        self.code, self.exit_code = code, exit_code


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Refusal("invalid_args", message, 2)


def reader():
    if not READER.exists() or READER.stat().st_mtime < SOURCE.stat().st_mtime:
        READER.parent.mkdir(parents=True, exist_ok=True)
        r = subprocess.run(["swiftc", "-O", "-suppress-warnings", "-o", str(READER), str(SOURCE)], capture_output=True, text=True)
        if r.returncode:
            raise Refusal("frames_failed", f"could not build the frame reader: {r.stderr.strip()[:200]}", 10)
    return str(READER)


def scan(video):
    r = subprocess.run([reader(), str(video)], capture_output=True, text=True)
    if r.returncode:
        raise Refusal("not_a_video", r.stderr.strip() or f"cannot read {video}", 12)
    rows = []
    for line in r.stdout.splitlines():
        t, share, x, y, w, h, shift = line.split()
        rows.append({"t": float(t), "c": float(share), "box": (float(x), float(y), float(w), float(h)), "s": int(shift)})
    if len(rows) < 3:
        raise Refusal("not_a_video", f"{video} has fewer than three frames", 12)
    return rows


def even(rows):
    """The rows on a steady clock, so that counting still frames measures time.

    An exported clip already has one. macOS stamps frames as they come and leaves them out while nothing
    moves, so for those only frames that moved count, and the time between them is filled with still ones.
    """
    gaps = [b["t"] - a["t"] for a, b in zip(rows, rows[1:])]
    step = statistics.median(gaps)
    if sum(abs(g - step) < 0.002 for g in gaps) >= 0.9 * len(gaps):
        return rows, statistics.mean(g for g in gaps if abs(g - step) < 0.002)
    step, out = 1 / 60, [rows[0]]
    for r in rows[1:]:
        if r["c"] <= MOVES and r is not rows[-1]:
            continue
        last = out[-1]
        if r["t"] - last["t"] < step / 2 and len(out) > 1:      # two stamps inside one screen refresh
            if r["c"] > last["c"]:
                out[-1] = {**r, "t": last["t"]}
            continue
        for k in range(1, round((r["t"] - last["t"]) / step)):
            out.append({"t": last["t"] + k * step, "c": 0.0, "box": (0, 0, 0, 0), "s": 0})
        out.append(r)
    return out, step


def runs_of(rows, step):
    """The stretches in which something moves; less than half a second of stillness does not end one."""
    runs = []
    for i in (i for i in range(1, len(rows)) if rows[i]["c"] > MOVES):
        if runs and (i - runs[-1][-1]) * step <= 0.5:
            runs[-1].append(i)
        else:
            runs.append([i])
    return runs


def flow(rows, step):
    """How many new pictures a second the eye gets while something moves, and the share of that time under 30.

    This says how the whole clip feels. A clip that is slow from end to end has no odd moment to point at."""
    runs = [r for r in runs_of(rows, step) if len(r) >= 4]
    waits = [(q - p) * step for r in runs for p, q in zip(r, r[1:])]
    if sum(waits) < 0.2:
        return None
    return {"pictures_a_second": round(len(waits) / sum(waits)), "slow_share": round(sum(w for w in waits if w > 1 / 29) / sum(waits), 2), "moving_s": round(sum(waits), 1)}


def events(rows, step):
    """Moments worth looking at, as (kind, start, seconds, note).

    stall   movement stops for two frames or more, then goes on
    steps   movement comes in steps, with a pause after most frames
    jolt    a scroll suddenly moves much further than, or against, the frames before it
    burst   much of the picture changes at once, with nothing leading up to it
    """
    out, n = [], len(rows)
    for run in runs_of(rows, step):
        gaps = [(p, q - p - 1) for p, q in zip(run, run[1:]) if q - p > 1]
        short = [p for p, g in gaps if g <= 3]
        stepped, k = [], 0
        while k < len(short):
            j = k
            while j + 1 < len(short) and short[j + 1] - short[j] <= 5:
                j += 1
            if j - k >= 4:
                stepped.append((short[k], short[j]))
                out.append(("steps", rows[short[k]]["t"], (short[j] - short[k]) * step, f"{j - k + 1} pauses"))
            k = j + 1
        for p, g in gaps:
            led, after = (sum(rows[i]["c"] > MOVES for i in range(max(run[0], a), min(run[-1], b) + 1)) for a, b in ((p - 8, p), (p + g + 1, p + g + 6)))
            if g >= 2 and led >= 6 and after >= 3 and not any(a - 3 <= p <= b + 6 for a, b in stepped):
                out.append(("stall", rows[p + 1]["t"], g * step, f"{g} still frames"))
        for i in range(run[0] + 4, run[-1] - 3):
            before = [rows[j]["s"] for j in range(i - 4, i)]
            if rows[i]["c"] > 2 * BIG and rows[i - 1]["c"] > 2 * BIG and any(before) and abs(rows[i]["s"] - statistics.median(before)) >= 3 \
                    and abs(sum(rows[j]["s"] for j in (i - 1, i, i + 1)) - 3 * statistics.median(before)) >= 3:      # none and then double is a phone's own timing
                out.append(("jolt", rows[i]["t"], step, "the scroll leaps for one frame"))
    for i in range(3, n):
        if rows[i]["c"] > BIG and rows[i]["c"] > 4 * max(rows[j]["c"] for j in range(i - 3, i)):
            out.append(("burst", rows[i]["t"], step, f"{rows[i]['c']:.0%} of the picture changes"))
    return sorted(out, key=lambda e: e[1])


def moments(found, step):
    """Events close together are one moment, shown from four frames before to six after."""
    out = []
    for e in found:
        a, b = e[1] - 4 * step, e[1] + e[2] + 6 * step
        if out and a <= out[-1]["end"] + 0.05 and b - out[-1]["start"] < 1.3:
            out[-1]["end"] = max(b, out[-1]["end"])
            out[-1]["events"].append(e)
        else:
            out.append({"start": max(0.0, a), "end": b, "events": [e]})
    return out


def stills(video, times, width):
    """The frame showing at each time, as {milliseconds: picture}. One call reads the recording once."""
    marks = sorted({round(t * 1000) for t in times})
    with tempfile.TemporaryDirectory() as d:
        subprocess.run([reader(), str(video), d, str(width), *[f"{m / 1000:.3f}" for m in marks]], check=True, stdout=subprocess.DEVNULL)
        lost = [m for m in marks if not (Path(d) / f"f{m:07d}.jpg").exists()]
        if lost:
            raise Refusal("frames_failed", f"{len(lost)} of {len(marks)} frames did not come back, the first at {lost[0] / 1000:.3f} s", 10)
        return {m: Image.open(Path(d) / f"f{m:07d}.jpg").copy() for m in marks}


def sheet(frames, times, cols, path):
    """One picture of many frames, each under its time in seconds."""
    pics = [(t, frames[round(t * 1000)]) for t in times]
    w, h = pics[0][1].size
    out = Image.new("RGB", (min(cols, len(pics)) * (w + 6), -(-len(pics) // cols) * (h + 22)), (255, 255, 255))
    d, font = ImageDraw.Draw(out), ImageFont.truetype(FONT, 13)
    for i, (t, im) in enumerate(pics):
        x, y = (i % cols) * (w + 6), (i // cols) * (h + 22)
        d.text((x + 2, y + 3), f"{t:.3f}", fill=(0, 0, 0), font=font)
        out.paste(im, (x, y + 20))
    out.save(path)


def lay_out(video, folder):
    rows, step = even(scan(video))
    if rows[-1]["t"] > LONGEST_S:
        raise Refusal("invalid_args", f"the recording is {rows[-1]['t']:.0f} s; cut it to {LONGEST_S} s or less, one action a clip", 2)
    found = moments(events(rows, step), step)
    times = [r["t"] for r in rows]
    w, h = stills(video, [0], 320)[0].size
    near, far = (170, 130) if h > w * 1.4 else (250, 200)      # a tall phone clip gets narrower frames
    for m in found:
        ts = [t for t in times if m["start"] <= t <= m["end"]]
        m["times"] = ts[:: -(-len(ts) // 48)]  # a long moment shows every second or third frame
    close = stills(video, [t for m in found for t in m["times"]], near) if found else {}
    for i, m in enumerate(found, 1):
        m["picture"] = str(folder / f"moment-{i:02d}.png")
        sheet(close, m["times"], 6, m["picture"])
    every = times[:: max(1, round(1 / step / 8))]
    overview, small = [], stills(video, every, far)
    for n in range(0, len(every), 72):
        overview.append(str(folder / f"overview-{n // 72 + 1}.png"))
        sheet(small, every[n:n + 72], 9, overview[-1])
    return {"seconds": round(rows[-1]["t"], 2), "fps": round(1 / step), "flow": flow(rows, step), "overview": overview,
            "moments": [{"start": round(m["start"], 3), "end": round(m["end"], 3), "picture": m["picture"],
                         "measured": [{"kind": k, "at": round(t, 3), "ms": round(d * 1000), "note": note} for k, t, d, note in m["events"]]}
                        for m in found]}


def report(clip, r):
    f = r["flow"]
    lines = [f"{f['pictures_a_second']} pictures a second while it moves" + (f", under 30 for {f['slow_share']:.0%} of that time" if f["slow_share"] >= 0.05 else "") if f else "nothing moves for long enough to measure"]
    lines += [f"{len(r['moments'])} moment{'' if len(r['moments']) == 1 else 's'} to look at · {r['seconds']} s at {r['fps']} frames a second · {clip}"]
    for m in r["moments"]:
        what = ", ".join(f"{e['kind']} at {e['at']:.2f} s ({e['note']}, {e['ms']} ms)" for e in m["measured"])
        lines.append(f"  {Path(m['picture']).name} · {what}")
    lines.append("measured only; a burst can be an ordinary change · pointer lag shows only in the overview")
    lines.append(f"pictures · {Path(r['overview'][0]).parent}")
    return "\n".join(lines)


def main():
    as_json = "--json" in sys.argv
    started, stamp = time.time(), datetime.now(timezone.utc)
    try:
        p = Parser(prog="see video", add_help=False)
        p.add_argument("clip")
        p.add_argument("--json", action="store_true")
        a = p.parse_args()
        clip = Path(a.clip).expanduser().resolve()
        if not clip.is_file():
            raise Refusal("item_missing", f"no such file: {a.clip}", 12)
        name = re.sub(r"[^a-z0-9]+", "-", clip.stem.lower()).strip("-")[-40:]
        folder = ROOT / "outputs" / "see" / f"{stamp:%Y%m%dT%H%M%SZ}-video-{name}"
        folder.mkdir(parents=True, exist_ok=True)
        r = lay_out(clip, folder)
    except Refusal as exc:
        if as_json:
            print(json.dumps({"ok": False, "code": exc.code, "message": str(exc), **verbs.remedy_for(verbs.load(), exc.code)}))
        else:
            print(f"see video: {exc}", file=sys.stderr)
        return exc.exit_code
    ms, text = int((time.time() - started) * 1000), report(clip, r)
    result = {"ok": True, "clip": str(clip), **r, "ms": ms, "artifact": str(folder)}
    (folder / "video.json").write_text(json.dumps(result, indent=1))
    (folder / "moments.md").write_text(text + "\n")
    with open(ROOT / "logs" / "see-history.jsonl", "a") as f:
        f.write(json.dumps({"ts": f"{stamp:%Y-%m-%dT%H:%M:%SZ}", "img": str(clip), "img2": None, "mode": "video", "model": "measure", "crop": None,
                            "prompt": "", "response": text, "ms": ms, "artifact": str(folder), "caller": os.getcwd(),
                            "tty": os.environ.get("LM_TTY") or None, "session": os.environ.get("LM_SESSION") or None}, ensure_ascii=False) + "\n")
    print(json.dumps(result) if as_json else text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
