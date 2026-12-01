"""What would rescore.py do to the OCR lane rows? Uses its own rescore_lane, writes nothing."""
import json, sys, pathlib
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/probe/vision")
sys.path.insert(0, str(WT))
from rescore import rescore_lane
for line in open(WT / "results/apple-vision.jsonl"):
    r = json.loads(line)
    for name, lane in r["lanes"].items():
        if lane.get("see_exit_code") not in (0, None):
            continue
        new = rescore_lane(r["case"], name, lane, r["truth"])
        if new["status"] != lane["score"]["status"]:
            print(f"{r['case']} s{r['seed']} lane {name}: stored {lane['score']['status']} -> rescore {new['status']} ({new['why'][:70]})")
