#!/usr/bin/env python3
"""Keeps the speech model loaded, so `lm hear` answers without loading it first.

`lm warm on hear [TIME]` starts it and `lm warm off hear` stops it; it also stops itself when its
time is up. It listens on a private socket under ~/.config/lm (LM_HEAR_HOME moves it), never on
the network. It reads one recording at a time, and answers everything else meanwhile.

    hear_serve.py start SECONDS|default|forever [--json] | stop [--by-hand] | status [--json] | auto

`auto` is what `lm warm auto` runs: it loads or unloads the model to match the settings hear.auto,
hear.auto_from and hear.auto_until. A model you loaded yourself is left alone.
"""
import json
import os
import queue
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

LIB = Path(__file__).resolve().parent
ROOT = LIB.parent
START_SECS = 120     # a first load after a restart reads the model from disk
IDLE_SECS = 120      # left alone this long, the model is woken when somebody is about to talk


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
        def fake(wav, context, quick=False):
            if context.startswith("sleep "):
                time.sleep(float(context.split()[1]))
            return [{"start": 0.0, "end": 1.0, "text": f"heard {Path(wav).name} {context}".strip()}]
        return "stand-in", fake
    sys.path.insert(0, str(LIB))
    import mlx.core as mx
    import hear
    model = hear.load_model("words")
    mx.set_cache_limit(256 * 1024**2)     # hold the weights, not the scratch memory of the last clip

    def run(wav, context, quick=False):
        """`quick` asks for the English model alone, five times faster, for words shown while somebody still talks."""
        if quick and model[1]:
            segs = hear.in_english(model[1], Path(wav), "", [n.strip() for n in context.split(",") if n.strip()])
        else:
            segs, _ = hear.run_model(model, "words", Path(wav), context)
        mx.clear_cache()
        return segs

    silence(run)
    return hear.MODELS["words"], run


