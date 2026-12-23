#!/usr/bin/env python3
"""Runs the owner's Claude Code safety hooks on a non-Claude model's tool calls in opencode.

Before each shell, edit, write or read call, the lm-gate plugin inside the opencode server
(share/opencode/lm-gate) asks this for a decision. It shapes the call the way Claude Code would
hand it to a hook, runs every allowlisted PreToolUse hook whose matcher fits
(share/opencode/hook-bridge.txt), and refuses the call with the hook's own reason when one
blocks. A shell line that calls a paid model off this Mac (Claude, GPT, Gemini) always needs
the owner. That, and a hook that asks for the owner, is answered "ask", which the plugin turns into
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
FRONT = re.compile(r"[^\s'\"]*/bash-front\.py(?=[\s;]|$)")
SGR = re.compile(r"\x1b\[[0-9;]*m")

# opencode's tool -> the Claude Code tool a hook expects, and how its input is renamed.
TOOLS = {
    "shell": ("Bash", lambda i: {"command": i.get("command", "")}),
    "write": ("Write", lambda i: {"file_path": i.get("filePath") or i.get("path", ""), "content": i.get("content", "")}),
    "edit": ("Edit", lambda i: {"file_path": i.get("filePath") or i.get("path", ""),
                                "old_string": i.get("oldString", ""), "new_string": i.get("newString", "")}),
    "read": ("Read", lambda i: {"file_path": i.get("filePath") or i.get("path", "")}),
    "grep": ("Grep", lambda i: {"pattern": i.get("pattern", ""), "path": i.get("path", "")}),
    "glob": ("Glob", lambda i: {"pattern": i.get("pattern", ""), "path": i.get("path", "")}),
    "webfetch": ("WebFetch", lambda i: {"url": i.get("url", ""), "prompt": i.get("prompt", "")}),
    "websearch": ("WebSearch", lambda i: {"query": i.get("query", "")}),
}
TOOLS["bash"] = TOOLS["shell"]   # opencode runs a call to "bash" as shell
PATCH_OP = re.compile(r"^\*\*\* (Add|Update|Delete) File: (.+?)\s*$", re.M)


def patch_calls(tool_input):
    """The Claude Code calls one opencode patch amounts to: a Write per added file, an Edit per
    changed file, and a Bash rm per deleted file, so the delete and write guards see each one."""
    text = tool_input.get("patchText") or tool_input.get("patch") or ""
    ops = list(PATCH_OP.finditer(text))
    calls = []
    for n, m in enumerate(ops):
        op, path = m.group(1), m.group(2)
        body = text[m.end():ops[n + 1].start() if n + 1 < len(ops) else len(text)].splitlines()
        added = "\n".join(l[1:] for l in body if l.startswith("+"))
        removed = "\n".join(l[1:] for l in body if l.startswith("-"))
        if op == "Delete":
            calls.append(("Bash", {"command": "rm " + path}))
        elif op == "Add":
            calls.append(("Write", {"file_path": path, "content": added}))
        else:
            calls.append(("Edit", {"file_path": path, "old_string": removed, "new_string": added}))
    # A patch whose files cannot be read is still checked once, as an edit of nothing.
    return calls or [("Edit", {"file_path": "", "old_string": "", "new_string": text})]


# The start of a command inside a shell line, past wrappers such as `env A=1`, `timeout 60` or `./bin/`.
COMMAND = (r"(?:^|[;&|(\n`{]|\b(?:do|then|else)\b)\s*"
           r"(?:\w+=\S*\s+|(?:env|time|nohup|command|exec|xargs)\s+(?:-\S+\s+)*|timeout\s+(?:-\S+\s+)*\S+\s+"
           r"|with-token\s+\S+\s+(?:--\s+)?)*(?:[^\s;&|()]*/)?")
LOCAL_PICK = re.compile(r"\s(?:-m|--model)[= ]+['\"]?(?:small|big|code|sweep|qwen4|ollama/|qwen|gemma|granite|muse|glimmer)")
HELP = r"(?!\s+(?:-h|--help|help|--version|-v|history|show|-m\s*$)(?:\s|$))(?=\s|$)"
OUTSIDE = [(re.compile(COMMAND + cmd + HELP), who) for cmd, who in (
    (r"claude", "Claude"), (r"(?:codex(?:-gcc)?|lm\s+gpt)", "GPT through Codex"),
    (r"(?:gemini|lm\s+(?:gemini|research))", "Gemini"))]
CHOOSES = re.compile(COMMAND + r"(lm\s+agent\s+run|lm\s+opencode|opencode\s+(?:run|mini))" + HELP + r"([^;&|\n]*)")


def outside_model(command):
    """The paid model off this Mac that a shell line would call, or None. The owner decides each call."""
    # Quoted words are not commands, except a script handed to a shell or a substitution inside double quotes.
    def quoted(m):
        text = m.group(0)
        runs = re.search(r"(?:-\w*c|eval)\s*$", command[:m.start()])
        inner = text[1:-1] if runs or (text[0] == '"' and re.search(r"\$\(|`", text)) else None
        return f";{inner};" if inner is not None else "Q"
    bare = re.sub(r"'[^']*'|\"(?:\\.|[^\"\\])*\"", quoted, command)
    for pattern, who in OUTSIDE:
        if pattern.search(bare):
            return who
    for m in CHOOSES.finditer(bare):
        args = " " + m.group(2).strip()
        if LOCAL_PICK.search(args):
            continue
        # With no -m, lm agent uses Gemini and the other two use a local model.
        if "agent" in m.group(1) or re.search(r"\s(?:-m|--model)\b", args):
            return "a cloud model"
    return None


def allowlist():
    names = []
    with open(ALLOWLIST, encoding="utf-8") as f:
        for line in f:
            line = line.split("#", 1)[0].strip()
            if line:
                names.append(line.split()[0])
    return names


def behind_front(cmd):
    """The guards a settings command stands for. Claude Code runs one front hook for shell commands,
    bash-front.py, which starts the guards listed in bash-guards.json beside it; any other command
    stands for itself."""
    front = FRONT.search(cmd)
    if not front:
        return [cmd]
    table = os.path.join(os.path.dirname(os.path.expanduser(front.group(0))), "bash-guards.json")
    runs = []
    for part in (table, table.replace(".json", ".local.json")):
        if part == table or os.path.exists(part):
            with open(part, encoding="utf-8") as f:
                runs += [row["run"] for row in json.load(f)["guards"]]
    return runs


def pre_tool_hooks(settings=None):
    """Every (matcher, command) Claude Code runs before a tool, in settings order. A guard list that
    cannot be read raises, and the lm-gate plugin refuses a call it gets no decision for."""
    if settings is None:
        with open(SETTINGS, encoding="utf-8") as f:
            settings = json.load(f)
    return [(block.get("matcher") or "*", cmd)
            for block in settings.get("hooks", {}).get("PreToolUse", [])
            for h in block.get("hooks", [])
            for cmd in behind_front(h.get("command", ""))]


def hooks_for(tool_name, settings=None, allowed=None):
    """The allowlisted hook commands Claude Code would run before TOOL_NAME, in settings order."""
    allowed = allowlist() if allowed is None else allowed
    return [cmd for matcher, cmd in pre_tool_hooks(settings)
            if (matcher == "*" or re.fullmatch(matcher, tool_name))
            and any(re.search(r"(^|/)" + re.escape(name) + r"(\s|$)", cmd) for name in allowed)]


def verdict(proc):
    """What one hook decided, from its exit code or its JSON: (allow|deny|ask, reason)."""
    text = SGR.sub("", (proc.stdout or "").strip())
    err = SGR.sub("", (proc.stderr or "").strip())
    if proc.returncode == 2:
        return "deny", err or text or "a safety hook refused this"
    # A guard that could not run (missing script 127, not executable 126, killed, crashed) is
    # not a pass: the gate fails closed. Only 0 and 2 are answers.
    if proc.returncode != 0:
        why = (err or text).splitlines()[-1][:160] if (err or text) else ""
        return "deny", f"a safety hook failed to run (exit {proc.returncode}){': ' + why if why else ''}"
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
    """Run every matching hook on one call; the first refusal decides. Returns (decision, reason, hook).

    A tool with no Claude Code twin is checked under its own name, so a hook whose matcher names
    it (an MCP tool, say) still runs; one no hook matches is allowed, as in Claude Code."""
    if tool == "patch":
        calls = patch_calls(tool_input)
    elif tool in TOOLS:
        calls = [(TOOLS[tool][0], TOOLS[tool][1](tool_input))]
    else:
        calls = [(tool, tool_input if isinstance(tool_input, dict) else {})]
    asked = None
    for name, shaped in calls:
        decision, reason, hook = check_one(name, shaped, cwd, settings, allowed)
        if decision == "deny":
            return decision, reason, hook
        if decision == "ask" and asked is None:
            asked = (reason, hook)
    if asked:
        return "ask", asked[0], asked[1]
    who = outside_model(calls[0][1].get("command") or "") if calls[0][0] == "Bash" else None
    if who:
        return "ask", f"This asks {who}, on the owner's plan. What it is given leaves this Mac.", "outside-model"
    return "allow", "", None


def check_one(name, shaped, cwd, settings, allowed):
    payload = json.dumps({"session_id": "lm-opencode", "transcript_path": "", "cwd": cwd,
                          "hook_event_name": "PreToolUse", "tool_name": name, "tool_input": shaped})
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
