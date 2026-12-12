#!/usr/bin/env python3
"""Finds models online, shows their sizes, and lets you download one and give it a job in lm.

Two places are built in: the Ollama library and Hugging Face. You can add a Hugging Face author
or an Ollama user of your own as a further source.

Usage: lm browse [QUERY] [--source SPEC] [--json]
       lm browse tags NAME [--json]
       lm browse sources [add SPEC | remove SPEC]

A SPEC is ollama, hf, hf:AUTHOR or ollama:USER. Hugging Face has a JSON API. Ollama has none, so
its web pages are read; if their layout changes, the answer is an error, never an empty list
passed off as "nothing found". Your search words are sent to the sites you search.
"""
import html
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import models  # noqa: E402
from cache import hub_dir, ollama_entries, size_text  # noqa: E402
from helpfmt import BOLD, CYAN, DIM, GREEN, RESET, Screen, color_on, dwidth  # noqa: E402

OLLAMA = os.environ.get("LM_BROWSE_OLLAMA") or "https://ollama.com"
HF = os.environ.get("LM_BROWSE_HF") or "https://huggingface.co"
BUILT_IN = ["ollama", "hf"]
# The jobs a downloaded model can be given, each a setting lm already has.
ROLES = {"code": "models.code", "big": "models.big", "small": "models.small", "sweep": "models.sweep",
         "vision": "models.vision"}
CONFIG_KEY = {"code": "CODE_MODEL", "big": "BIG_MODEL", "small": "WARM_MODEL", "sweep": "SWEEP_MODEL",
              "vision": "VISION_MODEL"}
QUANT_RE = re.compile(r"[-._]((?:I?Q\d\w*?)|BF16|F16|F32)(?:-\d{5}-of-\d{5})?\.gguf$", re.I)


class Unreadable(Exception):
    """A source that could not be reached or whose answer could not be understood."""


