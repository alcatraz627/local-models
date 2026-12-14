#!/usr/bin/env python3
"""Finds models online, shows their sizes, and lets you download one and give it a job in lm.

Two places are built in: the Ollama library and Hugging Face. You can add a Hugging Face author
or an Ollama user of your own as a further source.

Usage: lm browse [QUERY] [--source SPEC] [--use WHAT] [--max GB] [--format F] [--on-disk] [--new] [--json]
       lm browse tags NAME [--json]
       lm browse sources [add SPEC | remove SPEC]

A SPEC is ollama, hf, hf:AUTHOR or ollama:USER. Hugging Face has a JSON API. Ollama has none, so
its web pages are read; if their layout changes, the answer is an error, never an empty list
passed off as "nothing found". Your search words are sent to the sites you search.

Each result carries its build sizes, what it can do, downloads and last update. What it can do
comes from the site's own labels, except "code", which is read from the name and description.
"""
import datetime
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
from concurrent.futures import ThreadPoolExecutor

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
    """A source that could not be reached or whose answer could not be understood.

    `missing` is True when the site did answer, and has no such model or user.
    """
    def __init__(self, message, missing=False):
        super().__init__(message)
        self.missing = missing


def fetch(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "lm-browse"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        host = urllib.parse.urlsplit(url).netloc
        raise Unreadable(f"{host} has no model or user by that name" if e.code == 404 else f"{host} answered {e.code}",
                         missing=e.code == 404)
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

USES = ["code", "vision", "tools", "thinking", "embedding", "audio", "image"]
# Hugging Face's own words for a model's job, and the word lm shows for each.
HF_USES = {"image-text-to-text": "vision", "any-to-any": "vision", "function-calling": "tools", "tool-use": "tools",
           "tool-calling": "tools", "reasoning": "thinking", "thinking": "thinking", "feature-extraction": "embedding",
           "sentence-similarity": "embedding", "automatic-speech-recognition": "audio", "audio-text-to-text": "audio",
           "text-to-image": "image"}
NEW_DAYS = 90


def model(kind, name, note="", pulls="", source="", updated="", can=(), params=()):
    if re.search(r"(?<![a-z])cod(?:e|er|ing)(?![a-z])", f"{name} {note}", re.I):
        can = [*can, "code"]
    return {"kind": kind, "name": name, "note": note, "pulls": pulls, "source": source, "updated": updated,
            "can": sorted(set(can), key=USES.index), "params": list(params)}


def a_date(text):
    """YYYY-MM-DD from either site's date, or "" when it is in neither shape."""
    if re.match(r"\d{4}-\d\d-\d\d", text):
        return text[:10]
    try:
        return datetime.datetime.strptime(text.split(" at ")[0].strip(), "%B %d, %Y").date().isoformat()
    except ValueError:
        return ""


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
        updated = re.search(r"title=\"Updated ([^\"]+)\"", block)
        chips = [t.strip() for t in re.findall(r"<span[^>]*rounded-md[^>]*>([^<]+)</span>", block)]
        out.append(model("ollama", name, html.unescape(re.sub(r"<[^>]+>", "", note.group(1))).strip() if note else "",
                         pulls.group(1) if pulls else "", f"ollama:{user}" if user else "ollama",
                         a_date(updated.group(1)) if updated else "",
                         [c for c in chips if c in USES],
                         [c for c in chips if re.fullmatch(r"\d+(?:\.\d+)?[bm]", c, re.I)]))
    return out


def search_hf(query, author=""):
    """GGUF repos (Ollama can run them) and MLX repos (the Mac's own format) on Hugging Face."""
    out, seen = [], set()
    for kind in ("gguf", "mlx"):
        params = [("filter", kind), ("sort", "downloads"), ("limit", 20)]
        params += [("expand[]", f) for f in ("downloads", "lastModified", "pipeline_tag", "tags")]
        if query:
            params.append(("search", query))
        if author:
            params.append(("author", author))
        for m in fetch_json(f"{HF}/api/models?{urllib.parse.urlencode(params)}"):
            if m["id"] not in seen:
                seen.add(m["id"])
                labels = [m.get("pipeline_tag") or "", *(m.get("tags") or [])]
                size = re.search(r"(?<![a-z0-9])(\d+(?:\.\d+)?b)(?![a-z0-9])", m["id"], re.I)
                out.append(model(kind, m["id"], "", f"{m.get('downloads', 0):,}", f"hf:{author}" if author else "hf",
                                 a_date(m.get("lastModified") or ""), [HF_USES[x] for x in labels if x in HF_USES],
                                 [size.group(1).lower()] if size else []))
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
        # The image projector and the small "drafter" helpers ship beside a model; neither is a build of it.
        base = f["path"].rsplit("/", 1)[-1].lower()
        if q and "mmproj" not in base and not base.startswith(("mtp-", "dflash-", "draft-")):
            quants[q.group(1).upper()] = quants.get(q.group(1).upper(), 0) + f.get("size", 0)
    if not quants:
        raise Unreadable(f"{bare} has no GGUF file lm can name a build from")
    return [{"name": f"hf.co/{bare}:{q}", "store": "ollama", "bytes": b} for q, b in sorted(quants.items(), key=lambda x: x[1])]


# What a person chooses between: how big, how fresh, what it can do.

def builds_of(m):
    """A result's builds, or None when they could not be read, which is not the same as having none."""
    try:
        return variants(m["name"], m["kind"])
    except (Unreadable, AttributeError, TypeError, KeyError):
        return None


def set_builds(m, builds):
    m["build_list"] = builds
    m["builds"] = len(builds)
    m["min_bytes"] = min((v["bytes"] for v in builds), default=0)
    m["max_bytes"] = max((v["bytes"] for v in builds), default=0)


def add_sizes(found):
    """Ask each result for its builds, a few at a time, and note how many there are and the size range."""
    with ThreadPoolExecutor(max_workers=8) as pool:
        for m, got in zip(found, pool.map(builds_of, found)):
            m["sizes_read"] = got is not None
            set_builds(m, got or [])


def ram_bytes():
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (OSError, ValueError):
        return 0


def size_class(nbytes):
    """A word for the smallest build: small and medium by size, large or too-big by this Mac's memory."""
    if not nbytes:
        return ""
    if nbytes <= 8e9:
        return "small"
    if nbytes <= 20e9:
        return "medium"
    return "large" if not ram_bytes() or nbytes <= 0.75 * ram_bytes() else "too-big"


def sizes(m):
    if not m.get("builds"):
        return "no local build" if m.get("sizes_read", True) else "size not read"
    low, high = size_text(m["min_bytes"]), size_text(m["max_bytes"])
    return low if low == high else f"{low} to {high}"


def short_count(pulls):
    n = int(pulls.replace(",", "") or 0)
    return f"{n / 1e6:.1f}M" if n >= 1e6 else f"{n / 1e3:.0f}k" if n >= 1e3 else str(n)


def age(updated):
    if not updated:
        return ""
    days = (datetime.date.today() - datetime.date.fromisoformat(updated)).days
    return "today" if days < 1 else f"{days}d ago" if days < 60 else f"{days // 30}mo ago" if days < 730 else f"{days // 365}y ago"


def on_disk(m, have):
    if m.get("matched"):
        return any(models.bare(n) in have for n in m["matched"])
    name = m["name"]
    return any(n == name or n.startswith((name + ":", f"hf.co/{name}:")) for n in have)


def keep_wanted(found, want, have):
    """The results that pass every filter in WANT."""
    out = []
    for m in found:
        if not set(want.get("use", [])) <= set(m["can"]):
            continue
        if want.get("format") and m["kind"] != want["format"]:
            continue
        if want.get("max") and not (m.get("min_bytes") and m["min_bytes"] <= want["max"] * 1e9):
            continue
        if want.get("on_disk") and not on_disk(m, have):
            continue
        if want.get("new") and not (m["updated"] and (datetime.date.today()
                                    - datetime.date.fromisoformat(m["updated"])).days <= NEW_DAYS):
            continue
        out.append(m)
    return out


def facts(m, have):
    """One result's facts, in the order a person weighs them."""
    out = [sizes(m) + (f" ({m['builds']} builds)" if m.get("builds", 0) > 1 else "")]
    if m["can"]:
        out.append(" ".join(m["can"]))
    if m["pulls"]:
        out.append(f"{short_count(m['pulls'])} downloads")
    if m["updated"]:
        out.append(f"updated {age(m['updated'])}")
    if on_disk(m, have):
        out.append("on disk")
    return " · ".join(out)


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


# Finding a build by a piece of its name, such as mtp-q4, which no site's search looks at.

def plain_name(text):
    return text.lower().replace("_", "-")


def candidates(words, only=""):
    """The models whose builds are worth looking through: the ones you have, the popular ones, and
    whatever either site returns for each word. The first of each name wins, so yours come first."""
    out, errors = {}, []
    mine = [] if only else [e["name"] for e in ollama_entries()]
    for name in sorted({n.split(":")[0] for n in mine if not n.startswith("hf.co/")}):
        out[name] = model("ollama", name, source="yours")
    for query in ["", *words]:
        got, failed = search(query, only)
        errors += [e for e in failed if e not in errors]
        for m in got:
            out.setdefault(m["name"], m)
    return list(out.values()), errors


def find_builds(words):
    """Every build whose full name holds every word; - and _ count as the same."""
    wanted = [plain_name(w) for w in words]
    models_found, errors = candidates(words)
    print(f"looking through the builds of {len(models_found)} models ...", file=sys.stderr)
    add_sizes(models_found)
    have = installed()
    hits = []
    for m in models_found:
        for v in m["build_list"]:
            if all(w in plain_name(v["name"]) for w in wanted):
                hits.append(dict(v, installed=models.bare(v["name"]) in have))
    return hits, errors


def keep_builds(found, wanted):
    """The models with a build whose full name holds every word in WANTED, each cut down to those builds."""
    out = []
    for m in found:
        hits = [v for v in m["build_list"] if all(plain_name(w) in plain_name(v["name"]) for w in wanted)]
        if hits:
            set_builds(m, hits)
            m["matched"] = [v["name"] for v in hits]
            out.append(m)
    return out


def find_models(query, only=""):
    """Results with their sizes read. The sites search model names only, so a build's name is looked for here:
    name:build searches for the name and keeps the models with that build, and words that match no model are
    looked for in the builds of the popular models and yours."""
    words = query.split()
    sites = " ".join(w.split(":")[0].removeprefix("hf.co/") for w in words)
    found, errors = search(sites, only)
    if ":" not in query and (found or not words or errors):
        print(f"reading the sizes of {len(found)} models ...", file=sys.stderr)
        add_sizes(found)
        return found, errors
    if ":" not in query:
        found, errors = candidates(words, only)
    print(f"looking through the builds of {len(found)} models ...", file=sys.stderr)
    add_sizes(found)
    return keep_builds(found, words), errors


def search_builds(words, as_json):
    """`lm download search`: the matching builds, to pick from on a terminal or as a list."""
    if not words:
        return fail("search takes a part of a build's name, such as mtp-q4", as_json, tool="lm download")
    hits, errors = find_builds(words)
    if as_json:
        print(json.dumps({"ok": bool(hits) or not errors, "builds": hits, "errors": errors}))
        return 0 if hits or not errors else 1
    for e in errors:
        print(f"lm download: {e}", file=sys.stderr)
    if not hits:
        return fail(f"no build has {' and '.join(words)} in its name, among the models looked through; "
                    "add the model's name, such as: lm download search qwen3.6 mtp-q4", code=1, tool="lm download")
    wide = max(dwidth(v["name"]) for v in hits)
    line = lambda v: (f"{v['name']}{' ' * (wide - dwidth(v['name']))}  {size_text(v['bytes']):>7}"
                      + ("  on disk" if v["installed"] else ""))
    if sys.stdin.isatty() and sys.stdout.isatty() and shutil.which("fzf"):
        while True:
            chosen = pick([f"{v['name']}\t{line(v)}" for v in hits], f"{len(hits)} builds> ")
            if not chosen:
                return 0
            if act(next(v for v in hits if v["name"] == chosen)):
                return 0
    for v in hits:
        print("  " + line(v))
    print(f"\n  lm download start NAME fetches one")
    return 0


# Text output.

def fail(message, as_json=False, code=2, tool="lm browse"):
    kind = "invalid_args" if code == 2 else "not_found"
    print(json.dumps({"ok": False, "code": kind, "message": message}) if as_json else f"{tool}: {message}",
          file=sys.stdout if as_json else sys.stderr)
    return code


def where(m):
    """Where a result came from, said once: `ollama`, `gguf · hf:unsloth`."""
    return m["source"] if m["source"].split(":")[0] == m["kind"] else f"{m['kind']} · {m['source']}"


def show_search(found, errors, as_json, filtered=False):
    if as_json:
        plain = [{k: v for k, v in m.items() if k != "build_list"} for m in found]
        print(json.dumps({"ok": bool(found) or not errors, "models": plain, "errors": errors}))
        return 0 if found or not errors else 1
    color = color_on()
    c = (lambda code, t: f"{code}{t}{RESET}") if color else (lambda code, t: t)
    have = installed()
    for m in found:
        print(f"  {c(BOLD, m['name'])}  {c(DIM, where(m))}")
        print("      " + facts(m, have))
        for v in m["build_list"] if m.get("matched") else []:
            print(f"      {v['name']}  {size_text(v['bytes'])}" + ("  on disk" if models.bare(v["name"]) in have else ""))
        if m["note"]:
            print("      " + c(DIM, m["note"][:110]))
    if not found and not errors:
        print("  nothing matched" + (" those filters" if filtered else ""))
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
    env = dict(os.environ, TUI_PICK_HEIGHT="100%")
    if preview:
        # A result line carries name, sizes and uses, so it gets the full width and the details go underneath.
        env["FZF_DEFAULT_OPTS"] = f"{env.get('FZF_DEFAULT_OPTS', '')} --preview-window=down,13,border-top --no-hscroll".strip()
    p = subprocess.run(["bash", "-c", script, "_", prompt, preview], input="\n".join(rows), stdout=subprocess.PIPE,
                       text=True, env=env)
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
        print(f"\n  was: {before or 'not set'}\n  undo: lm settings " + (f"set {key} {before}" if before else f"reset {key}"))
    return True


def row_name(m):
    """The model, or its one build that matched what was typed."""
    return m["matched"][0] if len(m.get("matched", [])) == 1 else m["name"]


def picker_row(i, m, wide, have):
    """A result as one line. Typing in the picker matches any word on it, the category words included."""
    name = row_name(m) if dwidth(row_name(m)) <= wide else row_name(m)[:wide - 1] + "…"
    words = " ".join(x for x in [size_class(m.get("min_bytes", 0)), m["kind"], *m["can"]] if x)
    return (f"{i}\t{name}{' ' * (wide - dwidth(name))}  {sizes(m):>16}  {CYAN}{words}{RESET}"
            + (f"  {GREEN}on disk{RESET}" if on_disk(m, have) else ""))


def browse(query, only, want):
    """The three screens. Backing out of a screen returns to the one before."""
    print(f"searching for {query or 'popular models'} ...", file=sys.stderr)
    found, errors = find_models(query, only)
    have = installed()
    found = keep_wanted(found, want, have)
    for e in errors:
        print(f"lm browse: {e}", file=sys.stderr)
    if not found:
        return fail("nothing matched" + (" those filters" if want else ""), code=1)
    columns = shutil.get_terminal_size().columns
    wide = min(max(dwidth(row_name(m)) for m in found), max(24, columns - 74))
    rows = [picker_row(i, m, wide, have) for i, m in enumerate(found)]
    preview = f"{shlex.quote(sys.executable)} {shlex.quote(os.path.abspath(__file__))} _preview {{1}}"
    os.environ["LM_BROWSE_FOUND"] = json.dumps([{k: v for k, v in m.items() if k != "build_list"} for m in found])
    while True:
        key = pick(rows, "type to narrow (vision, code, medium, mlx, on disk)> ", preview)
        if not key:
            return 0
        m = found[int(key)]
        try:
            builds = m["build_list"] or variants(m["name"], m["kind"])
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
    count = f"{m.get('builds', 0)} build{'' if m.get('builds') == 1 else 's'}"
    rows = [("match", ", ".join(m.get("matched", []))), ("from", where(m)), ("sizes", sizes(m) + (f", {count}" if m.get("builds") else "")),
            ("fits", {"too-big": "no: more than three quarters of memory", "": ""}.get(size_class(m.get("min_bytes", 0)), "yes")),
            ("can", " ".join(m["can"])), ("params", " ".join(m["params"])),
            ("downloads", m["pulls"]), ("updated", f"{m['updated']} ({age(m['updated'])})" if m["updated"] else ""),
            ("on disk", "yes" if on_disk(m, installed()) else "")]
    print(f"{BOLD}{m['name']}{RESET}")
    for label, value in rows:
        if value:
            print(f"{DIM}{label:<10}{RESET}{value}")
    if m["note"]:
        print(f"\n{m['note']}")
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
    sc.row("example", "lm browse qwen3.6:35b-mtp", "the models with a build of that name")
    sc.row("example", "lm browse --use vision --max 20", "popular models that read images, with a build under 20 GB")
    sc.row("example", "lm browse coder --use tools --new", "code models that call tools, updated in the last 3 months")
    sc.row("example", "lm browse tags qwen3.6", "every tag with its size")
    sc.row("example", "lm browse sources add hf:unsloth", "also search one author")
    sc.section("OPTIONS")
    sc.row("option", "--source SPEC", "only one: ollama, hf, hf:AUTHOR or ollama:USER")
    sc.row("option", "--use WHAT", "can do all of: code, vision, tools, thinking, embedding, audio, image")
    sc.row("option", "--max GB", "has a build of this size or smaller")
    sc.row("option", "--format F", "ollama, gguf or mlx")
    sc.row("option", "--on-disk", "only models you already have")
    sc.row("option", "--new", "updated in the last 90 days")
    sc.row("option", "--json", "one JSON object on stdout, no picker")
    sc.section("NOTES")
    sc.note("In the picker, typing narrows by any word on a line: a use, small, medium, large, mlx, on disk.")
    sc.note("small is up to 8 GB, medium up to 20 GB, too-big is over three quarters of this Mac's memory.")
    sc.note("code is read from the name and description; the other uses are the site's own labels.")
    sc.note("Your search words go to ollama.com and huggingface.co. Nothing else leaves this Mac.")
    return "\n".join(sc.render())


def main(argv):
    if argv[:1] == ["_preview"]:
        return preview(argv[1])
    if any(a in ("-h", "--help") for a in argv):
        print(usage())
        return 0
    as_json, only, words, want = False, "", [], {}
    it = iter(argv)
    for a in it:
        if a == "--json":
            as_json = True
        elif a == "--source":
            only = next(it, "")
            if not valid_source(only):
                return fail("--source takes ollama, hf, hf:AUTHOR or ollama:USER", as_json)
        elif a == "--use":
            uses = [u for u in next(it, "").split(",") if u]
            if not uses or not set(uses) <= set(USES):
                return fail(f"--use takes {', '.join(USES)}", as_json)
            want.setdefault("use", []).extend(uses)
        elif a == "--max":
            try:
                want["max"] = float(next(it, ""))
            except ValueError:
                return fail("--max takes a number of GB", as_json)
        elif a == "--format":
            want["format"] = next(it, "")
            if want["format"] not in ("ollama", "gguf", "mlx"):
                return fail("--format takes ollama, gguf or mlx", as_json)
        elif a == "--on-disk":
            want["on_disk"] = True
        elif a == "--new":
            want["new"] = True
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
        return browse(query, only, want)
    found, errors = find_models(query, only)
    return show_search(keep_wanted(found, want, installed()), errors, as_json, bool(want))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
