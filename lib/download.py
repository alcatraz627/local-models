#!/usr/bin/env python3
"""Shows the model downloads on this Mac, and starts, stops and discards them.

A download lm starts runs in the background, survives a closed terminal and retries by itself.
Downloads started another way (`ollama pull`, `hf download`) are shown too, and left alone.

Usage: lm download [list] [--json]
       lm download start NAME [--include PATTERN]... [--json]
       lm download stop NAME
       lm download clear [NAME...] [--dry-run] [--yes]

A NAME with a "/" and no ":" is a Hugging Face repo; anything else is an Ollama tag. Ollama is
reached over its HTTP API only, because a bare `ollama` command can start the desktop app. An
Ollama layer counts as unfinished when no manifest mentions it, so nothing of Ollama's is deleted
while any pull runs or when a manifest cannot be read.
"""
import fnmatch
import glob
import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from cache import confirm, hub_dir, ollama_dir, ollama_entries, size_text  # noqa: E402
import models  # noqa: E402
from helpfmt import BOLD, CYAN, DIM, RESET, Screen, color_on, dwidth  # noqa: E402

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
    tmp = record_path(rec["name"]) + ".tmp"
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
             if r["store"] == "ollama" and r["status"] in ("stopped", "failed")]
    return not any(newest <= stopped + 2 for stopped in stops)


def hf_parts():
    """{repo: [its unfinished files]} across the Hugging Face cache."""
    out = {}
    for p in glob.glob(os.path.join(hub_dir(), "models--*", "blobs", "*.incomplete")):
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
        elif not pulls:
            out.append(row("ollama-unfinished", "ollama", "running" if being_written(loose) else "unfinished", False,
                           sum(loose.values())))
    order = {"running": 0, "interrupted": 1, "failed": 1, "stopped": 1, "unfinished": 1, "unknown": 1, "done": 2}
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
    rec["pid"] = proc.pid
    save(rec)
    used = footprint()
    if as_json:
        print(json.dumps({"ok": True, "name": name, "store": store, "pid": proc.pid, "log": log, "used_bytes": used}))
        return 0
    print(f"downloading {name} in the background; lm download shows progress")
    print(f"  models on disk now: {size_text(used)}" + (" (over the 150 GB target)" if used > 150e9 else ""))
    return 0


def stop(name, as_json):
    rec = records().get(name)
    if not rec or rec["status"] != "running":
        if any(r["name"] == name and r["status"] == "running" for r in rows()):
            return fail(f"{name} was not started by lm, so it is left running; stop it where you started it", as_json,
                        "not_ours")
        return fail(f"no download of {name} is running", as_json, "not_running")
    try:
        os.killpg(rec["pid"], signal.SIGTERM)       # the worker leads its group, so `hf` stops with it
    except ProcessLookupError:
        pass
    for _ in range(50):
        if not alive(rec):
            break
        time.sleep(0.1)
    if alive(rec):
        return fail(f"{name} did not stop", as_json, "stop_failed")
    rec["status"] = "stopped"
    save(rec)
    print(json.dumps({"ok": True, "name": name}) if as_json else
          f"stopped {name}; what arrived is kept, and lm download start {name} resumes")
    return 0


def clear(names, dry, yes):
    now = rows()
    if names:
        missing = [n for n in names if not any(r["name"] == n for r in now)]
        if missing:
            return fail(f"no download called {', '.join(missing)}; nothing was deleted")
        busy = [r["name"] for r in now if r["name"] in names and r["status"] == "running"]
        if busy:
            return fail(f"{', '.join(busy)} is still downloading; stop it first. Nothing was deleted")
    targets = [r for r in now if r["status"] != "running" and (not names or r["name"] in names)]
    files, notes = {}, []
    ollama_busy = any(r["store"] == "ollama" and r["status"] == "running" for r in now)
    if any(r["store"] == "ollama" and r["status"] != "done" for r in targets):
        if ollama_busy:
            notes.append("an Ollama pull is running, so Ollama's unfinished files are left until it ends")
            targets = [r for r in targets if r["store"] != "ollama" or r["status"] == "done"]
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
    for note in notes:
        print(f"  {note}")
    if not targets:
        print("nothing to clear")
        return 0
    gain = sum(files.values())
    for r in targets:
        print(f"  {r['name']}  {r['status']}")
    print(f"\n  {len(targets)} to clear, {len(files)} unfinished files, frees {size_text(gain)}")
    if dry:
        return 0
    if files and not yes:
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            return fail("nothing deleted: pass --yes to delete without being asked")
        sys.stdout.flush()
        if not confirm(f"Delete {len(files)} unfinished files and free {size_text(gain)}?"):
            print("  nothing deleted")
            return 0
    for p in files:
        os.unlink(p)
    for r in targets:
        for suffix in (".json", ".log"):
            path = os.path.join(state_dir(), slug(r["name"]) + suffix)
            if os.path.exists(path):
                os.unlink(path)
    print("  cleared")
    return 0


