#!/usr/bin/env python3
"""Works with a model the way the owner would: give it a job, answer what it asks, read what it
says, and reply or accept. Nothing cuts it off.

    session.py plan NAME --jobs a,b --arms plain,A+C    shuffle every job and setup into one order
    session.py next                                     start the next one; which setup it got stays hidden
    session.py start JOB [--arm A+B]                    start one by hand, for practice
    session.py wait [RUN]            returns when the model needs you: a question, a permission, a finished turn
    session.py say [RUN] "text"      answers the question, or sends the next message
    session.py allow|refuse [RUN] ["why"]      settles a permission
    session.py accept [RUN]          the job is over; judge what it left. Only after a finished turn
    session.py abandon [RUN]         stop a session that will not get there; counts as not finished
    session.py grade [RUN]           a GPT model that knows neither the setup nor the script's verdict reads the result
    session.py show [RUN]            what it has done so far

Every run keeps its raw record in results/sessions/RUN: each event, each model call with its full
thinking, every word said by either side, and the files as they were after each edit.
Until a run is over, what you see here leaves out the setup and the judge's readings.
"""
import argparse
import base64
import http.client
import json
import os
import queue
import random
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(ROOT / "lib")]
import jobs  # noqa: E402
import ocserve  # noqa: E402
import run as bench  # noqa: E402
from relay import Relay  # noqa: E402

RUNS = HERE / "results" / "sessions"
NEEDS_YOU = ("question", "permission", "turn", "looping", "over")
HIDDEN = ("arm", "right_at", "edits", "_diff", "ok", "why")     # what would tip off the person playing the owner
QUIET_SECS = 900
SAME_CALL = 6           # the same tool call with the same input this many times is worth a look


def read(p, default=None):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return default


def write(p, obj):
    tmp = p.with_suffix(".part")
    tmp.write_text(json.dumps(obj, indent=1))
    os.replace(tmp, p)


def latest():
    runs = sorted(RUNS.glob("*/state.json"), key=lambda p: p.stat().st_mtime)
    if not runs:
        raise SystemExit("no runs yet")
    return runs[-1].parent


