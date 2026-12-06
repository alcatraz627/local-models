#!/usr/bin/env python3
"""Minimal ACP (Agent Client Protocol) client, stdlib only, for probing agents.

ACP is newline-delimited JSON-RPC 2.0 over the agent's stdio. This client:
  - spawns the agent, sends initialize / session/new / session/prompt / session/cancel
  - records every message with a monotonic timestamp into a JSONL log (no env, no keys)
  - answers the agent's requests: session/request_permission (policy: allow|deny|cancel)
    and fs/read_text_file, fs/write_text_file (served from local disk) if the agent asks
  - times each prompt: first agent_message_chunk, first agent_thought_chunk, total

Usage:
  acp_client.py AGENT SCENARIO [--model M] [--log FILE] [--cwd DIR]
    AGENT    gemini | opencode
    SCENARIO info | timing | perm-deny | perm-allow | search | cancel | thinking
"""
import argparse, json, os, queue, subprocess, sys, threading, time

GEMINI = "/Users/alcatraz627/.local/share/gemini-cli/bin/gemini"
MODEL = "gemini-4-neon"

TIMING_PROMPTS = [
    "Reply with just the word: ready",
    "What is 17*23? Answer with the number only.",
    "Name the capital of France in one word.",
    "Give one synonym for fast, one word.",
    "What is the opposite of cold? One word.",
]


