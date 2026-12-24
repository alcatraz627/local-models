#!/usr/bin/env python3
"""Score the speech lane against audio whose true words, speakers and intents are known.

`check.py --unit` tests the scoring and audit code itself with no model (a second
or two, part of scripts/verify.sh). `check.py` runs the real models over
probe/hear/fixtures/ and prints one pass or fail line per capability (about a
minute). Build the fixtures first with make-fixture.py.
"""
import importlib.util
import json
import os
import subprocess
import sys
import time
import types
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
FIX = HERE / "fixtures"

spec = importlib.util.spec_from_file_location("hear", ROOT / "lib" / "hear.py")
hear = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hear)

results = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append(ok)
    if ok and "--failures" in sys.argv:
        return
    print(f"  {'ok  ' if ok else 'FAIL'} {name}" + (f"  ({detail})" if detail else ""))


def word_error_rate(truth: str, got: str) -> float:
    """Share of the true words that were dropped, added or changed."""
    ag = hear.agreement(truth, got)
    return 1 - ag["agree"]


def long_digest_unit() -> None:
    """Which way a call is digested, with a stand-in for the model."""
    def call(seconds):
        return {"source": "call.wav", "language": "en", "seconds": seconds, "speakers": 1,
                "segments": [{"start": t, "end": t + 5, "speaker": "Speaker 1", "text": f"said at {t}"}
                             for t in range(60, seconds, 300)]}

    asked, fails = [], set()

    def ask(intent, text, tier, schema="", timeout=900):
        asked.append((intent, text))
        if intent in fails:
            raise hear.HearError("model_failed", "timed out", "")
        first = next(hear.cited_times(ln)[0] for ln in text.splitlines() if hear.cited_times(ln))
        return {"text": f"Notes:\n- FACT one [{first}]\n- FACT elsewhere [59:59]\n- FACT no time"
                if intent == "call-notes" else f"{intent} [{first}]"}

    real, hear.ask_q = hear.ask_q, ask
    try:
        text, notes = hear.write_digest(call(600))
        check("digest: a short call is read in one pass", [a[0] for a in asked] == ["call-digest"] and not notes, str(asked)[:200])
        asked.clear()
        text, notes = hear.write_digest(call(1800))
        check("digest: a long call is noted in ten-minute stretches first",
              [a[0] for a in asked] == ["call-notes"] * 3 + ["call-digest-long"], str([a[0] for a in asked]))
        check("digest: a note that cites no line of its stretch is dropped",
              len(notes) == 3 and all("FACT one" in n for n in notes), str(notes))
        check("digest: the last step reads the notes and the whole transcript",
              all(n in asked[-1][1] for n in notes) and "said at 60" in asked[-1][1] and "said at 1560" in asked[-1][1])
        for step in ("call-notes", "call-digest-long"):
            fails.clear()
            fails.add(step)
            text, notes = hear.write_digest(call(1800))
            check(f"digest: when {step} fails the one-pass digest is written", text.startswith("call-digest [") and not notes, text)
    finally:
        hear.ask_q = real


WEBM = """
import sys, av, numpy as np
with av.open(sys.argv[1], "w") as box:
    out = box.add_stream("libopus", rate=48000, layout="mono")
    tone = (12000 * np.sin(np.arange(96000) * 2 * np.pi * 440 / 48000)).astype("int16")
    for i in range(0, 96000, 960):
        f = av.AudioFrame.from_ndarray(tone[None, i:i + 960], format="s16", layout="mono")
        f.sample_rate, f.pts = 48000, i
        box.mux(out.encode(f))
    box.mux(out.encode(None))
"""


def live_screen_says_how_it_ended() -> None:
    """The real screen script in a terminal of its own, with stand-ins for the listener and for fzf."""
    import pty
    import shutil
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        for d in ("lib", "bin"):
            (Path(td) / d).mkdir()
        for f in ("hear-screen", "hear-screen-helper.py"):
            shutil.copy(ROOT / "lib" / f, Path(td) / "lib" / f)
        def stand_in(name, body):
            (Path(td) / "bin" / name).write_text("#!/bin/bash\n" + body)
            (Path(td) / "bin" / name).chmod(0o755)
        stand_in("fzf", "cat >/dev/null\n")
        for reply, want in (('{"ok": true, "artifact": "/runs/one", "note": "1. The tabs"}', "1. The tabs\r\n\r\nSaved: /runs/one"),
                            ('{"ok": false, "error": "no_microphone", "message": "could not open the microphone", "remedy": "check Sound, Input"}',
                             "could not open the microphone")):
            # Like the real one: the object comes on stdout only when --json asks for it.
            stand_in("hear", f"case \" $* \" in *' --json '*) echo '{reply}' ;; *) echo '[00:01] words' ;; esac\n")
            ours, theirs = pty.openpty()
            r = subprocess.Popen([str(Path(td) / "lib" / "hear-screen"), "live"], stdin=theirs, stdout=theirs, stderr=theirs,
                                 env=dict(os.environ, PATH=f"{td}/bin:{os.environ['PATH']}", PYTHONPATH=str(ROOT / "lib"), TMPDIR=td))
            r.wait(30)
            os.set_blocking(ours, False)
            said = b""
            try:
                while got := os.read(ours, 65536):
                    said += got
            except BlockingIOError:     # everything has been read
                pass
            os.close(theirs)            # only now: macOS throws away what is unread when this end closes
            os.close(ours)
            said = said.decode("utf-8", "replace")
            check(f"live screen: it ends by saying {want!r}", want in said, said[-200:])


