#!/usr/bin/env python3
"""Checks lm browse against page and API shapes copied from the real sites, served locally.

The HTML is trimmed from ollama.com on 2026-12-12; the JSON has the fields huggingface.co returns.
No network: if a site changes its layout, this stays green and the live command reports the error.
"""
import json
import os
import re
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


CHIP = '<span class="inline-flex items-center rounded-md px-2 text-xs">{}</span>'
CARD = ('<a href="/{path}" class="group grid grid-cols-1 gap-x-4 px-4 py-6"> <h2 title="x"><span >{name}</span></h2>'
        '<span title="Updated {updated}">1mo</span><div>{chips}</div>'
        '<p class="mt-1 line-clamp-2">{note}</p> <span title="8,155,925 downloads"><span >8.2M</span></span></a>')
SEARCH = "<ul>" + CARD.format(path="library/qwen3.6", name="qwen3.6", note="Agentic coding &amp; thinking.", updated="October 30, 2020",
                             chips="".join(CHIP.format(c) for c in ("vision", "tools", "27b", "35b"))) \
    + CARD.format(path="mannix/qwen3.6-mini", name="mannix/qwen3.6-mini", note="A community cut.", updated="January 2, 2020",
                  chips=CHIP.format("thinking")) + "</ul>"


def tag_row(tag, size):
    return (f'<a href="/library/{tag}" class="md:hidden"><span class="group-hover:underline">{tag}</span></a>'
            f'<span class="font-mono"> 096fdbd02fe6</span> • {size} • 256K context window')


TAGS = tag_row("qwen3.6:35b-a3b", "24GB") + tag_row("qwen3.6:35b-a3b-mtp-q4_K_M", "23GB")
TREE = [{"type": "file", "path": "M-Q4_K_M-00001-of-00002.gguf", "size": 10}, {"type": "file", "path": "M-Q4_K_M-00002-of-00002.gguf", "size": 20},
        {"type": "file", "path": "M-IQ2_XXS.gguf", "size": 5}, {"type": "file", "path": "mmproj-F16.gguf", "size": 99},
        {"type": "file", "path": "mtp-M-Q4_0.gguf", "size": 1}, {"type": "file", "path": "dflash-M-Q8_0.gguf", "size": 1},
        {"type": "file", "path": "README.md", "size": 1}]


