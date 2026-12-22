#!/usr/bin/env python3
"""lm settings: the owner's standing choices for every lm tool, and the one place they are resolved.

A setting is a flag made permanent. Each model-running tool reads its settings from environment
variables; this file fills those variables from the settings file, so a value is picked in this
order: the flag on the call, then a variable already in the environment, then the settings file,
then the tool's own default. lib/settings.toml declares every setting once.

    settings.py list [TOOL] [--json]      every setting, its value and where it came from
    settings.py get KEY                   one value
    settings.py set KEY VALUE             change one, checked against the schema
    settings.py reset KEY|all             back to the default
    settings.py path                      the settings file
    settings.py export [TOOL]             shell assignments for the variables not already set (config.sh evals this)
    settings.py picks TOOL [-- ARGV...]   the dim line a tool prints before it runs

Python tools import this module: `settings.show_picks("agent", argv)` prints the picks line.
Everything the owner's file says is applied through the environment, so a tool needs no
settings code beyond reading its variable and printing the picks line.
"""
import json
import os
import re
import shlex
import sys

try:
    import tomllib
except ModuleNotFoundError:
    # macOS's own python3 is 3.9, without tomllib; a shell whose PATH finds it first still works,
    # because the command re-runs under Homebrew's Python (config.sh puts it first the same way).
    BREW = "/opt/homebrew/bin/python3"
    if __name__ == "__main__" and os.path.exists(BREW) and os.path.realpath(sys.executable) != os.path.realpath(BREW):
        os.execv(BREW, [BREW, *sys.argv])
    raise

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA = os.path.join(ROOT, "lib", "settings.toml")
DEFAULT_FILE = "~/.config/lm/settings.toml"
sys.path.insert(0, os.path.join(ROOT, "lib"))

TRUE_WORDS = ("true", "on", "yes", "1")
FALSE_WORDS = ("false", "off", "no", "0")
LEASE = re.compile(r"^(forever|\d+|(\d+[dhms])+)$")
DURATION = re.compile(r"^\d+[smh]?$")
TEXT = re.compile(r"^[\w.:/@+-]+$")


def settings_path():
    return os.path.expanduser(os.environ.get("LM_SETTINGS_FILE") or DEFAULT_FILE)


def load_schema():
    with open(SCHEMA, "rb") as f:
        data = tomllib.load(f)
    return data.get("setting", []), data.get("exempt", [])


def rows_by_key():
    return {r["key"]: r for r in load_schema()[0]}


def read_file(path=None):
    """The owner's file as {table: {name: value}}; a missing file is empty, and a broken one is said so and ignored."""
    path = path or settings_path()
    try:
        with open(path, "rb") as f:
            return tomllib.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, tomllib.TOMLDecodeError) as e:
        print(f"lm settings: {path} cannot be read ({e}); using the defaults", file=sys.stderr)
        return {}


def file_value(data, key):
    table, name = key.split(".", 1)
    t = data.get(table)
    return t.get(name) if isinstance(t, dict) and name in t else None


# Checking a value

def say_choices(row):
    ch = row["choices"]
    if len(ch) > 10:
        return f"one of {ch[0]} to {ch[-1]}"
    return ", ".join(ch[:-1]) + f" or {ch[-1]}" if len(ch) > 1 else ch[0]


def takes(row):
    """What a setting accepts, with its limits, in words."""
    kind = row["type"]
    if kind == "bool":
        return "on or off"
    if kind == "choice":
        return say_choices(row)
    if kind == "number":
        unit = " of seconds" if row.get("unit") == "s" else ""
        return f"a {'whole ' if row.get('whole') else ''}number{unit}, {row.get('min', 0)} or more, with no upper limit"
    if kind == "duration":
        return "a length such as 90s, 10m or 1h (no unit means seconds)"
    if kind == "lease":
        return "a time such as 90m, 2h or 1h30m, or forever"
    if kind == "key":
        return "a key or a combination, such as right-option, f6 or ctrl+option+space, or several with commas; off for none"
    if kind == "model":
        return f"a model {row['tools'][0]} can run"
    if kind == "models":
        return "model names separated by commas, or none"
    if kind == "names":
        return "names separated by commas, or none"
    return "a model's full name, such as gemma4:26b"


