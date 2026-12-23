#!/usr/bin/env python3
"""One set of model names for every lm tool.

Each tool takes -m NAME. This file turns what a person typed into the full model name the
tool runs, or refuses with the names that tool does take and, when the name belongs to a
different tool, which one runs it. `lm models --for TOOL`, each tool's -m help line and the
zsh completions all read the same lists here, so they cannot disagree with the tools.

    models.py resolve TOOL NAME [--json]   prints "KIND NAME" (exit 0), or the refusal on stderr (exit 2)
    models.py list TOOL [--names [--describe] | --json]
    models.py help TOOL                    the -m description for TOOL's help screen
    models.py tools                        the tools that take -m

Names come from config.sh, plus the models Ollama has installed, read from its manifest
folder on disk (no server call). Help text uses config.sh names only, so a help screen reads
the same on every machine and never touches the model server.
"""
import difflib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The config.sh settings read here. config.sh holds their defaults and nothing else does.
CONFIG_KEYS = ("WARM_MODEL", "BIG_MODEL", "CODE_MODEL", "SWEEP_MODEL", "VISION_MODEL", "UI_VISION_MODEL", "UI_VISION_MLX", "IMAGINE_MODEL",
               "GEMINI_MODEL", "GEMINI_MODELS", "GPT_MODEL", "GPT_MODELS", "RAG_EMBED_MODEL", "OPENCODE_SMALL_MODEL", "OLLAMA_HOST")

# The image models bin/imagine knows by name (its resolve_model); anything shaped org/name goes to mflux as a repo.
IMAGE_MODELS = [("flux2", ["klein", "flux2-klein"], "FLUX.2 klein, 10-20 s"),
                ("schnell", [], "fast, weak on text"),
                ("qwen", [], "best text, needs about 44 GB free"),
                ("dev", [], "high quality, slow, non-commercial")]

TIERS = ("small", "big", "code", "sweep")
TIER_KEYS = {"small": "WARM_MODEL", "big": "BIG_MODEL", "code": "CODE_MODEL", "sweep": "SWEEP_MODEL"}

# What each kind is called in a sentence, and the command that runs it.
KIND_WORDS = {"local": "a local model", "embed": "the embedding model", "mlx": "an MLX vision model",
              "image": "an image model", "gemini": "a Gemini model", "gpt": "a GPT model", "cloud": "a cloud model",
              "vision": "a local vision model"}
KIND_RUNS = {"local": "q -m {v}", "embed": "lm rag", "mlx": "see -m {v}", "image": "lm imagine -m {v}",
             "gemini": "lm gemini -m {v}", "gpt": "lm gpt -m {v}"}

# Every tool that takes -m. kinds: what it runs ("vision" is a local model that reads images).
# default: the name used with no -m. display: how the tool names itself. flag: how a name is given.
# small: the setting that holds this tool's small tier. provider: provider/model names pass through.
TOOLS = {
    "q":        {"display": "q", "kinds": ["local"], "default": "small", "flag": "-m"},
    "review":   {"display": "review", "kinds": ["local"], "default": "code", "flag": "-m"},
    "fleet":    {"display": "lm fleet", "kinds": ["local"], "default": "small", "flag": "-m"},
    "warm":     {"display": "warm", "kinds": ["local", "embed"], "default": "small", "flag": "on"},
    "see":      {"display": "see", "kinds": ["mlx", "vision"], "default": "mlx", "flag": "-m"},
    "imagine":  {"display": "lm imagine", "kinds": ["image"], "default": "$IMAGINE_MODEL", "flag": "-m", "hf_repo": True},
    "gemini":   {"display": "lm gemini", "kinds": ["gemini"], "default": "$GEMINI_MODEL", "flag": "-m"},
    "research": {"display": "lm research", "kinds": ["gemini"], "default": "$GEMINI_MODEL", "flag": "-m"},
    "gpt":      {"display": "lm gpt", "kinds": ["gpt"], "default": "$GPT_MODEL", "flag": "-m"},
    "opencode": {"display": "lm opencode", "kinds": ["local", "gemini"], "default": "code", "flag": "-m",
                 "small": "OPENCODE_SMALL_MODEL", "provider": True, "no_openai": True},
    "agent":    {"display": "lm agent", "kinds": ["gemini", "local"], "default": "neon", "flag": "-m",
                 "small": "OPENCODE_SMALL_MODEL", "provider": True},
}


