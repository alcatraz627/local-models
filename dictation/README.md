---
reader: the owner, and an agent working on it
---

# Dictation

Hold a key anywhere on the Mac, talk, and let go. The words are typed where the cursor is. Everything runs on this Mac.

It is part of `lm` and works through `lm hear`, so it shares its speech models, saved names and history.
It is built for one person's way of working: talking to Claude sessions, sending things to Frontdesk, and filling in forms.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="pictures/talking-dark.png">
  <img alt="The panel while listening, while writing, and once the words are typed" src="pictures/talking-light.png">
</picture>

## Use it

| Do this | And |
|---|---|
| Hold fn, or right ⌥ on a keyboard whose Fn the Mac cannot see | talk, let go, and the words appear at the cursor |
| Watch the panel while you talk | your words, about a second behind; what gets typed comes from one pass over the whole recording |
| Tap the key, talk, tap again | the same, hands free |
| Start with "Frontdesk, ..." | the words become Frontdesk drafts; nothing is sent |
| Press esc | the recording stops and is kept, with "Write it" |
| Click Dictation in the Dock | the panel opens or closes |
| Change your mind out loud: "ten of them. Actually, make that nine." | "nine of them" is typed. Each change is listed under the words: point at it to see before and after, undo it, or reword it |
| Click the pencil, or press e in the history | a box to put a misheard word right; a name in it is remembered, with "Undo" |
| Right-click a dictation | everything that can be done with it |
| Press ⌫ on one in the history | it is removed, and ⌘Z puts it back |
| Press ⌘, | Settings: the key, names, languages, text size, appearance |
| Press ⌘+ or ⌘− | bigger or smaller text |
| Click the flag | the dictation is marked as wrong, with a note if you want one |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="pictures/after-dark.png">
  <img alt="Playing a dictation back, a Frontdesk draft, a correction being typed, the name it taught, a marked dictation, and a stopped recording that was kept" src="pictures/after-light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="pictures/changes-dark.png">
  <img alt="Three changes listed under the words, and the same with one of them undone" src="pictures/changes-light.png">
</picture>

Everything you said is in the history, by day, with search and playback.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="pictures/history-dark.png">
  <img alt="The history window, with a dictation picked and one playing" src="pictures/history-light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="pictures/settings-dark.png">
  <img alt="Settings, with the key and permissions on one page and the names it knows on another" src="pictures/settings-light.png">
</picture>

## What it writes for you

| You say | It types |
|---|---|
| "new line", "new paragraph" | the break, as shift+return, so it sends nothing |
| "bullet, check the logs. Bullet, restart it." | a `-` list, one item to a line |
| "one, the tabs. Two, the icons." | a numbered list; "end list" goes back to ordinary words |
| "open bracket only on the Mac close bracket" | `(only on the Mac)` |
| "quote nothing heard unquote" | `"nothing heard"` |
| "idle arrow armed arrow listening" | `idle -> armed -> listening`; one arrow alone stays a word |
| "all caps not optional" | `NOT optional` |
| "Send it to Sam. Scratch that. Send it to Ana." | the last sentence only |
| "slash adversarial review" | `/adversarial-review`, for any skill in `~/.claude/skills` and Claude Code's own commands |
| "PR number 471", "FD 75" | `PR #471`, `FD-75` |
| "tilde slash code slash local models" | `~/Code/local-models`, when it is really there |
| "ipc equals csync", "dash dash force" | `ipc=csync`, `--force` |
| "look at this screenshot" | `this screenshot (/path/to/the newest.png)`, when it was taken in the last 10 minutes; "my last two screenshots" goes back a day |
| "about this, why is it slow?" with text selected | the selected text as a quote, then the question |
| "uh", "um" | nothing |

Where the words are going matters too:

| Into | Changes |
|---|---|
| a chat such as Slack | no full stop at the very end |
| a search box or the address bar | no full stop, no capital on an ordinary first word |
| any box of one line | "new line" and lists stay as words, because return would submit it |

The marks above are fixed rules, no model, so they take no time and never reword anything. Talking about a mark does not trigger it: "add a new
line at the end" stays as it is. Tried on 6,486 prompts the owner had typed, none of the new marks fired by mistake.
See what some words become with `python3 dictation/spoken.py "words"`. What could come next is in [IDEAS.md](IDEAS.md).

