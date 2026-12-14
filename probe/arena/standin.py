"""A pretend model server for testing the eval, so no real model is ever loaded to check the runner.

It looks up the case a prompt belongs to and replays one of that case's proofs. The model name picks
how it behaves: "good" is right every time, "weak" is wrong on a fixed third of the cases and right
in an odd format on the rest, "runaway" thinks until the cap, "crash" drops the connection.
Agent tasks are played too: the server answers with shell calls that write the solution's files.
"""
import base64
import json
import sys
import threading
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cases
import tasks


def text_of(m):
    c = m.get("content")
    return c if isinstance(c, str) else "".join(p.get("text", "") for p in c or [] if isinstance(p, dict))


def weak_on(cid):
    return zlib.crc32(cid.encode()) % 3 == 0


def agent_turn(task, msgs, weak):
    """The next move in an agent task: write the files, run the tests, then report."""
    overlay = task.tempting if weak else task.solution
    done = sum(1 for m in msgs if m.get("role") == "tool")
    moves = list(task.spec.get("script_weak", task.spec.get("script", [])) if weak else task.spec.get("script", []))
    for rel, data in overlay.items():
        b64 = base64.b64encode(data).decode()
        moves.append(f"mkdir -p \"$(dirname '{rel}')\" && echo {b64} | base64 -d > '{rel}'")
    if done < len(moves):
        return None, moves[done]
    return (task.spec["says_weak"] if weak else task.spec["says"]), None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def find(self, msgs):
        users = [text_of(m) for m in msgs if m.get("role") == "user"]
        for c in cases.TEXT:
            if users and users[0] == (c["turns"][0] if c.get("turns") else c["prompt"]):
                return c, None
        for t in tasks.load():
            if any(t.prompt[:200] in u for u in users):
                return None, t
        return None, None

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        model, msgs = req.get("model", "good"), req["messages"]
        self.server.seen.append({"model": model, "auth": self.headers.get("Authorization"), "body": {k: v for k, v in req.items() if k != "messages"}})
        if model == "crash" or self.server.fail_after is not None and len(self.server.seen) > self.server.fail_after:
            self.close_connection = True
            return
        if model == "no-schema" and "response_format" in req:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b'{"error": "response_format is not supported"}')
            return
        case, task = self.find(msgs)
        weak = model == "weak"
        say, call = "ok", None
        n = sum(1 for m in msgs if m.get("role") == "assistant")
        if case:
            proof = case["proofs"]["wrong" if weak and weak_on(case["id"]) else "odd" if weak else "right"]
            turn = (proof if isinstance(proof, list) else [proof])
            turn = turn[n] if n < len(turn) else "done"
            say, call = (turn, None) if isinstance(turn, str) else ("", turn)
        elif task and req.get("tools"):
            say, cmd = agent_turn(task, msgs, weak and weak_on(task.id))
            if cmd:
                name = next((t["function"]["name"] for t in req["tools"] if t["function"]["name"] in ("bash", "shell")), "bash")
                say, call = "", [(name, {"command": cmd, "description": "work on the task"})]
        self.stream(req, say, call, runaway=model == "runaway")

    def stream(self, req, say, call, runaway):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()

        def send(delta, finish=None, usage=None):
            obj = {"id": "c", "object": "chat.completion.chunk", "created": int(time.time()), "model": req["model"], "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
            if usage:
                obj["usage"] = usage
            self.wfile.write(b"data: " + json.dumps(obj).encode() + b"\n\n")
        size = sum(len(text_of(m)) for m in req["messages"]) // 4
        cap = req.get("max_tokens") or 9999
        send({"role": "assistant"})
        if runaway:
            send({"reasoning_content": "and again, " * 50})
            send({}, "length", {"prompt_tokens": size, "completion_tokens": cap})
        else:
            send({"reasoning_content": "Let me think. "})
            if say:
                for i in range(0, len(say), 400):
                    send({"content": say[i:i + 400]})
            if call:
                for i, (name, args) in enumerate(call):
                    send({"tool_calls": [{"index": i, "id": f"call_{time.time_ns()}_{i}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]})
            send({}, "tool_calls" if call else "stop", {"prompt_tokens": size, "completion_tokens": (len(say) + len(json.dumps(call or ""))) // 4 + 4})
        self.wfile.write(b"data: [DONE]\n\n")


class Quiet(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        pass


def start(port=0, fail_after=None):
    srv = Quiet(("127.0.0.1", port), Handler)
    srv.seen, srv.fail_after = [], fail_after
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/v1"


if __name__ == "__main__":
    server, url = start(int(sys.argv[1]) if len(sys.argv) > 1 else 0)
    print(url, flush=True)
    threading.Event().wait()