def progress(r):
    if r["status"] == "done":
        return size_text(r["total"] or r["done"])
    if r["total"]:
        return f"{size_text(r['done'])} of {size_text(r['total'])} ({min(100, 100 * r['done'] // r['total'])}%)"
    return size_text(r["done"])


def show_list(as_json):
    now = rows()
    if as_json:
        print(json.dumps({"ok": True, "downloads": now}))
        return 0
    color = color_on()
    c = (lambda code, t: f"{code}{t}{RESET}") if color else (lambda code, t: t)
    print(c(BOLD + CYAN, "lm download") + " " + c(DIM, "· model downloads on this Mac"))
    if not now:
        print("\n  none · lm download start NAME")
        return 0
    pad = lambda t, w: t + " " * (w - dwidth(t))
    names = max([4] + [dwidth(r["name"]) for r in now])
    states = max([5] + [len(r["status"]) for r in now])
    got = max([8] + [len(progress(r)) for r in now])
    print("\n" + c(DIM, f"  {pad('NAME', names)}  {pad('STATE', states)}  {pad('PROGRESS', got)}  STARTED BY"))
    for r in now:
        who = "lm" if r["ours"] else "another tool" if r["status"] == "running" else "-"
        print(f"  {pad(r['name'], names)}  {pad(r['status'], states)}  {pad(progress(r), got)}  {who}")
        if r["note"] and r["status"] != "done":
            print("      " + c(DIM, r["note"][:160]))
    if any(r["status"] not in ("running", "done") for r in now):
        print("\n  " + c(DIM, "lm download start NAME resumes · lm download clear discards unfinished data"))
    return 0


def usage():
    sc = Screen(color=color_on(), show_all="--all" in sys.argv, cmd_all="lm download -h --all")
    sc.title("lm download", "see model downloads, and start, stop or discard them")
    sc.section("USAGE")
    sc.row("usage", "lm download [list]", "progress of every download, lm's and others'")
    sc.row("usage", "lm download start NAME", "download in the background, or resume")
    sc.row("usage", "lm download stop NAME", "stop one lm started; what arrived is kept")
    sc.row("usage", "lm download clear [NAME...]", "delete unfinished data, never finished models")
    sc.section("EXAMPLES")
    sc.row("example", "lm download", "what is arriving")
    sc.row("example", "lm download start qwen3.8:27b", "an Ollama tag; org/repo is Hugging Face")
    sc.row("example", "lm download clear --dry-run", "what clear would free")
    sc.section("OPTIONS")
    sc.row("option", "--include PATTERN", "Hugging Face: only matching files (repeat for more)")
    sc.row("option", "--dry-run", "show what clear would delete")
    sc.row("option", "--yes", "delete without asking (needed with no terminal)")
    sc.row("option", "--json", "one JSON object on stdout, for list, start and stop")
    sc.section("NOTES")
    sc.note("A download lm did not start is left alone. Finished models are listed and removed by lm cache.")
    sc.note("Ollama's unfinished layers carry no model name, so clearing one Ollama download clears them all.")
    return "\n".join(sc.render())


def main(argv):
    if argv[:1] == ["_run"]:
        return run_worker(argv[1])
    if any(a in ("-h", "--help") for a in argv):
        print(usage())
        return 0
    include, flags, words = [], set(), []
    it = iter(argv)
    for a in it:
        if a == "--include":
            value = next(it, None)
            if value is None:
                return fail("--include needs a pattern, such as --include '*.safetensors'")
            include.append(value)
        elif a.startswith("-"):
            flags.add(a)
        else:
            words.append(a)
    verb = words.pop(0) if words else "list"
    allowed = {"list": {"--json"}, "start": {"--json"}, "stop": {"--json"}, "clear": {"--dry-run", "--yes"}}
    if verb not in allowed:
        return fail(f"unexpected '{verb}' (lm download -h)")
    if flags - allowed[verb]:
        return fail(f"unexpected '{' '.join(sorted(flags - allowed[verb]))}' (lm download -h)")
    if include and verb != "start":
        return fail("--include goes with start")
    as_json = "--json" in flags
    if verb == "list":
        return fail(f"unexpected '{words[0]}' (lm download -h)", as_json) if words else show_list(as_json)
    if verb == "clear":
        return clear(words, "--dry-run" in flags, "--yes" in flags)
    if len(words) != 1:
        return fail(f"{verb} takes one model name (lm download -h)", as_json)
    return start(words[0], include, as_json) if verb == "start" else stop(words[0], as_json)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
