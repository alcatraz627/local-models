#!/usr/bin/env python3
"""Sentences whose typed form is known, run again to see whether dictation still gets them right.

Made-up ones are in tests/cases.jsonl, in the repo. The owner's own are beside the history on this Mac and are never copied out
of it. A case holds the words as the speech models wrote them, so a run needs no recording and takes about a second.

lm hear test [run] [--only ID] [--json] · lm hear test list · lm hear test add --heard "..." --want "..." [--app ID] · lm hear test drop ID
"""
import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "dictation"), str(ROOT / "lib")]
import edits  # noqa: E402
import pipeline  # noqa: E402

MADE_UP = ROOT / "dictation" / "tests" / "cases.jsonl"
MINE = Path(os.environ.get("LM_DICTATE_HOME") or Path.home() / ".config" / "lm" / "dictate") / "cases.jsonl"


def read(file, mine):
    try:
        return [{**json.loads(line), "mine": mine} for line in file.read_text().splitlines() if line.strip()]
    except OSError:
        return []


def every():
    return read(MINE, True) + read(MADE_UP, False)


def run(case, ask=None):
    """The case with what came out now: {id, ok, got, ms}."""
    started = time.monotonic()
    got = pipeline.run({"text": case["heard"]}, case.get("field") or {"app": case.get("app") or "com.mitchellh.ghostty"}, ask=ask)
    return {"id": case["id"], "ok": got["text"] == case["want"], "got": got["text"], "ms": round((time.monotonic() - started) * 1000)}


def write(rows):
    MINE.parent.mkdir(parents=True, exist_ok=True)
    part = MINE.with_suffix(f".{os.getpid()}")
    part.write_text("".join(json.dumps({k: v for k, v in r.items() if k != "mine"}, ensure_ascii=False) + "\n" for r in rows))
    part.chmod(0o600)
    part.replace(MINE)


def add(heard, want, app="", note=""):
    """Keep a sentence as one of the owner's. The same words said again replace the old answer."""
    made = {"id": "my-" + hashlib.sha1(f"{app}\n{heard}".encode()).hexdigest()[:8], "heard": heard, "want": want, **({"app": app} if app else {}), **({"note": note} if note else {})}
    write([made, *(r for r in read(MINE, True) if r["id"] != made["id"])])
    return made


def main(argv):
    ap = argparse.ArgumentParser(prog="lm hear test", description="does dictation still get known sentences right?")
    ap.add_argument("do", nargs="?", default="run", choices=["run", "list", "add", "drop"])
    ap.add_argument("id", nargs="?", default="")
    ap.add_argument("--only", action="append", default=[], help="run this one; can be given more than once")
    ap.add_argument("--heard", default="")
    ap.add_argument("--want", default="")
    ap.add_argument("--app", default="", help="the app it is typed in, by its bundle id")
    ap.add_argument("--note", default="")
    ap.add_argument("--json", action="store_true", help="one JSON object a line")
    a = ap.parse_args(argv)
    if a.do == "add":
        if not a.heard.strip() or not a.want.strip():
            ap.error("add needs --heard and --want")
        made = add(a.heard.strip(), a.want, a.app, a.note)
        print(json.dumps({"ok": True, **made}, ensure_ascii=False) if a.json else f"kept as {made['id']}")
        return 0
    if a.do == "drop":
        rows = read(MINE, True)
        left = [r for r in rows if r["id"] != a.id]
        if len(left) == len(rows):
            print(json.dumps({"ok": False, "error": "no_such_case"}) if a.json else f"lm hear test: no test of yours is called {a.id or 'that'}", file=sys.stdout if a.json else sys.stderr)
            return 2
        write(left)
        print(json.dumps({"ok": True}) if a.json else "dropped")
        return 0
    cases = [c for c in every() if not a.only or c["id"] in a.only]
    if a.do == "list":
        for c in cases:
            print(json.dumps(c, ensure_ascii=False) if a.json else f"{c['id']:<14} {c['heard'][:90]}")
        return 0
    edits.ready()                               # so the first one is not judged while the model loads
    bad = 0
    for c in cases:
        r = run(c)
        bad += not r["ok"]
        if a.json:
            print(json.dumps(r, ensure_ascii=False), flush=True)
        elif not r["ok"]:
            print(f"{c['id']}\n  heard  {c['heard']!r}\n  want   {c['want']!r}\n  got    {r['got']!r}", flush=True)
    if not a.json:
        print(f"{len(cases) - bad} of {len(cases)} right")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
