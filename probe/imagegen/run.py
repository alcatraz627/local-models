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
import signal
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
         "needs-human": "H", "human-pass": "Hp", "human-fail": "Hf", "error": "E", "stale": "S"}
# A render that made no image, or one drawn for a request that has since changed, says nothing about quality.
DID_NOT_RUN = ("error", "stale")
# Usable on evidence a person can check. A vision model's read is reported, never counted.
TRUSTED = ("pass", "human-pass")


def load_spec():
    text = (HERE / "tasks.json").read_text()
    spec = json.loads(text)
    spec["sha"] = hashlib.sha1(text.encode()).hexdigest()[:10]
    spec["by_id"] = {t["id"]: t for t in spec["tasks"]}
    return spec


def asked(spec, job):
    """A short stamp of exactly what a render was asked to draw: the task's words and settings, the stack's
    settings, the source files' contents and the seed. A stored render whose stamp differs is stale."""
    task, stack = job["task"], spec["stacks"][job["stack"]]
    what = {k: task.get(k) for k in ("kind", "prompt", "sources", "area", "style", "size", "loose")}
    what["stack"] = {k: v for k, v in stack.items() if k != "what"}
    what["seed"] = job["seed"]
    what["source_bytes"] = [image_sha(HERE / spec["sources"][s]["file"]) if "file" in spec["sources"].get(s, {}) else s
                            for s in task.get("sources", [])]
    return hashlib.sha1(json.dumps(what, sort_keys=True).encode()).hexdigest()[:12]


def job_for(spec, row):
    """The job a stored row was drawn for, or None when its task or stack is no longer in tasks.json."""
    task, stack = spec["by_id"].get(row["task"]), spec["stacks"].get(row["stack"])
    return {"key": row["key"], "task": task, "stack": row["stack"], "seed": row["seed"]} if task and stack else None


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
        if args.tasks or args.classes or args.stacks:
            sys.exit("run.py: give --set, or --tasks/--classes/--stacks, not both")
        entries = spec["sets"][args.set]
    else:
        entries = [{"stacks": args.stacks.split(",") if args.stacks else ["kit-klein"],
                    "tasks": args.tasks.split(",") if args.tasks else None,
                    "classes": args.classes.split(",") if args.classes else None,
                    "seeds": args.seeds or 1}]
        known = (("stack", entries[0]["stacks"], spec["stacks"]), ("task", entries[0]["tasks"] or [], spec["by_id"]),
                 ("class", entries[0]["classes"] or [], {t["class"] for t in spec["tasks"]}))
        for what, asked, real in known:
            wrong = [a for a in asked if a not in real]
            if wrong:
                sys.exit(f"run.py: no {what} called {', '.join(wrong)}. There are: {', '.join(sorted(real))}")
        if args.seeds and args.seeds > len(spec["seeds"]):
            sys.exit(f"run.py: tasks.json has {len(spec['seeds'])} seeds; add more there to use {args.seeds}")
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

def _paths(row, fn):
    """A copy of a row with `fn` applied to every file it names."""
    out = dict(row)
    for key in ("image", "image_b"):
        if out.get(key):
            out[key] = fn(out[key])
    if out.get("sources_used"):
        out["sources_used"] = [fn(p) for p in out["sources_used"]]
    return out


def read_rows(run_dir):
    """Every render's newest row. Files are stored relative to the run folder, so a run can be moved or copied."""
    rows = {}
    path = run_dir / "results.jsonl"
    home = run_dir.resolve()
    if path.is_file():
        for line in path.read_text().splitlines():
            if line.strip():
                row = _paths(json.loads(line), lambda p: p if os.path.isabs(p) else str(home / p))
                rows[row["key"]] = row
    return rows


def write_row(run_dir, row):
    home = run_dir.resolve()
    inside = lambda p: os.path.relpath(p, home) if pathlib.Path(p).resolve().is_relative_to(home) else p
    with open(run_dir / "results.jsonl", "a") as fh:
        fh.write(json.dumps(_paths(row, inside)) + "\n")


def image_sha(path):
    p = pathlib.Path(path or "")
    return hashlib.sha1(p.read_bytes()).hexdigest()[:16] if p.is_file() else ""


