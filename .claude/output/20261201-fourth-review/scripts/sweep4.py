"""Score every distinct real E/R/M render with the worktree's checks; print the new rules' margins.

New rules from 8a9b968: recolour contrast_kept / detail_kept / shading 0.88, removal rows_follow_scene,
night brighter_than_day_pct / lights. Prints min and max of each across all real renders.
"""
import pathlib, sys, json
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a47d6c545a63f2813/probe/imagegen")
sys.path.insert(0, str(WT))
import checks, run as harness

RD = pathlib.Path("/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad/rd4")
RD.mkdir(parents=True, exist_ok=True)
spec = harness.load_spec()
root = pathlib.Path("/Users/alcatraz627/Code/local-models/probe/runs/imagegen")
KEYS = ("shading_follows_source", "contrast_kept", "detail_kept", "new_colour_off_object",
        "colour_gap", "detail_vs_surround", "rows_follow_scene",
        "brighter_than_day_pct", "lights", "lit_pct", "lit_patches", "beyond_one_curve_pct")
seen, span = set(), {}
for img in sorted(root.rglob("*.png")):
    tid = img.name.split("__")[0]
    if tid not in spec["by_id"] or tid[0] not in "ERM":
        continue
    h = img.read_bytes()
    if h in seen:
        continue
    seen.add(h)
    task = spec["by_id"][tid]
    sources = [str(harness.source_file(spec, n, RD)) for n in task["sources"]]
    res = [checks.run(c, str(img), {"sources": sources, "vlm": False, "pair": None}) for c in task["checks"]]
    st = checks.status_of(res)
    bad = [(r["type"], r["detail"]) for r in res if r["level"] == "measured" and r["pass"] is not True]
    m = {}
    for r in res:
        for k in KEYS:
            if k in (r.get("detail") or {}):
                m[k] = r["detail"][k]
                if isinstance(m[k], (int, float)):
                    lo, hi = span.get((tid[:2], k), (m[k], m[k]))
                    span[(tid[:2], k)] = (min(lo, m[k]), max(hi, m[k]))
    print(f"{str(img.relative_to(root)):58s} {st:12s} {json.dumps(m)}", ("BAD " + json.dumps(bad)[:240]) if bad else "")
print("\nspans across distinct real renders:")
for (t, k), (lo, hi) in sorted(span.items()):
    print(f"  {t} {k:24s} {lo} .. {hi}")
