#!/usr/bin/env python3
"""Checks that lm's settings cover every tool flag, resolve in the right order, and print their picks.

The schema is lib/settings.toml. Each model-running tool reads its settings from the environment,
which lib/settings.py fills from the owner's settings file when nothing else set the variable, so
the order is: flag, then environment variable, then settings file, then the built-in default.

  A1  every flag a tool parses has a schema row or a named exempt entry with a reason
  A2  every schema row names a flag (or a positional) its tool really parses
  A3  one setting per tool: the file value is used, an environment variable beats it, a flag beats both
  A4  the picks line shows on a terminal run, tags settings and flags, and never reaches stdout or --json
  A5  `lm settings set` refuses a value outside the schema and names the valid ones
  B   the -i form: edits become flags, nothing is saved without a yes, no terminal means a one-line refusal,
      and each screen is driven in a real terminal (tmux) and its rendered frame read back

Model-free: stand-ins for the model server, gemini, codex and opencode only record what they were
asked. The tools run from a temporary tree of symlinks, so no history row lands in the real logs.
A1 and A2 are also run against a planted flag and a planted row, which must fail.

    python3 probe/fixtures/settings-contract.py
"""
import importlib.machinery
import importlib.util
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

os.environ.pop("LM_GUARD_URL", None)    # inside lm guard it would send lm gpt past the stand-in, to the real GPT
ROOT = Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "lib" / "settings.toml"
FAILS, PASSES = [], 0

# The tools whose every flag must be covered (A1), with where their parser lives. The schema may
# also name tools outside this list (imagine) for A2 only.
COVERED = ["q", "see", "review", "warm", "gemini", "gpt", "agent", "opencode"]
SPEC_CMD = {"q": "q", "see": "see", "review": "review", "warm": "warm", "gemini": "lm gemini", "gpt": "lm gpt",
            "agent": "lm agent", "opencode": "lm opencode", "imagine": "lm imagine"}
SOURCES = {"q": ["bin/q"], "see": ["bin/see"], "review": ["bin/review"], "warm": ["bin/warm"],
           "gemini": ["lib/gemini"], "gpt": ["lib/gpt"], "agent": ["lib/agent"], "opencode": ["bin/lm"],
           "imagine": ["bin/imagine"]}
# Flags no tool needs a setting for: machine output selectors, and -i, the form that edits settings
# before a call (a mode of the call, not a preference).
GLOBAL_EXEMPT = {"--json", "--stream-json", "-i"}


def ok(label):
    global PASSES
    PASSES += 1


def bad(label, detail=""):
    FAILS.append(label + (f"\n       got: {detail}" if detail else ""))


# Variables lm sets for its own child processes, or that only a test sets: not settings, so not in config.sh.
INTERNAL_VARS = {"LM_TTY", "LM_SESSION", "LM_TEST", "LM_HINTS", "LM_PICKS_SHOWN", "LM_QUIET", "LM_PROGRESS", "LM_SETTINGS_APPLIED", "LM_FORM_STATE",
                 "LM_BROWSE_FOUND", "LM_HEAR_SANDBOX", "LM_AGENT_RUNS", "LM_AGENT_HISTORY", "LM_AGENT_TEST", "LM_AGENT_TEST_PROVIDER",
                 "LM_AGENT_TEST_SHELL_ALLOW", "LM_RESEARCH_GCC_ROOT", "LM_RESEARCH_WORK_ROOT"}


def drift_checks():
    """config.sh is the one place a variable is declared, and the docs name the models it names."""
    config = (ROOT / "config.sh").read_text()
    read = set()
    for p in [*(ROOT / "lib").iterdir(), *(ROOT / "dictation").iterdir()]:
        if p.is_file() and p.suffix in ("", ".py"):
            read |= set(re.findall(r"""environ(?:\.get\(|\[)["'](LM_[A-Z_]+)""", p.read_text(errors="ignore")))
    missing = sorted(v for v in read - INTERNAL_VARS if not re.search(rf"^\s*(?:.*;\s*)?{v}=", config, re.M))
    check(len(read) > 20 and not missing, "every LM_ variable a Python tool reads is declared in config.sh", missing)
    names = set(re.findall(r'^([A-Z_]+_MODELS?)="\$\{\1:-[^}$]', config, re.M))
    tools = [p for folder in ("bin", "lib") for p in (ROOT / folder).iterdir() if p.is_file() and p.suffix in ("", ".sh")]
    copies = [f"{p.name}: {m[0]}" for p in tools for m in re.finditer(r"\$\{([A-Z_]+):-[^}]+\}", p.read_text(errors="ignore")) if m[1] in names]
    check(len(names) > 8 and len(tools) > 20 and not copies, "no tool keeps its own copy of a model name config.sh sets", copies)
    for seat, var in (("small", "WARM_MODEL"), ("big", "BIG_MODEL"), ("code", "CODE_MODEL"), ("sweep", "SWEEP_MODEL")):
        default = re.search(rf'^{var}="\$\{{{var}:-([^}}]+)\}}"', config, re.M).group(1)
        for doc in ("STATE.md", "q-spec.md", "model-refresh-guide.md"):
            row = re.search(rf"^\| `?{seat}`? \|.*$", (ROOT / "docs" / doc).read_text(), re.M)
            check(not row or default in row.group(0), f"docs/{doc} names the {seat} model config.sh does", row and row.group(0)[:120])


def check(cond, label, detail=""):
    ok(label) if cond else bad(label, detail)
    return cond


# the schema and the parsed flags

def load_schema():
    data = tomllib.loads(SCHEMA.read_text())
    return data.get("setting", []), data.get("exempt", [])


