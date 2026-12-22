#!/usr/bin/env python3
"""Checks the loaded speech model: lm warm turns it on and off, lm hear uses it, and it ends by itself.

A stand-in transcriber (LM_HEAR_FAKE) takes the model's place, in a throwaway home, so nothing is
loaded and the owner's own service is never reached.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
results = []


def check(name, ok, detail=""):
    results.append(ok)
    if not ok:
        print(f"FAIL {name}  {detail}")


# --context must reach the word model as its list of names: passed as "context" it was silently dropped.
sys.path.insert(0, str(ROOT / "lib"))
import hear  # noqa: E402
import hear_serve  # noqa: E402


class Recorder:
    segments = []

    def generate(self, wav, **kw):
        self.got = kw
        return self


model = Recorder()
hear.run_model((model, None), "words", Path("x.wav"), "Priya, Raspberry Pi,")
check("--context reaches the word model as a list of names", model.got == {"hotwords": ["Priya", "Raspberry Pi"]}, model.got)

with tempfile.TemporaryDirectory(dir="/tmp") as d:      # a socket path has to stay short
    tmp = Path(d)
    env = dict(os.environ, LM_HEAR_HOME=str(tmp), LM_HEAR_FAKE="1", LM_HEAR_SANDBOX=str(tmp / "box"),
               OLLAMA_HOST="http://127.0.0.1:9", LM_SETTINGS_FILE=str(tmp / "settings.toml"))

    def run(*args):
        return subprocess.run(["bash", str(ROOT / "bin" / "lm"), *args], env=env, capture_output=True, text=True, timeout=90)

    def state():
        return json.loads(run("warm", "status", "--json").stdout)["hear"]

    with wave.open(str(tmp / "clip.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\0\0" * 16000)

    check("nothing is loaded to begin with", state() is None, state())
    try:
        p = run("warm", "on", "hear", "1h")
        check("warm on hear starts it for the time given", p.returncode == 0 and "stays fast until" in p.stdout, p.stdout + p.stderr)
        got = state()
        check("status shows it, with its end time", got and 3500 < got["until"] - time.time() <= 3600, got)
        r = json.loads(run("hear", str(tmp / "clip.wav"), "--json", "--context", "Priya").stdout)
        check("lm hear reads through it and says so", r.get("warm") is True and r.get("load_ms") == 0
              and r.get("text") == "heard audio.wav Priya", r)
        row = json.loads((tmp / "box" / "hear-history.jsonl").read_text().splitlines()[-1])
        check("the history keeps where the time went", row.get("warm") is True and "asr_ms" in row, row)
        check("history shows the time a run took", "s warm" in run("hear", "history").stdout)
        pid = state()["pid"]
        os.environ["LM_HEAR_HOME"] = str(tmp)
        before = hear_serve.ask({"op": "lease", "until": 0, "idle": 0})
        time.sleep(1)
        after = hear_serve.ask({"op": "ping"})
        check("a model left alone is woken when somebody is about to talk, and that is not counted as a clip",
              after["used"] > before["used"] and after["served"] == before["served"], (before, after))
        run("warm", "on", "hear", "forever")
        check("asking again moves the end time and starts no second one", state()["pid"] == pid and state()["until"] == 0, state())
        run("warm", "off", "hear")
        check("warm off hear unloads it", state() is None, state())
        run("warm", "on", "hear")
        got = state()
        check("with no time given it stays for 30 minutes", got and 1700 < got["until"] - time.time() <= 1800, got)
        said = json.loads(run("settings", "set", "hear.keep_warm", "10m", "--json").stdout)
        check("a change answers with the setting itself", (said.get("value"), said.get("title"), said.get("to_do")) == ("10m", "loaded for", []), said)
        run("warm", "on", "hear")
        check("and for as long as the setting says", state()["until"] - time.time() <= 600, state())
        run("settings", "set", "hear.names", "Ollama, csync")
        r = json.loads(run("hear", str(tmp / "clip.wav"), "--json", "--context", "Priya").stdout)
        check("every recording is read with the saved names too", r.get("text") == "heard audio.wav Priya, Ollama, csync", r)
        run("settings", "set", "hear.names", "none")
        r = json.loads(run("hear", str(tmp / "clip.wav"), "--json").stdout)
        check("none clears the list", r.get("text") == "heard audio.wav", r)
        run("warm", "off", "all")
        check("warm off all unloads it too", state() is None, state())
        # A long recording keeps the model busy; it must still answer, or a second one gets started.
        run("warm", "on", "hear", "1h")
        pid = state()["pid"]
        long = subprocess.Popen(["bash", str(ROOT / "bin" / "lm"), "hear", str(tmp / "clip.wav"), "--context", "sleep 9"], env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(2)
        got = state()
        check("status answers while a recording is being read", got and got["pid"] == pid, got)
        run("warm", "on", "hear", "2h")
        got = state()
        check("asking again while it is busy starts no second one", got and got["pid"] == pid, got)
        check("the recording still finishes", long.wait(timeout=30) == 0)
        run("warm", "off", "hear")
        check("and it is unloaded after", state() is None, state())
        check("warm auto -h is a question, not a run", "USAGE" in run("warm", "auto", "-h").stdout)

        run("warm", "on", "hear", "1s")
        time.sleep(3)
        check("it unloads itself when its time is up", state() is None, state())
        p = run("warm", "on", "hear", "9x")
        check("a time it cannot read loads nothing", p.returncode != 0 and state() is None, p.stderr)

        # hear.auto: the hours in settings decide, and a hand-made choice is respected.
        hour = time.localtime().tm_hour
        at = lambda n: "%02d:00" % ((hour + n) % 24)
        run("settings", "set", "hear.auto_from", at(0))
        run("settings", "set", "hear.auto_until", at(2))
        run("settings", "set", "hear.auto", "on")
        got = state()
        check("turning hear.auto on inside its hours loads it at once, until the end hour",
              got and time.localtime(got["until"]).tm_hour == (hour + 2) % 24, got)
        run("warm", "off", "hear")
        run("warm", "auto")
        check("off by hand stays off for the rest of the window", state() is None, state())
        run("warm", "on", "hear", "1h")
        run("settings", "set", "hear.auto", "off")
        check("turning hear.auto off leaves a model you loaded yourself", state() is not None, state())
        run("warm", "off", "hear")
        run("settings", "set", "hear.auto", "on")
        run("warm", "on", "hear", "1s")
        time.sleep(3)
        run("warm", "auto")
        check("the hourly check reloads it inside the window", state() is not None, state())
        run("settings", "set", "hear.auto_until", at(5))
        run("settings", "set", "hear.auto_from", at(3))
        check("outside the hours it is unloaded", state() is None, state())
    finally:
        run("settings", "set", "hear.auto", "off")
        run("warm", "off", "hear")

print(f"{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)
