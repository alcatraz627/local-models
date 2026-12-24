#!/usr/bin/env python3
"""Shows the model downloads on this Mac, and starts, stops and discards them.

A download lm starts runs in the background, survives a closed terminal and retries by itself.
Downloads started another way (`ollama pull`, `hf download`) are shown too, and every verb works on them.

Usage: lm download [list] [--json]
       lm download start NAME [--include PATTERN]... [--json]
       lm download pause NAME | resume NAME | stop NAME [--yes]
       lm download clear [NAME...] [--dry-run] [--yes]
       lm download -w, --watch

A NAME with a "/" and no ":" is a Hugging Face repo; anything else is an Ollama tag. Ollama is
reached over its HTTP API only, because a bare `ollama` command can start the desktop app. An
Ollama layer counts as unfinished when no manifest mentions it, so nothing of Ollama's is deleted
while any pull runs or when a manifest cannot be read.
"""
import contextlib
import fnmatch
import glob
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import textwrap
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from cache import confirm, hub_dir, ollama_dir, ollama_entries, size_text  # noqa: E402
import models  # noqa: E402
from helpfmt import BOLD, CYAN, DIM, GREEN, RESET, Screen, color_on, dwidth  # noqa: E402
from style import ascii_only  # noqa: E402

VENV = os.path.join(ROOT, ".venv", "bin")
HOST = os.environ.get("OLLAMA_HOST") or "http://127.0.0.1:11434"
if "://" not in HOST:
    HOST = "http://" + HOST
TRIES = 5
FRESH_SECS = 60     # a part file written this recently belongs to a download that is running
DIGEST_RE = re.compile(r"sha256[:-]([0-9a-f]{64})")


def state_dir():
    return os.environ.get("LM_DOWNLOAD_HOME") or os.path.expanduser("~/.config/lm/downloads")


def store_of(name):
    if name.startswith("hf.co/") or "/" not in name or ":" in name:
        return "ollama"
    return "huggingface"


def slug(name):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)


# The record of each download lm started.

def record_path(name):
    return os.path.join(state_dir(), slug(name) + ".json")


def save(rec):
    os.makedirs(state_dir(), exist_ok=True)
    tmp = f"{record_path(rec['name'])}.{os.getpid()}.tmp"       # its own file: the command and its worker save at the same time
    with open(tmp, "w") as f:
        json.dump(rec, f)
    os.replace(tmp, record_path(rec["name"]))


def records():
    out = {}
    for p in glob.glob(os.path.join(state_dir(), "*.json")):
        try:
            with open(p) as f:
                rec = json.load(f)
        except (OSError, ValueError):
            continue
        # "running" is a claim the worker made; a dead worker means it was cut off.
        if rec.get("status") == "running" and not alive(rec):
            rec["status"] = "interrupted"
        out[rec["name"]] = rec
    return out


def alive(rec):
    """True while the worker for this record runs. The command line is read, since pids get reused."""
    pid = rec.get("pid")
    if not pid:
        return False
    p = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True, timeout=5)
    return "download.py _run " + slug(rec["name"]) in p.stdout


# What is running or left over that lm has no record of.

def process_lines():
    fake = os.environ.get("LM_DOWNLOAD_PS")     # the test's stand-in process list
    if fake is not None:
        with open(fake) as f:
            return f.read().splitlines()
    p = subprocess.run(["ps", "-axo", "pid=,pgid=,command="], capture_output=True, text=True, timeout=10)
    return p.stdout.splitlines()


def outside(own_groups):
    """{name: pid} for `ollama pull` and `hf download` processes that are not lm's workers."""
    found = {}
    for line in process_lines():
        parts = line.split()
        if len(parts) < 5 or not parts[0].isdigit() or int(parts[1]) in own_groups:
            continue
        argv = parts[2:]
        base = [os.path.basename(a) for a in argv[:2]]
        if base[0] == "ollama" and argv[1] == "pull":
            found[argv[2]] = int(parts[0])
        for i, b in enumerate(base):      # `hf download X`, or `python .../hf download X`
            if b == "hf" and argv[i + 1:i + 2] == ["download"] and len(argv) > i + 2:
                found[argv[i + 2]] = int(parts[0])
    return found


