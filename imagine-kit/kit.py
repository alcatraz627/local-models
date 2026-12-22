#!/usr/bin/env python3
"""Imagine Kit: make and rework images on your own Mac, from a prompt and optional source images.

This one file is the whole program: the image engine, the command line, and the
small web server behind the app in your browser. It needs only the Python
standard library; the image models run through mflux, which install.sh sets up.

Run `./imagine` for the app, or `./imagine help` for the commands.
"""
import argparse
import base64
import functools
import hashlib
import io
import json
import os
import pathlib
import platform
import random
import re
import shutil
import signal
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "0.1.0"
HOME = pathlib.Path(__file__).resolve().parent


class Settings:
    """Everything the kit reads from the environment, in one place.

    The IMAGINE_KIT_FAKE group exists for the tests and screen checks: with it
    on, a render draws a flat PNG and no model is loaded.
    """

    env = os.environ
    data = pathlib.Path(env.get("IMAGINE_KIT_DATA", HOME / "data"))
    bin = pathlib.Path(env.get("IMAGINE_KIT_BIN", HOME / ".venv" / "bin"))
    hf_home = pathlib.Path(env.get("HF_HOME", pathlib.Path.home() / ".cache" / "huggingface"))
    ollama = env.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
    net = pathlib.Path(env.get("IMAGINE_KIT_NET") or pathlib.Path.home() / ".config" / "lm" / "net")
    fake = env.get("IMAGINE_KIT_FAKE") == "1"
    fake_missing = env.get("IMAGINE_KIT_FAKE_MISSING", "").split(",")
    fake_step_s = float(env.get("IMAGINE_KIT_FAKE_STEP_S", "0.05"))
    fake_fail = env.get("IMAGINE_KIT_FAKE_FAIL") == "1"
    fake_ram_gb = int(env.get("IMAGINE_KIT_FAKE_RAM_GB", "0"))
    fake_gpu_gb = int(env.get("IMAGINE_KIT_FAKE_GPU_GB", "0"))
    fake_no_engine = env.get("IMAGINE_KIT_FAKE_NO_ENGINE") == "1"
    no_examples = env.get("IMAGINE_KIT_NO_EXAMPLES") == "1"     # test runs and harnesses that need an empty kit


BIN, FAKE = Settings.bin, Settings.fake
# The data folder holds the keys and the workspaces. Each workspace is one collection of images with the same
# layout: images/, sources/, trash/, history.jsonl, threads.json. The data folder itself is the Default
# workspace, so data from before workspaces existed is Default, untouched. Others live in workspaces/<slug>/.
ROOT = Settings.data
WS_FILE, WS_DIR = ROOT / "workspace.json", ROOT / "workspaces"
DATA = OUT = SRC = TRASH = HISTORY = WORKSPACE = None   # set by ws_bind below, for the workspace in use

# Each model the kit knows. `edit` is the program that takes source images and
# an instruction; a model without one can only start loosely from one image.
MODELS = {
    "klein": {
        "name": "FLUX.2 klein 4B",
        "blurb": "Fast, and the one that can rework source images. Runs on a 16 GB Mac.",
        "repo": "black-forest-labs/FLUX.2-klein-4B",
        "include": ["transformer/*", "text_encoder/*", "vae/*", "tokenizer/*", "scheduler/*", "model_index.json"],
        "disk_gb": 16, "min_ram_gb": 16, "grant_gb": 28, "engine": "mflux",
        "gen": "mflux-generate-flux2", "edit": "mflux-generate-flux2-edit",
        "args": ["--model", "flux2-klein-4b"],
        "steps": 4, "guidance": None, "licence": "Apache 2.0",
    },
    "qwen": {
        "name": "Qwen-Image",
        "blurb": "Slower and much larger. The best at readable text inside an image. Needs a 64 GB Mac.",
        "repo": "Qwen/Qwen-Image",
        "include": ["transformer/*", "text_encoder*/*", "vae/*", "tokenizer*/*", "scheduler/*", "model_index.json"],
        "disk_gb": 50, "min_ram_gb": 48, "grant_gb": 44, "engine": "mflux",
        "gen": "mflux-generate-qwen", "edit": None,
        "args": [],
        "steps": 20, "guidance": 4, "licence": "Apache 2.0",
    },
    "hidream": {
        "name": "HiDream-O1 Dev",
        "blurb": "Slow, about two minutes an image, and better at counts, words and hands. Needs a 32 GB Mac.",
        "repo": "mlx-community/HiDream-O1-Image-Dev-mlx-bf16",
        "include": ["model.safetensors", "extras/*", "scripts/*", "*.json", "*.txt", "*.jinja"],
        # The weights are 16.4 GB on disk; the generator script ships inside the same download.
        "disk_gb": 17, "min_ram_gb": 32, "grant_gb": 32, "engine": "hidream",
        "gen": "", "edit": None, "args": [],
        "steps": 28, "guidance": None, "licence": "MIT",
    },
}

# Models that run at a company, not on this computer. Each needs that company's
# key, and everything in a request (the prompt and any source images) is sent there.
CLOUD = {
    "gemini": {"who": "Google", "env": "GEMINI_API_KEY", "page": "https://aistudio.google.com/apikey",
               "pick": "IMAGINE_KIT_GEMINI_MODEL"},
    "openai": {"who": "OpenAI", "env": "OPENAI_API_KEY", "page": "https://platform.openai.com/api-keys",
               "pick": "IMAGINE_KIT_OPENAI_MODEL"},
}
for _key, _name, _cloud in (("gemini", "Gemini image", "gemini"), ("gpt", "GPT image", "openai")):
    MODELS[_key] = {
        "name": _name, "cloud": _cloud, "engine": _cloud, "edit": True, "repo": "", "include": [],
        "blurb": f"Runs at {CLOUD[_cloud]['who']}, not on this computer. Your prompt and source images are sent there.",
        "disk_gb": 0, "min_ram_gb": 0, "grant_gb": 0, "gen": "", "args": [], "steps": 1, "guidance": None,
        "licence": f"{CLOUD[_cloud]['who']}'s terms",
    }

STYLES = {
    "photo": "photorealistic, shot on a 35mm lens, natural light, sharp focus",
    "cinematic": "a cinematic film still with dramatic lighting and shallow depth of field",
    "illustration": "a clean editorial illustration with flat colours and confident line work",
    "watercolor": "a watercolour painting with soft washes on textured paper",
    "anime": "anime style with clean line art and cel shading",
    "3d": "a 3D render with soft global illumination",
    "product": "a studio product photograph on a plain backdrop with soft, even light",
}


class KitError(Exception):
    """A problem the person can act on. `code` is stable; `message` is for reading."""

    def __init__(self, code, message, fix=""):
        super().__init__(message)
        self.code, self.message, self.fix = code, message, fix

    def as_dict(self):
        return {"ok": False, "code": self.code, "message": self.message, "fix": self.fix}


# The machine: memory, disk, and which models are ready.

def ram_gb():
    """This machine's memory in GB, or 0 when it cannot be read."""
    if Settings.fake_ram_gb:
        return Settings.fake_ram_gb
    try:
        if hasattr(os, "sysconf") and "SC_PHYS_PAGES" in os.sysconf_names:      # macOS and Linux
            return round(os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2**30)
        import ctypes                                                           # Windows

        class Memory(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                (name, ctypes.c_ulonglong) for name in ("total", "avail", "page_total", "page_avail",
                                                        "virtual_total", "virtual_avail", "extended")]
        mem = Memory(length=ctypes.sizeof(Memory))
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem))
        return round(mem.total / 2**30)
    except (ValueError, OSError, AttributeError):
        return 0


def machine():
    """What this computer is and how much it can run: its system, chip, memory and tier.

    The tier decides how a local model is loaded. `full` loads it as is, `tight`
    loads a lighter copy, and `none` means no local model fits, with `why` saying
    so in words a person can act on.
    """
    system = {"Darwin": "mac", "Linux": "linux", "Windows": "windows"}.get(platform.system(), "linux")
    chip = "apple" if system == "mac" and platform.machine() == "arm64" else platform.machine().lower()
    ram = ram_gb()
    if ram == 0 or ram >= 24:
        tier, why = "full", ""
    elif ram >= 16:
        tier, why = "tight", f"With {ram} GB of memory the model loads a lighter copy, which is a little slower."
    else:
        tier, why = "none", (f"This computer has {ram} GB of memory, and the smallest local model needs 16. "
                             "Use a model that runs on another machine.")
    return {"os": system, "chip": chip, "ram_gb": ram, "gpu_gb": gpu_gb(), "tier": tier, "why": why}


def gpu_gb():
    """Memory on this computer's NVIDIA graphics card in GB, or 0 when it has none."""
    if Settings.fake_gpu_gb:
        return Settings.fake_gpu_gb
    if not shutil.which("nvidia-smi"):
        return 0
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10).stdout
        return round(max(int(line) for line in out.split()) / 1024)
    except (ValueError, OSError, subprocess.SubprocessError):
        return 0


def hf_cache(repo):
    return Settings.hf_home / "hub" / ("models--" + repo.replace("/", "--"))


def dir_gb(path):
    """Size on disk in GB. Counts each real file once, because the cache links to its own blobs."""
    total, seen = 0, set()
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                st = os.stat(os.path.join(root, name))
            except OSError:
                continue
            if st.st_ino in seen:
                continue
            seen.add(st.st_ino)
            total += st.st_blocks * 512 if hasattr(st, "st_blocks") else st.st_size      # Windows has no block count
    return total / 2**30


def model_status(key):
    """Whether a model can render right now, and if not, why."""
    m = MODELS[key]
    if m.get("cloud"):
        have_key = (key not in Settings.fake_missing) if FAKE else bool(api_key(m["cloud"]))
        about = CLOUD[m["cloud"]]
        return {"id": key, "name": m["name"], "blurb": m["blurb"], "licence": m["licence"], "disk_gb": 0, "have_gb": 0,
                "ready": have_key, "min_ram_gb": 0, "ram_ok": True, "can_edit": True, "steps": 1,
                "cloud": m["cloud"], "who": about["who"], "key_page": about["page"]}
    if FAKE:
        have, partial = (0 if key in Settings.fake_missing else m["disk_gb"]), False
    else:
        cache = hf_cache(m["repo"])
        have = dir_gb(cache) if cache.is_dir() else 0
        partial = any((cache / "blobs").glob("*.incomplete")) if cache.is_dir() else False
    ready = have >= m["disk_gb"] * 0.9 and not partial
    ram = ram_gb()
    engine_ok, engine_fix = ENGINES[m["engine"]].ready() if m["engine"] in ENGINES else (False, "")
    return {
        # Whether this computer can run the model at all, apart from whether it is downloaded.
        "engine_ok": engine_ok, "engine_fix": engine_fix,
        "id": key, "name": m["name"], "blurb": m["blurb"], "licence": m["licence"],
        "disk_gb": m["disk_gb"], "have_gb": round(have, 1), "ready": ready,
        "min_ram_gb": m["min_ram_gb"], "ram_ok": ram == 0 or ram >= m["min_ram_gb"],
        "can_edit": bool(m["edit"]), "steps": m["steps"],
    }


def api_key(provider):
    """The key for a company's models: from the environment first, then the one saved in the app."""
    found = Settings.env.get(CLOUD[provider]["env"], "").strip() or _saved_keys().get(provider, "")
    if not found and provider == "gemini" and not FAKE:
        # Google's own command-line tool keeps its key here, so a person who uses it need not paste it again.
        try:
            for line in (pathlib.Path.home() / ".gemini" / ".env").read_text().splitlines():
                if line.startswith("GEMINI_API_KEY="):
                    found = line.split("=", 1)[1].strip().strip("'\"")
        except OSError:
            pass
    return found


def _saved_keys():
    try:
        return json.loads((ROOT / "keys.json").read_text())
    except (OSError, ValueError):
        return {}


def save_key(provider, key):
    """Keep a company's key on this computer, readable only by its owner. An empty key forgets it."""
    if provider not in CLOUD:
        raise KitError("unknown_model", "There is no such service.")
    key = "".join(str(key).split())
    if key and len(key) < 20:
        raise KitError("bad_key", "That does not look like a whole key.", "Copy all of it and paste it again.")
    keys = _saved_keys()
    keys.pop(provider, None)
    if key:
        keys[provider] = key
    ROOT.mkdir(parents=True, exist_ok=True)
    path = ROOT / "keys.json"
    path.write_text(json.dumps(keys) + "\n")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def default_model():
    """The first model this computer can use right now; klein when none is."""
    for key in MODELS:
        s = model_status(key)
        if s["ready"] and s["ram_ok"] and s.get("engine_ok", True):
            return key
    return "klein"


# History: one JSON line per image, holding everything needed to make it again.

_hist_lock = threading.Lock()


class record_lock:
    """Hold the record for one change, against other threads and other processes (the app and a command)."""

    def __enter__(self):
        _hist_lock.acquire()
        ROOT.mkdir(parents=True, exist_ok=True)
        self.fh = open(ROOT / ".record.lock", "w")
        try:
            import fcntl
            fcntl.flock(self.fh, fcntl.LOCK_EX)
        except ImportError:          # Windows outside WSL has no fcntl; threads are still held
            pass
        return self

    def __exit__(self, *exc):
        self.fh.close()
        _hist_lock.release()


# Workspaces: separate collections. No accounts; anyone at this computer can use any of them.

def ws_state():
    """{current, names}: the workspace a new command starts in, and each workspace's display name by its folder."""
    try:
        state = json.loads(WS_FILE.read_text())
    except (OSError, ValueError):
        state = {}
    state.setdefault("current", "default")
    state.setdefault("names", {}).setdefault("default", "Default")
    return state


def ws_save(state):
    ROOT.mkdir(parents=True, exist_ok=True)
    tmp = WS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2) + "\n")
    tmp.replace(WS_FILE)


def ws_path(slug):
    return ROOT if slug == "default" else WS_DIR / slug


def ws_bind(slug):
    """Point every path at one workspace. Only call it when nothing is queued or drawing."""
    global DATA, OUT, SRC, TRASH, HISTORY, WORKSPACE
    DATA = ws_path(slug)
    OUT, SRC, TRASH, HISTORY, WORKSPACE = DATA / "images", DATA / "sources", DATA / "trash", DATA / "history.jsonl", slug


def ws_find(name):
    """The folder name of a workspace given its name or folder name, ignoring case."""
    names = ws_state()["names"]
    want = " ".join(str(name).split()).lower()
    # A name wins over a folder name: after "Posters" is renamed "Dogs", its folder is still posters,
    # and a new workspace called Posters must be the one "Posters" means.
    by_name = [slug for slug, shown in names.items() if shown.lower() == want]
    hit = by_name[0] if by_name else want if want in names else None
    if hit is None:
        raise KitError("no_such_workspace", f"There is no workspace called {name}.", "Run: ./imagine workspace")
    return hit


