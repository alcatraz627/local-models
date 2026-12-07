#!/usr/bin/env python3
"""Starts and stops Claude Code's and Codex's remote-control servers on this Mac, for a lease.

With one running, the owner can work on this Mac from the Claude app, claude.ai/code or the
ChatGPT app. Each server is an on-demand LaunchAgent (gcc-claude-rc, gcc-codex-rc), off at
login, listed in Switchboard, and it ends by itself when its lease runs out. The phone starts
and stops them through the csync Mac agent's signed rows, which run this same command.

Usage: lm rc status [--json] · lm rc start claude|codex [--for 8h] [--dir ~/Code] [--json]
       lm rc stop claude|codex|all [--json]
"""
import json
import os
import pathlib
import plistlib
import re
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
UID = os.getuid()
AGENTS = pathlib.Path(os.environ.get("LM_RC_AGENTS") or pathlib.Path.home() / "Library" / "LaunchAgents")
STATE = pathlib.Path(os.environ.get("LM_RC_HOME") or pathlib.Path.home() / ".config" / "lm" / "rc")
LAUNCHCTL = os.environ.get("LM_RC_LAUNCHCTL") or "launchctl"
LOGS = pathlib.Path.home() / ".claude" / "logs" / "launchd"
SERVERS = {
    "claude": {"label": "com.alcatraz.gcc-claude-rc", "launcher": ROOT / "scripts" / "gcc-claude-rc",
               "pattern": r"claude.* remote-control", "what": "Claude Code Remote Control"},
    "codex": {"label": "com.alcatraz.gcc-codex-rc", "launcher": ROOT / "scripts" / "gcc-codex-rc",
              "pattern": r"codex.* (remote-control|app-server .*--listen)", "what": "Codex remote control"},
}
LEASE = re.compile(r"^(\d+[dhm])+$")


class RcError(Exception):
    def __init__(self, code, plain, exit_code=2):
        super().__init__(plain)
        self.code, self.plain, self.exit_code = code, plain, exit_code


def ctl(*args):
    return subprocess.run([LAUNCHCTL, *args], capture_output=True, text=True, timeout=30)


def plist_path(name):
    return AGENTS / (SERVERS[name]["label"] + ".plist")


def installed(name):
    return plist_path(name).exists() and ctl("print", f"gui/{UID}/{SERVERS[name]['label']}").returncode == 0


def install(name):
    """Write and load the LaunchAgent (not started), and list it with the gcc scheduler. Idempotent."""
    s = SERVERS[name]
    if installed(name):
        return False
    LOGS.mkdir(parents=True, exist_ok=True)
    AGENTS.mkdir(parents=True, exist_ok=True)
    short = s["label"].split(".")[-1]
    with open(plist_path(name), "wb") as f:
        plistlib.dump({"Label": s["label"], "ProgramArguments": [str(s["launcher"])], "RunAtLoad": False,
                       "KeepAlive": False, "ProcessType": "Interactive",
                       "StandardOutPath": str(LOGS / f"{short}.out.log"),
                       "StandardErrorPath": str(LOGS / f"{short}.err.log")}, f)
    r = ctl("bootstrap", f"gui/{UID}", str(plist_path(name)))
    if r.returncode != 0 and "already" not in (r.stderr or "").lower():
        raise RcError("install_failed", f"launchd would not load {s['label']}: {r.stderr.strip()[:200]}", 1)
    if not os.environ.get("LM_RC_AGENTS"):
        # Switchboard lists what the gcc scheduler knows; register once, quietly.
        scheduler = pathlib.Path.home() / ".claude" / "scripts" / "schedule" / "schedule.sh"
        if scheduler.exists():
            subprocess.run(["bash", str(scheduler), "register", str(plist_path(name))], capture_output=True, timeout=60)
    return True


