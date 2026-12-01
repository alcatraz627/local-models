"""Turn the owner's answers on the renders page into owner labels and verdicts.

Reads the answer string the page submits (a file path, or stdin), and the page's config.json beside
this script. A card left as agreed runs its drafted commands. A DISAGREE card is corrected from its
note: a finger count or style word replaces the label (and the hand or style verdict follows it), and
a verdict-only card flips pass and fail, carrying the note as the verdict's note. A DISAGREE with a
note it cannot read is listed and skipped, never guessed.

    python3 apply.py ANSWER_FILE          # print the commands
    python3 apply.py ANSWER_FILE --run    # run them from the repo root
"""
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
REPO = Path("/Users/alcatraz627/Code/local-models")
STYLE_WORDS = ("photograph", "watercolor", "anime", "render")


def parse(answer):
    """{card id: (agreed, note)} for every card the answer names."""
    out = {}
    for line in answer.splitlines():
        m = re.match(r"\s*(r\d\d)\s*:\s*(agree|disagree)\s*(?::\s*(.*))?$", line, re.I)
        if m:
            out[m.group(1)] = (m.group(2).lower() == "agree", (m.group(3) or "").strip())
    return out


def corrected(card, note):
    """The card's commands rewritten from the owner's note, or None when the note gives nothing to go on."""
    cmds = [v for k, v in card["slots"].items() if k.startswith("COMMAND")]
    label = next((c for c in cmds if " label " in c), None)
    if label:
        task = card["title"].split(":")[0]
        if task.startswith("ST"):
            truth = next((w for w in STYLE_WORDS if w in note.lower().replace("watercolour", "watercolor")), None)
            asked = {"ST1": "watercolor", "ST2": "anime", "ST3": "photograph"}.get(task)
            verdict = "pass" if truth == asked else "fail"
        else:
            num = re.search(r"\b(\d{1,2})\b", note)
            truth = num.group(1) if num else None
            verdict = "pass" if truth == "5" else "fail"
        if truth is None:
            return None
        out = []
        for c in cmds:
            if " label " in c:
                parts = shlex.split(c)
                parts[parts.index("label") + 2] = truth
                out.append(shlex.join(parts))
            else:
                out.append(re.sub(r" (pass|fail) \"[^\"]*\" --by owner$", f" {verdict} {shlex.quote(note)} --by owner", c))
        return out
    out = []
    for c in cmds:
        m = re.search(r" (pass|fail) \"[^\"]*\" --by owner$", c)
        if not m:
            return None
        flipped = "fail" if m.group(1) == "pass" else "pass"
        out.append(c[:m.start()] + f" {flipped} {shlex.quote(note or 'owner disagreed with the draft')} --by owner")
    return out


def main(argv):
    text = Path(argv[0]).read_text() if argv and argv[0] != "-" else sys.stdin.read()
    config = json.loads((HERE / "config.json").read_text())
    said = parse(text)
    commands, skipped = [], []
    for card in config["sections"]:
        agreed, note = said.get(card["id"], (True, ""))
        if agreed:
            commands += [v for k, v in card["slots"].items() if k.startswith("COMMAND")]
            continue
        fixed = corrected(card, note)
        if fixed is None:
            skipped.append(f"{card['id']} {card['title'][:50]}: note {note!r} gives no answer")
        else:
            commands += fixed
    for c in commands:
        print(c)
    for s in skipped:
        print("SKIPPED", s, file=sys.stderr)
    if "--run" in argv:
        bad = [c for c in commands if subprocess.run(c, shell=True, cwd=REPO).returncode]
        print(f"ran {len(commands) - len(bad)} of {len(commands)}; failed: {bad}", file=sys.stderr)
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
