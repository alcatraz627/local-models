#!/usr/bin/env python3
"""Runs the owner's Claude Code safety hooks on a non-Claude model's tool calls in opencode.

Before each shell, edit, write or read call, the lm-gate plugin inside the opencode server
(share/opencode/lm-gate) asks this for a decision. It shapes the call the way Claude Code would
hand it to a hook, runs every allowlisted PreToolUse hook whose matcher fits
(share/opencode/hook-bridge.txt), and refuses the call with the hook's own reason when one
blocks. A hook that asks for the owner is answered "ask", which the plugin turns into
opencode's own prompt on a screen and a refusal without one.

Usage:
  hookbridge.py check TOOL JSON       one decision, printed as JSON (allow, deny or ask)
  hookbridge.py watch URL [--headless]  answer every permission ask on a running opencode
                                        server (password in OPENCODE_PASSWORD) until it closes
"""
import base64
import http.client
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETTINGS = os.environ.get("LM_HOOK_SETTINGS") or os.path.expanduser("~/.claude/settings.json")
ALLOWLIST = os.path.join(ROOT, "share", "opencode", "hook-bridge.txt")
HOOK_TIMEOUT = 20
SGR = re.compile(r"\x1b\[[0-9;]*m")

# opencode's tool -> the Claude Code tool a hook expects, and how its input is renamed.
TOOLS = {
    "shell": ("Bash", lambda i: {"command": i.get("command", "")}),
    "write": ("Write", lambda i: {"file_path": i.get("filePath") or i.get("path", ""), "content": i.get("content", "")}),
    "edit": ("Edit", lambda i: {"file_path": i.get("filePath") or i.get("path", ""),
                                "old_string": i.get("oldString", ""), "new_string": i.get("newString", "")}),
    "read": ("Read", lambda i: {"file_path": i.get("filePath") or i.get("path", "")}),
}
TOOLS["bash"] = TOOLS["shell"]   # opencode runs a call to "bash" as shell


def allowlist():
    names = []
    with open(ALLOWLIST, encoding="utf-8") as f:
        for line in f:
            line = line.split("#", 1)[0].strip()
            if line:
                names.append(line.split()[0])
    return names


def hooks_for(tool_name, settings=None, allowed=None):
    """The allowlisted hook commands Claude Code would run before TOOL_NAME, in settings order."""
    if settings is None:
        with open(SETTINGS, encoding="utf-8") as f:
            settings = json.load(f)
    allowed = allowlist() if allowed is None else allowed
    out = []
    for block in settings.get("hooks", {}).get("PreToolUse", []):
        matcher = block.get("matcher") or "*"
        if matcher != "*" and not re.fullmatch(matcher, tool_name):
            continue
        for h in block.get("hooks", []):
            cmd = h.get("command", "")
            if any(re.search(r"(^|/)" + re.escape(name) + r"(\s|$)", cmd) for name in allowed):
                out.append(cmd)
    return out


def verdict(proc):
    """What one hook decided, from its exit code or its JSON: (allow|deny|ask, reason)."""
    text = SGR.sub("", (proc.stdout or "").strip())
    err = SGR.sub("", (proc.stderr or "").strip())
    if proc.returncode == 2:
        return "deny", err or text or "a safety hook refused this"
    try:
        data = json.loads(text) if text.startswith("{") else {}
    except ValueError:
        data = {}
    spec = data.get("hookSpecificOutput") or {}
    decision = (spec.get("permissionDecision") or data.get("decision") or "").lower()
    reason = SGR.sub("", spec.get("permissionDecisionReason") or data.get("reason") or err).strip()
    if decision in ("deny", "block"):
        return "deny", reason or "a safety hook refused this"
    if decision == "ask":
        return "ask", reason or "a safety hook wants the owner to decide"
    return "allow", ""


def check(tool, tool_input, cwd, settings=None, allowed=None):
    """Run every matching hook on one call; the first refusal decides. Returns (decision, reason, hook)."""
    if tool not in TOOLS:
        return "allow", "", None
    name, shape = TOOLS[tool]
    payload = json.dumps({"session_id": "lm-opencode", "transcript_path": "", "cwd": cwd,
                          "hook_event_name": "PreToolUse", "tool_name": name, "tool_input": shape(tool_input)})
    asked = None
    for cmd in hooks_for(name, settings, allowed):
        try:
            p = subprocess.run(["bash", "-c", cmd], input=payload, capture_output=True, text=True,
                               timeout=HOOK_TIMEOUT, cwd=cwd)
        except subprocess.TimeoutExpired:
            return "deny", f"the safety hook {cmd.split()[-1]} did not answer in {HOOK_TIMEOUT}s", cmd
        decision, reason = verdict(p)
        if decision == "deny":
            return "deny", reason, cmd
        if decision == "ask" and asked is None:
            asked = (reason, cmd)
    if asked:
        return "ask", asked[0], asked[1]
    return "allow", "", None


def watch(url, headless):
    """Answer each permission ask on the server at URL until its event stream closes."""
    password = os.environ.get("OPENCODE_PASSWORD", "")
    auth = "Basic " + base64.b64encode(f"opencode:{password}".encode()).decode()

    def reply(req, body):
        r = urllib.request.Request(f"{url}/api/session/{req['sessionID']}/permission/{req['id']}/reply",
                                   method="POST", data=json.dumps(body).encode())
        r.add_header("Authorization", auth)
        r.add_header("Content-Type", "application/json")
        try:
            urllib.request.urlopen(r, timeout=10).read()
        except OSError:
            pass   # already answered at the screen, or the session ended

    u = urllib.parse.urlparse(url)
    conn = http.client.HTTPConnection(u.hostname, u.port, timeout=None)
    conn.request("GET", "/api/event", headers={"Authorization": auth, "Accept": "text/event-stream"})
    resp, buf = conn.getresponse(), []
    while True:
        raw = resp.fp.readline()
        if not raw:
            return 0
        line = raw.decode(errors="replace").rstrip("\r\n")
        if line.startswith("data:"):
            buf.append(line[5:].lstrip())
            continue
        if line or not buf:
            continue
        try:
            ev = json.loads("\n".join(buf))
        except ValueError:
            ev = {}
        buf = []
        if ev.get("type") != "permission.asked":
            continue
        data = ev.get("data") or {}
        action = data.get("action")
        if action not in TOOLS:
            continue
        inp = (data.get("metadata") or {}).get("input") or {}
        if action == "shell" and not inp.get("command"):
            inp = {"command": " ".join(data.get("resources") or [])}
        if action in ("write", "edit") and not (inp.get("filePath") or inp.get("path")):
            inp = dict(inp, filePath=(data.get("resources") or [""])[0])
        decision, reason, hook = check(action, inp, os.getcwd())
        if decision == "allow":
            reply(data, {"decision": "once"})
        elif decision == "deny" or headless:
            reply(data, {"decision": "reject", "message": f"The owner's safety hook refused this: {reason}"})
        # "ask" on a screen: left for the person to answer there.


def main(argv):
    if len(argv) >= 3 and argv[0] == "check":
        decision, reason, hook = check(argv[1], json.loads(argv[2]), os.getcwd())
        print(json.dumps({"decision": decision, "reason": reason, "hook": hook}))
        return 0
    if len(argv) >= 2 and argv[0] == "watch":
        return watch(argv[1].rstrip("/"), "--headless" in argv)
    print(__doc__.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
