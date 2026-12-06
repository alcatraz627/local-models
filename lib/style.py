#!/usr/bin/env python3
"""The one place lm's terminal look is defined: the glyph for each kind of field, and a colour per model family.

Every lm tool that prints a header, footer or status line takes its glyphs and colours from here,
so a symbol means the same thing everywhere and changes in one place. Python tools import it;
shell tools call `style.py model ID WHERE` or `style.py glyph NAME` and print the result.

Colour is on only when the stream is a terminal, NO_COLOR is unset and TERM is not dumb.
Glyphs fall back to plain ASCII when the locale is not UTF-8 or LM_ASCII=1.
The table the owner reads is docs/terminal-style.md; a contract test keeps the two in step.
"""
import locale
import os
import re
import sys

# meaning -> (glyph, ascii fallback). Keys are what a tool asks for; docs/terminal-style.md lists them.
GLYPHS = {
    "warm": ("●", "*"),
    "cold": ("○", "o"),
    "external": ("☁", "^"),
    "read-only": ("⊘", "RO"),
    "edit": ("✎", "RW"),
    "time": ("⏱", "T"),
    "tools": ("⚒", "+"),
    "folder": ("▸", ">"),
    "run": ("#", "#"),
    "check": ("✓", "v"),
    "web": ("⌁", "w"),
}

# family -> (256-colour code for the family part and its glyph, lighter shade for the variant).
FAMILIES = {
    "gemini": (69, 111),
    "gpt": (41, 120),
    "qwen": (141, 183),
    "gemma": (37, 80),
    "llama": (208, 215),
    "deepseek": (39, 117),
    "mistral": (202, 209),
    "other": (250, 246),
}
FAMILY_RE = re.compile(r"^(" + "|".join(f for f in FAMILIES if f != "other") + r")(.*)$", re.I)

DIM, BOLD, RESET = "\033[2m", "\033[1m", "\033[0m"


def use_color(stream=None):
    """Whether colour codes belong on this stream."""
    stream = stream or sys.stderr
    if os.environ.get("NO_COLOR") or os.environ.get("TERM") == "dumb":
        return False
    if os.environ.get("LM_FORCE_COLOR"):
        return True
    try:
        return stream.isatty()
    except (AttributeError, ValueError):
        return False


def ascii_only():
    """Whether glyphs must fall back to ASCII: asked for, or the locale cannot show them."""
    if os.environ.get("LM_ASCII"):
        return True
    # The first of these that is set decides the locale, as in the C library.
    for key in ("LC_ALL", "LC_CTYPE", "LANG"):
        value = os.environ.get(key, "").upper()
        if value:
            return "UTF-8" not in value and "UTF8" not in value
    return "utf" not in (locale.getpreferredencoding(False) or "").lower()


def glyph(name, color=None, stream=None):
    """The symbol for a field, dimmer than the text beside it so the text reads first."""
    g = GLYPHS[name][1 if ascii_only() else 0]
    on = use_color(stream) if color is None else color
    return f"{DIM}{g}{RESET}" if on else g


def split_model(model_id):
    """A model id cut into its family and the variant after it: gemini-4-hydrogen -> gemini, -4-hydrogen."""
    bare = model_id.split("/", 1)[-1]
    m = FAMILY_RE.match(bare)
    if not m:
        return "other", bare, ""
    return m.group(1).lower(), m.group(1), m.group(2)


def model(model_id, where, color=None, stream=None):
    """The model's name led by where it runs (warm, cold or external), coloured by its family.

    The glyph and the family part share the family's colour; the variant takes a lighter shade
    of the same hue. A cold local model's glyph is dimmed, since it still has to load.
    """
    fam, head, tail = split_model(model_id)
    g = GLYPHS[where][1 if ascii_only() else 0]
    on = use_color(stream) if color is None else color
    if not on:
        return f"{g} {head}{tail}"
    base, light = FAMILIES[fam]
    gstyle = DIM if where == "cold" else ""
    return (f"{gstyle}\033[38;5;{base}m{g}{RESET} {BOLD}\033[38;5;{base}m{head}{RESET}"
            f"\033[38;5;{light}m{tail}{RESET}")


def main(argv):
    if len(argv) >= 3 and argv[0] == "model":
        print(model(argv[1], argv[2], stream=sys.stdout))
    elif len(argv) >= 2 and argv[0] == "glyph":
        print(glyph(argv[1], stream=sys.stdout))
    elif argv and argv[0] == "table":
        for k, (g, a) in GLYPHS.items():
            print(f"{k}\t{g}\t{a}")
    else:
        print("usage: style.py model ID warm|cold|external · glyph NAME · table", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
