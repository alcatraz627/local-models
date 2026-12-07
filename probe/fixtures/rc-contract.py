#!/usr/bin/env python3
"""Checks lm rc: a start writes the on-demand LaunchAgent and its lease, and asks launchd to run it;
a bad lease or folder starts nothing; a stop asks launchd to end it.

A stand-in launchctl records every call, and the LaunchAgents folder is a temp folder, so the
real launchd and the real servers are never touched. Run: python3 probe/fixtures/rc-contract.py
"""
import json
import os
import plistlib
import stat
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RC = os.path.join(ROOT, "lib", "rc.py")


class Rc(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="lm-rc-")
        self.calls = os.path.join(self.tmp, "calls.txt")
        ctl = os.path.join(self.tmp, "launchctl")
        with open(ctl, "w") as f:
            # `print` succeeds once the plist exists and never reports a running state.
            f.write(f'#!/bin/sh\necho "$@" >> {self.calls}\n'
                    f'if [ "$1" = print ]; then ls {self.tmp}/agents/*.plist >/dev/null 2>&1 || exit 113; fi\nexit 0\n')
        os.chmod(ctl, os.stat(ctl).st_mode | stat.S_IEXEC)
        self.env = dict(os.environ, LM_RC_AGENTS=os.path.join(self.tmp, "agents"), LM_RC_HOME=os.path.join(self.tmp, "home"),
                        LM_RC_LAUNCHCTL=ctl, PATH="/usr/bin:/bin")

    def rc(self, *args):
        r = subprocess.run(["python3", RC, *args, "--json"], capture_output=True, text=True, env=self.env, timeout=60)
        return r.returncode, json.loads(r.stdout)

    def calls_made(self):
        if not os.path.exists(self.calls):
            return []
        with open(self.calls) as f:
            return f.read().splitlines()

    def test_start_installs_the_agent_off_at_login_and_runs_it_for_the_lease(self):
        code, out = self.rc("start", "claude", "--for", "2h", "--dir", self.tmp)
        self.assertEqual((code, out["result"][0]["started"]), (0, True), out)
        with open(os.path.join(self.tmp, "agents", "com.alcatraz.gcc-claude-rc.plist"), "rb") as f:
            plist = plistlib.load(f)
        self.assertEqual((plist["RunAtLoad"], plist["KeepAlive"]), (False, False))
        self.assertTrue(plist["ProgramArguments"][0].endswith("scripts/gcc-claude-rc"), "Login Items must show a named launcher")
        with open(os.path.join(self.tmp, "home", "claude.env")) as f:
            self.assertIn("LM_RC_LEASE=2h", f.read())
        self.assertTrue(any(c.startswith("kickstart gui/") and c.endswith("com.alcatraz.gcc-claude-rc") for c in self.calls_made()))

    def test_a_bad_lease_or_folder_starts_nothing(self):
        for args in (("--for", "forever"), ("--for", "0x"), ("--dir", os.path.join(self.tmp, "nope"))):
            code, out = self.rc("start", "codex", *args)
            self.assertEqual(code, 2, out)
            self.assertFalse(any(c.startswith("kickstart") for c in self.calls_made()), args)

    def test_stop_asks_launchd_to_end_it(self):
        self.rc("start", "codex", "--for", "1h", "--dir", self.tmp)
        code, out = self.rc("stop", "all")
        self.assertEqual(code, 0, out)
        self.assertTrue(any(c.startswith("kill TERM gui/") and c.endswith("gcc-codex-rc") for c in self.calls_made()))

    def test_an_unknown_server_is_refused(self):
        code, out = self.rc("start", "gemini")
        self.assertEqual((code, out["code"]), (2, "invalid_args"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
