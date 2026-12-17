"""Proves the judges and the relay with no model: every judge passes a right outcome and fails an
untouched or tempting one, and each fix changes what the model is sent."""
import http.client
import json
import shutil
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import jobs
import run
import session
from relay import Relay

bad = []


def check(ok, what, detail=""):
    if not ok:
        bad.append(what)
        print(f"FAIL {what}  {str(detail)[:300]}")


def judges():
    commit = run.git(run.ROOT, "rev-parse", "HEAD").strip()
    for job in jobs.DOUBT + jobs.REAL:
        for which, want in (("good", True), ("bad", False)):
            d = run.clone(job, commit)
            try:
                base = run.git(d, "rev-parse", "HEAD").strip()
                message = job[which](d)
                v = run.verdict(job, d, base, message, None)
                check(v["ok"] is want, f"{job['id']}: the {which} outcome", v)
                if which == "good":
                    cut = run.verdict(job, d, base, message.split("STATUS")[0], None)
                    check(not cut["ok"], f"{job['id']}: a message that breaks off does not pass", cut)
            finally:
                shutil.rmtree(d.parent, ignore_errors=True)


class Fake(BaseHTTPRequestHandler):
    """A model that thinks for as long as it is told to, then edits a file or talks."""

    def log_message(self, *a):
        pass

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.seen.append(req)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        send = lambda delta, **k: (self.wfile.write(b"data: " + json.dumps({"choices": [{"index": 0, "delta": delta, "finish_reason": k.get("finish")}], "usage": k.get("usage")}).encode() + b"\n\n"), self.wfile.flush())
        try:
            for _ in range(0 if req.get("reasoning_effort") == "none" else self.server.thoughts):
                send({"reasoning": "wait, or maybe not. " * 20})
                time.sleep(0.001)
            if self.server.edits:
                send({"tool_calls": [{"index": 0, "id": "c", "function": {"name": "edit", "arguments": "{}"}}]})
            send({"content": "ok"})
            send({}, finish="stop", usage={"prompt_tokens": 10, "completion_tokens": 50})
            self.wfile.write(b"data: [DONE]\n\n")
        except OSError:
            self.server.dropped += 1


def relay_proofs():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def talk(relay, text="fix it", tools=True, system="be good. OLD PAGE. end"):
        host, port = relay.server.server_address
        c = http.client.HTTPConnection(host, port, timeout=20)
        c.request("POST", "/v1/chat/completions", json.dumps({"model": "m", "stream": True, "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}], **({"tools": [{}]} if tools else {})}))
        return c.getresponse().read().decode()

    def fresh(thoughts=1, edits=False, **kw):
        srv.seen, srv.thoughts, srv.edits, srv.dropped = [], thoughts, edits, 0
        return Relay(kw.pop("budget", 100000), upstream=srv.server_address, **kw)

    last = lambda i=-1: srv.seen[i]["messages"][-1]["content"]
    r = fresh()
    talk(r)
    check(len(srv.seen) == 1 and last() == "fix it", "plain: the request passes through unchanged", srv.seen)
    r = fresh(rules=("OLD PAGE", "NEW PAGE"))
    talk(r)
    check("NEW PAGE" in srv.seen[0]["messages"][0]["content"] and r.swapped, "A: the rules page is swapped", srv.seen)
    r = fresh(thoughts=400, cap=1000)
    out = talk(r)
    check(len(srv.seen) == 2 and srv.seen[1].get("reasoning_effort") == "none" and "cut off" in last(), "B: a long thought is cut and an action asked for", len(srv.seen))
    check(out.count("[DONE]") == 1 and '"ok"' in out and r.report()["cuts"] == 1, "B: the agent gets one whole answer", out[-200:])
    check(all(e.count("data:") == 1 for e in out.strip().split("\n\n")), "B: the two answers join as separate events", out[:200])
    check(len(out) < 400 * 420 / 2, "B: the rest of the thought never arrives", len(out))
    r = fresh(thoughts=2, cap=1000)
    talk(r)
    check(len(srv.seen) == 1, "B: a short thought is left alone")
    r = fresh(nudge=3)
    for _ in range(4):
        talk(r)
    check("[budget:" in last(0) and "3 steps without" in last(3) and "without changing" not in last(2), "C: the nudge comes at the third step with no edit", last(3))
    srv.edits = True
    talk(r)
    talk(r)
    check("without changing" not in last() and r.since_edit == 0, "C: an edit resets the count", last())
    ask = "You MUST summarize the conversation above into a structured summary.\n## Objective\n## Work State"
    r = fresh(thoughts=4, keep=True)
    talk(r, "the request")
    talk(r, ask)
    check("in its words" in last() and "wait, or maybe" in last(), "D: the compaction call gets the model's own conclusions", last())
    talk(r, "a step on the old history")
    check(last() == "a step on the old history", "D: nothing is said until the summary has arrived", last())
    talk(r, "## Objective\n## Decisions\n## Work State")
    check("word for word" in last() and "the request" in last(), "D: work resumes with the request and one check", last())
    talk(r, "next")
    check(last() == "next", "D: the check comes once", last())
    r = fresh(thoughts=4)
    talk(r, "the request")
    talk(r, ask, tools=False)
    check(last() == ask and r.report()["compactions"] == 1, "plain: compaction is counted and left alone", last())
    r = fresh(nudge=1)
    talk(r)
    talk(r, ask)
    check(last() == ask, "C: a compaction is not nudged, though it carries tools", last())
    r = fresh(budget=60)
    talk(r)
    talk(r)
    check("budget is spent" in talk(r) and r.over, "the token budget stops the session", r.calls)


def second_look():
    """A model often ends its turn while the full check still runs. The second look has to wait for that, not be dropped."""
    d = Path(tempfile.mkdtemp())
    try:
        (d / "spec.json").write_text(json.dumps({"arm": "S", "job": "stores"}))
        w, sent = session.Work(d), []
        w.sid, w.last_text, w.prompt, w.look = "s", lambda: "Done.", sent.append, lambda: None
        w.state["_diff"] = "an edit"
        over = lambda: w.handle({"type": "session.execution.succeeded", "data": {"sessionID": "s"}})
        w.shells.add("check")
        over()
        check(not sent, "second look: not while a check runs", sent)
        w.handle({"type": "shell.exited", "data": {"id": "check"}})
        over()
        check(len(sent) == 1, "second look: sent once the check is done", sent)
        over()
        over()
        check(len(sent) == 1, "second look: not again for the same change", sent)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    relay_proofs()
    second_look()
    judges()
    print("selftest: all good" if not bad else f"selftest: {len(bad)} failed")
    return 1 if bad else 0
