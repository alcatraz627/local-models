#!/usr/bin/env python3
"""Fills in a form from something said aloud: which field each part belongs to, and the value to put there.

A program gives the form's fields and the words, or a recording, and gets a list of values back. The
small local model only pairs words with fields. This file then checks every pair: a value nobody said
is dropped, a choice has to be one the form offers, and dates, times and numbers are worked out here.
What fits no field comes back as `left`. Nothing is submitted, and passwords and card numbers are never filled.

  lm hear form --fields form.json --text "the title is login broken, make it urgent" --json
  lm hear form --fields - --no-save --json < '{"fields": [...], "text": "..."}'      nothing kept, and nothing in ps
"""
import datetime
import json
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "dictation"), str(ROOT / "lib")]
import edits  # noqa: E402
import hear_desk  # noqa: E402

MOST_FIELDS = 60
WARM_FOR = "5m"          # how long --warm keeps the small text model, long enough to say a form or two
KINDS = {"textarea": "longtext", "search": "text", "tel": "phone", "range": "number", "select": "choice", "radio": "choice",
         "select-one": "choice", "select-multiple": "choices", "checkbox": "yesno", "datetime-local": "datetime", "many": "choices"}
KNOWN = {"text", "longtext", "email", "url", "phone", "number", "date", "month", "time", "datetime", "yesno", "choice", "choices"}
SECRET = re.compile(r"passw|passcode|\bpin\b(?!\s*-?\s*code)|\bcvv?\b|\bcvc\b|card number|security code|one.?time|\botp\b|\bssn\b|aadhaar|\bcc-", re.I)
# "PIN code" alone is a postal code, and beside one of these it is a secret.
BANK_PIN = re.compile(r"\b(?:bank|card|atm)\b.*\bpin\b|\bpin\b.*\b(?:bank|card|atm)\b", re.I)
HINTS = {"yesno": "true or false", "month": "the month words exactly as said", "date": "the date words exactly as said", "time": "the time words exactly as said",
         "datetime": "the date and time words exactly as said", "number": "the number", "choices": "the codes, separated by commas"}


class FormError(Exception):
    def __init__(self, code, message, remedy=""):
        super().__init__(message)
        self.code, self.message, self.remedy = code, message, remedy


# The form

def read_fields(raw):
    """The fields a caller sent, as [{id, label, kind, options, value}], and the ids that are never filled."""
    if isinstance(raw, dict):
        raw = raw.get("fields")
    if not isinstance(raw, list) or not raw or not all(isinstance(f, dict) and f.get("id") not in (None, "") for f in raw):
        raise FormError("bad_fields", "the fields must be a list of objects, each with an id", "lm hear form -h")
    fields, never = [], []
    for f in raw:
        kind = str(f.get("type") or "text").lower()
        kind = KINDS.get(kind, kind)
        label = re.sub(r"\s+", " ", ": ".join(str(x) for x in (f.get("group"), f.get("label") or f["id"]) if x)).strip()
        about = f"{label} {f.get('autocomplete') or ''} {f['id']}"
        if kind in ("password", "file", "hidden") or SECRET.search(about) or BANK_PIN.search(re.sub(r"_|(?<=[a-z])(?=[A-Z])", " ", about)):
            never.append(str(f["id"]))
            continue
        opts = [{"value": str(o.get("value", o.get("label", ""))), "label": str(o.get("label") or o.get("value") or "")} if isinstance(o, dict)
                else {"value": str(o), "label": str(o)} for o in f.get("options") or []]
        if opts and kind not in ("choice", "choices"):
            kind = "choice"
        fields.append({"id": str(f["id"]), "label": label, "kind": kind if kind in KNOWN else "text", "options": opts,
                       "value": held(f.get("value")), "hint": str(f.get("hint") or "")})
    if len(fields) > MOST_FIELDS:
        raise FormError("too_many_fields", f"{len(fields)} fields; the most is {MOST_FIELDS}", "send only the fields on the screen")
    return fields, never


def held(v):
    """What a field holds now, as text: a tick is true or false, several choices are a list with commas."""
    return "" if v is None else str(v).lower() if isinstance(v, bool) else ", ".join(map(str, v)) if isinstance(v, list) else str(v)


