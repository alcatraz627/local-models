"""Run rescore.rescore_lane over every stored lane in memory (writes nothing) and list any verdict that would change."""
import json, pathlib, sys
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a47d6c545a63f2813/probe/vision")
sys.path.insert(0, str(WT))
from rescore import rescore_lane
n = changed = 0
for path in sorted((WT / "results").glob("*.jsonl")):
    for line in path.read_text().splitlines():
        row = json.loads(line)
        for name, lane in (row.get("lanes") or {}).items():
            if lane.get("see_exit_code") not in (0, None):
                continue
            n += 1
            new = rescore_lane(row["case"], name, lane, row["truth"])
            old = (lane.get("score") or {}).get("status")
            if new["status"] != old:
                changed += 1
                print(f"{path.stem} {row['case']} s{row['seed']} {name}: {old} -> {new['status']} ({new['why'][:60]})")
print(f"{changed} of {n} lane verdicts would change")
