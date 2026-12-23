#!/usr/bin/env python3
"""Sets the key that starts dictation anywhere on the Mac, and runs the small program behind it.

Choosing a key is what installs the program; choosing off removes it. The program is
dictation/app/dictate.swift, built here as zdictator.app in ~/Applications, started at login by
launchd as gcc-lm-dictate and listed in Switchboard. The key itself is the setting hear.key.

Usage: lm hear key [--json] · lm hear key press · lm hear key <name>|off · lm hear key restart
"""
import hashlib
import json
import os
import pathlib
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lib"))
import settings  # noqa: E402

UID = os.getuid()
LABEL = "com.alcatraz.gcc-lm-dictate"
SOURCES = [*sorted((ROOT / "dictation" / "app").glob("*.swift")),
           *sorted((ROOT / "dictation" / "app" / "Vendor" / "ClaudeMacKit").glob("*.swift")), ROOT / "dictation" / "app" / "Widget" / "VoiceState.swift"]
WIDGET = [*sorted((ROOT / "dictation" / "app" / "Widget").glob("*")), *sorted((ROOT / "dictation" / "app" / "Vendor" / "ClaudeMacWidget").glob("*"))]      # a program of its own, inside the app
AGENTS = pathlib.Path(os.environ.get("LM_DICTATE_AGENTS") or pathlib.Path.home() / "Library" / "LaunchAgents")
HOME = pathlib.Path(os.environ.get("LM_DICTATE_HOME") or pathlib.Path.home() / ".config" / "lm" / "dictate")
LAUNCHCTL = os.environ.get("LM_DICTATE_LAUNCHCTL") or "launchctl"
BUILD = os.environ.get("LM_DICTATE_BUILD")          # tests: a command that stands in for swiftc
LOGS = pathlib.Path.home() / ".claude" / "logs" / "launchd"
APPS = pathlib.Path(os.environ.get("LM_DICTATE_APPS") or (HOME if os.environ.get("LM_DICTATE_HOME") else pathlib.Path.home() / "Applications"))
APP = APPS / "zdictator.app"                         # the Dock shows this name; the program inside keeps its own, and so do its permissions
BEFORE = HOME / "Dictation.app"                      # where it was until it was called zdictator
PROGRAM = APP / "Contents" / "MacOS" / "gcc-lm-dictate"
PLIST = AGENTS / f"{LABEL}.plist"
CONFIG, STATUS = HOME / "config.json", HOME / "status.json"
PRIVACY = "System Settings, Privacy & Security, "


class DictateError(Exception):
    """Something that stopped the dictation key, with what to do about it."""

    def __init__(self, code, plain, remedy="", exit_code=1):
        super().__init__(plain)
        self.code, self.plain, self.remedy, self.exit_code = code, plain, remedy, exit_code


def chosen(key="hear.key"):
    """A setting from the settings file. The environment is not read: the program serves every app, not one call."""
    return settings.resolve(settings.rows_by_key()[key], settings.read_file(), {})[0]


def ctl(*args):
    return subprocess.run([LAUNCHCTL, *args], capture_output=True, text=True, timeout=30)


def running():
    r = ctl("print", f"gui/{UID}/{LABEL}")
    return r.returncode == 0 and bool(re.search(r"^\s*state = running", r.stdout, re.M))


def signer():
    """The first code-signing identity on this Mac, or "-" for none. With a real identity macOS keeps
    the permissions after a rebuild; without one it asks again."""
    r = subprocess.run(["security", "find-identity", "-v", "-p", "codesigning"], capture_output=True, text=True)
    m = re.search(r"\d+\) ([0-9A-F]{40}) ", r.stdout)
    return m.group(1) if m else "-"


