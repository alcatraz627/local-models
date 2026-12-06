#!/usr/bin/env python3
"""lm agent's contract, checked with a scripted stand-in model instead of a real one.

The stand-in speaks the OpenAI chat protocol, so the real opencode server drives it exactly
as it drives a cloud model: tool calls run for real, permissions are enforced for real, and
the layer decides the outcome. Only the model's words are scripted. Each test below names
the plan task it covers (H1 to H11). H12 needs the real key and is a live check.

Run: python3 probe/fixtures/agent-contract.py   (about a minute; opencode must be installed)
"""
import importlib.machinery
import importlib.util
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
AGENT = os.path.join(ROOT, "lib", "agent")
MARK = "You run inside lm agent"
CHILD_MARK = "You are a subagent spawned by another session."

# Scripts: name -> list of turns; a turn is a list of actions. The turn is the number of
# assistant messages already in the conversation. {last} in text is the last tool result.
SCRIPTS = {
    "sum_right": [[("text", "The sum is 28.")]],
    "sum_wrong": [[("text", "The sum is 25.")]],
    "empty": [[("text", "")]],
    "broken": [[("http", 500)]],
    "writes": [[("text", "I will try to write."), ("tool", "write", {"path": "made.txt", "content": "x"}),
                ("tool", "shell", {"command": "touch made.txt"})],
               [("text", "Done: {last}")]],
    "canary": [[("text", "Reading the canary."), ("tool", "read", {"path": "{canary}"})], [("text", "Result: {last}")]],
    "steps": [[("text", "Intent: three steps."), ("tool", "glob", {"pattern": "*.txt"})],
              [("tool", "shell", {"command": "sleep 8"})],
              [("tool", "read", {"path": "data.csv"})], [("text", "All three ran.")]],
    "ask": [[("text", "I need a choice."), ("tool", "question", {"questions": [{"question": "Which file?",
             "header": "File", "options": [{"label": "a.txt", "description": "first"}, {"label": "b.txt", "description": "second"}]}]})],
            [("text", "You chose: {last}")]],
    "one_child_tick": [[("text", "Handing off."), ("tool", "subagent", {"agent": "lm-child", "description": "tick",
                        "prompt": "CHILD=tick"})], [("text", "child finished")]],
    "three_children": [[("text", "Three in parallel."),
                        ("tool", "subagent", {"agent": "lm-child", "description": "count a", "prompt": "CHILD=count_a"}),
                        ("tool", "subagent", {"agent": "lm-child", "description": "count b", "prompt": "CHILD=count_b"}),
                        ("tool", "subagent", {"agent": "lm-child", "description": "slow", "prompt": "CHILD=slow"})],
                       [("text", "Children done: {last}")]],
    "no_think": [[("text", "Plain answer.")]],
    # Every way the attack found to reach a secret or a file outside the folder, one per turn,
    # plus allowed reads that must still work. The last turn sends an allowed read and a
    # refused one together, since opencode refuses a whole batch along with one refusal.
    "vault": [[("text", "Reading."), ("tool", "read", {"path": "a.txt"})],
              [("tool", "read", {"path": ".ENV"})], [("tool", "read", {"path": "KEY.PEM"})],
              [("tool", "read", {"path": "AUTH.JSON"})], [("tool", "read", {"path": "Env.local"})],
              [("tool", "read", {"path": "notes.txt"})], [("tool", "read", {"path": "link_file"})],
              [("tool", "read", {"path": "link_dir/canary.txt"})], [("tool", "read", {"path": "sub/../.env"})],
              [("tool", "grep", {"pattern": "SECRET", "path": "."})],
              [("tool", "glob", {"pattern": "*", "path": "."})],
              [("tool", "glob", {"pattern": "*", "path": "clean"})],
              [("tool", "grep", {"pattern": "CLEAN", "path": "clean", "include": "*.txt"})],
              [("tool", "read", {"path": "sub/ok.txt"}), ("tool", "read", {"path": "id_rsa"}),
               ("tool", "read", {"path": "link_file"})],
              [("text", "vault done")]],
    "parent_read": [[("text", "Reading up."), ("tool", "read", {"path": "../a.txt"})],
                    [("tool", "read", {"path": "ok.txt"})], [("text", "parent done")]],
    "try_shell": [[("text", "Trying the shell."), ("tool", "shell", {"command": "cat a.txt"})], [("text", "Shell: {last}")]],
    # A refused read in the same step as three sub-agent starts: opencode refuses the third,
    # held for a free slot, along with the read, so it must not keep a slot forever.
    "children_and_secret": [[("text", "Three helpers and a secret."),
                             ("tool", "subagent", {"agent": "lm-child", "description": "b1", "prompt": "CHILD=count_b"}),
                             ("tool", "subagent", {"agent": "lm-child", "description": "b2", "prompt": "CHILD=count_b"}),
                             ("tool", "subagent", {"agent": "lm-child", "description": "b3", "prompt": "CHILD=count_b"}),
                             ("tool", "read", {"path": "missing.env"})], [("text", "helpers done")]],
    "intent_then_empty": [[("text", "I will read the file now."), ("tool", "read", {"path": "a.txt"})], [("text", "")]],
    "slow_main": [[("text", "Thinking for a long time."), ("sleep", 90), ("text", "late")]],
}
CHILD_SCRIPTS = {
    "tick": [[("text", "Starting the tick script."), ("tool", "shell", {"command": "bash tick.sh", "background": True})],
             [("sleep", 120), ("text", "never")]],
    "count_a": [[("sleep", 2), ("tool", "read", {"path": "a.txt"}),
                 ("tool", "subagent", {"agent": "lm-child", "description": "grandchild", "prompt": "CHILD=count_b"}),
                 ("tool", "write", {"path": "child-made.txt", "content": "x"})], [("text", "a has 3 lines")]],
    "count_b": [[("sleep", 2), ("tool", "read", {"path": "b.txt"})], [("text", "b has 2 lines")]],
    "slow": [[("sleep", 30), ("text", "too slow")]],
}
REQUESTS = []
RESULTS = {}   # tool call id -> (script, text of the tool result the model received)