def ws_list():
    state = ws_state()
    out = []
    for slug, name in state["names"].items():
        hist = ws_path(slug) / "history.jsonl"
        rows = [json.loads(l) for l in hist.read_text().splitlines() if l.strip()] if hist.is_file() else []
        out.append({"slug": slug, "name": name, "images": sum(1 for r in rows if not r.get("deleted")),
                    "current": slug == WORKSPACE})
    return out


def ws_new(name):
    name = " ".join(str(name).split())[:60]
    if not name:
        raise KitError("bad_usage", "Give the workspace a name: ./imagine workspace new \"Posters\"")
    state = ws_state()
    if any(name.lower() == shown.lower() for shown in state["names"].values()):
        raise KitError("workspace_exists", f"There is already a workspace called {name}.")
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "workspace"
    slug, n = base, 1
    while slug in state["names"] or slug == "default" or ws_path(slug).exists():
        n += 1
        slug = f"{base}-{n}"
    ws_path(slug).mkdir(parents=True)
    state["names"][slug] = name
    ws_save(state)
    if not Settings.no_examples:
        seed_examples(slug)
    return {"slug": slug, "name": name}


def ws_use(name, remember=True):
    """Switch this process to a workspace. Refused while anything is queued or drawing, so no image lands in the
    wrong collection. With `remember`, new commands and app starts open it too."""
    slug = ws_find(name)
    with QUEUE.lock:
        if any(j["state"] in ("queued", "running") for j in QUEUE.jobs):
            raise KitError("busy", "Something is still waiting or drawing.", "Switch when the queue is empty.")
        with _hist_lock:
            ws_bind(slug)
        QUEUE.jobs = []                  # finished jobs point at images in the old workspace
    if remember:
        state = ws_state()
        state["current"] = slug
        ws_save(state)
    return {"slug": slug, "name": ws_state()["names"][slug]}


def ws_rename(name, new):
    slug = ws_find(name)
    new = " ".join(str(new).split())[:60]
    state = ws_state()
    if not new:
        raise KitError("bad_usage", "Give the new name: ./imagine workspace rename OLD NEW")
    if any(new.lower() == shown.lower() for s, shown in state["names"].items() if s != slug):
        raise KitError("workspace_exists", f"There is already a workspace called {new}.")
    state["names"][slug] = new          # the folder keeps its name, so nothing on disk moves
    ws_save(state)
    return {"slug": slug, "name": new}


def ws_delete(name):
    """Move a workspace's folder to workspaces/.trash. The Default workspace and the one in use stay."""
    slug = ws_find(name)
    if slug == "default":
        raise KitError("cannot_delete", "The Default workspace cannot be deleted.")
    if slug == WORKSPACE:
        raise KitError("cannot_delete", "This workspace is in use.", "Switch to another one first.")
    state = ws_state()
    if ws_path(slug).exists():
        (WS_DIR / ".trash").mkdir(parents=True, exist_ok=True)
        ws_path(slug).rename(WS_DIR / ".trash" / f"{slug}-{int(time.time())}")
    shown = state["names"].pop(slug)
    if state["current"] == slug:
        state["current"] = "default"
    ws_save(state)
    return {"slug": slug, "name": shown}


def ws_start():
    """The workspace a new process opens: IMAGINE_KIT_WORKSPACE if set, else the remembered one."""
    asked = Settings.env.get("IMAGINE_KIT_WORKSPACE")
    state = ws_state()
    slug = state["current"] if state["current"] in state["names"] else "default"
    if asked:
        try:
            slug = ws_find(asked)
        except KitError:
            print(f"imagine: IMAGINE_KIT_WORKSPACE names no workspace called {asked}. "
                  "Run ./imagine workspace to see the names.", file=sys.stderr)
            raise SystemExit(2)
    ws_bind(slug)


def next_id():
    """One number series across every workspace, so an old number never points at another workspace's image."""
    top = 0
    # Every history under the data folder, listed or not: a deleted workspace's numbers stay used.
    for hist in [ROOT / "history.jsonl", *WS_DIR.glob("*/history.jsonl"), *WS_DIR.glob(".trash/*/history.jsonl")]:
        if hist.is_file():
            for line in hist.read_text().splitlines():
                try:
                    top = max(top, int(json.loads(line).get("id", 0)))
                except (ValueError, TypeError, AttributeError):
                    continue
    return top + 1


def examples_in(slug):
    """The built-in example keys a workspace already holds."""
    hist = ws_path(slug) / "history.jsonl"
    if not hist.is_file():
        return set()
    keys = set()
    for line in hist.read_text().splitlines():
        try:
            keys.add(json.loads(line).get("example"))
        except ValueError:
            continue
    return keys - {None}


def seed_examples(slug):
    """Put the shipped examples into a workspace, once each. They are ordinary images that cannot be deleted,
    so `check`, `again` and `rework` work on them by number. Returns how many were added."""
    shipped = json.loads((HOME / "examples" / "examples.json").read_text())["examples"]
    have = examples_in(slug)
    base = ws_path(slug)
    out_dir, src_dir, hist = base / "images", base / "sources", base / "history.jsonl"
    added = 0
    with record_lock():
        rows = []
        if hist.is_file():
            rows = [json.loads(l) for l in hist.read_text().splitlines() if l.strip()]
        for ex in shipped:
            if ex["key"] in have:
                continue
            out_dir.mkdir(parents=True, exist_ok=True)
            output = out_dir / f"example-{ex['key']}.jpg"
            shutil.copyfile(HOME / "examples" / ex["file"], output)
            sources = []
            if ex.get("source"):
                src_dir.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(HOME / "examples" / ex["source"], src_dir / f"example-{ex['key']}-source.jpg")
                sources = [f"sources/example-{ex['key']}-source.jpg"]      # relative, as every record keeps it
            entry_id = max([next_id()] + [r.get("id", 0) + 1 for r in rows])
            rows.append({"id": entry_id, "example": ex["key"], "prompt": ex["prompt"], "style": "",
                         "full_prompt": ex["prompt"], "model": ex["model"], "mode": "edit" if sources else "new",
                         "sources": sources, "strength": None, "steps": ex["steps"], "guidance": None,
                         "width": ex["width"], "height": ex["height"], "quant": None, "seed": ex["seed"],
                         "parent": None, "kind": "new", "server": "", "thread": f"example-{ex['key']}",
                         "region": ex.get("region"), "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
                         "output": f"images/{output.name}", "secs": 0, "star": False, "note": ex["what"]})
            added += 1
        if added:
            base.mkdir(parents=True, exist_ok=True)
            tmp = hist.with_suffix(".tmp")
            tmp.write_text("".join(json.dumps(r) + "\n" for r in rows))
            tmp.replace(hist)
    return added


ws_start()
if not Settings.no_examples and WORKSPACE == "default" and not HISTORY.exists():
    seed_examples("default")              # a first run starts with something to look at and check


def _paths(row, change):
    """The row with its image and source paths passed through `change`."""
    row = dict(row)
    if row.get("output"):
        row["output"] = change(row["output"])
    if row.get("sources"):
        row["sources"] = [change(src) for src in row["sources"]]
    return row


def _stored(path):
    """A path as the record keeps it: relative to the workspace folder when inside it, so the folder can move."""
    try:
        return str(pathlib.Path(path).relative_to(DATA))
    except ValueError:
        return path


def _found(path):
    """A path as the record keeps it, back to an absolute one. Older records hold absolute paths already."""
    p = pathlib.Path(path)
    if not p.is_absolute():
        return str(DATA / path)
    if not p.exists() and p.parent.name in ("images", "sources", "trash") and (DATA / p.parent.name / p.name).exists():
        return str(DATA / p.parent.name / p.name)       # written before paths were relative, then the folder moved
    return path


def read_history(include_deleted=False):
    if not HISTORY.is_file():
        return []
    rows = []
    for line in HISTORY.read_text().splitlines():
        try:
            rows.append(_paths(json.loads(line), _found))
        except ValueError:
            continue
    # An image made before threads existed joins the thread of the image it came from.
    by_id = {r.get("id"): r for r in rows}
    for row in rows:
        if row.get("thread"):
            continue
        top, seen = row, set()
        while top.get("parent") in by_id and top.get("id") not in seen:
            seen.add(top.get("id"))
            top = by_id[top["parent"]]
        row["thread"] = top.get("thread") or f"e{top.get('id')}"
    return [r for r in rows if include_deleted or not r.get("deleted")]


def thread_names():
    """The names people gave their threads. A thread with no name shows its first prompt."""
    try:
        return json.loads((DATA / "threads.json").read_text())
    except (OSError, ValueError):
        return {}


def name_thread(thread, title):
    with record_lock():
        names = thread_names()
        names[str(thread)] = " ".join(str(title).split())[:80]
        DATA.mkdir(parents=True, exist_ok=True)
        (DATA / "threads.json").write_text(json.dumps(names, indent=2) + "\n")


def write_history(rows):
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = HISTORY.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(_paths(r, _stored)) + "\n" for r in rows))
    tmp.replace(HISTORY)


def add_entry(entry):
    with record_lock():
        rows = read_history(include_deleted=True)
        entry["id"] = max([next_id()] + [r.get("id", 0) + 1 for r in rows])
        if not entry.get("thread"):          # a follow-up stays in its image's thread; anything else starts one
            parent = next((r for r in rows if r.get("id") == entry.get("parent")), None)
            entry["thread"] = parent["thread"] if parent else f"t{time.time_ns()}"
        rows.append(entry)
        write_history(rows)
    return entry


def update_entry(entry_id, **changes):
    with record_lock():
        rows = read_history(include_deleted=True)
        hit = None
        for row in rows:
            if row.get("id") == entry_id:
                row.update(changes)
                hit = row
        if hit is None:
            raise KitError("no_such_image", f"There is no image number {entry_id}.")
        write_history(rows)
    return hit


def get_entry(entry_id):
    for row in read_history():
        if row.get("id") == entry_id:
            return row
    raise KitError("no_such_image", f"There is no image number {entry_id}.", "Run: ./imagine history")


def remove_entry(entry_id):
    """Take an image out of the history. Its files move to data/trash, so it can be put back by hand."""
    e = get_entry(entry_id)
    if e.get("example"):
        raise KitError("example_kept", "This is a built-in example. Examples cannot be deleted.",
                       "Make your own images in another workspace if you want a clean shelf.")
    TRASH.mkdir(parents=True, exist_ok=True)
    for src in (pathlib.Path(e["output"]), details_path(e["output"])):
        if src.is_file():
            shutil.move(str(src), str(TRASH / src.name))
    update_entry(entry_id, deleted=True)


def restore_entries(ids):
    """Undo a delete: the images and their details files come back from data/trash, in their old thread.

    Every image is checked before any file moves, so a set either comes back whole or not at all.
    """
    if not isinstance(ids, list) or not ids or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
        raise KitError("bad_request", "Say which images to bring back, as a list of image numbers.")
    rows = {r.get("id"): r for r in read_history(include_deleted=True)}
    for entry_id in ids:
        e = rows.get(entry_id)
        if e is None:
            raise KitError("no_such_image", f"There is no image number {entry_id}.")
        if not e.get("deleted"):
            raise KitError("not_deleted", f"Image {entry_id} was not deleted.")
        out = pathlib.Path(e["output"])
        if not (out.is_file() or (TRASH / out.name).is_file()):
            raise KitError("not_in_trash", f"Image {entry_id} is no longer in the trash folder.")
    for entry_id in ids:
        out = pathlib.Path(rows[entry_id]["output"])
        for dest in (out, details_path(out)):
            held = TRASH / dest.name
            if held.is_file() and not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(held), str(dest))
        update_entry(entry_id, deleted=False)


def restore_entry(entry_id):
    restore_entries([entry_id])


# Source images: the pictures a person hands in to be reworked.

IMAGE_TYPES = {b"\x89PNG": ".png", b"\xff\xd8\xff": ".jpg", b"RIFF": ".webp", b"GIF8": ".gif"}


def save_source(data, name="image"):
    """Keep a copy of a source image, named by its content so the same image is stored once."""
    ext = next((e for magic, e in IMAGE_TYPES.items() if data.startswith(magic)), None)
    if ext is None and name.lower().endswith((".heic", ".heif", ".tiff", ".tif", ".bmp")):
        ext = pathlib.Path(name).suffix.lower()
    if ext is None:
        raise KitError("not_an_image", f"{name} is not an image the kit can read.",
                       "Use a PNG, JPEG, WebP, HEIC or TIFF file.")
    SRC.mkdir(parents=True, exist_ok=True)
    path = SRC / (hashlib.sha256(data).hexdigest()[:16] + ext)
    if not path.exists():
        path.write_bytes(data)
    if ext not in (".png", ".jpg"):      # the models read PNG and JPEG, so the rest are converted
        png = path.with_suffix(".png")
        if not png.exists():
            to_png(path, png)
        if png.exists():
            path = png
    return path


def to_png(src, dst):
    """Convert an image to PNG with whatever this machine has: Pillow first, then the macOS image tool."""
    try:
        from PIL import Image
        with Image.open(src) as im:
            im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB").save(dst)
        return
    except Exception:                    # no Pillow, or a format it cannot open (HEIC without its plugin)
        pass
    if shutil.which("sips"):
        subprocess.run(["sips", "-s", "format", "png", str(src), "--out", str(dst)], capture_output=True)


def resolve_source(ref):
    """A source can be a stored file name, a past image (`#12`), or a path on disk."""
    ref = str(ref)
    if ref.startswith("#") and ref[1:].isdigit():
        return pathlib.Path(get_entry(int(ref[1:]))["output"])
    stored = SRC / pathlib.Path(ref).name
    if stored.is_file() and "/" not in ref:
        return stored
    kept = pathlib.Path(ref)
    if kept.is_file() and kept.parent in (SRC, OUT):
        return kept
    path = pathlib.Path(ref).expanduser()
    if not path.is_file():
        raise KitError("source_missing", f"The source image {ref} was not found.")
    return save_source(path.read_bytes(), path.name)


