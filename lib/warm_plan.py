#!/usr/bin/env python3
"""Whether several local models fit in memory together, checked before warm loads any of them.

warm on with more than one model asks this first, so a set that cannot fit is refused with the
numbers instead of loading half of it and meeting the memory guard. A model already loaded
needs no new room.

Usage: warm_plan.py NAME...   prints one row per model, then a verdict line; exit 0 fits, 3 does not.
WARM_FREE_GB overrides the measured free memory (the contract test uses it to induce a refusal).
"""
import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lmnet import free_gb  # noqa: E402  (the same free-memory reading lm net uses before a wake)

HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
MARGIN_GB = 4   # left for the system and whatever the user runs alongside


def api(path):
    try:
        with urllib.request.urlopen(HOST + path, timeout=3) as r:
            return json.loads(r.read().decode()).get("models") or []
    except (OSError, ValueError):
        return []


def same(row_name, name):
    return row_name == name or row_name == name + ":latest"


def main(names):
    tags, loaded = api("/api/tags"), api("/api/ps")
    need = 0.0
    for n in names:
        size = next((m.get("size", 0) for m in tags if same(m.get("name", ""), n)), 0) / 2**30
        is_loaded = any(same(m.get("name", ""), n) for m in loaded)
        if not is_loaded:
            need += size
        print(f"{n}\t{size:.1f} GB\t{'loaded' if is_loaded else 'to load'}")
    free = float(os.environ.get("WARM_FREE_GB") or free_gb())
    fits = need <= free - MARGIN_GB
    print(f"{'fits' if fits else 'too big'}: {need:.1f} GB to load, {free:.1f} GB free, {MARGIN_GB} GB kept back "
          "(download sizes; a model with a long context takes more once loaded)")
    return 0 if fits else 3


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
