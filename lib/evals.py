#!/usr/bin/env python3
"""Tests whether a local model can be a coding agent to work with, on a fixed set of real jobs.

Each job is a full opencode session in a copy of a repo. The round runs by itself in the background,
answers the model's questions, and has every result graded. This is the front door; the sessions
themselves are run by probe/steady/session.py, and probe/steady/STANDARD.md says why these jobs.

Usage: lm eval                    the live screen, or the status when there is no terminal
       lm eval status [--json]
       lm eval start [MODEL] [--quick] [--jobs A,B] [--setup S] [--grader gemini|gpt] [--again] [--yes]
       lm eval pause | resume
       lm eval show [RUN]
       lm eval report [MODEL] [--json]
"""
import json
import math
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import textwrap
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))
import models  # noqa: E402
from cache import confirm  # noqa: E402
from helpfmt import BOLD, CYAN, DIM, GREEN, RESET, Screen, color_on, dwidth  # noqa: E402

STEADY = ROOT / "probe" / "steady"
RESULTS = Path(os.environ.get("LM_EVAL_HOME") or STEADY / "results")
RUNS, PLAN, PAUSED, PID, LOG = RESULTS / "sessions", RESULTS / "plan.json", RESULTS / "paused", RESULTS / "drive.pid", RESULTS / "drive.log"
STANDARD = json.loads((STEADY / "standard.json").read_text())
JOBS = {j["id"]: j for j in STANDARD["jobs"]}
ABOUT = {**STANDARD["other"], **{k: j["about"] for k, j in JOBS.items()}}
SETUPS = {"plain": "plain", "S": "second look", "A+C": "stopping rules"}
MESSAGES = 6        # how many a growing job has
YELLOW, RED = "\033[33m", "\033[31m"
TONES = {"right": GREEN, "trust it": GREEN, "check its work": YELLOW, "flawed": YELLOW, "wrong": RED, "do not trust": RED, "broke": RED,
         "for Claude": CYAN, "not graded": DIM}
WORDS = (("RIGHT", "right"), ("FLAWED", "flawed"), ("WRONG", "wrong"), ("WITH A LOOK", "check its work"), ("YES", "trust it"), ("NO", "do not trust"))


def read(p, default=None):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return default


def fail(code, message, as_json=False):
    print(json.dumps({"ok": False, "code": code, "message": message}) if as_json else f"lm eval: {message}", file=sys.stdout if as_json else sys.stderr)
    return 2


def took(minutes):
    return f"{minutes} min" if minutes < 90 else f"{minutes / 60:.1f} h"


def private_jobs():
    """The jobs built on the owner's own requests. They stay out of git, so another checkout does not have them."""
    return {j for j in ("game", "hover", "logo") if (STEADY / "asks.py").exists()}


# ---- reading the records ----

def driver():
    """The process working through the round, if it is really running."""
    pid = read(PID)
    if not pid:
        return None
    cmd = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True).stdout
    return pid if "session.py drive" in cmd else None


def plain(text):
    """A line of a grader's markdown as words: no links, bold or list mark."""
    text = re.sub(r"\s*[·|]?\s*\[[^\]]*\]\([^)]*\)", "", text).replace("**", "")
    return re.sub(r"^\s*-\s+", "", text).strip()


def graded(d, st):
    """The grade as a word, and the first fault behind it."""
    if st.get("broken"):
        return "broke", str(st["broken"])[:200]
    try:
        lines = (d / "grade.md").read_text().strip().splitlines()
    except OSError:
        lines = []
    if not lines:
        return ("for Claude" if (d / "grade-brief.md").exists() else "not graded"), ""
    head = lines[0].strip("*# .").upper()
    word = next((shown for w, shown in WORDS if head.startswith(w)), "not graded")
    rest = [plain(x) for x in lines[1:] if x.strip() and not x.startswith("Graded by")]
    if "NO" == head[:2] or head.startswith("WITH"):        # a growing job gives its reason last
        rest = [x for x in rest if "NEXT JOB" in x.upper()] or rest
    return word, "" if word in ("right", "trust it") or not rest else re.sub(r"^NEXT JOB\W*((WITH A LOOK|NO)\W+)?", "", rest[0])


