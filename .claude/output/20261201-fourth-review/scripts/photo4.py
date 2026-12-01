"""photo_tier.py label edge cases, run on a scratch copy of labels.json (the repo file is never written).

1. The owner labels a style row the way they spell it (watercolour) or by a near word (photo), then a
   model answers correctly: is it scored as right?
2. The owner labels a finger count with a typo or a word: what does label() do?
3. A label written by label() is scorable, and stops being scorable when the image changes.
"""
import json, pathlib, shutil, sys, time
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a47d6c545a63f2813/probe/vision")
sys.path.insert(0, str(WT))
import photo_tier as pt

SCR = pathlib.Path(f"/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad/photo4-{int(time.time())}")
SCR.mkdir(parents=True)
shutil.copy(WT / "labels.json", SCR / "labels.json")
pt.LABELS = SCR / "labels.json"


def row(name):
    return next(r for r in json.loads(pt.LABELS.read_text())["rows"] if r["image"].endswith(name))


print("1. style rows labelled by the owner, then a correct reply")
for name, truth, reply in [("baseline1__ST1__kit-klein__s101.png", "watercolour", "ANSWER: watercolour"),
                           ("baseline1__ST1__kit-klein__s101.png", "watercolour", "ANSWER: watercolor"),
                           ("baseline1__ST1__kit-klein__s101.png", "Watercolor", "ANSWER: watercolor"),
                           ("baseline1__ST3__kit-klein__s101.png", "photo", "ANSWER: photograph"),
                           ("baseline1__ST3__kit-klein__s101.png", "a photograph", "ANSWER: photograph")]:
    pt.label(name, truth, "owner")
    r = row(name)
    print(f"   truth {r['truth']!r:16s} scorable={pt.scorable(r)}  reply {reply!r:24s} graded right={pt.grade(r, reply)}")

print("2. finger counts typed by the owner")
for truth in ("4", "4.0", "four", "-1", "40"):
    try:
        pt.label("baseline1__P1__kit-klein__s101.png", truth, "owner")
        r = row("baseline1__P1__kit-klein__s101.png")
        print(f"   {truth!r:7s} stored {r['truth']!r} scorable={pt.scorable(r)}")
    except (ValueError, SystemExit) as exc:
        print(f"   {truth!r:7s} refused: {type(exc).__name__}: {str(exc)[:60]}")