def loose_layers():
    """Ollama files no manifest mentions, {path: bytes on disk}. Raises OSError if a manifest cannot be read."""
    base = ollama_dir()
    kept = set()
    for folder in ("manifests", "manifests-v2"):
        for top, _, names in os.walk(os.path.join(base, folder)):
            for n in names:
                if n.startswith("."):
                    continue
                path = os.path.join(top, n)
                kept.update(DIGEST_RE.findall(os.path.realpath(path)))
                with open(path, "rb") as f:
                    text = f.read().decode("utf-8")
                try:
                    json.loads(text)
                except ValueError:
                    raise OSError(f"{path} is not a manifest lm can read")
                kept.update(DIGEST_RE.findall(text))
    loose = {}
    for path in glob.glob(os.path.join(base, "blobs", "*")):
        m = DIGEST_RE.search(os.path.basename(path))
        finished = m and os.path.basename(path) == "sha256-" + m.group(1)
        if os.path.isfile(path) and not (finished and m.group(1) in kept):
            st = os.stat(path)
            loose[path] = min(st.st_size, st.st_blocks * 512)
    return loose


def fresh(paths):
    return any(time.time() - os.path.getmtime(p) < FRESH_SECS for p in paths if os.path.exists(p))


def being_written(loose):
    """True when something is still writing Ollama files. Fresh files that lm's own stop explains do not count."""
    if not fresh(loose):
        return False
    newest = max(os.path.getmtime(p) for p in loose if os.path.exists(p))
    stops = [os.path.getmtime(record_path(r["name"])) for r in records().values()
             if r["store"] == "ollama" and r["status"] in ("paused", "stopped", "failed")]
    return not any(newest <= stopped + 2 for stopped in stops)


def hf_parts(spare=False):
    """{repo: [its unfinished files]} across the Hugging Face cache. `spare` gives the ones left behind by a try that
    a later one finished: their whole file is there, so they are no download, only space."""
    out = {}
    for p in glob.glob(os.path.join(hub_dir(), "models--*", "blobs", "*.incomplete")):
        if os.path.exists(os.path.join(os.path.dirname(p), os.path.basename(p).split(".")[0])) != spare:
            continue
        repo = p.split(os.sep)[-3].removeprefix("models--").replace("--", "/")
        out.setdefault(repo, []).append(p)
    return out


def folder_bytes(folder):
    total = 0
    for top, _, names in os.walk(folder):
        for n in names:
            p = os.path.join(top, n)
            try:
                if not os.path.islink(p):
                    total += os.lstat(p).st_size
                elif os.path.basename(top) == "blobs":      # a file in the shared store, not a snapshot link
                    total += os.path.getsize(p)
            except OSError:
                continue
    return total


def repo_dir(repo):
    return os.path.join(hub_dir(), "models--" + repo.replace("/", "--"))


def row(name, store, status, ours, done=0, total=0, note=""):
    return {"name": name, "store": store, "status": status, "ours": ours, "done": done, "total": total, "note": note}


def rows():
    """Every download worth showing: lm's records, other people's processes, and leftovers on disk."""
    installed = {e["name"] for e in ollama_entries()}

    def deleted(r):     # a finished download whose model has since been removed is history, not a download
        if r["status"] != "done":
            return False
        if r["store"] == "ollama":
            return models.bare(r["name"]) not in installed
        return not os.path.isdir(repo_dir(r["name"]))

    mine = {n: r for n, r in records().items() if not deleted(r)}
    out = [row(r["name"], r["store"], r["status"], True, r.get("done", 0), r.get("total", 0), r.get("error", ""))
           for r in mine.values()]
    groups = {r["pid"] for r in mine.values() if r["status"] == "running"}
    others = {n: pid for n, pid in outside(groups).items() if n not in mine or mine[n]["status"] != "running"}
    for name in others:
        out = [r for r in out if r["name"] != name]
        out.append(row(name, store_of(name), "running", False))
    seen = {r["name"] for r in out}
    for repo, parts in hf_parts().items():
        size = sum(os.path.getsize(p) for p in parts if os.path.exists(p))
        if repo not in seen:
            out.append(row(repo, "huggingface", "running" if fresh(parts) else "unfinished", False, size))
    for r in out:
        if r["store"] == "huggingface" and not r["ours"] and r["status"] == "running":
            r["done"] = folder_bytes(repo_dir(r["name"]))
    try:
        loose = loose_layers()
    except (OSError, UnicodeDecodeError) as err:     # say so: an empty list would read as "nothing left over"
        loose = {}
        out.append(row("ollama-unfinished", "ollama", "unknown", False, note=str(err)))
    pulls = [r for r in out if r["store"] == "ollama" and r["status"] == "running"]
    if loose:
        if len(pulls) == 1 and not pulls[0]["ours"]:
            pulls[0]["done"] = sum(loose.values())
        elif not pulls and not any(r["ours"] and r["store"] == "ollama" and r["status"] != "done" for r in out):
            # otherwise these layers are what lm's own paused or cut-off download left, and its row stands for them
            out.append(row("ollama-unfinished", "ollama", "running" if being_written(loose) else "unfinished", False,
                           sum(loose.values())))
    order = {"running": 0, "paused": 1, "interrupted": 1, "failed": 1, "stopped": 1, "unfinished": 1, "unknown": 1, "done": 2}
    return sorted(out, key=lambda r: (order.get(r["status"], 3), r["name"]))


