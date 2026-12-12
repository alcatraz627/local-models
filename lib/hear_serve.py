#!/usr/bin/env python3
"""Keeps the speech model loaded, so `lm hear` answers without loading it first.

`lm warm on hear [TIME]` starts it and `lm warm off hear` stops it; it also stops itself when its
time is up. It listens on a private socket under ~/.config/lm (LM_HEAR_HOME moves it), never on
the network, and reads one recording at a time.

    hear_serve.py start SECONDS|forever [--json] | stop | status [--json]
"""
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

LIB = Path(__file__).resolve().parent
ROOT = LIB.parent
START_SECS = 120     # a first load after a restart reads the model from disk


def home() -> Path:
    return Path(os.environ.get("LM_HEAR_HOME") or os.path.expanduser("~/.config/lm"))


def sock_path() -> str:
    return str(home() / "hear.sock")


def ask(message: dict, timeout: float = 600):
    """The server's reply, or None when no server answers, which a caller treats as "do it yourself"."""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(sock_path())
        s.sendall(json.dumps(message).encode() + b"\n")
        with s.makefile("rb") as f:
            line = f.readline()
        return json.loads(line) if line else None
    except (OSError, ValueError):
        return None
    finally:
        s.close()


def load():
    """The transcriber, ready: loaded and run once on silence so the first real clip is not the slow one.

    LM_HEAR_FAKE stands in for the model in tests, so they need no speech libraries.
    """
    if os.environ.get("LM_HEAR_FAKE"):
        return "stand-in", lambda wav, context: [{"start": 0.0, "end": 1.0, "text": f"heard {Path(wav).name} {context}".strip()}]
    sys.path.insert(0, str(LIB))
    import mlx.core as mx
    import hear
    model = hear.load_model("words")
    mx.set_cache_limit(256 * 1024**2)     # hold the weights, not the scratch memory of the last clip

    def run(wav, context):
        segs, _ = hear.run_model(model, "words", Path(wav), context)
        mx.clear_cache()
        return segs

    with tempfile.NamedTemporaryFile(suffix=".wav") as f:
        with wave.open(f.name, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(b"\0\0" * 16000)
        run(f.name, "")
    return hear.MODELS["words"], run


def serve(until: float) -> int:
    """Load, then answer until the time is up (0 means no end) or a stop arrives."""
    t0 = time.time()
    name, run = load()
    state = {"pid": os.getpid(), "model": name, "until": until, "load_s": round(time.time() - t0, 2),
             "started": time.time(), "served": 0}
    home().mkdir(parents=True, exist_ok=True)
    path = sock_path()
    if os.path.exists(path):
        os.unlink(path)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    old = os.umask(0o077)
    server.bind(path)
    os.umask(old)
    server.listen(8)
    server.settimeout(1.0)
    stopping = []
    signal.signal(signal.SIGTERM, lambda *_: stopping.append(True))
    try:
        while not stopping and not (state["until"] and time.time() >= state["until"]):
            try:
                conn, _ = server.accept()
            except socket.timeout:
                continue
            with conn:
                conn.settimeout(30)
                try:
                    with conn.makefile("rb") as f:
                        msg = json.loads(f.readline())
                    op = msg.get("op")
                    if op == "words":
                        t = time.time()
                        segs = run(msg["wav"], msg.get("context", ""))
                        state["served"] += 1
                        reply = {"ok": True, "segments": segs, "asr_ms": int((time.time() - t) * 1000), "model": name}
                    elif op == "lease":
                        state["until"] = msg["until"]
                        reply = {"ok": True, **state}
                    elif op == "stop":
                        stopping.append(True)
                        reply = {"ok": True}
                    else:
                        reply = {"ok": True, **state}
                except Exception as e:      # one bad recording must not take the service down
                    reply = {"ok": False, "error": f"{type(e).__name__}: {e}"}
                try:
                    conn.sendall(json.dumps(reply).encode() + b"\n")
                except OSError:
                    pass
    finally:
        server.close()
        if os.path.exists(path):
            os.unlink(path)
    return 0


def until_words(until: float) -> str:
    return "until you run lm warm off hear" if not until else "until " + time.strftime("%H:%M", time.localtime(until))


def footprint_gb(pid: int):
    """What the process holds as macOS counts it, model memory included; None where `footprint` is missing."""
    try:
        out = subprocess.run(["footprint", str(pid)], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    for line in out.splitlines():
        if "Footprint:" in line:
            value, unit = line.split("Footprint:")[1].split()[:2]
            return round(float(value) * {"KB": 1e-6, "MB": 1e-3, "GB": 1.0}.get(unit, 0), 2)
    return None


def start(lease: str, as_json: bool) -> int:
    until = 0 if lease == "forever" else time.time() + int(lease)
    state = ask({"op": "lease", "until": until}, timeout=30)
    if not state:
        log = ROOT / "logs" / "hear-serve.log"
        log.parent.mkdir(exist_ok=True)
        python = ROOT / ".venv" / "bin" / "python"
        with open(log, "a") as out:
            proc = subprocess.Popen([str(python if python.exists() else sys.executable), str(LIB / "hear_serve.py"), "_serve", str(until)],
                                    stdin=subprocess.DEVNULL, stdout=out, stderr=out, start_new_session=True)
        deadline = time.time() + START_SECS
        while time.time() < deadline and proc.poll() is None and not state:
            time.sleep(0.2)
            state = ask({"op": "ping"}, timeout=5)
        if not state:
            why = f"it did not start; see {log}"
            print(json.dumps({"ok": False, "code": "load_failed", "message": why}) if as_json else f"warm: the speech model: {why}",
                  file=sys.stdout if as_json else sys.stderr)
            return 1
    if as_json:
        print(json.dumps({"ok": True, "model": state["model"], "until": state["until"], "load_s": state["load_s"]}))
    else:
        gb = footprint_gb(state["pid"])
        print(f"lm hear stays fast {until_words(state['until'])}" + (f" (warm off hear to free {gb} GB)" if gb else ""))
    return 0


def stop() -> int:
    state = ask({"op": "ping"}, timeout=5)
    if not state:
        return 0
    ask({"op": "stop"}, timeout=30)
    print("shutting down the speech model ...")
    return 0


def status(as_json: bool) -> int:
    state = ask({"op": "ping"}, timeout=5)
    if as_json:
        print(json.dumps({k: state[k] for k in ("model", "until", "pid", "served", "load_s")} if state else None))
    elif state:
        gb = footprint_gb(state["pid"])
        print(f"speech model loaded {until_words(state['until'])}: {state['model'].split('/')[-1]}"
              + (f", {gb} GB" if gb else "") + f", {state['served']} clips read")
    return 0


def main(argv):
    word, rest = (argv[0] if argv else ""), argv[1:]
    if word == "start" and rest:
        return start(rest[0], "--json" in rest)
    if word == "stop":
        return stop()
    if word == "status":
        return status("--json" in rest)
    if word == "_serve" and rest:
        return serve(float(rest[0]))
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
