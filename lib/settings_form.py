#!/usr/bin/env python3
"""The -i form: a screen that edits an lm tool's settings before the call, and `lm settings` itself.

A person on a terminal sees each setting of the tool with the value the call would use and where
that value came from, changes any of them, and then runs the call with the changes passed as flags,
saves them as standing settings, or leaves. Nothing is written until a save is confirmed.

The screen is lib/settings-form (fzf); this file holds every step it asks, one word per step, so each
runs without a terminal. State lives in the folder named by LM_FORM_STATE for the life of one form.

    init TOOL [--] ARGV...     start a form for TOOL (or @all for lm settings) over the call's arguments
    rows | header | keys | detail KEY | values KEY | kind KEY
    try KEY VALUE | undo KEY | discard | save --confirmed | flow STEP [KEY] | finish OUTFILE | argv

Python tools call `run_form(tool, argv)`; shell tools call lm_form in bin/_lib.sh.
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))
sys.path.insert(0, str(Path.home() / ".claude" / "scripts" / "tui"))
import settings  # noqa: E402
from tuikit import AMBER, CYAN, DIM, GREEN, PLAIN  # noqa: E402
from tuikit import choice, dialog, legend, notice, section, title  # noqa: E402

SCREEN = ROOT / "lib" / "settings-form"
ALL = "@all"
HEADING = "group:"
PRESS = "press a key"    # the row that opens the key window, not a value
W = 46   # the width the preview pane is drawn to; a 100-column terminal gives it about 48
# How a tool is named on the command line, for the line the form shows under COMMAND.
CMD = {"q": "lm q", "see": "lm see", "review": "lm review", "gemini": "lm gemini", "gpt": "lm gpt",
       "agent": "lm agent run", "opencode": "lm opencode"}
# A subcommand word the new flags go after, for tools whose flags follow it.
LEAD = {"gemini": {"ask", "digest", "ingest", "ingest-repo"}, "opencode": {"run", "mini"}}
# First words that are not a call to a model, so there is nothing to edit.
NO_FORM = {"q": {"history", "show", "intents", "models", "on", "off", "status", "restart", "again", "check", "help"},
           "see": {"history", "show", "more", "open", "note", "reshoot", "diff", "count", "odd"},
           "review": {"history", "show"}, "gpt": {"history", "show", "models"},
           "gemini": {"history", "show", "watch", "models", "research"}, "opencode": set(), "agent": set()}
# Flags that mean the same as a row's own, and what they stand for.
ALIAS_FLAGS = {"q.model": {"--big": False, "--code": False}, "see.model": {"--mlx": True}}
ALIAS_VALUE = {"q.model": {"--big": "big", "--code": "code"}}
GROUP_NAMES = {"models": "model classes", "q": "q", "see": "see", "review": "review", "warm": "warm", "gemini": "lm gemini",
               "gpt": "lm gpt", "agent": "lm agent", "opencode": "lm opencode", "hear": "lm hear"}


# Where the state lives

def state_dir():
    d = os.environ.get("LM_FORM_STATE")
    if not d:
        sys.exit("settings form: no state folder (LM_FORM_STATE); start it through lib/settings-form")
    return Path(d)


def read_json(name, default):
    try:
        return json.loads((state_dir() / name).read_text())
    except (OSError, ValueError):
        return default


def write_whole(name, value):
    d = state_dir()
    d.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(d))
    with os.fdopen(fd, "w") as f:
        json.dump(value, f)
    os.replace(tmp, d / name)


def session():
    return read_json("session.json", {})


def row_defs(tool):
    """The settings the form shows: a tool's own flags, or every setting for lm settings."""
    rows = settings.load_schema()[0]
    if tool == ALL:
        return rows
    return [r for r in rows if tool in r["tools"] and not r.get("arg") and not r["key"].startswith("models.")]


def by_key():
    return {r["key"]: r for r in row_defs(session()["tool"])}


