#!/usr/bin/env python3
"""Whether the words a prompt asks to be written in the image can be read in the finished image.

Image models often misspell or drop lettering, and a person otherwise has to zoom in
to find out. This reads the image with Apple Vision (mac-ocr, no model, no network)
and says, for each phrase meant to be written, whether its words appear together and
in order.

Usage:
  text-check.py IMAGE PROMPT     check the image; prints one JSON line
  text-check.py --phrases PROMPT print the phrases meant to be written, one per line

Exit codes: 0 every phrase found, 1 a phrase missing, 2 nothing to check (no phrase meant
to be written), 3 mac-ocr not installed, 4 the check itself failed. Only 1 means "missing".

A quoted phrase counts as text to write only when the prompt says so (reads, says, sign,
title, label, words...), so scare quotes ("a 'vintage' car") and inch marks (24" monitor)
are left alone. A phrase with no letters or digits cannot be checked and is skipped.
The matching agrees with probe/imagegen/checks.py check_text on order and on the words
standing together; it does not fail on other words in the image, which a scene may have.
"""
import json
import re
import shutil
import subprocess
import sys

# Words that say a quoted phrase is lettering to draw, not emphasis.
WRITTEN = re.compile(r"\b(read|reads|reading|say|says|saying|said|text|word|words|lettering|letters|written|writing|"
                     r"title|titled|headline|heading|subtitle|caption|label|labelled|labeled|sign|signs|banner|logo|"
                     r"engraved|printed|spelled|spelling|slogan|tagline|inscription|menu|poster|price)\b", re.I)
# An opening quote not glued to a digit or letter (so 24" is an inch mark), and its closing quote.
QUOTED = re.compile(r'(?<![0-9A-Za-z])["“]([^"”\n]{1,120})["”]')


def tokens(text):
    return [t.strip(".") for t in re.findall(r"[A-Z0-9$.']+", text.upper()) if t.strip(".")]


def phrases(prompt):
    """The quoted phrases meant to be written, or nothing when the prompt never says it wants text."""
    if not WRITTEN.search(prompt):
        return []
    return [q.strip() for q in QUOTED.findall(prompt) if tokens(q)]


def together(want, got):
    """The phrase's words appear side by side, in order, somewhere in what was read."""
    n = len(want)
    return any(got[i:i + n] == want for i in range(len(got) - n + 1))


def main():
    if sys.argv[1] == "--phrases":
        print("\n".join(phrases(sys.argv[2])))
        return 0
    image, prompt = sys.argv[1], sys.argv[2]
    wanted = phrases(prompt)
    if not wanted:
        print(json.dumps({"quoted": []}))
        return 2
    if not shutil.which("mac-ocr"):
        print(json.dumps({"quoted": wanted, "why": "mac-ocr is not installed"}))
        return 3
    out = subprocess.run(["mac-ocr", "--format", "jsonl", image], capture_output=True, text=True, timeout=60)
    read = "\n".join(json.loads(line).get("text", "") for line in out.stdout.splitlines() if line.strip().startswith("{"))
    got = tokens(read)
    found = [p for p in wanted if together(tokens(p), got)]
    missing = [p for p in wanted if p not in found]
    print(json.dumps({"quoted": wanted, "found": found, "missing": missing, "read": read[:300]}))
    return 0 if not missing else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as err:          # a broken check must never read as "the words are missing"
        print(json.dumps({"error": f"{type(err).__name__}: {err}"}))
        sys.exit(4)
