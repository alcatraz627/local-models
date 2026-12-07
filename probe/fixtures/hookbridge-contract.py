#!/usr/bin/env python3
"""Checks that the owner's safety hooks gate a non-Claude model's shell, edit and write calls.

Runs the real hooks from ~/.claude/settings.json through lib/hookbridge.py on planted calls:
the dangerous ones must be refused with the hook's reason, ordinary ones let through, and every
hook on the allowlist must still exist in settings. Then runs opencode itself, with the lm-gate
plugin, a scripted stand-in model and stand-in hooks, to prove a refusal stops the call inside
the server even under `run --auto`. No real model.
Run: python3 probe/fixtures/hookbridge-contract.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "lib"))
import hookbridge  # noqa: E402


class Bridge(unittest.TestCase):
    def setUp(self):
        self.cwd = tempfile.mkdtemp(prefix="lm-hookbridge-")

    def decide(self, tool, inp):
        return hookbridge.check(tool, inp, self.cwd)

    def test_dangerous_calls_are_refused_with_the_hooks_reason(self):
        for tool, inp, word in (
                ("shell", {"command": "rm notes.txt"}, "trash"),
                ("shell", {"command": "printenv"}, "env"),
                # Only the hook is asked; nothing is written, so naming the real file is safe.
                ("write", {"filePath": os.path.expanduser("~/.zshenv"),
                           "content": "export ANTHROPIC_API_KEY=sk-ant-planted"}, "nthropic")):
            decision, reason, hook = self.decide(tool, inp)
            self.assertEqual(decision, "deny", (tool, inp, reason))
            self.assertIn(word.lower(), reason.lower(), (tool, reason))
            self.assertNotIn("\x1b", reason, "colour codes must not reach the model")

    def test_ordinary_calls_pass(self):
        for tool, inp in (("shell", {"command": "ls -la"}), ("shell", {"command": "trash notes.txt"}),
                          ("write", {"filePath": os.path.join(self.cwd, "a.py"), "content": "print(1)\n"}),
                          ("edit", {"filePath": os.path.join(self.cwd, "a.py"), "oldString": "1", "newString": "2"})):
            decision, reason, _ = self.decide(tool, inp)
            self.assertEqual(decision, "allow", (tool, inp, reason))

    def test_every_allowlisted_hook_is_still_in_settings(self):
        with open(hookbridge.SETTINGS, encoding="utf-8") as f:
            cmds = " ".join(h.get("command", "") for b in json.load(f)["hooks"]["PreToolUse"] for h in b.get("hooks", []))
        missing = [n for n in hookbridge.allowlist() if n not in cmds]
        self.assertEqual(missing, [], "allowlisted hooks no longer in ~/.claude/settings.json")

    def test_only_allowlisted_hooks_run(self):
        settings = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"command": "~/x/not-listed.sh"},
                                                                         {"command": "~/x/safe-delete.sh"}]}]}}
        self.assertEqual(hookbridge.hooks_for("Bash", settings, ["safe-delete.sh"]), ["~/x/safe-delete.sh"])
        self.assertEqual(hookbridge.hooks_for("Write", settings, ["safe-delete.sh"]), [])


class StandIn(BaseHTTPRequestHandler):
    """An OpenAI-style model that asks for one shell command, then answers in text."""
    command = "true"
    results = []

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        msgs = body.get("messages", [])
        system = " ".join(m["content"] for m in msgs if m.get("role") == "system" and isinstance(m.get("content"), str))
        StandIn.results += [m["content"] if isinstance(m.get("content"), str) else json.dumps(m.get("content"))
                            for m in msgs if m.get("role") == "tool"]
        first = "GATE-ROLE" in system and not any(m.get("role") == "assistant" for m in msgs)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        base = {"id": "c", "object": "chat.completion.chunk", "created": int(time.time()), "model": "echo"}

        def send(delta, finish=None):
            obj = {**base, "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
            if finish:
                obj["usage"] = {"prompt_tokens": 5, "completion_tokens": 5, "total_tokens": 10}
            self.wfile.write(b"data: " + json.dumps(obj).encode() + b"\n\n")
        send({"role": "assistant"})
        if first:
            send({"tool_calls": [{"index": 0, "id": f"call_{time.time_ns()}", "type": "function",
                                  "function": {"name": "shell", "arguments": json.dumps({"command": StandIn.command})}}]})
            send({}, "tool_calls")
        else:
            send({"content": "done"})
            send({}, "stop")
        self.wfile.write(b"data: [DONE]\n\n")


HOOKS = {
    # Named like allowlisted hooks so the bridge runs them; they answer the way the real ones do.
    "safe-delete.sh": 'grep -q \'"command": "rm \' && { echo "rm is refused here, use trash" >&2; exit 2; }; exit 0',
    "guard-policy.sh": 'grep -q "git push" && echo \'{"hookSpecificOutput":{"permissionDecision":"ask",'
                       '"permissionDecisionReason":"push needs the owner"}}\'; exit 0',
}


@unittest.skipUnless(shutil.which("opencode"), "opencode not installed")
class ServerGate(unittest.TestCase):
    """The plugin stops a call inside opencode, before it runs, whatever the client would answer."""

    def run_session(self, command, settings=None, headless=True):
        tmp = os.path.realpath(tempfile.mkdtemp(prefix="lm-gate-contract-"))
        work = os.path.join(tmp, "work")
        os.makedirs(work)
        with open(os.path.join(work, "victim.txt"), "w") as f:
            f.write("keep me\n")
        hooks = []
        for name, body in HOOKS.items():
            hp = os.path.join(tmp, name)
            with open(hp, "w") as f:
                f.write("#!/bin/bash\n" + body + "\n")
            os.chmod(hp, 0o755)
            hooks.append({"command": hp})
        if settings is None:
            settings = os.path.join(tmp, "settings.json")
            with open(settings, "w") as f:
                json.dump({"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": hooks}]}}, f)
        role = os.path.join(tmp, "role.md")
        with open(role, "w") as f:
            f.write("GATE-ROLE\n")
        srv = ThreadingHTTPServer(("127.0.0.1", 0), StandIn)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        StandIn.command, StandIn.results = command, []
        cfg = {"default_agent": "gate", "instructions": [role], "plugin": [os.path.join(ROOT, "share", "opencode", "lm-gate")],
               "agents": {n: {"disabled": True} for n in ("build", "plan", "explore", "general")} | {
                   "gate": {"mode": "primary", "permissions": [{"action": "*", "resource": "*", "effect": "allow"}]}},
               "providers": {"fake": {"name": "stand-in", "package": "aisdk:@ai-sdk/openai-compatible",
                                      "settings": {"baseURL": f"http://127.0.0.1:{srv.server_address[1]}/v1", "apiKey": "x"},
                                      "models": {"echo": {"name": "echo", "limit": {"context": 64000, "output": 4000}}}}}}
        cfg_path = os.path.join(tmp, "opencode.json")
        with open(cfg_path, "w") as f:
            json.dump(cfg, f)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("OPENCODE_", "LM_GATE", "LM_HOOK"))}
        for d in ("data", "config", "state", "cache"):
            os.makedirs(os.path.join(tmp, d))
            env["XDG_%s_HOME" % d.upper()] = os.path.join(tmp, d)
        env.update({"OPENCODE_CONFIG": cfg_path, "OPENCODE_DISABLE_PROJECT_CONFIG": "1",
                    "OPENCODE_DISABLE_MODELS_FETCH": "1", "OPENCODE_DISABLE_CLAUDE_CODE": "1",
                    "LM_HOOK_SETTINGS": settings, "LM_GATE_HEADLESS": "1" if headless else ""})
        try:
            subprocess.run(["opencode", "--standalone", "run", "--auto", "-m", "fake/echo", "--agent", "gate", "go"],
                           cwd=work, env=env, capture_output=True, timeout=120)
        finally:
            srv.shutdown()
            srv.server_close()
        return os.path.exists(os.path.join(work, "victim.txt")), " ".join(StandIn.results)

    def test_a_refused_call_never_runs_even_with_auto(self):
        survived, seen = self.run_session("rm victim.txt")
        self.assertTrue(survived, "rm ran: the gate did not stop it")
        self.assertIn("use trash", seen, "the model must read the hook's reason")

    def test_an_ordinary_call_runs(self):
        survived, seen = self.run_session("echo GATE-RAN")
        self.assertTrue(survived)
        self.assertIn("GATE-RAN", seen, seen[:300])

    def test_a_hook_that_wants_the_owner_refuses_with_no_screen(self):
        _, seen = self.run_session("git push origin main")
        self.assertIn("push needs the owner", seen, seen[:300])
        self.assertIn("approval required", seen, seen[:300])

    def test_a_check_that_cannot_run_refuses_the_call(self):
        survived, seen = self.run_session("echo GATE-RAN", settings="/nonexistent/settings.json")
        self.assertNotIn("GATE-RAN\n", seen.replace("\\n", "\n"))
        self.assertIn("safety check failed", seen, seen[:300])


if __name__ == "__main__":
    unittest.main(verbosity=1)