def image_size(path):
    """Width and height of an image, read from the file itself. Falls back to 1024 by 1024."""
    try:
        head = pathlib.Path(path).read_bytes()[:64 * 1024]
        if head.startswith(b"\x89PNG"):
            return struct.unpack(">II", head[16:24])
        if head.startswith(b"GIF8"):
            return struct.unpack("<HH", head[6:10])
        if head.startswith(b"\xff\xd8"):                  # JPEG: walk the segments to the frame header
            at = 2
            while at + 9 < len(head):
                marker, length = head[at + 1], struct.unpack(">H", head[at + 2:at + 4])[0]
                if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                    h, w = struct.unpack(">HH", head[at + 5:at + 9])
                    return w, h
                at += 2 + length
        from PIL import Image
        with Image.open(path) as im:
            return im.size
    except Exception:
        return 1024, 1024


def fit_size(w, h, long_edge=1024):
    """Scale to a long edge the models handle well, in the 16-pixel steps they need."""
    scale = long_edge / max(w, h)
    snap = lambda v: max(256, int(round(v * scale / 16)) * 16)
    return snap(w), snap(h)


# Prompts: styles, and turning a short idea into a fuller prompt.

GEN_SYSTEM = ("You write prompts for an image model. Rewrite the idea as ONE prompt in plain flowing "
              "sentences, never a comma list of keywords. Cover, in this order: the subject, the setting, "
              "the composition and camera, the light, the style and the mood. Keep every detail the "
              "person gave. Add no text in the image unless they asked for it. 40 to 70 words. "
              "Reply with the prompt only.")
EDIT_SYSTEM = ("You write instructions for an image-editing model that is given source images. Rewrite the "
               "request as ONE instruction with three parts: what to change, where in the image, and what "
               "must stay exactly the same (identity, pose, background, lighting, unless the request "
               "changes them). One change per instruction. Under 50 words. Reply with the instruction only.")


def compose_prompt(prompt, style=""):
    prompt = " ".join(prompt.split())
    extra = STYLES.get(style, "")
    return f"{prompt.rstrip('.')}. Rendered as {extra}." if extra else prompt


def improve_prompt(prompt, editing=False):
    """Turn a short idea into a fuller prompt. Uses a local language model when one is running, else a template."""
    prompt = " ".join(prompt.split())
    if not prompt:
        raise KitError("empty_prompt", "Write a few words first.")
    if not FAKE:
        try:
            with urllib.request.urlopen(Settings.ollama + "/api/tags", timeout=1.5) as r:
                names = [m["name"] for m in json.load(r).get("models", [])]
            names = [n for n in names if "embed" not in n and "minicpm" not in n]
            pick = next((n for want in ("gemma", "qwen", "llama", "mistral", "phi") for n in names if want in n),
                        names[0] if names else None)
            if pick:
                body = json.dumps({"model": pick, "stream": False, "think": False, "options": {"temperature": 0.4},
                                   "messages": [{"role": "system", "content": EDIT_SYSTEM if editing else GEN_SYSTEM},
                                                {"role": "user", "content": prompt}]}).encode()
                req = urllib.request.Request(Settings.ollama + "/api/chat", data=body,
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=90) as r:
                    text = json.load(r)["message"]["content"].strip().strip('"')
                if text:
                    return {"prompt": text, "by": f"the local model {pick}"}
        except (OSError, ValueError, KeyError):
            pass
    if editing:
        text = (f"{prompt.rstrip('.')}. Keep everything else exactly as it is in the source image: "
                "the subject's identity, the pose, the background and the lighting.")
    else:
        text = (f"{prompt.rstrip('.')}, as the clear main subject in the centre of the frame. "
                "Soft natural light from one side, a simple uncluttered background, sharp detail.")
    return {"prompt": text, "by": "the built-in template (no local language model is running)"}


# The engine: plan a render, build its command, run it, record it.

def plan(req):
    """Turn a request into every setting a render needs, filling the ones not given.

    A request names a prompt and, optionally, source images, a model, a style and
    numbers. The result is the full, reproducible record that goes into history.
    """
    prompt = " ".join(str(req.get("prompt", "")).split())
    if not prompt:
        raise KitError("empty_prompt", "Write what you want to see first.")
    key = req.get("model") or default_model()
    if key not in MODELS:
        raise KitError("unknown_model", f"There is no model called {key}.", "Models: " + ", ".join(MODELS))
    m = MODELS[key]
    asked = [str(s) for s in (req.get("sources") or [])][:4]
    parent = req.get("parent")
    if parent is None:                       # building on a past image continues that image's thread
        parent = next((int(s[1:]) for s in asked if s.startswith("#") and s[1:].isdigit()), None)
    sources = [str(resolve_source(s)) for s in asked]
    region = req.get("region")
    if region:
        if not sources or not m["edit"]:
            raise KitError("region_needs_source", "Marking an area works on one existing image.",
                           "Open an image, mark the area, and say what should change there.")
        try:
            x, y, w, h = (float(v) for v in region)
        except (TypeError, ValueError):
            raise KitError("bad_region", "The marked area could not be read.")
        if not (0 <= x < 1 and 0 <= y < 1 and w >= 0.02 and h >= 0.02 and x + w <= 1.001 and y + h <= 1.001):
            raise KitError("bad_region", "The marked area must sit inside the image.", "Mark it again.")
        region, sources = [round(v, 4) for v in (x, y, w, h)], sources[:1]
    use = req.get("use") or ("edit" if m["edit"] else "start")
    if not sources:
        mode = "new"
    elif use == "edit" and m["edit"]:
        mode = "edit"
    else:
        mode = "start"
        sources = sources[:1]
    if sources:
        default_w, default_h = fit_size(*image_size(sources[0]))
    else:
        default_w, default_h = 1024, 1024
    tight = machine()["tier"] != "full"
    seed = req.get("seed")
    # The page checks these too, but any caller can send them, and 999 steps is most of an hour per image.
    for name, low, high in (("steps", 1, 60), ("width", 256, 2048), ("height", 256, 2048), ("seed", 1, 2**31 - 1)):
        v = req.get(name)
        if v in (None, ""):
            continue
        try:
            ok = low <= int(v) <= high
        except (TypeError, ValueError):
            ok = False
        if not ok:
            raise KitError("bad_option", f"{name.capitalize()} must be a whole number from {low} to {high}.",
                           "Change it under Options, or clear it to let the kit choose.")
    # A rework instruction says what to change; a style sentence on the end reads as a second change.
    style = "" if mode == "edit" else (req.get("style") or "")
    return {
        "prompt": prompt, "style": style, "full_prompt": compose_prompt(prompt, style),
        "model": key, "mode": mode, "sources": sources,
        "strength": float(req.get("strength") or 0.5),
        # Quoted words need more steps on klein: short text came out on 1 of 3 seeds at 4 steps
        # and 3 of 3 at 8 (docs/12-imagegen-eval.md, task X2). Only when no steps were asked for.
        "steps": int(req.get("steps") or (max(m["steps"], 8) if key == "klein" and re.search(r'["“][^"”]+["”]', prompt) else m["steps"])),
        "guidance": req.get("guidance") if req.get("guidance") is not None else m["guidance"],
        "width": int(req.get("width") or default_w), "height": int(req.get("height") or default_h),
        "quant": int(req.get("quant") or (4 if tight else 8)),
        "seed": int(seed) if seed not in (None, "") else random.randrange(1, 2**31),
        "parent": parent, "kind": req.get("kind") or "new", "thread": req.get("thread") or "",
        "region": region or None,               # the marked area as left, top, width, height, each 0 to 1
        "low_ram": tight,
        "server": req.get("server") or "",        # the machine that draws it; empty means this one
        "recipe": req.get("recipe") or "", "asks": req.get("asks") or [],
    }


def command(p, out):
    """The exact mflux command line for a planned render."""
    m = MODELS[p["model"]]
    cmd = [str(BIN / (m["edit"] if p["mode"] == "edit" else m["gen"])), *m["args"],
           "--prompt", p["full_prompt"], "--steps", str(p["steps"]), "--seed", str(p["seed"]),
           "--width", str(p["width"]), "--height", str(p["height"]),
           "--quantize", str(p["quant"]), "--mlx-cache-limit-gb", "4", "--output", str(out)]
    if p["guidance"] is not None:
        cmd += ["--guidance", str(p["guidance"])]
    if p["mode"] == "edit":
        cmd += ["--image-paths", *p["sources"]]
    elif p["mode"] == "start":
        cmd += ["--image-path", p["sources"][0], "--image-strength", str(p["strength"])]
    if p["low_ram"]:
        cmd.append("--low-ram")
    return cmd


def fake_png(path, seed, w=256, h=256):
    """A flat-colour PNG, so tests and screen checks run without a model."""
    rnd = random.Random(seed)
    r, g, b = (rnd.randrange(40, 220) for _ in range(3))
    row = b"\x00" + bytes((r, g, b)) * w
    chunk = lambda tag, data: struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(row * h)) + chunk(b"IEND", b""))
    pathlib.Path(path).write_bytes(png)


def render(p, on_step=lambda step, total: None, should_stop=lambda: False):
    """Draw one image and record it. Returns the history entry.

    Refuses before loading anything when the model is not fully downloaded: a
    half-downloaded model does not fail, it quietly starts a download of many
    gigabytes that looks exactly like a very slow render.
    """
    status = model_status(p["model"])
    if not p.get("server") and not status["ready"] and status.get("cloud"):
        raise KitError("needs_key", f"{status['name']} needs a key from {status['who']}.",
                       f"Get one at {status['key_page']} and add it in the app, or set {CLOUD[status['cloud']]['env']}.")
    if not p.get("server") and not status["ready"]:
        raise KitError("model_missing", f"{status['name']} is not downloaded yet "
                       f"({status['have_gb']} of {status['disk_gb']} GB).",
                       f"Download it in the app, or run: ./imagine download {p['model']}")
    if WORKSPACE != "default" and WORKSPACE not in ws_state()["names"]:
        raise KitError("workspace_gone", "This workspace was deleted by another window or command.",
                       "Restart the app, or switch to another workspace.")
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"img-{int(time.time())}-{p['seed']}.png"
    n = 1
    while out.exists():          # the same seed twice in one second must not overwrite the first picture
        n += 1
        out = OUT / f"img-{int(time.time())}-{p['seed']}-{n}.png"
    started = time.time()
    engine = ENGINES["remote" if p.get("server") else MODELS[p["model"]]["engine"]]
    ok, fix = engine.ready()
    if not ok:
        raise KitError("not_installed", f"{engine.name[0].upper()}{engine.name[1:]} is not installed.", fix)
    if p.get("region"):
        render_region(engine, p, out, on_step, should_stop)
    else:
        engine.run(p, out, on_step, should_stop)
    if should_stop():
        raise KitError("cancelled", "Stopped.")
    if not out.is_file():
        raise KitError("render_failed", "The model finished without making an image.")
    entry = {k: p[k] for k in ("prompt", "style", "full_prompt", "model", "mode", "sources", "strength", "steps",
                               "guidance", "width", "height", "quant", "seed", "parent", "kind", "server",
                               "thread", "region")}
    if p.get("cloud_model"):
        entry["cloud_model"] = p["cloud_model"]         # the exact model the company's service used
    if p.get("recipe"):
        entry.update(recipe=p["recipe"], asks=p.get("asks") or [])
    entry.update(ts=time.strftime("%Y-%m-%dT%H:%M:%S"), output=str(out), secs=round(time.time() - started),
                 star=False)
    entry = add_entry(entry)
    try:
        check_all(entry["id"])
    except Exception as err:                # a fault in a check must never cost the person the picture
        update_entry(entry["id"], checks_skipped=f"The checks failed: {err}")
    entry = get_entry(entry["id"])
    details_path(out).write_text(json.dumps(entry, indent=2) + "\n")
    return entry


AREA_MARGIN = 0.25      # how much of the surroundings the model sees around a marked area, as a share of its size


def area_box(region, width, height):
    """The marked area in pixels, and the larger piece cut out around it: (box, cut), each left, top, right, bottom."""
    x, y, w, h = region
    box = (int(x * width), int(y * height), min(width, int((x + w) * width) + 1), min(height, int((y + h) * height) + 1))
    cut = (max(0, int((x - w * AREA_MARGIN) * width)), max(0, int((y - h * AREA_MARGIN) * height)),
           min(width, int((x + w * (1 + AREA_MARGIN)) * width) + 1),
           min(height, int((y + h * (1 + AREA_MARGIN)) * height) + 1))
    return box, cut


def render_region(engine, p, out, on_step, should_stop):
    """Change only a marked area of an image, and leave every pixel outside its cut-out exactly as it was.

    The piece around the marked area is cut out, the model reworks that piece
    alone, and the result is blended back with a soft edge. The rest of the
    image is never shown to the model, so it cannot drift.
    """
    try:
        from PIL import Image, ImageFilter
    except ImportError:
        raise KitError("needs_pillow", "Changing a marked area needs the kit's own environment.", "Run: ./install.sh")
    base = Image.open(p["sources"][0]).convert("RGB")
    box, cut = area_box(p["region"], *base.size)
    piece = base.crop(cut)
    piece_in, piece_out = OUT / f".piece-in-{p['seed']}.png", OUT / f".piece-out-{p['seed']}.png"
    piece.save(piece_in)
    width, height = fit_size(*piece.size)
    try:
        engine.run(dict(p, sources=[str(piece_in)], width=width, height=height, region=None), piece_out,
                   on_step, should_stop)
        if should_stop() or not piece_out.is_file():
            return
        changed = Image.open(piece_out).convert("RGB").resize(piece.size, Image.LANCZOS)
        mask = Image.new("L", piece.size, 0)
        mask.paste(255, (box[0] - cut[0], box[1] - cut[1], box[2] - cut[0], box[3] - cut[1]))
        soft = max(2, int(min(box[2] - box[0], box[3] - box[1]) * 0.06))
        base.paste(Image.composite(changed, piece, mask.filter(ImageFilter.GaussianBlur(soft))), cut[:2])
        base.save(out)
        p["width"], p["height"] = base.size
    finally:
        for leftover in (piece_in, piece_out):
            leftover.unlink(missing_ok=True)