def compile_line(out):
    """The command that builds the program. The newest macOS SDK needs a SwiftUI plugin that only full Xcode has;
    with the command line tools alone, the macOS 26 SDK beside it builds the same program."""
    tools = pathlib.Path("/Library/Developer/CommandLineTools")
    old = tools / "SDKs" / "MacOSX26.sdk"
    dev = subprocess.run(["xcode-select", "-p"], capture_output=True, text=True).stdout.strip()
    use = ["-sdk", str(old)] if dev == str(tools) and old.exists() and not (tools / "usr/lib/swift/host/plugins/libSwiftUIMacros.dylib").exists() else []
    return [*(BUILD or "swiftc").split(), "-O", "-o", str(out), "-parse-as-library", *use, *map(str, SOURCES)]


def icon():
    """The app's icon file, drawn by the program itself so the picture has one source."""
    with tempfile.TemporaryDirectory() as tmp:
        big, folder = os.path.join(tmp, "icon.png"), os.path.join(tmp, "AppIcon.iconset")
        os.mkdir(folder)
        lines = [[str(PROGRAM), "--icon", big]]
        for size in (16, 32, 128, 256, 512):
            for scale, name in ((1, f"icon_{size}x{size}.png"), (2, f"icon_{size}x{size}@2x.png")):
                lines.append(["sips", "-z", str(size * scale), str(size * scale), big, "--out", os.path.join(folder, name)])
        lines.append(["iconutil", "-c", "icns", folder, "-o", str(APP / "Contents" / "Resources" / "AppIcon.icns")])
        for line in lines:
            r = subprocess.run(line, capture_output=True, text=True, timeout=60)
            if r.returncode:
                raise DictateError("icon_failed", f"the dictation icon was not made: {r.stderr.strip()[:200]}")


def stamp():
    """What the source is now, to compare with what the app was built from."""
    notes = [line for line in (ROOT / "CHANGELOG.md").read_text().splitlines() if "dictation" in line.lower()]      # shown in About
    return hashlib.sha256(b"".join(f.read_bytes() for f in [*SOURCES, *WIDGET, ROOT / "VERSION"]) + "\n".join(notes).encode()).hexdigest()[:16]


def current():
    """True when the app was built from the source as it is now."""
    mark = HOME / "built-from"
    return PROGRAM.exists() and mark.is_file() and mark.read_text() == stamp()


def build():
    """Build the app when its source changed. True when it was built."""
    if current():
        return False
    PROGRAM.parent.mkdir(parents=True, exist_ok=True)
    part = HOME / f"gcc-lm-dictate.new.{os.getpid()}"
    try:
        r = subprocess.run(compile_line(part), capture_output=True, text=True)
    except FileNotFoundError:
        raise DictateError("no_compiler", "Apple's command line tools are not installed", "xcode-select --install")
    if r.returncode:
        raise DictateError("build_failed", f"the dictation program did not build: {r.stderr.strip()[:300]}", "xcode-select --install")
    os.replace(part, PROGRAM)
    with open(APP / "Contents" / "Info.plist", "wb") as f:
        plistlib.dump({"CFBundleIdentifier": LABEL, "CFBundleName": "zdictator", "CFBundleExecutable": "gcc-lm-dictate",
                       "CFBundlePackageType": "APPL", "CFBundleShortVersionString": (ROOT / "VERSION").read_text().strip(), "CFBundleIconFile": "AppIcon",
                       "NSMicrophoneUsageDescription": "Turns what you say into text on this Mac while you use the dictation key."}, f)
    (APP / "Contents" / "Resources").mkdir(exist_ok=True)
    shutil.copy(ROOT / "CHANGELOG.md", APP / "Contents" / "Resources")
    if not BUILD:
        icon()
        # Before the app is signed, and the app never with --deep, which would drop the widget's sandbox.
        r = subprocess.run(["bash", str(ROOT / "dictation" / "app" / "Widget" / "build-widget.sh"), str(APP)], capture_output=True, text=True, env=dict(os.environ, W_SIGN=signer()))
        if r.returncode:
            print(f"lm hear key: the desktop widget was not built; the rest works\n  {(r.stderr or r.stdout).strip()[-300:]}", file=sys.stderr)
        r = subprocess.run(["codesign", "--force", "--sign", signer(), str(APP)], capture_output=True, text=True)
        if r.returncode:
            raise DictateError("sign_failed", f"the dictation program could not be signed: {r.stderr.strip()[:200]}")
    (HOME / "built-from").write_text(stamp())
    return True