def sheet(fields, text):
    """The form and the words, as the model reads them. Fields go by short codes, which it copies more surely than long ids."""
    lines = []
    for n, f in enumerate(fields, 1):
        extra = f" ({HINTS[f['kind']]})" if f["kind"] in HINTS else ""
        lines.append(f"F{n}. {f['label']}{extra}" + (f", {f['hint']}" if f["hint"] else "") + (f" [now: {f['value'][:80]}]" if f["value"] else ""))
        lines += [f"   {chr(65 + i) if i < 26 else i + 1} = {o['label'][:100]}" for i, o in enumerate(f["options"])]
    return "FORM\n" + "\n".join(lines) + f"\n\nWORDS\n{text}"


def schema(fields):
    item = {"type": "object", "properties": {"said": {"type": "string"}, "field": {"type": "string", "enum": [f"F{n}" for n in range(1, len(fields) + 1)]},
                                             "value": {"type": "string"}}, "required": ["said", "field", "value"]}
    return {"type": "object", "properties": {"fills": {"type": "array", "items": item}}, "required": ["fills"]}


# Words, numbers, days and times

def tokens(s):
    return [(m.group().lower().replace("’", "'"), m.start(), m.end()) for m in re.finditer(r"[^\W_]+(?:['’][^\W_]+)*", s)]


def where(said, text):
    """The stretch of the words that `said` was taken from, or None when most of it was not said."""
    own, all_ = [t[0] for t in tokens(said)], tokens(text)
    if not own:
        return None
    best = (0, 0, 0)
    for i in range(len(all_)):
        if all_[i][0] not in own[:3]:
            continue
        k, hits, end = 0, 0, i
        for j in range(i, min(len(all_), i + 2 * len(own) + 2)):
            if all_[j][0] in own[k:k + 3]:
                k = own.index(all_[j][0], k) + 1
                hits, end = hits + 1, j
                if k >= len(own):
                    break
        best = max(best, (hits, -(end - i), i))
    hits, span, i = best
    return (all_[i][1], all_[i - span][2]) if hits >= 0.7 * len(own) else None


SMALL = dict(zip("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(), range(20)))
TENS = dict(zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10)))
BIG = {"hundred": 100, "thousand": 1000, "lakh": 100000, "lakhs": 100000, "million": 1000000, "crore": 10000000, "k": 1000}
ORDINAL = {**{w: n for n, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth "
                                         "sixteenth seventeenth eighteenth nineteenth twentieth".split(), 1)}, "thirtieth": 30}
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
MONTHS = "january february march april may june july august september october november december".split()


def numbers(s):
    """Every number in the words, digits or spelled out, in order: "two hundred and five" is 205, "3.5k" is 3500, "minus five" is -5."""
    s = re.sub(r"(?<![\w.,)])[-−](?=[$£€₹]?\d)", " minus ", s.lower())       # not the dash of "18-25"
    parts = re.findall(r"\d[\d,]*(?:\.\d+)?|[a-z]+", s.replace("-", " "))
    out, total, part, live, point, below = [], 0, 0, False, None, False

    def close():
        nonlocal total, part, live, point, below
        if live:
            n = total + part + (float("0." + point) if point else 0)
            out.append(-n if below else n)
            below = False
        total, part, live, point = 0, 0, False, None
    for i, w in enumerate(parts):
        if w[0].isdigit():
            close()
            part, live = float(w.replace(",", "")), True
        elif point is not None and w in SMALL and SMALL[w] < 10:
            point += str(SMALL[w])
        elif w in SMALL or w in TENS:
            n = SMALL.get(w, TENS.get(w))
            if live and not (part % 100 == 0 or (part % 10 == 0 and part % 100 >= 20 and n < 10)):
                close()
            part, live = part + n, True
        elif w in BIG and (live or w not in ("k",)):
            part = ((part or (0 if point else 1)) + (float("0." + point) if point else 0)) * BIG[w]      # "one point five million"
            live, point = True, None
            if BIG[w] >= 1000:
                total, part = total + part, 0
        elif w == "point" and live:
            point = ""
        elif w == "half" and live and parts[max(i - 2, 0):i] == ["and", "a"]:
            part += 0.5
        elif w in ("and", "a") and live:
            continue
        else:
            close()
            below = w in ("minus", "negative")
    close()
    return [int(n) if n == int(n) else round(n, 4) for n in out]