def load_help_contract():
    spec = importlib.util.spec_from_file_location("help_contract", ROOT / "probe" / "fixtures" / "help-contract.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def parsed_by_tool(hc):
    out = {}
    for tool, cmd in SPEC_CMD.items():
        sp = next(s for s in hc.SCREENS if s["cmd"] == cmd)
        out[tool] = hc.parsed_flags(sp)
    # The help contract lists opencode's flags by hand (most belong to opencode itself); the flags lm
    # reads in the launcher arm are read from the source here, so a new one needs a row or an exempt entry.
    arm = re.search(r"^  opencode\)\n(.*?)^  studio\)", (ROOT / "bin" / "lm").read_text(), re.S | re.M).group(1)
    out["opencode"] |= {f for f in hc.parse_flags_bash(arm) if f not in hc.GLOBAL_SKIP}
    return out


def a1_failures(rows, exempt, parsed, tools):
    """Flags a tool parses that no row and no exempt entry covers, and exempt entries that have rotted."""
    fails = []
    for tool in tools:
        covered = set(GLOBAL_EXEMPT)
        for r in rows:
            if tool in r["tools"]:
                covered |= set(r.get("flags", []))
        for e in exempt:
            if e["tool"] != tool:
                continue
            if not e.get("reason", "").strip():
                fails.append(f"{tool}: exempt entry {e.get('flags')} has no reason")
            for f in e["flags"]:
                if f not in parsed[tool]:
                    fails.append(f"{tool}: {f} is exempt but the tool does not parse it")
                if any(f in r.get("flags", []) and tool in r["tools"] for r in rows):
                    fails.append(f"{tool}: {f} is both a setting and exempt")
            covered |= set(e["flags"])
        for f in sorted(parsed[tool] - covered):
            fails.append(f"{tool}: {f} is parsed but has no schema row and no exempt entry")
    return fails


def a2_failures(rows, parsed):
    """Rows that name a flag or positional their tool does not parse."""
    fails = []
    for r in rows:
        for tool in r["tools"]:
            if r.get("service"):
                continue
            if tool not in parsed:
                fails.append(f"{r['key']}: no parsed flags known for tool {tool}")
                continue
            for f in r.get("flags", []):
                if f not in parsed[tool]:
                    fails.append(f"{r['key']}: {tool} does not parse {f}")
            if r.get("service"):
                continue                       # steers something that runs, so no call has a flag for it
            if r.get("arg"):
                src = "".join((ROOT / p).read_text() for p in SOURCES[tool])
                if r["arg"] not in src:
                    fails.append(f"{r['key']}: {tool} has no positional named {r['arg']}")
            if not r.get("flags") and not r.get("arg"):
                fails.append(f"{r['key']}: names neither a flag nor a positional")
    return fails


def static_checks():
    rows, exempt = load_schema()
    check(len(rows) > 20, f"the schema has settings ({len(rows)})")
    keys = [r["key"] for r in rows]
    check(len(keys) == len(set(keys)), "setting keys are unique", str([k for k in keys if keys.count(k) > 1]))
    types = {"choice", "bool", "text", "number", "duration", "lease", "model", "models", "names", "key"}
    if os.path.exists("/usr/bin/python3"):
        # macOS's own python3 has no tomllib; a shell that finds it first must still work.
        sysp = subprocess.run(["/usr/bin/python3", str(ROOT / "lib" / "settings.py"), "path"],
                              capture_output=True, text=True, timeout=60)
        check(sysp.returncode == 0, "settings.py runs from the system python3", sysp.stderr[-200:])
    for r in rows:
        for need in ("key", "type", "default", "env", "says", "tools"):
            check(need in r, f"{r.get('key', '?')} has {need}")
        check(r.get("type") in types, f"{r['key']} has a known type", str(r.get("type")))
        if r.get("type") == "choice":
            check(bool(r.get("choices")), f"{r['key']} lists its choices")
    cfg = (ROOT / "config.sh").read_text()
    for r in rows:
        check(re.search(r"(?:^|; )" + re.escape(r["env"]) + r'="\$\{' + re.escape(r["env"]) + r":-", cfg, re.M),
              f"{r['key']}: {r['env']} is defined in config.sh")
    for r in rows:
        m = re.search(r"(?:^|; )" + re.escape(r["env"]) + r'="\$\{' + re.escape(r["env"]) + r":-([^}\"]*)\}\"", cfg, re.M)
        if m and m.group(1):
            check(m.group(1) == str(r["default"]), f"{r['key']}: the default matches config.sh", f"{m.group(1)!r} vs {r['default']!r}")
    hc = load_help_contract()
    parsed = parsed_by_tool(hc)
    f1 = a1_failures(rows, exempt, parsed, COVERED)
    check(not f1, "A1 every parsed flag has a row or a named exempt entry", "; ".join(f1[:6]))
    f2 = a2_failures(rows, parsed)
    check(not f2, "A2 every row names a flag its tool parses", "; ".join(f2[:6]))
    # Planted: the checks must catch what they claim to.
    planted = {t: set(v) for t, v in parsed.items()}
    planted["q"].add("--zz-planted")
    check(any("--zz-planted" in f for f in a1_failures(rows, exempt, planted, COVERED)), "A1 fails on a planted flag")
    ghost = {"key": "zz.ghost", "type": "bool", "default": False, "env": "LM_ZZ", "says": "x", "tools": ["q"],
             "flags": ["--zz-not-a-flag"]}
    check(any("zz.ghost" in f for f in a2_failures(rows + [ghost], parsed)), "A2 fails on a planted row")
    rot = {"tool": "q", "flags": ["--zz-rotted"], "reason": "gone"}
    check(any("--zz-rotted" in f for f in a1_failures(rows, exempt + [rot], parsed, COVERED)), "A1 fails on a rotted exempt entry")
    noreason = {"tool": "q", "flags": ["--file"], "reason": ""}
    check(any("no reason" in f for f in a1_failures(rows, exempt + [noreason], parsed, COVERED)), "A1 fails on an exempt entry with no reason")
    return rows


# stand-ins and the rig

class Ollama(BaseHTTPRequestHandler):
    """A stand-in model server: answers every call and writes down the POST bodies it was given."""
    calls = []
    installed = []
    plan = None                                  # what a planning call is answered with

    def log_message(self, *a):
        pass

    def _send(self, body, lines=False):
        data = ("\n".join(json.dumps(b) for b in body) + "\n" if lines else json.dumps(body)).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_HEAD(self):      # the ollama command asks this first, to see that a server is there
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        if self.path == "/api/version":
            self._send({"version": "stand-in"})
        elif self.path == "/v2/library/zz-downloadable/manifests/latest":     # the model registry has this one
            self._send({"config": {"size": 100}, "layers": [{"size": 5_000_000_000}]})
        elif self.path.startswith(("/v2/", "/api/models/")):                  # and no site has any other name
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif self.path == "/api/tags":
            self._send({"models": [{"name": n + ":latest"} for n in Ollama.installed]})
        else:
            self._send({"models": []})

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            body = {}
        Ollama.calls.append((self.path, body))
        if self.path == "/api/chat":
            text = json.dumps(Ollama.plan) if Ollama.plan and body.get("format") else "stand-in answer"
            self._send([{"message": {"content": text}, "done": False},
                        {"message": {"content": ""}, "done": True, "prompt_eval_count": 1, "eval_count": 1}], lines=True)
        else:
            self._send({})                       # /api/show says nothing, so no memory grant is asked for


class Rig:
    """A temporary world: a symlink tree of the repo with its own logs, a settings file, and the stand-ins."""

    def __init__(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="lm-settings-contract-"))
        self.tree = self.tmp / "tree"
        self.tree.mkdir()
        for p in ROOT.iterdir():
            if p.name in (".git", "logs", "outputs", ".claude", "__pycache__") or p.name.startswith("_2026") or p.name.startswith("_"):
                continue
            (self.tree / p.name).symlink_to(p)
        (self.tree / "logs").mkdir()
        (self.tree / "outputs").mkdir()
        self.settings = self.tmp / "settings.toml"
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.recorded = self.tmp / "recorded"
        self.recorded.mkdir()
        for name, extra in (("launchctl", "exit 1"), ("opencode", ""), ("codex", "")):
            body = f'#!/bin/bash\nprintf "%s\\n" "$@" > "{self.recorded}/{name}-args"\n'
            if name == "codex":   # codex writes its answer to the file after -o
                body += 'while [ $# -gt 0 ]; do [ "$1" = -o ] && { printf stub > "$2"; break; }; shift; done\n'
            if name == "opencode":
                body += f'printf "%s" "$OPENCODE_CONFIG_CONTENT" > "{self.recorded}/opencode-config"\nprintf "%s" "$LM_GEMINI_FALLBACK_LOCAL" > "{self.recorded}/opencode-fallback"\n'
            (self.bin / name).write_text(body + extra + "\n")
            (self.bin / name).chmod(0o755)
        (self.bin / "glow").write_text(f'#!/bin/bash\ncat > "{self.recorded}/glow-in"\n')
        (self.bin / "glow").chmod(0o755)
        man = self.tmp / "ollama" / "manifests" / "registry.ollama.ai" / "library"
        for n in ("zz-seer", "zz-looker", "zz-viewer"):
            (man / n).mkdir(parents=True)
            (man / n / "1b").write_text('{"layers":[{"mediaType":"application/vnd.ollama.image.projector","size":1,"digest":"sha256:0"}]}')
        for name in tier_names().values():                                     # the model classes are installed
            repo, _, tag = name.partition(":")
            (man / repo).mkdir(parents=True, exist_ok=True)
            (man / repo / (tag or "latest")).write_text('{"layers":[{"size":1000000,"digest":"sha256:0"}]}')
        Ollama.installed = list(tier_names().values())
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Ollama)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.png = self.tmp / "shot.png"
        shutil.copy(ROOT / "probe" / "fixtures" / "f2-a.png", self.png)
        (self.tmp / "sample.py").write_text("def add(a, b):\n    return a + b\n")

    def close(self):
        self.server.shutdown()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def lm(self, *a):
        return [str(self.tree / "bin" / "lm"), *a]

    def env(self, extra=None, strip=()):
        env = {k: v for k, v in os.environ.items() if k not in STRIP and k not in strip}
        env.update({
            "NO_COLOR": "1", "LM_HINTS": "0", "LANG": "en_US.UTF-8", "TERM": "xterm-256color",
            "LM_SETTINGS_FILE": str(self.settings), "OLLAMA_HOST": self.url, "OLLAMA_MODELS": str(self.tmp / "ollama"),
            "PATH": f"{self.bin}:{env_path()}", "LM_GEMINI_API": "http://127.0.0.1:9", "GEMINI_API_KEY": "not-a-real-key",
            "LM_GEMINI_LOG": str(self.tmp / "gem.jsonl"), "LM_AGENT_RUNS": str(self.tmp / "runs"),
            "LM_AGENT_HISTORY": str(self.tmp / "agent-history.jsonl"), "WARM_FREE_GB": "64", "HF_HOME": str(self.tmp / "hf"),
            "CODEX_HOME": str(self.tmp / "codex"), "WARM_LOAD_TIMEOUT": "5",
            "LM_BROWSE_REGISTRY": self.url, "LM_BROWSE_HF": self.url,
            # `lm settings reset all` takes the dictation key out of login, so it must look at a stand-in.
            "LM_DICTATE_AGENTS": str(self.tmp / "agents"), "LM_DICTATE_HOME": str(self.tmp / "dictate"),
            "LM_DICTATE_LAUNCHCTL": "/usr/bin/false", "LM_DICTATE_BUILD": "/usr/bin/false",
        })
        env.update(extra or {})
        return env

    def write_settings(self, tables):
        lines = []
        for table, kv in tables.items():
            lines.append(f"[{table}]")
            for k, v in kv.items():
                lines.append(f"{k} = " + (("true" if v else "false") if isinstance(v, bool) else json.dumps(v)))
            lines.append("")
        self.settings.write_text("\n".join(lines))

    def run(self, argv, env=None, tables=None, tty=False, timeout=60, stdin=subprocess.DEVNULL, keep=False):
        """Run a command and return (exit code, stdout, stderr); tty=True gives it a terminal for all three streams.

        The settings file is rewritten from TABLES, or removed when TABLES is None, unless keep is set.
        """
        if keep:
            pass
        elif tables is not None:
            self.write_settings(tables)
        elif self.settings.exists():
            self.settings.unlink()
        Ollama.calls.clear()
        for f in self.recorded.iterdir():
            f.unlink()
        cmd = ["script", "-q", "/dev/null", *argv] if tty else argv
        p = subprocess.Popen(cmd, env=env or self.env(), stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, start_new_session=True, cwd=str(self.tmp))
        try:
            out, err = p.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            out, err = p.communicate()
            err += "\n[contract: killed after timeout]"
        return p.returncode, out, err

    def args_of(self, name):
        f = self.recorded / f"{name}-args"
        return f.read_text().splitlines() if f.exists() else []

    def gemini_model(self):
        """The model the last gemini call used, from its history row (the API itself is unreachable here)."""
        f = self.tmp / "gem.jsonl"
        rows = f.read_text().splitlines() if f.exists() else []
        return json.loads(rows[-1]).get("model") if rows else None


