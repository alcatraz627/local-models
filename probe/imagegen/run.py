#!/usr/bin/env python3
"""Run the image-generation eval: draw each task with the local image tools, then check the result.

    run.py run --set baseline            # the standard subset; stop and start it as often as you like
    run.py run --tasks A2,X1 --stacks kit-klein --seeds 1
    run.py run --set baseline --dry-run  # print the renders it would do, load nothing
    run.py report [RUN]                  # rebuild summary.md for a run (default: the newest)
    run.py rescore [RUN]                 # run the checks again on images already drawn
    run.py compare RUN_A RUN_B           # what was fixed, what regressed, render by render
    run.py verdict RUN KEY pass|fail ["note"]   # record a person's judgment on one image
    run.py list                          # tasks, stacks and sets

A run lives in probe/runs/imagegen/<name>/: every image, results.jsonl with one row
per render, and summary.md. Renders already in results.jsonl are skipped, so an
interrupted run continues where it stopped. One render at a time, always.

It draws through the same two commands a person uses: `imagine-kit/imagine` (the
studio) and `bin/imagine` (`lm imagine`). tasks.json holds the tasks, the stacks
(a command plus its settings) and the named sets. checks.py holds the scoring.
"""
import argparse
import hashlib
import itertools
import json
import os
import pathlib
import re
import shutil
import statistics
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))

import checks  # noqa: E402

RUNS = ROOT / "probe" / "runs" / "imagegen"
KIT = ROOT / "imagine-kit" / "imagine"
CLI = ROOT / "bin" / "imagine"
RENDER_TIMEOUT_S = 1800
# Stack pairs that differ in one setting, so the report can say whether that setting helped.
PAIRS = [("kit-klein", "kit-klein-s8", "8 steps in place of 4"),
         ("kit-klein", "kit-klein-improve", "Improve my prompt"),
         ("cli-flux2", "cli-flux2-enhance", "--enhance"),
         ("cli-qwen", "cli-qwen-enhance", "--enhance"),
         ("kit-klein", "cli-qwen", "Qwen-Image in place of klein")]
SHORT = {"pass": "P", "fail": "F", "unmeasurable": "?", "vlm-pass": "Vp", "vlm-fail": "Vf",
         "needs-human": "H", "human-pass": "Hp", "human-fail": "Hf", "error": "E"}


def load_spec():
    text = (HERE / "tasks.json").read_text()
    spec = json.loads(text)
    spec["sha"] = hashlib.sha1(text.encode()).hexdigest()[:10]
    spec["by_id"] = {t["id"]: t for t in spec["tasks"]}
    return spec


def fits(task, stack_name, stack):
    """Whether a stack can do a task at all. Only the studio's klein can rework a source image."""
    if "stacks" in task and stack_name not in task["stacks"]:
        return False
    if task["kind"] == "edit":
        return stack["path"] == "kit" and stack["model"] == "klein"
    return True


def plan(spec, args):
    """The renders to do, in order: a list of {key, task, stack, seed}."""
    if args.set:
        entries = spec["sets"][args.set]
    else:
        entries = [{"stacks": args.stacks.split(",") if args.stacks else ["kit-klein"],
                    "tasks": args.tasks.split(",") if args.tasks else None,
                    "classes": args.classes.split(",") if args.classes else None,
                    "seeds": args.seeds or 1}]
    jobs, seen = [], set()
    for entry in entries:
        for stack_name in entry["stacks"]:
            stack = spec["stacks"][stack_name]
            for task in spec["tasks"]:
                if entry.get("tasks") and task["id"] not in entry["tasks"]:
                    continue
                if entry.get("classes") and task["class"] not in entry["classes"]:
                    continue
                if not fits(task, stack_name, stack):
                    continue
                count = min(entry.get("seeds", 1), task.get("seeds", 99), stack.get("seeds", 99))
                if args.seeds:
                    count = min(count, args.seeds)
                for seed in spec["seeds"][:count]:
                    key = f"{task['id']}__{stack_name}__s{seed}"
                    if key not in seen:
                        seen.add(key)
                        jobs.append({"key": key, "task": task, "stack": stack_name, "seed": seed})
    return jobs


