"""Fits the words to the place they are about to be typed in: a search box, a box of one line, or anywhere else, written the way the
app's preset (presets.py) says.

The app says which program and which field had the cursor when the key went down, and what was selected there. Nothing here
rewords anything: it drops a full stop, a capital or a line break where that place has no use for one, and puts the selected
text above words that open with "About this, ...".
"""
import re
import textwrap

import names
import presets
import spoken

ONE_LINE = {"AXTextField", "AXComboBox"}        # return sends or submits here, with shift or without
MOST_LINES, MOST_LETTERS = 40, 4000             # of a selection, before the rest is left out
ABOUT = re.compile(r"(?:about|regarding|quote|quoting) this(?: part| bit| line| one)?[,:.]\s+(?=\S)", re.I)


def kind(field):
    """What sort of place it is: "search", "line", or "" for anywhere with room for several lines."""
    label = f"{field.get('label', '')} {field.get('identifier', '')}".lower()
    if field.get("subrole") == "AXSearchField" or field.get("role") in ONE_LINE and re.search(r"address and search|address_and_search|\bsearch\b", label):
        return "search"
    return "line" if field.get("role") in ONE_LINE else ""


def fitted(text, field, when=None, preset=None, back=True):
    """What was heard, with its marks written, as it should be typed in this field. PRESET says which kinds of mark to write; BACK as in
    spoken.as_typed."""
    where, on = kind(field), preset or presets.pick(field.get("app"))
    typed = spoken.as_typed(text, lines=where not in ("search", "line"), when=when, hums=on["hums"], marks=on["marks"], typing=on["commands"], back=back)
    if where == "search" or not on["stop"]:
        typed = re.sub(r"(?<![.\s])(?<!\.\w)\.$", "", typed)       # not the dot of "5 p.m."
    if where == "search" and typed and names.ordinary(typed.split()[0].lower().strip(",.;:!?")) and typed.split()[0] != "I":
        typed = typed[0].lower() + typed[1:]
    return typed if where in ("search", "line") else quoting(typed, field.get("selected", ""))


def quoting(text, selected):
    """"About this, why is it slow?" with text selected: that text as a quote, then the question."""
    m = ABOUT.match(text)
    if not m or not selected.strip():
        return text
    lines = textwrap.dedent(selected[:MOST_LETTERS].strip("\n")).expandtabs(4).rstrip().splitlines()
    if len(lines) > MOST_LINES or len(selected) > MOST_LETTERS:
        lines = [*lines[:MOST_LINES], "..."]
    return "\n".join(f"> {line.rstrip()}".rstrip() for line in lines) + "\n\n" + spoken.capital(text[m.end():])
