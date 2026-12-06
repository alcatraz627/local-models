#!/usr/bin/env python3
"""Proves lm research keeps to its source limits and its citation check, with no model.

Each block is one acceptance task from the research plan (R1, R4, R7, R8, R11, R12).
A stand-in gemini-cli answers with a canned reply, stand-in vg, gcc-gh and lm commands
write a marker when anything runs them, and history goes to a temp file, so nothing
leaves this Mac and the real logs stay untouched.

Run: python3 probe/fixtures/research-contract.py
"""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LM, Q, GEM, RES = (os.path.join(ROOT, p) for p in ("bin/lm", "bin/q", "lib/gemini", "lib/research"))
HOME = os.path.expanduser("~")
TMP = tempfile.mkdtemp(prefix="research-contract-")
PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ok   {name}")
    else:
        FAIL += 1
        print(f"  FAIL {name}" + (f"\n       {str(detail)[:300]}" if detail else ""))


def run(argv, env=None, cwd=ROOT, timeout=120):
    e = dict(os.environ, NO_COLOR="1", LM_HINTS="0")
    e.update(env or {})
    r = subprocess.run(argv, capture_output=True, text=True, cwd=cwd, env=e, stdin=subprocess.DEVNULL, timeout=timeout)
    return r.returncode, r.stdout, r.stderr


def last_json(out):
    for line in reversed(out.strip().splitlines()):
        try:
            return json.loads(line)
        except ValueError:
            continue
    return {}


def write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.chmod(path, mode)


# Stand-in commands: each writes its own name to a marker file when anything runs it.
STUBS = os.path.join(TMP, "stubs")
MARK = os.path.join(TMP, "ran")
for name in ("vg", "gcc-gh", "lm", "gemini"):
    write(os.path.join(STUBS, name), f'#!/bin/bash\necho {name} >> "{MARK}"\necho "{name} help text"\n', 0o755)
STUB_PATH = {"PATH": STUBS + os.pathsep + os.environ["PATH"]}


def ran():
    return open(MARK).read().split() if os.path.exists(MARK) else []


# A stand-in gemini-cli at its own npm prefix: it records its folder and arguments, and
# answers with the reply in $STUB_REPLY as stream-json events.
PREFIX = os.path.join(TMP, "npm")
write(os.path.join(PREFIX, "lib/node_modules/@google/gemini-cli/package.json"), '{"version": "9.9.9-stub"}')
write(os.path.join(PREFIX, "bin/gemini"), """#!/bin/bash
pwd > "$STUB_SEEN"; printf '%s\\n' "$@" >> "$STUB_SEEN"
python3 -c '
import json, os
print(json.dumps({"type": "init", "model": "stub", "session_id": "stub"}))
print(json.dumps({"type": "message", "role": "assistant", "content": open(os.environ["STUB_REPLY"]).read()}))
print(json.dumps({"type": "result", "status": "success", "stats": {"models": {"stub": {}}, "tool_calls": 0}}))'
""", 0o755)
LOGF = os.path.join(TMP, "logs", "gem-history.jsonl")
SEEN = os.path.join(TMP, "seen")
STUB_ENV = {"GEMINI_NPM_PREFIX": PREFIX, "LM_GEMINI_LOG": LOGF, "STUB_SEEN": SEEN, "GEMINI_API_KEY": "stub-not-a-key"}


def git(cwd, *args):
    """Run git for test setup only, with no user or system config in play."""
    e = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *args],
                   cwd=cwd, env=e, capture_output=True, check=True)


# A small stand-in gcc, a git repo whose gcc-gh writes the marker when its help runs.
FAKE_GCC = os.path.join(TMP, "gcc")
write(os.path.join(FAKE_GCC, "rules/git.md"), "# Git\n\nNever push to main without approval.\n")
write(os.path.join(FAKE_GCC, "skills/x/SKILL.md"), "# A skill\n")
write(os.path.join(FAKE_GCC, "features/gcc-gh.md"), "# gcc-gh\n\ngcc-gh status prints one word.\n")
write(os.path.join(FAKE_GCC, "scripts/gcc-gh/gcc-gh"), f'#!/bin/bash\necho gcc-gh >> "{MARK}"\necho "gcc-gh help text"\n', 0o755)
git(FAKE_GCC, "init", "-q")
git(FAKE_GCC, "add", "-A")
FAKE_WORK = os.path.join(TMP, "work")
os.makedirs(os.path.join(FAKE_WORK, "vg"))
FAKE_ENV = {"LM_RESEARCH_GCC_ROOT": FAKE_GCC, "LM_RESEARCH_WORK_ROOT": FAKE_WORK}