def _said(run_dir, rows, who):
    found = {}
    path = run_dir / "verdicts.jsonl"
    if path.is_file():
        for line in path.read_text().splitlines():
            if line.strip():
                said = json.loads(line)
                row = rows.get(said["key"])
                if row and said.get("image_sha") == image_sha(row.get("image")) and who(said.get("by")):
                    found[said["key"]] = said["verdict"]
    return found


def verdicts(run_dir, rows):
    """What the owner said about each render: {key: "pass" or "fail"}. Only these decide a status.

    A verdict belongs to the image the person looked at. When a render is drawn again
    its old verdict no longer applies, and the new image waits for a person. A verdict
    that does not say it came from the owner (an agent's view, or an old row with no
    `by`) never stands in for a person's.
    """
    return _said(run_dir, rows, lambda by: by == "owner")


def agent_views(run_dir, rows):
    """What an agent, or an unattributed verdict, said about each render. Shown beside the image, never a status."""
    return _said(run_dir, rows, lambda by: by != "owner")


def newest_run():
    runs = sorted((p for p in RUNS.glob("*") if (p / "results.jsonl").is_file()), key=lambda p: p.stat().st_mtime)
    if not runs:
        sys.exit("run.py: no run yet. Start one: run.py run --set smoke")
    return runs[-1]


def run_path(name):
    return newest_run() if not name else (pathlib.Path(name) if "/" in name else RUNS / name)


# Drawing.

def drawing_now():
    """The command line of an image model that is drawing right now, or "" when none is."""
    return subprocess.run(["pgrep", "-fl", "mflux-generate"], capture_output=True, text=True).stdout.strip()


