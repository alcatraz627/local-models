#!/usr/bin/env python3
"""Dictation on two open speech sets, through the same code a phone uses: how many words were wrong, and whether tidying helped.

    uv run --no-project --python 3.12 --with duckdb --with numpy --with soundfile --with soxr python probe/hear/sets.py fetch
    .venv/bin/python probe/hear/sets.py disfluency [--first N]
    .venv/bin/python probe/hear/sets.py edacc-indian [--first N]

disfluency    120 clips of hesitating, self-correcting speech by one speaker, with the words as said and as meant
              (DisfluencySpeech, Apache 2.0, huggingface.co/datasets/amaai-lab/DisfluencySpeech)
edacc-indian  120 turns of real conversation by three speakers of Indian English. Some of its transcripts are wrong, and
              some clips end inside a word (EdAcc, CC BY-SA 4.0, huggingface.co/datasets/edinburghcstr/edacc)

The clips and results go to outputs/speech-sets, which git ignores. A set takes about 200 s once the speech model is loaded.
"""
import argparse
import io
import json
import random
import re
import sys
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SETS = ROOT / "outputs" / "speech-sets"
FROM = "https://huggingface.co/datasets/{}/resolve/main/data/{}"
HUMS = set("um uh uhm umm mm mhm hmm hm erm ah oh huh mmm".split())
# Words people fill a pause with. The speech model leaves many of them out, which nobody minds.
FILLERS = r"\b(?:you know|i mean|like|yeah|yes|so|well|and|but|or)\b"


def fetch():
    import duckdb
    db, rnd = duckdb.connect(), random.Random(5)
    db.execute("install httpfs; load httpfs")
    url = FROM.format("amaai-lab/DisfluencySpeech", "test-00000-of-00001.parquet")
    rows = db.execute(f"select audio, transcript_a, transcript_c from read_parquet('{url}')").fetchall()
    rnd.shuffle(rows)
    keep("disfluency", [(a, {"said": s, "meant": m}) for a, s, m in rows[:120]])
    # The three files that hold the Indian English speakers with enough to say.
    names = ("test-00001-of-00010-856b016d9d438ff3", "test-00003-of-00010-4de275e704375a02", "test-00005-of-00010-9c97c4c4c8d01f82")
    rows = [r for n in names for r in db.execute(
        f"select audio, text, speaker from read_parquet('{FROM.format('edinburghcstr/edacc', n + '.parquet')}') "
        "where accent ilike '%indian%' and length(text) between 60 and 400").fetchall()]
    rnd.shuffle(rows)
    keep("edacc-indian", [(a, {"said": t, "speaker": s}) for a, t, s in rows[:120]])


def keep(name, rows):
    import numpy as np
    import soundfile
    import soxr
    (SETS / name).mkdir(parents=True, exist_ok=True)
    made = []
    for n, (audio, row) in enumerate(rows):
        x, rate = soundfile.read(io.BytesIO(audio["bytes"]), dtype="float32", always_2d=True)
        x = soxr.resample(x.mean(1), rate, 16000)
        soundfile.write(SETS / name / f"{n:03}.wav", np.clip(x, -1, 1), 16000, subtype="PCM_16")
        made.append({"clip": f"{n:03}.wav", "seconds": round(len(x) / 16000, 1), **row})
    (SETS / name / "clips.json").write_text(json.dumps(made, indent=1, ensure_ascii=False))
    print(name, len(made), "clips,", round(sum(r["seconds"] for r in made) / 60, 1), "minutes")


def plain(text, fillers=True):
    """The words that count: without noises, hums and words broken off, and without fillers when they are not asked for."""
    from stream import plain as words
    text = re.sub(r"\b\w+-,", " ", re.sub(r"<[^>]*>", " ", text))
    return [w for w in words(text if fillers else re.sub(FILLERS, " ", text, flags=re.I)) if w not in HUMS]


def measure(name, first):
    import stream
    url, done = stream.own_server(), []
    for r in json.loads((SETS / name / "clips.json").read_text())[:first]:
        with wave.open(str(SETS / name / r["clip"])) as w:
            sound = w.readframes(w.getnframes())
        phone, began = stream.Phone(url, "probe", "p" * 32, timeout=120), time.time()
        phone.say({"type": "start", "id": f"{name}-{r['clip']}", "context": [], "tidy": True, "app": "com.whatsapp"})
        phone.sound(sound)
        phone.say({"type": "stop"})
        got = phone.until("done")
        phone.close()
        heard = " ".join(m["text"] for m in got if m["type"] == "final")
        done.append({**r, "heard": heard, "tidied": got[-1].get("text") or heard, "took": round(time.time() - began, 2)})
    (SETS / f"{name}-result.json").write_text(json.dumps(done, indent=1, ensure_ascii=False))
    print(f"{name}: {len(done)} clips, {sum(r['seconds'] for r in done) / 60:.1f} minutes, read in {sum(r['took'] for r in done):.0f} s")
    for label, fillers in (("every word", True), ("without fillers", False)):
        wrong = sum(stream.wrong(plain(r["said"], fillers), plain(r["heard"], fillers)) for r in done)
        of = sum(len(plain(r["said"], fillers)) for r in done)
        print(f"  {label:<16} {wrong} of {of} wrong, {wrong / of:.1%}")
    if "meant" in done[0]:
        off = [[stream.wrong(plain(r["meant"]), plain(r[k])) for k in ("heard", "tidied")] for r in done]
        print(f"  from what was meant: {sum(a for a, _ in off)} words off as heard, {sum(b for _, b in off)} once tidied; "
              f"nearer in {sum(b < a for a, b in off)} clips, further in {sum(b > a for a, b in off)}")
    worst = sorted(done, key=lambda r: -stream.wrong(plain(r["said"], False), plain(r["heard"], False)) / max(5, len(plain(r["said"], False))))
    for r in worst[:8]:
        print(f"\n  {r['clip']}\n    said   {r['said']}\n    heard  {r['heard']}")


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=["fetch", "disfluency", "edacc-indian"])
    p.add_argument("--first", type=int, metavar="N", help="only the first N clips")
    a = p.parse_args()
    fetch() if a.what == "fetch" else measure(a.what, a.first)
