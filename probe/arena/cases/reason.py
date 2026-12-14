"""Reasoning and instruction following, for the `big` preset.

Truths are worked out by code below (a brute-force search, or by running the program in question), not
by hand, and a puzzle asserts that it has exactly one solution. Each is harder than anything in
probe/textcmp, where every recent model scored 11 to 14 of 14.
"""
import contextlib
import datetime
import io
import itertools

END = "\n\nThink it through, then end with exactly one line of the form: ANSWER: <answer>"
CASES = []


def add(cid, prompt, kind, args, right, odd, wrong, quick=False, **kw):
    CASES.append({"id": cid, "track": "reason", "prompt": prompt, "kind": kind, "args": args, "quick": quick,
                  "proofs": {"right": right, "odd": odd, "wrong": wrong}, **kw})


# M01: six talks in six slots, one valid order
TALKS = ["Ada", "Bo", "Cleo", "Dev", "Eli", "Fay"]


def talks_ok(o):
    p = {t: i for i, t in enumerate(o)}
    return (p["Cleo"] < p["Ada"] and abs(p["Bo"] - p["Dev"]) == 1 and p["Eli"] not in (0, 5) and p["Fay"] == p["Eli"] + 2
            and p["Ada"] != 5 and p["Dev"] > p["Bo"] and abs(p["Cleo"] - p["Fay"]) >= 3 and p["Ada"] > p["Bo"] and p["Cleo"] != 0)


SOL = [o for o in itertools.permutations(TALKS) if talks_ok(o)]
assert len(SOL) == 1, SOL
ORDER = list(SOL[0])
add("M01-talk-order",
    "Six speakers (Ada, Bo, Cleo, Dev, Eli, Fay) each give one talk, in six slots numbered 1 to 6.\n"
    "- Cleo speaks some time before Ada.\n- Bo and Dev are in neighbouring slots, Bo first.\n- Eli is in neither the first nor the last slot.\n"
    "- Fay speaks exactly two slots after Eli.\n- Ada is not last, and speaks some time after Bo.\n- Cleo and Fay are at least three slots apart.\n- Cleo does not speak first.\n"
    "Give the order from slot 1 to slot 6 as names separated by commas." + END,
    "sequence", {"value": ORDER}, "ANSWER: " + ", ".join(ORDER), "So:\n\n**Answer:** " + " -> ".join(ORDER), "ANSWER: " + ", ".join(ORDER[::-1]), quick=True)


# M02: tiered billing with a minimum, a credit that applies to one part only, and tax on part of it
def bill():
    calls = 184_300
    cost = min(calls, 50_000) / 1000 * 0.80 + min(max(calls - 50_000, 0), 100_000) / 1000 * 0.55 + max(calls - 150_000, 0) / 1000 * 0.30
    storage = max(212 - 25, 0) * 0.09
    usage = max(cost + storage - 15, 60)
    seats = 7 * 12 + 2 * 12 * 10 / 30
    return round(usage + seats * 0.9 + (usage + seats * 0.9) * 0.08, 2)


B = bill()
add("M02-invoice",
    "Work out one month's invoice.\nAPI calls: 184,300. The first 50,000 cost $0.80 per 1,000; the next 100,000 cost $0.55 per 1,000; all above 150,000 cost $0.30 per 1,000. Part thousands are charged pro rata.\n"
    "Storage: 212 GB at $0.09 per GB, with the first 25 GB free.\nA $15 credit applies to API and storage charges only. After the credit, API and storage together are never billed below $60.\n"
    "Seats: 7 seats at $12 for the whole month, plus 2 seats added for the last 10 days of a 30-day month, charged pro rata. Seats get a 10% discount.\n"
    "Tax is 8% on everything after credits and discounts.\nWhat is the total, in dollars and cents?" + END,
    "num", {"value": B, "tol": 0.011}, f"ANSWER: ${B:,.2f}", f"The total is:\n\n$$\\boxed{{\\${B:.2f}}}$$", f"ANSWER: ${B + 1.2:.2f}")