# Splitting a call into the part the form reads and the part it keeps

def split_call(argv):
    """(arguments without -i, whether -i was there). A -i after -- is part of the prompt."""
    out, seen, rest = [], False, False
    for a in argv:
        if a == "--":
            rest = True
        if a == "-i" and not rest:
            seen = True
            continue
        out.append(a)
    return out, seen


def base_of(row, argv, data, environ):
    """(value as the environment carries it, source) the call would use with no edits."""
    key = row["key"]
    fv = settings.flag_value(row, argv)
    if fv is None:
        for tok in argv:
            if tok == "--":
                break
            if tok in ALIAS_VALUE.get(key, {}):
                fv = ALIAS_VALUE[key][tok]
    if fv is not None:
        value = fv
        if row["type"] != "model":
            checked, err = settings.validate(row, fv)
            value = fv if err else checked
        return settings.to_env(row, value), "flag"
    value, source = settings.resolve(row, data, environ)
    return settings.to_env(row, value), source


def init(tool, argv):
    argv, _ = split_call(argv)
    first = next((a for a in argv if not a.startswith("-")), "")
    if tool != ALL and argv and argv[0] in NO_FORM.get(tool, ()):
        print(f"{CMD.get(tool, 'lm ' + tool)} -i has no form for '{argv[0]}'; it does not run a model", file=sys.stderr)
        return 2
    del first
    data = settings.read_file()
    base = {}
    for r in row_defs(tool):
        base[r["key"]] = list(base_of(r, argv if tool != ALL else [], data, os.environ))
    write_whole("session.json", {"tool": tool, "argv": argv, "base": base})
    write_whole("draft.json", {})
    write_whole("saved.json", {})
    write_whole("result.json", {})
    return 0


# What the rows show

def draft():
    return read_json("draft.json", {})


def saved_now():
    return read_json("saved.json", {})


def current(key):
    d = draft()
    return d[key] if key in d else session()["base"][key][0]


def edited(key):
    return key in draft()


def pending(key):
    """Edited and not yet written to the settings file."""
    return edited(key) and saved_now().get(key) != draft().get(key)


def changed_keys():
    return [k for k in by_key() if edited(k)]


def show(row, s):
    if row["type"] == "bool":
        return "on" if s == "true" else "off"
    return s if s != "" else "not set"


def label(row):
    return row.get("label") or row["key"].split(".", 1)[1].replace("_", " ")


def marker(key):
    if edited(key):
        return (GREEN + "saved" if not pending(key) else AMBER + "edited") + PLAIN
    return DIM + session()["base"][key][1] + PLAIN


def group_of(row):
    return row["key"].split(".", 1)[0]


def rows():
    out, last = [], None
    all_mode = session()["tool"] == ALL
    for r in row_defs(session()["tool"]):
        if all_mode and group_of(r) != last:
            last = group_of(r)
            out.append("%s%s\t%s%s%s" % (HEADING, last, DIM, GROUP_NAMES.get(last, last).upper(), PLAIN))
        k = r["key"]
        out.append("%s\t  %s%-14s%s %-18s %s" % (k, CYAN, label(r), PLAIN, show(r, current(k)), marker(k)))
    return out


def tool_name():
    t = session()["tool"]
    return "lm settings" if t == ALL else CMD.get(t, "lm " + t)


def header():
    n = len(changed_keys())
    p = sum(1 for k in changed_keys() if pending(k))
    if session()["tool"] == ALL:
        return "%d change%s, not saved." % (p, "" if p == 1 else "s") if p else "Nothing to save."
    if not n:
        return "%s: no changes, r runs it as typed." % tool_name()
    s = "%s: %d change%s" % (tool_name(), n, "" if n == 1 else "s")
    return s + (", %d not saved." % p if p else ", all saved.")