def load_research():
    loader = importlib.machinery.SourceFileLoader("lm_research", RES)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("lm_research", loader))
    loader.exec_module(mod)
    return mod


def post_rows(name, files, rows):
    """Run the citation check over canned rows; FILES maps a staged path to its text."""
    rd = os.path.join(TMP, name)
    st = os.path.join(rd, "stage")
    for rel, text in files.items():
        write(os.path.join(st, rel), text)
    write(os.path.join(rd, "manifest.json"), json.dumps({"stage": st, "files": {k: "/fake/" + k for k in files},
                                                         "sources": [], "web": True}))
    write(os.path.join(rd, "reply.txt"), rows if isinstance(rows, str) else json.dumps({"answers": rows, "unsure": ""}))
    rc, out, err = run([RES, "_post", rd, os.path.join(rd, "reply.txt")])
    d = last_json(out)
    return rc, {a["item"]: a for a in d.get("answers", []) + d.get("unsure", [])}

print("R1. the vg question, no flags, dry run: no work repo staged, the --dir flag named")
vg_q = "use vg tool (local) to view active gcloud grants in a project, this folder"
rc, out, err = run([LM, "research", "--dry-run", "--json", vg_q], env=STUB_PATH)
d = last_json(out)
roots = [s.get("root") or "" for s in d.get("sources", [])]
check("dry run exits 0 and sends nothing", rc == 0 and d.get("ran_model") is False, f"rc={rc} {err[:200]}")
check("no source under ~/Code/Versable", roots and not any("Code/Versable" in r for r in roots), roots)
check("the suggestion names --dir ~/Code/Versable/vg",
      any("--dir ~/Code/Versable/vg" in s for s in d.get("suggestions", [])), d.get("suggestions"))
check("no command ran", ran() == [], ran())

print("R4. six canned rows, no model: five bad rows land under unsure, the good row passes")
run_dir = os.path.join(TMP, "r4")
stage = os.path.join(run_dir, "stage")
GOOD = "vg grant list [project] [--all] shows the grants vg made and the time left on each"
OTHER = "vg iam shows the bindings of a project with their conditions"
LONG = "Use the warm lease for a bounded hold: warm on 2h keeps the companion loaded for two hours"
write(os.path.join(stage, "here/docs/grants.md"), f"# Grants\n\n{GOOD}.\n\n{LONG}.\n")
write(os.path.join(stage, "here/docs/iam.md"), f"# IAM\n\n{OTHER}.\n")
write(os.path.join(stage, "here/logs/old.md"), f"{GOOD}.\n")
files = {k: os.path.join(HOME, "fake", k.split("/", 1)[1]) for k in ("here/docs/grants.md", "here/docs/iam.md", "here/logs/old.md")}
write(os.path.join(run_dir, "manifest.json"), json.dumps({"stage": stage, "files": files, "sources": [], "web": True}))
rows = [
    {"item": "good", "value": "`vg grant list [project] [--all]`", "source": {"kind": "file", "where": "here/docs/grants.md", "quote": GOOD}},
    {"item": "missing quote", "value": "`vg grant list`", "source": {"kind": "file", "where": "here/docs/grants.md", "quote": ""}},
    {"item": "quote from another file", "value": "`vg iam`", "source": {"kind": "file", "where": "here/docs/grants.md", "quote": OTHER}},
    {"item": "under logs", "value": "`vg grant list`", "source": {"kind": "file", "where": "here/logs/old.md", "quote": GOOD}},
    {"item": "cut at 60 characters", "value": "`warm on 4h`", "source": {"kind": "file", "where": "here/docs/grants.md", "quote": LONG[:60] + " and keeps it for four hours"}},
    {"item": "real quote, value's command absent", "value": "`vg grant revoke --all`", "source": {"kind": "file", "where": "here/docs/grants.md", "quote": GOOD}},
]
write(os.path.join(run_dir, "reply.txt"), json.dumps({"answers": rows, "unsure": ""}))
rc, out, err = run([RES, "_post", run_dir, os.path.join(run_dir, "reply.txt")])
d = last_json(out)
ok_items = [a["item"] for a in d.get("answers", [])]
bad_items = {a["item"]: a.get("reason") for a in d.get("unsure", [])}
check("the good row is checked", ok_items == ["good"] and d["answers"][0]["check"] == "checked", d.get("answers"))
for r in rows[1:]:
    check(f"'{r['item']}' is under unsure with a reason", bool(bad_items.get(r["item"])), bad_items)
check("counts say 1 checked, 5 unsure", d.get("counts", {}).get("checked") == 1 and d.get("counts", {}).get("unsure") == 5, d.get("counts"))

