"""Runs code a model wrote, where it can do no harm.

Every program starts in a macOS sandbox: no network unless asked for, writes only inside its own
folder, no view of the owner's home folder or of this eval's answers, a time limit, and a memory
limit (the Mac also holds a 30 GB model while this runs). The environment is built from nothing,
so no token in the caller's shell can reach it.
"""
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

ARENA = Path(__file__).resolve().parent
REPO = ARENA.parents[1]
HOME = Path.home()
# Outside every git repo, so an agent never finds this project's AGENTS.md or history.
WORK = Path("/private/tmp/lm-arena")
PATH = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
MEM_LIMIT_MB = 3000


def quote(p):
    return '"' + str(p).replace("\\", "\\\\").replace('"', '\\"') + '"'


def profile(writable, network="none", hide_home=True, readable=()):
    """Sandbox rules. A later rule wins over an earlier one."""
    rules = ["(version 1)", "(allow default)"]
    if network != "open":
        rules.append("(deny network*)")
    if network == "local":
        rules += ['(allow network-outbound (remote ip "localhost:*"))', '(allow network-inbound (local ip "localhost:*"))',
                  '(allow network-bind (local ip "localhost:*"))', "(allow network* (remote unix-socket))",
                  "(allow network* (local unix-socket))", '(deny network-outbound (regex #"docker\\.sock$"))']
    rules.append("(deny file-write*)")
    rules.append('(allow file-write* (subpath "/dev") ' + " ".join(f"(subpath {quote(os.path.realpath(w))})" for w in writable) + ")")
    if hide_home:
        rules.append(f"(deny file-read-data (subpath {quote(HOME)}))")
        for r in readable:
            rules.append(f"(allow file-read* (subpath {quote(os.path.realpath(r))}))")
    # The hidden tests and reference solutions live here, whatever else is readable.
    rules.append(f"(deny file-read* (subpath {quote(REPO)}))")
    # A job handed to launchd or cron, or another app, would run outside these rules.
    rules.append('(deny process-exec* (literal "/bin/launchctl") (literal "/usr/bin/crontab") (literal "/usr/bin/at"))')
    rules += ["(deny lsopen)", "(deny appleevent-send)"]
    return "\n".join(rules)


def fresh(tag="x"):
    """A new empty work folder."""
    WORK.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=re.sub(r"[^A-Za-z0-9_-]+", "-", tag) + "-", dir=WORK))


def discard(folder):
    """Remove a work folder this module made. Refuses any other path."""
    folder = Path(os.path.realpath(folder))
    if WORK in folder.parents:
        shutil.rmtree(folder, ignore_errors=True)


def group_rss_mb(pgid):
    out = subprocess.run(["/bin/ps", "-axo", "pgid=,rss="], capture_output=True, text=True).stdout
    return sum(int(r) for g, r in (l.split() for l in out.splitlines() if len(l.split()) == 2) if int(g) == pgid) // 1024


def kill_group(proc):
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proc.pid, sig)
        except (ProcessLookupError, PermissionError):
            return
        time.sleep(0.3)


def run(cmd, cwd, timeout, env=None, writable=(), network="none", hide_home=True, readable=(), stop=None,
        mem_mb=MEM_LIMIT_MB, sandbox=True, home=None):
    """Run cmd confined. Returns {rc, out, err, secs, stopped}; stopped is None, 'time', 'memory' or
    whatever the stop() callback said."""
    cwd = Path(os.path.realpath(cwd))
    full_env = {"PATH": PATH, "HOME": str(home or cwd), "TMPDIR": str(cwd), "LANG": "en_US.UTF-8", "TERM": "dumb",
                "PYTHONDONTWRITEBYTECODE": "1", **(env or {})}
    if sandbox:
        cmd = ["/usr/bin/sandbox-exec", "-p", profile([cwd, *writable], network, hide_home, readable), *cmd]
    started, stopped = time.monotonic(), None
    logs = fresh("log")
    try:
        with open(logs / "out", "wb") as fo, open(logs / "err", "wb") as fe:
            proc = subprocess.Popen([str(c) for c in cmd], cwd=cwd, env=full_env, stdin=subprocess.DEVNULL, stdout=fo, stderr=fe,
                                    start_new_session=True)
            next_mem = started + 1
            while proc.poll() is None:
                now = time.monotonic()
                if now - started > timeout:
                    stopped = "time"
                elif stop and stop():
                    stopped = stop()
                elif now > next_mem:
                    next_mem = now + 1
                    if group_rss_mb(proc.pid) > mem_mb:
                        stopped = "memory"
                if stopped:
                    break
                time.sleep(0.02 if now - started < 2 else 0.1)
            # Also sweeps up anything the program left running in its group.
            kill_group(proc)
            proc.wait()
        read = lambda n: (logs / n).read_bytes()[:20_000_000].decode("utf-8", "replace")
        return {"rc": proc.returncode, "out": read("out"), "err": read("err"), "secs": time.monotonic() - started, "stopped": stopped}
    finally:
        discard(logs)
