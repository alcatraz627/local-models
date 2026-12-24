#!/usr/bin/env python3
"""Writes what was said the way it would be typed.

Each rule here turns one spoken mark into a typed one: "new line", "bullet", "open bracket ... close bracket",
"slash catchup", "PR number 471". A rule fires only on a clear mark, never rewords anything, and leaves whatever it does
not know. No model runs. The full list is in README.md, and `spoken.py "WORDS"` shows what some words become.
"""
import difflib
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
import hear_pair  # noqa: E402

HOME = Path.home()
SKILLS = HOME / ".claude" / "skills"
# Commands Claude Code has of its own, which no folder lists.
BUILT_IN = ("add-dir agents btw clear code-review compact config context copy cost export fast fewer-permission-prompts goal help hooks init loop login "
            "mcp memory model output-style permissions plugin rename resume rewind schedule security-review ship simplify skills status statusline "
            "steward tasks theme usage vim").split()
MOST_WORDS = 5
JUST_NOW, LATELY = 600, 86400      # how old "this screenshot" and "my last screenshot" may be, in seconds
SOUNDS_LIKE = 0.86      # "sceptical review" is skeptical-review; "slash the page" is not a command
# Words that lead into a command. After any other word, "home slash page" is just a slash.
LEAD = set("run use do the a an with invoke call type then and please try start to or skill command say like also via for named called now just first load "
           "launch it again slash by through my your our this that is was".split())
# After one of these, "new line" or "arrow" is the thing being talked about and not a mark.
NAMING = set("a an the this that these those each every one another any no per of my your its and or with other extra blank empty dropdown up down left right back".split())
# "Add new line after each item" and "it prints new line twice" talk about one as well.
ADDING = NAMING | set("add adds put puts insert inserts print prints need needs type types use uses want wants is are as".split())
A_THING = "".join(rf"(?<!\b{w} )" for w in "a an the this that these those each every any no one my your its".split())
STRESSED = r"(?:not|never|only|must|always|do|don['’]t|no|stop|all|every|any|both|now|before|after|first|exactly|really|very)\b"
# "The PR 12 days ago" counts days, and is not a pull request's number.
UNITS = r"(?:(?:second|sec|minute|min|hour|day|week|month|year|time|file|line|pixel)s?|percent|people|more|other|different|of|[ap]\.?m)\b"
# What an order opens with, so that "fix the header and email Sam, scratch that" takes back the email alone.
ORDER = r"""(?:(?:please|just|only|also|then)\ )*(?:add|ask|build|call|change|check|clean|clear|close|commit|copy|create|cut|delete|deploy|do|don['’]t|download|draft|drop|email|explain|find|fix|give|go
    |hide|install|keep|leave|let|list|look|make|merge|message|move|never|open|paste|ping|post|print|pull|push|put|read|rebuild|redo|remove|rename|replace|reset|restart|restore|revert|review
    |rewrite|run|save|search|send|set|share|ship|show|sort|start|stop|switch|tell|test|try|turn|undo|update|upload|use|wait|write)\b"""
# Those that are never a thing too: "scratch that send it to Tom" is one breath, "scratch that test" is not.
ONLY_ORDERS = r"(?:(?:just|only|instead) )?(?:add|ask|close|create|delete|deploy|don['’]t|email|find|give|go|keep|leave|make|merge|move|open|put|remove|rename|restart|send|tell|use|write)\b"
SMALL = "no|nope|actually|wait|sorry|hmm|oh|okay|ok|um|uh|and|so|well|yeah|but"


def as_typed(text, names=None, lines=True, when=None, hums=True, marks=True, typing=True, back=True):
    """The words with every spoken mark written as it is typed. `lines=False` leaves line breaks and lists alone; WHEN is when
    it was said, for "this screenshot". HUMS, MARKS and TYPING (commands, flags and paths) turn a kind off. `back=False` leaves
    "scratch that" to edits.py, which lists what it took out."""
    text = without_hums(text) if hums else text
    text = taken_back(text) if marks and back else text
    if typing:
        text = paths(text)
        text = slashes(text, commands() if names is None else names)
        text = settings_and_flags(text)
    if not marks:
        return text
    text = references(text)
    text = exact(text)
    text = screenshots(text, now=when)
    text = pairs(text)
    text = emphasis(text)
    return listed(broken(text)) if lines else text


