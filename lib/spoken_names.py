#!/usr/bin/env python3
"""Writes what was said to a Claude session the way it would be typed.

"Run slash adversarial review" becomes "Run /adversarial-review": the words after "slash" are matched
against the skills installed on this Mac and Claude Code's own commands. "ipc equals csync" becomes
"ipc=csync" and "dash dash force" becomes "--force". Anything else is left exactly as it was heard.
"""
import difflib
import re
from pathlib import Path

import hear_pair

SKILLS = Path.home() / ".claude" / "skills"
# Commands Claude Code has of its own, which no folder lists.
BUILT_IN = ("add-dir agents btw clear code-review compact config context copy cost export fast fewer-permission-prompts goal help hooks init loop login "
            "mcp memory model output-style permissions plugin rename resume rewind schedule security-review ship simplify skills status statusline "
            "steward tasks theme usage vim").split()
MOST_WORDS = 5
SOUNDS_LIKE = 0.86      # "sceptical review" is skeptical-review; "slash the page" is not a command
# Words that lead into a command. After any other word, "home slash page" is just a slash.
LEAD = set("run use do the a an with invoke call type then and please try start to or skill command say like also via for named called now just first load "
           "launch it again slash by through your my our this that is was".split())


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
        if name := by.get("".join(clean[:n])):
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


def as_typed(text, names=None):
    """The words, with commands, flags and ipc names written as they are typed."""
    names = commands() if names is None else names
    out, at = [], 0
    for m in re.finditer(r"(?<![\w/.~-])(?:(?:forward[ -])?slash\b[,.]?\s+|/\s?)(?=\w)", text, re.I):
        if m.start() < at:
            continue
        before = re.search(r"([\w']+)([^\w']*)$", text[:m.start()])
        joined = before and not re.search(r"[^\s]", before[2]) and before[1].lower() not in LEAD
        rest = [(w.group(), m.end() + w.end()) for w in re.finditer(r"\S+", text[m.end():])][:MOST_WORDS]
        if before and before[1].lower() == "back" or not (got := match([w for w, _ in rest], names)) or joined and got[1] == 1:
            continue
        name, n = got
        tail = re.search(r"[^\w]*$", rest[n - 1][0]).group()
        out.append(text[at:m.start()] + "/" + name + tail)
        at = rest[n - 1][1]
    text = "".join(out) + text[at:]
    text = re.sub(r"\bipc (?:equals|equal to|is equal to) (\w[\w-]*)", lambda m: f"ipc={m[1].lower()}", text, flags=re.I)
    return re.sub(r"(?<!\w)(?:dash|hyphen)[ -](?:dash|hyphen)[ -](\w[\w-]*)", lambda m: f"--{m[1].lower()}", text, flags=re.I)
