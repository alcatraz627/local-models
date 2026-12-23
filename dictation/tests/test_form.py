#!/usr/bin/env python3
"""Checks that spoken words fill the right fields of a form, and that nothing unsaid, unsafe or unoffered goes in.

A stand-in plays the model, so its answers can be as wrong as a model's. How well the real one pairs
words with fields is measured by probe/hear/forms.py.
Run: python3 dictation/tests/test_form.py
"""
import datetime
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "dictation"))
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

    def number(self, text, said):
        return self.fill(text, (said, "n", said)).get("n")

    def test_each_kind_of_field_gets_a_value_it_can_hold(self):
        got = self.fill("The title is broken login. High severity, three people, due next Friday, an hour and a half, and it's urgent.",
                        ("The title is broken login", "t", "Broken login"), ("High severity", "sev", "B"), ("three people", "n", "three"),
                        ("due next Friday", "d", "next Friday"), ("an hour and a half", "len", "1.5"), ("it's urgent", "ok", "true"))
        self.assertEqual(got, {"t": "Broken login", "sev": "3", "n": "3", "d": "2027-01-01", "len": "90", "ok": True})
        self.assertEqual(self.left, "")

    def test_what_was_not_said_or_not_offered_is_dropped(self):
        self.assertEqual(self.fill("Three people are coming.", ("make it high", "sev", "B"), ("Three people", "n", "7"), ("Three people", "F99", "x")), {"n": "3"}, "an invented quote, a wrong number, a field that is not there")
        self.assertEqual(self.fill("Severity should be purple.", ("Severity should be purple", "sev", "purple")), {})
        self.assertEqual(self.fill("Sometime soon.", ("Sometime soon", "d", "2027-05-05")), {}, "a date nobody said")
        self.assertEqual(self.left, "Sometime soon.")
        self.assertEqual(self.fill("The title is broken login.", ("The title is broken login", "t", "Authentication fails for every customer")), {"t": "The title is broken login"}, "their words, never the model's")

    def test_the_small_model_is_loaded_by_its_setting_and_only_when_it_is_not(self):
        for loaded, asked in (("other:1b", 1), ("mine:2b", 2)):
            with mock.patch.object(h.edits, "small", return_value="other:1b"), mock.patch.object(h.hear_desk, "lm_json", return_value={"resident": [{"name": loaded}]}) as lm:
                h.warm()
            self.assertEqual(sum(c.args[1] == "on" for c in lm.call_args_list), asked, loaded)

    def test_passwords_and_cards_are_never_filled(self):
        self.fill("My password is sunflower.")
        self.assertEqual((self.never, self.left), (["pw", "cc"], "My password is sunflower."))
        self.assertNotIn("Card number", h.sheet(h.read_fields(FORM)[0], ""), "the model is not even shown the field")

    def test_a_change_of_mind_a_question_and_no_change(self):
        two = ("two people", "n", "2"), ("no, four people", "n", "4")
        self.assertEqual(self.fill("two people, no, four people", *two), {"n": "4"})
        self.assertEqual(self.fill("two people, no, four people", *reversed(two)), {"n": "4"}, "in whichever order the model lists them")
        self.assertEqual(self.fill("Is it meant to be high?", ("meant to be high", "sev", "B")), {})
        self.assertEqual(self.fill("Can you make it high?", ("make it high", "sev", "B")), {"sev": "3"}, "a polite request is not a question")
        self.assertEqual(self.fill("Low severity.", ("Low severity", "sev", "A")), {}, "it already says that")

    def test_the_faults_small_models_make(self):
        self.assertEqual(self.fill("It's not urgent.", ("It's not urgent", "ok", "true")), {"ok": False}, "a lost not")
        self.assertEqual(self.fill("The title is do not delete old users.", ("The title is do not delete old users", "t", "Delete old users")), {"t": "The title is do not delete old users"})
        self.assertEqual(self.fill("Severity, the second one.", ("Severity, the second one", "sev", "A")), {"sev": "3"}, "an option named by its place")
        fields, _ = h.read_fields([{"id": "a", "label": "Summary", "type": "text"}, {"id": "b", "label": "Steps to repeat", "type": "longtext"}, {"id": "c", "label": "Buyer", "type": "text"}, {"id": "e", "label": "Seller", "type": "text"}])
        words = "The steps are open the page and press save. Both are Asha."
        remark = "open the page and press save"
        fills, _ = h.fill(fields, words, lambda *_: [{"said": "The steps are " + remark, "field": f, "value": remark} for f in ("F1", "F2")] + [{"said": "Both are Asha", "field": f, "value": "Asha"} for f in ("F3", "F4")], TODAY)
        self.assertEqual({f["id"]: f["value"] for f in fills}, {"b": remark, "c": "Asha", "e": "Asha"}, "a repeated remark stays in one field; a name may be in two")

    def test_several_choices_a_month_and_what_is_already_there(self):
        form = [{"id": "s", "label": "Skills", "type": "many", "options": ["Go", "Rust", "SQL"], "value": ["Go"]}, {"id": "m", "label": "From", "type": "month"}, {"id": "y", "label": "Urgent", "type": "yesno", "value": True, "group": "Order"}]
        fields, _ = h.read_fields(form)
        said = "Go and SQL, from March, and it's urgent."
        ask = lambda go: lambda *_: [{"said": "Go and SQL", "field": "F1", "value": go}, {"said": "from March", "field": "F2", "value": "March"}, {"said": "it's urgent", "field": "F3", "value": "true"}]
        got = {f["id"]: f["value"] for f in h.fill(fields, said, ask("A, C"), TODAY)[0]}
        self.assertEqual(got, {"s": ["Go", "SQL"], "m": "2027-03"}, "urgent is already ticked, so it is not a change")
        self.assertNotIn("s", {f["id"] for f in h.fill(fields, said, ask("A"), TODAY)[0]})
        self.assertIn("Order: Urgent", h.sheet(fields, ""))

    def test_words_that_fit_no_field_come_back(self):
        self.fill("Three people. Did you see the match? Um, okay.", ("Three people", "n", "3"))
        self.assertEqual(self.left, "Did you see the match?")
        self.fill("Three people with a view of the harbour if you can.", ("Three people", "n", "3"))
        self.assertEqual(self.left, "with a view of the harbour if you can", "from a sentence that was partly used too")

    def test_a_day_the_model_passed_over(self):
        five = ("make it five people", "n", "5")
        self.assertEqual(self.fill("Six people tomorrow, no, make it five people.", ("Six people", "n", "6"), five), {"n": "5", "d": "2026-12-23"})
        self.assertEqual(self.fill("Six people, not tomorrow, no, make it five people.", ("Six people", "n", "6"), five), {"n": "5"})
        self.assertIn("tomorrow", self.left, "handed back when it is not clear what it sets")
        self.assertEqual(self.fill("I was away yesterday. Make it five people.", five), {"n": "5"}, "a day in another sentence is only talk")

    def test_dropping_a_thing_is_a_no_to_it(self):
        def ticks(label, said):
            fields, _ = h.read_fields([{"id": "x", "label": label, "type": "yesno", "value": True}])
            return [f["value"] for f in h.fill(fields, said, lambda *_: [], TODAY)[0]]
        self.assertEqual(ticks("Agree with: Window sign", "Drop the window sign, it is too long."), [False])
        self.assertEqual(ticks("Agree with: Window sign", "We don't want the window sign."), [False])
        for label, said in (("Agree with: Window sign", "Drop the poster. The window sign is lovely."), ("Remove duplicates", "Remove duplicates."), ("Agree with: Window sign", "Should we drop the window sign?")):
            self.assertEqual(ticks(label, said), [], said)

    def test_a_no_to_dropping_a_thing_leaves_it(self):
        """However the model answers, and however much of the sentence it quotes."""
        fields, _ = h.read_fields([{"id": "x", "label": "Window sign", "type": "checkbox", "value": True}])
        def ticks(said, *model):
            return [f["value"] for f in h.fill(fields, said, lambda *_: [{"said": s, "field": "F1", "value": v} for s, v in model], TODAY)[0]]
        for said in ("Do not remove the window sign.", "Don't drop the window sign.", "I don't want to remove the window sign.", "Do not, for any reason, remove the window sign."):
            for model in ((), ((said, "true"),), ((said, "false"),), (("remove the window sign", "false"),), (("drop the window sign", "false"),)):
                self.assertEqual(ticks(said, *model), [], (said, model))
        self.assertEqual(ticks("No, remove the window sign.", ("No, remove the window sign", "false")), [False])
        self.assertEqual(ticks("It has not a window sign.", ("a window sign", "true")), [False], "a not just before what the model quoted")

    def test_a_choice_the_words_do_not_make_is_refused(self):
        self.assertEqual(self.fill("Low severity.", ("Low severity", "sev", "B")), {}, "they name another one")
        for said, quoted in (("Not high severity.", "Not high severity"), ("Not high severity.", "high severity"), ("Don't make it high.", "make it high"), ("It is not the second one.", "not the second one")):
            self.assertEqual(self.fill(said, (quoted, "sev", "B")), {}, said)
        for said in ("Not low, high.", "High, not low.", "No, make it high.", "It is the worst kind."):
            self.assertEqual(self.fill(said, (said, "sev", "B")), {"sev": "3"}, said)
        fields, _ = h.read_fields([{"id": "c", "label": "Class", "type": "radio", "options": ["Economy", "Premium economy", "Not decided"]}, {"id": "k", "label": "Skills", "type": "many", "options": ["Go", "SQL"]}])
        got = lambda said, f, v: [x["value"] for x in h.fill(fields, said, lambda *_: [{"said": said, "field": f, "value": v}], TODAY)[0]]
        self.assertEqual([got("premium economy", "F1", v) for v in "AB"], [[], ["Premium economy"]], "a longer name is not also the shorter one")
        self.assertEqual(got("class not decided", "F1", "C"), ["Not decided"], "the not is part of its name")
        self.assertEqual((got("Go but not SQL", "F2", "A, B"), got("Go but not SQL", "F2", "A")), ([], [["Go"]]))

    def test_a_long_list_is_answered_by_number_after_the_letters_run_out(self):
        names = [f"Country {chr(65 + n)}" for n in range(26)] + ["Kenya", "Nepal"]
        def got(options, said, value):
            fields, _ = h.read_fields([{"id": "c", "label": "Country", "type": "select", "options": options}])
            return [f["value"] for f in h.fill(fields, said, lambda *_: [{"said": said, "field": "F1", "value": value}], TODAY)[0]]
        self.assertEqual([got(names, "Kenya", v) for v in ("27", "Kenya")], [["Kenya"]] * 2)
        numbered = [{"value": str(n), "label": name} for n, name in enumerate(names)]
        self.assertEqual(got(numbered, "Kenya", "27"), ["26"], "the page's own number for Nepal is 27, which the model never saw")
        minutes = [str(n) for n in range(60)]
        self.assertEqual([got(minutes, "thirty minutes", v) for v in ("30", "31", "32")], [["30"], ["30"], []], "the number said, whether the model wrote it or its place")

    def test_a_postal_pin_code_is_not_a_secret(self):
        _, never = h.read_fields([{"id": x, "label": x} for x in ("PIN code", "Pin-code", "PIN", "Card PIN")])
        self.assertEqual(never, ["PIN", "Card PIN"])
        _, never = h.read_fields([{"id": "a", "label": "Bank PIN code"}, {"id": "card_pin_code", "label": "Code"}, {"id": "c", "label": "PIN code", "group": "Your card"}, {"id": "d", "label": "PIN code", "group": "Postcard to"}])
        self.assertEqual(never, ["a", "card_pin_code", "c"], "a bank's or a card's is one")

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

    def test_a_time_counted_back_from_an_hour(self):
        # "To" counts back from the hour that was named, so am and pm belong to that hour and a part of the day to the time itself.
        for said, want in {"quarter to one": "12:45", "ten to one": "12:50", "twenty five to one": "12:35", "quarter to one PM": "12:45", "quarter to one in the afternoon": "12:45", "quarter to one AM": "00:45",
                           "quarter to one in the morning": "00:45", "quarter to one at night": "00:45", "quarter to twelve": "11:45", "quarter to twelve PM": "11:45", "quarter to 12 pm": "11:45", "quarter to twelve AM": "23:45",
                           "quarter to twelve in the morning": "11:45", "quarter to twelve at night": "23:45", "ten to noon": "11:50", "ten to midnight": "23:50", "half past midnight": "00:30", "half past noon": "12:30",
                           "quarter to two": "13:45", "quarter to seven": "18:45", "quarter to eleven PM": "22:45", "quarter past twelve": "12:15", "quarter past twelve at night": "00:15", "half past twelve at night": "00:30", "half past twelve in the afternoon": "12:30", "noon": "12:00", "from nine to noon": "12:00"}.items():
            self.assertEqual(h.time_of(said), want, said)

    def test_a_minus_and_a_part_of_a_million_count(self):
        for said, want in {"minus five": [-5], "-5": [-5], "negative 2.5": [-2.5], "18-25": [18, 25],
                           "twenty-five": [25], "one point five million": [1500000], "two and a half million": [2500000], "minus one point two five": [-1.25], "the minus sign, five": [5]}.items():
            self.assertEqual(h.numbers(said), want, said)
        self.assertEqual(self.number("Set it to -5.", "-5"), "-5", "the model quoted the number alone")

    def test_the_capitals_of_a_web_address_are_kept(self):
        for said, want in {"https://example.com/ReleaseNotes": "https://example.com/ReleaseNotes", "Example dot com slash ReleaseNotes": "example.com/ReleaseNotes"}.items():
            for wrote in (said, want.lower()):
                self.assertEqual(h.settle({"kind": "url"}, wrote, said, said, TODAY), want, "the capitals of a page's address count, those of its site do not")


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