def check_change(entry_id):
    """Measure what a rework changed against the image it started from. No model is involved.

    Returns the share of pixels that changed overall and, for a marked area,
    the share inside the area and outside its cut-out.
    """
    try:
        from PIL import Image, ImageChops
    except ImportError:
        raise KitError("needs_pillow", "Measuring a change needs the kit's own environment.", "Run: ./install.sh")
    e = get_entry(entry_id)
    if not e.get("sources"):
        raise KitError("nothing_to_compare", "This image was made from a prompt alone, so there is nothing to compare it with.")
    after = Image.open(e["output"]).convert("RGB")
    before = Image.open(e["sources"][0]).convert("RGB").resize(after.size, Image.LANCZOS)
    moved = ImageChops.difference(before, after).convert("L").point(lambda v: 255 if v > 12 else 0)
    share = lambda im: round(100 * im.histogram()[255] / max(1, im.size[0] * im.size[1]), 1)
    report = {"changed_pct": share(moved)}
    if e.get("region"):
        box, cut = area_box(e["region"], *after.size)
        outside = moved.copy()
        outside.paste(0, cut)
        outside_px = after.size[0] * after.size[1] - (cut[2] - cut[0]) * (cut[3] - cut[1])
        report.update(inside_changed_pct=share(moved.crop(box)),
                      outside_changed_pct=round(100 * outside.histogram()[255] / max(1, outside_px), 1))
        report["words"] = (f"{report['inside_changed_pct']}% of the marked area changed. "
                           + ("Nothing outside it changed." if report["outside_changed_pct"] == 0
                              else f"{report['outside_changed_pct']}% of the rest changed too."))
    else:
        report["words"] = f"{report['changed_pct']}% of the image changed from its first source."
    return report


def check_asks(entry_id):
    """Check an image against what its request asked for: how many things, and which words.

    The request is read with plain rules (asks.py) and each part is measured
    (checks.py), with no model, so the answer is the same whichever engine drew
    it. A part that cannot be measured on this picture says so; it is never
    reported as a pass.
    """
    e = get_entry(entry_id)
    try:
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
        import asks
        import checks
    except ImportError as err:
        raise KitError("needs_checks", f"The picture checks cannot load ({err}).", "Run: ./install.sh")
    found = []
    wanted = asks.read(e["prompt"], e.get("mode", "gen"), e.get("region"))
    have = {a["type"] for a in wanted}
    wanted += [dict(a) for a in e.get("asks") or [] if a["type"] not in have]     # a recipe's own checks
    for ask in wanted:
        if ask["type"] == "recolour" and e.get("sources"):
            ask["was"] = checks.main_colour(e["sources"][0], ask["box"])
    unmeasured = [a for a in wanted if a["type"] == "recolour" and not (a.get("was") and a["was"] != a["now"])]
    wanted = [a for a in wanted if a not in unmeasured]
    for a in unmeasured:
        why = (f"It was {a['now']} already." if a.get("was") == a["now"] else
               "Its colour before could not be measured: white, grey and black things have no hue to compare.")
        found.append({"asked": asks.describe(a), "type": "recolour", "pass": None, "detail": {"why": why},
                      "words": f"Asked for {asks.describe(a)}: cannot tell. {why}"})
    parent = next((r for r in read_history(include_deleted=True) if r.get("id") == e.get("parent")), None)
    if e.get("kind") == "refine" and parent and e["prompt"].startswith(parent["prompt"].rstrip(".")):
        # A refine joins the new words onto the old prompt. New quoted words replace the old ones.
        fresh = [a for a in asks.read(e["prompt"][len(parent["prompt"].rstrip(".")):], e.get("mode", "gen"))
                 if a["type"] == "text"]
        if fresh:
            wanted = [a for a in wanted if a["type"] != "text"] + fresh
    for ask in wanted:
        r = checks.run(ask, e["output"], {"sources": e.get("sources", [])})
        r["detail"] = json.loads(json.dumps(r["detail"], default=lambda v: v.item() if hasattr(v, "item") else str(v)))
        found.append({"asked": asks.describe(ask), "type": ask["type"], "pass": r["pass"], "detail": r["detail"],
                      "words": ask_words(asks.describe(ask), ask["type"], r)})
    update_entry(entry_id, checks=[{k: a[k] for k in ("asked", "type", "pass", "words")} for a in found])
    return found


# What to try next when a check fails, from the image eval's runs.
HINTS = {
    "count": "Counts come out right more often when the arrangement is spelled out: \"in one row\", \"in two rows of four\".",
    "text": "Short text comes out right more often than long text; put each line in its own quotes.",
}


def passed(e):
    """True when an image's checks all passed, False when one failed, None when nothing could be decided."""
    found = e.get("checks") or []
    if any(a["pass"] is False for a in found):
        return False
    return True if found and all(a["pass"] for a in found) else None


def tries_summary(results):
    """A closing line for several tries: which passed every check, or what to change in the prompt."""
    checked = [e for e in results if e.get("checks")]
    if not checked:
        return "Nothing in this request could be checked, so no try was stopped early. Look at them yourself." \
            if len(results) > 1 and not any(e.get("checks_skipped") for e in results) else None
    good = [f"#{e['id']}" for e in checked if passed(e)]
    if good:
        return f"Passed every check: {', '.join(good)}."
    failed = sorted({a["type"] for e in checked for a in e["checks"] if a["pass"] is False})
    if not failed:
        return "Could not check any try. " + next(a["words"] for e in checked for a in e["checks"])
    spelled = all(ARRANGED.search(e.get("prompt", "")) for e in checked)    # the count hint would only repeat it
    tips = [HINTS[t] for t in failed if t in HINTS and not (t == "count" and spelled)]
    return " ".join(["None passed every check."] + tips)


def check_all(entry_id):
    """Everything the kit can say about one image without a model, saved on its record.

    Returns {asks, notes, not_checked, change?}. Every door uses this one call:
    a render runs it on what it drew, `check N` and the app's Check run it on
    demand, so a record's checks never depend on which door made it.
    """
    e = get_entry(entry_id)
    report = {"asks": [], "notes": check_notes(entry_id), "not_checked": not_checked(e)}
    skipped = None
    try:
        report["asks"] = check_asks(entry_id)
    except KitError as err:
        skipped = report["skipped"] = f"{err.message} {err.fix}".strip()
    if e.get("sources"):
        report["change"] = check_change(entry_id)
    update_entry(entry_id, checks=[{k: a[k] for k in ("asked", "type", "pass", "words")} for a in report["asks"]],
                 notes=report["notes"], checks_skipped=skipped)
    return report


def judge(entry_id, verdict, why=""):
    """Record a person's verdict on an image: good or bad, and why. Checks measure; this is the judgment."""
    if verdict not in ("good", "bad"):
        raise KitError("bad_usage", "A verdict is good or bad: ./imagine judge N bad \"the hands are wrong\"")
    if "checks" not in get_entry(entry_id):
        try:
            check_all(entry_id)        # so the tally can tell a pass judged bad from an image never checked
        except Exception:
            pass
    return update_entry(entry_id, verdict={"verdict": verdict, "why": " ".join(str(why).split())[:300],
                                           "ts": time.strftime("%Y-%m-%dT%H:%M:%S")})


def verdict_tally():
    """Verdicts per model, and where a person and the checks disagreed: a pass judged bad is what checks miss."""
    out = {}
    for e in read_history():
        v = (e.get("verdict") or {}).get("verdict")
        if not v:
            continue
        row = out.setdefault(e["model"], {"good": 0, "bad": 0, "passed_but_bad": [], "failed_but_good": []})
        row[v] += 1
        if "checks" not in e:
            row.setdefault("never_checked", []).append(e["id"])
        if v == "bad" and passed(e):
            row["passed_but_bad"].append(e["id"])
        if v == "good" and passed(e) is False:
            row["failed_but_good"].append(e["id"])
    return out


ARRANGED = re.compile(r"\b(row|rows|line|lines|column|columns|grid|circle|ring)\b", re.I)


def fix_request(entry_id):
    """The request for another go at an image whose checks failed, changed where the eval found a change helps.

    Every failed check gets a new seed. A failed count with no arrangement in the
    prompt also gets "Arranged in one row, evenly spaced.", which the eval found
    makes counts come out right more often. Refuses when nothing failed.
    """
    e = get_entry(entry_id)
    if not e.get("checks") and not e.get("checks_skipped"):
        e = dict(e, checks=[{k: a[k] for k in ("asked", "type", "pass", "words")} for a in check_asks(entry_id)])
    verdict = passed(e)
    if verdict is True:
        raise KitError("nothing_to_fix", f"Every check on #{entry_id} passed.", "Look at it yourself; checks do not see how it looks.")
    if verdict is None:
        raise KitError("nothing_to_fix", f"No check on #{entry_id} failed, so there is nothing to fix.",
                       f"For another roll of the dice: ./imagine again {entry_id}")
    req = follow_up("again", entry_id)
    failed = {a["type"] for a in e["checks"] if a["pass"] is False}
    if "count" in failed and not ARRANGED.search(req["prompt"]):
        req["prompt"] = f"{req['prompt'].rstrip().rstrip('.')}. Arranged in one row, evenly spaced."
    req["kind"] = "fix"
    return req


def check_notes(entry_id):
    """Things worth a look that are not pass or fail: for now, an added part whose detail stands out.

    A note never decides whether a try passed. It is given only for an edit
    with a marked area: there the change is known to sit inside the box, while
    a whole-image edit is redrawn so widely that the largest change is often
    not the added thing. A removal is not an addition, so it gets no note.
    """
    e = get_entry(entry_id)
    if e.get("mode") != "edit" or not e.get("sources") or not e.get("region"):
        return []
    if re.search(r"\b(remove|erase|delete|get rid of|take out|take away)\b", e["prompt"], re.I):
        return []
    try:
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
        import checks
        from PIL import Image, ImageChops
    except ImportError:
        return []
    after = Image.open(e["output"]).convert("RGB").resize((256, 256))
    def distance(src):
        hist = ImageChops.difference(Image.open(src).convert("RGB").resize((256, 256)), after).convert("L").histogram()
        return sum(level * n for level, n in enumerate(hist))
    scene = min(e["sources"], key=distance)
    note = checks.added_note(e["output"], scene, e["region"])
    return [note] if note else []


def not_checked(e):
    """What the checks did not look at, so a pass is not read as "it looks right"."""
    text = f"{e.get('prompt', '')} {e.get('style') or ''}".lower()
    out = ["how it looks"]
    if re.search(r"\b(face|faces|person|people|man|men|woman|women|child|children|girl|girls|boy|boys|baby|"
                 r"kid|kids|crowd|lady|guy|selfie|portrait|smile|him|her)\b", text):
        out.append("faces")
    if re.search(r"\b(hand|hands|finger|fingers|digit|digits)\b(?!-)", text):
        counted = any(c.get("type") == "digits" and c.get("pass") is not None for c in e.get("checks") or [])
        out.append("how the hands look" if counted else "hands")
    if e.get("style") or re.search(r"\b(watercolou?r|anime|illustration|cinematic|3d|oil painting|sketch)\b", text):
        out.append("the style")
    return out


def ask_words(asked, kind, r):
    """One line a person can act on, for one checked part of a request."""
    d = r["detail"]
    if r["pass"] is None:
        return f"Asked for {asked}: cannot tell. {d.get('why', '')}".strip()
    if kind == "count":
        got = d.get("counted")
        return f"Asked for {asked}: counted {got}." + ("" if r["pass"] else f" Not {d['want']}.")
    if kind == "text":
        if r["pass"]:
            return f"Asked for {asked}: read exactly that."
        read = " ".join(d.get("read", "").split())
        return f"Asked for {asked}: read \"{read}\"." if read else f"Asked for {asked}: no text could be read."
    if kind == "digits":
        return f"Asked for {asked}: a vision model (SAM 3) counted {d.get('counted')}." + ("" if r["pass"] else f" Not {d['want']}.")
    if kind == "layout" and not r["pass"] and d.get("problems"):
        return f"Asked for {asked}: no. {'; '.join(d['problems'])}."
    return f"Asked for {asked}: {'yes' if r['pass'] else 'no'}."


def details_path(image):
    """The file beside an image that holds its full record, so the picture can travel with its recipe."""
    return pathlib.Path(image).with_suffix(".metadata.json")


def stop_process(proc):
    """Ask a running engine or download to stop, along with anything it started."""
    try:
        if hasattr(os, "killpg"):
            os.killpg(proc.pid, signal.SIGTERM)
        else:                                   # Windows has no process groups of this kind
            proc.terminate()
    except OSError:
        pass


# Engines: each one knows how to draw a planned image with one kind of model.
# An engine has a `name` for messages, `ready()` returning (True, "") or
# (False, how to fix it), and `run(p, out, on_step, should_stop)`, which writes
# the image to `out` or raises a KitError.

def run_engine_process(cmd, p, out, on_step, should_stop):
    """Run an engine's program for one image, passing its `step/total` lines on as progress.

    Every local engine draws in a separate program, so a crash or a stop takes
    that program down and leaves the kit running.
    """
    tail = []
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, start_new_session=True)
    buf = b""
    while True:
        chunk = proc.stderr.read1(4096)
        if not chunk:
            break
        if should_stop():
            stop_process(proc)
        buf += chunk
        *lines, buf = re.split(rb"[\r\n]", buf)
        for raw in lines:
            line = raw.decode("utf-8", "replace").strip()
            if not line:
                continue
            tail = (tail + [line])[-20:]
            hit = re.search(r"(\d+)/(\d+)", line)
            if hit and int(hit.group(2)) == p["steps"]:
                on_step(int(hit.group(1)), int(hit.group(2)))
    code = proc.wait()
    if should_stop():
        raise KitError("cancelled", "Stopped.")
    if code != 0 or not pathlib.Path(out).is_file():
        killed = code in (-9, -15, 137, 143)
        raise KitError("render_failed",
                       "The model was stopped before it finished, most likely for memory."
                       if killed else "The model failed before it finished.",
                       "Close other large apps and try again, or pick a smaller size."
                       if killed else (tail[-1] if tail else ""))


class MfluxEngine:
    """Draws on an Apple Silicon Mac, with the models held on this machine."""

    name = "the image engine (mflux)"

    def ready(self):
        if machine()["chip"] != "apple":
            return False, "This engine runs only on a Mac with an M-series chip. Pick a model that runs elsewhere."
        if not (BIN / "mflux-generate-flux2").exists():
            return False, "Run: ./install.sh"
        return True, ""

    def run(self, p, out, on_step, should_stop):
        cmd = command(p, out)
        grant = memory_grant(pathlib.Path(cmd[0]).name, p["seed"], MODELS[p["model"]]["grant_gb"])
        try:
            run_engine_process(cmd, p, out, on_step, should_stop)
        finally:
            if grant:
                subprocess.run(["zrecover", "revoke", grant], capture_output=True)


def hf_snapshot(repo):
    """The folder holding a downloaded model's files, or None when it is not downloaded."""
    cache = hf_cache(repo)
    try:
        return cache / "snapshots" / (cache / "refs" / "main").read_text().strip()
    except OSError:
        return None


