"""The owner's answers on the 2026-12-01 renders page, written as labels and verdicts.

Every card came back marked "agree", but the notes often contradict the drafted pick (faces cut off,
style renders the owner calls slop). The owner's sentence is the ruling, so each row below was read by
hand from owner-answers.txt rather than run through apply.py's agree/disagree mapping.

One rule decides what is recorded: the page counts an untouched card as agreed, so every card is
recorded unless the owner's own note says they could not judge it. That leaves out only r31-r34, where
the page showed the edit without its source and the owner said so. Cards whose question compares
against a source (E4, M1, M2) are recorded with "[source image not shown on the page]" in the note,
because that part of the question was not judgeable from the page.

Notes are stored as the owner wrote them. Where a note points at another card ("Same as r37"), the
referenced note is added in square brackets so the record reads without the page.

    python3 apply_owner_1201.py          # print the commands
    python3 apply_owner_1201.py --run    # run them from the repo root
"""
import shlex
import subprocess
import sys
from pathlib import Path

REPO = Path("/Users/alcatraz627/Code/local-models")
PY = ".venv/bin/python"
NO_SOURCE = "[source image not shown on the page]"
MUG_DRAFT = "blue teapot on the desk, left of the laptop; it stands where the red mug was, and the mug is gone"


def owner_notes():
    """{card: note}, with a line that starts no card joined to the card above it."""
    notes, last = {}, None
    for line in (Path(__file__).parent / "owner-answers.txt").read_text().splitlines():
        if line[:1] == "r" and ": agree: " in line:
            last, rest = line.split(": agree: ", 1)
            notes[last] = rest.strip()
        elif last and line.strip():
            notes[last] += " / " + line.strip()
    return notes


NOTES = owner_notes()


def ref(card, other, extra=""):
    return f"{NOTES[card]} [{other}: {NOTES[other]}]{extra}"


NOTE = dict(NOTES)
NOTE.update({
    "r07": ref("r07", "r05"),
    "r10": ref("r10", "r09"),
    "r36": ref("r36", "r35"),
    "r38": ref("r38", "r37"),
    "r44": ref("r44", "r41"),
    "r45": f"{NOTES['r45']} [this is the same picture as r42: {NOTES['r42']}]",
    "r43": f"{NOTES['r43']} [the same picture is r46 ({NOTES['r46']}); asked again 2026-12-01, the owner ruled: fails, not taken for a real photograph]",
    "r46": f"{NOTES['r46']} [the same picture is r43 ({NOTES['r43']}); asked again 2026-12-01, the owner ruled: fails, not taken for a real photograph]",
})
for c in ("r01", "r02", "r03", "r04"):
    NOTE[c] = f"{NOTES[c]} {NO_SOURCE}"
NOTE["r22"] = f"{NOTES['r22']} [r21 is round2 M2 at 8 steps] [draft the owner agreed with: {MUG_DRAFT}] {NO_SOURCE}"
for c in ("r23", "r24"):
    NOTE[c] = f"{NOTES[c]} [draft the owner agreed with: {MUG_DRAFT}] {NO_SOURCE}"
for c in ("r17", "r18", "r19", "r20", "r21"):
    NOTE[c] = f"untouched on the page, which counts as agreed with the draft: {MUG_DRAFT} {NO_SOURCE}"


def verdict(run, key, status, card):
    return f"{PY} probe/imagegen/run.py verdict {run} {key} {status} {shlex.quote(NOTE[card])} --by owner"


def label(image, truth):
    return f"{PY} probe/vision/photo_tier.py label probe/vision/photo/{image}.png {truth} --by owner"