def active_repos():
    """Hugging Face repos being downloaded now, which `lm cache clear` must not delete."""
    return {r["name"] for r in rows() if r["store"] == "huggingface" and r["status"] == "running"}


# The background worker.

def server_up():
    try:
        urllib.request.urlopen(HOST + "/api/version", timeout=3).read()
        return True
    except OSError:
        return False


def ensure_server():
    if server_up():
        return
    script = 'source "$1/config.sh"; source "$1/bin/_lib.sh"; ollama_ensure'
    subprocess.run(["bash", "-c", script, "_", ROOT], capture_output=True, timeout=60)
    if not server_up():
        raise OSError("the Ollama server did not start")


def pull_ollama(rec):
    ensure_server()
    body = json.dumps({"model": rec["name"], "stream": True}).encode()
    req = urllib.request.Request(HOST + "/api/pull", data=body, headers={"Content-Type": "application/json"})
    layers, last = {}, 0.0
    with urllib.request.urlopen(req, timeout=600) as r:
        for line in r:
            step = json.loads(line)
            if step.get("error"):
                raise OSError(step["error"])
            if step.get("total"):
                layers[step.get("digest") or step.get("status")] = (step.get("completed", 0), step["total"])
                rec["done"] = sum(c for c, _ in layers.values())
                rec["total"] = sum(t for _, t in layers.values())
            if time.time() - last > 1:
                save(rec)
                last = time.time()
            if step.get("status") == "success":
                return
    raise OSError("the server closed the connection before finishing")


def repo_total(repo, include):
    """The size the repo will be, or 0 when the Hub cannot say."""
    try:
        from huggingface_hub import HfApi
        files = HfApi().model_info(repo, files_metadata=True).siblings
        return sum(f.size or 0 for f in files
                   if not include or any(fnmatch.fnmatch(f.rfilename, p) for p in include))
    except Exception:       # offline, gated or an older library: progress just has no total
        return 0


def pull_hf(rec):
    hf = os.environ.get("LM_DOWNLOAD_HF") or os.path.join(VENV, "hf")
    cmd = [hf, "download", rec["name"]]
    for pattern in rec.get("include", []):      # one flag per pattern, or the extras are read as file names
        cmd += ["--include", pattern]
    if not os.environ.get("LM_DOWNLOAD_HF"):
        rec["total"] = repo_total(rec["name"], rec.get("include"))
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL)
    while proc.poll() is None:
        rec["done"] = folder_bytes(repo_dir(rec["name"]))
        save(rec)
        time.sleep(1)
    rec["done"] = folder_bytes(repo_dir(rec["name"]))
    if proc.returncode != 0:
        raise OSError(f"hf download ended with status {proc.returncode}; its output is in the log")


def run_worker(key):
    with open(os.path.join(state_dir(), key + ".json")) as f:
        rec = json.load(f)
    rec.update(pid=os.getpid(), status="running", error="")
    save(rec)
    pull = pull_ollama if rec["store"] == "ollama" else pull_hf
    wait = float(os.environ.get("LM_DOWNLOAD_RETRY_SECS") or 5)
    for attempt in range(1, TRIES + 1):
        try:
            pull(rec)
            rec.update(status="done", error="")
            save(rec)
            return 0
        except (OSError, ValueError) as err:
            rec["error"] = str(err)
            print(f"attempt {attempt}: {err}", flush=True)
            save(rec)
            if attempt < TRIES:
                time.sleep(wait)
    rec["status"] = "failed"
    save(rec)
    return 1


# The verbs.

def fail(message, as_json=False, code="invalid_args"):
    print(json.dumps({"ok": False, "code": code, "message": message}) if as_json else f"lm download: {message}",
          file=sys.stdout if as_json else sys.stderr)
    return 2


