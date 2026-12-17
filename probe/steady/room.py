#!/usr/bin/env python3
"""Keeps a model alive on a busy Mac, without putting the Mac at risk.

zrecover stops Ollama first, 20 seconds into a mild memory warning. This asks it to slow the model and
not kill it, for a set time, and takes over the last line of defence: if the Mac is in real trouble
(critical pressure, or swap growing by 8 GB since it began), it stops the model itself. The session then picks up again.

    room.py qwen4:35b-a3b 8h        hold until the time is up or Ctrl-C
"""
import json
import re
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

LOG = Path(__file__).resolve().parent / "results" / "room.jsonl"
SWAP_GROWTH_GB, HOLD_SECS = 8, 10      # macOS keeps old swap for hours, so only growth says anything


def out(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True).stdout


def pressure():
    """1 is normal, 2 a warning, 4 critical: the kernel's own reading."""
    return int(out("sysctl", "-n", "kern.memorystatus_vm_pressure_level") or 1)


def swap_gb():
    m = re.search(r"used = ([\d.]+)M", out("sysctl", "-n", "vm.swapusage"))
    return float(m[1]) / 1024 if m else 0.0


def note(**row):
    LOG.parent.mkdir(exist_ok=True)
    with open(LOG, "a") as f:
        f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **row}) + "\n")


def runner(model):
    """How the process that runs this model shows up in ps: an MLX build by its name, any other by its weights file."""
    try:
        with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/show", json.dumps({"model": model}).encode()), timeout=10) as r:
            weights = re.search(r"^FROM .*sha256-([0-9a-f]{12,})", json.load(r).get("modelfile", ""), re.M)
    except (OSError, ValueError):
        weights = None
    return f"llama-server .*sha256-{weights[1]}" if weights else "ollama runner --model " + re.sub(r"([.\[\]*^$+?(){}|\\])", r"\\\1", model) + " "


def main(model, length):
    match = runner(model)
    grant = json.loads(out("zrecover", "allow", "--match", match, "--class", "slow-only", "--for", length, "--note", f"steady: {model}", "--json") or "{}").get("id")
    if not grant:
        raise SystemExit("zrecover gave no grant")
    print(f"{model}: slowed, not killed, for {length} (grant {grant})", flush=True)
    end = time.time() + int(length[:-1]) * {"h": 3600, "m": 60}[length[-1]]
    stop = []
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, lambda *_: stop.append(1))
    start, bad = swap_gb(), 0
    note(event="hold", model=model, swap=round(start, 1))
    worst = 1
    try:
        while not stop and time.time() < end:
            p, s = pressure(), swap_gb()
            if p != worst and p > 1:
                note(event="pressure", level=p, swap=round(s, 1))
            worst = p
            bad = bad + 2 if p >= 4 or s - start > SWAP_GROWTH_GB else 0
            if bad >= HOLD_SECS:
                note(event="stopped the model", level=p, swap=round(s, 1))
                print(f"stopped the model: pressure {p}, swap {s:.1f} GB", flush=True)
                subprocess.run(["pkill", "-TERM", "-f", match])
                bad, start = -60, swap_gb()     # a minute for the Mac to settle before this can fire again
            time.sleep(2)
    finally:
        out("zrecover", "revoke", grant)
        note(event="release")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
