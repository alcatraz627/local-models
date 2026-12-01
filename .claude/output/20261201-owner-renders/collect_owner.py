"""Gather every render waiting on the owner, one entry per distinct picture, with every command it settles.

Writes items.json beside this script, a thumbnail per picture into the decision page folder, and a
contact sheet of the pictures no agent has described yet.
"""
import hashlib
import json
import pathlib
import sys

from PIL import Image, ImageDraw

REPO = pathlib.Path("/Users/alcatraz627/Code/local-models")
PAGE = pathlib.Path("/Users/alcatraz627/.claude/assets/decision-pages/owner-renders-1201")
HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(REPO / "probe/imagegen"))
import run as harness  # noqa: E402


def sha(p):
    return hashlib.sha1(pathlib.Path(p).read_bytes()).hexdigest()


items = {}


def item_for(img):
    h = sha(img)
    return items.setdefault(h, {"sha": h, "image": str(img), "uses": []})


labels = json.loads((REPO / "probe/vision/labels.json").read_text())
for row in labels["rows"]:
    img = REPO / row["image"]
    item_for(img)["uses"].append({"kind": "label", "case": row["case"], "image_rel": row["image"], "question": row["question"],
                                  "agent": row.get("agent_note") or ""})
for run_name in ("people-pets", "round2", "baseline1"):
    run_dir = REPO / "probe/runs/imagegen" / run_name
    rows = harness.read_rows(run_dir)
    views = harness.agent_views(run_dir, rows)
    for key, row in sorted(rows.items()):
        if row.get("status") != "needs-human" or not row.get("image"):
            continue
        ask = next((c["detail"].get("ask", "") for c in row["checks"] if c["level"] == "human"), "")
        item_for(row["image"])["uses"].append({"kind": "verdict", "run": run_name, "key": key, "task": row["task"],
                                               "question": ask, "agent": views.get(key, "")})
out = sorted(items.values(), key=lambda it: it["uses"][0].get("task") or it["uses"][0].get("case"))
for i, it in enumerate(out, 1):
    it["n"] = i
    im = Image.open(it["image"]).convert("RGB")
    im.thumbnail((900, 900))
    name = f"r{i:02d}.jpg"
    im.save(PAGE / name, quality=85)
    it["thumb"] = name
(HERE / "items.json").write_text(json.dumps(out, indent=1))
blind = [it for it in out if not any(u["agent"] for u in it["uses"])]
W = 420
sheet = Image.new("RGB", (4 * W, ((len(blind) + 3) // 4) * (W + 24)), "white")
d = ImageDraw.Draw(sheet)
for j, it in enumerate(blind):
    im = Image.open(it["image"]).convert("RGB")
    im.thumbnail((W, W))
    x, y = (j % 4) * W, (j // 4) * (W + 24)
    sheet.paste(im, (x, y + 24))
    u = it["uses"][0]
    d.text((x + 4, y + 4), f"r{it['n']:02d} {u.get('key') or u.get('case')}", fill="black")
sheet.save(HERE / "blind-sheet.jpg", quality=80)
print(len(out), "distinct pictures;", sum(len(it["uses"]) for it in out), "commands;", len(blind), "with no agent view")
for it in out:
    print(f"r{it['n']:02d}", "; ".join(f"{u['kind']}:{u.get('key') or u['image_rel'].split('/')[-1]}" for u in it["uses"]))
