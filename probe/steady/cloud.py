#!/usr/bin/env python3
"""Gives a growing job to Claude Code in the same copy of the repo, with the same messages, as a yardstick.

    cloud.py JOB [--model sonnet]

Leaves the same record as session.py, so `session.py grade RUN` reads both the same way. It spends the
owner's weekly Claude usage, so each run prints what it used.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import jobs  # noqa: E402
import session  # noqa: E402

bench = session.bench


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("job")
    p.add_argument("--model", default="sonnet")
    a = p.parse_args()
    job = next(j for j in jobs.GROW if j["id"] == a.job)
    d = session.RUNS / f"{time.strftime('%m%d-%H%M')}-{a.job}-c"
    d.mkdir(parents=True)
    repo = bench.clone(job, bench.git(session.ROOT, "rev-parse", session.START + "^{commit}").strip(), replay=False)
    base = bench.git(repo, "rev-parse", "HEAD").strip()
    # The answers and the other runs stay out of sight, as they do for a local model.
    hide = " ".join(f'(subpath "{session.ROOT / x}")' for x in ("probe", ".claude", ".git"))
    box = ["/usr/bin/sandbox-exec", "-p", f"(version 1)(allow default)(deny file-read* file-write* {hide})"]
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_CODE_SESSION") and k != "CLAUDE_IPC_ALIAS"}
    env["PATH"] = f"{repo}/bin:{env['PATH']}"
    t0, sid, used, diffs = time.time(), None, {"out": 0, "usd": 0.0, "turns": 0}, 0
    state = {"run": d.name, "job": a.job, "arm": a.model, "model": a.model, "status": "working"}
    session.write(d / "state.json", state)
    broken = None
    for text in [job["prompt"], *job["then"]]:
        with open(d / "conversation.md", "a") as f:
            f.write(f"\n## Owner, minute {(time.time() - t0) / 60:.1f}\n\n{text}\n")
        cmd = [*box, "claude", "-p", "--model", a.model, "--output-format", "json", "--permission-mode", "bypassPermissions", *(["--resume", sid] if sid else [])]
        r = subprocess.run(cmd, cwd=repo, env=env, input=text, capture_output=True, text=True)
        (d / "raw.jsonl").open("a").write(json.dumps({"rc": r.returncode, "out": r.stdout[-20000:], "err": r.stderr[-3000:]}) + "\n")
        try:
            got = json.loads(r.stdout[r.stdout.index("{"):])
        except ValueError:
            broken = f"no answer (exit {r.returncode}): {(r.stderr or r.stdout)[-300:]}"
            break
        sid = got.get("session_id") or sid
        used["out"] += (got.get("usage") or {}).get("output_tokens", 0)
        used["usd"] += got.get("total_cost_usd") or 0
        used["turns"] += got.get("num_turns") or 0
        with open(d / "conversation.md", "a") as f:
            f.write(f"\n## Model, minute {(time.time() - t0) / 60:.1f}\n\n{got.get('result', '')}\n")
        diffs += 1
        # New files count too, without touching the job's own git index.
        index = d / "index"
        shutil.copy(repo / ".git/index", index)
        genv = {**os.environ, "GIT_INDEX_FILE": str(index)}
        subprocess.run(["git", "-C", str(repo), "add", "-A"], env=genv, capture_output=True)
        change = subprocess.run(["git", "-C", str(repo), "diff", "--cached", base], env=genv, capture_output=True, text=True).stdout
        (d / f"diff-{diffs:03d}.txt").write_text(change)
        (d / "final-diff.txt").write_text(change)
    shutil.move(str(repo), d / "work")
    shutil.rmtree(repo.parent, ignore_errors=True)
    session.write(d / "state.json", {**state, "status": "over", "broken": broken, "minutes": round((time.time() - t0) / 60, 1), **used})
    print(json.dumps({"run": d.name, "broken": broken, "minutes": round((time.time() - t0) / 60, 1), **used}))
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
