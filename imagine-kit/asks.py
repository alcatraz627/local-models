"""Read a request for the parts of it a measurement can check.

A person writes "five red circles on white" or 'a sign that reads "OPEN"'. This
finds the number and colour of things asked for, and the exact words asked to
appear, using plain rules and no model, so it reads every request the same way
whichever engine drew the picture.

    read(prompt, mode) -> [check, ...]   each check is a dict checks.run() accepts

It finds nothing rather than guess, because a wrong ask fails a right picture:

- A count needs a colour ("five red circles"). The count instrument tells objects
  apart by colour on a plain background; it cannot tell a ball from a child, so
  "two kids with 3 balls" is not something it can measure.
- A number in front of a part of a whole ("five fingers") or a layout word
  ("two rows") is not a count of separate things.
- Quoted words are words to show only after a word such as "reads", "says" or
  "headline". Quotes used for tone ('a "vintage" cafe') are left alone.
"""
import re

NUMBERS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen twenty".split())}
# The colour names checks.py measures, and a few common words for them.
COLOURS = {c: c for c in ("red", "orange", "yellow", "green", "cyan", "blue", "purple", "pink", "black", "white", "gray")}
# Layout and recolour find things by hue, so black, white and gray cannot be told from the background there.
HUES = {"red", "orange", "yellow", "green", "cyan", "blue", "purple", "pink"}
COLOURS.update(grey="gray", crimson="red", scarlet="red", navy="blue", teal="cyan", turquoise="cyan",
               violet="purple", magenta="pink", golden="yellow", gold="yellow")
# Things that are parts of one whole, or words for arrangement and measure, not separate objects.
NOT_SEPARATE = set("""
fingers digits thumbs knuckles nails fingernails joints segments toes eyes ears legs arms hands feet teeth
lips petals leaves branches wheels headlights windows doors buttons wings horns spots stripes dots layers
sides corners edges rows columns lines words letters steps times minutes hours days years seconds percent
degrees inches meters metres colours colors shades tones lives dollars euros pounds cents
""".split())
PLURAL_IRREGULAR = {"people", "children", "men", "women", "mice", "geese", "sheep", "fish", "deer"}
# A quoted phrase is text to show only when one of these comes shortly before it.
TEXT_CUES = set("""
read reads reading say says saying said text word words written writing lettering spell spells
spelling headline title subtitle heading label caption tagline slogan
""".split())
# Words before a quote that mean the quoted words should be gone, not shown.
GONE_CUES = {"remove", "removed", "delete", "erase", "without", "replace", "translate", "not", "no", "from"}
# In a rework, "to" or "with" introduces the new words only after a word that changes something.
CHANGE_VERBS = {"change", "changed", "replace", "swap", "switch", "turn", "make", "rename"}
# A number next to one of these adds to what is there; it is not the total.
MORE = {"more", "another", "extra", "additional", "fewer", "less"}
QUOTE = re.compile(r'"([^"]{1,80})"|“([^”]{1,80})”|(?<![A-Za-z])\'([^\']{1,80})\'(?![A-Za-z])')


def number(word):
    word = word.lower()
    if word.isdigit():
        return int(word)
    return NUMBERS.get(word)


def counts(prompt):
    """[(n, colour, noun)] for each "N <colour> things" in the request, outside quoted text."""
    found = []
    words = re.findall(r"[A-Za-z]+|\d+", QUOTE.sub(" ", prompt))
    for i, w in enumerate(words):
        n = number(w)
        if n is None or n < 2 or n > 40:
            continue
        if i > 0 and words[i - 1].lower() in ("of", "by", "x"):
            continue                     # "two rows of four", "3 by 4": the second number is not a count
        adds = (i > 0 and words[i - 1].lower() in MORE) or (i + 1 < len(words) and words[i + 1].lower() in MORE)
        colour = None
        for nxt in words[i + 1:i + 5]:
            low = nxt.lower()
            if low in COLOURS and colour is None:
                colour = COLOURS[low]
                continue
            if low in NOT_SEPARATE:
                break
            if low in MORE:
                continue
            if low in PLURAL_IRREGULAR or (low.endswith("s") and not low.endswith("ss") and len(low) > 3):
                if colour:
                    found.append((None if adds else n, colour, low))
                break
            if not low.isalpha() or number(low) is not None:
                break
    latest = {}
    for n, colour, noun in found:        # a refined prompt repeats a thing; the newest number is the ask
        latest.pop((colour, noun), None)
        latest[(colour, noun)] = n
    # "two more red circles" adds to an unknown total, so that thing is not counted at all.
    return [(n, colour, noun) for (colour, noun), n in latest.items() if n is not None]