class HiDreamEngine:
    """Draws with HiDream-O1 on an Apple Silicon Mac, from its own small environment.

    It runs the generator script that ships inside the model's download, so the
    kit holds none of the model's code. The environment is separate from the
    main one because the libraries it needs pin a different version of MLX.
    """

    name = "the HiDream engine"
    python = HOME / ".venv-hidream" / "bin" / "python"

    def ready(self):
        if machine()["chip"] != "apple":
            return False, "HiDream runs only on a Mac with an M-series chip. Pick another model."
        if not self.python.exists():
            return False, "Run: ./install.sh --hidream"
        return True, ""

    def command(self, p, out, snap):
        """The exact command for one image. The seed comes last, so the memory guard can match it."""
        return [str(self.python), str(snap / "scripts" / "hidream_o1" / "generate_hidream_o1_mlx.py"),
                "--model-path", str(snap), "--prompt", p["full_prompt"], "--output", str(out),
                "--width", str(p["width"]), "--height", str(p["height"]),
                "--num-inference-steps", str(p["steps"]), "--seed", str(p["seed"])]

    def run(self, p, out, on_step, should_stop):
        snap = hf_snapshot(MODELS[p["model"]]["repo"])
        if not snap or not (snap / "scripts" / "hidream_o1" / "generate_hidream_o1_mlx.py").is_file():
            raise KitError("model_missing", "HiDream-O1 is not downloaded yet.", "Run: ./imagine download hidream")
        grant = memory_grant("generate_hidream_o1_mlx.py", p["seed"], MODELS[p["model"]]["grant_gb"])
        try:
            run_engine_process(self.command(p, out, snap), p, out, on_step, should_stop)
        finally:
            if grant:
                subprocess.run(["zrecover", "revoke", grant], capture_output=True)
        try:
            from PIL import Image
            p["width"], p["height"] = Image.open(out).size        # the size it snapped to, not the size asked for
        except (ImportError, OSError):
            pass


def card_plan(gpu_gb, sources):
    """How to load the model on an NVIDIA card of this size: (bits, longest side of a source image).

    Returns None when the card is too small. The numbers come from runs on a
    16 GB card: at full precision a rework did not fit at any source size; in
    4-bit, one source fit at 768 and two fit at 512.
    """
    if gpu_gb >= 20:
        return 16, 1024
    if gpu_gb >= 12:
        return 4, (768 if sources <= 1 else 512)
    return None


class DiffusersEngine:
    """Draws on a Linux or Windows computer with an NVIDIA graphics card."""

    name = "the image engine (diffusers)"

    def ready(self):
        here = machine()
        if here["chip"] == "apple":
            return False, "On a Mac the kit uses its Mac engine instead."
        if card_plan(here["gpu_gb"], 0) is None:
            return False, ("This engine needs an NVIDIA graphics card with 12 GB of memory or more"
                           + (f"; this one has {here['gpu_gb']} GB." if here["gpu_gb"] else ", and none was found.")
                           + " Use another machine that can draw: pick it under Runs on, beside the main button (in a terminal: ./imagine servers).")
        if not any((BIN.parent / "lib").glob("python*/site-packages/diffusers")):
            return False, "Run: ./install.sh"
        return True, ""

    def run(self, p, out, on_step, should_stop):
        bits, ref_side = card_plan(machine()["gpu_gb"], len(p["sources"]))
        job = {"repo": MODELS[p["model"]]["repo"], "prompt": p["full_prompt"], "steps": p["steps"], "seed": p["seed"],
               "width": p["width"], "height": p["height"], "guidance": p["guidance"], "sources": p["sources"],
               "bits": bits, "ref_side": ref_side, "out": str(out)}
        p["quant"] = bits
        run_engine_process([str(BIN / "python"), str(HOME / "engine_diffusers.py"), json.dumps(job)],
                           p, out, on_step, should_stop)


class FakeEngine:
    """Stands in for a real engine in the tests and screen checks: it draws a flat PNG and loads no model."""

    name = "the stand-in engine"

    def ready(self):
        if Settings.fake_no_engine:         # lets the screen check show a computer that cannot draw by itself
            return False, ("This engine needs an NVIDIA graphics card with 12 GB of memory or more; this one has 8 GB. "
                           "Use another machine that can draw: pick it under Runs on, beside the main button (in a terminal: ./imagine servers).")
        return True, ""

    def run(self, p, out, on_step, should_stop):
        for step in range(1, p["steps"] + 1):
            if should_stop():
                raise KitError("cancelled", "Stopped.")
            time.sleep(Settings.fake_step_s)
            on_step(step, p["steps"])
        if Settings.fake_fail:
            raise KitError("render_failed", "The model failed before it finished.", "A test asked for this failure.")
        fake_png(out, p["seed"])


# Other machines: a render can be sent to a computer that offers its image models
# with `lm net serve`. The two files below are shared with lm net, so a machine
# set up there is already known here, and the kit can also set itself up alone.

def _read_json(path, default):
    try:
        return json.loads(pathlib.Path(path).read_text())
    except (OSError, ValueError):
        return default