def silence(run):
    """Read a second of nothing, so the model is in memory and ready before a real recording comes."""
    with tempfile.NamedTemporaryFile(suffix=".wav") as f:
        with wave.open(f.name, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(b"\0\0" * 16000)
        run(f.name, "")


def serve(until: float) -> int:
    """Load, then answer until the time is up (0 means no end) or a stop arrives."""
    t0 = time.time()
    name, run = load()
    state = {"pid": os.getpid(), "model": name, "until": until, "auto": False, "load_s": round(time.time() - t0, 2),
             "started": time.time(), "used": time.time(), "served": 0}
    home().mkdir(parents=True, exist_ok=True)
    path = sock_path()
    if os.path.exists(path):
        os.unlink(path)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    old = os.umask(0o077)
    server.bind(path)
    os.umask(old)
    server.listen(8)
    mine = os.stat(path).st_ino
    stopping = []
    # Recordings are read here, on the thread that loaded the model. Everything else is answered on
    # its own thread, so a long recording does not make the service look gone.
    jobs = queue.Queue()

    def leave():
        """Take no more calls. A recording being read is finished first; a newer service's socket is left alone."""
        stopping.append(True)
        try:
            if os.stat(path).st_ino == mine:
                os.unlink(path)
        except OSError:
            pass
        jobs.put(None)

    signal.signal(signal.SIGTERM, lambda *_: leave())

    def answer(conn, reply):
        with conn:
            try:
                conn.sendall(json.dumps(reply).encode() + b"\n")
            except OSError:
                pass

    def listen():
        while True:
            try:
                conn, _ = server.accept()
            except OSError:         # closed: the service is ending
                return
            threading.Thread(target=take, args=(conn,), daemon=True).start()

    def take(conn):
        conn.settimeout(30)
        try:
            with conn.makefile("rb") as f:
                msg = json.loads(f.readline())
            op = msg.get("op")
            if op == "words":
                return jobs.put((conn, msg))
            if op == "lease":
                state["until"], state["auto"] = msg["until"], msg.get("auto", False)
                # Somebody is about to talk. A model left alone for a while may have been moved out of memory, and
                # this brings it back while they speak.
                if time.time() - state["used"] > msg.get("idle", IDLE_SECS) and jobs.empty():
                    jobs.put((None, {"op": "wake"}))
            if op == "stop":
                leave()
            answer(conn, {"ok": True, **state})
        except Exception as e:
            answer(conn, {"ok": False, "error": f"{type(e).__name__}: {e}"})

    threading.Thread(target=listen, daemon=True).start()
    try:
        while not stopping and not (state["until"] and time.time() >= state["until"]):
            try:
                job = jobs.get(timeout=0.5)
            except queue.Empty:
                continue
            if job is None:
                break
            conn, msg = job
            t = time.time()
            try:
                if msg["op"] == "wake":
                    silence(run)
                    state["used"] = time.time()
                    continue
                segs = run(msg["wav"], msg.get("context", ""), bool(msg.get("quick")))
                state["used"] = time.time()
                state["served"] += 1
                answer(conn, {"ok": True, "segments": segs, "asr_ms": int((time.time() - t) * 1000), "model": name})
            except Exception as e:      # one bad recording must not take the service down
                if conn:
                    answer(conn, {"ok": False, "error": f"{type(e).__name__}: {e}"})
    finally:
        leave()
        server.close()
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


def keep_warm_secs() -> int:
    """How long a start with no time given lasts: the hear.keep_warm setting."""
    import settings
    text = settings.resolve(settings.rows_by_key()["hear.keep_warm"], settings.read_file())[0]
    return int(text[:-1]) * {"m": 60, "h": 3600}[text[-1]]


def start(lease: str, as_json: bool, auto: bool = False, until: float = None) -> int:
    if lease == "default":
        lease = keep_warm_secs()
    if until is None:
        until = 0 if lease == "forever" else time.time() + int(lease)
    if not auto:
        skip_file().unlink(missing_ok=True)      # loading it yourself lifts an earlier "off"
    state = ask({"op": "lease", "until": until, "auto": auto}, timeout=30)
    if not state:
        log = ROOT / "logs" / "hear-serve.log"
        log.parent.mkdir(exist_ok=True)
        python = ROOT / ".venv" / "bin" / "python"
        with open(log, "a") as out:
            proc = subprocess.Popen([sys.executable, str(LIB / "guard.py"), "run", "--tool", "hear", "--", str(python if python.exists() else sys.executable), str(LIB / "hear_serve.py"), "_serve", str(until)],
                                    stdin=subprocess.DEVNULL, stdout=out, stderr=out, start_new_session=True)
        deadline = time.time() + START_SECS
        while time.time() < deadline and proc.poll() is None and not state:
            time.sleep(0.2)
            state = ask({"op": "ping"}, timeout=5)
        if state and auto:
            state = ask({"op": "lease", "until": until, "auto": True}, timeout=30)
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


def skip_file() -> Path:
    return home() / "hear.off"


def window(now: float = None):
    """(window's first day, its end as a time) when NOW is inside the set hours, else None.

    A window may cross midnight. The same start and end hour means all day, with no end (0).
    """
    import datetime
    import settings
    rows, data = settings.rows_by_key(), settings.read_file()
    first, last = (int(settings.resolve(rows[k], data)[0].split(":")[0]) for k in ("hear.auto_from", "hear.auto_until"))
    at = datetime.datetime.fromtimestamp(now or time.time())
    day = at.date()
    if first == last:
        return str(day), 0
    inside = first <= at.hour < last if first < last else (at.hour >= first or at.hour < last)
    if not inside:
        return None
    if first > last and at.hour < last:
        day -= datetime.timedelta(days=1)
    end = datetime.datetime.combine(day + datetime.timedelta(days=first > last), datetime.time(last))
    return str(day), end.timestamp()


def auto() -> int:
    """Make the loaded state match the settings. Quiet unless something changes."""
    import settings
    on = settings.resolve(settings.rows_by_key()["hear.auto"], settings.read_file())[0]
    state = ask({"op": "ping"}, timeout=5)
    now = window() if on else None
    if not now:
        if state and state.get("auto"):
            ask({"op": "stop"}, timeout=30)
            print("speech model unloaded: outside the hours set for it")
        return 0
    day, end = now
    if skip_file().exists() and skip_file().read_text() == day:
        return 0                                  # you turned it off; it stays off until the next window
    if state:
        if state.get("auto") and state["until"] != end:
            ask({"op": "lease", "until": end, "auto": True}, timeout=30)
        return 0
    return start("", False, auto=True, until=end)


def stop(by_hand: bool = False) -> int:
    if by_hand:
        now = window()
        if now:
            home().mkdir(parents=True, exist_ok=True)
            skip_file().write_text(now[0])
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
        how = " by hear.auto" if state.get("auto") else ""
        print(f"speech model loaded{how} {until_words(state['until'])}: {state['model'].split('/')[-1]}"
              + (f", {gb} GB" if gb else "") + f", {state['served']} clips read")
    return 0


def main(argv):
    sys.path.insert(0, str(LIB))
    word, rest = (argv[0] if argv else ""), argv[1:]
    if word == "start" and rest:
        return start(rest[0], "--json" in rest)
    if word == "stop":
        return stop("--by-hand" in rest)
    if word == "auto":
        return auto()
    if word == "status":
        return status("--json" in rest)
    if word == "_serve" and rest:
        return serve(float(rest[0]))
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
