#!/usr/bin/env python3
"""Makes the edits the owner would have typed: "10 variants. Actually, make that 9" becomes "9 variants".

The small local model is asked only when the words hold a sign of a change of mind, so most dictations never wait for it. It
proposes; the rules here decide. Every change must be found in what was said, may add no word that was not said, and is kept
as places in the original words, so that each one can be shown and undone alone.

See what some words become: python3 dictation/edits.py "WORDS"
"""
import difflib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "dictation"), str(ROOT / "lib")]
import hear_pair  # noqa: E402
import spoken  # noqa: E402

LONGEST = 6             # seconds to wait for the model before the words go out as they were said
KEEP = "10m"            # how long it stays loaded after it was needed
MARK = re.compile(r"\b(?:actually|sorry|no|wait|rather|i mean|i meant|make (?:that|it)|instead|correction)\b", re.I)
FILLER = {"you know", "like", "i mean", "you know like", "basically", "sort of", "kind of"}
LEADING = set("in on at to for from with by of into".split())
NUMBER = re.compile(r"\b(?:\d[\d.,:]*\d|\d|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|sixty|hundred)\b", re.I)
# "Log in in the morning" and "what it is is a bug" say a word twice and mean it.
TWICE = re.compile(r"\b(?:(the|a|an|and|i|we|can you|i think|do you|should we|we should),? \1|(?<!log )(?<!sign )(?<!check )(?<!go )(?<!come )(to|of|in) \2)\b", re.I)
# Words that only announce a change, or say to keep or name something, and may go with it.
SPENT = set("actually sorry no wait rather i mean meant make that it instead correction or the a an to do don't not keep leave call should be is was let's lets just "
            "hmm well oh please of for in on at and one ones".split())
# What the speech models write for a word they do not expect there, seen in the owner's own recordings.
# "Close all the open sub agents" means open ones, so only one that is being started is an Opus one.
HEARD_AS = [(re.compile(r"\b(?P<keep>an(?:other)? |(?:call|use|using|spawn|run|start|launch|dispatch|with|via)(?: (?:one|two|three|four|five|some|a few|\d+))? )open(?= sub[- ]?agents?\b)", re.I), "Opus")]
NEVER = re.compile(r"\b(?:not|never|no longer|without|cannot|\w+n['’]t)\b", re.I)

PROMPT = """You tidy a dictated message the way its speaker would by hand before sending. Most messages need nothing: return an empty list.

There are two kinds of edit.

changed: the speaker replaced something they had said a moment before.
  "old": the earlier words that are now wrong, copied exactly and as short as possible.
  "new": what they want there instead.
  "cut": every word of the later part that made the change, copied exactly, including "actually", "sorry", "no wait", "make that" and the new choice itself.
filler: "you know" or "like" or "I mean" that carries no meaning.
  "old": those words. "new": "". "cut": "".

"Actually", "sorry", "wait" and "I mean" usually mean what they say. It is a change only when earlier words in the same message are being replaced. Never change wording, grammar or style, and never remove an instruction.

Message: Book a table for four on Friday at the usual place. Actually, make it six.
{"edits":[{"kind":"changed","old":"four","new":"six","cut":"Actually, make it six."}]}
Message: Print it in black, no, in blue, and post it.
{"edits":[{"kind":"changed","old":"in black","new":"in blue","cut":", no, in blue"}]}
Message: Paint the door and the fence. Actually, leave the fence.
{"edits":[{"kind":"changed","old":" and the fence","new":"","cut":"Actually, leave the fence."}]}
Message: Actually, that works. Ship it.
{"edits":[]}
Message: Sorry, I missed that. Say it again and wait for me.
{"edits":[]}
"""
SHAPE = {"type": "object", "required": ["edits"], "properties": {"edits": {"type": "array", "maxItems": 6, "items": {
    "type": "object", "required": ["kind", "old", "new", "cut"],
    "properties": {"kind": {"enum": ["changed", "filler"]}, "old": {"type": "string"}, "new": {"type": "string"}, "cut": {"type": "string"}}}}}}


# The model

def needed(text):
    """Whether anything in these words could be a change of mind or a filler, which is all the model is asked about."""
    return bool(MARK.search(text) or re.search(r"\b(?:you know|basically|sort of|kind of)\b|, like,", text, re.I))


def post(path, body, wait):
    host = os.environ.get("OLLAMA_HOST") or "http://127.0.0.1:11434"
    r = urllib.request.Request(host.rstrip("/") + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=wait) as f:
        return json.load(f)


