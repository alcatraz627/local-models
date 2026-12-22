#!/usr/bin/env python3
"""Checks that spoken words become the right Frontdesk drafts and that no word is ever lost or changed.

A stand-in desk records what it is given, so nothing reaches the real Frontdesk. No model runs.
Run: python3 dictation/tests/test_desk.py
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "dictation"))
import hear_desk as hd  # noqa: E402
import spoken as sn  # noqa: E402

PROJECTS = {"projects": [
    {"slug": "phone-app", "path": "/w/phone-app", "live": []},
    {"slug": "chat-bot", "path": "/w/chat-bot", "live": [{"alias": "robo-opus"}, {"alias": "cb"}]},
    {"slug": "Code", "path": str(Path.home() / "Code"), "live": []}]}


class Sorting(unittest.TestCase):
    def setUp(self):
        self.table = hd.places(PROJECTS)

    def cards(self, text):
        return hd.sort_words(text, self.table)

    def test_the_places_are_projects_with_what_people_call_them(self):
        self.assertEqual(sorted(self.table), ["chat-bot", "phone-app"], "the folder above every project is not a place")
        self.assertIn("robo", self.table["chat-bot"], "an agent's name stands for the place it works in")
        self.assertEqual(hd.named_place("Send a task to cb about it.", self.table), "chat-bot", "a two-letter name counts after to, in or for")
        self.assertEqual(hd.named_place("The cb radio is loud.", self.table), "")

    def test_only_a_call_to_frontdesk_goes_to_the_desk(self):
        for said in ("Hey Frontdesk, add a snooze.", "Um, okay front desk, add a snooze", "Tell Frontdesk to add a snooze.", "Frontdesk, ah, can you add a snooze?"):
            self.assertTrue(hd.is_for_desk(said), said)
        for said in ("Frontdesk shows the wrong date.", "I told the front desk about it.", "Hey, the Frontdesk page is slow."):
            self.assertFalse(hd.is_for_desk(said), said)
        self.assertEqual(hd.sentences("Hey Frontdesk, add a snooze. It is late."), ["Add a snooze.", "It is late."])

    def test_the_words_say_where_one_thing_ends(self):
        said = {"The backup needs a pause. Also robo talks too much. It repeats itself.": 2,
                "Robo is slow. The phone app needs a clock. Does robo know?": 3,
                "The list should show a count. Maybe only on hover. Not sure yet.": 1,
                "Why is it slow? It was fine last week.": 1, "Okay. Let me think. Three things. Buy milk.": 1}
        for words, count in said.items():
            self.assertEqual(len(self.cards(words)), count, words)

    def test_each_card_gets_its_kind_and_the_place_it_names(self):
        got = [(c["kind"], c["place"]) for c in self.cards("I like the photos. The phone app needs a clock. Also the map is slow. Does robo know?")]
        self.assertEqual(got, [("note", "unsorted"), ("task", "phone-app"), ("task", "phone-app"), ("ask", "chat-bot")])
        self.assertEqual(self.cards("Robo and the phone app disagree.")[0]["place"], "unsorted", "two places named is no answer")

    def test_no_word_is_lost_or_changed(self):
        said = "Add a snooze. Also fix the header. It is, um, crooked! Why is robo slow?"
        self.assertEqual(" ".join(c["text"] for c in self.cards(said)), said)


class Command(unittest.TestCase):
    def run_desk(self, *args, broken=False):
        with tempfile.TemporaryDirectory() as d:
            kept = Path(d) / "kept.jsonl"
            kept.touch()
            fake = Path(d) / "desk"
            fake.write_text(f"""#!{sys.executable}
import json, sys
args = sys.argv[3:]
if {broken}: sys.exit("desk: Frontdesk is not answering")
if args[0] == "projects": print({json.dumps(json.dumps(PROJECTS))})
else:
    open({str(kept)!r}, "a").write(json.dumps([sys.argv[1:], sys.stdin.read()]) + "\\n")
    print(json.dumps({{"card": {{"ref": 70}}}}))
