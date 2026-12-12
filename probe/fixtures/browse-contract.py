#!/usr/bin/env python3
"""Checks lm browse against page and API shapes copied from the real sites, served locally.

The HTML is trimmed from ollama.com on 2026-12-12; the JSON has the fields huggingface.co returns.
No network: if a site changes its layout, this stays green and the live command reports the error.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
results = []


def check(name, ok, detail=""):
    results.append(ok)
    if not ok:
        print(f"FAIL {name}  {detail}")


CARD = ('<a href="/{path}" class="group grid grid-cols-1 gap-x-4 px-4 py-6"> <h2 title="x"><span >{name}</span></h2>'
        '<p class="mt-1 line-clamp-2">{note}</p> <span title="8,155,925 downloads"><span >8.2M</span></span></a>')
SEARCH = "<ul>" + CARD.format(path="library/qwen3.6", name="qwen3.6", note="Agentic coding &amp; thinking.") \
    + CARD.format(path="mannix/qwen3.6-coder", name="mannix/qwen3.6-coder", note="A community cut.") + "</ul>"


def tag_row(tag, size):
    return (f'<a href="/library/{tag}" class="md:hidden"><span class="group-hover:underline">{tag}</span></a>'
            f'<span class="font-mono"> 096fdbd02fe6</span> • {size} • 256K context window')


TAGS = tag_row("qwen3.6:35b-a3b", "24GB") + tag_row("qwen3.6:35b-a3b-mtp-q4_K_M", "23GB")
TREE = [{"type": "file", "path": "M-Q4_K_M-00001-of-00002.gguf", "size": 10}, {"type": "file", "path": "M-Q4_K_M-00002-of-00002.gguf", "size": 20},
        {"type": "file", "path": "M-IQ2_XXS.gguf", "size": 5}, {"type": "file", "path": "mmproj-F16.gguf", "size": 99},
        {"type": "file", "path": "README.md", "size": 1}]


class Sites(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path == "/search":
            body = "<html>nothing here /library/ moved</html>" if "broken" in query else SEARCH
        elif path == "/library/qwen3.6/tags":
            body = TAGS
        elif path == "/api/models":
            body = json.dumps([] if "filter=mlx" in query else [{"id": "unsloth/M-GGUF", "downloads": 1234}])
        elif path.endswith("/tree/main"):
            body = json.dumps(TREE)
        else:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body.encode())


server = ThreadingHTTPServer(("127.0.0.1", 0), Sites)
server.daemon_threads = True
threading.Thread(target=server.serve_forever, daemon=True).start()

with tempfile.TemporaryDirectory() as d:
    tmp = Path(d).resolve()
    held = tmp / "ollama" / "manifests" / "registry.ollama.ai" / "library" / "qwen3.6"
    held.mkdir(parents=True)
    (held / "35b-a3b").write_text('{"layers": []}')
    base = f"http://127.0.0.1:{server.server_address[1]}"
    env = dict(os.environ, LM_BROWSE_OLLAMA=base, LM_BROWSE_HF=base, LM_SOURCES_FILE=str(tmp / "sources"),
               OLLAMA_MODELS=str(tmp / "ollama"), HF_HOME=str(tmp / "hf"))
    env.pop("HF_HUB_CACHE", None)

    def run(*args):
        return subprocess.run([sys.executable, str(ROOT / "lib" / "browse.py"), *args], env=env, capture_output=True,
                              text=True, stdin=subprocess.DEVNULL, timeout=60)

    got = json.loads(run("qwen3.6", "--json").stdout)
    names = [m["name"] for m in got["models"]]
    check("both sites are searched", names == ["qwen3.6", "mannix/qwen3.6-coder", "unsloth/M-GGUF"], got)
    check("a description is read as text", got["models"][0]["note"] == "Agentic coding & thinking.", got["models"][0])

    tags = {v["name"]: v for v in json.loads(run("tags", "qwen3.6", "--json").stdout)["variants"]}
    check("Ollama tags carry their sizes", tags.get("qwen3.6:35b-a3b-mtp-q4_K_M", {}).get("bytes") == 23_000_000_000, tags)
    check("a tag already here says so", tags["qwen3.6:35b-a3b"]["installed"]
          and not tags["qwen3.6:35b-a3b-mtp-q4_K_M"]["installed"], tags)

    builds = json.loads(run("tags", "unsloth/M-GGUF", "--json").stdout)["variants"]
    check("Hugging Face builds are named the way Ollama pulls them, split files added up, the projector left out",
          [(v["name"], v["bytes"]) for v in builds] == [("hf.co/unsloth/M-GGUF:IQ2_XXS", 5), ("hf.co/unsloth/M-GGUF:Q4_K_M", 30)],
          builds)

    p = run("broken", "--source", "ollama", "--json")
    check("a page that cannot be read is an error, not an empty result",
          p.returncode == 1 and "layout" in p.stdout, p.stdout)
    p = run("tags", "nosuchmodel", "--json")
    check("an unknown model fails plainly", p.returncode == 1 and not json.loads(p.stdout)["ok"], p.stdout)

    run("sources", "add", "hf:unsloth")
    run("sources", "add", "hf:unsloth")
    check("a source is kept once", (tmp / "sources").read_text() == "hf:unsloth\n")
    p = run("sources", "add", "rm -rf")
    check("a source that is not one is refused", p.returncode == 2, p.stderr)
    run("sources", "remove", "hf:unsloth")
    check("a source can be removed", (tmp / "sources").read_text() == "")

server.shutdown()
print(f"{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)
