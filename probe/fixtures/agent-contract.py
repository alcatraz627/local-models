#!/usr/bin/env python3
"""lm agent's contract, checked with a scripted stand-in model instead of a real one.

The stand-in speaks the OpenAI chat protocol, so the real opencode server drives it exactly
as it drives a cloud model: tool calls run for real, permissions are enforced for real, and
the layer decides the outcome. Only the model's words are scripted. Each test below names
the plan task it covers (H1 to H11). H12 needs the real key and is a live check.

Run: python3 probe/fixtures/agent-contract.py   (about a minute; opencode must be installed)
"""
import contextlib
import importlib.machinery
import types
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import signal
import time
import unittest
import unittest.mock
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
    "slownote": [[("text", "Intent before a long tool."), ("tool", "shell", {"command": "sleep 8"})],
                 [("text", "Finished after the wait.")]],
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
    "two_helpers": [[("text", "One part each."),
                     ("tool", "subagent", {"agent": "lm-child-echo2", "description": "on two", "prompt": "CHILD=count_b"}),
                     ("tool", "subagent", {"agent": "lm-child-echo3", "description": "on three", "prompt": "CHILD=count_b"})],
                    [("text", "helpers done")]],
    "late_child": [[("text", "Handed off; I will report when it is back."),
                    ("tool", "subagent", {"agent": "lm-child", "description": "late", "prompt": "CHILD=late"})],
                   [("text", "Final: {last}")]],
    # --ipc: the first turn only says hello; the follow-up turn sends one message through the claude-ipc tool.
    "ipc_talk": [[("text", "Up and listening.")],
                 [("text", "Answering."), ("tool", "claude-ipc_ipc_send", {"body": "four"})],
                 [("text", "Sent: {last}")]],
    "stray_helper": [[("text", "A helper nobody allowed."),
                      ("tool", "subagent", {"agent": "lm-child-zz", "description": "stray", "prompt": "CHILD=count_b"})],
                     [("text", "Stray: {last}")]],
}
CHILD_SCRIPTS = {
    "tick": [[("text", "Starting the tick script."), ("tool", "shell", {"command": "bash tick.sh", "background": True})],
             [("sleep", 120), ("text", "never")]],
    "count_a": [[("sleep", 2), ("tool", "read", {"path": "a.txt"}),
                 ("tool", "subagent", {"agent": "lm-child", "description": "grandchild", "prompt": "CHILD=count_b"}),
                 ("tool", "write", {"path": "child-made.txt", "content": "x"})], [("text", "a has 3 lines")]],
    "count_b": [[("sleep", 2), ("tool", "read", {"path": "b.txt"})], [("text", "b has 2 lines")]],
    "slow": [[("sleep", 30), ("text", "too slow")]],
    "late": [[("sleep", 3), ("text", "child says 42")]],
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
    REQUESTS.append({"script": key, "child": table is CHILD_SCRIPTS, "turn": turn, "model": body.get("model"),
                     "users": users,
                     "tools": [t["function"]["name"] for t in body.get("tools") or []],
                     "gcc": "You are running gcc inside opencode" in system})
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


MCP_STANDIN = r'''#!/usr/bin/env python3
"""A stand-in claude-ipc MCP server: two tools, and a line in STANDIN_LOG for each call with the identity it ran under."""
import json, os, sys
TOOLS = [{"name": n, "description": "stand-in " + n, "inputSchema": {"type": "object", "properties": {"body": {"type": "string"}}}}
         for n in ("ipc_send", "ipc_register")]
def reply(i, result):
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": i, "result": result}) + "\n")
    sys.stdout.flush()
for line in sys.stdin:
    try:
        m = json.loads(line)
    except ValueError:
        continue
    method, i = m.get("method"), m.get("id")
    if method == "initialize":
        reply(i, {"protocolVersion": m["params"].get("protocolVersion", "2024-11-05"), "capabilities": {"tools": {}},
                  "serverInfo": {"name": "standin", "version": "0"}})
    elif method == "tools/list":
        reply(i, {"tools": TOOLS})
    elif method == "tools/call":
        with open(os.environ["STANDIN_LOG"], "a") as f:
            f.write(json.dumps({"tool": m["params"]["name"], "alias": os.environ.get("CLAUDE_IPC_ALIAS"),
                                "runtime": os.environ.get("IPC_RUNTIME"), "model": os.environ.get("IPC_MODEL"),
                                "session": os.environ.get("CLAUDE_CODE_SESSION_ID")}) + "\n")
        reply(i, {"content": [{"type": "text", "text": "sent"}]})
    elif i is not None:
        reply(i, {})
'''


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
        # A throwaway repo: never sign it, or a locked SSH key fails the whole suite.
        subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "-c", "commit.gpgsign=false",
                        "commit", "-qm", "init"], cwd=cls.vault, check=True)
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

    def test_gcc_rules_reach_the_model_only_when_asked(self):
        for flag, want in (([], False), (["--gcc", "core"], True)):
            REQUESTS.clear()
            subprocess.run([AGENT, "run", "-m", "fake/echo", *flag, "SCRIPT=sum_right go"], cwd=self.work,
                           env=self.env, capture_output=True, text=True, timeout=90)
            seen = [q["gcc"] for q in REQUESTS if q["script"] == "sum_right" and not q["child"]]
            self.assertTrue(seen and all(s == want for s in seen), (flag, seen))

    def test_an_intent_shows_while_its_tool_runs_and_survives_a_stop(self):
        p = subprocess.Popen([AGENT, "run", "-m", "fake/echo", "SCRIPT=slownote go"], cwd=self.work, env=self.env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        start, seen = time.time(), None
        for line in p.stderr:
            if "Intent before a long tool." in line:
                seen = time.time() - start
                break
        p.send_signal(signal.SIGINT)
        rest = p.communicate(timeout=60)
        self.assertIsNotNone(seen, rest)
        self.assertLess(seen, 6, "the intent must show before the 8 s tool finishes")
        # Stopped with the intent as the last thing the model said: it is on the screen, once.
        p = subprocess.Popen([AGENT, "run", "-m", "fake/echo", "SCRIPT=slownote go"], cwd=self.work, env=self.env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        time.sleep(4)
        p.send_signal(signal.SIGINT)
        out, err = p.communicate(timeout=60)
        self.assertEqual(err.count("Intent before a long tool."), 1, err)

    def test_header_is_two_glyph_lines_and_the_answer_prints_once(self):
        r = subprocess.run([AGENT, "run", "-m", "fake/echo", "SCRIPT=sum_right go"], cwd=self.work, env=self.env,
                           capture_output=True, text=True, timeout=90)
        err = r.stderr.splitlines()
        self.assertTrue(err[0].startswith("○ echo") and "⏱ 10m" in err[0] and "⊘ read-only" in err[0], err[:2])
        self.assertTrue(err[1].startswith("  ⚒ ") and "▸ " in err[1] and "# " in err[1], err[:2])
        self.assertNotIn("check", err[0])
        self.assertEqual((r.stdout + r.stderr).count("The sum is 28."), 1, r.stdout + r.stderr)
        self.assertTrue(err[-1].startswith("finished ·"), err[-1])
        r = subprocess.run([AGENT, "run", "-m", "fake/echo", "--check", "true", "SCRIPT=sum_right go"], cwd=self.work,
                           env=self.env, capture_output=True, text=True, timeout=90)
        err = r.stderr.splitlines()
        self.assertIn("✓ true", err[0])
        self.assertTrue(err[-1].startswith("passed ·"), err[-1])

    # H7
    def test_h7_step_lines_arrive_while_the_run_works(self):
        p = subprocess.Popen([AGENT, "run", "-m", "fake/echo", "SCRIPT=steps go"], cwd=self.work, env=self.env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        seen = []
        for line in p.stderr:
            seen.append((time.time(), line.rstrip()))
        p.wait(timeout=60)
        end = time.time()
        body = [(t, l) for t, l in seen[2:] if l.startswith("  ")]   # the first two lines are the header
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

    def ipc_standins(self):
        """A claude-ipc and an MCP server that only write down what they were asked. The real broker is never touched.

        Returns (env for a run, the stand-in claude-ipc's log, the MCP stand-in's log, the inbox file it serves).
        """
        d = tempfile.mkdtemp(dir=self.tmp)
        log, mcp_log, inbox = (os.path.join(d, n) for n in ("ipc.log", "mcp.log", "inbox.json"))
        with open(os.path.join(d, "claude-ipc"), "w") as f:
            f.write("#!/usr/bin/env python3\nimport json, os, sys\n"
                    "open(os.environ['STANDIN_IPC_LOG'], 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
                    "if sys.argv[1:2] == ['inbox']:\n"
                    "    p = os.environ['STANDIN_INBOX']\n"
                    "    print(open(p).read() if os.path.exists(p) else '{\"messages\": []}')\n"
                    "    if os.path.exists(p): os.remove(p)\n")
        os.chmod(os.path.join(d, "claude-ipc"), 0o755)
        with open(os.path.join(d, "mcp.py"), "w") as f:
            f.write(MCP_STANDIN)
        env = {"PATH": d + os.pathsep + os.environ["PATH"], "STANDIN_IPC_LOG": log, "STANDIN_LOG": mcp_log,
               "STANDIN_INBOX": inbox, "LM_AGENT_IPC_MCP": json.dumps([sys.executable, os.path.join(d, "mcp.py")]),
               "CLAUDE_CODE_SESSION_ID": "the-launchers-own-session"}
        return env, log, mcp_log, inbox

    @staticmethod
    def lines(path):
        if not os.path.exists(path):
            return []
        with open(path) as f:
            return [json.loads(line) for line in f if line.strip()]

    def private_config(self, run_dir):
        """The opencode.json a run's private server was given."""
        st = json.load(open(os.path.join(run_dir, "state.json")))
        with open(os.path.join(st["private_dir"], "opencode.json")) as f:
            return json.load(f)

    def test_ipc_adds_exactly_one_mcp_server_with_the_runs_identity(self):
        env, log, mcp_log, _ = self.ipc_standins()
        r = self.run_script("ipc_talk", "--ipc", "lmtest-ab12", env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        run = self.last_run()
        cfg = self.private_config(run)
        self.assertEqual(list(cfg["mcp"]), ["claude-ipc"], "the private server may reach no other MCP server")
        server = cfg["mcp"]["claude-ipc"]
        self.assertEqual(server["environment"], {"CLAUDE_IPC_ALIAS": "lmtest-ab12", "IPC_RUNTIME": "opencode", "IPC_MODEL": "echo"})
        self.assertEqual(server["command"], json.loads(env["LM_AGENT_IPC_MCP"]))
        self.assertIn(["register", "lmtest-ab12", "--service"], self.lines(log))
        # Offered to the model, and the launcher's own session does not travel with it.
        offered = [q["tools"] for q in REQUESTS if q["script"] == "ipc_talk" and not q["child"]][-1]
        self.assertIn("claude-ipc_ipc_send", offered)
        self.assertNotIn("claude-ipc_ipc_register", offered, "a run must not be able to take another name")

    def test_no_ipc_leaves_the_private_config_as_it_was(self):
        mod = self.load_agent()
        spec = {"ask": "pause", "skills": False, "cwd": self.work, "dirs": [], "web": False,
                "model": {"kind": "test", "provider": "fake", "id": "echo", "ref": "fake/echo"}}
        os.environ["LM_AGENT_TEST_PROVIDER"] = "http://127.0.0.1:9/v1"
        priv = tempfile.mkdtemp(dir=self.tmp)
        plain = mod.build_config(spec, priv)
        plain_text = open(os.path.join(priv, "lm-agent.md")).read()
        self.assertEqual(sorted(plain), ["agents", "default_agent", "experimental", "instructions", "providers"])
        self.assertEqual(plain_text, mod.INSTRUCTIONS)
        self.assertFalse([r for r in mod.agent_rules(spec) if "ipc" in r["action"]])
        with_ipc = mod.build_config(dict(spec, ipc={"name": "lmtest-ab12", "command": ["x"]}), priv)
        self.assertEqual({k: v for k, v in with_ipc.items() if k not in ("mcp", "agents")},
                         {k: v for k, v in plain.items() if k != "agents"},
                         "--ipc may change the MCP list and the agent's rules, nothing else")
        self.assertEqual(with_ipc["agents"]["lm-child"], plain["agents"]["lm-child"], "a sub-agent never gets the ipc tools")
        r = self.run_script("sum_right")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.last_run(), "private")), "a run without --ipc kept a session folder")

    def test_continue_on_an_unknown_run_says_why(self):
        r = self.agent("continue", "zzzz-none", "hello")
        self.assertEqual(r.returncode, 12, r.stderr)
        self.assertIn("no run matches", r.stderr)
        r = self.agent("continue", "--json", "zzzz-none", "hello")
        self.assertEqual(json.loads(r.stdout)["code"], "no_such_run")
        plain = self.run_script("sum_right")
        self.assertEqual(plain.returncode, 0, plain.stderr)
        r = self.agent("continue", os.path.basename(self.last_run()), "more")
        self.assertEqual(r.returncode, 12, r.stderr)
        self.assertIn("not started with --ipc", r.stderr)

    def test_wake_with_an_empty_inbox_does_nothing(self):
        env, log, _, _ = self.ipc_standins()
        self.assertEqual(self.run_script("ipc_talk", "--ipc", "lmtest-cd34", env=env).returncode, 0)
        run = self.last_run()
        before = {n: os.stat(os.path.join(run, n)).st_mtime_ns for n in ("state.json", "steps.log", "result.json")}
        r = self.agent("wake", os.path.basename(run), env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("no mail waiting for lmtest-cd34", r.stdout)
        self.assertIn(["inbox", "lmtest-cd34", "--consume"], self.lines(log))
        self.assertEqual(before, {n: os.stat(os.path.join(run, n)).st_mtime_ns for n in before}, "an empty wake touched the run")
        self.assertEqual(json.loads(self.agent("wake", "--json", os.path.basename(run), env=env).stdout)["handled"], [])

    def test_continue_and_wake_keep_the_agents_memory_and_key_stays_out(self):
        env, log, mcp_log, inbox = self.ipc_standins()
        self.assertEqual(self.run_script("ipc_talk", "--ipc", "lmtest-ef56", env=env).returncode, 0)
        run = self.last_run()
        name = os.path.basename(run)
        with open(inbox, "w") as f:
            json.dump({"messages": [{"id": "msg-aa11", "fromAlias": "gcc-work", "kind": "query", "body": "what is 2+2?"}]}, f)
        REQUESTS.clear()
        r = self.agent("wake", name, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("msg-aa11  from gcc-work  passed", r.stdout)
        turn = [q for q in REQUESTS if q["script"] == "ipc_talk" and not q["child"]]
        self.assertTrue(turn, "the follow-up turn never reached the model")
        asked = max(len(q["users"]) for q in turn)
        self.assertEqual(asked, 2, "the follow-up turn did not carry the first turn: the agent lost its session")
        self.assertIn("msg-aa11 from gcc-work", " ".join(turn[0]["users"]))
        self.assertIn("ipc_reply", " ".join(turn[0]["users"]))
        called = self.lines(env["STANDIN_LOG"])
        self.assertEqual([(c["tool"], c["alias"], c["runtime"], c["model"]) for c in called],
                         [("ipc_send", "lmtest-ef56", "opencode", "echo")])
        self.assertIsNone(called[0]["session"], "the launcher's own claude-ipc session reached the run's server")
        st = json.load(open(os.path.join(run, "state.json")))
        self.assertEqual(json.load(open(os.path.join(run, "result.json")))["turn"], 2)
        # continue by hand, same session
        r = self.agent("continue", name, "one more thing", env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        # stop ends the name and the folder
        r = self.agent("stop", name, env=env)
        self.assertIn("stopped", r.stdout)
        self.assertIn(["release", "lmtest-ef56"], self.lines(log))
        self.assertFalse(os.path.exists(st["private_dir"]), "the session folder outlived stop")
        r = self.agent("continue", name, "again", env=env)
        self.assertEqual(r.returncode, 12, r.stderr)
        self.assertIn("session is gone", r.stderr)

    def test_a_message_read_but_not_answered_waits_for_the_next_wake(self):
        """The first message makes the run pause on a question; the second is already out of the mailbox."""
        mod = self.load_agent()
        run = tempfile.mkdtemp(dir=self.tmp)
        mod.write_json(os.path.join(run, "spec.json"), {"ipc": {"name": "lmtest-mail"}})
        mail, turns, ends = [[{"id": "m1", "body": "first"}, {"id": "m2", "body": "second"}], []], [], ["waiting", "passed"]
        with unittest.mock.patch.object(mod, "find_run", lambda ref: (run, None, None)), \
                unittest.mock.patch.object(mod, "continue_problem", lambda d: None), \
                unittest.mock.patch.object(mod, "inbox_messages", lambda name: (mail.pop(0), None)), \
                unittest.mock.patch.object(mod, "start_turn", lambda d, text: turns.append(text.split("\n")[0]) or 1), \
                unittest.mock.patch.object(mod, "finish_turn", lambda d, pid: {"result": ends.pop(0), "exit": 0, "answer": ""}), \
                contextlib.redirect_stdout(io.StringIO()):
            mod.cmd_wake(["x"])
            self.assertEqual(turns, ["first"])
            mod.cmd_wake(["x"])
        self.assertEqual(turns, ["first", "second"], "the second message was lost")

    def test_a_second_follow_up_while_the_first_is_starting_is_told_busy(self):
        mod = self.load_agent()
        run, private = tempfile.mkdtemp(dir=self.tmp), tempfile.mkdtemp(dir=self.tmp)
        mod.write_json(os.path.join(run, "spec.json"), {"ipc": {"name": "lmtest-two"}})
        mod.write_json(os.path.join(run, "state.json"), {"status": "done", "private_dir": private, "session": "s"})
        child = subprocess.Popen(["sleep", "30"])       # a runner that has not said its own number yet
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        real = subprocess.Popen
        with unittest.mock.patch.object(mod.subprocess, "Popen", lambda a, **k: child if "_turn" in a else real(a, **k)):
            self.assertEqual(mod.take_turn(run, "one"), (child.pid, None))
            pid, why = mod.take_turn(run, "two")
        self.assertEqual((pid, why[0]), (None, "busy"))
        self.assertTrue(os.path.isdir(private), "the second call deleted the kept session")

    def test_each_turn_counts_only_its_own_tokens(self):
        mod = self.load_agent()
        export = lambda n: {"data": {"info": {"tokens": {"input": n}, "cost": n / 100}}}
        base, seen = {}, []
        for main, children in ((100, [200]), (150, [])):       # the main session's count runs on; a sub-agent's does not
            r = mod.Runner.__new__(mod.Runner)
            r.usage, r.main_usage = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0, "cost": None}, None
            r.count_usage(export(main))
            r.main_usage = dict(r.usage)
            for n in children:
                r.count_usage(export(n))
            turn, base = r.turn_usage(base)
            seen.append((turn["input"], turn["cost"]))
        self.assertEqual(seen, [(300, 3.0), (50, 0.5)])

    def test_a_lost_session_is_never_replaced_by_a_fresh_one(self):
        env, _, _, _ = self.ipc_standins()
        self.assertEqual(self.run_script("ipc_talk", "--ipc", "lmtest-9a8b", env=env).returncode, 0)
        run = self.last_run()
        st = json.load(open(os.path.join(run, "state.json")))
        data = os.path.join(st["private_dir"], "data")
        shutil.rmtree(data)   # the folder is still there, the session in it is not
        r = self.agent("continue", os.path.basename(run), "are you still there?", env=env)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("no new session was started", r.stderr)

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
        glob = lambda path, hidden=False: g.decide("glob", {"resources": ["*"],
                                                            "metadata": {"root": path, "path": path, "hidden": hidden}})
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

    def test_the_answer_note_is_dropped_even_when_a_lease_note_follows(self):
        """A local run releases its lease after the answer, which writes one more note. The held
        answer note must still be dropped, and a held note that is not the answer kept."""
        mod = self.load_agent()
        run = tempfile.mkdtemp(dir=self.tmp)
        r = mod.Runner.__new__(mod.Runner)
        r.steps = open(os.path.join(run, "steps.log"), "a", buffering=1)
        r.held_notes = ["The sum is 28.", "Part B of it"]
        r.release_notes(answer="The sum is 28.\nPart B of it")
        r.step("note", "unloaded gemma4:e4b")
        r.held_notes = ["I was reading data.csv"]
        r.release_notes()
        r.steps.close()
        with open(os.path.join(run, "steps.log")) as f:
            notes = [json.loads(l)["text"] for l in f]
        self.assertEqual(notes, ["unloaded gemma4:e4b", "I was reading data.csv"])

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

    # ── review fixes: search scope, child models, cloud providers, leases, flags, state, history ──

    def make_repo(self, name, files, links=(), ignore=""):
        root = os.path.join(self.tmp, name)
        for rel, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
            with open(os.path.join(root, rel), "w") as f:
                f.write(text)
        for rel, target in links:
            os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
            os.symlink(target, os.path.join(root, rel))
        if ignore:
            with open(os.path.join(root, ".gitignore"), "w") as f:
                f.write(ignore)
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        return root

    def test_search_scope_is_what_ripgrep_would_open(self):
        """A root grep in a real repo: gitignored folders (.venv with links that lead outside,
        node_modules with an .env), links ripgrep never follows, brace includes, glob advice
        that fits, and doc files named for a secret topic. A secret ripgrep would open still refuses."""
        mod = self.load_agent()
        repo = self.make_repo("rgrepo", {
            "src/a.py": "A\n", "src/b.ts": "B\n", "README.md": "R\n", "docs/never-share-credentials.md": "D\n",
            ".venv/lib/x.pem": "SECRET\n", "node_modules/pkg/.env": "SECRET\n", "ignored/k.key": "SECRET\n",
            "keys/k.pem": "SECRET\n", "secrets/notes.md": "S\n"},
            links=[(".venv/bin/python", "/usr/bin/python3"), ("link_out", self.outside)],
            ignore=".venv/\nnode_modules/\nignored/\nkeys/\nsecrets/\n")
        withenv = self.make_repo("rgenv", {".env": "SECRET\n", "c.py": "C\n"})

        def ask(root, action, path, include=None, pattern=None, hidden=False):
            meta = {"root": ".", "path": path, "include": include, "hidden": hidden}
            return mod.PathGuard(root, []).decide(action, {"resources": [pattern or "x"], "metadata": meta})
        grep = lambda root, path, include=None: ask(root, "grep", path, include=include)
        glob = lambda root, path, pattern, hidden=False: ask(root, "glob", path, pattern=pattern, hidden=hidden)
        self.assertIsNone(grep(repo, "."), "a root grep was refused over files ripgrep skips")
        self.assertIsNone(grep(repo, ".", "*.py"))
        self.assertIsNone(grep(repo, ".", "*.{py,ts}"))
        self.assertIsNone(grep(withenv, ".", "*.{py,ts}"), "a brace include must narrow the check")
        why = grep(withenv, ".")
        self.assertIsNotNone(why, "an .env ripgrep would open must refuse")
        self.assertIn("(.env)", why, "the refusal names the file, so the model can leave it out")
        # A glob pattern that names ignored files lists them anyway: ripgrep's --glob overrides
        # .gitignore. The check asks ripgrep, so it sees this too.
        plain = glob(repo, ".", "*")
        self.assertIsNotNone(plain, "glob * would list keys/k.pem despite .gitignore")
        self.assertIsNone(glob(repo, ".", "**/*.pem"), "ripgrep never enters the ignored keys/ for this pattern")
        self.assertNotIn("leave hidden off", plain, "hidden is already off, so that advice cannot help")
        self.assertIsNone(glob(repo, ".", "*.py"))
        self.assertIn("leave hidden off", glob(withenv, ".", "*", hidden=True))
        g = mod.PathGuard(repo, [])
        self.assertTrue(mod.is_secret_name("credentials.json") and mod.is_secret_name("secrets"))
        self.assertFalse(mod.is_secret_name("never-share-credentials.md"))
        self.assertIsNotNone(g.check("secrets/notes.md"), "a folder named for secrets still counts")

    def dry_run(self, mod, argv):
        """cmd_run in this process with the runner not started. Returns the exit code, the run
        folder, what attach was given, and the files cmd_run wrote after it started the runner."""
        mod.RUNS = tempfile.mkdtemp(dir=self.tmp)
        mod.TEST = True
        real_popen, real_write = mod.subprocess.Popen, mod.write_json
        spawned, seen, late = [], {}, []

        class Spawn:
            pid = 999999

        def popen(cmd, *a, **k):
            if "_runner" in cmd:
                spawned.append(cmd[-1])
                return Spawn()
            return real_popen(cmd, *a, **k)

        def write(path, obj):
            if spawned:
                late.append(os.path.basename(path))
            real_write(path, obj)

        def attach(run_dir, as_json, **kw):
            seen.update(kw)
            return 0
        with unittest.mock.patch.object(mod.subprocess, "Popen", popen), \
                unittest.mock.patch.object(mod, "write_json", write), unittest.mock.patch.object(mod, "attach", attach):
            try:
                rc = mod.cmd_run(argv)
            except SystemExit as e:
                rc = e.code
        return rc, (spawned or [None])[0], seen, late

    def test_each_helper_runs_on_its_own_model(self):
        del REQUESTS[:]
        r = self.run_script("two_helpers", "--helpers", "fake/echo2,fake/echo3")
        res = json.load(open(os.path.join(self.last_run(), "result.json")))
        self.assertEqual(r.returncode, 0, (r.stdout[-400:], r.stderr[-400:]))
        self.assertEqual(sorted(c["model"] for c in res["children"]), ["fake/echo2", "fake/echo3"], res["children"])
        self.assertEqual(sorted(q["model"] for q in REQUESTS if q["child"]), ["echo2", "echo2", "echo3", "echo3"])

    def test_the_answer_waits_for_a_child_that_finishes_late(self):
        r = self.run_script("late_child", "--json")
        res = json.loads(r.stdout)
        self.assertTrue(res["answer"].startswith("Final:"), res["answer"])
        # The race the live run hit: the answer came first, the child ended after it.
        loader = importlib.machinery.SourceFileLoader("lmagent", AGENT)
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("lmagent", loader))
        loader.exec_module(mod)
        fake = types.SimpleNamespace(spec={}, main_done_at=100.0,
                                     children={"s1": {"end": 105.0}})
        final = lambda tick: mod.Runner.answer_is_final(fake, tick)
        self.assertFalse(final(106.0), "the answer was taken while the child's result was on its way")
        self.assertTrue(final(105.0 + mod.RESUME_GRACE))
        fake.children["s1"]["end"] = 99.0
        self.assertTrue(final(100.5), "a child that ended before the answer must not delay it")

    def test_another_build_of_a_model_keeps_its_limits(self):
        mod = self.load_agent()
        self.assertEqual(mod.local_limits("qwen3.6:35b-a3b-mtp-q4_K_M"), mod.LOCAL_LIMITS["qwen3.6:35b-a3b"])
        self.assertEqual(mod.local_limits("qwen3.6:35b"), (131072, 8192))

    def test_a_tuned_local_model_keeps_its_thinking_level(self):
        mod = self.load_agent()
        _, run, _, _ = self.dry_run(mod, ["-m", "fake/echo", "go"])
        spec = json.load(open(os.path.join(run, "spec.json")))
        spec["helpers"] = [{"kind": "local", "provider": "ollama", "id": i, "ref": "ollama/" + i} for i in ("qwen4:35b-a3b", "gemma4:26b")]
        with unittest.mock.patch.dict(os.environ, {"LM_AGENT_TEST_PROVIDER": self.env["LM_AGENT_TEST_PROVIDER"]}):
            got = mod.build_config(spec, tempfile.mkdtemp(dir=self.tmp))["providers"]["ollama"]["models"]
        self.assertEqual(got["qwen4:35b-a3b"]["settings"], {"reasoningEffort": "low"})
        self.assertNotIn("settings", got["gemma4:26b"])

    def test_a_helper_nobody_allowed_never_starts(self):
        self.run_script("stray_helper", "--helpers", "fake/echo2")
        res = json.load(open(os.path.join(self.last_run(), "result.json")))
        self.assertEqual(res["children"], [])
        self.assertFalse([q for q in REQUESTS if q["child"] and q["script"] == "count_b" and q["model"] == "zz"])

    def test_an_unknown_helper_model_is_refused_before_anything_runs(self):
        r = self.agent("run", "-m", "fake/echo", "--helpers", "zz-no-such-model", "SCRIPT=sum_right go")
        self.assertEqual(r.returncode, 2, r.stderr[-300:])
        self.assertIn("zz-no-such-model", r.stderr)

    def test_child_model_spec_and_preparation(self):
        """A cloud child gets a full model spec, and the runner prepares every model a run uses:
        a lease for a local child under a cloud parent, the Google key for a cloud child under a
        local parent."""
        mod = self.load_agent()
        rc, run, _, _ = self.dry_run(mod, ["-m", "fake/echo", "--child-model", "hydrogen", "go"])
        self.assertEqual(rc, 0)
        spec = json.load(open(os.path.join(run, "spec.json")))
        self.assertEqual(spec["child_model"]["provider"], "google")
        with unittest.mock.patch.dict(os.environ, {"LM_AGENT_TEST_PROVIDER": self.env["LM_AGENT_TEST_PROVIDER"]}):
            cfg = mod.build_config(spec, tempfile.mkdtemp(dir=self.tmp))
        self.assertIn(spec["child_model"]["id"], cfg["providers"]["google"]["models"])
        calls = []
        local = {"kind": "local", "provider": "ollama", "id": "gemma4:e4b-it-qat", "ref": "ollama/gemma4:e4b-it-qat"}
        cloud = {"kind": "cloud", "provider": "google", "id": "gemini-4-hydrogen", "ref": "google/gemini-4-hydrogen"}
        prepared = []
        for parent, child, helpers in ((cloud, local, []), (local, cloud, []), (cloud, None, [local]), (local, None, [cloud])):
            run = tempfile.mkdtemp(dir=self.tmp)
            mod.write_json(os.path.join(run, "spec.json"), dict(spec, model=parent, child_model=child, helpers=helpers))
            r = mod.Runner(run)
            calls = []
            with unittest.mock.patch.object(mod, "ollama_expiry", lambda m: None), \
                    unittest.mock.patch.object(mod, "warm", lambda *a: calls.append(a) or subprocess.CompletedProcess(a, 0, "", "")), \
                    unittest.mock.patch.object(mod, "google_credential", lambda: calls.append("key") or None):
                r.start(tempfile.mkdtemp(dir=self.tmp))
            prepared.append(calls)
        self.assertEqual(prepared[0], [("on", "gemma4:e4b-it-qat", "60m"), "key"],
                         "a local child under a cloud parent was not leased")
        self.assertEqual(prepared[2:], [prepared[0]] * 2, "a helper was not prepared as a child is")
        self.assertEqual(prepared[1], [("on", "gemma4:e4b-it-qat", "60m"), "key"],
                         "a cloud child under a local parent got no key")

    def test_non_google_cloud_model_is_refused_with_a_hint(self):
        r = self.agent("run", "-m", "openai/gpt-6.2-sol", "say ok")
        self.assertEqual(r.returncode, 11, r.stderr)
        self.assertIn("lm gpt", r.stderr)
        r = self.agent("run", "--json", "-m", "fake/echo", "--child-model", "openai/gpt-6.2-sol", "say ok")
        self.assertEqual(r.returncode, 11, r.stderr)
        self.assertEqual(json.loads(r.stdout)["code"], "unavailable")

    def test_leases_release_only_what_the_run_took(self):
        """A pinned or longer-held model is used without a lease and left loaded; a lease another
        live run shares is not ended; a shorter lease this run extended is put back; and a dead
        runner's lease is given back by the cleanup that finds it."""
        mod = self.load_agent()
        mod.RUNS = tempfile.mkdtemp(dir=self.tmp)
        mod.HISTORY = os.path.join(mod.RUNS, "history.jsonl")
        calls, expiry = [], {}
        warm = lambda *a: calls.append(a) or subprocess.CompletedProcess(a, 0, "", "")
        model = "gemma4:e4b-it-qat"
        local = {"kind": "local", "provider": "ollama", "id": model, "ref": f"ollama/{model}"}

        def runner():
            run = tempfile.mkdtemp(dir=mod.RUNS)
            mod.write_json(os.path.join(run, "spec.json"), {"model": local, "cwd": self.work, "dirs": []})
            return mod.Runner(run)
        with unittest.mock.patch.object(mod, "warm", warm), \
                unittest.mock.patch.object(mod, "ollama_expiry", lambda m: expiry.get(m)):
            expiry[model] = mod.PINNED
            r = runner()
            self.assertIsNone(r.take_lease(model))
            r.cleanup()
            self.assertEqual(calls, [], "a pinned model was leased or unloaded")
            expiry.pop(model)
            r = runner()
            r.take_lease(model)
            self.assertEqual(calls, [("on", model, "60m")])
            other = runner()   # another live run on the same model
            mod.write_json(os.path.join(other.run_dir, "state.json"), {"status": "running", "runner_pid": os.getpid()})
            expiry[model] = 3000
            r.cleanup()
            self.assertNotIn(("off", model), calls, "a model another live run uses was unloaded")
            os.remove(os.path.join(other.run_dir, "state.json"))
            calls.clear()
            expiry[model] = 600   # someone's ten-minute lease, extended by this run
            r = runner()
            r.take_lease(model)
            expiry[model] = 3500
            r.cleanup()
            restore = [c for c in calls if c[0] == "on" and c[2].endswith("s")]
            self.assertTrue(restore and 500 < int(restore[0][2][:-1]) <= 600, calls)
            calls.clear()
            expiry.pop(model)
            r = runner()
            r.take_lease(model)
            state = json.load(open(os.path.join(r.run_dir, "state.json")))
            self.assertEqual([x["model"] for x in state["leases"]], [model])
            mod.mark_dead(r.run_dir, dict(state, status="running"))
            self.assertIn(("off", model), calls, "a dead runner's lease was never given back")

    def test_json_errors_and_end_of_flags(self):
        r = self.agent("run", "--json", "--dir", "/nonexistent-lm-agent-dir", "x")
        self.assertEqual(r.returncode, 12)
        self.assertEqual(json.loads(r.stdout)["code"], "no_such_folder")
        r = self.agent("answer", "--json", "zzzz-none", "x", env={"LM_AGENT_RUNS": tempfile.mkdtemp(dir=self.tmp)})
        self.assertEqual(r.returncode, 12)
        self.assertFalse(json.loads(r.stdout)["ok"])
        r = self.agent("run", "--json", "-m", "fake/echo", "x", env={"PATH": "/usr/bin:/bin"})
        self.assertEqual(r.returncode, 11, r.stderr)
        self.assertIn("opencode", json.loads(r.stdout)["message"])
        r = self.agent("run", "-m", "fake/echo", "--", "-x", "SCRIPT=sum_right", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("28", r.stdout, "after --, --json is part of the task, not a flag")

    def test_runner_state_is_not_overwritten_by_the_launcher(self):
        """Once the runner starts it is the only writer of state.json. A launcher that read the
        state and wrote it back could erase the private folder the runner had just recorded,
        and the cleanup after a crash would then leave the key copy behind."""
        mod = self.load_agent()
        rc, run, kw, late = self.dry_run(mod, ["-m", "fake/echo", "go"])
        self.assertEqual(rc, 0)
        self.assertNotIn("state.json", late, "the launcher wrote state.json while the runner may be writing it")
        self.assertEqual(kw.get("runner_pid"), 999999, "the follower was not told the runner's pid")

    def test_history_is_owner_only_and_counts_tokens(self):
        mod = self.load_agent()
        path = os.path.join(tempfile.mkdtemp(dir=self.tmp), "h.jsonl")
        mod.append_line(path, {"a": 1})
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        os.chmod(path, 0o644)
        mod.append_line(path, {"a": 2})
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600, "an old world-readable history was left so")
        r = self.run_script("sum_right", "--check", "true")
        self.assertEqual(r.returncode, 0, r.stderr)
        row = self.history()[-1]
        self.assertGreaterEqual(row["tokens"]["input"], 5, row)
        self.assertIn("cost", row)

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
