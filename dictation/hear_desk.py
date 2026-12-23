#!/usr/bin/env python3
"""Turns something said aloud into Frontdesk drafts, each in the place it belongs.

The words themselves say where one thing ends and the next begins, what kind of card each is and
which place it is for; a place that was not named is left for the owner to pick. No model runs: on the
owner's past cards the small one put more in the wrong place than the right one. Everything is
saved as a draft: nothing is sent and no agent starts until the owner presses Send in Frontdesk.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "dictation"), str(ROOT / "lib")]
import edits  # noqa: E402
import names  # noqa: E402
import pipeline  # noqa: E402
import presets  # noqa: E402

UNSORTED = "unsorted"
HUM = r"\W*(?:(?:so|um|uh|ah|oh)\W+)*"
HEY = r"(?:hey|hi|okay|ok|tell|ask)\W+"
WAKE = re.compile(rf"^{HUM}(?:{HEY})?front\s?desk\W+{HUM}(?:to\s+)?", re.I)
# "Hey Frontdesk" anywhere it opens, or "Frontdesk," with the pause that means someone is being spoken to.
CALLED = re.compile(rf"^{HUM}(?:{HEY}front\s?desk\b|front\s?desk\s*[,:.!])", re.I)
FILLER = re.compile(rf"^{HUM}(?:okay|ok|right|well|hello|hi|hey|thanks|thank you|let me (?:think|see)|(?:two|three|four|a few|a couple of) things|that'?s (?:it|all))\W*$", re.I)
PLAIN = names.PLAIN


class DeskError(Exception):
    """Frontdesk could not be reached or refused; the code is fixed and the words are for a person."""

    def __init__(self, code, message, remedy=""):
        super().__init__(message)
        self.code, self.message, self.remedy = code, message, remedy


def is_for_desk(text):
    """Whether someone opened with "Hey Frontdesk", so the words are for the desk and not for the cursor."""
    return bool(CALLED.match(text))


def sentences(text):
    """What was said, cut into sentences, with the opening "Hey Frontdesk" taken off."""
    text = WAKE.sub("", re.sub(r"\s+", " ", text).strip())
    found = [s.strip() for s in re.split(r"(?<=[.!?।])\s+", text) if re.search(r"\w", s)]
    found = [s for s in found if not FILLER.match(s)] or found
    return [s[0].upper() + s[1:] for s in found]


def desk(*args, feed=None):
    exe = os.environ.get("LM_DESK") or str(Path.home() / "Code" / "Claude" / "frontdesk" / "bin" / "desk")
    try:
        r = subprocess.run([exe, "--as", "lm hear", *args], input=feed, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        raise DeskError("desk_missing", "the Frontdesk command could not be run", "check that Frontdesk is installed, or set LM_DESK")
    if r.returncode != 0:
        raise DeskError("desk_refused", (r.stderr or r.stdout).strip().splitlines()[-1] if (r.stderr or r.stdout).strip() else "Frontdesk gave no answer",
                        "open Frontdesk and check that it is running")
    try:
        return json.loads(r.stdout)
    except ValueError:
        raise DeskError("desk_refused", "Frontdesk gave an answer that could not be read")


def spoken_names(slug, live):
    """What people call a place aloud: its name, its first word, and the names of agents working there."""
    if slug.startswith("."):
        return set()            # nobody says a hidden folder's name, and "Claude" means the assistant
    names = {slug.replace("-", " ").lower(), slug.lower()}
    for alias in [slug, *live]:
        first = re.split(r"[-_ ]", alias.lstrip(".").lower())[0]
        if len(first) > 2 and first not in PLAIN and not re.fullmatch(r"[0-9a-f]+|cx|local|slack|usersalcatraz.*", first):
            names.add(first)
        elif len(first) == 2 and first.isalpha():       # "lm" is a name only when something is sent to it or is in it
            names |= {f"{word} {first}" for word in ("to", "in", "for")}
    return {n for n in names if n}


def places(projects):
    """Every place a card can go, with what people call it: {slug: names}."""
    out = {}
    for p in projects["projects"]:
        if p["path"].rstrip("/") == str(Path.home() / "Code") or p["slug"].startswith("Usersalcatraz"):
            continue        # the folder that holds every project is not a place of its own
        out[p["slug"]] = spoken_names(p["slug"], [a["alias"] for a in p.get("live", [])])
    return out


def named_places(text, table):
    """Every place a sentence names."""
    hit = {(n, slug) for slug, names in table.items() for n in names if re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", text.lower())}
    return {slug for n, slug in hit if not any(n != m and n in m for m, _ in hit)}     # "chat bot" also holds "chat"


def named_place(text, table):
    """The one place a sentence names outright, or "" when it names none or several."""
    slugs = named_places(text, table)
    return slugs.pop() if len(slugs) == 1 else ""


def opens_new(text):
    """Whether a sentence moves on to something else: "Also, ...", "Another thing, ...", "And can the watch ..."."""
    return bool(re.match(r"\W*(?:also|another thing|separately|next|one more|secondly|thirdly|finally|and (?:also|separately|the|can|could|does|is|in|for|we|please))\b", text, re.I))


REMARK = re.compile(r"\W*(?:note\b|fyi\b|for the record|remember that|idea\b|i (?:really )?(?:like|love|liked|loved|enjoyed|feel|felt|slept|am|was|think it is)\b)", re.I)


def matters(lines, table):
    """The sentences grouped by what they are about: a new group starts where another place is named or the
    sentence says it is moving on. Anything else continues the matter before it."""
    out, about = [], ""
    for line in lines:
        here = named_place(line, table)
        asks = here and line.endswith("?") and out and not out[-1][-1].endswith("?")
        after_remark = here and not about and out and REMARK.match(out[-1][0])      # "I like it. The watch needs a clock."
        if not out or opens_new(line) or asks or after_remark or (here and about and here != about):
            out.append([line])
            about = here
        else:
            out[-1].append(line)
            about = about or here
    return out


def sort_words(text, table):
    """The cards for what was said: {text, kind, place}, in the order they were said."""
    out = []
    for group in matters(sentences(text), table):
        words = " ".join(group)
        place = named_place(words, table) or UNSORTED
        if not named_places(words, table) and out and opens_new(group[0]):
            place = out[-1]["place"]        # "Also the summary was too long" belongs where the thing before it went
        out.append({"text": words, "place": place,
                    "kind": "ask" if group[0].endswith("?") else "note" if REMARK.match(words) else "task"})
    return out


def save(cards):
    """Save each card as a draft and add its number."""
    for c in cards:
        where = [] if c["place"] == UNSORTED else ["--project", c["place"]]
        got = desk("add", "--draft", *where, "--verb", c["kind"], "--json", "-", feed=c["text"])
        c["card"] = "FD-" + str((got.get("card") or got).get("ref"))
    return cards


# The command

def lm_json(*args, feed=None, timeout=900):
    """Run one of this repo's own tools and read its one JSON answer."""
    r = subprocess.run([str(ROOT / "bin" / args[0]), *args[1:]], input=feed, capture_output=True, text=True, timeout=timeout)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {"ok": False, "error": "tool_failed", "message": (r.stderr or "no answer").strip()[-200:]}