def running(name):
    """True when the server runs (started here or by hand), False when not, None when unknown."""
    r = ctl("print", f"gui/{UID}/{SERVERS[name]['label']}")
    if r.returncode == 0 and re.search(r"^\s*state = running", r.stdout, re.M):
        return True
    try:
        code = subprocess.run(["pgrep", "-f", SERVERS[name]["pattern"]], capture_output=True, timeout=5).returncode
    except (OSError, subprocess.SubprocessError):
        return None
    return {0: True, 1: False}.get(code)


def status():
    return {name: {"running": running(name), "installed": installed(name), "what": s["what"]}
            for name, s in SERVERS.items()}


def start(name, lease, folder):
    if not LEASE.match(lease):
        raise RcError("bad_lease", f"--for takes a time like 8h, 90m or 1d, not '{lease}'")
    folder = os.path.abspath(os.path.expanduser(folder))
    if not os.path.isdir(folder):
        raise RcError("no_such_folder", f"{folder} is not a folder")
    if running(name):
        return {"name": name, "started": False, "running": True, "note": "already running"}
    install(name)
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / f"{name}.env").write_text(f"LM_RC_LEASE={lease}\nLM_RC_DIR='{folder}'\n")
    r = ctl("kickstart", f"gui/{UID}/{SERVERS[name]['label']}")
    if r.returncode != 0:
        raise RcError("start_failed", f"launchd would not start {SERVERS[name]['label']}: {r.stderr.strip()[:200]}", 1)
    return {"name": name, "started": True, "running": True, "lease": lease, "dir": folder}


def stop(name):
    was = running(name)
    if installed(name):
        ctl("kill", "TERM", f"gui/{UID}/{SERVERS[name]['label']}")
    # Stopped means gone: the server takes a few seconds to close its sessions.
    for _ in range(40):
        if not was or running(name) is False:
            break
        time.sleep(0.5)
    still = was and running(name)
    if still:
        raise RcError("stop_failed", f"{SERVERS[name]['what']} is still running 20 s after the stop", 1)
    return {"name": name, "stopped": bool(was), "note": None if was else "was not running"}


def main(argv):
    as_json = "--json" in argv
    args = [a for a in argv if a != "--json"]
    if not args or args[0] in ("-h", "--help", "help"):
        print(__doc__.strip())
        return 0
    verb, rest = args[0], args[1:]
    opts = {"--for": "8h", "--dir": str(pathlib.Path.home() / "Code")}
    names = []
    i = 0
    while i < len(rest):
        if rest[i] in opts and i + 1 < len(rest):
            opts[rest[i]] = rest[i + 1]
            i += 2
            continue
        names.append(rest[i])
        i += 1
    try:
        if verb == "status":
            out = status()
        elif verb in ("start", "stop"):
            if not names:
                raise RcError("invalid_args", f"lm rc {verb} needs claude or codex")
            if names == ["all"] and verb == "stop":
                names = list(SERVERS)
            bad = [n for n in names if n not in SERVERS]
            if bad:
                raise RcError("invalid_args", f"no server called '{bad[0]}'; the servers are claude and codex")
            out = [start(n, opts["--for"], opts["--dir"]) if verb == "start" else stop(n) for n in names]
        else:
            raise RcError("invalid_args", f"lm rc has status, start and stop, not '{verb}'")
    except RcError as e:
        print(json.dumps({"ok": False, "code": e.code, "plain": e.plain}) if as_json else f"lm rc: {e.plain}",
              file=sys.stdout if as_json else sys.stderr)
        return e.exit_code
    if as_json:
        print(json.dumps({"ok": True, "result": out}))
    elif verb == "status":
        for name, row in out.items():
            word = {True: "running", False: "stopped", None: "unknown"}[row["running"]]
            print(f"{name:7} {word:8} {row['what']}")
    else:
        for row in out:
            note = row.get("note") or (f"for {row['lease']} in {row['dir']}" if row.get("started") else "stopped")
            print(f"{row['name']}: {note}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
