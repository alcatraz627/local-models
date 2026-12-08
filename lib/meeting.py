#!/usr/bin/env python3
"""Puts names on the speakers of a recorded video call, using the name labels Meet draws on screen.

`lm hear --speakers` numbers the voices in a call. A Google Meet recording also shows
who is talking: the active speaker fills the frame with their name in the bottom left,
or, during a screen share, sits in a tile on the right with their name under it. This
reads those labels at the middle of each turn and gives each numbered voice the name it
was seen with, when one name clearly wins. Otherwise the voice stays a number, and the
reason is written down.

  meeting.py build VIDEO [--context "names, terms"]   every step below, in order; prints the folder
  meeting.py names RESULT.json VIDEO [--out DIR] [--margin 0.6] [--json]
  meeting.py turns DIR [--name N] [--grep WORDS] [--from T --to T]
  meeting.py around DIR TURN_ID [-n 6]
  meeting.py verify DIR DRAFT.md     every quote must be in the turn its line cites
  meeting.py candidates DIR          small local model marks possible feedback, commitments, decisions, plans
  meeting.py sections DIR            big local model splits the call into topics with cited notes
  meeting.py relisten DIR 46:20 46:40   hear a stretch again with the unrelated word model

`names` writes DIR/turns.jsonl (one row per turn, with a name or a reason) and
DIR/names.json (each voice, its votes and the frames behind them). DIR defaults to a
`meeting/` folder beside RESULT.json. How it binds: docs/11-speech-lane.md, "Names on a recorded Meet call".
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRAMES_SRC = ROOT / "lib" / "frames.swift"
FRAMES_BIN = ROOT / "outputs" / ".bin" / "frames"

# Where Meet draws a name label, as x, y, w, h fractions of the frame (top-left origin).
# Speaker view: the speaker fills the frame and the label sits bottom left.
# Screen share: the share takes the left three quarters and the speaker tile the right.
# Both are narrow on purpose: during a share, a wider bottom-left box lands on the shared
# app's own text (a customer name in a table read as a person).
REGIONS = {"speaker": "0,0.93,0.3,0.06", "share": "0.75,0.56,0.25,0.08"}
# A name read exactly this many times counts as a person. It only has to drop one-off
# misreads; the narrow regions keep screen text out. Higher, and a quiet person on a short
# recording never makes the roster and loses their turns to the previous speaker's tile.
ROSTER_MIN = 2
SIMILAR = 0.85        # an OCR misread this close to a roster name counts as that name
MIN_TURN_S = 2.0      # the highlight trails the audio, so a quick "yeah" shows the last speaker
NAME_RE = re.compile(r"^[A-Z][\w'.-]+(?: [A-Z][\w'.-]+){0,3}$")


def frames_bin() -> Path:
    """The compiled frame grabber, rebuilt when its source is newer."""
    if not FRAMES_BIN.exists() or FRAMES_BIN.stat().st_mtime < FRAMES_SRC.stat().st_mtime:
        FRAMES_BIN.parent.mkdir(parents=True, exist_ok=True)
        r = subprocess.run(["swiftc", "-O", "-suppress-warnings", str(FRAMES_SRC), "-o", str(FRAMES_BIN)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit(f"meeting: could not build the frame grabber: {r.stderr[-400:]}")
    return FRAMES_BIN


def sample_times(segs):
    """Three moments inside each turn long enough to trust, weighted to its second half.

    Meet moves the highlight a second or so after someone starts talking, so the start
    of a turn often still shows the previous speaker.
    """
    picks = []
    for i, s in enumerate(segs):
        span = s["end"] - s["start"]
        if span >= MIN_TURN_S:
            picks += [(i, round(s["start"] + span * f, 2)) for f in (0.45, 0.7, 0.92)]
    return picks


def grab(video: Path, times, out: Path):
    """Write one frame per time; returns {time: path}."""
    got = {}
    for k in range(0, len(times), 200):   # keeps the argument list short
        r = subprocess.run([str(frames_bin()), str(video), str(out), "--width", "1280", *map(str, times[k:k + 200])],
                           capture_output=True, text=True)
        for line in r.stdout.splitlines():
            t, p = line.split("\t")
            got[round(float(t), 2)] = p
    return got


def read_labels(paths, region: str):
    """OCR one region of many frames; returns {path: [(text, confidence)]}."""
    out = {}
    for k in range(0, len(paths), 100):
        r = subprocess.run(["mac-ocr", *paths[k:k + 100], "--format", "jsonl", "--roi", REGIONS[region],
                            "-l", "en-US", "--no-language-correction"], capture_output=True, text=True)
        for line in r.stdout.splitlines():
            row = json.loads(line)
            out[row["source"]["path"]] = [(o["text"].strip(), o["confidence"]) for o in row["observations"]]
    return out


def label_of(obs):
    """The one name-shaped line in a region, or None. Several candidates means it is not a label."""
    names = [t for t, c in obs if c >= 0.5 and NAME_RE.match(t) and len(t) >= 3]
    return names[0] if len(names) == 1 else None


def roster_of(raw_names):
    """Fold OCR misreads into the names read often, and drop the rest.

    "Aakarsh Choprac" and "Christina Seon" are one-off misreads of a label that was read
    correctly many times. A name read only once and close to no roster name is most
    likely a misread too, and is dropped.
    """
    from difflib import SequenceMatcher

    def close(n, r):
        # A first name alone ("Christina") is a cut-off label of the full one.
        return SequenceMatcher(None, n.lower(), r.lower()).ratio() >= SIMILAR or r.lower().startswith(n.lower() + " ")

    roster, fold = [], {}
    for n, k in Counter(raw_names).most_common():   # most-read first, so a misread meets its original
        match = next((r for r in roster if close(n, r)), None)
        if match:
            fold[n] = match
        elif k >= ROSTER_MIN:
            roster.append(n)
            fold[n] = n
    return roster, fold


def bind(segs, votes, margin: float):
    """Give each voice the name it was seen with most, when that name has a clear majority.

    Two voices may end up with one name, because the speaker model sometimes splits a
    quiet person into several voices. But when a voice's top name belongs more strongly
    to another voice and the weaker voice was also seen with a name nobody else holds,
    the top name is most likely the previous speaker's tile, so the weaker voice takes
    its own name instead.
    """
    by_voice = defaultdict(Counter)
    for i, name in votes:
        by_voice[segs[i]["speaker"]][name] += 1
    owner = {}   # each name's strongest voice
    for voice, c in by_voice.items():
        for name, n in c.items():
            if name not in owner or n > by_voice[owner[name]][name]:
                owner[name] = voice

    names = {}
    for voice in sorted({s["speaker"] for s in segs}, key=str):
        c = by_voice.get(voice, Counter())
        total = sum(c.values())
        if not total:
            names[voice] = {"name": None, "reason": "no readable label during this voice's turns", "votes": {}}
            continue
        entry = {"votes": dict(c.most_common())}
        top, n = c.most_common(1)[0]
        own = [(m, k) for m, k in c.most_common() if owner[m] == voice and k >= 2]
        if owner[top] != voice and own:
            # The top name is another voice's tile still on screen; this voice's own name is the runner-up.
            top, n = own[0]
            total -= c.most_common(1)[0][1]
            entry["note"] = f"set aside {c.most_common(1)[0][0]} as the previous speaker's tile"
        share = n / total if total else 0
        entry["share"] = round(share, 2)
        if share >= margin and total >= 2:
            entry["name"] = top
        else:
            entry["name"] = None
            entry["reason"] = (f"only {total} readable frame(s)" if total < 2
                               else f"no clear winner: {top} has {share:.0%} of {total} frames")
        names[voice] = entry
    return names


def cmd_names(a) -> int:
    result = Path(a.result)
    tr = json.loads(result.read_text())
    segs = tr["segments"]
    out = Path(a.out) if a.out else result.parent / "meeting"
    frames_dir = out / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    if a.offset:   # the transcript is of a clip that starts this far into the video
        segs = [dict(s, start=s["start"] + a.offset, end=s["end"] + a.offset) for s in segs]
    picks = sample_times(segs)
    print(f"meeting: {len(segs)} turns, reading {len(picks)} frames", file=sys.stderr)
    paths = grab(Path(a.video), [t for _, t in picks], frames_dir)
    plist = sorted(set(paths.values()))
    speaker_view, share_view = read_labels(plist, "speaker"), read_labels(plist, "share")

    # A share-tile label means the frame is a share, where the bottom left is the shared
    # screen, so the tile is read first.
    seen_raw = []
    for i, t in picks:
        p = paths.get(t)
        if not p:
            continue
        sv, sh = label_of(speaker_view.get(p, [])), label_of(share_view.get(p, []))
        name, where = (sh, "share") if sh else ((sv, "speaker") if sv else (None, "none"))
        seen_raw.append((i, t, p, name, where))
    roster, fold = roster_of([n for *_, n, _ in seen_raw if n])

    votes, per_turn, layout = [], defaultdict(list), Counter()
    for i, t, p, raw, where in seen_raw:
        name = fold.get(raw) if raw else None
        if raw and not name:
            where = "unlisted"
        layout[where] += 1
        per_turn[i].append({"t": t, "name": name, "read": raw, "layout": where, "frame": p})
        if name:
            votes.append((i, name))

    names = bind(segs, votes, a.margin)
    rows, agree, checked = [], 0, 0
    for i, s in enumerate(segs):
        seen = [f["name"] for f in per_turn.get(i, []) if f["name"]]
        bound = names[s["speaker"]]["name"]
        if seen and bound:
            checked += 1
            agree += Counter(seen).most_common(1)[0][0] == bound
        rows.append({"id": f"t{i:04d}", "start": s["start"], "end": s["end"], "voice": s["speaker"],
                     "name": bound, "seen": seen, "text": s["text"]})
    (out / "turns.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    report = {"turns": len(segs), "frames": len(plist), "layout": dict(layout), "roster": roster,
              "voices": len(names), "named": sum(1 for v in names.values() if v["name"]),
              "turn_agreement": round(agree / checked, 3) if checked else None, "turns_checked": checked}
    (out / "names.json").write_text(json.dumps({"report": report, "voices": names,
                                                "frames": {f"t{i:04d}": v for i, v in per_turn.items()}}, indent=1))
    if a.json:
        print(json.dumps({"report": report, "voices": names}))
    else:
        print(json.dumps(report, indent=1))
        for v, e in names.items():
            print(f"  Speaker {v}: {e['name'] or '(none)'}  {e.get('reason', '')}  votes={e['votes']}")
        print(f"wrote {out}/turns.jsonl and names.json")
    return 0


def load_turns(d: Path):
    return [json.loads(l) for l in (d / "turns.jsonl").read_text().splitlines()]


def show(r) -> str:
    who = r["name"] or f"Speaker {r['voice']}"
    m, s = divmod(int(r["start"]), 60)
    return f"{r['id']} [{m:02d}:{s:02d}] {who}: {r['text']}"


def cmd_turns(a) -> int:
    rows = load_turns(Path(a.dir))
    words = [w.lower() for w in (a.grep or "").split("|") if w]
    for r in rows:
        if a.name and a.name.lower() not in (r["name"] or "").lower():
            continue
        if words and not any(w in r["text"].lower() for w in words):
            continue
        if (a.start is not None and r["start"] < a.start) or (a.to is not None and r["start"] > a.to):
            continue
        print(show(r))
    return 0


QUOTE_RE = re.compile(r"[\"“]([^\"”]{4,})[\"”]")
TURN_RE = re.compile(r"\bt\d{4}\b")


def norm_words(text: str):
    return re.findall(r"[a-z0-9']+", text.lower())


def quote_found(quote: str, texts) -> bool:
    """True when every piece of a quote (split at "...") appears, word for word, in one of the texts."""
    quote = re.sub(r"\[[^\]]*\]", "...", quote)   # [unclear: ...] and similar notes are not quoted words
    pieces = [norm_words(p) for p in re.split(r"\.\.\.|…", quote)]
    hay = [" " + " ".join(norm_words(t)) + " " for t in texts]
    return all(any(f" {' '.join(p)} " in h for h in hay) for p in pieces if p)


def check_quotes(draft: str, rows):
    """Every quoted phrase in a draft must appear in a turn the same line cites.

    A line that quotes without citing a turn id is reported too, because nobody can
    check it. This proves the words were said in that turn. It does not prove the
    line describes them fairly; that still takes a reader.
    """
    by_id = {r["id"]: r["text"] for r in rows}
    ok, bad, uncited = 0, [], []
    for n, line in enumerate(draft.splitlines(), 1):
        quotes = QUOTE_RE.findall(line)
        if not quotes:
            continue
        ids = TURN_RE.findall(line)
        if not ids:
            uncited += [{"line": n, "quote": q[:80]} for q in quotes]
            continue
        # A range "t0247 to t0252" cites every turn between.
        nums = sorted(int(i[1:]) for i in ids)
        span = range(nums[0], nums[-1] + 1) if " to t" in line else nums
        texts = [by_id[f"t{k:04d}"] for k in span if f"t{k:04d}" in by_id]
        for q in quotes:
            if quote_found(q, texts):
                ok += 1
            else:
                bad.append({"line": n, "quote": q[:80], "cited": ids})
    return {"quotes_ok": ok, "not_in_cited_turn": bad, "quoted_without_a_turn": uncited}


def cmd_verify(a) -> int:
    out = check_quotes(Path(a.draft).read_text(), load_turns(Path(a.dir)))
    print(json.dumps(out, indent=1))
    return 0 if not out["not_in_cited_turn"] else 1


def ask_q(intent: str, text: str, tier: str, timeout: int = 900) -> dict:
    """Run one schema-bound local model call through q and return its parsed data."""
    schema = ROOT / "intents" / f"{intent}.schema.json"
    r = subprocess.run([str(ROOT / "bin" / "q"), "--intent", intent, "-m", tier, "--json", "--no-route",
                        "--ctx", "-", "--format", str(schema), "--timeout", str(timeout), "--max-ctx", "600000",
                        "go"], input=text, capture_output=True, text=True)
    try:
        reply = json.loads(r.stdout)
    except ValueError:
        sys.exit(f"meeting: q {intent} gave no JSON: {(r.stderr or r.stdout)[-300:]}")
    if not reply.get("ok"):
        sys.exit(f"meeting: q {intent} failed: {json.dumps(reply)[:300]}")
    return reply   # data can still be None when the reply did not parse; callers decide


def provenance(intent: str, reply: dict) -> dict:
    import hashlib
    prompt = (ROOT / "intents" / f"{intent}.toml").read_bytes()
    return {"intent": intent, "model": reply.get("model"), "prompt_sha": hashlib.sha1(prompt).hexdigest()[:10],
            "ms": reply.get("ms")}


def cmd_candidates(a) -> int:
    """Sweep the whole call in overlapping chunks with the small model; keep every span, deduplicated."""
    d = Path(a.dir)
    rows = load_turns(d)
    by_id = {r["id"]: r for r in rows}
    step = a.chunk - a.overlap
    starts = list(range(0, max(1, len(rows) - a.overlap), step))
    print(f"meeting: {len(rows)} turns in {len(starts)} chunks on the {a.tier} model", file=sys.stderr)
    out = d / "layer2"
    out.mkdir(exist_ok=True)
    spans, seen, runs, failed = [], set(), [], []

    def sweep(part, label):
        """One chunk; a reply that does not parse (a small model stuck repeating a line) is retried as two halves."""
        reply = ask_q("meeting-candidates", "\n".join(show(r) for r in part), a.tier)
        runs.append(provenance("meeting-candidates", reply))
        if reply.get("data"):
            return reply["data"]["spans"]
        (out / f"chunk{label}-unparsed.txt").write_text(reply.get("text") or "")
        if len(part) < 12:
            failed.append({"chunk": label, "first": part[0]["id"], "last": part[-1]["id"]})
            return []
        half = len(part) // 2
        return sweep(part[:half + 2], f"{label}a") + sweep(part[half - 2:], f"{label}b")

    for k, s in enumerate(starts, 1):
        found = sweep(rows[s:s + a.chunk], str(k))
        print(f"meeting: chunk {k} of {len(starts)}: {len(found)} spans", file=sys.stderr)
        for sp in found:
            ids = [i for i in sp["turns"] if i in by_id]
            key = (sp["kind"], tuple(ids))
            if not ids or key in seen:
                continue
            seen.add(key)
            sp["turns"] = ids
            sp["quote_ok"] = quote_found(sp["quote"], [by_id[i]["text"] for i in ids])
            sp["speakers"] = sorted({by_id[i]["name"] or f"Speaker {by_id[i]['voice']}" for i in ids})
            spans.append(sp)
    spans.sort(key=lambda sp: sp["turns"][0])
    (out / "candidates.jsonl").write_text("".join(json.dumps(sp) + "\n" for sp in spans))
    (out / "candidates.meta.json").write_text(json.dumps({"runs": runs, "chunk": a.chunk, "overlap": a.overlap,
                                                          "failed_chunks": failed}, indent=1))
    kinds = Counter(sp["kind"] for sp in spans)
    print(json.dumps({"spans": len(spans), "kinds": dict(kinds),
                      "quotes_exact": sum(sp["quote_ok"] for sp in spans), "failed_chunks": failed}))
    return 1 if failed else 0


def cmd_sections(a) -> int:
    """One pass of the big local model over the whole call: topics, kinds and cited notes."""
    d = Path(a.dir)
    rows = load_turns(d)
    reply = ask_q("meeting-sections", "\n".join(show(r) for r in rows), a.tier, timeout=1800)
    secs = reply["data"]["sections"]
    ids = {r["id"] for r in rows}
    for s in secs:
        s["cites_ok"] = all(c in ids for p in s["points"] for c in TURN_RE.findall(p))
    out = d / "layer2"
    out.mkdir(exist_ok=True)
    (out / "sections.json").write_text(json.dumps({"provenance": provenance("meeting-sections", reply),
                                                   "sections": secs}, indent=1))
    for s in secs:
        print(f"{s['first']}-{s['last']}  {s['kind']:<9} {s['title']}  ({', '.join(s['projects'])})")
    return 0


def seconds_of(t: str) -> float:
    """23:14, 1:02:03 or 1394.5, as seconds."""
    parts = [float(p) for p in t.split(":")]
    return sum(p * 60 ** i for i, p in enumerate(reversed(parts)))


def cmd_relisten(a) -> int:
    """Hear one stretch of the call again with the word model, which is unrelated to the speaker model.

    For a turn that reads wrong (a word repeated dozens of times, a term that makes no
    sense), the second model's version shows whether the audio or the first model was at
    fault. It prints both versions; it changes nothing.
    """
    import tempfile
    import wave
    d = Path(a.dir)
    audio = d.parent / "audio.wav"
    start, end = seconds_of(a.start), seconds_of(a.end)
    with tempfile.TemporaryDirectory() as tmp:
        clip = Path(tmp) / "span.wav"
        with wave.open(str(audio), "rb") as w:
            rate = w.getframerate()
            w.setpos(int(start * rate))
            frames = w.readframes(int((end - start) * rate))
            params = w.getparams()
        with wave.open(str(clip), "wb") as o:
            o.setparams(params)
            o.writeframes(frames)
        cmd = [str(ROOT / "bin" / "hear"), str(clip), "--json"] + (["--context", a.context] if a.context else [])
        r = subprocess.run(cmd, capture_output=True, text=True)
    try:
        again = json.loads(r.stdout)["text"]
    except (ValueError, KeyError):
        sys.exit(f"meeting: lm hear failed on the span: {(r.stderr or r.stdout)[-300:]}")
    print("first pass:")
    for row in load_turns(d):
        if row["end"] > start and row["start"] < end:
            print("  " + show(row))
    print(f"heard again ({a.start} to {a.end}, word model):\n  {again}")
    return 0


def cmd_build(a) -> int:
    """Everything mechanical for one recording, in order: speakers, names, candidates, sections.

    It leaves a meeting folder that a person or a Claude seat can question with turns,
    around, relisten and verify. Each step can also be run alone.
    """
    from types import SimpleNamespace
    video = Path(a.video).resolve()
    cmd = [str(ROOT / "bin" / "hear"), str(video), "--speakers", "--json"] + (["--context", a.context] if a.context else [])
    print(f"meeting: transcribing with speakers (about a quarter of the recording's length)", file=sys.stderr)
    r = subprocess.run(cmd, stdout=subprocess.PIPE, text=True)
    try:
        run = Path(json.loads(r.stdout)["artifact"])
    except (ValueError, KeyError):
        sys.exit(f"meeting: lm hear did not finish: {r.stdout[-300:]}")
    d = run / "meeting"
    steps = [("names", lambda: cmd_names(SimpleNamespace(result=str(run / "result.json"), video=str(video), out=str(d),
                                                       margin=0.6, offset=0.0, json=False))),
             ("candidates", lambda: cmd_candidates(SimpleNamespace(dir=str(d), tier="small", chunk=55, overlap=5))),
             ("sections", lambda: cmd_sections(SimpleNamespace(dir=str(d), tier="big")))]
    for name, step in steps:
        print(f"meeting: {name}", file=sys.stderr)
        if step() != 0:
            print(f"meeting: {name} reported a problem; the folder is usable up to here: {d}", file=sys.stderr)
            return 1
    print(d)
    return 0


def cmd_around(a) -> int:
    rows = load_turns(Path(a.dir))
    idx = next((k for k, r in enumerate(rows) if r["id"] == a.turn), None)
    if idx is None:
        sys.exit(f"meeting: no turn {a.turn}")
    for r in rows[max(0, idx - a.n):idx + a.n + 1]:
        print(("> " if r["id"] == a.turn else "  ") + show(r))
    return 0


def main(argv) -> int:
    ap = argparse.ArgumentParser(prog="meeting", description="names on call speakers, and turns to read")
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("names", help="read on-screen name labels and bind them to voices")
    n.add_argument("result")
    n.add_argument("video")
    n.add_argument("--out", default="")
    n.add_argument("--margin", type=float, default=0.6)
    n.add_argument("--offset", type=float, default=0.0, help="seconds into the video where the transcript starts")
    n.add_argument("--json", action="store_true")
    t = sub.add_parser("turns", help="print turns, filtered")
    t.add_argument("dir")
    t.add_argument("--name", default="")
    t.add_argument("--grep", default="", help="words to match, separated by |")
    t.add_argument("--from", dest="start", type=float)
    t.add_argument("--to", type=float)
    r = sub.add_parser("around", help="a turn with its neighbours")
    r.add_argument("dir")
    r.add_argument("turn")
    r.add_argument("-n", type=int, default=6)
    v = sub.add_parser("verify", help="check that every quote in a draft is in the turn it cites")
    v.add_argument("dir")
    v.add_argument("draft")
    c = sub.add_parser("candidates", help="small-model sweep: every span that might be feedback, a commitment, a decision or a plan")
    c.add_argument("dir")
    c.add_argument("--tier", default="small")
    c.add_argument("--chunk", type=int, default=55)
    c.add_argument("--overlap", type=int, default=5)
    s = sub.add_parser("sections", help="big-model pass: topics, kinds and cited notes")
    s.add_argument("dir")
    s.add_argument("--tier", default="big")
    h = sub.add_parser("relisten", help="hear a stretch again with the unrelated word model")
    h.add_argument("dir")
    h.add_argument("start", help="mm:ss or seconds")
    h.add_argument("end", help="mm:ss or seconds")
    h.add_argument("--context", default="", help="names and terms to spell right")
    b = sub.add_parser("build", help="run every mechanical step on one recording")
    b.add_argument("video")
    b.add_argument("--context", default="", help="names and terms to spell right")
    a = ap.parse_args(argv)
    return {"names": cmd_names, "turns": cmd_turns, "around": cmd_around, "verify": cmd_verify,
            "candidates": cmd_candidates, "sections": cmd_sections, "relisten": cmd_relisten,
            "build": cmd_build}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
