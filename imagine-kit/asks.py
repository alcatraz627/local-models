"""Read a request for the parts of it a measurement can check.

A person writes "five red circles on white" or 'a sign that reads "OPEN"'. This
finds the number and colour of things asked for, and the exact words asked to
appear, using plain rules and no model, so it reads every request the same way
whichever engine drew the picture.

    read(prompt, mode) -> [check, ...]   each check is a dict checks.run() accepts

It finds nothing rather than guess: a number in front of a part of a whole
("five fingers", "four wheels") or of a layout word ("two rows") is not a count
of separate things, so it is left alone.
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
lips petals leaves wheels windows doors buttons
wings horns spots stripes dots layers sides corners edges rows columns lines words letters steps times
minutes hours days years seconds percent degrees inches feet meters metres colours colors shades tones
""".split())
PLURAL_IRREGULAR = {"people", "children", "men", "women", "mice", "geese", "sheep", "fish", "deer"}


def number(word):
    word = word.lower()
    if word.isdigit():
        return int(word)
    return NUMBERS.get(word)


def counts(prompt):
    """[(n, colour or None, noun)] for each "N [adjectives] things" in the request."""
    found = []
    words = re.findall(r"[A-Za-z]+|\d+", prompt)
    for i, w in enumerate(words):
        n = number(w)
        if n is None or n < 2 or n > 40:
            continue
        if i > 0 and words[i - 1].lower() in ("of", "by", "x"):
            continue                     # "two rows of four", "3 by 4": the second number is not a count
        colour = None
        for nxt in words[i + 1:i + 5]:
            low = nxt.lower()
            if low in COLOURS and colour is None:
                colour = COLOURS[low]
                continue
            if low in NOT_SEPARATE:
                break
            if low in PLURAL_IRREGULAR or (low.endswith("s") and not low.endswith("ss") and len(low) > 3):
                found.append((n, colour, low))
                break
            if not low.isalpha() or number(low) is not None:
                break
    return found


def quoted(prompt):
    """The words inside quotation marks, in order: double quotes, curly quotes, or single quotes used as quotes."""
    parts = re.findall(r'"([^"]{1,80})"|“([^”]{1,80})”|(?<![A-Za-z])\'([^\']{1,80})\'(?![A-Za-z])', prompt)
    return [next(g for g in groups if g) for groups in parts]


def read(prompt, mode="gen"):
    """The checks this request asks for, as dicts checks.run() accepts.

    A count is read only for a new picture: in a rework the source already holds
    things, so a number in the instruction does not say how many the result has.
    """
    asks = []
    if mode != "edit":
        for n, colour, noun in counts(prompt):
            ask = {"type": "count", "n": n, "noun": noun}
            if colour:
                ask["color"] = colour
            asks.append(ask)
    text = quoted(prompt)
    if text:
        asks.append({"type": "text", "text": " ".join(text)})
    return asks


def describe(ask):
    """The request part a check stands for, in a person's words."""
    if ask["type"] == "count":
        return f"{ask['n']} {ask.get('color', '') + ' ' if ask.get('color') else ''}{ask['noun']}"
    if ask["type"] == "text":
        return f'the words "{ask["text"]}"'
    return ask["type"]