# How a local model is set up for coding work, by the part of its name before the colon. effort is how
# hard it thinks, rules is a page in share/opencode that it reads; a model without them did best with
# neither. The measurements are in docs/model-notes.md.
TUNED = {"qwen4": {"label": "Qwen4 35B-A3B (tuned)", "context": 262144, "output": 32768, "effort": "low", "rules": "qwen4.md"},
         "muse-glimmer-1.5": {"label": "Muse Glimmer 1.5 30B", "context": 190000, "output": 32768}}


def tuned(name):
    """The coding setup for a local model, with the full path of its rules page if it has one, or None."""
    t = TUNED.get(name.split(":", 1)[0])
    return dict(t, rules=os.path.join(ROOT, "share", "opencode", t["rules"])) if t and t.get("rules") else t


def opencode_setup(name):
    """What an opencode session on a local model adds to its settings: {} for a model with no setup of its own."""
    t = tuned(name)
    if not t:
        return {}
    model = {"name": t["label"], "limit": {"context": t["context"], "output": t["output"]}}
    if t.get("effort"):
        model["options"] = {"reasoningEffort": t["effort"]}
    return {**({"instructions": [t["rules"]]} if t.get("rules") else {}), "provider": {"ollama": {"models": {name: model}}}}


class Refusal(Exception):
    """A name the tool cannot run. The message names the valid ones; code is the error code for --json."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code

    @property
    def reason(self):
        """The message without the leading "tool: ", for a tool that adds its own name."""
        return str(self).split(": ", 1)[1] if ": " in str(self).split("\n", 1)[0] else str(self)


def written(key):
    """The value config.sh gives a setting when nothing else sets it, read from the file itself."""
    with open(os.path.join(ROOT, "config.sh")) as f:
        value = re.search(rf'(?m)^{key}="\$\{{{key}:-([^}}]*)\}}"', f.read()).group(1)
    return written(value[1:]) if value.startswith("$") else value


def config():
    """The model settings from config.sh, where a value already in the environment wins, as in the shell tools."""
    keys = list(CONFIG_KEYS)
    script = 'source "$1" >/dev/null 2>&1; shift; for k in "$@"; do printf "%s\\n" "${!k}"; done'
    try:
        out = subprocess.run(["bash", "-c", script, "_", os.path.join(ROOT, "config.sh"), *keys],
                             capture_output=True, text=True, timeout=10).stdout.split("\n")
    except (OSError, subprocess.SubprocessError):
        out = []
    out += [""] * len(keys)
    return {k: (out[i] or os.environ.get(k) or written(k)) for i, k in enumerate(keys)}


def bare(name):
    """A model name as config.sh writes it: Ollama's ':latest' tag left off."""
    return name[:-7] if name.endswith(":latest") else name