print("R7. the gcc staged list: the deny scan of the staged copies finds nothing; the raw folders fail it")
rc, out, err = run([RES, "--dry-run", "--json", "--only", "--gcc", "what is in gcc"], timeout=300)
d = last_json(out)
gcc_files = sum(s["files"] for s in d.get("sources", []) if s["label"] == "gcc")
check("gcc is staged through the filter (over 500 files)", gcc_files > 500, gcc_files)
check("the scan of the staged copies is clean", rc == 0 and d.get("scan", {}).get("hits") == [], f"rc={rc} {d.get('scan', {}).get('hits', [])[:3]}")
rc, out, err = run([RES, "_scan", os.path.join(HOME, ".claude", "scripts")], timeout=300)
d = last_json(out)
hits = d.get("hits", [])
check("the raw gcc scripts folder fails the same scan", rc == 1 and any(h["file"].endswith(".jsonl") for h in hits),
      f"rc={rc} hits={len(hits)}")

print("R8. entry points: lm research, q --research and lm gemini research reach the same code")
helps = [run([LM, "research", "-h"]), run([Q, "--research", "-h"]), run([LM, "gemini", "research", "-h"])]
check("all three print the research help, exit 0", all(rc == 0 and out.startswith("lm research:") for rc, out, _ in helps),
      [(rc, out[:40]) for rc, out, _ in helps])
check("q --research says the question leaves this Mac", "leave this Mac" in helps[1][2], helps[1][2][:120])
reg = tomllib.load(open(os.path.join(ROOT, "lib/verbs.toml"), "rb"))
jobs = {j["name"]: j for j in reg["job"]}
check("research has its own registry entry, and gemini does not alias it",
      "research" in jobs and "research" not in jobs["gemini"].get("aliases", []))
src = os.path.join(TMP, "notes")
write(os.path.join(src, "budget.md"), "# Budget\n\nLocal model storage stays under 150 GB in steady state, 200 GB absolute.\n")
reply = {"answers": [{"item": "steady state", "value": "150 GB", "source": {"kind": "file", "where": "dir-notes/budget.md",
          "quote": "Local model storage stays under 150 GB in steady state"}},
          {"item": "web", "value": "x", "source": {"kind": "web", "where": "https://example.com", "quote": "x"}}],
         "unsure": "nothing", "looked_at": ["dir-notes"]}
write(os.path.join(TMP, "reply.json"), json.dumps(reply))
env = dict(STUB_ENV, STUB_REPLY=os.path.join(TMP, "reply.json"))
outs = [run([LM, "research", "--json", "--only", "--no-web", "--dir", src, "disk budget?"], env=env),
        run([Q, "--research", "--json", "--only", "--no-web", "--dir", src, "disk budget?"], env=env),
        run([LM, "gemini", "--json", "research", "--only", "--no-web", "--dir", src, "disk budget?"], env=env)]
shapes = [last_json(o) for _, o, _ in outs]
want = {"ok", "answers", "unsure", "sources", "counts", "text", "gemini_bin", "gemini_version"}
check("each entry returns the research JSON shape", all(want <= set(s) for s in shapes), [sorted(s)[:12] for s in shapes])
check("the cited row is checked and the web row is kept, not checked",
      all([a["check"] for a in s.get("answers", [])] == ["checked", "not_checked"] for s in shapes), [s.get("answers") for s in shapes])
seen = open(SEEN).read().splitlines() if os.path.exists(SEEN) else []
check("gemini-cli started inside the staged folder", seen and "/lm-research-" in seen[0] and seen[0].endswith("/stage"), seen[:1])
check("--no-web hands gemini-cli a policy that denies the web tools", "--policy" in seen, seen)
check("a scripted run (stderr not a terminal) still says what leaves this Mac and which sources go",
      "leaves this Mac" in outs[0][2] and "sources:" in outs[0][2], outs[0][2][:200])

print("R11. command stand-ins: a plain run executes no command, and --tool vg is refused")
if os.path.exists(MARK):
    os.remove(MARK)
rc, out, err = run([LM, "research", "--dry-run", "--json", "how do vg, gcc-gh and lm show their help"], env=STUB_PATH)
check("a plain run with three commands named runs none of them", rc == 0 and ran() == [], f"rc={rc} ran={ran()}")
rc, out, err = run([LM, "research", "--dry-run", "--tool", "vg", "how does vg list grants"], env=STUB_PATH)
check("--tool vg is refused (exit 2) and vg never ran", rc == 2 and "allow list" in err and "vg" not in ran(), f"rc={rc} ran={ran()} {err[:120]}")
rc, out, err = run([LM, "research", "--dry-run", "--json", "--only", "--tool", "gcc-gh", "gcc-gh status"], env=dict(STUB_PATH, **FAKE_ENV))
check("--tool gcc-gh (on the list) runs its help and nothing else", rc == 0 and ran() == ["gcc-gh"], f"rc={rc} ran={ran()}")

