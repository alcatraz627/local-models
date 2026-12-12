#!/usr/bin/env python3
"""Checks that each model calls the right tool with the right argument, several times over.

Usage: tools.py MODEL [MODEL ...]
"""
import json
import pathlib
import subprocess
import sys
import urllib.request

HOST = "http://127.0.0.1:11434"
ROOM = pathlib.Path(__file__).resolve().parents[3] / "lib" / "mem-room"
RUNS = 3


def tool(name, what, arg):
    return {"type": "function", "function": {"name": name, "description": what, "parameters": {
        "type": "object", "properties": {arg: {"type": "string"}}, "required": [arg]}}}


TOOLS = [tool("read_file", "Read a file in the project", "path"), tool("run_command", "Run a shell command", "command"),
         tool("search", "Search the project's files for a text", "pattern")]
CASES = [("read", "Show me what is in config.sh.", "read_file", "config.sh"),
         ("search", "Where in this project is the word CODE_MODEL used?", "search", "CODE_MODEL"),
         ("run", "How many lines does README.md have? Use the shell.", "run_command", "README.md")]


def chat(model, prompt):
    body = json.dumps({"model": model, "stream": False, "think": False, "keep_alive": "5m", "tools": TOOLS,
                       "messages": [{"role": "user", "content": prompt}],
                       "options": {"num_ctx": 8192, "num_predict": 400}}).encode()
    req = urllib.request.Request(HOST + "/api/chat", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())["message"]


for model in sys.argv[1:]:
    subprocess.run([str(ROOM), model, "900"], capture_output=True)
    for label, prompt, want, inside in CASES:
        right = 0
        for _ in range(RUNS):
            calls = chat(model, prompt).get("tool_calls") or []
            right += bool(calls and calls[0]["function"]["name"] == want
                          and inside in json.dumps(calls[0]["function"]["arguments"]))
        print(f"{model:32} {label:7} {right}/{RUNS}", flush=True)
    urllib.request.urlopen(urllib.request.Request(
        HOST + "/api/generate", data=json.dumps({"model": model, "keep_alive": 0}).encode()), timeout=60).read()
    subprocess.run([str(ROOM), "--release", model], capture_output=True)
