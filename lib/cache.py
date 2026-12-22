#!/usr/bin/env python3
"""Shows the model files lm keeps on this Mac, which of them it still uses, and deletes the ones you choose.

Two stores hold them: Ollama's model folder and the Hugging Face cache. An entry is "in use"
when a setting names it or lm's own code loads it; everything else is free to go.

Usage: lm cache [list] [--json]
       lm cache clear [NAME...] [--also-used] [--dry-run] [--yes] [--json]
       lm cache keep NAME... [--off] [--json]

A kept entry is deleted only by its own name; no clear of everything unused, or of everything, takes it.
Deleting is permanent (moving 100 GB to the Trash would free nothing). Hugging Face may keep a
large file in hub/blobs, shared between repos, with only a link in the repo folder, so sizes
follow those links and a shared file is deleted only when no remaining entry points at it.
"""
import glob
import importlib
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import models  # noqa: E402
from helpfmt import BOLD, CYAN, DIM, RESET, YELLOW, Screen, color_on, dwidth  # noqa: E402
from style import home  # noqa: E402
size_text = importlib.import_module("model-table").size_text

MODEL_KEYS = {"WARM_MODEL": "small tier", "BIG_MODEL": "big tier", "CODE_MODEL": "code tier",
              "SWEEP_MODEL": "sweep tier", "VISION_MODEL": "vision", "UI_VISION_MODEL": "see diff",
              "UI_VISION_MLX": "lm read / see", "RAG_EMBED_MODEL": "lm rag", "OPENCODE_SMALL_MODEL": "lm opencode"}
# Which command a repo named in a source file belongs to; any other file is shown by its path.
FILE_LABELS = {"lib/hear.py": "lm hear", "lib/voiceprint.py": "lm hear voices", "imagine-kit/kit.py": "lm studio",
               "bin/see": "lm read / see", "bin/lm": "lm read / see", "lib/models.py": "lm read / see",
               "config.sh": "lm read / see"}
# Repos a library picks by itself, so no lm file spells them: repo -> (what has to be there, label).
LIBRARY_PICKS = {
    "black-forest-labs/FLUX.2-klein-4B": ("bin/imagine", "lm imagine"),
    "Qwen/Qwen2.5-7B": ("lib/hear.py", "lm hear tokenizer"),
    "mlx-community/sam3-image": ("imagine-kit/sam_count.py", "lm studio finger check"),
}
DOWNLOADING = "downloading now"       # such an entry is never deleted
KEPT = "kept by you"                  # deleted only when it is named
REPO_RE = re.compile(r"(?<![\w./-])([A-Za-z0-9][\w-]*/[A-Za-z0-9][\w.-]*[A-Za-z0-9])")


def hf_home():
    return os.environ.get("HF_HOME") or os.path.expanduser("~/.cache/huggingface")


def hub_dir():
    return os.environ.get("HF_HUB_CACHE") or os.path.join(hf_home(), "hub")


def ollama_dir():
    return os.environ.get("OLLAMA_MODELS") or os.path.expanduser("~/.ollama/models")


# What is on disk. Every entry carries `files`, {real path: bytes}, so shared files are counted
# once in a total and only deleted when nothing left behind still needs them.

def walk_files(folder, shared_root):
    """The files a cache folder holds or links to in the shared blob store."""
    files = {}
    for base, _, names in os.walk(folder):
        for n in names:
            p = os.path.join(base, n)
            if os.path.islink(p):
                real = os.path.realpath(p)
                if real.startswith(shared_root + os.sep) and os.path.isfile(real):
                    files[real] = os.path.getsize(real)
            else:
                files[p] = os.lstat(p).st_size
    return files


def hf_entries():
    hub = hub_dir()
    shared = os.path.realpath(os.path.join(hub, "blobs"))
    out = []
    for folder in sorted(glob.glob(os.path.join(hub, "*s--*"))):
        kind, _, slug = os.path.basename(folder).partition("--")
        if kind not in ("models", "datasets", "spaces"):
            continue
        out.append({"name": slug.replace("--", "/"), "store": "huggingface", "path": folder,
                    "files": walk_files(folder, shared)})
    linked = {p for e in out for p in e["files"]}
    orphans = {}
    for base, _, names in os.walk(shared):
        for n in names:
            p = os.path.join(base, n)
            if not n.startswith(".") and not n.endswith((".lock", ".refs")) and p not in linked:
                orphans[p] = os.path.getsize(p)
    if orphans:
        out.append({"name": "orphaned-blobs", "store": "huggingface", "path": shared, "files": orphans})
    xet = os.path.join(hf_home(), "xet")
    if os.path.isdir(xet):
        out.append({"name": "xet-download-cache", "store": "huggingface", "path": xet,
                    "files": walk_files(xet, shared)})
    return out