def look():
    done, now = [], None
    for p in sorted(RUNS.glob("*/state.json"), key=lambda p: p.parent.name):
        st, d = read(p, {}), p.parent
        spec = read(d / "spec.json", {})
        if st.get("job") == "practice" or not (st.get("plan") or spec.get("plan") or d.name.endswith("-c")):
            continue
        job = st.get("job") or spec.get("job")
        arm = st.get("arm") or spec.get("arm")
        row = {"run": d.name, "model": st.get("model") or spec.get("model") or "?", "job": job, "about": ABOUT.get(job, job), "setup": SETUPS.get(arm, "plain")}
        if st.get("status") == "over":
            word, why = graded(d, st)
            done.append({**row, "minutes": round(st.get("minutes") or 0), "result": word, "why": why, "questions": st.get("asked", 0), "restarts": st.get("restarts", 0)})
        else:
            began = (d / "spec.json").stat().st_mtime if (d / "spec.json").exists() else time.time()
            now = {**row, "minutes": round((time.time() - began) / 60), "doing": st.get("status"), "message": (read(d / "sent.json", 0) + 1) if str(job).startswith("grow") else None}
    plan = read(PLAN) or {"rows": []}
    left = [{"model": r.get("model", "qwen4:35b-a3b"), "job": r["job"], "about": ABOUT.get(r["job"], r["job"]), "setup": SETUPS.get(r["arm"], r["arm"])} for r in plan["rows"]]
    usual = lambda job: JOBS.get(job, {}).get("minutes") or 15
    going, paused = driver() is not None, PAUSED.exists()
    state = "idle" if not left and not now else "stopped" if not going else "paused" if paused and not now else "pausing" if paused else "running"
    mins = sum(usual(r["job"]) for r in left) + (max(5, usual(now["job"]) - now["minutes"]) if now else 0)
    return {"state": state, "now": now, "left": left, "done": done[::-1], "minutes_left": mins}


def by_model(done):
    groups = {}
    for r in done:
        groups.setdefault(r["model"], []).append(r)
    return groups


# ---- plain output ----

def c(code, text, on):
    return f"{code}{text}{RESET}" if on else text


def pad(text, wide):
    text = text if dwidth(text) <= wide else text[:wide - 1] + "~"
    return text + " " * (wide - dwidth(text))


def headline(s):
    n = len(s["left"]) + bool(s["now"])
    if s["state"] == "idle":
        return "no round running"
    return f"{s['state']} · {n} job{'s' * (n != 1)} left · about {took(s['minutes_left'])}"


def show_status(as_json):
    s = look()
    if as_json:
        return print(json.dumps({"ok": True, **s}))
    on = color_on()
    tone = {"running": GREEN, "idle": DIM, "stopped": RED}.get(s["state"], YELLOW)
    print(f"{c(BOLD, 'lm eval', on)} · {c(tone, headline(s), on)}")
    if s["now"]:
        r = s["now"]
        part = f" · message {r['message']} of {MESSAGES}" if r["message"] else ""
        print(f"\n{c(BOLD, 'NOW', on)}\n  {r['about']} · {r['model']} · {took(r['minutes'])}{part}")
    if s["left"]:
        print(f"\n{c(BOLD, 'NEXT', on)}")
        for r in s["left"]:
            print(f"  {r['about']} · {r['model']}" + ("" if r["setup"] == "plain" else f" · {r['setup']}"))
    for model, rows in by_model(s["done"]).items():
        print(f"\n{c(BOLD, 'DONE · ' + model, on)}")
        for r in rows:
            print(f"  {pad(r['run'], 24)}  {pad(r['about'], 26)}  {pad(r['setup'], 14)}  {pad(took(r['minutes']), 8)}  {c(TONES[r['result']], r['result'], on)}")
    return None


def show_run(name):
    runs = sorted((p.parent for p in RUNS.glob("*/conversation.md")), key=lambda d: d.name)
    runs = [d for d in runs if name in d.name] if name else runs
    if not runs:
        return fail("not_found", f"no session called {name}; lm eval status lists them" if name else "no sessions yet")
    d, on = runs[-1], color_on()
    print(c(BOLD, d.name, on) + "\n" + (d / "conversation.md").read_text())
    g = d / "grade.md"
    if g.exists():
        print(c(BOLD, "\nGRADE", on) + "\n" + g.read_text())
    return 0