STRIP = set()


def env_path():
    return os.environ.get("PATH", "/usr/bin:/bin")


def after(args, flag):
    """The word after the first FLAG in a recorded argument list."""
    return args[args.index(flag) + 1] if flag in args and args.index(flag) + 1 < len(args) else None


def tier_names():
    out = subprocess.run(["bash", "-c", 'source ./config.sh; echo "$WARM_MODEL $BIG_MODEL $CODE_MODEL $SWEEP_MODEL"'],
                         cwd=ROOT, capture_output=True, text=True, env={"PATH": env_path(), "HOME": os.environ["HOME"]})
    return dict(zip(("small", "big", "code", "sweep"), out.stdout.split()))


# A3: file, then env, then flag

def chat_model(rig):
    chats = [b for p, b in Ollama.calls if p == "/api/chat"]
    return chats[-1].get("model") if chats else None


def keep_alive(rig):
    gens = [b for p, b in Ollama.calls if p == "/api/generate" and "keep_alive" in b]
    return gens[-1]["keep_alive"] if gens else None


def agent_timeout(rig):
    specs = sorted((rig.tmp / "runs").glob("*/spec.json")) if (rig.tmp / "runs").exists() else []
    return json.loads(specs[-1].read_text())["timeout"] if specs else None


def a3_cases(rig):
    """One setting per tool: (name, key, env var, file value, env value, flag words, argv, what the tool did)."""
    t = tier_names()
    return [
        ("q", "q.model", "LM_Q_MODEL", "big", "code", ["-m", "sweep"], ["bin/q", "hi"],
         lambda: chat_model(rig), (t["big"], t["code"], t["sweep"])),
        ("review", "review.model", "LM_REVIEW_MODEL", "big", "small", ["-m", "sweep"], ["bin/review", str(rig.tmp / "sample.py")],
         lambda: chat_model(rig), (t["big"], t["small"], t["sweep"])),
        ("see", "see.model", "LM_SEE_MODEL", "zz-seer", "zz-looker", ["-m", "zz-viewer"], ["bin/see", str(rig.png), "what is this"],
         lambda: chat_model(rig), ("zz-seer:1b", "zz-looker:1b", "zz-viewer:1b")),
        ("warm", "warm.lease", "WARM_KEEP_ALIVE", "3h", "4h", ["1h"], ["bin/warm", "on"],
         lambda: keep_alive(rig), (10800, 14400, 3600)),
        ("gemini", "gemini.model", "GEMINI_MODEL", "gemini-4-neon", "gemini-3.8-flash", ["-m", "gemini-4-hydrogen"],
         ["bin/lm", "gemini", "--no-fallthrough", "hi"],
         lambda: rig.gemini_model(), ("gemini-4-neon", "gemini-3.8-flash", "gemini-4-hydrogen")),
        ("gpt", "gpt.model", "GPT_MODEL", "gpt-6.3-astra", "gpt-6.1-terra", ["-m", "gpt-6-luna"], ["bin/lm", "gpt", "hi"],
         lambda: after(rig.args_of("codex"), "-m"), ("gpt-6.3-astra", "gpt-6.1-terra", "gpt-6-luna")),
        ("agent", "agent.timeout", "LM_AGENT_TIMEOUT", "30m", "20m", ["--timeout", "5m"],
         ["bin/lm", "agent", "run", "--json", "-m", "neon", "hi"],
         lambda: agent_timeout(rig), (1800, 1200, 300)),
        ("opencode", "opencode.model", "LM_OPENCODE_MODEL", "neon", "hydrogen", ["-m", "flash"],
         ["bin/lm", "opencode", "--gcc", "off", "run", "hi"],
         lambda: after(rig.args_of("opencode"), "-m"),
         ("google/gemini-4-neon", "google/gemini-4-hydrogen", "google/gemini-3.8-flash")),
    ]


def run_tool(rig, argv, tables=None, env=None, flag=(), tty=False):
    full = [str(rig.tree / argv[0]), *argv[1:]]
    if flag:                                        # flag words go right after the verb, before the prompt
        at = 1
        if argv[0] == "bin/lm":
            at = 3 if argv[1:3] == ["agent", "run"] else 2
        elif argv[0] == "bin/warm":
            at = 2                                  # warm on TIME
        full = full[:at] + list(flag) + full[at:]
    rc, out, err = rig.run(full, env=env, tables=tables, tty=tty, timeout=90)
    return rc, out, err


def a3(rig, rows):
    keys = {r["key"]: r for r in rows}
    for name, key, envvar, fval, evval, flag, argv, seen, want in a3_cases(rig):
        if key not in keys:
            bad(f"A3 {name}: the schema has no {key}")
            continue
        table, field = key.split(".", 1)
        tables = {table: {field: fval}}
        run_tool(rig, argv, tables=tables)
        check(seen() == want[0], f"A3 {name}: the file value of {key} is used", f"{seen()!r} want {want[0]!r}")
        run_tool(rig, argv, tables=tables, env=rig.env({envvar: evval}))
        check(seen() == want[1], f"A3 {name}: {envvar} beats the file", f"{seen()!r} want {want[1]!r}")
        run_tool(rig, argv, tables=tables, env=rig.env({envvar: evval}), flag=flag)
        check(seen() == want[2], f"A3 {name}: the flag beats both", f"{seen()!r} want {want[2]!r}")
        run_tool(rig, argv, tables=None)
        check(seen() != want[0], f"A3 {name}: with no file the built-in default is used", f"{seen()!r}")


