#!/usr/bin/env python3
"""Compares speech models on clips whose exact words are known, one model at a time.

    .venv/bin/python lib/guard.py run --tool hear -- .venv/bin/python probe/hear/trial.py CLIPS_DIR OUT.json MODEL [MODEL...]

CLIPS_DIR holds clips.json, a list of {"clip": "a.wav", "words": "..."}. MODEL is a Hugging Face name, or
"pair" for the two models lm hear uses today. Each model runs in a process of its own, so its memory is its own.
Numbers, spellings and "uh" are evened out before counting, because the clips' subtitles write them their own way.
"""
import difflib
import json
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent.parent / "lib")]
import stream

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
SAME = {"okay": "ok", "mr": "mister", "dr": "doctor", "vs": "versus", "percent": "%", "till": "until", "gonna": "going to",
        "wanna": "want to", "cannot": "can not", "alright": "all right"}


def number(n):
    """12 as "twelve", 1998 as "nineteen ninety eight": the way a person says it."""
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10 - 2] + (" " + ONES[n % 10] if n % 10 else "")
    if 1100 <= n < 2000 or 2010 <= n < 2100:
        return number(n // 100) + " " + (number(n % 100) if n % 100 > 9 else "hundred" if n % 100 == 0 else "oh " + ONES[n % 100])
    for size, name in ((10**9, "billion"), (10**6, "million"), (1000, "thousand"), (100, "hundred")):
        if n >= size:
            return number(n // size) + " " + name + (" " + number(n % size) if n % size else "")


def even(text):
    """The words of TEXT with numbers spelled out and spelling differences removed."""
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.replace("%", " percent ").replace("$", " dollars "))
    text = re.sub(r"\d+", lambda m: f" {number(int(m[0]))} " if len(m[0]) < 13 else m[0], text)
    text = re.sub(r"n['\u2019]t\b", " not", re.sub(r"\b(can|won)['\u2019]t\b", lambda m: {"can": "can not", "won": "will not"}[m[1].lower()], text, flags=re.I))
    text = re.sub(r"['\u2019](s|re|ll|ve|m|d)\b", lambda m: " " + {"s": "is", "re": "are", "ll": "will", "ve": "have", "m": "am", "d": "would"}[m[1]], text)
    out = []
    for w in stream.plain(text):              # both sides go through this, so an odd spelling here costs nothing
        w = re.sub(r"(?<=[a-z]{3})is(e|ed|es|ing|ation)$", r"iz\1", w)
        w = re.sub(r"(?<=[a-z]{2})our(s|ed|ing|ite|ful)?$", r"or\1", w)
        out += SAME.get(w, w).split()
    return [w for w in out if w not in ("uh", "um", "and", "dollars")]    # "a hundred and five" is "a hundred five"


def inside(said, heard):
    """HEARD without the words before the first and after the last one said: a clip often holds a word of its neighbours."""
    ops = difflib.SequenceMatcher(None, said, heard, False).get_opcodes()
    first, last = ops[0], ops[-1]
    return heard[first[4] if first[0] == "insert" else 0:last[3] if last[0] == "insert" and len(ops) > 1 else len(heard)]


def one(folder, name, out):
    import mlx.core as mx
    import hear
    mx.set_cache_limit(2**30)                     # left alone, MLX keeps freed buffers and the memory guard stops the run
    rows, got = json.loads((folder / "clips.json").read_text()), []
    if name != "pair":
        from mlx_audio.stt.utils import load
        model = load(name)
        extra = {"language": "en", "transcript_mode": "clean"} if "cohere" in name else {"language": "en"} if "whisper" in name else {}
    else:
        model = hear.load_model("words")
    for i, r in enumerate(rows[:1] + rows):       # the first is read twice: once to warm up, not counted
        wav, t = folder / r["clip"], time.time()
        if name == "pair":
            text = " ".join(s["text"] for s in hear.run_model(model, "words", wav)[0])
        else:
            text = model.generate(str(wav), **extra).text
        ms = (time.time() - t) * 1000
        if i:
            said = even(r["words"])
            heard = inside(said, even(text))
            got.append({"clip": r["clip"], "wrong": stream.wrong(said, heard), "of": len(said), "ms": round(ms), "words": r["words"], "heard": text})
    wrong, of = sum(g["wrong"] for g in got), sum(g["of"] for g in got)
    kept = json.loads(out.read_text()) if out.exists() else {}
    kept[name] = {"wrong": wrong, "of": of, "percent": round(100 * wrong / of, 2), "ms_middle": round(statistics.median(g["ms"] for g in got)),
                  "ms_slowest": max(g["ms"] for g in got), "peak_gb": round(mx.get_peak_memory() / 1e9, 2), "clips": got}
    out.write_text(json.dumps(kept, indent=1, ensure_ascii=False))
    print(name, {k: v for k, v in kept[name].items() if k != "clips"}, flush=True)


if __name__ == "__main__":
    folder, out, *names = sys.argv[1:]
    if len(names) == 1:
        one(Path(folder), names[0], Path(out))
    else:
        for n in names:
            if subprocess.run([sys.executable, __file__, folder, out, n]).returncode:
                print("FAILED", n, flush=True)