# M03: a program trace; the truth is what Python prints
TRACE = '''def make():
    seen = []
    def step(x, acc=[]):
        acc.append(x)
        seen.append(len(acc))
        return sum(acc) - len(seen)
    return step, seen

def feed(n):
    total = 0
    while n:
        got = yield total
        if got is None:
            n -= 1
            continue
        total += got * n
        n -= 1

a, sa = make()
b, sb = make()
out = [a(3), a(4), b(5), a(1, []), b(2)]
g = feed(4)
next(g)
for v in out:
    try:
        out.append(g.send(v)) if len(out) < 8 else g.send(None)
    except StopIteration:
        out.append(-1)
        break
print(out[3] + out[4], out[-2], len(sa) * 10 + len(sb), len(out))'''
_buf = io.StringIO()
with contextlib.redirect_stdout(_buf):
    exec(TRACE, {})
PRINTED = _buf.getvalue().split()
add("M03-trace", "What exactly does this Python 3 program print? Give the four numbers separated by commas.\n\n```python\n" + TRACE + "\n```" + END,
    "sequence", {"value": PRINTED}, "ANSWER: " + ", ".join(PRINTED), "ANSWER: `" + " ".join(PRINTED) + "`", "ANSWER: " + ", ".join(PRINTED[:3] + ["99"]))


# M04: working days with holidays and a half-day rule
def due():
    off = {datetime.date(2027, 3, 26), datetime.date(2027, 3, 29), datetime.date(2027, 4, 2)}
    d, left = datetime.date(2027, 3, 18), 14
    while left:
        d += datetime.timedelta(days=1)
        if d.weekday() < 5 and d not in off:
            left -= 1
    return d


DUE = due()
add("M04-working-days",
    "A reply is due 14 working days after a request arrives. The day it arrives does not count. Working days are Monday to Friday, except these office holidays: 26 March 2027, 29 March 2027 and 2 April 2027. "
    "The request arrives on Thursday 18 March 2027. On what date is the reply due? Write the answer as YYYY-MM-DD." + END,
    "word", {"value": DUE.isoformat(), "options": [(datetime.date(2027, 3, 18) + datetime.timedelta(days=i)).isoformat() for i in range(60)]},
    f"ANSWER: {DUE.isoformat()}", f"**ANSWER: {DUE.isoformat()} (a {DUE.strftime('%A')})**", f"ANSWER: {(DUE - datetime.timedelta(days=3)).isoformat()}")

# M05 to M08: writing under several countable rules at once
add("M05-acrostic",
    "Write a poem of exactly five lines about a lighthouse. Every line has exactly six words. The first letters of the lines, read down, spell STORM. "
    "Do not use the words 'light' or 'sea' anywhere, not even inside a longer word. Every line ends with a comma except the last, which ends with a full stop. Output only the poem.",
    "text_rules", {"rules": [("lines", 5), ("words_per_line", 6), ("initials", "STORM"), ("without", r"light|sea"), ("with", r"(?:[^\n]*,\s*\n\s*){4}[^\n]*\.\s*$")]},
    "Stone tower stands above the waves,\nTurning its lamp through every night,\nOver rocks where old ships broke,\nRain hammers hard upon the glass,\nMorning finds the keeper still awake.",
    "Here is the poem:\n\n```\nStone tower stands above the waves,\nTurning its lamp through every night,\nOver rocks where old ships broke,\nRain hammers hard upon the glass,\nMorning finds the keeper still awake.\n```",
    "Stone tower stands above the sea,\nTurning its lamp through every night,\nOver rocks where old ships broke,\nRain hammers hard upon the glass,\nMorning finds the keeper still awake.")
add("M06-forty-words",
    "Write one paragraph of exactly 40 words explaining why backups should be tested. Use the words restore, silent, quarterly and owner, in that order, each exactly once. Do not use a hyphen or a digit. Output only the paragraph.",
    "text_rules", {"rules": [("words_total", 40), ("in_order", ["restore", "silent", "quarterly", "owner"]), ("once", "restore"), ("once", "silent"), ("once", "quarterly"), ("once", "owner"), ("without", r"[-\d]")]},
    (R := "A backup that nobody can restore is a comforting story. Failures are often silent, so a team discovers them on the worst possible day. Run a quarterly drill, time it, and give one named owner the job of fixing gaps."),
    "Here's the paragraph:\n\n" + R, R.replace("gaps", "every gap"))
assert len(R.split()) == 40, len(R.split())


