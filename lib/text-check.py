#!/usr/bin/env python3
"""Whether the words a prompt quoted can be read in the finished image.

Image models often misspell or drop lettering, and a person otherwise has to zoom in
to find out. This reads the image with Apple Vision (mac-ocr, no model, no network)
and says, for each quoted phrase, whether its words appear in order.

Usage: text-check.py IMAGE PROMPT
Prints one JSON line: {"quoted": [...], "found": [...], "missing": [...], "read": "..."}
and exits 0 when every quoted phrase was found, 1 when one is missing, 2 when the
prompt quotes nothing, 3 when mac-ocr is not installed. The matching is the same as
probe/imagegen/checks.py check_text, so the tool and the eval agree on "found".
"""
import json
import re
import shutil
import subprocess
import sys


def tokens(text):
    return [t.strip(".") for t in re.findall(r"[A-Z0-9$.']+", text.upper()) if t.strip(".")]


def quoted(prompt):
    """Phrases inside straight or curly double quotes."""
    return [q.strip() for q in re.findall(r'["“]([^"”]+)["”]', prompt) if q.strip()]


def in_order(want, got):
    at = 0
    for word in want:
        if word not in got[at:]:
            return False
        at = got.index(word, at) + 1
    return True


def main():
    image, prompt = sys.argv[1], sys.argv[2]
    phrases = quoted(prompt)
    if not phrases:
        print(json.dumps({"quoted": []}))
        return 2
    if not shutil.which("mac-ocr"):
        print(json.dumps({"quoted": phrases, "why": "mac-ocr is not installed"}))
        return 3
    out = subprocess.run(["mac-ocr", "--format", "jsonl", image], capture_output=True, text=True, timeout=60)
    read = "\n".join(json.loads(line).get("text", "") for line in out.stdout.splitlines() if line.strip().startswith("{"))
    got = tokens(read)
    found = [p for p in phrases if in_order(tokens(p), got)]
    missing = [p for p in phrases if p not in found]
    print(json.dumps({"quoted": phrases, "found": found, "missing": missing, "read": read[:300]}))
    return 0 if not missing else 1


if __name__ == "__main__":
    sys.exit(main())
