#!/usr/bin/env python3
"""Proves lm research keeps to its source limits and its citation check, with no model.

Each block is one acceptance task from the research plan (R1, R4, R7, R8, R11, R12).
A stand-in gemini-cli answers with a canned reply, stand-in vg, gcc-gh and lm commands
write a marker when anything runs them, and history goes to a temp file, so nothing
leaves this Mac and the real logs stay untouched.

Run: python3 probe/fixtures/research-contract.py
"""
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

print("R11. command stand-ins: a plain run executes no command, and --tool vg is refused")
if os.path.exists(MARK):
    os.remove(MARK)
rc, out, err = run([LM, "research", "--dry-run", "--json", "how do vg, gcc-gh and lm show their help"], env=STUB_PATH)
check("a plain run with three commands named runs none of them", rc == 0 and ran() == [], f"rc={rc} ran={ran()}")
rc, out, err = run([LM, "research", "--dry-run", "--tool", "vg", "how does vg list grants"], env=STUB_PATH)
check("--tool vg is refused (exit 2) and vg never ran", rc == 2 and "allow list" in err and "vg" not in ran(), f"rc={rc} ran={ran()} {err[:120]}")
rc, out, err = run([LM, "research", "--dry-run", "--json", "--only", "--tool", "gcc-gh", "gcc-gh status"], env=STUB_PATH)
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

shutil.rmtree(TMP, ignore_errors=True)
print(f"{PASS} ok, {FAIL} failed (research contract)")
sys.exit(1 if FAIL else 0)