def _write_private(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def net_identity():
    """This computer's name and private key, as other machines know it. Made on first use."""
    path = Settings.net / "identity.json"
    me = _read_json(path, None)
    if not me or not me.get("secret"):
        me = {"name": platform.node().split(".")[0] or "computer", "secret": os.urandom(24).hex()}
        _write_private(path, me)
    return me


def net_servers():
    """The machines this computer knows that can draw images for it."""
    return [s for s in _read_json(Settings.net / "servers.json", []) if "imagine" in s.get("services", [])]


def net_call(url, path, body=None, timeout=930):
    """Ask another machine for something as this computer. Raises a KitError in that machine's own words."""
    me = net_identity()
    req = urllib.request.Request(url.rstrip("/") + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + me["secret"], "X-LM-Device": me["name"],
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as err:
        try:
            got = json.load(err)
        except ValueError:
            got = {}
        raise KitError(got.get("code", "refused"), got.get("plain", "The other machine refused the request."))
    except (OSError, ValueError):
        raise KitError("unreachable", "The other machine did not answer.",
                       "It may be asleep, switched off, or not offering its models right now.")


def add_server(name, address):
    """Remember another machine, after it answers. Tells it this computer exists, which is how approval is asked for."""
    url = address if "://" in address else "http://" + address
    if url.count(":") < 2:
        url += ":5119"
    hello = net_call(url, "/v1/hello", timeout=8)
    path = Settings.net / "servers.json"
    rows = [s for s in _read_json(path, []) if s["name"].lower() != name.lower()]
    rows.append({"name": name, "url": url, "host": hello.get("host", ""), "services": hello.get("services", []),
                 "added": time.strftime("%Y-%m-%dT%H:%M:%S")})
    _write_private(path, rows)
    return hello


class RemoteEngine:
    """Draws on another machine: sends the request and the source images, and saves the picture that comes back."""

    name = "the other machine"

    def ready(self):
        return True, ""

    def run(self, p, out, on_step, should_stop):
        server = next((s for s in net_servers() if s["name"] == p["server"]), None)
        if server is None:
            raise KitError("no_such_server", f"This computer does not know a machine called {p['server']}.",
                           "Add it with: ./imagine server add NAME ADDRESS")
        pack = lambda path: {"name": pathlib.Path(path).name,
                             "image": base64.b64encode(pathlib.Path(path).read_bytes()).decode()}
        request = {k: p[k] for k in ("prompt", "style", "model", "strength", "steps", "seed", "width", "height")}
        request["use"] = "start" if p["mode"] == "start" else "edit"
        got = net_call(server["url"], "/v1/imagine/render", {"request": request, "sources": [pack(s) for s in p["sources"]]})
        pathlib.Path(out).write_bytes(base64.b64decode(got["image"]))
        p.update({k: v for k, v in (got.get("record") or {}).items() if k in ("steps", "guidance", "quant")})


def cloud_call(provider, url, body=None, headers=None, timeout=300):
    """One request to a company's service. Raises a KitError carrying that company's own explanation."""
    who = CLOUD[provider]["who"]
    req = urllib.request.Request(url, data=body, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as err:
        try:
            said = (json.load(err).get("error") or {}).get("message", "")
        except (ValueError, AttributeError):
            said = ""
        if err.code in (401, 403):
            raise KitError("bad_key", f"{who} did not accept the key.", said or "Make a new key, then paste it under Change key in the model picker.")
        raise KitError("cloud_failed", f"{who} could not make this image.", said or f"It answered with error {err.code}.")
    except (OSError, ValueError):
        raise KitError("unreachable", f"{who} could not be reached.", "Check the internet connection and try again.")


_picked = {}


def cloud_model(provider, listed):
    """The image model to ask for: the one named in the environment, else the newest the service lists."""
    named = Settings.env.get(CLOUD[provider]["pick"], "").strip()
    if named:
        return named
    if provider not in _picked:
        names = sorted(n for n in listed() if "image" in n and "embed" not in n)
        if not names:
            raise KitError("cloud_failed", f"{CLOUD[provider]['who']} lists no image model for this key.")
        # Prefer a settled model over a preview, then the highest name, which is the newest version.
        _picked[provider] = sorted(names, key=lambda n: ("preview" not in n, n))[-1]
    return _picked[provider]


def image_part(path):
    kind = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}.get(pathlib.Path(path).suffix.lower(),
                                                                                    "image/png")
    return kind, pathlib.Path(path).read_bytes()


def save_picture(data, out):
    """Write the picture a service sent back as a PNG, whatever format it arrived in."""
    if data.startswith(b"\x89PNG"):
        pathlib.Path(out).write_bytes(data)
        return
    tmp = pathlib.Path(out).with_suffix(".tmp")
    tmp.write_bytes(data)
    to_png(tmp, out)
    tmp.unlink(missing_ok=True)


class GeminiEngine:
    """Draws with Google's image model. The prompt and any source images are sent to Google."""

    name = "Google's image model"
    base = "https://generativelanguage.googleapis.com/v1beta"

    def ready(self):
        return True, ""

    def request(self, p):
        parts = [{"text": p["full_prompt"]}]
        for src in p["sources"]:
            kind, data = image_part(src)
            parts.append({"inline_data": {"mime_type": kind, "data": base64.b64encode(data).decode()}})
        return {"contents": [{"parts": parts}], "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]}}

    def run(self, p, out, on_step, should_stop):
        key = api_key("gemini")
        head = {"x-goog-api-key": key, "Content-Type": "application/json"}
        model = cloud_model("gemini", lambda: [m["name"].split("/")[-1] for m in cloud_call(
            "gemini", f"{self.base}/models?pageSize=200", headers=head).get("models", [])
            if "generateContent" in m.get("supportedGenerationMethods", [])])
        got = cloud_call("gemini", f"{self.base}/models/{model}:generateContent",
                         json.dumps(self.request(p)).encode(), head)
        for part in (got.get("candidates") or [{}])[0].get("content", {}).get("parts", []):
            blob = part.get("inlineData") or part.get("inline_data")
            if blob and blob.get("data"):
                save_picture(base64.b64decode(blob["data"]), out)
                p["width"], p["height"] = image_size(out)
                p["cloud_model"] = model
                return
        raise KitError("cloud_failed", "Google answered without a picture.",
                       "It may have declined the request. Try different words.")


class OpenAIEngine:
    """Draws with OpenAI's image model. The prompt and any source images are sent to OpenAI."""

    name = "OpenAI's image model"
    base = "https://api.openai.com/v1"

    def ready(self):
        return True, ""

    def size(self, p):
        if p["width"] > p["height"] * 1.15:
            return "1536x1024"
        return "1024x1536" if p["height"] > p["width"] * 1.15 else "1024x1024"

    def form(self, fields, files):
        """A multipart form body: text fields, then each source image as an `image[]` part."""
        edge = "kit" + os.urandom(12).hex()
        body = b""
        for name, value in fields.items():
            body += f'--{edge}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        for path in files:
            kind, data = image_part(path)
            body += (f'--{edge}\r\nContent-Disposition: form-data; name="image[]"; '
                     f'filename="{pathlib.Path(path).name}"\r\nContent-Type: {kind}\r\n\r\n').encode() + data + b"\r\n"
        return body + f"--{edge}--\r\n".encode(), f"multipart/form-data; boundary={edge}"

    def run(self, p, out, on_step, should_stop):
        auth = {"Authorization": "Bearer " + api_key("openai")}
        model = cloud_model("openai", lambda: [m["id"] for m in cloud_call(
            "openai", f"{self.base}/models", headers=auth).get("data", []) if m["id"].startswith("gpt-image")])
        fields = {"model": model, "prompt": p["full_prompt"], "size": self.size(p)}
        if p["sources"]:
            body, kind = self.form(fields, p["sources"])
            got = cloud_call("openai", f"{self.base}/images/edits", body, dict(auth, **{"Content-Type": kind}))
        else:
            got = cloud_call("openai", f"{self.base}/images/generations", json.dumps(fields).encode(),
                             dict(auth, **{"Content-Type": "application/json"}))
        blob = (got.get("data") or [{}])[0].get("b64_json")
        if not blob:
            raise KitError("cloud_failed", "OpenAI answered without a picture.")
        save_picture(base64.b64decode(blob), out)
        p["width"], p["height"] = image_size(out)
        p["cloud_model"] = model


ENGINES = {"mflux": MfluxEngine(), "diffusers": DiffusersEngine(), "hidream": HiDreamEngine(), "fake": FakeEngine(),
           "remote": RemoteEngine(),
           "gemini": GeminiEngine(), "openai": OpenAIEngine()}
if platform.system() != "Darwin":
    MODELS["klein"]["engine"] = "diffusers"         # off a Mac, the one model the second engine can draw with
if FAKE:
    for _model in MODELS.values():
        _model["engine"] = "fake"


def memory_grant(program, seed, gb):
    """On a Mac that runs the zrecover memory guard, ask it for room for this one render."""
    if not shutil.which("zrecover"):
        return ""
    try:
        r = subprocess.run(["zrecover", "allow", "--match", f"{program} .*--seed {seed}( |$)", "--gb", str(gb),
                            "--for", "45m", "--note", "imagine-kit render", "--json"],
                           capture_output=True, text=True, timeout=10)
        return str(json.loads(r.stdout).get("id", ""))
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""


def download(key, on_step=lambda step, total: None, should_stop=lambda: False):
    """Fetch a model's files. Safe to stop and run again: it resumes."""
    m = MODELS[key]
    if FAKE:
        for step in range(1, 6):
            if should_stop():
                raise KitError("cancelled", "Stopped. Run it again to resume.")
            time.sleep(Settings.fake_step_s)
            on_step(step * m["disk_gb"] // 5, m["disk_gb"])
        return
    hf = BIN / "hf"
    if not hf.exists():
        raise KitError("not_installed", "The downloader is not installed.", "Run: ./install.sh")
    cmd = [str(hf), "download", m["repo"]]
    for pattern in m["include"]:        # one flag per pattern, or the extras are read as file names
        cmd += ["--include", pattern]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, start_new_session=True)
    cache = hf_cache(m["repo"])
    while proc.poll() is None:
        if should_stop():
            stop_process(proc)
            proc.wait()
            raise KitError("cancelled", "Stopped. Run it again to resume.")
        on_step(round(dir_gb(cache), 1) if cache.is_dir() else 0, m["disk_gb"])
        time.sleep(2)
    if proc.returncode != 0:
        err = proc.stderr.read().decode("utf-8", "replace").strip().splitlines()
        raise KitError("download_failed", f"The download of {m['name']} stopped.",
                       (err[-1] if err else "") + " Run it again to resume.")


def recipe_dirs():
    """Where recipes live: the ones shipped with the kit, then the ones saved on this computer."""
    return [HOME / "recipes", ROOT / "recipes"]


def recipes():
    """Every recipe by name. A saved recipe never replaces a shipped one of the same name."""
    found = {}
    for d in recipe_dirs():
        for f in sorted(d.glob("*.json")) if d.is_dir() else []:
            try:
                r = json.loads(f.read_text())
            except ValueError:
                continue
            found.setdefault(r.get("name") or f.stem, dict(r, saved=d != HOME / "recipes"))
    return found


def recipe_request(name, slots, sources=(), region=None):
    """A request from a recipe with its slots filled. Says which slot or input is missing, by name."""
    r = recipes().get(name)
    if not r:
        raise KitError("no_such_recipe", f"There is no recipe called {name}.", "Run: ./imagine recipe")
    missing = [k for k in r.get("slots", {}) if not str(slots.get(k, "")).strip()]
    if missing:
        raise KitError("recipe_slot", f"The {name} recipe still needs a value for {', '.join(missing)}.",
                       "; ".join(f"{k}: {r['slots'][k]}" for k in missing))
    needs = r.get("needs", [])
    if "source" in needs and not sources:
        raise KitError("recipe_source", f"The {name} recipe works on a photo.", "Add --from PHOTO.")
    if "area" in needs and not region:
        raise KitError("recipe_area", f"The {name} recipe needs the area around the thing.",
                       "Add --area X,Y,W,H (shares of the image, 0 to 1). Only then can the kit check it.")
    req = {k: r[k] for k in ("model", "style", "steps", "width", "height", "guidance", "use", "strength")
           if r.get(k) is not None and r.get(k) != ""}
    if sources and req.get("use") != "start":
        req.pop("width", None), req.pop("height", None)        # an edit follows its source's size
    filled = {k: " ".join(str(v).split()) for k, v in slots.items()}
    req.update(prompt=r["prompt"].format(**filled), sources=list(sources), recipe=name,
               asks=[recipe_ask(name, a, filled) for a in r.get("asks", [])])
    if region:
        req["region"] = region
    return req


def recipe_ask(name, ask, filled):
    """A recipe's own check with its blanks filled in, so a count is checked even when the words alone
    would not be read as one ("twenty-one", "cat"). A blank that cannot be checked is refused by name."""
    sys.path.insert(0, str(HOME))
    import asks
    out = {k: v.format(**filled) if isinstance(v, str) else v for k, v in ask.items()}
    if out["type"] == "count" and isinstance(out.get("n"), str):
        word = out["n"].strip().lower()
        n = asks.NUMBERS.get(word, int(word) if word.isdigit() else None)
        if not n or not 1 <= n <= 20:
            raise KitError("recipe_slot", f"The {name} recipe counts from 1 to 20, written as a word or a number.",
                           "For example: n=five or n=5")
        out["n"] = n
    if out["type"] == "count" and out.get("color") is not None:
        colour = asks.COLOURS.get(str(out["color"]).strip().lower())
        if not colour or colour in ("white", "gray"):
            raise KitError("recipe_slot", f"The {name} recipe cannot count {out['color']} things on white.",
                           "Use red, orange, yellow, green, cyan, blue, purple, pink or black.")
        out["color"] = colour
    return out


def tries_arg(text):
    """Read a --tries value: a whole number from 1 to 8, or a usage error a person can act on."""
    if not str(text or "").isdigit() or not 1 <= int(text) <= 8:
        raise KitError("bad_usage", "--tries wants a number from 1 to 8.")
    return int(text)


def save_recipe(entry_id, name):
    """Keep an image's request as a recipe, to draw again by name. Saved for every workspace on this computer."""
    name = re.sub(r"[^a-z0-9-]+", "-", str(name).lower()).strip("-")
    if not name:
        raise KitError("bad_usage", "Give the recipe a name: ./imagine recipe save N poster")
    have = recipes().get(name)
    if have and not have["saved"]:
        raise KitError("recipe_exists", f"{name} is a built-in recipe.", "Pick another name.")
    e = get_entry(entry_id)
    r = {"name": name, "what": f"Saved from #{entry_id}.", "prompt": e["prompt"].replace("{", "{{").replace("}", "}}"),
         "slots": {}, "asks": e.get("asks") or [], "model": e["model"], "style": e.get("style") or "",
         "steps": e["steps"], "width": e.get("width"), "height": e.get("height"), "guidance": e.get("guidance")}
    if e.get("mode") == "start":
        r.update(use="start", strength=e.get("strength"))
    if e.get("sources"):
        r["needs"] = ["source"] + (["area"] if e.get("region") else [])
    (ROOT / "recipes").mkdir(parents=True, exist_ok=True)
    (ROOT / "recipes" / f"{name}.json").write_text(json.dumps(r, indent=2) + "\n")
    return r


def follow_up(kind, entry_id, change=""):
    """Build the request for a second try at a past image.

    again   the same request with a new roll of the dice
    refine  the same starting point, with the prompt changed
    rework  the past image itself becomes the source, and `change` says what to do to it
    """
    e = get_entry(entry_id)
    base = {k: e.get(k) for k in ("prompt", "style", "model", "sources", "strength", "steps", "guidance",
                                  "width", "height", "quant", "server", "recipe", "asks")}
    base.update(parent=entry_id, kind=kind, use="edit" if e["mode"] == "edit" else "start", region=e.get("region"))
    if e.get("example") and not model_status(base["model"])["ready"]:
        base["model"] = default_model()       # an example was drawn with klein; use what this computer has
        base.update(steps=None, guidance=None, quant=None)      # the new model's own defaults
    if e.get("region"):
        base.update(width=None, height=None)        # an area edit keeps its source's size, whatever that is
    if kind == "again":
        return base
    if not change.strip():
        raise KitError("empty_prompt", "Say what to change.")
    if kind == "refine":
        base.update(seed=e["seed"], prompt=f"{e['prompt'].rstrip('.')}. {change.strip()}")
        return base
    if kind == "rework":
        model = base["model"] if MODELS[base["model"]]["edit"] else "klein"
        base.update(model=model, sources=[f"#{entry_id}"], use="edit", prompt=change.strip(), style="",
                    steps=None, guidance=None, width=None, height=None, region=None, recipe="", asks=[])
        return base
    raise KitError("bad_request", f"Unknown follow-up: {kind}")


# The app server: one page, a few JSON calls, one job at a time.

class Queue:
    """The line of work waiting to be done. The kit draws one image at a time, and the rest wait their turn.

    A job is a dict the page reads: `state` is queued, running, done, failed or
    stopped. `add` returns straight away; one background thread works down the line.
    """

    LIMIT = 12          # more than this waiting is almost always a slip, and each one holds a model for a while

    def __init__(self):
        self.lock = threading.Lock()
        self.jobs = []
        self.work = {}              # job id -> (the work to do, its stop signal)
        self.count = 0
        self.runner = None

    def add(self, kind, label, work, where="", thread=""):
        """Put work in the line. `thread` is the thread its image will join, when that is already known."""
        with self.lock:
            if sum(j["state"] in ("queued", "running") for j in self.jobs) >= self.LIMIT:
                raise KitError("queue_full", f"{self.LIMIT} things are already waiting.",
                               "Let some finish, or stop a few, then ask again.")
            self.count += 1
            job = {"id": self.count, "kind": kind, "label": label, "state": "queued", "step": 0, "total": 0,
                   "added": time.time(), "started": None, "entry": None, "error": None, "where": where,
                   "thread": thread}
            self.jobs.append(job)
            self.work[job["id"]] = (work, threading.Event())
            if self.runner is None or not self.runner.is_alive():
                self.runner = threading.Thread(target=self._run, daemon=True)
                self.runner.start()
        return job

    def _run(self):
        while True:
            with self.lock:
                job = next((j for j in self.jobs if j["state"] == "queued"), None)
                if job is None:
                    return
                job["state"], job["started"] = "running", time.time()
                work, stop = self.work[job["id"]]

            def on_step(step, total, job=job):
                job["step"], job["total"] = step, total

            try:
                result = work(on_step, stop.is_set)
                job["entry"] = result.get("id") if isinstance(result, dict) else None
                job["state"] = "done"
            except KitError as err:
                job["state"] = "stopped" if err.code == "cancelled" else "failed"
                job["error"] = err.as_dict()
            except Exception as err:                      # a bug must reach the screen, not vanish in a thread
                job["state"], job["error"] = "failed", KitError(
                    "internal", "Something went wrong inside the kit.",
                    f"Try again. If it keeps happening, report this detail: {type(err).__name__}: {err}").as_dict()
            job["ended"] = time.time()
            self.work.pop(job["id"], None)

    def stop(self, job_id=None):
        """Stop one job, or the running one when no id is given. A waiting job simply leaves the line."""
        with self.lock:
            for job in self.jobs:
                if job["state"] == "queued" and job["id"] == job_id:
                    job["state"], job["ended"] = "stopped", time.time()
                    job["error"] = KitError("cancelled", "Taken out of the line.").as_dict()
                    self.work.pop(job["id"], None)
                elif job["state"] == "running" and job_id in (None, job["id"]):
                    self.work[job["id"]][1].set()

    def stop_thread(self, thread):
        """Stop everything still headed for one thread, so a deleted thread is not brought back by a late image."""
        with self.lock:
            ids = [j["id"] for j in self.jobs if j["state"] in ("queued", "running") and j.get("thread") == thread]
        for job_id in ids:
            self.stop(job_id)

    def view(self):
        """What the page shows: everything waiting or running, and the last few that ended."""
        with self.lock:
            live = [j for j in self.jobs if j["state"] in ("queued", "running")]
            ended = [j for j in self.jobs if j["state"] not in ("queued", "running")][-6:]
            self.jobs = ended + live
            now = time.time()
            return [dict(j, elapsed=round((j.get("ended") or now) - j["started"]) if j["started"] else 0)
                    for j in self.jobs]


QUEUE = Queue()


def app_state():
    jobs = QUEUE.view()
    # `job` is the newest piece of work, kept for anything that only follows one at a time.
    job = dict(jobs[-1], state="running" if jobs[-1]["state"] == "queued" else jobs[-1]["state"]) if jobs else None
    history = read_history()
    for row in history:
        row["url"] = "/img/" + pathlib.Path(row["output"]).name
        row["source_urls"] = [("/img/" if pathlib.Path(s).parent == OUT else "/src/") + pathlib.Path(s).name
                              for s in row.get("sources", [])]
    return {"ok": True, "version": VERSION, "models": [model_status(k) for k in MODELS],
            "default_model": default_model(), "styles": list(STYLES), "ram_gb": ram_gb(),
            "installed": any(ENGINES[m["engine"]].ready()[0] for m in MODELS.values() if not m.get("cloud")),
            "machine": machine(),
            "servers": [{"name": s["name"], "host": s.get("host", "")} for s in net_servers()],
            "history": history[::-1], "job": job, "jobs": jobs, "thread_names": thread_names(),
            "workspace": {"slug": WORKSPACE, "name": ws_state()["names"].get(WORKSPACE, WORKSPACE)},
            "workspaces": ws_list(),
            "library": [{"ref": f.name, "url": "/src/" + f.name} for f in sorted(
                (f for f in SRC.glob("*") if f.suffix.lower() in (".png", ".jpg")),
                key=lambda f: f.stat().st_mtime, reverse=True)[:40]] if SRC.is_dir() else []}


@functools.lru_cache(maxsize=512)
def small_picture(path, changed):
    """An image shrunk for a thumbnail, kept in memory and never on disk, so deleting an image leaves nothing behind.
    None when it cannot be made. `changed` is the file's time, so a file written again is shrunk again."""
    try:
        from PIL import Image, ImageOps
        with Image.open(path) as im:
            im.draft("RGB", (640, 640))
            im = ImageOps.exif_transpose(im)
            im.thumbnail((320, 320))
            out = io.BytesIO()
            im.save(out, "WEBP", quality=82)
        return out.getvalue()
    except (ImportError, OSError, ValueError):
        return None


class Server(ThreadingHTTPServer):
    """A page opens with a picture for every thread at once; the usual line of five drops some of them."""
    request_queue_size = 128


class Handler(BaseHTTPRequestHandler):
    server_version = "ImagineKit/" + VERSION

    def log_message(self, *args):
        pass

    def send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "max-age=3600" if ctype.startswith("image/") else "no-store")
        self.end_headers()
        self.wfile.write(data)

    def send_file(self, folder, name, small=False):
        path = folder / pathlib.Path(name).name      # the last part only, so a request cannot leave the folder
        if not path.is_file():
            return self.send(404, {"ok": False, "code": "not_found", "message": "No such file."})
        if small and (picture := small_picture(path, path.stat().st_mtime_ns)):
            return self.send(200, picture, "image/webp")
        ctype = {".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}
        self.send(200, path.read_bytes(), ctype.get(path.suffix.lower(), "application/octet-stream"))

    def do_GET(self):
        path, _, asked = self.path.partition("?")
        if path in ("/", "/index.html"):
            return self.send(200, (HOME / "app.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/api/state":
            return self.send(200, app_state())
        if FAKE and path == "/__frame":      # the screen check's fixed-width frame; never served in real use
            return self.send(200, (HOME / "tests" / "frame.html").read_bytes(), "text/html; charset=utf-8")
        if path.startswith("/img/"):
            return self.send_file(OUT, path[5:], asked == "small")
        if path.startswith("/src/"):
            return self.send_file(SRC, path[5:], asked == "small")
        self.send(404, {"ok": False, "code": "not_found", "message": "No such page."})

    def do_POST(self):
        # Only this Mac's own browser page may ask for work.
        host = self.headers.get("Host", "").split(":")[0]
        if host not in ("127.0.0.1", "localhost"):
            return self.send(403, {"ok": False, "code": "forbidden", "message": "Local requests only."})
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        path = self.path.split("?")[0]
        try:
            if path == "/api/upload":
                saved = save_source(raw, urllib.request.unquote(self.headers.get("X-Filename", "image")))
                return self.send(200, {"ok": True, "source": saved.name, "url": "/src/" + saved.name})
            body = json.loads(raw or b"{}")
            if path == "/api/generate":
                asked = body
                if body.get("follow"):
                    body = follow_up(body["follow"], int(body["id"]), body.get("change", ""))
                    if asked.get("server") is not None:     # the page says where to draw; the past image's machine is only the default
                        body["server"] = asked["server"]
                    if asked.get("region"):
                        body["region"] = asked["region"]
                # Several tries of one request share a thread and differ only in their seed.
                tries = max(1, min(4, int(asked.get("count") or 1)))
                thread = body.get("thread") or (f"t{time.time_ns()}" if tries > 1 and not body.get("parent")
                                                and not any(str(s).startswith("#") for s in body.get("sources") or [])
                                                else "")
                plans = []
                for n in range(tries):
                    p = plan(dict(body, thread=thread, seed=body.get("seed") if n == 0 else None))
                    plans.append(p)
                # A follow-up has no thread of its own yet; it will join its parent's.
                threads = {r["id"]: r.get("thread", "") for r in read_history()}
                jobs = [QUEUE.add("render", p["prompt"], lambda step, stop, p=p: render(p, step, stop), p["server"],
                                  p["thread"] or threads.get(p["parent"], ""))
                        for p in plans]
                return self.send(200, {"ok": True, "plan": plans[0], "jobs": [j["id"] for j in jobs]})
            if path == "/api/download":
                key = body.get("model")
                if key not in MODELS:
                    raise KitError("unknown_model", "There is no such model.")
                QUEUE.add("download", MODELS[key]["name"], lambda step, stop: download(key, step, stop))
                return self.send(200, {"ok": True})
            if path == "/api/stop":
                QUEUE.stop(body.get("job"))
                return self.send(200, {"ok": True})
            if path == "/api/key":
                save_key(body.get("provider"), body.get("key", ""))
                return self.send(200, {"ok": True})
            if path == "/api/thread":
                name_thread(body["id"], body.get("title", ""))
                return self.send(200, {"ok": True})
            if path == "/api/thread/delete":
                # A whole thread goes the way single images go: each image and its details file to the trash folder.
                # Its requests still in the line stop first, or the image they make would bring the thread back.
                QUEUE.stop_thread(body["id"])
                rows = [r for r in read_history() if r.get("thread") == body["id"]]
                ids = [r["id"] for r in rows if not r.get("example")]       # examples stay; the rest go
                for entry_id in ids:
                    remove_entry(entry_id)
                return self.send(200, {"ok": True, "removed": len(ids), "ids": ids,
                                       "kept": [r["id"] for r in rows if r.get("example")]})
            if path == "/api/restore":
                ids = body.get("ids")
                restore_entries(ids)
                return self.send(200, {"ok": True, "restored": len(ids)})
            if path == "/api/judge":
                e = judge(int(body["id"]), body.get("verdict"), body.get("why", ""))
                return self.send(200, {"ok": True, "verdict": e["verdict"]})
            if path == "/api/check":
                report = check_all(int(body["id"]))
                return self.send(200, dict(report.get("change", {}), report=report, ok=True))
            if path == "/api/improve":
                return self.send(200, dict(improve_prompt(body.get("prompt", ""), bool(body.get("editing"))), ok=True))
            if path == "/api/star":
                e = get_entry(int(body["id"]))
                return self.send(200, {"ok": True, "star": update_entry(e["id"], star=not e.get("star"))["star"]})
            if path == "/api/delete":
                remove_entry(int(body["id"]))
                return self.send(200, {"ok": True})
            if path == "/api/workspace":
                action = body.get("action")
                fns = {"new": lambda: ws_new(body.get("name", "")), "use": lambda: ws_use(body.get("name", "")),
                       "rename": lambda: ws_rename(body.get("name", ""), body.get("to", "")),
                       "delete": lambda: ws_delete(body.get("name", ""))}
                if action not in fns:
                    raise KitError("bad_request", "action is one of new, use, rename, delete.")
                return self.send(200, dict(fns[action](), ok=True, workspaces=ws_list()))
            raise KitError("not_found", "No such action.")
        except KitError as err:
            self.send(409 if err.code == "busy" else 400, err.as_dict())
        except (ValueError, KeyError, TypeError) as err:
            self.send(400, KitError("bad_request", f"The request could not be read: {err}").as_dict())


def serve(port, open_browser=True):
    for candidate in range(port, port + 20):
        try:
            server = Server(("127.0.0.1", candidate), Handler)
            break
        except OSError:
            continue
    else:
        raise KitError("port_busy", f"Ports {port} to {port + 19} are all in use.", "Pass another: ./imagine app --port 7900")
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"Imagine Kit at {url}  (Ctrl-C stops it)", flush=True)
    if open_browser:
        threading.Timer(0.4, webbrowser.open, [url]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


# The command line.

def help_screen(show_all=False, color=None):
    """The help screen, in the shape every lm tool uses: USAGE, EXAMPLES, OPTIONS, NOTES.

    The kit stands alone, so this repeats the layout rules of lib/helpfmt.py in a few lines: columns
    sized per section, a row that does not fit stacks, notes wrap in two lines, hidden rows show
    with --all in their own section. Run under `lm studio`, the command names itself that.
    """
    prog = os.environ.get("IMAGINE_KIT_NAME") or "./imagine"
    name = os.environ.get("IMAGINE_KIT_NAME") or "imagine"
    if color is None:
        color = sys.stdout.isatty() and not os.environ.get("NO_COLOR") and os.environ.get("TERM") != "dumb" \
            or bool(os.environ.get("LM_FORCE_COLOR")) and not os.environ.get("NO_COLOR")
    try:
        width = int(os.environ.get("COLUMNS", "")) or 100
    except ValueError:
        width = 100
    if not os.environ.get("COLUMNS") and sys.stdout.isatty():
        width = shutil.get_terminal_size((100, 24)).columns
    paint = (lambda code, t: f"\033[{code}m{t}\033[0m") if color else (lambda code, t: t)
    P = prog
    usage = [
        (P, "open the app in your browser", 0),
        (f'{P} gen "prompt" [options]', "one image; prints the file it wrote", 0),
        (f"{P} again N", "image N's request with a new roll of the dice", 0),
        (f'{P} refine N "change"', "image N's start, with the prompt changed", 0),
        (f'{P} rework N "change"', "image N itself as the source, changed as you say", 0),
        (f"{P} check N", "image N against its request", 0),
        (f"{P} history [N]", "past images, numbered", 0),
        (f"{P} app [--port N] [--no-open]", "the app, on another port or with no browser", 1),
        (f"{P} fix N [--tries K]", "draw image N again where a check failed", 1),
        (f"{P} workspace [new|use|rename|delete NAME]", "collections of images", 1),
        (f"{P} examples add", "put the built-in samples in this workspace", 1),
        (f'{P} improve "idea" [--edit]', "turn a short idea into a fuller prompt", 1),
        (f'{P} judge N good|bad "why"', "record your own verdict on one image", 1),
        (f"{P} models", "each model and whether it is ready", 1),
        (f"{P} download MODEL", "fetch a model; safe to stop and run again", 1),
        (f"{P} recipe [NAME name=value]", "ready-made requests that check themselves", 1),
        (f"{P} doctor", "check that everything needed is in place", 1),
        (f"{P} servers", "other machines that can draw for this one", 1),
        (f"{P} server add NAME ADDRESS", "add another machine that can draw", 1),
    ]
    examples = [
        (f'{P} gen "a red bicycle in the rain"', "one image from a prompt", 0),
        (f'{P} gen "make the jacket red" --from photo.jpg', "rework a source image", 0),
        (f'{P} rework 12 "warmer light"', "change image 12 itself", 0),
        (f'{P} gen "cup on the desk" --from cup.png --from desk.png', "combine sources", 1),
        (f'{P} gen "five red circles" --tries 4', "each try checked", 1),
    ]
    options = [
        ("--from IMAGE", "a source image; repeat for up to four", 0),
        ("--model NAME", "klein (default), hidream, qwen, gemini or gpt", 0),
        ("--tries N", "try up to 8 times, each checked", 0),
        ("--style NAME", "photo, cinematic, illustration, watercolor, anime, 3d or product", 0),
        ("--size WxH", "the output size (default follows the source)", 1),
        ("--steps N", "how many steps to draw", 1),
        ("--seed N", "a seed, to repeat a result", 1),
        ("--loose [X]", "start loosely from the first source, X from 0.1 to 0.9", 1),
        ("--area X,Y,W,H", "keep the change inside this part, as shares from 0 to 1", 1),
        ("--on NAME", "draw on another machine", 1),
        ("--json", "print the record, or an error, as JSON", 1),
        ("--port N", "app: the port to serve on (default 7717)", 1),
        ("--no-open", "app: do not open the browser", 1),
        ("--edit", "improve: edit the new prompt before using it", 1),
        ("--version, -V", "print the version", 1),
    ]
    notes = [("The guide is README.md, and PROMPTING.md covers how to write prompts that work.", 0)]

    def wrap(text, avail):
        lines, cur = [], ""
        for w in text.split():
            if cur and len(cur) + 1 + len(w) > avail:
                lines.append(cur)
                cur = w
            else:
                cur = f"{cur} {w}" if cur else w
        return lines + [cur]

    hidden = {}

    def section(title, rows, kind):
        keep = [r for r in rows if show_all or not r[2]]
        n = len(rows) - len(keep)
        if n:
            hidden[title] = n
        if not keep:
            return []
        shown = [("$ " + r[0]) if kind == "example" else r[0] for r in keep]
        col = min(max(len(s) for s in shown), max(16, width - 34))
        out = ["", paint("1;33", title)]
        for (label, desc, _), s in zip(keep, shown):
            text = ("# " + desc) if kind == "example" else desc
            code = {"usage": "36", "option": "32"}.get(kind)
            head = (paint("2", "$") + " " + label) if kind == "example" else paint(code, label)
            if len(s) <= col and 2 + col + 2 + len(text) <= width:
                out.append("  " + head + " " * (col - len(s) + 2) + paint("2", text))
            else:
                out.append("  " + head)
                out += ["      " + paint("2", t) for t in wrap(text, width - 6)]
        return out

    lines = [("\033[1m" if color else "") + paint("36", name) + " " + paint("2", "· make and rework images on this Mac, from a prompt and source images")]
    lines += section("USAGE", usage, "usage")
    lines += section("EXAMPLES", examples, "example")
    lines += section("OPTIONS", options, "option")
    kept = [n for n in notes if show_all or not n[1]]
    lines += ["", paint("1;33", "NOTES")]
    for t, _ in kept:
        lines += ["  " + paint("2", w) for w in wrap(t, min(width, 100) - 2)]
    if hidden:
        parts = [f"{n} more row{'s' if n != 1 else ''} in {t}" if i == 0 else f"{n} in {t}"
                 for i, (t, n) in enumerate(hidden.items())]
        lines += ["", "  " + paint("2", f"{prog} -h --all   " + ", ".join(parts))]
    return "\n".join(lines)


def area_arg(text):
    """Read `--area X,Y,W,H`: the left, top, width and height of the part to change, as shares of the image."""
    try:
        box = [float(v) for v in text.split(",")]
    except ValueError:
        box = []
    if len(box) != 4:
        raise KitError("bad_usage", "--area wants four numbers from 0 to 1: left,top,width,height. "
                       "For the middle of the image: --area 0.25,0.25,0.5,0.5")
    return box


def print_entry(e, as_json=False):
    if as_json:
        print(json.dumps(e))
    else:
        print(f"#{e['id']}  {e['output']}\n    {e['model']} · {e['steps']} steps · seed {e['seed']} · "
              f"{e['width']}x{e['height']} · {e['secs']} s")
        for a in e.get("checks") or []:
            print(f"    {a['words']}")
        for t in e.get("notes") or []:
            print(f"    Note: {t}")


def cli(argv):
    if not argv or argv[0] in ("app",):
        ap = argparse.ArgumentParser(prog="imagine app", add_help=False)
        ap.add_argument("--port", type=int, default=7717)
        ap.add_argument("--no-open", action="store_true")
        a = ap.parse_args(argv[1:])
        return serve(a.port, not a.no_open)
    cmd, rest = argv[0], argv[1:]
    if cmd in ("-h", "--help", "help"):
        return print(help_screen(show_all="--all" in rest))
    if cmd in ("-V", "--version"):
        return print(f"imagine {VERSION}")

    def show_step(step, total):
        if sys.stderr.isatty():
            print(f"\r  step {step} of {total}", end="", file=sys.stderr, flush=True)

    def run(req, as_json=False):
        p = plan(req)
        if not as_json:
            print(f"  {MODELS[p['model']]['name']} · {p['mode']} · {p['steps']} steps · seed {p['seed']}", file=sys.stderr)
        e = render(p, show_step)
        if sys.stderr.isatty():
            print(file=sys.stderr)
        print_entry(e, as_json)
        return e

    def run_tries(req, tries, as_json, seed=None):
        """Draw up to `tries` images of one request, each checked, and stop at the first that passes every check."""
        results, said_why = [], False
        for i in range(tries):
            e = run(dict(req, seed=None if seed is None else seed + i), as_json)
            if e.get("checks_skipped") and not said_why:
                print(f"  The tries are not checked: {e['checks_skipped']}", file=sys.stderr)
                said_why = True
            if as_json:
                print(json.dumps({"id": e["id"], "checks": e.get("checks") or [], "notes": e.get("notes") or []}))
            results.append(e)
            if passed(e) and i < tries - 1:
                print(json.dumps({"stopped": f"#{e['id']} passed every check; {tries - i - 1} tries not drawn."})
                      if as_json else f"Stopped: #{e['id']} passed every check, so the other {tries - i - 1} were not drawn.")
                break
        summary = tries_summary(results)
        if summary:
            print(json.dumps({"summary": summary}) if as_json else summary)
        return results

    if cmd == "recipe":
        as_json = "--json" in rest
        args = [r for r in rest if r != "--json"]
        if not args:
            got = recipes()
            if as_json:
                return print(json.dumps(got))
            for name, r in got.items():
                slots = " ".join(f"{k}=..." for k in r.get("slots", {}))
                print(f"  {name:<10} {r.get('what', '')}\n             ./imagine recipe {name} {slots}".rstrip())
            return None
        if args[0] == "save":
            if len(args) != 3 or not args[1].lstrip("#").isdigit():
                raise KitError("bad_usage", "Usage: ./imagine recipe save N NAME")
            r = save_recipe(int(args[1].lstrip("#")), args[2])
            return print(json.dumps(r) if as_json else f"Saved. Draw it again with: ./imagine recipe {r['name']}")
        name, slots, sources, region, tries, model = args[0], {}, [], None, 1, None
        it = iter(args[1:])
        for arg in it:
            if arg == "--from":
                sources.append(next(it, ""))
            elif arg == "--area":
                region = area_arg(next(it, ""))
            elif arg == "--tries":
                tries = tries_arg(next(it, ""))
            elif arg == "--model":
                model = next(it, None)
            elif "=" in arg:
                k, v = arg.split("=", 1)
                slots[k] = v
            else:
                raise KitError("bad_usage", f"Recipe values are written name=value, not {arg}.",
                               f"Run: ./imagine recipe   to see what {name} needs.")
        if not 1 <= tries <= 8:
            raise KitError("bad_usage", "--tries wants a number from 1 to 8.")
        req = recipe_request(name, slots, sources, region)
        if model:
            req["model"] = model
        return run(req, as_json) and None if tries == 1 else run_tries(req, tries, as_json) and None
    if cmd == "judge":
        if not rest:
            tally = verdict_tally()
            if "--json" in rest:
                return print(json.dumps(tally))
            if not tally:
                return print('No verdicts yet. Give one: ./imagine judge N good|bad "why"')
            for model, row in tally.items():
                print(f"{model:<8} {row['good']} good, {row['bad']} bad")
                if row["passed_but_bad"]:
                    print(f"         passed the checks but judged bad: {', '.join(f'#{n}' for n in row['passed_but_bad'])}")
            return None
        if rest == ["--json"]:
            return print(json.dumps(verdict_tally()))
        if len(rest) < 2 or not rest[0].lstrip("#").isdigit():
            raise KitError("bad_usage", 'Usage: ./imagine judge N good|bad "why"   (no N: the verdicts so far)')
        e = judge(int(rest[0].lstrip("#")), rest[1], " ".join(r for r in rest[2:] if r != "--json"))
        return print(json.dumps(e["verdict"]) if "--json" in rest else f"#{e['id']}: {e['verdict']['verdict']}.")
    if cmd == "fix":
        if not rest or not rest[0].lstrip("#").isdigit():
            raise KitError("bad_usage", "Usage: ./imagine fix N [--tries K]")
        as_json = "--json" in rest
        tries = tries_arg((rest + [""])[rest.index("--tries") + 1]) if "--tries" in rest else 3
        req = fix_request(int(rest[0].lstrip("#")))
        if not as_json:
            print(f"  Trying again as: {req['prompt']}", file=sys.stderr)
        return run_tries(req, tries, as_json) and None
    if cmd == "gen":
        ap = argparse.ArgumentParser(prog="imagine gen", add_help=False)
        ap.add_argument("prompt", nargs="+")
        ap.add_argument("--from", dest="sources", action="append", default=[])
        ap.add_argument("--loose", nargs="?", const=0.5, type=float)
        ap.add_argument("--model")
        ap.add_argument("--style", choices=list(STYLES))
        ap.add_argument("--size")
        ap.add_argument("--steps", type=int)
        ap.add_argument("--seed", type=int)
        ap.add_argument("--json", action="store_true")
        ap.add_argument("--on", dest="server")
        ap.add_argument("--area")
        ap.add_argument("--tries", type=int, default=1)
        a = ap.parse_args(rest)
        if not 1 <= a.tries <= 8:
            raise KitError("bad_usage", "--tries wants a number from 1 to 8.")
        req = {"prompt": " ".join(a.prompt), "sources": a.sources, "model": a.model, "style": a.style,
               "steps": a.steps, "seed": a.seed, "server": a.server}
        if a.area:
            req["region"] = area_arg(a.area)
        if a.loose is not None:
            req.update(use="start", strength=a.loose)
        if a.size:
            hit = re.fullmatch(r"(\d+)[xX](\d+)", a.size)
            if not hit:
                raise KitError("bad_usage", f"--size wants WIDTHxHEIGHT, for example 1024x768, not {a.size}.")
            req.update(width=int(hit.group(1)), height=int(hit.group(2)))
        if a.tries == 1:
            return run(req, a.json)
        return run_tries(req, a.tries, a.json, a.seed)
    if cmd in ("again", "refine", "rework"):
        if not rest or not rest[0].lstrip("#").isdigit():
            raise KitError("bad_usage", f"Usage: ./imagine {cmd} N" + ('' if cmd == 'again' else ' "change"'))
        as_json, words, area, where = "--json" in rest, [], None, None
        args = iter(rest[1:])
        for arg in args:
            if arg == "--area":
                area = area_arg(next(args, ""))
            elif arg == "--on":
                where = next(args, "")
            elif arg != "--json":
                words.append(arg)
        req = follow_up(cmd, int(rest[0].lstrip("#")), " ".join(words))
        if area:
            req["region"] = area
        if where:
            req["server"] = where
        return run(req, as_json)
    if cmd == "check":
        if not rest or not rest[0].lstrip("#").isdigit():
            raise KitError("bad_usage", "Usage: ./imagine check N")
        n = int(rest[0].lstrip("#"))
        report = check_all(n)
        if report.get("skipped") and "--json" not in rest:
            print(f"  Not checked against the request: {report['skipped']}", file=sys.stderr)
        if "--json" in rest:
            return print(json.dumps(report))
        lines = [a["words"] for a in report["asks"]]
        if report.get("change"):
            lines.append(report["change"]["words"])
        lines += [f"Note: {t}" for t in report["notes"]]
        if not lines:
            lines.append("Nothing in this request can be measured.")
        lines.append(f"Not checked: {', '.join(report['not_checked'])}. Look at it yourself.")
        return print("\n".join(lines))
    if cmd == "workspace":
        as_json = "--json" in rest
        args = [r for r in rest if r != "--json"]
        verb = args[0] if args else "list"
        if verb == "list":
            rows = ws_list()
            if as_json:
                return print(json.dumps(rows))
            for w in rows:
                print(f"{'*' if w['current'] else ' '} {w['name']:<24} {w['images']} images")
            return print("  (* is the one in use; switch with: ./imagine workspace use NAME)", file=sys.stderr)
        actions = {"new": (ws_new, 1), "use": (ws_use, 1), "rename": (ws_rename, 2), "delete": (ws_delete, 1)}
        if verb not in actions or len(args) - 1 < actions[verb][1]:
            raise KitError("bad_usage", "Usage: ./imagine workspace [new NAME | use NAME | rename NAME NEW | delete NAME]")
        fn, n = actions[verb]
        names = args[1:] if n == 1 else [args[1], " ".join(args[2:])]
        got = fn(" ".join(names) if n == 1 else names[0], *([] if n == 1 else [names[1]]))
        if as_json:
            return print(json.dumps(got))
        said = {"new": "Made", "use": "Now using", "rename": "Renamed to", "delete": "Moved to the trash:"}[verb]
        print(f"{said} {got['name']}")
        if verb == "use":
            print("  A running app keeps its workspace until it is switched there or restarted.", file=sys.stderr)
        return None
    if cmd == "examples":
        if rest[:1] != ["add"]:
            raise KitError("bad_usage", "Usage: ./imagine examples add   (puts the built-in examples in this workspace)")
        n = seed_examples(WORKSPACE)
        return print(f"Added {n} examples." if n else "This workspace already has every example.")
    if cmd == "improve":
        editing = "--edit" in rest
        got = improve_prompt(" ".join(r for r in rest if r != "--edit"), editing)
        print(got["prompt"])
        return print(f"  (written by {got['by']})", file=sys.stderr)
    if cmd == "history":
        rows = read_history()[-(int(rest[0]) if rest and rest[0].isdigit() else 15):]
        if not rows:
            return print('No images yet. Make one: ./imagine gen "a red bicycle in the rain"')
        for e in rows:
            star = "*" if e.get("star") else " "
            print(f"{star} #{e['id']:<4} {e['ts'][5:16].replace('T', ' ')}  {e['mode']:<5} {e['model']:<6} {e['prompt'][:60]}")
        return None
    if cmd == "models":
        if "--json" in rest:
            return print(json.dumps([model_status(k) for k in MODELS]))
        for s in (model_status(k) for k in MODELS):
            state = ("ready" if s["ready"] else f"needs a key from {s['who']}: {s['key_page']}") if s.get("cloud") \
                else "ready" if s["ready"] else f"not downloaded ({s['have_gb']} of {s['disk_gb']} GB)"
            fit = "" if s["ram_ok"] else f"  needs {s['min_ram_gb']} GB of memory; this Mac has {ram_gb()}"
            print(f"{s['id']:<7} {s['name']:<18} {state}{fit}\n        {s['blurb']}")
        return None
    if cmd == "download":
        local = [k for k in MODELS if not MODELS[k].get("cloud")]
        if not rest or rest[0] not in local:
            raise KitError("bad_usage", "Usage: ./imagine download MODEL", "Models to download: " + ", ".join(local))
        m = MODELS[rest[0]]
        print(f"Downloading {m['name']} (about {m['disk_gb']} GB). Safe to stop with Ctrl-C and run again.")
        download(rest[0], lambda have, total: print(f"\r  {have} of {total} GB", end="", flush=True))
        return print("\nDone.")
    if cmd == "doctor":
        if "--json" in rest:        # for a program: what this computer is, and which models it can use now
            models = [model_status(k) for k in MODELS]
            return print(json.dumps({"machine": machine(), "models": models, "default_model": default_model(),
                                     "can_draw": any(s["ready"] and s["ram_ok"] and s.get("engine_ok", True)
                                                     for s in models),
                                     "servers": [s["name"] for s in net_servers()],
                                     "checks": [{"check": k, "ok": ok, "why": w} for k, ok, w in checks_on_examples()]}))
        return doctor()
    if cmd == "servers":
        known = net_servers()
        if not known:
            return print("No other machines yet. Add one: ./imagine server add NAME ADDRESS")
        for s in known:
            print(f"  {s['name']:<16} {s['url']}  ({s.get('host') or 'unnamed'})")
        return None
    if cmd == "server":
        if len(rest) != 3 or rest[0] != "add":
            raise KitError("bad_usage", "Usage: ./imagine server add NAME ADDRESS")
        hello = add_server(rest[1], rest[2])
        print(f"{rest[1]} is remembered ({hello.get('host')}).")
        if "imagine" not in hello.get("services", []):
            print("It does not offer image models, so it will not appear as a place to draw.")
        if (hello.get("device") or {}).get("state") != "approved":
            print(f"This computer is waiting for approval there. Its owner runs: lm net approve {net_identity()['name']}")
        return None
    raise KitError("bad_usage", f"There is no command called {cmd}.", "Run: ./imagine help")


def checks_on_examples():
    """Run each picture check on the shipped example made for it: (kind, True/False/None, words).

    The examples are known to pass, so a failure here means the checks are broken
    on this computer, and None means a check cannot run here at all (text reading
    needs mac-ocr, which only Macs have).
    """
    try:
        sys.path.insert(0, str(HOME))
        import asks
        import checks
    except ImportError as err:
        return [("all", False, f"The picture checks cannot load ({err}). Run: ./install.sh")]
    out = []
    for ex in json.loads((HOME / "examples" / "examples.json").read_text())["examples"]:
        image = HOME / "examples" / ex["file"]
        ctx = {"sources": [str(HOME / "examples" / ex["source"])] if ex.get("source") else []}
        for ask in asks.read(ex["prompt"], "edit" if ex.get("source") else "new", ex.get("region")):
            try:
                r = checks.run(ask, str(image), ctx)
            except Exception as err:            # a crash is a broken check, which doctor exists to report
                out.append((ask["type"], False, f"The check crashed: {err}"))
                continue
            why = (r.get("detail") or {}).get("why", "")
            if (r.get("detail") or {}).get("crashed"):
                out.append((ask["type"], False, why))
                continue
            out.append((ask["type"], r["pass"], why if r["pass"] is None else
                        "" if r["pass"] else f"It got the example wrong: {r.get('detail')}"))
    return out


def doctor():
    """Check each thing a render needs and say how to fix what is missing. Exits 1 on any problem."""
    problems = 0

    def line(ok, what, fix=""):
        nonlocal problems
        problems += 0 if ok else 1
        print(f"  {'ok  ' if ok else 'FIX '} {what}" + (f"\n        {fix}" if fix and not ok else ""))

    here = machine()
    print(f"       this computer: {here['os']}, {here['chip']} chip, {here['ram_gb']} GB of memory")
    line(here["tier"] != "none", "enough memory for a local model (16 GB or more)", here["why"])
    # The default model's engine is the one that must work; another model's engine is reported, not required.
    ok, fix = ENGINES[MODELS["klein"]["engine"]].ready()
    line(ok, f"{ENGINES[MODELS['klein']['engine']].name} can run here", fix)
    free = shutil.disk_usage(pathlib.Path.home()).free / 2**30
    any_ready = False
    for key in MODELS:
        s = model_status(key)
        if s.get("cloud"):
            print(f"  {'ok  ' if s['ready'] else '    '} model {key}: runs at {s['who']}, "
                  + ("key found" if s["ready"] else "no key yet (optional)"))
            continue
        any_ready = any_ready or (s["ready"] and s["ram_ok"])
        note = "ready" if s["ready"] else f"not downloaded ({s['have_gb']} of {s['disk_gb']} GB)"
        print(f"  {'ok  ' if s['ready'] else '    '} model {key}: {note}" + ("" if s["ram_ok"] else ", too large for this computer"))
    line(any_ready, "at least one model is ready", f"Run: ./imagine download klein  (16 GB; {free:.0f} GB free on this disk)")
    for kind, ok, words in checks_on_examples():
        if ok is None:
            print(f"       check {kind}: could not decide on its example here ({words})")
        else:
            line(ok, "the picture checks load" if kind == "all" else f"check {kind} works on the built-in example", words)
    print("All set. Run: ./imagine" if not problems else f"{problems} thing(s) to fix.")
    sys.exit(1 if problems else 0)


def main():
    try:
        cli(sys.argv[1:])
    except KitError as err:
        if "--json" in sys.argv:        # a program asked for JSON, so the refusal is JSON too, with its stable code
            print(json.dumps(err.as_dict()))
        print(f"imagine: {err.message}" + (f"\n  {err.fix}" if err.fix else ""), file=sys.stderr)
        sys.exit(2 if err.code == "bad_usage" else 1)
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        sys.exit(130)


if __name__ == "__main__":
    main()
