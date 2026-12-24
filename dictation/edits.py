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
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "dictation"), str(ROOT / "lib")]
import hear_pair  # noqa: E402
import spoken  # noqa: E402

LONGEST = 12            # seconds to wait for the model, loading it included, before the words go out as they were said
SHORT = 40              # words; a longer message is asked about in parts
KEEP = "10m"            # how long it stays loaded after it was needed
MARK = re.compile(r"\b(?:actually|sorry|no|wait|rather|i mean|i meant|make (?:that|it)|instead|correction)\b", re.I)
FILLER = {"you know", "like", "i mean", "you know like", "basically", "sort of", "kind of"}
LEADING = set("in on at to for from with by of into".split())
NUMBER = re.compile(r"\b(?:\d[\d.,:]*\d|\d|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|sixty|hundred)\b", re.I)
# "Log in in the morning" and "what it is is a bug" say a word twice and mean it.
TWICE = re.compile(r"\b(?:(the|a|an|and|i|we|can you|i think|do you|should we|we should),? \1|(?<!log )(?<!sign )(?<!check )(?<!go )(?<!come )(to|of|in) \2)\b", re.I)
# A longer phrase started over: "Can we make, can we make the header blue". It has to break off where no phrase can end, since
# "update the docs, the docs folder" names two things, and it has to open where a clause does.
AGAIN = re.compile(r"(?:^|(?<=[.!?,;:] )|(?<=\band )|(?<=\bso )|(?<=\bbut )|(?<=\n))([A-Za-z][\w'’]*(?: [A-Za-z][\w'’]*){0,3} "
                   r"(?:a|an|the|to|of|in|on|at|for|with|and|or|but|if|that|which|who|we|i|you|they|it['’]s|is|are|was|were|be|do|does|did|can|could|will|would|should|must|have|has|had|make|makes|let|get|want|need|think|going|my|your|our|these|those|because|when))"
                   r"[,?]? \1(?![\w'’])(?= \w)", re.I)
# "Two things.", "I found three bugs:", "do the following", said just before the first of them.
ANNOUNCED = re.compile(r"\b(?:(two|three|four|five|six|[2-6]|few|couple(?: of)?|several|bunch of|these) (?:more |other |quick |small |main )?"
                       r"(?:things|points|asks|questions|issues|problems|fixes|steps|bugs|tasks|requests|jobs|options|reasons)|the (following))\b(?! (?:you|that|which|we|i|from)\b)", re.I)
HOW_MANY = {**{w: n for n, w in enumerate("two three four five six".split(), 2)}, **{str(n): n for n in range(2, 7)}}
# Words that only announce an item, and go when it gets a number of its own: "And the next thing is that", "Secondly,", "Step two,".
NOUN = "(?:thing|point|item|issue|ask|question|part|problem|bug|step|option|job|task|reason)"
COUNT = re.compile(rf"""(?:(?:so|okay|ok|well|right|now|and|then|oh|plus|also),?\s+)*(?:
    (?:number|{NOUN})\ (?:one|two|three|four|five|six|\d)(?=[,:]|\ is\b) | (?:one|two|three|four|five|six|[a-f])(?=,) | one(?=\ is\b)
  | (?:the\ )?(?:first|second|third|fourth|fifth|sixth|next|last|other|final)(?:\ (?:one|{NOUN})s?)?(?:\ up|\ here)?(?:\ (?:i|we)\ (?:want|wanted|have|see|saw)(?:\ to)?)?(?=\ is\b|[,:])
  | (?:first|second|third|fourth|fifth|sixth|last)ly\b | finally\b | first\ (?:of\ all|off)\b | (?:to\ (?:begin|start)\ with|after\ that|for\ (?:one|another|starters)|last\ but\ not\ least)(?=,)
  | (?:one\ more\ thing|another\ (?:one|{NOUN}))(?=\ is\b|[,:])
)(?:\ is\b(?:\ that\b|\ to\b)?)?[,:]?\s+(?=\S)""", re.I | re.X)
# "Put a bullet list: the tabs, the icons and the speed." Asking for "a bullet list of the open bugs" lists nothing.
ASKED = re.compile(r"\b(?:(?:bullet(?:ed)?(?: point)?|(numbered)) (?:list|points)|bullet points)\b", re.I)
# What a thing in such a list does not open with. The speech models write a comma for the pause, and then "keep it short" may follow.
TALK = re.compile(rf"(?:{spoken.ORDER}|(?:i|it|we|you|they|he|she|this|that|which|who|so|but|then|not|no|if|when|because|like|with|one|as|please|thanks?|first|second|third)\b)", re.I | re.X)
JOIN = re.compile(r"(?:(?:and|also|then|plus),?\s+)+(?=\S)", re.I)
BEFORE = re.compile(r"(?:(?:^|(?<=[.!?]\s))(?:(?:so|okay|ok|well|right|now|hey|yeah)[,\s]+)+|\band\s+|\bthen\s+)+$", re.I)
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


