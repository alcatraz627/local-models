"""A relay between a coding agent and Ollama that tries to keep the agent from thinking in circles.

Every model call of one session passes through it. Each fix is off unless asked for:

  rules   swap the model's working-rules page for another one
  cap     cut a thought at this many tokens, then ask for the next action with thinking off
  nudge   after this many steps with no edit, say so; every step also shows the budget left
  keep    give the compaction call the model's own recent conclusions, which opencode leaves out,
          and ask for one check against the request when work resumes

It also counts what the session spends. With a budget it stops the session there; without one, nothing is cut off.
With `record`, every call is written down whole: what was asked last, all the thinking, the answer.
"""
import http.client
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UPSTREAM = ("127.0.0.1", 11434)
EDITS = {"edit", "write", "patch", "apply_patch", "multiedit"}
SHELL_EDIT = re.compile(r"\bsed -i|\bgit apply\b|\btee\b|write_text\(|\.write\(|(?<![0-9&>])>{1,2}\s*(?!/dev/null|&|/tmp/|/private/tmp/)[\w./~-]+")
COMPACT = re.compile(r"^You MUST summarize the conversation|did not fill in the required summary template")
SUMMARY = ("## Objective", "## Work State")

CUT = """Your thinking on this step was cut off because it was long. What you had so far:

{thought}

Go by what you have already seen, and take one action now. If it shows the request is mistaken, do not make the change: give your final answer and say why. If it settles the change, make the change. If one fact is still missing, run the single check that gives it. Between two ways that both work, take the smaller."""
NUDGE = """You have taken {n} steps without changing a file. If you know enough to make the change or give the answer, do it now. If one fact is missing, name it and get only that."""
BUDGET = "[budget: {used} of {total} output tokens used, {steps} steps taken]"
KEEP = """The agent's own thinking is not part of the conversation above. These are its most recent conclusions, in its words:

{notes}

Under Decisions, list each choice that was settled there, with the file, the place and the exact change planned. Leave out what it was still weighing up. Write "none" only if nothing was settled. Count a step as completed only if a tool result above shows it. Under Next Move, put the first action that has not been done yet."""
RESUME = """Older messages were just replaced by the summary above. What the owner asked, word for word, oldest first:

{request}

Say in one line whether the next move serves that request, then do it. Do not redo anything the summary lists as decided or completed."""


def text_of(m):
    c = m.get("content")
    return c if isinstance(c, str) else "\n".join(p.get("text") or "" for p in c or [] if isinstance(p, dict))


def add_text(messages, text):
    """Put a note at the very end, so everything before it stays cached."""
    return messages + [{"role": "user", "content": text}]


