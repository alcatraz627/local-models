#!/usr/bin/env python3
"""Proves lm research keeps to its source limits and its citation check, with no model.

Each block is one acceptance task from the research plan (R1, R4, R7, R8, R11, R12).
A stand-in Gemini API answers with a canned reply, stand-in vg, gcc-gh and lm commands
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
import threading
import time
import tomllib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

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


# A stand-in Gemini API on this machine. Every request it gets is recorded in SEEN, one JSON
# line each, and it answers the way control.json says (stub() writes it before a run):
#   reply            stream the text of the file named in "reply"
#   sleep            wait 30 seconds first (a call that never comes back in time)
#   auth             refuse with 403, as Google does for a bad key
#   list_then_reply  ask for list_files(".") first, then reply once the listing comes back
#   tools            ask for three reads (outside the folder, a secret-shaped name, a real file), then reply
# It does not model streaming in several chunks, thought summaries or grounding metadata.
SEEN = os.path.join(TMP, "seen.jsonl")
CONTROL = os.path.join(TMP, "control.json")


def stub(mode="reply", reply=None):
    write(CONTROL, json.dumps({"mode": mode, "reply": reply or os.path.join(TMP, "reply-plain.json")}))


def requests_seen():
    return [json.loads(line) for line in open(SEEN)] if os.path.exists(SEEN) else []


class StandIn(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        with open(SEEN, "a") as f:
            f.write(json.dumps({"path": self.path, "body": body}) + "\n")
        ctl = json.load(open(CONTROL))
        answered = any("functionResponse" in p for p in (body.get("contents") or [{}])[-1].get("parts", []))
        if ctl["mode"] == "auth":
            self.send_response(403)
            self.end_headers()
            self.wfile.write(json.dumps({"error": {"message": "API key not valid. Please pass a valid API key."}}).encode())
            return
        if ctl["mode"] == "sleep":
            time.sleep(30)
        if ctl["mode"] == "list_then_reply" and not answered:
            parts = [{"functionCall": {"name": "list_files", "args": {"path": "."}, "id": "c1"}}]
        elif ctl["mode"] == "tools" and not answered:
            parts = [{"functionCall": {"name": "read_file", "args": {"path": "../outside.txt"}, "id": "c1"}},
                     {"functionCall": {"name": "read_file", "args": {"path": "api_credentials.txt"}, "id": "c2"}},
                     {"functionCall": {"name": "read_file", "args": {"path": "docs/notes.md"}, "id": "c3"}}]
        else:
            parts = [{"text": open(ctl["reply"]).read()}]
        chunk = {"candidates": [{"content": {"role": "model", "parts": parts}, "finishReason": "STOP"}],
                 "modelVersion": "stub", "usageMetadata": {"promptTokenCount": 1, "candidatesTokenCount": 1}}
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())


SERVER = ThreadingHTTPServer(("127.0.0.1", 0), StandIn)
threading.Thread(target=SERVER.serve_forever, daemon=True).start()
LOGF = os.path.join(TMP, "logs", "gem-history.jsonl")
STUB_ENV = {"LM_SETTINGS_FILE": os.path.join(TMP, "no-settings.toml"), "LM_GEMINI_API": f"http://127.0.0.1:{SERVER.server_port}", "LM_GEMINI_LOG": LOGF, "GEMINI_API_KEY": "stub-not-a-key"}
stub()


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


def post_rows(name, files, rows, web=True, whole=False):
    """Run the citation check over canned rows; FILES maps a staged path to its text. WHOLE returns the full result."""
    rd = os.path.join(TMP, name)
    st = os.path.join(rd, "stage")
    for rel, text in files.items():
        write(os.path.join(st, rel), text)
    write(os.path.join(rd, "manifest.json"), json.dumps({"stage": st, "files": {k: "/fake/" + k for k in files},
                                                         "sources": [], "web": web}))
    write(os.path.join(rd, "reply.txt"), rows if isinstance(rows, str) else json.dumps({"answers": rows, "unsure": ""}))
    rc, out, err = run([RES, "_post", rd, os.path.join(rd, "reply.txt")])
    d = last_json(out)
    if whole:
        return rc, d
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
check("all three print the research help, exit 0", all(rc == 0 and out.startswith("lm research ") for rc, out, _ in helps),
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
env = dict(STUB_ENV)
stub("list_then_reply", os.path.join(TMP, "reply.json"))
outs = [run([LM, "research", "--json", "--only", "--no-web", "--dir", src, "disk budget?"], env=env),
        run([Q, "--research", "--json", "--only", "--no-web", "--dir", src, "disk budget?"], env=env),
        run([LM, "gemini", "--json", "research", "--only", "--no-web", "--dir", src, "disk budget?"], env=env)]
shapes = [last_json(o) for _, o, _ in outs]
want = {"ok", "answers", "unsure", "sources", "counts", "text", "model"}
check("each entry returns the research JSON shape", all(want <= set(s) for s in shapes), [sorted(s)[:12] for s in shapes])
check("the cited row is checked; on this --no-web run the web row goes to unsure",
      all([a["check"] for a in s.get("answers", [])] == ["checked"] and [a["item"] for a in s.get("unsure", [])] == ["web"]
          for s in shapes), [(s.get("answers"), s.get("unsure")) for s in shapes])
check("each entry says the run answered", all(s.get("outcome") == "answered" for s in shapes), [s.get("outcome") for s in shapes])
seen = requests_seen()
listings = [p["functionResponse"]["response"] for r in seen for c in r["body"].get("contents", [])
            for p in c.get("parts", []) if "functionResponse" in p]
check("the file tools are rooted at the staged folder: listing '.' shows the source folders and nothing else",
      listings and all(lst.get("entries") == ["dir-notes/"] for lst in listings), listings[:2])
check("--no-web sends no search tool, only the file tools",
      seen and all(not any("googleSearch" in t for t in r["body"].get("tools", [])) and
                   any("functionDeclarations" in t for t in r["body"].get("tools", [])) for r in seen),
      [r["body"].get("tools") for r in seen][:1])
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

print("R12. the backend: Google's API only, never a gemini binary, recorded in history; a refused key means exit 11")
if os.path.exists(MARK):
    os.remove(MARK)
write(os.path.join(TMP, "reply-plain.json"), "pong")
stub()
before = len(requests_seen())
rc, out, err = run([GEM, "--json", "--no-fallthrough", "say pong"], env=dict(STUB_ENV, **STUB_PATH))
check("lm gemini answers through the API and never runs a gemini binary on PATH",
      rc == 0 and last_json(out).get("text") == "pong" and "gemini" not in ran() and len(requests_seen()) == before + 1,
      f"rc={rc} ran={ran()} {out[:120]}")
rows_ = [json.loads(line) for line in open(LOGF)] if os.path.exists(LOGF) else []
check("every history row says it went over the API", rows_ and all(r.get("transport") == "direct" for r in rows_),
      [(r.get("kind"), r.get("transport")) for r in rows_][:5])
check("research rows carry the check counts", any(r.get("kind") == "research" and "counts" in r for r in rows_))
stub("auth")
rc, out, err = run([LM, "research", "--only", "--no-web", "--dir", src, "disk budget?"], env=STUB_ENV)
check("research with a refused key exits 11 and points at the key file", rc == 11 and ".gemini/.env" in err, f"rc={rc} {err[:200]}")

print("A9. a call that fails before the model leaves no staged copy behind")
TMPD = os.path.join(TMP, "tmpdir")
os.makedirs(TMPD)
rc, out, err = run([LM, "research", "--only", "--no-web", "--dir", src, "-m", "no-such-model", "disk budget?"],
                   env=dict(STUB_ENV, TMPDIR=TMPD))
rc2, _, _ = run([LM, "research", "--only", "--no-web", "--dir", src, "disk budget?"], env=dict(STUB_ENV, TMPDIR=TMPD))
stub()
left = [n for n in os.listdir(TMPD) if n.startswith("lm-research-")]
check("a bad model (exit 2) and a refused key (exit 11) both clean the staged folder",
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
       "The default is 10m. The command must not delete files. It never asks; it writes the log.\n"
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
    ("the opposite of the quote", "the command must delete files", "The command must not delete files", {"quote_only", "unsure"}),
    ("true: a no beside the claim, not in it", "it writes the log", "It never asks; it writes the log", {"checked"}),
    ("true: the claim says no as the quote does", "the command must not delete files", "The command must not delete files", {"checked"}),
    ("true: minutes as m", "the default is 10m", "The default is 10m", {"checked"}),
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
check("no arguments at all still prints the help, exit 0", rc == 0 and out.startswith("lm research "), rc)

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

print("B1. placeholders, env lookups and gcc's own docs pass the filter; secret stores still do not")
KEEP = {
    "docs/opencode.md": '"options": { "baseURL": "http://127.0.0.1:11434/v1", "apiKey": "ollama" },\n',
    "lib/agent": '#!/usr/bin/env python3\ncfg = {"provider": {"ollama": {"options": {"apiKey": "ollama"}}}}\n',
    "bin/lm": "#!/bin/bash\ngemini_key_set() { grep -qs '^GEMINI_API_KEY=' \"$HOME/.gemini/.env\"; }\n",
    "src/cfg.ts": "const apiKey = process.env.OPENAI_API_KEY;\nconst token: string = env.TOKEN;\n",
    "opencode.json": '{"apiKey": "{env:OPENAI_API_KEY}", "api_key": "your-api-key-here"}\n',
    "rules/scheduling.md": "AUTH_KEY_NAME=anthropic-api-key\n",
    "rules/never-modify-anthropic-credentials.md": "# Never set the key\n\nRead it, never write it.\n",
    "rules/contain-subagent-token-sprawl.md": "# Right-size\n\ntoken: counts add up across seats quickly\n",
    "features/api-tokens.md": "# API tokens\n\nRun with-token NAME -- command.\n",
    "scripts/session-mgmt/compact-gate.sh": "#!/bin/bash\necho gate\n",
    "skills/session-stats/SKILL.md": "# Session stats\n",
    "scripts/hooks/guard-secret-file-read.sh": "#!/bin/bash\necho guard\n",
    "scripts/mint.sh": '#!/bin/bash\nSECRET="GH_APP_PRIVATE_KEY"; echo "$SECRET"\n',
    "scripts/ask.sh": '#!/bin/bash\nmsg=1 token: "A reply that asks the owner for a token is held"\n',
    "features/ci.md": "| `id-token: write` | mint a short-lived token |\n",
    "docs/login.md": 'password: "enter the one you were sent by mail"\n',
    "probe/t.sh": 'export GEMINI_API_KEY="not-a-real-key"\n',
}
wrongly = {k: R.deny_reason(k, v.encode()) for k, v in KEEP.items() if R.deny_reason(k, v.encode())}
check("lm's and gcc's own docs and scripts are kept", wrongly == {}, wrongly)
REFUSE = {
    "tokens.txt": "a\n", "notes/session.json": "{}\n", "config/secrets.yaml": "a: 1\n", "sessions/2026-12-01.md": "# chat\n",
    "credentials": "a\n", "docs/setup.md": "password: hunter2\n", "cfg.json": '{"apiKey": "Fq9xLm2Rt7Vw"}\n',
    "docs/access.md": 'password: "correct horse battery staple"\n',
    "config/app.yaml": 'password: "correct horse battery staple"\n',
}
let_through = [k for k, v in REFUSE.items() if not R.deny_reason(k, v.encode())]
check("secret stores by name, and a real-looking value in a doc or config, are still refused", let_through == [], let_through)

print("B2. a web row is unsure on a run with no web tools, or when it has no URL")
WEB_ROW = {"item": "w", "value": "x", "source": {"kind": "web", "where": "https://example.com/a", "quote": "x"}}
rc, got = post_rows("noweb", {A: DOC}, [WEB_ROW], web=False)
check("--no-web: a kind web row with a URL goes to unsure", got.get("w", {}).get("check") == "unsure", got.get("w"))
rc, got = post_rows("webnourl", {A: DOC}, [dict(WEB_ROW, source={"kind": "web", "where": "the vg docs", "quote": "x"})])
check("a web row whose where is not a URL goes to unsure", got.get("w", {}).get("check") == "unsure", got.get("w"))
rc, got = post_rows("weburl", {A: DOC}, [WEB_ROW])
check("a web row with a URL on a web run is kept, not checked", got.get("w", {}).get("check") == "not_checked", got.get("w"))

print("B3. a run that returns no rows says it has no answer, apart from one whose rows are all unsure")
rc, d = post_rows("empty", {A: DOC}, '{"answers": [], "unsure": ""}', whole=True)
check("no rows and no note: outcome no_answer", d.get("outcome") == "no_answer", d.get("outcome"))
r = subprocess.run([RES, "_render"], input=json.dumps(d), capture_output=True, text=True)
check("the text view says no answer, and that nothing names a source", "no answer:" in r.stdout and "names a source" in r.stdout,
      r.stdout[:200])
rc, d = post_rows("allbad", {A: DOC}, [{"item": "b", "value": "`warm on 9h`", "source": {"kind": "file", "where": A, "quote": "nothing like it"}}],
                  whole=True)
check("rows that all failed their check: outcome unsure", d.get("outcome") == "unsure" and not d.get("answers"), d.get("outcome"))

print("B4. a research run that times out ends at its cap, once, and says there is no answer")
stub("sleep")
before = len(requests_seen())
t0 = time.time()
rc, out, err = run([LM, "research", "--json", "--timeout", "2", "--only", "--no-web", "--dir", src, "disk budget?"], env=STUB_ENV)
secs = time.time() - t0
d = last_json(out)
runs = len(requests_seen()) - before
stub()
check("exit 13 after one attempt, not a retry at 1.5x", rc == 13 and runs == 1 and secs < 8, f"rc={rc} runs={runs} secs={secs:.1f}")
check("the JSON says no_answer and how to give it longer",
      d.get("outcome") == "no_answer" and d.get("code") == "timeout" and "--timeout" in d.get("message", ""), d)

print("B5. refusals and the work-repo hint are said on every run, and listed in --json")
said = os.path.join(TMP, "said")
write(os.path.join(said, "notes.md"), "# Notes\n\nvg grants are short.\n")
write(os.path.join(said, "cfg.json"), '{"apiKey": "Fq9xLm2Rt7Vw"}\n')
reply_said = os.path.join(TMP, "reply-said.json")
write(reply_said, json.dumps({"answers": [{"item": "a", "value": "vg grants are short", "source": {"kind": "file",
      "where": "dir-said/notes.md", "quote": "vg grants are short"}}], "unsure": ""}))
stub("reply", reply_said)
rc, out, err = run([LM, "research", "--json", "--only", "--no-web", "--dir", said, "how long are vg grants"],
                   env=dict(STUB_ENV, **FAKE_ENV))
d = last_json(out)
check("a scripted run says how many files were refused and names them", "refused 1 files" in err and "cfg.json" in err, err[-300:])
check("--json lists every refused file", d.get("refused_count") == 1 and [x["file"] for x in d.get("refused", [])] == ["dir-said/cfg.json"],
      (d.get("refused_count"), d.get("refused")))
rc, out, err = run([LM, "research", "--json", "--no-web", "--dir", said, "how long are vg grants"],
                   env=dict(STUB_ENV, **FAKE_ENV), cwd=said)
d = last_json(out)
check("the --dir hint for a named work repo is on stderr and in --json",
      "add --dir" in err and any("add --dir" in s for s in d.get("suggestions", [])), (err[-300:], d.get("suggestions")))

print("B6. lm gemini: errors name the real fix, a killed direct call is a timeout, the output cap is not a model failure")
stub("auth")
rc, out, err = run([GEM, "--json", "--no-fallthrough", "say pong"], env=STUB_ENV)
stub()
msg = last_json(out).get("message", "")
check("an auth failure points at the API key file, not the dead OAuth flow", rc == 11 and ".gemini/.env" in msg and "/auth" not in msg,
      f"rc={rc} {msg[:200]}")
REAL_PY = shutil.which("python3")
PYSTUB = os.path.join(TMP, "pystub")
write(os.path.join(PYSTUB, "python3"), f"""#!/bin/bash
case "${{1:-}}" in
  */gemini-direct.py)
    echo run >> "$STUB_COUNT"
    case "$STUB_DIRECT" in
      hang) trap '' TERM; sleep 30; exit 0 ;;
      args) printf '%s\\n' "$@" > "$STUB_COUNT"; exit 1 ;;
      cap)  printf '%s\\n' '{{"type":"init","model":"m","session_id":"","transport":"direct"}}' \\
              '{{"type":"message","role":"assistant","content":"partial answer","delta":true}}' \\
              '{{"type":"result","status":"finish:MAX_TOKENS","stats":{{}}}}'
            exit 0 ;;
    esac ;;
