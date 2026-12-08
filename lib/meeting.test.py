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

    def test_roster_folds_misreads_and_drops_one_offs(self):
        raw = ["Aakarsh Chopra"] * 20 + ["Aakarsh Choprac", "Aakarsh Chop"] + ["Best Buy QAP Red"]
        roster, fold = meeting.roster_of(raw)
        self.assertEqual(roster, ["Aakarsh Chopra"])
        self.assertEqual(fold["Aakarsh Choprac"], "Aakarsh Chopra")
        self.assertNotIn("Best Buy QAP Red", fold)

    def test_a_repeated_misread_or_first_name_folds_into_the_full_name(self):
        raw = ["Christina Seong"] * 30 + ["Christina Seonc"] * 3 + ["Christina"] * 2
        roster, fold = meeting.roster_of(raw)
        self.assertEqual(roster, ["Christina Seong"])
        self.assertEqual(fold["Christina Seonc"], "Christina Seong")
        self.assertEqual(fold["Christina"], "Christina Seong")

    def test_a_quiet_person_read_twice_still_makes_the_roster(self):
        # On a short clip, someone who spoke in short turns is read only a few times.
        roster, _ = meeting.roster_of(["Christina Seong"] * 24 + ["Sai Teja"] * 2)
        self.assertIn("Sai Teja", roster)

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


class Sweep(unittest.TestCase):
    def test_a_chunk_that_does_not_parse_is_retried_in_halves(self):
        import json
        import tempfile
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            rows = [{"id": f"t{i:04d}", "start": i, "end": i + 1, "voice": "0", "name": "A Person",
                     "text": f"line number {i}"} for i in range(40)]
            (d / "turns.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))

            def stand_in(intent, text, tier, timeout=900):
                # Like the small model stuck repeating a line: long chunks never parse.
                lines = text.splitlines()
                if len(lines) > 25:
                    return {"ok": True, "data": None, "text": "{\"spans\": [", "model": "stand-in"}
                first = lines[0].split()[0]
                return {"ok": True, "model": "stand-in", "data": {"spans": [
                    {"kind": "plan", "turns": [first], "who": "A Person", "about": "", "quote": "line number"}]}}

            real = meeting.ask_q
            meeting.ask_q = stand_in
            try:
                rc = meeting.cmd_candidates(SimpleNamespace(dir=str(d), tier="small", chunk=40, overlap=0))
            finally:
                meeting.ask_q = real
            meta = json.loads((d / "layer2" / "candidates.meta.json").read_text())
            spans = (d / "layer2" / "candidates.jsonl").read_text().splitlines()
            self.assertEqual(rc, 0)
            self.assertEqual(meta["failed_chunks"], [])
            self.assertEqual(len(spans), 2)   # the 40 lines came back as two halves


class Compare(unittest.TestCase):
    def test_terms_from_a_call_notes_ontology(self):
        text = ("## People\n- Tina: Christina Seong; raises asks. slack: U1\n"
                "- AT: Anh-Tuan Bui, goes by AT. heard as: Antoine\n## Customers\n- Winhere: Winhere Brake Parts, a customer.\n")
        terms = meeting.terms_of(text)
        self.assertIn("Tina", terms)
        self.assertIn("Christina Seong", terms)
        self.assertIn("Winhere", terms)
        self.assertNotIn("Antoine", terms)

    def test_a_misheard_term_becomes_one_alias_and_speakers_are_compared(self):
        ours = [("Christina Seong", "let's ship the JEGS PIM demo this week"), ("Aakarsh Chopra", "sure the Winhere export")]
        theirs = [("Christina Seong", "let's ship the jack spin demo this week"), ("Aakarsh Chopra", "sure the veneer export")]
        out = meeting.compare_transcripts(ours, theirs, ["JEGS", "PIM", "JEGS PIM", "Winhere"])
        pairs = {(x["term"], x["heard_as"]) for x in out["aliases"]}
        self.assertEqual(pairs, {("JEGS PIM", "jack spin"), ("Winhere", "veneer")})
        self.assertEqual(out["speaker_agreement"], 1.0)
        self.assertEqual(out["terms"]["Winhere"], {"ours": 1, "theirs": 0})

    def test_mine_proposes_recurring_new_spellings_and_holds_back_common_words(self):
        def call(*aliases):
            return {"aliases": [{"term": t, "heard_as": s, "times": n} for t, s, n in aliases]}
        compares = [("c1", call(("Brightway", "bright way", 4), ("ABE", "A.B.", 2), ("PIM", "pin", 3), ("Kai", "sky", 1))),
                    ("c2", call(("Brightway", "bright way", 1), ("ABE", "a b", 1), ("Kai", "guy", 1))),
                    ("c3", call(("Brightway", "brightly", 1), ("Ravindra", "Ravinder", 1)))]
        onto = "- ABE: a customer. heard as: AB, A B\n- Kai: Kai Moreno; engineer.\n"
        out = meeting.mine_aliases(compares, onto, common=frozenset({"pin", "sky", "brightly"}))
        proposed = {(r["term"], r["heard_as"]) for r in out["propose"]}
        self.assertEqual(proposed, {("Brightway", "bright way")})    # one-offs ("brightly", "Ravinder", "guy") wait
        self.assertEqual([(r["term"], r["heard_as"]) for r in out["common"]], [("PIM", "pin")])
        self.assertEqual(out["known"], 1)                             # "A.B." and "a b" merge into the listed "A B"
        self.assertEqual(out["propose"][0]["calls"], ["c1", "c2"])


if __name__ == "__main__":
    unittest.main()