# A call lm makes for itself

def own_calls(rig):
    """The owner's taste for q must not reach the calls lm makes for itself: thinking makes a digest take
    minutes, and web sends its text to a search site."""
    taste = {"q": {"effort": "high", "web": True, "diy": True, "max_ctx": 50}, "models": {"small": "zz-seer:1b"}}

    def chats(argv):
        Ollama.calls.clear()
        rig.run([str(rig.tree / argv[0]), *argv[1:]], tables=taste, timeout=90)
        return [b for p, b in Ollama.calls if p == "/api/chat"]
    sent = chats(["bin/q", "--no-settings", "--json", "hi"])
    check(len(sent) == 1 and not sent[0].get("think") and sent[0]["model"] == "zz-seer:1b",
          "q --no-settings drops q's settings and keeps the model classes", str([(b.get("think"), b["model"]) for b in sent]))
    check(any(b.get("think") or len(chats(["bin/q", "--json", "hi"])) > 1 for b in chats(["bin/q", "--json", "hi"])),
          "and without it the same settings do change the call")
    log = rig.tree / "logs" / "q-history.jsonl"
    sent = chats(["bin/q", "--no-settings", "--no-save", "--json", "a zebra crossing"])
    last = json.loads(log.read_text().splitlines()[-1])
    check("zebra" in json.dumps(sent) and last["prompt"] == last["response"] == "(not kept)" and "zebra" not in json.dumps(last),
          "q --no-save asks as usual and keeps only that a call was made", json.dumps(last)[:300])
    chats(["bin/q", "--no-settings", "--json", "a zebra crossing"])
    check("zebra" in log.read_text().splitlines()[-1], "and without it the history keeps the words")
    sent = chats(["bin/lm", "propose", "a card about q"])
    check(len(sent) == 1 and not sent[0].get("think"), "lm propose makes one plain call whatever q's settings are",
          str([b.get("think") for b in sent]))
    calls = {"lib/hear.py": 'ROOT / "bin" / "q"', "lib/meeting.py": 'ROOT / "bin" / "q"', "lib/propose.py": "[Q,",
             "lib/verbs.py": '"bin", "q")', "lib/ui-verify": 'DIR/bin/q"', "lib/fleet": "local args=("}
    missing = [f for f, call in calls.items()
               if not all("--no-settings" in part[:80] for part in (ROOT / f).read_text().split(call)[1:] if not part.startswith(")\n"))]
    check(not missing, "every tool that calls q for itself passes --no-settings", str(missing))


# A4: the picks line

PICK = re.compile(r"effort high \(settings\)")


def a4(rig):
    q = ["bin/q", "hi"]
    # A terminal run: the line is dim, tags the settings value and the flag value.
    rc, out, err = run_tool(rig, q, tables={"q": {"effort": "high"}}, flag=["--timeout", "30"], tty=True,
                            env=rig.env({"NO_COLOR": ""}, strip=("NO_COLOR",)))
    line = next((ln for ln in out.splitlines() if "(settings)" in ln), "")
    check(bool(PICK.search(out)), "A4 a terminal run prints the settings pick", out[:300])
    plain = re.sub(r"\033\[[0-9;]*m", "", out)
    check(re.search(r"(⏱|T) 30s \(flag\)", plain) is not None, "A4 a terminal run tags the flag pick", plain[:300])
    dim_line = line[line.find("\033[2m"):] if "\033[2m" in line else ""
    check(dim_line.count("\033[0m") == 1 and dim_line.rstrip().endswith("\033[0m"), "A4 the whole picks line is dim on a terminal", repr(line[:160]))
    # A captured run with LM_PROGRESS: stderr only, never stdout.
    rc, out, err = run_tool(rig, q, tables={"q": {"effort": "high"}}, env=rig.env({"LM_PROGRESS": "1"}))
    check(bool(PICK.search(err)), "A4 LM_PROGRESS puts the picks line on stderr", err[:300])
    check("(settings)" not in out and "stand-in answer" in out, "A4 the picks line is never on stdout", out[:200])
    # Machine mode and no terminal: silent.
    rc, out, err = run_tool(rig, ["bin/q", "--json", "hi"], tables={"q": {"effort": "high"}}, env=rig.env({"LM_PROGRESS": "1"}))
    check("(settings)" not in err and "(settings)" not in out, "A4 --json prints no picks line", err[:200] + out[:100])
    check(rc == 0 and json.loads(out).get("ok") is True, "A4 --json still answers", out[:200])
    rc, out, err = run_tool(rig, q, tables={"q": {"effort": "high"}})
    check("(settings)" not in err and "(settings)" not in out, "A4 no terminal and no LM_PROGRESS prints no picks line", err[:200])
    rc, out, err = run_tool(rig, q, tables={}, env=rig.env({"LM_PROGRESS": "1"}))
    check("(settings)" not in err and "(flag)" not in err, "A4 nothing differing from the defaults prints no picks line", err[:200])
    rc, out, err = run_tool(rig, q, tables={"q": {"effort": "high"}}, env=rig.env({"LM_PROGRESS": "1", "LM_QUIET": "1"}))
    check("(settings)" not in err, "A4 LM_QUIET silences the picks line", err[:200])
    # Every other model-running tool prints it too, once.
    prog = {"LM_PROGRESS": "1"}
    cases = [
        ("review", ["bin/review", str(rig.tmp / "sample.py")], {"review": {"model": "big"}}, "model big (settings)"),
        ("see", ["bin/see", str(rig.png), "what is this"], {"see": {"model": "zz-seer"}}, "model zz-seer (settings)"),
        ("gemini", ["bin/lm", "gemini", "--no-fallthrough", "hi"], {"gemini": {"effort": "high"}}, "effort high (settings)"),
        ("gpt", ["bin/lm", "gpt", "hi"], {"gpt": {"effort": "high"}}, "effort high (settings)"),
        ("opencode", ["bin/lm", "opencode", "--gcc", "off", "run", "hi"], {"opencode": {"model": "neon"}}, "model neon (settings)"),
    ]
    for name, argv, tables, want in cases:
        rc, out, err = run_tool(rig, argv, tables=tables, env=rig.env(prog))
        check(err.count(want) == 1, f"A4 {name} prints its picks line once", err[:300])
        check("(settings)" not in out, f"A4 {name} keeps the picks line off stdout", out[:200])
    rc, out, err = rig.run([str(rig.tree / "bin" / "lm"), "agent", "run", "-m", "neon", "hi"], tables={"agent": {"web": True}},
                           env=rig.env(prog), timeout=25)
    check(err.count("web on (settings)") == 1, "A4 agent prints its picks line once", err[:300])
    check("(settings)" not in out, "A4 agent keeps the picks line off stdout", out[:200])


# A5: lm settings set, get, reset, list, path, export