def amounts(s):
    """Pairs of a number as a listener may write it down and what it stands for: in "eighteen to twenty five lakh",
    18 is 1800000 and 25 is 2500000."""
    full = numbers(s)
    big = "|".join(w for w in BIG if w != "k")
    bare = numbers(re.sub(rf"\b(?:{big})\b", " ", re.sub(r"(?<=\d)k\b", " ", s.lower())))
    unit = re.search(rf"\b({big})\b[^\w]*$|(?<=\d)(k)\b", s.lower())
    if len(full) == 2 and unit and re.search(r"\b(between|from|to)\b|\d\s*-\s*\d", s.lower()) and full[0] * BIG[unit[1] or unit[2]] <= full[1]:
        full[0] *= BIG[unit[1] or unit[2]]
    return list(zip(bare, full)) if len(bare) == len(full) else [(n, n) for n in full]


def minutes(s):
    """How long the words say, in minutes: "an hour and a half" is 90."""
    s = s.lower()
    if re.search(r"\bhalf an hour\b|\bhalf hour\b", s):
        return 30
    m = re.search(r"\b(an|a|one|[\w.]+(?: [\w.]+)?)\s+(?:hours?|hrs?)\b(.*)", s)
    if not m:
        return None
    h = 1 if m[1].split()[-1] in ("an", "a", "one") else (numbers(m[1]) or [None])[-1]
    return h and round(h * 60 + (30 if "half" in m[2] else (numbers(m[2]) or [0])[0] if "min" in m[2] else 0))


def day_of(s, today):
    """The date the words name, or None. "Friday" is the next one; "next Friday" is the one in the week after this."""
    s = " " + re.sub(r"[,.]", " ", s.lower()) + " "
    if m := re.search(r"\b(\d{4})-(\d\d)-(\d\d)\b", s):
        return made(*map(int, m.groups()))
    for word, ahead in (("day after tomorrow", 2), ("tomorrow", 1), ("tonight", 0), ("today", 0), ("yesterday", -1)):
        if word in s:
            return today + datetime.timedelta(ahead)
    if m := re.search(r"\bin (?:about )?(.+?) (day|week|month)s?\b", s):
        n = 1 if m[1] in ("a", "one") else (numbers(m[1]) or [None])[0]
        if isinstance(n, int):
            return today + datetime.timedelta(n * (7 if m[2] == "week" else 1)) if m[2] != "month" else months_on(today, n)
    month = next((i for i, name in enumerate(MONTHS, 1) if re.search(rf"\b(?:{name}|{name[:3]})\b", s)), None)
    words = "|".join(ORDINAL)
    spoken = re.search(rf"\b(twenty|thirty)[ -]({words})\b|\b({words})\b", s)
    n = (TENS[spoken[1]] + ORDINAL[spoken[2]] if spoken[1] else ORDINAL[spoken[3]]) if spoken else None
    if n is None and (m := re.search(r"\b(\d{1,2})(?:st|nd|rd|th)\b", s)):
        n = int(m[1])
    if month:
        year = re.search(r"\b(20\d\d)\b", s)
        n = n or next((x for x in numbers(re.sub(r"\b20\d\d\b", " ", s)) if isinstance(x, int) and 1 <= x <= 31), None)
        if n is None:
            return None
        d = made(int(year[1]) if year else today.year, month, n)
        return made(today.year + 1, month, n) if d and not year and d < today else d
    if n and re.search(r"(?:st|nd|rd|th|first|second|third)\s*(?:$|at\b|around\b|from\b|in the\b)", s):     # "the twentieth", with no month: the next one
        d = made(today.year, today.month, n)
        return d if d and d >= today else made(*(months_on(today.replace(day=1), 1).timetuple()[:2]), n)
    for i, name in enumerate(DAYS):
        if re.search(rf"\b{name}\b", s):
            ahead = (i - today.weekday()) % 7 or 7
            return today + datetime.timedelta(ahead + (7 if f"next {name}" in s and i > today.weekday() else 0))
    if "next week" in s:
        return today + datetime.timedelta(7 - today.weekday())
    return None


def made(y, m, d):
    try:
        return datetime.date(y, m, d)
    except ValueError:
        return None


def months_on(d, n):
    y, m = divmod(d.month - 1 + n, 12)
    for day in range(d.day, 27, -1):
        if got := made(d.year + y, m + 1, day):
            return got
    return made(d.year + y, m + 1, min(d.day, 28))