class ACP:
    def __init__(self, cmd, cwd, env, log_path, perm_policy="deny"):
        self.t0 = time.monotonic()
        self.log = open(log_path, "w")
        self.perm_policy = perm_policy
        self.p = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, bufsize=1)
        self.next_id = 1
        self.waiters = {}           # id -> queue
        self.lock = threading.Lock()
        self.updates = []           # (t, update dict) for the current prompt
        self.perm_requests = []     # raw permission requests seen
        self.stray = []             # non-JSON stdout lines
        self.stderr_lines = []
        threading.Thread(target=self._read_out, daemon=True).start()
        threading.Thread(target=self._read_err, daemon=True).start()

    def now(self):
        return time.monotonic() - self.t0

    def _w(self, direction, obj):
        self.log.write(json.dumps({"t": round(self.now(), 4), "dir": direction, "msg": obj}) + "\n")
        self.log.flush()

    def _send(self, obj):
        self._w("out", obj)
        self.p.stdin.write(json.dumps(obj) + "\n")
        self.p.stdin.flush()

    def _read_err(self):
        for line in self.p.stderr:
            self.stderr_lines.append((round(self.now(), 3), line.rstrip()))

    def _read_out(self):
        for line in self.p.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except ValueError:
                self.stray.append(line)
                continue
            self._w("in", msg)
            self._dispatch(msg)

    def _dispatch(self, msg):
        if "method" in msg and "id" in msg:          # agent -> client request
            threading.Thread(target=self._serve, args=(msg,), daemon=True).start()
        elif "method" in msg:                         # notification
            if msg["method"] == "session/update":
                self.updates.append((self.now(), msg["params"]["update"]))
        else:                                         # response
            q = self.waiters.get(msg.get("id"))
            if q:
                q.put(msg)

    def _serve(self, msg):
        m, p, i = msg["method"], msg.get("params") or {}, msg["id"]
        if m == "session/request_permission":
            self.perm_requests.append((self.now(), p))
            opts = p.get("options", [])
            pick = None
            if self.perm_policy == "allow":
                pick = next((o for o in opts if o.get("kind", "").startswith("allow")), None)
            elif self.perm_policy == "deny":
                pick = next((o for o in opts if o.get("kind", "").startswith("reject")), None)
            if pick:
                res = {"outcome": {"outcome": "selected", "optionId": pick["optionId"]}}
            else:
                res = {"outcome": {"outcome": "cancelled"}}
            self._send({"jsonrpc": "2.0", "id": i, "result": res})
        elif m == "fs/read_text_file":
            try:
                txt = open(p["path"]).read()
                self._send({"jsonrpc": "2.0", "id": i, "result": {"content": txt}})
            except Exception as e:
                self._send({"jsonrpc": "2.0", "id": i, "error": {"code": -32000, "message": str(e)}})
        elif m == "fs/write_text_file":
            if self.perm_policy == "deny":
                self._send({"jsonrpc": "2.0", "id": i, "error": {"code": -32000, "message": "denied"}})
            else:
                open(p["path"], "w").write(p["content"])
                self._send({"jsonrpc": "2.0", "id": i, "result": {}})
        else:
            self._send({"jsonrpc": "2.0", "id": i, "error": {"code": -32601, "message": "unsupported " + m}})

    def request(self, method, params, timeout=120):
        with self.lock:
            i = self.next_id
            self.next_id += 1
        q = queue.Queue()
        self.waiters[i] = q
        t_sent = self.now()
        self._send({"jsonrpc": "2.0", "id": i, "method": method, "params": params})
        try:
            resp = q.get(timeout=timeout)
        except queue.Empty:
            return {"error": {"message": "timeout"}}, self.now() - t_sent
        return resp, self.now() - t_sent

    def notify(self, method, params):
        self._send({"jsonrpc": "2.0", "method": method, "params": params})

    def prompt(self, session_id, text, timeout=120, cancel_after_chunks=None):
        """Send one prompt; return timing + collected update kinds."""
        self.updates = []
        t_start = self.now()
        done = {}

        def run():
            done["resp"], done["dur"] = self.request(
                "session/prompt",
                {"sessionId": session_id, "prompt": [{"type": "text", "text": text}]},
                timeout=timeout)
        th = threading.Thread(target=run)
        th.start()
        t_cancel = None
        while th.is_alive():
            time.sleep(0.02)
            if cancel_after_chunks and t_cancel is None:
                n = sum(1 for _, u in self.updates if u.get("sessionUpdate") == "agent_message_chunk")
                if n >= cancel_after_chunks:
                    t_cancel = self.now()
                    self.notify("session/cancel", {"sessionId": session_id})
        th.join()
        t_end = self.now()
        kinds = {}
        first_msg = first_thought = first_any = None
        text_out = ""
        for t, u in self.updates:
            k = u.get("sessionUpdate")
            kinds[k] = kinds.get(k, 0) + 1
            if first_any is None:
                first_any = t - t_start
            if k == "agent_message_chunk":
                if first_msg is None:
                    first_msg = t - t_start
                c = u.get("content") or {}
                text_out += c.get("text", "")
            if k == "agent_thought_chunk" and first_thought is None:
                first_thought = t - t_start
        resp = done.get("resp", {})
        return {
            "prompt": text,
            "first_update_s": first_any,
            "first_message_s": first_msg,
            "first_thought_s": first_thought,
            "total_s": t_end - t_start,
            "t_cancel_s": (t_cancel - t_start) if t_cancel else None,
            "stop_reason": (resp.get("result") or {}).get("stopReason"),
            "error": resp.get("error"),
            "kinds": kinds,
            "text": text_out[:300],
        }

    def close(self):
        try:
            self.p.stdin.close()
        except Exception:
            pass
        try:
            self.p.terminate()
            self.p.wait(timeout=5)
        except Exception:
            self.p.kill()


def build(agent, cwd, log, model, perm):
    env = dict(os.environ)
    if agent == "gemini":
        cmd = [GEMINI, "--acp", "-m", model, "--skip-trust"]
    else:
        cfg = {"model": "google/" + model}
        if os.environ.get("PROBE_OC_ASK_EDIT"):
            cfg["permission"] = {"edit": "ask", "bash": "ask"}
        env["OPENCODE_CONFIG_CONTENT"] = json.dumps(cfg)
        cmd = ["opencode", "acp"]
    return ACP(cmd, cwd, env, log, perm)


