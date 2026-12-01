"""Find stored passes whose scored answer looks like the prompt's template echoed back (contains ' or ' / '<')."""
import json, re, pathlib
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a47d6c545a63f2813/probe/vision")
for f in sorted((WT / "results").glob("*.jsonl")):
    for line in f.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        for lane, l in (r.get("lanes") or {"main": r}).items():
            sc = l.get("score") or {}
            ans = str(sc.get("answer", ""))
            if sc.get("status") == "pass" and (re.search(r"\bor\b", ans, re.I) or "<" in ans):
                print(f"{f.stem[:28]:28s} {r['case']} s{r['seed']} {lane:6s} ans={ans[:90]!r}")