def installed_ollama(cfg):
    """Installed Ollama models as {name: reads_images}, from the manifest folder Ollama loads from.

    No server call. Falls back to the server's own list, cached for a minute, when that folder is
    missing. None when neither can be read: a caller then passes a local name on as typed rather
    than refuse a model it cannot check.
    """
    base = os.path.join(os.environ.get("OLLAMA_MODELS") or os.path.expanduser("~/.ollama/models"), "manifests")
    if os.path.isdir(base):
        found = {}
        for dp, _, files in os.walk(base):
            for tag in files:
                p = os.path.join(dp, tag)
                parts = os.path.relpath(p, base).split(os.sep)
                if len(parts) < 4 or tag.startswith("."):
                    continue
                reg, path = parts[0], parts[1:-1]
                if reg == "registry.ollama.ai":
                    model = "/".join(path[1:] if path[0] == "library" else path)
                else:
                    model = reg + "/" + "/".join(path)
                try:
                    with open(p, encoding="utf-8", errors="replace") as f:
                        vision = "projector" in f.read()
                except OSError:
                    vision = False
                found[bare(f"{model}:{tag}")] = vision
        return found
    cache = os.path.join(tempfile.gettempdir(), f"lm-ollama-tags-{os.getuid()}.json")
    try:
        if time.time() - os.path.getmtime(cache) < 60:
            with open(cache) as f:
                return json.load(f)
    except (OSError, ValueError):
        pass
    try:
        with urllib.request.urlopen(cfg["OLLAMA_HOST"] + "/api/tags", timeout=0.5) as r:
            found = {bare(m["name"]): False for m in json.loads(r.read().decode()).get("models") or []}
    except (OSError, ValueError, KeyError, TypeError):
        return None
    try:
        with open(cache, "w") as f:
            json.dump(found, f)
    except OSError:
        pass
    return found


def short_name(name, family):
    """The last word of a cloud model's name ("neon" for gemini-4-neon), when no other model in its list ends that way."""
    last = name.rsplit("-", 1)[-1]
    return last if last != name and sum(1 for f in family if f.rsplit("-", 1)[-1] == last) == 1 else None


def row(name, kind, short=None, aliases=(), tier=None, note="", vision=False):
    return {"name": name, "kind": kind, "short": short, "aliases": ([short] if short else []) + list(aliases),
            "tier": tier, "note": note, "vision": vision}


def catalog(cfg, tool, with_installed=True):
    """Every model name this machine knows, for TOOL's view of the tiers. Returns (rows, installed or None)."""
    t = TOOLS[tool]
    inst = installed_ollama(cfg) if with_installed else None
    seeing = {bare(cfg["VISION_MODEL"]), bare(cfg["UI_VISION_MODEL"])}
    rows = []
    for tier in TIERS:
        key = t["small"] if tier == "small" and t.get("small") else TIER_KEYS[tier]
        name = bare(cfg[key])
        rows.append(row(name, "local", tier, tier=tier, vision=name in seeing or bool((inst or {}).get(name))))
    seen = {r["name"] for r in rows}
    # Config names that are not a tier here: q's small model is another tier's model in the coding tools.
    extra = [(bare(cfg["VISION_MODEL"]), "local", "what see falls back to"),
             (bare(cfg["WARM_MODEL"] if t.get("small") else cfg["OPENCODE_SMALL_MODEL"]), "local",
              "the small tier of q" if t.get("small") else "the small tier of lm opencode and lm agent"),
             (bare(cfg["RAG_EMBED_MODEL"]), "embed", "lm rag's embedding model; it cannot answer")]
    extra += [(n, "local", "") for n in sorted(inst or {})]
    for name, kind, note in extra:
        if name in seen or (inst is not None and name not in inst and note and kind == "local"):
            continue  # listed once, and a config name that is not installed here is not offered
        seen.add(name)
        if name == bare(cfg["RAG_EMBED_MODEL"]):
            kind, note = "embed", "lm rag's embedding model; it cannot answer"
        rows.append(row(name, kind, note=note, vision=name in seeing or bool((inst or {}).get(name))))
    rows.append(row("mlx:" + cfg["UI_VISION_MLX"], "mlx", "mlx", note="Qwen3-VL on MLX, outside Ollama", vision=True))
    for name, aliases, note in IMAGE_MODELS:
        rows.append(row(name, "image", aliases=aliases, note=note))
    for kind, key in (("gemini", "GEMINI_MODELS"), ("gpt", "GPT_MODELS")):
        family = cfg[key].split()
        for name in family:
            rows.append(row(name, kind, short_name(name, family)))
    return rows, inst


def takes(tool, r):
    """Whether TOOL runs the model in row R."""
    kinds = TOOLS[tool]["kinds"]
    return r["kind"] in kinds or ("vision" in kinds and r["kind"] == "local" and r["vision"])