def validate(row, raw):
    """(value, error) for a value typed for ROW. The error names what the setting takes."""
    kind = row["type"]
    text = raw if isinstance(raw, str) else str(raw)
    text = text.strip()
    if isinstance(raw, bool):
        text = "true" if raw else "false"
    if text == to_env(row, row["default"]) and kind != "bool":
        return row["default"], None
    if kind == "choice":
        if text in row["choices"]:
            return text, None
        return None, f"{row['key']} takes {say_choices(row)}, not '{text}'"
    if kind == "bool":
        if text.lower() in TRUE_WORDS:
            return True, None
        if text.lower() in FALSE_WORDS:
            return False, None
        return None, f"{row['key']} takes true or false (on and off work too), not '{text}'"
    if kind == "number":
        try:
            n = float(text)
        except ValueError:
            return None, f"{row['key']} takes a number, not '{text}'"
        if n < row.get("min", 0) or (row.get("whole") and n != int(n)):
            return None, f"{row['key']} takes {takes(row)}, not '{text}'"
        return (int(n) if n == int(n) else n), None
    if kind == "duration":
        if DURATION.match(text):
            return text, None
        return None, f"{row['key']} takes a length like 90s, 10m or 1h, not '{text}'"
    if kind == "lease":
        if LEASE.match(text):
            return text, None
        return None, f"{row['key']} takes a time like 90m, 2h, 1h30m or 45s, or forever, not '{text}'"
    if kind == "key":
        found = []
        for one in split_keys(text):
            try:
                why = keycap().problem(one)
            except ImportError:
                return None, f"{row['key']} needs ~/.claude/scripts/tui/keycap.py, which is not on this Mac"
            if why:
                return None, f"{row['key']}: {why}"
            found.append(keycap().parse(one)["name"])
        return ", ".join(dict.fromkeys(found)), None
    if kind == "model":
        return validate_model(row, text)
    if kind == "models":
        # A comma list of model names, each checked as -m checks one; "none" means no list.
        for name in [t.strip() for t in text.split(",") if t.strip() and t.strip() != "none"]:
            _, err = validate_model(row, name)
            if err:
                return None, err
        return text, None
    if kind == "names":
        names = [t.strip() for t in text.split(",") if t.strip() and t.strip() != "none"]
        if not text.isprintable() or len(names) > 100 or any(len(n) > 60 for n in names):
            return None, f"{row['key']} takes up to 100 names of 60 letters or fewer, on one line, separated by commas"
        return ", ".join(names), None
    if TEXT.match(text):
        return text, None
    return None, f"{row['key']} takes a model name such as gemma4:26b, not '{text}'"


def split_keys(text):
    """The keys in a setting that may hold several, such as "fn, right-option". A comma is also a key, as in cmd+,"""
    return [k for k in re.split(r",\s+|,(?=\w)", text.strip()) if k] or [text]


def show_keys(text):
    """Those keys as macOS writes them: "fn or right ⌥"."""
    return " or ".join(keycap().show(k) for k in split_keys(text))


def keycap():
    """The shared names for keyboard shortcuts, and the window that asks for one."""
    folder = os.path.expanduser("~/.claude/scripts/tui")
    if folder not in sys.path:
        sys.path.append(folder)
    import keycap as module
    return module


def validate_model(row, text):
    """A model name the setting's tool can run, checked the way its -m flag checks it."""
    import models
    tool = row["tools"][0]
    try:
        models.resolve(tool, text)
    except models.Refusal as e:
        return None, f"{row['key']}: {e}"
    return text, None