def keys():
    if session()["tool"] == ALL:
        return legend([[("enter", "change", CYAN), ("u", "put back", AMBER), ("x", "drop all", AMBER)],
                       [("s", "save", GREEN), ("esc", "leave", CYAN)]], words_width=9)
    return legend([[("enter", "change", CYAN), ("u", "put back", AMBER), ("x", "drop all", AMBER)],
                   [("r", "run", GREEN), ("s", "save", GREEN), ("esc", "leave", CYAN)]], words_width=9)


def kind(key):
    t = by_key()[key]["type"]
    return "toggle" if t == "bool" else "pick" if t in ("choice", "model", "key") else "multi" if t == "models" else "text"


def detail(key):
    """The right-hand pane: the same three lines for every setting, then the sections in the same order."""
    if key.startswith(HEADING):
        g = key[len(HEADING):]
        return title(GROUP_NAMES.get(g, g).upper(), W) + ["%-16s %s" % (label(r), show(r, current(r["key"]))) for r in row_defs(session()["tool"]) if group_of(r) == g]
    r = by_key()[key]
    base_value, source = session()["base"][key]
    now = current(key)
    out = title(r["key"], W) + [
        "value     %s" % show(r, now),
        "%swas       %s (%s)%s" % (AMBER if edited(key) else DIM, show(r, base_value), source, PLAIN),
        "%sdefault   %s%s" % (DIM, show(r, settings.to_env(r, r["default"])), PLAIN)]
    out += section("what it does", W) + textwrap.wrap(r["says"], W)
    out += section("it takes", W) + textwrap.wrap(settings.takes(r), W)
    flags = r.get("flags", [])
    out += section("on the call", W) + ["%s%s%s" % (CYAN, "  ".join(flags) or "no flag", PLAIN), "%s%s%s" % (DIM, r["env"], PLAIN)]
    if session()["tool"] != ALL:
        out += section("the command", W) + [CYAN + line + PLAIN for line in textwrap.wrap(command_line(), W, subsequent_indent="  ", break_long_words=False)]
    elif r["key"].startswith("models."):
        out += section("note", W) + textwrap.wrap("a tier word is defined here; q -m big uses this model", W)
    return out


def options(key):
    """[(value, words)] for a setting picked from a list: its choices, or the models its tool runs."""
    r = by_key()[key]
    if r["type"] == "choice":
        return [(c, c) for c in r["choices"]]
    if r["type"] == "key":
        names = settings.keycap()
        return ([("off", "off")] + [(k, "%-12s %s%s%s" % (names.show(k), DIM, k, PLAIN)) for k in r["presets"]]
                + [(PRESS, "press another key …")])
    if r["type"] not in ("model", "models", "text"):
        return []
    import models
    try:
        cfg = models.config()
        found = models.names_for(r["tools"][0], cfg)
    except Exception:
        return []
    out, seen = [], set()
    for m in found:
        # models.* holds a model's own name; a tool's -m also takes the short one.
        name = m["name"] if key.startswith("models.") else models.label(m)
        if name in seen or (key.startswith("models.") and m["kind"] not in ("local", "vision", "image")):
            continue
        seen.add(name)
        if m["short"] == name:
            extra = m["name"]
        else:
            extra = "the %s class now" % m["tier"] if m["tier"] else m.get("note", "")
        out.append((name, "%-24s %s%s%s" % (name, DIM, extra, PLAIN)))
    if r["type"] == "models":
        out.append(("none", "%-24s %sno helpers%s" % ("none", DIM, PLAIN)))
    if key == "see.model" and "auto" not in seen:
        out.insert(0, ("auto", "%-24s %ssee picks the MLX model%s" % ("auto", DIM, PLAIN)))
    return out


def values(key):
    """The list as `value<TAB>words` lines, the current one marked."""
    on = set(current(key).split(",")) if by_key()[key]["type"] == "models" else {current(key)}
    return ["%s\t%s  %s" % (v, GREEN + "●" + PLAIN if v in on else " ", words) for v, words in options(key)]