DIGITS = {w: str(n) for n, w in enumerate("zero one two three four five six seven eight nine".split())} | {"oh": "0", "o": "0"}
TEENS = {w: str(n) for n, w in enumerate("ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(), 10)}
TENS = {w: str(n) for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
FIGURE = rf"(?:(?:double|triple)[ ](?:{'|'.join(DIGITS)}|\d)|{'|'.join([*DIGITS, *TEENS, *TENS])}|\d+)"
IN_FIGURES = re.compile(rf"(?<![\w.@/#$-])(?:plus[ ,]+)?{FIGURE}(?:(?:, ?| |-){FIGURE})*(?![\w@/-]|\.\d|[ ](?:hundred|thousand|million|lakh|crore|percent|point|and a half)\b)", re.I)
MAIL = "gmail|googlemail|outlook|hotmail|yahoo|icloud|proton|protonmail|live|me"
AN_EMAIL = re.compile(rf"\b\w+(?:[ ](?:dot|period|underscore|dash|hyphen)[ ]\w+)*(?:[ ]{FIGURE})*[ ]+at[ ]+(?:(?:{MAIL})[ ]+dot[ ]+\w+|(?<=[ ]at[ ])\w+[ ]+dot[ ]+\w+)(?:[ ]+dot[ ]+\w+)*", re.I)


def digits(run):
    """The figures in a run of spoken ones, and how many were said one by one: "nine double seven" is 977, all of it."""
    out, singly, words = "", 0, re.findall(r"[a-z]+|\d+", run.lower())
    for n, w in enumerate(words):
        last = words[n - 1] if n else ""
        if w in ("double", "triple"):
            continue
        one = DIGITS.get(w) or (w if w.isdigit() else "")
        if one:
            if last in TENS and w not in ("zero", "oh", "o") and len(one) == 1 and not w.isdigit():
                out, one = out[:-1], one                # "ninety eight" is 98
            else:
                singly += len(one) * {"double": 2, "triple": 3}.get(last, 1)
            out += one * {"double": 2, "triple": 3}.get(last, 1)
        else:
            out += TEENS.get(w) or TENS[w] + "0"
    return out, singly


def figures(text):
    """"Nine eight seven six" as 9876, for a phone number or a code said figure by figure. Four or more, or three when nothing
    else is said. Counting aloud ("one, two, three, four") and ordinary numbers stay words."""
    alone = not re.sub(IN_FIGURES, "", text).strip(" .,!?")

    def written(m):
        run = m[0]
        got, singly = digits(re.sub(r"^plus\W+", "", run, flags=re.I))
        spelled = re.search(r"[a-z]", run, re.I)
        if not spelled and ("," in run or not alone) or spelled and not alone and re.search(r"\d\d", run):
            return run                                  # the speech model wrote it already, its own way
        each = [int(digits(w)[0]) for w in re.findall(r"[a-z]+|\d+", run.lower()) if w not in ("plus", "double", "triple")]
        counting = "," in run and {b - a for a, b in zip(each, each[1:])} in ({1}, {-1})
        if singly < (3 if alone else 4) or counting:
            return run
        return ("+" if re.match(r"plus\b", run, re.I) and len(got) > 9 else "plus " if re.match(r"plus\b", run, re.I) else "") + got
    text = IN_FIGURES.sub(written, text)
    if alone and re.search(r"\d{3}", text) and not re.search(r"[a-z]", text, re.I):
        return re.sub(r"(?<=\d)[ ,-]+(?=\d)", "", text).strip(" .,")    # a number by itself is no sentence
    return text


def emails(text):
    """"Sam dot lee at gmail dot com" as sam.lee@gmail.com, where the speech model left it in words. "At" needs a mail service after it,
    or a name with a dot or an underscore before it, so "meet me at example dot com" stays."""
    def written(m):
        name, _, site = re.sub(r"[ ]+", " ", m[0]).rpartition(" at ")
        if not re.match(rf"(?:{MAIL})\b", site, re.I) and not re.search(r"[ ](?:dot|period|underscore|dash|hyphen)[ ]", name, re.I):
            return m[0]
        name = re.sub(rf"[ ]({FIGURE}(?:[ ]{FIGURE})*)$", lambda n: digits(n[1])[0], name, flags=re.I)
        for words, mark in (("dot|period", "."), ("underscore", "_"), ("dash|hyphen", "-")):
            name, site = (re.sub(rf"[ ]?\b(?:{words})\b[ ]?", mark, x, flags=re.I) for x in (name, site))
        return f"{name}@{site}".lower()
    return AN_EMAIL.sub(written, text)


def commas(text):
    """"Buy milk, comma. Then bread." as "Buy milk, then bread." Only where the speech model set the word apart, and never beside
    the name of another mark: "a dash, comma, or colon" talks about them."""
    other = r"(?:dash|dot|period|(?:semi-?)?colon|hyphen|slash|apostrophe|quotes?|brackets?|stop|marks?|space|or|and)"

    def written(m):
        after = m[4]
        if re.fullmatch(other, m[1], re.I) or re.fullmatch(other, after, re.I):
            return m[0]
        return m[1] + "," + m[3] + (after if after == "I" or not hear_pair.ordinary(after.lower()) else after[:1].lower() + after[1:])
    return re.sub(r"(\w+)([,.])\s+comma(?:[,.]+(?=\s|$)|$)(\s*)(\w*)", written, text, flags=re.I)


def exact(text):
    """The parts of a dictation that must be typed to the letter: numbers said figure by figure, email addresses, a comma asked
    for. One that is all there is takes no full stop."""
    text = figures(emails(commas(text)))
    return re.sub(r"\.$", "", text) if re.fullmatch(r"\s*(?:[\w.+-]+@)?[\w-]+(?:\.[\w-]+)+(?:/\S*)?\.", text) and re.search(r"[a-z]", text, re.I) else text


def capital(text):
    """Opens with a capital, unless it opens with a name written small, such as csync."""
    import names
    first = re.match(r"[\w-]*", text)[0]
    return text if first in [*names.known().split(", "), *names.saved()] else text[:1].upper() + text[1:]


# Things said that are not meant to be written.

def without_hums(text):
    """Drops "uh" and "um", and "ah" where it opens a sentence."""
    text = re.sub(r"(^|[.!?]\s+)(?:(?:uh|um|uhm|erm)\b(?![-'])[,.]*|ah,)\s*(\w?)", lambda m: m[1] + m[2].upper(), text, flags=re.I)
    return re.sub(r",?\s+(?:uh|um|uhm|erm)\b(?![-'])[,.]*(?=\s|$)", "", text, flags=re.I).strip()


def taken_back(text):
    """"Send it to Sam. Scratch that. Send it to Ana." keeps only the last sentence."""
    while places := withdrawn(text):
        for start, end, now in reversed(places):
            text = text[:start] + now + text[end:]
    return text.strip()


def withdrawn(text, at=0):
    """What the first "scratch that" after AT takes back, as places in the text: the last order said before it, or the whole
    sentence when that holds only one. Empty when nothing was taken back."""
    mark = re.compile(rf"(?:^|(?<=[\s,]))(?:(?:{SMALL}),?\s+)*scratch that(?:(?=[.,!?])|\s*$|(?=\s+{ONLY_ORDERS}))", re.I)
    talk = r"(?:\b(?:can|could|to|should|you|we|i|let's|please|not|never|cannot)|n['’]t)(?:\s+(?:ever|just|even))?\s+$"       # "do not scratch that" is an order to keep it
    m = next((m for m in mark.finditer(text, at) if not re.search(talk, text[:m.start()], re.I)), None)
    if not m:
        return []
    # Words that only led up to it are not what is taken back: "Delete it. No, wait. Scratch that."
    before = re.sub(rf"(?:(?:^|(?<=[.!?,\s]))(?:{SMALL})[.!?,\s]*)+$", "", text[:m.start()].rstrip(" ,.!?"), flags=re.I).rstrip(" ,.!?")
    start = max((e.end() for e in re.finditer(r"[.!?]\s+|(?:^|\n)(?:\d+\. |- )?", before)), default=0)
    after = re.compile(r"[.,!?]*[^\S\n]*").match(text, m.end())
    rest, stopped = text[after.end():], re.search(r"[.!?]", after[0])
    joined = [j for j in re.finditer(rf"(?:,\s*(?:and\s+)?|\s+and\s+)(?={ORDER})", before[start:], re.I | re.X)
              if not re.fullmatch(rf"(?:and |then )*(?:the )?(?:{hear_pair.NTH}|next|bullet|number|one|two|three|four|five|also|plus|so|now|okay|ok|well|please)(?:ly)?(?: \w+)?", before[start:start + j.start()], re.I)]
    if joined and not re.match(r"(?:if|when|once|unless|until|after|before|as soon)\b", before[start:], re.I) and not re.match(r"(?:just|only|instead)\b", rest, re.I):
        if rest and not stopped and re.match(ORDER, rest, re.I | re.X):          # "... and email Sam. Scratch that, email Tom."
            return [[start + joined[-1].end(), after.end(), ""], *smaller(text, after.end())]
        return [[start + joined[-1].start(), m.end() if stopped else after.end(), "" if stopped or not rest else ". "], *([] if stopped else capitals(text, after.end()))]
    if not rest or rest[0] == "\n":
        # An item of a list that was all taken back goes with its number, and the ones after it move up.
        gone = re.search(r"\n?(?:(\d+)\. |- )?$", before[:start])
        start, moved = len(before[:gone.start()].rstrip()), []
        if gone[1]:
            for n, line in enumerate(re.finditer(r"\n(\d+)(?=\. )", text[after.end():]), int(gone[1])):
                moved.append([after.end() + line.start(1), after.end() + line.end(1), str(n)])
        return [[start, after.end(), ""], *moved]
    return [[start, after.end(), ""], *capitals(text, after.end())]


def capitals(text, at):
    return [[at, at + 1, text[at].upper()]] if text[at:at + 1].islower() and capital(text[at:])[0] != text[at] else []


def smaller(text, at):
    return [[at, at + 1, text[at].lower()]] if text[at:at + 1].isupper() else []


# Marks around or between words.

def pairs(text):
    """Brackets and quotation marks, when both ends are said."""
    bracket = r"(?:brackets?|parens?|parain|parenthes[ie]s)"
    text = re.sub(rf",?\s*{A_THING}\bopen {bracket}\b[,.]?\s*(?!(?:is|was|and|or|before|after|in|on)\b)(.+?)[,.]?\s*{A_THING}\bclose {bracket}\b", lambda m: f" ({m[1]})", text, flags=re.I | re.S)
    text = re.sub(r"\b(?:open )?quote\b[,:]?\s+((?:(?!\bquote\b).)+?)[,]?\s+(?:unquote|end quote|close quote)\b", lambda m: f'"{m[1]}"', text, flags=re.I | re.S)
    return text.strip()


def emphasis(text):
    """"All caps not", and arrows in a chain: "idle arrow armed arrow listening". One arrow alone stays a word, since people talk about arrows too."""
    def chain(m):
        if re.search(r"\barrow,? (?:and|or|but|is|are|was|were|key|keys|icon|icons|button|head|heads|bigger|smaller)\b|\barrow\b.*\b(?:a|an|the|this|that|each) \w+,? arrow\b", m[0], re.I):
            return m[0]                     # "the big arrow and the small arrow" are arrows on a screen
        said = [a for a in re.finditer(r"(\w+),? arrow,? (?=\w)", m[0]) if a[1].lower() not in NAMING]
        return re.sub(r",? arrow,? ", " -> ", m[0]) if len(said) > 1 and len(said) == len(re.findall(r"\barrow\b", m[0])) else m[0]
    text = re.sub(r"[^.!?\n]+", chain, text)
    return re.sub(rf"(?<!\bin )(?<!\bwith )(?<!\bof )(?<!\buse )(?<!\busing )(?<!\ban )\ball caps ({STRESSED})", lambda m: m[1].upper(), text, flags=re.I)


# Lines and lists.

def broken(text):
    """"new line" and "new paragraph", unless a new line is what is being talked about."""
    def cut(m):
        if m[1] and not m[2] and m[1].lower() in ADDING:
            return m[0]
        return (m[1] or "") + ("." if m[2] and m[2] in ".!?" else "") + ("\n\n" if m[3].lower() == "paragraph" else "\n") + m[4].upper()
    talked_of = r"(?! (?:of|to|for|in|is|was|between|here|break|characters?|and|or|should|that|from|at|after|before|twice|once|items?|when|every|per)\b)"
    return re.sub(rf"(?:\b(\w+)([,.]?)\s+|^)new (line|paragraph)\b{talked_of}[,.]?\s*(\w?)", cut, text, flags=re.I).strip()


def listed(text):
    """"Bullet, one thing. Bullet, another.", "1. One thing. 2. Another." and "First point, ... Second point, ..." as lists, one
    item to a line."""
    mark = r"(^|[.!?,;:]\s+|\n)bullet(?: point)?([,:.]?)\s+(?=\w)"
    said = list(re.finditer(mark, text, re.I))
    if len(said) > 1 or said and said[0][2]:
        text = items(text, [(m.start() + len(m[1]), m.end(), "- ") for m in said])
    if len(said) < 2 and (order := in_order(text)):
        plain = all(noun in ("line", "") for *_, noun in order)         # lines are asked for as lines, points as a numbered list
        return items(text, [(a, b, "" if plain else f"{n}. ") for n, (a, b, _) in enumerate(order, 1)])
    numbers = counted(text)
    return items(text, [(a, b, f"{n}. ") for n, (a, b) in enumerate(numbers, 1)]) if len(numbers) > 1 else text


def in_order(text):
    """Where "First point, ... Second point, ... And third, ..." open their items: each at the start of a sentence, in order. The
    first has to name what is listed, since "First, open the file. Second, read it." is ordinary talk."""
    noun, out, at = r"\s+(line|point|thing|item|part|bullet)(?: point)?", [], 0
    for n, word in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth".split()):
        named = noun if n == 0 else f"(?:{noun})?"
        said = rf"{word}{'' if n == 0 else '(?:ly)?'}{named}(?: is)?"
        ends = r"[,:.]" if n == 0 else r"(?:[,:.]|(?<= is)(?= (?:the|a|an|that|to|this|my|your|what|how|why|whether)\b))"      # "Third is the speed."
        # Said twice, as in "Third is, third is what do you think?", it is still one mark.
        m = re.compile(rf"(?:^|(?<=[.!?:;]\s)|(?<=\n))(?:and |then )?(?:then )?(?:the )?{said}{ends}\s+(?:{word}(?:ly)?(?: is)?,?\s+)?(?=\w)", re.I).search(text, at)
        if not m:
            break
        out.append((m.start(), m.end(), (m[1] or "").lower()))
        at = m.end()
    return out if len(out) > 1 else []


def counted(text):
    """Where 1, 2, 3 open their items, in order; as figures, "One, ... Two, ...", "Number one, ..." or "Point one, ..."."""
    words = "one two three four five six seven eight nine ten".split()
    out, at = [], 0
    for n, word in enumerate(words, 1):
        m = re.compile(rf"(?:^|(?<=[.!?:;,]\s)|(?<=\n))(?:{n}[.)]|{word},|(?:(?:point|item|thing) )?number (?:{n}|{word})\b[,:.]?|(?:and )?(?:point|item|step) (?:{n}|{word})[,:.])\s+(?=\w)", re.I).search(text, at)
        if not m:
            break
        if out and not re.search(r"\w", text[out[-1][1]:m.start()]):
            return []                       # "testing, one, two, three" counts nothing
        out.append((m.start(), m.end()))
        at = m.end()
    return out


# How people go on after a list without saying that it is over.
OVER = re.compile(r"(?<=[.!?]\s)(?=(?:(?:and|but|so|okay|ok|well|now),? )*(?:yeah,|anyways?\b|that['’]s (?:all|it)\b|thanks\b|thank you\b|let me know\b|i hope\b))", re.I)


def items(text, marks):
    """The words cut at these marks, each piece on a line of its own. "End list" goes back to ordinary words, and so does a
    sentence after the last item that signs off: "Anyway, ...", "Let me know ...", "So, yeah, ..."."""
    head = text[:marks[0][0]].rstrip(" ,\n")
    out = [head] if head else []
    for (_, start, sign), end in zip(marks, [m[0] for m in marks[1:]] + [len(text)]):
        piece, _, after = re.sub(r"\b[,.]?\s*end (?:of )?(?:the )?list\b[,.]?\s*", "\0", text[start:end], count=1, flags=re.I).partition("\0")
        if end == len(text) and not after and (over := OVER.search(piece)):
            piece, after = piece[:over.start()], piece[over.start():]
        piece = piece.strip(" ,\n")
        if not re.search(r"[.!?]\s", piece):
            piece = piece.rstrip(".")
        out.append(sign + capital(piece))
        if after.strip():
            out += ["", capital(after.strip())]
    return "\n".join(out)


# Names of things: pull requests, cards, flags, files.

def references(text):
    text = re.sub(rf"\b(PR|pull request|issue)(?:(?: number| no\.?) #?| #|(?= \d+\b(?! {UNITS})) )(\d{{1,6}})\b(?![.:]\d)", lambda m: f"{m[1]} #{m[2]}", text)
    return re.sub(r"\b(FD|VER)[ -]?(\d{1,5})\b", r"\1-\2", text)


def screenshots(text, folder=None, now=None):
    """"Look at this screenshot" gets the path of the one just taken after it, "these screenshots" each of the last few minutes',
    and "my last two screenshots" those two. With none recent enough the words stay alone."""
    counts = {"two": 2, "three": 3, "four": 4, "five": 5}
    mark = re.compile(r"\b(?:(this|that|these|those)|(?:my |the )?(?:last|latest|newest|most recent)(?: (two|three|four|five|[2-5]))?) (?:screen ?shots?)\b(?!['’]s| \(| (?:feature|tool|button|test|tests|folder|thing|stuff|app|code|bug|path|name|part|page|shortcut|key|was|taken|you)\b)", re.I)
    if not mark.search(text):
        return text
    folder = Path(folder or os.environ.get("SEE_SCREENSHOT_DIR") or screenshot_folder())
    now = now or time.time()
    try:
        taken = sorted(((p.stat().st_mtime, p) for p in folder.glob("*.png")), reverse=True)
    except OSError:
        return text

    def with_path(m):
        pointed, count = (m[1] or "").lower(), (m[2] or "").lower()
        recent = [p for t, p in taken if -2 < now - t < (JUST_NOW if pointed else LATELY)]
        most = counts.get(count) or int(count or 0) or (5 if pointed in ("these", "those") else 1)
        return f"{m[0]} ({', '.join(str(p) for p in recent[:most])})" if recent else m[0]
    return mark.sub(with_path, text, count=1)


def screenshot_folder():
    r = subprocess.run(["defaults", "read", "com.apple.screencapture", "location"], capture_output=True, text=True)
    return os.path.expanduser(r.stdout.strip() or "~/Desktop")


def settings_and_flags(text):
    text = re.sub(r"\bipc (?:equals|equal to|is equal to) (\w[\w-]*)", lambda m: f"ipc={m[1].lower()}", text, flags=re.I)
    return re.sub(r"(?<!\w)(?:dash|hyphen)[ -](?:dash|hyphen)[ -](\w[\w-]*)", lambda m: f"--{m[1].lower()}", text, flags=re.I)


def paths(text, home=None):
    """"tilde slash code slash local models" as ~/Code/local-models, when that is really there."""
    home = home or HOME
    def found(m):
        rest, here, out, end = m[1], home, "~", 0
        while part := re.compile(r"\s*(?:slash|/)\s*", re.I).match(rest, end):
            words = re.compile(r"\S+").finditer(rest, part.end())
            said = [(w.group().rstrip(",.;:!?"), w.end() - len(w.group()) + len(w.group().rstrip(",.;:!?"))) for w, _ in zip(words, range(4))]
            try:
                there = {hear_pair.bare(p.name): p for p in sorted(here.iterdir(), reverse=True)}
            except OSError:
                break
            hit = next(((there[key], said[n - 1][1]) for n in range(len(said), 0, -1) if (key := hear_pair.bare("".join(w for w, _ in said[:n]))) in there), None)
            if not hit:
                return m[0]                 # a path that is not there is left as it was said
            here, end = hit
            out += "/" + here.name
        return out + rest[end:] if end else m[0]
    return re.sub(r"\btilde(?=\s*(?:slash|/))(.*)", found, text, flags=re.I | re.S)


# Slash commands.

def commands():
    """Every name that can follow a slash."""
    try:
        found = {p.parent.name for p in SKILLS.glob("*/SKILL.md")}
    except OSError:
        found = set()
    return sorted(found | set(BUILT_IN))


def match(words, names):
    """The command that the first few of these words name, and how many words it took. None when they name none."""
    by = {hear_pair.bare(n): n for n in names}
    clean = [hear_pair.bare(w) for w in words[:MOST_WORDS]]
    # A name ends where the sentence does: "slash core. Dump it" is not core-dump.
    stop = next((i + 1 for i, w in enumerate(words[:MOST_WORDS]) if re.search(r"[.,;:!?]$", w)), len(clean))
    for n in range(min(stop, len(clean)), 0, -1):
        if clean[n - 1] and (name := by.get("".join(clean[:n]))):
            return name, n
    best = (0, "", 0)
    for name in names:
        n = len(name.split("-"))
        said = "".join(clean[:n])
        if n > stop or len(said) < 4 or not said or said[0] != hear_pair.bare(name)[0]:
            continue
        close = min(difflib.SequenceMatcher(None, hear_pair.sound(said), hear_pair.sound(name)).ratio(),
                    0.2 + difflib.SequenceMatcher(None, said, hear_pair.bare(name)).ratio())
        best = max(best, (close, name, n))
    return (best[1], best[2]) if best[0] >= SOUNDS_LIKE else None


def slashes(text, names):
    out, at = [], 0
    for m in re.finditer(r"(?<![\w/.~-])(?:(?:forward[ -])?slash\b[,.]?\s+|/\s?)(?=\w)", text, re.I):
        if m.start() < at:
            continue
        before = re.search(r"([\w']+)([^\w']*)$", text[:m.start()])
        joined = before and not re.search(r"[^\s]", before[2]) and before[1].lower() not in LEAD
        rest = [(w.group(), m.end() + w.end()) for w in re.finditer(r"\S+", text[m.end():])][:MOST_WORDS]
        if before and before[1].lower() == "back" or not (got := match([w for w, _ in rest], names)):
            continue
        name, n = got
        if joined and (n == 1 or hear_pair.bare(name) != "".join(hear_pair.bare(w) for w, _ in rest[:n])):
            continue                        # "read slash write access" is two words and a slash
        tail = re.search(r"[^\w]*$", rest[n - 1][0]).group()
        out.append(text[at:m.start()] + "/" + name + tail)
        at = rest[n - 1][1]
    return "".join(out) + text[at:]


if __name__ == "__main__":
    print(as_typed(" ".join(sys.argv[1:])))