def words_of(a):
    """What was said: typed with --text, read from a recording, or recorded now."""
    if getattr(a, "heard", ""):
        return {"ok": True, **json.loads(a.heard)}
    if a.text:
        return {"ok": True, "text": a.text}
    known = names.known()
    extra = [*(["--context", known] if known else []), *(["--source", a.source] if a.source else []), *(["--no-save"] if getattr(a, "no_save", False) else [])]
    if a.recording:
        return lm_json("lm", "hear", a.recording, "--json", *extra)
    r = subprocess.run([str(ROOT / "bin" / "lm"), "hear", "live", "--json", *extra], stdout=subprocess.PIPE, text=True)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {"ok": False, "error": "tool_failed", "message": "nothing was recorded"}


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(prog="lm hear desk", description="save what you say as Frontdesk drafts")
    ap.add_argument("recording", nargs="?", help="a recording; without one it listens until you press Enter")
    ap.add_argument("--text", default="", help="sort these typed words instead of a recording")
    ap.add_argument("--dry-run", action="store_true", help="show the cards and save nothing")
    ap.add_argument("--json", action="store_true", help="one JSON object on stdout")
    ap.add_argument("--source", default="", help=argparse.SUPPRESS)
    ap.add_argument("--field", default="", help=argparse.SUPPRESS)      # where the cursor was: app, role, label, selected
    ap.add_argument("--heard", default="", help=argparse.SUPPRESS)      # what the speech models made of the recording before, to fit the same words to another field
    ap.add_argument("--if-called", action="store_true", help=argparse.SUPPRESS)   # the dictation key: only words that open with "Hey Frontdesk"
    a = ap.parse_args(argv)
    heard = words_of(a)
    if a.if_called and a.recording and not a.heard:
        names.look_up_if_old()
    if not heard.get("ok"):
        if a.json:
            print(json.dumps(heard))
        else:
            print(f"lm hear desk: {heard.get('message') or heard.get('error')}", file=sys.stderr)
        return 10
    for_desk = is_for_desk(heard["text"])           # by what was said, never by what a quoted selection says
    try:
        when = os.path.getmtime(a.recording) if a.recording else None
    except OSError:
        when = None
    # A card is one line. Changes of mind are carried out only for the panel, which lists each one with its undo.
    got = pipeline.run(heard, json.loads(a.field or "{}"), when, desk=for_desk, tidy=bool(a.field) and edits.wanted())
    typed = got["text"]
    if got["edits"] and a.field:
        heard["before"] = got["before"]
        heard["edits"] = [{**e, "spans": [{"from": a, "to": b, "now": now} for a, b, now in e["spans"]]} for e in got["edits"]]
    if a.field:
        heard["flow"] = {k: got[k] for k in ("steps", "typed", "preset")}
        after = presets.pick(json.loads(a.field).get("app"))["after"]
        if after:
            heard["after"] = after
    if typed != heard["text"]:
        heard["said"], heard["text"] = heard["text"], typed
    if a.if_called and not for_desk:
        print(json.dumps(heard))
        return 0
    cards = []
    try:
        cards = sort_words(heard["text"], places(desk("projects", "--json")))
        if not cards:
            raise DeskError("nothing_to_save", "there was nothing to put on a card")
        if not a.dry_run:
            save(cards)
    except DeskError as e:
        # The drafts made before it stopped are named, and only the words of the others come back, so saying those again makes nothing twice.
        made = [c for c in cards if "card" in c]
        rest = {"text": " ".join(c["text"] for c in cards if "card" not in c), "said": heard.get("said") or heard["text"], "cards": made} if made else {"text": heard["text"]}
        if a.json:
            print(json.dumps({"ok": False, "error": e.code, "message": e.message, "remedy": e.remedy, **rest}))
        else:
            print(f"lm hear desk: {e.message}" + (f"\n  fix: {e.remedy}" if e.remedy else "") + (f"\n  saved: {', '.join(c['card'] for c in made)}" if made else "") + f"\n  words: {rest['text']}", file=sys.stderr)
        return 10
    if a.json:
        print(json.dumps({"ok": True, **heard, "cards": cards, "saved": not a.dry_run}))
        return 0
    wide = max(len(c["place"]) for c in cards)
    for c in cards:
        print(f"{c.get('card', 'new'):<6} {c['kind']:<5} {c['place']:<{wide}}  {c['text']}")
    print("dry run: nothing saved" if a.dry_run else "drafts in Frontdesk, not sent", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