refuse = fail       # the same, for a function with a shorter `fail` of its own


def footprint():
    total = 0
    for folder in (ollama_dir(), hub_dir()):
        for top, _, names in os.walk(folder):
            total += sum(os.lstat(os.path.join(top, n)).st_blocks * 512 for n in names
                         if os.path.lexists(os.path.join(top, n)))
    return total


def start(name, include, as_json):
    if not re.fullmatch(r"[A-Za-z0-9][\w./:-]*", name):
        return fail(f"'{name}' is not a model name", as_json)
    store = store_of(name)
    if include and store == "ollama":
        return fail("--include is for Hugging Face repos; an Ollama tag is downloaded whole", as_json)
    if any(r["name"] == name and r["status"] == "running" for r in rows()):
        return fail(f"{name} is already downloading (lm download shows it)", as_json, "already_running")
    old = records().get(name, {})
    rec = {"name": name, "store": store, "include": include or old.get("include", []), "status": "running",
           "done": 0, "total": 0, "pid": 0, "started": time.time()}
    save(rec)
    python = os.path.join(VENV, "python")
    python = python if os.access(python, os.X_OK) else sys.executable
    log = os.path.join(state_dir(), slug(name) + ".log")
    with open(log, "a") as out:
        proc = subprocess.Popen([python, os.path.abspath(__file__), "_run", slug(name)],
                                stdout=out, stderr=out, stdin=subprocess.DEVNULL, start_new_session=True)
    # From here the record is the worker's: written here as well, a download that had already ended would read as running.
    for _ in range(200):
        if records().get(name, {}).get("pid") or proc.poll() is not None:
            break
        time.sleep(0.05)
    used = footprint()
    if as_json:
        print(json.dumps({"ok": True, "name": name, "store": store, "pid": proc.pid, "log": log, "used_bytes": used}))
        return 0
    print(f"downloading {name}")
    print(f"  models on disk now: {size_text(used)}" + (" (over the 150 GB target)" if used > 150e9 else ""))
    return 0


def writers(name):
    """The processes fetching NAME that lm did not start: the one named in the process list, or whatever holds its part files."""
    pid = outside(set()).get(name)
    if pid:
        return [pid]
    parts = hf_parts().get(name, [])
    if not parts:
        return []
    p = subprocess.run(["/usr/sbin/lsof", "-t", "--", *parts], capture_output=True, text=True, timeout=20)
    return [int(x) for x in p.stdout.split()]


def adopt(name):
    """Take over a download lm did not start: stop whatever fetches it, and give it a record so every verb works on it."""
    r = next((r for r in rows() if r["name"] == name), None)
    if not r or name in records() or name == "ollama-unfinished":
        return
    if r["status"] == "running":
        for pid in writers(name):
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGTERM)
        for _ in range(50):
            if not writers(name):
                break
            time.sleep(0.1)
    save({"name": name, "store": r["store"], "include": [], "status": "interrupted", "done": r["done"], "total": 0, "pid": 0,
          "started": time.time()})


def halt(name, status):
    """Stop the download of NAME, whoever started it, and record why. Returns "" on success, else what went wrong."""
    adopt(name)
    rec = records().get(name)
    if not rec:
        return f"no download of {name}"
    if rec["status"] == "running":
        try:
            os.killpg(rec["pid"], signal.SIGTERM)       # the worker leads its group, so `hf` stops with it
        except ProcessLookupError:
            pass
        for _ in range(50):
            if not alive(rec):
                break
            time.sleep(0.1)
        if alive(rec):
            return f"{name} did not stop"
    rec["status"] = status
    save(rec)
    return ""


def pause(name, as_json):
    if records().get(name, {}).get("status") != "running" and name in records():
        return fail(f"{name} is not downloading", as_json, "not_running")
    why = halt(name, "paused")
    if why:
        return fail(why, as_json, "not_found")
    print(json.dumps({"ok": True, "name": name}) if as_json else
          f"paused {name}; lm download resume {name} continues it")
    return 0


def resume(name, as_json):
    if not any(r["name"] == name and r["status"] == "running" for r in rows()):
        adopt(name)
    old = records().get(name)
    if not old or old["status"] in ("running", "done"):
        return fail(f"{name} is not paused", as_json, "not_paused")
    return start(name, [], as_json)


