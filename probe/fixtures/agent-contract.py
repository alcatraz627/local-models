#!/usr/bin/env python3
"""lm agent's contract, checked with a scripted stand-in model instead of a real one.

The stand-in speaks the OpenAI chat protocol, so the real opencode server drives it exactly
as it drives a cloud model: tool calls run for real, permissions are enforced for real, and
the layer decides the outcome. Only the model's words are scripted. Each test below names
the plan task it covers (H1 to H11). H12 needs the real key and is a live check.

Run: python3 probe/fixtures/agent-contract.py   (about a minute; opencode must be installed)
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
    "steps": [[("text", "Intent: three steps."), ("tool", "shell", {"command": "ls -1"})],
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
        cls.tmp = tempfile.mkdtemp(prefix="lm-agent-contract-")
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
        cls.env = dict(os.environ, LM_AGENT_TEST="1", LM_AGENT_RUNS=os.path.join(cls.tmp, "runs"),
                       LM_AGENT_HISTORY=os.path.join(cls.tmp, "history.jsonl"), NO_COLOR="1",
                       LM_AGENT_TEST_PROVIDER=f"http://127.0.0.1:{cls.srv.server_address[1]}/v1",
                       LM_AGENT_TEST_SHELL_ALLOW="bash tick.sh\nsleep *", CANARY_PATH=cls.canary, PWD=cls.work)

    @classmethod
    def tearDownClass(cls):
        subprocess.run([AGENT, "stop", "all"], env=cls.env, capture_output=True)
        cls.srv.shutdown()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def agent(self, *args, env=None, timeout=90):
        e = dict(self.env, **(env or {}))
        r = subprocess.run([AGENT, *args], cwd=self.work, env=e, capture_output=True, text=True, timeout=timeout)
        return r

    def run_script(self, name, *extra, env=None):
        return self.agent("run", "-m", "fake/echo", *extra, f"SCRIPT={name} do the task", env=env)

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
        broken = self.run_script("broken", "--check", "true")
        self.assertEqual(broken.returncode, 10, broken.stderr)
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
        reads = [s["text"] for s in steps if s["kind"] == "tool" and s["text"].startswith("[child")]
        self.assertTrue(any("a.txt" in t for t in reads) and any("b.txt" in t for t in reads), reads)

    def wait_for(self, cond, secs):
        deadline = time.time() + secs
        while time.time() < deadline:
            if cond():
                return
            time.sleep(0.3)
        self.fail("timed out waiting")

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