def fetch(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "lm-browse"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        host = urllib.parse.urlsplit(url).netloc
        raise Unreadable(f"{host} has no model or user by that name" if e.code == 404 else f"{host} answered {e.code}")
    except (OSError, urllib.error.URLError) as e:
        raise Unreadable(f"could not reach {urllib.parse.urlsplit(url).netloc}: {e}")


def fetch_json(url):
    try:
        return json.loads(fetch(url))
    except ValueError:
        raise Unreadable(f"{urllib.parse.urlsplit(url).netloc} did not answer with JSON")


# Sources.

def sources_file():
    return os.environ.get("LM_SOURCES_FILE") or os.path.expanduser("~/.config/lm/sources")


def own_sources():
    try:
        with open(sources_file()) as f:
            return [line.strip() for line in f if line.strip()]
    except OSError:
        return []


def valid_source(spec):
    return spec in BUILT_IN or bool(re.fullmatch(r"(hf|ollama):[\w.-]+", spec))


def sources(argv):
    if not argv:
        for s in BUILT_IN:
            print(f"  {s:24} built in")
        for s in own_sources():
            print(f"  {s:24} yours")
        print(f"\n  lm browse sources add hf:AUTHOR · yours are kept in {sources_file()}")
        return 0
    if len(argv) != 2 or argv[0] not in ("add", "remove") or not valid_source(argv[1]):
        return fail("sources takes add or remove and a source: hf:AUTHOR or ollama:USER")
    verb, spec = argv
    mine = [s for s in own_sources() if s != spec]
    if verb == "add" and spec not in BUILT_IN:
        mine.append(spec)
    elif spec in BUILT_IN:
        return fail(f"{spec} is built in")
    os.makedirs(os.path.dirname(sources_file()), exist_ok=True)
    with open(sources_file(), "w") as f:
        f.write("".join(s + "\n" for s in mine))
    print(f"{'added' if verb == 'add' else 'removed'} {spec}")
    return 0


# Searching.

def model(kind, name, note="", pulls="", source=""):
    return {"kind": kind, "name": name, "note": note, "pulls": pulls, "source": source}


def search_ollama(query, user=""):
    """Models in the Ollama library, or one user's."""
    url = f"{OLLAMA}/{user}" if user else f"{OLLAMA}/search?q={urllib.parse.quote(query)}"
    page = fetch(url)
    out = []
    cards = re.split(r"(?=<a href=\"/[\w./-]+\"[^>]*class=\"group)", page)[1:]
    # An empty search says so in words. No cards and no such words means the page is not the shape lm reads.
    if not cards and "No models found" not in page:
        raise Unreadable("the Ollama page could not be read; its layout may have changed")
    for block in cards:
        path = re.match(r"<a href=\"/([\w./-]+)\"", block).group(1)
        name = path.removeprefix("library/")
        if user and not name.startswith(user + "/"):
            continue
        if user and query and query.lower() not in name.lower():
            continue
        note = re.search(r"<p[^>]*>(.*?)</p>", block, re.S)
        pulls = re.search(r"title=\"([\d,]+) (?:downloads|pulls)\"", block, re.I)
        out.append(model("ollama", name, html.unescape(re.sub(r"<[^>]+>", "", note.group(1))).strip() if note else "",
                         pulls.group(1) if pulls else "", f"ollama:{user}" if user else "ollama"))
    return out


def search_hf(query, author=""):
    """GGUF repos (Ollama can run them) and MLX repos (the Mac's own format) on Hugging Face."""
    out, seen = [], set()
    for kind in ("gguf", "mlx"):
        params = {"filter": kind, "sort": "downloads", "limit": 20}
        if query:
            params["search"] = query
        if author:
            params["author"] = author
        for m in fetch_json(f"{HF}/api/models?{urllib.parse.urlencode(params)}"):
            if m["id"] not in seen:
                seen.add(m["id"])
                out.append(model(kind, m["id"], "", f"{m.get('downloads', 0):,}", f"hf:{author}" if author else "hf"))
    return out


def search(query, only=""):
    """Every source's matches, and the reason for each source that could not be read."""
    wanted = [only] if only else BUILT_IN + own_sources()
    out, errors, seen = [], [], set()
    for spec in wanted:
        kind, _, who = spec.partition(":")
        try:
            got = search_ollama(query, who) if kind == "ollama" else search_hf(query, who)
        except Unreadable as e:
            errors.append(f"{spec}: {e}")
            continue
        out += [m for m in got if (m["kind"], m["name"]) not in seen]
        seen.update((m["kind"], m["name"]) for m in got)
    return out, errors


# Sizes of each variant.

def variants(name, kind=""):
    """The downloadable builds of one model, each with the name `lm download start` takes and its size."""
    if not kind:
        kind = "gguf" if name.startswith("hf.co/") or (name.count("/") == 1 and "gguf" in name.lower()) else \
            "mlx" if name.startswith("mlx-community/") else "ollama"
    bare = name.removeprefix("hf.co/").split(":")[0]
    if kind == "ollama":
        base = bare if "/" in bare else f"library/{bare}"
        page = fetch(f"{OLLAMA}/{base}/tags")
        short = bare
        found = {}
        for m in re.finditer(rf"href=\"/(?:library/)?({re.escape(short)}:[\w.-]+)\"", page):
            size = re.search(r"•\s*([\d.]+)\s*([GM])B\s*•", page[m.end():m.end() + 1500])
            if size and m.group(1) not in found and "cloud" not in m.group(1):
                found[m.group(1)] = int(float(size.group(1)) * (1e9 if size.group(2) == "G" else 1e6))
        if not found:
            raise Unreadable(f"no downloadable tags could be read for {name}")
        return [{"name": n, "store": "ollama", "bytes": b} for n, b in found.items()]
    files = [f for f in fetch_json(f"{HF}/api/models/{bare}/tree/main?recursive=true") if f.get("type") == "file"]
    if kind == "mlx":
        return [{"name": bare, "store": "huggingface", "bytes": sum(f.get("size", 0) for f in files)}]
    quants = {}
    for f in files:
        q = QUANT_RE.search(f["path"])
        if q and "mmproj" not in f["path"].lower():
            quants[q.group(1).upper()] = quants.get(q.group(1).upper(), 0) + f.get("size", 0)
    if not quants:
        raise Unreadable(f"{bare} has no GGUF file lm can name a build from")
    return [{"name": f"hf.co/{bare}:{q}", "store": "ollama", "bytes": b} for q, b in sorted(quants.items(), key=lambda x: x[1])]


def installed():
    """Names on disk now: Ollama tags, and Hugging Face repos."""
    names = {e["name"] for e in ollama_entries()}
    if os.path.isdir(hub_dir()):
        names |= {d.removeprefix("models--").replace("--", "/") for d in os.listdir(hub_dir()) if d.startswith("models--")}
    return names


def jobs_of(name):
    """The jobs lm already gives this model."""
    cfg = models.config()
    return [role for role in ROLES if models.bare(cfg[CONFIG_KEY[role]]) == models.bare(name)]


# Text output.

def fail(message, as_json=False, code=2):
    print(json.dumps({"ok": False, "message": message}) if as_json else f"lm browse: {message}",
          file=sys.stdout if as_json else sys.stderr)
    return code


def where(m):
    """Where a result came from, said once: `ollama`, `gguf · hf:unsloth`."""
    return m["source"] if m["source"].split(":")[0] == m["kind"] else f"{m['kind']} · {m['source']}"


def show_search(found, errors, as_json):
    if as_json:
        print(json.dumps({"ok": bool(found) or not errors, "models": found, "errors": errors}))
        return 0 if found or not errors else 1
    color = color_on()
    c = (lambda code, t: f"{code}{t}{RESET}") if color else (lambda code, t: t)
    for m in found:
        pulls = f" · {m['pulls']} downloads" if m["pulls"] else ""
        print(f"  {m['name']}  {c(DIM, where(m) + pulls)}")
        if m["note"]:
            print("      " + c(DIM, m["note"][:110]))
    if not found and not errors:
        print("  nothing matched")
    for e in errors:
        print(f"lm browse: {e}", file=sys.stderr)
    if found:
        print("\n  " + c(DIM, "lm browse tags NAME lists the builds and sizes"))
    return 0 if found or not errors else 1


def show_variants(name, as_json):
    try:
        got = variants(name)
    except Unreadable as e:
        return fail(str(e), as_json, 1)
    have = installed()
    for v in got:
        v["installed"] = models.bare(v["name"]) in have
    if as_json:
        print(json.dumps({"ok": True, "variants": got}))
        return 0
    wide = max(dwidth(v["name"]) for v in got)
    for v in got:
        print(f"  {v['name']}{' ' * (wide - dwidth(v['name']))}  {size_text(v['bytes']):>7}{'  on disk' if v['installed'] else ''}")
    print(f"\n  lm download start NAME fetches one · lm settings set models.code NAME gives it the code job")
    return 0


# The picker: search results, then one model's builds, then what to do with a build.

def pick(rows, prompt, preview=""):
    """The gcc picker (tui_pick_key): `key<TAB>text` rows in, the chosen key out, "" when backed out of."""
    script = 'source "$HOME/.claude/scripts/tui/pick.sh" || exit 1; tui_pick_key --prompt "$1" ${2:+--preview "$2"}'
    p = subprocess.run(["bash", "-c", script, "_", prompt, preview], input="\n".join(rows), stdout=subprocess.PIPE,
                       text=True, env=dict(os.environ, TUI_PICK_HEIGHT="100%"))
    return p.stdout.strip()


def act(v):
    """What can be done with one build, depending on whether it is already here."""
    name, here = v["name"], models.bare(v["name"]) in installed()
    lm = os.path.join(ROOT, "bin", "lm")
    if not here:
        free = shutil.disk_usage(os.path.expanduser("~")).free
        choice = pick([f"download\tdownload {size_text(v['bytes'])} in the background ({size_text(free)} free on disk)",
                       "back\tback"], f"{name}> ")
        if choice == "download":
            code = subprocess.run([lm, "download", "start", name]).returncode
            if code == 0:
                print("\n  1. lm download -w                        watch it arrive"
                      f"\n  2. lm probe {name}   try it before trusting it"
                      f"\n  3. lm settings set models.code {name}   give it a job"
                      "\n  Until it has a job, a plain lm cache clear treats it as unused.")
            return True
        return False
    jobs = jobs_of(name)
    if v["store"] == "ollama":
        rows = [f"{r}\tuse it as the {r} model" + ("  (it is now)" if r in jobs else "") for r in ROLES]
        rows += ["probe\tprobe it first: nine judgment tests, a few minutes", "back\tback"]
    else:
        rows = ["see\tuse it for lm read and see (MLX vision models only)", "back\tback"]
    choice = pick(rows, f"{name}> ")
    if choice == "probe":
        subprocess.run([lm, "probe", name])
        return True
    key, value = ("see.model", f"mlx:{name}") if choice == "see" else (ROLES.get(choice), name)
    if not key:
        return False
    before = subprocess.run([lm, "settings", "get", key], capture_output=True, text=True).stdout.strip()
    if subprocess.run([lm, "settings", "set", key, value]).returncode == 0:
        print(f"\n  was: {before}\n  undo: lm settings reset {key}")
    return True


def browse(query, only):
    """The three screens. Backing out of a screen returns to the one before."""
    print(f"searching for {query or 'popular models'} ...", file=sys.stderr)
    found, errors = search(query, only)
    for e in errors:
        print(f"lm browse: {e}", file=sys.stderr)
    if not found:
        return fail("nothing matched", code=1)
    have = installed()
    rows = []
    for i, m in enumerate(found):
        here = any(n == m["name"] or n.startswith(m["name"] + ":") or n.startswith(f"hf.co/{m['name']}:") for n in have)
        rows.append(f"{i}\t{m['name']}  {DIM}{where(m)}{RESET}" + (f"  {GREEN}on disk{RESET}" if here else ""))
    preview = f"{shlex.quote(sys.executable)} {shlex.quote(os.path.abspath(__file__))} _preview {{1}}"
    os.environ["LM_BROWSE_FOUND"] = json.dumps(found)
    while True:
        key = pick(rows, "model> ", preview)
        if not key:
            return 0
        m = found[int(key)]
        try:
            builds = variants(m["name"], m["kind"])
        except Unreadable as e:
            print(f"lm browse: {e}", file=sys.stderr)
            input("  enter to go back ")
            continue
        while True:
            here = installed()
            listed = sorted(builds, key=lambda v: models.bare(v["name"]) not in here)     # what you have, first
            chosen = pick([f"{v['name']}\t{v['name']}  {size_text(v['bytes'])}"
                           + (f"  {GREEN}on disk{RESET}" if models.bare(v["name"]) in here else "") for v in listed], "build> ")
            if not chosen:
                break
            if act(next(v for v in builds if v["name"] == chosen)):
                return 0


def preview(index):
    m = json.loads(os.environ["LM_BROWSE_FOUND"])[int(index)]
    print(f"{BOLD}{m['name']}{RESET}\n{where(m)}"
          + (f"\n{m['pulls']} downloads" if m["pulls"] else "") + (f"\n\n{m['note']}" if m["note"] else ""))
    return 0


def usage():
    sc = Screen(color=color_on(), show_all="--all" in sys.argv, cmd_all="lm browse -h --all")
    sc.title("lm browse", "find models online, download one and give it a job")
    sc.section("USAGE")
    sc.row("usage", "lm browse [QUERY]", "search, pick a build, download it or use it")
    sc.row("usage", "lm browse tags NAME", "one model's builds and their sizes")
    sc.row("usage", "lm browse sources", "where it searches; add or remove your own")
    sc.section("EXAMPLES")
    sc.row("example", "lm browse qwen3.6", "search both sites and pick from the list")
    sc.row("example", "lm browse tags qwen3.6", "every tag with its size")
    sc.row("example", "lm browse sources add hf:unsloth", "also search one author")
    sc.section("OPTIONS")
    sc.row("option", "--source SPEC", "only one: ollama, hf, hf:AUTHOR or ollama:USER")
    sc.row("option", "--json", "one JSON object on stdout, no picker")
    sc.section("NOTES")
    sc.note("Your search words go to ollama.com and huggingface.co. Nothing else leaves this Mac.")
    return "\n".join(sc.render())


def main(argv):
    if argv[:1] == ["_preview"]:
        return preview(argv[1])
    if any(a in ("-h", "--help") for a in argv):
        print(usage())
        return 0
    as_json, only, words = False, "", []
    it = iter(argv)
    for a in it:
        if a == "--json":
            as_json = True
        elif a == "--source":
            only = next(it, "")
            if not valid_source(only):
                return fail("--source takes ollama, hf, hf:AUTHOR or ollama:USER", as_json)
        elif a.startswith("-"):
            return fail(f"unexpected '{a}' (lm browse -h)", as_json)
        else:
            words.append(a)
    if words[:1] == ["sources"]:
        return sources(words[1:])
    if words[:1] == ["tags"]:
        return show_variants(words[1], as_json) if len(words) == 2 else fail("tags takes one model name", as_json)
    query = " ".join(words)
    if not as_json and sys.stdin.isatty() and sys.stdout.isatty() and shutil.which("fzf"):
        return browse(query, only)
    return show_search(*search(query, only), as_json)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