def stop(name, yes, as_json):
    """Cancel a download: stop it, forget it and delete what had arrived but was not finished."""
    if name == "ollama-unfinished":     # no name is known for these files, so there is nothing to stop, only to delete
        return clear([name], False, yes, as_json)
    row = next((r for r in rows() if r["name"] == name), None)
    if not row:
        return fail(f"no download of {name}", as_json, "not_found")
    if row["status"] == "done" or records().get(name, {}).get("status") == "done":
        # A finished model is deleted whole; lm cache asks (or takes --yes) the same way.
        if not yes and (as_json or not (sys.stdin.isatty() and sys.stdout.isatty())):
            return fail("add --yes to delete", as_json, "needs_yes")
        cmd = [sys.executable, os.path.join(HERE, "cache.py"), "clear", name] + (["--yes"] if yes else []) + (["--json"] if as_json else [])
        sys.stdout.flush()
        return subprocess.run(cmd).returncode
    if not yes:
        if as_json or not (sys.stdin.isatty() and sys.stdout.isatty()):
            return fail("stop deletes the unfinished data; add --yes", as_json, "needs_yes")
        if not confirm(f"Stop {name} and delete its unfinished data?"):
            print("  left as it was")
            return 0
    why = halt(name, "stopped")
    if why:
        return fail(why, as_json, "stop_failed")
    now = rows()
    kept_for = []
    if records()[name]["store"] == "ollama":
        kept_for = [r["name"] for r in now if r["store"] == "ollama" and r["status"] == "running"] or sharing(now, [name])
    with contextlib.redirect_stdout(io.StringIO()):
        code = 0 if kept_for else clear([name], False, True)
    if code:
        return code
    if kept_for:
        forget([name])
    print(json.dumps({"ok": True, "name": name, "kept_for": kept_for}) if as_json else
          f"stopped {name}; what arrived is kept, because {', '.join(kept_for)} may need it" if kept_for else
          f"stopped {name} and deleted its unfinished data")
    return 0


def sharing(now, names):
    """Other unfinished Ollama downloads of lm's. Ollama's part files carry no model name, so any may be theirs."""
    return [r["name"] for r in now if r["store"] == "ollama" and r["ours"] and r["status"] not in ("running", "done")
            and r["name"] not in names]


def forget(names):
    """Drop lm's record and log of each download."""
    for name in names:
        for suffix in (".json", ".log"):
            with contextlib.suppress(FileNotFoundError):
                os.unlink(os.path.join(state_dir(), slug(name) + suffix))


def clear(names, dry, yes, as_json=False):
    def fail(message, code="invalid_args"):
        return refuse(message, as_json, code)

    def say(text):
        if not as_json:
            print(text)

    def report(deleted):
        if as_json:
            print(json.dumps({"ok": True, "deleted": deleted, "frees_bytes": sum(files.values()), "files": len(files),
                              "downloads": [r["name"] for r in targets], "notes": notes}))
        return 0

    now = rows()
    if names:
        missing = [n for n in names if not any(r["name"] == n for r in now)]
        if missing:
            return fail(f"no download called {', '.join(missing)}; nothing was deleted")
        busy = [r["name"] for r in now if r["name"] in names and r["status"] == "running"]
        if busy and not yes and (as_json or not (sys.stdin.isatty() and sys.stdout.isatty())):
            return fail("add --yes to stop it and delete what arrived", "needs_yes")
        if busy and (yes or confirm(f"Stop {', '.join(busy)} and delete what arrived?")):
            for b in busy:     # stop ends the download and deletes what arrived, so there is nothing left to clear for it
                code = stop(b, True, as_json)
                if code:
                    return code
            names = [n for n in names if n not in busy]
            if not names:
                return 0
            now = rows()
        elif busy:
            print("  nothing deleted")
            return 0
    targets = [r for r in now if r["status"] != "running" and (not names or r["name"] in names)]
    files, notes = {}, []
    ollama_busy = any(r["store"] == "ollama" and r["status"] == "running" for r in now)
    if any(r["store"] == "ollama" and r["status"] != "done" for r in targets):
        if ollama_busy:
            notes.append("an Ollama pull is running, so Ollama's unfinished files are left until it ends")
            targets = [r for r in targets if r["store"] != "ollama" or r["status"] == "done"]
        elif names and sharing(now, names):
            notes.append(f"Ollama's unfinished files are kept, because {', '.join(sharing(now, names))} may need them")
        else:
            try:
                loose = loose_layers()
            except (OSError, UnicodeDecodeError) as err:
                return fail(f"nothing was deleted, because a manifest could not be read: {err}")
            if being_written(loose):
                return fail("Ollama's files were written in the last minute; wait, or stop what is writing them")
            files.update(loose)
    parts = hf_parts()
    for r in targets:
        if r["store"] == "huggingface" and r["status"] != "done":
            files.update({p: os.path.getsize(p) for p in parts.get(r["name"], [])})
    if not names:
        files.update({p: os.path.getsize(p) for left in hf_parts(spare=True).values() for p in left if not fresh([p])})
    for note in notes:
        say(f"  {note}")
    if not targets and not files:
        say("nothing to clear")
        return report(False)
    gain = sum(files.values())
    for r in targets:
        say(f"  {r['name']}  {r['status']}")
    say(f"\n  {len(targets)} to clear, {len(files)} unfinished files, frees {size_text(gain)}")
    if dry:
        return report(False)
    if files and not yes:
        if as_json or not (sys.stdin.isatty() and sys.stdout.isatty()):
            return fail("add --yes to delete", "needs_yes")
        sys.stdout.flush()
        if not confirm(f"Delete {len(files)} unfinished files and free {size_text(gain)}?"):
            print("  nothing deleted")
            return 0
    for p in files:
        with contextlib.suppress(FileNotFoundError):     # gone already, which is what was wanted
            os.unlink(p)
    forget([r["name"] for r in targets])
    say("  cleared")
    return report(True)


