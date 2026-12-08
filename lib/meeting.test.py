#!/usr/bin/python3
"""What the meeting name binder promises: a voice gets the name it was clearly seen with, a
lagging tile does not steal a short-speaking voice's name, a split voice can share a name, and a
voice with no clear winner stays a number with a reason.

No video or model: the binder is fed votes directly.
Run: /usr/bin/python3 meeting.test.py
"""
import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("meeting", Path(__file__).resolve().parent / "meeting.py")
meeting = importlib.util.module_from_spec(spec)
spec.loader.exec_module(meeting)


def run(voices_votes, margin=0.6):
    """voices_votes: {voice: [name, ...]}; one turn per vote."""
    segs, votes = [], []
    for voice, names in voices_votes.items():
        for name in names:
            votes.append((len(segs), name))
            segs.append({"speaker": voice, "start": 0, "end": 3, "text": ""})
    return meeting.bind(segs, votes, margin)


class Bind(unittest.TestCase):
    def test_clear_majority_names_the_voice(self):
        out = run({"0": ["Christina Seong"] * 9 + ["Von Villamor"]})
        self.assertEqual(out["0"]["name"], "Christina Seong")

    def test_lagging_tile_gives_way_to_the_voices_own_name(self):
        # Voice 1 speaks in short turns, so the tile often still shows voice 0.
        out = run({"0": ["Christina Seong"] * 20, "1": ["Christina Seong"] * 4 + ["Sai Teja"] * 2})
        self.assertEqual(out["1"]["name"], "Sai Teja")
        self.assertIn("previous speaker", out["1"]["note"])
        self.assertEqual(out["0"]["name"], "Christina Seong")

    def test_split_voice_with_no_other_name_shares_the_name(self):
        # The speaker model split one quiet person into two voices.
        out = run({"0": ["Christina Seong"] * 20, "3": ["Christina Seong"] * 4})
        self.assertEqual(out["3"]["name"], "Christina Seong")

    def test_no_clear_winner_stays_a_number_with_a_reason(self):
        out = run({"2": ["Von Villamor"] * 3 + ["Divyam Singhal"] * 3})
        self.assertIsNone(out["2"]["name"])
        self.assertIn("no clear winner", out["2"]["reason"])

    def test_unseen_voice_has_a_reason(self):
        segs = [{"speaker": "0", "start": 0, "end": 3, "text": ""}, {"speaker": "1", "start": 3, "end": 6, "text": ""}]
        out = meeting.bind(segs, [(0, "A Person"), (0, "A Person")], 0.6)
        self.assertIsNone(out["1"]["name"])
        self.assertIn("no readable label", out["1"]["reason"])

    def test_roster_folds_misreads_and_drops_rare_screen_text(self):
        raw = ["Aakarsh Chopra"] * 20 + ["Aakarsh Choprac", "Aakarsh Chop"] + ["Best Buy QAP Red"] * 2
        roster, fold = meeting.roster_of(raw)
        self.assertEqual(roster, ["Aakarsh Chopra"])
        self.assertEqual(fold["Aakarsh Choprac"], "Aakarsh Chopra")
        self.assertNotIn("Best Buy QAP Red", fold)

    def test_label_reader_refuses_lines_that_are_not_one_name(self):
        self.assertEqual(meeting.label_of([("Christina Seong", 1.0)]), "Christina Seong")
        self.assertIsNone(meeting.label_of([("Export Builder", 1.0), ("Christina Seong", 1.0)]))
        self.assertIsNone(meeting.label_of([("rotors and pads", 1.0)]))


class Quotes(unittest.TestCase):
    ROWS = [{"id": "t0001", "text": "Um, I think we should get rid of, um, the formula thing, like, here."},
            {"id": "t0002", "text": "Okay."},
            {"id": "t0003", "text": "So, let's just clean that up a little bit."}]

    def check(self, line):
        return meeting.check_quotes(line, self.ROWS)

    def test_verbatim_quote_with_a_marked_cut_passes(self):
        out = self.check('She said "get rid of, um, the formula thing... here" (t0001).')
        self.assertEqual(out["quotes_ok"], 1)
        self.assertEqual(out["not_in_cited_turn"], [])

    def test_quote_with_silently_dropped_words_fails(self):
        out = self.check('She said "get rid of the formula thing" (t0001).')
        self.assertEqual(len(out["not_in_cited_turn"]), 1)

    def test_quote_cited_to_the_wrong_turn_fails(self):
        out = self.check('"clean that up a little bit" (t0001).')
        self.assertEqual(len(out["not_in_cited_turn"]), 1)

    def test_a_range_cites_every_turn_between(self):
        out = self.check('"clean that up a little bit" (t0001 to t0003).')
        self.assertEqual(out["quotes_ok"], 1)

    def test_quote_with_no_turn_is_reported(self):
        out = self.check('She said "the formula thing".')
        self.assertEqual(len(out["quoted_without_a_turn"]), 1)


if __name__ == "__main__":
    unittest.main()