def make_box(key):
    """The box that edits KEY, filled in: what it does, what it takes, and its list when it has one."""
    import modal
    r = by_key()[key]
    now = current(key)
    default = show(r, settings.to_env(r, r["default"]))
    intro = textwrap.wrap(r["says"], 68) + [DIM + line + PLAIN for line in textwrap.wrap("takes " + settings.takes(r), 68)]
    intro.append("%snow %s · default %s%s" % (DIM, show(r, now), default, PLAIN))

    def check(answer):
        # A tool's model name is judged after the box closes, where there is room to say why.
        if r["type"] in ("model", "models") or answer in ("", PRESS):
            return ""
        return settings.validate(r, answer)[1] or ""

    picks = options(key)
    if not picks:
        return modal.Box(r["key"], intro, check=check)
    if r["type"] == "choice":
        return modal.Box(r["key"], intro, options=picks, current=[now])
    if r["type"] == "key":
        return modal.Box(r["key"], intro, options=picks, current=[now], free=True, check=check)
    import modelinfo
    import models
    cfg, have = models.config(), modelinfo.on_disk()

    def info(name):
        if name == "none":
            return []
        got = modelinfo.check(r, name, cfg=cfg, remote=False, have=have)
        return [DIM + line + PLAIN for line in modelinfo.text_lines(got)]

    multi = r["type"] == "models"
    return modal.Box(r["key"], intro, options=picks, current=now.split(",") if multi else [now],
                     free=True, multi=multi, info=info, check=check)


def status_line(words):
    """One line at the foot of the screen while something slow runs."""
    try:
        with open("/dev/tty", "w") as tty:
            tty.write("\033[%d;1H\033[2K%s" % (os.get_terminal_size(tty.fileno()).lines, words))
    except OSError:
        pass


def keep(key, name):
    """Keep a model name. One that was typed, or will not run, is shown with where it comes from and asked about."""
    import modelinfo
    r = by_key()[key]
    listed = [v for v, _ in options(key)]
    typed = any(n not in listed for n in name.split(",") if n != "none")
    got = modelinfo.check(r, name, remote=False)
    if typed or got["verdict"] != "ok":
        import modal
        status_line("checking %s …" % name)
        got = modelinfo.check(r, name)
        lines = modelinfo.text_lines(got)
        if got["verdict"] == "refuse":
            modal.tell("%s does not take this" % key, lines, [("any key", "back", CYAN)])
            return
        heading = "Keep %s?" % name if got["verdict"] == "ok" else "This will not run yet. Keep it?"
        if modal.tell(heading, lines, [("y", "keep", GREEN), ("n", "no", CYAN)]) not in ("y", "Y"):
            return
    problem = try_value(key, name)
    if problem:
        notice("Not kept", textwrap.wrap(problem, 66))


def edit(key):
    """Ask for a new value in a box over the screen. esc leaves the setting as it was."""
    import modal
    r = by_key()[key]
    answer = modal.run(make_box(key))
    if isinstance(answer, list):
        if not answer and current(key) in ("", "none"):
            return
        answer = ",".join(a for a in answer if a != "none") or "none"
    if answer is None or answer == "":
        return
    if answer == PRESS:
        status_line("press the key in the window that opens")
        try:
            answer = settings.keycap().capture(r["key"])
        except settings.keycap().BadKey as e:
            return notice("No key chosen", textwrap.wrap(str(e), 66))
        if answer is None:
            return
        problem = try_value(key, answer)
        if problem:
            notice("Not kept", textwrap.wrap(problem, 66))
        return
    if r["type"] in ("model", "models", "text"):
        keep(key, answer)
    else:
        try_value(key, answer)