""")
            fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
            r = subprocess.run([sys.executable, str(ROOT / "dictation" / "hear_desk.py"), *args], capture_output=True, text=True,
                               env=dict(os.environ, LM_DESK=str(fake), LM_DICTATE_HOME=d), timeout=120)
            self.known = json.loads((Path(d) / "names.json").read_text()) if (Path(d) / "names.json").exists() else None
            return r, [json.loads(line) for line in kept.read_text().splitlines()]

    def test_every_card_is_saved_as_a_draft_and_never_sent(self):
        r, kept = self.run_desk("--text", "Hey Frontdesk, robo should whisper.", "--json")
        got = json.loads(r.stdout)
        self.assertEqual([(c["card"], c["place"], c["text"]) for c in got["cards"]], [("FD-70", "chat-bot", "Robo should whisper.")], r.stderr)
        self.assertEqual(len(kept), 1)
        self.assertEqual((kept[0][0][:4], kept[0][1]), (["--as", "lm hear", "add", "--draft"], "Robo should whisper."))

    def test_a_card_stays_on_one_line(self):
        r, _ = self.run_desk("--text", "Hey Frontdesk, robo should whisper. New line. Quietly.", "--if-called", "--json")
        self.assertNotIn("\n", json.loads(r.stdout)["cards"][0]["text"])

    def test_it_learns_the_names_of_projects_and_agents(self):
        self.run_desk("--learn-names")
        self.assertEqual(self.known, ["phone-app", "chat-bot", "robo-opus"], "not cb, too short to be told from a word, nor the folder of every project")
        self.run_desk("--learn-names", broken=True)
        self.assertIsNone(self.known, "nothing is written when Frontdesk is down")
        got = hd.names_in_use({"projects": [{"slug": "csync", "live": [{"alias": "csync-0975c694"}, {"alias": "cx-demo"}, {"alias": "opus"}, {"alias": "gcc-work"}]}],
                               "sessions": [{"alias": "sm", "cwd": "/w/sys-monitor"}, {"alias": "audit-every-month", "cwd": "/w/csync"}]}, ["CSync"])
        self.assertEqual(got, ["sys-monitor", "gcc-work"], "saved names, session numbers and models are left out")

    def test_a_dry_run_saves_nothing(self):
        r, kept = self.run_desk("--text", "robo should whisper", "--dry-run")
        self.assertEqual((r.returncode, kept), (0, []), r.stderr)

    def test_words_that_do_not_call_the_desk_come_back_to_be_typed(self):
        r, kept = self.run_desk("--text", "Frontdesk shows the wrong date.", "--if-called", "--json")
        self.assertEqual((json.loads(r.stdout).get("text"), kept), ("Frontdesk shows the wrong date.", []))

    def test_when_the_desk_is_down_the_words_come_back(self):
        r, _ = self.run_desk("--text", "Hey Frontdesk, robo should whisper.", "--json", broken=True)
        got = json.loads(r.stdout)
        self.assertEqual((r.returncode, got["ok"], got["error"], got["text"]), (10, False, "desk_refused", "Hey Frontdesk, robo should whisper."))


class AsTyped(unittest.TestCase):
    NAMES = ["adversarial-review", "skeptical-review", "core-dump", "catchup", "page", "plan", "ui", "ui-loop", "test", "magi", "code-review"]

    def test_a_command_said_aloud_is_written_as_typed(self):
        for said, want in {
                "Also run slash adversarial review on all the screenshots and give it context.": "Also run /adversarial-review on all the screenshots and give it context.",
                "Slash core dump, then slash catch up.": "/core-dump, then /catchup.", "Do a slash sceptical review of this.": "Do a /skeptical-review of this.",
                "Use slash UI loop here.": "Use /ui-loop here.", "Run /adversarial review.": "Run /adversarial-review.", "Try forward slash plan first.": "Try /plan first.",
                "Slash magi: should we?": "/magi: should we?", "Ask ipc equals csync about it.": "Ask ipc=csync about it.", "Run it with dash dash force.": "Run it with --force."}.items():
            self.assertEqual(sn.as_typed(said, self.NAMES), want)

    def test_spoken_marks_become_typed_ones(self):
        for said, want in {
                "Three things new line first, fix it, new line second, push it.": "Three things\nFirst, fix it\nSecond, push it.",
                "Done. New paragraph. Now the rest.": "Done.\n\nNow the rest.",
                "Bullet, check the logs. Bullet, restart it.": "- Check the logs\n- Restart it",
                "Do these. 1. The tabs are wrong. 2. The icons are missing.": "Do these.\n1. The tabs are wrong\n2. The icons are missing",
                "One, the tabs. Two, the icons. End list. Then push.": "1. The tabs\n2. The icons\n\nThen push.",
                "Stop, open parain only on the Mac, close parain, and wait.": "Stop (only on the Mac), and wait.",
                "Put quote nothing heard unquote on it.": 'Put "nothing heard" on it.', "From idle arrow armed arrow listening.": "From idle -> armed -> listening.",
                "This is all caps not optional.": "This is NOT optional.", "Check PR number 471, FD75 and VER230.": "Check PR #471, FD-75 and VER-230.",
                "Send it to Sam. Scratch that. Send it to Ana.": "Send it to Ana.", "Uh, can you test, um, that? Uh, yes.": "Can you test that? Yes."}.items():
            self.assertEqual(sn.as_typed(said, self.NAMES), want)

    def test_talking_about_a_mark_is_not_using_it(self):
        for said in ("Add a new line at the end.", "The dropdown arrow is too small and the arrow key does nothing.", "Move the arrow heads and arrow labels.", "Bullet points are missing.",
                     "Scratch that idea off the list.", "Titles in all caps look bad.", "One tab is wrong. Two are missing.", "Give read slash write access to it.", "It took 1. 5 seconds.", "Uh-huh, that works."):
            self.assertEqual(sn.as_typed(said, self.NAMES + ["write-docs"]), said)

    def test_a_path_is_written_only_when_it_is_there(self):
        with tempfile.TemporaryDirectory() as home:
            (Path(home) / "Code" / "local-models" / "docs").mkdir(parents=True)
            self.assertEqual(sn.paths("Look at tilde slash code slash local models slash docs, please.", Path(home)), "Look at ~/Code/local-models/docs, please.")
            for said in ("Look at tilde slash nowhere slash docs.", "A tilde means home."):
                self.assertEqual(sn.paths(said, Path(home)), said)

    def test_an_ordinary_slash_and_ordinary_words_stay(self):
        for said in ("It is on the home slash page tab.", "Yes slash no is fine.", "Use a back slash plan.", "An adversarial review would help.", "Look in /tmp/page now.",
                     "The slash is too long.", "Slash the prices.", "Open https://a.b/plan please.", "Take a core dump.", "Slash and burn."):
            self.assertEqual(sn.as_typed(said, self.NAMES), said)

    def test_the_real_skills_do_not_catch_ordinary_words(self):
        for said in ("Slash the prices.", "Slash and burn.", "The slash is too long.", "Use a slash between them.", "Put a slash in front of it."):
            self.assertEqual(sn.as_typed(said), said)


if __name__ == "__main__":
    unittest.main()