def default_for(cfg, tool):
    d = TOOLS[tool]["default"]
    return cfg[d[1:]] if d.startswith("$") else d


def match(rows, value):
    """Rows that VALUE names: an exact name or alias first, else the one name that contains it."""
    v = value.strip()
    exact = [r for r in rows if bare(v) == r["name"] or v in r["aliases"]]
    if exact:
        return exact[:1], "exact"
    if len(v) < 2:
        return [], "none"
    part = [r for r in rows if v.lower() in r["name"].lower()]
    return part, ("part" if len(part) == 1 else ("ambiguous" if part else "none"))


def resolve(tool, value, cfg=None):
    """The model TOOL runs for VALUE, as (kind, name). Raises Refusal with the reason and the valid names."""
    if tool not in TOOLS:
        raise Refusal("invalid_args", f"no tool called '{tool}'; the tools are {', '.join(TOOLS)}")
    cfg = cfg or config()
    t = TOOLS[tool]
    disp = t["display"]
    typed = (value or "").strip()
    v = typed or default_for(cfg, tool)
    if tool == "see" and v.startswith("mlx:") and len(v) > 4:
        return "mlx", v
    if t.get("hf_repo") and re.fullmatch(r"[\w.-]+/[\w.-]+", v):
        return "image", v
    if t.get("provider") and "/" in v:
        prov, rest = v.split("/", 1)
        if prov == "ollama":
            v = rest.split("#", 1)[0]
        elif prov == "openai" and t.get("no_openai"):
            raise wrong_kind(tool, cfg, rest, row(rest, "gpt"))
        elif prov and rest:
            return "cloud", v
    rows, inst = catalog(cfg, tool)
    mine = [r for r in rows if takes(tool, r)]
    hits, how = match(mine, v)
    if len(hits) == 1:
        return hits[0]["kind"], hits[0]["name"]
    if how == "ambiguous":
        raise Refusal("bad_model", f"{disp}: '{typed}' matches {len(hits)} models ({', '.join(r['name'] for r in hits)}); "
                                   f"give more of the name.\n" + valid_lines(tool, cfg, rows))
    other, _ = match([r for r in rows if not takes(tool, r)], v)
    if len(other) == 1:
        raise wrong_kind(tool, cfg, typed, other[0], rows)
    # A local name that cannot be checked (no manifest folder, server down) is passed on as typed.
    if inst is None and {"local", "vision"} & set(t["kinds"]) and re.fullmatch(r"[\w.:/-]+", v):
        return "local", v
    near = difflib.get_close_matches(v, [n for r in mine for n in [r["name"], *r["aliases"]]], n=1, cutoff=0.6)
    hint = f" Did you mean {near[0]}?" if near else ""
    raise Refusal("bad_model", f"{disp}: no model called '{typed}' here.{hint}\n" + valid_lines(tool, cfg, rows))


def wrong_kind(tool, cfg, typed, r, rows=None):
    """The refusal for a real model that another tool runs, naming that tool."""
    t = TOOLS[tool]
    disp = t["display"]
    full = f" ({r['name']})" if r["name"] != typed else ""
    what = KIND_WORDS[r["kind"]]
    if tool == "see" and r["kind"] == "local":
        what = "a local model that does not read images"
    runs = KIND_RUNS.get(r["kind"], "").format(v=typed)
    if tool == "opencode" and r["kind"] == "gpt":
        tail = (f" opencode has no OpenAI provider here. For a GPT answer use: lm gpt -m {typed} (read-only);"
                f" for a cloud model that can edit files: lm opencode -m neon")
    else:
        tail = f" {disp} runs {' or '.join(KIND_WORDS[k] for k in t['kinds'])}." + (f" Use: {runs}" if runs else "")
    return Refusal("bad_model", f"{disp}: '{typed}' is {what}{full}.{tail}\n" + valid_lines(tool, cfg, rows))