def ollama_entries():
    base = os.path.join(ollama_dir(), "manifests")
    out = []
    for folder, _, names in os.walk(base):
        for tag in names:
            path = os.path.join(folder, tag)
            try:
                with open(path) as f:
                    doc = json.load(f)
                parts = os.path.relpath(path, base).split(os.sep)
                reg, mid = parts[0], parts[1:-1]
                if reg == "registry.ollama.ai":
                    model = "/".join(mid[1:] if mid[0] == "library" else mid)
                else:
                    model = "/".join([reg] + mid)
                files = {os.path.join(ollama_dir(), "blobs", layer["digest"].replace(":", "-")): layer.get("size", 0)
                         for layer in [doc.get("config")] + doc.get("layers", []) if layer}
            except (OSError, ValueError, KeyError, IndexError):
                continue
            out.append({"name": models.bare(f"{model}:{tag}"), "store": "ollama", "path": path, "files": files})
    return out


# Who uses what.

def source_files():
    for pattern in ("config.sh", "bin/*", "lib/*", "imagine-kit/*.py"):
        for p in glob.glob(os.path.join(ROOT, pattern)):
            ext = os.path.splitext(p)[1]
            if os.path.isfile(p) and ext in ("", ".py", ".sh") and os.path.basename(p) != "cache.py":
                yield p


def kept():
    """The entries the owner said to keep: the setting models.keep."""
    import settings       # not at the top: lm rc borrows confirm() under a Python without tomllib
    text = settings.resolve(settings.rows_by_key()["models.keep"], settings.read_file())[0]
    return [models.bare(n.strip()) for n in text.split(",") if n.strip()]


def keep(rows, names, off, as_json):
    """Keep these entries through every bulk clear, or stop keeping them."""
    names = [models.bare(n) for n in names]
    now = kept()
    known = set(now) if off else {e["name"] for e in rows}
    missing = [n for n in names if n not in known]
    if missing or not names:
        message = f"{', '.join(missing)} is not kept" if missing and off else f"no cache entry called {', '.join(missing)}; lm cache lists them" if missing else "name what to keep; lm cache lists the entries"
        print(json.dumps({"ok": False, "code": "invalid_args", "message": message}) if as_json else f"lm cache: {message}",
              file=sys.stdout if as_json else sys.stderr)
        return 2
    now = [n for n in now if n not in names] if off else now + [n for n in dict.fromkeys(names) if n not in now]
    import settings
    data = settings.read_file()
    data.setdefault("models", {})["keep"] = ", ".join(now)
    settings.write_file(data)
    print(json.dumps({"ok": True, "kept": now}) if as_json else "kept: " + (", ".join(now) or "none"))
    return 0


def users():
    """{model name or repo id: [who uses it]}, read from the settings and from lm's own code."""
    found = {}

    def add(name, label):
        labels = found.setdefault(models.bare(name.removeprefix("mlx:").removeprefix("ollama/")), [])
        if label not in labels:
            labels.append(label)

    cfg = models.config()
    for key, label in MODEL_KEYS.items():
        add(cfg[key], label)
    add(cfg["IMAGINE_MODEL"], "lm imagine")
    for name in kept():
        add(name, KEPT)
    for name in models.installed_ollama(cfg):
        if models.tuned(name):
            add(name, f"lm opencode -m {name.split(':')[0]}")
    try:
        p = subprocess.run([sys.executable, os.path.join(HERE, "settings.py"), "list", "--json"],
                           capture_output=True, text=True, timeout=20)
        for row in json.loads(p.stdout):
            if row.get("source") != "default" and isinstance(row.get("value"), str):
                add(row["value"], f"setting {row['key']}")
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    for path in source_files():
        rel = os.path.relpath(path, ROOT)
        try:
            with open(path, errors="ignore") as f:
                for repo in set(REPO_RE.findall(f.read())):
                    add(repo, FILE_LABELS.get(rel, rel))
        except OSError:
            continue
    for repo, (needs, label) in LIBRARY_PICKS.items():
        if os.path.exists(os.path.join(ROOT, needs)):
            add(repo, label)
    import download      # here, not at the top: download.py imports this module
    for repo in download.active_repos():
        add(repo, DOWNLOADING)
    return found


def entries():
    """Every cache entry, biggest first, each with its size and who uses it."""
    used = users()
    out = ollama_entries() + hf_entries()
    for e in out:
        e["bytes"] = sum(e["files"].values())
        e["used_by"] = used.get(e["name"], [])
    return sorted(out, key=lambda e: (-e["bytes"], e["name"]))