def start(c, cwd, agent, model):
    """initialize + session/new (+ set_model if the agent advertises models). Returns (sid, info)."""
    info = {}
    r, d = c.request("initialize", {
        "protocolVersion": 1,
        "clientCapabilities": {"fs": {"readTextFile": True, "writeTextFile": True}, "terminal": False},
        "clientInfo": {"name": "acp-probe", "version": "0"},
    })
    info["initialize_s"] = d
    info["initialize"] = r.get("result") or r.get("error")
    r, d = c.request("session/new", {"cwd": cwd, "mcpServers": []})
    info["session_new_s"] = d
    res = r.get("result") or {}
    info["session_new"] = res if res else r.get("error")
    sid = res.get("sessionId")
    return sid, info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("agent", choices=["gemini", "opencode"])
    ap.add_argument("scenario")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--cwd", default="/private/tmp/claude-501/s/167469125275/scratchpad/acp-probe/work")
    ap.add_argument("--log")
    ap.add_argument("--set-model", action="store_true", help="also call session/set_model")
    a = ap.parse_args()
    os.makedirs(a.cwd, exist_ok=True)
    log = a.log or f"/private/tmp/claude-501/s/167469125275/scratchpad/acp-probe/{a.agent}-{a.scenario}.jsonl"
    perm = "allow" if a.scenario == "perm-allow" else "deny"
    if a.scenario == "perm-ask":        # opencode: make edit/bash "ask" so it emits session/request_permission
        os.environ["PROBE_OC_ASK_EDIT"] = "1"
        a.scenario = "perm-deny"
    c = build(a.agent, a.cwd, log, a.model, perm)
    out = {"agent": a.agent, "scenario": a.scenario}
    try:
        sid, info = start(c, a.cwd, a.agent, a.model)
        out["start"] = info
        out["sid"] = sid
        if a.set_model and sid:
            r, d = c.request("session/set_model", {"sessionId": sid, "modelId": a.model})
            out["set_model"] = (r.get("result") if "result" in r else r.get("error"), d)
        if a.scenario == "info" or not sid:
            pass
        elif a.scenario == "timing":
            turns = []
            t_spawn_to_first = None
            for i, pr in enumerate(TIMING_PROMPTS):
                t_before = c.now()
                r = c.prompt(sid, pr)
                if i == 0 and r["first_message_s"] is not None:
                    t_spawn_to_first = t_before + r["first_message_s"]
                turns.append(r)
            out["cold_start_to_first_token_s"] = t_spawn_to_first
            out["turns"] = turns
        elif a.scenario in ("perm-deny", "perm-allow"):
            target = os.path.join(a.cwd, f"probe-{a.scenario}.txt")
            out["target"] = target
            # gemini-cli reads the target through fs/read_text_file before it asks permission,
            # and treats ENOENT as a hard failure, so the file must already exist.
            open(target, "w").write("old\n")
            r = c.prompt(sid, f"Overwrite the file {target} so it contains the single line: hello. Use your file-writing tool.", timeout=90)
            out["content_after"] = open(target).read()
            out["turn"] = r
            out["permission_requests"] = [(round(t, 3), p) for t, p in c.perm_requests]
            out["file_exists"] = os.path.exists(target)
        elif a.scenario == "search":
            r = c.prompt(sid, "Search the web: what is the latest stable release version of the Python programming language, and its release date? One sentence.", timeout=120)
            out["turn"] = r
            tools = [u for _, u in c.updates if u.get("sessionUpdate") in ("tool_call", "tool_call_update")]
            out["tool_updates"] = tools[:6]
            out["permission_requests"] = [(round(t, 3), p) for t, p in c.perm_requests]
        elif a.scenario == "cancel":
            # One call that checks both web search (tool_call before the answer) and cancel mid-answer.
            r = c.prompt(sid, "Search the web for the latest stable Python release, then write a detailed 500-word summary of its new features.", timeout=120, cancel_after_chunks=2)
            out["turn"] = r
            out["tool_updates"] = [u for _, u in c.updates if u.get("sessionUpdate") in ("tool_call", "tool_call_update")][:6]
            time.sleep(1.5)
            n_after = len(c.updates)
            time.sleep(1.5)
            out["updates_after_stop_s"] = len(c.updates) - n_after
    finally:
        out["stderr_tail"] = c.stderr_lines[-8:]
        out["stray_stdout"] = c.stray[:5]
        c.close()
    print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
