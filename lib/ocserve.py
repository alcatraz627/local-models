#!/usr/bin/env python3
"""Keeps one opencode server running on this Mac for a lease, so approved devices can drive it.

The server listens on this machine only, with a password nobody else sees. Other devices reach
it through lm net (/v1/oc/...), which lets in only devices the owner approved and marked as
managers, logs every request, and adds the password itself. Every session on it carries the
gcc pack and the hook gate, as lm opencode does. It stops at the end of its lease or on stop.

Usage: lm opencode serve [--for 8h] [--dir ~/Code] [-m MODEL] [--gcc full|core|off]
       lm opencode serve status [--json] · lm opencode serve stop
"""
import base64
import contextlib
import json
import os
import pathlib
import re
import secrets
import signal
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
HOME = pathlib.Path(os.environ.get("LM_OC_SERVE_HOME") or pathlib.Path.home() / ".config" / "lm" / "oc-serve")
STATE = HOME / "state.json"
LEASE = re.compile(r"^(\d+)([dhm])$")


def lease_secs(text):
    m = LEASE.match(text or "")
    if not m:
        raise SystemExit(f"lm opencode serve: --for takes a time like 8h, 90m or 1d, not '{text}'")
    return int(m.group(1)) * {"d": 86400, "h": 3600, "m": 60}[m.group(2)]


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except (OSError, TypeError):
        return False


def read_lease():
    """The running server's lease, or None when none runs (no file, its keeper gone, or expired)."""
    try:
        st = json.loads(STATE.read_text())
    except (OSError, ValueError):
        return None
    if not alive(st.get("pid")) or st.get("until", 0) < time.time():
        return None
    # A reused pid is not our keeper: only then would the password go to whatever holds the port.
    try:
        cmd = subprocess.run(["ps", "-p", str(st["pid"]), "-o", "command="], capture_output=True, text=True,
                             timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    if "ocserve.py _keep" not in cmd:
        return None
    st["auth"] = "Basic " + base64.b64encode(f"opencode:{st['password']}".encode()).decode()
    return st


def config(model, gcc, folder):
    sys.path.insert(0, str(ROOT / "lib"))
    import gccpack
    cfg = {"instructions": gccpack.files(gcc, folder) if gcc != "off" else [],
           "plugin": [str(ROOT / "share" / "opencode" / "lm-gate")]}
    # With no model given, the code tier: opencode's own config can name one that is gone.
    import models
    cfg["model"] = model or "ollama/" + models.config()["CODE_MODEL"]
    if cfg["model"].startswith("ollama/"):
        setup = models.opencode_setup(cfg["model"].split("/", 1)[1])
        cfg["instructions"] = cfg["instructions"] + setup.pop("instructions", [])
        cfg.update(setup)
    return cfg


def keep(secs, folder, model, gcc):
    """The keeper: start the server, publish its lease, hold it until the lease ends or a stop."""
    HOME.mkdir(parents=True, exist_ok=True)
    password = secrets.token_urlsafe(32)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("OPENCODE_", "LM_GATE"))}
    env.update({"OPENCODE_PASSWORD": password, "OPENCODE_CLIENT": "lm-opencode-serve",
                "OPENCODE_CONFIG_CONTENT": json.dumps(config(model, gcc, folder)), "LM_GATE_HEADLESS": "1"})
    log = open(HOME / "server.log", "w")
    # Its sessions can run on any model, so the whole server runs under lm guard.
    proc = subprocess.Popen([sys.executable, str(ROOT / "lib" / "guard.py"), "run", "--tool", "opencode serve", "--model", model or "", "--",
                             "opencode", "serve", "--stdio", "--port", "0", "--hostname", "127.0.0.1"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, env=env, cwd=folder,
                            start_new_session=True)
    try:
        url = json.loads(proc.stdout.readline().decode())["url"]
    except (ValueError, KeyError):
        proc.kill()
        sys.exit(1)
    until = time.time() + secs
    fd = os.open(STATE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"pid": os.getpid(), "server_pid": proc.pid, "url": url, "password": password, "until": until,
                   "dir": folder, "model": model or "", "gcc": gcc, "started": time.time()}, f)
    stopping = []
    signal.signal(signal.SIGTERM, lambda *_: stopping.append(1))
    signal.signal(signal.SIGINT, lambda *_: stopping.append(1))
    while not stopping and time.time() < until and proc.poll() is None:
        time.sleep(1)
    try:
        STATE.unlink()
    except OSError:
        pass
    proc.stdin.close()   # opencode ends its server when stdin closes
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)


def start(argv):
    opts = {"--for": "8h", "--dir": str(pathlib.Path.home() / "Code"), "-m": "", "--gcc": "full"}
    i = 0
    while i < len(argv):
        if argv[i] in opts and i + 1 < len(argv):
            opts[argv[i]] = argv[i + 1]
            i += 2
            continue
        raise SystemExit(f"lm opencode serve: unexpected '{argv[i]}'")
    secs = lease_secs(opts["--for"])
    folder = os.path.abspath(os.path.expanduser(opts["--dir"]))
    if not os.path.isdir(folder):
        raise SystemExit(f"lm opencode serve: {folder} is not a folder")
    if opts["--gcc"] not in ("full", "core", "off"):
        raise SystemExit(f"lm opencode serve: --gcc takes full, core or off, not '{opts['--gcc']}'")
    HOME.mkdir(parents=True, exist_ok=True)
    # One start at a time: two at once would leave a server nobody can see or stop.
    lock = HOME / "start.lock"
    with contextlib.suppress(OSError):
        if time.time() - lock.stat().st_mtime > 60:
            lock.unlink()
    try:
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except FileExistsError:
        print("lm opencode serve: another start is under way", file=sys.stderr)
        return 1
    try:
        return spawn(opts, secs, folder)
    finally:
        with contextlib.suppress(OSError):
            lock.unlink()


def spawn(opts, secs, folder):
    if read_lease():
        print("lm opencode serve: already running (lm opencode serve status)")
        return 0
    subprocess.Popen([sys.executable, __file__, "_keep", str(secs), folder, opts["-m"], opts["--gcc"]],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=open(HOME / "keeper.log", "w"),
                     start_new_session=True)
    for _ in range(60):
        if read_lease():
            print(f"serving {folder} for {opts['--for']}")
            return 0
        time.sleep(0.5)
    print(f"lm opencode serve: the server did not start; see {HOME / 'server.log'}", file=sys.stderr)
    return 1


def stop():
    st = read_lease()
    if not st:
        print("not running")
        return 0
    os.kill(st["pid"], signal.SIGTERM)
    for _ in range(40):
        if not alive(st["pid"]):
            print("stopped")
            return 0
        time.sleep(0.5)
    print("lm opencode serve: still running 20 s after the stop", file=sys.stderr)
    return 1


def status(as_json):
    st = read_lease()
    out = {"running": bool(st)}
    if st:
        out.update({k: st[k] for k in ("dir", "model", "gcc")}, ends_in_min=round((st["until"] - time.time()) / 60))
    if as_json:
        print(json.dumps(out))
    elif st:
        print(f"running · {st['dir']} · {st['model'] or 'default model'} · ends in {out['ends_in_min']} min")
    else:
        print("not running")
    return 0


def main(argv):
    if argv[:1] == ["_keep"]:
        keep(int(argv[1]), argv[2], argv[3], argv[4])
        return 0
    if any(a in ("-h", "--help") for a in argv):
        print(__doc__.strip())
        return 0
    if argv[:1] == ["stop"]:
        return stop()
    if argv[:1] == ["status"]:
        return status("--json" in argv)
    return start(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