def setting(key):
    import settings
    return settings.resolve(settings.rows_by_key()[key], settings.read_file())[0]


def wanted():
    return bool(setting("hear.tidy"))


def small():
    return setting("models.small")


def ready():
    """Load the model while the owner is still talking."""
    try:
        post("/api/generate", {"model": small(), "keep_alive": KEEP, "options": {"num_ctx": 4096}}, 60)
    except (OSError, ValueError):
        pass


def ask(text):
    """What the model would change, as it says it; nothing when it is absent, slow or unclear."""
    try:
        got = post("/api/chat", {"model": small(), "stream": False, "think": False, "format": SHAPE, "keep_alive": KEEP, "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 400},
                                 "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": "Message: " + text}]}, LONGEST)
        found = json.loads(got["message"]["content"])["edits"]
        return [e for e in found if all(isinstance(e.get(k), str) for k in ("kind", "old", "new", "cut"))]
    except (OSError, ValueError, KeyError, TypeError, urllib.error.URLError):
        return []


# The rules. Each returns the edit as {kind, spans: [[start, end, what stands there instead]]}, or None.

def words(text):
    return re.findall(r"[\w'’]+", text.lower())


def changed(text, old, new, cut):
    """One thing said in place of another, and the words that said so taken out."""
    said = words(cut)
    found = list(re.finditer(r"[^\w'’]+".join(map(re.escape, said)), text, re.I)) if said else []
    if len(found) != 1 or not MARK.search(cut) or not set(words(new)) <= set(words(text)):
        return None
    # Anything asked for in the part taken out, and nowhere else, would be lost: "make that four, add about".
    if set(said) - SPENT - set(words(new)) - set(words(text[:found[0].start()] + text[found[0].end():])):
        return None
    start, end = found[0].span()
    start = re.search(r"(?:[\s,;-]|\b(?:hmm|well|oh|and)\b)*$", text[:start], re.I).start()
    old, new = old.strip(" ,"), new.strip(" ,.")
    if reverses(text[:start], old, new, cut):
        return None
    first, _, rest = old.partition(" ")
    if rest and new and first.lower() in LEADING and new.split()[0].lower() not in LEADING:
        old = rest                          # "in the footer" for "the header" keeps its "in"
    at = [m.start() for m in re.finditer(r"(?<!\w)" + re.escape(old) + r"(?!\w)", text[:start])] if old else []
    place = the_one(text[:start], at, old, [w for w in said if w not in SPENT and w not in words(new)])
    if place is None:
        return None
    was, now = NUMBER.findall(old), NUMBER.findall(new)
    if len(was) == len(now) == 1 and len(words(new)) == 1 < len(words(old)):
        new = NUMBER.sub(lambda _: now[0], old)         # "under 200 words" for "150" keeps the rest
    a, b = place, place + len(old)
    if new and re.search(r"[.!?]$", old) and not re.search(r"[.!?]$", new):
        old, b = old[:-1], b - 1                        # the sentence keeps its own full stop
    if new and re.search(r"(?:^|[.!?\n]\s*(?:\d+\. )?)$", text[:a]) and text[a].isupper():
        new = spoken.capital(new)
    # Only what differs: "10 variants" for "9 variants" is 10 for 9.
    was, now = re.findall(r"\S+\s*", old), re.findall(r"\S+\s*", new)
    while len(was) > 1 and len(now) > 1 and was[-1].strip().lower() == now[-1].strip().lower():
        b -= len(was.pop())
        now.pop()
    while len(was) > 1 and len(now) > 1 and was[0].strip().lower() == now[0].strip().lower():
        a += len(was.pop(0))
        now.pop(0)
    if new:
        b, new = a + len(text[a:b].rstrip()), "".join(now).rstrip()
    if not new:                             # a thing taken back goes with the word that joined it on
        a = re.search(r"(?:,?\s*\b(?:and|or)\b)?\s*$", text[:a], re.I).start()
    after = re.match(r"\s*[.!?]", text[end:])
    if after and re.search(r"[.!?]$", text[:start]):
        end += after.end()                  # one full stop is enough
    elif re.match(r"\s*,", text[end:]) and re.search(r"[.!?]$", text[:start]):
        start -= 1                          # the sentence goes on, so its full stop goes
    return {"kind": "changed", "spans": [[a, b, new], [start, end, ""]]}


