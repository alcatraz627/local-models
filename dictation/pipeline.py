#!/usr/bin/env python3
"""Turns what was heard into what gets typed, and keeps what each step did to it.

The dictation key, the test bench and the pictures of the pipeline all go through here, so what a picture shows is what ran.
Every step's changes point at places in the words as they were heard, which is how a change can be drawn under the moment
it was said.

See it for some words: python3 dictation/pipeline.py "WORDS"
"""
import difflib
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "dictation"), str(ROOT / "lib")]
import edits  # noqa: E402
import hear_pair  # noqa: E402
import into  # noqa: E402
import names as known  # noqa: E402
import presets  # noqa: E402
import spoken  # noqa: E402


# Where each word came from

def tokens(text):
    """The words with their places in the text, and whether a new line starts at each."""
    return [(m.start(), m.end(), "\n" in text[:m.start()][-2:]) for m in re.finditer(r"\S+", text)]


def key(word):
    """What makes two words the same: not a capital, nor the comma or full stop after it. A slash or a bracket does count."""
    return word.lower().rstrip(",.;:!?") or word


def carried(was, origins, now):
    """The origins of the words NOW, which one step made out of WAS, and the changes it made.

    An origin is (first, after): places in the words as they were heard. A change is {from, to, was, now}. A word that only
    gained a capital or lost a comma is the same word, and no change.
    """
    a, b = tokens(was), tokens(now)
    out, changes = [], []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [key(was[s:e]) for s, e, _ in a], [key(now[s:e]) for s, e, _ in b], autojunk=False).get_opcodes():
        if op == "equal":
            for i, j in zip(range(i1, i2), range(j1, j2)):
                out.append(origins[i])
                if b[j][2] and not a[i][2]:
                    changes.append({"from": origins[i][0], "to": origins[i][1], "was": "", "now": "\n"})
            continue
        if i2 > i1:
            place = (origins[i1][0], max(o[1] for o in origins[i1:i2]))
        else:                                   # added between two words: it stands at the start of the next one
            at = origins[i1][0] if i1 < len(origins) else origins[-1][1] if origins else 0
            place = (at, at)
        out += [place] * (j2 - j1)
        changes.append({"from": place[0], "to": place[1], "was": was[a[i1][0]:a[i2 - 1][1]] if i2 > i1 else "",
                        "now": ("\n" if j2 > j1 and b[j1][2] else "") + (now[b[j1][0]:b[j2 - 1][1]] if j2 > j1 else "")})
    return out, changes


def edited(was, origins, made):
    """The same for the changes edits.py lists, which already say which letters they replace."""
    at = tokens(was)
    changes, spans = [], []
    made = [e for e in made if not e.get("off")]
    for e in made:
        for a, b, now in e["spans"]:
            hit = [o for (s, end, _), o in zip(at, origins) if s < b and end > a]
            if not hit:                         # only spaces and marks went, so it belongs to the word after them
                hit = [o for (s, _, _), o in zip(at, origins) if s >= a][:1] or [(origins[-1][1],) * 2 if origins else (0, 0)]
                hit = [(hit[0][0],) * 2]
            place = (hit[0][0], max(o[1] for o in hit))
            changes.append({"from": place[0], "to": place[1], "was": was[a:b], "now": now, "kind": e["kind"], "edit": e["id"]})
            spans.append((a, b, now, place))
    # Which letter of the old words, or which change, each letter of the new ones came from.
    letters, here = [], 0
    for a, b, now, place in sorted(spans):
        letters += [*range(here, a), *([place] * len(now))]
        here = b
    letters += range(here, len(was))
    word = {i: o for (s, end, _), o in zip(at, origins) for i in range(s, end)}
    out = []
    for s, end, _ in tokens(edits.splice(was, made)):
        held = [x for x in letters[s:end] if isinstance(x, tuple)]
        kept = [word[x] for x in letters[s:end] if not isinstance(x, tuple) and x in word]
        out.append(kept[-1] if kept and any(c.isalnum() for c in (was[x] for x in letters[s:end] if not isinstance(x, tuple))) and len(kept) >= len(held) else held[0] if held else kept[0])
    return out, changes