def timed(cmd, env, limit=RENDER_TIMEOUT_S):
    """Run one command under /usr/bin/time and return (exit code, stdout, stderr, seconds, peak GB).

    The command runs in its own process group, and a run that passes the time limit
    has the whole group stopped. A render is a shell that starts the model as its
    child; stopping only the shell would leave a 40 GB model drawing behind the next one.
    """
    started = time.time()
    proc = subprocess.Popen(["/usr/bin/time", "-l", *cmd], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            env={**os.environ, **env}, start_new_session=True)
    try:
        stdout, stderr = proc.communicate(timeout=limit)
    except subprocess.TimeoutExpired:
        for sig, grace in ((signal.SIGTERM, 10), (signal.SIGKILL, 5)):
            try:
                os.killpg(proc.pid, sig)
                proc.communicate(timeout=grace)
                break
            except (ProcessLookupError, subprocess.TimeoutExpired):
                continue
        return 124, "", f"no result after {limit} s", time.time() - started, None
    peak = re.search(r"(\d+)\s+maximum resident set size", stderr)
    return (proc.returncode, stdout, stderr, time.time() - started,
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
    # Keyed by the words themselves, so an edited prompt is rewritten again.
    key = task["id"] + ":" + hashlib.sha1((task["kind"] + task["prompt"]).encode()).hexdigest()[:10]
    if key not in kept:
        cmd = [str(KIT), "improve", task["prompt"]] + (["--edit"] if task["kind"] == "edit" else [])
        out = subprocess.run(cmd, capture_output=True, text=True, env={**os.environ, **env}, timeout=180)
        if out.returncode or not out.stdout.strip():
            return None, f"improve failed: {out.stderr.strip()[-200:]}"
        by = re.search(r"written by (.+?)\)", out.stderr)
        kept[key] = {"prompt": out.stdout.strip(), "by": by.group(1) if by else "unknown"}
        path.write_text(json.dumps(kept, indent=2) + "\n")
    return kept[key], None


def draw_kit(spec, job, run_dir, out, fake):
    task, stack = job["task"], spec["stacks"][job["stack"]]
    env = {"IMAGINE_KIT_DATA": str(run_dir / "kitdata"), "IMAGINE_KIT_NO_EXAMPLES": "1"}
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


def cli_command(stack, job, out):
    """The `lm imagine` command for one render. A `no_seed` stack runs it as a person does, with no --seed,
    so the tool's own retry for missing quoted words is exercised (it only retries when no seed was given)."""
    cmd = [str(CLI), "-m", stack["model"], "--no-open", "-o", str(out)]
    if not stack.get("no_seed"):
        cmd[3:3] = ["--seed", str(job["seed"])]
    if stack.get("enhance"):
        cmd.append("--enhance")
    if stack.get("steps"):
        cmd += ["--steps", str(stack["steps"])]
    return cmd + ["--", job["task"]["prompt"]]


def draw_cli(spec, job, run_dir, out, fake):
    if fake:
        return {"error": "skipped: `lm imagine` has no stand-in engine"}
    stack = spec["stacks"][job["stack"]]
    history = run_dir / "imagine-history.jsonl"
    cmd = cli_command(stack, job, out)
    code, stdout, stderr, wall, peak = timed(cmd, {"IMAGINE_HISTORY": str(history)})
    if code or not out.is_file():
        tail = (stderr.strip().splitlines() or stdout.strip().splitlines() or ["no output"])
        return {"error": f"exit {code}: " + " | ".join(tail[-3:])[-300:], "cmd": cmd, "wall_s": round(wall, 1)}
    row = json.loads(history.read_text().splitlines()[-1])
    if row.get("output") != str(out) or (not stack.get("no_seed") and row.get("seed") != job["seed"]):
        return {"error": "the history row for this render was not found", "cmd": cmd, "wall_s": round(wall, 1)}
    return {"image": str(out), "prompt_used": row["prompt"], "secs": row["ms"] / 1000, "wall_s": round(wall, 1),
            "peak_gb": peak, "sources_used": [], "steps": row["steps"], "size": [row["width"], row["height"]],
            "seed_used": row.get("seed"), "text_tries": (row.get("text_check") or {}).get("tries"), "cmd": cmd}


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
    task = spec["by_id"].get(row["task"])
    if task is None:                 # the task was removed from tasks.json; keep the row as it was scored
        return row
    ctx = {"sources": row.get("sources_used") or [], "vlm": vlm, "pair": row.get("image_b")}
    old = {c["detail"].get("question"): c for c in row.get("checks", []) if c["type"] == "vlm"}
    # A count belongs to the picture it was made on, as a verdict does.
    sha = image_sha(row["image"])
    counted = next((c for c in row.get("checks", []) if c["type"] == "digits" and "counted" in c["detail"] and c["detail"].get("image_sha") == sha), None)
    results = []
    for check in task["checks"]:
        if check["type"] == "digits" and counted and not vlm:
            n = counted["detail"]["counted"]
            results.append({**counted, "gate": check.get("gate", True), "pass": n == check["n"], "detail": {**counted["detail"], "want": check["n"]}})
            continue
        kept = old.get(check.get("question")) if check["type"] == "vlm" and not vlm else None
        if kept and kept["detail"].get("answer"):
            # Reads are off: keep the model's earlier answer, and judge it by today's task file.
            answer = kept["detail"]["answer"]
            results.append({"type": "vlm", "level": "vlm", "gate": check.get("gate", True),
                            "pass": checks.vlm_agrees(answer, check["expect"]),
                            "detail": {**kept["detail"], "expect": check["expect"]}})
            continue
        results.append(checks.run(check, row["image"], ctx))
        if check["type"] == "digits":
            results[-1]["detail"]["image_sha"] = sha
    if row["task"] in spec.get("keeps", {}):
        results.append(prompt_keeps(spec["keeps"][row["task"]], row.get("prompt_used", "")))
    row["checks"], row["status"] = results, checks.status_of(results, verdict)
    return row


def prompt_keeps(wanted, prompt):
    """Whether the words actually sent to the model still say what the task asked for.

    A rewrite can drop the number or the quoted text, and then a wrong image is the
    rewrite's doing, not the image model's. This never decides a status; it explains one.
    """
    low = prompt.lower()
    dropped = [w if isinstance(w, str) else w[0] for w in wanted
               if not any(alt.lower() in low for alt in ([w] if isinstance(w, str) else w))]
    return {"type": "prompt_keeps", "level": "measured", "gate": False, "pass": not dropped, "detail": {"dropped": dropped}}


def preflight(spec, jobs):
    """Stop before loading anything when a render could not run, and say how to fix it."""
    busy = drawing_now()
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

    def changed(job):
        row = done[job["key"]]
        return row.get("status") == "stale" or (row.get("asked") is not None and row["asked"] != asked(spec, job))

    todo = [j for j in jobs if j["key"] not in done or changed(j)
            or (args.retry_errors and done[j["key"]]["status"] == "error")]
    print(f"run {run_dir.name}: {len(jobs)} renders planned, {len(jobs) - len(todo)} already done, {len(todo)} to do")
    redrawn = sum(1 for j in todo if j["key"] in done and changed(j))
    if redrawn:
        print(f"  {redrawn} of those were drawn for a request that has since changed, so they are drawn again")
    kept = [done[j["key"]] for j in jobs if j["key"] in done and j not in todo]
    unstamped = sum(1 for r in kept if r.get("asked") is None)
    if unstamped:
        print(f"  {unstamped} of the done renders predate request stamps, so a changed prompt would not be noticed; "
              "add --fresh to draw them again")
    errors = sum(1 for r in kept if r["status"] == "error")
    if errors:
        print(f"  {errors} of the done renders failed to run and were not drawn again; add --retry-errors to draw them")
    stale = sum(1 for r in kept if r.get("spec") != spec["sha"])
    if stale:
        print(f"  {stale} of the done renders were scored under an older tasks.json; run `rescore` to bring them up to date")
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
        if not args.fake and drawing_now():      # asked before every render, not only the first
            print(f"stopped: an image model is still drawing, and two at once can exhaust memory:\n  {drawing_now()}")
            break
        got = draw(spec, job, run_dir, args.fake)
        row = {"key": job["key"], "task": job["task"]["id"], "class": job["task"]["class"], "stack": job["stack"],
               "seed": job["seed"], "spec": spec["sha"], "asked": asked(spec, job),
               "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **got}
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
    rows = read_rows(run_dir)
    said = verdicts(run_dir, rows)
    for row in rows.values():
        before = row.get("status")
        job = job_for(spec, row)
        if row.get("asked") and job and row["asked"] != asked(spec, job):
            # The image answers a request that has changed; scoring it against today's task would be a lie.
            row["status"] = "stale"
            write_row(run_dir, row)
            if before != "stale":
                print(f"  {row['key']}: {before} -> stale (drawn for an older request; `run` draws it again)")
            continue
        score(spec, row, vlm=args.vlm, verdict=said.get(row["key"]))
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
    if not any(c["level"] == "human" for c in rows[args.key].get("checks", [])):
        sys.exit(f"run.py: {args.key} has no slot for a person, so a verdict would change nothing. "
                 "Its status comes from its measurements.")
    with open(run_dir / "verdicts.jsonl", "a") as fh:
        fh.write(json.dumps({"key": args.key, "verdict": args.verdict, "by": args.by, "note": args.note or "",
                             "image_sha": image_sha(rows[args.key].get("image")),
                             "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}) + "\n")
    # Only the owner's word becomes a human-pass or human-fail; an agent's view is kept and shown, not counted.
    row = score(load_spec(), rows[args.key], vlm=False, verdict=verdicts(run_dir, rows).get(args.key))
    write_row(run_dir, row)
    report(run_dir, quiet=True)
    print(f"{args.key}: {row['status']}")


# Reporting.

def cell(rows):
    return " ".join(SHORT[r["status"]] for r in rows)


def good(row):
    """Usable on evidence a person can check. A vision model's read alone never makes a render count."""
    return row["status"] in TRUSTED


def ran(rows):
    """The renders that made an image for today's request: failures to run and stale ones are left out."""
    return [r for r in rows if r["status"] not in DID_NOT_RUN]


def why_failed(row):
    if row.get("error"):
        return row["error"][:140]
    out = []
    for c in row["checks"]:
        if c["gate"] and c["pass"] is not True and c["level"] != "human":
            keep = {k: v for k, v in c["detail"].items() if k not in ("objects", "why", "question", "model", "expect")}
            out.append(f"{c['type']}: " + json.dumps(keep)[:150] + (f" ({c['detail']['why'][:80]})" if c["pass"] is None and "why" in c["detail"] else ""))
    return "; ".join(out)


def measured(row):
    """Usable on evidence a person can check: a measurement, or a person's own verdict."""
    return row["status"] in ("pass", "human-pass")


def usable(mine):
    """A count like `2/3` over the renders that ran, with a model's reads and failures to run kept apart:
    `1/3 +1 by a model's read, 1 did not run`. A render starved of memory is not a bad image."""
    done = ran(mine)
    by_model = sum(r["status"] == "vlm-pass" for r in done)
    missing = len(mine) - len(done)
    return (f"{sum(measured(r) for r in done)}/{len(done)}" + (f" +{by_model} by a model's read" if by_model else "")
            + (f", {missing} did not run" if missing else ""))


def near_same(a, b, levels=2.0):
    """True when two images of one size differ by less than `levels` of 255 on average: the same picture in effect."""
    from PIL import Image, ImageChops, ImageStat
    if not (a and b and pathlib.Path(a).is_file() and pathlib.Path(b).is_file()):
        return False
    x, y = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
    return x.size == y.size and sum(ImageStat.Stat(ImageChops.difference(x, y)).mean) / 3 < levels


def same_picture(rows):
    """True when two seeds of one request gave the very same pixels, so trying again cannot help."""
    files = [r["image"] for r in rows if r.get("image") and pathlib.Path(r["image"]).is_file()]
    return any(checks.check_same(a, {}, {"pair": b})[0] for a, b in itertools.combinations(files, 2))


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
         "read the image, Vp and Vf a vision model's read (not a measurement, never counted as usable), "
         "H waiting for a person, Hp and Hf the owner's verdict, E the render failed to run, "
         "S drawn for a request that has since changed. E and S are left out of every usable count.", ""]

    L += ["## Stacks", "", "| Stack | What | Drawn | Failed to run | Median seconds | Peak memory, GB |", "|---|---|---|---|---|---|"]
    for s in stacks:
        mine = [r for r in rows if r["stack"] == s and not r.get("error")]
        failed = sum(1 for r in rows if r["stack"] == s and r.get("error"))
        secs = [r["secs"] for r in mine]
        peaks = [r["peak_gb"] for r in mine if r.get("peak_gb")]
        L.append(f"| {s} | {spec['stacks'][s].get('what', '')} | {len(mine)} | {failed} | "
                 f"{statistics.median(secs):.0f} | {max(peaks) if peaks else '?'} |" if mine
                 else f"| {s} | {spec['stacks'][s].get('what', '')} | 0 | {failed} | | |")

    L += ["", "## Tasks", "", "Each cell holds one status per seed, then how many seeds gave a usable image, then the "
          "render seconds a person spends to get one, counting the failed tries. A usable image that only a vision "
          "model vouched for is counted apart.", "",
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
            per = (f"{statistics.median(secs) * len(ran(mine)) / ok:.0f} s" if ok and secs
                   else "never" if ran(mine) else "did not run")
            cells.append(f"{cell(mine)} · {usable(mine)} · {per}")
            summary["tasks"].setdefault(t, {})[s] = {"statuses": [r["status"] for r in mine], "usable": ok,
                                                      "usable_measured": sum(measured(r) for r in mine),
                                                      "seeds": len(mine), "first_try": good(mine[0]),
                                                      "same_picture": same_picture(mine)}
        L.append(f"| {t} | {task['class']} | {task['what']} | " + " | ".join(cells) + " |")

    L += ["", "## By class", "", "Tasks whose first seed was usable, out of the tasks tried. A count of tasks, "
          "not a score: read the table above for which ones.", "",
          "| Class | " + " | ".join(stacks) + " |", "|---|" + "---|" * len(stacks)]
    for klass in dict.fromkeys(spec["by_id"][t]["class"] for t in tasks if t in spec["by_id"]):
        cells = []
        for s in stacks:
            firsts = [ran(by(t, s))[0] for t in tasks if spec["by_id"].get(t, {}).get("class") == klass and ran(by(t, s))]
            cells.append(usable(firsts) if firsts else "")
        L.append(f"| {klass} | " + " | ".join(cells) + " |")

    L += ["", "## One setting changed", "", "The same task and seed drawn two ways. `only A` and `only B` are the "
          "renders the setting broke or fixed.", "",
          "`Same picture` counts pairs whose two images are the same in effect (under 2 of 255 apart on average): "
          "there the setting changed nothing, so they are left out of the other columns.", "",
          "| A | B | What differs | Same picture | Both usable | Only A | Only B | Neither |", "|---|---|---|---|---|---|---|---|"]
    table = {r["key"]: r for r in rows}
    for a, b, what in PAIRS:
        both = [(table[k], table[k.replace(f"__{a}__", f"__{b}__")]) for k in table
                if f"__{a}__" in k and k.replace(f"__{a}__", f"__{b}__") in table]
        skip = ("needs-human", "human-pass", "human-fail", "vlm-pass", "vlm-fail") + DID_NOT_RUN   # none says what the setting did
        both = [(x, y) for x, y in both if x["status"] not in skip and y["status"] not in skip]
        alike = [(x, y) for x, y in both if near_same(x.get("image"), y.get("image"))]
        both = [p for p in both if p not in alike]
        if both or alike:
            n = lambda fa, fb: sum(1 for x, y in both if good(x) == fa and good(y) == fb)
            L.append(f"| {a} | {b} | {what} | {len(alike)} | {n(True, True)} | {n(True, False)} | {n(False, True)} | {n(False, False)} |")
            summary.setdefault("pairs", {})[f"{a} vs {b}"] = {
                "same_picture": len(alike),
                "only_a": [x["key"] for x, y in both if good(x) and not good(y)],
                "only_b": [y["key"] for x, y in both if good(y) and not good(x)]}

    # Stacks that draw the same pictures are one stack counted twice; say so before anyone reads them as two.
    twins = []
    for s1, s2 in itertools.combinations(stacks, 2):
        shared = [(table[k], table[k.replace(f"__{s1}__", f"__{s2}__")]) for k in table
                  if f"__{s1}__" in k and k.replace(f"__{s1}__", f"__{s2}__") in table]
        shared = [(x, y) for x, y in shared if x.get("image") and y.get("image")]
        same = sum(near_same(x["image"], y["image"]) for x, y in shared)
        if shared and same * 2 >= len(shared):
            twins.append(f"{s1} and {s2}: {same} of {len(shared)} renders are the same picture")
    if twins:
        L += ["", "## Stacks that draw the same pictures", "",
              "Read these as one stack, not two independent results: " + "; ".join(twins) + "."]

    reworded = [t for t in tasks if spec["by_id"].get(t, {}).get("rewords") in tasks]
    if reworded:
        L += ["", "## The same ask, worded another way", "", "A person rewrote the prompt by hand. Where the reworded "
              "task does better, a rewrite rule could do the same without them.", "",
              "| Asked | Reworded | Stack | Usable as asked | Usable reworded |", "|---|---|---|---|---|"]
        for t in reworded:
            first = spec["by_id"][t]["rewords"]
            for s in stacks:
                a, b = by(first, s), by(t, s)
                if a and b:
                    L.append(f"| {first} | {t}: {spec['by_id'][t]['what']} | {s} | {usable(a)} | {usable(b)} |")

    rewritten = [s for s in stacks if spec["stacks"][s].get("improve") or spec["stacks"][s].get("enhance")]
    if rewritten:
        L += ["", "## What the rewrite sent to the model", "", "`Dropped` lists words from the task that the rewritten "
              "prompt no longer has. `Same as typed` means the rewrite did not happen.", "",
              "| Task | Stack | Dropped | The prompt that was drawn |", "|---|---|---|---|"]
        for t in tasks:
            for s in rewritten:
                mine = by(t, s)
                if not mine or not mine[0].get("prompt_used"):
                    continue
                kept = next((c for c in mine[0]["checks"] if c["type"] == "prompt_keeps"), None)
                dropped = ", ".join(kept["detail"]["dropped"]) if kept else ""
                same = mine[0]["prompt_used"].strip() == spec["by_id"][t]["prompt"].strip()
                L.append(f"| {t} | {s} | {dropped} | {'Same as typed' if same else mine[0]['prompt_used'].replace('|', '/')} |")

    bad = sorted((r for r in rows if r["status"] in ("fail", "vlm-fail", "error", "unmeasurable", "human-fail")),
                 key=lambda r: (order.get(r["task"], 999), r["stack"], r["seed"]))
    L += ["", f"## Renders that were not usable ({len(bad)})", "", "| Render | Status | Why | Image |", "|---|---|---|---|"]
    for r in bad:
        L.append(f"| {r['key']} | {r['status']} | {why_failed(r).replace('|', '/')} | {r.get('image', '')} |")

    waiting = [r for r in rows if r["status"] == "needs-human"]
    if waiting:
        views = agent_views(run_dir, {r["key"]: r for r in rows})
        L += ["", f"## Waiting for a person ({len(waiting)})", "",
              "Open the image, then record what you see: `run.py verdict " + run_dir.name + " KEY pass|fail \"note\" --by owner`. "
              "`An agent's view` is what an agent said; it is shown to help, and it never counts.", "",
              "| Render | Question | An agent's view | Image |", "|---|---|---|---|"]
        for r in waiting:
            ask = next((c["detail"].get("ask", "") for c in r["checks"] if c["level"] == "human"), "")
            L.append(f"| {r['key']} | {ask} | {views.get(r['key'], '')} | {r['image']} |")

    same = [(t, s) for t in tasks for s in stacks
            if summary["tasks"].get(t, {}).get(s, {}).get("same_picture") and spec["by_id"].get(t, {}).get("kind") != "repeat"]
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


def transition(a, b, same_image=False):
    """The word for one render's change between two runs. Set comparison only, so no model picks it.

    Only a measurement or the owner's verdict counts as usable. A render that did not run says nothing,
    and the very same image arriving with a new verdict is not a fix to the image.
    """
    if a is None:
        return "new"
    if b is None:
        return "dropped"
    if b in DID_NOT_RUN:
        return "still did not run" if a in DID_NOT_RUN else "did not run"
    if a in DID_NOT_RUN:
        return "ran this time"
    if same_image and a != b:
        return "same image, new verdict"
    ga, gb = a in TRUSTED, b in TRUSTED
    if ga and gb:
        return "holding"
    if gb:
        return "fixed"
    if b == "needs-human":               # nothing broke; a person has not looked at the new image
        return "waiting for a person"
    if ga:
        return "regressed"
    if b == "vlm-pass" and a != b:
        return "only a model's read says usable"
    return "persisting" if a == b else "changed, still not usable"


def cmd_compare(args):
    a, b = read_rows(run_path(args.a)), read_rows(run_path(args.b))
    for name, rows in ((args.a, a), (args.b, b)):
        if not rows:
            sys.exit(f"run.py: no results in {run_path(name)}; check the run's name")
    spec_a, spec_b = {r["spec"] for r in a.values()}, {r["spec"] for r in b.values()}
    if spec_a != spec_b:
        print(f"note: the two runs used different task sets ({sorted(spec_a)} and {sorted(spec_b)}); "
              "a changed check can move a status with no change in the images")
    words = {}
    for key in sorted(set(a) | set(b)):
        ra, rb = a.get(key, {}), b.get(key, {})
        # Pixels, not file bytes: two runs can save the same picture with different metadata.
        same = near_same(ra.get("image"), rb.get("image"), levels=0.05)
        word = transition(ra.get("status"), rb.get("status"), same_image=same)
        words.setdefault(word, []).append(key)
    for word in ("fixed", "regressed", "changed, still not usable", "only a model's read says usable",
                 "same image, new verdict", "waiting for a person", "did not run", "ran this time", "still did not run",
                 "persisting", "holding", "new", "dropped"):
        keys = words.get(word, [])
        print(f"{word}: {len(keys)}")
        if word in ("fixed", "regressed", "changed, still not usable", "only a model's read says usable",
                    "same image, new verdict") or (args.all and keys):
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
    v.add_argument("--by", choices=["owner", "agent"], required=True,
                   help="who looked: only the owner's verdict decides a status; an agent's is shown beside it")
    v.set_defaults(fn=cmd_verdict)
    sub.add_parser("list").set_defaults(fn=cmd_list)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