LISTS = """A dictated message may list several separate things. Say where each one starts, so it can be typed as a numbered list.

"items": the first four to eight words of each thing listed, in order, copied exactly, including words like "first", "secondly", "the other thing is", "also".
"after": the first four to eight words of what comes after the last thing and does not belong to it, copied exactly. "" when nothing does.

Return no items when the message is one matter told in order, a story, or a single request with its reasons. Two or more separate asks, questions, problems or steps are a list. When things are added with "also" or "another thing", the thing they are added to is the first item.

Message: A few things. The door sticks, the tap drips, and can you look at the lamp? Thanks for doing this.
{"items":["The door sticks","the tap drips","and can you look at the lamp"],"after":"Thanks for doing this."}
Message: So the first one is the paint, order the matt kind. The other one is the ladder, it is broken. And finally call Sam.
{"items":["the first one is the paint","The other one is the ladder","And finally call Sam"],"after":""}
Message: Can you post the letter? Also, buy stamps.
{"items":["Can you post the letter","Also, buy stamps"],"after":""}
Message: First I went to the shop and then I came home, and the door was open.
{"items":[],"after":""}
Message: The first one is too long, so use the second one instead.
{"items":[],"after":""}
"""
LISTS_SHAPE = {"type": "object", "required": ["items", "after"], "properties": {"items": {"type": "array", "maxItems": 10, "items": {"type": "string"}}, "after": {"type": "string"}}}


# The model

def needed(text):
    """Whether these words hold a sign of anything the model is asked about."""
    return changing(text) or listing(text)


def listing(text):
    """Whether several things seem to be listed, in words that are not laid out yet."""
    if re.search(r"^(?:\d+\.|-) ", text, re.M):
        return False
    opens = [0, *(m.end() for m in re.finditer(r"[.!?;:,]\s+|\band\s+", text))]
    counted = len({m.end() for i in opens if (m := COUNT.match(text, i))})
    return counted > 2 or len(text.split()) >= 10 and (counted > 1 or bool(ANNOUNCED.search(text)))


def changing(text):
    """Whether anything here could be a change of mind or a filler."""
    return bool(MARK.search(text) or re.search(r"\b(?:you know|basically|sort of|kind of)\b|, like,", text, re.I))


def start_server():
    """Start this Mac's own model server, which stops by itself after a few idle minutes."""
    import download
    download.ensure_server()


def around(text):
    """What to ask about a change of mind: in a long message only the sentences around each sign of one, where the small model finds
    it. Asked about the whole, it says that nothing changed."""
    if len(text.split()) <= SHORT:
        return [text]
    ends = [0, *(m.end() for m in re.finditer(r"[.!?]\s+", text)), len(text)]
    said = [text[a:b] for a, b in zip(ends, ends[1:])]
    groups = []
    for n in (n for n, s in enumerate(said) if changing(s)):
        if groups and n == groups[-1][1] + 1:           # "No, wait. Actually, make it five": one change
            groups[-1][1] = n
        else:
            groups.append([max(n - 2, 0), n])
    # A sign that stands alone, "No, wait.", is about what comes after it.
    return ["".join(said[a:b + (2 if len(said[b].split()) < 4 else 1)]).strip() for a, b in groups]


