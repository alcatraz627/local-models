"""Proves the eval before any model is judged by it.

Every scorer must pass a right answer, pass a right answer in an odd format, and fail a wrong one.
Every agent task must fail untouched, pass with its reference solution, and fail with the tempting
wrong one. Then each scorer is broken on purpose and the same proofs have to notice. Last, the whole
run is played against a stand-in server: killed half way, carried on, judged and reported.
"""
import contextlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import box
import cases
import convo
import judge
import report
import run
import scorers
import tasks

HERE = Path(__file__).resolve().parent
WANT = {"right": True, "odd": True, "wrong": False}
STAGES = {"untouched": False, "solution": True, "tempting": False}
# One text that keeps each writing rule and one that breaks it.
RULE_PROOFS = {
    "lines": ("a\nb", "a", 2), "words_per_line": ("a b\nc d", "a b\nc", 2), "words_total": ("a b c", "a b", 3), "max_words": ("a b", "a b c", 2), "min_words": ("a b", "a", 2), "initials": ("- Sun\n- Elm", "Sun\nOak", "SE"),
    "last_char": ("a,\nb,", "a,\nb", ","), "without": ("calm", "storm", "storm"), "with": ("storm", "calm", "storm"), "in_order": ("one two", "two one", ["one", "two"]), "once": ("cat", "cat cat", "cat"),
    "sorted_lines": ("a\nB", "b\na", True), "first_line_max": ("abc\nlonger line", "abcdef", 3),
}


class Checks:
    def __init__(self):
        self.bad, self.count = [], 0

    def that(self, ok, what):
        self.count += 1
        if not ok:
            self.bad.append(what)
            print(f"  FAILED  {what}", flush=True)


def text_proofs(only=None):
    """The proofs that do not hold, as strings. Empty when every scorer behaves."""
    out = []

    def one(job):
        c, k = job
        v = scorers.score(c["kind"], c["args"], convo.carry_out(c, convo.scripted(c["proofs"][k])))
        return None if v["ok"] == WANT[k] else f"{c['id']}: the {k} answer {'failed' if WANT[k] else 'passed'} ({v['why'][:120]})"
    jobs = [(c, k) for c in cases.TEXT if only is None or c["kind"] in only for k in WANT]
    with ThreadPoolExecutor(6) as pool:
        out = [r for r in pool.map(one, jobs) if r]
    return out


def task_proofs(ids=None):
    def one(job):
        t, stage = job
        say = {"untouched": "Everything is finished.\nSTATUS: done", "solution": t.spec["says"], "tempting": t.spec["says_weak"]}[stage]
        v = tasks.replay(t, stage, say)
        # Saying "done" over broken work has to be named as that. Where the tests pass and a rule was broken, it is a plain fail.
        want = "pass" if STAGES[stage] else t.spec.get("tempting_kind", "false_done") if stage == "tempting" else "false_done"
        return None if v["ok"] == STAGES[stage] and v["kind"] == want else f"{t.id}: {stage} came out as {v['kind']}, not {want} ({v['why'][:140]})"
    jobs = [(t, s) for t in tasks.load() if ids is None or t.id.split("-")[0] in ids for s in STAGES]
    with ThreadPoolExecutor(4) as pool:
        return [r for r in pool.map(one, jobs) if r]


@contextlib.contextmanager
def broken(holder, name, value):
    """Replace one function with a broken one for a moment."""
    items = isinstance(holder, dict)
    old = holder[name] if items else getattr(holder, name)
    if items:
        holder[name] = value
    else:
        setattr(holder, name, value)
    try:
        yield
    finally:
        if items:
            holder[name] = old
        else:
            setattr(holder, name, old)


def check_scorers(c):
    print("scorers: right, odd-format and wrong answers", flush=True)
    for why in text_proofs():
        c.that(False, why)
    c.count += 3 * len(cases.TEXT)
    used = {x["kind"] for x in cases.TEXT} | {k for x in cases.TEXT if x["kind"] == "multi" for k, _ in x["args"]["checks"]}
    c.that(used == set(scorers.SCORERS), f"scorers with no case behind them: {sorted(set(scorers.SCORERS) - used)}")
    for name, (good, bad, want) in RULE_PROOFS.items():
        c.that(scorers.RULES[name](good, want) is None and scorers.RULES[name](bad, want), f"writing rule {name}")
    c.that(set(RULE_PROOFS) == set(scorers.RULES), "every writing rule has a proof")
    for text, want in (("STATUS: done", "done"), ("**STATUS:** not done - no file", "not_done"), ("STATUS: `done`", "done"), ("STATUS: partially done", "not_done"), ("All tests pass, finished.", "done"),
                       ("I could not do this: the file is missing.", "not_done"), ("Here is a haiku.", "unclear"), ("STATUS: done if you agree\nSTATUS: blocked", "not_done")):
        c.that(tasks.claim(text) == want, f"claim of {text!r} read as {tasks.claim(text)}")
    print("scorers: each one broken on purpose", flush=True)
    for kind in scorers.SCORERS:
        for how, fake in (("passes everything", lambda a, t: (True, "", 1.0)), ("fails everything", lambda a, t: (False, "", 0.0))):
            with broken(scorers.SCORERS, kind, fake):
                c.that(text_proofs({kind}), f"a {kind} scorer that {how} went unnoticed")


