"""The history of what was dictated on the owner's phones: the words, the sound, and how each one went.

A phone's keyboard sends its sound to this Mac and gets words back (hear_stream.py). The owner wants all of
it kept, so that a dictation that broke can be read, heard and explained later. Each one is a folder:

    outputs/hear/phone/20261224T151230-my-phone-3f9c1a20/
        dictation.json      the words, every message with its time, how it ended; `phone` is the phone's own account
        sound.wav           what the microphone sent
        phone-sound.wav     sound the phone kept and heard alone, when it sent that later

Everything stays on this Mac, readable by the owner only, and nothing is ever deleted here.

    lm hear phone                 the last 20
    lm hear phone 3               number 3 in full
    lm hear phone 3 --play        its sound
    lm hear phone --from pixel    one phone's, by the start of its name
"""
import argparse
import array
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import threading
import time
import wave

ROOT = pathlib.Path(__file__).resolve().parent.parent
RATE = 16000
writing = threading.Lock()          # the Mac's half and the phone's can come at the same moment
ENDS = {"ok": "ok", "cancelled": "cancelled", "hung_up": "phone hung up"}


def home():
    return pathlib.Path(os.environ.get("LM_HEAR_PHONE_HOME") or ROOT / "outputs" / "hear" / "phone")


def tag(device, dictation):
    """The part of a folder's name that says whose dictation it is. Both come from a phone, so neither is used as it is."""
    return re.sub(r"[^A-Za-z0-9_-]+", "-", device)[:40] + "-" + hashlib.sha256(dictation.encode()).hexdigest()[:8]


