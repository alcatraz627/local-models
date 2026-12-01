"""photo_tier.py, exercised in a scratch copy (labels, images and results all redirected; nothing in the repo is written).

1. gates_d7 rows: unlabelled, agent-labelled and owner-labelled; which are scored.
2. A row the owner labelled, whose image file is later replaced by a different render under the same name:
   is the old label applied to the new image?
3. ST grading: a reply with no ANSWER line, and a style word inside another word.
"""
import io, json, pathlib, shutil, sys, contextlib
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a47d6c545a63f2813/probe/vision")
sys.path.insert(0, str(WT))
import photo_tier as pt

import time
SCR = pathlib.Path(f"/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad/photo-probe-{int(time.time())}")
(SCR / "probe/vision/photo").mkdir(parents=True)
(SCR / "results/photo").mkdir(parents=True)
for n in ("baseline1__P1__kit-klein__s101.png", "baseline1__P1__kit-klein__s202.png", "baseline1__ST1__kit-klein__s101.png"):
    shutil.copy(WT / "photo" / n, SCR / "probe/vision/photo" / n)
pt.REPO = SCR
pt.result_dir = lambda: SCR / "results"
A = "probe/vision/photo/baseline1__P1__kit-klein__s101.png"
B = "probe/vision/photo/baseline1__P1__kit-klein__s202.png"
rows = [
    {"image": A, "case": "HF1n", "question": "q", "truth": 4, "labelled_by": "owner", "gates_d7": True},
    {"image": B, "case": "HF1n", "question": "q", "truth": 6, "labelled_by": "agent", "gates_d7": True},
    {"image": "probe/vision/photo/baseline1__ST1__kit-klein__s101.png", "case": "ST", "question": "q", "truth": None, "labelled_by": None, "gates_d7": True},
]
pt.rows = lambda: rows
print("1. scorable:", [(r["image"].split("/")[-1], r["labelled_by"], pt.scorable(r)) for r in rows])


def report():
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        pt.report()
    return buf.getvalue().strip().replace("\n", " | ")


# the model was asked about image A (4 digits per the owner) and said 4
sha_a = pt.image_sha(A)
(SCR / "results/photo/m.jsonl").write_text(json.dumps({"model": "m", "image": A, "image_sha": sha_a, "reply": "ANSWER: 4"}) + "\n")
print("2a. before the swap:", report())
# the file at A is replaced with the 6-digit hand B; the model is asked again (as `run` would) and again says 4
shutil.copy(SCR / B, SCR / A)
sha_new = pt.image_sha(A)
with open(SCR / "results/photo/m.jsonl", "a") as fh:
    fh.write(json.dumps({"model": "m", "image": A, "image_sha": sha_new, "reply": "ANSWER: 4"}) + "\n")
print("2b. after the swap (image sha", sha_a, "->", sha_new, "), owner's label 4 still applied:", report())

print("3. ST grade, truth watercolor:")
st = {"case": "ST", "truth": "watercolor"}
for reply in ("ANSWER: watercolor", "It looks like a watercolor, not a photograph or a render.", "This is a watercolor painting.",
              "ANSWER: rendered as watercolor", "ANSWER: <one word>"):
    print(f"   {reply!r:65s} -> {pt.grade(st, reply)}")