def time_of(s):
    """The time the words name as HH:MM, or None. Without am, pm or a part of the day, 1 to 6 means the afternoon.

    "Quarter to twelve" counts back from the hour it names. Am and pm belong to that hour, so with pm it is 11:45 and with am 23:45.
    A part of the day belongs to the time itself: 11:45 in the morning, 23:45 at night."""
    s = " " + s.lower().replace(".m.", "m").replace("o'clock", "").replace("o’clock", "") + " "
    near = r"(?<!from )\b((?:half|quarter|five|ten|twenty|twenty[ -]five|5|10|15|20|25|\w+ minutes) (?:past|to)) "
    s = re.sub(near + "midnight", r"\1 twelve am", re.sub(near + "(?:noon|midday)", r"\1 twelve pm", s))
    if "noon" in s and "afternoon" not in s:
        return "12:00"
    if "midnight" in s:
        return "00:00"
    late = bool(re.search(r"\d\s*pm\b|\bpm\b|afternoon|evening|tonight|\bnight\b", s))
    early = bool(re.search(r"\d\s*am\b|\bam\b|morning", s))
    night = bool(re.search(r"evening|tonight|\bnight\b", s))
    past = re.search(r"\b(half|quarter|(?:twenty[ -])?\w+)(?: minutes)? (past|to) (\w+)", s)
    clock = re.search(r"\b(\d{1,2})[:.](\d\d)\b", s)
    h = m = None
    if past and (n := numbers(past[3])):
        by = {"half": 30, "quarter": 15}.get(past[1], (numbers(past[1]) or [None])[0])
        if by is not None:
            h, m = (n[0], by) if past[2] == "past" else (n[0] - 1 or 12, 60 - by)
            if past[2] == "to" and n[0] == 12:
                late = night or bool(re.search(r"\bam\b|\d\s*am\b", s))
                early = not late
            elif h == 12:                   # quarter to one, or half past twelve: at night both are just after midnight
                early = early or night
    elif clock:
        h, m = int(clock[1]), int(clock[2])
    else:
        at = re.search(r"\b(?:at|by|around|from|until)\s+(.*)", s)
        found = numbers(re.sub(r"\b\d{1,2}(?:st|nd|rd|th)\b", " ", re.sub(r"(\d)\s*(am|pm)\b", r"\1 ", at[1] if at else s)))
        if found and isinstance(found[0], int) and (at or late or early or len(found) == 1):
            h, m = found[0], found[1] if len(found) > 1 and isinstance(found[1], int) and 10 <= found[1] < 60 else 0
    if h is None or not (0 <= h < 24 and 0 <= m < 60):
        return None
    if h < 12 and (late or (not early and 1 <= h <= 6)):
        h += 12
    if h == 12 and early:
        h = 0
    return f"{h:02}:{m:02}"


# One value for one field

def flat(s):
    return " ".join(t[0] for t in tokens(str(s)))


NOT = {"not", "no", "never", "none", "without", "cannot", "nor"}
NTH = re.compile(r"\b(?:the )?(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|last) (?:one|option|choice)\b|\b(?:option|number) (\w+)\b", re.I)


def nots(s):
    return sum(t[0] in NOT or t[0].endswith("n't") for t in tokens(s))


# A "no" that opens a correction denies nothing: "no, make it high".
OPENING_NO = re.compile(r"\bno\b(?=\s*[,.!]|\s+(?:wait|sorry|actually|make|set)\b)", re.I)
DENIES = re.compile(r"\b(?:not|no|never|without|cannot|nor|instead of|rather than)\b|n['’]t\b", re.I)
CORRECTS = re.compile(rf"\b(?:actually|sorry|wait|i mean|make (?:that|it))\b|{OPENING_NO.pattern}", re.I)
# What stands just before the words a value was taken from and turns them round: "do not", "don't want to", "minus".
TURNED = re.compile(r"(?:(?:\b(?:do not|not|never)|\b\w*n['’]t)(?:\s+(?:want|need|have|to|ever|just|really|be|very|so))*\s+|\b(?:minus|negative)\s+|(?<![\w.,)])[-−])$", re.I)
HELD_OFF = re.compile(r"\b(?:do not|don['’]t|not|never)\s*,[^.!?]*,\s*$", re.I)       # "Do not, for any reason, remove it"


def opens(text, start, end):
    """Where these words really start, with a not or a minus that stands before them."""
    m = TURNED.search(text[:start]) or DROP.search(text[start:end]) and HELD_OFF.search(text[:start])
    return m.start() if m else start


