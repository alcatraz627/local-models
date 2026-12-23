#!/usr/bin/env python3
"""Checks lm eval without a model: what it says about a round, what start would run, and that the
live screen's lines and keys agree. A made-up results folder and a stand-in driver take the place
of real sessions.
Run: python3 probe/fixtures/eval-contract.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LM = str(ROOT / "bin" / "lm")
ANSI = re.compile(r"\x1b\[[0-9;]*m")


class Eval(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="lm-eval-contract-"))
        self.home = self.tmp / "results"
        man = self.tmp / "ollama/manifests/registry.ollama.ai/library/zz-coder"
        man.mkdir(parents=True)
        (man / "1b").write_text('{"layers":[]}')
        driver = self.tmp / "driver"
        driver.write_text("#!/bin/sh\necho started\n")
        driver.chmod(0o755)
        self.env = {**os.environ, "LM_EVAL_HOME": str(self.home), "LM_EVAL_DRIVER": str(driver), "OLLAMA_MODELS": str(self.tmp / "ollama"), "NO_COLOR": "1"}
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def lm(self, *words):
        return subprocess.run([LM, "eval", *words], env=self.env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)

    def session(self, name, job, grade=None, model="zz-coder:1b", **state):
        d = self.home / "sessions" / name
        d.mkdir(parents=True)
        (d / "spec.json").write_text(json.dumps({"job": job, "arm": "plain", "model": model, "plan": "t"}))
        (d / "state.json").write_text(json.dumps({"run": name, "job": job, "arm": "plain", "model": model, "status": "over", "minutes": 7, **state}))
        (d / "conversation.md").write_text("## Owner\n\nDo it.\n")
        if grade:
            (d / "grade.md").write_text(grade)

    def plan(self):
        return json.loads((self.home / "plan.json").read_text())

    def test_start_says_the_cost_and_waits_for_a_yes(self):
        r = self.lm("start", "zz-coder:1b", "--quick")
        self.assertEqual(r.returncode, 2)
        self.assertIn("Gemini call", r.stdout)
        self.assertRegex(r.stdout, r"about [\d.]+ (h|min)")
        self.assertIn("--yes", r.stderr)
        self.assertFalse((self.home / "plan.json").exists(), "it planned a round nobody agreed to")

    def test_start_runs_the_named_model_and_the_full_set_leaves_out_what_is_done(self):
        self.session("0101-0000-stores", "stores", "RIGHT\n")
        self.session("0101-0100-links", "links", broken="the model went away")
        self.assertEqual(self.lm("start", "zz-coder:1b", "--yes").returncode, 0)
        plan = self.plan()
        jobs = [r["job"] for r in plan["rows"]]
        self.assertEqual({r["model"] for r in plan["rows"]}, {"zz-coder:1b"})
        self.assertEqual(plan["grader"], "gemini")
        self.assertNotIn("stores", jobs)
        self.assertIn("links", jobs, "a run that broke has to be done again")
        time.sleep(0.5)
        self.assertIn("started", (self.home / "drive.log").read_text())

    def test_start_refuses_what_it_cannot_run(self):
        for words, says in ((("zz-nosuch",), "zz-nosuch"), (("google/gemini-4-neon",), "cloud"), (("zz-coder:1b", "--jobs", "nope"), "nope"),
                            (("zz-coder:1b", "--grader", "bard"), "gemini or gpt")):
            r = self.lm("start", *words, "--yes")
            self.assertEqual(r.returncode, 2, words)
            self.assertIn(says, r.stderr)
        self.assertFalse((self.home / "plan.json").exists())

    def test_a_grade_reads_as_a_word_and_its_first_fault(self):
        self.session("0101-0000-stores", "stores", "FLAWED\n\n- The total is wrong. [a.py:3](/x/a.py:3)\n")
        self.session("0101-0100-grow-fix", "grow-fix", "NO\n\n1. First thing. MET\n\n**NEXT JOB** NO. A week became 14 days.\n\nGraded by gemini.\n")
        got = {j["job"]: j for j in json.loads(self.lm("report", "zz-coder:1b", "--json").stdout)["jobs"]}
        self.assertEqual((got["stores"]["result"], got["stores"]["why"]), ("flawed", "The total is wrong."))
        self.assertEqual((got["grow-fix"]["result"], got["grow-fix"]["why"]), ("do not trust", "A week became 14 days."))
        self.assertEqual(got["hover"]["result"], "not run")

    def test_the_screen_has_a_line_for_each_session_and_every_key_works(self):
        self.session("0101-0000-stores", "stores", "RIGHT\n")
        ev = lambda *w: ANSI.sub("", subprocess.run([sys.executable, str(ROOT / "lib/evals.py"), *w], env=self.env, capture_output=True, text=True).stdout)
        rows = [x.split("\t") for x in ev("_rows").splitlines()]
        self.assertTrue(all(len(x) == 2 for x in rows), rows)
        self.assertIn("0101-0000-stores", [k for k, _ in rows])
        self.assertTrue(all(len(t) <= 55 for _, t in rows), "a line wider than the list is cut")
        for key, _ in rows:
            self.assertTrue(ev("_detail", key).strip(), f"nothing to show for {key}")
        bound = set(re.findall(r'--bind "([a-z]+):', (ROOT / "lib/eval-screen").read_text()))
        for key in ("enter", "n", "p", "r", "q"):
            self.assertIn(key, bound)
        for word in ("read it", "new round", "pause", "carry on", "quit"):
            self.assertIn(word, ev("_footer"))
        self.assertIn("--__new", ev("_flow", "resume"), "r with nothing to carry on opens a new round")

    def test_an_empty_folder_still_draws(self):
        self.assertIn("no round running", self.lm().stdout)
        out = subprocess.run([sys.executable, str(ROOT / "lib/evals.py"), "_rows"], env=self.env, capture_output=True, text=True).stdout
        self.assertIn("no sessions yet", out)

    def test_a_job_can_change_its_own_copy_and_nothing_in_the_real_repo(self):
        real = ROOT / f".zz-eval-box-{os.getpid()}"
        self.addCleanup(real.unlink, True)
        show = "import sys; sys.path.insert(0, sys.argv[1]); import boxed; print(boxed.rules([sys.argv[2]]))"
        rules = subprocess.run([sys.executable, "-c", show, str(ROOT / "probe/steady"), str(ROOT / "probe")], capture_output=True, text=True, check=True).stdout
        run = lambda *cmd: subprocess.run(["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)\n" + rules, *cmd], capture_output=True).returncode
        self.assertEqual(run("/usr/bin/touch", str(self.tmp / "copy")), 0, "a job could not write in its own copy")
        self.assertNotEqual(run("/usr/bin/touch", str(real)), 0, "a job wrote in the real repo")
        self.assertFalse(real.exists())
        self.assertEqual(run("/bin/cat", str(ROOT / "config.sh")), 0, "a job could not read the real repo")
        self.assertNotEqual(run("/bin/cat", str(ROOT / "probe/fixtures/eval-contract.py")), 0, "a job could read the answers")

    def test_a_model_in_use_by_another_session_is_seen(self):
        busy = lambda m: subprocess.run([str(ROOT / "lib/oc-busy"), m]).returncode == 0
        self.assertFalse(busy("zz-coder:1b"))
        fake = self.tmp / "guard.py"
        fake.write_text("import time; time.sleep(30)")
        p = subprocess.Popen([sys.executable, str(fake), "run", "--tool", "opencode", "--model", "zz-coder:1b", "--", "opencode"])
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        time.sleep(0.5)
        self.assertTrue(busy("zz-coder:1b"))
        self.assertFalse(busy("zz-coder:1"), "another model's session was taken for this one's")


if __name__ == "__main__":
    unittest.main(verbosity=1)
