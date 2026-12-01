"""Print Apple Vision's stored read for each failing OCR-lane row, to tell a misread from a matcher misfire."""
import json, pathlib
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a47d6c545a63f2813/probe/vision")
for l in (WT / "results" / "apple-vision.jsonl").read_text().splitlines():
    if not l.strip():
        continue
    r = json.loads(l)
    lane = (r.get("lanes") or {}).get("ocr")
    if lane and lane["score"]["status"] == "fail" and r["case"] in ("T01", "T02", "T05", "U07"):
        print(f"== {r['case']} s{r['seed']} truth={r['truth']}")
        print(repr(lane["text"][:400]))