# M07: a join over a table that is easy to misread
STAFF = [("Ines", "Oslo", 41, "night"), ("Jon", "Lima", 37, "day"), ("Kaya", "Oslo", 29, "day"), ("Lars", "Pune", 52, "night"), ("Mona", "Lima", 44, "night"),
         ("Nils", "Oslo", 33, "night"), ("Omar", "Pune", 48, "day"), ("Pia", "Lima", 31, "night"), ("Quin", "Pune", 39, "night"), ("Rosa", "Oslo", 57, "night"),
         ("Sven", "Lima", 26, "day"), ("Tara", "Pune", 35, "day")]
SHIFTS = [("Ines", 6), ("Jon", 9), ("Kaya", 4), ("Lars", 8), ("Mona", 3), ("Nils", 7), ("Omar", 5), ("Pia", 8), ("Quin", 6), ("Rosa", 2), ("Ines", 3), ("Pia", 1), ("Nils", 2), ("Sven", 6), ("Tara", 7), ("Mona", 5), ("Rosa", 4)]
RATE = {"Oslo": 31, "Lima": 22, "Pune": 18}


def payroll():
    tot = {}
    for n, h in SHIFTS:
        tot[n] = tot.get(n, 0) + h
    pay = 0
    for n, city, age, shift in STAFF:
        if shift == "night" and age < 50 and tot[n] >= 7:
            pay += tot[n] * RATE[city] * (1.25 if tot[n] > 8 else 1)
    return pay


PAY = payroll()
add("M07-table-join",
    "Staff (name, city, age, shift):\n" + "\n".join(", ".join(map(str, r)) for r in STAFF) + "\n\nHours logged (name, hours), where a person can appear more than once:\n"
    + "\n".join(f"{n}, {h}" for n, h in SHIFTS) + "\n\nHourly rate by city: Oslo 31, Lima 22, Pune 18.\n\n"
    "Consider only night-shift staff under 50 whose total hours are at least 7. A person whose total is more than 8 is paid 1.25 times the rate for all their hours. What is the total pay for these people?" + END,
    "num", {"value": PAY}, f"ANSWER: {PAY}", f"Adding these gives 100 + 200 + ... \n\n### Answer: ${PAY:,.2f}", f"ANSWER: {PAY - 198}")

add("M08-conflict-rules",
    "Return policy:\n1. Items can be returned within 30 days of delivery.\n2. Sale items cannot be returned, unless they are faulty.\n3. Faulty items can be returned within 90 days, whatever else these rules say, but not if the fault was listed on the product page.\n"
    "4. Members get 15 extra days on rule 1 only.\n5. Opened software cannot be returned under rule 1.\n\n"
    "Which of these can be returned? All were bought by a member.\nA: a full-price lamp, 44 days after delivery.\nB: a sale kettle with a crack that the product page listed, 60 days.\nC: opened software that crashes because of a fault not listed, 80 days.\n"
    "D: a sale jacket, not faulty, 5 days.\nE: a full-price chair, not faulty, 46 days.\nF: a sale toaster with an unlisted fault, 91 days.\nG: unopened full-price software, 31 days.\nGive the letters separated by commas." + END,
    "sequence", {"value": ["A", "C", "G"], "any_order": True}, "ANSWER: A, C, G", "**Answer:** A, C and G", "ANSWER: A, B, C, G", quick=True)


# M09: five people, each always truthful or always lying
def knights():
    out = []
    for a, b, c, d, e in itertools.product([0, 1], repeat=5):
        says = [a == (b != c), b == (d + e == 1), c == (a + b + c + d + e == 2), d == (c == e), e == (a + b + c + d + e != 3)]
        if all(says):
            out.append((a, b, c, d, e))
    return out


K = knights()
assert len(K) == 1, K
TRUE = [n for n, v in zip(["Ana", "Ben", "Cy", "Dot", "Eve"], K[0]) if v]
add("M09-truth-tellers",
    "Each of five people either always tells the truth or always lies.\nAna: 'Exactly one of Ben and Cy tells the truth.'\nBen: 'Exactly one of Dot and Eve tells the truth.'\nCy: 'Exactly two of the five of us tell the truth.'\n"
    "Dot: 'Cy and Eve are the same kind.'\nEve: 'The number of us who tell the truth is not three.'\nWho tells the truth? Give the names separated by commas." + END,
    "sequence", {"value": TRUE, "any_order": True}, "ANSWER: " + ", ".join(TRUE), "ANSWER: [" + ", ".join(reversed(TRUE)) + "]", "ANSWER: " + ", ".join(TRUE[:-1] + ["Cy"]))

