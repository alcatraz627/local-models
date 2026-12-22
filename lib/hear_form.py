#!/usr/bin/env python3
"""Fills in a form from something said aloud: which field each part belongs to, and the value to put there.

A program gives the form's fields and the words, or a recording, and gets a list of values back. The
small local model only pairs words with fields. This file then checks every pair: a value nobody said
is dropped, a choice has to be one the form offers, and dates, times and numbers are worked out here.
What fits no field comes back as `left`. Nothing is submitted, and passwords and card numbers are never filled.

  lm hear form --fields form.json --text "the title is login broken, make it urgent" --json
"""
import datetime
import json
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lib"))
import hear_desk  # noqa: E402

MOST_FIELDS = 60
KINDS = {"textarea": "longtext", "search": "text", "tel": "phone", "range": "number", "select": "choice", "radio": "choice",
         "select-one": "choice", "select-multiple": "choices", "checkbox": "yesno", "datetime-local": "datetime"}
KNOWN = {"text", "longtext", "email", "url", "phone", "number", "date", "time", "datetime", "yesno", "choice", "choices"}
SECRET = re.compile(r"passw|passcode|\bpin\b|\bcvv?\b|\bcvc\b|card number|security code|one.?time|\botp\b|\bssn\b|aadhaar|\bcc-", re.I)
HINTS = {"yesno": "true or false", "date": "the date words exactly as said", "time": "the time words exactly as said",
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
        label = re.sub(r"\s+", " ", str(f.get("label") or f["id"])).strip()
        if kind in ("password", "file", "hidden") or SECRET.search(f"{label} {f.get('autocomplete') or ''} {f['id']}"):
            never.append(str(f["id"]))
            continue
        opts = [{"value": str(o.get("value", o.get("label", ""))), "label": str(o.get("label") or o.get("value") or "")} if isinstance(o, dict)
                else {"value": str(o), "label": str(o)} for o in f.get("options") or []]
        if opts and kind not in ("choice", "choices"):
            kind = "choice"
        fields.append({"id": str(f["id"]), "label": label, "kind": kind if kind in KNOWN else "text", "options": opts,
                       "value": "" if f.get("value") is None else str(f["value"]), "hint": str(f.get("hint") or "")})
    if len(fields) > MOST_FIELDS:
        raise FormError("too_many_fields", f"{len(fields)} fields; the most is {MOST_FIELDS}", "send only the fields on the screen")
    return fields, never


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
    """Every number in the words, digits or spelled out, in order: "two hundred and five" is 205, "3.5k" is 3500."""
    parts = re.findall(r"\d[\d,]*(?:\.\d+)?|[a-z]+", s.lower().replace("-", " "))
    out, total, part, live, point = [], 0, 0, False, None

    def close():
        nonlocal total, part, live, point
        if live:
            out.append(total + part + (float("0." + point) if point else 0))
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
            part = (part or 1) * BIG[w]
            live = True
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
    """The time the words name as HH:MM, or None. Without am, pm or a part of the day, 1 to 6 means the afternoon."""
    s = " " + s.lower().replace(".m.", "m").replace("o'clock", "").replace("o’clock", "") + " "
    if "noon" in s and "afternoon" not in s:
        return "12:00"
    if "midnight" in s:
        return "00:00"
    late = bool(re.search(r"\d\s*pm\b|\bpm\b|afternoon|evening|tonight|\bnight\b", s))
    early = bool(re.search(r"\d\s*am\b|\bam\b|morning", s))
    past = re.search(r"\b(half|quarter|\w+)(?: minutes)? (past|to) (\w+)", s)
    clock = re.search(r"\b(\d{1,2})[:.](\d\d)\b", s)
    h = m = None
    if past and (n := numbers(past[3])):
        by = {"half": 30, "quarter": 15}.get(past[1], (numbers(past[1]) or [None])[0])
        if by is not None:
            h, m = (n[0], by) if past[2] == "past" else (n[0] - 1, 60 - by)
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


def pick(field, value):
    """The option a word stands for: its letter, its value or its label. None when the form has no such option."""
    v = str(value).strip()
    if len(v) == 1 and v.isalpha() and ord(v.upper()) - 65 < len(field["options"]):
        return field["options"][ord(v.upper()) - 65]
    for test in (lambda o: v == o["value"], lambda o: flat(v) and flat(v) in (flat(o["value"]), flat(o["label"])),
                 lambda o: flat(v) and (f" {flat(v)} " in f" {flat(o['label'])} " or f" {flat(o['label'])} " in f" {flat(v)} ")):
        hits = [o for o in field["options"] if test(o)]
        if len(hits) == 1:
            return hits[0]
    return None


def address(s):
    """An email or web address as people say it: "jo at example dot com"."""
    s = re.sub(r"\s+(?:at|@)\s+", "@", s.strip().lower())
    s = re.sub(r"\s*(?:\bdot\b|\.)\s*", ".", s)
    s = re.sub(r"\s*\b(underscore|dash|hyphen|slash)\b\s*", lambda m: {"underscore": "_", "slash": "/"}.get(m[1], "-"), s)
    return s.strip(" .,")


def settle(field, value, said, text, today):
    """The value to put in the field, or None when the words do not give one."""
    kind = field["kind"]
    if kind == "choice":
        o = pick(field, value)
        return o and o["value"]
    if kind == "choices":
        got = [pick(field, v) for v in re.split(r"\s*,\s*", str(value)) if v]
        return ", ".join(o["value"] for o in got if o) or None
    if kind == "yesno":
        return {"true": True, "yes": True, "on": True, "false": False, "no": False, "off": False}.get(str(value).strip().lower())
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
    if kind == "date":
        d = day_of(said, today) or (day_of(str(value), today) if where(str(value), text) else None)
        return d and d.isoformat()
    if kind == "time":
        return time_of(said) or (time_of(str(value)) if where(str(value), text) else None)
    if kind == "datetime":
        d, t = day_of(said, today), time_of(said)
        return f"{(d or today).isoformat()}T{t}" if t else None
    if kind in ("email", "url"):
        for s in (str(value), said):
            m = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+" if kind == "email" else r"(?:https?://)?[\w-]+(?:\.[\w-]+)+(?:/\S*)?", address(s))
            if m and all(p in address(text) for p in m.group().split("@")):
                return m.group()
        return None
    if kind == "phone":
        words = re.sub(r"\b(double|triple) (\w+)", lambda m: f"{m[2]} " * (2 if m[1] == "double" else 3), said.lower())
        digits = "".join(w if w.isdigit() else str(SMALL[w]) if SMALL.get(w, 10) < 10 else "0" if w == "oh" else "" for w in re.findall(r"\d+|[a-z]+", words))
        return ("+" if "+" in said or "plus" in said.lower() else "") + digits if 5 <= len(digits) <= 15 else None
    value = str(value).strip()
    mine, spoken = [t[0] for t in tokens(value)], {t[0] for t in tokens(text)}
    if not mine or sum(w in spoken or w.isdigit() for w in mine) < 0.8 * len(mine):
        value = said.strip(" ,.")           # reworded beyond what was said, so the words themselves go in
    return value or None


def asked(text, span):
    """Whether the words are a question about the form ("is it meant to be high?"), which sets nothing."""
    start = max(text.rfind(c, 0, span[0]) for c in ".!?") + 1
    end = re.search(r"[.!?]|$", text[max(span[1] - 1, 0):])
    return end.group() == "?" and bool(re.match(r"\W*(?:is|are|was|were|do|does|did|should|what|which|why|how|when|who)\b", text[start:], re.I))


FILLER = set("um uh ah oh so and the a an please thanks thank you okay ok yeah yes that's that is it all now then just also set make put fill in form".split())


def left_over(text, spans):
    """The sentences no field took anything from. A few words of filler are not worth handing back."""
    out, at = [], 0
    for s in re.split(r"(?<=[.!?।])\s+", text):
        start = text.index(s, at)
        at = start + len(s)
        if s and not any(a < at and b > start for a, b in spans) and len([t for t in tokens(s) if t[0] not in FILLER]) > 0:
            out.append(s)
    return " ".join(out)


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
        said = text[span[0]:span[1]]
        value = settle(f, item.get("value"), said, text, today)
        if value is None:
            continue
        spans.append(span)
        # The last thing said about a field stands, so "no, make it Tuesday" wins over what came before.
        if f["id"] not in got or span[0] >= got[f["id"]]["at"]:
            got[f["id"]] = {"id": f["id"], "label": f["label"], "value": value, "was": f["value"], "said": said, "at": span[0]}
    order = [f["id"] for f in fields]
    fills = [{k: v for k, v in g.items() if k != "at"} for g in sorted(got.values(), key=lambda g: order.index(g["id"])) if str(g["value"]) != g["was"]]
    return fills, left_over(text, spans)


# The command

def ask_model(text, shape):
    with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
        json.dump(shape, f)
        f.flush()
        reply = hear_desk.lm_json("q", "--no-settings", "--intent", "voice-form", "-m", "small", "--json", "--no-route", "--format", f.name,
                                  "--ctx", "-", "--timeout", "120", feed=text, timeout=180)
    if not isinstance(reply.get("data"), dict):
        raise FormError("model_failed", f"the local model gave no answer: {reply.get('message') or reply.get('error') or 'nothing came back'}", "lm doctor")
    return reply["data"].get("fills") or []


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(prog="lm hear form", description="fill in a form from what you say; it never submits one")
    ap.add_argument("recording", nargs="?", help="a recording; without one it listens until you press Enter")
    ap.add_argument("--fields", required=True, help="a JSON file with the form's fields, or - for stdin: [{id, label, type, options, value}]")
    ap.add_argument("--text", default="", help="use these typed words instead of a recording")
    ap.add_argument("--json", action="store_true", help="one JSON object on stdout")
    ap.add_argument("--source", default="", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    heard = {}
    try:
        try:
            raw = json.loads(sys.stdin.read() if a.fields == "-" else Path(os.path.expanduser(a.fields)).read_text())
        except (OSError, ValueError) as e:
            raise FormError("bad_fields", f"the fields could not be read: {e}", "lm hear form -h")
        fields, never = read_fields(raw)
        heard = hear_desk.words_of(a)
        if not heard.get("ok"):
            raise FormError(heard.get("error") or "tool_failed", heard.get("message") or "nothing was heard")
        fills, left = fill(fields, heard["text"], ask_model) if fields else ([], heard["text"])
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