def tidy_up():
    """Put the app under its old name in the Trash, once the new one runs, so there are never two to open."""
    if BEFORE.exists() and running() and shutil.which("trash"):
        subprocess.run(["trash", str(BEFORE)], capture_output=True, timeout=60)


def remove():
    """Stop the program and take it out of login. The built app stays, so its permissions do too."""
    was = PLIST.exists()
    ctl("bootout", f"gui/{UID}/{LABEL}")
    PLIST.unlink(missing_ok=True)
    STATUS.unlink(missing_ok=True)
    if was:
        scheduler("rm", "gcc-lm-dictate")
    return was


def scheduler(*args):
    """Tell the gcc scheduler, which is what Switchboard lists. Skipped in tests and where it is not installed."""
    script = pathlib.Path.home() / ".claude" / "scripts" / "schedule" / "schedule.sh"
    if not os.environ.get("LM_DICTATE_AGENTS") and script.exists():
        subprocess.run(["bash", str(script), *args], capture_output=True, timeout=60)


def apply(again=False):
    """Make what runs match the setting. Returns "off", "same" or "started". AGAIN starts it afresh even when nothing changed. A build
    that fails leaves the config and the running app as they were."""
    name = chosen()
    if name == "off":
        if PLIST.exists() or running():
            remove()
        return "off"
    keys = [settings.keycap().parse(k) for k in settings.split_keys(name)]
    want = json.dumps({"keys": keys, "shown": settings.show_keys(name), "lm": str(ROOT / "bin" / "lm"),
                       "status": str(STATUS), "history": str(HOME / "history.jsonl"),
                       "types": chosen("hear.after") == "type", "dock": chosen("hear.dock")}, indent=1)
    HOME.mkdir(parents=True, exist_ok=True)
    built = build()
    if not again and not built and CONFIG.is_file() and CONFIG.read_text() == want and running():
        return "same"
    CONFIG.write_text(want)
    STATUS.unlink(missing_ok=True)
    AGENTS.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    fresh = not PLIST.exists()
    with open(PLIST, "wb") as f:
        # Started again after a crash, not after it is stopped on purpose.
        plistlib.dump({"Label": LABEL, "ProgramArguments": [str(PROGRAM), str(CONFIG)], "RunAtLoad": True,
                       "KeepAlive": {"SuccessfulExit": False}, "ProcessType": "Interactive",
                       "StandardOutPath": str(LOGS / "gcc-lm-dictate.out.log"),
                       "StandardErrorPath": str(LOGS / "gcc-lm-dictate.err.log")}, f)
    ctl("bootout", f"gui/{UID}/{LABEL}")
    for _ in range(20):        # launchd refuses to load a job it is still taking down
        r = ctl("bootstrap", f"gui/{UID}", str(PLIST))
        if r.returncode == 0:
            break
        time.sleep(0.25)
    else:
        raise DictateError("install_failed", f"launchd would not start the dictation program: {r.stderr.strip()[:200]}", "lm hear key restart")
    if fresh:
        scheduler("register", str(PLIST))
    tidy_up()
    return "started"


def status():
    name = chosen()
    out = {"key": name, "shown": name if name == "off" else settings.show_keys(name), "running": running(), "stale": name != "off" and not current()}
    if out["running"]:
        try:
            got = json.loads(STATUS.read_text())
            out |= {k: got[k] for k in ("microphone", "accessibility", "ready")}
        except (OSError, ValueError, KeyError):
            pass
    out["needs"] = needs(out)
    return out