def unit() -> None:
    # The audit must report full agreement on identical text and catch a single changed word.
    same = hear.agreement("ship it next wednesday", "Ship it next Wednesday.")
    check("agreement: identical text agrees fully", same["agree"] == 1.0 and same["differing_spots"] == 0)
    one = hear.agreement("two days of work plus one day", "two days off work plus one day")
    check("agreement: one changed word is one differing spot", one["differing_spots"] == 1 and 0.8 < one["agree"] < 1.0, str(one["agree"]))
    check("agreement: unrelated text scores near zero", hear.agreement("alpha beta gamma", "one two three")["agree"] == 0.0)
    check("agreement: one number written three ways matches",
          hear.agreement("40,000 rows", "40000 rows")["agree"] == 1.0 and hear.agreement("40, 000 rows", "40000 rows")["agree"] == 1.0)
    check("agreement: two separate numbers stay separate", hear.words("rooms 12 and 300 seats") == ["rooms", "12", "and", "300", "seats"])

    tr = {"segments": [{"start": 0, "end": 5, "text": "a", "speaker": "0"}, {"start": 252.4, "end": 260, "text": "b", "speaker": "1"}]}
    good = hear.check_digest("## Decisions\n- Dev builds it [04:12]\n- Starts now [00:00]", tr)
    check("digest check: cited times that exist pass", good == {"points": 2, "uncited": [], "times_not_in_transcript": []}, str(good))
    two = hear.check_digest("- Shipped then fixed [00:00, 04:12]", tr)
    check("digest check: two times in one bracket both count", two["uncited"] == [] and two["times_not_in_transcript"] == [], str(two))
    bad = hear.check_digest("- Dev builds it [09:59]\n- Nobody said this", tr)
    check("digest check: an invented time is reported", bad["times_not_in_transcript"] == ["09:59"])
    check("digest check: a point with no time is reported", len(bad["uncited"]) == 1)
    grouped = hear.check_digest("* **Dev:** \n    * Builds it [04:12]\n* **Sam:**\n* Nobody said this:", tr)
    check("digest check: a name above its own points is not a point, and one with none under it is",
          grouped["points"] == 3 and grouped["uncited"] == ["* **Sam:**", "* Nobody said this:"], str(grouped))
    long_digest_unit()

    names = "Frontdesk, csync, Clanky, Ollama"
    check("a cough read back as the list of names is not speech", hear.only_names("Clanky, csync, Ollama", names)
          and not hear.only_names("Ask Clanky, csync and Ollama", names) and not hear.only_names("Ollama.", names))
    # webm with Opus sound is what a browser records, and macOS cannot open it. This one holds a tone.
    import shutil
    import tempfile
    import wave
    if shutil.which("uv"):
        with tempfile.TemporaryDirectory() as td:
            subprocess.run(["uv", "run", "-q", "--no-project", "--with", "av", "--with", "numpy", "python3", "-c", WEBM, f"{td}/take.webm"], check=True)
            with wave.open(str(hear.to_wav(Path(td) / "take.webm", Path(td))), "rb") as w:
                secs, sound = w.getnframes() / w.getframerate(), max(memoryview(w.readframes(w.getnframes())).cast("h"))
            check("a browser recording (webm) is read, with its sound", 1.9 < secs < 2.1 and sound > 3000 and w.getframerate() == hear.RATE, f"{secs} s, peak {sound}")
            junk = Path(td) / "notes.webm"
            junk.write_text("not a recording")
            try:
                hear.to_wav(junk, Path(td) / "x")
                check("a file with no sound is refused", False)
            except hear.HearError as e:
                check("a file with no sound is refused", e.code == "audio_unreadable", e.code)

    # Two windows of one call. The second starts at 540 s and numbers the same two people
    # the other way round; both talk in the shared minute (540 to 600).
    def seg(a, b, who, text):
        return {"start": a, "end": b, "speaker": who, "text": text}
    w1 = [seg(0, 300, 0, "ann early"), seg(300, 550, 1, "bob middle"), seg(550, 568, 0, "ann join one"), seg(572, 598, 1, "bob join")]
    w2 = [seg(550, 568, 1, "ann join one"), seg(572, 598, 0, "bob join"), seg(600, 700, 1, "ann late"), seg(700, 800, 2, "cy new")]
    merged, unmatched = hear.stitch([(w1, 0), (w2, 540)])
    who = {s["text"]: s["speaker"] for s in merged}
    check("stitch: a person keeps one label across windows", who["ann early"] == who["ann late"] and who["bob middle"] == who["bob join"], str(who))
    check("stitch: different people keep different labels", len({who["ann early"], who["bob middle"], who["cy new"]}) == 3)
    check("stitch: someone first heard after the join is counted as unmatched", unmatched == 1, str(unmatched))
    texts = [s["text"] for s in merged]
    check("stitch: the shared minute is not transcribed twice", texts.count("ann join one") == 1 and texts.count("bob join") == 1, str(texts))
    check("stitch: turns stay in time order", [s["start"] for s in merged] == sorted(s["start"] for s in merged))

    # A run killed part way must leave its finished windows where the next run finds them.
    import tempfile
    calls = []

    def fake_model(model, kind, wav, context="", seconds=0.0):
        calls.append(Path(wav).name)
        if len(calls) == 2 and not resumed:
            raise KeyboardInterrupt   # stands in for the memory guard stopping the process
        return [{"start": 100.0, "end": 105.0, "text": f"said in {Path(wav).name}", "speaker": 0}], False

    with tempfile.TemporaryDirectory() as td:
        long_wav = Path(td) / "long.wav"
        import wave as _w
        with _w.open(str(long_wav), "wb") as o:
            o.setnchannels(1); o.setsampwidth(2); o.setframerate(hear.RATE)
            o.writeframes(b"\x00\x00" * hear.RATE * 1300)   # three windows
        keep = (hear.run_model, hear.load_model, hear.unload, hear.zrecover_grant, hear.to_wav, hear.OUT)
        kept_settle, settled = hear.settle_voices, []
        hear.settle_voices = lambda segs, wav: (settled.append(len(segs)) or segs, "voices stood in for the test")
        hear.run_model, hear.load_model, hear.unload = fake_model, (lambda k: None), (lambda m: None)
        hear.zrecover_grant, hear.to_wav, hear.OUT = (lambda *a: None), (lambda s, t: long_wav), Path(td) / "out"
        try:
            resumed = False
            try:
                hear.transcribe(long_wav, True, "", Path(td))
                died = False
            except KeyboardInterrupt:
                died = True
            left = sorted(p.name for p in (Path(td) / "out" / ".partial").glob("*/window-*.json"))
            check("resume: a killed run leaves its finished window on disk", died and left == ["window-0.json"], str(left))
            resumed, calls[:] = True, []
            tr = hear.transcribe(long_wav, True, "", Path(td))
            check("resume: the next run reads only the windows that were missing", calls == ["part1.wav", "part2.wav"], str(calls))
            check("resume: the finished transcript has all three windows", len(tr["segments"]) == 3, str(len(tr["segments"])))
            check("resume: nothing is left behind after success", not list((Path(td) / "out" / ".partial").glob("*")))
            check("long call: the voice check runs once, over the joined transcript", settled == [3] and "voices stood in" in " ".join(tr["notes"]), str(settled))
        finally:
            hear.run_model, hear.load_model, hear.unload, hear.zrecover_grant, hear.to_wav, hear.OUT = keep
            hear.settle_voices = kept_settle

    # The live cutter: quiet room, two spoken stretches with a pause between, one key click.
    import numpy as np
    sys.path.insert(0, str(ROOT / "lib"))
    import hear_live
    rate = hear_live.RATE
    rng = np.random.default_rng(7)

    def quiet(s):
        return (rng.standard_normal(int(rate * s)) * 0.001).astype(np.float32)

    def speech(s):
        return (rng.standard_normal(int(rate * s)) * 0.08).astype(np.float32)
    stream = np.concatenate([quiet(1.5), speech(2.0), quiet(1.2), speech(1.0), quiet(1.0), speech(0.06), quiet(1.5)])
    cutter, got = hear_live.Cutter(), []
    for i in range(0, len(stream), rate // 10):          # in 100 ms blocks, as the microphone delivers it
        got += cutter.push(stream[i:i + rate // 10])
    check("live cutter: two stretches of speech come out as two utterances", len(got) == 2, str(len(got)))
    check("live cutter: each starts where the speech started", len(got) == 2 and abs(got[0][0] - 1.5) < 0.4 and abs(got[1][0] - 4.7) < 0.4,
          str([round(g[0], 2) for g in got]))
    check("live cutter: an utterance holds its speech and little else", len(got) == 2 and 1.9 < len(got[0][1]) / rate < 3.3,
          str([round(len(g[1]) / rate, 2) for g in got]))
    check("live cutter: a key click is not an utterance", cutter.flush() is None and len(got) == 2)
    open_cut = hear_live.Cutter()
    open_cut.push(np.concatenate([quiet(1.0), speech(1.0)]))
    check("live cutter: speech still open when the stream stops is not lost", open_cut.flush() is not None)
    long_cut, pieces = hear_live.Cutter(max_s=5.0), []
    rises = (0.4 + 0.6 * np.abs(np.sin(np.arange(int(rate * 12.0)) * 2 * np.pi * 2 / rate))).astype(np.float32)
    pieces += long_cut.push(np.concatenate([quiet(1.0), speech(12.0) * rises]))     # a voice rises and falls; a steady hiss is a fan
    check("live cutter: a long monologue is cut so text keeps coming", len(pieces) >= 2, str(len(pieces)))
    # Someone talking for a while, with a short gap between sentences and a dip mid-way.
    talk = np.concatenate([quiet(1.0), speech(7.0), quiet(0.45), speech(3.0), quiet(1.5)])
    sent, parts = hear_live.Cutter(), []
    for i in range(0, len(talk), rate // 10):
        parts += sent.push(talk[i:i + rate // 10])
    check("live cutter: after a while, the gap between sentences is enough to cut", len(parts) == 2, str(len(parts)))
    short = np.concatenate([quiet(1.0), speech(1.2), quiet(0.45), speech(1.2), quiet(1.5)])
    cmd, whole = hear_live.Cutter(), []
    for i in range(0, len(short), rate // 10):
        whole += cmd.push(short[i:i + rate // 10])
    check("live cutter: a short command with a breath in it stays whole", len(whole) == 1, str(len(whole)))
    dip = np.concatenate([quiet(1.0), speech(4.0), speech(0.2) * 0.2, speech(4.0)])
    quietest, cut = hear_live.Cutter(max_s=6.0, short_silence_s=5.0), []
    cut += quietest.push(dip)
    check("live cutter: with no pause, the forced cut lands on the quietest moment", len(cut) >= 1 and abs(len(cut[0][1]) / rate - 4.4) < 0.4,
          str([round(len(c[1]) / rate, 2) for c in cut]))

    # Joining labels by voice. Prints are built to sit at chosen distances from each other.
    import voiceprint as vp

    def near(base, other, alike):
        v = alike * base + np.sqrt(1 - alike * alike) * other
        return v / np.linalg.norm(v)
    e = np.eye(8, dtype=np.float32)
    ann, bob = e[0], near(e[0], e[1], 0.82)          # two people who sound alike on one line
    owner, sure, likely = vp.join_labels({"a": (ann, 300.0), "a2": (near(ann, e[2], 0.97), 80.0), "b": (bob, 200.0)})
    check("voices: one person split in two is joined", owner["a2"] == owner["a"] and sure == 1, f"{owner} sure={sure}")
    check("voices: two people who sound alike stay apart", owner["b"] != owner["a"], str(owner))
    owner, sure, likely = vp.join_labels({"a": (ann, 300.0), "c": (e[3], 200.0), "few": (near(ann, e[4], 0.76), 12.0)})
    check("voices: a brief label goes to the one voice it is close to", owner["few"] == owner["a"] and likely == 1 and sure == 0, f"{owner} likely={likely}")
    owner, sure, likely = vp.join_labels({"a": (ann, 300.0), "b": (bob, 200.0), "few": (near(near(ann, bob, 0.95), e[5], 0.80), 12.0)})
    check("voices: a brief label close to two voices is left alone", owner["few"] == "few" and likely == 0, f"{owner}")
    owner, sure, likely = vp.join_labels({"a": (ann, 300.0), "few": (near(ann, e[4], 0.55), 12.0)})
    check("voices: a brief label that is not close enough is left alone", owner["few"] == "few", str(owner))
    owner, sure, likely = vp.join_labels({"a": (ann, 300.0), "long": (near(ann, e[4], 0.76), 90.0)})
    check("voices: plenty of speech at 0.76 is a different person, not a join", owner["long"] == "long", str(owner))
    # Live speakers, from prints alone: who each utterance belongs to, asked again at the end.
    live = vp.LiveVoices()
    first = live.add(ann, 5.0)
    check("live speakers: a voice that has barely spoken is not a speaker yet", live.speaker(first) is None)
    live.add(ann, 5.0)
    check("live speakers: once it has spoken enough, its earlier lines get the speaker too", live.speaker(first) == "0")
    cough, brief = live.add(e[4], 3.0), live.add(e[5], 1.0)
    second = [live.add(e[3], 6.0) for _ in range(2)][0]
    check("live speakers: a second voice is the second speaker", live.speaker(second) == "1")
    check("live speakers: a cough or a word that matches nobody is no speaker", live.speaker(cough) is None and brief is None)
    # One person whose second voice starts too far away to match, then drifts close: one speaker, the first number.
    again = live.add(near(ann, e[6], 0.60), 10.0)
    split = live.speaker(again)
    for alike in [0.72] * 8 + [0.80] * 8 + [0.93] * 20:
        live.add(near(ann, e[6], alike), 10.0)
    check("live speakers: two voices that turn out to be one person are joined under the first number",
          split == "2" and live.speaker(again) == live.speaker(first) == "0", f"{split} then {live.speaker(again)} and {live.speaker(first)}")

    # One stretch of live audio: person A, a short pause, person B, a short pause, person B again.
    # The stand-in printer tells them apart by loudness, which is all the test needs.
    def loud(s, gain):
        return (rng.standard_normal(int(rate * s)) * gain).astype(np.float32)

    def by_gain(a):
        return e[0] if float(np.sqrt(np.mean(a * a))) < 0.07 else e[1]
    gap = np.zeros(int(rate * 0.45), dtype=np.float32)
    exchange = np.concatenate([loud(1.6, 0.05), gap, loud(1.6, 0.10), gap, loud(1.6, 0.10)])
    parts2 = vp.split_at_voice_change(exchange, printer=by_gain)
    check("voice change: a quick exchange is cut where the speaker changes", len(parts2) == 2 and abs(parts2[1][0] - 1.8) < 0.3,
          str([(round(p[0], 2), round(len(p[1]) / rate, 2)) for p in parts2]))
    check("voice change: nothing is lost in the cut", sum(len(p[1]) for p in parts2) == len(exchange))
    going = hear_live.Cutter(end_silence_s=5.0, short_silence_s=5.0)      # no pause here ends the stretch
    still = going.push(np.concatenate([np.zeros(rate, dtype=np.float32), exchange]))
    over = going.finished_parts(lambda a: vp.split_at_voice_change(a, printer=by_gain))
    rest = going.flush()
    check("live cutter: the first speaker's words are released while the second still talks",
          not still and len(over) == 1 and abs(over[0][0] - 0.7) < 0.2 and rest and abs(rest[0] - (over[0][0] + len(over[0][1]) / rate)) < 0.05,
          f"{len(still)} {[round(x[0], 2) for x in over]} {rest and round(rest[0], 2)}")
    solo = np.concatenate([loud(1.6, 0.10), gap, loud(1.6, 0.10)])
    check("voice change: one speaker pausing stays whole", len(vp.split_at_voice_change(solo, printer=by_gain)) == 1)
    check("voice change: a stretch with no pause stays whole", len(vp.split_at_voice_change(loud(3.0, 0.1), printer=by_gain)) == 1)

    segs_in = [{"start": 0, "end": 0.5, "text": "x", "speaker": "7"}]
    out_segs, stats = vp.merge_voices(segs_in, np.zeros(16000, dtype=np.float32) + 0.0)
    check("voices: a label too short to print is kept and counted", out_segs[0]["speaker"] == "0" and stats["unchecked"] == 1, str(stats))

    # What is said while the model still loads is kept: the microphone is on before the load begins.
    with tempfile.TemporaryDirectory() as td:
        came = []
        class NoMic:
            stop = close = lambda self: None
        def loading(kind):
            came.append("load")
            raise hear_live.hear.HearError("stand_in", "the load ends here")
        real = hear_live.hear.load_model, hear_live.open_mic, hear_live.hear.OUT
        hear_live.hear.load_model, hear_live.open_mic, hear_live.hear.OUT = loading, lambda *a: came.append("microphone") or NoMic(), Path(td)
        try:
            hear_live.notes(types.SimpleNamespace(state="", feed="", context="", seconds=0, json=True))
        except hear_live.hear.HearError:
            pass
        finally:
            hear_live.hear.load_model, hear_live.open_mic, hear_live.hear.OUT = real
        check("live notes: the microphone is on before the model loads", came == ["microphone", "load"], str(came))
        # Stopped before the model is up: what was said by then is still kept, sound and words.
        sys.modules["voiceprint"], kept_vp = types.SimpleNamespace(split_at_voice_change=lambda a: [(0.0, a)], net=lambda: None, LiveVoices=lambda: types.SimpleNamespace(
            speaker=lambda t: None, hear=lambda a: None)), sys.modules.get("voiceprint")
        state, clip = Path(td) / "state", Path(td) / "said.wav"
        state.mkdir()
        hear_live.write_wav(clip, np.concatenate([np.random.default_rng(1).normal(0, 0.1, rate * 2).astype(np.float32), np.zeros(rate, dtype=np.float32)]))
        real = hear_live.hear.load_model, hear_live.hear.run_model, hear_live.hear.unload, hear_live.tidied, hear_live.hear.OUT
        hear_live.hear.load_model = lambda kind: (time.sleep(0.5), (state / "control").write_text("stop\n"))
        hear_live.hear.run_model, hear_live.hear.unload, hear_live.tidied, hear_live.hear.OUT = lambda *a, **k: ([{"text": "all of it"}], False), lambda m: None, str, Path(td)
        try:
            got = hear_live.notes(types.SimpleNamespace(state=str(state), feed=str(clip), feed_speed=25.0, context="", seconds=0, json=True))
        finally:
            hear_live.hear.load_model, hear_live.hear.run_model, hear_live.hear.unload, hear_live.tidied, hear_live.hear.OUT = real
            sys.modules.pop("voiceprint")
            if kept_vp:
                sys.modules["voiceprint"] = kept_vp
        check("live notes: stopping before the model is up keeps what was said", got["seconds"] > 2 and got["text"] == "all of it", str(got))
    live_screen_says_how_it_ended()

    # Past runs: numbering, the latest, a missing one, and where a run's audio is found.
    with tempfile.TemporaryDirectory() as td:
        kept_log, kept_out = hear.LOG, hear.OUT
        hear.LOG, hear.OUT = Path(td) / "h.jsonl", Path(td) / "out"
        try:
            src_file = Path(td) / "memo.wav"
            src_file.write_bytes(b"RIFF")
            folder = hear.save("memo", {"ok": True, "text": "hello there"}, {"transcript.md": "hello there\n"}, src_file)
            check("past runs: a run folder keeps the audio it heard", (folder / "audio.wav").read_bytes() == b"RIFF")
            hear.log({"verb": "words", "ok": True, "artifact": str(folder), "file": str(src_file), "snippet": "hello there", "seconds": 3})
            hear.log({"verb": "words", "ok": True, "artifact": None, "file": str(src_file), "snippet": "older style row", "seconds": 4})
            hear.log({"verb": "live", "ok": True, "artifact": None, "file": None, "snippet": "typed", "seconds": 0})
            check("past runs: a number is a line number", hear.pick_run("1")[1]["snippet"] == "hello there")
            check("past runs: no number means the latest", hear.pick_run("")[0] == 3 and hear.pick_run("-1")[0] == 3)
            check("past runs: a run's kept audio is used first", hear.audio_of(1, hear.pick_run("1")[1]) == folder / "audio.wav")
            check("past runs: with no kept audio, the original file is used", hear.audio_of(2, hear.pick_run("2")[1]) == src_file)
            for bad, code in (("9", "no_such_run"), ("x", "no_such_run")):
                try:
                    hear.pick_run(bad)
                    got_code = None
                except hear.HearError as e:
                    got_code = e.code
                check(f"past runs: asking for run {bad!r} is refused with a reason", got_code == code, str(got_code))
            try:
                hear.audio_of(3, hear.pick_run("3")[1])
                got_code = None
            except hear.HearError as e:
                got_code = e.code
            check("past runs: a run with no audio anywhere says so", got_code == "no_audio", str(got_code))
            check("past runs: a history line shows number, kind, length and first words",
                  "   1  " in hear.history_line(1, hear.pick_run("1")[1]) and "00:03" in hear.history_line(1, hear.pick_run("1")[1])
                  and "hello there" in hear.history_line(1, hear.pick_run("1")[1]))
        finally:
            hear.LOG, hear.OUT = kept_log, kept_out

    # `lm hear again N --as voices` on a run with no speaker labels used to stop with an
    # error; it now falls back to reading the audio again with speakers. A stand-in
    # transcriber stands in for the model, so nothing loads.
    with tempfile.TemporaryDirectory() as td:
        import contextlib
        import io
        kept_log, kept_out, kept_transcribe = hear.LOG, hear.OUT, hear.transcribe
        hear.LOG, hear.OUT = Path(td) / "h.jsonl", Path(td) / "out"
        asked = []

        def stand_in(src, speakers, context, tmp, kind=""):
            asked.append(speakers)
            return {"seconds": 3.0, "model": "stand-in", "text": "hello there", "notes": [],
                    "segments": [{"start": 0, "end": 3, "text": "hello there", "speaker": "0"}]}

        hear.transcribe = stand_in
        try:
            src_file = Path(td) / "memo.wav"
            src_file.write_bytes(b"RIFF")
            folder = hear.save("memo", {"ok": True, "text": "hello there",
                                        "segments": [{"start": 0, "end": 3, "text": "hello there"}]},
                               {"transcript.md": "hello there\n"}, src_file)
            hear.log({"verb": "words", "ok": True, "artifact": str(folder), "file": str(src_file),
                      "snippet": "hello there", "seconds": 3})
            kept_argv, out, err = sys.argv, io.StringIO(), io.StringIO()
            sys.argv = ["hear", "again", "1", "--as", "voices", "--json"]
            try:
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    rc = hear.main()
            finally:
                sys.argv = kept_argv
            got = json.loads(out.getvalue() or "{}")
            check("again: a run with no speaker labels is read again with them, not refused",
                  rc == 0 and got.get("ok") and asked == [True] and any("speaker" in s for s in got.get("segments", []))
                  and "has no speaker labels; adding them" in err.getvalue(),
                  f"rc={rc} asked={asked} stderr={err.getvalue().strip()[:90]}")
        finally:
            hear.LOG, hear.OUT, hear.transcribe = kept_log, kept_out, kept_transcribe

    sys.path.insert(0, str(ROOT / "lib"))
    import hear_pair
    names = ["Frontdesk", "csync", "Cloud Run", "Qwen", "Claude"]
    for heard, named, want in (
            ("Hey Frontisk, check the CloudRun deploy.", "Frontdesk, check the Cloud Run deploy", "Hey Frontdesk, check the Cloud Run deploy."),
            ("What changed in C Sync since Friday?", "what changed in CSync since Friday", "What changed in csync since Friday?"),
            ("Find a Quinn 3.6 build, then ask Clod.", "find a Qwen 3.6 build then ask Claude", "Find a Qwen 3.6 build, then ask Claude."),
            ("We ran it twice.", "we Claude it twice", "We ran it twice."),
            ("The queen of England.", "the queen of England", "The queen of England.")):
        got = hear_pair.borrow([heard], named, names)[0]
        check(f"two models: {want}", got == want, got)
    talk = "Which local models are good for open code review?"
    check("two models: ordinary words stay words", hear_pair.borrow([talk], talk, ["local-models", "opencode"])[0] == talk)
    check("two models: they are a name when the first model wrote one",
          hear_pair.borrow(["Open code is slow."], "opencode is slow", ["opencode"])[0] == "opencode is slow.")
    got = hear_pair.stops("First point fix it, second point run it.", "First point: Fix it. Second point: Run it.")
    check("two models: a list said quickly keeps the first model's stops", got == "First point: fix it. Second point: run it.", got)
    check("a short English answer is typed whatever language was guessed",
          hear.short_english("Continue.") and not hear.short_english("Não.") and not hear.short_english("Obrigado por assistir."))
    check("two models: each line keeps its own words",
          hear_pair.borrow(["Ask Clod", "to open C Sync"], "ask Claude to open csync", names) == ["Ask Claude", "to open csync"])

    def model(text, language=None):
        seg = {"start": 0, "end": 1, "text": text, **({"language": language} if language else {})}
        return types.SimpleNamespace(generate=lambda wav, **kw: types.SimpleNamespace(segments=[seg]))
    for first, language, second, want in (("ask Claude", "English", "Ask Clod.", "Ask Claude."), ("namaste", "Hindi", "Numb a stay.", "namaste"),
                                          ("", "English", "Thank you.", ""), ("hello", "English", "", "hello")):
        segs, _ = hear.run_model((model(first, language), model(second)), "words", Path("x.wav"), "Claude")
        check(f"two models: {language} {first!r} beside {second!r}", " ".join(s["text"] for s in segs) == want, str(segs))

    import hear_times
    heard = [["Hey", 0.5], ["so", 1.0], ["see", 3.0], ["comes", 4.0]]
    got_t = hear_times.matched("Hey, so I'll see it comes.".split(), heard, [0, 1, 2, 3, 3.5, 4], 5.0)
    check("word times: a word heard the same takes the model's time, one it missed goes between its neighbours",
          [got_t[i] for i in (0, 1, 3, 5)] == [0.5, 1.0, 3.0, 4.0] and 1.0 < got_t[2] < 3.0 < got_t[4] < 4.0, str(got_t))
    check("word times: another language is not forced to match", hear_times.matched("यह हिंदी में है".split(), heard, [0, 1, 2, 3], 5.0) is None)
    tone = np.concatenate([np.zeros(16000), 3000 * np.sin(np.arange(32000) / 5), np.zeros(16000), 3000 * np.sin(np.arange(32000) / 5)])
    by = hear_times.by_pauses(tone, 16000, "alpha bravo gamma delta".split())
    check("word times: with no model, words start only where there is sound", len(by) == 4 and abs(by[0] - 1) < 0.2 and 3.5 < by[2] < 4.4 and by == sorted(by), str(by))
    said = {"verb": "intent", "text": "tell Zoe about the zebra", "intent": {"kind": "reminder", "text": "about the zebra", "target": "zoe"}, "ms": 9}
    private, plain = (json.dumps(hear.history_row(said, Path("/x/zebra.wav"), "bfb", p)).lower() for p in (True, False))
    check("a private run leaves none of its words in the history", "zebra" not in private and "zoe" not in private and "reminder" in private and "zebra" in plain, private)
    check("times past an hour keep the hour", hear.stamp(3725) == "1:02:05" and hear.stamp(65) == "01:05")
    md = hear.as_markdown({"text": "x", "segments": [{"start": 61, "end": 62, "text": "Hi.", "speaker": "A1"}]})
    check("transcript line carries time and speaker", md == "[01:01] Speaker A1: Hi.\n", repr(md))


SANDBOX = None


def run_hear(*args) -> dict:
    """Run the real command, with its history and run folders pointed at a throwaway place."""
    global SANDBOX
    if SANDBOX is None:
        import tempfile
        SANDBOX = tempfile.mkdtemp(prefix="hear-check-")
    r = subprocess.run([str(ROOT / "bin" / "hear"), *args, "--json"], capture_output=True, text=True,
                       env=dict(os.environ, LM_HEAR_SANDBOX=SANDBOX))
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {"ok": False, "error": "no_json", "message": (r.stderr or r.stdout)[-300:]}


def live() -> None:
    truth = json.loads((FIX / "truth.json").read_text())
    call, turns = truth["call"], truth["call"]["turns"]
    script = " ".join(t["text"] for t in turns)

    plain = run_hear(str(FIX / "call.wav"))
    wer = word_error_rate(script, plain.get("text", ""))
    check("words: call transcribed within 5% word error", plain.get("ok") and wer <= 0.05, f"{wer:.1%}")

    spk = run_hear(str(FIX / "call.wav"), "--speakers")
    segs = spk.get("segments", [])
    wer_s = word_error_rate(script, spk.get("text", ""))
    check("speakers: words within 5% word error", spk.get("ok") and wer_s <= 0.05, f"{wer_s:.1%}")
    check("speakers: found the right number of people", len({s.get("speaker") for s in segs}) == call["speakers"],
          f"{len({s.get('speaker') for s in segs})} of {call['speakers']}")
    # Each true turn goes to the label that overlaps it most; a label must then mean one person.
    label_of, right = {}, 0
    for t in turns:
        best = max(segs, key=lambda s: min(s["end"], t["end"]) - max(s["start"], t["start"]), default=None)
        if best is None:
            continue
        owner = label_of.setdefault(best["speaker"], t["speaker"])
        right += owner == t["speaker"]
    check("speakers: every turn given to the right person", right == len(turns), f"{right} of {len(turns)}")

    hits = 0
    for n in truth["notes"]:
        got = (run_hear("intent", str(FIX / n["file"])).get("intent") or {})
        ok = got.get("kind") == n["intent"] and n["target"] in (got.get("target") or "").lower()
        hits += ok
        if not ok:
            print(f"       {n['file']}: wanted {n['intent']}/{n['target'] or '-'}, got {got.get('kind')}/{got.get('target')}")
    check("intent: every spoken note routed to the right kind", hits == len(truth["notes"]), f"{hits} of {len(truth['notes'])}")

    # Live notes, with the scripted call played in place of the microphone.
    ln = run_hear("live", "--notes", "--__feed", str(FIX / "call.wav"))
    lines = ln.get("segments", [])
    wer_l = word_error_rate(script, ln.get("text", ""))
    check("live notes: words within 5% word error", ln.get("ok") and wer_l <= 0.05, f"{wer_l:.1%}")
    # Two of the three scripted voices sound alike, so a turn of one may share a line with the
    # other. The third is clearly different: each of her turns must start a line of its own.
    def line_at(t):
        return next((a for a in lines if abs(a["start"] - t["start"]) < 1.5), None)
    hers = [line_at(t) for t in turns if t["speaker"] == "Priya"]
    check("live notes: every turn of the clearly different voice starts its own line", all(hers), f"{sum(1 for h in hers if h)} of {len(hers)}")
    check("live notes: no sentence is cut into fragments", len(lines) <= len(turns), f"{len(lines)} lines for {len(turns)} turns")
    her_labels = {h.get("speaker") for h in hers if h}
    other_labels = {a.get("speaker") for a in lines if a not in hers}
    check("live notes: the clearly different voice keeps a label of its own", len(her_labels) == 1 and not (her_labels & other_labels),
          f"{her_labels} against {other_labels}")
    kept = Path(ln.get("artifact", "/nonexistent")) / "audio.wav"
    check("live notes: the recording is kept", kept.is_file() and kept.stat().st_size > 1_000_000)

    dg = run_hear("call", str(FIX / "call.wav"))
    digest = (dg.get("digest") or "").lower()
    missing = [ws for ws in call["digest_must_have"] if not all(w in digest for w in ws)]
    check("call digest: keeps the decision, owners and dates", dg.get("ok") and not missing, f"missing {missing}" if missing else "")
    invented = [w for w in call.get("digest_must_not_have", []) if w in digest]
    check("call digest: uses no name that was never spoken", dg.get("ok") and not invented, f"invented {invented}" if invented else "")
    dc = dg.get("digest_check") or {"uncited": ["?"], "times_not_in_transcript": ["?"]}
    check("call digest: every point cites a real moment", not dc["uncited"] and not dc["times_not_in_transcript"],
          f"{len(dc['uncited'])} uncited, {len(dc['times_not_in_transcript'])} bad times")


if __name__ == "__main__":
    unit() if "--unit" in sys.argv else live()
    print(f"hear check: {sum(results)}/{len(results)} passed")
    sys.exit(0 if all(results) else 1)