def to_env(row, value):
    """A value as the environment variable carries it."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value == int(value):
        return str(int(value))
    return "" if value is None else str(value)


# Resolving a value

def applied_vars(environ):
    return set((environ.get("LM_SETTINGS_APPLIED") or "").split())


def resolve(row, data, environ=None):
    """(value, source) for ROW: env, settings or default. A flag is seen only by flag_value."""
    environ = os.environ if environ is None else environ
    raw = environ.get(row["env"])
    if raw and row["env"] not in applied_vars(environ):
        return raw, "env"
    fv = file_value(data, row["key"])
    if fv is not None:
        value, err = validate(row, fv)
        if err is None:
            return value, "settings"
    if raw:   # the file value was applied through the environment
        return raw, "settings"
    return row["default"], "default"


def flag_value(row, argv):
    """The value a flag on this command line gives ROW, or None when none of its flags is there."""
    if row.get("arg") or row["key"].startswith("models."):
        return None
    found = None
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok == "--":
            break
        name, _, inline = tok.partition("=")
        if name in row.get("flags", []):
            if row["type"] == "bool":
                found = not name.startswith("--no-")
            elif row["key"].endswith(".render"):
                found = "glow" if name == "--glow" else "raw"
            else:
                val = inline if inline else (argv[i + 1] if i + 1 < len(argv) else "")
                if val and val != "?":
                    found = val
                if not inline:
                    i += 1
        i += 1
    return found


def pick_label(row):
    if row["key"].endswith(".render"):
        return "glow"
    return row.get("label") or row["key"].split(".", 1)[1].replace("_", " ")


def pick_text(row, value):
    """One item of the picks line: the label and the value, in the owner's words."""
    import style
    if row["key"].endswith(".render"):
        return f"glow {'on' if value == 'glow' else 'off'}"
    if row["type"] == "bool":
        return f"{pick_label(row)} {'on' if value else 'off'}"
    if row["key"].endswith("timeout"):
        secs = None
        try:
            secs = float(value)
        except (TypeError, ValueError):
            m = re.fullmatch(r"(\d+)([smh]?)", str(value))
            if m:
                secs = int(m.group(1)) * {"": 1, "s": 1, "m": 60, "h": 3600}[m.group(2)]
        shown = style.duration(secs) if secs else str(value)
        return f"{style.glyph('time', color=False)} {shown}"
    return f"{pick_label(row)} {value}"


def picks(tool, argv, environ=None):
    """(row, value, source) for every setting of TOOL whose resolved value differs from its default."""
    environ = os.environ if environ is None else environ
    rows, _ = load_schema()
    data = read_file()
    out = []
    for row in rows:
        if tool not in row["tools"] or row.get("arg") or row["key"].startswith("models."):
            continue
        fv = flag_value(row, argv)
        if fv is not None:
            value, source = fv, "flag"
            checked, err = validate(row, fv) if row["type"] not in ("model", "models") else (fv, None)
            value = checked if err is None else fv
        else:
            value, source = resolve(row, data, environ)
        if source != "default" and to_env(row, value) != to_env(row, row["default"]):
            out.append((row, value, source))
    return out


def picks_line(tool, argv, environ=None):
    """The dim line a tool prints before it runs, or "" when nothing differs from the defaults."""
    import style
    items = picks(tool, argv, environ)
    if not items:
        return ""
    text = " · ".join(f"{pick_text(row, value)} ({source})" for row, value, source in items)
    return f"{style.DIM}{text}{style.RESET}" if style.use_color(sys.stderr) else text


def show_picks(tool, argv, environ=None):
    """Print the picks line on stderr when a person or an opted-in caller is watching. Never on stdout, never in machine mode."""
    environ = os.environ if environ is None else environ
    if environ.get("LM_PICKS_SHOWN") or environ.get("LM_QUIET"):
        return
    if {"--json", "--stream-json", "--quiet"} & set(argv):
        return
    try:
        watching = sys.stderr.isatty() or bool(environ.get("LM_PROGRESS"))
    except (AttributeError, ValueError):
        watching = False
    if not watching:
        return
    line = picks_line(tool, argv, environ)
    if line:
        print(line, file=sys.stderr, flush=True)
    if environ is os.environ:
        os.environ["LM_PICKS_SHOWN"] = "1"   # a tool this one starts does not say it again


