#!/usr/bin/env python3
"""Checks lm propose never files a proposal without a yes, and files exactly the checked draft.

A stand-in model answers with a fixed draft and a stand-in propose.sh records what it was asked
to file, so no model runs and nothing reaches the real backlog.
Run: python3 probe/fixtures/propose-contract.py
"""
import json
import os
import stat
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROPOSE = os.path.join(ROOT, "lib", "propose.py")
GOOD = {"title": "Make lm q easier to drive", "body": "The card says q is clunky. Add settings.", "category": "scripts",
        "effort": "medium", "tier": "moderate", "tags": ["ergonomics", "q"]}


class Propose(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="lm-propose-")
        self.filed = os.path.join(self.tmp, "filed.txt")

    def stand_ins(self, draft):
        q = os.path.join(self.tmp, "q")
        with open(q, "w") as f:
            f.write("#!/bin/sh\nprintf '%s\\n' '" + json.dumps({"ok": True, "text": "", "data": draft}) + "'\n")
        sh = os.path.join(self.tmp, "propose.sh")
        with open(sh, "w") as f:
            f.write(f'#!/bin/sh\nprintf "%s\\n" "$@" > {self.filed}\necho "filed prop-test-1"\n')
        for p in (q, sh):
            os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
        return dict(os.environ, LM_PROPOSE_Q=q, LM_PROPOSE_SH=sh)

    def run_propose(self, env, *args):
        return subprocess.run(["python3", PROPOSE, *args, "q is clunky"], capture_output=True, text=True,
                              env=env, stdin=subprocess.DEVNULL, timeout=60)

    def test_without_a_yes_nothing_is_filed(self):
        r = self.run_propose(self.stand_ins(GOOD))
        out = json.loads(r.stdout)
        self.assertEqual((r.returncode, out["filed"], out["draft"]["title"]), (0, False, GOOD["title"]))
        self.assertFalse(os.path.exists(self.filed))

    def test_a_yes_files_the_draft_with_its_fields(self):
        r = self.run_propose(self.stand_ins(GOOD), "--yes", "--project", "local-models")
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(self.filed) as f:
            got = f.read().splitlines()
        for flag, value in (("--title", GOOD["title"]), ("--category", "scripts"), ("--project", "local-models")):
            self.assertEqual(got[got.index(flag) + 1], value)
        self.assertIn("src:lm-propose", got[got.index("--tags") + 1])

    def test_a_bad_draft_is_refused_and_not_filed(self):
        r = self.run_propose(self.stand_ins(dict(GOOD, category="whatever", title="")), "--yes")
        self.assertEqual(r.returncode, 1)
        self.assertIn("category", r.stderr)
        self.assertFalse(os.path.exists(self.filed))


if __name__ == "__main__":
    unittest.main(verbosity=1)
