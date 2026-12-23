---
reader: an agent changing the dictation app
---

# zdictator agent guide

## Intent

Hold a key anywhere on the Mac, talk, and the words are typed at the cursor. The panel is a glance at what is happening and a
place to put a word right. Density: compact. Focal element: the words. It is tuned for one owner, whose prompts go to Claude
sessions, so a wrong word costs more than a slow one, and a lost recording costs most.

## Layout

| Part | Code | Job |
|---|---|---|
| States | `app/machine.swift` | every phase and rule; no screen, microphone or clock of its own |
| Work | `app/dictate.swift` | keys, microphone, `lm`, typing, the Dock; `Dictation.on` is the one way a state changes |
| Windows | `app/windows.swift` | the panel and the history: size, place, keys, drag, right click, the cursor in a box |
| What they draw | `app/floater.swift`, `app/list.swift`, `app/playback.swift`, `app/aura.swift`, `app/tip.swift` | the views; they decide nothing and report a `Press` |
| The window | `app/studio.swift` (window, sidebar, keys, History page), `app/pipeline.swift` (Timeline under your voice, Proof, Signal), `app/bench.swift`, `app/ways.swift` (Presets) | pages of the main window |
| What it reads | `app/flow.swift` | the steps of one dictation, as `pipeline.py` wrote them; nothing is worked out twice |
| What they read | `app/showing.swift`, `app/history.swift` | the state on screen, search, one dictation, the history file |
| Settings | `app/preferences.swift`, `app/pages.swift`, `app/previews.swift` | values, window and keys; the pages; the pictures above the controls |
| The field | `app/field.swift` | which app and field has the cursor, and what is selected |
| Checks | `app/checks.swift` | pictures, timings and made-up presses |
| Shared kit | `app/Vendor/ClaudeMacKit/` | app menu, backdrop, resize edge, Settings parts. Edit `~/Code/Claude/claude-mac-kit`, then run its `scripts/kit-sync.sh` |
| Words | `pipeline.py` | the one path from heard to typed, and the record of each step. The key, the bench and the pictures all use it |
| | `spoken.py`, `edits.py`, `into.py`, `names.py`, `follow.py` | spoken marks, changes of mind and lists, fitting the field, names, live words |
| | `presets.py`, `cases.py` | what is on in which app; the known sentences |
| Places | `hear_desk.py`, `hear_form.py` | Frontdesk drafts, form fields |
| Desktop widget | `app/Widget/` | a program of its own inside the app, built by `build-widget.sh`. It reads counts and one state from `~/Library/Application Support/zdictator`, never words |
| Install | `dictate.py` | choosing the key; building, signing, installing and starting the app |
| Outside this folder | `lib/hear*.py`, `lib/settings.toml` | the speech models, word times (`hear_times.py`), the loaded model (`hear_serve.py`), the settings |

Settings values belong to `lm settings`. The app's own defaults hold how it looks: text size, theme, window places, the last page and view.

The Python files run from this folder, so a change to them is live at once. The Swift files are live after `lm hear key restart`,
which ends a recording in progress (it is kept, unwritten). Check that the owner is not talking.

## Build, run, test

```bash
lm hear key restart                       # build, sign, install and start; "stale" in lm hear key --json says when it is owed
python3 dictation/tests/test_app.py       # about 90 s; add Rules or Service for half of it
python3 dictation/tests/test_desk.py
lm hear test                              # 95 known sentences through the real small model, about 60 s
python3 dictation/tests/test_form.py
.venv/bin/python dictation/pictures.py    # the README's pictures, after a change to the look
```

The program is `~/Applications/zdictator.app/Contents/MacOS/gcc-lm-dictate`. Only `--show` puts up a window that can be seen.

| Flag | Proves |
|---|---|
| `--replay "EVENTS"` | the states, from written-down events |
| `--picture FILE STATE [--light]` | any state of any window as a PNG; `-textSize large` for large text, `largest` for the most |
| `--rehearse CONFIG WAV SECONDS` | a recording through everything after the microphone. **CONFIG is a temporary one**: with the installed one, rows go into the owner's history |
| `--keys`, `--keys small` | typing, arrows, return and escape in the history and in the panel's boxes |
| `--studio` | the window's keys, pages, tabs, undo and Test bench, with a stand-in `lm` |
| `--settings` | the settings search, the ready count, the lit keys, the history search |
| `--grab STATE`, `--morph`, `--cost ROWS`, `--undo FILE` | dragging, easing, redraw cost, removing and putting back. **FILE is a scratch file**: made-up rows are written to it |
| `--field [PID]` | what it can tell about the field with the cursor |
| `--show STATE SECONDS` | the real window; it takes the front, so book the screen first (`s4s`) |

`lm hear key` prints the live state: the key, the permissions, what is still needed.

## Before calling a change done

1. The three test files pass, and `bash scripts/verify.sh`.
2. Every state you touched is drawn and read, in dark and light, and in large text.
3. The change is used in the installed app on the real screen, with a mouse and keys. Book it with `s4s`. A picture cannot show the
   blur, a tooltip, a right click, which box has the cursor, or two windows covering each other. Each of those has hidden a fault.
