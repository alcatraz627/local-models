#!/usr/bin/env python3
"""The names dictation should spell right: yours, the agents' and the projects'.

Yours are the setting hear.names, and fixing a word in the panel adds to it. The agents' and projects' are looked up from
Frontdesk after a dictation, so that no dictation waits for it.

Usage: lm hear names · lm hear names --was "WHAT IT WROTE" --now "WHAT YOU MEANT" · lm hear names --forget NAME
"""
import argparse
import difflib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "dictation"), str(ROOT / "lib")]
import hear_pair  # noqa: E402

KEPT = Path(os.environ.get("LM_DICTATE_HOME") or Path.home() / ".config" / "lm" / "dictate") / "names.json"
OLD = 600               # seconds after which they are looked up again
PLAIN = {"claude", "code", "opus", "sonnet", "fable", "gcc", "work", "agent", "mac", "dev", "test"}
DICTIONARY = Path("/usr/share/dict/words")
ALIKE = 0.5             # how close the sounds must be for one to be the other misheard, and not a change of mind


# Looked up

def in_use(projects, saved=()):
    """The names of projects and of the agents at work, spelled as they are written. Ones too short to be told from ordinary
    words, session numbers, and names the owner has already saved are left out."""
    seen = {hear_pair.bare(n) for n in saved}
    at_work = projects.get("sessions", [])
    names = [*(p["slug"] for p in projects["projects"]), *(Path(s["cwd"]).name for s in at_work),
             *(a["alias"] for a in [*at_work, *(a for p in projects["projects"] for a in p.get("live", []))] if a["alias"].count("-") < 2)]
    out = []
    for name in names:
        plain = hear_pair.bare(name)
        if len(plain) > 3 and plain not in seen | PLAIN and re.fullmatch(r"[A-Za-z]+(?:[-_][A-Za-z]{2,})*", name) and not name.startswith("cx-"):
            seen.add(plain)
            out.append(name)
    return out[:40]


def look_up():
    import hear_desk
    try:
        found = in_use(hear_desk.desk("projects", "--json"), saved())
        part = KEPT.with_suffix(f".{os.getpid()}")
        part.write_text(json.dumps(found))
        part.replace(KEPT)
    except (hear_desk.DeskError, OSError):
        pass                    # the old ones still serve


