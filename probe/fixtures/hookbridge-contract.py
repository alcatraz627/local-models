#!/usr/bin/env python3
"""Checks that the owner's safety hooks gate a non-Claude model's shell, edit and write calls.

Runs the real hooks from ~/.claude/settings.json through lib/hookbridge.py on planted calls:
the dangerous ones must be refused with the hook's reason, ordinary ones let through, and every
hook on the allowlist must still exist in settings. No model, no server.
Run: python3 probe/fixtures/hookbridge-contract.py
"""
import os
import sys
import tempfile
import unittest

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
        import json
        with open(hookbridge.SETTINGS, encoding="utf-8") as f:
            cmds = " ".join(h.get("command", "") for b in json.load(f)["hooks"]["PreToolUse"] for h in b.get("hooks", []))
        missing = [n for n in hookbridge.allowlist() if n not in cmds]
        self.assertEqual(missing, [], "allowlisted hooks no longer in ~/.claude/settings.json")

    def test_only_allowlisted_hooks_run(self):
        settings = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"command": "~/x/not-listed.sh"},
                                                                         {"command": "~/x/safe-delete.sh"}]}]}}
        self.assertEqual(hookbridge.hooks_for("Bash", settings, ["safe-delete.sh"]), ["~/x/safe-delete.sh"])
        self.assertEqual(hookbridge.hooks_for("Write", settings, ["safe-delete.sh"]), [])


if __name__ == "__main__":
    unittest.main(verbosity=1)