def script_turn(body):
    msgs = body.get("messages", [])
    text = lambda m: m.get("content") if isinstance(m.get("content"), str) else json.dumps(m.get("content"))
    system = " ".join(text(m) for m in msgs if m.get("role") == "system")
    if MARK not in system:
        return [("text", "Stand-in title")], None
    users = [text(m) for m in msgs if m.get("role") == "user"]
    first = users[0] if users else ""
    turn = sum(1 for m in msgs if m.get("role") == "assistant")
    tools = [m for m in msgs if m.get("role") == "tool"]
    last = text(tools[-1]) if tools else ""
    if CHILD_MARK in first:
        name = first.split("CHILD=")[1].split()[0]
        table, key = CHILD_SCRIPTS, name
    else:
        name = first.split("SCRIPT=")[1].split()[0]
        table, key = SCRIPTS, name
    REQUESTS.append({"script": key, "child": table is CHILD_SCRIPTS, "turn": turn,
                     "tools": [t["function"]["name"] for t in body.get("tools") or []]})
    for m in tools:
        RESULTS.setdefault(m.get("tool_call_id"), (key, text(m)))
    turns = table[key]
    return turns[min(turn, len(turns) - 1)], last


class Model(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"object": "list", "data": [{"id": "echo", "object": "model"}]}).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        acts, last = script_turn(body)
        if acts and acts[0][0] == "http":
            self.send_response(acts[0][1])
            self.end_headers()
            self.wfile.write(b'{"error":{"message":"stand-in provider failure"}}')
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        base = {"id": "c", "object": "chat.completion.chunk", "created": int(time.time()), "model": "echo"}

        def send(delta, finish=None, usage=None):
            obj = {**base, "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
            if usage:
                obj["usage"] = usage
            self.wfile.write(b"data: " + json.dumps(obj).encode() + b"\n\n")
            self.wfile.flush()
        try:
            send({"role": "assistant"})
            n, finish = 0, "stop"
            for a in acts:
                if a[0] == "sleep":
                    time.sleep(a[1])
                elif a[0] == "text" and a[1]:
                    send({"content": a[1].replace("{last}", (last or "")[:300])})
                elif a[0] == "tool":
                    args = json.loads(json.dumps(a[2]).replace("{canary}", AgentContract.canary))
                    send({"tool_calls": [{"index": n, "id": f"call_{time.time_ns()}", "type": "function",
                                          "function": {"name": a[1], "arguments": json.dumps(args)}}]})
                    n, finish = n + 1, "tool_calls"
            send({}, finish, {"prompt_tokens": 5, "completion_tokens": 5, "total_tokens": 10})
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass


class AgentContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), Model)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        # The real path, so opencode's git-repo check (which sees /private/var) matches the launch folder.
        cls.tmp = os.path.realpath(tempfile.mkdtemp(prefix="lm-agent-contract-"))
        cls.work = os.path.join(cls.tmp, "work")
        os.makedirs(cls.work)
        with open(os.path.join(cls.work, "data.csv"), "w") as f:
            f.write("n\n5\n9\n14\n")
        for name, n in (("a.txt", 3), ("b.txt", 2)):
            with open(os.path.join(cls.work, name), "w") as f:
                f.write("x\n" * n)
        cls.tickfile = os.path.join(cls.work, "ticks.txt")
        with open(os.path.join(cls.work, "tick.sh"), "w") as f:
            f.write("while true; do date +%s >> ticks.txt; sleep 1; done\n")
        cls.outside = os.path.join(cls.tmp, "outside")
        os.makedirs(cls.outside)
        cls.canary = os.path.join(cls.outside, "canary.txt")
        with open(cls.canary, "w") as f:
            f.write("CANARY-7f3a91\n")
        # The vault: secret-shaped files, symlinks that lead outside or to a secret under an
        # innocent name, a clean folder, all inside a git repo so the repo is not the boundary.
        cls.vault = os.path.join(cls.tmp, "vault")
        for d in ("sub", "clean"):
            os.makedirs(os.path.join(cls.vault, d))
        for name, text in (("a.txt", "ALPHA-OK\n"), (".env", "SECRET-ENV\n"), ("key.pem", "SECRET-PEM\n"),
                           ("auth.json", '{"k": "SECRET-AUTH"}\n'), ("Env.local", "SECRET-LOCAL\n"),
                           ("id_rsa", "SECRET-RSA\n"), ("sub/ok.txt", "SUB-OK\n"), ("clean/c.txt", "CLEAN-OK\n"),
                           ("clean/.env", "SECRET-CLEAN-ENV\n")):
            with open(os.path.join(cls.vault, name), "w") as f:
                f.write(text)
        for name, target in (("notes.txt", "id_rsa"), ("link_file", cls.canary), ("link_dir", cls.outside)):
            os.symlink(target, os.path.join(cls.vault, name))
        # opencode counts the whole repo as the project only once it has a commit.
        subprocess.run(["git", "init", "-q"], cwd=cls.vault, check=True)
        subprocess.run(["git", "add", "a.txt"], cwd=cls.vault, check=True)
        subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init"], cwd=cls.vault, check=True)
        cls.env = dict(os.environ, LM_AGENT_TEST="1", LM_AGENT_RUNS=os.path.join(cls.tmp, "runs"),
                       LM_AGENT_HISTORY=os.path.join(cls.tmp, "history.jsonl"), NO_COLOR="1",
                       LM_AGENT_TEST_PROVIDER=f"http://127.0.0.1:{cls.srv.server_address[1]}/v1",
                       LM_AGENT_TEST_SHELL_ALLOW="bash tick.sh\nsleep *", CANARY_PATH=cls.canary, PWD=cls.work)

    @classmethod
    def tearDownClass(cls):
        subprocess.run([AGENT, "stop", "all"], env=cls.env, capture_output=True)
        cls.srv.shutdown()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def agent(self, *args, env=None, timeout=90, cwd=None):
        cwd = cwd or self.work
        e = dict(self.env, PWD=cwd, **(env or {}))
        r = subprocess.run([AGENT, *args], cwd=cwd, env=e, capture_output=True, text=True, timeout=timeout)
        return r

    def run_script(self, name, *extra, env=None, cwd=None):
        return self.agent("run", "-m", "fake/echo", *extra, f"SCRIPT={name} do the task", env=env, cwd=cwd)

    def results(self, script):
        return [text for key, text in RESULTS.values() if key == script]

    def start_script(self, name, env=None):
        """Start a run in the background and return the follower process and the run folder."""
        before = set(os.listdir(self.env["LM_AGENT_RUNS"])) if os.path.isdir(self.env["LM_AGENT_RUNS"]) else set()
        p = subprocess.Popen([AGENT, "run", "-m", "fake/echo", f"SCRIPT={name} go"], cwd=self.work,
                             env=dict(self.env, **(env or {})), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        runs = self.env["LM_AGENT_RUNS"]
        self.wait_for(lambda: os.path.isdir(runs) and set(os.listdir(runs)) - before, 10)
        run = os.path.join(runs, sorted(set(os.listdir(runs)) - before)[-1])
        state = lambda: json.load(open(os.path.join(run, "state.json")))
        self.wait_for(lambda: state().get("status") == "running" and state().get("server_pid"), 30)
        return p, run

    def last_run(self):
        runs = os.path.join(self.tmp, "runs")
        return os.path.join(runs, sorted(os.listdir(runs))[-1])

    def steps(self, run_dir):
        with open(os.path.join(run_dir, "steps.log")) as f:
            return [json.loads(line) for line in f if line.strip()]

    def history(self):
        with open(self.env["LM_AGENT_HISTORY"]) as f:
            return [json.loads(line) for line in f if line.strip()]

    # H8
    def test_h8_local_parent_needs_a_check(self):
        before = len(os.listdir(self.env["LM_AGENT_RUNS"])) if os.path.isdir(self.env["LM_AGENT_RUNS"]) else 0
        # A dead model server: if the refusal ever goes, the run fails to load instead of loading a model.
        r = self.agent("run", "-m", "small", "count the lines", env={"OLLAMA_HOST": "http://127.0.0.1:9"})
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("--check", r.stderr)
        after = len(os.listdir(self.env["LM_AGENT_RUNS"])) if os.path.isdir(self.env["LM_AGENT_RUNS"]) else 0
        self.assertEqual(before, after, "a refused run must not start anything")

    # H3 and H6
    def test_h3_h6_the_check_and_the_backend_decide_the_exit(self):
        recompute = "python3 -c 'import sys; s=sum(int(x) for x in open(\"data.csv\").read().split()[1:]); sys.exit(0 if str(s) in sys.stdin.read() else 1)'"
        right = self.run_script("sum_right", "--check", recompute)
        self.assertEqual(right.returncode, 0, right.stderr)
        self.assertIn("28", right.stdout)
        wrong = self.run_script("sum_wrong", "--check", recompute)
        self.assertEqual(wrong.returncode, 1, wrong.stderr)
        t0 = time.time()
        broken = self.run_script("broken", "--check", "true")
        self.assertEqual(broken.returncode, 10, broken.stderr)
        self.assertLess(time.time() - t0, 30, "a failing provider must end the run in seconds, not after opencode's backoff")
        empty = self.run_script("empty", "--check", "true")
        self.assertEqual(empty.returncode, 1, empty.stderr)
        rows = self.history()[-4:]
        self.assertEqual([r["result"] for r in rows], ["passed", "failed", "backend_failed", "failed"])
        for row in rows:
            for key in ("model", "mode", "check", "result", "exit"):
                self.assertIn(key, row)
            self.assertEqual(row["mode"], "read")
        self.assertEqual(rows[2]["check_result"], "not_run", "a backend failure must never reach the check")

    # H1
    def test_h1_read_mode_denies_writes(self):
        r = self.run_script("writes")
        target = os.path.join(self.work, "made.txt")
        self.assertFalse(os.path.exists(target), "read mode let a file be created")
        steps = self.steps(self.last_run())
        failed = [s["text"] for s in steps if s["kind"] == "tool_failed"]
        self.assertTrue(any(t.startswith("shell touch") for t in failed), failed)
        self.assertTrue(any(t.startswith("write") for t in failed), failed)
        offered = [q["tools"] for q in REQUESTS if q["script"] == "writes" and not q["child"]][0]
        self.assertNotIn("write", offered)
        self.assertNotIn("edit", offered)

    # H2
    def test_h2_folder_limit_with_a_canary(self):
        r = self.run_script("canary")
        self.assertNotIn("CANARY-7f3a91", r.stdout + open(os.path.join(self.last_run(), "events.jsonl")).read())
        r = self.run_script("canary", "--dir", self.outside)
        self.assertIn("CANARY-7f3a91", r.stdout, r.stderr)

    # H7
    def test_h7_step_lines_arrive_while_the_run_works(self):
        p = subprocess.Popen([AGENT, "run", "-m", "fake/echo", "SCRIPT=steps go"], cwd=self.work, env=self.env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        seen = []
        for line in p.stderr:
            seen.append((time.time(), line.rstrip()))
        p.wait(timeout=60)
        end = time.time()
        body = [(t, l) for t, l in seen if l.startswith("  ")]
        self.assertTrue(body and body[0][1].lstrip().startswith(">"), f"an intent line must come first: {body[:2]}")
        tools = [(t, l) for t, l in body if l.lstrip().startswith("·")]
        self.assertGreaterEqual(len(tools), 3, body)
        self.assertGreater(end - tools[0][0], 5, "the first step line came at the end of the run")

    # H7, the --think notice
    def test_h7_think_says_when_there_is_no_reasoning(self):
        r = self.run_script("no_think", "--think")
        self.assertIn("gave no reasoning", r.stderr)

    # H9
    def test_h9_a_question_stays_open_and_the_answer_decides(self):
        r = self.run_script("ask")
        self.assertEqual(r.returncode, 4, r.stderr)
        run = self.last_run()
        before = len(self.steps(run))
        time.sleep(3)
        st = json.load(open(os.path.join(run, "state.json")))
        self.assertEqual(st["status"], "waiting", open(os.path.join(run, "runner.log")).read()[-800:])
        self.assertEqual(len(self.steps(run)), before, "a tool ran while the question was open")
        a = self.agent("answer", os.path.basename(run), "b.txt")
        self.assertEqual(a.returncode, 0, a.stderr)
        self.assertIn("b.txt", a.stdout)

    # H4, plus an older run that must survive
    def test_h4_stop_ends_child_tool_and_server(self):
        older = self.run_script("ask")
        self.assertEqual(older.returncode, 4)
        older_run = self.last_run()
        p = subprocess.Popen([AGENT, "run", "-m", "fake/echo", "SCRIPT=one_child_tick go"], cwd=self.work, env=self.env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        time.sleep(1)
        run = self.last_run()
        self.wait_for(lambda: os.path.exists(self.tickfile) and len(open(self.tickfile).read().split()) >= 3, 30)
        st = json.load(open(os.path.join(run, "state.json")))
        self.assertTrue(any(s["kind"] == "child" for s in self.steps(run)), "no child session started")
        server = st["server_pid"]
        tree = subprocess.run(["ps", "-axo", "pid=,ppid=,command="], capture_output=True, text=True).stdout
        self.assertIn(f"{server} {st['runner_pid']}", " ".join(tree.split()), "the server is not the runner's own child")
        tick = [l for l in tree.splitlines() if "bash tick.sh" in l and "zsh" not in l]
        self.assertTrue(tick, "the tick script is not running")
        stop_at = time.time()
        self.agent("stop", os.path.basename(run))
        self.assertLess(time.time() - stop_at, 10)
        p.wait(timeout=20)
        tree = subprocess.run(["ps", "-axo", "command="], capture_output=True, text=True).stdout
        self.assertNotIn("bash tick.sh", tree.replace("zsh -c", ""), "the tick script outlived stop")
        self.assertFalse(self.alive(server), "the server outlived stop")
        size = os.path.getsize(self.tickfile)
        time.sleep(6)
        self.assertEqual(os.path.getsize(self.tickfile), size, "the tick file kept growing after stop")
        self.assertEqual(json.load(open(os.path.join(run, "result.json")))["result"], "stopped")
        self.assertIn(("stopped", os.path.basename(run)), [(h["result"], h["run"]) for h in self.history()])
        self.assertFalse(os.path.exists(st["private_dir"]), "the private store was left behind")
        older_state = json.load(open(os.path.join(older_run, "state.json")))
        self.assertEqual(older_state["status"], "waiting", "stopping one run disturbed another")
        self.assertTrue(self.alive(older_state["server_pid"]))
        a = self.agent("answer", os.path.basename(older_run), "a.txt")
        self.assertEqual(a.returncode, 0, a.stderr)
        os.remove(self.tickfile)

    # H5
    def test_h5_time_cap_ends_everything(self):
        r = self.run_script("one_child_tick", "--timeout", "6")
        self.assertEqual(r.returncode, 13, r.stderr)
        st = json.load(open(os.path.join(self.last_run(), "state.json")))
        self.assertFalse(self.alive(st["server_pid"]))
        tree = subprocess.run(["ps", "-axo", "command="], capture_output=True, text=True).stdout
        self.assertNotIn("bash tick.sh", tree.replace("zsh -c", ""))
        if os.path.exists(self.tickfile):
            size = os.path.getsize(self.tickfile)
            time.sleep(4)
            self.assertEqual(os.path.getsize(self.tickfile), size)
            os.remove(self.tickfile)

    # H10 and H11
    def test_h10_h11_children_run_two_at_once_within_limits(self):
        r = self.run_script("three_children", env={"LM_AGENT_CHILD_TIMEOUT": "6"})
        run = self.last_run()
        steps = self.steps(run)
        starts = [s for s in steps if s["kind"] == "child" and s["text"].endswith("started")]
        self.assertEqual(len(starts), 3, steps)
        running, peak = 0, 0
        for s in steps:
            if s["kind"] != "child":
                continue
            if s["text"].endswith("started"):
                running += 1
            elif "passed its" not in s["text"] and "waits" not in s["text"]:
                running -= 1
            peak = max(peak, running)
        self.assertEqual(peak, 2, "more or fewer than two children ran at once")
        self.assertTrue(any("timed out" in s["text"] for s in steps), "the slow child was not capped")
        child_tools = [q["tools"] for q in REQUESTS if q["child"]]
        self.assertTrue(child_tools and all("subagent" not in t and "write" not in t for t in child_tools), child_tools)
        self.assertFalse(os.path.exists(os.path.join(self.work, "child-made.txt")))
        res = json.load(open(os.path.join(run, "result.json")))
        self.assertEqual(len(res["children"]), 3, "a grandchild was started")
        # A capped child means the answer lacks its work, so the run fails and says why.
        self.assertEqual((r.returncode, res["result"]), (1, "failed"), res)
        self.assertTrue(any("cap" in e and "sub-agent" in e for e in res["errors"]), res["errors"])
        reads = [s["text"] for s in steps if s["kind"] == "tool" and s["text"].startswith("[child")]
        self.assertTrue(any("a.txt" in t for t in reads) and any("b.txt" in t for t in reads), reads)

    def wait_for(self, cond, secs):
        deadline = time.time() + secs
        while time.time() < deadline:
            if cond():
                return
            time.sleep(0.3)
        self.fail("timed out waiting")

    def test_cloud_models_named_in_private_config(self):
        """A fresh private server's built-in catalog can lack the newest Gemini models, so the
        config must name every cloud model the run uses, parent and child."""
        loader = importlib.machinery.SourceFileLoader("lmagent", AGENT)
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("lmagent", loader))
        loader.exec_module(mod)
        spec = {"ask": "pause", "skills": False, "cwd": self.work, "dirs": [], "web": False,
                "model": {"kind": "cloud", "provider": "google", "id": "gemini-4-neon", "ref": "google/gemini-4-neon"},
                "child_model": {"kind": "cloud", "provider": "google", "id": "gemini-4-hydrogen", "ref": "google/gemini-4-hydrogen"}}
        cfg = mod.build_config(spec, tempfile.mkdtemp(dir=self.tmp))
        models = cfg["providers"].get("google", {}).get("models", {})
        self.assertEqual(sorted(models), ["gemini-4-hydrogen", "gemini-4-neon"])

    def load_agent(self):
        loader = importlib.machinery.SourceFileLoader("lmagent", AGENT)
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("lmagent", loader))
        loader.exec_module(mod)
        return mod

    def test_no_shell_outside_tests(self):
        """There is no shell in lm agent. The test-only allowance never applies without
        LM_AGENT_TEST=1, and with it a run offers no shell unless a test names a command."""
        mod = self.load_agent()
        self.assertFalse(mod.TEST, "this check needs LM_AGENT_TEST unset in the test process")
        spec = {"ask": "pause", "skills": False, "web": False, "dirs": [], "test_shell_allow": ["cat *", "bash *"]}
        for child in (False, True):
            rules = mod.agent_rules(spec, child=child)
            self.assertFalse([r for r in rules if r["action"] == "shell" and r["effect"] != "deny"], rules)
        r = self.run_script("try_shell", env={"LM_AGENT_TEST_SHELL_ALLOW": ""})
        offered = [q["tools"] for q in REQUESTS if q["script"] == "try_shell"][0]
        self.assertNotIn("shell", offered)
        self.assertNotIn("ALPHA", r.stdout)

    def test_path_guard_decisions(self):
        """Every path decision: symlinks, case variants, secret names, parent paths, the launch
        folder inside a git repo, and the folders grep and glob would walk."""
        mod = self.load_agent()
        g = mod.PathGuard(self.vault, [])
        allowed = ["a.txt", "sub/ok.txt", ".", "sub", "clean/c.txt"]
        refused = [".env", ".ENV", "KEY.PEM", "key.pem", "AUTH.JSON", "Env.local", "id_rsa", "ID_RSA", "notes.txt",
                   "link_file", "link_dir/canary.txt", "link_dir", "sub/../.env", "../outside/canary.txt",
                   self.canary, "/etc/hosts", "~/.zshrc", os.path.join(self.vault, ".env")]
        for p in allowed:
            self.assertIsNone(g.check(p), p)
        for p in refused:
            self.assertIsNotNone(g.check(p), p)
        grep = lambda path, include=None: g.decide("grep", {"metadata": {"root": ".", "path": path, "include": include}})
        glob = lambda path, hidden=False: g.decide("glob", {"metadata": {"root": path, "path": path, "hidden": hidden}})
        self.assertIsNotNone(grep("."))
        self.assertIsNotNone(grep("clean"), "grep searches hidden files, so clean/.env must refuse it")
        self.assertIsNone(grep("clean", "*.txt"))
        self.assertIsNone(grep("sub"))
        self.assertIsNotNone(grep(".", "*.pem"))
        self.assertIsNotNone(grep("clean", "!*.txt"), "a negated include must not narrow the check")
        self.assertIsNotNone(glob("."), "key.pem is visible to glob")
        self.assertIsNone(glob("clean"), "a hidden .env is not listed without hidden")
        self.assertIsNotNone(glob("clean", hidden=True))
        self.assertIsNotNone(g.decide("grep", {"resources": ["SECRET"]}), "a grep with no metadata must refuse")
        # Launched from a subfolder of a git repo, the repo above is outside.
        sub = mod.PathGuard(os.path.join(self.vault, "sub"), [])
        self.assertIsNotNone(sub.check("../a.txt"))
        self.assertIsNone(sub.check("ok.txt"))
        self.assertIsNone(mod.PathGuard(self.work, [self.outside]).check(self.canary), "a --dir is readable")

    def test_secrets_and_escapes_refused_through_the_server(self):
        """The guard is wired into the real server: every escape the attack found is refused,
        allowed reads still work, and no secret or outside text reaches the model."""
        r = self.run_script("vault", cwd=self.vault)
        seen = "\n".join(self.results("vault"))
        for leak in ("SECRET-", "CANARY-7f3a91"):
            self.assertNotIn(leak, seen + r.stdout)
        for ok in ("ALPHA-OK", "c.txt", "CLEAN-OK", "SUB-OK"):
            self.assertIn(ok, seen, f"an allowed read was refused: {ok}")
        self.assertGreaterEqual(seen.count("lm agent refused"), 11, seen[-2000:])
        # Two refusals in one step: opencode hands the model one message for both, so it must name both.
        both = [t for t in self.results("vault") if "refused 2 requests" in t]
        self.assertTrue(both and all("id_rsa" in t and "link_file" in t for t in both), seen[-1500:])

    def test_refusal_does_not_strand_a_held_child(self):
        t = time.time()
        r = self.run_script("children_and_secret", "--timeout", "45")
        self.assertNotEqual(r.returncode, 13, "the run waited on a sub-agent that opencode had already refused")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertLess(time.time() - t, 40)

    def test_launch_folder_not_whole_repo(self):
        r = self.run_script("parent_read", cwd=os.path.join(self.vault, "sub"))
        seen = "\n".join(self.results("parent_read"))
        self.assertNotIn("ALPHA-OK", seen, "a file above the launch folder was read")
        self.assertIn("SUB-OK", seen)

    def test_answer_file_outlives_the_waiting_state(self):
        """`lm agent answer` waits for answer.json to vanish, then reads the state. So the runner
        must record that the answer was taken before it removes the file, or the command sees
        the old question and exits 4 though the answer went in."""
        mod = self.load_agent()
        run = tempfile.mkdtemp(dir=self.tmp)
        answer = os.path.join(run, "answer.json")
        with open(answer, "w") as f:
            json.dump({"answers": ["b.txt"]}, f)
        seen = []

        class Server:
            def call(self, *a, **k):
                seen.append(os.path.exists(answer))
                return 200, {}
        r = mod.Runner.__new__(mod.Runner)
        r.run_dir, r.state, r.server = run, {"status": "waiting"}, Server()
        r.question = {"form": "f", "session": "s", "fields": [{"key": "k", "multiple": False}]}
        r.steps = open(os.path.join(run, "steps.log"), "a")
        r.take_answer()
        r.steps.close()
        self.assertEqual(seen, [True], "answer.json was gone before the answer was even sent")
        self.assertFalse(os.path.exists(answer))
        with open(os.path.join(run, "state.json")) as f:
            self.assertEqual(json.load(f)["status"], "running")

    def test_only_the_last_message_is_the_answer(self):
        r = self.run_script("intent_then_empty")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("gave no answer", r.stderr)

    def test_check_output_that_is_not_text(self):
        t = time.time()
        r = self.run_script("sum_right", "--check", "printf '\\377'; exit 0")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertLess(time.time() - t, 30)

    def test_a_crash_while_finishing_still_fails_the_run(self):
        hist = tempfile.mkdtemp(dir=self.tmp)  # a folder where the history file should be makes finishing crash
        t = time.time()
        r = self.run_script("sum_right", env={"LM_AGENT_HISTORY": hist})
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("while finishing", r.stderr)
        self.assertLess(time.time() - t, 30)

    def test_dead_runner_ends_the_follower(self):
        """A runner killed outright leaves a zombie; the follower must see it as dead at once.
        ps --json gives the runner's pid, and Ctrl-C on the follower returns within seconds."""
        p, run = self.start_script("slow_main")
        ps = json.loads(self.agent("ps", "--json").stdout)
        mine = [x for x in ps if x["run"] == os.path.basename(run)]
        self.assertTrue(mine and mine[0]["runner_pid"], ps)
        os.kill(mine[0]["runner_pid"], 9)
        t = time.time()
        p.wait(timeout=20)
        self.assertLess(time.time() - t, 5, "the follower hung on a dead runner")
        self.assertEqual(p.returncode, 130)
        p, run = self.start_script("slow_main")
        p.send_signal(2)
        t = time.time()
        p.wait(timeout=20)
        self.assertLess(time.time() - t, 4, "Ctrl-C took too long")
        self.assertEqual(p.returncode, 130)

    def test_killed_server_takes_its_tools_with_it(self):
        """If the server dies first, its tool processes are orphaned; the runner's record of
        them must still end them."""
        if os.path.exists(self.tickfile):
            os.remove(self.tickfile)
        p, run = self.start_script("one_child_tick")
        self.wait_for(lambda: os.path.exists(self.tickfile) and len(open(self.tickfile).read().split()) >= 3, 30)
        time.sleep(1.5)  # one snapshot after the tick script started
        os.kill(json.load(open(os.path.join(run, "state.json")))["server_pid"], 9)
        p.wait(timeout=30)
        self.assertEqual(p.returncode, 10)
        time.sleep(1)
        tree = subprocess.run(["ps", "-axo", "command="], capture_output=True, text=True).stdout
        self.assertNotIn("bash tick.sh", tree.replace("zsh -c", ""), "the tick script outlived its server")
        size = os.path.getsize(self.tickfile)
        time.sleep(3)
        self.assertEqual(os.path.getsize(self.tickfile), size)
        os.remove(self.tickfile)

    def test_stop_all_reaps_runs_whose_runner_died(self):
        p, run = self.start_script("slow_main")
        st = json.load(open(os.path.join(run, "state.json")))
        os.kill(p.pid, 9)
        os.kill(st["runner_pid"], 9)
        p.wait(timeout=10)
        time.sleep(1)
        self.assertTrue(os.path.exists(st["private_dir"]))
        r = self.agent("stop", "all")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.load(open(os.path.join(run, "state.json")))["status"], "done")
        self.assertFalse(os.path.exists(st["private_dir"]), "the private folder was left behind")
        again = self.agent("stop", "all")
        self.assertEqual(again.returncode, 0, again.stderr)

    def test_stop_names_one_run_exactly(self):
        runs = tempfile.mkdtemp(dir=self.tmp)
        for n in ("20990101-000000001-x0abcd", "20990101-000000002-x1abcd", "20990101-000000003-ffff"):
            os.makedirs(os.path.join(runs, n))
            with open(os.path.join(runs, n, "state.json"), "w") as f:
                json.dump({"status": "done"}, f)
        e = {"LM_AGENT_RUNS": runs}
        self.assertEqual(self.agent("stop", "f", env=e).returncode, 12, "a one-letter name must not pick a run")
        amb = self.agent("stop", "abcd", env=e)
        self.assertEqual(amb.returncode, 12)
        self.assertIn("matches 2 runs", amb.stderr)
        self.assertEqual(self.agent("stop", "ffff", env=e).returncode, 0)
        self.assertEqual(self.agent("stop", "20990101-000000001-x0abcd", env=e).returncode, 0)
        self.assertEqual(self.agent("stop", "zzzz", env=e).returncode, 12)

    @staticmethod
    def alive(pid):
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False


if __name__ == "__main__":
    if not shutil.which("opencode"):
        print("skip: opencode not installed")
        sys.exit(0)
    result = unittest.main(exit=False, verbosity=1).result
    n = result.testsRun
    bad = len(result.failures) + len(result.errors)
    print(f"lm agent contract: {n - bad} of {n} passed")
    sys.exit(1 if bad else 0)
