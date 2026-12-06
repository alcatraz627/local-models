#!/usr/bin/env python3
"""The one renderer for every lm help screen, so a reader who has learned one screen can read them all.

A screen is a title, then sections of rows (USAGE, EXAMPLES, OPTIONS, NOTES). Rows are laid out in
columns sized from the longest label in each section and never wrap; a row that does not fit stacks
(label on one line, description indented under it). The rules are in docs/help-guidelines.md and are
checked by probe/fixtures/help-contract.py.

Python tools import Screen. Shell tools (bin/_lib.sh) collect rows and pipe them to this file:
    helpfmt.py render [--color] [--all] [--cmd "q -h --all"]    rows on stdin, one per line:
        T<TAB>name<TAB>summary        the title
        S<TAB>NAME                    a section heading
        C|O|E<TAB>label<TAB>desc<TAB>hidden     a usage, option or example row (hidden is 1 or 0)
        N<TAB>text<TAB><TAB>hidden    a note
Standard library only.
"""
import os
import re
import shutil
import sys
import unicodedata

STACK_BELOW = 100       # narrower terminals stack rows that do not fit
NOTE_MAX = 100          # notes wrap here even on a wider terminal, so they stay readable
MIN_DESC = 30           # a label column never leaves less than this for its description
INDENT = 2
GAP = 2                 # spaces between a label and its description
STACK_INDENT = 6

# Colours follow docs/help-guidelines.md. Shell tools get the same codes from bin/_lib.sh.
BOLD, CYAN, GREEN, YELLOW, DIM, RESET = "\033[1m", "\033[36m", "\033[32m", "\033[1;33m", "\033[2m", "\033[0m"


def dwidth(text):
    """How many terminal columns a string takes: wide characters count two, combining marks none."""
    n = 0
    for ch in text:
        if unicodedata.combining(ch):
            continue
        n += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return n


def term_width(env=None):
    """The width help is laid out for: COLUMNS, else the terminal, else 100."""
    env = os.environ if env is None else env
    try:
        cols = int(env.get("COLUMNS", ""))
        if cols > 0:
            return cols
    except ValueError:
        pass
    try:
        return shutil.get_terminal_size((100, 24)).columns if os.isatty(1) else 100
    except (OSError, ValueError):
        return 100


def color_on(stream=None):
    """Colour belongs on this stream when it is a terminal, or LM_FORCE_COLOR asks, unless NO_COLOR or TERM=dumb."""
    stream = stream or sys.stdout
    if os.environ.get("NO_COLOR") or os.environ.get("TERM") == "dumb":
        return False
    if os.environ.get("LM_FORCE_COLOR"):
        return True
    try:
        return stream.isatty()
    except (AttributeError, ValueError):
        return False


def wrap(text, avail):
    """Break text into lines of at most avail columns, at word boundaries."""
    lines, line = [], ""
    for word in text.split():
        if line and dwidth(line) + 1 + dwidth(word) > avail:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}" if line else word
    lines.append(line)
    return lines


