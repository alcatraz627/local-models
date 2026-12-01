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


def read(prompt, mode="new"):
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
    for phrase in quoted(prompt, mode):
        asks.append({"type": "text", "text": phrase, "extra": 99})
    return asks


def describe(ask):
    """The request part a check stands for, in a person's words."""
    if ask["type"] == "count":
        return f"{ask['n']} {ask['color']} {ask['noun']}"
    if ask["type"] == "text":
        return f'the words "{ask["text"]}"'
    return ask["type"]
