#!/usr/bin/env python3
"""Checks that lm cache deletes what it was asked to and nothing else, on a throwaway cache.

No real model is touched: both stores are temp folders and `ollama rm` is a stand-in script.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "lib" / "cache.py"
USED = "mlx-community/parakeet-tdt-0.6b-v3"     # lm hear loads it
results = []


def check(name, ok, detail=""):
    results.append(ok)
    if not ok:
        print(f"FAIL {name}  {detail}")


def make(tmp):
    """A hub with a used repo and an unused one sharing a blob, a token, and two Ollama models."""
    hub, shared = tmp / "hf" / "hub", tmp / "hf" / "hub" / "blobs" / "aa"
    shared.mkdir(parents=True)
    (shared / "both").write_bytes(b"x" * 1000)
    (shared / "lonely").write_bytes(b"x" * 500)
    for repo, blobs in ((USED, ["both"]), ("someone/unused-model", ["both", "lonely"])):
        folder = hub / ("models--" + repo.replace("/", "--"))
        (folder / "blobs").mkdir(parents=True)
        for b in blobs:
            (folder / "blobs" / b).symlink_to(shared / b)
    (tmp / "hf" / "token").write_text("secret")
    for model, tag in (("gemma4", "26b"), ("oldmodel", "latest"), ("pinned", "7b"), ("muse-glimmer-1.5", "30b")):
        d = tmp / "ollama" / "manifests" / "registry.ollama.ai" / "library" / model
        d.mkdir(parents=True)
        (d / tag).write_text(json.dumps({"layers": [{"digest": f"sha256:{model}", "size": 2000}]}))
    fake = tmp / "rm.sh"
    fake.write_text(f'#!/bin/sh\necho "$1" >> "{tmp}/removed"\n')
    fake.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k != "HF_HUB_CACHE"}
    (tmp / "ps").write_text("")
    env.update(HF_HOME=str(tmp / "hf"), OLLAMA_MODELS=str(tmp / "ollama"), LM_CACHE_OLLAMA_RM=str(fake),
               LM_DOWNLOAD_HOME=str(tmp / "downloads"), LM_DOWNLOAD_PS=str(tmp / "ps"),
               LM_SETTINGS_FILE=str(tmp / "settings.toml"))
    return env


def run(env, *args):
    return subprocess.run([sys.executable, str(CACHE), *args], env=env, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=60)


def repo(tmp, name):
    return tmp / "hf" / "hub" / ("models--" + name.replace("/", "--"))


with tempfile.TemporaryDirectory() as d:
    tmp = Path(d).resolve()
    env = make(tmp)
    blobs, removed = tmp / "hf" / "hub" / "blobs" / "aa", tmp / "removed"

    got = json.loads(run(env, "--json").stdout)
    by = {e["name"]: e for e in got["entries"]}
    check("a repo lm loads is in use", by[USED]["in_use"])
    check("a repo nothing names is not", not by["someone/unused-model"]["in_use"])
    check("a configured Ollama model is in use", by["gemma4:26b"]["in_use"] and not by["oldmodel"]["in_use"])
    check("a shared blob counts toward its repo", by[USED]["bytes"] == 1000, by[USED])
    check("a shared blob is counted once in the total", got["total_bytes"] == 1500 + 8000, got["total_bytes"])

    check("a model lm opencode has a setup for is in use", by["muse-glimmer-1.5:30b"]["in_use"], by["muse-glimmer-1.5:30b"])
    check("a name that is not there is not kept", run(env, "keep", "nope").returncode == 2)
    check("keep takes a name", run(env, "keep", "pinned:7b", "oldmodel").returncode == 0)
    check("and gives one back", json.loads(run(env, "keep", "oldmodel", "--off", "--json").stdout)["kept"] == ["pinned:7b"])

    for label, args, code in (("no terminal and no --yes", ["clear"], 2), ("--dry-run", ["clear", "--also-used", "--dry-run"], 0),
                              ("an unknown name", ["clear", "oldmodel", "nope", "--yes"], 2),
                              ("an unknown flag", ["clear", "--unused", "--yes"], 2)):
        p = run(env, *args)
        check(f"{label} deletes nothing", p.returncode == code and repo(tmp, USED).exists()
              and repo(tmp, "someone/unused-model").exists() and not removed.exists(), p.stdout + p.stderr)

    p = run(env, "clear", "--yes")
    check("a bare clear succeeds", p.returncode == 0, p.stderr)
    check("a bare clear removes the unused repo", not repo(tmp, "someone/unused-model").exists())
    check("a bare clear keeps the used repo", repo(tmp, USED).exists())
    check("a blob a kept repo links survives", (blobs / "both").exists())
    check("a blob only the deleted repo linked goes", not (blobs / "lonely").exists())
    check("a bare clear removes only the unused Ollama model", removed.read_text().split() == ["oldmodel"])

    p = run(env, "clear", "--also-used", "--yes")
    check("--also-used removes the rest", p.returncode == 0 and not repo(tmp, USED).exists()
          and not (blobs / "both").exists(), p.stderr)
    check("no bulk clear deletes a kept model", "pinned:7b" not in removed.read_text())
    check("its own name does", run(env, "clear", "pinned:7b", "--yes").returncode == 0 and "pinned:7b" in removed.read_text())
    check("the login token is never touched", (tmp / "hf" / "token").read_text() == "secret")

print(f"{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)
