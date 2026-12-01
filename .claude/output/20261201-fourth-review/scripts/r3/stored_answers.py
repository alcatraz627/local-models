"""List every stored reply's scored answer and verdict for the given cases, per model and lane."""
import json, sys, pathlib
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a47d6c545a63f2813/probe/vision")
cases = set(sys.argv[1].split(","))
for f in sorted((WT / "results").glob("*.jsonl")):
    for line in f.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("case") not in cases:
            continue
        for lane, l in (r.get("lanes") or {"main": r}).items():
            sc = l.get("score") or {}
            print(f"{f.stem[:28]:28s} {r['case']} s{r['seed']} {lane:6s} {sc.get('status','?'):11s} ans={str(sc.get('answer',''))[:70]!r} flags={[k for k,v in (sc.get('flags') or {}).items() if v]}")