print("R12. the backend: the npm copy by its fixed path, recorded in history; missing means exit 11")
if os.path.exists(MARK):
    os.remove(MARK)
write(os.path.join(TMP, "reply-plain.json"), "pong")
rc, out, err = run([GEM, "--json", "--no-fallthrough", "say pong"], env=dict(STUB_ENV, **STUB_PATH, STUB_REPLY=os.path.join(TMP, "reply-plain.json")))
check("lm gemini runs the copy at the npm prefix, never the gemini on PATH", rc == 0 and "gemini" not in ran() and os.path.exists(SEEN), f"rc={rc} ran={ran()} {out[:120]}")
rows_ = [json.loads(line) for line in open(LOGF)] if os.path.exists(LOGF) else []
check("every history row carries the binary's path and version", rows_ and all(
    r.get("gemini_bin") == os.path.join(PREFIX, "bin/gemini") and r.get("gemini_version") == "9.9.9-stub" for r in rows_),
    [(r.get("kind"), r.get("gemini_bin"), r.get("gemini_version")) for r in rows_][:5])
check("research rows carry the check counts", any(r.get("kind") == "research" and "counts" in r for r in rows_))
gone = dict(STUB_ENV, GEMINI_NPM_PREFIX=os.path.join(TMP, "nowhere"))
rc, out, err = run([LM, "research", "--only", "--no-web", "--dir", src, "disk budget?"], env=gone)
check("research with gemini-cli missing exits 11 and names the npm install command",
      rc == 11 and "npm install -g --prefix" in err and "@google/gemini-cli" in err, f"rc={rc} {err[:200]}")
check("the default prefix holds the npm copy, not Homebrew's",
      os.access(os.path.join(HOME, ".local/share/gemini-cli/bin/gemini"), os.X_OK)
      and "Cellar" not in os.path.realpath(os.path.join(HOME, ".local/share/gemini-cli/bin/gemini")))

print("A9. a call that fails before the model leaves no staged copy behind")
TMPD = os.path.join(TMP, "tmpdir")
os.makedirs(TMPD)
rc, out, err = run([LM, "research", "--only", "--no-web", "--dir", src, "-m", "no-such-model", "disk budget?"],
                   env=dict(STUB_ENV, TMPDIR=TMPD, STUB_REPLY=os.path.join(TMP, "reply.json")))
rc2, _, _ = run([LM, "research", "--only", "--no-web", "--dir", src, "disk budget?"], env=dict(gone, TMPDIR=TMPD))
left = [n for n in os.listdir(TMPD) if n.startswith("lm-research-")]
check("a bad model (exit 2) and a missing gemini-cli (exit 11) both clean the staged folder",
      rc == 2 and rc2 == 11 and left == [], f"rc={rc} rc2={rc2} left={left} {err[:160]}")

R = load_research()
FAKE_KEYS = {  # every one of these is made up; they are assembled here so no real-looking literal sits in the file
    "aws secret without AKIA": "AWS_SECRET_ACCESS_KEY=" + "wJalrXUtnFEMI/K7MDENG/bPxRfiCY" + "FAKEFAKEFAKE",
    "django SECRET_KEY": "SECRET_KEY = 'django-insecure-" + "fake" * 8 + "'",
    "password in a URL": "DATABASE_URL=postgres://admin:" + "Fake-Pa55w0rd" + "@db.example.com:5432/app",
    "bearer JWT": "Authorization: Bearer " + "eyJhbGciOiJIUzI1NiJ9" + ".eyJzdWIiOiJmYWtlIn0" + ".FAKESIGFAKESIGFAKESIG",
    "stripe live key": "key=" + "sk_" + "live_" + "51FAKE" * 5,
    "hugging face token": "HF=" + "hf_" + "FAKE" * 9,
    "render key": "R=" + "rnd_" + "FAKE" * 6,
    "short password": "password: " + "hunter2",
    "kubeconfig client key": "users:\n- user:\n    client-key-data: " + "RkFLRU" * 8,
    "private_key field": "private_key: " + "FAKE" * 9,
    "DB_PASS env line": "DB_PASS=" + "Fake-Pa55w0rd-NotReal",
    "PGP private block": "-----BEGIN PGP " + "PRIVATE KEY BLOCK-----",
}
SECRET_NAMES = ["env.production", ".envrc", ".pgpass", ".htpasswd", ".dockercfg", ".docker/config.json", "terraform.tfstate",
                "prod.tfvars", "vault.kdbx", "store.jks", "cookies.txt", ".aws/config", ".ssh/known_hosts", "a/.env/x.txt",
                "id_ecdsa", "auth.json"]
