"""What lm net tells another device about this Mac's models: every one it has, what each can do, what is
loading now, what ran lately, and which downloads are under way.

It only reads. Loading, releasing and answering stay in lmnet.py. Standard library only, like lm net itself.
"""
import concurrent.futures
import json
import os
import pathlib
import re
import subprocess
import time
import urllib.request
from datetime import datetime, timezone

import models

REPO = pathlib.Path(__file__).resolve().parent.parent
OLLAMA = os.environ.get("OLLAMA_HOST") or "http://127.0.0.1:11434"
RECENT = 50
TAIL = 2 * 2**20        # how much of the end of a history file is read; its rows hold whole answers, so they are long
# Each tool's history, and how its rows name the model and the time they took. No other field is ever passed on.
HISTORIES = {"q": ("logs/q-history.jsonl", "ms", 1), "see": ("logs/see-history.jsonl", "ms", 1),
             "hear": ("logs/hear-history.jsonl", "ms", 1), "gemini": ("logs/gem-history.jsonl", "ms", 1),
             "gpt": ("logs/gpt-history.jsonl", "ms", 1), "imagine": ("outputs/imagine-history.jsonl", "ms", 1),
             "fleet": ("logs/fleet-history.jsonl", "wall_s", 1000), "agent": ("logs/agent-history.jsonl", "secs", 1000),
             "opencode": ("logs/opencode-history.jsonl", "secs", 1000)}
# The tool that did the work behind each call of another device.
SERVED = {"/v1/ask": "q", "/v1/see/read": "see", "/v1/see/diff": "see", "/v1/imagine/render": "imagine", "/v1/hear": "hear"}


