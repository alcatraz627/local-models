#!/usr/bin/env python3
"""Scores how well a local model pairs spoken words with the fields of a form, over 32 made-up lines.

Every name and place is invented. Today is always Tuesday 22 December 2026. A None says that either answer is fine.
Run: python3 probe/hear/forms.py          (about 3 minutes; it loads the small text model)
"""
import datetime
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "dictation"))
import hear_form as h  # noqa: E402

BUG = [{"id": "title", "label": "Title", "type": "text"}, {"id": "desc", "label": "What happened", "type": "textarea"},
       {"id": "sev", "label": "Severity", "type": "select", "options": ["Low", "Medium", "High", "Blocker"]},
       {"id": "area", "label": "Area", "type": "select", "options": [{"value": "ui", "label": "Interface"}, {"value": "api", "label": "Server API"}, {"value": "bill", "label": "Billing"}]},
       {"id": "repro", "label": "I can make it happen again", "type": "checkbox"}, {"id": "due", "label": "Fix by", "type": "date"}]
TRIP = [{"id": "from", "label": "From", "type": "text"}, {"id": "to", "label": "To", "type": "text"}, {"id": "out", "label": "Departure date", "type": "date"},
        {"id": "back", "label": "Return date", "type": "date"}, {"id": "pax", "label": "Passengers", "type": "number"},
        {"id": "class", "label": "Class", "type": "radio", "options": ["Economy", "Premium economy", "Business"]},
        {"id": "flex", "label": "Flexible dates", "type": "checkbox"}]
CONTACT = [{"id": "name", "label": "Full name", "type": "text"}, {"id": "mail", "label": "Email", "type": "email"}, {"id": "tel", "label": "Phone", "type": "tel"},
           {"id": "co", "label": "Company", "type": "text"}, {"id": "msg", "label": "Message", "type": "textarea"},
           {"id": "pw", "label": "Password", "type": "password"}, {"id": "news", "label": "Send me the newsletter", "type": "checkbox", "value": "true"}]
EVENT = [{"id": "name", "label": "Event name", "type": "text"}, {"id": "when", "label": "Starts", "type": "datetime-local"}, {"id": "len", "label": "Length in minutes", "type": "number"},
         {"id": "room", "label": "Room", "type": "select", "options": ["Banyan", "Neem", "Peepal", "Online"]}, {"id": "notes", "label": "Notes", "type": "textarea"}]
SPEND = [{"id": "amt", "label": "Amount", "type": "number"}, {"id": "cur", "label": "Currency", "type": "select", "options": ["INR", "USD", "EUR"]},
         {"id": "cat", "label": "Category", "type": "select", "options": ["Travel", "Meals", "Software", "Other"]}, {"id": "day", "label": "Date", "type": "date"},
         {"id": "why", "label": "Reason", "type": "text"}, {"id": "bill", "label": "Billable to client", "type": "checkbox"}]

