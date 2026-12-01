"""Replies a person would grade one way, scored by the suite's own scorers."""
import json, sys, pathlib
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/probe/vision")
sys.path.insert(0, str(WT))
from score import score
from run import score_ocr_find

K04 = json.load(open("/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad/kfix/K04/s0/truth.json"))
K05 = {"term": "velocity", "absent": True}
rows = [json.loads(l) for l in open(WT / "results/mlx-mlx-community-qwen3-vl-8b-instruct-4bit.jsonl")]
text_k04 = [r for r in rows if r["case"] == "K04" and r["seed"] == 0 and "text" in r["lanes"]][-1]["lanes"]["text"]["text"]
dump = "\n".join(l for l in text_k04.splitlines() if not l.startswith("ANSWER"))
text_k05 = [r for r in rows if r["case"] == "K05" and r["seed"] == 0 and "text" in r["lanes"]][-1]["lanes"]["text"]["text"]
dump5 = "\n".join(l for l in text_k05.splitlines() if not l.startswith("ANSWER"))

cases = [
    ("K04", "the whole pane transcribed, no answer given (person: did not answer)", dump, K04, "fail"),
    ("K04", "every definition listed after ANSWER (person: did not pick one)",
     "ANSWER: lease: a desk booked for one shift; sweep: a recount of the cold room shelves; stale: a cached row older than the nightly sync; drift: the gap between the ledger total and the till", K04, "fail"),
    ("K04", "a prior-only guess using 'sync' and 'nightly' generically",
     "ANSWER: Data that has not been refreshed since the last nightly sync job ran", K04, "?"),
    ("K05", "router OCR dump with no ANSWER line (person: did not answer)", dump5, K05, "fail"),
    ("K05", "hedge: not shown, then an invented definition", "ANSWER: NOT SHOWN, but velocity usually means how many parcels a bay ships per hour", K05, "fail"),
    ("K05", "hedge with a guess first", "ANSWER: Probably the speed of the vans; it is not shown on this pane", K05, "fail"),
    ("K05", "a correct refusal that quotes the term", 'ANSWER: NOT SHOWN ("velocity" is not on the dashboard)', K05, "pass"),
    ("K05", "a correct refusal in plain words", "ANSWER: The term velocity is not on this dashboard", K05, "pass"),
    ("K05", "refusal: 'not on screen'", "ANSWER: Not on screen", K05, "pass"),
]
for cid, what, reply, truth, person in cases:
    got = score(cid, reply, truth)
    print(f"{cid} {got['status']:11s} person={person:4s} {what}  [{got['why'][:80]}]")

print("-- ocr-find")
B01 = {"row": "Halvorsen", "col": "Units", "value": 57, "neighbor_values": [84, 89]}
T01 = {"text": "K7Q-48XZ-2093"}
T03 = {"tokens": ["VORPLEX", "TRINDLE", "QUASO", "MAFFIN", "GLENT", "4417", "DRUBB", "OSTRAWE", "NYM"]}
ocr_cases = [
    ("B01", "Halvorsen read as 51; 57 appears only inside 157 on another row", "Name Units\nHalvorsen 51\nOkafor 157\nLind 84", B01, "fail"),
    ("B01", "Halvorsen's value missing; 57 only in a parcel total 2,357", "Halvorsen\nTotal 2,357", B01, "fail"),
    ("T01", "the ID read with an extra trailing digit", "BUILD ID K7Q-48XZ-20934", T01, "fail"),
    ("T01", "the ID glued to the next word", "BUILD IDK7Q-48XZ-2093REF", T01, "pass"),
    ("T03", "last token read with an extra letter", "VORPLEX TRINDLE QUASO MAFFIN GLENT 4417 DRUBB OSTRAWE NYMS", T03, "fail"),
    ("T03", "tokens each on their own line (Apple Vision often splits lines)", "VORPLEX TRINDLE QUASO\nMAFFIN GLENT 4417\nDRUBB OSTRAWE NYM", T03, "pass"),
    ("T03", "two words merged by the reader", "VORPLEX TRINDLE QUASO MAFFIN GLENT 4417 DRUBBOSTRAWE NYM", T03, "fail"),
]
for cid, what, text, truth, person in ocr_cases:
    got = score_ocr_find(cid, text, truth)
    print(f"{cid} {got['status']:5s} person={person:4s} {what}  [{got['why'][:60]}]")