def needs(s):
    """What still has to be done before the key works, in order."""
    if s["key"] == "off":
        return []
    if not s["running"]:
        return ["start it: lm hear key restart"]
    out = []
    if s.get("microphone") not in (None, "allowed"):
        out.append(f"allow zdictator in {PRIVACY}Microphone")
    if s.get("accessibility") is False:
        bare = any(settings.keycap().parse(k)["bare"] for k in settings.split_keys(s["key"]))
        why = " (this key needs it)" if bare else ""
        out.append(f"allow zdictator in {PRIVACY}Accessibility{why}")
    elif s.get("ready") is False:
        out.append(f"another app already uses {s['shown']}; choose a different key")
    return out


def say(s):
    if s["key"] == "off":
        print("dictation key  off\n\nlm hear key press    choose one by pressing it")
        return
    print(f"dictation key  {s['shown']}   {'running' if s['running'] else 'not running'}")
    if "microphone" in s:
        print(f"microphone     {s['microphone']}")
        print(f"typing         {'at the cursor' if s['accessibility'] else 'clipboard only'}")
    for n in s["needs"]:
        print(f"to do          {n}")
    print("\nHold it and talk, or tap, talk, tap. esc drops a recording.")


def choose(name):
    """Save the key and start, move or remove the program."""
    row = settings.rows_by_key()["hear.key"]
    value, err = settings.validate(row, name)
    if err:
        raise DictateError("bad_key", err, "lm hear key press", 2)
    data = settings.read_file()
    data.setdefault("hear", {})["key"] = value
    settings.write_file(data)
    return apply()


def settled():
    """The status once the program has had time to look at its permissions."""
    for _ in range(20):
        s = status()
        if s["key"] == "off" or "microphone" in s:
            break
        time.sleep(0.25)
    return s


def marked():
    """The dictations the owner marked as wrong, newest first: what was shown, what was heard, the note and the recording."""
    try:
        rows = [json.loads(line) for line in (HOME / "history.jsonl").read_text().splitlines() if line.strip()]
    except OSError:
        return []
    return [{"at": time.strftime("%Y-%m-%d %H:%M", time.localtime(r["at"])), "note": r["flag"], "text": r["text"], "heard": r.get("said") or r["text"],
             "went": r["to"], "seconds": round(r.get("seconds", 0), 1), "audio": r.get("audio")} for r in sorted(rows, key=lambda r: -r["at"]) if r.get("flag") is not None]


def say_marked(as_json):
    rows = marked()
    if as_json:
        print(json.dumps({"ok": True, "marked": rows}, ensure_ascii=False))
        return 0
    for r in rows:
        print(f"{r['at']}  {r['note'] or '(no note)'}\n    {r['text'] or r['went']}\n    {r['audio']}")
    if not rows:
        print("nothing marked; the flag on a dictation marks it")
    return 0


def main(argv):
    if argv[:1] == ["marked"]:
        return say_marked("--json" in argv)
    as_json = "--json" in argv
    words = [a for a in argv if a != "--json"]
    try:
        if len(words) > 1 and {"press", "off", "restart"} & set(words):
            raise DictateError("bad_usage", "lm hear key takes press, off or restart alone, or key names", "lm hear key fn right-option", 2)
        word = ", ".join(w.strip(",") if w != "," else w for w in words)
        if word == "press":
            try:
                word = settings.keycap().capture("Dictation key")
            except settings.keycap().BadKey as e:
                raise DictateError("no_window", str(e), "lm hear key ctrl+option+space")
            if word is None:
                print("nothing changed", file=sys.stderr)
                return 1
        if word == "restart":
            apply(again=True)
        elif word:
            choose(word)
        s = settled() if word else status()
        print(json.dumps({"ok": True, **s})) if as_json else say(s)
        return 0
    except DictateError as e:
        if as_json:
            print(json.dumps({"ok": False, "error": e.code, "message": e.plain, "remedy": e.remedy}))
        else:
            print(f"lm hear key: {e.plain}" + (f"\n  fix: {e.remedy}" if e.remedy else ""), file=sys.stderr)
        return e.exit_code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
