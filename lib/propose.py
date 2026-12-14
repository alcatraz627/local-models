#!/usr/bin/env python3
"""Turns a card or a rough note into a gcc improvement proposal, drafted by a local model you pick.

The model fills in the title, category, effort, tier and body from the card. You see the draft
and decide: file it, edit it first, or drop it. Nothing is filed without that yes; a script
that cannot be asked passes --yes, or gets the draft back as JSON to show its own person.

Usage: lm propose [-m MODEL] [--project NAME] [--yes] [--json] "card text"   (or the card on stdin)
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
Q = os.environ.get("LM_PROPOSE_Q") or os.path.join(ROOT, "bin", "q")
PROPOSE = os.environ.get("LM_PROPOSE_SH") or os.path.expanduser("~/.claude/scripts/propose.sh")
CATEGORIES = ["hooks", "scripts", "skills", "config", "docs", "other"]
EFFORTS = ["small", "medium", "large"]
TIERS = ["minor", "moderate", "project"]
SCHEMA = {"type": "object", "required": ["title", "body", "category", "effort", "tier", "tags"],
          "properties": {"title": {"type": "string"}, "body": {"type": "string"},
                         "category": {"type": "string", "enum": CATEGORIES},
                         "effort": {"type": "string", "enum": EFFORTS}, "tier": {"type": "string", "enum": TIERS},
                         "tags": {"type": "array", "items": {"type": "string"}}}}
PROMPT = """Turn this card into an improvement proposal for the owner's Claude Code setup (gcc).
title: one line under 80 characters saying what should change, imperative.
body: two to five plain sentences: the problem as the card states it, the change, why it helps.
Keep the owner's own words where they carry the ask. No em-dashes.
category: hooks, scripts, skills, config, docs or other. effort: small, medium or large.
tier: minor (a passing note), moderate, or project. tags: two or three short words.

