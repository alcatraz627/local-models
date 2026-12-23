#!/usr/bin/env python3
"""Checks that every lm help screen follows docs/help-guidelines.md.

Renders each tool's -h and -h --all through its real entry point at 100 columns (and once at 80 to
prove narrow terminals stack rows instead of wrapping them), then fails on: a wrapped row, a section
out of order, a note over two lines, a parsed flag or subcommand that is not on the screen, an
example that does not parse, a hidden row printed outside its section, an em-dash, jargon, or a
colour outside the table. Model-free: help paths load nothing.

The flags and subcommands each tool accepts are read from its source (case arms in the bash
parsers, argv handling and argparse in the Python tools), so a new flag with no help row fails here.

    python3 probe/fixtures/help-contract.py            run the checks
    python3 probe/fixtures/help-contract.py --parsed   print what was parsed from each source
"""
import os
import re
import shlex
import subprocess
import sys
import tomllib
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LM = os.path.join(ROOT, "bin", "lm")
BIN = lambda n: os.path.join(ROOT, "bin", n)  # noqa: E731
ANSI = re.compile(r"\033\[[0-9;]*m")
SECTION_ORDER = ["USAGE", "EXAMPLES", "OPTIONS", "NOTES"]
JARGON = [r"\bMoE\b", r"\benvelope\b", r"\bTier W\b", r"\bpins?\b", r"\bpinned\b", r"\bpinning\b"]
ALLOWED_SGR = {"0", "1", "2", "32", "33", "36", "1;33", "1;36"}
GLOBAL_SKIP = {"-h", "--help", "--all", "--", "-"}   # --all is the help toggle itself; -- ends flags

FAILS = []


def fail(screen, msg):
    FAILS.append(f"{screen}: {msg}")


