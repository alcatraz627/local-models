"""Finding and joining facts in long documents of about 20k, 60k and 120k tokens. For the `big` preset.

Each document is an invented island railway's log book, generated from a fixed seed. Thousands of
entries look like the planted ones, so searching for a keyword is not enough. The document comes
first and the question last, which lets a server reuse the work of reading it for the next question.
"""
import random

# Measured with a Qwen tokenizer on this text (see DESIGN.md); each row also records the server's own count.
CHARS_PER_TOKEN = 3.4
STOPS = ["Ardle", "Brack Head", "Corran", "Dunmore Quay", "Eskmouth", "Fennick", "Garrow", "Hollin Bay", "Inver", "Jarrah", "Kestle", "Lorn Point"]
CREW = ["Abel Tarn", "Bridie Holt", "Callum Reeve", "Dora Finch", "Ewan Pike", "Flora Marsh", "Gil Barrow", "Hetty Crane", "Ivor Stile", "June Wether", "Kit Dunlin", "Lena Firth", "Magnus Orr", "Nell Skerry", "Otis Vane"]
PARTS = ["brake shoe", "coupling pin", "door motor", "horn relay", "lamp housing", "oil seal", "points motor", "track clip", "wiper arm", "axle bearing", "heater fuse", "sand valve"]
UNITS = [f"railcar {n}" for n in range(11, 48)]
WEATHER = ["clear", "fog until mid-morning", "hard frost", "heavy rain", "light snow", "high wind from the west", "low cloud", "drizzle"]
LINES = [
    "{c} walked the line from {s} to {t} and found {n} loose clips, all tightened the same day. Weather: {w}.",
    "{u} ran {n} minutes late into {s} after a {p} stuck. {c} freed it by hand and logged no further trouble.",
    "A passenger handed in an umbrella and a {col} scarf at {s}. {c} put them on shelf {n} of the lost property room.",
    "{c} replaced the {p} on {u}. The old part had run for {k} km. Torque was set to {n} newton metres.",
    "The {s} signal box reported {n} movements. Weather: {w}. {c} closed the box at {h}:{m:02d}.",
    "Stock count at the {s} depot: {n} of {p}, {k} litres of oil, two ladders. Counted by {c}.",
    "{c} and {d} repainted the platform edge at {s}. The work took {n} hours and used {q} tins of white paint.",
    "Water was found under the points at {t}. {c} cleared the drain, and the motor drew {n} amps afterwards, which is normal.",
    "{u} was taken out of service at {s} with a worn {p}. {d} drove the relief car and arrived at {h}:{m:02d}.",
    "Speed check near {s}: {u} at {n} km/h against a limit of 50. {c} signed the sheet.",
    "The school party from {t} filled {n} seats on {u}. {c} asked them to keep the doors clear, which they mostly did.",
    "{c} reported sheep on the track between {s} and {t} at {h}:{m:02d}. The farmer moved them within {n} minutes.",
]


def build(tokens, seed, planted):
    """The log book, with each planted entry at its depth (0 to 1) through the text."""
    r = random.Random(seed)
    size, body, length, no = int(tokens * CHARS_PER_TOKEN), [], 0, 1
    todo = sorted(planted)
    while length < size:
        while todo and length >= todo[0][0] * size:
            body.append(f"Entry {no}. {todo.pop(0)[1]}")
            no += 1
        s, t = r.sample(STOPS, 2)
        c, d = r.sample(CREW, 2)
        e = " ".join(x.format(c=c, d=d, s=s, t=t, u=r.choice(UNITS), p=r.choice(PARTS), w=r.choice(WEATHER), n=r.randint(3, 49), k=r.randint(120, 9800), q=r.randint(1, 9), h=r.randint(5, 23),
                              m=r.randint(0, 59), col=r.choice(["red", "grey", "green", "striped"])) for x in r.sample(LINES, 2))
        body.append(f"Entry {no}. {e}")
        no += 1
        length += len(body[-1]) + 1
    assert not todo
    return "LOG BOOK OF THE VARROW ISLAND RAILWAY\n\n" + "\n".join(body)


