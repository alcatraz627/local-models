#!/usr/bin/env python3
"""Compares speech models on public clips with known words: errors, time per clip and memory.

For Voxtral it also plays each clip in at speaking speed and times how long the final words take
after the last sound, which is what "transcribe while you talk" buys.

Usage: trial.py CLIPS_DIR OWN_DIR OUT_JSON
CLIPS_DIR holds wav files and refs.json. OWN_DIR is where transcripts of the owner's saved
clips are written; it must be outside git.
"""
import gc
import glob
import json
import os
import re
import statistics
import sys
import time
import wave

import mlx.core as mx
import numpy as np
from mlx_audio.stt.utils import load

MODELS = {
    "qwen-0.6b (today)": "mlx-community/Qwen3-ASR-0.6B-bf16",
    "qwen-1.7b": "mlx-community/Qwen3-ASR-1.7B-8bit",
    "parakeet": "mlx-community/parakeet-tdt-0.6b-v3",
    "nemotron-stream": "mlx-community/nemotron-3.5-asr-streaming-0.6b-8bit",
    "voxtral-realtime": "mlx-community/Voxtral-Mini-4B-Realtime-2602-4bit",
}


def words(text):
    return re.sub(r"[^a-z0-9' ]+", " ", text.lower().replace("’", "'")).split()


def errors(ref, hyp):
    """Words to change, add or drop to turn HYP into REF."""
    row = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        prev, row[0] = row[0], i
        for j, h in enumerate(hyp, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (r != h))
    return row[-1]


def seconds(path):
    with wave.open(path) as w:
        return w.getnframes() / w.getframerate()


def read(model, path):
    out = model.generate(path)
    return (getattr(out, "text", "") or "").strip()


def live(model, path, step=0.2):
    """(text, seconds from the last sound to the final words) with the clip fed at speaking speed."""
    with wave.open(path) as w:
        audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    session, said = model.create_streaming_session(), []
    n, t0 = int(step * 16000), time.time()
    for k in range(0, len(audio), n):
        session.feed(audio[k:k + n])
        due = t0 + (k + n) / 16000
        while time.time() < due:          # decode while the next piece is still being "spoken"
            got = list(session.step(max_decode_tokens=4))
            said += got
            if not got:
                time.sleep(0.01)
    ended = time.time()
    session.close()
    while not session.done:
        said += list(session.step(max_decode_tokens=16))
    return "".join(said).strip(), time.time() - ended


def main(clips_dir, own_dir, out_json):
    # Several models in one process pass the desktop memory guard's 8 GB cap for Python.
    sys.path.insert(0, "/Users/alcatraz627/Code/local-models/lib")
    import hear
    hear.zrecover_grant(16, "speech model trial")
    mx.set_cache_limit(512 * 1024**2)
    refs = json.load(open(os.path.join(clips_dir, "refs.json")))
    public = sorted(refs)
    own = [p for p in sorted(glob.glob("/Users/alcatraz627/Code/local-models/outputs/hear/*/audio.wav"), reverse=True)
           if 2 <= seconds(p) <= 20][:10]
    result, mine = {}, {}
    for label, repo in MODELS.items():
        try:
            mx.reset_peak_memory()
            t = time.time()
            model = load(repo)
            row = {"repo": repo, "load_s": round(time.time() - t, 2)}
            read(model, public[0])                       # first call compiles; not timed
            took, wrong, total, audio = [], 0, 0, 0.0
            for p in public:
                t = time.time()
                text = read(model, p)
                took.append(time.time() - t)
                ref = words(refs[p])
                wrong += errors(ref, words(text))
                total += len(ref)
                audio += seconds(p)
            row.update(word_error_pct=round(100 * wrong / total, 1), words=total, clips=len(public),
                       median_s=round(statistics.median(took), 2), slowest_s=round(max(took), 2),
                       times_faster_than_speech=round(audio / sum(took), 1),
                       peak_gb=round(mx.get_peak_memory() / 1e9, 1))
            mine[label] = [read(model, p) for p in own]
            if hasattr(model, "create_streaming_session"):
                waits, wrong, total = [], 0, 0
                for p in public[:10]:
                    text, wait = live(model, p)
                    waits.append(wait)
                    wrong += errors(words(refs[p]), words(text))
                    total += len(words(refs[p]))
                row.update(live_wait_median_s=round(statistics.median(waits), 2), live_wait_slowest_s=round(max(waits), 2),
                           live_word_error_pct=round(100 * wrong / total, 1), live_clips=10)
            result[label] = row
            del model
        except Exception as e:      # one model failing is a finding, not the end of the run
            result[label] = {"repo": repo, "error": f"{type(e).__name__}: {e}"[:300]}
        gc.collect()
        mx.clear_cache()
        print(label, result[label], flush=True)
        json.dump(result, open(out_json, "w"), indent=2)
    os.makedirs(own_dir, exist_ok=True)
    with open(os.path.join(own_dir, "your-clips.md"), "w") as f:
        for i, p in enumerate(own):
            f.write(f"\n## {os.path.basename(os.path.dirname(p))} ({seconds(p):.1f} s)\n\n")
            for label in mine:
                f.write(f"- {label}: {mine[label][i]}\n")


if __name__ == "__main__":
    main(*sys.argv[1:4])