def try_value(key, raw):
    if key not in by_key():
        return f"no setting called {key}"
    r = by_key()[key]
    value, err = settings.validate(r, raw)
    if err:
        return err
    s = settings.to_env(r, value)
    d = draft()
    if s == session()["base"][key][0]:
        d.pop(key, None)
    else:
        d[key] = s
    write_whole("draft.json", d)
    return ""


def toggle(key):
    return try_value(key, "false" if current(key) == "true" else "true")


def undo(key):
    d = draft()
    d.pop(key, None)
    write_whole("draft.json", d)


def discard():
    write_whole("draft.json", {})


def change_lines(only_pending=True):
    out = []
    for k, r in by_key().items():
        if edited(k) and (pending(k) or not only_pending):
            out.append("%s: %s, was %s" % (k, show(r, current(k)), show(r, session()["base"][k][0])))
    return out


def save():
    """Write every edited setting that is not yet written. A value equal to the default removes the key."""
    data = settings.read_file()
    done = saved_now()
    for k, r in by_key().items():
        if not pending(k):
            continue
        t, name = k.split(".", 1)
        value, err = settings.validate(r, draft()[k])
        if err:
            continue
        if settings.to_env(r, value) == settings.to_env(r, r["default"]):
            if isinstance(data.get(t), dict):
                data[t].pop(name, None)
        else:
            data.setdefault(t, {})[name] = value
        done[k] = draft()[k]
    settings.write_file(data)
    changed = [k for k, v in done.items() if v != saved_now().get(k)]
    if "hear.key" in changed:
        status_line("starting the dictation key …")
    left = settings.apply_service(changed)
    write_whole("saved.json", done)
    if left:
        notice("Saved. One more step", [line for words in left for line in textwrap.wrap(words, 66)])


# The call

def strip_flags(args, names):
    """ARGS without the flags in NAMES (a dict of flag to whether it takes a value) and their values."""
    out, i = [], 0
    while i < len(args):
        name, eq, _ = args[i].partition("=")
        if name in names:
            i += 1 if (eq or not names[name]) else 2
            continue
        out.append(args[i])
        i += 1
    return out


def flag_for(r, s):
    """The flag words that give row R the value S for one call, or [] when no flag says it."""
    flags = r.get("flags", [])
    if r["key"].endswith(".render"):
        return ["--glow"] if s == "glow" else ["--no-glow"]
    if r["type"] == "bool":
        want = [f for f in flags if f.startswith("--no-") != (s == "true")]
        return want[:1]
    if s == "":
        return []
    long = next((f for f in flags if f.startswith("--")), flags[0] if flags else "")
    return [long, s] if long else []


def build_argv(tool, argv, edits, rows_by_key):
    """The call with each edited setting's flag in place of the ones typed. EDITS is {key: value as text}."""
    rest = list(argv)
    head = []
    if tool in LEAD and rest and rest[0] in LEAD[tool]:
        head, rest = rest[:1], rest[1:]
    cut = rest.index("--") if "--" in rest else len(rest)
    before, after = rest[:cut], rest[cut:]
    new = []
    for key, s in edits.items():
        r = rows_by_key[key]
        valued = r["type"] != "bool" and not key.endswith(".render")
        names = {f: valued for f in r.get("flags", [])}
        names.update(ALIAS_FLAGS.get(key, {}))
        before = strip_flags(before, names)
        new += flag_for(r, s)
    return head + new + before + after


def final_argv():
    s = session()
    edits = {k: draft()[k] for k in by_key() if k in draft()}
    return build_argv(s["tool"], s["argv"], edits, by_key())


def command_line():
    return CMD.get(session()["tool"], "lm") + " " + shlex.join(final_argv())


# The questions