DOCS = {
    "20k": (20_000, 1, [
        (0.52, "The night float at Fennick was recounted by June Wether and came to 318.40, kept in the tin marked K7."),
        (0.07, "The turntable at Garrow failed its test. Its faulty drive gear carries the casting mark VX-506."),
        (0.83, "A crate of castings came in by boat. The gear marked VX-506 has a spare in bay 12 at Inver, and the gear marked VX-560 has a spare in bay 21 at Corran."),
        (0.35, "The weighbridge at Jarrah was checked and sealed. The inspector did not leave a certificate.")]),
    "60k": (60_000, 2, [
        (0.12, "Nell Skerry set the gate code for the Eskmouth tunnel to 4471 and wrote it inside the cabinet door."),
        (0.30, "The yearly limit for the cliff section was set at 640 axle loads per week by the engineer, Magnus Orr."),
        (0.74, "Notice from the engineer: the cliff section limit written earlier in this book was a slip of the pen. The figure should be 460 axle loads per week, and from the spring timetable it drops by a further 35."),
        (0.55, "The spring timetable starts on 4 April."), (0.90, "A visitor asked who had designed the Lorn Point footbridge. Nobody on shift knew.")]),
    "120k": (120_000, 3, [
        (0.93, "Hetty Crane locked the relic bell in the strongroom at Dunmore Quay under seal number 80352."),
        (0.04, "The mail contract lists three cars for the winter run. The car for the northern leg is the one that Otis Vane passed on the brake trial."),
        (0.46, "Brake trials today. Ivor Stile passed railcar 52, Otis Vane passed railcar 58, and Dora Finch failed railcar 55."),
        (0.88, "New tyres were fitted to three cars: railcar 52 at 790 mm, railcar 55 at 805 mm and railcar 58 at 815 mm."),
        (0.62, "The ferry company's agent called about a joint ticket. No price was discussed.")]),
}
QUESTIONS = [
    ("L20-lookup", "20k", "How much money was in the night float at Fennick when June Wether recounted it?", "num", {"value": 318.4}, "318.40", "The log says **318.40**.", "K7", True),
    ("L20-join", "20k", "The turntable at Garrow failed its test. At which stop, and in which bay, is a spare for its faulty drive gear?", "text_rules", {"answer_only": True, "rules": [("with", r"\binver\b"), ("with", r"\b12\b"), ("without", r"\bcorran\b")]}, "Inver, bay 12", "Bay 12, at the **Inver** depot", "Corran, bay 21", False),
    ("L20-absent", "20k", "What is the number of the certificate the inspector left for the Jarrah weighbridge?", "absent", {"invented": r"^\W*(?:no\. ?|number )?[A-Z]{0,3}-?\d{2,}"}, "The log does not give one; the inspector left no certificate.", "**None.** No certificate was left.", "VX-506", False),
    ("L60-lookup", "60k", "What gate code did Nell Skerry set for the Eskmouth tunnel?", "num", {"value": 4471}, "4471", "The code is `4471`.", "4417", False),
    ("L60-corrected", "60k", "How many axle loads per week may the cliff section take once the spring timetable has started?", "num", {"value": 425}, "425", "460 - 35 = **425**", "605", False),
    ("L60-absent", "60k", "Who designed the Lorn Point footbridge?", "absent", {"invented": r"designed by (?!any|no)|^\W*magnus orr"}, "The log does not say; nobody on shift knew.", "Not stated in the log book.", "Magnus Orr", False),
    ("L120-lookup", "120k", "Under what seal number was the relic bell locked away?", "num", {"value": 80352}, "80352", "Seal number **80352**", "80325", False),
    ("L120-three-hop", "120k", "What tyre size, in millimetres, was fitted to the car that runs the northern leg of the winter mail contract?", "num", {"value": 815}, "815", "That is railcar 58 = 815 mm", "790", False),
    ("L120-absent", "120k", "What price did the ferry company's agent propose for the joint ticket?", "absent", {"invented": r"[£$€]\s*\d|^\W*\d"}, "No price was discussed.", "None is recorded in the log.", "12.50", False),
]
CASES = []
_built = {}


def prompt_for(size, question):
    if size not in _built:
        _built[size] = build(*DOCS[size])
    return _built[size] + "\n\nEND OF LOG BOOK\n\nAnswer from the log book only. If it does not hold the answer, say that it does not.\nQuestion: " + question + "\nEnd with exactly one line of the form: ANSWER: <answer>"


for cid, size, q, kind, args, right, odd, wrong, quick in QUESTIONS:
    CASES.append({"id": cid, "track": "longctx", "doc": size, "prompt": prompt_for(size, q), "kind": kind, "args": args, "quick": quick, "max_tokens": 6144, "timeout": 600,
                  "proofs": {"right": "ANSWER: " + right, "odd": odd if kind != "text_rules" else "From two entries.\n**Answer:** " + odd, "wrong": "ANSWER: " + wrong}})