The card:
"""


def draft(card, model):
    """Ask the local model for the proposal; returns the parsed draft or raises with the reason."""
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(SCHEMA, f)
        schema = f.name
    try:
        p = subprocess.run([Q, "--no-settings", "-m", model, "--format", schema, "--json", PROMPT + card],
                           capture_output=True, text=True, timeout=600)
    finally:
        os.unlink(schema)
    try:
        out = json.loads(p.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise RuntimeError(f"the model call failed: {(p.stderr or p.stdout).strip()[:300]}")
    if not out.get("ok"):
        raise RuntimeError(out.get("error") or out.get("message") or "the model call failed")
    d = out.get("data") or json.loads(out.get("text") or "{}")
    return check(d)


def check(d):
    """The draft, with every field present and inside the values propose.sh takes."""
    problems = [k for k in SCHEMA["required"] if not d.get(k)]
    for key, allowed in (("category", CATEGORIES), ("effort", EFFORTS), ("tier", TIERS)):
        if d.get(key) not in allowed:
            problems.append(f"{key} '{d.get(key)}'")
    if problems:
        raise RuntimeError("the draft is missing or has bad values for: " + ", ".join(problems))
    d["title"] = " ".join(d["title"].split())[:100]
    d["tags"] = [t.strip().replace(" ", "-") for t in d["tags"] if t.strip()][:4]
    return d


def show(d, project):
    print(f"\n  {d['title']}\n")
    for line in d["body"].splitlines():
        print(f"  {line}")
    print(f"\n  {d['category']} · effort {d['effort']} · {d['tier']} · project {project} · tags {', '.join(d['tags'])}\n")


def edit(d):
    """Open the draft in $EDITOR as JSON and read it back, checked again."""
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(d, f, indent=2)
        path = f.name
    subprocess.run([os.environ.get("EDITOR", "vi"), path])
    with open(path) as f:
        d = json.load(f)
    os.unlink(path)
    return check(d)


def file_it(d, project, source_tag):
    tags = " ".join(d["tags"] + ([source_tag] if source_tag else []))
    p = subprocess.run(["bash", PROPOSE, "add", "--title", d["title"], "--body", d["body"],
                        "--category", d["category"], "--effort", d["effort"], "--tier", d["tier"],
                        "--project", project, "--tags", tags], capture_output=True, text=True, timeout=60)
    if p.returncode != 0:
        raise RuntimeError(f"propose.sh refused it: {(p.stderr or p.stdout).strip()[:300]}")
    return p.stdout.strip()


def usage():
    """The help screen, in the shape every lm tool uses (lib/helpfmt.py)."""
    sys.path.insert(0, os.path.join(ROOT, "lib"))
    from helpfmt import Screen, color_on
    sc = Screen(color=color_on(), show_all="--all" in sys.argv, cmd_all="lm propose -h --all")
    sc.title("lm propose", "draft a gcc proposal from a card with a local model, filed on your yes")
    sc.section("USAGE")
    sc.row("usage", 'lm propose "card text"', "draft it, then file, edit or drop")
    sc.row("usage", "... | lm propose", "the card on stdin")
    sc.section("EXAMPLES")
    sc.row("example", 'lm propose "lm q needs settings"', "a draft on the small model")
    sc.row("example", "pbpaste | lm propose -m big", "a card from the clipboard, on the big model")
    sc.section("OPTIONS")
    sc.row("option", "-m, --model M", "the local model that drafts it (default small)")
    sc.row("option", "--project NAME", "the proposal's project (default gcc)")
    sc.row("option", "--yes", "file it without asking")
    sc.row("option", "--json", "{ok, filed, draft} on stdout")
    sc.section("NOTES")
    sc.note("With no terminal and no --yes it prints the draft as JSON and files nothing.")
    return "\n".join(sc.render())


def main(argv):
    model, project, yes, as_json, words = "small", "gcc", False, False, []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("-h", "--help"):
            print(usage())
            return 0
        if a == "--all":
            i += 1
            continue
        if a in ("-m", "--model", "--project") and i + 1 < len(argv):
            if a == "--project":
                project = argv[i + 1]
            else:
                model = argv[i + 1]
            i += 2
            continue
        if a == "--yes":
            yes = True
        elif a == "--json":
            as_json = True
        elif a.startswith("-") and a != "-":
            print(f"lm propose: unknown flag {a} (lm propose -h)", file=sys.stderr)
            return 2
        else:
            words.append(a)
        i += 1
    card = " ".join(w for w in words if w != "-").strip()
    if (not card or "-" in words) and not sys.stdin.isatty():
        card = (card + "\n" + sys.stdin.read()).strip()
    if not card:
        print('lm propose: give the card text: lm propose "..." or pipe it in', file=sys.stderr)
        return 2
    try:
        d = draft(card, model)
    except RuntimeError as e:
        print(json.dumps({"ok": False, "code": "draft_failed", "message": str(e)}) if as_json
              else f"lm propose: {e}", file=sys.stdout if as_json else sys.stderr)
        return 1
    interactive = sys.stdin.isatty() and sys.stdout.isatty() and not as_json
    if not yes and not interactive:
        # No one to ask: hand the draft back, file nothing.
        print(json.dumps({"ok": True, "filed": False, "draft": d, "file_with": "lm propose --yes ..."}))
        return 0
    if not yes:
        while True:
            show(d, project)
            choice = input("  file it? [y]es, [e]dit, [n]o: ").strip().lower()[:1]
            if choice == "e":
                try:
                    d = edit(d)
                except (RuntimeError, ValueError) as e:
                    print(f"  that edit does not check out: {e}")
                continue
            if choice != "y":
                print("  dropped; nothing filed")
                return 0
            break
    try:
        out = file_it(d, project, "src:lm-propose")
    except RuntimeError as e:
        print(f"lm propose: {e}", file=sys.stderr)
        return 1
    print(json.dumps({"ok": True, "filed": True, "draft": d, "propose": out}) if as_json else out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