def a5(rig):
    lm = rig.lm
    r = lambda *a, **k: rig.run(*a, keep=True, **k)   # the file must survive from one command to the next
    rig.settings.unlink() if rig.settings.exists() else None
    rc, out, err = r(lm("settings", "set", "q.effort", "extreme"), tables=None)
    check(rc == 2 and all(w in err for w in ("low", "medium", "high")), "A5 set refuses a value outside the choices and names them", f"rc={rc} {err[:200]}")
    check(not rig.settings.exists() or "extreme" not in rig.settings.read_text(), "A5 a refused value is not written")
    rc, out, err = r(lm("settings", "set", "q.nosuch", "x"))
    check(rc == 2 and "q.effort" in err, "A5 set refuses an unknown key and names real ones", f"rc={rc} {err[:200]}")
    rc, out, err = r(lm("settings", "set", "q.think", "maybe"))
    check(rc == 2 and "true" in err and "false" in err, "A5 set refuses a bad bool", f"rc={rc} {err[:200]}")
    rc, out, err = r(lm("settings", "set", "q.model", "no-such-model-anywhere"))
    check(rc == 2 and "small" in err, "A5 set refuses a model the tool cannot run and names the valid ones", f"rc={rc} {err[:300]}")
    rc, out, err = r(lm("settings", "set", "agent.helpers", "neon,no-such-model-anywhere"))
    check(rc == 2 and "no-such-model-anywhere" in err, "A5 set refuses a model list with one unknown name", f"rc={rc} {err[:300]}")
    rc, out, err = r(lm("settings", "set", "agent.timeout", "soon"))
    check(rc == 2 and "10m" in (err + out), "A5 set refuses a bad duration and shows the shape", f"rc={rc} {err[:200]}")
    rc, out, err = r(lm("settings", "set", "q.effort", "high"))
    check(rc == 0 and tomllib.loads(rig.settings.read_text()).get("q", {}).get("effort") == "high", "A5 set writes a valid value", f"rc={rc} {err[:200]}")
    rc, out, err = r(lm("settings", "get", "q.effort"))
    check(rc == 0 and out.strip() == "high", "A5 get prints the value", out)
    rc, out, err = r(lm("settings", "list", "--json"))
    rows = json.loads(out) if out.strip().startswith("[") else []
    row = next((r for r in rows if r.get("key") == "q.effort"), {})
    check(row.get("value") == "high" and row.get("source") == "settings", "A5 list --json names the value and where it came from", out[:200])
    rc, out, err = r(lm("settings", "list", "--json"), env=rig.env({"LM_Q_EFFORT": "medium"}))
    row = next((r for r in json.loads(out) if r.get("key") == "q.effort"), {})
    check(row.get("value") == "medium" and row.get("source") == "env", "A5 list shows an environment variable beating the file", out[:200])
    rc, out, err = r(lm("settings", "path"))
    check(out.strip() == str(rig.settings), "A5 path prints the settings file", out)
    rc, out, err = r(lm("settings", "export", "q"))
    check("LM_Q_EFFORT=high" in out.replace("'", ""), "A5 export prints assignments for a tool", out[:200])
    rc, out, err = r(lm("settings", "export", "q"), env=rig.env({"LM_Q_EFFORT": "low"}))
    check("LM_Q_EFFORT=" not in out, "A5 export skips a variable that is already set", out[:200])
    rc, out, err = r(lm("settings", "reset", "q.effort"))
    check(rc == 0 and "effort" not in tomllib.loads(rig.settings.read_text()).get("q", {}), "A5 reset removes one key", err[:200])
    r(lm("settings", "set", "q.effort", "high"))
    rc, out, err = r(lm("settings", "reset", "all"))
    check(rc == 0 and tomllib.loads(rig.settings.read_text()) == {}, "A5 reset all empties the file", err[:200])
    rc, out, err = r(lm("settings", "set", "q.effort", "high"))
    rc, out, err = r(lm("settings", "list"), tty=True)
    check(rc == 0 and "q.effort" in out, "A5 lm settings list on a terminal lists the settings", out[:200])
    rc, out, err = r(lm("settings"))
    check(rc == 0 and "q.effort" in out, "A5 bare lm settings in a pipe still prints the list", out[:200])
    rc, out, err = r(lm("settings", "-h"))
    check(rc == 0 and out.startswith("lm settings"), "lm settings -h prints the shared help screen", out[:100])


def render(rig):
    """render = glow sends the answer through glow on a terminal; --no-glow and the default print it as it is."""
    cases = [("q", ["bin/q", "hi"], "q"), ("gpt", ["bin/lm", "gpt", "hi"], "gpt"),
             ("review", ["bin/review", str(rig.tmp / "sample.py")], "review")]
    for name, argv, table in cases:
        glowed = lambda: (rig.recorded / "glow-in").exists()
        run_tool(rig, argv, tables={table: {"render": "glow"}}, tty=True)
        check(glowed(), f"render {name}: the setting sends the answer through glow")
        run_tool(rig, argv, tables={table: {"render": "glow"}}, tty=True, flag=["--no-glow"])
        check(not glowed(), f"render {name}: --no-glow beats the setting")
        run_tool(rig, argv, tables=None, tty=True)
        check(not glowed(), f"render {name}: the default prints the answer as it is")
        run_tool(rig, argv, tables=None, tty=True, flag=["--glow"])
        check(glowed(), f"render {name}: --glow beats the default")
    loader = importlib.machinery.SourceFileLoader("lm_agent_under_test", str(ROOT / "lib" / "agent"))
    agent = importlib.util.module_from_spec(importlib.util.spec_from_loader("lm_agent_under_test", loader))
    loader.exec_module(agent)
    calls = []
    class Tty:
        def isatty(self): return True
        def write(self, t): calls.append(("stdout", t))
        def flush(self): pass
    real = (sys.stdout, agent.shutil.which, agent.subprocess.run)
    sys.stdout, agent.shutil.which, agent.subprocess.run = Tty(), lambda n: "/x/glow", lambda cmd, **k: calls.append(("glow", k["input"]))
    try:
        agent.print_answer("# hi", True)
        agent.print_answer("# hi", False)
    finally:
        sys.stdout, agent.shutil.which, agent.subprocess.run = real
    check(calls[:1] == [("glow", b"# hi\n")] and any(c[0] == "stdout" for c in calls[1:]), "render agent: glow on sends the answer through glow, off prints it as it is", str(calls))


# B: the -i form (lib/settings_form.py holds its steps; lib/settings-form draws them)

FORM = ROOT / "lib" / "settings_form.py"


class Form:
    """One form session driven a step at a time, with no terminal: the same words the screen asks the helper."""
    n = 0

    def __init__(self, rig, tool, argv, tables=None):
        Form.n += 1
        self.rig = rig
        self.state = rig.tmp / f"form-{Form.n}"
        self.state.mkdir()
        if tables is not None:
            rig.write_settings(tables)
        elif rig.settings.exists():
            rig.settings.unlink()
        self.env = rig.env({"LM_FORM_STATE": str(self.state)})
        self.init = self.do("init", tool, "--", *argv)

    def do(self, *args):
        p = subprocess.run([sys.executable, str(FORM), *args], env=self.env, capture_output=True, text=True, timeout=60)
        return p.returncode, p.stdout, p.stderr

    def argv(self):
        return self.do("argv")[1].split("\n")[:-1]

    def say(self, key, value):
        return self.do("try", key, value)


def drive(rig, argv, steps, tables=None, size="100x30", settle=2.0, env=None):
    """Run ARGV in a real terminal (tmux), press each group of keys in STEPS, and return the screen after each one.

    The command's exit status is on the last screen as [status N]. Returns [] when tmux is not installed.
    """
    if not shutil.which("tmux"):
        return []
    if tables is not None:
        rig.write_settings(tables)
    elif rig.settings.exists():
        rig.settings.unlink()
    Ollama.calls.clear()
    sock = f"lm-form-contract-{os.getpid()}"
    script = rig.tmp / "drive.sh"
    exports = "".join(f"export {k}={shlex.quote(v)}\n" for k, v in (env or rig.env()).items() if k.replace("_", "").isalnum())
    script.write_text("#!/bin/bash\n" + exports + "cd " + shlex.quote(str(rig.tmp)) + "\n" + shlex.join(argv) + "\necho \"[status $?]\"\nsleep 6\n")
    cols, rows = size.split("x")
    subprocess.run(["tmux", "-L", sock, "new-session", "-d", "-x", cols, "-y", rows, "bash " + shlex.quote(str(script))], check=True)
    screens = []

    def look():
        return subprocess.run(["tmux", "-L", sock, "capture-pane", "-p"], capture_output=True, text=True).stdout

    def settled(before):
        """The screen once the keys have had their effect. A busy Mac draws in stages and late, so it has to stay the same for a second, with nothing
        still loading, and gets up to ten times as long as a quiet one needs."""
        time.sleep(settle / 2)
        now, same, began = look(), 0, time.time()
        while same < 4 and time.time() - began < settle * 10:
            time.sleep(0.25)
            last, now = now, look()
            waiting = "Loading .." in now or now == before and time.time() - began < settle * 3
            same = same + 1 if now == last and not waiting else 0
        return now
    try:
        time.sleep(1)
        for keys in steps:
            before = look()
            if keys:
                subprocess.run(["tmux", "-L", sock, "send-keys", *keys.split()], check=True)
            screens.append(settled(before if keys else ""))
    finally:
        subprocess.run(["tmux", "-L", sock, "kill-server"], capture_output=True)
    return screens