# Applying the file to the environment

def export_lines(tool=None, environ=None):
    """Shell lines that set each variable the file gives a value to and the environment has not set."""
    environ = os.environ if environ is None else environ
    rows, _ = load_schema()
    data = read_file()
    lines, applied = [], applied_vars(environ)
    for row in rows:
        if tool and tool not in row["tools"]:
            continue
        fv = file_value(data, row["key"])
        if fv is None:
            continue
        value, err = validate(row, fv)
        if err:
            print(f"lm settings: {settings_path()} gives {err}; ignored", file=sys.stderr)
            continue
        if environ.get(row["env"]) and row["env"] not in applied:
            continue   # something other than the file set it, and that wins
        lines.append(f"export {row['env']}={shlex.quote(to_env(row, value))}")
        applied.add(row["env"])
    if lines:
        lines.append(f"export LM_SETTINGS_APPLIED={shlex.quote(' '.join(sorted(applied)))}")
    return lines


# Writing the file

def toml_value(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    return json.dumps(v, ensure_ascii=False)


def write_file(data, path=None):
    """Write DATA as the settings file: a short header, then one table per tool in schema order."""
    path = path or settings_path()
    order = []
    for r in load_schema()[0]:
        t = r["key"].split(".", 1)[0]
        if t not in order:
            order.append(t)
    order += [t for t in data if t not in order]
    lines = ["# The owner's lm settings. `lm settings set KEY VALUE` writes this file and rewrites it whole,",
             "# so comments here are not kept. `lm settings list` shows every key; `lm settings -h` explains them.", ""]
    for t in order:
        kv = data.get(t)
        if not isinstance(kv, dict) or not kv:
            continue
        lines.append(f"[{t}]")
        lines += [f"{k} = {toml_value(v)}" for k, v in kv.items()]
        lines.append("")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    os.replace(tmp, path)


# The commands

def usage_error(msg):
    print(f"lm settings: {msg}", file=sys.stderr)
    return 2


def unknown_key(key, rows):
    import difflib
    near = difflib.get_close_matches(key, list(rows), n=3, cutoff=0.5)
    hint = f" Did you mean {', '.join(near)}?" if near else ""
    return usage_error(f"no setting called '{key}'.{hint} Settings: {', '.join(rows)}")


def table(rows, data, environ):
    out = []
    for r in rows:
        value, source = resolve(r, data, environ)
        out.append({"key": r["key"], "title": r.get("label") or r["key"].split(".", 1)[1].replace("_", " "), "value": to_env(r, value), "default": to_env(r, r["default"]), "source": source,
                    "type": r["type"], "tools": r["tools"], "flags": r.get("flags", []) + ([r["arg"]] if r.get("arg") else []),
                    "env": r["env"], "says": r["says"], **{k: r[k] for k in ("choices", "presets") if r.get(k)}})
    return out


def cmd_list(args):
    as_json = "--json" in args
    words = [a for a in args if a != "--json"]
    rows = load_schema()[0]
    if words:
        rows = [r for r in rows if r["key"].split(".", 1)[0] == words[0] or words[0] in r["tools"]]
        if not rows:
            return usage_error(f"nothing to list for '{words[0]}'; the tools are {', '.join(sorted({r['tools'][0] for r in load_schema()[0]}))}")
    data = read_file()
    tab = table(rows, data, os.environ)
    if as_json:
        print(json.dumps(tab))
        return 0
    import style
    on = style.use_color(sys.stdout)
    kw = max(len(t["key"]) for t in tab)
    vw = max(max(len(t["value"] or "-") for t in tab), 8)
    last = None
    for t in tab:
        group = t["key"].split(".", 1)[0]
        if last is not None and group != last:
            print()
        last = group
        value = t["value"] or "-"
        line = f"  {t['key']:<{kw}}  {value:<{vw}}  {t['source']:<8}  {t['says']}"
        if t["source"] == "default" and on:
            line = f"{style.DIM}{line}{style.RESET}"
        print(line)
    print(f"\n{style.DIM if on else ''}settings file: {style.home(settings_path())}{style.RESET if on else ''}")
    return 0


def cmd_get(args):
    if len(args) != 1:
        return usage_error("get takes one key: lm settings get q.effort")
    rows = rows_by_key()
    if args[0] not in rows:
        return unknown_key(args[0], rows)
    value, _ = resolve(rows[args[0]], read_file(), os.environ)
    print(to_env(rows[args[0]], value))
    return 0


def cmd_set(args):
    """Save one value. With --json the answer is the setting as `list --json` shows it, and what is left to do."""
    as_json = "--json" in args
    args = [a for a in args if a != "--json"]
    if len(args) != 2:
        return usage_error('set takes a key and a value: lm settings set q.effort high')
    key, raw = args
    rows = rows_by_key()
    if key not in rows:
        return unknown_key(key, rows)
    value, err = validate(rows[key], raw)
    if err:
        return usage_error(err)
    if rows[key]["type"] in ("model", "models", "text") and not keep_model(rows[key], to_env(rows[key], value)):
        print("nothing changed", file=sys.stderr)
        return 1
    data = read_file()
    table_name, name = key.split(".", 1)
    data.setdefault(table_name, {})[name] = value
    write_file(data)
    left = apply_service([key])
    if as_json:
        print(json.dumps({"ok": True, **table([rows[key]], read_file(), os.environ)[0], "to_do": left}))
    else:
        print(f"{key} = {to_env(rows[key], value) or '(default)'}")
        say_left(left)
    env = rows[key]["env"]
    if os.environ.get(env) and env not in applied_vars(os.environ):
        print(f"{env} is set in this environment and wins over the file until it is unset", file=sys.stderr)
    return 0


def keep_model(row, name):
    """Say where NAME comes from. A name that will not run is asked about on a terminal; a pipe
    gets the warning and the value is saved, as before."""
    if not name or name == to_env(row, row["default"]):
        return True
    import modelinfo
    got = modelinfo.check(row, name)
    for line in modelinfo.text_lines(got):
        print(f"  {line}", file=sys.stderr)
    if got["verdict"] == "ok":
        return True
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        print(f"lm settings: warning: '{name}' will not run as things are; saved anyway", file=sys.stderr)
        return True
    from cache import confirm
    return confirm(f"'{name}' will not run as things are. Save it anyway?")


def apply_service(keys):
    """A setting that steers something running takes effect now, not at the next hourly check.
    Returns what the person still has to do, as lines; the caller shows them where they will be read."""
    if any(k.startswith("hear.auto") for k in keys):
        import subprocess
        subprocess.run(["bash", os.path.join(ROOT, "bin", "warm"), "auto"])
    if {"hear.key", "hear.after", "hear.dock"} & set(keys):
        sys.path.insert(0, os.path.join(ROOT, "dictation"))
        import dictate
        try:
            dictate.apply()
        except dictate.DictateError as e:
            return [f"saved, but {e.plain}"] + ([f"fix: {e.remedy}"] if e.remedy else [])
        return [f"to do: {line}" for line in dictate.settled()["needs"]]
    return []


def say_left(lines):
    for line in lines:
        print(f"  {line}", file=sys.stderr)


def cmd_reset(args):
    if len(args) != 1:
        return usage_error("reset takes a key or all: lm settings reset q.effort")
    data = read_file()
    if args[0] == "all":
        write_file({})
        print("every setting is back to its default")
        say_left(apply_service(["hear.auto", "hear.key"]))
        return 0
    rows = rows_by_key()
    if args[0] not in rows:
        return unknown_key(args[0], rows)
    table_name, name = args[0].split(".", 1)
    if isinstance(data.get(table_name), dict):
        data[table_name].pop(name, None)
    write_file(data)
    say_left(apply_service([args[0]]))
    print(f"{args[0]} is back to its default ({to_env(rows[args[0]], rows[args[0]]['default']) or 'unset'})")
    return 0


def cmd_export(args):
    for line in export_lines(args[0] if args else None):
        print(line)
    return 0


def cmd_picks(args):
    if not args:
        return usage_error("picks takes a tool: settings.py picks q -- ARGV")
    tool, rest = args[0], args[1:]
    if rest[:1] == ["--"]:
        rest = rest[1:]
    show_picks(tool, rest)
    return 0


def usage():
    from helpfmt import Screen, color_on
    sc = Screen(color=color_on(), show_all="--all" in sys.argv, cmd_all="lm settings -h --all")
    sc.title("lm settings", "your standing choices for every lm tool: models, effort, limits, rendering")
    sc.section("USAGE")
    sc.row("usage", "lm settings", "a screen; enter edits a setting in a box (the list, when piped)")
    sc.row("usage", "lm settings list [TOOL]", "every setting and its source, or one tool's: q, agent")
    sc.row("usage", "lm settings get KEY", "one value")
    sc.row("usage", "lm settings set KEY VALUE", "change one; a value the setting does not take is refused")
    sc.row("usage", "lm settings reset KEY|all", "back to the built-in default")
    sc.row("usage", "lm settings path", "the file your values live in")
    sc.row("usage", "lm settings export [TOOL]", "shell assignments for settings not set in the environment", hidden=True)
    sc.row("usage", "lm settings picks TOOL [-- ARGV]", "the dim line a tool prints before it runs", hidden=True)
    sc.section("EXAMPLES")
    sc.row("example", "lm settings set q.render glow", "q prints its answers through glow")
    sc.row("example", "lm settings set models.big gemma4:26b", "the big model, with where it is")
    sc.row("example", "lm settings set q.max_ctx 40000", "q reads more of a long document")
    sc.row("example", "lm settings set agent.web on", "lm agent may search the web on every run")
    sc.row("example", "lm settings set gemini.model gemini-4-neon", "the stronger Gemini by default")
    sc.row("example", "lm settings list agent", "what lm agent will do, and why")
    sc.row("example", "lm settings reset all", "forget every choice")
    sc.section("OPTIONS")
    sc.row("option", "--json", "list: one JSON array with value, default, source, flags and variable")
    sc.section("NOTES")
    sc.note("In the box: type to narrow a model list or to give your own name; tab marks several; esc cancels.")
    sc.note("A model that is not on this Mac is looked up at ollama.com or huggingface.co, and asked about first.")
    sc.note("Every setting has a flag that wins for one call, and an environment variable that wins over the file.")
    sc.note("The file is ~/.config/lm/settings.toml; LM_SETTINGS_FILE in config.sh points elsewhere. Keys and flags: lm settings list.")
    sc.note("Before a model runs, the tool prints one gray line naming each value that differs from the default.", hidden=True)
    return "\n".join(sc.render())


COMMANDS = {"list": cmd_list, "get": cmd_get, "set": cmd_set, "reset": cmd_reset, "path": lambda a: print(settings_path()) or 0,
            "export": cmd_export, "picks": cmd_picks}


def main(argv):
    if any(a in ("-h", "--help") for a in argv):
        print(usage())
        return 0
    argv = [a for a in argv if a != "--all"]
    if not argv:
        if sys.stdin.isatty() and sys.stdout.isatty():   # a person at a terminal gets the screen; a pipe gets the list
            screen = os.path.join(ROOT, "lib", "settings-form")
            os.execv(screen, [screen, "@all"])
        return cmd_list([])
    cmd, rest = argv[0], argv[1:]
    if cmd not in COMMANDS:
        if cmd.startswith("-"):
            return usage_error(f"unknown flag '{cmd}' (lm settings -h)")
        return usage_error(f"unknown command '{cmd}': list, get, set, reset, path (lm settings -h)")
    return COMMANDS[cmd](rest)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