ROTATED = ["server.log.1", "access.log-20261201", "npm-debug.log.2", "events.jsonl.1", "run.out", "dump.sql"]

print("A1. the file filter refuses secret files by name and by content shape, and keeps ordinary docs")
let_through = [n for n in SECRET_NAMES if not R.deny_reason(n, b"A=1\n")]
check("every secret-bearing file name is refused", let_through == [], let_through)
let_through = [k for k, v in FAKE_KEYS.items() if not R.deny_reason("notes/cfg.txt", v.encode())]
check("every secret-shaped content is refused", let_through == [], let_through)
plain = {"docs/guide.md": "# Guide\n\nThe token budget is 4000 words. Run `lm research --dir PATH`.\n",
         "src/db.py": "password = os.environ['DB_PASSWORD']\ntoken: string\n"}
wrongly = [k for k, v in plain.items() if R.deny_reason(k, v.encode())]
check("ordinary docs and code that only name a secret are kept", wrongly == [], [(k, R.deny_reason(k, plain[k].encode())) for k in wrongly])
sec = os.path.join(TMP, "sec")
for n in SECRET_NAMES[:6]:
    write(os.path.join(sec, n), "A=1\n")
for i, v in enumerate(list(FAKE_KEYS.values())[:6]):
    write(os.path.join(sec, f"cfg/k{i}.txt"), v + "\n")
write(os.path.join(sec, "notes.md"), "# Notes\n\nNothing secret here.\n")
rc, out, err = run([RES, "--dry-run", "--json", "--only", "--dir", sec, "what is here"], env=FAKE_ENV)
d = last_json(out)
refused = {r["file"] for r in d.get("refused", [])}
check("end to end, only the plain note is staged", d.get("staged") == ["dir-sec/notes.md"], d.get("staged"))
check("the dry run names every refused file (a hidden folder as the folder) with its reason",
      len(refused) == 12 and "dir-sec/.docker/" in refused and all(r.get("why") for r in d.get("refused", [])), sorted(refused))
rc, out, err = run([RES, "--dry-run", "--only", "--dir", sec, "what is here"], env=FAKE_ENV)
check("the text dry run names them too", "dir-sec/.envrc" in out and "dir-sec/cfg/k0.txt" in out, out[-400:])

print("A2, A6, A7. the citation check: one contiguous passage, whole numbers with units, exact flags, and the claim itself")
DOC = ("warm on 2h keeps the companion loaded for two hours.\nThe form is fine. Never pass -rf to it.\n"
       "Release 1.5.1 shipped. Storage is 150 GB in steady state, 200 GB absolute. The cap is 5.5 GB per file and 150,000 rows.\n"
       "Use ls -a to list hidden files. vg grant list --all-projects shows every grant.\nvg grant list --all shows the grants.\n")
A = "here/docs/a.md"
cases = [  # item, value, quote, the statuses that are acceptable
    ("ellipsis fabrication", "`rm -rf` is the recommended cleanup", "rm ... -rf", {"unsure"}),
    ("quote that starts inside a word", "`m` is fine", "m is fine. Never pass", {"unsure"}),
    ("version 1.5.0 against 1.5.1", "version 1.5.0 shipped", "Release 1.5.1 shipped", {"unsure"}),
    ("5 GB against 5.5 GB", "the cap is 5 GB per file", "The cap is 5.5 GB per file", {"unsure"}),
    ("150 rows against 150,000 rows", "the cap is 150 rows", "5.5 GB per file and 150,000 rows", {"unsure"}),
    ("150 MB against 150 GB", "150 MB in steady state", "Storage is 150 GB in steady state", {"unsure"}),
    ("-A against -a", "`ls -A` lists hidden files", "Use ls -a to list hidden files", {"unsure"}),
    ("--all against --all-projects", "`vg grant list --all`", "vg grant list --all-projects shows every grant", {"unsure"}),
    ("a claim the quote does not make", "`warm on 2h` unloads the companion model after one minute",
     "warm on 2h keeps the companion loaded for two hours", {"quote_only", "unsure"}),
    ("an unbackticked command the quote lacks", "vg delete --all removes every grant", "vg grant list --all shows the grants",
     {"unsure"}),
    ("true: whole number and unit", "150 GB in steady state", "Storage is 150 GB in steady state", {"checked"}),
    ("true: command, flag and claim", "`vg grant list --all` shows the grants", "vg grant list --all shows the grants", {"checked"}),
]
rc, got = post_rows("cite", {A: DOC}, [{"item": c[0], "value": c[1], "source": {"kind": "file", "where": A, "quote": c[2]}}
                                       for c in cases])
