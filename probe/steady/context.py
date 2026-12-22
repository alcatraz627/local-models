#!/usr/bin/env python3
"""Finds how long a conversation Qwen 4 can hold on this Mac as it is: memory, speed, and whether it
still finds what it was told.

    context.py 32 64 128 256 512      sizes in thousands of tokens, each one growing the last

It grows one conversation the way a coding session grows, with this repo's own files. At each size
it asks for five codes hidden along the way, and times the read, the reading back and the writing.
"""
import json
import random
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODEL = "qwen4:35b-a3b"
URL = "http://127.0.0.1:11434"
OUT = Path(__file__).resolve().parent / "results" / "context.jsonl"


def ask(messages, ctx, say=400):
    body = {"model": MODEL, "messages": messages, "stream": False, "think": False, "keep_alive": "30m", "options": {"num_ctx": ctx, "num_predict": say, "temperature": 0}}
    req = urllib.request.Request(URL + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    t0 = time.time()
    r = json.load(urllib.request.urlopen(req, timeout=3600))
    return r, time.time() - t0


def runner():
    out = subprocess.run(["pgrep", "-f", f"ollama runner --model {MODEL}"], capture_output=True, text=True).stdout.split()
    return int(out[0]) if out else None


def footprint():
    """What the model's process really holds, graphics memory included, in GB."""
    pid = runner()
    if not pid:
        return None
    m = re.search(r"Footprint: ([\d.]+) (\w+)", subprocess.run(["/usr/bin/footprint", "-p", str(pid)], capture_output=True, text=True).stdout)
    return round(float(m[1]) * {"GB": 1, "MB": 1e-3, "KB": 1e-6}[m[2]], 1) if m else None


def free():
    return int(re.search(r"(\d+)%", subprocess.run(["memory_pressure", "-Q"], capture_output=True, text=True).stdout)[1])


def corpus():
    files = [p for d in ("lib", "bin", "docs", "probe", "imagine-kit", "dictation", "scripts") for p in sorted((ROOT / d).rglob("*")) if p.is_file() and "results" not in p.parts and p.stat().st_size < 400_000]
    for p in files:
        try:
            yield f"\n==== {p.relative_to(ROOT)}\n{p.read_text()}"
        except (UnicodeDecodeError, OSError):
            continue


def main(sizes):
    OUT.parent.mkdir(exist_ok=True)
    rng = random.Random(7)
    text, chars_per_token = "".join(corpus()), 3.2
    messages, used, codes, tokens = [{"role": "system", "content": "You help with a code repository. Files are given over several messages."}], 0, {}, 0
    top = max(sizes) * 1000
    ctx = top + 4000
    for size in sizes:
        want = int((size * 1000 - tokens) * chars_per_token)
        piece = text[used:used + want]
        if len(piece) < want * 0.95:
            print(f"the repo's text runs out before {size}k", flush=True)
            break
        used += want
        name = f"shelf-{size}"
        codes[name] = f"{rng.randrange(16 ** 6):06x}"
        at = rng.randrange(len(piece) // 4, 3 * len(piece) // 4)
        piece = piece[:at] + f"\nNOTE: the code for {name} is {codes[name]}.\n" + piece[at:]
        asked = list(codes)[-5:]
        messages.append({"role": "user", "content": piece + "\n\nGive the code for each of these, one per line as `name code`: " + ", ".join(asked)})
        before = free()
        try:
            r, secs = ask(messages, ctx)
        except Exception as e:  # noqa: BLE001  the failure is the measurement
            row = {"size": size, "error": f"{type(e).__name__}: {e}", "runner_alive": bool(runner()), "free_before": before, "free_after": free()}
            print(json.dumps(row), flush=True)
            OUT.open("a").write(json.dumps(row) + "\n")
            break
        said = r["message"]["content"]
        grown, tokens = r["prompt_eval_count"] - tokens, r["prompt_eval_count"]
        chars_per_token = sum(len(m["content"]) for m in messages) / tokens
        messages.append({"role": "assistant", "content": said})
        _, again = ask(messages + [{"role": "user", "content": "Say ok."}], ctx, 5)
        row = {"ts": time.strftime("%H:%M:%S"), "size": size, "tokens": tokens, "read_tok_s": round(grown / (r["prompt_eval_duration"] / 1e9)), "read_secs": round(r["prompt_eval_duration"] / 1e9),
               "write_tok_s": round(r["eval_count"] / (r["eval_duration"] / 1e9)), "next_turn_secs": round(again, 1), "found": sum(codes[n] in said for n in asked), "asked": len(asked),
               "footprint_gb": footprint(), "free_before": before, "free_after": free()}
        print(json.dumps(row), flush=True)
        OUT.open("a").write(json.dumps(row) + "\n")


if __name__ == "__main__":
    main([int(x) for x in sys.argv[1:]] or [32, 64, 128, 256])