def progress(r):
    if r["status"] == "done":
        return size_text(r["total"] or r["done"])
    if r["total"]:
        return f"{size_text(r['done'])} of {size_text(r['total'])} ({min(100, 100 * r['done'] // r['total'])}%)"
    return size_text(r["done"])


def bar(r, width=20):
    """How far along, as blocks. Dotted when the total is unknown, as for another tool's pull."""
    full, empty, unknown = ("#", "-", ".") if ascii_only() else ("\u2588", "\u2591", "\u2504")
    if r["status"] == "done":
        return full * width
    if not r["total"]:
        return unknown * width
    filled = min(width, width * r["done"] // r["total"])
    return full * filled + empty * (width - filled)


def show_list(as_json):
    now = rows()
    if as_json:
        # Each read adds a reading, so a caller that polls gets "speed" (bytes a second) without watching.
        note_readings(now)
        print(json.dumps({"ok": True, "downloads": [dict(r, speed=speed_bps(r["name"]) if r["status"] == "running" else None) for r in now]}))
        return 0
    color = color_on()
    c = (lambda code, t: f"{code}{t}{RESET}") if color else (lambda code, t: t)
    print(c(BOLD + CYAN, "lm download") + " " + c(DIM, "· model downloads on this Mac"))
    if not now:
        print("\n  none · lm download start NAME")
        return 0
    for r in now:
        who = " · lm" if r["ours"] else " · another tool" if r["status"] == "running" else ""
        print(f"\n  {r['name']}  {c(DIM, r['status'] + who)}")
        shade = GREEN if r["status"] in ("running", "done") else DIM
        print(f"  {c(shade, bar(r))}  {progress(r)}")
        if r["note"] and r["status"] != "done":
            print("  " + c(DIM, r["note"][:160]))
    hint = "lm download -w watches"
    if any(r["status"] not in ("running", "done") for r in now):
        hint += " · resume NAME continues · clear discards unfinished data"
    print("\n  " + c(DIM, hint))
    return 0


# The live screen (lib/download-screen) asks these for its text.

RATE_SECS = 10      # the speed shown is the average over this long, so it does not jump with every reading


def readings():
    """{name: [[time, bytes done], ...]} as the screen saw them over the last RATE_SECS."""
    try:
        with open(os.path.join(state_dir(), "screen-readings")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def note_readings(now):
    """Add this reading of every running download, and drop what is too old or belongs to a restart."""
    before, at, kept = readings(), time.time(), {}
    for r in now:
        if r["status"] != "running":
            continue
        seen = [x for x in before.get(r["name"], []) if at - x[0] <= RATE_SECS and x[1] <= r["done"]]
        kept[r["name"]] = seen + [[at, r["done"]]]
    os.makedirs(state_dir(), exist_ok=True)
    path = os.path.join(state_dir(), "screen-readings")
    tmp = f"{path}.{os.getpid()}.tmp"       # its own file: two may read the list at the same time
    with open(tmp, "w") as f:
        json.dump(kept, f)
    os.replace(tmp, path)


def speed_bps(name):
    """How fast a download is arriving in bytes a second, or None until there are two readings a second apart."""
    seen = readings().get(name, [])
    if len(seen) < 2 or seen[-1][0] - seen[0][0] < 1:
        return None
    return (seen[-1][1] - seen[0][1]) / (seen[-1][0] - seen[0][0])


def speed(name):
    """How fast a download is arriving, as "12 MB/s", or "" until there are two readings a second apart."""
    bps = speed_bps(name)
    return "" if bps is None else size_text(bps) + "/s"


def screen_rows():
    """One line a download, `name<TAB>text`, in name order so the cursor stays on the same one."""
    now = sorted(rows(), key=lambda r: r["name"])
    note_readings(now)
    if not now:
        return ["-\t  no downloads · lm download start NAME"]
    wide = min(44, max(dwidth(r["name"]) for r in now))
    out = []
    for r in now:
        name = r["name"] if dwidth(r["name"]) <= wide else r["name"][:wide - 1] + "~"
        tone = GREEN if r["status"] in ("running", "done") else "\033[33m" if r["status"] == "paused" else DIM
        rate = speed(r["name"]) if r["status"] == "running" else ""
        out.append(f"{r['name']}\t{name}{' ' * (wide - dwidth(name))}  {tone}{r['status']:<11}{RESET} "
                   f"{tone}{bar(r, 16)}{RESET} {progress(r)}" + (f"  {rate}" if rate else ""))
    return out


def screen_header():
    running = sum(r["status"] == "running" for r in rows())
    return f"{BOLD}lm download{RESET} {DIM}· {running} running · updates every second{RESET}"


def screen_detail(key):
    r = next((r for r in rows() if r["name"] == key), None)
    if not r:
        return ["nothing selected"]
    who = "lm" if r["ours"] else "another tool"
    out = [f"{BOLD}{r['name']}{RESET}", f"store       {r['store']}", f"state       {r['status']}",
           f"progress    {progress(r)}", f"started by  {who}"]
    if r["status"] == "running":
        out.append(f"speed       {speed(r['name']) or 'measuring'}")
    if r["note"]:
        out.append(f"last error  {r['note'][:200]}")
    return out


def screen_flow(action, key):
    """Act on the highlighted row, asking first when something would be deleted. A key with nothing to do does nothing."""
    sys.path.insert(0, os.path.expanduser("~/.claude/scripts/tui"))
    import tuikit
    r = next((r for r in rows() if r["name"] == key), None)
    if not r or (action == "pause" and r["status"] != "running") or (action == "resume" and r["status"] in ("running", "done")):
        return 0
    if action == "delete":
        title = {"running": "Stop and delete?", "done": "Delete this model?"}.get(r["status"], "Delete the unfinished data?")
        if tuikit.dialog(title, [key, size_text(r["done"])], tuikit.choice(("y", "delete", tuikit.AMBER), ("n", "keep", tuikit.CYAN))) != "y":
            print("clear-screen", end="")
            return 0
    if action == "delete" and r["status"] == "done":
        p = subprocess.run([sys.executable, os.path.join(HERE, "cache.py"), "clear", key, "--yes"], capture_output=True, text=True)
        code, said = p.returncode, p.stderr
    else:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            code = (pause(key, False) if action == "pause" else start(key, [], False) if key not in records() and action == "resume"
                    else resume(key, False) if action == "resume" else stop(key, True, False))
        said = err.getvalue()
    if code:
        tuikit.notice(f"Could not {action}", textwrap.wrap(said.strip().removeprefix("lm download: ").removeprefix("lm cache: "), 64))
    print("clear-screen", end="")
    return 0


def screen_footer():
    sys.path.insert(0, os.path.expanduser("~/.claude/scripts/tui"))
    import tuikit
    return tuikit.legend([[("p", "pause", tuikit.CYAN), ("r", "resume", tuikit.GREEN), ("d", "delete", tuikit.AMBER)],
                          [("j/k", "move", tuikit.CYAN), ("q", "quit", tuikit.CYAN)]], words_width=8)


def watch():
    if not (sys.stdin.isatty() and sys.stdout.isatty() and shutil.which("fzf")):
        return show_list(False)
    os.execv("/bin/bash", ["bash", os.path.join(HERE, "download-screen")])


def usage():
    sc = Screen(color=color_on(), show_all="--all" in sys.argv, cmd_all="lm download -h --all")
    sc.title("lm download", "see model downloads, and start, stop or discard them")
    sc.section("USAGE")
    sc.row("usage", "lm download [list]", "progress of every download, lm's and others'")
    sc.row("usage", "lm download search WORDS", "find a build by part of its name, then fetch it")
    sc.row("usage", "lm download start NAME", "download in the background, or resume")
    sc.row("usage", "lm download -w", "live progress; p pauses, r resumes, d deletes")
    sc.row("usage", "lm download pause NAME", "stop for now; what arrived is kept")
    sc.row("usage", "lm download resume NAME", "continue a paused or cut-off one")
    sc.row("usage", "lm download stop NAME", "cancel it and delete what arrived; a finished model is deleted whole")
    sc.row("usage", "lm download clear [NAME...]", "delete unfinished data; with a name, stops a running one first")
    sc.section("EXAMPLES")
    sc.row("example", "lm download", "what is arriving")
    sc.row("example", "lm download search qwen3.6 mtp-q4", "every build with both in its name")
    sc.row("example", "lm download start qwen3.8:27b", "an Ollama tag; org/repo is Hugging Face")
    sc.row("example", "lm download -w", "watch it arrive")
    sc.row("example", "lm download pause qwen3.8:27b", "stop for now; resume carries on")
    sc.row("example", "lm download stop qwen3.8:27b", "cancel and delete the unfinished data")
    sc.row("example", "lm download clear --dry-run", "what clear would free")
    sc.section("OPTIONS")
    sc.row("option", "--include PATTERN", "Hugging Face: only matching files (repeat for more)")
    sc.row("option", "-w, --watch", "the live screen")
    sc.row("option", "--dry-run", "show what clear would delete")
    sc.row("option", "--yes", "stop or clear without asking (needed with no terminal)")
    sc.row("option", "--json", "one JSON object on stdout")
    sc.section("NOTES")
    sc.note("search looks through your models, popular ones and matches on both sites; your words are sent to them.")
    sc.note("Downloads started with ollama pull or hf download are listed too, and every command works on them.")
    sc.note("Ollama's unfinished files carry no model name, so they stay while another Ollama download is paused.")
    return "\n".join(sc.render())


def main(argv):
    if argv[:1] == ["_run"]:
        return run_worker(argv[1])
    hidden = {"_rows": lambda a: print("\n".join(screen_rows())), "_header": lambda a: print(screen_header()),
              "_detail": lambda a: print("\n".join(screen_detail(a[0]))), "_footer": lambda a: print(screen_footer()),
              "_flow": lambda a: screen_flow(a[0], a[1])}
    if argv[:1] and argv[0] in hidden:
        return hidden[argv[0]](argv[1:]) or 0
    if any(a in ("-h", "--help") for a in argv):
        print(usage())
        return 0
    include, flags, words = [], set(), []
    as_json = "--json" in argv
    it = iter(argv)
    for a in it:
        if a == "--include":
            value = next(it, None)
            if value is None:
                return fail("--include needs a pattern, such as --include '*.safetensors'", as_json)
            include.append(value)
        elif a.startswith("-"):
            flags.add(a)
        else:
            words.append(a)
    verb = words.pop(0) if words else "list"
    allowed = {"list": {"--json", "-w", "--watch"}, "start": {"--json"}, "pause": {"--json"}, "resume": {"--json"},
               "stop": {"--json", "--yes"}, "clear": {"--dry-run", "--yes", "--json"}, "search": {"--json"}}
    if verb not in allowed:
        return fail(f"unexpected '{verb}' (lm download -h)", as_json)
    if flags - allowed[verb]:
        return fail(f"unexpected '{' '.join(sorted(flags - allowed[verb]))}' (lm download -h)", as_json)
    if include and verb != "start":
        return fail("--include goes with start", as_json)
    if verb == "list":
        if words:
            return fail(f"unexpected '{words[0]}' (lm download -h)", as_json)
        return watch() if "-w" in flags or "--watch" in flags else show_list(as_json)
    if verb == "search":
        import browse     # here, not at the top: searching is the only command that reads the model sites
        return browse.search_builds(words, as_json)
    if verb == "clear":
        return clear(words, "--dry-run" in flags, "--yes" in flags, as_json)
    if len(words) != 1:
        return fail(f"{verb} takes one model name (lm download -h)", as_json)
    if verb == "start":
        return start(words[0], include, as_json)
    if verb == "stop":
        return stop(words[0], "--yes" in flags, as_json)
    return pause(words[0], as_json) if verb == "pause" else resume(words[0], as_json)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
