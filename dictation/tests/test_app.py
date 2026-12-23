#!/usr/bin/env python3
"""Checks the dictation key: what a press records, and that choosing a key installs the program,
changing it restarts it, and choosing off removes it.

A stand-in launchctl records every call and the LaunchAgents folder is a temp folder, so the real
key is never touched, nothing records and nothing is typed.
Run: python3 dictation/tests/test_app.py
"""
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "dictation"))
import dictate  # noqa: E402
LABEL = "com.alcatraz.gcc-lm-dictate"


class Service(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="lm-dictate-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.calls = os.path.join(self.tmp, "calls.txt")
        self.home = os.path.join(self.tmp, "home")
        self.plist = os.path.join(self.tmp, "agents", LABEL + ".plist")
        state = os.path.join(self.tmp, "running")
        status = json.dumps({"microphone": "refused", "accessibility": False, "ready": True})
        ctl = self.script("launchctl", f'echo "$@" >> {self.calls}\n'
                          f'case "$1" in\n bootstrap) touch {state}; echo \'{status}\' > {self.home}/status.json ;;\n bootout) rm -f {state} ;;\n'
                          f' print) [ -f {state} ] && echo "state = running" || exit 113 ;;\nesac\nexit 0')
        build = self.script("swiftc", f'echo build >> {self.calls}\nprintf "#!/bin/sh\\n" > "$3"; chmod +x "$3"')
        self.settings = os.path.join(self.tmp, "settings.toml")
        self.env = dict(os.environ, LM_DICTATE_AGENTS=os.path.join(self.tmp, "agents"), LM_DICTATE_HOME=self.home,
                        LM_DICTATE_LAUNCHCTL=ctl, LM_DICTATE_BUILD=build, LM_SETTINGS_FILE=self.settings, NO_COLOR="1")
        self.env.pop("LM_HEAR_KEY", None)

    def script(self, name, body):
        p = os.path.join(self.tmp, name)
        with open(p, "w") as f:
            f.write("#!/bin/sh\n" + body + "\n")
        os.chmod(p, 0o755)
        return p

    def lm(self, *args):
        return subprocess.run([os.path.join(ROOT, "bin", "lm"), *args], capture_output=True, text=True, env=self.env, timeout=60)

    def made(self, word):
        if not os.path.exists(self.calls):
            return 0
        with open(self.calls) as f:
            return sum(line.startswith(word) for line in f)

    def test_choosing_a_key_installs_the_program_under_its_own_name(self):
        r = self.lm("hear", "key", "alt+ctrl+Space", "--json")
        out = json.loads(r.stdout)
        self.assertEqual((r.returncode, out["key"], out["running"]), (0, "ctrl+option+space", True), r.stderr)
        with open(self.plist, "rb") as f:
            p = plistlib.load(f)
        self.assertTrue(p["ProgramArguments"][0].endswith("gcc-lm-dictate"), "Login Items must show a named program")
        with open(p["ProgramArguments"][1]) as f:
            c = json.load(f)
        self.assertEqual([(k["code"], k["mods"], k["bare"]) for k in c["keys"]], [(49, ["ctrl", "option"], False)])
        self.assertEqual(len(out["needs"]), 2, out["needs"])
        self.assertEqual((c["types"], c["dock"]), (True, True))
        self.assertFalse(out["stale"])
        with open(os.path.join(self.home, "built-from"), "w") as f:
            f.write("older source")
        self.assertTrue(json.loads(self.lm("hear", "key", "--json").stdout)["stale"], "Settings offers to build it again")

    def test_the_app_under_its_old_name_goes_once_the_new_one_runs(self):
        old = os.path.join(self.home, "Dictation.app")
        os.makedirs(old)
        self.script("trash", f'echo trash >> {self.calls}\nrm -r "$1"')
        self.env["PATH"] = self.tmp + os.pathsep + self.env["PATH"]
        self.lm("hear", "key", "f6")
        with open(os.path.join(self.home, "zdictator.app", "Contents", "Info.plist"), "rb") as f:
            p = plistlib.load(f)
        self.assertEqual((p["CFBundleName"], p["CFBundleIdentifier"]), ("zdictator", LABEL), "a new name, and the id its permissions hang on")
        self.assertEqual((os.path.exists(old), self.made("trash")), (False, 1))

    def test_its_other_settings_restart_it_and_install_nothing_alone(self):
        self.lm("settings", "set", "hear.after", "wait")
        self.assertFalse(os.path.exists(self.plist), "no key, no program")
        self.lm("hear", "key", "f6")
        self.lm("settings", "set", "hear.dock", "off")
        with open(os.path.join(self.home, "config.json")) as f:
            c = json.load(f)
        self.assertEqual((c["types"], c["dock"], self.made("bootstrap")), (False, False, 2))

    def test_the_setting_and_the_command_are_one_key(self):
        self.lm("settings", "set", "hear.key", "right-option")
        self.assertEqual(json.loads(self.lm("hear", "key", "--json").stdout)["key"], "right-option")
        self.lm("hear", "key", "f6")
        self.assertEqual(self.lm("settings", "get", "hear.key").stdout.strip(), "f6")
        self.assertEqual((self.made("bootstrap"), self.made("build")), (2, 1), "a new key restarts it and does not rebuild it")

    def test_several_keys_can_each_start_it(self):
        out = json.loads(self.lm("hear", "key", "fn", "right-option", "--json").stdout)
        self.assertEqual((out["key"], out["shown"]), ("fn, right-option", "fn or right ⌥"))
        with open(os.path.join(self.home, "config.json")) as f:
            self.assertEqual([k["code"] for k in json.load(f)["keys"]], [63, 61])
        self.assertEqual(self.lm("settings", "set", "hear.key", "f6,ctrl+option+space").returncode, 0)
        self.assertEqual(self.lm("hear", "key", "fn", "d").returncode, 2, "one bad key refuses the set")

    def test_the_same_key_again_leaves_it_running(self):
        self.lm("hear", "key", "f6")
        self.lm("hear", "key", "f6")
        self.assertEqual(self.made("bootstrap"), 1)

    def test_building_again_restarts_it_and_a_failed_build_leaves_it_able_to_start(self):
        self.lm("hear", "key", "f6")
        self.assertEqual((self.lm("hear", "key", "restart").returncode, self.made("bootstrap")), (0, 2), "nothing changed, and it still starts again")
        with open(os.path.join(self.home, "built-from"), "w") as f:
            f.write("older source")
        self.env["LM_DICTATE_BUILD"] = self.script("swiftc-bad", "echo 'error: expected }' >&2; exit 1")
        self.assertEqual(json.loads(self.lm("hear", "key", "restart", "--json").stdout)["error"], "build_failed")
        self.assertTrue(os.path.exists(os.path.join(self.home, "config.json")), "the next login starts the app with it")

    def test_off_and_reset_take_it_out_of_login(self):
        for gone in (("hear", "key", "off"), ("settings", "reset", "hear.key"), ("settings", "reset", "all")):
            self.lm("hear", "key", "f6")
            self.assertTrue(os.path.exists(self.plist))
            self.lm(*gone)
            self.assertFalse(os.path.exists(self.plist), gone)
            self.assertFalse(json.loads(self.lm("hear", "key", "--json").stdout)["running"], gone)

    def test_marked_dictations_can_be_read_with_their_notes(self):
        os.makedirs(self.home)
        rows = [{"id": "1", "at": 100, "text": "fine", "to": "Typed", "seconds": 1}, {"id": "2", "at": 200, "text": "Run /plan.", "said": "Run slash plan.", "flag": "", "to": "Typed", "seconds": 2, "audio": "/a.wav"},
                {"id": "3", "at": 300, "text": "x", "flag": "wrong name", "to": "Typed", "seconds": 1}]
        with open(self.home + "/history.jsonl", "w") as f:
            f.write("\n".join(map(json.dumps, rows)))
        got = json.loads(self.lm("hear", "marked", "--json").stdout)["marked"]
        self.assertEqual([(r["note"], r["heard"]) for r in got], [("wrong name", "x"), ("", "Run slash plan.")])

    def test_a_key_you_type_with_is_refused_and_installs_nothing(self):
        for bad in ("d", "cmd+c", "nosuch"):
            r = self.lm("hear", "key", bad)
            self.assertEqual(r.returncode, 2, bad)
        self.assertFalse(os.path.exists(self.plist))


class Rules(unittest.TestCase):
    """What each press does, run in the real program."""

    @classmethod
    def setUpClass(cls):
        if not shutil.which("swiftc"):
            raise unittest.SkipTest("swiftc is not installed")
        cls.tmp = tempfile.mkdtemp(prefix="lm-dictate-")
        cls.program = os.path.join(cls.tmp, "dictate")
        subprocess.run([a for a in dictate.compile_line(cls.program) if a != "-O"], check=True, timeout=300)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def steps(self, events, bare=False):
        """Where each event leaves it: phase/shape+work. `*` is hands free, `?` is no sound yet."""
        r = subprocess.run([self.program, "--replay", events, *(["--bare"] if bare else [])], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.split()

    def ends(self, events, want, why=None, bare=False):
        self.assertEqual(self.steps(events, bare)[-1], want, why)

    def test_holding_the_key_goes_through_every_phase(self):
        self.assertEqual(self.steps("d0 v u2 ok close"),
                         ["armed/floater+record", "listening/floater", "writing/floater+write", "ready/floater", "idle/closed"])

    def test_a_tap_listens_hands_free(self):
        self.assertEqual(self.steps("d0 u0.1 v d5 u5.1"),
                         ["armed/floater+record", "armed*/floater", "listening*/floater", "writing/floater+write", "writing/floater"])
        self.ends("d0 d0.5 d0.6", "armed/floater", "a held key repeats and must not stop the recording")
        self.ends("d0 u0.1 v d5 d5.5 d5.6", "writing/floater", "nor start another one")
        self.ends("click v stop", "writing/floater+write", "the button does what a tap does")

    def test_no_sound_shows_until_there_is_a_voice(self):
        self.ends("d0 quiet", "armed?/floater")
        self.ends("d0 quiet v quiet", "listening/floater")

    def test_a_modifier_used_to_type_is_not_dictation(self):
        self.ends("d0 o0.2", "idle/closed+discard", bare=True)
        self.ends("d0 v o0.5", "listening/floater", "talking has begun, so a stray key must not lose it", bare=True)
        self.ends("d0 o3", "armed/floater", bare=True)
        self.ends("d0 u0.1 o0.5", "armed*/floater", "typing while hands free keeps the recording", bare=True)
        self.ends("d0 o0.2", "armed/floater", "only a modifier can be part of a shortcut")

    def test_escape_keeps_anything_that_was_said(self):
        self.ends("e0", "idle/closed")
        self.ends("d0 e1", "idle/closed+discard", "nobody spoke")
        self.assertEqual(self.steps("d0 v e1 kept rescue ok")[-4:], ["writing/floater+hold", "kept/floater", "writing/floater+write", "ready/floater"])
        self.ends("d0 e4", "writing/floater+hold", "a long one is kept even if no voice was noticed")
        for after in ("close", "d50", "dock"):
            self.assertNotIn("discard", self.steps("d0 v e42 kept " + after)[-1], after)

    def test_talking_again_at_once_is_heard(self):
        self.assertEqual(self.steps("d0 v u2 d2.2 v late u4 ok")[3:],
                         ["armed/floater+record", "listening/floater", "listening/floater", "writing/floater+write", "ready/floater"],
                         "the first words arriving must not end the second recording")
        self.ends("d0 v u2 d2.2 v u4 late", "writing/floater", "nor be shown as its words")

    def test_the_panel_stays_while_it_is_busy_and_after_the_words_come(self):
        for busy in ("d0", "d0 v", "d0 v u2"):
            self.assertEqual(self.steps(busy + " close")[-1], self.steps(busy)[-1].split("+")[0], busy)
        self.ends("d0 u2 ok fade", "ready/floater", "only the owner puts the words away")
        self.ends("d0 u2 ok sent", "ready/floater")

    def test_nothing_heard_goes_back_to_what_was_there(self):
        self.ends("d0 u2 nothing fade", "idle/closed")
        self.ends("floater d0 u2 nothing fade", "idle/floater")
        self.ends("list d0 u2 nothing fade", "idle/list")
        self.ends("d0 broken fade", "problem/floater", "a problem with something to do stays")
        self.ends("d0 u2 kept fade", "kept/floater")

    def test_the_dock_icon_opens_and_closes_the_last_view(self):
        self.assertEqual(self.steps("dock dock floater dock dock"), ["idle/list", "idle/closed", "idle/floater", "idle/closed", "idle/floater"])
        self.assertEqual(self.steps("d0 v dock dock")[-2:], ["listening/list", "listening/floater"], "while it listens a click changes the view, never closes it")

    def test_removing_what_the_panel_shows_opens_the_list_where_it_can_be_undone(self):
        self.ends("d0 v u2 ok removed", "idle/list")
        self.ends("d0 v removed", "listening/floater", "another entry goes, the recording does not")

    def test_trouble_never_touches_a_recording(self):
        self.ends("d0 v trouble", "listening/floater")
        self.ends("list trouble fade", "idle/list")
        self.ends("d0 refused", "refused/floater")

    def rehearse(self, answer, *how):
        """Write a recording with a stand-in lm that gives this answer; the phase, the history and the recordings left."""
        home = tempfile.mkdtemp(dir=self.tmp)
        lm, wav, config = (os.path.join(home, n) for n in ("lm", "said.wav", "config.json"))
        with open(lm, "w") as f:
            f.write(answer.replace("@HOME@", home) if answer.startswith("#!") else "#!/bin/sh\n[ $1 = hear ] && exec sleep 20\n" if answer == "SLOW" else f"#!/bin/sh\n[ $1 = hear ] && cat <<'EOF'\n{answer}\nEOF\nexit 0\n")
        os.chmod(lm, 0o755)
        with open(wav, "wb") as f:
            f.write(b"\0" * 100000)
        if "full" in how:           # a history that cannot be written, as on a full disk
            os.mkdir(home + "/history.jsonl")
        with open(config, "w") as f:
            json.dump({"keys": [], "shown": "fn", "lm": lm, "status": home + "/status", "history": home + "/history.jsonl", "types": False, "dock": False}, f)
        r = subprocess.run([self.program, "--rehearse", config, *([wav, *how] if how else [])], capture_output=True, text=True, timeout=30)
        rows = []
        if os.path.isfile(home + "/history.jsonl"):
            with open(home + "/history.jsonl") as f:
                rows = [json.loads(line) for line in f if line.strip()]
        return r.stdout.strip(), rows, os.listdir(home + "/unwritten"), home, config

    def test_no_answer_loses_a_recording(self):
        for answer, why in (("", "No answer from lm hear"), ("not json", "No answer from lm hear"), ('{"ok": false, "error": "model_failed"}', "Could not read that"),
                            ('{"ok": false, "error": "no_speech"}', "No words found")):
            phase, rows, left, *_ = self.rehearse(answer, "1.5", "voiced")
            self.assertEqual((phase, rows[0]["to"], rows[0]["text"], left), ("kept", why, "", ["rehearsal.wav"]), answer)
            self.assertTrue(os.path.exists(rows[0]["audio"]))
        phase, rows, left, *_ = self.rehearse('{"ok": false, "error": "no_speech"}', "1.5")
        self.assertEqual((phase, rows, left), ("problem", [], []), "a press where nobody spoke leaves nothing")

    def test_an_lm_that_never_answers_is_given_up_on_and_the_recording_kept(self):
        phase, rows, left, *_ = self.rehearse("SLOW", "1", "voiced", "--hurry")
        self.assertEqual((phase, rows[0]["to"], left), ("kept", "Took too long", ["rehearsal.wav"]))

    def test_settings_finds_counts_and_lights_what_it_shows(self):
        out = dict(line.split("|", 1) for line in subprocess.run([self.program, "--settings"], capture_output=True, text=True, timeout=60).stdout.splitlines())
        self.assertEqual((out["theme"], out["size"], out["update"], out["path"]), ("Theme", "Text size", "What’s new", "Files on this Mac"))
        self.assertEqual((out["key"].split(",")[0], out["giraffe"]), ("Keys in the history", ""), "a name that starts with the search comes first")
        self.assertEqual(out["ready"], "2|3|4", "said at 9:00, 9:10, 9:50, 10:15 and 19:00; kept 30 minutes, an hour, and 9 to 11")
        self.assertEqual(out["lit"], "ctrl,d,f5,fn,option|d,f5")
        self.assertEqual(out["wave"], "44|0.06,1.00,0.34,1.00", "the newest is last, and a very long one is no taller than a minute")
        self.assertEqual(out["search"], "0|2|1|2", "picks the newest match, goes back when cleared, and stays on a row the arrows chose")
        self.assertTrue(out["mark"].startswith("…word"), "a match far into a long dictation is brought into view")

    def test_words_are_in_the_history_and_only_then_is_the_recording_let_go(self):
        phase, rows, left, *_ = self.rehearse('{"ok": true, "text": "hello", "artifact": "/runs/1"}', "2", "voiced")
        self.assertEqual((phase, [(r["text"], r["audio"]) for r in rows], left), ("ready", [("hello", "/runs/1/audio.wav")], []))
        self.assertEqual(self.rehearse('{"ok": true, "text": "hello"}', "2", "voiced")[2], ["rehearsal.wav"], "lm kept no copy, so this one stays")
        self.assertEqual(self.rehearse('{"ok": true, "text": "hello", "artifact": "/runs/1"}', "2", "voiced", "full")[2], ["rehearsal.wav"], "the words were not saved, so it stays")
        phase, rows, *_ = self.rehearse('{"ok": false, "error": "desk", "text": "buy milk", "artifact": "/runs/2"}', "2", "voiced")
        self.assertEqual((phase, rows[0]["text"], rows[0]["to"]), ("problem", "buy milk", "On the clipboard"))

    def test_words_said_first_are_typed_first(self):
        slow = """#!/bin/sh
        [ "$1 $2" = "hear desk" ] || exit 0
        case "$3" in *rehearsal.wav) sleep 1.5; echo '{"ok": true, "text": "Do not delete the database."}' ;; *) echo '{"ok": true, "text": "Delete the temporary files."}' ;; esac
        """
        _, rows, *_ = self.rehearse(slow, "2", "voiced", "--then", "second")
        self.assertEqual([r["text"] for r in rows], ["Do not delete the database.", "Delete the temporary files."], "in the order they were said")
        _, rows, *_ = self.rehearse(slow.replace("sleep 1.5", "exit 0"), "2", "voiced", "--then", "second")
        self.assertEqual([(r["id"], r["text"]) for r in rows], [("rehearsal", ""), ("second", "Delete the temporary files.")], "a failed one does not stop the next")

    def test_words_that_land_in_another_app_take_nothing_from_the_first(self):
        """Its selected text and its preset stay behind, and the preset of the app in front counts: here, to wait."""
        fits = f"""#!/bin/sh
        [ "$1 $2" = "hear desk" ] || exit 0
        shift 2
        echo "$@" >> @HOME@/calls
        echo '{{"presets": {{"messages": {{"after": "wait"}}}}}}' > @HOME@/presets.json
        export LM_DICTATE_HOME=@HOME@ LM_HEAR_TIDY=false
        exec {sys.executable} {ROOT}/dictation/hear_desk.py --heard '{{"text": "About this, why is it slow. Now.", "artifact": "/runs/1"}}' "$@"
        """
        field = json.dumps({"app": "com.apple.Notes", "role": "AXTextArea", "selected": "The salary is 90."})
        _, rows, left, *_ = self.rehearse(fits, "2", "voiced", "--field", field, "--front", "com.apple.Notes")
        self.assertEqual((rows[0]["text"], rows[0].get("waits")), ("> The salary is 90.\n\nWhy is it slow. Now.", None))
        _, rows, left, home, _ = self.rehearse(fits, "2", "voiced", "--field", field, "--front", "com.tinyspeck.slackmacgap")
        self.assertEqual((rows[0]["text"], rows[0].get("waits"), rows[0]["flow"]["preset"]), ("About this, why is it slow. Now", True, "messages"))
        self.assertEqual((rows[0]["audio"], left), ("/runs/1/audio.wav", []), "its recording is still known, and let go")
        with open(home + "/calls") as f:
            self.assertEqual(["--heard" in line for line in f], [False, True], "the speech models run once")
        _, rows, *_ = self.rehearse(fits.replace("        exec", """        case "$*" in *--heard*) exit 1 ;; esac\n        exec"""), "2", "voiced", "--field", field, "--front", "com.tinyspeck.slackmacgap")
        self.assertEqual((rows[0]["text"], rows[0]["waits"], rows[0]["audio"]), ("About this, why is it slow. Now.", True, "/runs/1/audio.wav"), "when that fails the words wait as they were heard")

    def test_a_word_put_right_while_frontdesk_works_stays_right(self):
        desk = """#!/bin/sh
        [ "$1 $2" = "hear desk" ] || exit 0
        case "$3" in --text) sleep 0.5; echo '{"ok": true, "text": "x", "cards": [{"card": "FD-70", "place": "csync"}]}' ;; *) echo '{"ok": true, "text": "Ask see sync."}' ;; esac
        """
        _, rows, *_ = self.rehearse(desk, "2", "voiced", "--desk", "Ask csync.")
        self.assertEqual((rows[0]["text"], rows[0]["to"]), ("Ask csync.", "Draft FD-70 · csync"))

    def test_when_frontdesk_stops_halfway_the_row_holds_only_the_rest(self):
        half = '{"ok": false, "error": "desk_refused", "text": "Also buy milk.", "said": "Frontdesk, call Sam. Also buy milk.", "cards": [{"card": "FD-70", "place": "unsorted"}]}'
        want = ("Also buy milk.", "FD-70, the rest on the clipboard", "Frontdesk, call Sam. Also buy milk.")
        phase, rows, *_ = self.rehearse(half, "2", "voiced")
        self.assertEqual((phase, (rows[0]["text"], rows[0]["to"], rows[0]["said"])), ("problem", want))
        words = "Frontdesk, call Sam. Also buy milk."
        later = f"""#!/bin/sh
        [ "$1 $2" = "hear desk" ] || exit 0
        case "$3" in --text) echo '{half}' ;; *) echo '{json.dumps({"ok": True, "text": words})}' ;; esac
        """
        _, rows, *_ = self.rehearse(later, "2", "voiced", "--desk", words)
        self.assertEqual((rows[0]["text"], rows[0]["to"], rows[0]["said"]), want, "sent from the panel")

    def test_a_removed_recording_stays_removed_when_the_app_restarts(self):
        said, *_ = self.rehearse("", "2", "voiced", "--remove")
        self.assertEqual(said.split("\n")[:2], ["undone|1|true", "restarted|0"])

    def test_a_corrected_dictation_keeps_what_was_heard_and_shows_the_name_it_taught(self):
        said, rows, *_ = self.rehearse('{"ok": true, "text": "Ask telk sync.", "learned": ["csync"]}', "2", "--fix", "Ask csync.")
        self.assertEqual(said.split("\n"), ["Ask csync.|csync", "ready"])
        self.assertEqual((rows[0]["text"], rows[0]["said"]), ("Ask csync.", "Ask telk sync."))
        self.assertEqual(self.rehearse('{"ok": true, "text": "Ask Ana.", "learned": []}', "2", "--fix", " ")[1][0]["text"], "Ask Ana.", "an emptied box changes nothing")

    def test_live_words_reach_the_panel_and_are_never_what_is_kept(self):
        said, rows, *_ = self.rehearse('{"words": "ask tel"}\n{"ok": true, "text": "Ask Ana.", "words": "ask telk sync"}', "2", "--live")
        self.assertEqual(said.split("\n")[0], "live|ask telk sync", "the newest line")
        said, rows, *_ = self.rehearse('{"ok": true, "text": "Ask Ana.", "words": "ask an"}', "2", "--live")
        self.assertEqual((said.split("\n"), rows[0]["text"]), (["live|ask an", "ready"], "Ask Ana."))

    def test_each_change_can_be_undone_and_reworded_alone(self):
        was = "Give me ten 🙂 options, you know. Actually, make that nine."
        def span(words, now):
            at = was.index(words)
            return {"from": at, "to": at + len(words), "now": now}
        edits = [{"id": 0, "kind": "changed", "spans": [span("ten", "nine"), span(" Actually, make that nine.", "")]}, {"id": 1, "kind": "filler", "spans": [span(", you know", "")]}]
        reply = json.dumps({"ok": True, "text": "Give me nine 🙂 options.", "before": was, "said": was, "edits": edits})
        said, rows, *_ = self.rehearse(reply, "2", "--edits")
        self.assertEqual([line.split("|")[0] for line in said.splitlines()[:3]], ["Give me nine 🙂 options.", "Give me ten 🙂 options. Actually, make that nine.", "Give me eight 🙂 options."])
        self.assertEqual(said.splitlines()[0].split("|")[1], "Give me [-ten][+nine] 🙂 options, you know.[- Actually, make that nine.]")
        self.assertEqual((rows[0]["text"], rows[0]["before"]), ("Give me eight 🙂 options.", was))

    def test_a_word_heard_two_ways_can_be_swapped_and_swapped_back(self):
        reply = {"ok": True, "text": "Check the 🙂 lags.", "before": "Check the 🙂 lags.", "edits": [{"id": 0, "kind": "doubt", "off": True, "spans": [{"from": 12, "to": 16, "now": "logs"}]}]}
        said, rows, *_ = self.rehearse(json.dumps(reply), "2", "--doubt")
        self.assertEqual(said.splitlines()[:3], ["Check the 🙂 lags.", "Check the 🙂 logs.", "Check the 🙂 lags."])
        self.assertEqual(rows[0]["text"], "Check the 🙂 lags.")

    def test_keys_go_to_the_correction_while_it_is_written(self):
        """Typing adds at the end, the arrows stay in the box, return saves it and does not type the words in another app."""
        out = subprocess.run([self.program, "--keys"], capture_output=True, text=True, timeout=60).stdout.strip()
        self.assertEqual(out, "words:true|fix|undone:true|all:y|fixed:Remind me to clean up the trial models.x|leave|b|Remind me to clean up the trial models.x")

    def test_typing_in_the_small_panels_boxes_presses_no_button(self):
        out = subprocess.run([self.program, "--keys", "small"], capture_output=True, text=True, timeout=60).stdout.strip()
        self.assertEqual(out.split("|")[:4], ["writing:true", "changed:nine8 em", "writing:true", "fixed:n pick one. em"])
        self.assertNotIn("START", out)

    def test_the_main_windows_keys_and_test_bench(self):
        out = dict(line.split("|", 1) for line in subprocess.run([self.program, "--studio"], capture_output=True, text=True, timeout=60).stdout.splitlines())
        self.assertEqual(out["ways"], "timeline,proof,signal,timeline|true", "the change that was picked stays picked in all three")
        self.assertEqual(out["marks"], "marks-0,names-0,changes-e0,marks-1,marks-2,marks-2,marks-1", "in the order they were said, and it stops at the last")
        self.assertEqual((out["undone"], out["again"]), ("1. Ask csync for 10 versions of the header 2. Run /code-review. Actually, make that 9 versions.|true",
                                                         "1. Ask csync for 9 versions of the header 2. Run /code-review.|true"))
        self.assertEqual(out["play"], "turn,turn,play|none", "u in a box is a letter; space plays; escape lets go of the change")
        self.assertEqual((out["pages"], out["bench"], out["kept"]), ("pipeline,bench,history,presets", "5|0|false|test run", "my-1|test add,test run"))
        self.assertEqual(out["places"], "true|true")
        self.assertEqual(out["again-later"], "Keep the the log.", "undo finds the same change, and what was taken back stays so")
        self.assertEqual(out["away"], "a a|none none", "a box open in its history stays open while another app is in front")
        self.assertEqual((out["arrows"], out["undo"]), ("t1|messages", "1|true"), "up and down choose, and a removal is put back once")
        self.assertEqual(out["history"], "true|pipeline a|send", "escape clears the search, return opens the row, and only with ⌘ is it typed")
        self.assertEqual(out["escape"], "true|false", "escape lets go of a change, and while talking it is left to drop the recording")

    def test_a_removed_dictation_can_be_put_back_where_it_was(self):
        out = subprocess.run([self.program, "--undo", os.path.join(tempfile.mkdtemp(dir=self.tmp), "history.jsonl")], capture_output=True, text=True, timeout=60).stdout.splitlines()
        self.assertEqual(out[:2], ["new,old|old|middle", "new,middle,old|middle|none|3"])
        self.assertEqual(out[2], '["fn", "right-option", "no", "f6", "ctrl+option+space", "no", "ctrl+option+d"]', "keys Settings takes; a letter alone is not one")

    def test_a_recording_cut_off_by_a_crash_comes_back(self):
        *_, home, config = self.rehearse("", "2", "voiced")
        for name, size in (("cut-off", 200000), ("blip", 9000)):
            with open(f"{home}/unwritten/{name}.wav", "wb") as f:
                f.write(b"\0" * size)
        def sound(name, *parts):    # after the header: seconds of silence, or of a loud tone
            with open(f"{home}/unwritten/{name}.wav", "wb") as f:
                f.write(b"\0" * 4096 + b"".join((b"\0\0" if quiet else b"\0\x20" * 20 + b"\0\xe0" * 20) * int(s * 16000 / (1 if quiet else 40)) for quiet, s in parts))
        sound("word", (True, 0.2), (False, 0.3), (True, 0.1))
        sound("click", (True, 0.2), (False, 0.02), (True, 0.3))
        for _ in range(2):          # a second start must not add it twice
            subprocess.run([self.program, "--rehearse", config], check=True, timeout=30, capture_output=True)
        with open(home + "/history.jsonl") as f:
            self.assertEqual(sorted((r["id"], r["to"]) for r in map(json.loads, f)), [("cut-off", "Not written"), ("rehearsal", "No answer from lm hear"), ("word", "Not written")], "a short word is kept, a tap of the key is not")

    def test_the_floater_drags_from_anywhere_and_a_drag_presses_nothing(self):
        for state, least in (("idle", 1), ("listening", 1), ("writing", 1), ("typed", 1), ("ready", 1), ("dropped", 1), ("playing", 0.8)):
            share, clicks = subprocess.run([self.program, "--grab", state], capture_output=True, text=True, timeout=60).stdout.split()
            self.assertGreaterEqual(float(share), least, state)        # the track is for moving through the recording
            self.assertEqual(int(clicks) > 0, state not in ("listening", "writing"), "a plain click still presses the buttons")

    def test_a_long_history_costs_no_more_than_a_short_one(self):
        """One reading of the microphone, many times a second, must not redraw the rows. With the rows redrawn it was 37 ms at 500 and 3 at 5."""
        def tick(rows):
            out = subprocess.run([self.program, "--cost", str(rows)], capture_output=True, text=True, timeout=60).stdout
            return float(re.search(r"microphone ([\d.]+)", out)[1])
        self.assertLess(tick(500), max(tick(5) * 3, 6))

    def test_the_panel_eases_to_its_new_size(self):
        least = 4 if os.getloadavg()[0] < os.cpu_count() else 2      # with more work than cores, frames are dropped whatever draws them
        most = 0
        for _ in range(3):                                       # a very busy Mac drops frames, so the best of three counts
            widths = [int(w) for w in subprocess.run([self.program, "--morph"], capture_output=True, text=True, timeout=60).stdout.split()]
            self.assertEqual((min(widths) < 330, widths[-1], widths == sorted(widths)), (True, 380, True), widths)
            most = max(most, len(set(widths)))
            if most > least:
                return
        self.fail(f"{most} sizes on the way, more than {least} wanted; a jump is 2 and AppKit's own animation 4")

    def test_live_words_stop_growing_the_panel_and_show_the_latest(self):
        def draw(state):
            out = os.path.join(self.tmp, state + "-tall.png")
            subprocess.run([self.program, "--picture", out, state], check=True, timeout=60)
            with open(out, "rb") as f:
                return int.from_bytes(f.read(24)[20:24], "big")
        self.assertLess(draw("listening"), draw("worded"))
        self.assertLess(draw("longworded") - draw("worded"), 50, "one more line and no further")

    def test_every_state_of_both_views_draws(self):
        floater = "idle armed silent listening handsfree writing ready typed drafted sorting doubt dropped unanswered nothing problem refused playing flagged noting fixing learned worded wordedwriting longworded long tip tipkeys tipdiff edited editedundone editedopen".split()
        rows = "list list-picked list-removed list-listening list-ready list-dropped list-search list-empty list-nomatch list-playing list-peeking list-noting list-fixing list-learned list-edited settings-general settings-names settings-speech settings-keys settings-find settings-about".split()
        for state in floater + rows:
            out = os.path.join(self.tmp, state + ".png")
            subprocess.run([self.program, "--picture", out, state], check=True, timeout=60)
            self.assertGreater(os.path.getsize(out), 2000, state)


if __name__ == "__main__":
    unittest.main()