def names_for(tool, cfg, rows=None):
    """The rows TOOL takes, each marked default or not: the default first, then by kind, tiers before plain names."""
    if rows is None:
        rows, _ = catalog(cfg, tool)
    t = TOOLS[tool]
    mine = [dict(r) for r in rows if takes(tool, r)]
    hits, _ = match(mine, default_for(cfg, tool))
    dn = hits[0]["name"] if len(hits) == 1 else None
    for r in mine:
        r["default"] = r["name"] == dn
    order = {k: i for i, k in enumerate(t["kinds"])}

    def rank(r):
        k = "vision" if "vision" in order and r["kind"] == "local" else r["kind"]
        return (not r["default"], order.get(k, 9), r["tier"] is None, TIERS.index(r["tier"]) if r["tier"] else 0)
    return sorted(mine, key=rank)


def setting_values(key, tool):
    """The names another device may choose from for a setting that holds a model."""
    cfg = config()
    if key == "models.vision":
        return [r["name"] for r in names_for("see", cfg) if r["kind"] == "local"]
    names = [r["name"] for r in names_for(tool, cfg)]
    if key.startswith("models."):
        return names
    words = ["auto"] if tool == "see" else list(TIERS) if "local" in TOOLS[tool]["kinds"] else []
    return words + names


def label(r):
    return r["short"] or r["name"]


def valid_lines(tool, cfg, rows=None):
    """Two indented lines saying what TOOL's -m takes, for a refusal."""
    t = TOOLS[tool]
    words = [label(r) + ("*" if r["default"] else "") for r in names_for(tool, cfg, rows)]
    extra = {"see": ", or mlx:<hf-repo>", "imagine": ", or a Hugging Face repo (org/name)"}.get(tool, "")
    if t.get("provider"):
        extra = ", or provider/model (google/gemini-4-neon)"
    lister = f"{t['display']} -m with no name" if t["flag"] == "-m" else f"{t['display']} {t['flag']} '?'"
    return (f"  {t['display']} {t['flag']} takes: {' '.join(words)}{extra}  (* = default)\n"
            f"  {lister}, or lm models --for {tool}, lists each with its full name")


def help_line(tool, cfg=None):
    """TOOL's -m description for a help row: the default, and where the full list is. One short line."""
    cfg = cfg or config()
    rows, _ = catalog(cfg, tool, with_installed=False)
    mine = names_for(tool, cfg, rows)
    d = next(r for r in mine if r["default"])
    dfull = f" ({d['name']})" if d["short"] and d["kind"] != "mlx" else (" (Qwen3-VL)" if d["kind"] == "mlx" else "")
    lists = "-m alone lists every name" if TOOLS[tool]["flag"] == "-m" else f"{TOOLS[tool]['display']} on ? lists every name"
    return f"the model, default {label(d)}{dfull}; {lists}"


def example_part(mine):
    """A short piece of one listed name that picks out that name alone, to show that parts of names work."""
    for r in sorted(mine, key=lambda r: bool(r["short"])):
        pieces = [r["name"].split("-")[0], r["name"].split(":")[0]]
        if r["short"] and len(r["short"]) > 5:
            pieces.append(r["short"][:5])
        for piece in pieces:
            hits, how = match(mine, piece)
            if piece and piece != r["name"] and how == "part" and hits[0]["name"] == r["name"]:
                return piece
    return None


