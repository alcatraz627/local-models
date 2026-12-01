"""Mutate a fixture's truth (equivalent to the image being drawn wrong for it) and see whether each proof notices."""
import json, shutil, sys, pathlib, copy
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/probe/vision")
sys.path.insert(0, str(WT))
from proofs import prove
FX = pathlib.Path("/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad/fx")
TMP = FX.parent / "fxmut"


def muts(cid, t):
    out = []
    if cid == "C01":
        out += [("count+1", {**t, "count": t["count"] + 1}), ("count-1", {**t, "count": t["count"] - 1})]
    if cid == "C03":
        other = [c for c in ("red", "green", "blue") if c != t["color"]][0]
        out += [("count+1 same total", {**t, "count": t["count"] + 1}), ("colour swapped", {**t, "color": other})]
    if cid == "T01":
        s = t["text"]
        out += [("truth missing last char", {"text": s[:-1]}), ("truth missing first block", {"text": s.split("-", 1)[1]}),
                ("truth missing last block", {"text": s.rsplit("-", 1)[0]}),
                ("one char changed", {"text": s[:-1] + ("0" if s[-1] != "0" else "1")})]
    if cid == "T03":
        tk = t["tokens"]
        out += [("last token missing", {**t, "tokens": tk[:-1]}), ("first token missing", {**t, "tokens": tk[1:]}),
                ("two tokens swapped", {**t, "tokens": [tk[1], tk[0]] + tk[2:]}),
                ("middle token missing", {**t, "tokens": tk[:4] + tk[5:]}),
                ("last token truncated", {**t, "tokens": tk[:-1] + [tk[-1][:-1]]})]
    if cid == "B01":
        out += [("value = neighbour", {**t, "value": t["neighbor_values"][0]}), ("value+1", {**t, "value": t["value"] + 1})]
    if cid == "G01":
        out += [("value+1", {**t, "value": t["value"] + 1}), ("value+2", {**t, "value": t["value"] + 2}),
                ("value-2", {**t, "value": t["value"] - 2}),
                ("label Wed", {**t, "label": "Wed"}), ("value of Wed", {**t, "value": t["values"][2]})]
    if cid == "U01":
        out += [("one checked dropped", {**t, "checked": t["checked"][:1]})]
    if cid == "U04":
        out += [("on/off swapped", {**t, "on": t["off"], "off": t["on"]}), ("one on dropped", {**t, "on": t["on"][:1]})]
    if cid == "U02":
        out += [("other label", {**t, "disabled": "Save" if t["disabled"] != "Save" else "Export"})]
    if cid == "U03":
        out += [("other tab", {**t, "selected": "Settings" if t["selected"] != "Settings" else "Logs"})]
    return out


for case in sorted(FX.iterdir()):
    cid = case.name
    for sd in sorted(case.iterdir()):
        t = json.loads((sd / "truth.json").read_text())
        base = prove(cid, sd)
        if not base["ok"]:
            print(f"BASE-FAIL {cid} {sd.name} {base}")
        for name, mt in muts(cid, t):
            dst = TMP / cid / sd.name / name.replace(" ", "_").replace("/", "-")
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(sd, dst)
            (dst / "truth.json").write_text(json.dumps(mt))
            got = prove(cid, dst)
            flag = "HOLE " if got["ok"] else "held "
            print(f"{flag}{cid} {sd.name} {name:28s} {got['why'][:150]}")
