import pathlib, sys, json
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a343f8f6d22a08746/probe/imagegen")
sys.path.insert(0, str(WT))
import checks, run as harness

spec = harness.load_spec()
root = pathlib.Path("/Users/alcatraz627/Code/local-models/probe/runs/imagegen")
for img in sorted(root.rglob("*.png")):
    tid = img.name.split("__")[0]
    if tid not in spec["by_id"] or tid[0] not in "ERM":
        continue
    task = spec["by_id"][tid]
    sources = [str(harness.source_file(spec, n, pathlib.Path("/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad/rd"))) for n in task["sources"]]
    res = [checks.run(c, str(img), {"sources": sources, "vlm": False, "pair": None}) for c in task["checks"]]
    st = checks.status_of(res)
    bad = [(r["type"], r["detail"]) for r in res if r["level"] == "measured" and r["pass"] is not True]
    print(f"{str(img.relative_to(root)):70s} {st:13s}", json.dumps(bad)[:400] if bad else "")
