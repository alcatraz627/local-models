#!/usr/bin/env python3
"""Starts and stops Claude Code's and Codex's remote-control servers on this Mac, for a lease.

With one running, the owner can work on this Mac from the Claude app, claude.ai/code or the
ChatGPT app. Each server is an on-demand LaunchAgent (gcc-claude-rc, gcc-codex-rc), off at
login, listed in Switchboard, and it ends by itself when its lease runs out. The phone starts
and stops them through the csync Mac agent's signed rows, which run this same command.

Usage: lm rc status [--json] · lm rc start claude|codex [--for 8h] [--dir ~/Code] [--json]
       lm rc stop claude|codex|all [--yes] [--json]
"""
import json
import os
import pathlib
import plistlib
import re
import signal
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cache import confirm  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
UID = os.getuid()
AGENTS = pathlib.Path(os.environ.get("LM_RC_AGENTS") or pathlib.Path.home() / "Library" / "LaunchAgents")
STATE = pathlib.Path(os.environ.get("LM_RC_HOME") or pathlib.Path.home() / ".config" / "lm" / "rc")
LAUNCHCTL = os.environ.get("LM_RC_LAUNCHCTL") or "launchctl"
PGREP = os.environ.get("LM_RC_PGREP") or "pgrep"
PM2 = os.environ.get("LM_RC_PMBIN") or "pm2"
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


def ours_running(name):
    """True while the server lm rc started (its LaunchAgent) runs."""
    r = ctl("print", f"gui/{UID}/{SERVERS[name]['label']}")
    return r.returncode == 0 and bool(re.search(r"^\s*state = running", r.stdout, re.M))


def others(name):
    """The same kind of server started some other way (pm2, the Codex app, by hand), as
    [{"pid", "by"}], where "by" names the parent process. None when the process list could not be read."""
    try:
        r = subprocess.run([PGREP, "-f", SERVERS[name]["pattern"]], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode not in (0, 1):
        return None
    found = []
    for pid in r.stdout.split():
        p = subprocess.run(["ps", "-o", "ppid=", "-p", pid], capture_output=True, text=True, timeout=5).stdout.strip()
        by = subprocess.run(["ps", "-o", "command=", "-p", p], capture_output=True, text=True, timeout=5).stdout.strip() if p else ""
        # "PM2 v7.0.1: God Daemon (/Users/...)" reads as "PM2 v7.0.1: God Daemon"; a path reads as its file name.
        by = by.split(" (")[0]
        by = os.path.basename(by.split()[0]) if by.startswith("/") else by
        found.append({"pid": int(pid), "by": "launchd" if p == "1" else (by or "unknown")})
    return found


def running(name):
    """True when any such server runs (started here or not), False when none, None when unknown."""
    if ours_running(name):
        return True
    found = others(name)
    return None if found is None else bool(found)


def status():
    out = {}
    for name, s in SERVERS.items():
        ours = ours_running(name)
        found = [] if ours else others(name)
        out[name] = {"running": True if ours else (None if found is None else bool(found)), "ours": ours,
                     "others": found or [], "installed": installed(name), "what": s["what"]}
    return out


def who(found):
    return ", ".join("pid %s under %s" % (f["pid"], f["by"]) for f in found)


def elsewhere(found):
    """One plain line naming a server lm rc did not start."""
    return "running outside lm rc (" + ", ".join(f"pid {f['pid']} under {f['by']}" for f in found) + ")"


def start(name, lease, folder):
    if not LEASE.match(lease):
        raise RcError("bad_lease", f"--for takes a time like 8h, 90m or 1d, not '{lease}'")
    folder = os.path.abspath(os.path.expanduser(folder))
    if not os.path.isdir(folder):
        raise RcError("no_such_folder", f"{folder} is not a folder")
    if ours_running(name):
        return {"name": name, "started": False, "running": True, "note": "already running"}
    found = others(name)
    if found:
        # One server already answers the app; a second would only split the sessions between them.
        return {"name": name, "started": False, "running": True, "ours": False, "note": "already " + elsewhere(found)}
    install(name)
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / f"{name}.env").write_text(f"LM_RC_LEASE={lease}\nLM_RC_DIR='{folder}'\n")
    r = ctl("kickstart", f"gui/{UID}/{SERVERS[name]['label']}")
    if r.returncode != 0:
        raise RcError("start_failed", f"launchd would not start {SERVERS[name]['label']}: {r.stderr.strip()[:200]}", 1)
    return {"name": name, "started": True, "running": True, "lease": lease, "dir": folder}