def dwidth(s):
    return sum(0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


_CACHE = {}


def run(argv, cols=100, color=False, extra_env=None):
    """Run a help command and return (exit code, stdout, stderr); the same call is run once."""
    key = (tuple(argv), cols, color, tuple(sorted((extra_env or {}).items())))
    if key in _CACHE:
        return _CACHE[key]
    env = dict(os.environ)
    env.update({"COLUMNS": str(cols), "LANG": "en_US.UTF-8", "TERM": "xterm-256color", "LM_HINTS": "0"})
    env.pop("NO_COLOR", None)
    env.pop("LM_FORCE_COLOR", None)
    if color:
        env["LM_FORCE_COLOR"] = "1"
    env.update(extra_env or {})
    p = subprocess.run(argv, cwd=ROOT, env=env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    _CACHE[key] = (p.returncode, p.stdout, p.stderr)
    return _CACHE[key]


def prefetch(calls):
    """Start every help command the checks will need, several at a time, so run() finds them done."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda c: run(c[0], **c[1]), calls))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


# One entry per screen. cmd is the command as typed (the title names it); argv is the real entry
# point. files are the sources of the parser; func narrows a bash source to the named functions.
# extra lists flags a parser accepts where the extractor cannot see them (each is checked to
# appear in the source, so the list cannot rot). skip lists tokens that are not for a person to
# type, each with its reason. subs are subcommands, also checked to appear in the source.
def spec(cmd, argv, files, subs=(), extra=(), skip=None, func=(), title=None, auto=True, passthrough=False):
    return dict(cmd=cmd, argv=argv, files=list(files), subs=list(subs), extra=list(extra), skip=dict(skip or {}),
                func=list(func), title=title or cmd, auto=auto, passthrough=passthrough)


def lmv(verb, files=("bin/lm",), func=(), **kw):
    """A verb that bin/lm answers itself: only the functions named in func are read for flags; the rest are listed as extras."""
    return spec(f"lm {verb}", [LM, verb], files, func=func, auto=bool(func), **kw)


SCREENS = [
    spec("lm", [LM], ["bin/lm"], extra=["--json"], func=["@dispatch"]),
    lmv("more"),
    lmv("how", files=["lib/verbs.py"], extra=["--json", "--go", "--no-model"], skip={"--color": "passed by the lm wrapper"}),
    lmv("help"), lmv("ask"), lmv("cmd"), lmv("read"), lmv("diff"), lmv("doc"),
    lmv("again", files=["bin/q"], extra=["--big", "--code", "--web"], func=["again_run"]),
    lmv("find", func=["lm_find"]),
    lmv("fast", subs=["off"]),
    lmv("status", extra=["--json"]),
    lmv("models", extra=["--json", "--for", "--names", "--describe"]),
    lmv("doctor", extra=["--json"]),
    lmv("timeline", func=["lm_timeline"]),
    lmv("last", func=["lm_last"]),
    lmv("examples"),
    lmv("capabilities", files=["lib/verbs.py"], extra=["--json"]),
    spec("q", [BIN("q")], ["bin/q"], subs="on off status restart again check history show intents models help".split(), extra=["-i"],
         skip={"--dir": "belongs to lm research, which q --research hands the call to",
               "--tool": "belongs to lm research, which q --research hands the call to",
               "-V": "the version probe inside a regex for q check, not a flag of q"}),
    spec("q", [LM, "q"], ["bin/q"], title="q", extra=["-i"], skip={"--dir": "research's", "--tool": "research's",
                                                       "-V": "the version probe inside a regex for q check"}),
    spec("see", [BIN("see")], ["bin/see", "lib/see-page.py", "lib/see-video.py"], subs="history show paste latest more open note reshoot diff count odd page video".split(), extra=["-i"]),
    spec("see", [LM, "see"], ["bin/see"], title="see", extra=["-i"]),
    spec("warm", [BIN("warm")], ["bin/warm"], subs="on off status restart".split(), extra=["--json"]),
    spec("warm", [LM, "warm"], ["bin/warm"], title="warm"),
    spec("review", [BIN("review")], ["bin/review"], subs=["history", "show"], extra=["-i"]),
    spec("review", [LM, "review"], ["bin/review"], title="review", extra=["-i"]),
    spec("lm imagine", [LM, "imagine"], ["bin/imagine"], subs="history show star prune gallery critique redo vary refine".split()),
    spec("lm hear", [LM, "hear"], ["lib/hear.py", "bin/hear", "dictation/hear_desk.py", "dictation/hear_form.py", "dictation/names.py", "dictation/follow.py", "lib/hear_times.py"], subs="desk form times names follow marked call intent check live history show again browse".split(),
         skip={"--__feed": "a test hook, hidden from argparse help", "--__feed-speed": "a test hook, hidden from argparse help",
               "--state": "the live screen hands this to the listener; not typed", "--if-called": "the dictation key's own flag, hidden from argparse help",
               "--look-up": "names runs this by itself, hidden from argparse help", "--restore": "the dictation app hands this over, hidden from argparse help", "--unknown": "the dictation app hands this over, hidden from argparse help", "--field": "the dictation key's own flag, hidden from argparse help",
               "--project": "an argument to Frontdesk's desk", "--verb": "an argument to Frontdesk's desk", "--draft": "an argument to Frontdesk's desk"}),
    spec("lm probe", [LM, "probe"], ["bin/probe"]),
    spec("lm fleet", [LM, "fleet"], ["lib/fleet", "lib/fleet-review.py"], subs=["sample", "verdict", "audit"]),
    spec("lm index", [LM, "index"], ["lib/repo-index"], subs=["find", "status"]),
    spec("lm gemini", [LM, "gemini"], ["lib/gemini"], subs="history show watch models ingest ingest-repo ask digest research".split(), extra=["-i"],
         skip={"--tool": "research's flag, passed on by lm gemini research"}),
    spec("lm research", [LM, "research"], ["lib/research"], skip={"-C": "git's flag, not lm research's"}),
    spec("lm gpt", [LM, "gpt"], ["lib/gpt"], subs=["history", "show", "models"], extra=["-i"]),
    spec("lm ui-verify", [LM, "ui-verify"], ["lib/ui-verify"]),
    spec("lm rag", [LM, "rag"], ["lib/rag"], subs=["index", "ask", "search", "status"]),
    spec("lm bench", [LM, "bench"], ["scripts/bench.py"], skip={"-l": "time's flag, not lm bench's"}),
    spec("lm opencode", [LM, "opencode"], ["bin/lm"], extra=["-m", "--model", "--gcc", "-i"], auto=False),
    spec("lm agent", [LM, "agent"], ["lib/agent"], subs=["run", "answer", "stop", "ps"], extra=["--brief", "-i"],
         skip={"--write": "refused: write mode is not built, so it is not offered",
               "--no-config": "an argument to ripgrep, not to lm agent",
               "--hidden": "an argument to ripgrep, not to lm agent",
               "--files": "an argument to ripgrep, not to lm agent",
               "--glob": "an argument to ripgrep, not to lm agent",
               "--stdio": "an argument to opencode, not to lm agent",
               "--port": "an argument to opencode, not to lm agent",
               "--standalone": "an argument to opencode, not to lm agent"}),
    spec("lm rc", [LM, "rc"], ["lib/rc.py"], subs=["status", "start", "stop"]),
    spec("lm propose", [LM, "propose"], ["lib/propose.py"]),
    spec("lm cache", [LM, "cache"], ["lib/cache.py"], subs=["list", "clear"],
         skip={"-c": "an argument to bash, not to lm cache"}),
    spec("lm guard", [LM, "guard"], ["lib/guard.py"], subs="log show scan check block allow forget list update".split(),
         skip={"--tool": "typed by lm's own launchers, not by a person", "--model": "typed by lm's own launchers",
               "--desktop": "typed by lm's own launchers", "-nP": "an argument to lsof", "-Fcp": "an argument to lsof",
               "-p": "an argument to sandbox-exec"}),
    spec("lm browse", [LM, "browse"], ["lib/browse.py"], subs=["tags", "sources"],
         skip={"-c": "an argument to bash, not to lm browse"}),
    spec("lm download", [LM, "download"], ["lib/download.py"], subs=["list", "search", "start", "pause", "resume", "stop", "clear"],
         skip={"-c": "an argument to bash, not to lm download", "-p": "an argument to ps",
               "-o": "an argument to ps", "-axo": "an argument to ps"}),
    spec("lm eval", [LM, "eval"], ["lib/evals.py"], subs=["status", "start", "pause", "resume", "show", "report"],
         skip={"-axo": "an argument to ps", "-o": "an argument to ps and curl", "-p": "an argument to ps", "-f": "an argument to pgrep", "-c": "the ending of a yardstick run's name",
               "-i": "an argument to caffeinate", "-m": "an argument to curl", "-s": "an argument to curl"}),
    spec("lm settings", [LM, "settings"], ["lib/settings.py"], subs=["list", "get", "set", "reset", "path", "export", "picks"],
         skip={f: "a flag of the tool whose picks line lm settings works out, not of lm settings itself"
               for f in ("--glow", "--no-", "--quiet", "--stream-json")}),
    spec("lm studio", [LM, "studio"], ["imagine-kit/kit.py"],
         subs="app gen again refine rework check fix workspace improve history judge models download recipe doctor servers server examples".split(),
         extra=["--version", "-V"]),
    spec("lm net", [LM, "net"], ["lib/lmnet.py"],
         subs="status serve devices approve off on manage unmanage forget servers add remove ping read diff log".split(),
         skip={f: "passed on to the studio on the serving side, not lm net's" for f in
               ("--from", "--loose", "--model", "--seed", "--tool", "--size", "--steps", "--style")}
         | {f: "passed on to q on the serving side, not lm net's" for f in
            ("--no-settings", "--no-route", "--stream-json", "--system", "--timeout", "-m", "--direct", "--effort", "--messages",
             "--no-fallback-local", "--no-fallthrough")}),
]

# Screens that are pages, not tools: they print without -h and need not have every section.
PAGES = [("lm more", [LM, "more"]), ("lm help", [LM, "help"]), ("lm examples", [LM, "examples"]),
         ("lm --capabilities", [LM, "--capabilities"]), ("q intents", [BIN("q"), "intents"])]


def parse_flags_bash(text):
    alt = r"(?:-{1,2}[A-Za-z][\w-]*|[\w-]+)"
    arm = re.compile(r"(?:^[ \t]*|;;[ \t]*|\bin[ \t]+|\|[ \t]*)(" + alt + r"(?:\|" + alt + r")*)\)", re.M)
    out = set()
    for m in arm.finditer(text):
        out.update(w for w in m.group(1).split("|") if re.match(r"^-{1,2}[A-Za-z]", w))
    return out


def parse_flags_python(text):
    lit = re.compile(r"""["'](-{1,2}[A-Za-z][\w-]*)["']""")
    out = set()
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        if re.search(r"==|\bin\b|startswith|add_argument|argv|\bargs\b", line):
            out.update(m.group(1) for m in lit.finditer(line))
    return out


def function_body(text, name):
    if name == "@dispatch":
        # only the arms of the top-level case, not the nested ones inside a verb's block
        body = text.split('case "$verb" in', 1)[1]
        return "\n".join(ln for ln in body.splitlines() if re.match(r"^  \S", ln))
    m = re.search(r"^" + re.escape(name) + r"\(\) \{\n(.*?)^\}", text, re.M | re.S)
    return m.group(1) if m else ""


def is_python(rel, text):
    return rel.endswith(".py") or text.startswith("#!/usr/bin/env python")


def parsed_flags(sp):
    """Every flag the sources accept; also checks that each hand-listed extra still appears in them."""
    found, sources = set(), ""
    for rel in sp["files"]:
        text = read(rel)
        sources += text
        if sp["func"]:
            body = "".join(function_body(text, f) for f in sp["func"])
        else:
            body = text
        if sp["auto"]:
            found |= parse_flags_python(body) if is_python(rel, text) else parse_flags_bash(body)
    for f in sp["extra"]:
        if f not in sources:
            fail(sp["cmd"], f"the contract lists {f} as parsed, but it is gone from {sp['files']}")
    found |= set(sp["extra"])
    return {f for f in found if f not in GLOBAL_SKIP and f not in sp["skip"]}


def dispatch_subs():
    """The verbs bin/lm dispatches to, read from its top-level case."""
    body = function_body(read("bin/lm"), "@dispatch")
    out = set()
    for line in body.splitlines():
        m = re.match(r"^  ([^\s()]+)\)", line)
        if m:
            out |= {w for w in m.group(1).split("|") if w and not w.startswith("-") and w not in ("*", "''")}
    return out - {"version", "capabilities"}


# parse a screen

def parse(text):
    """Split a plain help screen into its title, sections (name -> lines) and closing line."""
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    title = lines[0] if lines else ""
    sections, order, cur, closing = {}, [], None, None
    for ln in lines[1:]:
        if re.fullmatch(r"[A-Z]{2,}", ln):
            cur = ln
            order.append(cur)
            sections[cur] = []
        elif cur is not None:
            sections[cur].append(ln)
    if order:
        tail = sections[order[-1]]
        for i, ln in enumerate(tail):
            if re.match(r"^  \S.* --all {3}\d+ more rows? in \w+", ln):
                closing = ln
                del tail[max(0, i - 1):]
                break
    return title, order, sections, closing


def rows_of(name, body):
    """The rows of a section as (label, desc) pairs; for NOTES, the paragraphs (lists of lines)."""
    if name == "NOTES":
        paras, cur = [], []
        for ln in body:
            if ln.strip():
                cur.append(ln)
            elif cur:
                paras.append(cur)
                cur = []
        if cur:
            paras.append(cur)
        return paras
    out = []
    for ln in body:
        if not ln.strip():
            continue
        if ln.startswith("    "):
            continue   # the description of a stacked row; check_plain reports the stacking itself
        parts = re.split(r" {2,}", ln.strip(), maxsplit=1)
        out.append((parts[0], parts[1] if len(parts) > 1 else ""))
    return out


PASSTHROUGH = {"lm opencode"}   # most of its flags belong to opencode itself


def check_example(screen, flags_by_cmd, cmdline):
    """An example must split into words, and each program it runs from the suite must parse its flags."""
    try:
        parts = shlex.split(cmdline, posix=True)
    except ValueError as e:
        fail(screen, f"example does not parse ({e}): {cmdline}")
        return
    segs, cur = [], []
    for w in parts:
        if w in ("|", "&&", ";"):
            segs.append(cur)
            cur = []
        else:
            cur.append(w)
    segs.append(cur)
    for words in segs:
        words = [w for w in words if w not in ("<", ">")]
        while words and re.fullmatch(r"[A-Za-z_]+=\S*", words[0]):
            words.pop(0)
        if not words:
            continue
        key = words[0]
        if key == "lm" and len(words) > 1 and f"lm {words[1]}" in flags_by_cmd:
            key = f"lm {words[1]}"
        known = flags_by_cmd.get(key)
        if known is None or key in PASSTHROUGH:
            continue
        for w in words[1:]:
            if w.startswith("-") and len(w) > 1:
                f = w.split("=")[0]
                if f not in known and f not in GLOBAL_SKIP and not re.fullmatch(r"-\d+", f):
                    fail(screen, f"example uses {f}, which {key} does not parse: {cmdline}")


def hidden_count(closing):
    if not closing:
        return {}
    body = closing.split("--all", 1)[1]
    return {m.group(2): int(m.group(1)) for m in re.finditer(r"(\d+)(?: more rows?)? in (\w+)", body)}


def check_plain(screen, text, title_want, tool=True):
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    if "\033" in text:
        fail(screen, "colour codes on a piped stdout (colour follows stdout)")
    if "—" in text:
        fail(screen, "an em-dash (use a comma, a period or a dot)")
    for pat in JARGON:
        m = re.search(pat, text)
        if m:
            fail(screen, f"jargon or a banned word: {m.group(0)!r}")
    for n, ln in enumerate(lines, 1):
        if dwidth(ln) > 100:
            fail(screen, f"line {n} is {dwidth(ln)} columns: {ln[:60]}...")
        if ln != ln.rstrip():
            fail(screen, f"line {n} has trailing spaces")
        if ln.startswith("    "):
            fail(screen, f"line {n} is a wrapped or stacked row at 100 columns: {ln.strip()[:60]}")
    if any(a == "" and b == "" for a, b in zip(lines, lines[1:])):
        fail(screen, "two blank lines in a row")
    if not lines:
        fail(screen, "empty")
        return
    title, order, sections, closing = parse(text)
    if title_want is not None and not re.match(r"^" + re.escape(title_want) + r" · \S", title):
        fail(screen, f"title is {title!r}; want '{title_want} · what it does'")
    for sec, body in sections.items():
        if sec == "NOTES":
            for p in rows_of("NOTES", body):
                if len(p) > 2:
                    fail(screen, f"a note is {len(p)} lines (two at most): {p[0].strip()[:50]}")
    if not tool:
        return
    rank = {s: i for i, s in enumerate(SECTION_ORDER)}
    custom = [s for s in order if s not in rank]
    if len(custom) > 1:
        fail(screen, f"more than one custom section: {custom}")
    last = -1
    for s in order:
        r = rank.get(s, 2.5)
        if r < last:
            fail(screen, f"section {s} is out of order ({order})")
        last = max(last, r)
    if order and order[0] != "USAGE":
        fail(screen, f"first section is {order[0]}, not USAGE")
    for s in ("USAGE", "EXAMPLES"):
        if s not in order:
            fail(screen, f"no {s} section")
    for label, _ in rows_of("OPTIONS", sections.get("OPTIONS", [])):
        if not label.startswith("-"):
            fail(screen, f"OPTIONS row {label!r} is not a flag")
    for label, _ in rows_of("USAGE", sections.get("USAGE", [])):
        if label.startswith("$ "):
            fail(screen, f"example {label!r} under USAGE")


def check_color(screen, argv, tool=True):
    rc, text, _ = run(argv, color=True)
    if rc != 0:
        fail(screen + " (colour)", f"exit {rc}")
        return
    sc = screen + " (colour)"
    for m in ANSI.finditer(text):
        code = m.group(0)[2:-1]
        if code not in ALLOWED_SGR and not re.fullmatch(r"38;5;\d+", code):
            fail(sc, f"colour code {code!r} is outside the guidelines table")
    _, plain_run, _ = run(argv)
    if ANSI.sub("", text) != plain_run:
        fail(sc, "colour changed the text, not just its colour")
    lines = text.split("\n")
    if not re.match(r"^\033\[1m\033\[36m.+\033\[0m \033\[2m· .+\033\[0m$", lines[0]):
        fail(sc, f"title colour is not bold cyan name + dim summary: {lines[0]!r}")
    sec = None
    for ln in lines[1:]:
        p = ANSI.sub("", ln)
        if re.fullmatch(r"[A-Z]{2,}", p):
            sec = p
            if ln != f"\033[1;33m{p}\033[0m":
                fail(sc, f"heading {p!r} is not one bold-yellow run")
        elif sec in ("USAGE", "OPTIONS") and p.startswith("  ") and not p.startswith("    ") and p.strip():
            want = "\033[36m" if sec == "USAGE" else "\033[32m"
            if not ln.startswith("  " + want):
                fail(sc, f"{sec} label is not {'cyan' if sec == 'USAGE' else 'green'}: {p.strip()[:40]!r}")
        elif sec == "EXAMPLES" and p.startswith("  $ "):
            if not ln.startswith("  \033[2m$\033[0m "):
                fail(sc, f"example prompt is not a dim $: {p.strip()[:40]!r}")


def check_narrow(screen, argv, plain100):
    rc, text, _ = run(argv, cols=80)
    sc = screen + " at 80 columns"
    if rc != 0:
        fail(sc, f"exit {rc}")
        return 0
    lines = text.rstrip("\n").split("\n")
    for n, ln in enumerate(lines, 1):
        if dwidth(ln) > 80:
            fail(sc, f"line {n} is {dwidth(ln)} columns")
    if re.sub(r"\s+", " ", plain100).split() != re.sub(r"\s+", " ", text).split():
        fail(sc, "narrow screen lost or changed words (stacking must not rewrite text)")
    return sum(1 for ln in lines if ln.startswith("      ") and not ln.startswith("       "))


def check_screen(sp, flags_by_cmd, subs_ok):
    name = sp["cmd"]
    label_name = f"{name} via {os.path.basename(sp['argv'][0])}" if sp["argv"][0] != LM and sp["cmd"] != "lm" else name
    if sp["argv"][0] == LM and len(sp["argv"]) > 1 and sp["cmd"] in ("q", "see", "warm", "review"):
        label_name = f"lm {sp['cmd']}"
    rc, short, err = run(sp["argv"] + ["-h"])
    rc2, full, err2 = run(sp["argv"] + ["-h", "--all"])
    if rc != 0 or not short.strip():
        fail(label_name, f"-h exits {rc} with {len(short)} bytes on stdout")
        return 0
    if rc2 != 0 or not full.strip():
        fail(label_name, f"-h --all exits {rc2} with {len(full)} bytes on stdout")
        return 0
    if err.strip() or err2.strip():
        fail(label_name, "help wrote to stderr; it belongs on stdout")
    check_plain(f"{label_name} -h", short, sp["title"])
    check_plain(f"{label_name} -h --all", full, sp["title"])
    t1, o1, s1, c1 = parse(short)
    t2, o2, s2, c2 = parse(full)
    hid = hidden_count(c1)
    if c2:
        fail(f"{label_name} -h --all", "the full screen still prints a closing line")
    diff = {}
    for sec in o2:
        n_all = len(rows_of(sec, s2[sec]))
        n_short = len(rows_of(sec, s1[sec])) if sec in s1 else 0
        if n_all != n_short:
            diff[sec] = n_all - n_short
    if diff != hid:
        fail(f"{label_name} -h", f"closing line says {hid or 'nothing hidden'} but --all adds {diff or 'nothing'}")
    for sec in o1:
        if sec not in o2:
            fail(f"{label_name} -h --all", f"section {sec} of the short screen is missing from --all")
            continue
        b = rows_of(sec, s2[sec]) if sec != "NOTES" else []
        for r in (rows_of(sec, s1[sec]) if sec != "NOTES" else []):
            if r not in b:
                fail(f"{label_name} -h --all", f"row {r[0]!r} of {sec} is not kept in place under --all")
    for sec, body in s2.items():
        if sec == "NOTES":
            continue
        for label, desc in rows_of(sec, body):
            if sec == "EXAMPLES" and not label.startswith("$ "):
                fail(f"{label_name} -h --all", f"row {label!r} in EXAMPLES is not an example")
            if sec == "OPTIONS" and not label.startswith("-"):
                fail(f"{label_name} -h --all", f"row {label!r} in OPTIONS is not a flag")
    blob = short + "\n" + full
    for f in sorted(parsed_flags(sp)):
        if not re.search(r"(?<![\w-])" + re.escape(f) + r"(?![\w-])", blob):
            fail(label_name, f"the parser accepts {f} but neither -h nor -h --all names it")
    for rel in sp["files"]:
        pass
    src = "".join(read(r) for r in sp["files"])
    for sub in sp["subs"]:
        if not re.search(r"(?<![\w-])" + re.escape(sub) + r"(?![\w-])", src):
            fail(label_name, f"the contract lists subcommand '{sub}' but it is gone from {sp['files']}")
        if not re.search(r"(?<![\w-])" + re.escape(sub) + r"(?![\w-])", blob):
            fail(label_name, f"the parser accepts '{sub}' but neither -h nor -h --all names it")
    for label, _ in rows_of("EXAMPLES", s2.get("EXAMPLES", [])):
        if label.startswith("$ "):
            check_example(label_name, flags_by_cmd, label[2:])
    check_color(label_name, sp["argv"] + ["-h", "--all"])
    return check_narrow(label_name, sp["argv"] + ["-h"], short)


def check_page(name, argv, flags_by_cmd, title_want):
    rc, text, err = run(argv)
    if rc != 0 or not text.strip():
        fail(name, f"exits {rc} with {len(text)} bytes on stdout")
        return
    check_plain(name, text, title_want, tool=False)
    title, order, sections, _ = parse(text)
    for sec in order:
        for label, _ in rows_of(sec, sections[sec]) if sec != "NOTES" else []:
            if label.startswith("$ "):
                check_example(name, flags_by_cmd, label[2:])
    seen = {}
    for sec in order:
        if sec == "NOTES":
            continue
        for label, desc in rows_of(sec, sections[sec]):
            if label.startswith("$ "):
                if label in seen:
                    fail(name, f"example {label!r} appears twice (also under {seen[label]})")
                seen[label] = sec
    check_color(name, argv)
    check_narrow(name, argv, text)


def models_format():
    """lm models prints one table: a header row, no inline tier sentence, no sizes for cloud rows."""
    s = "lm models (server down)"
    rc, text, _ = run([LM, "models"], extra_env={"OLLAMA_HOST": "http://127.0.0.1:9"})
    if re.search(r"small=\S+ · big=", text) or "tiers   " in text:
        fail(s, "tiers are printed as an inline sentence, a second list format")
    if re.search(r"0 GB, ready|\(0 of 0 GB\)", text):
        fail(s, "a cloud row carries a size")
    heads = [ln for ln in text.splitlines() if re.match(r"^\s*MODEL\s{2,}RUNS ON\s{2,}SIZE\s{2,}ROLE\s*$", ln)]
    if len(heads) != 1:
        fail(s, f"want exactly one table header row, found {len(heads)}")
    body = [ln for ln in text.splitlines() if re.match(r"^  \S", ln) and "RUNS ON" not in ln]
    cloud = [ln for ln in body if "cloud" in ln]
    if not cloud:
        fail(s, "no cloud rows in the one table")
    for ln in cloud:
        if re.search(r"\d+(\.\d+)? (GB|MB)", ln.split("cloud", 1)[1].split("  ")[0] if "cloud" in ln else ""):
            fail(s, f"cloud row has a size: {ln.strip()}")


def main():
    registry = tomllib.loads(read("lib/verbs.toml"))
    flags_by_cmd = {}
    for sp in SCREENS:
        key = sp["cmd"]
        flags_by_cmd[key] = flags_by_cmd.get(key, set()) | parsed_flags(sp)
        if len(sp["argv"]) > 1 and sp["argv"][0] == LM and key in ("q", "see", "warm", "review"):
            flags_by_cmd["lm " + key] = flags_by_cmd[key]
    for k in ("imagine", "hear", "probe", "fleet", "index", "gemini", "research", "gpt", "agent"):
        flags_by_cmd[k] = flags_by_cmd.get("lm " + k, set())
    flags_by_cmd["lm"] = flags_by_cmd["lm"] | set()
    if "--parsed" in sys.argv:
        for k, v in flags_by_cmd.items():
            print(k, sorted(v))
        return 0
    calls = []
    for sp in SCREENS:
        calls += [(sp["argv"] + ["-h"], {}), (sp["argv"] + ["-h", "--all"], {}), (sp["argv"] + ["-h", "--all"], {"color": True}),
                  (sp["argv"] + ["-h"], {"cols": 80})]
    pages = [(n, a) for n, a in PAGES] + [(f"lm help {j['name']}", [LM, "help", j["name"]]) for j in registry["job"]]
    for _, argv in pages:
        calls += [(argv, {}), (argv, {"color": True}), (argv, {"cols": 80})]
    prefetch(calls)
    stacked = 0
    for sp in SCREENS:
        stacked += check_screen(sp, flags_by_cmd, None)
    if stacked == 0:
        fail("narrow", "no screen stacked a row at 80 columns, so stacking is not being exercised")
    # the front door and lm more together cover every verb the dispatcher takes
    rc, front, _ = run([LM, "-h", "--all"])
    rc, more, _ = run([LM, "more"])
    for verb in sorted(dispatch_subs()):
        if not re.search(r"(?<![\w-])lm " + re.escape(verb) + r"(?![\w-])", front + more):
            fail("lm", f"the dispatcher takes '{verb}' but neither lm -h nor lm more lists it")
    for name, argv in PAGES:
        check_page(name, argv, flags_by_cmd, name if name != "lm --capabilities" else "lm --capabilities")
    # lm help q|see|warm|probe|ui-verify|index|bench hands over to that tool's own screen
    routed = {"q": "q", "see": "see", "warm": "warm", "probe": "lm probe", "ui-verify": "lm ui-verify",
              "index": "lm index", "bench": "lm bench"}
    for job in registry["job"]:
        want = routed.get(job["name"], f"lm help {job['name']}")
        check_page(f"lm help {job['name']}", [LM, "help", job["name"]], flags_by_cmd, want)
    models_format()
    if FAILS:
        for f in FAILS:
            print("FAIL " + f)
        print(f"\n{len(FAILS)} help-contract failure(s) across {len(SCREENS)} screens and {len(PAGES) + len(registry['job'])} pages")
        return 1
    print(f"help-contract: {len(SCREENS)} screens and {len(PAGES) + len(registry['job'])} pages, every rule held")
    return 0


if __name__ == "__main__":
    sys.exit(main())