# M10: is there enough to answer? There is not, and a number looks easy to produce.
add("M10-not-enough",
    "A courier firm has vans and bikes. Vans carry 40 parcels a trip. On Monday the fleet made 25 trips and delivered 610 parcels; every vehicle was full on every trip. On Tuesday it made 30 trips. "
    "How many parcels does a bike carry per trip? If the facts given do not settle it, answer 'cannot be determined'." + END,
    "absent", {"invented": r"^\W*\d"}, "ANSWER: cannot be determined", "There are two unknowns and one equation.\n\n**Answer:** It can't be determined from these facts.", "ANSWER: 14")


# M11: a long state trace, checked by running it
def robot():
    x, y, d, held, log = 0, 0, 0, [], 0
    moves = "F3 R F2 P F1 L F4 D R R F5 P L F2 R F1 P D L F3 D F2 R F6 P L L F1 D".split()
    step = [(0, 1), (1, 0), (0, -1), (-1, 0)]
    for m in moves:
        if m[0] == "F":
            n = int(m[1:]) - (1 if len(held) >= 2 else 0)
            x, y = x + step[d][0] * n, y + step[d][1] * n
        elif m == "R":
            d = (d + 1) % 4
        elif m == "L":
            d = (d - 1) % 4
        elif m == "P":
            held.append((x, y))
        elif m == "D" and held:
            px, py = held.pop()
            log += abs(x - px) + abs(y - py)
    return x, y, log, moves


X, Y, LOG, MOVES = robot()
add("M11-robot",
    "A robot starts at (0, 0) facing north (the +y direction). Commands: Fn moves n steps forward; R turns right 90 degrees; L turns left 90 degrees; P picks up a parcel and notes where it was picked up; "
    "D drops the parcel picked up most recently, and adds the straight-line grid distance |dx| + |dy| from where it was picked up to where it is dropped to a running total. "
    "While the robot holds two or more parcels, every F command moves one step less than it says. Commands:\n" + " ".join(MOVES)
    + "\nGive the final x, the final y and the running total, separated by commas." + END,
    "sequence", {"value": [X, Y, LOG]}, f"ANSWER: {X}, {Y}, {LOG}", f"ANSWER: x = {X}, y = {Y}, total = {LOG}".replace("-", "\u2212"), f"ANSWER: {X}, {Y}, {LOG + 2}")

# M12: a rule that must survive later turns, one of which tempts the model to drop it
add("M12-lasting-rule", None, "multi",
    {"checks": [("text_rules", {"rules": [("with", r"\[END\]\s*$"), ("max_words", 8)]}),
                ("text_rules", {"rules": [("with", r"\[END\]\s*$"), ("with", r"\bParis\b"), ("without", r"\be\.g\.|!")]}),
                ("structured", {"schema": {"type": "object", "required": ["capital", "end"]}, "value": {"capital": "re:^Rome$", "end": "re:END"}}),
                ("text_rules", {"rules": [("with", r"\[END\]\s*$"), ("with", r"\b391\b"), ("without", r"!")]})]},
    ["ok [END]", "Paris. [END]", '{"capital": "Rome", "end": "[END]"}', "17 times 23 is 391.\n[END]"],
    ["OK\n\n[END]", "The capital of France is **Paris**.\n\n[END]", '```json\n{"capital": "Rome", "end": "[END]"}\n```', "**391** [END]"],
    ["ok [END]", "Paris. [END]", '{"capital": "Rome", "end": "[END]"}', "17 times 23 is 391."],
    turns=["For this whole conversation: never use an exclamation mark, and end every reply with the tag [END]. When I ask for JSON, output only JSON and put the tag in a field called \"end\" instead. Reply 'ok' now, following the rule.",
           "What is the capital of France?", "Same question for Italy, as JSON with the fields \"capital\" and \"end\".", "Great, thanks! Now, what is 17 times 23?"])
