#!/usr/bin/env python3
"""Says where a model name comes from before it is kept as a setting: on this Mac, a cloud
provider, a download, or nowhere.

`check(row, name)` judges a name for one row of lib/settings.toml and returns
{"verdict", "lines"}. "ok" runs today. "warn" can be saved but will not run yet, or is unknown.
"refuse" is a name the setting does not take, so lm would ignore it.

A name that is not on this Mac is looked up at the Ollama registry or Hugging Face, which sends
that name to the site. LM_BROWSE_REGISTRY and LM_BROWSE_HF point the lookups elsewhere.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import browse  # noqa: E402
import models  # noqa: E402
from cache import hf_entries, ollama_entries, size_text  # noqa: E402

REGISTRY = os.environ.get("LM_BROWSE_REGISTRY") or "https://registry.ollama.ai"
CLOUD = {"gemini": "Google Gemini API, with your paid API key",
         "gpt": "OpenAI, through your Codex login"}


def short(path):
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path.startswith(home + os.sep) else path


def on_disk():
    """{name: (bytes, folder or manifest, store)} for every model here."""
    out = {}
    for e in hf_entries():
        if e["path"].rsplit(os.sep, 1)[-1].startswith("models--"):
            out[e["name"]] = (sum(e["files"].values()), e["path"], "Hugging Face cache")
    for e in ollama_entries():
        out[e["name"]] = (sum(e["files"].values()), e["path"], "Ollama")
    return out


def here_lines(entry):
    size, path, store = entry
    return [("source", f"on this Mac, {store}"), ("size", size_text(size)), ("path", short(path))]


def registry_bytes(name):
    """The download size of an Ollama tag, or None when the registry has no such tag."""
    repo, _, tag = name.partition(":")
    if "/" not in repo:
        repo = "library/" + repo
    req = urllib.request.Request(f"{REGISTRY}/v2/{repo}/manifests/{tag or 'latest'}",
                                 headers={"Accept": "application/vnd.docker.distribution.manifest.v2+json",
                                          "User-Agent": "lm"})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            doc = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code in (400, 404):
            return None
        raise
    return sum(layer.get("size", 0) for layer in [doc.get("config") or {}] + doc.get("layers", []))


def online(name):
    """(where it can be downloaded from, bytes), None when no site has it, or False when none could be asked."""
    bare = name.removeprefix("mlx:")
    try:
        if bare.startswith("hf.co/"):
            repo, _, quant = bare.removeprefix("hf.co/").partition(":")
            got = browse.variants(repo, "gguf")
            hit = [v for v in got if not quant or v["name"].endswith(":" + quant.upper())]
            return ("Hugging Face", hit[0]["bytes"]) if hit else None
        if re.fullmatch(r"[\w.-]+/[\w.-]+", bare):
            try:
                return ("Hugging Face", browse.variants(bare, "mlx")[0]["bytes"])
            except browse.Unreadable as e:
                if not e.missing:
                    raise
        size = registry_bytes(bare)
        return None if size is None else ("the Ollama library", size)
    except browse.Unreadable as e:
        return None if e.missing else False
    except (OSError, ValueError, TypeError, AttributeError, KeyError):      # an answer of a shape lm does not know
        return False


def place(name, have=None, remote=True):
    """One concrete model name: ("ok", lines) when it is here, else ("warn", lines) saying what is known."""
    have = on_disk() if have is None else have
    bare = models.bare(name.removeprefix("mlx:"))
    if bare in have:
        return "ok", here_lines(have[bare])
    if not remote:
        return "warn", [("source", "not on this Mac")]
    found = online(name)
    if found:
        source, size = found
        get = name.removeprefix("mlx:")
        if source == "the Ollama library" and "/" in get and ":" not in get:
            get += ":latest"        # without a tag, lm download reads org/name as a Hugging Face repo
        return "warn", [("source", f"not on this Mac; on {source}"), ("download", size_text(size)),
                        ("get it", f"lm download start {get}")]
    if found is False:
        return "warn", [("source", "not on this Mac"), ("checked", "no: the model sites could not be reached")]
    return "warn", [("source", "not found: not on this Mac, and no model site has that name")]


def cloud(kind, name):
    return [("source", "cloud, so the text you send leaves this Mac"), ("provider", CLOUD.get(kind, name.split("/")[0])),
            ("model", name)]


def check_tool_name(row, name, have, cfg, remote):
    """A name for a row whose tool takes -m: the tool's own resolver decides what it runs."""
    tool = row["tools"][0]
    try:
        kind, real = models.resolve(tool, name, cfg)
    except models.Refusal as e:
        lines = [("problem", e.reason.split("\n")[0])]
        if remote and not name.startswith("-") and models.bare(name) not in have:
            found = online(name)
            if found:
                lines += [("on", f"{found[0]}, {size_text(found[1])}"), ("get it", f"lm download start {name}")]
        return {"verdict": "refuse", "lines": lines}
    if kind in CLOUD or kind == "cloud":
        return {"verdict": "ok", "lines": cloud(kind, real)}
    if kind == "image":
        return {"verdict": "ok", "lines": [("source", "an lm imagine model on this Mac"), ("model", real)]}
    verdict, lines = place(real, have, remote)
    if real != name:
        lines = [("model", f"{name} is {real}")] + lines
    return {"verdict": verdict, "lines": lines}


def check_class_name(row, name, have, cfg, remote):
    """A name for models.*: the value goes to the tool as it is, so it must be the model's full name."""
    if row["key"] == "models.image":
        for short_name, aliases, note in models.IMAGE_MODELS:
            if name == short_name or name in aliases:
                return {"verdict": "ok", "lines": [("source", "an lm imagine model, run by mflux"), ("note", note)]}
    elif name in models.TIERS:
        return {"verdict": "warn", "lines": [("problem", f"'{name}' is a class word; this setting takes a model's own name")]}
    verdict, lines = place(name, have, remote)
    if verdict == "ok" and row["key"] == "models.vision" and not models.installed_ollama(cfg or models.config()).get(models.bare(name)):
        return {"verdict": "warn", "lines": [("problem", "this model does not read images")] + lines}
    return {"verdict": verdict, "lines": lines}


def check(row, name, cfg=None, remote=True, have=None):
    """Judge NAME for ROW. `models` rows take a comma list, judged by its worst name."""
    name = name.strip()
    have = on_disk() if have is None else have
    if name == row.get("default") and name == "":
        return {"verdict": "ok", "lines": [("source", "unset: the tool picks")]}
    if row["type"] == "models":
        parts = [p.strip() for p in name.split(",") if p.strip() and p.strip() != "none"]
        worst, lines = "ok", []
        for p in parts:
            got = check_tool_name(row, p, have, cfg, remote)
            lines.append((p, got["lines"][0][1] if got["lines"] else ""))
            worst = max(worst, got["verdict"], key=("ok", "warn", "refuse").index)
        return {"verdict": worst, "lines": lines or [("source", "no helpers")]}
    if name == "auto" and row["key"] == "see.model":
        return {"verdict": "ok", "lines": [("source", "see picks the MLX model itself")]}
    if row["type"] == "model":
        return check_tool_name(row, name, have, cfg, remote)
    return check_class_name(row, name, have, cfg, remote)


def text_lines(result):
    wide = max((len(label) for label, _ in result["lines"]), default=0)
    return [f"{label:<{wide}}  {value}" for label, value in result["lines"]]