4. Idle CPU is still at the baseline below.

## Release

It ships with `lm`. The version is the repo's `VERSION`, and its release notes are the lines about dictation in `CHANGELOG.md`, which the
build copies into the app. A change to either makes the app stale, as a change to the source does. Commit, push, then `lm hear key restart`.

## Constraints

**Nothing said is lost.** The rules are in [HOW-IT-WORKS.md](HOW-IT-WORKS.md#the-panel). No change may break one of these:

- A recording is on disk from its first moment, and is let go only once its words are in the history file.
- Words are saved before the app types or sends them. Frontdesk drafts are the exception: `hear_desk.py` makes them, then the app saves the words.
- Nothing the app waits for is without a time limit. When `lm` runs out of time the recording is kept, with "Write it".
- An edit that changes the meaning (`edits.py`), "scratch that" included, is listed and can be undone. Spoken marks and the fit to the field are fixed rules and are
  not listed; the words as heard stay in the row's `said`.

**An order is never turned round.** A review found "Push it to main. Actually, don't push it" typed as "Push it." Before touching `edits.py`:

- `reverses()` refuses a change that drops a "don't" or narrows a rule; the words then go out as said. A missed edit costs a glance, a wrong one an action.
- `the_one()` picks which of two equal values a change is about, by the words said with it, or refuses.
- A word the two speech models heard differently is offered (`kind: doubt`, off until pressed) and never swapped by a rule.
- A new rule is tried on `lm hear test` and on made recordings, not only on typed prompts, which hold few spoken withdrawals. A fault found goes into `tests/cases.jsonl`, in made-up words.

**It stays out of the way.**

- Neither window makes this the active app; only the Dock icon, the main window and Settings do. The panel takes the keyboard for a box being typed in, or after
  a click on it. The history takes it when it is opened or clicked.
- Line breaks are typed as shift+return. A bare return is never sent to another app.
- No dictation or recording of the owner's goes into git or a picture; samples are made up. On this Mac, `lm hear` logs the first 80 characters
  of each run in `logs/hear-history.jsonl`, which git ignores.

**Faults that came back, and what holds them off:**

| Fault | Held off by |
|---|---|
| A box opens without the cursor, so typing goes nowhere, or a space presses the record button | `Panel.takeCursor`, and `sendEvent` dropping space and return when no box has the cursor |
| The first letters typed into a box that just opened are lost, or replace all of it, on a busy Mac (up to 1 time in 3) | `Panel.early` holds them until the cursor has stayed. To check, run `--keys small` 40 times, 8 at once |
| macOS shows its own menu on selected words | `Panel.words(at:)` finds SwiftUI's selectable text by its private class name, which holds `TextInteraction`. After a macOS update, check that `--keys` prints `words:true` |
| `.help()` shows nothing in a panel that is not in front | `.hint(...)` and `tip.swift`. In Settings, an ordinary window, `.help()` works |
| The history comes back at its default size | `setFrameUsingName(_, force: true)`. Without `.resizable`, macOS restores only the place |
| Settings comes back behind another app after a key change | `PreferencesWindow.front`, which asks again until the app is active |
| Two processes write one file at once | a temporary name with the process id |

**Keep these. They are what makes it this app:**

| Kind | Piece |
|---|---|
| Motion | the colour that drifts behind the panel and changes with what it is doing; a panel that eases to each new size |
| Living data | your words as you say them; bars that follow the voice; words lighting up as a recording plays |
| Identity | the Settings card: an icon with a bar for each of the last four dictations, over a sound wave of the last 44 |

The bundle id and the program's name stay `com.alcatraz.gcc-lm-dictate` and `gcc-lm-dictate`: macOS ties the two permissions to them, and a new id asks the owner again.

**Baseline**, measured as `~/.claude/features/mac-apps/perf.md` says. A change that raises a figure is a failure.

| State | CPU, of one core | Wakeups a second | Memory | Measured |
|---|---|---|---|---|
| Nothing open | 0.007% | 0 | 54 MB, 57 MB at most | 23 December 2026, over 302 s |
| Nothing open, after the window was used | 0.003% | 0 | 60 MB, 158 MB at most | 23 December 2026, over 301 s |
| The same, while someone types | 0.03% to 0.04% | 0 | 64 MB | 23 December 2026, 2 runs of 242 s |
| The window, Settings or history open | not measured | | | |

It follows the shared Mac app standard, `~/.claude/features/mac-apps/`, and the shared keys, `~/.claude/conventions/shared-keys.md`. Where it differs, and why:

| Standard | Here |
|---|---|
| Dock icon off by default | On. The owner asked for one that opens and closes the panel. "Show in the Dock" turns it off |
| A panel hanging from a menu bar icon | No menu bar icon. The Dock icon and the key do its work |
| "Check for updates" on the About page | "Build Again", shown when the source on this Mac is newer than the app |
| The app icon beside each window's title | The card at the top of the sidebar carries the icon and the name |
| ⌘K opens a palette of commands | ⌘K searches the history, the one list here long enough to need it |
| ⌘N, ⌘S | Not bound: there is nothing to make, save or send with them |
