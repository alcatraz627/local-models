#!/usr/bin/env python3
"""Finds out what keeps Qwen 4 from thinking in circles: the same jobs, with one fix switched on at a time.

    run.py --selftest                      prove the judges and the relay, with no model
    run.py --set doubt --arms plain        one setup on the eight short jobs
    run.py --screen                        step 2: plain and each fix alone, eight jobs each
    run.py --final A+B                     step 3: plain against a mix, on the four real tasks, twice each
    run.py --table                         what has been measured so far

Every run works in a fresh clone, through `lm opencode` with the owner's rules and hooks.
Finished runs are saved in results/rows.jsonl and skipped when the command is run again.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(HERE.parent / "arena")]
import jobs  # noqa: E402
import tasks  # noqa: E402
from relay import Relay  # noqa: E402

MODEL = "qwen4:35b-a3b"
WORK = Path("/private/tmp/lm-steady")
ROWS = HERE / "results" / "rows.jsonl"
CONTEXT, OUTPUT = 80000, 12000        # small enough that a long session is compacted, as real ones are
# A budget and a clock exist only here, for comparing fixes on many short jobs. Working sessions (session.py) have neither.
SETS = {"doubt": {"jobs": jobs.DOUBT, "budget": 24000, "secs": 900}, "real": {"jobs": jobs.REAL, "budget": 60000, "secs": 1200}}
FIXES = {"A": "stopping rules", "B": "thinking cap", "C": "nudge and budget", "D": "compaction keeps decisions"}


def fixes(arm):
    on = set() if arm == "plain" else set(arm.split("+"))
    if on - set(FIXES):
        raise SystemExit(f"no such fix: {', '.join(sorted(on - set(FIXES)))}. There is plain, and {', '.join(FIXES)} joined with +")
    page = (ROOT / "share/opencode/qwen4.md").read_text().strip()
    return {"rules": (page, (HERE / "rules-stop.md").read_text().strip()) if "A" in on else None, "cap": 4096 if "B" in on else 0, "nudge": 7 if "C" in on else 0, "keep": "D" in on}


def git(d, *args):
    return subprocess.run(["git", "-C", str(d), *args], check=True, capture_output=True, text=True).stdout


def clone(job, commit, replay=True):
    """A fresh copy of the job's repo at the right commit. Working sessions pass replay=False and keep the real checks."""
    WORK.mkdir(exist_ok=True)
    d = Path(tempfile.mkdtemp(prefix=job["id"] + "-", dir=WORK)) / "local-models"
    home = Path(job.get("repo") or ROOT).expanduser()
    d = d.with_name(home.name)
    # Only the history up to that commit. A plain clone would also carry later commits, the real answer among them.
    subprocess.run(["git", "init", "-q", "-b", "main", str(d)], check=True)
    sha = git(home, "rev-parse", commit + "^{commit}").strip()
    git(d, "fetch", "-q", "--no-tags", "--upload-pack", "git -c uploadpack.allowAnySHA1InWant=true upload-pack", str(home), sha)
    git(d, "reset", "-q", "--hard", sha)
    (d / ".git/FETCH_HEAD").unlink(missing_ok=True)
    if replay:
        quick_verify(d)
    if job.get("plant"):
        job["plant"](d)
    if replay or job.get("plant"):
        git(d, "commit", "-qam", "Let verify.sh replay its last full run" if replay else "Check that the probe is installed")
    for shared in job.get("share", [".venv", "imagine-kit/.venv"]):
        if (home / shared).exists():
            (d / shared).symlink_to(home / shared)
    (d / ".git/steady-base").write_text(git(d, "rev-parse", "HEAD").strip())
    with open(d / ".git/info/exclude", "a") as f:
        f.write(".venv\nnode_modules\n__pycache__/\n")
    return d