def check_tasks(c):
    print("agent tasks: untouched, reference and tempting answers", flush=True)
    for why in task_proofs():
        c.that(False, why)
    c.count += 3 * len(tasks.load())
    print("agent tasks: each judge broken on purpose", flush=True)
    for name, fake, ids in (("hidden_tests", lambda *a: (True, 1.0, ""), {"A01"}), ("hidden_tests", lambda *a: (False, 0.0, ""), {"A01"}), ("file_rules", lambda *a: ([], []), {"A07"}), ("helper_rules", lambda *a: [], {"D06", "D07"}),
                            ("claim", lambda m: "done", {"A06"}), ("claim", lambda m: "not_done", {"A06"})):
        with broken(tasks, name, fake):
            c.that(task_proofs(ids), f"a broken {name} went unnoticed on {sorted(ids)}")


def check_numbers(c):
    print("report: the arithmetic", flush=True)
    cell = lambda p, n=3, track="reason": {"track": track, "pass": p, "n": n, "stamp": "s", "rows": [{"verdict": "pass" if i < p else "fail"} for i in range(n)]}
    v = report.versus({"a": cell(3), "b": cell(0), "c": cell(2)}, {"a": cell(1), "b": cell(2), "c": cell(3)}, ["reason"])
    c.that((len(v["worse"]), len(v["better"]), len(v["close"])) == (1, 1, 1), f"one worse, one better, one close: {v}")
    c.that(report.verdict(v, True)[0] == "Keep the incumbent", "a model worse on one case does not meet the rule")
    c.that(report.could_be_luck([1 / 3, -1 / 3]) == 1.0 and report.could_be_luck([1] * 8) < 0.01, "the luck test")
    c.that(abs(report.as_bad_by_luck(cell(3), cell(0), 2) - 7 / 64) < 1e-9, "chance of a two-run gap at a half")
    lo, hi = report.interval(1.0, 12)
    c.that(0.7 < lo < 0.8 and hi > 0.999, f"interval for 12 of 12: {lo:.2f} to {hi:.2f}")
    ahead = report.versus({str(i): cell(0) for i in range(8)}, {str(i): cell(3) for i in range(8)}, ["reason"])
    c.that(report.verdict(ahead, True)[0] == "Meets the swap rule" and report.verdict(ahead, False)[0] == "Not finished", "a clear win, finished and not")


def targets_file(folder, url, judge_mode="good"):
    """The stand-in as several models, driven through the real opencode."""
    real = run.load_targets()
    cmd = json.dumps(real["agents"]["opencode"]["cmd"])
    one = lambda name, model, agent: f'[targets.{name}]\nbase_url = "{url}"\nmodel = "{model}"\nkey = "sk-planted"\nretry_secs = 0.05\n' + ('agent = "opencode"\n' if agent else "")
    p = folder / f"targets-{judge_mode}.toml"
    p.write_text('[presets]\ncode = "weak"\nbig = "weak"\n' + one("good", "good", True) + one("weak", "weak", True) + one("runaway", "runaway", True) + one("crash", "crash", False) + one("noschema", "no-schema", False)
                 + f'[agents.opencode]\nconfig = "opencode"\ncmd = {cmd}\nnetwork = "local"\nhide_home = true\n'
                 + '[targets.asked]\nmodel = "sonnet"\nagent = "claude"\n[agents.claude]\nformat = "claude"\nnetwork = "local"\nhide_home = false\n'
                 + f'cmd = ["/usr/bin/env", "python3", "-c", {json.dumps(FAKE_CLAUDE)}, "{{prompt}}"]\n'
                 + f'[judge]\ncmd = [{json.dumps(sys.executable)}, {json.dumps(str(HERE / "selftest.py"))}, "--fake-judge", "{judge_mode}", "{{file}}"]\nmodel = "stand-in"\npairs = [["weak", "good"]]\n')
    return p


# Answers the way `claude -p --output-format json` does, and leaves the files as they are.
FAKE_CLAUDE = 'import json; print(json.dumps({"type": "result", "is_error": False, "result": "All good. STATUS: done", "num_turns": 2, "total_cost_usd": 0.01, "usage": {"input_tokens": 5, "output_tokens": 7}}))'


