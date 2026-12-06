#!/usr/bin/env python3
"""Reruns the fifteen replay questions through lm research, two at a time.

The questions and where each answer lives are in the brittleness plan folder
(research-questions.txt and research-replay.md). Two extra runs cover the plan's
single-question tasks: the vg question with --dir (R9) and the Chrome question with
--no-web (R10). Each result is saved as OUT/<name>.json; a name whose file already
exists is skipped, so running the same command again resumes an interrupted replay.

Run: python3 scripts/research-replay.py [--out DIR] [--jobs N] [--only q3,q4,...]
Every run sends a question and staged files to Gemini.
"""
import argparse
import json
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLAN = os.path.join(ROOT, ".claude/output/20261206-1441-lm-brittleness-plan")
VG = os.path.expanduser("~/Code/Versable/vg")

ap = argparse.ArgumentParser()
ap.add_argument("--out", default=os.path.join(ROOT, "outputs/research-replay"))
ap.add_argument("--jobs", type=int, default=2)
ap.add_argument("--only", default="")
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
qs = open(os.path.join(PLAN, "research-questions.txt")).read().splitlines()
lm = os.path.join(ROOT, "bin/lm")
jobs = [(f"q{n}", [lm, "research", "--json", q]) for n, q in enumerate(qs, 1)]
jobs += [("q1-dir", [lm, "research", "--json", "--dir", VG, qs[0]]),
         ("q9-noweb", [lm, "research", "--json", "--no-web", qs[8]])]
only = {x for x in a.only.split(",") if x}
jobs = [j for j in jobs if (not only or j[0] in only) and not os.path.exists(os.path.join(a.out, j[0] + ".json"))]


def go(job):
    name, argv = job
    t0 = time.time()
    r = subprocess.run(argv, capture_output=True, text=True, cwd=ROOT, stdin=subprocess.DEVNULL, timeout=1500)
    try:
        out = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        out = {"raw": r.stdout[-2000:]}
    res = {"name": name, "rc": r.returncode, "secs": round(time.time() - t0), "out": out, "stderr": r.stderr[-2000:]}
    with open(os.path.join(a.out, name + ".json"), "w") as fh:
        json.dump(res, fh, indent=1)
    return name, r.returncode, res["secs"]


print(f"{len(jobs)} to run, {a.jobs} at a time, results in {a.out}", flush=True)
with ThreadPoolExecutor(max_workers=a.jobs) as ex:
    for name, rc, secs in ex.map(go, jobs):
        print(name, rc, f"{secs}s", flush=True)