def quoted(prompt, mode="new"):
    """The phrases the picture should show: quoted words that follow a word such as "reads" or "headline".

    Words to be taken away are never asked for: "remove the word 'SALE'", "'NEW'
    instead of 'OLD'", "replace 'SALE' with 'NEW'" (asks for NEW), "translate 'EXIT'".
    In a rework, "change the sign to 'CLOSED'" asks for CLOSED.
    """
    out = []
    for m in QUOTE.finditer(prompt):
        phrase = next(g for g in m.groups() if g)
        before = re.findall(r"[A-Za-z]+", prompt[max(0, m.start() - 60):m.start()].lower())[-6:]
        if not before:
            continue
        if before[-1] in GONE_CUES or before[-2:] == ["instead", "of"] or set(before[-4:]) & {"remove", "delete", "erase"}:
            continue
        earlier = set(re.findall(r"[a-z]+", prompt[:m.start()].lower()))
        follows_change = before[-1] in ("to", "with") and mode == "edit" and bool(earlier & CHANGE_VERBS)
        if set(before) & TEXT_CUES or follows_change:
            out.append(phrase)
    return out


CORNER_WORDS = {"top-left", "top-right", "bottom-left", "bottom-right"}
THING = r"(?:an?|the)?\s*(?P<{c}>" + "|".join(sorted(COLOURS, key=len, reverse=True)) + r")\s+(?P<{n}>[a-z]+)"


def positions(prompt):
    """A layout check for "a red cube on the left and a blue sphere on the right", "a blue circle above a red
    square", "a yellow star in the top-left corner", or None when the request names no such arrangement."""
    text = prompt.lower().replace("top left", "top-left").replace("top right", "top-right") \
        .replace("bottom left", "bottom-left").replace("bottom right", "bottom-right")
    objects, rules = {}, []
    a, b = THING.format(c="c1", n="n1"), THING.format(c="c2", n="n2")

    def name(c, n):
        return f"{COLOURS[c]} {n}"          # "red square" and "blue square" are two things, not one

    def keep(m):
        objects[name(m["c1"], m["n1"])], objects[name(m["c2"], m["n2"])] = COLOURS[m["c1"]], COLOURS[m["c2"]]
        return name(m["c1"], m["n1"]), name(m["c2"], m["n2"])

    for m in re.finditer(a + r"\s+on the left\b.{0,40}?\band\s+" + b + r"\s+on the right\b", text):
        one, two = keep(m)
        rules.append([one, "left_of", two])
    for m in re.finditer(a + r"\s+(?:to the )?(?P<side>left|right) of\s+" + b, text):
        one, two = keep(m)
        rules.append([one, "left_of", two] if m["side"] == "left" else [two, "left_of", one])
    for m in re.finditer(a + r"\s+(?P<way>above|below)\s+" + b, text):
        one, two = keep(m)
        rules.append([one, "above", two] if m["way"] == "above" else [two, "above", one])
    for m in re.finditer(THING.format(c="c1", n="n1") + r"\s+in the (?P<corner>top-left|top-right|bottom-left|bottom-right)",
                         text):
        objects[name(m["c1"], m["n1"])] = COLOURS[m["c1"]]
        rules.append([name(m["c1"], m["n1"]), "in", m["corner"]])
    if not rules or len(set(objects.values())) < len(objects) or not set(objects.values()) <= HUES:
        return None                       # two things of one colour, or a colourless thing, cannot be found by hue
    return {"type": "layout", "objects": objects, "rules": rules}