def post(path, body, wait):
    host = os.environ.get("OLLAMA_HOST")
    r = urllib.request.Request((host or "http://127.0.0.1:11434").rstrip("/") + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        f = urllib.request.urlopen(r, timeout=wait)
    except urllib.error.URLError as e:
        if host or not isinstance(e.reason, ConnectionRefusedError):
            raise
        start_server()
        f = urllib.request.urlopen(r, timeout=wait)
    with f:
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


def answer(prompt, shape, text):
    got = post("/api/chat", {"model": small(), "stream": False, "think": False, "format": shape, "keep_alive": KEEP, "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 400},
                             "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": "Message: " + text}]}, LONGEST)
    return json.loads(got["message"]["content"])


def ask(text):
    """What the model would change, as it says it; nothing when it is absent, slow or unclear."""
    try:
        return [e for e in answer(PROMPT, SHAPE, text)["edits"] if all(isinstance(e.get(k), str) for k in ("kind", "old", "new", "cut"))]
    except (OSError, ValueError, KeyError, TypeError, urllib.error.URLError):
        return []


def ask_lists(text):
    """Where the model thinks each listed thing starts, as {items: [its first words], after}; empty when it is absent, slow or unclear."""
    try:
        got = answer(LISTS, LISTS_SHAPE, text)
        return {"items": [str(i) for i in got["items"]], "after": str(got["after"])}
    except (OSError, ValueError, KeyError, TypeError, urllib.error.URLError):
        return {"items": [], "after": ""}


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
    if re.match(r"\W*(?:(?:and|so|also|but|well|okay)\W+)*by\b[^.!?]{1,60}\bI (?:\w+ )?(?:mean|meant)\b", re.split(r"[.!?]\s", text[:start])[-1] + re.split(r"[.!?]", text[start:end])[0], re.I):
        return None                         # "by notes I mean the audio" says what a word means
    start = re.search(r"(?:[\s,;-]|\b(?:hmm|well|oh|and)\b)*$", text[:start], re.I).start()
    # "Use five. No, make it ten": the No goes too, when it opens the sentence. "Sam said no, make it ten" keeps his.
    if text[start:start + 1] == "," and (no := re.search(r"(?:^|(?<=[.!?]\s))(?:(?:no|nope|sorry|wait|actually)(?:,\s*|$))+$", text[:start], re.I)):
        start = len(text[:no.start()].rstrip())
    old, new = old.strip(" ,"), new.strip(" ,.")
    if reverses(text[:start], old, new, cut) or ruled_out(old, new, cut + re.match(r"[^.!?]*", text[end:])[0]):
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


def ruled_out(old, new, said):
    """Whether the new words are what a "not" in the change is about: "Use 5. No, not 10" asks for no 10."""
    barred = {w for m in NEVER.finditer(said) for w in words(re.split(r"[,.;:!?]|\bbut\b", said[m.end():], maxsplit=1, flags=re.I)[0])}
    own = [w for w in words(new) if w not in SPENT and w not in words(old)]
    return any(w in barred for w in own) if own else bool(new) and set(words(new)) <= barred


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


def as_said(phrase):
    """A pattern for these words as they stand in the text, whatever the marks between them."""
    return r"[^\w'’]+".join(map(re.escape, words(phrase)))


