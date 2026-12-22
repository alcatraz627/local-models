#!/usr/bin/env python3
"""The words of a recording while it is still being made, for the panel to show.

It reads the growing file, cuts it where the speaker pauses, and has the loaded speech model write each piece once and the
unfinished one again and again. What it prints is only shown: the words that get typed come from one pass over the whole
recording at the end. It loads no model of its own, so nothing appears until the model is up.

Usage: lm hear follow RECORDING      one JSON line each time the words change: {"words": ..., "seconds": ...}
"""
import argparse
import json
import os
import signal
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "dictation"), str(ROOT / "lib")]
import edits  # noqa: E402
import hear_live  # noqa: E402
import hear_serve  # noqa: E402
import names  # noqa: E402

LOOK = 0.2              # seconds between looks at the file
AGAIN = 0.8             # at least this long between two tries at an unfinished sentence
REST = 2.0              # and at least this many times as long as the last try took, so a busy Mac gets room
ENOUGH = 0.8            # seconds of speech before a first try
MOST = 12.0             # seconds of one unfinished piece, since the final pass waits for the piece being read
GONE = 20               # seconds without new sound before it gives up


def model(audio, context):
    """What the loaded model hears in this piece; None when no model is loaded."""
    with tempfile.NamedTemporaryFile(suffix=".wav") as f:
        hear_live.write_wav(Path(f.name), audio)
        got = hear_serve.ask({"op": "words", "wav": f.name, "context": context}, 30)
    return " ".join(s["text"] for s in got["segments"]).strip() if got and got.get("ok") else None


def sound(f):
    """The samples added to an open recording since the last look. Its header says nothing yet, so find where they begin."""
    if f.tell() == 0:
        head = f.read(8192)
        at = head.find(b"data")
        if at < 0:
            f.seek(0)
            return np.zeros(0, np.float32)
        f.seek(at + 8)
    raw = f.read()
    if len(raw) % 2:
        f.seek(-1, os.SEEK_CUR)
        raw = raw[:-1]
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def follow(file, context, say, hear=model):
    """Write down what is being said until the recording stops growing, or until whoever asked has gone."""
    cutter, done, waiting = hear_live.Cutter(max_s=MOST), [], []
    shown, grew, tried, took, parent = "", time.time(), 0.0, 0.0, os.getppid()
    with open(file, "rb") as f:
        while time.time() - grew < GONE and os.getppid() == parent:
            new = sound(f)
            if len(new):
                grew = time.time()
                waiting += [audio for _, audio in cutter.push(new)]
            rough = ""
            if waiting:                                     # a piece that has ended
                got = hear(waiting[0], context)
                if got is not None:
                    waiting.pop(0)
                    done.append(got)
            elif len(cutter.cur) * cutter.n > ENOUGH * cutter.rate and time.time() - tried > max(AGAIN, REST * took):
                began = time.time()
                rough = (hear(np.concatenate(cutter.cur), context) or "").rstrip(".")      # it ends every guess with a full stop
                tried, took = time.time(), time.time() - began
            else:
                time.sleep(LOOK)
                continue
            words = " ".join(w for w in [*done, rough] if w)
            if words and words != shown:
                shown = words
                say({"words": words, "seconds": round(cutter.t, 1)})
            if not len(new):
                time.sleep(LOOK)


def main(argv):
    ap = argparse.ArgumentParser(prog="lm hear follow", description="the words of a recording while it is still being made")
    ap.add_argument("recording", help="a 16 kHz mono wav that is being written")
    a = ap.parse_args(argv)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))       # so that the piece being read does not stay in the temp folder
    try:
        tidy, asked = edits.wanted(), []

        def say(row):
            print(json.dumps(row), flush=True)
            if tidy and not asked and edits.needed(row["words"]):       # it will be wanted when the key goes up, so load it now
                asked.append(threading.Thread(target=edits.ready, daemon=True))
                asked[0].start()
        follow(a.recording, ", ".join(n for n in (names.known(), ", ".join(names.saved())) if n), say)
    except (BrokenPipeError, KeyboardInterrupt):
        pass
    except OSError as e:
        print(f"lm hear follow: {e.strerror}: {a.recording}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