def flow(step, key=""):
    """One question the screen asks. Answers with what the screen does next: refresh, redraw or abort."""
    all_mode = session()["tool"] == ALL
    if step == "enter":
        if key.startswith(HEADING):
            return ""
        if kind(key) == "toggle":
            toggle(key)
            return "refresh"
        edit(key)
        return "refresh"
    if step == "run":
        if all_mode:
            return "redraw"
        write_whole("result.json", {"action": "run"})
        return "abort"
    if step == "save":
        lines = change_lines()
        if not lines:
            notice("Nothing to save", ["No setting differs from what is saved."])
        elif dialog("Save these settings?", lines, choice(("y", "save", GREEN), ("n", "not yet", CYAN))) in ("y", "Y"):
            save()
        return "refresh"
    if step == "discard":
        lines = change_lines(only_pending=False)
        if lines and dialog("Drop these changes?", lines, choice(("y", "drop them", AMBER), ("n", "keep them", CYAN))) in ("y", "Y"):
            discard()
        return "refresh"
    if step == "quit":
        lines = change_lines()
        if not lines:
            return "abort"
        if all_mode:
            pressed = dialog("Leave with changes not saved?", lines,
                             choice(("y", "save and leave", GREEN), ("n", "leave without saving", AMBER), ("esc", "stay", CYAN)))
            if pressed in ("y", "Y"):
                save()
                return "abort"
            return "abort" if pressed in ("n", "N") else "redraw"
        pressed = dialog("Leave without running?", lines, choice(("y", "leave", AMBER), ("esc", "stay", CYAN)))
        return "abort" if pressed in ("y", "Y") else "redraw"
    return "redraw"


def finish(out_file):
    """After the screen closes: write the call's arguments, NUL-separated, when the person chose to run. Exit 0 then, else 1."""
    if read_json("result.json", {}).get("action") != "run":
        return 1
    Path(out_file).write_bytes(b"".join(a.encode() + b"\0" for a in final_argv()))
    return 0


# Asking from a program

def run_form(tool, argv):
    """Open the form over ARGV. Returns the call's new arguments, or exits when the person leaves or there is no terminal."""
    with tempfile.NamedTemporaryFile(delete=False) as f:
        out = f.name
    try:
        rc = subprocess.call([str(SCREEN), tool, "--out", out, "--"] + list(argv))
        if rc == 0:
            return [a.decode() for a in Path(out).read_bytes().split(b"\0") if a != b""] if Path(out).stat().st_size else []
        if rc == 1:
            print(f"{DIM if sys.stderr.isatty() else ''}(left without running){PLAIN if sys.stderr.isatty() else ''}", file=sys.stderr)
            sys.exit(0)
        sys.exit(rc)
    finally:
        try:
            os.unlink(out)
        except OSError:
            pass


def main(argv):
    word, rest = (argv[0] if argv else ""), argv[1:]
    if word == "init" and rest:
        return init(rest[0], rest[1:] if rest[1:2] != ["--"] else rest[2:])
    lists = {"rows": rows, "header": lambda: [header()], "keys": lambda: [keys()],
             "command": lambda: [command_line()]}
    if word in lists:
        print("\n".join(lists[word]()))
        return 0
    if word in ("detail", "values", "kind") and rest:
        print("\n".join({"detail": detail, "values": values, "kind": lambda k: [kind(k)]}[word](" ".join(rest))))
        return 0
    if word == "flow" and rest:
        print(flow(rest[0], " ".join(rest[1:])))
        return 0
    if word == "try" and len(rest) >= 2:
        problem = try_value(rest[0], " ".join(rest[1:]))
        if problem:
            print(problem, file=sys.stderr)
            return 1
        return 0
    if word == "undo" and rest:
        undo(rest[0])
        return 0
    if word == "discard":
        discard()
        return 0
    if word == "save":
        # This writes the owner's settings file, so it runs only when the person has just said yes in the box.
        if rest != ["--confirmed"]:
            print("save needs a yes from you first", file=sys.stderr)
            return 3
        save()
        return 0
    if word == "finish" and rest:
        return finish(rest[0])
    if word == "argv":
        sys.stdout.write("\n".join(final_argv()) + "\n")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