def server(path, body=None, timeout=3):
    """One answer from the model server, or {} when it is not running."""
    try:
        data = json.dumps(body).encode() if body is not None else None
        with urllib.request.urlopen(OLLAMA + path, data, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except (OSError, ValueError):
        return {}


class Traits:
    """What each local model can do. Asked of the model server once and kept in a file, because the
    server stops itself when idle and a device may ask while it is down."""

    def __init__(self, path, need_gb):
        self.path, self.need_gb = pathlib.Path(path), need_gb

    def of(self, names, sizes):
        try:
            kept = json.loads(self.path.read_text())
        except (OSError, ValueError):
            kept = {}
        old = [n for n in names if n not in kept or sizes.get(n) and kept[n].get("size") != sizes[n]]
        if old:
            with concurrent.futures.ThreadPoolExecutor(6) as pool:
                fresh = {n: t for n, t in zip(old, pool.map(lambda n: self.ask(n, sizes.get(n)), old)) if t}
            if fresh:
                kept.update(fresh)
                self.path.parent.mkdir(parents=True, exist_ok=True)
                part = self.path.with_suffix(f".{os.getpid()}.part")
                part.write_text(json.dumps(kept))
                part.replace(self.path)
        return {n: kept.get(n) or {} for n in names}

    def ask(self, name, size):
        got = server("/api/show", {"model": name})
        can = got.get("capabilities")
        if not isinstance(can, list):
            return None
        context = next((v for k, v in (got.get("model_info") or {}).items() if k.endswith(".context_length")), None)
        return {"size": size, "tools": "tools" in can, "thinking": ["off", "on"] if "thinking" in can else [],
                "vision": "vision" in can, "context": context, "needs_gb": self.need_gb(name) or None}


def picture_models():
    """The image models, from the studio that runs them (imagine-kit): it knows which are downloaded."""
    try:
        out = subprocess.run([str(REPO / "imagine-kit" / "imagine"), "models", "--json"], capture_output=True, text=True, timeout=20)
        return [{"name": m["id"], "title": m["name"], "says": m["blurb"], "kind": "image", "use": "picture", "leaves_mac": bool(m.get("cloud")),
                 "installed": bool(m["ready"]), "size_gb": m["have_gb"] or None, "needs_gb": m["min_ram_gb"] or None} for m in json.loads(out.stdout)]
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return []


def other_models(cfg):
    """The models no chat can use: the ones that draw, see or index."""
    seen = "mlx:" + cfg["UI_VISION_MLX"]
    folder = pathlib.Path(os.environ.get("HF_HUB_CACHE") or pathlib.Path.home() / ".cache/huggingface/hub")
    rows = picture_models()
    rows.append({"name": seen, "title": cfg["UI_VISION_MLX"].split("/")[-1], "says": "Reads pictures and screens", "kind": "mlx", "use": "see",
                 "leaves_mac": False, "installed": (folder / ("models--" + cfg["UI_VISION_MLX"].replace("/", "--")) / "snapshots").is_dir()})
    return [{"tier": None, "aliases": [], "answers": False, "tools": False, "thinking": [], "context": None, "vision": r["use"] == "see",
             "size_gb": None, "needs_gb": None, "loaded": None, "max_minutes": None, "unloads_in_min": None, "pinned": False, **r} for r in rows]


def run_elsewhere():
    """The model server's own names for models that answer from another company's computers. They sit in its list like
    any local model, under any name they were copied to, but their settings file names the host that runs them."""
    base, out = pathlib.Path(os.environ.get("OLLAMA_MODELS") or pathlib.Path.home() / ".ollama/models"), set()
    for f in (base / "manifests").glob("*/*/*/*"):
        try:
            digest = json.loads(f.read_text())["config"]["digest"]
            if json.loads((base / "blobs" / digest.replace(":", "-")).read_text()).get("remote_host"):
                owner = "" if f.parent.parent.name == "library" else f.parent.parent.name + "/"
                out.add(models.bare(f"{owner}{f.parent.name}:{f.name}"))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return out


def weights():
    """{a weights file's name: the models that use it}, from the manifests on disk. Two models may share one file."""
    base = pathlib.Path(os.environ.get("OLLAMA_MODELS") or pathlib.Path.home() / ".ollama/models") / "manifests"
    out = {}
    for f in base.glob("*/*/*/*"):
        try:
            layers = json.loads(f.read_text())["layers"]
        except (OSError, ValueError, KeyError):
            continue
        for layer in layers:
            if layer.get("mediaType", "").endswith("image.model"):
                out.setdefault(layer["digest"].split(":")[-1], []).append(models.bare(f"{f.parent.name}:{f.name}"))
    return out


def seconds(etime):
    """ps's 01-02:03:04 as seconds."""
    days, _, clock = etime.rpartition("-")
    total = 0
    for part in clock.split(":"):
        total = total * 60 + int(part)
    return total + int(days or 0) * 86400


def loading(resident, tiers=(), table=None):
    """The model being loaded right now, whoever asked for it, as {model, since}; None when there is none.
    Of two models that share their weights, one in TIERS is the likelier.

    The server lists a model only once it has loaded, while the process that loads it is there from the start.
    """
    if table is None:
        try:
            table = subprocess.run(["ps", "-Axo", "etime=,command="], capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.SubprocessError):
            return None
    files, held = None, {models.bare(r) for r in resident}
    for line in table.splitlines():
        m = re.match(r"\s*([\d:-]+)\s+(\S*llama-server\s.*?sha256-(\w+)|\S*ollama runner .*?--model (\S+))", line)
        if not m:
            continue
        if m[3]:
            files = weights() if files is None else files
            names = next((n for digest, n in files.items() if digest.startswith(m[3])), [])
        else:
            names = [models.bare(m[4])]
        if names and not held & set(names):
            return {"model": next((n for n in names if n in tiers), names[0]), "since": iso(time.time() - seconds(m[1]))}
    return None


def iso(at):
    return datetime.fromtimestamp(at, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def last_rows(path):
    try:
        with open(path, "rb") as f:
            f.seek(max(0, os.path.getsize(path) - TAIL))
            lines = f.read().decode(errors="replace").splitlines()
    except OSError:
        return []
    out = []
    for line in lines[-4 * RECENT:]:
        try:
            out.append(json.loads(line))
        except ValueError:          # the first line, cut in half
            pass
    return [r for r in out if isinstance(r, dict) and r.get("ts")]


def recent(here, net_log, root=REPO):
    """The last runs of any model, newest first: when, which tool and model, for which device, how long, and
    whether it worked. Never a word of what was asked or answered."""
    runs = []
    for tool, (path, key, scale) in HISTORIES.items():
        for r in last_rows(root / path):
            model = str(r.get("model") or "")
            if r.get("session") == "test" or model in ("measure", "none (--no-read)"):   # the suite's own; see page, see video and a picture only measured run no model
                continue
            took = r.get(key)
            try:
                at = datetime.fromisoformat(r["ts"].replace("Z", "+00:00")).timestamp()
            except ValueError:
                continue
            failed = r.get("error") or r.get("rc") or r.get("exit") or r.get("kind") == "error" or str(r.get("response") or "").startswith("(visual read failed")
            ok = r.get("ok", not failed)
            runs.append({"at": at, "tool": tool, "model": None if model.startswith("none") else r.get("model"), "device": here,
                         "ms": round(took * scale) if isinstance(took, (int, float)) else None, "ok": bool(ok)})
    for r in last_rows(net_log):
        tool = SERVED.get(r.get("service"))
        if not tool or r.get("verdict", "").startswith("refused"):
            continue
        at = datetime.fromisoformat(r["ts"]).timestamp()         # lm net writes this Mac's own time
        twin = next((x for x in runs if x["tool"] == tool and x["device"] == here and abs(x["at"] - at) <= 3), None)
        if twin:                    # the same run, as the tool itself wrote it down
            twin["device"] = r["device"]
        else:
            runs.append({"at": at, "tool": tool, "model": None, "device": r["device"], "ms": 1000 * r.get("secs", 0), "ok": r["verdict"] == "ok"})
    runs.sort(key=lambda r: -r["at"])
    return [{**r, "at": iso(r["at"])} for r in runs[:RECENT]]


def downloads(*args):
    """`lm download`, the same one the owner types, as (it worked, its JSON answer)."""
    try:
        out = subprocess.run(["python3", str(REPO / "lib" / "download.py"), *args, "--json"], capture_output=True, text=True, timeout=60)
        return out.returncode == 0, json.loads(out.stdout.strip().splitlines()[-1])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return False, {}


def download_rows(got):
    gb = lambda n: round(n / 1e9, 2) if n else None
    return [{"name": r["name"], "state": r["status"], "done_gb": gb(r["done"]) or 0, "total_gb": gb(r["total"]), "bytes_a_second": r.get("speed")}
            for r in got.get("downloads", [])]