def asked_for(text):
    """A list the speaker asked for by name, with its items said after a pause: three or more, each a few words."""
    m = ASKED.search(text) if not re.search(r"^(?:\d+\.|-) ", text, re.M) else None
    comma = re.compile(r",\s*(?=\S)").match(text, m.end()) if m else None
    colon = comma or (re.compile(r":\s*(?=\S)").search(text, m.end()) if m else None)
    if not colon or len(re.findall(r"[.!?]\s", text[m.end():colon.start()])) > 1:
        return None
    end = (re.compile(r"[.!?](?=\s|$)|\n").search(text, colon.end()) or re.compile(r"$").search(text)).start()
    between = list(re.compile(r"\s*,\s*(?:and\s+)?|\s+and\s+").finditer(text, colon.end(), end))
    starts, ends = [colon.end(), *(b.end() for b in between)], [*(b.start() for b in between), end]
    if len(starts) < 3 or not all(0 < len(words(text[a:b])) <= 6 for a, b in zip(starts, ends)) or comma and any(TALK.match(text, a) for a in starts):
        return None
    spans = [[a, b + 1, f"{':' if comma and n == 1 else ''}\n{f'{n}.' if m[1] else '-'} " + spoken.capital(text[b:])[0]] for n, (a, b) in enumerate(zip([colon.start() + (not comma), *ends], starts), 1)]
    rest = re.compile(r"[.!?]?\s*").match(text, end)
    if rest.end() < len(text):
        spans.append([end, rest.end() + 1, "\n\n" + spoken.capital(text[rest.end():])[0]])
    elif rest.end() > end:
        spans.append([end, rest.end(), ""])
    return {"kind": "list", "spans": spans}


def laid_out(text, items, after):
    """The things listed, each on a numbered line, as one edit. Only marks, spaces and words that announce an item are taken out."""
    starts, at, counted = [], 0, 0
    if JOIN.match(after):                               # "And then post the results" is one more of them
        items, after = [*items, after], ""
    for opens in items:
        m = re.compile(r"(?<![\w'’])" + as_said(opens) + r"(?![\w'’])", re.I).search(text, at) if words(opens) else None
        if not m:
            return None
        start = m.start()
        if before := BEFORE.search(text[:start]):       # "So the first thing is", when the model left out the "So"
            start = before.start()
        # An item opens the message, a sentence, or a part set off by a comma or "and".
        if not re.search(r"(?:^|[.!?:;,\n]\s*)$", text[:start]) and start == m.start():
            return None
        count = COUNT.match(text, start)
        lead = count or JOIN.match(text, m.start())
        counted += bool(count)
        starts.append((start, max(m.start(), lead.end()) if lead else m.start()))
        at = max(m.end(), starts[-1][1])
    # Only what was counted out, or announced just before the first of them and in that number, is a list. "Also" alone is talk.
    head = re.split(r"[.!?]\s+(?=\S)", text[:starts[0][0]].strip())[-1] if starts else ""
    said = ANNOUNCED.search(head)
    many = (said[1] or said[2]).lower() if said else ""
    if not (counted > 1 and counted >= len(starts) - 1 or many and (HOW_MANY[many] == len(starts) if many in HOW_MANY else len(starts) > (2 if many in ("few", "several", "following") else 1))):
        return None
    end = len(text)
    if words(after):
        m = re.compile(as_said(after), re.I).search(text, at)
        end = m.start() if m and re.search(r"[.!?]\s*$", text[:m.start()]) else end
    pieces = [text[b:e].strip(" ,;") for (_, b), e in zip(starts, [s for s, _ in starts[1:]] + [end])]
    # "First, milk. Second, bread. Third, eggs": one word is enough for an item once three or more are counted out with a pause.
    # "The second one is fine" says something about a second one, and lists nothing.
    paused = len(starts) > 2 and all(re.search(r"[,:]\s*$", text[a:b]) for a, b in starts)
    if len(starts) < 2 or any(len(words(p)) < (1 if paused else 2) for p in pieces):
        return None
    spans = []
    for n, (start, begin) in enumerate(starts, 1):
        # What joined this item to the words before it goes: the space, a comma, an "and", and a full stop after an item of one sentence.
        whole = n > 1 and not re.search(r"[.!?]\s", pieces[n - 2])
        a = re.search(r"(?:[\s,;]|\band\b)*$" if not whole else r"(?:[\s,;.]|\band\b)*$", text[:start], re.I).start()
        spans.append([a, begin + 1, ("\n" if a else "") + f"{n}. " + spoken.capital(text[begin:])[0]])
    tail = re.search(r"[\s,]*$" if re.search(r"[.!?]\s", pieces[-1]) else r"[\s,.]*$", text[:end]).start()
    if end < len(text):
        spans.append([tail, end + 1, "\n\n" + spoken.capital(text[end:])[0]])
    elif tail < end:
        spans.append([tail, end, ""])
    return {"kind": "list", "spans": spans}