def b_steps(rig):
    """The form's logic: what is edited becomes flags, nothing is saved without a yes, every row type takes its value."""
    f = Form(rig, "q", ["-m", "big", "hi"])
    check(f.init[0] == 0 and "q.model\t" in f.do("rows")[1] and "flag" in f.do("rows")[1], "B1 the call's own flags are the starting values and say so", f.do("rows")[1][:200])
    f.say("q.model", "code")
    check(f.argv() == ["--model", "code", "hi"], "B1 an edited model replaces the one typed, with the prompt left alone", str(f.argv()))
    f.say("q.model", "big")
    check(f.argv() == ["-m", "big", "hi"], "B1 putting a value back to what was typed leaves the call as typed", str(f.argv()))
    f = Form(rig, "q", ["--big", "hi"])
    f.say("q.model", "code")
    check(f.argv() == ["--model", "code", "hi"], "B1 --big is a model flag too: an edit replaces it", str(f.argv()))
    f = Form(rig, "q", ["--effort=low", "--", "-m", "hi"])
    f.say("q.effort", "high")
    f.say("q.model", "code")
    check(f.argv() == ["--effort", "high", "--model", "code", "--", "-m", "hi"] or f.argv() == ["--model", "code", "--effort", "high", "--", "-m", "hi"],
          "B1 an =form flag is replaced and words after -- are never touched", str(f.argv()))

    f = Form(rig, "q", ["hi"])
    check(f.do("flow", "enter", "q.think")[1].strip() == "refresh" and f.argv() == ["--think", "hi"], "B2 a bool toggles in place and becomes its flag", str(f.argv()))
    f.do("flow", "enter", "q.think")
    check(f.argv() == ["hi"], "B2 toggling it back leaves the call alone", str(f.argv()))
    f = Form(rig, "q", ["hi"], tables={"q": {"think": True, "render": "glow"}})
    f.do("flow", "enter", "q.think")
    f.say("q.render", "raw")
    check(f.argv() == ["--no-think", "--no-glow", "hi"], "B2 turning a standing setting off passes its negation", str(f.argv()))

    f = Form(rig, "q", ["hi"])
    rc, out, err = f.say("q.effort", "extreme")
    check(rc == 1 and all(w in err for w in ("low", "medium", "high")) and f.argv() == ["hi"], "B3 a choice outside the list is refused, naming the ones that work", err)
    rc, out, err = f.say("q.max_ctx", "lots")
    check(rc == 1 and "number" in err, "B3 a number row refuses text", err)
    rc, out, err = f.say("q.model", "no-such-model-anywhere")
    check(rc == 1 and "small" in err, "B3 a model row refuses a model the tool cannot run", err[:200])
    f.say("q.max_ctx", "8000")
    f.say("q.effort", "high")
    check(f.argv() == ["--effort", "high", "--max-ctx", "8000", "hi"] or f.argv() == ["--max-ctx", "8000", "--effort", "high", "hi"], "B3 number and choice edits become flags", str(f.argv()))
    check(f.do("values", "q.effort")[1].count("\n") == 3 and "high" in f.do("values", "q.effort")[1], "B3 a choice row lists exactly its choices")
    check("small" in f.do("values", "q.model")[1] and "big" in f.do("values", "q.model")[1], "B3 a model row lists the models its tool runs")

    f = Form(rig, "agent", ["a task"])
    f.say("agent.helpers", "neon")
    f.say("agent.timeout", "30m")
    check(f.do("kind", "agent.helpers")[1].strip() == "multi" and f.argv() == ["--helpers", "neon", "--timeout", "30m", "a task"], "B4 a list row (several models) is edited as a list", str(f.argv()))
    f = Form(rig, "gemini", ["ask", "why"])
    f.say("gemini.effort", "high")
    check(f.argv() == ["ask", "--effort", "high", "why"], "B4 flags go after a subcommand word, before the prompt", str(f.argv()))
    f = Form(rig, "opencode", ["run", "fix it"])
    f.say("opencode.gcc", "core")
    check(f.argv() == ["run", "--gcc", "core", "fix it"], "B4 opencode: flags go after run", str(f.argv()))
    check(Form(rig, "q", ["history"]).init[0] == 2 and Form(rig, "review", ["show"]).init[0] == 2, "B4 a subcommand that runs no model has no form")

    # nothing lasting without a yes
    f = Form(rig, "q", ["hi"])
    f.say("q.effort", "high")
    check(not rig.settings.exists() and f.do("save")[0] == 3 and not rig.settings.exists(), "B5 save refuses without a confirmed yes and writes nothing")
    check(f.do("flow", "save")[1].strip() == "refresh" and not rig.settings.exists(), "B5 the save question with no terminal to ask on is a no")
    f3 = Form(rig, "q", ["hi"])     # nothing edited: the save key has nothing to save, so it opens no box and asks nothing
    probe = ("import sys; sys.path.insert(0, %r); import settings_form as sf; seen = []; "
             "sf.notice = lambda *a: seen.append('box'); sf.dialog = lambda *a: seen.append('ask') or 'n'; "
             "print(sf.flow('save'), seen)" % str(ROOT / "lib"))
    got = subprocess.run([sys.executable, "-c", probe], env=f3.env, capture_output=True, text=True, timeout=60)
    check(got.stdout.strip() == "refresh []", "B5 saving unchanged settings does nothing: no box, no question", got.stdout + got.stderr)
    check(f.do("flow", "quit")[1].strip() == "redraw", "B5 leaving with edits, with no terminal to ask on, does not leave")
    check(f.do("flow", "run")[1].strip() == "abort" and f.do("finish", str(f.state / "out"))[0] == 0
          and (f.state / "out").read_bytes() == b"--effort\0high\0hi\0", "B5 run writes the call's arguments NUL-separated and finishes 0")
    f2 = Form(rig, "q", ["hi"])
    check(f2.do("finish", str(f2.state / "out"))[0] == 1 and not (f2.state / "out").exists(), "B5 leaving without running writes nothing and finishes 1")
    rc = f.do("save", "--confirmed")[0]
    check(rc == 0 and tomllib.loads(rig.settings.read_text()).get("q", {}).get("effort") == "high", "B5 a confirmed save writes the setting")
    check("all saved" in f.do("header")[1] and "saved" in f.do("rows")[1], "B5 after a save the header and the row say so")
    # a saved value put back to its default removes the key
    g = Form(rig, "q", ["hi"], tables={"q": {"effort": "high"}})
    g.say("q.effort", "low")
    g.do("save", "--confirmed")
    check("effort" not in tomllib.loads(rig.settings.read_text()).get("q", {}), "B5 saving the default removes the key from the file")
    # every bool and choice row of every tool edits to a flag its tool parses
    schema_rows, _ = load_schema()
    bad_rows = []
    for tool in ("q", "see", "review", "gemini", "gpt", "agent", "opencode"):
        for r in schema_rows:
            if tool not in r["tools"] or r.get("arg") or r["key"].startswith("models.") or r["type"] not in ("bool", "choice"):
                continue
            h = Form(rig, tool, [])
            if r["type"] == "bool":
                h.do("flow", "enter", r["key"])
            else:
                h.say(r["key"], next(c for c in r["choices"] if c != str(r["default"])))
            flagged = h.argv()
            if not flagged or flagged[0] not in r["flags"]:
                bad_rows.append(f"{tool} {r['key']} -> {flagged}")
    check(not bad_rows, "B6 every bool and choice row of every tool edits to a flag its tool parses", "; ".join(bad_rows[:5]))