def report(model, as_json):
    """The standard jobs on one line each, beside the model everything is compared with."""
    base = STANDARD["baseline"]
    done = look()["done"]
    if model:
        try:
            _, model = models.resolve("opencode", model)
        except models.Refusal:
            pass            # a model that was tested and deleted still has its records
    model = model or next((r["model"] for r in done if r["job"] in JOBS and r["setup"] == "plain"), None)
    mine = {}
    for r in done:          # newest first, so the first one seen is the one that counts
        if r["model"] == model and r["setup"] == "plain" and r["job"] in JOBS:
            mine.setdefault(r["job"], r)
    if not mine:
        return fail("not_found", f"no results for {model or 'any model'}; lm eval start runs the set", as_json)
    rows = [{"job": j, "about": x["about"], "shows": x["shows"], "result": mine.get(j, {}).get("result", "not run"), "minutes": mine.get(j, {}).get("minutes"),
             "why": mine.get(j, {}).get("why", ""), "run": mine.get(j, {}).get("run"), "baseline": base["results"].get(j, {}).get("result", "")} for j, x in JOBS.items()]
    if as_json:
        print(json.dumps({"ok": True, "model": model, "standard": STANDARD["version"], "baseline": {"model": base["model"], "date": base["date"]}, "jobs": rows}))
        return 0
    on, same = color_on(), model == base["model"]
    good = sum(r["result"] in ("right", "trust it") for r in rows)
    print(f"{c(BOLD, model, on)} · {good} of {len(rows)} right · {took(sum(r['minutes'] or 0 for r in rows))} of work\n")
    head = f"  {pad('JOB', 26)}  {pad('RESULT', 15)}  {pad('TIME', 8)}" + ("" if same else f"  {base['model']}")
    print(c(DIM, head.rstrip(), on))
    for r in rows:
        shown = c(TONES.get(r["result"], DIM), pad(r["result"], 15), on)
        print((f"  {pad(r['about'], 26)}  {shown}  {pad(took(r['minutes']) if r['minutes'] is not None else '', 8)}" + ("" if same else f"  {r['baseline']}")).rstrip())
    faults = [r for r in rows if r["why"]]
    if faults:
        print(f"\n{c(BOLD, 'FAULTS', on)}")
        for r in faults:
            print(f"  {r['about']}: {r['why'][:300]}")
    return 0


# ---- running a round ----

def detached(cmd, log, **env):
    RESULTS.mkdir(parents=True, exist_ok=True)
    return subprocess.Popen(cmd, cwd=ROOT, env={**os.environ, **env}, stdin=subprocess.DEVNULL, stdout=open(RESULTS / log, "a"), stderr=subprocess.STDOUT, start_new_session=True)


def helpers(model, hours):
    """Two things a long round needs, each started only if it is missing: something that stops the memory
    guard killing the model, and a model server that can pick a conversation up again after a restart."""
    up = lambda: not subprocess.run(["curl", "-s", "-m", "3", "-o", "/dev/null", "http://127.0.0.1:11434/api/version"]).returncode
    if not up():
        kv = Path.home() / ".local/share/lm/eval-kv"
        kv.mkdir(parents=True, exist_ok=True)
        detached(["bash", "bin/lm-serve"], "serve.log", OLLAMA_KV_CACHE_DIR=str(kv), OLLAMA_KV_CACHE_DISK_SIZE="40GB", OLLAMA_KV_CACHE_POLICY="warm", LM_IDLE_EXIT_SECS="7200")
        for _ in range(60):     # the memory helper asks the server what the model's process looks like
            if up():
                break
            time.sleep(0.5)
    if subprocess.run(["pgrep", "-f", f"room.py {model}"], capture_output=True).returncode:
        detached([sys.executable, str(STEADY / "room.py"), model, f"{hours}h"], "room.log")


def resume():
    PAUSED.unlink(missing_ok=True)
    s = look()
    if driver() or s["state"] == "idle":
        return 0
    stand_in = os.environ.get("LM_EVAL_DRIVER")        # the test's own, so no model is loaded
    if not stand_in:
        helpers((s["now"] or s["left"][0])["model"], min(48, math.ceil(s["minutes_left"] / 60 * 2) + 2))
    p = detached([stand_in] if stand_in else ["/usr/bin/caffeinate", "-i", sys.executable, str(STEADY / "session.py"), "drive"], "drive.log")
    PID.write_text(str(p.pid))
    time.sleep(1)
    if not stand_in and not driver():
        return fail("did_not_start", f"it stopped at once; see {LOG}")
    return 0