**Changes of mind** are the one thing a model helps with: the small local one, on this Mac. It is asked only when the words hold a
sign such as "actually", "sorry", "no" or "I mean", which is about one in eight of your prompts, and it adds about a second. It only
proposes. [`edits.py`](edits.py) refuses an edit that is not in what you said, adds a word you did not say, or would lose something you
asked for. No answer in 6 seconds, and the words go out as you said them. In 70 of your past prompts that held such a sign it changed
none. "Tidy what I say" in Settings turns it off (`hear.tidy`).

It knows the names of your projects and of the agents at work, so "sys monitor" comes out as `sys-monitor`. They are looked
up from Frontdesk after a dictation, at most every 10 minutes. `hear.names` holds your own.

Putting a misheard name right adds it there, with "Undo". It has to sound like the word it replaced and be unknown to the
Mac's own spelling checker, so ordinary words, contractions and numbers teach nothing. A name the checker happens to know,
such as Clanky, is not learned; add it in Settings, Names.

## Commands

```bash
lm hear key                      # the key, and what is still needed before it works
lm hear key fn right-option      # choose one or several keys
lm hear key press                # press the key you want in the window that opens
lm hear key restart              # build it again after a change, and restart it
lm hear key off                  # stop it and take it out of login
lm hear names                    # the names it spells right; --forget NAME takes one out
lm hear marked                   # what you marked as wrong, with your notes and the recordings
lm hear desk --text "..." --dry-run    # the Frontdesk cards some words would make
lm hear form --fields form.json        # fill in a form from one spoken line
```

| Setting | What it does |
|---|---|
| `hear.key` | the key or keys; off until you choose one |
| `hear.after` | `type` the words, or `wait` for you to say where they go |
| `hear.tidy` | makes the edits you would have typed |
| `hear.dock` | the Dock icon |
| `hear.languages` | words heard in any other language are shown, not typed |
| `hear.auto` | keeps the speech model loaded, so words come in about a quarter of a second, not two |

macOS asks for two permissions. **Microphone** is needed for everything. **Accessibility** lets it type; without it the
words go to the clipboard, and a key such as right ⌥ does nothing.

The app starts at login as `gcc-lm-dictate`, and Switchboard lists it. Recordings and history stay in `~/.config/lm/dictate`
and `outputs/`, outside git.

## What is in this folder

| Path | Holds |
|---|---|
| `spoken.py` | turning spoken marks into typed ones |
| `edits.py` | carrying out a change of mind, and the rules that refuse a bad edit |
| `into.py` | fitting the words to the app and field they go to, and quoting what is selected |
| `follow.py` | the words while you are still talking |
| `names.py` | the names to spell right: looked up, and learned from a correction |
| `dictate.py` | choosing the key; building, installing and starting the app |
| `hear_desk.py`, `hear_form.py` | words into Frontdesk drafts, and into the fields of a form |
| `app/machine.swift` | every state and rule, with no screen or microphone |
| `app/dictate.swift` | keys, microphone, `lm`, typing, the Dock |
| `app/floater.swift`, `app/list.swift` | the panel, and the history |
| `app/showing.swift`, `app/history.swift` | what both views read, and the file that keeps every dictation |
| `app/field.swift` | which app and field has the cursor, and what is selected there |
| `app/windows.swift` | the two windows, and how they move |
| `app/preferences.swift` | the Settings window; its values are the ones in `lm settings` |
| `app/tip.swift` | the phrase for the button under the pointer |
| `app/checks.swift` | pictures, timings and made-up presses, for the tests |
| `app/aura.swift`, `app/playback.swift`, `app/icon.swift` | the colour behind the panel, the player, the icon |
| `app/Vendor/ClaudeMacKit/` | the shared Mac menu and backdrop; edit them in the kit, never here |
| `tests/` | the app, Frontdesk and form tests; `scripts/verify.sh` runs all three |
| `pictures.py` | draws the pictures above from the app, with made-up dictations |
| `HOW-IT-WORKS.md` | the states, the rules, and how cards and form values are decided |

It uses `lib/settings.py` and `lib/hear_pair.py` and the `lm` commands. The speech models are in [the speech doc](../docs/11-speech-lane.md).

## Change it

```bash
python3 dictation/tests/test_app.py             # about a minute; never touches your key or clipboard
python3 dictation/tests/test_desk.py            # spoken marks and Frontdesk cards
python3 dictation/tests/test_form.py
.venv/bin/python dictation/pictures.py          # after a change to how it looks
lm hear key restart                             # your copy, from the new source
```