def by_rule(text, back=True):
    """What needs no model: a small word said twice, what "scratch that" took back, and words the speech models are known to mishear."""
    out = [{"kind": "twice", "spans": [[m.start(), m.end(), m[1] or m[2]]]} for m in TWICE.finditer(text)]
    out += [{"kind": "twice", "spans": [[m.start(), m.end(), m[1]]]} for m in AGAIN.finditer(text) if not NUMBER.search(m[1])]
    at = 0
    while back and (places := spoken.withdrawn(text, at)):
        out.append({"kind": "back", "spans": places})
        at = places[0][1]
    return out + [{"kind": "misheard", "spans": [[m.end("keep"), m.end(), name]]} for rule, name in HEARD_AS for m in rule.finditer(text)]


def edits(text, ask=ask, ask_lists=ask_lists, lines=True, back=True):
    """Every change to make, in the order they stand, none touching another. LINES allows lists, BACK "scratch that"."""
    if text.startswith("> ") or not text.strip():
        return []                           # a quoted selection is somebody else's words
    until = time.monotonic() + LONGEST        # one limit for both questions
    made = by_rule(text, back)
    if changing(text):
        made += [changed(text, e["old"], e["new"], e["cut"]) if e["kind"] == "changed" else filler(text, e["old"]) for part in around(text) for e in within(until, ask, part) or []]
    if lines and (asked := asked_for(text)):
        made.append(asked)
    elif lines and listing(text):
        got = within(until, ask_lists, text)
        made.append(laid_out(text, got["items"], got["after"]) if got else None)
    out, taken = [], []
    first = ("back", "changed")
    for e in sorted((e for e in made if e), key=lambda e: 3 if e["kind"] == "list" else first.index(e["kind"]) if e["kind"] in first else 2):
        if e["kind"] == "list":
            e["spans"] = beside(e["spans"], taken)
        if all(b <= a2 or b2 <= a for a, b, _ in e["spans"] for a2, b2 in taken) and splice(text, [e]).strip(" .,"):
            taken += [(a, b) for a, b, _ in e["spans"]]
            out.append({"id": len(out), **e})
    return sorted(out, key=lambda e: e["spans"][0][0])


def within(until, ask, text):
    """What ASK answers before UNTIL, or None. A question still running then is left to end by itself."""
    left, got = until - time.monotonic(), []
    if left <= 0:
        return None
    asking = threading.Thread(target=lambda: got.append(ask(text)), daemon=True)
    asking.start()
    asking.join(left)
    return got[0] if got else None


def beside(spans, taken):
    """A list's places, moved off the end of a change that was carried out just before them."""
    return [[max([a] + [d for c, d in taken if c <= a < d < b]), b, now] for a, b, now in spans]


def splice(text, made):
    """The words with these changes in them, but for those that are off. The app does the same, so that undoing one needs no help."""
    for a, b, now in sorted((s for e in made if not e.get("off") for s in e["spans"]), reverse=True):
        text = text[:a] + now + text[b:]
    return text


if __name__ == "__main__":
    said = " ".join(sys.argv[1:])
    found = edits(said)
    print(splice(said, found))
    for e in found:
        print("  " + e["kind"], " | ".join(f"{said[a:b]!r} -> {now!r}" for a, b, now in e["spans"]), file=sys.stderr)
