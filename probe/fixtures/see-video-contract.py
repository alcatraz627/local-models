#!/usr/bin/env python3
"""lib/see-video.py points at the faults planted in a recording, and keeps time on an uneven one.

    .venv/bin/python probe/fixtures/see-video-contract.py

The recording comes from the gcc's planted-fault clip maker, with a fixed seed. Ten of its eleven faults
must fall inside a moment. The eleventh, a control that trails the pointer, is not measured.
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAKER = Path.home() / ".claude/scripts/smoothness/canary.py"
spec = importlib.util.spec_from_file_location("see_video", ROOT / "lib" / "see-video.py")
sv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sv)

fails, checks = [], 0


def check(name, ok, detail=""):
    global checks
    checks += 1
    if not ok:
        fails.append(f"{name}: {detail}")


def row(t, c=0.02):
    return {"t": t, "c": c, "box": (0, 0, 1, 1), "s": 0}


def kinds(rows):
    steady, step = sv.even(rows)
    return [(e[0], round(e[2] * 1000)) for e in sv.events(steady, step)]


# A Mac recording stamps frames 5 to 16 ms apart and leaves still ones out. Smooth movement is no fault.
jitter = [0.0, 0.004, -0.004, 0.003, -0.002]
smooth = [row(i / 60 + jitter[i % 5]) for i in range(1, 60)]
check("uneven but smooth", kinds([row(0, 0)] + smooth) == [], kinds([row(0, 0)] + smooth))
paused = [r if r["t"] < 0.5 else {**r, "t": r["t"] + 0.2} for r in smooth]
got = kinds([row(0, 0)] + paused)
check("a 200 ms gap in it is one stall", [k for k, _ in got if k != "burst"] == ["stall"] and abs(got[0][1] - 200) <= 34, got)

# The same scroll at a sixth of the pictures reads as the worse one, though no moment in it is odd.
steady = [row(i / 60) for i in range(120)]
slow = [r if i % 6 == 0 else {**r, "c": 0} for i, r in enumerate(steady)]
check("a smooth clip says 60 pictures a second", sv.flow(steady, 1 / 60) == {"pictures_a_second": 60, "slow_share": 0, "moving_s": 2.0}, sv.flow(steady, 1 / 60))
check("a slow one says 10", sv.flow(slow, 1 / 60)["pictures_a_second"] == 10 and sv.flow(slow, 1 / 60)["slow_share"] == 1, sv.flow(slow, 1 / 60))
# A phone draws a scroll frame late and then moves twice as far: no leap. A frame that jumps and stays jumped is one.
late = [{**r, "c": 0.1, "s": 0 if i % 20 == 9 else 16 if i % 20 == 10 else 8} for i, r in enumerate(steady)]
leap = [{**r, "c": 0.1, "s": 60 if i == 50 else 8} for i, r in enumerate(steady)]
check("a late frame is no jolt", "jolt" not in [e[0] for e in sv.events(late, 1 / 60)], sv.events(late, 1 / 60))
check("a leap is one", "jolt" in [e[0] for e in sv.events(leap, 1 / 60)], "none found")

with tempfile.TemporaryDirectory() as d:
    try:
        sv.scan(__file__)
        check("a text file is refused", False, "it was read as a video")
    except sv.Refusal as exc:
        check("a text file is refused", exc.exit_code == 12, exc)
    if MAKER.exists():
        subprocess.run([sys.executable, str(MAKER), "make", d, "--seed", "7"], check=True, capture_output=True)
        out = Path(d) / "out"
        out.mkdir()
        r = sv.lay_out(Path(d) / "watch/clip.mp4", out)
        for f in json.loads((Path(d) / "key.json").read_text())["faults"]:
            if f["kind"] == "lag":
                continue
            a = f["start_s"]
            hit = [m for m in r["moments"] if m["start"] <= a + 0.02 and m["end"] >= a - 0.02]
            check(f"{f['kind']} at {a:.2f} s is in a moment", hit, "no moment covers it")
        check("every picture was written", all(Path(p).stat().st_size > 1000 for p in r["overview"] + [m["picture"] for m in r["moments"]]))

for f in fails:
    print("FAIL", f)
print(f"see video contract: {checks - len(fails)} ok, {len(fails)} failed" + ("" if MAKER.exists() else " (no clip maker here, so no recording was tried)"))
sys.exit(1 if fails else 0)
