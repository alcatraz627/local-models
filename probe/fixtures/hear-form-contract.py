#!/usr/bin/env python3
"""Checks that spoken words fill the right fields of a form, and that nothing unsaid, unsafe or unoffered goes in.

A stand-in plays the model, so its answers can be as wrong as a model's. How well the real one pairs
words with fields is measured by probe/hear/forms.py.
Run: python3 probe/fixtures/hear-form-contract.py
"""
import datetime
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "lib"))
import hear_form as h  # noqa: E402

TODAY = datetime.date(2026, 12, 22)      # a Tuesday
FORM = [{"id": "t", "label": "Title", "type": "text"}, {"id": "sev", "label": "Severity", "type": "select", "options": [{"value": "1", "label": "Low"}, {"value": "3", "label": "High"}], "value": "1"},
        {"id": "n", "label": "People", "type": "number"}, {"id": "d", "label": "Due", "type": "date"}, {"id": "ok", "label": "Urgent", "type": "checkbox"},
        {"id": "len", "label": "Length in minutes", "type": "number"}, {"id": "pw", "label": "Password", "type": "password"}, {"id": "cc", "label": "Card number", "type": "text"}]


class Filling(unittest.TestCase):
    def fill(self, text, *pairs):
        fields, self.never = h.read_fields(FORM)
        code = {f["id"]: f"F{n}" for n, f in enumerate(fields, 1)}
        fills, self.left = h.fill(fields, text, lambda *_: [{"said": s, "field": code.get(i, i), "value": v} for s, i, v in pairs], TODAY)
        return {f["id"]: f["value"] for f in fills}

    def test_each_kind_of_field_gets_a_value_it_can_hold(self):
        got = self.fill("The title is broken login. High severity, three people, due next Friday, an hour and a half, and it's urgent.",
                        ("The title is broken login", "t", "Broken login"), ("High severity", "sev", "B"), ("three people", "n", "three"),
                        ("due next Friday", "d", "next Friday"), ("an hour and a half", "len", "1.5"), ("it's urgent", "ok", "true"))
        self.assertEqual(got, {"t": "Broken login", "sev": "3", "n": 3, "d": "2027-01-01", "len": 90, "ok": True})
        self.assertEqual(self.left, "")

    def test_what_was_not_said_or_not_offered_is_dropped(self):
        self.assertEqual(self.fill("Three people are coming.", ("make it high", "sev", "B"), ("Three people", "n", "7"), ("Three people", "F99", "x")), {"n": 3}, "an invented quote, a wrong number, a field that is not there")
        self.assertEqual(self.fill("Severity should be purple.", ("Severity should be purple", "sev", "purple")), {})
        self.assertEqual(self.fill("Sometime soon.", ("Sometime soon", "d", "2027-05-05")), {}, "a date nobody said")
        self.assertEqual(self.left, "Sometime soon.")
        self.assertEqual(self.fill("The title is broken login.", ("The title is broken login", "t", "Authentication fails for every customer")), {"t": "The title is broken login"}, "their words, never the model's")

    def test_passwords_and_cards_are_never_filled(self):
        self.fill("My password is sunflower.")
        self.assertEqual((self.never, self.left), (["pw", "cc"], "My password is sunflower."))
        self.assertNotIn("Card number", h.sheet(h.read_fields(FORM)[0], ""), "the model is not even shown the field")

    def test_a_change_of_mind_a_question_and_no_change(self):
        two = ("two people", "n", "2"), ("no, four people", "n", "4")
        self.assertEqual(self.fill("two people, no, four people", *two), {"n": 4})
        self.assertEqual(self.fill("two people, no, four people", *reversed(two)), {"n": 4}, "in whichever order the model lists them")
        self.assertEqual(self.fill("Is it meant to be high?", ("meant to be high", "sev", "B")), {})
        self.assertEqual(self.fill("Can you make it high?", ("make it high", "sev", "B")), {"sev": "3"}, "a polite request is not a question")
        self.assertEqual(self.fill("Low severity.", ("Low severity", "sev", "A")), {}, "it already says that")

    def test_words_that_fit_no_field_come_back(self):
        self.fill("Three people. Did you see the match? Um, okay.", ("Three people", "n", "3"))
        self.assertEqual(self.left, "Did you see the match?")

    def test_days_times_and_numbers_as_people_say_them(self):
        for said, want in {"tomorrow": "2026-12-23", "Friday": "2026-12-25", "next Monday": "2026-12-28", "the twenty eighth of December": "2026-12-28", "January third": "2027-01-03",
                           "in two weeks": "2027-01-05", "the second option": None, "it may be late": None}.items():
            got = h.day_of(said, TODAY)
            self.assertEqual(got and got.isoformat(), want, said)
        for said, want in {"at three thirty": "15:30", "10 am": "10:00", "half past nine": "09:30", "quarter to six in the evening": "17:45", "12 am": "00:00", "soon": None}.items():
            self.assertEqual(h.time_of(said), want, said)
        for said, want in {"twelve hundred and fifty": [1250], "one lakh twenty thousand": [120000], "two and a half": [2.5], "nine eight": [9, 8]}.items():
            self.assertEqual(h.numbers(said), want, said)
        self.assertEqual([full for _, full in h.amounts("between eighteen and twenty five lakh")], [1800000, 2500000])
        self.assertEqual(h.settle({"kind": "email"}, "", "jo at example dot com", "jo at example dot com", TODAY), "jo@example.com")
        self.assertEqual(h.settle({"kind": "phone"}, "", "nine eight one double zero one two three four five", "", TODAY), "9810012345")


class Command(unittest.TestCase):
    def test_a_form_that_cannot_be_read_says_so_and_runs_no_model(self):
        for bad in ("not json", "[]", '[{"label": "no id"}]', json.dumps([{"id": i} for i in range(61)])):
            r = subprocess.run([str(ROOT / "bin" / "lm"), "hear", "form", "--fields", "-", "--text", "x", "--json"], input=bad, capture_output=True, text=True, timeout=30)
            self.assertEqual((r.returncode, json.loads(r.stdout)["ok"]), (2, False), bad[:40])

    def test_a_form_with_nothing_to_fill_hands_the_words_back(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "f.json")
            Path(f).write_text('{"fields": [{"id": "p", "type": "password"}]}')
            out = json.loads(subprocess.run([str(ROOT / "bin" / "lm"), "hear", "form", "--fields", f, "--text", "hello there", "--json"], capture_output=True, text=True, timeout=30).stdout)
        self.assertEqual((out["fills"], out["left"], out["never"]), ([], "hello there", ["p"]))


if __name__ == "__main__":
    unittest.main()
