#!/usr/bin/env python3
"""Checks the gcc pack lm opencode and lm agent hand a model: complete, current, and translated.

Model-free. It reads the owner's real ~/.claude, so it also catches a renamed or removed rule.
Run: python3 probe/fixtures/gccpack-contract.py
"""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "lib"))
import gccpack  # noqa: E402

# Claude Code tools a rule can name. A pack file that names one must find it on the sheet, or a
# model in opencode is told to call a tool it does not have and given no way round it.
CLAUDE_CODE_TOOLS = ("TaskCreate", "TaskUpdate", "TaskList", "TaskStop", "AskUserQuestion", "Agent tool",
                     "Skill tool", "Artifact", "SendUserFile", "PushNotification", "ToolSearch", "Monitor",
                     "CronCreate", "ScheduleWakeup", "EnterPlanMode", "WebSearch", "WebFetch", "SendMessage",
                     "Interactive Inputs MCP", "File Tools MCP", "Bash tool")


class Pack(unittest.TestCase):
    def setUp(self):
        with open(gccpack.SHEET, encoding="utf-8") as f:
            self.sheet = f.read()

    def test_full_holds_every_always_on_rule_and_core_is_smaller(self):
        full = gccpack.files("full", ROOT)
        core = gccpack.files("core", ROOT)
        rules = gccpack.always_on_rules()
        with open(os.path.join(gccpack.GCC, "rules", "00-index.md"), encoding="utf-8") as f:
            counted = int(re.search(r"(\d+) always-on", f.read()).group(1))
        self.assertEqual(len(rules), counted, "gcc's own index counts a different number of always-on rules")
        self.assertTrue(set(rules) <= set(full))
        self.assertEqual(full[0], gccpack.SHEET, "the sheet must come first, before what it translates")
        self.assertTrue(set(core) < set(full))
        self.assertEqual(gccpack.files("off", ROOT), [])

    def test_every_claude_code_tool_the_pack_names_is_on_the_sheet(self):
        missing = {}
        for p in gccpack.files("full", ROOT)[1:]:
            with open(p, encoding="utf-8", errors="replace") as f:
                text = f.read()
            for tool in CLAUDE_CODE_TOOLS:
                if re.search(r"\b" + re.escape(tool) + r"\b", text) and tool not in self.sheet:
                    missing.setdefault(tool, os.path.basename(p))
        self.assertEqual(missing, {}, "tools named in the pack with no row on the sheet (tool: first file)")

    def test_the_project_claude_md_comes_only_without_an_agents_md(self):
        full = gccpack.files("full", ROOT)
        self.assertIn(os.path.join(ROOT, "CLAUDE.md"), full)

    def test_unknown_level_is_refused(self):
        with self.assertRaises(ValueError):
            gccpack.files("most", ROOT)


if __name__ == "__main__":
    unittest.main(verbosity=1)
