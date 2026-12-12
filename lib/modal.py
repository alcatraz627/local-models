#!/usr/bin/env python3
"""A box over a live screen where a person types a value, picks from a list, or both.

`Box` holds what is on screen and what each key does, with no terminal, so it can be tested.
`run(box)` draws it on the terminal and returns the answer: the typed text, the picked value,
a list of picks when several may be marked, or None when the person pressed esc or ctrl-c.

It is drawn over an fzf screen from inside `transform`, so the caller redraws that screen
afterwards (fzf: `clear-screen`). The box keeps one size while open, so nothing is left behind.
"""
from __future__ import annotations

import os
import re
import signal
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path.home() / ".claude" / "scripts" / "tui"))
from tuikit import AMBER, BOLD, CYAN, DIM, GREEN, PLAIN, RED, bare, choice  # noqa: E402

WIDTH = 74        # inside the frame; narrower when the terminal is
ROWS = 8          # list rows shown at once
# One token each: an escape sequence, a lone escape, or one character.
KEYS = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1bO.|\x1b|.", re.S)
UP, DOWN = ("\x1b[A", "\x1bOA", "\x10"), ("\x1b[B", "\x1bOB", "\x0e")


def clip(text, width):
    """TEXT cut to WIDTH columns, its colour codes kept and closed."""
    if len(bare(text)) <= width:
        return text
    out, used = [], 0
    for part in re.split(r"(\x1b\[[0-9;]*m)", text):
        if part.startswith("\x1b"):
            out.append(part)
            continue
        out.append(part[:max(0, width - 1 - used)])
        used += len(part)
        if used >= width - 1:
            break
    return "".join(out) + "…" + PLAIN


