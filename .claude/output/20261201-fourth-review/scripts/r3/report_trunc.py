"""report.py against a scratch copy of results/: an empty file, a truncated last line, and a line that parses but is not a row."""
import json, pathlib, shutil, sys, time
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a47d6c545a63f2813/probe/vision")
sys.path.insert(0, str(WT))
import report
from common import load_cases

SCR = pathlib.Path(f"/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad/report-trunc-{int(time.time())}")
(SCR / "results").mkdir(parents=True)
for p in (WT / "results").glob("*.jsonl"):
    shutil.copy(p, SCR / "results" / p.name)
report.ROOT = SCR
cases = load_cases()


def gemma_u09():
    fresh, stale = report.read_results(cases)
    rows = {(r["case"], r["seed"]): r["score"]["status"] for r in fresh["gemma4:26b"]}
    return rows.get(("U09", 0)), len(fresh["gemma4:26b"]), stale["gemma4:26b"]


print("baseline: gemma4:26b U09 s0 =", gemma_u09())
(SCR / "results" / "empty.jsonl").write_text("")
print("with an empty results file:", gemma_u09())
f = SCR / "results" / "gemma4-26b.jsonl"
last = [json.loads(l) for l in f.read_text().splitlines() if '"case": "U09", "seed": 0' in l][-1]
newer = dict(last)
newer["score"] = dict(last["score"], status="pass")
newer["lanes"] = {}
line = json.dumps(newer)
with f.open("a") as fh:
    fh.write(line[: len(line) // 2] + "\n")
print("with a newer U09 s0 row cut off mid-write (it would have said pass):", gemma_u09())
with f.open("a") as fh:
    fh.write("[]\n")
try:
    print("with a line that parses but is a list:", gemma_u09())
except Exception as exc:
    print("with a line that parses but is a list: CRASH", type(exc).__name__, exc)
