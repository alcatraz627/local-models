"""Score every real E/R/M render under probe/runs/imagegen with the worktree's current checks (vision reads off).

Prints the status, any measured check that did not pass, and the margins of the new rules
(recolour shading correlation and spill, removal colour gap, night shift / lit share / patches).
"""
import pathlib, sys, json
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a47d6c545a63f2813/probe/imagegen")
sys.path.insert(0, str(WT))
import checks, run as harness

RD = pathlib.Path("/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad/rd")
RD.mkdir(parents=True, exist_ok=True)
spec = harness.load_spec()
root = pathlib.Path("/Users/alcatraz627/Code/local-models/probe/runs/imagegen")
seen = set()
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
    margins = {}
    for r in res:
        d = r.get("detail") or {}
        for k in ("shading_follows_source", "new_colour_off_object", "colour_gap", "detail_vs_surround", "shift_px", "lit_pct", "lit_patches", "beyond_one_curve_pct", "outside_changed_pct", "outside_mean_shift"):
            if k in d:
                margins[k] = d[k]
    print(f"{str(img.relative_to(root)):62s} {st:13s} {json.dumps(margins)}", ("BAD " + json.dumps(bad)[:300]) if bad else "")