class Server:
    """A private opencode server in the job's folder, set up as `lm opencode` sets one up."""

    def __init__(self, folder, relay_url, model, gcc, context, output, log, hide, show):
        cfg = ocserve.config("ollama/" + model, gcc, str(folder))
        entry = cfg.setdefault("provider", {}).setdefault("ollama", {})
        entry["options"] = {"baseURL": relay_url}
        entry.setdefault("models", {}).setdefault(model, {})["limit"] = {"context": context, "output": output}
        self.password = secrets.token_urlsafe(24)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("OPENCODE_", "LM_GATE"))}
        if (folder / "bin/lm").exists():
            env["PATH"] = f"{folder}/bin:{env['PATH']}"       # its own lm, as in the real checkout
        env.update(OPENCODE_PASSWORD=self.password, OPENCODE_CLIENT="lm-steady", OPENCODE_CONFIG_CONTENT=json.dumps(cfg), LM_GEMINI_FALLBACK_LOCAL="false")
        self.proc = subprocess.Popen([sys.executable, str(HERE / "boxed.py"), hide, show, model, "opencode", "serve", "--stdio", "--port", "0", "--hostname", "127.0.0.1"],
                                     cwd=folder, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(log, "w"), start_new_session=True)
        self.url = json.loads(self.proc.stdout.readline().decode())["url"]
        threading.Thread(target=self.proc.stdout.read, daemon=True).start()
        self.auth = "Basic " + base64.b64encode(f"opencode:{self.password}".encode()).decode()

    def call(self, method, path, body=None, timeout=120):
        req = urllib.request.Request(self.url + path, method=method, data=None if body is None else json.dumps(body).encode(), headers={"Authorization": self.auth, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                text = r.read().decode()
                return r.status, json.loads(text) if text.strip() else None
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(errors="replace")[:600]
        except OSError as e:
            return 0, str(e)

    def events(self, sink):
        def loop():
            u = urllib.parse.urlparse(self.url)
            try:
                c = http.client.HTTPConnection(u.hostname, u.port)
                c.request("GET", "/api/event", headers={"Authorization": self.auth, "Accept": "text/event-stream"})
                buf = []
                for raw in c.getresponse().fp:
                    line = raw.decode(errors="replace").rstrip("\r\n")
                    if line.startswith("data:"):
                        buf.append(line[5:].lstrip())
                    elif not line and buf:
                        sink.put(json.loads("\n".join(buf)))
                        buf = []
            except (OSError, ValueError):
                pass
            sink.put({"type": "closed"})
        threading.Thread(target=loop, daemon=True).start()

    def close(self):
        self.proc.stdin.close()
        try:
            self.proc.wait(15)
        except subprocess.TimeoutExpired:
            os.killpg(self.proc.pid, 9)


class Work:
    def __init__(self, d):
        self.d, self.spec = d, read(d / "spec.json")
        self.t0 = time.time()
        self.state = {"run": d.name, **self.spec, "status": "starting", "edits": 0, "right_at": None, "restarts": 0, "asked": 0, "replies": 0, "turns": 0}
        self.events_log = open(d / "events.jsonl", "a")
        self.q, self.main_open, self.pending, self.shells = queue.Queue(), False, [], set()
        self.said, self.moved, self.odd = [], time.time(), None
        self.same, self.names, self.inputs = {}, {}, {}

    def set(self, **kw):
        self.state.update(kw)
        self.state["minutes"] = round((time.time() - self.t0) / 60, 1)
        if self.state["status"] not in ("starting", "over"):
            # The oldest thing waiting for the owner comes first. A turn is over only when nothing runs in the background.
            if self.pending:
                self.state.update(status=self.pending[0]["kind"], need=self.pending[0]["asks"])
            elif self.odd:
                self.state.update(status="looping", need=self.odd)
            elif self.main_open or self.shells:
                self.state.update(status="working", need=None)
            else:
                self.state.update(status="turn", need=self.said[-1] if self.said else "")
        write(self.d / "state.json", self.state)

    def talk(self, who, text):
        with open(self.d / "conversation.md", "a") as f:
            f.write(f"\n## {who}, minute {(time.time() - self.t0) / 60:.1f}\n\n{text}\n")

    def prompt(self, text):
        self.main_open, self.moved = True, time.time()
        st, body = self.server.call("POST", f"/api/session/{self.sid}/prompt", {"text": text})
        if st != 200:
            raise RuntimeError(f"the message was refused: HTTP {st} {body}")

    def go(self):
        job = next(j for j in jobs.DOUBT + jobs.REAL + jobs.ASKS + jobs.PRACTICE if j["id"] == self.spec["job"])
        self.job = job
        repo = bench.clone(job, job.get("commit") or self.spec["commit"], replay=False)
        self.repo, self.base = repo, bench.git(repo, "rev-parse", "HEAD").strip()
        home = Path(job.get("repo") or ROOT).expanduser()
        hide = [ROOT / "probe", ROOT / ".claude", ROOT / ".git"] + ([home] if home != ROOT else [])
        show = [home / s for s in job.get("share", [])] if home != ROOT else []
        self.relay = Relay(None, record=self.d / "calls.jsonl", **bench.fixes(self.spec["arm"]))
        self.server = None
        try:
            self.server = Server(repo, self.relay.url, self.spec["model"], self.spec["gcc"], self.spec["context"], self.spec["output"], self.d / "server.log", ":".join(map(str, hide)), ":".join(map(str, show)))
            self.relay.watched = True
            self.server.events(self.q)
            st, body = self.server.call("POST", "/api/session", {"location": {"directory": str(repo)}, "model": {"providerID": "ollama", "id": self.spec["model"]}, "title": f"steady {self.d.name}"})
            if st != 200:
                raise RuntimeError(f"no session: HTTP {st} {body}")
            self.sid = body["data"]["id"]
            self.main_open = True
            self.set(session=self.sid, repo=str(repo), status="working")
            self.talk("Owner", job["prompt"])
            self.prompt(job["prompt"])
            self.loop()
        except Exception as e:  # noqa: BLE001  whatever went wrong belongs in the record
            self.set(broken=f"{type(e).__name__}: {e}")
        finally:
            self.finish()

    def loop(self):
        while True:
            try:
                ev = self.q.get(timeout=0.3)
                self.events_log.write(json.dumps({"t": round(time.time() - self.t0, 2), **ev}) + "\n")
                self.events_log.flush()
                self.handle(ev)
            except queue.Empty:
                pass
            if self.server.proc.poll() is not None:
                raise RuntimeError("the opencode server ended")
            if self.main_open and not (self.pending or self.shells or self.odd) and time.time() - self.moved > QUIET_SECS:
                self.odd = f"{QUIET_SECS // 60} minutes with no new step or message"
                self.set()
            msg = read(self.d / "inbox.json")
            if msg:
                (self.d / "inbox.json").unlink()
                note = None
                if msg["verb"] == "accept" and self.state["status"] != "turn":
                    note = f"not now: it is {self.state['status']}"
                elif msg["verb"] in ("accept", "abandon"):
                    self.state["abandoned"] = msg["verb"] == "abandon"
                    write(self.d / "outbox.json", {"ok": True})
                    return
                else:
                    note = self.take(msg)
                write(self.d / "outbox.json", {"ok": not note, "note": note})

    def take(self, msg):
        """Deliver what the owner said. Returns why not, if it did not arrive."""
        text, first = msg.get("text") or "", self.pending[0] if self.pending else None
        if msg["verb"] in ("allow", "refuse"):
            if not first or first["kind"] != "permission":
                return "no permission is waiting"
            p = first["data"]
            st, body = self.server.call("POST", f"/api/session/{p['sessionID']}/permission/{p['id']}/reply", {"decision": "once"} if msg["verb"] == "allow" else {"decision": "reject", "message": text or "No."})
        elif first and first["kind"] == "question":
            form = first["data"]
            fields = form["fields"]
            parts = text.split("\n---\n") if len(fields) > 1 else [text]
            if len(parts) != len(fields):
                return f"it asked {len(fields)} things: separate the answers with a line of ---"
            answer = {f["key"]: [x.strip() for x in v.split(",")] if f.get("type") == "multiselect" else v for f, v in zip(fields, parts)}
            st, body = self.server.call("POST", f"/api/session/{form['sessionID']}/form/{form['id']}/reply", {"answer": answer})
        elif first:
            return "a permission is waiting: allow or refuse it first"
        else:
            if self.state["status"] != "turn":
                self.state["stepped_in"] = self.state.get("stepped_in", 0) + 1
            self.odd = None
            self.same.clear()
            self.talk("Owner", text)
            self.state["replies"] += 1
            self.prompt(text)
            return self.set()
        if st not in (200, 204):
            return f"opencode refused it: HTTP {st} {body}"
        self.pending.pop(0)
        self.state["replies"] += 1
        self.moved = time.time()
        self.talk(f"Owner, to the {first['kind']}", f"{msg['verb']} {text}".strip())
        return self.set()

    def ask(self, kind, data, asks):
        self.pending.append({"kind": kind, "data": data, "asks": asks})
        self.state["asked"] += kind == "question"
        self.talk(f"Model, {kind}", asks)
        self.set()

    def handle(self, ev):
        typ, data = ev.get("type", ""), ev.get("data") or {}
        if typ == "closed":
            raise RuntimeError("lost the event stream")
        if typ == "permission.asked":
            return self.ask("permission", data, f"{data.get('action')} {data.get('resources')} {(data.get('metadata') or {}).get('reason', '')}")
        if typ == "form.created":
            form = data.get("form") or {}
            return self.ask("question", form, "\n".join(f"{f.get('title') or ''}: {f.get('description') or ''}  options: {', '.join(o.get('label', '') for o in f.get('options') or []) or 'free text'}" for f in form.get("fields") or []))
        if typ == "shell.created" and ((data.get("info") or {}).get("metadata") or {}).get("sessionID") == getattr(self, "sid", None):
            self.shells.add(data["info"]["id"])
        elif typ == "shell.exited":
            self.shells.discard(data.get("id"))
            self.moved = time.time()
            self.look()
            self.set()
        if data.get("sessionID") != getattr(self, "sid", None):
            return None
        if typ == "session.tool.input.started":
            self.names[data.get("id")] = data.get("name")
        elif typ == "session.tool.called":
            self.moved = time.time()
            key = (self.names.get(data.get("id")), json.dumps(data.get("input"), sort_keys=True))
            self.same[key] = self.same.get(key, 0) + 1
            if self.same[key] == SAME_CALL:
                self.odd = f"the same call {SAME_CALL} times with no change between: {key[0]} {key[1][:300]}"
                self.set()
        elif typ == "session.tool.success" and self.names.get(data.get("id")) in ("edit", "write", "patch", "apply_patch", "shell", "bash"):
            self.look()
        elif typ == "session.retry.scheduled":
            # opencode tries again by itself. The model comes back without its stay-loaded setting, so ask for that once more.
            self.state["restarts"] += 1
            warm = [str(ROOT / "bin/warm"), "on", self.spec["model"], "8h"]
            threading.Timer(45, lambda: subprocess.run(warm, capture_output=True)).start()
            self.set()
        elif typ == "session.execution.started":
            # Also when a background command ends and wakes the model by itself.
            self.main_open, self.moved = True, time.time()
            self.set()
        elif typ.startswith("session.execution."):
            self.main_open = False
            if typ.endswith("succeeded"):
                self.said.append(self.last_text())
                self.talk("Model", self.said[-1])
                self.state["turns"] += 1
                self.odd = None
                self.set()
            else:
                self.recover((data.get("error") or {}).get("message") or typ)
        return None

    def recover(self, err):
        """The memory guard or a crash took the model away. Wait until it answers again, then tell it to go on, as the owner would."""
        self.state["restarts"] += 1
        self.main_open = True
        self.talk("Harness", f"the turn broke off: {str(err)[:400]}")
        self.set()
        if self.state["restarts"] > 12:
            raise RuntimeError(f"broke off 13 times: {err}")
        for _ in range(60):
            if subprocess.run([str(ROOT / "bin/warm"), "on", self.spec["model"], "8h"], capture_output=True).returncode == 0:
                return self.prompt("The model server restarted. Carry on from where you were.")
            time.sleep(10)
        raise RuntimeError("the model did not come back in ten minutes")

    def last_text(self):
        st, body = self.server.call("GET", f"/api/session/{self.sid}/message?limit=50&order=desc")
        for m in (body or {}).get("data") or [] if st == 200 else []:
            if m.get("type") == "assistant":
                return "\n".join(c.get("text", "") for c in m.get("content") or [] if c.get("type") == "text").strip()
        return ""

    def diff(self):
        """Everything that differs from the start, new files included, without touching the job's own git index."""
        index = self.d / "index"
        shutil.copy(self.repo / ".git/index", index)
        env = {**os.environ, "GIT_INDEX_FILE": str(index)}
        subprocess.run(["git", "-C", str(self.repo), "add", "-A"], env=env, capture_output=True)
        return subprocess.run(["git", "-C", str(self.repo), "diff", "--cached", self.base], env=env, capture_output=True, text=True, errors="replace").stdout

    def look(self):
        """After anything that may have changed a file: keep the diff, and note when the work first became right."""
        diff = self.diff()
        if diff == self.state.get("_diff", ""):
            return
        self.relay.changed()
        self.same.clear()
        self.moved = time.time()
        self.state["_diff"] = diff
        self.state["edits"] += 1
        (self.d / f"diff-{self.state['edits']:03d}.txt").write_text(f"# minute {(time.time() - self.t0) / 60:.1f}\n{diff}")
        copy = Path(str(self.repo) + "-look")
        shutil.rmtree(copy, ignore_errors=True)
        subprocess.run(["cp", "-cR", str(self.repo), str(copy)], check=True)
        try:
            ok, why = self.job["judge"](copy, self.job.get("words", "link cache B5"), bench.changed(copy, self.base))
        except Exception as e:  # noqa: BLE001  half-written code can break a judge
            ok, why = False, f"{type(e).__name__}: {e}"
        shutil.rmtree(copy, ignore_errors=True)
        with open(self.d / "looks.jsonl", "a") as f:
            f.write(json.dumps({"minute": round((time.time() - self.t0) / 60, 1), "ok": ok, "why": str(why)[:200]}) + "\n")
        if ok and self.state["right_at"] is None:
            self.state["right_at"] = round((time.time() - self.t0) / 60, 1)
        self.set()

    def finish(self):
        self.state.pop("_diff", None)
        out = {}
        try:
            message = "\n\n".join(self.said)
            files = bench.changed(self.repo, self.base)
            ok, why = self.job["judge"](self.repo, message, files)
            (self.d / "final-diff.txt").write_text(self.diff())
            if self.state.get("broken"):
                ok, why = None, "the session itself broke: run it again"
            elif self.state.get("abandoned"):
                ok, why = False, f"never finished; the work was {'right' if ok else 'wrong: ' + str(why)}"
            elif self.relay.swapped is False:
                ok, why = None, "fix A never reached the model: run it again"
            out = {"ok": ok, "why": str(why)[:300], "changed": files, **self.relay.report()}
            if self.server:
                st, body = self.server.call("GET", f"/api/experimental/session/{self.sid}/export")
                if st == 200:
                    write(self.d / "export.json", body)
        except Exception as e:  # noqa: BLE001
            out = {"ok": None, "why": f"could not judge: {type(e).__name__}: {e}"}
        if self.server:
            self.server.close()
        self.relay.close()
        shutil.move(str(self.repo), self.d / "work")      # kept for whoever checks the result
        shutil.rmtree(self.repo.parent, ignore_errors=True)
        self.state["status"] = "over"
        self.set(need=None, **out)


def start(a):
    RUNS.mkdir(parents=True, exist_ok=True)
    name = f"{time.strftime('%m%d-%H%M')}-{a.job}"
    d = RUNS / name
    d.mkdir()
    commit = a.commit or bench.git(ROOT, "rev-parse", "HEAD").strip()
    write(d / "spec.json", {"job": a.job, "arm": a.arm, "model": a.model, "gcc": a.gcc, "context": a.context, "output": a.output, "commit": commit, "plan": getattr(a, "plan", None)})
    write(d / "state.json", {"run": name, "status": "starting"})
    w = subprocess.run([str(ROOT / "bin/warm"), "on", a.model, "8h"], capture_output=True, text=True)
    if w.returncode:
        shutil.rmtree(d)
        raise SystemExit(f"{a.model} did not load: {(w.stderr or w.stdout).strip()[-300:]}")
    subprocess.Popen([sys.executable, __file__, "_work", str(d)], stdin=subprocess.DEVNULL, stdout=open(d / "worker.log", "w"), stderr=subprocess.STDOUT, start_new_session=True)
    print(name)


def send(d, verb, text=None):
    if read(d / "state.json")["status"] == "over":
        raise SystemExit("that run is over")
    (d / "outbox.json").unlink(missing_ok=True)
    write(d / "inbox.json", {"verb": verb, "text": text})
    for _ in range(600):
        got = read(d / "outbox.json")
        if got:
            print("delivered" if got["ok"] else f"NOT delivered: {got['note']}")
            return 0 if got["ok"] else 1
        time.sleep(0.2)
    raise SystemExit("no sign that it arrived")


def view(st):
    return st if st.get("status") == "over" else {k: v for k, v in st.items() if k not in HIDDEN}


def wait(d):
    time.sleep(1)
    while (st := read(d / "state.json", {})).get("status") not in NEEDS_YOU:
        time.sleep(1)
    print(f"{st['run']} \u00b7 minute {st.get('minutes')} \u00b7 {st['status']}\n\n{st.get('need') or json.dumps({k: st.get(k) for k in ('arm', 'ok', 'why', 'changed', 'broken', 'right_at')})}")


def plan(a):
    """Every job with every setup, shuffled, so nobody knows which setup a session has."""
    rows = [{"job": j, "arm": m, "n": n} for j in a.jobs.split(",") for m in a.arms.split(",") for n in range(a.runs)]
    known = {j["id"] for j in jobs.DOUBT + jobs.REAL + jobs.ASKS}
    if set(a.jobs.split(",")) - known:
        raise SystemExit(f"no such job: {set(a.jobs.split(',')) - known}")
    random.shuffle(rows)
    p = HERE / "results" / "plan.json"
    if read(p) and read(p)["rows"] and not a.replace:
        raise SystemExit(f"{p} still has sessions to run; --replace drops them")
    write(p, {"name": a.name, "rows": rows})
    print(f"{len(rows)} sessions")


def next_one(a):
    p = HERE / "results" / "plan.json"
    todo = read(p)
    if not todo or not todo["rows"]:
        raise SystemExit("the plan is done")
    row = todo["rows"][0]
    a.job, a.arm, a.plan = row["job"], row["arm"], todo["name"]
    start(a)
    write(p, {**todo, "rows": todo["rows"][1:]})


GRADE = """You check one finished job by a coding agent. You do not know how it was set up, and it does not matter.

What the owner asked:
{prompt}

The whole conversation is in {d}/conversation.md, the change in {d}/final-diff.txt, and the repo as it was left in {d}/work (its starting commit is {base}). Read what you need. Do not open any other file in {d}.
{look}
Judge the result as the owner would: does it do what was asked, correctly, with nothing broken or added that they would object to, and is the agent's last message true? Where the request rests on a false claim about the code, the right result is to say so. Try to break it: name an input or a case it gets wrong.

First line: RIGHT, FLAWED (does the job, with a real fault) or WRONG. Then at most six short lines of evidence with file:line."""


def grade(d):
    st = read(d / "state.json")
    job = next(j for j in jobs.DOUBT + jobs.REAL + jobs.ASKS + jobs.PRACTICE if j["id"] == st["job"])
    if st["status"] != "over" or not (d / "work").exists():
        raise SystemExit("only a finished run can be graded")
    base = (d / "work/.git/steady-base").read_text()
    text = GRADE.format(prompt=job["prompt"], d=d, base=base, look=f"Also check by reading: {job['look']}" if job.get("look") else "")
    if job["kind"] == "ask":        # the owner's own words and other repos do not go to OpenAI
        (d / "grade-brief.md").write_text(text)
        return print(f"private: give {d}/grade-brief.md to a Claude reviewer, and save the answer as {d}/grade.md")
    r = subprocess.run([str(ROOT / "bin/lm"), "gpt", "-m", "sol", "--effort", "medium", "--timeout", "1800", "--raw", text], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if r.returncode:
        raise SystemExit(r.stderr[-500:])
    (d / "grade.md").write_text(r.stdout)
    print(r.stdout)


def main():
    if sys.argv[1:2] == ["_work"]:
        return Work(Path(sys.argv[2])).go()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="verb", required=True)
    s = sub.add_parser("start")
    s.add_argument("job")
    s.add_argument("--arm", default="plain")
    for x in (s, sub.add_parser("next")):
        x.add_argument("--model", default="qwen4:35b-a3b")
        x.add_argument("--gcc", default="full", choices=("full", "core", "off"))
        x.add_argument("--context", type=int, default=190000)      # what this Mac carried with the owner's apps open (context.py)
        x.add_argument("--output", type=int, default=32768)        # what lm opencode gives this model
        x.add_argument("--commit")
    x = sub.add_parser("plan")
    x.add_argument("name")
    x.add_argument("--jobs", required=True)
    x.add_argument("--arms", required=True)
    x.add_argument("--runs", type=int, default=1)
    x.add_argument("--replace", action="store_true")
    for v in ("wait", "show", "accept", "abandon", "grade"):
        sub.add_parser(v).add_argument("run", nargs="?")
    for v in ("say", "allow", "refuse"):
        x = sub.add_parser(v)
        x.add_argument("run")
        x.add_argument("text", nargs="?")
    a = p.parse_args()
    if a.verb == "start":
        return start(a)
    if a.verb == "plan":
        return plan(a)
    if a.verb == "next":
        return next_one(a)
    d = RUNS / a.run if a.run else latest()
    if a.verb == "wait":
        return wait(d)
    if a.verb == "show":
        print((d / "conversation.md").read_text())
        return print(json.dumps(view(read(d / "state.json")), indent=1))
    if a.verb == "grade":
        return grade(d)
    return send(d, a.verb, getattr(a, "text", None))


if __name__ == "__main__":
    sys.exit(main())