class Box:
    """One question. `options` is [(value, words)]; without it the box takes typed text only."""

    def __init__(self, heading, intro=(), value="", options=None, current=(), free=False, multi=False, info=None, check=None):
        self.heading = heading
        self.intro = list(intro)
        self.text = value
        self.options = options
        self.free = free              # a name that is not in the list may be typed
        self.multi = multi
        self.info = info              # value -> lines shown under the list for the highlighted option
        self.check = check            # answer -> "" to accept it, or why not; the box stays open
        self.marked = [v for v, _ in (options or []) if v in current] if multi else []
        self.at = next((i for i, (v, _) in enumerate(options or []) if v in current), 0)
        self.error = ""
        self.rows = ROWS
        self.width = WIDTH

    # What the list shows

    def shown(self):
        """The options that match what is typed, then the typed name itself when it may be used."""
        if self.options is None:
            return []
        t = self.text.strip().lower()
        found = [(v, words) for v, words in self.options if t in v.lower() or t in bare(words).lower()]
        if self.multi:
            found += [(v, v) for v in self.marked if v not in [o for o, _ in self.options] and t in v.lower()]
        exact = any(v.lower() == t for v, _ in found)
        if self.free and t and not exact:
            found.append((self.text.strip(), f"use “{self.text.strip()}” as typed"))
        return found

    # What a key does

    def answer(self, value):
        self.error = self.check(value) if self.check else ""
        return None if self.error else ("done", value)

    def press(self, key):
        """("done", answer), ("cancel",) or None while the box stays open."""
        if key in ("\x1b", "\x03", "\x04"):
            return ("cancel",)
        found = self.shown()
        # In a fixed list there is nothing to type that needs these two letters, so they move.
        if not self.free and self.options is not None and key in ("j", "k"):
            key = DOWN[0] if key == "j" else UP[0]
        if key in UP:
            self.at = max(0, self.at - 1)
        elif key in DOWN:
            self.at = min(max(0, len(found) - 1), self.at + 1)
        elif key in ("\r", "\n"):
            if self.options is None:
                return self.answer(self.text.strip())
            if self.multi:
                return self.answer(list(self.marked))
            if found:
                return self.answer(found[min(self.at, len(found) - 1)][0])
            self.error = "nothing in the list matches"
        elif key == "\t":
            if self.multi and found:
                v = found[min(self.at, len(found) - 1)][0]
                if v in self.marked:
                    self.marked.remove(v)
                else:
                    self.marked.append(v)
                if self.text:              # a typed name is marked once, then the list comes back
                    self.text, self.at = "", 0
                else:
                    self.at = min(len(found) - 1, self.at + 1)
        elif key in ("\x7f", "\x08"):
            self.text, self.at, self.error = self.text[:-1], 0, ""
        elif key == "\x15":
            self.text, self.at, self.error = "", 0, ""
        elif len(key) == 1 and key.isprintable():
            self.text, self.at, self.error = self.text + key, 0, ""
        return None

    # What it looks like

    def body(self):
        """The lines inside the frame, and (line, column) where the cursor belongs."""
        w = self.width - 2
        out = [""] + [clip(line, w) for line in self.intro]
        if self.intro:
            out.append("")
        label = "find  " if self.options is not None else "value "
        shown = self.text[-(w - 10):]
        cursor = (len(out), len(label) + 2 + len(shown))
        out.append(f"{DIM}{label}{PLAIN}{CYAN}› {PLAIN}{shown}")
        if self.options is not None:
            found = self.shown()
            self.at = min(self.at, max(0, len(found) - 1))
            first = max(0, min(self.at - self.rows // 2, len(found) - self.rows))
            for n in range(self.rows):
                i = first + n
                if i >= len(found):
                    out.append(f"{DIM}  nothing matches{PLAIN}" if n == 0 else "")
                    continue
                value, words = found[i]
                mark = (GREEN + "● " + PLAIN if value in self.marked else "  ") if self.multi else ""
                line = f"{CYAN}▌{PLAIN} {mark}{BOLD}{words}{PLAIN}" if i == self.at else f"  {mark}{words}"
                out.append(clip(line, w))
            more = f"{self.at + 1} of {len(found)}" if len(found) > self.rows else ""
            out.append(f"{DIM}{more}{PLAIN}")
            if self.info:
                lines = self.info(found[self.at][0]) if found else []
                out += [clip(line, w) for line in (list(lines) + ["", "", ""])[:3]]
        wrapped = textwrap.wrap(self.error, w)[:2]
        out += [f"{RED}{line}{PLAIN}" for line in wrapped] + [""] * (2 - len(wrapped))
        keys = [("enter", "keep", GREEN)]
        if self.options is not None:
            keys.append(("↑↓", "move", CYAN))
        if self.multi:
            keys.append(("tab", "mark", CYAN))
        keys += [("ctrl-u", "clear", AMBER), ("esc", "cancel", AMBER)]
        out.append(choice(*keys))
        return out, cursor


class Tell:
    """Lines to read and a key to answer with. It is as big as the box before it, so it covers it whole."""

    def __init__(self, heading, lines, keys, height=0):
        self.heading, self.lines, self.keys, self.height = heading, list(lines), list(keys), height
        self.width, self.rows = WIDTH, 0

    def body(self):
        wrapped = []
        for line in self.lines:
            wrapped += textwrap.wrap(line, self.width - 2, subsequent_indent="    ") if len(bare(line)) > self.width - 2 else [line]
        out = [""] + wrapped
        out += [""] * max(1, self.height - len(out) - 1) + [choice(*self.keys)]
        return out, (len(out) - 1, 0)

    def press(self, key):
        return ("cancel",) if key in ("\x1b", "\x03", "\x04") else ("done", key)


def frame(heading, body, cols, rows, width):
    """The escape codes that draw BODY in a box in the middle of a COLS by ROWS terminal, and its top left corner."""
    top, left = max(1, (rows - len(body) - 2) // 2 + 1), max(1, (cols - width - 2) // 2 + 1)
    head = clip(heading, width - 4)
    out = ["\033[%d;%dH%s╭─ %s%s%s %s%s╮%s" % (top, left, AMBER, PLAIN + BOLD, head, PLAIN, AMBER,
                                            "─" * max(0, width - len(bare(head)) - 3), PLAIN)]
    for n, line in enumerate(body):
        pad = " " * max(0, width - len(bare(line)) - 1)
        out.append("\033[%d;%dH%s│%s %s%s%s%s│%s" % (top + n + 1, left, AMBER, PLAIN, line, PLAIN, pad, AMBER, PLAIN))
    out.append("\033[%d;%dH%s╰%s╯%s" % (top + len(body) + 1, left, AMBER, "─" * width, PLAIN))
    return "".join(out), (top, left)


def one_key_mode(fd):
    """Every key at once and unechoed, ctrl-c as a key and not a signal, and enter as it is typed."""
    import termios
    mode = termios.tcgetattr(fd)
    mode[3] &= ~(termios.ICANON | termios.ECHO | termios.ISIG | termios.IEXTEN)
    mode[6][termios.VMIN], mode[6][termios.VTIME] = 1, 0
    termios.tcsetattr(fd, termios.TCSANOW, mode)


LAST_HEIGHT = [0]     # how tall the last box was, for the one that replaces it


def run(box):
    """Show BOX on the terminal until it is answered. The answer, or None for esc, ctrl-c or no terminal."""
    import codecs
    import select
    import termios
    try:
        tty = os.open("/dev/tty", os.O_RDWR)
    except OSError:
        return None
    saved = termios.tcgetattr(tty)
    interrupted = []
    before = signal.signal(signal.SIGINT, lambda *_: interrupted.append(True))
    decode = codecs.getincrementaldecoder("utf-8")("replace").decode
    try:
        one_key_mode(tty)
        height = None
        while True:
            cols, rows = os.get_terminal_size(tty)
            box.width = min(WIDTH, cols - 4)
            # The list takes what a short terminal leaves it.
            if height is None and box.rows:
                box.rows = ROWS
                over = len(box.body()[0]) + 2 - rows
                box.rows = max(3, ROWS - max(0, over))
            body, cursor = box.body()
            height = LAST_HEIGHT[0] = len(body)
            drawn, (top, left) = frame(box.heading, body, cols, rows, box.width)
            os.write(tty, (drawn + "\033[%d;%dH\033[?25h" % (top + cursor[0] + 1, left + cursor[1] + 2)).encode())
            while True:
                if interrupted:
                    return None
                ready, _w, _x = select.select([tty], [], [], 0.05)
                if ready:
                    break
                # fzf hands the terminal back to line-at-a-time typing shortly after `transform` starts.
                if termios.tcgetattr(tty)[3] & termios.ICANON:
                    saved = termios.tcgetattr(tty)
                    one_key_mode(tty)
            chunk = os.read(tty, 1024)
            if not chunk:
                return None
            for key in KEYS.findall(decode(chunk)):
                result = box.press(key)
                if result:
                    return result[1] if result[0] == "done" else None
    finally:
        signal.signal(signal.SIGINT, before)
        termios.tcsetattr(tty, termios.TCSADRAIN, saved)
        os.close(tty)


def tell(heading, lines, keys):
    """Say something over the last box and wait for one key. "" for esc, ctrl-c or no terminal."""
    return run(Tell(heading, lines, keys, LAST_HEIGHT[0])) or ""