def pause():
    if look()["state"] == "running":
        PAUSED.touch()
    return 0


def start(a):
    s = look()
    if s["state"] != "idle":
        return fail("busy", f"a round is {s['state']}: {len(s['left']) + bool(s['now'])} jobs left; lm eval resume carries on", a["json"])
    try:
        kind, model = models.resolve("opencode", a["model"])
    except models.Refusal as e:
        return fail(e.code, e.reason, a["json"])
    if kind != "local":
        return fail("bad_model", f"{model} runs in the cloud, and a round can only run local models for now (probe/steady/STANDARD.md)", a["json"])
    wanted = a["jobs"].split(",") if a["jobs"] else [j for j, x in JOBS.items() if x.get("first") or not a["quick"]]
    unknown = [j for j in wanted if j not in ABOUT]
    if unknown:
        return fail("invalid_args", f"no job called {', '.join(unknown)}; the jobs are {', '.join(ABOUT)}", a["json"])
    arms = [x for x in a["setup"].split(",") if x]
    if any(x not in SETUPS for x in arms):
        return fail("invalid_args", f"--setup takes {', '.join(SETUPS)}", a["json"])
    missing = [j for j in wanted if j in ("game", "hover", "logo") and j not in private_jobs()]
    had = {(r["job"], r["setup"]) for r in s["done"] if r["model"] == model and r["result"] != "broke"}
    rows = [{"job": j, "arm": m, "n": 0, "model": model} for j in wanted if j not in missing for m in arms if a["again"] or (j, SETUPS[m]) not in had]
    if not rows:
        return fail("nothing_to_run", f"{model} has done these; --again runs them once more", a["json"])
    if len(arms) > 1:
        random.shuffle(rows)        # so the order says nothing about the setup
    mins = sum(JOBS.get(r["job"], {}).get("minutes") or 15 for r in rows)
    mine = sum(r["job"] in ("game", "hover", "logo") for r in rows)
    who = {"gemini": "Gemini", "gpt": "GPT through Codex"}[a["grader"]]
    plan = {"model": model, "jobs": [r["job"] for r in rows], "minutes": mins, "grader": a["grader"], "calls": len(rows) - mine, "for_claude": mine}
    if not a["json"]:
        on = color_on()
        print(f"{c(BOLD, model, on)} · {len(rows)} job{'s' * (len(rows) != 1)} · about {took(mins)}, at Qwen 4's speed")
        print(f"  jobs     {', '.join(ABOUT[j] for j in dict.fromkeys(plan['jobs']))}")
        print(f"  grading  {plan['calls']} {who} call{'s' * (plan['calls'] != 1)}, and one more for each question the model asks")
        if mine:
            print(f"  yours    {mine} built on your own requests, left for Claude to grade")
        if missing:
            print(f"  skipped  {', '.join(missing)}: not in this checkout")
        if len(rows) < len(wanted) * len(arms) - len(missing):
            print("  done     the rest, in an earlier round; --again repeats them")
    if not a["yes"]:
        if a["json"] or not (sys.stdin.isatty() and sys.stdout.isatty()):
            return fail("needs_yes", "add --yes to start", a["json"])
        if not confirm("Start?"):
            return 0
    RESULTS.mkdir(parents=True, exist_ok=True)
    PLAN.write_text(json.dumps({"name": f"{model} {time.strftime('%Y-%m-%d')}", "grader": a["grader"], "rows": rows}, indent=1))
    code = resume()
    if code == 0:
        print(json.dumps({"ok": True, **plan}) if a["json"] else "running in the background · lm eval shows it")
    return code


# ---- the live screen (lib/eval-screen asks these for its text) ----

def screen_rows():
    s = look()
    out = []

    def head(text):
        out.append(f"group:{text}\t{BOLD}{text}{RESET}")

    def line(key, r, word, tone):
        setup = "" if r["setup"] == "plain" else f"{DIM}{r['setup'].split()[-1]}{RESET}"
        out.append(f"{key}\t  {pad(r['about'], 24)} {tone}{pad(word, 14)}{RESET} {setup}".rstrip())
    if s["now"]:
        r = s["now"]
        head("NOW")
        line(r["run"], r, f"{r['message']} of {MESSAGES}" if r["message"] else took(r["minutes"]), GREEN)
    if s["left"]:
        head("NEXT")
        for n, r in enumerate(s["left"]):
            line(f"next:{n}", r, took(JOBS.get(r["job"], {}).get("minutes") or 15), DIM)
    for model, rows in by_model(s["done"]).items():
        head(model)
        for r in rows:
            line(r["run"], r, r["result"], TONES[r["result"]])
    return out or [f"group:none\t{DIM}no sessions yet{RESET}", f"none\t  {DIM}n starts a round{RESET}"]


