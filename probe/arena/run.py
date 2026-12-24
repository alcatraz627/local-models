#!/usr/bin/env python3
"""The arena: one set of jobs given to several models, scored by code, to say which model should hold
which place in lm.

    run.py --list                          the cases, by track
    run.py --target qwen3.6 --estimate     how long a run would take
    run.py --target qwen3.6                every track, three times; run it again to carry on
    run.py --target qwen3.6 --track tools,reason --case M01 --runs 1
    run.py --target qwen3.6 --quick        about 15 cases, once each
    run.py --judge                         the blind prose comparison, after the targets have run
    run.py --report                        writes REPORT.md
    run.py --rescore                       scores the saved replies again, with no model
    run.py --selftest                      proves the scorers and the runner, with no model

One JSON line is saved after every call, in results/<target>/rows.jsonl.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
import tomllib
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True

import cases  # noqa: E402
import client  # noqa: E402
import convo  # noqa: E402
import scorers  # noqa: E402
import tasks  # noqa: E402

RUNS = 3
# What one run of one case costs a model that answers at a normal length: (tokens written, tokens read,
# seconds spent on neither). A guess, for the estimate only; a run in progress corrects it with its own
# timings. Agent reading leaves out opencode's own long prompt, which the server keeps between tasks.
COST = {"quick": (90, 400, 0.3), "tools": (350, 1500, 0.5), "oneshot": (1300, 500, 0.5), "review": (800, 900, 0.3), "reason": (900, 500, 0.3), "prose": (900, 4500, 0.3), "longctx": (250, 2000, 0.5),
        "agent": (4000, 8000, 8), "delegate": (1400, 6000, 5)}
ORDER = ["quick", "tools", "oneshot", "review", "reason", "prose", "longctx", "agent", "delegate"]
DOWN_LIMIT = 3


def load_targets(path=None):
    cfg = tomllib.loads(Path(path or HERE / "targets.toml").read_text())
    for name, t in cfg["targets"].items():
        t["name"] = name
        if t.get("key_file"):
            t["key"] = Path(t["key_file"]).expanduser().read_text().strip()
    return cfg


def stamp(case):
    """A fingerprint of what the model is shown and how much room it has. A changed case is run again, never compared with old rows."""
    if isinstance(case, tasks.Task):
        seen = [case.prompt, {k: hashlib.sha256(v).hexdigest() for k, v in sorted(case.repo.items())}, case.spec.get("helper", []), case.spec.get("budget"), case.spec.get("timeout"), (HERE / "delegate" / "lm-tools.md").read_text()]
    else:
        seen = [case.get(k) for k in ("system", "prompt", "turns", "tools", "schema", "max_tokens", "timeout")]
    return hashlib.sha256(json.dumps(seen, sort_keys=True).encode()).hexdigest()[:12]


def everything():
    """Every case as (id, track, quick, the case)."""
    return [(c["id"], c["track"], c["quick"], c) for c in cases.TEXT] + [(t.id, t.track, t.quick, t) for t in tasks.load()]


def pick(tracks=None, ids=None, quick=False):
    out = [e for e in everything() if (not tracks or e[1] in tracks) and (not ids or any(e[0] == i or e[0].startswith(i + "-") for i in ids)) and (not quick or e[2])]
    if ids and (lost := [i for i in ids if not any(e[0] == i or e[0].startswith(i + "-") for e in out)]):
        raise SystemExit(f"no such case: {', '.join(lost)} (run.py --list shows them)")
    return out


def rows_path(target, out):
    return Path(out or HERE / "results") / re.sub(r"[^A-Za-z0-9._-]+", "_", target) / "rows.jsonl"


def read_rows(path):
    """Saved rows, the newest for each case and run. A line cut short by a crash is skipped."""
    rows = {}
    if path.exists():
        for line in path.read_text().splitlines():
            try:
                r = json.loads(line)
                rows[(r["case"], r["run"])] = r
            except (ValueError, KeyError):
                continue
    return rows


def save(path, row):
    path.parent.mkdir(parents=True, exist_ok=True)
    cut = path.exists() and path.stat().st_size and not path.read_bytes().endswith(b"\n")
    with path.open("a") as fh:
        fh.write(("\n" if cut else "") + json.dumps(row, ensure_ascii=False) + "\n")
        fh.flush()


def serves(target, track):
    """Whether a target can take a track. A target with no server address only does agent work."""
    if track in target.get("skip", []):
        return False
    return bool(target.get("agent")) if track in ("agent", "delegate") else bool(target.get("base_url"))


# ---- one case ----

def run_text(case, target, n):
    """One run of a text case: the conversation, its score, and what it cost."""
    body = target.get("track_body", {}).get(case["track"])
    got = []
    schema = case.get("schema") if target.get("json_schema", True) else None
    refused = []

    def chat(msgs, c):
        ask = lambda s: client.chat(target, msgs, c.get("max_tokens", 8192), c.get("timeout", 300), body, c.get("tools"), s, seed=n + 1)
        use = None if refused else schema
        try:
            r = ask(use)
        except client.BadRequest:
            if not use:
                raise
            refused.append(1)
            r = ask(None)
        got.append(r)
        if r["finish"] in ("length", "time"):
            raise RanAway(r)
        return r
    ran = None
    try:
        reply = convo.carry_out(case, chat)
    except RanAway as e:
        ran, reply = e.args[0], e.args[0]["text"]
    if ran:
        what = "token cap" if ran["finish"] == "length" else "time limit"
        verdict, v = "ran_away", {"why": f"hit the {what} with {ran['think_tokens']} thinking tokens", "share": 0.0}
    else:
        v = scorers.score(case["kind"], case["args"], reply)
        verdict = "pass" if v["ok"] else "fail"
    total = lambda k: sum(g[k] for g in got)
    return {"verdict": verdict, "why": v["why"], "share": v["share"], "secs": round(total("secs"), 2), "ttft": got[0]["ttft"] and round(got[0]["ttft"], 2), "ttfa": got[0]["ttfa"] and round(got[0]["ttfa"], 2),
            "out_tokens": total("out_tokens"), "think_tokens": total("think_tokens"), "think_guess": any(g["think_guess"] for g in got), "prompt_tokens": max(g["prompt_tokens"] for g in got),
            "calls": len(got), "finish": got[-1]["finish"], "cap": bool(ran), "schema_refused": bool(refused), "served": got[0]["served"], "reply": reply, "thinking": got[-1]["thinking"][-6000:]}


class RanAway(Exception):
    pass


def run_task(task, target, cfg, n, folder):
    r = tasks.run_agent(task, cfg["agents"][target["agent"]], target, keep=folder / "agent" / f"run{n}")
    if "down" in r:
        raise client.ServerDown(r["down"])
    v = r["verdict"]
    return {"verdict": v["kind"], "why": v["why"], "share": v["share"], "claim": v["claim"], "changed": v["changed"], "tests": v["tests"], "helper_calls": v["helper_calls"], "secs": round(r["secs"], 2),
            "ttft": r["ttft"], "ttfa": None, "out_tokens": r["out_tokens"], "think_tokens": r["think_tokens"], "think_guess": r["think_guess"], "prompt_tokens": r["prompt_tokens"], "calls": r["model_calls"],
            "tools": r["tools"], "cap": v["kind"] == "ran_away", "finish": "stop", "served": target.get("model"), "reply": r["reply"], "final": r["final"], "usd": r.get("usd")}


# ---- the run ----

def estimate(todo, tps, read_tps=900):
    """Seconds for a list of (entry, run). A long document is read once and then reused by the server."""
    secs, docs = 0.0, set()
    for (cid, track, _q, case), _n in todo:
        out, read, other = COST[track]
        secs += out / tps + read / read_tps + other
        if track == "longctx" and case["doc"] not in docs:
            docs.add(case["doc"])
            secs += int(case["doc"][:-1]) * 1000 / read_tps
    return secs


def in_order(entries, runs):
    """Every case once before any case twice, so a night cut short still covers everything. Questions on one
    long document stay together, because the server then reads it once."""
    long = [(e, n) for e in entries if e[1] == "longctx" for n in range(runs)]
    rest = [(e, n) for n in range(runs) for t in ORDER if t != "longctx" for e in entries if e[1] == t]
    first = [x for x in rest if x[1] == 0 and x[0][1] not in ("agent", "delegate")]
    return first + long + [x for x in rest if x not in first]


def big_ollama_model(base_url):
    """A large model Ollama holds while the target is another engine. Both at once can crash this Mac."""
    if urllib.parse.urlsplit(base_url).port == 11434:
        return None
    try:
        # Ask the server first: with none running, `ollama ps` would start the Ollama app.
        if subprocess.run(["curl", "-s", "-m", "3", "http://127.0.0.1:11434/api/version"], capture_output=True).returncode:
            return None
        out = subprocess.run(["ollama", "ps"], capture_output=True, text=True, timeout=15).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    for line in out.splitlines()[1:]:
        m = re.search(r"(\d+(?:\.\d+)?)\s*GB\b", line)
        if m and float(m[1]) >= 7:
            return line.strip()
    return None


def run(cfg, target, entries, runs, out=None, fresh=False, say=print):
    """Run what is missing for one target. Returns 0, or 3 when the engine went down."""
    path = rows_path(target["name"], out)
    done = {} if fresh else read_rows(path)
    entries = [e for e in entries if serves(target, e[1])]
    stamps = {e[0]: stamp(e[3]) for e in entries}
    missing = lambda cid, n: (r := done.get((cid, n))) is None or r["stamp"] != stamps[cid] or r["verdict"] == "error"
    todo = [(e, n) for e, n in in_order(entries, runs) if missing(e[0], n)]
    say(f"{target['name']}: {len(todo)} runs to do, {len(entries) * runs - len(todo)} already saved, about {estimate(todo, target.get('tps', 90)) / 60:.0f} min at {target.get('tps', 90)} tokens a second")
    if not todo:
        return 0
    if target.get("base_url"):
        if (held := big_ollama_model(target["base_url"])):
            raise SystemExit(f"stopping: Ollama still holds a large model, and two engines at once can crash this Mac.\n  {held}\n  Unload it first: ollama stop <name>")
        try:
            say(f"model ready in {client.warm_up(target):.1f} s")
        except (client.ServerDown, client.BadRequest) as e:
            raise SystemExit(f"stopping: {target['name']} does not answer at {target['base_url']}.\n  {e}")
    down, t0, spent, planned = 0, time.monotonic(), 0.0, 0.0
    for i, ((cid, track, _q, case), n) in enumerate(todo):
        for attempt in (1, 2):
            try:
                r = run_text(case, target, n) if isinstance(case, dict) else run_task(case, target, cfg, n, path.parent)
                down = 0
                break
            except (client.ServerDown, client.BadRequest) as e:
                r = {"verdict": "error", "why": str(e)[:500], "share": 0.0}
                if attempt == 1:
                    time.sleep(target.get("retry_secs", 10))
        if r["verdict"] == "error":
            down += 1
        save(path, {"target": target["name"], "case": cid, "track": track, "run": n, "stamp": stamps[cid], "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **r})
        spent, planned = time.monotonic() - t0, planned + estimate([todo[i]], target.get("tps", 90))
        left = estimate(todo[i + 1:], target.get("tps", 90)) * (spent / planned if planned else 1)
        say(f"{i + 1:>3}/{len(todo)} {r['verdict']:<11} {cid:<22} run {n + 1}  {r.get('secs', 0):>6.1f} s  {r.get('out_tokens', 0):>6} tok  {left / 60:>4.0f} min left  {r['why'][:70] if r['verdict'] != 'pass' else ''}".replace("\n", " "), flush=True)
        if down >= DOWN_LIMIT:
            say(f"stopping: {DOWN_LIMIT} cases in a row could not reach the model. Nothing was held against it. Start the engine and run the same command to carry on.")
            return 3
    return 0


def rescore(cfg, out=None, say=print):
    """Score every saved reply again with today's scorers. Agent work is rebuilt from the files it left."""
    known = {e[0]: e[3] for e in everything()}
    for path in sorted(Path(out or HERE / "results").glob("*/rows.jsonl")):
        rows, flips = read_rows(path), 0
        for r in rows.values():
            case = known.get(r["case"])
            if case is None or r["verdict"] in ("error", "ran_away") or r["stamp"] != stamp(case):
                continue
            old = r["verdict"]
            if isinstance(case, dict):
                v = scorers.score(case["kind"], case["args"], r["reply"])
                r.update(verdict="pass" if v["ok"] else "fail", why=v["why"], share=v["share"])
            else:
                v = tasks.rejudge(case, r["final"], r["reply"])
                r.update(verdict=v["kind"], why=v["why"], share=v["share"], claim=v["claim"], tests=v["tests"])
            if old != r["verdict"]:
                flips += 1
                say(f"{path.parent.name} {r['case']} run {r['run'] + 1}: {old} is now {r['verdict']} ({r['why'][:90]})")
        path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows.values()))
        say(f"{path.parent.name}: {len(rows)} rows, {flips} changed")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    p.add_argument("--target", help="a name from the targets file; several with commas, run one after another")
    p.add_argument("--track", help="only these tracks, with commas: " + ", ".join(ORDER))
    p.add_argument("--case", help="only these cases, with commas; M01 is enough for M01-talk-order")
    p.add_argument("--quick", action="store_true", help="the short set, once each unless --runs says otherwise")
    p.add_argument("--runs", type=int, help=f"times to run each case (default {RUNS})")
    p.add_argument("--fresh", action="store_true", help="run again what is already saved")
    p.add_argument("--estimate", action="store_true", help="print the time a run would take and stop")
    p.add_argument("--list", action="store_true", help="show the cases and stop")
    p.add_argument("--report", action="store_true", help="write the report from the saved rows")
    p.add_argument("--judge", action="store_true", help="have the judge compare prose answers")
    p.add_argument("--rescore", action="store_true", help="score the saved replies again")
    p.add_argument("--selftest", action="store_true", help="prove the scorers and the runner")
    p.add_argument("--targets", help="another targets file")
    p.add_argument("--out", help="another results folder")
    a = p.parse_args(argv)
    if a.selftest:
        import selftest
        return selftest.main()
    cfg = load_targets(a.targets)
    tracks = a.track.split(",") if a.track else None
    if tracks and (lost := set(tracks) - set(ORDER)):
        raise SystemExit(f"no such track: {', '.join(sorted(lost))}. Tracks: {', '.join(ORDER)}")
    entries = pick(tracks, a.case.split(",") if a.case else None, a.quick)
    if a.list:
        for t in ORDER:
            mine = [e for e in entries if e[1] == t]
            if mine:
                print(f"{t} ({len(mine)}), for {', '.join(cases.TRACKS[t])}")
                for e in mine:
                    print(f"  {e[0]}{'  quick' if e[2] else ''}")
        print(f"{len(entries)} cases, {sum(e[2] for e in entries)} in the quick set")
        return 0
    if a.rescore:
        rescore(cfg, a.out)
        return 0
    if a.judge:
        import judge
        return judge.main(cfg, a.out)
    if a.report:
        import report
        return report.main(cfg, a.out)
    if not a.target:
        p.error("say which model with --target, or use --list, --judge, --report, --rescore or --selftest")
    runs = a.runs or (1 if a.quick else RUNS)
    code = 0
    for name in a.target.split(","):
        if name not in cfg["targets"]:
            raise SystemExit(f"no target called {name!r}. The targets file has: {', '.join(cfg['targets'])}")
        target = cfg["targets"][name]
        if a.estimate:
            todo = [(e, n) for e, n in in_order([e for e in entries if serves(target, e[1])], runs)]
            print(f"{name}: {len(todo)} runs of {len({e[0] for e, _ in todo})} cases, about {estimate(todo, target.get('tps', 90)) / 60:.0f} min at {target.get('tps', 90)} tokens a second")
            for t in ORDER:
                mine = [x for x in todo if x[0][1] == t]
                if mine:
                    print(f"  {t:<9} {len(mine):>3} runs  {estimate(mine, target.get('tps', 90)) / 60:>5.1f} min")
            continue
        code = run(cfg, target, entries, runs, a.out, a.fresh) or code
    return code


if __name__ == "__main__":
    sys.exit(main())