# Results: one JSON row per render, the newest row for a key wins.

def read_rows(run_dir):
    rows = {}
    path = run_dir / "results.jsonl"
    if path.is_file():
        for line in path.read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                rows[row["key"]] = row
    return rows


def write_row(run_dir, row):
    with open(run_dir / "results.jsonl", "a") as fh:
        fh.write(json.dumps(row) + "\n")


def verdicts(run_dir):
    found = {}
    path = run_dir / "verdicts.jsonl"
    if path.is_file():
        for line in path.read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                found[row["key"]] = row
    return found


def newest_run():
    runs = sorted((p for p in RUNS.glob("*") if (p / "results.jsonl").is_file()), key=lambda p: p.stat().st_mtime)
    if not runs:
        sys.exit("run.py: no run yet. Start one: run.py run --set smoke")
    return runs[-1]


def run_path(name):
    return newest_run() if not name else (pathlib.Path(name) if "/" in name else RUNS / name)


# Drawing.

def timed(cmd, env):
    """Run one command under /usr/bin/time and return (exit code, stdout, stderr, seconds, peak GB)."""
    started = time.time()
    try:
        out = subprocess.run(["/usr/bin/time", "-l", *cmd], capture_output=True, text=True,
                             env={**os.environ, **env}, timeout=RENDER_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return 124, "", f"no result after {RENDER_TIMEOUT_S} s", time.time() - started, None
    peak = re.search(r"(\d+)\s+maximum resident set size", out.stderr)
    return (out.returncode, out.stdout, out.stderr, time.time() - started,
            round(int(peak.group(1)) / 2**30, 1) if peak else None)


def source_file(spec, name, run_dir):
    """The file for a named source. A derived one (a larger copy) is built into the run folder once."""
    entry = spec["sources"][name]
    if "file" in entry:
        return HERE / entry["file"]
    out = run_dir / "sources" / f"{name.replace('@', '-')}.png"
    if not out.is_file():
        from PIL import Image
        out.parent.mkdir(parents=True, exist_ok=True)
        base = Image.open(HERE / spec["sources"][entry["derive"]]["file"]).convert("RGB")
        base.resize((base.width * entry["scale"], base.height * entry["scale"]), Image.LANCZOS).save(out)
    return out


def improved(spec, task, run_dir, env):
    """The task's prompt after the studio's Improve my prompt, asked once per task and then reused."""
    path = run_dir / "improved.json"
    kept = json.loads(path.read_text()) if path.is_file() else {}
    if task["id"] not in kept:
        cmd = [str(KIT), "improve", task["prompt"]] + (["--edit"] if task["kind"] == "edit" else [])
        out = subprocess.run(cmd, capture_output=True, text=True, env={**os.environ, **env}, timeout=180)
        if out.returncode or not out.stdout.strip():
            return None, f"improve failed: {out.stderr.strip()[-200:]}"
        by = re.search(r"written by (.+?)\)", out.stderr)
        kept[task["id"]] = {"prompt": out.stdout.strip(), "by": by.group(1) if by else "unknown"}
        path.write_text(json.dumps(kept, indent=2) + "\n")
    return kept[task["id"]], None


def draw_kit(spec, job, run_dir, out, fake):
    task, stack = job["task"], spec["stacks"][job["stack"]]
    env = {"IMAGINE_KIT_DATA": str(run_dir / "kitdata")}
    if fake:
        env.update(IMAGINE_KIT_FAKE="1", IMAGINE_KIT_FAKE_STEP_S="0")
    prompt, note = task["prompt"], {}
    if stack.get("improve"):
        got, err = improved(spec, task, run_dir, env)
        if err:
            return {"error": err}
        prompt, note = got["prompt"], {"prompt_by": got["by"]}
    cmd = [str(KIT), "gen", prompt, "--model", stack["model"], "--seed", str(job["seed"]), "--json"]
    for name in task.get("sources", []):
        cmd += ["--from", str(source_file(spec, name, run_dir))]
    for flag, value in (("--steps", stack.get("steps")), ("--style", task.get("style")), ("--size", task.get("size")),
                        ("--loose", task.get("loose"))):
        if value is not None:
            cmd += [flag, str(value)]
    if task.get("area"):
        cmd += ["--area", ",".join(str(v) for v in task["area"])]
    code, stdout, stderr, wall, peak = timed(cmd, env)
    try:
        record = json.loads(stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"error": f"exit {code}: {stderr.strip()[-300:]}", "cmd": cmd, "wall_s": round(wall, 1)}
    if record.get("ok") is False or code:
        return {"error": f"{record.get('code')}: {record.get('message')} {record.get('fix', '')}".strip(),
                "cmd": cmd, "wall_s": round(wall, 1)}
    shutil.copyfile(record["output"], out)
    return {"image": str(out), "prompt_used": record["full_prompt"], "secs": record["secs"], "wall_s": round(wall, 1),
            "peak_gb": peak, "sources_used": record["sources"], "steps": record["steps"],
            "size": [record["width"], record["height"]], "cmd": cmd, **note}


def draw_cli(spec, job, run_dir, out, fake):
    if fake:
        return {"error": "skipped: `lm imagine` has no stand-in engine"}
    task, stack = job["task"], spec["stacks"][job["stack"]]
    history = run_dir / "imagine-history.jsonl"
    cmd = [str(CLI), "-m", stack["model"], "--seed", str(job["seed"]), "--no-open", "-o", str(out)]
    if stack.get("enhance"):
        cmd.append("--enhance")
    if stack.get("steps"):
        cmd += ["--steps", str(stack["steps"])]
    cmd += ["--", task["prompt"]]
    code, stdout, stderr, wall, peak = timed(cmd, {"IMAGINE_HISTORY": str(history)})
    if code or not out.is_file():
        tail = (stderr.strip().splitlines() or stdout.strip().splitlines() or ["no output"])
        return {"error": f"exit {code}: " + " | ".join(tail[-3:])[-300:], "cmd": cmd, "wall_s": round(wall, 1)}
    row = json.loads(history.read_text().splitlines()[-1])
    if row.get("seed") != job["seed"] or row.get("output") != str(out):
        return {"error": "the history row for this render was not found", "cmd": cmd, "wall_s": round(wall, 1)}
    return {"image": str(out), "prompt_used": row["prompt"], "secs": row["ms"] / 1000, "wall_s": round(wall, 1),
            "peak_gb": peak, "sources_used": [], "steps": row["steps"], "size": [row["width"], row["height"]],
            "cmd": cmd}


def draw(spec, job, run_dir, fake):
    """Draw one job's image (two for a repeat task) and return what happened, without scoring it."""
    images = run_dir / "images"
    images.mkdir(parents=True, exist_ok=True)
    how = draw_kit if spec["stacks"][job["stack"]]["path"] == "kit" else draw_cli
    got = how(spec, job, run_dir, images / f"{job['key']}.png", fake)
    if job["task"]["kind"] == "repeat" and "error" not in got:
        again = how(spec, job, run_dir, images / f"{job['key']}__b.png", fake)
        if "error" in again:
            return again
        got["image_b"] = again["image"]
    return got


def score(spec, row, vlm, verdict=None):
    """Fill a row's checks and status from its image."""
    if row.get("error"):
        row["checks"], row["status"] = [], "error"
        return row
    task = spec["by_id"][row["task"]]
    ctx = {"sources": row.get("sources_used") or [], "vlm": vlm, "pair": row.get("image_b")}
    old = {c["type"] + json.dumps(c["detail"].get("question", "")): c for c in row.get("checks", [])}
    results = []
    for check in task["checks"]:
        if check["type"] == "vlm" and not vlm:           # keep an earlier model read when reads are off
            kept = old.get("vlm" + json.dumps(check["question"]))
            if kept and kept["pass"] is not None:
                results.append(kept)
                continue
        results.append(checks.run(check, row["image"], ctx))
    row["checks"], row["status"] = results, checks.status_of(results, verdict)
    return row


def preflight(spec, jobs):
    """Stop before loading anything when a render could not run, and say how to fix it."""
    busy = subprocess.run(["pgrep", "-fl", "mflux-generate"], capture_output=True, text=True).stdout.strip()
    if busy:
        sys.exit(f"run.py: an image model is already drawing, and two at once can exhaust memory:\n  {busy}")
    paths = {spec["stacks"][j["stack"]]["path"] for j in jobs}
    venvs = {"kit": ROOT / "imagine-kit" / ".venv", "cli": ROOT / ".venv"}
    homes = {"kit": "imagine-kit/.venv", "cli": ".venv"}
    for path in sorted(paths):
        if not (venvs[path] / "bin" / "mflux-generate-flux2").exists():
            sys.exit(f"run.py: {homes[path]} is missing here, so nothing can be drawn.\n"
                     f"  In a git worktree, link the main checkout's: ln -s <main checkout>/{homes[path]} {venvs[path]}\n"
                     f"  Otherwise: {'./imagine-kit/install.sh' if path == 'kit' else 'see README.md, Setup'}")


def cmd_run(args):
    spec = load_spec()
    jobs = plan(spec, args)
    if not jobs:
        sys.exit("run.py: nothing matches. See: run.py list")
    name = args.run or time.strftime("%Y%m%d-%H%M")
    run_dir = pathlib.Path(args.run_dir) if args.run_dir else RUNS / name
    done = read_rows(run_dir) if not args.fresh else {}
    todo = [j for j in jobs if j["key"] not in done or (args.retry_errors and done[j["key"]]["status"] == "error")]
    print(f"run {run_dir.name}: {len(jobs)} renders planned, {len(jobs) - len(todo)} already done, {len(todo)} to do")
    if args.dry_run:
        for job in todo:
            stack = spec["stacks"][job["stack"]]
            print(f"  {job['key']:<34} {stack['path']}:{stack['model']}  {job['task']['prompt'][:70]}")
        return
    if not args.fake:
        preflight(spec, todo)
    run_dir.mkdir(parents=True, exist_ok=True)
    started, made = time.time(), 0
    for job in todo:
        if args.max_minutes and time.time() - started > args.max_minutes * 60:
            print(f"stopped at the {args.max_minutes} minute limit; run the same command again to continue")
            break
        if args.max_renders and made >= args.max_renders:
            print(f"stopped after {made} renders; run the same command again to continue")
            break
        got = draw(spec, job, run_dir, args.fake)
        row = {"key": job["key"], "task": job["task"]["id"], "class": job["task"]["class"], "stack": job["stack"],
               "seed": job["seed"], "spec": spec["sha"], "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **got}
        score(spec, row, vlm=not (args.no_vlm or args.fake))
        write_row(run_dir, row)
        made += 1
        print(f"  {row['status']:<12} {job['key']:<34} {row.get('secs', '-')} s"
              + (f"  {row['error'][:90]}" if row.get("error") else ""), flush=True)
    report(run_dir, quiet=True)
    left = len([j for j in jobs if j["key"] not in read_rows(run_dir)])
    print(f"{made} drawn this time, {left} left. Summary: {run_dir / 'summary.md'}")


def cmd_rescore(args):
    spec = load_spec()
    run_dir = run_path(args.run)
    rows, said = read_rows(run_dir), verdicts(run_dir)
    for row in rows.values():
        before = row.get("status")
        score(spec, row, vlm=args.vlm, verdict=said.get(row["key"], {}).get("verdict"))
        row["spec"] = spec["sha"]
        write_row(run_dir, row)
        if before != row["status"]:
            print(f"  {row['key']}: {before} -> {row['status']}")
    report(run_dir)


def cmd_verdict(args):
    run_dir = run_path(args.run)
    rows = read_rows(run_dir)
    if args.key not in rows:
        sys.exit(f"run.py: no render called {args.key} in {run_dir.name}")
    with open(run_dir / "verdicts.jsonl", "a") as fh:
        fh.write(json.dumps({"key": args.key, "verdict": args.verdict, "note": args.note or "",
                             "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}) + "\n")
    row = score(load_spec(), rows[args.key], vlm=False, verdict=args.verdict)
    write_row(run_dir, row)
    report(run_dir, quiet=True)
    print(f"{args.key}: {row['status']}")


# Reporting.

def cell(rows):
    return " ".join(SHORT[r["status"]] for r in rows)


def good(row):
    return row["status"] in checks.GOOD


def why_failed(row):
    if row.get("error"):
        return row["error"][:140]
    out = []
    for c in row["checks"]:
        if c["gate"] and c["pass"] is not True and c["level"] != "human":
            keep = {k: v for k, v in c["detail"].items() if k not in ("objects", "why", "question", "model", "expect")}
            out.append(f"{c['type']}: " + json.dumps(keep)[:150] + (f" ({c['detail']['why'][:80]})" if c["pass"] is None and "why" in c["detail"] else ""))
    return "; ".join(out)


def variety(rows):
    """The smallest shape difference between any two seeds of one request, 0 to 64. 0 means the same picture."""
    prints = [checks.dhash(r["image"]) for r in rows if r.get("image") and pathlib.Path(r["image"]).is_file()]
    if len(prints) < 2:
        return None
    return min(int((a != b).sum()) for a, b in itertools.combinations(prints, 2))


def report(run_dir, quiet=False):
    spec = load_spec()
    rows = list(read_rows(run_dir).values())
    if not rows:
        sys.exit(f"run.py: {run_dir} has no results yet")
    stacks = [s for s in spec["stacks"] if any(r["stack"] == s for r in rows)]
    order = {t["id"]: i for i, t in enumerate(spec["tasks"])}
    by = lambda task, stack: sorted((r for r in rows if r["task"] == task and r["stack"] == stack), key=lambda r: r["seed"])
    tasks = sorted({r["task"] for r in rows}, key=lambda t: order.get(t, 999))
    L = [f"# Image generation eval: run {run_dir.name}", "",
         f"{len(rows)} renders across {len(tasks)} tasks and {len(stacks)} stacks. Task set `{spec['sha']}`. "
         f"Rebuilt {time.strftime('%Y-%m-%d %H:%M')}.", "",
         "Status letters, one per seed in order: P pass (measured), F fail (measured), ? the instrument could not "
         "read the image, Vp and Vf a vision model's read (not a measurement), H waiting for a person, "
         "Hp and Hf a person's verdict, E the render failed.", ""]

    L += ["## Stacks", "", "| Stack | What | Renders | Median seconds | Peak memory, GB |", "|---|---|---|---|---|"]
    for s in stacks:
        mine = [r for r in rows if r["stack"] == s and not r.get("error")]
        secs = [r["secs"] for r in mine]
        peaks = [r["peak_gb"] for r in mine if r.get("peak_gb")]
        L.append(f"| {s} | {spec['stacks'][s].get('what', '')} | {len(mine)} | "
                 f"{statistics.median(secs):.0f} | {max(peaks) if peaks else '?'} |" if mine else f"| {s} | | 0 | | |")

    L += ["", "## Tasks", "", "Each cell is one status per seed. `usable` is how many seeds gave a usable image, and "
          "`s per usable` is the render time a person spends to get one, counting the failed tries.", "",
          "| Task | Class | What | " + " | ".join(stacks) + " |", "|---|---|---|" + "---|" * len(stacks)]
    summary = {"run": run_dir.name, "spec": spec["sha"], "tasks": {}}
    for t in tasks:
        task = spec["by_id"].get(t, {"class": "?", "what": "(no longer in tasks.json)"})
        cells = []
        for s in stacks:
            mine = by(t, s)
            if not mine:
                cells.append("")
                continue
            ok = sum(good(r) for r in mine)
            secs = [r["secs"] for r in mine if r.get("secs") is not None]
            per = f"{statistics.median(secs) * len(mine) / ok:.0f} s" if ok and secs else "never"
            cells.append(f"{cell(mine)} · {ok}/{len(mine)} · {per}")
            summary["tasks"].setdefault(t, {})[s] = {"statuses": [r["status"] for r in mine], "usable": ok,
                                                      "seeds": len(mine), "first_try": good(mine[0]),
                                                      "variety": variety(mine)}
        L.append(f"| {t} | {task['class']} | {task['what']} | " + " | ".join(cells) + " |")

    L += ["", "## By class", "", "Tasks whose first seed was usable, out of the tasks tried. A count of tasks, "
          "not a score: read the table above for which ones.", "",
          "| Class | " + " | ".join(stacks) + " |", "|---|" + "---|" * len(stacks)]
    for klass in dict.fromkeys(spec["by_id"][t]["class"] for t in tasks if t in spec["by_id"]):
        cells = []
        for s in stacks:
            firsts = [by(t, s)[0] for t in tasks if spec["by_id"].get(t, {}).get("class") == klass and by(t, s)]
            cells.append(f"{sum(good(r) for r in firsts)}/{len(firsts)}" if firsts else "")
        L.append(f"| {klass} | " + " | ".join(cells) + " |")

    L += ["", "## One setting changed", "", "The same task and seed drawn two ways. `only A` and `only B` are the "
          "renders the setting broke or fixed.", "",
          "| A | B | What differs | Both usable | Only A | Only B | Neither |", "|---|---|---|---|---|---|---|"]
    table = {r["key"]: r for r in rows}
    for a, b, what in PAIRS:
        both = [(table[k], table[k.replace(f"__{a}__", f"__{b}__")]) for k in table
                if f"__{a}__" in k and k.replace(f"__{a}__", f"__{b}__") in table]
        both = [(x, y) for x, y in both if "human" not in x["status"] and "human" not in y["status"]]
        if both:
            n = lambda fa, fb: sum(1 for x, y in both if good(x) == fa and good(y) == fb)
            L.append(f"| {a} | {b} | {what} | {n(True, True)} | {n(True, False)} | {n(False, True)} | {n(False, False)} |")
            summary.setdefault("pairs", {})[f"{a} vs {b}"] = {
                "only_a": [x["key"] for x, y in both if good(x) and not good(y)],
                "only_b": [y["key"] for x, y in both if good(y) and not good(x)]}

    bad = sorted((r for r in rows if r["status"] in ("fail", "vlm-fail", "error", "unmeasurable", "human-fail")),
                 key=lambda r: (order.get(r["task"], 999), r["stack"], r["seed"]))
    L += ["", f"## Renders that were not usable ({len(bad)})", "", "| Render | Status | Why | Image |", "|---|---|---|---|"]
    for r in bad:
        L.append(f"| {r['key']} | {r['status']} | {why_failed(r).replace('|', '/')} | {r.get('image', '')} |")

    waiting = [r for r in rows if r["status"] == "needs-human"]
    if waiting:
        L += ["", f"## Waiting for a person ({len(waiting)})", "",
              "Open the image, then record what you see: `run.py verdict " + run_dir.name + " KEY pass|fail \"note\"`", "",
              "| Render | Question | Image |", "|---|---|---|"]
        for r in waiting:
            ask = next((c["detail"].get("ask", "") for c in r["checks"] if c["level"] == "human"), "")
            L.append(f"| {r['key']} | {ask} | {r['image']} |")

    same = [(t, s) for t in tasks for s in stacks if summary["tasks"].get(t, {}).get(s, {}).get("variety") == 0]
    if same:
        L += ["", "## Seeds that gave the same picture", "",
              "Trying again cannot help here: " + ", ".join(f"{t} on {s}" for t, s in same) + "."]
    (run_dir / "summary.md").write_text("\n".join(L) + "\n")
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    if not quiet:
        print("\n".join(L))
    return summary


def cmd_report(args):
    report(run_path(args.run))


def transition(a, b):
    """The word for one render's change between two runs. Set comparison only, so no model picks it."""
    if a is None:
        return "new"
    if b is None:
        return "dropped"
    ga, gb = a in checks.GOOD, b in checks.GOOD
    if ga and gb:
        return "holding"
    if gb:
        return "fixed"
    if ga:
        return "regressed"
    return "persisting" if a == b else "changed, still not usable"


def cmd_compare(args):
    a, b = read_rows(run_path(args.a)), read_rows(run_path(args.b))
    spec_a, spec_b = {r["spec"] for r in a.values()}, {r["spec"] for r in b.values()}
    if spec_a != spec_b:
        print(f"note: the two runs used different task sets ({sorted(spec_a)} and {sorted(spec_b)}); "
              "a changed check can move a status with no change in the images")
    words = {}
    for key in sorted(set(a) | set(b)):
        word = transition(a.get(key, {}).get("status"), b.get(key, {}).get("status"))
        words.setdefault(word, []).append(key)
    for word in ("fixed", "regressed", "changed, still not usable", "persisting", "holding", "new", "dropped"):
        keys = words.get(word, [])
        print(f"{word}: {len(keys)}")
        if word in ("fixed", "regressed", "changed, still not usable") or (args.all and keys):
            for key in keys:
                print(f"  {key}: {a.get(key, {}).get('status', '-')} -> {b.get(key, {}).get('status', '-')}")
    if args.json:
        print(json.dumps(words))


def cmd_list(args):
    spec = load_spec()
    print("TASKS")
    for t in spec["tasks"]:
        gates = ", ".join(sorted({checks.LEVELS.get(c["type"], "measured") for c in t["checks"] if c.get("gate", True)}))
        print(f"  {t['id']:<4} {t['class']:<9} {t['what']:<52} decided by: {gates}")
    print("STACKS")
    for name, s in spec["stacks"].items():
        print(f"  {name:<20} {s['what']}")
    print("SETS")
    for name in spec["sets"]:
        args.set, args.stacks, args.tasks, args.classes, args.seeds = name, None, None, None, None
        print(f"  {name:<10} {len(plan(spec, args))} renders")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--set", choices=list(load_spec()["sets"]))
    r.add_argument("--tasks")
    r.add_argument("--classes")
    r.add_argument("--stacks")
    r.add_argument("--seeds", type=int)
    r.add_argument("--run", help="name of the run to start or continue (default: today's date and time)")
    r.add_argument("--run-dir", help="put the run in this folder instead of probe/runs/imagegen/")
    r.add_argument("--fresh", action="store_true", help="draw again even when a result exists")
    r.add_argument("--retry-errors", action="store_true", help="draw again the renders that failed to run")
    r.add_argument("--dry-run", action="store_true")
    r.add_argument("--no-vlm", action="store_true", help="skip the vision-model reads")
    r.add_argument("--fake", action="store_true", help="use the studio's stand-in engine; loads no model")
    r.add_argument("--max-minutes", type=float)
    r.add_argument("--max-renders", type=int)
    r.set_defaults(fn=cmd_run)
    for name, fn in (("report", cmd_report), ("rescore", cmd_rescore)):
        p = sub.add_parser(name)
        p.add_argument("run", nargs="?")
        p.set_defaults(fn=fn)
        if name == "rescore":
            p.add_argument("--vlm", action="store_true", help="ask the vision model again too")
    c = sub.add_parser("compare")
    c.add_argument("a")
    c.add_argument("b")
    c.add_argument("--all", action="store_true")
    c.add_argument("--json", action="store_true")
    c.set_defaults(fn=cmd_compare)
    v = sub.add_parser("verdict")
    v.add_argument("run")
    v.add_argument("key")
    v.add_argument("verdict", choices=["pass", "fail"])
    v.add_argument("note", nargs="?")
    v.set_defaults(fn=cmd_verdict)
    sub.add_parser("list").set_defaults(fn=cmd_list)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
