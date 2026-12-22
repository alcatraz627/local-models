#!/usr/bin/env python3
"""Checks the dictation key: what a press records, and that choosing a key installs the program,
changing it restarts it, and choosing off removes it.

A stand-in launchctl records every call and the LaunchAgents folder is a temp folder, so the real
key is never touched, nothing records and nothing is typed.
Run: python3 probe/fixtures/dictate-contract.py
"""
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "lib"))
import dictate  # noqa: E402
LABEL = "com.alcatraz.gcc-lm-dictate"


class Service(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="lm-dictate-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.calls = os.path.join(self.tmp, "calls.txt")
        self.home = os.path.join(self.tmp, "home")
        self.plist = os.path.join(self.tmp, "agents", LABEL + ".plist")
        state = os.path.join(self.tmp, "running")
        status = json.dumps({"microphone": "refused", "accessibility": False, "ready": True})
        ctl = self.script("launchctl", f'echo "$@" >> {self.calls}\n'
                          f'case "$1" in\n bootstrap) touch {state}; echo \'{status}\' > {self.home}/status.json ;;\n bootout) rm -f {state} ;;\n'
                          f' print) [ -f {state} ] && echo "state = running" || exit 113 ;;\nesac\nexit 0')
        build = self.script("swiftc", f'echo build >> {self.calls}\nprintf "#!/bin/sh\\n" > "$3"; chmod +x "$3"')
        self.settings = os.path.join(self.tmp, "settings.toml")
        self.env = dict(os.environ, LM_DICTATE_AGENTS=os.path.join(self.tmp, "agents"), LM_DICTATE_HOME=self.home,
                        LM_DICTATE_LAUNCHCTL=ctl, LM_DICTATE_BUILD=build, LM_SETTINGS_FILE=self.settings, NO_COLOR="1")
        self.env.pop("LM_HEAR_KEY", None)

    def script(self, name, body):
        p = os.path.join(self.tmp, name)
        with open(p, "w") as f:
            f.write("#!/bin/sh\n" + body + "\n")
        os.chmod(p, 0o755)
        return p

    def lm(self, *args):
        return subprocess.run([os.path.join(ROOT, "bin", "lm"), *args], capture_output=True, text=True, env=self.env, timeout=60)

    def made(self, word):
        if not os.path.exists(self.calls):
            return 0
        with open(self.calls) as f:
            return sum(line.startswith(word) for line in f)

    def test_choosing_a_key_installs_the_program_under_its_own_name(self):
        r = self.lm("hear", "key", "alt+ctrl+Space", "--json")
        out = json.loads(r.stdout)
        self.assertEqual((r.returncode, out["key"], out["running"]), (0, "ctrl+option+space", True), r.stderr)
        with open(self.plist, "rb") as f:
            p = plistlib.load(f)
        self.assertTrue(p["ProgramArguments"][0].endswith("gcc-lm-dictate"), "Login Items must show a named program")
        with open(p["ProgramArguments"][1]) as f:
            c = json.load(f)
        self.assertEqual([(k["code"], k["mods"], k["bare"]) for k in c["keys"]], [(49, ["ctrl", "option"], False)])
        self.assertEqual(len(out["needs"]), 2, out["needs"])

    def test_the_setting_and_the_command_are_one_key(self):
        self.lm("settings", "set", "hear.key", "right-option")
        self.assertEqual(json.loads(self.lm("hear", "key", "--json").stdout)["key"], "right-option")
        self.lm("hear", "key", "f6")
        self.assertEqual(self.lm("settings", "get", "hear.key").stdout.strip(), "f6")
        self.assertEqual((self.made("bootstrap"), self.made("build")), (2, 1), "a new key restarts it and does not rebuild it")

    def test_several_keys_can_each_start_it(self):
        out = json.loads(self.lm("hear", "key", "fn", "right-option", "--json").stdout)
        self.assertEqual((out["key"], out["shown"]), ("fn, right-option", "fn or right ⌥"))
        with open(os.path.join(self.home, "config.json")) as f:
            self.assertEqual([k["code"] for k in json.load(f)["keys"]], [63, 61])
        self.assertEqual(self.lm("settings", "set", "hear.key", "f6,ctrl+option+space").returncode, 0)
        self.assertEqual(self.lm("hear", "key", "fn", "d").returncode, 2, "one bad key refuses the set")

    def test_the_same_key_again_leaves_it_running(self):
        self.lm("hear", "key", "f6")
        self.lm("hear", "key", "f6")
        self.assertEqual(self.made("bootstrap"), 1)

    def test_off_and_reset_take_it_out_of_login(self):
        for gone in (("hear", "key", "off"), ("settings", "reset", "hear.key"), ("settings", "reset", "all")):
            self.lm("hear", "key", "f6")
            self.assertTrue(os.path.exists(self.plist))
            self.lm(*gone)
            self.assertFalse(os.path.exists(self.plist), gone)
            self.assertFalse(json.loads(self.lm("hear", "key", "--json").stdout)["running"], gone)

    def test_a_key_you_type_with_is_refused_and_installs_nothing(self):
        for bad in ("d", "cmd+c", "nosuch"):
            r = self.lm("hear", "key", bad)
            self.assertEqual(r.returncode, 2, bad)
        self.assertFalse(os.path.exists(self.plist))


class Rules(unittest.TestCase):
    """What each press does, run in the real program."""

    @classmethod
    def setUpClass(cls):
        if not shutil.which("swiftc"):
            raise unittest.SkipTest("swiftc is not installed")
        cls.tmp = tempfile.mkdtemp(prefix="lm-dictate-")
        cls.program = os.path.join(cls.tmp, "dictate")
        subprocess.run([a for a in dictate.compile_line(cls.program) if a != "-O"], check=True, timeout=300)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def steps(self, events, bare=False):
        return subprocess.run([self.program, "--replay", events, *(["--bare"] if bare else [])],
                              capture_output=True, text=True, timeout=30).stdout.strip()

    def test_hold_and_tap(self):
        self.assertEqual(self.steps("d0 u2"), "start stop")
        self.assertEqual(self.steps("d0 d0.5 d0.6 u2"), "start stop", "a held key repeats and must not stop the recording")
        self.assertEqual(self.steps("d0 u0.1"), "start", "a tap keeps listening")
        self.assertEqual(self.steps("d0 u0.1 d5 u5.1 d9"), "start stop start")

    def test_escape_drops_only_a_recording(self):
        self.assertEqual(self.steps("e0"), "")
        self.assertEqual(self.steps("d0 u0.1 e3 d4"), "start drop start")

    def test_every_state_of_the_panel_draws(self):
        for state in ("listening", "writing", "done", "saved", "sorting", "doubt", "problem", "refused", "history", "removing", "history-live", "nothing", "nomatch"):
            out = os.path.join(self.tmp, state + ".png")
            subprocess.run([self.program, "--picture", out, state], check=True, timeout=60)
            self.assertGreater(os.path.getsize(out), 2000, state)

    def test_a_modifier_used_to_type_is_not_dictation(self):
        self.assertEqual(self.steps("d0 o0.1 u0.2", bare=True), "start drop")
        self.assertEqual(self.steps("d0 u0.1 o2 d5", bare=True), "start stop", "typing while it listens keeps the recording")
        self.assertEqual(self.steps("d0 o0.1 u2"), "start stop")


if __name__ == "__main__":
    unittest.main()