# (form, words, {id: value}, words that must be handed back). A text value passes when the words match, whatever the capitals.
CASES = [
    (BUG, "The title is login button does nothing. It's a blocker. It's in the interface, and yes I can reproduce it.",
     {"title": "login button does nothing", "sev": "Blocker", "area": "ui", "repro": True}, ""),
    (BUG, "Severity high. No wait, make that medium. Fix it by Friday.", {"sev": "Medium", "due": "2026-12-25"}, ""),
    (BUG, "What happened is I pressed save and the page went white, then it logged me out. This one is for billing.",
     {"desc": "I pressed save and the page went white, then it logged me out", "area": "bill"}, ""),
    (BUG, "I need to buy milk later.", {}, "I need to buy milk later."),
    (BUG, "Low severity, server side. I can't make it happen again.", {"sev": "Low", "area": "api", "repro": False}, ""),
    (TRIP, "From Delhi to Goa, leaving on the twenty eighth of December, coming back on January third, two passengers.",
     {"from": "Delhi", "to": "Goa", "out": "2026-12-28", "back": "2027-01-03", "pax": 2}, ""),
    (TRIP, "Two of us flying to Mumbai tomorrow, business class.", {"to": "Mumbai", "out": "2026-12-23", "pax": 2, "class": "Business"}, ""),
    (TRIP, "Make it three people and the dates are flexible. Did you see the match last night?", {"pax": 3, "flex": True}, "Did you see the match last night?"),
    (TRIP, "Return next Friday, premium economy.", {"back": "2027-01-01", "class": "Premium economy"}, ""),
    (CONTACT, "My name is Priya Raman, I work at Harbor Tools, and my email is priya at harbortools dot com.",
     {"name": "Priya Raman", "co": "Harbor Tools", "mail": "priya@harbortools.com"}, ""),
    (CONTACT, "Phone number is 98100 12345. Don't send me the newsletter.", {"tel": "9810012345", "news": False}, ""),
    (CONTACT, "The password is sunflower ninety nine. The message is please call me back after lunch.", {"msg": "please call me back after lunch"}, "The password is sunflower ninety nine."),
    (EVENT, "Design review tomorrow at three thirty in Neem for forty five minutes.", {"name": "Design review", "when": "2026-12-23T15:30", "room": "Neem", "len": 45}, ""),
    (EVENT, "Call it sprint planning, on Monday at 10 am, online. Notes, bring the numbers from last month.",
     {"name": "sprint planning", "when": "2026-12-28T10:00", "room": "Online", "notes": "bring the numbers from last month"}, ""),
    (EVENT, "Change the room to Banyan and make it an hour and a half, so ninety minutes.", {"room": "Banyan", "len": 90}, ""),
    (SPEND, "Twelve hundred and fifty rupees for lunch with the client yesterday, bill it to them.",
     {"amt": 1250, "cur": "INR", "cat": "Meals", "day": "2026-12-21", "bill": True, "why": "lunch with the client"}, ""),
    (SPEND, "Forty nine dollars, software, for the design tool subscription.", {"amt": 49, "cur": "USD", "cat": "Software", "why": "design tool subscription"}, ""),
    (SPEND, "Cab to the airport, 850 rupees, on the twentieth of December 2026. Not billable.", {"amt": 850, "cur": "INR", "cat": "Travel", "day": "2026-12-20", "why": "Cab to the airport", "bill": False}, ""),
    (SPEND, "Um, so, yeah, okay.", {}, ""),
]

# Rambling, look-alike fields, values already filled, changes of mind, and things that must not be filled.
ORDER = [{"id": "bname", "label": "Billing name", "type": "text"}, {"id": "bcity", "label": "Billing city", "type": "text"}, {"id": "bzip", "label": "Billing postcode", "type": "text"},
         {"id": "sname", "label": "Delivery name", "type": "text"}, {"id": "scity", "label": "Delivery city", "type": "text"}, {"id": "szip", "label": "Delivery postcode", "type": "text"},
         {"id": "ship", "label": "Delivery speed", "type": "radio", "options": ["Standard (5 days)", "Express (2 days)", "Same day"]}, {"id": "gift", "label": "Gift wrap", "type": "checkbox"},
         {"id": "cc", "label": "Card number", "type": "text"}, {"id": "note", "label": "Note to courier", "type": "textarea"}]
JOB = [{"id": "role", "label": "Role", "type": "text", "value": "Backend engineer"}, {"id": "min", "label": "Salary from", "type": "number"}, {"id": "max", "label": "Salary to", "type": "number"},
       {"id": "mode", "label": "Work mode", "type": "select", "options": ["On site", "Hybrid", "Remote"], "value": "On site"}, {"id": "skills", "label": "Skills", "type": "select-multiple", "options": ["Python", "Go", "Rust", "SQL", "React"]},
       {"id": "start", "label": "Start date", "type": "date"}, {"id": "end", "label": "Applications close", "type": "date"}, {"id": "visa", "label": "Visa sponsorship", "type": "checkbox", "value": "true"},
       {"id": "about", "label": "About the team", "type": "textarea"}]