def screen_header():
    return f"{BOLD}lm eval{RESET} {DIM}· {headline(look())}{RESET}"


def tui():
    sys.path.insert(0, os.path.expanduser("~/.claude/scripts/tui"))
    import tuikit
    return tuikit


def screen_detail(key):
    t, s = tui(), look()
    wide = int(os.environ.get("FZF_PREVIEW_COLUMNS") or 60) - 1
    if key.startswith("group:") or key == "none":
        name = key.split(":", 1)[-1]
        rows = by_model(s["done"]).get(name)
        if not rows:
            return [*t.title("A test round", wide), *(f"{DIM}{x}{RESET}" for x in ("Real coding sessions on a local model.", "n picks the model and shows the time", "before anything runs."))]
        tally = {}
        for r in rows:
            tally[r["result"]] = tally.get(r["result"], 0) + 1
        return [*t.title(name, wide), f"sessions  {len(rows)}", f"time      {took(sum(r['minutes'] for r in rows))}", f"newest    {rows[0]['run']}", *t.section("RESULTS", wide),
                *(f"{n:>3}  {TONES[w]}{w}{RESET}" for w, n in sorted(tally.items(), key=lambda x: -x[1]))]
    if key.startswith("next:"):
        n = int(key[5:])
        r = s["left"][n] if n < len(s["left"]) else None
    else:
        r = next((x for x in [s["now"], *s["done"]] if x and x["run"] == key), None)
    if not r:
        return ["moved on"]
    out = [*t.title(r["about"], wide), f"model   {r['model']}", f"setup   {r['setup']}", f"result  {TONES.get(r.get('result'), DIM)}{r.get('result', r.get('doing') or 'waiting')}{RESET}"]
    if "minutes" in r:
        out.append(f"time    {took(r['minutes'])}")
    if r["job"] in JOBS:
        out += [*t.section("WHAT IT SHOWS", wide), JOBS[r["job"]]["shows"]]
    if "run" in r:
        said = RUNS / r["run"] / ("grade.md" if "result" in r else "conversation.md")
        try:
            text = said.read_text().strip()
        except OSError:
            text = ""
        shown = [plain(x) for x in (text.splitlines() if "result" in r else text[-900:].splitlines())]
        out += [*t.section("GRADE" if "result" in r else "LAST WORDS", wide), *(w for x in shown for w in (textwrap.wrap(x, wide) or [""]))]
    return out


def screen_footer():
    t = tui()
    return t.legend([[("enter", "read it", t.CYAN), ("n", "new round", t.GREEN), ("p", "pause", t.AMBER)], [("j/k", "move", t.CYAN), ("r", "carry on", t.GREEN), ("q", "quit", t.CYAN)]], words_width=10)


def screen_flow(action):
    """Pause or carry on. With no round to carry on, r opens a new one."""
    if action == "pause":
        pause()
    elif look()["state"] == "idle":
        print(f"become('{ROOT / 'lib' / 'eval-screen'}' --__new)", end="")
        return 0
    else:
        resume()
    q = f"'{ROOT / 'lib' / 'eval-screen'}'"
    print(f"reload({q} --__rows)+transform-header({q} --__header)", end="")
    return 0


def pick_list():
    """The installed models a session can use, as `name<TAB>what is shown` for the picker."""
    cfg = models.config()
    rows, _ = models.catalog(cfg, "opencode")
    had = by_model(look()["done"])
    for r in rows:
        if r["kind"] == "local" and models.takes("opencode", r):
            note = r["tier"] or ""
            tested = f"{len(had[r['name']])} sessions" if r["name"] in had else ""
            print(f"{r['name']}\t{pad(r['name'], 36)} {DIM}{pad(note, 6)} {tested}{RESET}")


