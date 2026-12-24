#!/usr/bin/env python3
"""Checks that lm download reports progress, stops only its own, and deletes only unfinished data.

Nothing real is touched: a stand-in Ollama server, a stand-in `hf`, a stand-in process list and temp stores.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
results = []


def check(name, ok, detail=""):
    results.append(ok)
    if not ok:
        print(f"FAIL {name}  {detail}")


class Ollama(BaseHTTPRequestHandler):
    """Answers /api/version, and streams a pull: "quick" finishes, "slow" never does."""

    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"version":"test"}')

    def do_POST(self):
        model = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["model"]
        self.send_response(200)
        self.end_headers()
        step = {"status": "pulling x", "digest": "sha256:x", "total": 1000}
        try:
            self.wfile.write((json.dumps(dict(step, completed=400)) + "\n").encode())
            self.wfile.flush()
            while model.startswith("slow"):
                time.sleep(1.2)
                self.wfile.write((json.dumps(dict(step, completed=500)) + "\n").encode())
                self.wfile.flush()
            done = self.server.library / model.split(":")[0]
            done.mkdir(parents=True, exist_ok=True)
            (done / model.split(":")[1]).write_text('{"layers": []}')       # a real pull leaves a manifest
            self.wfile.write((json.dumps(dict(step, completed=1000)) + '\n{"status":"success"}\n').encode())
        except OSError:
            pass


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def make(tmp, port):
    """A store with one finished model and one half-pulled layer, and an HF repo with a part file."""
    blobs = tmp / "ollama" / "blobs"
    manifest = tmp / "ollama" / "manifests" / "registry.ollama.ai" / "library" / "kept"
    blobs.mkdir(parents=True)
    manifest.mkdir(parents=True)
    (manifest / "latest").write_text(json.dumps({"layers": [{"digest": "sha256:" + digest("kept"), "size": 900}]}))
    (blobs / f"sha256-{digest('kept')}").write_bytes(b"x" * 900)
    (blobs / f"sha256-{digest('loose')}").write_bytes(b"x" * 300)
    (blobs / f"sha256-{digest('half')}.tmp").write_bytes(b"x" * 200)
    hf = tmp / "hf" / "hub" / "models--org--half" / "blobs"
    hf.mkdir(parents=True)
    (hf / "whole").write_bytes(b"x" * 100)
    (hf / "part.incomplete").write_bytes(b"x" * 50)
    old = time.time() - 600
    for p in list(blobs.iterdir()) + list(hf.iterdir()):
        os.utime(p, (old, old))
    (tmp / "ps").write_text("")
    fake = tmp / "hf.sh"
    fake.write_text("#!/bin/sh\nexit 0\n")
    fake.chmod(0o755)
    rm = tmp / "rm.sh"     # the stand-in for `ollama rm`: records the name and removes that manifest, so no real model is touched
    rm.write_text(f'#!/bin/sh\necho "$1" >> "{tmp}/removed"\nrm -f "{tmp}/ollama/manifests/registry.ollama.ai/library/$(echo "$1" | tr : /)"\n')
    rm.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k != "HF_HUB_CACHE"}
    env.update(LM_CACHE_OLLAMA_RM=str(rm), HF_HOME=str(tmp / "hf"), OLLAMA_MODELS=str(tmp / "ollama"), LM_DOWNLOAD_HOME=str(tmp / "state"),
               LM_DOWNLOAD_PS=str(tmp / "ps"), LM_DOWNLOAD_HF=str(fake), LM_DOWNLOAD_RETRY_SECS="0",
               OLLAMA_HOST=f"http://127.0.0.1:{port}")
    return env


def run(env, *args, tool="download.py"):
    return subprocess.run([sys.executable, str(ROOT / "lib" / tool), *args], env=env, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=60)


def listed(env):
    return {r["name"]: r for r in json.loads(run(env, "--json").stdout)["downloads"]}


def until(env, name, test):
    for _ in range(100):
        row = listed(env).get(name, {})
        if test(row):
            return row
        time.sleep(0.1)
    return row


server = ThreadingHTTPServer(("127.0.0.1", 0), Ollama)
server.daemon_threads = True
threading.Thread(target=server.serve_forever, daemon=True).start()

with tempfile.TemporaryDirectory() as d:
    tmp = Path(d).resolve()
    env = make(tmp, server.server_address[1])
    server.library = tmp / "ollama" / "manifests" / "registry.ollama.ai" / "library"
    blobs, hf = tmp / "ollama" / "blobs", tmp / "hf" / "hub" / "models--org--half" / "blobs"
    kept, loose = blobs / f"sha256-{digest('kept')}", blobs / f"sha256-{digest('loose')}"

    got = listed(env)
    check("unfinished Ollama data is listed", got.get("ollama-unfinished", {}).get("done") == 500, got)
    check("an unfinished Hugging Face file is listed", got.get("org/half", {}).get("done") == 50, got)

    (tmp / "ps").write_text("4242 4242 /opt/bin/ollama pull other:7b\n5 5 /bin/zsh -c ollama pull ghost:1b\n")
    got = listed(env)
    check("a pull lm did not start is named", got.get("other:7b", {}).get("ours") is False, got)
    check("a shell that only mentions a pull is not one", "ghost:1b" not in got, got)
    p = run(env, "clear", "--yes")
    check("nothing of Ollama's is deleted while a pull runs", loose.exists(), p.stdout + p.stderr)
    check("a Hugging Face leftover is still cleared then", not (hf / "part.incomplete").exists(), p.stdout)
    (tmp / "ps").write_text("")
    (hf / "part.incomplete").write_bytes(b"x" * 50)
    os.utime(hf / "part.incomplete", (time.time() - 600,) * 2)

    # Downloads lm did not start are paused, resumed and deleted like its own. The sleep stands in for another tool.
    other = subprocess.Popen(["/bin/sleep", "60"])
    threading.Thread(target=other.wait, daemon=True).start()
    (tmp / "ps").write_text(f"{other.pid} {other.pid} /venv/bin/python /venv/bin/hf download org/half\n")
    threading.Timer(1, lambda: (tmp / "ps").write_text("")).start()
    p = run(env, "pause", "org/half")
    check("pause works on another tool's download", p.returncode == 0 and other.poll() is not None
          and listed(env)["org/half"]["status"] == "paused" and (hf / "part.incomplete").exists(), p.stdout + p.stderr)
    for rec in (tmp / "state").glob("*half*"):
        rec.unlink()
    p = run(env, "resume", "org/half")
    check("resume works on a leftover", p.returncode == 0 and listed(env)["org/half"]["ours"], p.stdout + p.stderr)
    until(env, "org/half", lambda r: r.get("status") == "done")
    for rec in (tmp / "state").glob("*half*"):
        rec.unlink()
    p = run(env, "stop", "org/half", "--yes")
    check("stop deletes a leftover", p.returncode == 0 and not (hf / "part.incomplete").exists() and "org/half" not in listed(env), p.stdout + p.stderr)
    (hf / "part.incomplete").write_bytes(b"x" * 50)
    os.utime(hf / "part.incomplete", (time.time() - 600,) * 2)

    # The live screen's speed: two readings two seconds apart, with 4 MB arriving in between.
    (tmp / "state").mkdir(exist_ok=True)
    (tmp / "ps").write_text("4242 4242 /opt/bin/ollama pull other:7b\n")
    run(env, "_rows")
    seen = json.loads((tmp / "state" / "screen-readings").read_text())["other:7b"]
    (tmp / "state" / "screen-readings").write_text(json.dumps({"other:7b": [[time.time() - 2, seen[0][1]]]}))
    loose.write_bytes(b"x" * 4_000_300)
    line = next(x for x in run(env, "_rows").stdout.splitlines() if x.startswith("other:7b"))
    check("the live screen shows how fast a download is arriving", "MB/s" in line, line)
    # The same speed reaches a caller that only lists: --json carries bytes a second for a running download, null otherwise.
    # The time the command itself takes counts too, so on a busy Mac the right answer is lower.
    first = time.time() - 2
    (tmp / "state" / "screen-readings").write_text(json.dumps({"other:7b": [[first, seen[0][1]]]}))
    got = listed(env)
    slowest = 4_000_000 / (time.time() - first)
    check("--json gives the speed of a running download in bytes a second",
          slowest * 0.99 < (got["other:7b"].get("speed") or 0) < 2_020_000, got["other:7b"])
    check("--json gives no speed to one that is not running", got["org/half"].get("speed", "missing") is None, got["org/half"])
    loose.write_bytes(b"x" * 300)
    os.utime(loose, (time.time() - 600,) * 2)
    (tmp / "ps").write_text("")

    p = run(env, "clear")
    check("no terminal and no --yes deletes nothing", p.returncode == 2 and loose.exists(), p.stdout + p.stderr)
    p = run(env, "clear", "--dry-run", "--yes")
    check("--dry-run deletes nothing", loose.exists() and (hf / "part.incomplete").exists(), p.stdout)

    bad = tmp / "ollama" / "manifests" / "broken"
    bad.write_text("not json")
    p = run(env, "clear", "--yes")
    check("an unreadable manifest stops the delete", p.returncode == 2 and loose.exists(), p.stdout + p.stderr)
    bad.unlink()

    p = run(env, "start", "slow:1b")
    row = until(env, "slow:1b", lambda r: r.get("done", 0) >= 400)
    check("a started download shows its progress", p.returncode == 0 and row.get("status") == "running"
          and row.get("total") == 1000, (p.stderr, row))
    p = run(env, "start", "slow:1b")
    check("the same download is not started twice", p.returncode == 2, p.stdout + p.stderr)
    for part in blobs.glob("*.tmp"):
        os.utime(part)      # written just before the pause, as a live pull's files are
    p = run(env, "pause", "slow:1b")
    after = listed(env)
    check("pause keeps the record and what arrived", p.returncode == 0 and after["slow:1b"]["status"] == "paused"
          and loose.exists(), (p.stderr, after))
    check("files lm's pause left behind get no second row of their own", "ollama-unfinished" not in after, after)
    check("the list draws a bar", "\u2588" in run(env).stdout and "400" not in run(env).stderr, run(env).stdout)
    p = run(env, "resume", "slow:1b")
    row = until(env, "slow:1b", lambda r: r.get("status") == "running" and r.get("done", 0) >= 400)
    check("resume continues it", p.returncode == 0 and row.get("status") == "running", (p.stderr, row))
    p = run(env, "stop", "slow:1b")
    check("stop with no terminal and no --yes changes nothing", p.returncode == 2
          and listed(env)["slow:1b"]["status"] == "running" and loose.exists(), p.stdout + p.stderr)
    old = time.time() - 600
    for part in blobs.glob("*"):
        os.utime(part, (old, old))
    p = run(env, "stop", "slow:1b", "--yes")
    check("stop cancels it and discards the unfinished data", p.returncode == 0 and "slow:1b" not in listed(env)
          and not loose.exists() and kept.exists(), p.stdout + p.stderr)
    loose.write_bytes(b"x" * 300)
    (blobs / f"sha256-{digest('half')}.tmp").write_bytes(b"x" * 200)
    for part in blobs.glob("*"):
        os.utime(part, (old, old))

    run(env, "start", "quick:1b")
    row = until(env, "quick:1b", lambda r: r.get("status") == "done")
    check("a finished download says done", row.get("status") == "done", row)
    (server.library / "quick" / "1b").unlink()
    check("once that model is deleted it is not listed any more", "quick:1b" not in listed(env), listed(env))

    run(env, "start", "quick:2b")
    until(env, "quick:2b", lambda r: r.get("status") == "done")
    p = run(env, "stop", "quick:2b")
    check("stop of a finished model with no terminal and no --yes still refuses", p.returncode == 2
          and listed(env)["quick:2b"]["status"] == "done", p.stdout + p.stderr)
    p = run(env, "stop", "quick:2b", "--yes")
    check("stop --yes deletes a finished model", p.returncode == 0 and "quick:2b" not in listed(env)
          and "quick:2b" in (tmp / "removed").read_text(), p.stdout + p.stderr)

    # Two unfinished Ollama downloads share files that carry no model name.
    for name in ("slow:2b", "slow:3b"):
        run(env, "start", name)
        until(env, name, lambda r: r.get("done", 0) >= 400)
        run(env, "pause", name)
    for part in blobs.glob("*"):
        os.utime(part, (old, old))
    p = run(env, "stop", "slow:2b", "--yes", "--json")
    check("stopping one download keeps the data of another that is paused", loose.exists() and "slow:2b" not in listed(env)
          and listed(env)["slow:3b"]["status"] == "paused", p.stdout + p.stderr)
    check("stop --json answers in JSON and says the data was kept", p.stdout.startswith("{") and json.loads(p.stdout)["ok"]
          and "slow:3b" in json.loads(p.stdout).get("kept_for", []), p.stdout)
    run(env, "start", "slow:4b")
    until(env, "slow:4b", lambda r: r.get("done", 0) >= 400)
    p = run(env, "clear", "slow:4b")
    check("clear of a running download asks first", p.returncode == 2 and listed(env)["slow:4b"]["status"] == "running", p.stdout + p.stderr)
    p = run(env, "clear", "slow:4b", "--yes")
    check("clear --yes stops a running download and clears it", p.returncode == 0 and "slow:4b" not in listed(env), p.stdout + p.stderr)
    got = run(env, "clear", "--dry-run", "--json")
    check("clear --json says what it would free", got.stdout.startswith("{") and json.loads(got.stdout)["frees_bytes"] > 0
          and not json.loads(got.stdout)["deleted"], got.stdout + got.stderr)
    for tool, args in (("download.py", ("nope", "--json")), ("download.py", ("list", "--bogus", "--json")), ("cache.py", ("nope", "--json"))):
        p = run(env, *args, tool=tool)
        check(f"{tool} {args[0]} with --json is refused in JSON", p.returncode == 2 and p.stdout.startswith('{"ok": false'), p.stdout + p.stderr)

    (tmp / "ps").write_text("77 77 /venv/bin/python /venv/bin/hf download org/half\n")
    now = time.time()
    os.utime(hf / "part.incomplete", (now, now))
    p = run(env, "clear", "org/half", tool="cache.py")
    p2 = run(env, "clear", "--also-used", "--yes", "--dry-run", tool="cache.py")
    check("lm cache refuses a model still downloading", p.returncode == 2 and "org/half" not in p2.stdout,
          p.stdout + p.stderr + p2.stdout)
    (tmp / "ps").write_text("")
    old = time.time() - 600
    os.utime(hf / "part.incomplete", (old, old))

    spare = hf / "whole.b6a6cf95.incomplete"
    spare.write_bytes(b"x" * 70)
    os.utime(spare, (old, old))
    check("a part whose whole file has come is no unfinished download", listed(env)["org/half"]["done"] == 50, listed(env))
    p = run(env, "clear", "--yes")
    check("clear removes a part whose whole file has come", not spare.exists(), p.stdout)
    check("clear succeeds", p.returncode == 0, p.stderr)
    check("clear frees loose and part files", not loose.exists() and not list(blobs.glob("*.tmp"))
          and not (hf / "part.incomplete").exists(), p.stdout)
    check("clear keeps finished files", kept.exists() and (hf / "whole").exists())

    # A phone's page asks for the list twice as it opens.
    many = [subprocess.Popen([sys.executable, str(ROOT / "lib" / "download.py"), "list", "--json"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(12)]
    ends = [(q.communicate()[1][-300:], q.returncode) for q in many]
    check("the list can be read many times at once", all(c == 0 for _, c in ends), ends)

    # The command and its worker save one record at the same moment.
    code = "import sys; sys.path.insert(0, sys.argv[1]); import download\nfor n in range(400): download.save({'name': 'two:1b', 'done': n})"
    two = [subprocess.Popen([sys.executable, "-c", code, str(ROOT / "lib")], env=env, stderr=subprocess.PIPE, text=True) for _ in range(2)]
    ends = [(q.communicate()[1], q.returncode) for q in two]
    check("two processes can save one record at once", all(c == 0 for _, c in ends) and not list((tmp / "state").glob("*.tmp")), ends)

server.shutdown()
print(f"{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)