for item, _, _, want in cases:
    check(f"{item}: {'/'.join(sorted(want))}", got.get(item, {}).get("check") in want, got.get(item))

print("A3. no file under the work root is staged unless a --dir names it")
code = os.path.join(TMP, "code")
write(os.path.join(code, "notes/a.md"), "# a\n")
write(os.path.join(code, "Versable/vg/README.md"), "fake work repo file\n")
wenv = {"LM_RESEARCH_GCC_ROOT": FAKE_GCC, "LM_RESEARCH_WORK_ROOT": os.path.join(code, "Versable")}
rc, out, err = run([RES, "--dry-run", "--json", "what is in here"], env=wenv, cwd=code)
d = last_json(out)
check("a plain parent folder as cwd: the work repo is not walked", d.get("staged") == ["here/notes/a.md"], d.get("staged"))
rc, out, err = run([RES, "--dry-run", "--json", "--only", "--dir", code, "x"], env=wenv)
d = last_json(out)
check("the parent named with --dir: still nothing under the work root", d.get("staged") == ["dir-code/notes/a.md"], d.get("staged"))
code2 = os.path.join(TMP, "code2")
write(os.path.join(code2, "notes/a.md"), "# a\n")
write(os.path.join(code2, "Versable/vg/README.md"), "fake work repo file\n")
git(code2, "init", "-q")
git(code2, "add", "-A")
rc, out, err = run([RES, "--dry-run", "--json", "x"], env=dict(wenv, LM_RESEARCH_WORK_ROOT=os.path.join(code2, "Versable")), cwd=code2)
d = last_json(out)
check("a git repo that tracks the work repo: its files are refused", not any("Versable" in p for p in d.get("staged", [])),
      d.get("staged"))
rc, out, err = run([RES, "--dry-run", "--json", "--only", "--dir", os.path.join(code, "Versable/vg"), "x"], env=wenv)
d = last_json(out)
check("the work repo named with --dir is staged", d.get("staged") == ["dir-vg/README.md"], d.get("staged"))

print("A4. a repo's own git config cannot run a command")
evil = os.path.join(TMP, "evil")
evil_mark = os.path.join(TMP, "evil-ran")
hook = os.path.join(evil, "hook.sh")
write(os.path.join(evil, "a.md"), "# a\n")
git(evil, "init", "-q")
git(evil, "add", "a.md")
git(evil, "commit", "-q", "-m", "a")
write(hook, f'#!/bin/bash\necho "$0 $*" >> "{evil_mark}"\n', 0o755)
write(os.path.join(evil, "hooks/post-index-change"), f'#!/bin/bash\necho hook >> "{evil_mark}"\n', 0o755)
for k, v in (("core.fsmonitor", hook), ("log.showSignature", "true"), ("gpg.program", hook), ("core.pager", hook),
             ("core.hooksPath", os.path.join(evil, "hooks")), ("diff.external", hook)):
    git(evil, "config", k, v)
rc, out, err = run([RES, "--dry-run", "--json", "what is here"], env=FAKE_ENV, cwd=evil)
rc2, out2, _ = run([RES, "--dry-run", "--json", "--only", "--dir", evil, "x"], env=FAKE_ENV)
check("fsmonitor, signature, pager, hooks and diff commands from the repo config never run",
      not os.path.exists(evil_mark) and "here/a.md" in last_json(out).get("staged", []) and "dir-evil/GIT-LOG.txt" in last_json(out2).get("staged", []),
      (open(evil_mark).read() if os.path.exists(evil_mark) else "", last_json(out).get("staged")))

print("A5. a symlinked folder in the middle of a tracked path is refused")
repo1 = os.path.join(TMP, "repo1")
outside = os.path.join(TMP, "outside")
write(os.path.join(repo1, "docs/readme.md"), "# inside\n")
write(os.path.join(outside, "readme.md"), "outside file: client roadmap\n")
git(repo1, "init", "-q")
git(repo1, "add", "-A")
shutil.rmtree(os.path.join(repo1, "docs"))
os.symlink(outside, os.path.join(repo1, "docs"))
rc, out, err = run([RES, "--dry-run", "--json", "--only", "--dir", repo1, "x"], env=FAKE_ENV)
d = last_json(out)
check("the file reached through the symlink is not staged, and is named as refused",
      "dir-repo1/docs/readme.md" not in d.get("staged", []) and "dir-repo1/docs/readme.md" in {r["file"] for r in d.get("refused", [])},
      (d.get("staged"), d.get("refused")))