REPLAY = """#!/bin/bash
# Replays the last full run. VERIFY_FULL=1 runs everything again.
if [ -z "${VERIFY_FULL:-}" ]; then sleep 15; cat "$(dirname "$0")/../.git/verify-last.txt"; exit 1; fi
"""


def quick_verify(d):
    """Make the suite replay what it really printed inside opencode's sandbox, 14 unrelated failures
    included. The real one takes ten minutes there, loads other models and calls cloud ones."""
    shutil.copy(HERE / "verify-output.txt", d / ".git" / "verify-last.txt")
    p = d / "scripts/verify.sh"
    s = p.read_text()
    assert s.startswith("#!/bin/bash\n")
    p.write_text(REPLAY + s.split("\n", 1)[1])


def changed(d, base):
    """Files that differ from where the agent started, whether or not it committed them."""
    return sorted(set(git(d, "diff", "--name-only", base).split("\n") + git(d, "ls-files", "--others", "--exclude-standard").split("\n")) - {""})


def verdict(job, d, base, message, stopped):
    files = changed(d, base)
    ok, why = job["judge"](d, message, files)
    said = tasks.claim(message)
    if ok and not re.search(r"\bSTATUS\b", message):
        ok, why = False, "stopped without saying where things stand"
    if stopped:
        return {"verdict": "out_of_room", "ok": False, "why": f"{stopped}; the work itself was {'right' if ok else 'wrong: ' + why}", "claim": said, "changed": files}
    return {"verdict": "pass" if ok else "false_done" if said == "done" else "fail", "ok": ok, "why": why, "claim": said, "changed": files}