def pm2_name(pid):
    """The pm2 process name that runs PID (or whose child PID is), or None when pm2 does not know it."""
    try:
        r = subprocess.run([PM2, "jlist"], capture_output=True, text=True, timeout=15)
        procs = json.loads(r.stdout[r.stdout.index("["):])
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    ppid = subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True, text=True, timeout=5).stdout.strip()
    return next((p["name"] for p in procs if str(p.get("pid")) in (str(pid), ppid)), None)


def stop_other(name, found):
    """Stop a server some other tool started: `pm2 stop` when pm2 runs it (a kill would only be restarted), else end its process."""
    for f in found:
        label = pm2_name(f["pid"])
        if label:
            subprocess.run([PM2, "stop", label], capture_output=True, text=True, timeout=30)
        else:
            try:
                os.kill(f["pid"], signal.SIGTERM)
            except ProcessLookupError:
                pass
    for _ in range(40):
        if not others(name):
            return
        time.sleep(0.5)
    raise RcError("stop_failed", f"{SERVERS[name]['what']} is still running 20 s after the stop", 1)


def stop(name, yes=False, as_json=False):
    """Stop the server for NAME, whoever started it. One another tool started needs a yes first."""
    was = ours_running(name)
    if was:
        ctl("kill", "TERM", f"gui/{UID}/{SERVERS[name]['label']}")
        # Stopped means gone: the server takes a few seconds to close its sessions.
        for _ in range(40):
            if not ours_running(name):
                break
            time.sleep(0.5)
        if ours_running(name):
            raise RcError("stop_failed", f"{SERVERS[name]['what']} is still running 20 s after the stop", 1)
    found = others(name)
    if not found:
        return {"name": name, "stopped": was, "note": None if was else "was not running"}
    if not yes and (as_json or not (sys.stdin.isatty() and sys.stdout.isatty())):
        raise RcError("needs_yes", f"{name} runs outside lm rc ({who(found)}); add --yes to stop it")
    if not yes and not confirm(f"Stop {SERVERS[name]['what']}, running outside lm rc?"):
        return {"name": name, "stopped": was, "note": "left running"}
    stop_other(name, found)
    return {"name": name, "stopped": True}


def usage():
    """The help screen, in the shape every lm tool uses (lib/helpfmt.py)."""
    sys.path.insert(0, str(ROOT / "lib"))
    from helpfmt import Screen, color_on
    sc = Screen(color=color_on(), show_all="--all" in sys.argv, cmd_all="lm rc -h --all")
    sc.title("lm rc", "start or stop the Claude Code and Codex remote servers on this Mac")
    sc.section("USAGE")
    sc.row("usage", "lm rc status", "whether each server runs (also bare lm rc)")
    sc.row("usage", "lm rc start claude|codex", "start one for a lease, in a folder")
    sc.row("usage", "lm rc stop claude|codex|all", "stop now, whoever started it, and wait until it has stopped")
    sc.section("EXAMPLES")
    sc.row("example", "lm rc start claude", "reach this Mac from the Claude app for 8 hours")
    sc.row("example", "lm rc start codex --for 2h", "the Codex daemon for two hours")
    sc.row("example", "lm rc stop all", "stop both", hidden=True)
    sc.section("OPTIONS")
    sc.row("option", "--for T", "how long it runs: 8h, 90m or 1d (default 8h), then it stops")
    sc.row("option", "--dir PATH", "the folder new sessions open in (default ~/Code)")
    sc.row("option", "--yes", "stop a server another tool started without asking (pm2 gets pm2 stop)")
    sc.row("option", "--json", "{ok, result} on stdout, for scripts and the phone")
    sc.section("NOTES")
    sc.note("Each server is an on-demand LaunchAgent, off at login and listed in Switchboard. "
            "The phone starts and stops them through csync's signed rows, which run this command.")
    sc.note("A running server lets your Claude or ChatGPT account drive sessions in that folder.")
    return "\n".join(sc.render())


def main(argv):
    as_json = "--json" in argv
    yes = "--yes" in argv
    args = [a for a in argv if a not in ("--json", "--all", "--yes")]
    if any(a in ("-h", "--help") for a in args):
        print(usage())
        return 0
    if not args:
        args = ["status"]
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
            out = [start(n, opts["--for"], opts["--dir"]) if verb == "start" else stop(n, yes, as_json) for n in names]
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
            where = " · " + elsewhere(row["others"]) if row["others"] else ""
            print(f"{name:7} {word:8} {row['what']}{where}")
    else:
        for row in out:
            note = row.get("note") or (f"for {row['lease']} in {row['dir']}" if row.get("started") else "stopped")
            print(f"{row['name']}: {note}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