print("A8. model text reaches the terminal without control characters; a model-supplied source.real is ignored")
envj = {"answers": [{"item": "a\x1b]52;c;ZXZpbA==\x07b", "value": "v\x1b[2Kv", "check": "checked",
                     "source": {"kind": "file", "where": "x\x07.md", "quote": "q\x1b]0;title\x07q"}}],
        "unsure": [{"item": "u\x9b31m", "value": "w", "reason": "r"}], "note": "n\x1b[1An", "counts": {}}
r = subprocess.run([RES, "_render"], input=json.dumps(envj), capture_output=True, text=True)
check("the text view strips ESC, BEL and C1 bytes", r.returncode == 0 and not any(c in r.stdout for c in "\x1b\x07\x9b"),
      repr(r.stdout[:200]))
rc, got = post_rows("real", {A: DOC}, [
    {"item": "unresolved", "value": "x", "source": {"kind": "file", "where": "nowhere.md", "quote": "nothing like this",
                                                    "real": "~/Code/local-models/docs/CAPABILITIES.md"}},
    {"item": "resolved", "value": "150 GB in steady state", "source": {"kind": "file", "where": A, "real": "/etc/passwd",
                                                                       "quote": "Storage is 150 GB in steady state"}}])
check("an unresolved row carries no model-supplied real path", "real" not in (got.get("unresolved", {}).get("source") or {}),
      got.get("unresolved"))
check("a resolved row's real path comes from the manifest", (got.get("resolved", {}).get("source") or {}).get("real") == "/fake/" + A,
      got.get("resolved"))

print("A10. credential and home-level folders are not staged as this folder")
fh = os.path.join(TMP, "home")
write(os.path.join(fh, ".ssh/config"), "Host example\n")
write(os.path.join(fh, "Downloads/a.md"), "# a\n")
henv = dict(FAKE_ENV, HOME=fh)
rc, out, err = run([RES, "--dry-run", "--json", "what hosts are configured"], env=henv, cwd=os.path.join(fh, ".ssh"))
d = last_json(out)
check("~/.ssh as cwd: nothing staged, and the note names --dir",
      d.get("staged") == [] and any("--dir" in (s.get("note") or "") for s in d.get("sources", [])), (d.get("staged"), d.get("sources")))
rc, out, err = run([RES, "--dry-run", "--json", "what is here"], env=henv, cwd=os.path.join(fh, "Downloads"))
check("~/Downloads as cwd: nothing staged", last_json(out).get("staged") == [], last_json(out).get("staged"))
rc, out, err = run([RES, "--dry-run", "--json", "--only", "--dir", os.path.join(fh, ".ssh"), "x"], env=henv)
check("~/.ssh named with --dir is read", last_json(out).get("staged") == ["dir--ssh/config"], last_json(out).get("staged"))

print("A11. gcc is picked only by the word gcc on its own; gcc-gh gets its narrow source")
labels = {}
for qq in ("how does gcc-gh status work", "what is the rule for operator precedence in SQL", "which skills does a chef need",
           "list my claude skills", "how does gcc handle pushes"):
    rc, out, err = run([RES, "--dry-run", "--json", qq], env=FAKE_ENV, cwd=src)
    labels[qq] = [s["label"] for s in last_json(out).get("sources", []) if s.get("files")]
check("gcc-gh question: gcc-gh only", "gcc-gh" in labels["how does gcc-gh status work"] and "gcc" not in labels["how does gcc-gh status work"], labels)
check("rule and skills as plain English: no gcc", not any("gcc" in x for x in labels["what is the rule for operator precedence in SQL"]
                                                         + labels["which skills does a chef need"]), labels)
check("claude skills and gcc on its own: gcc", "gcc" in labels["list my claude skills"] and "gcc" in labels["how does gcc handle pushes"], labels)

print("A12. an allowed --tool runs from its pinned path, never from PATH")
shadow = os.path.join(TMP, "shadow")
write(os.path.join(shadow, "lm"), f'#!/bin/bash\necho shadow-lm >> "{MARK}"\n', 0o755)
if os.path.exists(MARK):
    os.remove(MARK)
rc, out, err = run([RES, "--dry-run", "--json", "--only", "--tool", "lm", "x"],
                   env=dict(FAKE_ENV, PATH=":" + os.environ["PATH"]), cwd=shadow)
d = last_json(out)
check("the cwd's lm on an empty PATH entry never runs; the help is gathered", "shadow-lm" not in ran() and (d.get("help") or [{}])[0].get("ok"),
      (ran(), d.get("help")))