def denials(s):
    return nots(OPENING_NO.sub(" ", s))


def named(field, said):
    """The options these words name, as the ones they mean and the ones they rule out: "not low, high" means high."""
    said, found = OPENING_NO.sub(lambda m: "," * len(m[0]), said), []
    for o in field["options"]:
        if label := [t[0] for t in tokens(o["label"])]:
            found += [(m.start(), m.end(), o) for m in re.finditer(r"(?<![^\W_])" + r"[\W_]+".join(map(re.escape, label)) + r"(?![^\W_])", said, re.I)]
    found = sorted((f for f in found if not any(a <= f[0] and f[1] <= b and b - a > f[1] - f[0] for a, b, _ in found)), key=lambda f: f[0])
    out = []
    for m in DENIES.finditer(said):
        if any(a <= m.start() < b for a, b, _ in found):
            continue                        # the "not" of an option called "Not started"
        stop = re.compile(r"[,.;:!?]|\bbut\b|$").search(said, m.end()).start()
        last = None
        for f in (f for f in found if m.end() <= f[0] < stop):
            if last and not re.fullmatch(r"\W*(?:or|nor|and)\W*", said[last[1]:f[0]], re.I):
                break                       # "it's not online it's in Neem" rules out only the first
            out.append(f)
            last = f
    mine = [f for f in found if f not in out]
    turn = max((m.end() for m in CORRECTS.finditer(said) if mine and m.end() <= mine[-1][0]), default=0)
    mine = [f[2] for f in mine if f[0] >= turn]
    if not found and not denials(said):
        mine = [o for o in field["options"] if o["label"].strip().isdigit() and int(o["label"]) in numbers(said)]
    return mine, [f[2] for f in out]


def agrees(field, option, said):
    """Whether the words can mean this option: they name no other one, and hold no "not" unless they name this one beside it."""
    mine, out = named(field, said)
    return all(flat(o["label"]) == flat(option["label"]) for o in mine) if mine else not out and not denials(said)


def placed(field, said):
    """The option named by where it stands: "the second one", "option three", "the last one"."""
    m = NTH.search(said)
    if not m:
        return None
    n = len(field["options"]) if (m[1] or "").lower() == "last" else ORDINAL.get((m[1] or "").lower()) or (numbers(m[2] or "") or [0])[0]
    return field["options"][n - 1] if isinstance(n, int) and 0 < n <= len(field["options"]) else None


def pick(field, value, said=""):
    """The option a word stands for: its letter or number on the sheet, its value or its label. None when the form has no such option."""
    v = str(value).strip()
    if v.isdecimal() and 26 < int(v) <= len(field["options"]):         # the sheet counts on in figures after Z
        o = field["options"][int(v) - 1]
        twin = next((x for x in field["options"] if flat(x["label"]) == v), o)
        return o if twin is o else next((x for x in (o, twin) if x in named(field, said)[0]), None)
    if len(v) == 1 and v.isalpha() and ord(v.upper()) - 65 < len(field["options"]):
        return field["options"][ord(v.upper()) - 65]
    for test in (lambda o: v == o["value"], lambda o: flat(v) and flat(v) in (flat(o["value"]), flat(o["label"])),
                 lambda o: flat(v) and (f" {flat(v)} " in f" {flat(o['label'])} " or f" {flat(o['label'])} " in f" {flat(v)} ")):
        hits = [o for o in field["options"] if test(o)]
        if len(hits) == 1:
            return hits[0]
    return None


def address(s):
    """An email or web address as people say it: "jo at example dot com". Its capitals stay."""
    s = re.sub(r"\s+(?:at|@)\s+", "@", s.strip(), flags=re.I)
    s = re.sub(r"\s*(?:\bdot\b|\.)\s*", ".", s, flags=re.I)
    s = re.sub(r"\s*\b(underscore|dash|hyphen|slash)\b\s*", lambda m: {"underscore": "_", "slash": "/"}.get(m[1].lower(), "-"), s, flags=re.I)
    return s.strip(" .,")