def reverses(before, old, new, cut):
    """Whether carrying this out would turn an order round or narrow a rule: "Push it to main. Actually, don't push it" is not
    "Push it", and "never merge without asking" is not only for when the tests fail. Then the words stay as they were said."""
    if NEVER.search(new):
        return True
    asked = [w for w in words(cut) if w not in SPENT]
    if NEVER.search(cut):
        verb = next((w for w in words(NEVER.split(cut, maxsplit=1)[-1]) if w not in SPENT), "")
        if verb and (verb in words(old) and verb not in words(new) or not set(asked) & set(words(old) + words(new))):
            return True
    if not new and not set(asked) & set(words(old)):
        return True
    sentence = re.split(r"[.!?]\s+", before[:before.lower().rfind(old.lower())])[-1]
    return bool(re.match(r"\s*(?:if|when|once|unless|until)\b", sentence, re.I) and len(words(old)) > 1 and words(new)[:1] == words(old)[:1])


def the_one(before, at, old, about):
    """Which of the places AT is meant, by the words that came with the change: "make the width 12" is about the 10 beside
    "width". None when they do not settle it."""
    if not at:
        return None
    ends = r"(?<![\w'’]){}(?![\w'’])"
    told = [m[0].span() for w in dict.fromkeys(about) if len(m := list(re.finditer(ends.format(re.escape(w)), before, re.I))) == 1 and w not in words(old)]
    if not told:
        return at[-1] if len(at) == 1 or not about else None
    def far(a, b):
        return min(max(a - e, s - b, 0) for s, e in told)
    near = sorted(at, key=lambda a: far(a, a + len(old)))
    if len(at) > 1 and far(near[0], near[0] + len(old)) == far(near[1], near[1] + len(old)):
        return None
    # A number nearer to what was named than the one to be changed is the one that was meant.
    if NUMBER.fullmatch(old.split()[0]) and any(far(*n.span()) < far(near[0], near[0] + len(old)) for n in NUMBER.finditer(before)):
        return None
    return near[0]


def filler(text, old):
    m = re.search(r"(?:(?<=^)|(?<=[.?!]\s)|,\s*)" + re.escape(old.strip(" ,")) + r"\s*(,\s*|(?=[.?!]))", text, re.I)
    if " ".join(words(old)) not in FILLER or not m:
        return None
    opens = not m.group().startswith(",")
    return {"kind": "filler", "spans": [[m.start(), m.end(), "" if opens or not m[1] else ", "]]}


def by_rule(text):
    """What needs no model: a small word said twice, and words the speech models are known to mishear."""
    out = [{"kind": "twice", "spans": [[m.start(), m.end(), m[1] or m[2]]]} for m in TWICE.finditer(text)]
    at = 0
    while places := spoken.withdrawn(text, at):
        out.append({"kind": "back", "spans": places})
        at = places[0][1]
    return out + [{"kind": "misheard", "spans": [[m.end("keep"), m.end(), name]]} for rule, name in HEARD_AS for m in rule.finditer(text)]


def edits(text, ask=ask):
    """Every change to make, in the order they stand, none touching another."""
    if text.startswith("> ") or not text.strip():
        return []                           # a quoted selection is somebody else's words
    made = by_rule(text)
    if needed(text):
        made += [changed(text, e["old"], e["new"], e["cut"]) if e["kind"] == "changed" else filler(text, e["old"]) for e in ask(text)]
    out, taken = [], []
    for e in sorted((e for e in made if e), key=lambda e: ("back", "changed").index(e["kind"]) if e["kind"] in ("back", "changed") else 2):
        if all(b <= a2 or b2 <= a for a, b, _ in e["spans"] for a2, b2 in taken) and splice(text, [e]).strip(" .,"):
            taken += [(a, b) for a, b, _ in e["spans"]]
            out.append({"id": len(out), **e})
    return sorted(out, key=lambda e: e["spans"][0][0])


def splice(text, made):
    """The words with these changes in them. The app does the same, so that undoing one needs no help."""
    for a, b, now in sorted((s for e in made for s in e["spans"]), reverse=True):
        text = text[:a] + now + text[b:]
    return text


if __name__ == "__main__":
    said = " ".join(sys.argv[1:])
    found = edits(said)
    print(splice(said, found))
    for e in found:
        print("  " + e["kind"], " | ".join(f"{said[a:b]!r} -> {now!r}" for a, b, now in e["spans"]), file=sys.stderr)