def b_refusal(rig):
    """No terminal: every tool's -i says why in one line and exits 2, and never waits."""
    for name, argv in (("q", ["q", "-i", "hi"]), ("see", ["see", "-i"]), ("review", ["review", "-i"]), ("gemini", ["gemini", "-i", "hi"]),
                       ("gpt", ["gpt", "-i", "hi"]), ("agent", ["agent", "run", "-i", "hi"]), ("opencode", ["opencode", "-i"])):
        t0 = time.time()
        rc, out, err = rig.run(rig.lm(*argv), timeout=20)
        check(rc == 2 and len(err.strip().splitlines()) == 1 and "needs a terminal" in err and not out and time.time() - t0 < 15,
              f"B7 {name} -i with no terminal refuses in one line and exits 2", f"rc={rc} out={out[:80]!r} err={err[:200]!r}")
    rc, out, err = rig.run(rig.lm("settings"), timeout=20)
    check(rc == 0 and "q.effort" in out, "B7 bare lm settings with no terminal prints the list, never a screen", err[:200])


def b_screens(rig):
    """The screens in a real terminal: choose, toggle, type, run, save and leave, each read from the rendered frame."""
    q = rig.lm("q", "-i", "hi")
    big = tier_names()["big"]
    s = drive(rig, q, ["", "Enter", "Down Enter", "r", ""])
    if not s:
        bad("B8 tmux is not installed, so the screens were not driven")
        return
    check("lm q: no changes" in s[0] and "effort" in s[0] and "default" in s[0], "B8 q -i opens q's settings with their sources", s[0][:300])
    check("small" in s[1] and "big" in s[1] and "find" in s[1] and "on this Mac" in s[1], "B8 enter on a model row opens a box of models, each with where it is", s[1][:600])
    check("model" in s[2] and "big" in s[2] and "edited" in s[2] and "--model big" in s[2], "B8 the pick shows as edited, with the command it makes", s[2][:400])
    chat = [b for path, b in Ollama.calls if path == "/api/chat"]
    check(chat and chat[0].get("model") == big, "B8 run starts q with the edited model", f"{[b.get('model') for b in chat]}")
    check("model big (flag)" in s[4], "B8 the picks line names the edit as a flag pick", s[4][-300:])

    s = drive(rig, q, ["", "j Enter", "j j Enter", "j Enter", "j j j j Enter", "8 0 0 0 Enter", "Escape", "y"])
    check("high" in s[2] and "edited" in s[2] and "1 change" in s[2], "B9 a choice row takes the picked value", s[2][:300])
    check(re.search(r"think\s+on\s+edited", s[3]) and "2 changes" in s[3], "B9 enter on a bool toggles it in place", s[3][:300])
    check("max ctx        8000" in s[5] and "3 changes" in s[5], "B9 a number row takes typed text", s[5][:300])
    check("Leave without running?" in s[6], "B9 escape with edits asks before leaving", s[6][:400])
    check("[status 0]" in s[7] and "left without running" in s[7] and not any(p == "/api/chat" for p, _ in Ollama.calls), "B9 leaving runs nothing and exits 0", s[7][-300:])

    s = drive(rig, q, ["", "j Enter", "j Enter", "s", "y", "Escape"])
    saved = tomllib.loads(rig.settings.read_text()) if rig.settings.exists() else {}
    check("Save these settings?" in s[3], "B10 s asks before saving, listing what changes", s[3][:400])
    check(saved.get("q", {}).get("effort") == "medium" and "saved" in s[4], "B10 y writes the setting and the row says saved", f"{saved} {s[4][:200]}")
    check("[status 0]" in s[5] and not any(p == "/api/chat" for p, _ in Ollama.calls), "B10 after a save, leaving asks nothing and runs nothing", s[5][-200:])

    s = drive(rig, rig.lm("agent", "run", "-i", "a task"), ["", "j j Enter", "Tab Tab Enter"])
    check("helpers" in s[1] and "tab mark" in s[1], "B8 a list row opens a box that marks several models", s[1][:600])
    check(re.search(r"helpers\s+\S+,\S+\s+edited", s[2]) and "--helpers" in s[2], "B8 the marked models become one comma list and its flag", s[2][:400])

    s = drive(rig, rig.lm("settings"), ["", "j j j j j j j j j Enter", "j Enter", "Escape"])
    check("NOTHING" not in s[0] and "Nothing to save" in s[0] and "MODEL CLASSES" in s[0] and "q.effort" not in s[0], "B11 lm settings opens a grouped screen over every setting", s[0][:400])
    check("effort" in s[1] and "q.effort" in s[1], "B11 enter on a setting there opens its picker", s[1][:300])
    check("[status 0]" in s[3] or "Leave with changes" in s[3], "B11 escape leaves the settings screen", s[3][-300:])


def b_boxes():
    """The edit box without a terminal: what each key does."""
    sys.path.insert(0, str(ROOT / "lib"))
    import modal

    def press(box, *keys):
        out = None
        for k in keys:
            out = box.press(k)
        return out

    models = [("small", "small"), ("big", "big"), ("kimi", "kimi")]
    b = modal.Box("m", options=models, current=["big"], free=True)
    check(press(b, "\r") == ("done", "big"), "B12 enter keeps the current value, which starts highlighted")
    b = modal.Box("m", options=models, free=True)
    press(b, "k", "i")
    check([v for v, _ in b.shown()] == ["kimi", "ki"] and press(b, "\r") == ("done", "kimi"),
          "B12 typing narrows the list, j and k included, and offers the typed name last", str(b.shown()))
    b = modal.Box("m", options=models, free=True)
    check(press(b, *"llama", "\r") == ("done", "llama"), "B12 a name in no list is kept as typed")
    b = modal.Box("m", options=[("low", "low"), ("high", "high")])
    check(press(b, "j", "\r") == ("done", "high") and b.text == "", "B12 in a fixed list j and k move")
    b = modal.Box("m", options=models, free=True, multi=True)
    check(press(b, "\t", "\t", "\r") == ("done", ["small", "big"]), "B12 tab marks and moves on, enter keeps the marks")
    for key in ("\x1b", "\x03"):
        check(press(modal.Box("m", value="x"), key) == ("cancel",), "B12 esc and ctrl-c cancel")
    b = modal.Box("n", check=lambda t: "" if t.isdigit() else "a number")
    check(press(b, *"ab", "\r") is None and b.error == "a number" and press(b, "\x15", "7", "\r") == ("done", "7"),
          "B12 a refused value keeps the box open with the reason; ctrl-u clears")
    tokens = modal.KEYS.findall("a\x1b[B\x1b")
    check(tokens == ["a", "\x1b[B", "\x1b"], "B12 an arrow is one key and a lone esc is esc", str(tokens))


def b_planner(rig):
    """With q.diy and q.web on as standing settings, the planning call plans nothing and searches nothing."""
    rc, out, err = rig.run(rig.lm("q", "hi"), tables={"q": {"diy": True, "web": False}}, timeout=45)
    chats = [b for path, b in Ollama.calls if path == "/api/chat"]
    check(rc == 0 and len(chats) == 2 and "killed" not in err, "A6 q.diy on makes one planning call and one answer, not a chain",
          f"rc={rc} calls={len(chats)} {err[-300:]}")
    for name, said, want in (("sums.csv", "a,b\n1,2\n3,4\n", "rows"), ("notes.py", "print(1)\n", "stand-in answer")):
        (rig.tmp / name).write_text(said)
        Ollama.plan = {"intent": "describe-data", "file_path": str(rig.tmp / name), "tier": "small", "reason": "a file"}
        rc, out, err = rig.run(rig.lm("q", f"what is in {rig.tmp / name}"), tables={"q": {"diy": True, "web": False}}, timeout=45)
        check(rc == 0 and want in out, f"A6 a planned table profile of {name} answers instead of refusing the question", f"rc={rc} {out[-200:]} {err[-300:]}")
    Ollama.plan = None


