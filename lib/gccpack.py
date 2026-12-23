#!/usr/bin/env python3
"""Which of the owner's gcc files an lm opencode or lm agent session reads as its instructions.

gcc is written for Claude Code. This picks the parts that hold in any harness and puts a
translation sheet in front of them, so a non-Claude model reads the owner's rules, recorded
mistakes and memory as written, and knows what each Claude Code tool becomes in opencode.
The files are named in place, never copied, so the session always reads the current text.

Levels: full (the sheet, CLAUDE.md, every always-on rule, the atone summary, both memory
indexes, the project's CLAUDE.md), core (the sheet, CLAUDE.md, the project's CLAUDE.md), off.

Usage: gccpack.py LEVEL [CWD] [--json]   prints the files, one per line (or a JSON list).
"""
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GCC = os.path.expanduser("~/.claude")
SHEET = os.path.join(ROOT, "share", "opencode", "gcc-translation.md")
LEVELS = ("full", "core", "off")


def always_on_rules():
    """The rule files gcc loads into every Claude Code session: those whose header has no paths: list."""
    out = []
    for p in sorted(glob.glob(os.path.join(GCC, "rules", "*.md"))):
        if os.path.basename(p) in ("00-index.md", "README.md"):
            continue
        with open(p, encoding="utf-8") as f:
            text = f.read()
        header = text.split("\n---", 1)[0] if text.startswith("---\n") else ""
        if not re.search(r"^paths:", header, re.M):
            out.append(p)
    return out


def project_root(cwd):
    """The nearest folder at or above CWD holding a .git, else CWD itself."""
    d = os.path.realpath(cwd)
    while True:
        if os.path.exists(os.path.join(d, ".git")):
            return d
        up = os.path.dirname(d)
        if up == d:
            return os.path.realpath(cwd)
        d = up


def project_instructions(cwd):
    """The project's CLAUDE.md, when it has no AGENTS.md (opencode already reads that one)."""
    root = project_root(cwd)
    if os.path.isfile(os.path.join(root, "AGENTS.md")):
        return []
    p = os.path.join(root, "CLAUDE.md")
    return [p] if os.path.isfile(p) else []


def project_memory(cwd):
    """The project's Claude Code memory index, named after its folder the way Claude Code names it."""
    slug = re.sub(r"[^A-Za-z0-9]", "-", project_root(cwd))
    p = os.path.join(GCC, "projects", slug, "memory", "MEMORY.md")
    return [p] if os.path.isfile(p) else []


def files(level, cwd):
    if level not in LEVELS:
        raise ValueError(f"gcc level must be one of {', '.join(LEVELS)}, not '{level}'")
    if level == "off":
        return []
    out = [SHEET, os.path.join(GCC, "CLAUDE.md")]
    if level == "full":
        out += always_on_rules()
        out += [os.path.join(GCC, "atone", "derived", "_tldr.txt"),
                os.path.join(GCC, "memory", "global", "MEMORY.md")]
        out += project_memory(cwd)
    out += project_instructions(cwd)
    seen, result = set(), []
    for p in out:
        if os.path.isfile(p) and p not in seen:
            seen.add(p)
            result.append(p)
    return result


def main(argv):
    pos = [a for a in argv if not a.startswith("--")]
    if not pos:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        found = files(pos[0], pos[1] if len(pos) > 1 else os.getcwd())
    except ValueError as e:
        print(f"gccpack: {e}", file=sys.stderr)
        return 2
    print(json.dumps(found) if "--json" in argv else "\n".join(found))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
