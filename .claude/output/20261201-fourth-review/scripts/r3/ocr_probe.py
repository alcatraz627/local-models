"""Probe the OCR lane's whole-token match against Apple Vision's stored reads.

1. Every stored ocr-find row: verdict, and whether the target sits next to a character the edge class bans.
2. B01: delete Halvorsen's Units value once from the real read; does the row still pass because the same
   number is a whole token in another cell?
3. Trailing punctuation: the real read with a '.' or ',' glued after the target.
"""
import json, re, sys, pathlib
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a47d6c545a63f2813/probe/vision")
sys.path.insert(0, str(WT))
from run import score_ocr_find, OCR_TARGETS, squash

rows = [json.loads(l) for l in (WT / "results" / "apple-vision.jsonl").read_text().splitlines() if l.strip()]
for r in rows:
    lane = (r.get("lanes") or {}).get("ocr")
    if not lane or r["case"] not in OCR_TARGETS:
        continue
    truth = r["truth"]
    v = score_ocr_find(r["case"], lane["text"], truth)
    want = OCR_TARGETS[r["case"]](truth)
    print(f"{r['case']} s{r['seed']} stored={lane['score']['status']:5s} now={v['status']:5s} want={want} {v['why'][:80]}")
    if r["case"] == "B01":
        text = lane["text"]
        val = str(truth["value"])
        toks = re.findall(r"[^\s]+", text)
        hits = [t for t in toks if t == val]
        cut = re.sub(rf"(?m)^{re.escape(val)}$", "", text, count=1)
        print(f"    B01 value {val}: whole-token hits in read = {len(hits)}; Units cell deleted once -> {score_ocr_find('B01', cut, truth)['status']}")
    for glue in (".", ","):
        w = squash(want[0])
        glued = squash(lane["text"]).replace(w, w + glue, 1)
        if glued != squash(lane["text"]):
            print(f"    target followed by {glue!r}: {score_ocr_find(r['case'], glued, truth)['status']}")
