#!/usr/bin/env python3
"""Times how fast two Ollama tags write the same answers, to see whether a draft head speeds one up.

Usage: measure.py MODEL [MODEL ...]   prints one row per model and prompt, and writes speeds-<first model>.json beside this file.
"""
import json
import pathlib
import statistics
import subprocess
import sys
import urllib.error
import urllib.request

PROMPTS = {
    "code": "Write a Python function that merges overlapping intervals, with a docstring and three asserts.",
    "prose": "Explain to a new colleague why a cache that is never invalidated causes bugs. About 250 words.",
    "list": "List the numbers from 1 to 120, each with whether it is odd or even, one per line.",
}
RUNS = 3
HOST = "http://127.0.0.1:11434"
ROOM = pathlib.Path(__file__).resolve().parents[3] / "lib" / "mem-room"     # the desktop memory guard caps a runner at 20 GB without a grant
LOG = pathlib.Path(__file__).resolve().parents[3] / "logs" / "ollama-serve.err.log"


def draft_lines():
    """How many lines in the server log talk about drafting, so a run can show whether it drafted."""
    with open(LOG, errors="replace") as f:
        return sum(1 for line in f if "speculative decode stats" in line or "draft acceptance" in line)


def generate(model, prompt):
    body = json.dumps({"model": model, "prompt": prompt, "stream": False, "think": False, "keep_alive": "5m",
                       "options": {"temperature": 0, "seed": 1, "num_ctx": 8192, "num_predict": 600}}).encode()
    req = urllib.request.Request(HOST + "/api/generate", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.loads(r.read())


def main(models):
    out = []
    for model in models:
        subprocess.run([str(ROOM), model, "1800"], capture_output=True)
        for name, prompt in PROMPTS.items():
            before = draft_lines()
            try:
                generate(model, "Say ok.")     # load it, so no timed run pays for the load
                got = [generate(model, prompt) for _ in range(RUNS)]
            except urllib.error.HTTPError as e:     # a runner crash is a finding, not the end of the run
                print(f"{model:32} {name:6} failed: {e.code} {e.read().decode()[:160]}", flush=True)
                out.append({"model": model, "prompt": name, "error": e.code})
                continue
            speeds = [g["eval_count"] / (g["eval_duration"] / 1e9) for g in got]
            row = {"model": model, "prompt": name, "tok_s_median": round(statistics.median(speeds), 1),
                   "tok_s": [round(s, 1) for s in speeds], "tokens": got[0]["eval_count"],
                   "draft_log_lines": draft_lines() - before, "text": got[0]["response"]}
            out.append(row)
            print(f"{model:32} {name:6} {row['tok_s_median']:7} tok/s  {row['tok_s']}  {row['tokens']} tokens  draft lines {row['draft_log_lines']}", flush=True)
        # unload over the API: a bare `ollama` command can start the desktop app when the server is down
        urllib.request.urlopen(urllib.request.Request(
            HOST + "/api/generate", data=json.dumps({"model": model, "keep_alive": 0}).encode()), timeout=60).read()
        subprocess.run([str(ROOM), "--release", model], capture_output=True)
    path = pathlib.Path(__file__).with_name("speeds-" + models[0].replace(":", "_") + ".json")
    path.write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main(sys.argv[1:])