def edits(prompt, region):
    """Checks for a rework: recolour or remove inside a marked area, and relighting to night anywhere.

    A recolour or removal needs the marked area, because that is the only place the kit knows the object
    is. The colour the object was is measured from the source by the caller, not read from the words.
    """
    text = prompt.lower()
    out = []
    if region and re.search(r"\b(remove|erase|delete|get rid of|take out|take away)\b", text):
        out.append({"type": "calm", "box": region, "max_ratio": 0.5})
        out.append({"type": "continuous", "box": region})
    elif region:
        verb = re.search(r"\b(?:make|turn|paint|colou?r|recolou?r|change)\b([^.]*)", text)
        names = "|".join(sorted(COLOURS, key=len, reverse=True))
        if verb:
            # "change the red car to blue": the colour after "to" is the new one, and red is the old one
            target = re.search(r"\b(?:to|into)\s+(?:an?\s+)?(?:\w+\s+)?(" + names + r")\b", verb.group(1))
            named = re.findall(r"\b(" + names + r")\b", verb.group(1))
            clause = verb.group(1)
            hits = list(re.finditer(r"\b(" + names + r")\b", clause))
            picked = (target.start(1), target.group(1)) if target else (hits[-1].start(1), hits[-1].group(1)) if hits else None
            now = COLOURS[picked[1]] if picked else None
            # "make the mug blue" ends on the colour; "make the dog wear a red collar" adds a red thing
            follows = re.match(r"\s*([a-z]*)", clause[picked[0] + len(picked[1]):]).group(1) if picked else ""
            if picked and re.search(r"\b(" + names + r")\s+(?:and|or)\s+$", clause[:picked[0]]):
                now = None              # "red and orange": two colours, which one hue cannot be checked against
            if follows and follows not in {"one", "colour", "color", "instead", "again", "too", "now", "and",
                                           "with", "but", "please", "all", "everywhere"}:
                now = None
            if now in HUES:
                out.append({"type": "recolour", "now": now, "box": region, "was": None})
    if re.search(r"\b(make it night|at night|night ?time|nighttime|into night)\b", text):
        out.append({"type": "local", "min": 8})
        out.append({"type": "structure", "min": 0.4})
    return out


def read(prompt, mode="new", region=None):
    """The checks this request asks for, as dicts checks.run() accepts.

    A count is read only for a new picture: in a rework the source already holds
    things, so a number in the instruction does not say how many the result has.
    Each phrase is its own text check, and other text in the picture is allowed,
    because a photo or a poster often carries words the request did not mention.
    """
    asks = []
    if mode != "edit":
        for n, colour, noun in counts(prompt):
            asks.append({"type": "count", "n": n, "noun": noun, "color": colour})
        low = prompt.lower()
        # One hand, so five digits; two hands or a crowd cannot be told apart by a finger count.
        one_hand = re.search(r"\bhand\b(?!-)", low) and not re.search(r"\bhands\b|\b(two|both|pair of) hand", low)
        if one_hand and not re.search(r"\b(fist|gloved?|mitten)\b", low):
            asks.append({"type": "digits", "n": 5})
        layout = positions(prompt)
        if layout:
            asks.append(layout)
    else:
        asks += edits(prompt, region)
    for phrase in quoted(prompt, mode):
        asks.append({"type": "text", "text": phrase, "extra": 99})
    return asks


def describe(ask):
    """The request part a check stands for, in a person's words."""
    if ask["type"] == "count":
        return " ".join(str(w) for w in (ask["n"], ask.get("color"), ask["noun"]) if w)
    if ask["type"] == "text":
        return f'the words "{ask["text"]}"'
    if ask["type"] == "digits":
        return f"{ask['n']} digits on the hand"
    if ask["type"] == "layout":
        say = {"left_of": "left of", "above": "above", "in": "in the"}
        return ", ".join(f"{a} {say[rel]} {b}" for a, rel, b in ask["rules"])
    return {"recolour": f"the marked thing turned {ask.get('now')}, its shading kept",
            "calm": "the marked thing gone, with no outline left",
            "continuous": "the gap filled like its surroundings",
            "local": "a night with its own lights, not just darker",
            "structure": "the same scene, not a new one"}.get(ask["type"], ask["type"])