def settle(field, value, said, text, today):
    """The value to put in the field, or None when the words do not give one."""
    kind = field["kind"]
    if kind == "choice":
        o = placed(field, said) or pick(field, value, said)
        return o["value"] if o and agrees(field, o, said) else None
    if kind == "choices":
        got = [o for v in re.split(r"\s*,\s*", str(value)) if v and (o := pick(field, v, said))]
        return [o["value"] for o in got] if got and not any(o in named(field, said)[1] for o in got) else None
    if kind == "yesno":
        yes = {"true": True, "yes": True, "on": True, "false": False, "no": False, "off": False}.get(str(value).strip().lower())
        return False if yes and nots(said) == 1 else yes        # the small model drops a "not"
    if kind == "number":
        if "minute" in field["label"].lower() and (n := minutes(said)):
            return n
        pairs, mine = amounts(said) or amounts(text), numbers(str(value))
        for n in mine:
            for bare, full in pairs:
                if n in (bare, full):
                    return full
        if len(pairs) == 1:
            return pairs[0][1]
        return 1 if re.search(r"\b(?:just|only) (?:me|myself|one)\b", said.lower()) else None
    if kind == "month":
        d = day_of(said if re.search(r"\d(?:st|nd|rd|th)\b", said) else f"{said} 1st", today)
        return d and f"{d:%Y-%m}"
    if kind == "date":
        d = day_of(said, today) or (day_of(str(value), today) if where(str(value), text) else None)
        return d and d.isoformat()
    if kind == "time":
        return time_of(said) or (time_of(str(value)) if where(str(value), text) else None)
    if kind == "datetime":
        d, t = day_of(said, today), time_of(said)
        return f"{(d or today).isoformat()}T{t}" if t else None
    if kind in ("email", "url"):
        heard = address(text)
        for s in (str(value), said):
            m = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+" if kind == "email" else r"(?:https?://)?[\w-]+(?:\.[\w-]+)+(?:/\S*)?", address(s), re.I)
            if m and all(p in heard.lower() for p in m.group().lower().split("@")):
                if kind == "email":
                    return m.group().lower()
                at = heard.lower().index(m.group().lower())
                # As it was heard, since a page's address tells capitals apart and its site's name does not.
                return re.sub(r"^(?:https?://)?[^/]+", lambda site: site[0].lower(), heard[at:at + len(m.group())], flags=re.I)
        return None
    if kind == "phone":
        words = re.sub(r"\b(double|triple) (\w+)", lambda m: f"{m[2]} " * (2 if m[1] == "double" else 3), said.lower())
        digits = "".join(w if w.isdigit() else str(SMALL[w]) if SMALL.get(w, 10) < 10 else "0" if w == "oh" else "" for w in re.findall(r"\d+|[a-z]+", words))
        return ("+" if "+" in said or "plus" in said.lower() else "") + digits if 5 <= len(digits) <= 15 else None
    value = str(value).strip()
    mine, spoken = [t[0] for t in tokens(value)], {t[0] for t in tokens(text)}
    if not mine or sum(w in spoken or w.isdigit() for w in mine) < 0.8 * len(mine) or nots(value) < nots(said):
        value = said.strip(" ,.")           # reworded, or a "not" was lost, so the words themselves go in
    if kind == "text" and re.search(r"[^.]\.$", value) and value.count(".") == 1:
        value = value[:-1]                  # a one-line box holds a name or a title, not a sentence
    return value or None


def asked(text, span):
    """Whether the words are a question about the form ("is it meant to be high?"), which sets nothing."""
    start = max(text.rfind(c, 0, span[0]) for c in ".!?") + 1
    end = re.search(r"[.!?]|$", text[max(span[1] - 1, 0):])
    return end.group() == "?" and bool(re.match(r"\W*(?:is|are|was|were|do|does|did|should|what|which|why|how|when|who)\b", text[start:], re.I))


FILLER = set("um uh ah oh so and the a an please thanks thank you okay ok yeah yes that's that is it all now then just also set make put fill in form".split())


def gaps(text, spans):
    """The clauses between the parts that fields took, inside sentences that were partly used."""
    for m in re.finditer(r"[^.!?।]+", text):
        inside = sorted((max(a, m.start()), min(b, m.end())) for a, b in spans if a < m.end() and b > m.start())
        at = m.start()
        for a, b in [*inside, (m.end(), m.end())] if inside else []:
            for c in re.finditer(r"[^,;]+", text[at:a]):
                if tokens(c.group()):
                    yield at + c.start(), at + c.end()
            at = max(at, b)


def rescue_day(got, fields, text, spans, today):
    """A day the model passed over goes in the one empty date field the form has, when the same breath filled another."""
    free = [f for f in fields if f["kind"] == "date" and f["id"] not in got]
    found = [(a, b, day_of(text[a:b], today)) for a, b in gaps(text, spans) if not nots(text[a:b]) and not asked(text, (a, b))]
    found = [x for x in found if x[2]]
    if len(free) == len(found) == 1:
        (a, b, d), f = found[0], free[0]
        got[f["id"]] = {"id": f["id"], "label": f["label"], "value": d.isoformat(), "was": f["value"], "said": text[a:b].strip(" ,"), "at": a}
        spans.append((a, b))


DROP = re.compile(r"\b(?:drop|remove|skip|scrap|lose|cut|delete|get rid of|no longer (?:want|need)|don['’]?t (?:want|need))\b", re.I)


def keeps(s):
    """Whether the words say not to drop something: "do not remove it", "I don't want to lose it"."""
    plain = [m for m in DROP.finditer(s) if not nots(m[0])]
    return bool(plain) and denials(DROP.sub(lambda m: m[0] if nots(m[0]) else " ", s)) > 0


def rescue_no(got, fields, text, spans):
    """ "Drop the window sign" is a no to "Agree with: Window sign", which the model tends to miss."""
    for f in fields:
        about = {t[0] for t in tokens(f["label"].split(":")[-1])} - FILLER
        if f["kind"] != "yesno" or f["id"] in got or not about or DROP.search(f["label"]):
            continue
        for m in re.finditer(r"[^.!?,;।]+", text):
            if DROP.search(m.group()) and not keeps(text[opens(text, *m.span()):m.end()]) and about <= {t[0] for t in tokens(m.group())} and not asked(text, m.span()):
                got[f["id"]] = {"id": f["id"], "label": f["label"], "value": False, "was": f["value"], "said": m.group().strip(), "at": m.start()}
                spans.append(m.span())


def left_over(text, spans, today):
    """What no field took: whole sentences, and from a partly used one any day, number or longer stretch. A few words of
    filler are not worth handing back."""
    out, at = [], 0
    for s in re.split(r"(?<=[.!?।])\s+", text):
        start = text.index(s, at)
        at = start + len(s)
        if not any(a < at and b > start for a, b in spans):
            out += [s] if any(t[0] not in FILLER for t in tokens(s)) else []
            continue
        for a, b in gaps(text, spans):
            piece = text[a:b].strip(" ,;")
            if start <= a < at and (day_of(piece, today) or numbers(piece) or len([t for t in tokens(piece) if t[0] not in FILLER]) > 3):
                out.append(piece)
    return " ".join(out)


def once_each(got, fields):
    """A remark the model put in several text fields stays in the one whose label shares most of its words. Short values
    may repeat: two people can have one name."""
    kinds = {f["id"]: f["kind"] for f in fields}
    long = [g for g in got.values() if kinds[g["id"]] in ("text", "longtext") and len(tokens(str(g["value"]))) > 3]
    for i, g in enumerate(long):
        for other in long[i + 1:]:
            if flat(g["value"]) in flat(other["value"]) or flat(other["value"]) in flat(g["value"]):
                fits = [len({t[0] for t in tokens(x["label"])} & {t[0] for t in tokens(x["said"])}) for x in (g, other)]
                got.pop((other if fits[0] >= fits[1] else g)["id"], None)


def fill(fields, text, ask, today=None):
    """What to put where: [{id, label, value, was, said}], and the words that fit no field."""
    today = today or datetime.date.today()
    got, spans = {}, []
    for item in ask(sheet(fields, text), schema(fields)):
        m = re.fullmatch(r"F(\d+)", str(item.get("field")))
        f = fields[int(m[1]) - 1] if m and 0 < int(m[1]) <= len(fields) else None
        span = where(str(item.get("said") or ""), text)
        if not f or not span:
            continue
        if f["kind"] not in ("text", "longtext") and asked(text, span):
            continue
        clause = max(text.rfind(c, 0, span[0]) for c in ".!?,;") + 1
        if f["kind"] == "yesno" and not DROP.search(f["label"]) and keeps(text[opens(text, clause, span[1]):span[1]]):
            continue
        said = text[span[0] if f["kind"] in ("text", "longtext") else opens(text, *span):span[1]]
        value = settle(f, item.get("value"), said, text, today)
        if value is None:
            continue
        spans.append(span)
        # The last thing said about a field stands, so "no, make it Tuesday" wins over what came before.
        if f["id"] not in got or span[0] >= got[f["id"]]["at"]:
            got[f["id"]] = {"id": f["id"], "label": f["label"], "value": value, "was": f["value"], "said": said, "at": span[0]}
    once_each(got, fields)
    rescue_day(got, fields, text, spans, today)
    rescue_no(got, fields, text, spans)
    order = [f["id"] for f in fields]
    fills = [{**{k: v for k, v in g.items() if k != "at"}, "value": g["value"] if isinstance(g["value"], (bool, list)) else str(g["value"])}
             for g in sorted(got.values(), key=lambda g: order.index(g["id"])) if held(g["value"]) != g["was"]]
    return fills, left_over(text, spans, today)


# The command

def warm():
    """Load both models while the person is still talking. A model that is already loaded keeps the time it has."""
    hear_desk.lm_json("warm", "on", "hear", "--json", timeout=120)
    here = hear_desk.lm_json("warm", "status", "--json", timeout=30)
    small = edits.small()
    if not any(small in str(m.get("name") or m.get("model")) for m in here.get("resident") or [] if isinstance(m, dict)):
        hear_desk.lm_json("warm", "on", "small", WARM_FOR, "--json", timeout=120)


def ask_model(text, shape, keep=True):
    with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
        json.dump(shape, f)
        f.flush()
        reply = hear_desk.lm_json("q", "--no-settings", "--intent", "voice-form", "-m", "small", "--json", "--no-route", "--format", f.name,
                                  "--ctx", "-", "--timeout", "120", *([] if keep else ["--no-save"]), feed=text, timeout=180)
    if not isinstance(reply.get("data"), dict):
        raise FormError("model_failed", f"the local model gave no answer: {reply.get('message') or reply.get('error') or 'nothing came back'}", "lm doctor")
    return reply["data"].get("fills") or []


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(prog="lm hear form", description="fill in a form from what you say; it never submits one")
    ap.add_argument("recording", nargs="?", help="a recording; without one it listens until you press Enter")
    ap.add_argument("--fields", default="", help="a JSON file with the form's fields, or - for stdin: {fields: [{id, label, type, options, value}], text}")
    ap.add_argument("--text", default="", help="use these typed words instead of a recording")
    ap.add_argument("--no-save", action="store_true", help="keep no audio, no words and no field values")
    ap.add_argument("--warm", action="store_true", help="load the models now and stop, for a caller whose user has started talking")
    ap.add_argument("--json", action="store_true", help="one JSON object on stdout")
    ap.add_argument("--source", default="", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if a.warm:
        warm()
        print(json.dumps({"ok": True}) if a.json else "loaded")
        return 0
    if not a.fields:
        ap.error("lm hear form needs --fields")
    heard = {}
    try:
        try:
            raw = json.loads(sys.stdin.read() if a.fields == "-" else Path(os.path.expanduser(a.fields)).read_text())
        except (OSError, ValueError) as e:
            raise FormError("bad_fields", f"the fields could not be read: {e}", "lm hear form -h")
        fields, never = read_fields(raw)
        a.text = a.text or (str(raw.get("text") or "") if isinstance(raw, dict) else "")
        heard = hear_desk.words_of(a)
        if not heard.get("ok"):
            raise FormError(heard.get("error") or "tool_failed", heard.get("message") or "nothing was heard")
        fills, left = fill(fields, heard["text"], lambda t, s: ask_model(t, s, not a.no_save)) if fields else ([], heard["text"])
    except FormError as e:
        if a.json:
            print(json.dumps({"ok": False, "error": e.code, "message": e.message, "remedy": e.remedy, "text": heard.get("text", "")}))
        else:
            print(f"lm hear form: {e.message}" + (f"\n  fix: {e.remedy}" if e.remedy else ""), file=sys.stderr)
        return 2 if e.code in ("bad_fields", "too_many_fields") else 10
    if a.json:
        print(json.dumps({"ok": True, "text": heard["text"], "fills": fills, "left": left, "never": never}, ensure_ascii=False))
        return 0
    wide = max((len(f["label"]) for f in fills), default=0)
    for f in fills:
        print(f"{f['label']:<{wide}}  {f['value']}")
    if left:
        print(f"no field for: {left}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