class Screen:
    """One help screen: add a title, sections, rows and notes, then render() it."""

    def __init__(self, color=False, width=None, show_all=False, cmd_all=""):
        self.color = color
        self.width = width or term_width()
        self.show_all = show_all
        self.cmd_all = cmd_all
        self.title_ = None
        self.items = []          # ("S", name) | ("row", kind, label, desc) | ("N", text)
        self.hidden = {}         # section -> hidden row count (short screen only)
        self.hidden_order = []
        self.section_ = ""
        self.pending = None      # heading waiting for its first visible row

    def c(self, code, text):
        return f"{code}{text}{RESET}" if self.color and text else text

    def title(self, name, summary):
        self.title_ = (name, summary)

    def section(self, name):
        self.section_ = name
        self.items.append(("S", name))

    def _count_hidden(self):
        if self.section_ not in self.hidden:
            self.hidden[self.section_] = 0
            self.hidden_order.append(self.section_)
        self.hidden[self.section_] += 1

    def row(self, kind, label, desc="", hidden=False):
        """kind is usage, option or example; a hidden row shows only under --all."""
        if hidden and not self.show_all:
            self._count_hidden()
            return
        self.items.append(("row", kind, label, desc))

    def note(self, text, hidden=False):
        if hidden and not self.show_all:
            self._count_hidden()
            return
        self.items.append(("N", text))

    # layout

    def _row_lines(self, rows, label_w):
        """Lay out one section's rows: aligned when they fit, stacked when they do not."""
        out = []
        w = self.width
        for kind, label, desc in rows:
            shown = ("$ " + label) if kind == "example" else label
            comment = ("# " + desc) if kind == "example" and desc else desc
            fits = (comment == "" or (dwidth(shown) <= label_w and
                                      INDENT + label_w + GAP + dwidth(comment) <= w))
            if kind == "example":
                head = self.c(DIM, "$") + " " + label
            else:
                head = self.c(CYAN if kind == "usage" else GREEN, label)
            body = lambda t: self.c(DIM, t)
            if fits:
                pad = " " * (label_w - dwidth(shown) + GAP) if comment else ""
                out.append(" " * INDENT + head + pad + (body(comment) if comment else ""))
            else:
                out.append(" " * INDENT + head)
                for line in wrap(comment, max(20, w - STACK_INDENT)):
                    out.append(" " * STACK_INDENT + body(line))
        return out

    def render(self):
        out = []
        w = self.width
        if self.title_:
            name, summary = self.title_
            head = self.c(BOLD + CYAN, name)
            if not summary:
                out.append(head)
            elif dwidth(name) + 3 + dwidth(summary) <= w:
                out.append(head + " " + self.c(DIM, "\u00b7 " + summary))
            else:
                # a narrow terminal: the summary continues under itself, never past the edge
                hang = " " * (dwidth(name) + 3)
                lines = wrap(summary, max(20, w - dwidth(name) - 3))
                out.append(head + " " + self.c(DIM, "\u00b7 " + lines[0]))
                out += [hang + self.c(DIM, line) for line in lines[1:]]
        cap = max(16, w - INDENT - GAP - MIN_DESC)
        section, rows, notes = None, [], []

        def flush():
            nonlocal rows, notes
            if section is None:
                return
            if not rows and not notes:
                return
            out.append("")
            out.append(self.c(YELLOW, section))
            if rows:
                widest = max(dwidth(("$ " + r[1]) if r[0] == "example" else r[1]) for r in rows)
                out.extend(self._row_lines(rows, min(widest, cap)))
            for i, text in enumerate(notes):
                if i or rows:
                    out.append("")
                for line in wrap(text, min(w, NOTE_MAX) - INDENT):
                    out.append(" " * INDENT + self.c(DIM, line))
            rows, notes = [], []

        for item in self.items:
            if item[0] == "S":
                flush()
                section = item[1]
            elif item[0] == "row":
                rows.append(item[1:])
            else:
                notes.append(item[1])
        flush()
        total = sum(self.hidden.values())
        if total and self.cmd_all:
            parts = []
            for i, name in enumerate(self.hidden_order):
                n = self.hidden[name]
                if i == 0:
                    parts.append(f"{n} more row{'s' if n != 1 else ''} in {name}")
                else:
                    parts.append(f"{n} in {name}")
            out.append("")
            lead = dwidth(self.cmd_all) + 3
            lines = wrap(", ".join(parts), max(20, w - INDENT - lead))
            out.append(" " * INDENT + self.c(DIM, f"{self.cmd_all}   {lines[0]}"))
            out += [" " * (INDENT + lead) + self.c(DIM, line) for line in lines[1:]]
        return out


def render_stdin(argv, stdin=None):
    """The shell protocol: records on stdin, a rendered screen on stdout."""
    stdin = stdin or sys.stdin
    color = "--color" in argv
    show_all = "--all" in argv
    cmd = argv[argv.index("--cmd") + 1] if "--cmd" in argv else ""
    scr = Screen(color=color, show_all=show_all, cmd_all=cmd)
    kinds = {"C": "usage", "O": "option", "E": "example"}
    for raw in stdin.read().split("\n"):
        if not raw:
            continue
        f = raw.split("\t")
        tag = f[0]
        if tag == "T":
            scr.title(f[1], f[2] if len(f) > 2 else "")
        elif tag == "S":
            scr.section(f[1])
        elif tag in kinds:
            scr.row(kinds[tag], f[1], f[2] if len(f) > 2 else "", hidden=len(f) > 3 and f[3] == "1")
        elif tag == "N":
            scr.note(f[1], hidden=len(f) > 3 and f[3] == "1")
    sys.stdout.write("\n".join(scr.render()) + "\n")
    return 0


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "render":
        sys.exit(render_stdin(sys.argv[2:]))
    print("usage: helpfmt.py render [--color] [--all] [--cmd TEXT] < records", file=sys.stderr)
    sys.exit(2)