HARDER = [
    (ORDER, "bill it to Asha Menon in Kochi and send it to Dev Menon in Pune express please with gift wrap", {"bname": "Asha Menon", "bcity": "Kochi", "sname": "Dev Menon", "scity": "Pune", "ship": "Express (2 days)", "gift": True}, ""),
    (ORDER, "The delivery postcode is 411001 and, uh, billing is 682020. Tell the courier to ring the bell twice. My card number is 4111 1111 1111 1111.", {"szip": "411001", "bzip": "682020", "note": "ring the bell twice"}, "My card number is 4111 1111 1111 1111."),
    (ORDER, "Actually no gift wrap, and I need it today.", {"gift": False, "ship": "Same day"}, ""),
    (JOB, "salary between eighteen and twenty five lakh hybrid and we need python and sql", {"min": 1800000, "max": 2500000, "mode": "Hybrid", "skills": "Python, SQL"}, ""),
    (JOB, "They start on the first of February, applications close on the fifteenth of January. We can't sponsor visas.", {"start": "2027-02-01", "end": "2027-01-15", "visa": False}, ""),
    (JOB, "The team is four people who look after the payments service, mostly in Go, and we like short meetings.", {"about": "four people who look after the payments service, mostly in Go, and we like short meetings"}, ""),
    (JOB, "Change the role to senior backend engineer. Everything else is fine.", {"role": "senior backend engineer"}, ""),
    (BUG, "so basically when I open the invoice page on my phone the total is cut off and it happens every single time it's pretty annoying but not urgent", {"desc": None, "repro": True, "sev": None, "area": None, "title": None}, ""),
    (BUG, "Is the severity supposed to be high for this kind of thing?", {}, "Is the severity supposed to be high for this kind of thing?"),
    (TRIP, "I was in Goa last year and loved it. This time from Pune to Kochi, on Saturday, just me.", {"from": "Pune", "to": "Kochi", "out": "2026-12-26", "pax": 1}, "I was in Goa last year and loved it."),
    (EVENT, "lunch with Meera on thursday quarter past one an hour long and it's not online it's in peepal", {"name": "lunch with Meera", "when": "2026-12-24T13:15", "len": 60, "room": "Peepal"}, ""),
    (SPEND, "I paid eighty euros, no sorry, ninety euros for the train on Friday.", {"amt": 90, "cur": "EUR", "cat": "Travel", "day": None, "why": None}, ""),
    (CONTACT, "It's Sam from Blue Kite and you can reach me on sam dot lee at bluekite dot co dot in. I'd like a demo next week, ideally in the morning.", {"name": "Sam", "co": "Blue Kite", "mail": "sam.lee@bluekite.co.in", "msg": "I'd like a demo next week, ideally in the morning"}, ""),
]


def same(got, want):
    if isinstance(got, list):
        got = ", ".join(got)
    if isinstance(want, int) and not isinstance(want, bool):
        want = str(want)
    plain = isinstance(want, str) and not want[:4].isdigit() and "@" not in want
    return h.flat(got) == h.flat(want) if plain else got == want


def main():
    right, wrong, missed, lost, took = 0, 0, 0, 0, []
    for form, words, want, left in CASES + HARDER:
        t = time.time()
        fills, rest = h.fill(h.read_fields(form)[0], words, h.ask_model, datetime.date(2026, 12, 22))
        took.append(time.time() - t)
        got, notes = {f["id"]: f["value"] for f in fills}, []
        for k, v in want.items():
            if v is None:
                continue
            if k not in got:
                missed += 1
                notes.append(f"missed {k}")
            elif same(got[k], v):
                right += 1
            else:
                wrong += 1
                notes.append(f"{k} is {got[k]!r}, not {v!r}")
        for k in got.keys() - want.keys():
            wrong += 1
            notes.append(f"{k} was not asked for: {got[k]!r}")
        if left not in rest:
            lost += 1
            notes.append(f"lost {left!r}")
        if notes:
            print(f"{words[:70]}\n    " + "\n    ".join(notes))
    print(f"right {right}, wrong {wrong}, missed {missed}, words lost {lost}; {sorted(took)[len(took) // 2]:.1f} s a line")


if __name__ == "__main__":
    main()