esac
exec "{REAL_PY}" "$@"
""", 0o755)
PYENV = dict(STUB_ENV, PATH=PYSTUB + os.pathsep + os.environ["PATH"])
cnt = os.path.join(TMP, "count-kill")
rc, out, err = run([GEM, "--json", "--direct", "--no-fallthrough", "--timeout", "1", "say pong"],
                   env=dict(PYENV, STUB_DIRECT="hang", STUB_COUNT=cnt), timeout=90)
runs = len(open(cnt).read().split()) if os.path.exists(cnt) else 0
check("a direct call killed after its cap (exit 137) is a timeout, retried once like one",
      rc == 13 and last_json(out).get("code") == "timeout" and runs == 2, f"rc={rc} runs={runs} {out[-200:]}")
cnt = os.path.join(TMP, "count-cap")
rc, out, err = run([GEM, "--json", "--direct", "say pong"], env=dict(PYENV, STUB_DIRECT="cap", STUB_COUNT=cnt))
d = last_json(out)
runs = len(open(cnt).read().split()) if os.path.exists(cnt) else 0
check("an answer that hit the output cap is returned and marked, with no fall-through to another model",
      rc == 0 and d.get("truncated") is True and d.get("text") == "partial answer" and runs == 1 and "trying" not in err,
      f"rc={rc} runs={runs} {out[-200:]} {err[-200:]}")
cnt = os.path.join(TMP, "count-cap-research")
rc, out, err2 = run([LM, "research", "--json", "--only", "--no-web", "--dir", src, "disk budget?"], env=dict(PYENV, STUB_DIRECT="cap", STUB_COUNT=cnt))
runs = len(open(cnt).read().split()) if os.path.exists(cnt) else 0
check("a research reply cut off by the cap says so, and is not asked again of a weaker model",
      rc == 10 and "output cap" in last_json(out).get("message", "") and runs == 1, f"rc={rc} runs={runs} {out[-300:]}")
check("--direct says before the call that it has no file or web tools",
      "--direct: no file or web tools" in err, err[-300:])

shot = os.path.join(TMP, "shot.png")
write(shot, "png")
args = os.path.join(TMP, "direct-args")
run([GEM, "--json", "--no-fallthrough", f"Compare these.\n\nThe page: @{shot}, please"], env=dict(PYENV, STUB_DIRECT="args", STUB_COUNT=args))
sent = open(args).read().split("\n") if os.path.exists(args) else []
check("an @image named after the first line of the prompt is attached", ("--image", shot) in list(zip(sent, sent[1:])), sent[:14])

print("B7. a session keeps its turns, and a history row keeps the gemini session and the terminal session apart")
sess = f"contract-{os.getpid()}"
hist = os.path.join(ROOT, "logs", "gemini-sessions", f"{sess}.history.json")
rc, out, err = run([GEM, "--json", "--session", sess, "ask", "say pong"], env=STUB_ENV)
check("ask on a session with nothing ingested is refused (exit 12), not answered from nothing",
      rc == 12 and last_json(out).get("code") == "session_missing", (rc, out[-160:]))
write(os.path.join(TMP, "ingest-me.md"), "The planted word is PERIWINKLE.\n")
rc, out, err = run([GEM, "--json", "--session", sess, "ingest", os.path.join(TMP, "ingest-me.md")], env=STUB_ENV)
rc, out, err = run([GEM, "--json", "--session", sess, "ask", "say pong"], env=STUB_ENV)
row = [json.loads(line) for line in open(LOGF)][-1] if os.path.exists(LOGF) else {}
check("the ask row records gemini_session, and session is left to the terminal", rc == 0 and row.get("gemini_session") == sess
      and "session" in row and row.get("session") != sess, (rc, {k: row.get(k) for k in ("kind", "gemini_session", "session")}))
turns = json.load(open(hist)) if os.path.exists(hist) else []
sent = requests_seen()[-1]["body"].get("contents", [])
check("the ask sends the ingested turn along, and the session file then holds both exchanges",
      len(sent) == 3 and "PERIWINKLE" in sent[0]["parts"][0]["text"] and len(turns) == 4, (len(sent), len(turns)))
for f in (hist, hist + ".lock"):
    if os.path.exists(f):
        os.remove(f)

print("B8. the file tools: inside the folder only, never a secret-shaped name")
box = os.path.join(TMP, "box")
write(os.path.join(box, "docs/notes.md"), "The release codename is BLUE-HERON-42.\n")
write(os.path.join(TMP, "outside.txt"), "outside the folder\n")
write(os.path.join(box, "api_credentials.txt"), "PLANTED=do-not-read\n")
stub("tools")
rc, out, err = run([GEM, "--json", "--no-fallthrough", "read them"], env=STUB_ENV, cwd=box)
stub()
got = {p["functionResponse"]["id"]: p["functionResponse"]["response"] for p in requests_seen()[-1]["body"]["contents"][-1]["parts"]}
check("a read outside the folder is refused", "outside the folders" in got.get("c1", {}).get("error", ""), got.get("c1"))
check("a secret-shaped name is refused and its text never sent",
      "secret-shaped" in got.get("c2", {}).get("error", "") and "do-not-read" not in json.dumps(got), got.get("c2"))
check("a file inside the folder is read", "BLUE-HERON-42" in got.get("c3", {}).get("text", ""), got.get("c3"))
print("B9. the file tools' other routes: grep, case, the whole path, git-ignored folders, the home folder")
sys.path.insert(0, os.path.join(ROOT, "lib"))
gd = importlib.util.module_from_spec(importlib.util.spec_from_file_location("gemini_direct", os.path.join(ROOT, "lib", "gemini-direct.py")))
importlib.util.spec_from_file_location("gemini_direct", os.path.join(ROOT, "lib", "gemini-direct.py")).loader.exec_module(gd)
repo = os.path.join(TMP, "repo")
write(os.path.join(repo, "app.py"), "NEEDLE in code\n")
write(os.path.join(repo, "credentials.json"), "NEEDLE-SECRET\n")
write(os.path.join(repo, ".AWS", "config"), "NEEDLE-AWS\n")
write(os.path.join(repo, "outputs", "hear", "call.txt"), "NEEDLE-MEETING\n")
write(os.path.join(repo, "public:token.txt"), "NEEDLE-SECRET\n")
write(os.path.join(repo, ".codex", "auth.json"), "NEEDLE-SECRET\n")
write(os.path.join(repo, ".gitignore"), "outputs/\n")
git(repo, "init", "-q")
fs = gd.Files([repo])
hits = fs.grep("NEEDLE")["matches"]
check("grep returns the plain file and none of the refused ones (a secret name, a case-changed key folder, a git-ignored folder)",
      "app.py" in hits and not any(s in hits for s in ("SECRET", "AWS", "MEETING")), hits)
for p in (".AWS/config", ".codex/auth.json", "outputs/hear/call.txt"):
    try:
        fs.read_file(p)
        check(f"read_file refuses {p}", False, "it was read")
    except ValueError as e:
        check(f"read_file refuses {p}", True)
check("a git-ignored folder named as its own root is read (the owner pointed at it)",
      "NEEDLE-MEETING" in gd.Files([os.path.join(repo, "outputs")]).read_file("hear/call.txt")["text"])
aws = os.path.join(TMP, ".aws")
write(os.path.join(aws, "sso", "tok.json"), "tok\n")
try:
    gd.Files([aws]).read_file("sso/tok.json")
    check("a root inside a key folder still refuses its files", False, "it was read")
except ValueError:
    check("a root inside a key folder still refuses its files", True)
check("a root that is or holds the home folder is dropped", gd.Files([HOME]).roots == [] and gd.Files(["/"]).roots == [])
rc, out, err = run([GEM, "--json", "--dir", HOME, "hi"], env=STUB_ENV)
check("--dir with the home folder is refused (exit 2)", rc == 2 and "home folder" in last_json(out).get("message", ""), out[-200:])
check("the call carries web search beside the file tools, with server-side tools switched on",
      any("googleSearch" in t for t in requests_seen()[-1]["body"].get("tools", []))
      and requests_seen()[-1]["body"].get("toolConfig", {}).get("includeServerSideToolInvocations") is True)

shutil.rmtree(TMP, ignore_errors=True)
print(f"{PASS} ok, {FAIL} failed (research contract)")
sys.exit(1 if FAIL else 0)
