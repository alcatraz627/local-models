"""A small relay between a coding agent and the model server, which counts what the agent spends.

The agent is given the relay's address and no key. The relay adds the target's key, model name and
extra settings, passes each answer straight through, and stops answering once the task's token
budget is spent, which is how a model that never stops thinking is caught.
"""
import http.client
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from client import connect, headers, think_count


class Meter:
    def __init__(self, target, budget, per_call=16384, body=None):
        self.target, self.budget, self.per_call, self.body = target, budget, per_call, body or {}
        self.calls, self.lock, self.over, self.down = [], threading.Lock(), None, None
        meter = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.reply(200, {"object": "list", "data": [{"id": "model", "object": "model"}]})

            def reply(self, code, obj):
                data = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                meter.relay(self, json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}"))

        class Server(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request, client_address):
                pass        # the agent hanging up is ordinary

        self.server = Server(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def spent(self):
        return sum(c["out"] for c in self.calls)

    def relay(self, h, req):
        if self.over:
            return h.reply(400, {"error": {"message": "this task's token budget is spent", "type": "budget"}})
        room = max(256, self.budget - self.spent())
        req.update(self.target.get("body", {}))
        req.update(self.body)
        req["model"] = self.target["model"]
        req["max_tokens"] = min(int(req.get("max_tokens") or req.pop("max_completion_tokens", None) or self.per_call), self.per_call, room)
        req.pop("max_completion_tokens", None)
        stream = bool(req.get("stream"))
        if stream:
            req["stream_options"] = {"include_usage": True}
        t0, usage, finish, first, think, answer = time.monotonic(), None, None, None, 0, 0
        conn, base = connect(self.target["base_url"], 900)
        sent = False
        try:
            conn.request("POST", base + "/chat/completions", json.dumps(req), headers(self.target))
            resp = conn.getresponse()
            if resp.status >= 500:
                self.down = f"HTTP {resp.status}: {resp.read(300).decode('utf-8', 'replace')}"
                return h.reply(502, {"error": {"message": self.down}})
            h.send_response(resp.status)
            h.send_header("Content-Type", resp.headers.get("Content-Type", "application/json"))
            h.send_header("Connection", "close")
            h.end_headers()
            sent = True
            if not stream or resp.status != 200:
                data = resp.read()
                h.wfile.write(data)
                try:
                    obj = json.loads(data)
                except ValueError:
                    obj = {}
                usage, finish = obj.get("usage"), ((obj.get("choices") or [{}])[0]).get("finish_reason") or f"HTTP {resp.status}"
                return None
            for line in resp:
                h.wfile.write(line)
                h.wfile.flush()
                if not line.startswith(b"data:") or line[5:].strip() == b"[DONE]":
                    continue
                chunk = json.loads(line[5:])
                usage = chunk.get("usage") or usage
                for ch in chunk.get("choices") or []:
                    d = ch.get("delta") or {}
                    r = d.get("reasoning_content") or d.get("reasoning") or ""
                    a = (d.get("content") or "") + "".join((c.get("function") or {}).get("arguments") or "" for c in d.get("tool_calls") or [])
                    think, answer = think + len(r), answer + len(a)
                    if (r or a) and first is None:
                        first = time.monotonic() - t0
                    finish = ch.get("finish_reason") or finish
        except (BrokenPipeError, ConnectionResetError):
            finish = finish or "agent hung up"
        except (OSError, http.client.HTTPException) as e:
            self.down = f"{type(e).__name__}: {e}"
            if not sent:
                h.reply(502, {"error": {"message": self.down}})
        finally:
            conn.close()
            out = (usage or {}).get("completion_tokens")
            out = (think + answer) // 4 if out is None else out
            n_think, guess = think_count(usage or {"completion_tokens": out}, "x" * think, "x" * answer, "")
            with self.lock:
                self.calls.append({"prompt": (usage or {}).get("prompt_tokens") or 0, "out": out, "think": n_think, "think_guess": guess, "finish": finish, "secs": round(time.monotonic() - t0, 2),
                                   "ttft": None if first is None else round(first, 2)})
                if finish == "length" and req["max_tokens"] == self.per_call:
                    self.over = "one answer hit the cap"
                elif self.spent() >= self.budget:
                    self.over = "the task's token budget"

    def close(self):
        self.server.shutdown()
        self.server.server_close()
