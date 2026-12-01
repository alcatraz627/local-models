"""Build the report in memory and check stale rows, floor and pair items against a hand recount."""
import json, sys, pathlib, os
from collections import defaultdict
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a343f8f6d22a08746/probe/vision")
sys.path.insert(0, str(WT))
os.chdir(WT)
import report
from common import load_cases

data = report.build()
qv = "mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit"
print("stale per model:", {m: s["stale_rows"] for m, s in data["model_stats"].items()})
print("K04 cell for", qv, data["matrix"][qv].get("K04"))
print("floor:", data["floor_cases"])

# hand recount: raw latest rows (no freshness), then which differ from fresh
raw, _ = report.read_results(None)
cases = load_cases()
fresh, stale = report.read_results(cases)
for m in raw:
    rk = {(r["case"], r["seed"]) for r in raw[m]}
    fk = {(r["case"], r["seed"]) for r in fresh[m]}
    if rk - fk:
        print(m, "dropped as stale:", sorted(rk - fk)[:12], "..." if len(rk - fk) > 12 else "")

# a superseded fresh row: is there any (model, case, seed) where an earlier line is fresh and the latest line is stale?
stamps = report.current_stamps(cases, {(json.loads(l)["case"], json.loads(l)["seed"]) for p in (WT / "results").glob("*.jsonl") for l in p.read_text().splitlines()})
lost = []
for p in sorted((WT / "results").glob("*.jsonl")):
    seen = defaultdict(list)
    for l in p.read_text().splitlines():
        r = json.loads(l)
        seen[(r.get("model", p.stem), r["case"], r["seed"])].append(r.get("fixture") == stamps.get((r["case"], r["seed"])))
    lost += [(k, v) for k, v in seen.items() if any(v) and not v[-1]]
print("fresh rows hidden by a later stale row:", lost[:10], len(lost))

# pair items: recompute only_a / only_b by hand for the top pairs
items = {m: {(r["case"], r["seed"]): r["score"]["status"] == "pass" for r in rows} for m, rows in fresh.items()}
for pr in data["pairs"][:60]:
    a, b = pr["a"], pr["b"]
    shared = [k for k in items[a] if k in items[b] and k[0] not in data["floor_cases"]]
    oa = sum(items[a][k] and not items[b][k] for k in shared)
    ob = sum(items[b][k] and not items[a][k] for k in shared)
    if (oa, ob, len(shared)) != (pr["only_a"], pr["only_b"], pr["shared"]):
        print("MISMATCH", pr)
# does any floor case actually separate two models on shared seeds?
for cid in data["floor_cases"]:
    vals = {m: [items[m][k] for k in items[m] if k[0] == cid] for m in items}
    vals = {m: v for m, v in vals.items() if v}
    if len({x for v in vals.values() for x in v}) != 1:
        print("FLOOR CASE THAT SEPARATES", cid, vals)
print("pairs with p<0.05:", [(p["a"][-20:], p["b"][-20:], p["only_a"], p["only_b"], round(p["p"], 4)) for p in data["pairs"] if p["p"] < 0.05][:20])
# lanes: are text/ocr lanes leaking into the main matrix or pair items?
print("apple-vision cases in matrix:", sorted(data["matrix"].get("apple-vision", {}))[:30])
