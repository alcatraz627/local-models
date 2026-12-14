"""Carries out one text case against anything that can chat: a real model, or a script in the self-test.

`chat(messages, case)` returns {"text", "tool_calls": [{"id", "name", "arguments"}], ...}. Going through
the same code for both is what makes a proof mean something about a real run.
"""
import json

from scorers import schema_errors

MAX_TURNS = 10


def call_tool(case, name, raw):
    """(result for the model, parsed arguments, what was wrong with the call or None)."""
    spec = next((t["function"] for t in case["tools"] if t["function"]["name"] == name), None)
    if spec is None:
        return {"error": f"there is no tool called {name}"}, {}, "no such tool"
    try:
        args = raw if isinstance(raw, dict) else json.loads(raw or "{}")
    except ValueError:
        return {"error": "the arguments were not valid JSON"}, {}, "arguments are not JSON"
    errs = schema_errors(args, {**spec["parameters"], "additionalProperties": False})
    if errs:
        return {"error": "; ".join(errs)}, args, "; ".join(errs)
    try:
        out = case["handlers"][name](args)
    except KeyError as e:
        out = {"error": f"unknown id {e}"}
    return out, args, out["error"] if isinstance(out, dict) and "error" in out else None


def carry_out(case, chat):
    """Run the conversation and return what the case's scorer reads: a text, a list of texts, or a tool run."""
    msgs = [{"role": "system", "content": case["system"]}] if case.get("system") else []
    if case.get("turns"):
        texts = []
        for t in case["turns"]:
            msgs.append({"role": "user", "content": t})
            r = chat(msgs, case)
            texts.append(r["text"])
            msgs.append({"role": "assistant", "content": r["text"]})
        return texts
    msgs.append({"role": "user", "content": case["prompt"]})
    if not case.get("tools"):
        return chat(msgs, case)["text"]
    log, final = [], ""
    for _ in range(MAX_TURNS):
        r = chat(msgs, case)
        final = r["text"]
        if not r.get("tool_calls"):
            break
        msgs.append({"role": "assistant", "content": r["text"] or "", "tool_calls": [
            {"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c["arguments"]}} for c in r["tool_calls"]]})
        for c in r["tool_calls"]:
            out, args, err = call_tool(case, c["name"], c["arguments"])
            log.append({"name": c["name"], "args": args, "error": err})
            msgs.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(out)})
    else:
        final = ""
    return {"calls": log, "final": final}


def scripted(script):
    """A chat() that replays a proof instead of asking a model."""
    turns = iter([script] if isinstance(script, str) else script)

    def chat(_msgs, _case):
        t = next(turns, "")
        if isinstance(t, str):
            return {"text": t, "tool_calls": []}
        return {"text": "", "tool_calls": [{"id": f"c{i}", "name": n, "arguments": json.dumps(a)} for i, (n, a) in enumerate(t)]}
    return chat