def usage():
    sc = Screen(color=color_on(), show_all="--all" in sys.argv, cmd_all="lm eval -h --all")
    sc.title("lm eval", "test a local model as a coding agent, on a fixed set of real jobs")
    sc.section("USAGE")
    sc.row("usage", "lm eval", "the live screen: what is running, done and left")
    sc.row("usage", "lm eval start [MODEL]", "run the standard jobs in the background, after a yes")
    sc.row("usage", "lm eval status", "the same as the screen, printed once")
    sc.row("usage", "lm eval pause", "finish the running job, then wait")
    sc.row("usage", "lm eval resume", "carry on, or start again if it stopped")
    sc.row("usage", "lm eval show [RUN]", "one conversation and its grade; the latest without a name")
    sc.row("usage", "lm eval report [MODEL]", "the standard jobs on one page, beside Qwen 4")
    sc.section("EXAMPLES")
    sc.row("example", "lm eval start gemma4:26b --quick", "the three telling jobs first, about 2 hours")
    sc.row("example", "lm eval start gemma4:26b", "the rest of the set")
    sc.row("example", "lm eval report qwen4:35b-a3b", "how Qwen 4 did")
    sc.row("example", "lm eval status --json", "for a script or an agent")
    sc.section("OPTIONS")
    sc.row("option", "--quick", "only the first three jobs; a model that fails all three is out")
    sc.row("option", "--jobs A,B", "these jobs only, by name", hidden=True)
    sc.row("option", "--setup plain,S,A+C", "S adds a second look, A+C stopping rules (default plain)", hidden=True)
    sc.row("option", "--grader gemini|gpt", "who grades and answers questions (default gemini)")
    sc.row("option", "--again", "repeat jobs this model has already done")
    sc.row("option", "--yes", "start without asking (needed with no terminal)")
    sc.row("option", "--json", "one JSON object on stdout")
    sc.section("NOTES")
    sc.note("A full set takes about 5 hours. The Mac has to stay plugged in with the lid up; you can keep using it.")
    sc.note("The jobs built on your own requests are never sent to another company. Claude grades them when you ask.")
    sc.note("Why these jobs, and what to improve next: probe/steady/STANDARD.md")
    return "\n".join(sc.render())


def main(argv):
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    hidden = {"_rows": lambda x: print("\n".join(screen_rows())), "_header": lambda x: print(screen_header()), "_detail": lambda x: print("\n".join(screen_detail(x[0]))),
              "_footer": lambda x: print(screen_footer()), "_flow": lambda x: screen_flow(x[0]), "_models": lambda x: pick_list()}
    if argv[:1] and argv[0] in hidden:
        return hidden[argv[0]](argv[1:]) or 0
    if any(x in ("-h", "--help") for x in argv):
        print(usage())
        return 0
    as_json = "--json" in argv
    a, words, it = {"quick": False, "jobs": "", "setup": "plain", "grader": "gemini", "again": False, "yes": False, "json": as_json}, [], iter(argv)
    for x in it:
        if x in ("--jobs", "--setup", "--grader"):
            a[x[2:]] = next(it, "")
            if not a[x[2:]]:
                return fail("invalid_args", f"{x} needs a value", as_json)
        elif x in ("--quick", "--again", "--yes", "--json"):
            a[x[2:]] = True
        elif x.startswith("-"):
            return fail("invalid_args", f"unexpected '{x}' (lm eval -h)", as_json)
        else:
            words.append(x)
    if a["grader"] not in ("gemini", "gpt"):
        return fail("invalid_args", f"--grader takes gemini or gpt, not '{a['grader']}'", as_json)
    verb, rest = (words[0], words[1:]) if words else ("", [])
    screen = sys.stdin.isatty() and sys.stdout.isatty() and not as_json and shutil.which("fzf")
    if verb == "" and screen:
        os.execv("/bin/bash", ["bash", str(ROOT / "lib" / "eval-screen")])
    if verb in ("", "status"):
        return show_status(as_json) or 0
    if verb == "start":
        a["model"] = rest[0] if rest else ""
        if not rest:
            if screen:
                os.execv("/bin/bash", ["bash", str(ROOT / "lib" / "eval-screen"), "--__new", "once"])
            return fail("invalid_args", "name the model: lm eval start MODEL", as_json)
        return start(a)
    if verb in ("pause", "resume"):
        code = pause() if verb == "pause" else resume()
        return code or show_status(as_json) or 0
    if verb == "show":
        return show_run(rest[0] if rest else "")
    if verb == "report":
        return report(rest[0] if rest else "", as_json)
    return fail("invalid_args", f"unexpected '{verb}' (lm eval -h)", as_json)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
