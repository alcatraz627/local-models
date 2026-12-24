#!/usr/bin/env python3
"""Checks that spoken words become the right Frontdesk drafts and that no word is ever lost or changed.

A stand-in desk records what it is given, so nothing reaches the real Frontdesk. No model runs.
Run: python3 dictation/tests/test_desk.py
"""
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "dictation"))
import hear_desk as hd  # noqa: E402
import edits  # noqa: E402
import into  # noqa: E402
import cases  # noqa: E402
import names  # noqa: E402
import pipeline  # noqa: E402
import presets  # noqa: E402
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

    def test_also_goes_with_the_card_before_it_only_when_it_names_no_place(self):
        self.assertEqual([c["place"] for c in self.cards("Robo is slow. Also the map is slow. Also do this for robo and the phone app.")], ["chat-bot", "chat-bot", "unsorted"])

    def test_no_word_is_lost_or_changed(self):
        said = "Add a snooze. Also fix the header. It is, um, crooked! Why is robo slow?"
        self.assertEqual(" ".join(c["text"] for c in self.cards(said)), said)


class Command(unittest.TestCase):
    def run_desk(self, *args, broken=False, stops_after=99, tool="hear_desk.py"):
        with tempfile.TemporaryDirectory() as d:
            kept = Path(d) / "kept.jsonl"
            kept.touch()
            fake = Path(d) / "desk"
            fake.write_text(f"""#!{sys.executable}
import json, sys
args = sys.argv[3:]
if {broken}: sys.exit("desk: Frontdesk is not answering")
if args[0] == "projects": print({json.dumps(json.dumps(PROJECTS))})
elif len(open({str(kept)!r}).readlines()) >= {stops_after}: sys.exit("desk: Frontdesk is not answering")
else:
    open({str(kept)!r}, "a").write(json.dumps([sys.argv[1:], sys.stdin.read()]) + "\\n")
    print(json.dumps({{"card": {{"ref": 70}}}}))
""")
            fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
            r = subprocess.run([sys.executable, str(ROOT / "dictation" / tool), *args], capture_output=True, text=True,
                               env=dict(os.environ, LM_DESK=str(fake), LM_DICTATE_HOME=d, LM_HEAR_TIDY="false"), timeout=120)
            self.known = json.loads((Path(d) / "names.json").read_text()) if (Path(d) / "names.json").exists() else None
            return r, [json.loads(line) for line in kept.read_text().splitlines()]

    def test_every_card_is_saved_as_a_draft_and_never_sent(self):
        r, kept = self.run_desk("--text", "Hey Frontdesk, robo should whisper.", "--json")
        got = json.loads(r.stdout)
        self.assertEqual([(c["card"], c["place"], c["text"]) for c in got["cards"]], [("FD-70", "chat-bot", "Robo should whisper.")], r.stderr)
        self.assertEqual(len(kept), 1)
        self.assertEqual((kept[0][0][:4], kept[0][1]), (["--as", "lm hear", "add", "--draft"], "Robo should whisper."))

    def test_fixing_a_word_teaches_a_name_and_only_a_name(self):
        for was, now, want in (("Send it to telk sync now.", "Send it to csync now.", ["csync"]), ("Ask see sync now.", "Ask csync now.", ["csync"]), ("I don't use any desk now.", "I don't use AnyDesk now.", ["AnyDesk"]),
                               ("The diploma failed.", "The deploy failed.", []), ("Tell sys monitor.", "Tell sys-monitor.", ["sys-monitor"]), ("Ask Olama.", "Ask Ollama.", ["Ollama"]),
                               ("Send it to Ana.", "Send it to bfb.", []), ("It is fine.", "It is fine. Ship it.", []), ("Run slash plan.", "Run /plan.", []), ("See telk sync's log.", "See csync's log.", ["csync"])):
            self.assertEqual(names.fixed(was, now), want, (was, now))
        for was, now in (("We are done here.", "We're done here."), ("I will check it.", "I'll check it."), ("You can do it.", "You can't do it."), ("I think your right.", "I think you're right."),
                         ("Do not merge it.", "Do NOT merge it."), ("Wait 15 seconds.", "Wait 50 seconds."), ("A read only view.", "A read-only view."), ("The query are slow.", "The queries are slow."),
                         ("Call at 2pm.", "Call at 3pm.")):
            self.assertEqual(names.fixed(was, now), [], (was, now))
        self.assertEqual(names.fixed("Look at the logs.", "Look at the blogs.", []), [], "a word the Mac knows is no name")
        self.assertEqual(names.fixed("Ask see sync.", "Ask csync.", ["csync"]), ["csync"])

    def test_a_learned_name_is_saved_once_and_can_be_taken_back(self):
        with tempfile.TemporaryDirectory() as d:
            env = dict(os.environ, LM_SETTINGS_FILE=d + "/settings.toml", LM_DICTATE_HOME=d, NO_COLOR="1")
            def run(*args):
                return json.loads(subprocess.run([sys.executable, str(ROOT / "dictation" / "names.py"), *args, "--json"], capture_output=True, text=True, env=env, timeout=60).stdout)
            before = run()["saved"]
            self.assertEqual(run("--was", "Ask Olama.", "--now", "Ask Ollama.")["learned"], ["Ollama"])
            self.assertEqual(run("--was", "ask a llama", "--now", "ollama")["learned"], [], "the same name without its capital")
            self.assertEqual(run()["saved"], [*before, "Ollama"])
            got = run("--was", "Ask ollama.", "--now", "Ask OLlama.")
            self.assertEqual((got["learned"], got["replaced"], run()["saved"]), (["OLlama"], {"OLlama": "Ollama"}, [*before, "OLlama"]))
            run("--forget", "OLlama", "--restore", "Ollama")
            self.assertEqual(run()["saved"], [*before, "Ollama"], "undo brings the older spelling back")
            run("--forget", "Ollama")
            self.assertEqual(run()["saved"], before)

    def test_words_are_fitted_to_where_they_go(self):
        slack, search, line = {"app": "com.tinyspeck.slackmacgap"}, {"role": "AXTextField", "label": "Address and search bar"}, {"app": "com.apple.finder", "role": "AXTextField"}
        for field, said, want in (({}, "The tabs. It works.", "The tabs. It works."), (slack, "The tabs. It works.", "The tabs. It works"), (slack, "Does it work?", "Does it work?"), (slack, "Wait...", "Wait..."), (slack, "Meet at 5 p.m.", "Meet at 5 p.m."),
                                  (search, "Weather in Pune.", "weather in Pune"), (search, "Ollama release notes.", "Ollama release notes"), (search, "I am late.", "I am late"),
                                  ({"role": "AXTextArea"}, "First new line second.", "First\nSecond."), (line, "First new line second.", "First new line second."), (slack, "First new line second.", "First\nSecond")):
            self.assertEqual(into.fitted(said, field), want, (field, said))

    def test_what_is_selected_is_quoted_only_when_asked(self):
        field = {"app": "com.mitchellh.ghostty", "role": "AXTextArea", "selected": "    if slow:\n        wait()   \n\n    done\n"}
        self.assertEqual(into.fitted("About this, why does it wait?", field), "> if slow:\n>     wait()\n>\n> done\n\nWhy does it wait?")
        for said in ("On this, I agree.", "About this bug, it is back.", "Tell me about this. Now."):
            self.assertEqual(into.fitted(said, field), said)
        self.assertEqual(into.fitted("About this, why?", {}), "About this, why?", "nothing is selected")
        long = into.fitted("About this: shorten it.", dict(field, selected="x\n" * 500)).splitlines()
        self.assertEqual((len(long), long[40]), (43, "> ..."))
        self.assertEqual(into.fitted("About this, slash plan", dict(field, selected="run slash plan")), "> run slash plan\n\n/plan", "the quote itself is left as it is")

    def test_a_quoted_selection_never_sends_the_words_to_frontdesk(self):
        field = json.dumps({"role": "AXTextArea", "selected": "Frontdesk: the card list is slow"})
        r, kept = self.run_desk("--text", "About this, why is it slow?", "--if-called", "--json", "--field", field)
        got = json.loads(r.stdout)
        self.assertEqual((got["text"], "cards" in got, kept), ("> Frontdesk: the card list is slow\n\nWhy is it slow?", False, []))

    def test_words_are_followed_while_the_recording_grows(self):
        """Two sentences with a pause, written to disk a bit at a time. Each finished one is read once, the open one again and
        again, and it ends by itself. The stand-in model says how many seconds it was given."""
        code = """
import sys, threading, time, wave, json
import numpy as np
sys.path[:0] = [sys.argv[1] + "/dictation", sys.argv[1] + "/lib"]
import follow
follow.LOOK, follow.AGAIN, follow.GONE = 0.02, 0.05, 1.5
tone = (np.sin(np.arange(16000 * 2) / 8) * 8000).astype(np.int16)
sound = np.concatenate([np.zeros(8000, np.int16), tone, np.zeros(24000, np.int16), tone]).tobytes()
w = wave.open(sys.argv[2], "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.close()
def grow():
    with open(sys.argv[2], "ab", buffering=0) as f:
        for i in range(0, len(sound), 3201):        # an odd size, so a sample is split between two looks
            f.write(sound[i:i + 3201]); time.sleep(0.02)
threading.Thread(target=grow).start()
said = []
follow.follow(sys.argv[2], "", said.append, lambda audio, names: f"{len(audio) / 16000:.0f}s.")
print(json.dumps([r["words"] for r in said]))
"""
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([str(ROOT / ".venv" / "bin" / "python"), "-c", code, str(ROOT), d + "/a.wav"], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        said = json.loads(r.stdout)
        self.assertEqual(said[-1], "3s. 2s", "the first sentence with its pause, then the open one with no full stop")
        self.assertIn("1s", said, "the open sentence shows before it ends")

    def tidied(self, text, *said):
        """The words after the edits, when the model answers with SAID: (kind, old, new, cut)."""
        asked = []
        found = edits.edits(text, lambda t: asked.append(t) or [dict(zip(("kind", "old", "new", "cut"), s)) for s in said])
        return edits.splice(text, found), bool(asked)

    def test_a_change_of_mind_is_carried_out(self):
        for text, said, want in (
                ("Do 10 iterations, 10 variants of it, and let me pick. Actually, make that 9 variants.", ("changed", "10 variants", "9 variants", "Actually, make that 9 variants."), "Do 10 iterations, 9 variants of it, and let me pick."),
                ("Put it in the footer, no, the header, and make it bold.", ("changed", "in the footer", "the header", ", no, the header"), "Put it in the header, and make it bold."),
                ("Keep it under 200 words. Or rather 150.", ("changed", "under 200 words", "150", "Or rather 150."), "Keep it under 150 words."),
                ("On the left side. Hmm, no, the right side, near the clock.", ("changed", "the left side", "the right side", ", no, the right side"), "On the right side, near the clock."),
                ("Close the tabs and the windows. Actually don't close the windows.", ("changed", "the windows", "", "Actually don't close the windows."), "Close the tabs."),
                ("So, basically, it works.", ("filler", "basically", "", ""), "So, it works.")):
            self.assertEqual(self.tidied(text, said)[0], want)

    def test_only_the_words_that_differ_are_marked(self):
        text = "Give me 10 versions of the header, so I can pick. Actually, make that 9 versions of the header."
        found = edits.edits(text, lambda t: [{"kind": "changed", "old": "10 versions of the header", "new": "9 versions of the header", "cut": "Actually, make that 9 versions of the header."}])
        a, b, now = found[0]["spans"][0]
        self.assertEqual((text[a:b], now, edits.splice(text, found)), ("10", "9", "Give me 9 versions of the header, so I can pick."))

    def test_an_edit_that_loses_or_invents_something_is_refused(self):
        for text, said in (("We need three tabs. Make that four, add about.", ("changed", "three", "four", "Make that four, add about.")),
                           ("Use the blue one. Actually, make that green.", ("changed", "blue one", "purple one", "Actually, make that green.")),
                           ("By notes, I mean the audio, so keep it.", ("changed", "notes", "the audio", "I mean the audio")),
                           ("Set it to 30. No, 60.", ("changed", "40", "60", "No, 60.")), ("Set it to 30. No, 60.", ("changed", "30", "60", "No, 90.")),
                           ("I mean it, do not touch the phone.", ("filler", "I mean", "", "")), ("Actually, that works.", ("changed", "that works", "", "Actually, that works."))):
            self.assertEqual(self.tidied(text, said)[0], text, said)
        self.assertEqual(self.tidied("> Use the red one, sorry.\n\nWhy?", ("changed", "red", "blue", "sorry"))[0][:9], "> Use the", "a quote is somebody else's words")

    def test_things_counted_out_or_announced_become_a_numbered_list(self):
        def laid(text, items, after="", changes=(), **how):
            return edits.splice(text, edits.edits(text, lambda t: list(changes), lambda t: {"items": items, "after": after}, **how))
        for text, items, after, want in (
                ("So the first thing is the tabs are wide. The other issue, the icons are gone. And the last thing is that it jumps.", ["the first thing is the tabs", "The other issue, the icons", "And the last thing is that it"], "",
                 "1. The tabs are wide\n2. The icons are gone\n3. It jumps"),
                ("Two things. The search is slow, and can you make the box bigger? Thanks for that.", ["The search is slow", "can you make the box"], "Thanks for that",
                 "Two things.\n1. The search is slow\n2. Can you make the box bigger?\n\nThanks for that.")):
            self.assertEqual(laid(text, items, after), want)
        for text, items, after, want in (
                ("The first thing I want is a dark mode. Next up is the slow search.", ["The first thing I want", "Next up is the slow"], "", "1. A dark mode\n2. The slow search"),
                ("Step one, write a test. Step two, fix it. And then tell me.", ["Step one, write a test", "Step two, fix it"], "And then tell me.", "1. Write a test\n2. Fix it\n3. Tell me"),
                ("Let me list it. A, the docs are old. B, the build is slow.", ["A, the docs are", "B, the build is"], "", "Let me list it.\n1. The docs are old\n2. The build is slow")):
            self.assertEqual(laid(text, items, after), want)
        text, change = "First thing, move it left. Actually, make that right. Second thing, hide the date.", {"kind": "changed", "old": "left", "new": "right", "cut": "Actually, make that right."}
        self.assertEqual(laid(text, ["First thing, move it", "Second thing, hide"], changes=[change]), "1. Move it right.\n2. Hide the date")
        for text, items in (("Can you rename it? Also, is the menu too fast? Also check the phone width.", ["Can you rename it", "Also, is the menu", "Also check the phone"]),       # talk, not a list
                            ("Do the two things you suggested, then push it, and tell the others about it.", ["then push it", "tell the others"]),
                            ("Three things. The search is slow, and the box is too small for it.", ["The search is slow", "the box is too small"]),                                    # one is missing
                            ("Two things. The search is slow, and the box is too small for it.", ["The search is slow", "the button is too small"])):                              # one was never said
            self.assertEqual(laid(text, items), text)
        said = "The first thing you broke is the header. The second thing I hate is the footer."
        self.assertEqual(laid(said, ["The first thing you broke", "The second thing I hate"]), said, "broke and hate are not words that announce an item")
        with unittest.mock.patch.object(names, "known", lambda: "phone-app, robo"):
            self.assertEqual(laid("First thing, robo is slow today. Second thing, /plan the next one.", ["First thing, robo is", "Second thing, /plan the"]), "1. robo is slow today\n2. /plan the next one")
        self.assertNotIn("\n", laid("Two things. The search is slow, and the box is too small.", ["The search is slow", "the box is too small"], lines=False), "a box of one line")

    def test_a_number_or_an_address_is_typed_to_the_letter(self):
        for said, want in (("Nine eight seven six five four three two one zero.", "9876543210"), ("Four one five, five five five oh one three two.", "4155550132"),
                           ("Plus nine one nine eight double seven five four triple zero one.", "+919877540001"), ("The code is four eight two nine one six.", "The code is 482916."),
                           ("Ninety eight seventy six five four three two one zero.", "9876543210"), ("Call me on nine eight seven six five four after six.", "Call me on 987654 after six."),
                           ("987-654-3210.", "9876543210"), ("Nine eight seven.", "987"), ("sam.lee@example.com.", "sam.lee@example.com"),
                           ("My email is joe underscore park twenty four at gmail dot com.", "My email is joe_park24@gmail.com."), ("Sam dot lee at example dot com.", "sam.lee@example.com")):
            self.assertEqual(sn.exact(said), want)
        for said in ("One, two, three, four, testing.", "Ten, nine, eight, seven, six, five.", "I have two or three questions about five people.", "Use five workers. No, not ten.",
                     "In nineteen ninety eight we had two.", "Set it to twenty five.", "Two hundred.", "Call me on 987-654-3210 after 6.", "It is version 1.2.3 and 4 5 6 7 of them.",
                     "Meet me at example dot com.", "Look at the dot in the corner.", "I need one two inch pipe.", "3.5.", "9 p.m.", "Meet at 10, 11, 12 or 13.", "The four 0904 builds.", "2, 2, 2", "Okay."):
            self.assertEqual(sn.exact(said), said)

    def test_items_of_one_word_are_a_list_once_three_are_counted_out(self):
        for text, items, want in (("Shopping list. First, milk. Second, bread. Third, eggs.", ["First, milk", "Second, bread", "Third, eggs"], "Shopping list.\n1. Milk\n2. Bread\n3. Eggs"),
                                  ("The second one is dark, the third one is fine, and the last one is broken.", ["The second one is", "the third one is", "and the last one is"],
                                   "The second one is dark, the third one is fine, and the last one is broken."),
                                  ("First, milk. Second, bread.", ["First, milk", "Second, bread"], "First, milk. Second, bread.")):
            self.assertEqual(edits.splice(text, edits.edits(text, lambda t: [], lambda t: {"items": items, "after": ""})), want)

    def test_a_long_message_is_asked_about_around_the_change(self):
        text = "The floor has to dry for two days. " * 6 + "The plumber comes on Tuesday. No, on Wednesday. " + "The shelves are for later. " * 6
        asked = []
        def ask(part):
            asked.append(part)
            return [{"kind": "changed", "old": "on Tuesday", "new": "on Wednesday", "cut": "No, on Wednesday."}]
        got = edits.splice(text, edits.edits(text, ask, lambda t: {"items": [], "after": ""}))
        self.assertIn("The plumber comes on Wednesday. The shelves", got)
        self.assertEqual(asked, ["The floor has to dry for two days. The plumber comes on Tuesday. No, on Wednesday. The shelves are for later."])

    def test_two_questions_to_a_model_that_hangs_share_one_limit(self):
        text = "Two things. The search is slow, and the box is too small. Actually, make that big."
        with unittest.mock.patch.object(edits, "LONGEST", 0.3):
            started = time.monotonic()
            self.assertEqual(edits.edits(text, lambda t: time.sleep(2), lambda t: time.sleep(2)), [])
        self.assertLess(time.monotonic() - started, 0.6)

    def test_only_what_was_said_twice_by_accident_goes(self):
        for text, want in (("Can we make, can we make the the header blue?", "Can we make the header blue?"), ("The second time I ran it, it was faster.",) * 2, ("It is very, very slow, no, no way.",) * 2):
            self.assertEqual(edits.splice(text, edits.by_rule(text)), want)

    def test_an_order_is_never_turned_round_or_a_rule_narrowed(self):
        """Every one of these was typed as the opposite, or as less, of what was said."""
        for text, said in (("Push it to main. Actually, don't push it.", ("changed", "to main", "", "Actually, don't push it.")),
                           ("Restart it on staging. Actually, don't restart it.", ("changed", "Restart it", "", "Actually, don't restart it.")),
                           ("If the tests fail, do not merge. Actually, never merge without asking.", ("changed", "do not merge", "never merge without asking", "Actually, never merge without asking.")),
                           ("If it breaks, tell me. Actually, tell me either way.", ("changed", "tell me", "tell me either way", "Actually, tell me either way.")),
                           ("Push it to main. Actually, don't push it.", ("changed", "Push it to main", "Push it", "Actually, don't push it.")),
                           ("Use 5 workers. No, not 10.", ("changed", "5", "10", "No, not 10.")),
                           ("Use 5 workers. No, not 10.", ("changed", "5 workers", "10 workers", "No, not 10.")),
                           ("Use 5 workers. No, not 10.", ("changed", "5", "10", "No,"))):
            self.assertEqual(self.tidied(text, said)[0], text)
        self.assertEqual(self.tidied("Use 5 workers. No, 10, not for the tests.", ("changed", "5", "10", "No, 10,"))[0], "Use 10 workers, not for the tests.", "a not about something else stops nothing")

    def test_an_order_not_to_scratch_something_takes_nothing_back(self):
        for said in ("Keep the header. Don't scratch that.", "Keep the header and do not scratch that.", "Keep the header. Never scratch that.", "Keep the header. Do not ever scratch that.", "Keep the header. Don't actually scratch that."):
            self.assertEqual(sn.as_typed(said, []), said)
        self.assertEqual(sn.as_typed("Keep the header. Mail is sent scratch that.", []), "Keep the header.")
        self.assertEqual(sn.as_typed("Do not push it. Scratch that. Push it.", []), "Push it.")

    def test_the_change_lands_on_the_thing_it_names(self):
        text, cut = "Set the width to 10 and the height to 10. ", "Actually, make the {} 12."
        for name, want in (("width", "Set the width to 12 and the height to 10."), ("height", "Set the width to 10 and the height to 12.")):
            self.assertEqual(self.tidied(text + cut.format(name), ("changed", "10", "12", cut.format(name)))[0], want)
        self.assertEqual(self.tidied("Use five workers. No, make it ten.", ("changed", "five", "ten", "make it ten."))[0], "Use ten workers.", "the No goes with it")
        self.assertEqual(self.tidied("Use five workers. Sam said no, make it ten.", ("changed", "five", "ten", "make it ten."))[0], "Use ten workers. Sam said no.", "his No stays")
        text = "Set the width to 10 and the height to 20. Actually, make the width 12."
        self.assertEqual(self.tidied(text, ("changed", "20", "12", "Actually, make the width 12."))[0], text, "20 is the height")

    def test_what_was_taken_back_is_listed_with_its_undo(self):
        text = "1. Fix the tabs\n2. Delete the logs. No, scratch that.\n3. Run it"
        found = edits.edits(text, lambda t: [])
        self.assertEqual(([e["kind"] for e in found], edits.splice(text, found)), (["back"], "1. Fix the tabs\n2. Run it"))
        self.assertEqual(into.fitted("Fix it. Scratch that. Go.", {}, back=False), "Fix it. Scratch that. Go.", "left for the panel to list")

    def test_the_model_is_asked_only_when_there_is_a_sign_of_a_change(self):
        self.assertEqual(self.tidied("The the panel is too wide, and it is very, very slow."), ("The panel is too wide, and it is very, very slow.", False))
        self.assertEqual(self.tidied("Call an open sub agent for this."), ("Call an Opus sub agent for this.", False))
        for said in ("Close all the open sub agents.", "Update the docs, the docs folder, and the tests.", "What it is is a bug.", "Log in in the morning."):
            self.assertEqual(self.tidied(said)[0], said)
        self.assertEqual(self.tidied("Wait for the build, then push it."), ("Wait for the build, then push it.", True))
        with unittest.mock.patch.dict(os.environ, OLLAMA_HOST="http://127.0.0.1:9"):
            self.assertEqual(edits.edits("Set it to 30. No, 60."), [], "no model, no change and no error")

    def test_a_model_server_that_stopped_by_itself_is_started_again(self):
        started, reply = [], io.BytesIO(json.dumps({"message": {"content": '{"edits": [{"kind": "changed", "old": "30", "new": "60", "cut": "No, 60."}]}'}}).encode())
        def ask(request, timeout):
            if not started:
                raise urllib.error.URLError(ConnectionRefusedError(61, "Connection refused"))
            return reply
        with unittest.mock.patch.dict(os.environ), unittest.mock.patch.object(edits.urllib.request, "urlopen", ask), \
                unittest.mock.patch.object(edits, "start_server", lambda: started.append(1)):
            os.environ.pop("OLLAMA_HOST", None)
            text = "Set it to 30. No, 60."
            self.assertEqual((edits.splice(text, edits.edits(text)), started), ("Set it to 60.", [1]))

    def test_a_card_stays_on_one_line(self):
        r, _ = self.run_desk("--text", "Hey Frontdesk, robo should whisper. New line. Quietly.", "--if-called", "--json")
        self.assertNotIn("\n", json.loads(r.stdout)["cards"][0]["text"])

    def test_it_looks_up_the_names_of_projects_and_agents(self):
        self.run_desk("--look-up", tool="names.py")
        self.assertEqual(self.known, ["phone-app", "chat-bot", "robo-opus"], "not cb, too short to be told from a word, nor the folder of every project")
        self.run_desk("--look-up", tool="names.py", broken=True)
        self.assertIsNone(self.known, "nothing is written when Frontdesk is down")
        got = names.in_use({"projects": [{"slug": "csync", "live": [{"alias": "csync-0975c694"}, {"alias": "cx-demo"}, {"alias": "opus"}, {"alias": "gcc-work"}]}],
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


    def test_when_the_desk_stops_halfway_only_the_rest_comes_back(self):
        """The drafts it made are named, so that sending the words again does not make them twice."""
        said = "Hey Frontdesk, robo should whisper. Also buy milk. Also call Sam."
        r, kept = self.run_desk("--text", said, "--json", stops_after=1)
        got = json.loads(r.stdout)
        self.assertEqual((r.returncode, got["ok"], [c["card"] for c in got["cards"]], got["text"], got["said"]), (10, False, ["FD-70"], "Also buy milk. Also call Sam.", said))
        self.assertEqual([words for _, words in kept], ["Robo should whisper."])

    def test_words_are_fitted_again_without_hearing_them_again(self):
        """What the app asks for when another app came to the front: the first app's selection and preset are gone."""
        heard = json.dumps({"text": "About this, use Postgres. Now.", "heard": {"english": "About this, use Postgres. Now.", "names": "About this, use PostGIS. Now."}})
        r, _ = self.run_desk("/no/such/recording.wav", "--heard", heard, "--if-called", "--json", "--field", '{"app": "com.tinyspeck.slackmacgap"}')
        got = json.loads(r.stdout)
        self.assertEqual((got["text"], got["flow"]["preset"], got["flow"]["steps"][0]["other"]), ("About this, use Postgres. Now", "messages", "About this, use PostGIS. Now."))


class Pipeline(unittest.TestCase):
    """The one path the key, the tests and the pictures share."""
    MIND = {"kind": "changed", "old": "three", "new": "four", "cut": "Actually, four."}

    def run_it(self, text, *said, app="com.mitchellh.ghostty", english=None, **field):
        with unittest.mock.patch.object(presets, "KEPT", Path("/nonexistent")):
            return pipeline.run({"text": text, **({"heard": {"names": text, "english": english}} if english else {})}, {"app": app, **field},
                                ask=(lambda t: list(said), lambda t: {"items": [], "after": ""}))

    def test_every_change_points_at_the_words_it_came_from(self):
        got = self.run_it("First point, ask csync at three. Secondly, run slash compact. Actually, four.", self.MIND, english="First point, ask C sync at three. Secondly, run slash compact. Actually, four.")
        self.assertEqual(got["text"], "1. Ask csync at four\n2. Run /compact.")
        heard = got["steps"][0]["text"].split()
        at = [(s["id"], " ".join(heard[c["from"]:c["to"]]), c["now"].strip()) for s in got["steps"][1:] for c in s["changes"]]
        self.assertEqual(at, [("names", "C sync", "csync"), ("marks", "First point,", "1."), ("marks", "Secondly,", "2."), ("marks", "slash compact.", "/compact."),
                              ("changes", "three.", "four"), ("changes", "Actually, four.", "")])
        self.assertEqual([(w["word"], heard[w["from"]]) for w in got["typed"]][3:6], [("at", "at"), ("four", "three."), ("2.", "Secondly,")], "the new word stands where the old one was said")

    def test_a_word_heard_two_ways_is_offered_and_never_swapped(self):
        def heard(names, english, field=None):
            got = pipeline.run({"text": english, "heard": {"names": names, "english": english}}, field or {}, ask=(lambda t: [], lambda t: None))
            return got, [(got["before"][a:b], now) for e in got["edits"] if e["kind"] == "doubt" for a, b, now in e["spans"]]
        got, doubts = heard("Use Postgres for it. Check the logs, then the quote and the other quote.", "Use PostGIS for it. Check the lags, then the court and the other court.")
        self.assertEqual((got["text"], doubts), ("Use PostGIS for it. Check the lags, then the court and the other court.", [("PostGIS", "Postgres"), ("lags", "logs"), ("court", "quote"), ("court", "quote")]))
        self.assertEqual([e["off"] for e in got["edits"]], [True] * 3, "one line for a word heard the same way twice")
        self.assertEqual(pipeline.edits.splice(got["before"], [{**e, "off": False} for e in got["edits"]]), "Use Postgres for it. Check the logs, then the quote and the other quote.")
        self.assertEqual([(c["from"], c["to"], c["was"]) for c in got["steps"][0]["changes"]][:2], [(1, 2, "PostGIS"), (6, 7, "lags")])
        # The same words written another way, a small word, a word that is no word, and one that a mark used up.
        for names, english in (("Make it twenty four pop ups, I do not mind.", "Make it 24 pop-ups, I don't mind."), ("Put it in the box", "Put it on a box"), ("Check the lugz.", "Check the logs."),
                               ("Fix it new lime then push.", "Fix it new line then push."), ("Uh, check it.", "Check it.")):
            self.assertEqual(heard(names, english)[1], [], english)

    def test_a_preset_says_what_is_written(self):
        said = "Um, see you at three. Actually, four."
        self.assertEqual(self.run_it(said, self.MIND)["text"], "See you at four.")
        self.assertEqual(self.run_it(said, self.MIND, app="com.tinyspeck.slackmacgap")["text"], "See you at four", "no full stop at the end of a message, changed or not")
        with unittest.mock.patch.object(presets, "pick", lambda app: next(p for p in presets.BUILT_IN if p["id"] == "asis")):
            self.assertEqual(self.run_it(said, self.MIND)["text"], said)

    def test_presets_are_changed_and_put_back(self):
        with tempfile.TemporaryDirectory() as d, unittest.mock.patch.object(presets, "KEPT", Path(d) / "presets.json"):
            presets.change("writing", "apps", "com.apple.Notes, com.tinyspeck.slackmacgap")
            self.assertEqual((presets.pick("com.tinyspeck.slackmacgap")["id"], presets.pick("com.apple.mail")["id"], presets.pick("x.y")["id"]), ("writing", "usual", "usual"))
            self.assertNotIn("com.tinyspeck.slackmacgap", next(p for p in presets.every() if p["id"] == "messages")["apps"], "an app is in one preset")
            presets.KEPT.write_text('{"use": "nonsense", "presets": {"prompts": {"tidy": "yes"}}}')
            self.assertTrue(presets.pick("com.mitchellh.ghostty")["tidy"] is True, "a broken file changes nothing")

    def test_a_kept_sentence_is_run_and_replaced(self):
        with tempfile.TemporaryDirectory() as d, unittest.mock.patch.object(cases, "MINE", Path(d) / "cases.jsonl"):
            first = cases.add("Run slash compact.", "run it")
            again = cases.add("Run slash compact.", "Run /compact.")
            self.assertEqual((first["id"], len(cases.read(cases.MINE, True))), (again["id"], 1))
            self.assertTrue(cases.run(again)["ok"])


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
                "Two asks. First point, the tabs. Second, the icons. And third point, how? End list. Thanks.": "Two asks.\n1. The tabs\n2. The icons\n3. How?\n\nThanks.",
                "First line, check the logs. Second line, restart it.": "Check the logs\nRestart it",
                "First point, fix the tabs. Secondly, the icons. Third is, third is what is missing?": "1. Fix the tabs\n2. The icons\n3. What is missing?",
                "Do these. 1. The tabs are wrong. 2. The icons are missing.": "Do these.\n1. The tabs are wrong\n2. The icons are missing",
                "One, the tabs. Two, the icons. End list. Then push.": "1. The tabs\n2. The icons\n\nThen push.",
                "Stop, open parain only on the Mac, close parain, and wait.": "Stop (only on the Mac), and wait.",
                "Put quote nothing heard unquote on it.": 'Put "nothing heard" on it.', "From idle arrow armed arrow listening.": "From idle -> armed -> listening.",
                "This is all caps not optional.": "This is NOT optional.", "Check PR number 471, FD75 and VER230.": "Check PR #471, FD-75 and VER-230.",
                "Send it to Sam. Scratch that. Send it to Ana.": "Send it to Ana.", "Fix it. Delete the logs. No, wait. Scratch that.": "Fix it.",
                "Do not push, and email Sam. Scratch that, email Ana.": "Do not push, and email Ana.", "Fix it and email Sam. Scratch that. Run it.": "Fix it. Run it.",
                "Send it to Sam scratch that send it to Ana.": "Send it to Ana.", "First point, the tabs. Second is the icons.": "1. The tabs\n2. The icons",
                "Make a list. Point one, the tabs. Point two, the icons. And point 3, the docs.": "Make a list.\n1. The tabs\n2. The icons\n3. The docs",
                "Point one, the tabs. Point two, the icons. They are small. So, yeah, that is it. Bye.": "1. The tabs\n2. The icons. They are small.\n\nSo, yeah, that is it. Bye.",
                "One, book the hall. Two, order food. It must be hot. Let me know by Friday.": "1. Book the hall\n2. Order food. It must be hot.\n\nLet me know by Friday.",
                "Bring milk, comma. Then bread, comma. I pay.": "Bring milk, then bread, I pay.",
                "Number one, the tabs. Number 2: the icons.": "1. The tabs\n2. The icons", "Go left. New line. Stop.": "Go left.\nStop.", "Uh, can you test, um, that? Uh, yes.": "Can you test that? Yes."}.items():
            self.assertEqual(sn.as_typed(said, self.NAMES), want)

    def test_talking_about_a_mark_is_not_using_it(self):
        for said in ("Add a new line at the end.", "First, open the file. Second, read it.", "First, open the file. Secondly, read it.", "First line is too long. Second line, fine.", "The dropdown arrow is too small and the arrow key does nothing.", "Move the arrow heads and arrow labels.", "Bullet points are missing.",
                     "Scratch that idea off the list.", "Titles in all caps look bad.", "The title is all caps and it is wrong.", "Make it all caps, never bold.", "Add new line after each item.", "It prints new line twice.",
                     "The big arrow and the small arrow differ.", "Make the back arrow big and the next arrow small.", "The open bracket is there but the close bracket is missing.",
                     "I opened the PR 12 days ago.", "Testing, one, two, three.", "You can scratch that send button.", "One tab is wrong. Two are missing.", "Give read slash write access to it.", "It took 1. 5 seconds.", "Uh-huh, that works.",
                     "It typed a full stop instead of a comma. Odd.", "Use a dash, comma, or colon.", "At point one, he left. At point two, she did.", "The point one release is out."):
            self.assertEqual(sn.as_typed(said, self.NAMES + ["write-docs"]), said)

    def test_a_screenshot_is_named_when_there_is_a_recent_one(self):
        with tempfile.TemporaryDirectory() as d:
            shots = [Path(d) / f"{n}.png" for n in ("new", "newer", "old")]
            for p, age in zip(shots, (90, 30, 7200)):
                p.touch()
                os.utime(p, (1e6 - age, 1e6 - age))
            new, newer, old = map(str, shots)
            for said, want in {"Look at this screenshot and fix it.": f"Look at this screenshot ({newer}) and fix it.", "Use my last two screenshots.": f"Use my last two screenshots ({newer}, {new}).",
                               "That screenshot feature is broken.": "That screenshot feature is broken.", "This screenshot's colours are off.": "This screenshot's colours are off.",
                               "Compare these screenshots.": f"Compare these screenshots ({newer}, {new}).", "Take a screenshot of it.": "Take a screenshot of it."}.items():
                self.assertEqual(sn.screenshots(said, d, 1e6), want)
            self.assertEqual(sn.screenshots("Look at this screenshot.", d, 1e6 - 50), f"Look at this screenshot ({new}).", "never one taken after the words were said")
            self.assertEqual(sn.screenshots("Look at this screenshot.", d, 1e6 + 3600), "Look at this screenshot.", "an old one is not the one meant")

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
