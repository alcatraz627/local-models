"""Write the owner's decision page config from items.json and my drafted reads."""
import json
import pathlib

HERE = pathlib.Path(__file__).parent
PAGE = pathlib.Path("/Users/alcatraz627/.claude/assets/decision-pages/owner-renders-1201")
items = json.loads((HERE / "items.json").read_text())

HANDS = {5: 4, 6: 6, 7: 4, 8: 4, 9: 4, 10: 4, 11: 5, 12: 4, 13: 4, 14: 5, 15: 5, 16: 4}
STYLE = {41: "watercolor", 42: "anime", 43: "photograph", 44: "watercolor", 45: "anime", 46: "photograph"}
VERDICT = {n: ("pass", "dark sky, street lamps lit, same street; windows stay shuttered and dark") for n in range(1, 4)}
VERDICT[4] = ("pass", "darker than the others; two lamps lit, same street; windows dark")
for n in range(17, 25):
    VERDICT[n] = ("pass", "blue teapot on the desk, left of the laptop; it stands where the red mug was, and the mug is gone")
for n in (25, 26, 27, 28):
    VERDICT[n] = ("pass", "agent view: both faces in frame, hands joined correctly")
VERDICT[29] = ("fail", "the left man's face is cut off at the nose by the top edge")
VERDICT[30] = ("fail", "both faces are cut off at the top edge; the handshake itself looks right")
for n, why in ((31, "agent view: same man, now smiling with teeth"), (32, "agent view: same man and pose, navy sweatshirt"),
               (33, "agent view: same dog, on the bench"), (34, "agent view: the same dog and ginger cat, side by side on grass")):
    VERDICT[n] = ("pass", why)
for n in (35, 36):
    VERDICT[n] = ("pass", "a red hot air balloon with its basket, in the sky")
for n in (37, 38):
    VERDICT[n] = ("pass", "the round sign is now a small bright red disc; nothing else looks changed")
for n in (39, 40):
    VERDICT[n] = ("pass", "a small framed picture on the wall, top-left")

GROUPS = {"E4": "Night", "P1": "Hands", "M1": "Teapot", "M2": "Teapot", "P2": "People", "PE1": "Person and pet edits",
          "PE2": "Person and pet edits", "PT1": "Person and pet edits", "PT2": "Person and pet edits", "R2": "Marked areas",
          "R3": "Marked areas", "R4": "Marked areas", "ST1": "Style", "ST2": "Style", "ST3": "Style"}
PY = ".venv/bin/python"
sections = []
for it in items:
    n = it["n"]
    u0 = it["uses"][0]
    task = u0.get("task") or ("P1" if u0.get("case") == "HF1n" else "ST" + str((n - 41) % 3 + 1))
    lines, answer = [], []
    for u in it["uses"]:
        if u["kind"] == "label":
            truth = HANDS.get(n) if u["case"] == "HF1n" else STYLE[n]
            answer.append(f"label {truth}")
            lines.append(f"{PY} probe/vision/photo_tier.py label {u['image_rel']} {truth} --by owner")
        else:
            if task == "P1":
                v, why = ("pass" if HANDS[n] == 5 else "fail"), f"{HANDS[n]} digits"
            elif task.startswith("ST"):
                v, why = "pass", f"reads as {STYLE[n]}"
            else:
                v, why = VERDICT[n]
            answer.append(f"{u['key']} {v}")
            lines.append(f"{PY} probe/imagegen/run.py verdict {u['run']} {u['key']} {v} \"{why}\" --by owner")
    question = next((u["question"] for u in it["uses"] if u["kind"] == "verdict"), u0["question"])
    note = next((u["agent"] for u in it["uses"] if u["agent"]), "")
    if task == "P1":
        read = f"I count {HANDS[n]} digits." + (f" Earlier note: {note}" if note else "")
    elif task.startswith("ST"):
        read = f"It reads as {STYLE[n]}."
    else:
        read = VERDICT[n][1][0].upper() + VERDICT[n][1][1:] + "."
    where = ", ".join(sorted({u.get("run", "photo tier") for u in it["uses"]}))
    sections.append({"id": f"r{n:02d}", "group": GROUPS.get(task[:3] if task.startswith("PE") or task.startswith("PT") else task, GROUPS.get(task, "Style")),
                     "title": f"{task}: {question}", "read": read, "images": [it["thumb"]],
                     "slots": {"MY ANSWER": "; ".join(answer), "WHERE": where,
                               **({"COMMAND": lines[0]} if len(lines) == 1 else {f"COMMAND {i}": c for i, c in enumerate(lines, 1)})}})

config = {
    "title": "Renders waiting on you",
    "storageKey": "owner-renders-1201",
    "copyHeader": "owner renders 2026-12-01",
    "intro": ("Everything is pre-answered; untouched = agreed. Each card is one picture and every command it settles. "
              "For a finger count or style word I got wrong, mark it DISAGREE and type the right answer in its note "
              "(press n). Your answers become owner labels and verdicts; mine never count on their own."),
    "origin": {"session": "local-models-bf198584", "project": "~/Code/local-models",
               "topic": "photo-tier labels and image-eval verdicts", "created": "2026-12-01"},
    "groups": {
        "Hands": {"context": "Count every digit, thumb included. A hand is right only with 5 digits and sound joints. These gate whether a vision read may score hands.", "color": "#e07a5f"},
        "Style": {"context": "One word: photograph, watercolor, anime or render. These gate whether a vision read may score style.", "color": "#81b29a"},
        "People": {"context": "Both faces fully in frame and correct, and the joined hands right.", "color": "#3d85c6"},
        "Person and pet edits": {"context": "The same person or animal as the source photo, with only the asked change.", "color": "#9a6fb0"},
        "Night": {"context": "Dark sky, lights where lights belong, the same street.", "color": "#f2cc8f"},
        "Teapot": {"context": "The blue teapot from its photo, on the desk left of the laptop, rest of the desk unchanged.", "color": "#5e81ac"},
        "Marked areas": {"context": "The asked object, drawn as that object, inside the marked area.", "color": "#bf616a"},
    },
    "decisions": [],
    "sections": sections,
}
(PAGE / "config.json").write_text(json.dumps(config, indent=1, ensure_ascii=False) + "\n")
print(len(sections), "cards;", sum(sum(k.startswith("COMMAND") for k in s["slots"]) for s in sections), "commands")