def b_tuned(rig):
    """A local model measured for coding work starts opencode with its own thinking level and rules page."""
    man = rig.tmp / "ollama" / "manifests" / "registry.ollama.ai" / "library" / "qwen4"
    man.mkdir(parents=True, exist_ok=True)
    (man / "35b-a3b").write_text('{"layers":[{"size":1000000,"digest":"sha256:0"}]}')
    Ollama.installed.append("qwen4:35b-a3b")

    def session(*flags, env=None):
        rig.run(rig.lm("opencode", "--gcc", "off", *flags, "run", "hi"), env=env, tables={"gemini": {"fallback_local": True}})
        cfg = json.loads((rig.recorded / "opencode-config").read_text())
        return cfg, (rig.recorded / "opencode-fallback").read_text(), after(rig.args_of("opencode"), "-m")
    setup = lambda cfg: cfg.get("provider", {}).get("ollama", {}).get("models", {}).get("qwen4:35b-a3b", {})
    cfg, fallback, model = session("-m", "qwen4")
    check(model == "ollama/qwen4:35b-a3b" and setup(cfg).get("options") == {"reasoningEffort": "low"}, "B8 opencode -m qwen4 runs the tuned setup", json.dumps(cfg)[:300])
    check([p for p in cfg["instructions"] if p.endswith("share/opencode/qwen4.md")] and Path(cfg["instructions"][-1]).is_file(), "B8 with its rules page", str(cfg["instructions"]))
    check(fallback == "false", "B8 and lm gemini may not load a second large model beside it, whatever the settings say", fallback)
    own = {"OPENCODE_CONFIG_CONTENT": json.dumps({"provider": {"ollama": {"models": {"qwen4:35b-a3b": {"options": {"reasoningEffort": "high"}}}}}})}
    cfg, _, _ = session("-m", "qwen4", env=rig.env(own))
    check(setup(cfg)["options"] == {"reasoningEffort": "high"} and setup(cfg)["limit"]["context"] > 200000, "B8 what the caller set wins over the tuned setup", json.dumps(setup(cfg)))
    man = man.parent / "muse-glimmer-1.5"
    man.mkdir()
    (man / "30b-nvfp4").write_text('{"layers":[{"size":1000000,"digest":"sha256:0"}]}')
    Ollama.installed.append("muse-glimmer-1.5:30b-nvfp4")
    cfg, _, model = session("-m", "glimmer")
    got = cfg.get("provider", {}).get("ollama", {}).get("models", {}).get("muse-glimmer-1.5:30b-nvfp4", {})
    check(model == "ollama/muse-glimmer-1.5:30b-nvfp4" and got.get("limit", {}).get("context") == 190000 and "options" not in got
          and not [p for p in cfg["instructions"] if "qwen4" in p], "B8 opencode -m glimmer runs as it was tested: its context, no rules page", json.dumps(cfg)[:300])
    cfg, _, _ = session("-m", "code")
    check("provider" not in cfg and not [p for p in cfg["instructions"] if "qwen4" in p], "B8 a model with no setup of its own gets none", json.dumps(cfg)[:300])
    sys.path.insert(0, str(ROOT / "lib"))
    import ocserve
    served = ocserve.config("ollama/qwen4:35b-a3b", "off", str(rig.tmp))
    check(setup(served).get("options") == {"reasoningEffort": "low"} and served["instructions"][-1].endswith("qwen4.md"), "B8 the server lm net reaches gets the same setup", json.dumps(served)[:300])


def b_names(rig):
    """A model name is checked before it is saved, and lm says where it comes from."""
    lm = rig.lm
    saved = lambda: tomllib.loads(rig.settings.read_text()).get("models", {}).get("code") if rig.settings.exists() else None
    name = tier_names()["code"]
    rc, out, err = rig.run(lm("settings", "set", "models.code", "zz-seer:1b"))
    check(rc == 0 and saved() == "zz-seer:1b" and "on this Mac, Ollama" in err and "warning" not in err, "C1 an installed model is saved with its source", err[:300])
    rc, out, err = rig.run(lm("settings", "set", "models.code", "zz-downloadable"))
    check(rc == 0 and saved() == "zz-downloadable" and "5 GB" in err and "lm download start zz-downloadable" in err and "warning" in err,
          "C1 a model that is only online shows its download size and warns; a pipe still saves", err[:400])
    rc, out, err = rig.run(lm("settings", "set", "models.code", "zz-nowhere"))
    check(rc == 0 and "not found" in err and "warning" in err, "C1 a name no site has is said to be not found", err[:300])
    rc, out, err = rig.run(lm("settings", "set", "models.code", "zz-nowhere"),
                           env=rig.env({"LM_BROWSE_REGISTRY": "http://127.0.0.1:9", "LM_BROWSE_HF": "http://127.0.0.1:9"}))
    check(rc == 0 and "could not be reached" in err, "C1 when the sites cannot be asked, lm says so instead of not found", err[:300])
    rc, out, err = rig.run(lm("settings", "set", "gemini.model", "neon"))
    check(rc == 0 and "leaves this Mac" in err and "Gemini API" in err, "C1 a cloud model names its provider", err[:300])
    rc, out, err = rig.run(lm("settings", "set", "q.max_ctx", "1.5"))
    check(rc == 2 and "whole number" in err and "no upper limit" in err, "C2 a number is refused with its limits", err[:300])

    ask = lm("settings", "set", "models.code", "zz-nowhere")
    s = drive(rig, ask, ["", "n"])
    if not s:
        return bad("C3 tmux is not installed, so the screens were not driven")
    check("Save it anyway?" in s[0] and "nothing changed" in s[1] and saved() is None, "C3 on a terminal an unknown name is asked about; no writes nothing", s[1][-300:])

    # small is the first row of lm settings; max ctx is fourteen rows below it
    s = drive(rig, lm("settings"), ["", "Enter", "-l zz-downloadable", "Enter", "n", "j j j j j j j j j j j j j j Enter",
                                    "-l abc", "Enter", "C-c", "Enter", "-l 42", "Enter", "C-c", "n"], settle=1.5)
    check("models.small" in s[1] and "find" in s[1], "C4 enter opens a box over the screen", s[1][:400])
    check("This will not run yet" in s[3] and "5 GB" in s[3], "C4 a typed name is looked up and shown before it is kept", s[3][:600])
    check("edited" not in s[4], "C4 n keeps the old value", s[4][:300])
    check("takes a whole number, not" not in s[6] and "takes a whole number" in s[7] and "'abc'" in s[7].replace("\n", " "),
          "C4 a bad number stays in the box with the reason", s[7][:900])
    check("╭" not in s[8] and "max ctx        16000" in s[8], "C4 ctrl-c closes the box, changes nothing and leaves the screen up", s[8][:600])
    check(re.search(r"max ctx\s+42\s+edited", s[11]), "C4 a typed number is kept", s[11][:900])
    check("Leave with changes not saved?" in s[12], "C4 ctrl-c on the screen asks before leaving with edits", s[12][:900])
    check("[status 0]" in s[13] and saved() is None, "C4 leaving without saving writes nothing", s[13][-200:])


def main():
    global STRIP
    if not SCHEMA.exists():
        bad(f"lib/settings.toml does not exist ({SCHEMA})")
        return finish()
    rows = static_checks()
    drift_checks()
    STRIP = {r["env"] for r in rows} | {"LM_SETTINGS_LOADED", "LM_SETTINGS_APPLIED", "LM_PICKS_SHOWN", "LM_PROGRESS", "LM_QUIET",
                                         "LM_FORCE_COLOR", "OPENCODE_CONFIG_CONTENT", "LM_SETTINGS_FILE", "GEMINI_MODELS", "GPT_MODELS"}
    rig = Rig()
    try:
        a5(rig)
        a3(rig, rows)
        own_calls(rig)
        a4(rig)
        render(rig)
        b_steps(rig)
        b_tuned(rig)
        b_refusal(rig)
        b_screens(rig)
        b_boxes()
        b_names(rig)
        b_planner(rig)
    finally:
        rig.close()
    return finish()


def finish():
    if FAILS:
        for f in FAILS:
            print("FAIL " + f)
        print(f"\nsettings-contract: {len(FAILS)} failure(s), {PASSES} checks passed")
        return 1
    print(f"settings-contract: {PASSES} checks, every one held")
    return 0


if __name__ == "__main__":
    sys.exit(main())