class Relay:
    def __init__(self, budget, rules=None, cap=0, nudge=0, keep=False, upstream=UPSTREAM, record=None):
        self.record = record
        self.budget, self.rules, self.cap, self.nudge, self.keep, self.upstream = budget, rules, cap, nudge, keep, upstream
        self.calls, self.notes, self.asked = [], [], []
        self.steps = self.since_edit = 0
        self.watched = False        # True when the session tells us about real file changes (changed())
        self.summary = None
        self.swapped = None if rules is None else False
        self.over = self.down = None
        self.lock = threading.Lock()
        relay = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.answer(200, {"object": "list", "data": []})

            def answer(self, code, obj):
                data = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                relay.handle(self, json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}"))

        class Server(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request, client_address):
                pass        # the agent hanging up is ordinary

        self.server = Server(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def spent(self):
        return sum(c["out"] for c in self.calls)

    # ---- what the model is shown ----

    def kind(self, req):
        """agent (a step of the work), compaction (opencode shortening the history) or other (a title)."""
        # opencode sends the agent's tools along with a compaction too, so its wording is the only sign.
        if COMPACT.search(text_of(req["messages"][-1])):
            return "compaction"
        return "agent" if req.get("tools") else "other"

    def new_summary(self, msgs):
        """Whether a summary the model has not worked from yet is now in the conversation. opencode writes
        it in the background, so the agent takes a few more steps on the old history first."""
        found = [t for t in (text_of(m) for m in msgs if m.get("role") != "tool") if all(s in t for s in SUMMARY)]
        if not found or found[-1] == self.summary:
            return False
        self.summary = found[-1]
        return True

    def prepare(self, req, kind):
        msgs = req["messages"]
        if self.rules:
            old, new = self.rules
            for m in msgs:
                t = m.get("content")
                if m.get("role") == "system" and isinstance(t, str) and old in t:
                    m["content"], self.swapped = t.replace(old, new), True
        if kind == "agent":
            for m in msgs:
                t = text_of(m)
                # What the owner said, corrections included; not what the harness adds in the owner's place.
                if m.get("role") == "user" and t and not t.startswith("<") and t not in self.asked and not all(x in t for x in SUMMARY):
                    self.asked.append(t)
            tail = []
            if self.nudge:
                if self.budget:
                    tail.append(BUDGET.format(used=self.spent(), total=self.budget, steps=self.steps))
                if self.since_edit and self.since_edit % self.nudge == 0:
                    tail.append(NUDGE.format(n=self.since_edit))
            if self.keep and self.new_summary(msgs):
                tail.append(RESUME.format(request="\n\nThen:\n\n".join(self.asked[:1] + self.asked[1:][-4:])))
            if tail:
                msgs = add_text(msgs, "\n\n".join(tail))
        elif kind == "compaction":
            if self.keep and self.notes:
                msgs = add_text(msgs, KEEP.format(notes="\n\n---\n\n".join(n[-2500:] for n in self.notes[-4:])))
        return msgs

    # ---- one call ----

    def handle(self, h, req):
        if self.over:
            return h.answer(400, {"error": {"message": "this session's token budget is spent", "type": "budget"}})
        kind = self.kind(req)
        msgs = self.prepare(req, kind)
        if self.budget:
            room = max(256, self.budget - self.spent())
            req["max_tokens"] = min(int(req.get("max_tokens") or req.pop("max_completion_tokens", None) or room), room)
            req.pop("max_completion_tokens", None)
        if req.get("stream"):
            req["stream_options"] = {"include_usage": True}
        row = {"kind": kind, "at": round(time.monotonic(), 2), "prompt": 0, "out": 0, "think_chars": 0, "cut": False, "tools": [], "finish": None, "nudged": len(msgs) > len(req["messages"]),
               "shape": [len(req["messages"]), req["messages"][-1].get("role"), bool(req.get("tools")), text_of(req["messages"][-1])[:160], text_of(req["messages"][-1])[-160:]]}
        req["messages"] = msgs
        if self.record:
            # The whole of the latest request, exactly as Ollama gets it.
            with open(str(self.record) + ".last", "w") as f:
                json.dump(req, f)
        sent = [False]
        try:
            thought = self.stream(h, req, row, sent, self.cap if kind == "agent" else 0)
            if row["cut"]:
                again = dict(req, messages=add_text(msgs, CUT.format(thought=thought[-12000:])), reasoning_effort="none")
                if req.get("max_tokens"):
                    again["max_tokens"] = max(256, req["max_tokens"] - row["out"])
                self.stream(h, again, row, sent, 0)
        except (BrokenPipeError, ConnectionResetError):
            row["finish"] = row["finish"] or "agent hung up"
        except (OSError, http.client.HTTPException, ValueError) as e:
            self.down = f"{type(e).__name__}: {e}"
            if not sent[0]:
                h.answer(502, {"error": {"message": self.down}})
            row["finish"] = "error"
        row["secs"] = round(time.monotonic() - row["at"], 2)
        with self.lock:
            self.calls.append(row)
            if kind == "agent":
                self.steps += 1
                edited = row.pop("edited", False)
                if edited and not self.watched:
                    self.since_edit = 0
                elif set(row["tools"]) != {"question"}:      # waiting for the owner is not dithering
                    self.since_edit += 1
            if self.budget and self.spent() >= self.budget:
                self.over = "token budget"

    def stream(self, h, req, row, sent, cap):
        """Pass one answer through. With a cap, stop a thought that outgrows it and return what it said."""
        conn = http.client.HTTPConnection(*self.upstream, timeout=3600)     # reading a long conversation again takes ten minutes
        thought, usage, calls, chars, words = [], None, {}, 0, []
        try:
            conn.request("POST", "/v1/chat/completions", json.dumps(req), {"Content-Type": "application/json", "Authorization": "Bearer ollama"})
            resp = conn.getresponse()
            if not sent[0]:
                sent[0] = True
                h.send_response(resp.status)
                h.send_header("Content-Type", resp.headers.get("Content-Type", "application/json"))
                h.send_header("Connection", "close")
                h.end_headers()
            if not req.get("stream") or resp.status != 200:
                data = resp.read()
                h.wfile.write(data)
                row["finish"] = f"HTTP {resp.status}"
                try:
                    usage = json.loads(data).get("usage")
                except ValueError:
                    pass
                return ""
            for line in resp:
                if not line.startswith(b"data:") or line[5:].strip() == b"[DONE]":
                    h.wfile.write(line)
                    continue
                chunk = json.loads(line[5:])
                usage = chunk.get("usage") or usage
                for ch in chunk.get("choices") or []:
                    d = ch.get("delta") or {}
                    r = d.get("reasoning_content") or d.get("reasoning") or ""
                    if r:
                        thought.append(r)
                        row["think_chars"] += len(r)
                    chars += len(r) + len(d.get("content") or "")
                    words.append(d.get("content") or "")
                    for c in d.get("tool_calls") or []:
                        f = c.get("function") or {}
                        slot = calls.setdefault(c.get("index", len(calls)), ["", ""])
                        slot[0] += f.get("name") or ""
                        slot[1] += f.get("arguments") or ""
                        chars += len(f.get("arguments") or "")
                    row["finish"] = ch.get("finish_reason") or row["finish"]
                h.wfile.write(line)
                h.wfile.flush()
                if cap and not calls and row["think_chars"] > cap * 4 and chars == row["think_chars"]:
                    row["cut"] = True
                    h.wfile.write(b"\n")     # ends this event, or the next answer's first line would join it
                    break
            return "".join(thought)
        finally:
            conn.close()
            row["prompt"] = max(row["prompt"], (usage or {}).get("prompt_tokens") or 0)
            row["out"] += (usage or {}).get("completion_tokens") or chars // 4
            for name, args in calls.values():
                row["tools"].append(name)
                if name in EDITS or name in ("shell", "bash") and SHELL_EDIT.search(args):
                    row["edited"] = row["did_edit"] = True
            said = "".join(thought).strip()
            if self.record:
                with self.lock, open(self.record, "a") as f:
                    f.write(json.dumps({"ts": time.strftime("%H:%M:%S"), "kind": row["kind"], "prompt_tokens": row["prompt"], "out_tokens": row["out"], "finish": row["finish"], "cut": row["cut"],
                                        "last_message": text_of(req["messages"][-1])[:6000], "thinking": said, "answer": "".join(words), "tools": list(calls.values())}) + "\n")
            if len(said) > 600 and row["kind"] == "agent":
                self.notes.append(said)

    def changed(self):
        """A file in the job's folder really changed."""
        with self.lock:
            self.since_edit = 0

    def report(self):
        agent = [c for c in self.calls if c["kind"] == "agent"]
        before = 0
        for c in agent:
            if c.get("did_edit"):
                break
            before += c["out"]
        edited = any(c.get("did_edit") for c in agent)
        return {"steps": len(agent), "out_tokens": self.spent(), "before_edit": before if edited else None, "longest_thought": max([c["think_chars"] // 4 for c in agent] or [0]),
                "think_tokens": sum(c["think_chars"] for c in self.calls) // 4, "cuts": sum(c["cut"] for c in self.calls), "nudges": sum(c["nudged"] for c in agent),
                "compactions": sum(c["kind"] == "compaction" for c in self.calls), "biggest_prompt": max([c["prompt"] for c in self.calls] or [0]), "swapped": self.swapped, "over": self.over, "down": self.down}
