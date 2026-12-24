---
reader: the owner, and an agent working on it
---

# zdictator

Hold a key anywhere on the Mac, talk, and let go. The words are typed where the cursor is. Everything runs on this Mac. Its window shows what
was done to them, step by step.

It is part of `lm` and works through `lm hear`, so it shares its speech models, saved names and history.
It is built for one person's way of working: talking to Claude sessions, sending things to Frontdesk, and filling in forms.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="pictures/talking-dark.png">
  <img alt="The panel while listening, while writing, and once the words are typed" src="pictures/talking-light.png">
</picture>

## Use it

The key is off until you choose one: `lm hear key press`, then press it. macOS asks for two permissions, [below](#commands).

| Do this | And |
|---|---|
| Hold fn, or right ⌥ on a keyboard whose Fn the Mac cannot see | talk, let go, and the words appear at the cursor |
| Watch the panel while you talk | your words appear about a second behind you. What gets typed is a second, better read of the whole recording |
| Tap the key, talk, tap again | the same, hands free |
| Start with "Frontdesk, ..." | the words become Frontdesk drafts; nothing is sent |
| Press esc | the recording stops and is kept, with "Write it". A press of under 3 seconds where nobody spoke is thrown away |
| Click zdictator in the Dock | the panel opens or closes. A right click starts, stops, opens the window, or copies one of the last three |
| Press ⌘O, or the window icon in the panel | the window: Pipeline, Test bench, History and Presets |
| Click "Type in ...", "Frontdesk" or the copy icon | sends any dictation again, there |
| Change your mind out loud: "ten of them. Actually, make that nine." | "nine of them" is typed. Each change is listed under the words: point at it to see before and after, undo it, or reword it |
| See a word with a dotted orange line under it | the two speech models heard it differently. The line below offers the other word: "lags or logs". One press swaps it, another swaps it back |
| Click the pencil, or press e in the history | a box to put a misheard word right; a name in it is remembered, with "Undo" |
| Right-click a dictation | everything that can be done with it |
| Press ⌫ on one in the history | it is removed. ⌘Z puts it back for 10 seconds |
| Press ⌘F in the history | search: every word has to match, matches are marked, and the newest is picked |
| Press ⌘/ | the keys that work here. In the small panel they work after a click on it |
| Press ⌘1 or ⌘2 | the small panel or the history. ⌘W closes either |
| Press ⌘, | Settings |
| Press ⌘+ or ⌘− | bigger or smaller text |
| Click the flag | the dictation is marked as wrong, with a note if you want one |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="pictures/after-dark.png">
  <img alt="Playing a dictation back, a Frontdesk draft, a correction being typed, the name it taught, a marked dictation, and a stopped recording that was kept" src="pictures/after-light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="pictures/changes-dark.png">
  <img alt="Three changes listed under the words, the same with one of them undone, and a word that was heard two ways" src="pictures/changes-light.png">
</picture>

The last 500 dictations are in the history, by day, with search and playback. Drag its top to move it, and any edge to resize it.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="pictures/history-dark.png">
  <img alt="The history window, with a dictation picked and one playing" src="pictures/history-light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="pictures/settings-dark.png">
  <img alt="Four pages of Settings: a preview of the panel, the last week against the times the speech model was ready, the talk keys on a keyboard, and About" src="pictures/settings-light.png">
</picture>

Three pages of Settings show what they change. General previews the panel with an example sentence, Speech charts your last week against the
times the speech model is ready, and Keyboard lights up your talk keys. ⌘F finds any setting. Add as many talk keys as you like. The last one
cannot be taken out there; `lm hear key off` stops dictation.

## The window

**Pipeline** shows how one dictation became what was typed, from the record of the run itself. The menu at the top picks which one; "Say
Something" makes a new one. The three tabs show the same dictation and keep the change you picked:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="pictures/pipeline-dark.png">
  <img alt="One dictation as a timeline under its sound, as a marked-up proof, and as a chain of steps" src="pictures/pipeline-light.png">
</picture>

| Tab | Shows |
|---|---|
| Timeline | each step on its own track under your voice; move along the sound to see what happened there |
| Proof | the words you said with the edits written over them, and a note for each |
| Signal | the steps in a row with their times; open one to see the words going in and coming out |

While you talk, the page shows your voice and the words as they come. Under the result, "Type in ...", "Frontdesk" and "Copy" send it on. A recording
that got no words shows at the top, with "Write It". ⌘/ lists the keys of each page.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="pictures/window-dark.png">
  <img alt="The Test bench with one sentence wrong, the History page, and Presets" src="pictures/window-light.png">
</picture>

| Page | For |
|---|---|
| Test bench ⌘2 | type what you would say and see what it becomes; keep it as a test, and write what it should have been; run them all with ⌘R. 95 made-up ones come with it, from recordings in nine voices. Yours stay on this Mac |
| History ⌘3 | everything you said, with the same keys as the floating history. Return opens one in Pipeline, ⌘return types it again |
| Presets ⌘4 | what to write in which app: Prompts in terminals and editors, Messages in chats, Notes and mail, As I said it, and Everywhere else. Each switch shows an example |

## What it writes for you

| You say | It types |
|---|---|
| "new line", "new paragraph" | the break, as shift+return, so it sends nothing |
| "bullet, check the logs. Bullet, restart it." | a `-` list, one item to a line |
| "one, the tabs. Two, the icons.", "number one, ...", "point one, ..." | a numbered list; "end list" goes back to ordinary words, and so does signing off with "anyway", "thanks", "let me know", "I hope" or "so, yeah" |
| "first point, the tabs. Second point, the icons. And third, the docs." | the same numbered list. "First line, ... Second line, ..." gives plain lines |
| "milk, comma, then bread", with a short pause before "comma" | `milk, then bread` |
| "open bracket only on the Mac close bracket" | `(only on the Mac)` |
| "quote nothing heard unquote" | `"nothing heard"` |
| "idle arrow armed arrow listening" | `idle -> armed -> listening`; one arrow alone stays a word |
| "all caps not optional" | `NOT optional`; only for not, never, only, must, always and the like |
| "Send it to Sam. Scratch that. Send it to Ana." | the last sentence only. In "fix it and email Sam. Scratch that", only the email goes. Each is listed in the panel with its undo |
| "slash adversarial review" | `/adversarial-review`, for any skill in `~/.claude/skills` and Claude Code's own commands |
| "nine eight double seven five four", four figures or more, three when that is all | `987754`; counting aloud and ordinary numbers stay words |
| "joe underscore park at gmail dot com" | `joe_park@gmail.com` |
| "PR number 471", "FD 75" | `PR #471`, `FD-75` |
| "tilde slash code slash local models" | `~/Code/local-models`, when it is really there |
| "ipc equals csync", "dash dash force" | `ipc=csync`, `--force` |
| "look at this screenshot" | `this screenshot (/path/to/the newest.png)`, when it was taken in the last 10 minutes; "my last two screenshots" goes back a day |
| "about this, why is it slow?" with text selected | the selected text as a quote, then the question |
| "uh", "um" | nothing |

Where the words are going matters too:

| Into | Changes |
|---|---|
| a chat such as Slack or WhatsApp | no full stop at the very end and no commands. This is the Messages preset, and you can change it |
| a search box or the address bar | no full stop, no capital on an ordinary first word |
| any box of one line | "new line" and lists stay as words, because return would submit it |

The marks above are fixed rules, no model, so they take no time and never reword anything. Talking about a mark does not trigger it: "add a new
line at the end" stays as it is. A review tried 202 made recordings in nine voices against all of this; what it broke is now in the tests.
See what some words become with `python3 dictation/spoken.py "words"`. What could come next is in [IDEAS.md](IDEAS.md).

**Changes of mind and lists** are the two things a model helps with: the small local one, on this Mac. The model is asked only when the words hold a
sign such as "actually", "sorry", "no" or "I mean", which is about one in eight of your prompts, and it adds about a second. It only
suggests: [`edits.py`](edits.py) rejects an edit that is not in what you said, adds a word you did not say, or would lose something you
asked for. An order turned round ("push it. Actually, don't push it") goes out as you said it, and so does a rule that would be narrowed. Three small ones need no model: "um", a word said twice, and "open sub agent", which becomes "Opus sub agent". A phrase started over, "can we make, can we make", is said once. No answer in 12 seconds, and the words go out as you said them. A message of more than 40 words is asked about a few sentences at a time, around each sign, because the small model misses a change inside a long one. In 70 of your past prompts that held such a sign it changed
none. "Tidy what I say" in Settings turns both off (`hear.tidy`).

A list needs no set words. "So the first thing is ... The other issue ... And the last thing is that ..." and "Two questions. Why ... And do we ..."
become numbered lists. The model says where each item starts, and the rules check it: every item must be in what you said, they have to be
counted out or announced ("two things", and then two of them), and only the words that announce an item may go. "Also" on its own is talk and stays
as it is. The panel shows "Numbered list" with one undo. Of 6,818 past prompts it would have changed 4, each of them a list.

Ask for one by name and say its items after a pause: "put a bullet list, the tabs, the icons and the speed" gives three bullets, and "a numbered
list" gives numbers. It takes three items or more, each a few words, so "make a bullet list of the open bugs" stays a sentence. This needs no
model. None of 23,121 past prompts would have changed.
See every step for some words with `python3 dictation/pipeline.py "words"`.

It knows the names of your projects and of the agents at work, so "sys monitor" comes out as `sys-monitor`. Ordinary words such as "local models"
become a name only when the speech model that knows the names wrote one. They are looked up from Frontdesk after a dictation, at most every 10 minutes. `hear.names` holds your own.

Putting a misheard name right adds it there, with "Undo". It has to sound like the word it replaced and be unknown to the
Mac's spelling checker and word list, so ordinary words, contractions and numbers teach nothing. A name the checker happens to know,
such as Clanky, is not learned; add it in Settings, Names.

## Commands

```bash
lm hear key                      # the key, and what is still needed before it works
lm hear key fn right-option      # choose one or several keys
lm hear key press                # press the key you want in the window that opens
lm hear key restart              # build it again after a change, and restart it
lm hear key off                  # stop it and take it out of login
lm hear names                    # the names it spells right; --forget NAME takes one out
lm hear presets                  # how it writes in each app; `use` picks one for everywhere, `set` turns a switch
lm hear test                     # the known sentences, and the ones that came out wrong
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
| `hear.names` | your own names, spelled as you want them |
| `hear.keep_warm` | how long the speech model stays loaded after you talk |
| `hear.auto` | keeps it loaded all day, from `hear.auto_from` to `hear.auto_until`, so words come in about a quarter of a second, not two |

macOS asks for two permissions. **Microphone** is needed for everything. **Accessibility** lets it type; without it the
words go to the clipboard, and a key such as right ⌥ does nothing.

The app is `~/Applications/zdictator.app`. It starts at login as `gcc-lm-dictate`, and Switchboard lists it. Recordings and history stay on this Mac, in
`~/.config/lm/dictate` and `outputs/`, with the start of each one in `logs/`. All three are outside git.

## The docs

| Read | For |
|---|---|
| [HOW-IT-WORKS.md](HOW-IT-WORKS.md) | what the panel may do in each state, and how drafts and form values are decided |
| [IDEAS.md](IDEAS.md) | what it could understand next, and what was left out |
| [AGENTS.md](AGENTS.md) | changing it: the files, the tests, what must not break |
| [the speech doc](../docs/11-speech-lane.md) | the speech models behind it |

After a change to the app's source, `lm hear key restart` builds and starts it. Settings, About, shows "Build Again" when one is owed.