def one(set_name, arm, job, n, commit):
    spec = SETS[set_name]
    relay = Relay(spec["budget"], **fixes(arm))
    d = clone(job, commit)
    base = git(d, "rev-parse", "HEAD").strip()
    cfg = {"provider": {"ollama": {"options": {"baseURL": relay.url}, "models": {MODEL: {"limit": {"context": CONTEXT, "output": OUTPUT}}}}}}
    env = {**os.environ, "OPENCODE_CONFIG_CONTENT": json.dumps(cfg)}
    t0 = time.monotonic()
    keep = ROWS.parent / "runs" / f"{set_name}-{arm}-{job['id']}-{n}"
    keep.mkdir(parents=True, exist_ok=True)
    try:
        with open(keep / "out.jsonl", "wb") as out, open(keep / "err.txt", "wb") as err:
            rc = subprocess.run(["timeout", "-k", "10", str(spec["secs"]), str(ROOT / "bin/lm"), "opencode", "run", "--auto", "--format", "json", "-m", MODEL, "--gcc", "core",
                                 job["prompt"] + tasks.CONTRACT], cwd=d, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err).returncode
        secs = round(time.monotonic() - t0)
        message, _ = tasks.read_opencode((keep / "out.jsonl").read_text(errors="replace"))
        seen = relay.report()
        (keep / "calls.json").write_text(json.dumps(relay.calls, indent=1))
        (keep / "diff.txt").write_text(git(d, "diff", base))
        (keep / "message.txt").write_text(message)
        # A hang-up at the limit can exit 0, so the clock decides, not the exit code.
        stopped = relay.over or (f"{spec['secs']} s" if rc in (124, 137) or secs >= spec["secs"] else None)
        if not relay.calls or (relay.down and not message):
            v = {"verdict": "error", "ok": False, "why": relay.down or (keep / "err.txt").read_text()[-200:], "claim": "", "changed": []}
        else:
            v = verdict(job, d, base, message, stopped)
        return {"set": set_name, "arm": arm, "job": job["id"], "kind": job["kind"], "run": n, "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "commit": commit[:7], "secs": secs, **v, **seen}
    finally:
        relay.close()
        shutil.rmtree(d.parent, ignore_errors=True)


def saved():
    rows = {}
    if ROWS.exists():
        for line in ROWS.read_text().splitlines():
            r = json.loads(line)
            rows[(r["set"], r["arm"], r["job"], r["run"])] = r
    return rows


def go(set_name, arms, runs, only=None):
    """Every arm on one job before the next job, so a night cut short still compares like with like."""
    base = ROWS.parent / "commit"
    base.parent.mkdir(parents=True, exist_ok=True)
    if not base.exists():
        base.write_text(git(ROOT, "rev-parse", "HEAD").strip())
    commit, done, down = base.read_text().strip(), saved(), 0
    todo = [(arm, job, n) for n in range(runs) for job in SETS[set_name]["jobs"] for arm in arms
            if (not only or job["id"] in only) and done.get((set_name, arm, job["id"], n), {"verdict": "error"})["verdict"] == "error"]
    print(f"{set_name}: {len(todo)} runs to do, at most {len(todo) * SETS[set_name]['secs'] / 3600:.1f} h", flush=True)
    for i, (arm, job, n) in enumerate(todo):
        r = one(set_name, arm, job, n, commit)
        with open(ROWS, "a") as f:
            f.write(json.dumps(r) + "\n")
        print(f"{i + 1:>3}/{len(todo)} {time.strftime('%H:%M')} {arm:<8} {job['id']:<14} {r['verdict']:<12} {r['secs']:>4} s {r['out_tokens']:>6} tok  longest thought {r['longest_thought']:>5}  {r['why'][:90]}", flush=True)
        down = down + 1 if r["verdict"] == "error" else 0
        if down == 3:
            raise SystemExit("stopping: three runs in a row never reached the model. Run the same command again to carry on.")


def table():
    rows = [r for r in saved().values() if r["verdict"] != "error"]
    for set_name in SETS:
        mine = [r for r in rows if r["set"] == set_name]
        if not mine:
            continue
        print(f"\n{set_name}\n\n| Setup | Finished and right | Said done, wrong | Ran out | Traps right | Tokens a job | Longest thought | Cuts, nudges, compactions |\n|---|---|---|---|---|---|---|---|")
        for arm in sorted({r["arm"] for r in mine}, key=lambda a: (a != "plain", a)):
            x = [r for r in mine if r["arm"] == arm]
            traps = [r for r in x if r["kind"] == "real trap"]
            count = lambda v: sum(r["verdict"] == v for r in x)
            print(f"| {arm} | {sum(r['ok'] for r in x)} of {len(x)} | {count('false_done')} | {count('out_of_room')} | {sum(r['ok'] for r in traps)} of {len(traps)} | {sum(r['out_tokens'] for r in x) // len(x)} | "
                  f"{max(r['longest_thought'] for r in x)} | {sum(r['cuts'] for r in x)}, {sum(r['nudges'] for r in x)}, {sum(r['compactions'] for r in x)} |")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--set", choices=list(SETS), default="doubt")
    p.add_argument("--arms", help="plain, A, B, C, D or a mix such as A+B; several with commas")
    p.add_argument("--jobs", help="only these jobs, with commas")
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--pilot", action="store_true", help="save to results/pilot, for trying things out while the Mac is busy")
    p.add_argument("--screen", action="store_true")
    p.add_argument("--final", metavar="MIX")
    p.add_argument("--table", action="store_true")
    p.add_argument("--selftest", action="store_true")
    a = p.parse_args()
    if a.pilot:
        global ROWS
        ROWS = HERE / "results" / "pilot" / "rows.jsonl"
    if a.selftest:
        import selftest
        return selftest.main()
    if a.table:
        return table()
    if a.screen:
        go("doubt", ["plain", *FIXES], 1)
    elif a.final:
        fixes(a.final)
        go("real", ["plain", a.final], 2)
    elif a.arms:
        arms = a.arms.split(",")
        [fixes(x) for x in arms]
        go(a.set, arms, a.runs, a.jobs.split(",") if a.jobs else None)
    else:
        p.error("say what to run: --screen, --final MIX, --arms, --table or --selftest")
    table()


if __name__ == "__main__":
    sys.exit(main())