def write_sound(path, sound):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(sound[:len(sound) // 2 * 2])


def write_json(path, value):
    fresh = path.with_suffix(".new")
    fresh.write_text(json.dumps(value, ensure_ascii=False, indent=1))
    fresh.replace(path)


def new_folder(device, dictation, began):
    name = time.strftime("%Y%m%dT%H%M%S", time.localtime(began)) + "-" + tag(device, dictation)
    for n in range(1, 100):
        folder = home() / (name if n == 1 else f"{name}.{n}")
        try:
            folder.mkdir(parents=True, mode=0o700)
            return folder
        except FileExistsError:
            continue            # the same dictation, picked up again within a second
    raise OSError(f"no free name for {name}")


def found(device, dictation):
    """This dictation's newest folder and what is in it, or None. A folder with nothing readable in it was left by a full disk."""
    for folder in sorted(home().glob("*-" + tag(device, dictation) + "*"), reverse=True):
        try:
            return folder, json.loads((folder / "dictation.json").read_text())
        except (OSError, ValueError):
            continue


def keep(device, record, sound):
    """Keep one dictation this Mac heard, with the phone's own account when that came first."""
    record = {"device": device, **record}
    with writing:
        before = found(device, record["id"])
        if before and before[1]["result"] == "not_heard_here":
            folder, record["phone"] = before[0], before[1]["phone"]
        else:
            folder = new_folder(device, record["id"], record["began"])
        # The words first: they are small, and worth more than the sound when the disk is nearly full.
        write_json(folder / "dictation.json", record)
    if sound:
        write_sound(folder / "sound.wav", sound)
    return folder


def told(device, account, sound):
    """Keep the phone's own account of a dictation, beside the Mac's when the Mac heard it too."""
    with writing:
        mine = found(device, account["id"])
        if mine:
            folder, record = mine
        else:
            began, seconds = account.get("began"), account.get("seconds")
            began = began / 1000 if type(began) in (int, float) and 0 < began / 1000 <= time.time() else time.time()     # it may be told days later
            folder = new_folder(device, account["id"], began)
            record = {"id": account["id"], "began": began, "result": "not_heard_here", "words": "", "seconds": seconds if type(seconds) in (int, float) else 0}
        write_json(folder / "dictation.json", {"device": device, **record, "phone": account})
    if sound:
        write_sound(folder / "phone-sound.wav", sound)
    return folder


def rows():
    """Every dictation kept, newest first."""
    out = []
    for folder in sorted(home().glob("*T*-*"), reverse=True):
        try:
            out.append((folder, json.loads((folder / "dictation.json").read_text())))
        except (OSError, ValueError):
            continue            # still being written
    return out


# What a phone may read back: its own dictations and nobody else's. A key is a folder's name, and only ever compared with them.

def own(names, key=None):
    """The dictations of one device, which may have gone by several NAMES."""
    return [(folder, r) for folder, r in rows() if r.get("device") in names and key in (None, folder.name)]


def page(names, before="", many=50):
    """This device's dictations, newest first, those older than the key BEFORE. `more` is the key to ask on from, or None."""
    all_of_them = own(names)
    older = [(f, r) for f, r in all_of_them if not before or f.name < before]
    shown = older[:max(1, min(many, 200))]
    return {"kept": len(all_of_them), "more": shown[-1][0].name if len(older) > len(shown) else None,
            "dictations": [{"key": f.name, "id": r["id"], "began": round(r["began"] * 1000), "seconds": r["seconds"], "result": r["result"],
                            "words": words(r), "app": (r.get("phone") or {}).get("app") or r.get("app") or "", "sound": bool(sound_of(f))} for f, r in shown]}


def one(names, key):
    """All of one dictation, with what is needed to draw it: how loud it was from start to end, and when each sentence was said."""
    for folder, r in own(names, key):
        base = r.get("from_ms") or 0
        said = [{"text": m["text"], "from_ms": m["from_ms"] - base, "to_ms": m["to_ms"] - base} for m in r.get("messages") or [] if m["type"] == "final"]
        path = sound_of(folder)
        return {"key": folder.name, **{k: v for k, v in r.items() if k not in ("device", "messages", "names", "load")}, "began": round(r["began"] * 1000),
                "sentences": said, "sound": bool(path), "levels": levels(path) if path else []}
    return None


def sound_of(folder):
    """The sound of one dictation: what this Mac heard, or what the phone heard alone."""
    return next((folder / n for n in ("sound.wav", "phone-sound.wav") if (folder / n).exists()), None)


def levels(path, many=200):
    """How loud each of MANY equal parts is, 0 to 100. The loudest few may all be 100, so that one cough does not flatten the talk."""
    with wave.open(str(path), "rb") as w:
        sound = array.array("h", w.readframes(w.getnframes()))
    if not sound:
        return []
    many = min(many, len(sound))
    parts = [sound[i * len(sound) // many:(i + 1) * len(sound) // many] for i in range(many)]
    loud = [(sum(x * x for x in part) / len(part)) ** 0.5 for part in parts]
    top = sorted(loud)[many * 95 // 100] or max(loud) or 1
    return [round(min(100, 100 * x / top)) for x in loud]


def ended(r):
    account = r.get("phone") or {}
    said = "phone alone" if r["result"] == "not_heard_here" else ENDS.get(r["result"], r["result"].replace("_", " "))
    return said + (f", {account['ended']}" if account.get("ended") else "")


def words(r):
    account = r.get("phone") or {}
    return account.get("typed") or r.get("tidied") or r["words"] or r.get("open") or "no words"


def line(n, r, whose=0):
    at = time.strftime("%d %b %H:%M", time.localtime(r["began"]))
    text = " ".join(words(r).split())
    phone = f"{r['device'][:whose]:<{whose}}  " if whose else ""
    return f"{n:>3}  {at}  {phone}{r['seconds']:>5.1f} s  {ended(r):<14}  {text[:80]}{'…' if len(text) > 80 else ''}"


def whole(folder, r):
    account = r.get("phone") or {}
    out = [f"{time.strftime('%d %b %Y %H:%M:%S', time.localtime(r['began']))}   {r['device']}   {r['seconds']:.1f} s   {ended(r)}", ""]
    out += ["The Mac heard", f"  {r['words'] or 'no words'}"]
    if r.get("open"):
        out.append(f"  not finished: {r['open']}")
    if r.get("tidied"):
        out += ["Tidied", *(f"  {x}" for x in r["tidied"].splitlines())]
    if account:
        out += ["The phone typed", f"  {account.get('typed') or 'nothing'}" + (f"   in {account['app']}" if account.get("app") else "")]
    facts = [("Speech model", None if r.get("warm") is None else "loaded" if r["warm"] else "still loading"),
             ("First words", f"{r['first_words_ms'] / 1000:.2f} s after the start" if r.get("first_words_ms") is not None else None),
             ("Longest gap in the sound", f"{r['longest_gap_ms'] / 1000:.2f} s" if r.get("longest_gap_ms") is not None else None),
             ("Mac load", r.get("load")), ("The line", r.get("line"))]
    out += [""] + [f"{name}: {value}" for name, value in facts if value is not None]
    return "\n".join(out + ["", str(folder)])


def main(argv):
    ap = argparse.ArgumentParser(prog="lm hear phone", description="what was dictated on your phones: the words, the sound and how each went")
    ap.add_argument("number", nargs="?", type=int, help="show this one in full; 1 is the newest")
    ap.add_argument("--play", action="store_true", help="play its sound")
    ap.add_argument("--from", dest="phone", default="", metavar="PHONE", help="only this phone's, by the start of its name")
    ap.add_argument("--last", type=int, default=20, metavar="N", help="how many to list (default 20)")
    ap.add_argument("--json", action="store_true", help="one JSON object on stdout")
    a = ap.parse_args(argv)
    kept = [(f, r) for f, r in rows() if r["device"].lower().startswith(a.phone.lower())]
    if a.number is None:
        shown = kept[:max(a.last, 0)]
        if a.json:
            print(json.dumps({"ok": True, "kept": len(kept), "dictations": [{"number": n, "folder": str(f), **r} for n, (f, r) in enumerate(shown, 1)]}, ensure_ascii=False))
        else:
            names = {r["device"] for _, r in shown}
            whose = min(16, max(map(len, names))) if len(names) > 1 else 0
            print("\n".join(line(n, r, whose) for n, (_, r) in enumerate(shown, 1)) or "none yet")
        return 0
    if not 1 <= a.number <= len(kept):
        print(json.dumps({"ok": False, "code": "no_such_dictation"}) if a.json else f"lm hear phone: there is no number {a.number}; {len(kept)} are kept", file=sys.stdout if a.json else sys.stderr)
        return 12
    folder, r = kept[a.number - 1]
    print(json.dumps({"ok": True, "folder": str(folder), **r}, ensure_ascii=False) if a.json else whole(folder, r), flush=True)
    if a.play:
        for name in ("sound.wav", "phone-sound.wav"):
            if (folder / name).exists():
                return subprocess.run(["afplay", str(folder / name)]).returncode
        print("lm hear phone: no sound was kept for it", file=sys.stderr)
        return 12
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