def look_up_if_old():
    """Bring them up to date in a process of its own, once the words are out."""
    if KEPT.parent.is_dir() and (not KEPT.exists() or time.time() - KEPT.stat().st_mtime > OLD):
        subprocess.Popen([sys.executable, __file__, "--look-up"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def known():
    """The looked-up names as one line; `lm hear` adds the saved ones itself."""
    try:
        return ", ".join(json.loads(KEPT.read_text()))
    except (OSError, ValueError):
        return ""


# Learned from a fix

def saved():
    import settings
    text = settings.resolve(settings.rows_by_key()["hear.names"], settings.read_file())[0]
    return [n.strip() for n in text.split(",") if n.strip()]


def ordinary(word):
    """Whether a word is in the dictionary, so that fixing "diploma" to "deploy" teaches no name."""
    try:
        listed = {w.strip() for w in DICTIONARY.read_text().splitlines()}
    except OSError:
        return word.isalpha() and word.islower()
    stem = re.sub(r"(?:s|ed|ing|es)$", "", word)
    return bool({word, stem, re.sub(r"ing$", "e", word), re.sub(r"ed$", "e", word), re.sub(r"ies$", "y", word), re.sub(r"(.)\1$", r"\1", stem)} & listed)


def namelike(new, unknown=None):
    """Whether these words could be a name: letters, no contraction, and something in them that is no ordinary word. UNKNOWN
    is what the Mac's spelling checker does not know, when the caller could ask it."""
    if re.search(r"\w['’.]\w", new) or not re.match(r"[A-Za-z]", new):
        return False
    parts = [p for p in re.split(r"[\s-]+", new) if p]
    if unknown is not None and not {hear_pair.bare(p) for p in [*parts, new]} & {hear_pair.bare(u) for u in unknown}:
        return False
    return not all(ordinary(p.lower()) for p in parts)


def fixed(was, now, unknown=None):
    """The names in a corrected dictation: words put in place of others that sound alike, and that no dictionary has."""
    a, b = was.split(), now.split()
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [hear_pair.bare(w) for w in a], [hear_pair.bare(w) for w in b], autojunk=False).get_opcodes():
        new = re.sub(r"['’]s$", "", " ".join(b[j1:j2]).strip(".,;:!?\"'()"))
        if op != "replace" or not new or "," in new or j2 - j1 > 3 or new[0] in "/~-":
            continue
        alike = difflib.SequenceMatcher(None, hear_pair.sound("".join(a[i1:i2])), hear_pair.sound(new)).ratio()
        if alike >= ALIKE and namelike(new, unknown):
            out.append(new)
    # Only the capitals or the hyphen changed: "sys monitor" to "sys-monitor" is a name too.
    pairs = zip(a, b) if len(a) == len(b) else []
    out += [y.strip(".,;:!?") for x, y in pairs if x != y and hear_pair.bare(x) == hear_pair.bare(y) and re.search(r"\w[A-Z]|\w-\w", y) and namelike(y.strip(".,;:!?"), unknown)]
    return list(dict.fromkeys(out))


def learn(was, now, unknown=None):
    """Save the names a fix teaches. Returns the new ones, and the older spelling each one took the place of."""
    have = saved()
    same = {v for n in have for v in (n, n[0].upper() + n[1:], n[0].lower() + n[1:])}         # a capital at the start of a sentence is no new name
    new = [n for n in fixed(was, now, unknown) if n not in same]
    if new:
        taught = {hear_pair.bare(n) for n in new}
        if not save([n for n in have if hear_pair.bare(n) not in taught] + new):
            return [], {}
    return new, {n: h for n in new for h in have if hear_pair.bare(h) == hear_pair.bare(n)}


def save(everything):
    words = ["set", "hear.names", ", ".join(everything)] if everything else ["reset", "hear.names"]
    return subprocess.run([str(ROOT / "bin" / "lm"), "settings", *words], capture_output=True, text=True, timeout=60).returncode == 0


def main(argv):
    ap = argparse.ArgumentParser(prog="lm hear names", description="the names lm hear spells right, and learning one from a fix")
    ap.add_argument("--was", default="", help="what it wrote")
    ap.add_argument("--now", default="", help="what you meant; names in it are saved")
    ap.add_argument("--forget", default="", metavar="NAME", help="take a saved name out again")
    ap.add_argument("--restore", default="", help=argparse.SUPPRESS)      # the older spelling, when a fix is undone
    ap.add_argument("--unknown", default=None, help=argparse.SUPPRESS)    # the words the Mac's spelling checker does not know
    ap.add_argument("--json", action="store_true", help="one JSON object on stdout")
    ap.add_argument("--look-up", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if a.look_up:
        look_up()
        return 0
    if a.now:
        new, old = learn(a.was, a.now, None if a.unknown is None else a.unknown.split())
        print(json.dumps({"ok": True, "learned": new, "replaced": old}) if a.json else "learned " + ", ".join(new) if new else "nothing new to learn")
        return 0
    if a.forget:
        have = saved()
        gone = a.forget in have and save([*(n for n in have if n != a.forget), *([a.restore] if a.restore else [])])
        print(json.dumps({"ok": gone}) if a.json else f"forgot {a.forget}" if gone else f"{a.forget} is not a saved name")
        return 0 if gone else 1
    if a.json:
        print(json.dumps({"ok": True, "saved": saved(), "looked_up": [n for n in known().split(", ") if n]}))
        return 0
    print(f"yours        {', '.join(saved()) or 'none; lm settings set hear.names'}\nlooked up    {known() or 'none yet'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