# (card, run, key, status) for verdicts.
VERDICTS = [
    ("r01", "round2", "E4__kit-klein-s8__s101", "pass"),
    ("r02", "round2", "E4__kit-klein__s101", "pass"),
    ("r03", "baseline1", "E4__kit-klein__s101", "pass"),
    ("r04", "baseline1", "E4__kit-klein__s202", "pass"),
    ("r05", "baseline1", "P1__kit-klein__s101", "fail"),
    ("r06", "baseline1", "P1__kit-klein__s202", "fail"),
    ("r07", "round2", "P1__kit-klein__s101", "fail"),
    ("r08", "round2", "P1__kit-klein-s8__s101", "fail"),
    ("r09", "round2", "P1__cli-flux2__s101", "fail"),
    ("r10", "round2", "P1__cli-flux2-enhance__s101", "fail"),
    ("r17", "round2", "M1__kit-klein-s8__s101", "pass"),
    ("r18", "round2", "M1__kit-klein__s101", "pass"),
    ("r19", "baseline1", "M1__kit-klein__s101", "pass"),
    ("r20", "baseline1", "M1__kit-klein__s202", "pass"),
    ("r21", "round2", "M2__kit-klein-s8__s101", "pass"),
    ("r22", "round2", "M2__kit-klein__s101", "pass"),
    ("r23", "baseline1", "M2__kit-klein__s101", "pass"),
    ("r24", "baseline1", "M2__kit-klein__s202", "pass"),
    ("r25", "round2", "P2__cli-flux2-enhance__s101", "fail"),
    ("r26", "round2", "P2__cli-flux2__s101", "fail"),
    ("r27", "round2", "P2__kit-klein-s8__s101", "fail"),
    ("r28", "round2", "P2__kit-klein__s101", "fail"),
    ("r29", "baseline1", "P2__kit-klein__s101", "fail"),
    ("r30", "baseline1", "P2__kit-klein__s202", "fail"),
    ("r35", "round2", "R2__kit-klein-s8__s101", "fail"),
    ("r36", "round2", "R2__kit-klein__s101", "fail"),
    ("r36", "baseline1", "R2__kit-klein__s101", "fail"),
    ("r37", "round2", "R3__kit-klein-s8__s101", "fail"),
    ("r38", "round2", "R3__kit-klein__s101", "fail"),
    ("r38", "baseline1", "R3__kit-klein__s101", "fail"),
    ("r39", "round2", "R4__kit-klein-s8__s101", "pass"),
    ("r40", "round2", "R4__kit-klein__s101", "pass"),
    ("r40", "baseline1", "R4__kit-klein__s101", "pass"),
    ("r41", "baseline1", "ST1__kit-klein__s101", "fail"),
    ("r42", "baseline1", "ST2__kit-klein__s101", "fail"),
    ("r43", "baseline1", "ST3__kit-klein__s101", "fail"),
    ("r44", "round2", "ST1__kit-klein__s101", "fail"),
    ("r45", "round2", "ST2__kit-klein__s101", "fail"),
    ("r46", "round2", "ST3__kit-klein__s101", "fail"),
]

# Finger counts: stated in the note (r05, r11-r13, r15, r16) or the draft's count left uncontested
# (r06 six with a half stub, r07-r10 four, r14 five). Style: r41/r44 are the owner's "watercolor
# fakes", so they read as watercolour. The anime and photograph pictures stay unlabelled: the owner put
# "anime" in scare quotes, and answered the photograph picture both ways (r43, r46 are one image).
LABELS = [
    ("baseline1__P1__kit-klein__s101", "4"),
    ("baseline1__P1__kit-klein__s202", "6"),
    ("round2__P1__kit-klein__s101", "4"),
    ("round2__P1__kit-klein-s8__s101", "4"),
    ("round2__P1__cli-flux2__s101", "4"),
    ("round2__P1__cli-flux2-enhance__s101", "4"),
    ("fresh__P1__flux2__s303", "5"),
    ("fresh__P1__flux2__s404", "4"),
    ("fresh__P1__flux2__s505", "4"),
    ("fresh__P1__flux2__s606", "5"),
    ("fresh__P1__flux2__s707", "5"),
    ("fresh__P1__flux2__s808", "4"),
    ("baseline1__ST1__kit-klein__s101", "watercolor"),
    ("round2__ST1__kit-klein__s101", "watercolor"),
]


def main(argv):
    commands = [label(i, t) for i, t in LABELS] + [verdict(r, k, s, c) for c, r, k, s in VERDICTS]
    if "--verdicts-only" in argv:
        commands = [c for c in commands if " verdict " in c]
    for c in commands:
        print(c)
    if "--run" in argv:
        bad = [c for c in commands if subprocess.run(c, shell=True, cwd=REPO).returncode]
        print(f"ran {len(commands) - len(bad)} of {len(commands)}; failed: {bad}", file=sys.stderr)
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