class Sites(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    tags_down = False

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if self.tags_down and path.endswith("/tags"):
            self.send_response(503)
            self.end_headers()
            return
        if path == "/search" and re.search("no-model|mtp|iq2|%3A", query, re.I):
            body = "<html>No models found</html>"
        elif path == "/search":
            body = "<html>nothing here /library/ moved</html>" if "broken" in query else SEARCH
        elif path == "/library/qwen3.6/tags":
            body = TAGS
        elif path == "/mannix/qwen3.6-mini/tags":
            body = tag_row("mannix/qwen3.6-mini:latest", "5GB").replace("/library/", "/")
        elif path == "/api/models":
            body = json.dumps([] if re.search("filter=mlx|no-model|search=(mtp|[^&]*(iq2|%3A))", query, re.I) else [{"id": "unsloth/M-9B-GGUF", "downloads": 1234, "lastModified": time.strftime("%Y-%m-%dT00:00:00.000Z"),
                                                            "pipeline_tag": "image-text-to-text", "tags": ["gguf", "tool-calling"]}])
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
    check("both sites are searched", names == ["qwen3.6", "mannix/qwen3.6-mini", "unsloth/M-9B-GGUF"], got)
    check("a description is read as text", got["models"][0]["note"] == "Agentic coding & thinking.", got["models"][0])

    for typed, builds in (("qwen3.6:35b-a3b-mtp-q4_K_M", ["qwen3.6:35b-a3b-mtp-q4_K_M"]), ("qwen3.6:35b-a3b", ["qwen3.6:35b-a3b", "qwen3.6:35b-a3b-mtp-q4_K_M"]),
                          ("hf.co/unsloth/M-9B-GGUF:iq2-xxs", ["hf.co/unsloth/M-9B-GGUF:IQ2_XXS"])):
        one = json.loads(run(typed, "--json").stdout)["models"]
        check(f"a build is found by its name: {typed}", [m["matched"] for m in one] == [builds], one)
    there, absent = (run(t).stdout.count("on disk") for t in ("qwen3.6:35b-a3b", "qwen3.6:35b-a3b-mtp-q4_K_M"))
    check("a build that is not here is not called on disk because another build is", there == 2 and absent == 0, (there, absent))
    check("a piece of a build's name that no site knows is looked for in the builds",
          [m["matched"] for m in json.loads(run("no-model", "--json").stdout)["models"]] == []
          and [m["matched"] for m in json.loads(run("mtp-q4", "--json").stdout)["models"]] == [["qwen3.6:35b-a3b-mtp-q4_K_M"]], "")

    first, mini, hf = got["models"]
    check("a result carries what it can do, its parameter sizes, date and build sizes",
          first["can"] == ["code", "vision", "tools"] and first["params"] == ["27b", "35b"] and first["updated"] == "2020-10-30"
          and (first["builds"], first["min_bytes"], first["max_bytes"]) == (2, 23_000_000_000, 24_000_000_000), first)
    check("Hugging Face's own labels become the same words", hf["can"] == ["vision", "tools"] and hf["params"] == ["9b"], hf)
    check("each result's builds are counted and sized", hf["builds"] == 2 and mini["min_bytes"] == 5_000_000_000, got)
    Sites.tags_down = True
    p = run("qwen3.6", "--format", "ollama")
    check("a size that could not be read is not called a missing build", "size not read" in p.stdout and "no local build" not in p.stdout, p.stdout)
    Sites.tags_down = False

    def kept(*args):
        return [m["name"] for m in json.loads(run("qwen3.6", "--json", *args).stdout)["models"]]

    check("--use keeps only models that can do all of it", kept("--use", "vision,tools") == ["qwen3.6", "unsloth/M-9B-GGUF"]
          and kept("--use", "vision", "--use", "code") == ["qwen3.6"], kept("--use", "vision,tools"))
    check("--max keeps models with a build that small", kept("--max", "6") == ["mannix/qwen3.6-mini", "unsloth/M-9B-GGUF"], kept("--max", "6"))
    check("--format and --on-disk", kept("--format", "gguf") == ["unsloth/M-9B-GGUF"] and kept("--on-disk") == ["qwen3.6"], kept("--on-disk"))
    check("--new drops what has not changed in 90 days", kept("--new") == ["unsloth/M-9B-GGUF"], kept("--new"))
    for bad_args in (("--use", "cooking"), ("--max", "small"), ("--format", "zip")):
        p = run("qwen3.6", *bad_args)
        check(f"{bad_args[0]} refuses a value it does not know", p.returncode == 2 and bad_args[0] in p.stderr, p.stderr)
    p = run("qwen3.6")
    check("the text list shows sizes, uses, downloads and age", all(w in p.stdout for w in
          ("23 GB to 24 GB (2 builds)", "code vision tools", "8.2M downloads", "updated", "on disk")), p.stdout)

    tags = {v["name"]: v for v in json.loads(run("tags", "qwen3.6", "--json").stdout)["variants"]}
    check("Ollama tags carry their sizes", tags.get("qwen3.6:35b-a3b-mtp-q4_K_M", {}).get("bytes") == 23_000_000_000, tags)
    check("a tag already here says so", tags["qwen3.6:35b-a3b"]["installed"]
          and not tags["qwen3.6:35b-a3b-mtp-q4_K_M"]["installed"], tags)

    builds = json.loads(run("tags", "unsloth/M-9B-GGUF", "--json").stdout)["variants"]
    check("Hugging Face builds are named the way Ollama pulls them, split files added up, projector and drafters left out",
          [(v["name"], v["bytes"]) for v in builds] == [("hf.co/unsloth/M-9B-GGUF:IQ2_XXS", 5), ("hf.co/unsloth/M-9B-GGUF:Q4_K_M", 30)],
          builds)

    def find(*words):
        return subprocess.run([sys.executable, str(ROOT / "lib" / "download.py"), "search", *words], env=env,
                              capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)

    hit = json.loads(find("mtp-q4", "--json").stdout)["builds"]
    check("a piece of a tag finds the build, which no site's search does",
          [(v["name"], v["bytes"]) for v in hit] == [("qwen3.6:35b-a3b-mtp-q4_K_M", 23_000_000_000)], hit)
    check("_ and - are the same, and every word has to be there",
          len(json.loads(find("MTP_q4", "--json").stdout)["builds"]) == 1 and json.loads(find("mtp-q4", "q8", "--json").stdout)["builds"] == [])
    p = find("nosuchbuild")
    check("finding nothing says what to add", p.returncode == 1 and "model's name" in p.stderr
          and "lm download:" in p.stderr and "lm browse:" not in p.stderr, p.stderr)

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