def doubted(raw, other, written, origins, made):
    """The words the two speech models heard differently, each as a change that is off until the owner turns it on.

    A word that a name, a mark or a change of mind has already replaced is left out.
    """
    at, heard = tokens(written), raw.split()
    taken = [s for e in made for s in e["spans"]]
    out = {}
    for first, after, now in hear_pair.doubts(raw, other, [*known.saved(), *known.known().split(", ")]):
        mine = [(s, end) for (s, end, _), o in zip(at, origins) if first <= o[0] and o[1] <= after]
        if [hear_pair.bare(written[s:end]) for s, end in mine] != [hear_pair.bare(w) for w in heard[first:after]]:
            continue
        a, b = mine[0][0], mine[-1][1]
        a += len(re.match(r"\W*", written[a:b])[0])
        b -= len(re.search(r"\W*$", written[a:b])[0])
        if a >= b or any(c < b and a < d for c, d, _ in taken):
            continue
        if written[a].isupper():
            now = now[:1].upper() + now[1:]
        elif hear_pair.ordinary(now.split()[0].lower()):
            now = now[:1].lower() + now[1:]
        e = out.setdefault((written[a:b].lower(), now.lower()), {"id": max([e["id"] for e in made], default=-1) + 1 + len(out), "kind": "doubt", "off": True, "spans": [], "words": []})
        e["spans"].append([a, b, now])
        e["words"].append([first, after])
    return list(out.values())


def ends_bare(text, made):
    """The changes, taking the full stop with them where the last words went and this place wants none at the end."""
    for e in made:
        for s in e["spans"]:
            if s[1] == len(text) and not s[2] and text[:s[0]].endswith(".") and not text[:s[0]].endswith(".."):
                s[0] -= 1
    return made


# The steps

def run(heard, field=None, when=None, preset=None, desk=False, tidy=True, ask=None):
    """What gets typed for HEARD, the answer of `lm hear`, and the steps that made it.

    FIELD is where the cursor was. PRESET is one from presets.py, chosen by the app in front when left out. DESK keeps
    everything on one line, for a card. TIDY False leaves changes of mind alone. ASK stands in for the model in tests.
    """
    field = field or {}
    preset = preset or presets.pick(field.get("app"))
    text = heard["text"]
    raw = (heard.get("heard") or {}).get("english") or text
    origins = [(i, i + 1) for i in range(len(tokens(raw)))]
    steps = [{"id": "heard", "ms": heard.get("asr_ms"), "text": raw, "other": (heard.get("heard") or {}).get("names")}]

    def step(name, now, started, found):
        after, changes = found
        steps.append({"id": name, "ms": round((time.monotonic() - started) * 1000, 1), "text": now, "changes": changes})
        return after

    started = time.monotonic()
    origins = step("names", text, started, carried(raw, origins, text))
    started = time.monotonic()
    tidy = tidy and preset["tidy"]         # then what was taken back is listed as a change, with its undo
    if desk:
        written = spoken.as_typed(text, lines=False, when=when, back=not tidy)
    else:
        written = into.fitted(text, field, when, preset, back=not tidy)
    origins = step("marks", written, started, carried(text, origins, written))
    started = time.monotonic()
    where = into.kind(field)
    lines = not desk and preset["lists"] and where not in ("search", "line")
    made = edits.edits(written, *(ask or ()), lines=lines, back=preset["marks"]) if tidy else []
    if not desk and (where == "search" or not preset["stop"]):
        made = ends_bare(written, made)
    final = edits.splice(written, made)
    if not desk and steps[0]["other"]:
        doubts = doubted(raw, steps[0]["other"], written, origins, made)
        steps[0]["changes"] = [{"from": first, "to": after, "was": written[a:b], "now": now, "kind": "doubt", "edit": e["id"]}
                               for e in doubts for (first, after), (a, b, now) in zip(e.pop("words"), e["spans"])]
        made = sorted(made + doubts, key=lambda e: e["spans"][0][0])
    origins = step("changes", final, started, edited(written, origins, made))
    typed = [{"word": final[s:e], "from": o[0], "to": o[1], **({"line": True} if new else {})} for (s, e, new), o in zip(tokens(final), origins)]
    return {"text": final, "before": written, "edits": made, "steps": steps, "typed": typed, "preset": preset["id"]}


if __name__ == "__main__":
    got = run({"text": " ".join(sys.argv[1:])})
    print(got["text"])
    for s in got["steps"][1:]:
        for c in s["changes"]:
            print(f"  {s['id']:<8} {c['from']}-{c['to']}  {c['was']!r} -> {c['now']!r}", file=sys.stderr)
    print(json.dumps({s["id"]: s["ms"] for s in got["steps"]}), file=sys.stderr)