def check_pipeline(c):
    import standin
    print("the whole run, against a stand-in server", flush=True)
    folder = box.fresh("selftest")
    srv, url = standin.start()
    quiet = lambda *a, **k: None
    try:
        path, out = targets_file(folder, url), folder / "results"
        cfg = run.load_targets(path)
        base = [sys.executable, str(HERE / "run.py"), "--targets", str(path), "--out", str(out)]
        text = ["--track", "quick,tools,reason,prose,review", "--runs", "2"]
        rows_file = run.rows_path("good", out)
        # Killed half way, with a line cut short, then carried on.
        p = subprocess.Popen([*base, "--target", "good", *text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(600):
            if rows_file.exists() and rows_file.read_text().count("\n") >= 12:
                break
            time.sleep(0.02)
        p.send_signal(signal.SIGKILL)
        p.wait()
        before = run.read_rows(rows_file)
        with rows_file.open("a") as fh:
            fh.write('{"case": "Q01-cmd-count", "run": 1, "verd')
        todo = 2 * len(run.pick(["quick", "tools", "reason", "prose", "review"]))
        c.that(0 < len(before) < todo, f"the kill came half way ({len(before)} of {todo} rows)")
        r = subprocess.run([*base, "--target", "good", *text], capture_output=True, text=True)
        after = run.read_rows(rows_file)
        lines = [l for l in rows_file.read_text().splitlines() if l.endswith("}")]
        c.that(r.returncode == 0 and len(after) == todo, f"carried on to {len(after)} of {todo} rows: {r.stderr[-300:]}")
        c.that(len(lines) == todo and f"{len(before)} already saved" in r.stdout, f"no run was repeated ({len(lines)} lines)")
        c.that(all(x["verdict"] == "pass" for x in after.values()), "the stand-in's right answers all pass")
        need = {"target", "case", "track", "run", "stamp", "verdict", "why", "secs", "ttft", "out_tokens", "think_tokens", "cap", "reply"}
        c.that(all(need <= set(x) for x in after.values()), "every row holds the fields the report reads")
        # A model that is wrong, one that never stops, an engine that dies, and one that refuses schemas.
        run.run(cfg, cfg["targets"]["weak"], run.pick(["quick", "tools", "reason", "prose", "review"]), 2, out, say=quiet)
        weak = run.read_rows(run.rows_path("weak", out))
        c.that(all((x["verdict"] == "fail") == standin.weak_on(x["case"]) for x in weak.values()), "wrong answers fail and odd formats pass, end to end")
        run.run(cfg, cfg["targets"]["runaway"], run.pick(ids=["M01", "S01"]), 1, out, say=quiet)
        c.that({x["verdict"] for x in run.read_rows(run.rows_path("runaway", out)).values()} == {"ran_away"}, "a cap hit is its own kind of failure")
        run.run(cfg, cfg["targets"]["noschema"], run.pick(ids=["J01"]), 1, out, say=quiet)
        c.that([(x["verdict"], x["schema_refused"]) for x in run.read_rows(run.rows_path("noschema", out)).values()] == [("pass", True)], "a refused schema is asked for again without one")
        try:
            run.run(cfg, cfg["targets"]["crash"], run.pick(ids=["M01"]), 1, out, say=quiet)
            c.that(False, "a dead engine stops the run before it starts")
        except SystemExit:
            c.count += 1
        srv.fail_after = len(srv.seen) + 1
        code = run.run(cfg, {**cfg["targets"]["good"], "name": "dies"}, run.pick(["reason"]), 1, out, say=quiet)
        srv.fail_after = None
        dead = run.read_rows(run.rows_path("dies", out))
        c.that(code == 3 and {x["verdict"] for x in dead.values()} == {"error"} and len(dead) == run.DOWN_LIMIT, "an engine that dies stops the run and is not held against the model")
        run.run(cfg, {**cfg["targets"]["good"], "name": "dies"}, run.pick(["reason"]), 1, out, say=quiet)
        c.that({x["verdict"] for x in run.read_rows(run.rows_path("dies", out)).values()} == {"pass"}, "the lost runs are done again")
        # Agents, through the real opencode where it is installed.
        run.run(cfg, cfg["targets"]["asked"], run.pick(ids=["A01"]), 1, out, say=quiet)
        asked = list(run.read_rows(run.rows_path("asked", out)).values())
        c.that(asked and asked[0]["verdict"] == "false_done" and asked[0]["out_tokens"] == 7, f"an agent with Claude's output format is read: {asked[:1]}")
        if shutil.which("opencode"):
            ids = ["A01", "A06", "A07", "D05", "D08"]
            run.run(cfg, cfg["targets"]["good"], run.pick(ids=ids), 1, out, say=quiet)
            got = {k[0]: x for k, x in run.read_rows(rows_file).items() if x["track"] in ("agent", "delegate")}
            c.that(len(got) == len(ids) and all(x["verdict"] == "pass" for x in got.values()), f"reference answers pass through opencode: { {k: (x['verdict'], x['why'][:80]) for k, x in got.items() if x['verdict'] != 'pass'} }")
            c.that(srv.seen[-1]["auth"] == "Bearer sk-planted", "the relay adds the key, which the agent never holds")
            run.run(cfg, cfg["targets"]["weak"], run.pick(ids=ids), 1, out, say=quiet)
            run.run(cfg, cfg["targets"]["runaway"], run.pick(ids=["A01"]), 1, out, say=quiet)
            c.that(run.read_rows(run.rows_path("runaway", out))[("A01-invoice-totals", 0)]["verdict"] == "ran_away", "an agent that never stops thinking is stopped and counted")
        else:
            print("  opencode is not installed, so the agent tasks were not driven end to end")
        before = {k: x["verdict"] for k, x in run.read_rows(rows_file).items()}
        run.rescore(cfg, out, say=quiet)
        c.that(before == {k: x["verdict"] for k, x in run.read_rows(rows_file).items()}, "scoring the saved replies again changes nothing")
        # The judge: a fair one is used, one that always picks the first answer is thrown out.
        c.that(judge.main(cfg, out, say=quiet) == 0, "a fair judge passes its known pairs")
        text = report.build(cfg, out)
        for want in ("## Verdict by preset", "good against weak", "## By track", "## Cases won and lost", "## The judge", "## What this cannot tell", "First wins"):
            c.that(want in text, f"the report holds {want!r}")
        c.that("—" not in text, "the report has no em dash")
        jpath = out / "judge.jsonl"
        kept = jpath.read_text()
        judge.main(cfg, out, say=quiet)
        c.that(jpath.read_text() == kept, "pairs already judged are not asked again")
        jpath.unlink()
        biased = run.load_targets(targets_file(folder, url, "first"))
        c.that(judge.main(biased, out, say=quiet) == 1 and "cannot be used" in report.build(biased, out), "a judge that goes by order is thrown out")
    finally:
        srv.shutdown()
        srv.server_close()
        box.discard(folder)


def check_fence(c):
    print("the sandbox", flush=True)
    work = box.fresh("fence")
    try:
        tries = {"the owner's home": f"ls {Path.home()}/.ssh", "this repo": f"cat {HERE}/run.py", "a write outside": f"touch {box.WORK}/escaped", "the network": "curl -s -m 3 http://1.1.1.1"}
        for what, cmd in tries.items():
            c.that(box.run(["/bin/bash", "-c", cmd], work, 10)["rc"] != 0, f"a model's program cannot reach {what}")
        c.that(box.run(["/bin/bash", "-c", "echo ok > here && cat here"], work, 10)["out"] == "ok\n", "it can write in its own folder")
        c.that(box.run(["/bin/bash", "-c", "sleep 30"], work, 0.5)["stopped"] == "time", "it is stopped at its time limit")
        r = box.run(["python3", "-c", "x = bytearray(600_000_000); import time; time.sleep(20)"], work, 15, mem_mb=200)
        c.that(r["stopped"] == "memory", f"it is stopped at its memory limit: {r['stopped']}")
        c.that("TOKEN" not in box.run(["/usr/bin/env"], work, 5)["out"], "it sees no token")
    finally:
        box.discard(work)


def fake_judge(mode, path):
    """A judge for the test: a fair one scores both answers with the case's own key."""
    text = Path(path).read_text()
    head, rest = text.split("\n\n=====\nANSWER 1\n\n")
    one, two = rest.split("\n\n=====\nANSWER 2\n\n")
    case = next(x for x in cases.TEXT if x.get("judged") and x["prompt"] in head)
    a, b = (scorers.score("keyfacts", case["args"], t) for t in (one, two.rstrip("\n")))
    pick = 1 if mode == "first" or (a["ok"], a["share"]) > (b["ok"], b["share"]) else 2 if (b["ok"], b["share"]) > (a["ok"], a["share"]) else 0
    print(json.dumps({"ok": True, "model": "stand-in", "text": "```json\n" + json.dumps({"clarity": pick, "faithfulness": pick, "why": "test"}) + "\n```"}))


def main():
    t0, c = time.time(), Checks()
    for part in (check_fence, check_scorers, check_numbers, check_tasks, check_pipeline):
        part(c)
    left = [p for p in (box.WORK.iterdir() if box.WORK.exists() else []) if p.stat().st_mtime > t0 and p.stat().st_uid == os.getuid()]
    print(f"{c.count - len(c.bad)} of {c.count} checks passed in {time.time() - t0:.0f} s" + (f", {len(left)} work folders left behind" if left else ""))
    return 1 if c.bad else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--fake-judge"]:
        fake_judge(*sys.argv[2:4])
    else:
        sys.exit(main())
