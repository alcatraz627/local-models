#!/usr/bin/env python3
"""When each word of a recording was said, so that a player can light up the words as it goes.

The words are the ones already shown, whichever model wrote them. A small model that marks times reads
the recording again, the two are matched, and words it heard differently are placed between their
neighbours. A language it does not know falls back to the pauses, which can be a second or two out.

  lm hear times RECORDING --text "the words" --json     {"ok": true, "starts": [0.12, 0.4, ...], "seconds": 7.1, "by": "model"}
"""
import argparse
import difflib
import hashlib
import json
import re
import sys
import tempfile
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
ENOUGH = 0.4            # below this share of matched words the model heard another language


def bare(word):
    return re.sub(r"\W", "", word.lower())


def by_pauses(samples, rate, words):
    """A guess with no model: the words share out the parts where there is sound, long words getting more of it."""
    import numpy as np
    hop, span = rate // 50, rate // 25
    x = np.asarray(samples, dtype=float)
    loud = 20 * np.log10(np.array([np.sqrt((x[i:i + span] ** 2).mean() + 1) for i in range(0, max(len(x) - span, 1), hop)]))
    low, high = np.percentile(loud, 10), np.percentile(loud, 95)
    on = np.convolve(loud >= low + (high - low) * 0.35, np.ones(7), "same") > 2
    heard = np.cumsum(on) * hop / rate
    size = np.array([len(bare(w)) + 1.0 for w in words])
    at = np.concatenate([[0], np.cumsum(size)[:-1]]) / size.sum() * heard[-1]
    out = []
    for a in at:
        i = min(int(np.searchsorted(heard, a + 1e-6)), len(on) - 1)
        ahead = np.flatnonzero(~on[i:i + 8])            # a word does not start in the last moment before a pause
        after = np.flatnonzero(on[i + ahead[0]:]) if len(ahead) else []
        out.append(round((i + ahead[0] + after[0] if len(after) else i) * hop / rate, 2))
    return out


def matched(words, heard, guess, seconds):
    """A start for each word: the model's where it heard the same word, otherwise spaced between the known ones by the
    guess. None when too few match."""
    m = difflib.SequenceMatcher(None, [bare(w) for w in words], [bare(w) for w, _ in heard], autojunk=False)
    known = {b.a + i: heard[b.b + i][1] for b in m.get_matching_blocks() for i in range(b.size)}
    if len(known) < ENOUGH * len(words):
        return None
    marks = [(-1, 0.0), *sorted(known.items()), (len(words), seconds)]
    out = []
    for (a, ta), (b, tb) in zip(marks, marks[1:]):
        if a >= 0:
            out.append(ta)
        ga, gb = guess[a] if a >= 0 else 0.0, guess[b] if b < len(words) else seconds
        for i in range(a + 1, b):
            share = (guess[i] - ga) / (gb - ga) if gb > ga else (i - a) / (b - a)
            out.append(ta + min(max(share, 0), 1) * max(tb - ta, 0))
    for i in range(1, len(out)):
        out[i] = max(out[i], out[i - 1])
    return [round(t, 2) for t in out]


def listen(wav):
    """The words the timing model hears, each with its start."""
    import hear
    out, words = hear.load_model("stamps").generate(str(wav), chunk_duration=120.0, overlap_duration=15.0), []
    for t in (t for s in out.sentences for t in s.tokens):
        if t.text.startswith(" ") or not words:
            words.append([t.text.strip(), float(t.start)])
        else:
            words[-1][0] += t.text
    return words


def times(src, text):
    import numpy as np
    words = text.split()
    if not words:
        return {"starts": [], "seconds": 0, "by": "none"}
    import hear
    # Kept beside the run's own audio. Only times are written, under a mark of the words they belong to.
    kept = src.parent / "times.json" if src.name == "audio.wav" and hear.OUT in src.resolve().parents else None
    mark = hashlib.sha1(text.encode()).hexdigest()[:16]
    # One set for each wording: the words as heard and the words as typed are both asked for.
    known = json.loads(kept.read_text()) if kept and kept.is_file() else {}
    known = known if isinstance(known.get("of"), dict) else {"of": {}}
    if mark in known["of"]:
        return known["of"][mark]
    with tempfile.TemporaryDirectory(prefix="hear-times-") as tmp:
        wav = hear.to_wav(src, Path(tmp))
        with wave.open(str(wav)) as w:
            rate, samples = w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), np.int16)
        seconds, guess = round(len(samples) / rate, 2), by_pauses(samples, rate, words)
        starts = matched(words, listen(wav), guess, seconds)
    got = {"starts": starts or guess, "seconds": seconds, "by": "model" if starts else "pauses"}
    if kept:
        known["of"] = {**dict(list(known["of"].items())[-3:]), mark: got}
        kept.write_text(json.dumps(known))
    return got


def main(argv):
    ap = argparse.ArgumentParser(prog="lm hear times", description="when each word of a recording was said")
    ap.add_argument("recording")
    ap.add_argument("--text", required=True, help="the words, as they are shown")
    ap.add_argument("--json", action="store_true", help="one JSON object on stdout")
    a = ap.parse_args(argv)
    src = Path(a.recording).expanduser()
    try:
        if not src.is_file():
            raise FileNotFoundError(f"no such recording: {src}")
        got = times(src, a.text)
    except Exception as e:                      # a player without word times still plays
        print(json.dumps({"ok": False, "error": "times_failed", "message": str(e)[:200]}) if a.json else f"lm hear times: {e}", file=sys.stdout if a.json else sys.stderr)
        return 12 if isinstance(e, FileNotFoundError) else 10
    if a.json:
        print(json.dumps({"ok": True, **got}))
    else:
        print("\n".join(f"{t:7.2f}  {w}" for t, w in zip(got["starts"], a.text.split())))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