def total(rows):
    files = {}
    for e in rows:
        files.update(e["files"])
    return sum(files.values())


def freed(targets, everything):
    """Bytes a delete gives back: shared files stay while an entry that is kept points at them."""
    keep = {p for e in everything if e not in targets for p in e["files"]}
    files = {p: n for e in targets for p, n in e["files"].items() if p not in keep}
    return sum(files.values())


def public(e):
    return {"name": e["name"], "store": e["store"], "path": e["path"], "bytes": e["bytes"],
            "in_use": bool(e["used_by"]), "used_by": e["used_by"]}


def table(rows, color):
    """Each entry on one line with its full path under it, so the path can be copied."""
    c = (lambda code, t: f"{code}{t}{RESET}") if color else (lambda code, t: t)
    pad = lambda t, w: t + " " * (w - dwidth(t))
    names = max([4] + [dwidth(e["name"]) for e in rows])
    out = [c(DIM, f"  {pad('NAME', names)}  {'SIZE':>7}  {'STORE':<11}  USED BY")]
    for e in rows:
        who = ", ".join(e["used_by"]) or "-"
        out.append(f"  {pad(e['name'], names)}  {size_text(e['bytes']):>7}  {e['store']:<11}  {who}")
        out.append("      " + c(DIM, home(e["path"])))
    return out


def show_list(rows, as_json):
    used = [e for e in rows if e["used_by"]]
    unused = [e for e in rows if not e["used_by"]]
    if as_json:
        print(json.dumps({"ok": True, "total_bytes": total(rows), "unused_bytes": freed(unused, rows),
                          "entries": [public(e) for e in rows]}))
        return 0
    color = color_on()
    c = (lambda code, t: f"{code}{t}{RESET}") if color else (lambda code, t: t)
    out = [c(BOLD + CYAN, "lm cache") + " " + c(DIM, f"· model files on this Mac, {size_text(total(rows))}")]
    for title, part in (("IN USE", used), ("NOT IN USE", unused)):
        if part:
            out += ["", c(YELLOW, title) + " " + c(DIM, f"· {len(part)}, {size_text(total(part))}")] + table(part, color)
    if not rows:
        out += ["", "  nothing cached"]
    if unused:
        out += ["", "  " + c(DIM, f"lm cache clear   frees {size_text(freed(unused, rows))}")]
    print("\n".join(out))
    return 0


# Deleting.

def remove_ollama(name):
    """Ask Ollama to remove the model, starting its server first if it is down."""
    fake = os.environ.get("LM_CACHE_OLLAMA_RM")     # the test's stand-in, so it never touches real models
    script = 'source "$1/config.sh"; source "$1/bin/_lib.sh"; ollama_ensure && ollama rm "$2"'
    cmd = [fake, name] if fake else ["bash", "-c", script, "_", ROOT, name]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if p.returncode != 0:
        raise OSError((p.stderr or p.stdout).strip()[-200:] or "the Ollama server did not start")


def delete(targets, everything):
    """Delete the targets and return the failures as (name, reason); one failure does not stop the rest."""
    hub = hub_dir()
    shared = os.path.realpath(os.path.join(hub, "blobs"))
    keep = {p for e in everything if e not in targets for p in e["files"]}
    failed = []
    for e in targets:
        try:
            if e["store"] == "ollama":
                remove_ollama(e["name"])
                continue
            if e["path"] != shared:
                if os.path.islink(e["path"]):
                    os.unlink(e["path"])
                else:
                    shutil.rmtree(e["path"])
                shutil.rmtree(os.path.join(hub, ".locks", os.path.basename(e["path"])), ignore_errors=True)
            for p in e["files"]:
                if p.startswith(shared + os.sep) and p not in keep and os.path.exists(p):
                    os.unlink(p)
                    for side in (p + ".lock", p + ".refs"):
                        if os.path.exists(side):
                            os.unlink(side)
        except (OSError, subprocess.SubprocessError) as err:
            failed.append((e["name"], str(err)))
    return failed


def confirm(question):
    """The gcc yes/no prompt (tui_confirm). Anything but a clear yes, a missing library included, is no."""
    script = 'source "$HOME/.claude/scripts/tui/pick.sh" || exit 1; tui_confirm "$1"'
    try:
        return subprocess.run(["bash", "-c", script, "_", question]).returncode == 0
    except (OSError, KeyboardInterrupt):
        return False


