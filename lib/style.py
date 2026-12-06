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
# Both shades sit in the mid-tones so they read on a dark and a light terminal; the variant is the
# same hue, less saturated, so the family part stands out first.
FAMILIES = {
    "gemini": (33, 67),
    "gpt": (34, 71),
    "qwen": (135, 97),
    "gemma": (37, 66),
    "llama": (208, 137),
    "deepseek": (39, 68),
    "mistral": (202, 131),
    "other": (245, 242),
}
# Where a local model stands: loaded and ready, or still to load. 256-colour codes.
STATE = {"warm": 40, "cold": 178}   # 40, not 34: 34 is the gpt family green
# A family name followed by a letter is another name (gptq is not gpt).
FAMILY_RE = re.compile(r"^(" + "|".join(f for f in FAMILIES if f != "other") + r")(?![a-z])(.*)$", re.I)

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
    if os.environ.get("LM_ASCII", "") not in ("", "0"):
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


def duration(secs):
    """A length of time as a person reads it: 45s, 10m, 1h30m, 5.7s under a minute when fractional."""
    secs = float(secs or 0)
    if secs < 1:
        return f"{int(round(secs * 1000))}ms"
    if round(secs, 1) < 60:
        return f"{secs:.1f}s" if round(secs, 1) != int(secs) else f"{int(secs)}s"
    m, s = divmod(int(round(secs)), 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h}h{m:02d}m" if m else f"{h}h"
    return f"{m}m{s:02d}s" if s else f"{m}m"


def home(path):
    """A path with the home folder written as ~, shorter to read."""
    h = os.path.expanduser("~")
    return "~" + path[len(h):] if path == h or path.startswith(h + os.sep) else path


def split_model(model_id):
    """A model id cut into its family and the variant after it: gemini-4-hydrogen -> gemini, -4-hydrogen."""
    bare = model_id.split("/", 1)[-1]
    m = FAMILY_RE.match(bare)
    if not m:
        return "other", bare, ""
    return m.group(1).lower(), m.group(1), m.group(2)


def model(model_id, where, color=None, stream=None):
    """The model's name led by where it runs (warm, cold or external), coloured by its family.

    The family part takes the family's colour and the variant a muted shade of the same hue.
    A local model's glyph is green when loaded and yellow when it still has to load; a cloud
    model's glyph shares its family colour.
    """
    fam, head, tail = split_model(model_id)
    g = GLYPHS[where][1 if ascii_only() else 0]
    on = use_color(stream) if color is None else color
    if not on:
        return f"{g} {head}{tail}"
    base, light = FAMILIES[fam]
    # A local model's glyph says its state at a glance (owner: green for warm, yellow for cold);
    # a cloud model's glyph takes its family colour, like its name.
    gcode = STATE.get(where, base)
    return (f"\033[38;5;{gcode}m{g}{RESET} {BOLD}\033[38;5;{base}m{head}{RESET}"
            f"\033[38;5;{light}m{tail}{RESET}")


def main(argv):
    if len(argv) >= 3 and argv[0] == "model":
        print(model(argv[1], argv[2], stream=sys.stdout))
    elif len(argv) >= 2 and argv[0] == "glyph":
        print(glyph(argv[1], color=False if "--plain" in argv else None, stream=sys.stdout))
    elif len(argv) >= 2 and argv[0] == "duration":
        print(duration(argv[1]))
    elif argv and argv[0] == "table":
        for k, (g, a) in GLYPHS.items():
            print(f"{k}\t{g}\t{a}")
    else:
        print("usage: style.py model ID warm|cold|external · glyph NAME [--plain] · duration SECS · table",
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
