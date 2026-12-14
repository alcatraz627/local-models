"""Talks to one OpenAI-compatible server and times every answer.

A call that hits its token cap or its time limit comes back marked, so the runner can count it as
"ran away" and not as a wrong answer. A server that cannot be reached raises ServerDown, which is
never held against the model.
"""
import http.client
import json
import re
import time
import urllib.parse


class ServerDown(Exception):
    """The engine failed, so nothing was learned about the model."""


class BadRequest(Exception):
    """The server refused the request itself."""


def connect(url, timeout):
    u = urllib.parse.urlsplit(url)
    cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
    return cls(u.hostname, u.port, timeout=timeout), u.path.rstrip("/")


def headers(target):
    return {"Content-Type": "application/json", "Authorization": f"Bearer {target.get('key') or 'none'}"}


def think_count(usage, thinking, answer, tool_text):
    """(thinking tokens, whether that is an estimate). Few local servers report them, so the share of
    characters spent thinking stands in."""
    said = ((usage or {}).get("completion_tokens_details") or {}).get("reasoning_tokens")
    if said:
        return said, False
    total = (usage or {}).get("completion_tokens") or 0
    chars = len(thinking) + len(answer) + len(tool_text)
    return (round(total * len(thinking) / chars) if chars and thinking else 0), bool(thinking)


def chat(target, messages, max_tokens, timeout, body=None, tools=None, schema=None, seed=0):
    """One streamed answer. Returns text, thinking, tool calls, token counts, timings and how it ended."""
    req = {"temperature": 0.6, **target.get("body", {}), **(body or {}), "model": target["model"], "messages": messages, "stream": True,
           "stream_options": {"include_usage": True}, "max_tokens": max_tokens, "seed": seed}
    if tools:
        req["tools"] = tools
    if schema:
        req["response_format"] = {"type": "json_schema", "json_schema": {"name": "reply", "schema": schema, "strict": True}}
    t0 = time.monotonic()
    conn, base = connect(target["base_url"], timeout)
    text, thinking, calls, usage, finish, first, first_answer, served = [], [], {}, None, None, None, None, None
    try:
        conn.request("POST", base + "/chat/completions", json.dumps(req), headers(target))
        resp = conn.getresponse()
        if resp.status in (400, 422):
            raise BadRequest(resp.read(2000).decode("utf-8", "replace"))
        if resp.status != 200:
            raise ServerDown(f"HTTP {resp.status}: {resp.read(600).decode('utf-8', 'replace')}")
        while True:
            left = timeout - (time.monotonic() - t0)
            if left <= 0:
                finish = "time"
                break
            if conn.sock:
                conn.sock.settimeout(left)
            line = resp.readline()
            if not line:
                break
            if not line.startswith(b"data:"):
                continue
            data = line[5:].strip()
            if data == b"[DONE]":
                break
            chunk = json.loads(data)
            if chunk.get("error"):
                raise ServerDown(json.dumps(chunk["error"])[:600])
            served = chunk.get("model") or served
            usage = chunk.get("usage") or usage
            for ch in chunk.get("choices") or []:
                d = ch.get("delta") or {}
                now = time.monotonic() - t0
                r = d.get("reasoning_content") or d.get("reasoning") or ""
                if r:
                    thinking.append(r)
                if d.get("content"):
                    text.append(d["content"])
                    first_answer = first_answer or now
                for c in d.get("tool_calls") or []:
                    slot = calls.setdefault(c.get("index", len(calls)), {"id": "", "name": "", "arguments": ""})
                    f = c.get("function") or {}
                    slot["id"] = c.get("id") or slot["id"]
                    slot["name"] = f.get("name") or slot["name"]
                    slot["arguments"] += f.get("arguments") or ""
                    first_answer = first_answer or now
                if r or d.get("content") or d.get("tool_calls"):
                    first = first or now
                finish = ch.get("finish_reason") or finish
    except TimeoutError:
        finish = "time"
    except (OSError, http.client.HTTPException, ValueError) as e:
        raise ServerDown(f"{type(e).__name__}: {e}") from e
    finally:
        conn.close()
    if finish is None:
        raise ServerDown("the answer stopped half way, with no finish reason")
    answer, thought = "".join(text), "".join(thinking)
    # Some servers leave the thinking inside the answer.
    for m in re.finditer(r"<think(?:ing)?>(.*?)(?:</think(?:ing)?>|\Z)", answer, re.S):
        thought += m.group(1)
    answer = re.sub(r"<think(?:ing)?>.*?(?:</think(?:ing)?>|\Z)", "", answer, flags=re.S).strip()
    tool_calls = [{**c, "id": c["id"] or f"call_{i}"} for i, c in sorted(calls.items())]
    tool_text = "".join(c["name"] + c["arguments"] for c in tool_calls)
    n_think, guess = think_count(usage, thought, answer, tool_text)
    out = (usage or {}).get("completion_tokens")
    return {"text": answer, "thinking": thought, "tool_calls": tool_calls, "finish": finish, "secs": time.monotonic() - t0, "ttft": first, "ttfa": first_answer,
            "prompt_tokens": (usage or {}).get("prompt_tokens") or 0, "out_tokens": out if out is not None else (len(answer) + len(thought) + len(tool_text)) // 4,
            "think_tokens": n_think, "think_guess": guess or usage is None, "served": served}


def warm_up(target, timeout=600):
    """Load the model, so the first case is not timed against a cold start. Returns seconds taken."""
    return chat(target, [{"role": "user", "content": "Say ok."}], 64, timeout)["secs"]