def clear(rows, names, also_used, dry, yes, as_json):
    def fail(code, message):
        print(json.dumps({"ok": False, "code": code, "message": message}) if as_json else f"lm cache: {message}",
              file=sys.stdout if as_json else sys.stderr)
        return 2

    if names and also_used:
        return fail("invalid_args", "give names or --also-used, not both")
    if names:
        missing = [n for n in names if not any(e["name"] == models.bare(n) for e in rows)]
        if missing:
            return fail("invalid_args", f"no cache entry called {', '.join(missing)}; lm cache lists them")
        wanted = {models.bare(n) for n in names}
        targets = [e for e in rows if e["name"] in wanted]
        busy = [e["name"] for e in targets if DOWNLOADING in e["used_by"]]
        if busy:
            return fail("invalid_args", f"{', '.join(busy)} is still downloading; lm download stop ends it")
    else:
        targets = [e for e in rows if (also_used or not e["used_by"]) and not {DOWNLOADING, KEPT} & set(e["used_by"])]
    gain = freed(targets, rows)
    report = {"ok": True, "deleted": False, "frees_bytes": gain, "entries": [public(e) for e in targets]}
    if not targets:
        print(json.dumps(report) if as_json else "nothing to delete")
        return 0
    in_use = [e for e in targets if e["used_by"]]
    interactive = sys.stdin.isatty() and sys.stdout.isatty() and not as_json
    if not as_json:
        print("\n".join(table(targets, color_on())))
        print(f"\n  {len(targets)} to delete for good, frees {size_text(gain)}")
        if in_use:
            print(f"  {len(in_use)} of them are in use; lm has to download or rebuild them before those commands work")
    if dry:
        if as_json:
            print(json.dumps(report))
        return 0
    if not yes:
        if not interactive:
            return fail("needs_yes", "add --yes to delete")
        sys.stdout.flush()
        if not confirm(f"Delete {len(targets)} for good and free {size_text(gain)}?"):
            print("  nothing deleted")
            return 0
    failed = delete(targets, rows)
    if as_json:
        print(json.dumps(dict(report, ok=not failed, deleted=True,
                              failed=[{"name": n, "message": m} for n, m in failed])))
    else:
        for n, m in failed:
            print(f"lm cache: could not delete {n}: {m}", file=sys.stderr)
        print(f"  deleted {len(targets) - len(failed)} of {len(targets)}")
    return 1 if failed else 0


def usage():
    sc = Screen(color=color_on(), show_all="--all" in sys.argv, cmd_all="lm cache -h --all")
    sc.title("lm cache", "the model files on this Mac: what uses them, where they are, delete them")
    sc.section("USAGE")
    sc.row("usage", "lm cache [list]", "every entry with its size, user and path")
    sc.row("usage", "lm cache clear [NAME...]", "delete those entries, or every unused one")
    sc.row("usage", "lm cache keep NAME...", "delete it only when it is named")
    sc.section("EXAMPLES")
    sc.row("example", "lm cache", "what is taking the space")
    sc.row("example", "lm cache clear --dry-run", "what clear would delete")
    sc.row("example", "lm cache clear qwen3.8:27b", "delete one entry, after a yes")
    sc.row("example", "lm cache clear --also-used --dry-run", "what deleting every model would free")
    sc.section("OPTIONS")
    sc.row("option", "--also-used", "clear the models in use too, except the ones you keep")
    sc.row("option", "--off", "with keep: stop keeping it")
    sc.row("option", "--dry-run", "show what clear would delete")
    sc.row("option", "--yes", "delete without asking (needed with no terminal)")
    sc.row("option", "--json", "one JSON object on stdout")
    sc.section("NOTES")
    sc.note("Deleting is permanent. With no name, clear removes only what no setting or command uses.")
    return "\n".join(sc.render())


def main(argv):
    if any(a in ("-h", "--help") for a in argv):
        print(usage())
        return 0
    flags = {a for a in argv if a.startswith("-")}
    words = [a for a in argv if not a.startswith("-")]
    verb = words.pop(0) if words else "list"
    allowed = {"list": {"--json"}, "clear": {"--json", "--also-used", "--dry-run", "--yes"}, "keep": {"--json", "--off"}}
    if verb not in allowed or flags - allowed[verb] or (verb == "list" and words):
        bad = " ".join(sorted(flags - allowed.get(verb, set()))) or " ".join([verb] + words)
        message = f"unexpected '{bad}' (lm cache -h)"
        print(json.dumps({"ok": False, "code": "invalid_args", "message": message}) if "--json" in flags else f"lm cache: {message}",
              file=sys.stdout if "--json" in flags else sys.stderr)
        return 2
    rows = entries()
    if verb == "list":
        return show_list(rows, "--json" in flags)
    if verb == "keep":
        return keep(rows, words, "--off" in flags, "--json" in flags)
    return clear(rows, words, "--also-used" in flags, "--dry-run" in flags, "--yes" in flags, "--json" in flags)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