def print_list(tool, cfg, as_json=False, names=False, describe=False):
    """What TOOL's -m takes: a table for a person, plain names for completion, or JSON."""
    rows, inst = catalog(cfg, tool)
    mine = names_for(tool, cfg, rows)
    t = TOOLS[tool]
    if as_json:
        print(json.dumps({"ok": True, "tool": tool, "default": next((r["name"] for r in mine if r["default"]), None),
                          "installed_known": inst is not None,
                          "models": [{k: r[k] for k in ("name", "kind", "short", "aliases", "tier", "default", "note")}
                                     for r in mine]}))
        return
    if names:
        done = set()
        for r in mine:
            for w in [*r["aliases"], r["name"]]:
                if w in done:
                    continue
                done.add(w)
                desc = r["name"] if w != r["name"] else (f"{r['tier']} tier" if r["tier"] else r["note"] or KIND_WORDS[r["kind"]])
                desc += ", the default" if r["default"] else ""
                print(w.replace("\\", "\\\\").replace(":", "\\:") + ":" + desc if describe else w)
        return
    tty = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
    dm, bd, rs = ("\033[2m", "\033[1m", "\033[0m") if tty else ("", "", "")
    print(f"{bd}{t['display']} {t['flag']} NAME{rs} takes any of these (* = the default):")
    w1 = max(len(label(r)) + 2 for r in mine)
    w2 = max((len(r["name"]) for r in mine if r["short"]), default=0)
    for r in mine:
        lab = label(r) + (" *" if r["default"] else "")
        full = r["name"] if r["short"] else ""
        note = r["note"] or (f"{r['tier']} tier" if r["tier"] else "")
        more = (", also " + ", ".join(a for a in r["aliases"] if a != r["short"])) if len(r["aliases"]) > (1 if r["short"] else 0) else ""
        print(f"  {lab:<{w1}} {full:<{w2}}  {dm}{note}{more}{rs}".rstrip())
    extras = {"see": "mlx:<hf-repo>  any MLX vision repo, run outside Ollama",
              "imagine": "org/name  a Hugging Face repo, passed to mflux",
              "opencode": "provider/model  that cloud model (google/...); ollama/NAME  a local one by full name",
              "agent": "provider/model  that cloud model (google/...); ollama/NAME  a local one by full name"}
    if tool in extras:
        print(f"  {extras[tool]}")
    if inst is None and {"local", "vision"} & set(t["kinds"]):
        print(f"  {dm}the installed Ollama models could not be read, so any local name is passed on as typed{rs}")
    part = example_part(mine)
    shown = f" ({t['flag']} {part})" if part else ""
    print(f"{dm}a full name, the short name, or a piece only one name contains{shown} all work"
          f"; lm models --for TOOL covers: {' '.join(TOOLS)}{rs}")


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    cmd, rest = argv[0], argv[1:]
    if cmd == "tools":
        print(" ".join(TOOLS))
        return 0
    flags = {a for a in rest if a.startswith("--")}
    pos = [a for a in rest if not a.startswith("--")]
    if cmd == "opencode-setup":
        print(json.dumps(opencode_setup(pos[0] if pos else "")))
        return 0
    if not pos or pos[0] not in TOOLS:
        got = f"'{pos[0]}' is not one of them; " if pos and pos[0] else ""
        print(f"lm models --for: {got}name a tool: {' '.join(TOOLS)}", file=sys.stderr)
        return 2
    tool, cfg = pos[0], config()
    if cmd == "resolve":
        try:
            kind, name = resolve(tool, pos[1] if len(pos) > 1 else "", cfg)
        except Refusal as e:
            if "--json" in flags:
                print(json.dumps({"ok": False, "code": e.code, "message": str(e)}))
            print(str(e), file=sys.stderr)
            return 2
        print(json.dumps({"ok": True, "kind": kind, "name": name}) if "--json" in flags else f"{kind} {name}")
        return 0
    if cmd == "matches":
        # Every model TOOL takes that the value names, one per line: one for an exact name, all of a
        # family for a piece of a name (warm on qwen --all-matches loads them all).
        rows, _ = catalog(cfg, tool)
        hits, _ = match([r for r in rows if takes(tool, r)], pos[1] if len(pos) > 1 else "")
        print("\n".join(r["name"] for r in hits))
        return 0
    if cmd == "list":
        print_list(tool, cfg, "--json" in flags, "--names" in flags, "--describe" in flags)
        return 0
    if cmd == "help":
        print(help_line(tool, cfg))
        return 0
    print(f"models.py: unknown command '{cmd}' (resolve, matches, list, help, tools, opencode-setup)", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
