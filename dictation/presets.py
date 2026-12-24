"""How dictation writes in each app: a few named ways, one of which is picked by the app the cursor is in.

A preset says which steps run. The owner's are in presets.json beside the history; until something is changed there, the ones
below are used. `use` is "auto" to go by the app, or the id of one preset to use everywhere.

lm hear presets [--json] · lm hear presets use auto|ID · lm hear presets set ID KEY VALUE · lm hear presets reset [ID]
"""
import argparse
import json
import os
import sys
from pathlib import Path

KEPT = Path(os.environ.get("LM_DICTATE_HOME") or Path.home() / ".config" / "lm" / "dictate") / "presets.json"
# What each switch does, in the order the app shows them.
SWITCHES = {
    "hums": "Drop um and uh",
    "marks": "Write spoken marks",
    "commands": "Write slash commands, flags and paths",
    "lists": "Number the things you list",
    "tidy": "Carry out changes of mind",
    "stop": "Keep the last full stop",
}
USUAL = {
    "id": "usual", "name": "Everywhere else", "symbol": "text.cursor", "apps": [],
    **dict.fromkeys(SWITCHES, True), "after": "",
}
BUILT_IN = [
    {**USUAL, "id": "prompts", "name": "Prompts", "symbol": "terminal",
     "apps": ["com.mitchellh.ghostty", "com.googlecode.iterm2", "com.apple.Terminal", "com.microsoft.VSCode", "com.todesktop.230313mzl4w4u92", "com.anthropic.claudefordesktop"]},
    {**USUAL, "id": "messages", "name": "Messages", "symbol": "bubble.left.and.bubble.right", "commands": False, "stop": False,
     "apps": ["com.tinyspeck.slackmacgap", "net.whatsapp.WhatsApp", "com.apple.MobileSMS", "com.hnc.Discord", "ru.keepcoder.Telegram", "org.whispersystems.signal-desktop"]},
    {**USUAL, "id": "writing", "name": "Notes and mail", "symbol": "note.text", "commands": False,
     "apps": ["com.apple.Notes", "com.apple.mail", "com.apple.TextEdit", "com.apple.iWork.Pages", "md.obsidian"]},
    {**USUAL, "id": "asis", "name": "As I said it", "symbol": "quote.opening", **dict.fromkeys(SWITCHES, False), "stop": True},
    USUAL,
]


# The phone's name for an app, and the Mac's name for the same one, so a preset holds on both.
ON_A_PHONE = {"com.whatsapp": "net.whatsapp.WhatsApp", "com.whatsapp.w4b": "net.whatsapp.WhatsApp", "com.Slack": "com.tinyspeck.slackmacgap",
              "com.google.android.apps.messaging": "com.apple.MobileSMS", "com.discord": "com.hnc.Discord", "org.telegram.messenger": "ru.keepcoder.Telegram",
              "org.thoughtcrime.securesms": "org.whispersystems.signal-desktop", "com.google.android.gm": "com.apple.mail",
              "com.google.android.keep": "com.apple.Notes", "com.anthropic.claude": "com.anthropic.claudefordesktop"}


class PresetError(Exception):
    pass


def kept():
    """What the owner changed: {use, presets: {id: {key: value}}}."""
    try:
        got = json.loads(KEPT.read_text())
        return {"use": got.get("use", "auto"), "presets": dict(got.get("presets") or {})}
    except (OSError, ValueError, AttributeError):
        return {"use": "auto", "presets": {}}


def every():
    """All presets, with the owner's changes laid over the built-in ones."""
    mine = kept()["presets"]
    return [{**p, **{k: v for k, v in mine.get(p["id"], {}).items() if k in p and type(v) is type(p[k])}} for p in BUILT_IN]


def pick(app=None):
    """The preset for this app, or the one the owner chose for everywhere."""
    all_of_them = {p["id"]: p for p in every()}
    use = kept()["use"]
    if use in all_of_them:
        return all_of_them[use]
    return next((p for p in all_of_them.values() if app and app in p["apps"]), all_of_them["usual"])


def save(data):
    KEPT.parent.mkdir(parents=True, exist_ok=True)
    part = KEPT.with_suffix(f".{os.getpid()}")
    part.write_text(json.dumps(data, indent=1))
    part.replace(KEPT)


def change(name, key, value):
    """Set one thing about one preset. An app moved to a preset leaves the one that had it."""
    base = next((p for p in BUILT_IN if p["id"] == name), None)
    if not base:
        raise PresetError(f"no preset {name}; there are {', '.join(p['id'] for p in BUILT_IN)}")
    if key in SWITCHES:
        if value not in ("on", "off"):
            raise PresetError(f"{key} is on or off")
        value = value == "on"
    elif key == "after":
        if value not in ("", "type", "wait"):
            raise PresetError("after is type, wait or empty, for the same as everywhere")
    elif key == "apps":
        value = [a.strip() for a in value.split(",") if a.strip()]
    else:
        raise PresetError(f"no such choice {key}; there are {', '.join([*SWITCHES, 'after', 'apps'])}")
    data = kept()
    if key == "apps":
        for p in every():
            if p["id"] != name and set(p["apps"]) & set(value):
                data["presets"].setdefault(p["id"], {})["apps"] = [a for a in p["apps"] if a not in value]
    data["presets"].setdefault(name, {})[key] = value
    save(data)


def main(argv):
    ap = argparse.ArgumentParser(prog="lm hear presets", description="how dictation writes in each app")
    ap.add_argument("do", nargs="?", default="list", choices=["list", "use", "set", "reset"])
    ap.add_argument("rest", nargs="*")
    ap.add_argument("--json", action="store_true", help="one JSON object on stdout")
    a = ap.parse_args(argv)
    try:
        if a.do == "use":
            if len(a.rest) != 1 or a.rest[0] not in ["auto", *(p["id"] for p in BUILT_IN)]:
                raise PresetError(f"use auto, or one of {', '.join(p['id'] for p in BUILT_IN)}")
            save({**kept(), "use": a.rest[0]})
        elif a.do == "set":
            if len(a.rest) != 3:
                raise PresetError("lm hear presets set ID KEY VALUE")
            change(*a.rest)
        elif a.do == "reset":
            data = kept()
            save({"use": data["use"] if a.rest else "auto", "presets": {k: v for k, v in data["presets"].items() if a.rest and k not in a.rest}})
    except PresetError as e:
        print(json.dumps({"ok": False, "error": "bad_preset", "message": str(e)}) if a.json else f"lm hear presets: {e}", file=sys.stdout if a.json else sys.stderr)
        return 2
    use = kept()["use"]
    if a.json:
        print(json.dumps({"ok": True, "use": use, "presets": every(), "switches": SWITCHES}))
        return 0
    print(f"in use    {'by the app in front' if use == 'auto' else use}\n")
    for p in every():
        off = [k for k in SWITCHES if not p[k]]
        print(f"{p['id']:<9} {p['name']:<16} {'everything on' if not off else 'off: ' + ', '.join(off)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