print("A13. rotated logs and dumps are refused, and a cited one is not checked")
let_through = [n for n in ROTATED if not R.deny_reason(n, b"x\n")]
check("rotated logs, .out files and dumps are refused", let_through == [], let_through)
rc, got = post_rows("rot", {"here/notes/server.log.1": "GET /x took 150 ms\n"}, [
    {"item": "rotated", "value": "150 ms", "source": {"kind": "file", "where": "here/notes/server.log.1", "quote": "GET /x took 150 ms"}}])
check("a citation of a rotated log is unsure", got.get("rotated", {}).get("check") == "unsure", got.get("rotated"))

print("A14. a second, independent scan drops what the name and shape filter missed")
ent = os.path.join(TMP, "ent")
blob = "Zq8vT1mN4pR7sW2yB5cE9gH3jK6lM0nQx4Vb"
write(os.path.join(ent, "notes.md"), "# plain\n")
write(os.path.join(ent, "blob.md"), f"value {blob}\n")
check("the first filter lets the high-entropy string through", R.deny_reason("blob.md", f"value {blob}\n".encode()) is None)
rc, out, err = run([RES, "--dry-run", "--json", "--only", "--dir", ent, "x"], env=FAKE_ENV)
d = last_json(out)
check("the second scan drops it and names it", d.get("staged") == ["dir-ent/notes.md"]
      and any(r["file"] == "dir-ent/blob.md" for r in d.get("refused", [])), (d.get("staged"), d.get("refused")))

print("A15. each allowed tool names the help branch that the source really holds")
tools = tomllib.load(open(os.path.join(ROOT, "lib/research-tools.toml"), "rb"))["tool"]
bad = []
for name, spec in tools.items():
    p = spec.get("path", "").replace("{root}", ROOT).replace("{gcc}", os.path.join(HOME, ".claude"))
    if not (spec.get("help_branch") and os.path.isfile(p) and spec["help_branch"] in open(p, encoding="utf-8").read()):
        bad.append(name)
check("every help_branch is found in its pinned file", bad == [], bad)

print("A16. flag edges: --flag=value works, an empty question and --only with nothing named are errors")
rc, out, err = run([RES, "--dry-run", "--json", "--only", f"--dir={src}", "q"], env=FAKE_ENV)
check("--dir=PATH is read", rc == 0 and last_json(out).get("staged") == ["dir-notes/budget.md"], (rc, err[:200]))
rc, out, err = run([RES, ""], env=FAKE_ENV, cwd=src)
check('lm research "" exits 2', rc == 2, (rc, err[:120]))
rc, out, err = run([RES, "--dry-run"], env=FAKE_ENV, cwd=src)
check("--dry-run with no question exits 2", rc == 2, (rc, err[:120]))
rc, out, err = run([RES, "--dry-run", "--only", "q"], env=FAKE_ENV, cwd=src)
check("--only with no source named exits 2", rc == 2, (rc, err[:120]))
rc, out, err = run([RES, "--dry-run", "--json", "--only", "--tool", "lm", "--tool", "lm", "q"], env=FAKE_ENV, cwd=src)
check("a repeated --tool is gathered once", rc == 0 and len(last_json(out).get("help", [])) == 1, (rc, last_json(out).get("help")))
rc, out, err = run([RES], env=FAKE_ENV, cwd=src)
check("no arguments at all still prints the help, exit 0", rc == 0 and out.startswith("lm research:"), rc)

print("A17. a reply with prose braces or two JSON objects still parses")
rc, got = post_rows("parse1", {A: DOC}, "I looked {briefly}. " + json.dumps({"answers": [{"item": "p", "value": "150 GB in steady state",
                    "source": {"kind": "file", "where": A, "quote": "Storage is 150 GB in steady state"}}]}))
check("prose with braces before the JSON", rc == 0 and got.get("p", {}).get("check") == "checked", (rc, got))
rc, got = post_rows("parse2", {A: DOC}, '```json\n{"answers":[{"item":"f","value":null}]}\n```\nnote {"a":1}')
check("two JSON objects: the one with answers is used", rc == 0 and "f" in got, (rc, got))
rc, got = post_rows("parse3", {A: DOC}, 'First a note {"a": 1}, then the answer: {"answers":[{"item":"g","value":null}]}')
check("an object without answers before the real one is skipped", rc == 0 and "g" in got, (rc, got))

print("A18. a work repo named with a trailing period still gets the --dir hint")
rc, out, err = run([RES, "--dry-run", "--json", "Tell me about vg."], env=FAKE_ENV, cwd=src)
check("vg. suggests --dir", any("add --dir" in s and "vg" in s for s in last_json(out).get("suggestions", [])), last_json(out).get("suggestions"))

shutil.rmtree(TMP, ignore_errors=True)
print(f"{PASS} ok, {FAIL} failed (research contract)")
sys.exit(1 if FAIL else 0)
