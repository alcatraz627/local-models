---
reader: a developer or agent changing dictation
---

# How dictation works

What the panel may do in each state, how words become Frontdesk drafts, and how one spoken line fills a form.
To use it, read [README.md](README.md).

## From voice to text

```text
 KEY DOWN    microphone ─┬─▶ recording, on disk from the first moment
                         ├─▶ live words, about 1 s behind, shown and never typed
                         └─▶ wakes the speech models
 KEY UP      recording
                 │
                 ▼
             two speech models ── Qwen3-ASR: 30 languages, and your names
                 │                Cohere Transcribe: the English words
                 ▼
             names put in, spelled your way          lib/hear_pair.py
             words the two heard differently marked
                 │
                 ├── opens with "Frontdesk" ───▶ draft cards
                 ▼
             spoken marks, then the box it is in     spoken.py, into.py, by presets.py
                 │
                 ▼
             changes of mind and lists, when heard   edits.py
                 │
                 ▼
             saved in the history ───▶ typed at the cursor

 A name you fix with the pencil joins the names list, which both models' words are matched to.
```

21 seconds of talking took 574 ms with the models loaded, 526 ms of it in the two speech models. A change of mind adds about
0.6 s, and a list about 1 s. Loading the models adds about 2 s.

**Words heard two ways.** The English model's words are typed. Where the other model heard a different one, `doubts()` in
`lib/hear_pair.py` marks it, and the panel offers the other word. It leaves out what reads the same (24 for "twenty four", a comma,
"pop-up"), small words, and anything that is no word. Of 186 made recordings it marked 20, and in 12 of them the other word was the
right one. Of 18 real dictations it marked 10. It never swaps a word by itself.

`pipeline.py` runs these steps and keeps a record of each: the words after it, how long it took, and its changes. Every change points at places
in the words as they were heard, so the window can draw it under the moment it was said. The newest 60 dictations keep their record in the history;
an older one is worked out again when it is opened, without the speech models.

## The panel

Two things change, separately: what it is doing (the phase) and what is on the screen (the view).

```text
            key down           a voice            key up             words
   IDLE ──────────────▶ ARMED ────────▶ LISTENING ───────▶ WRITING ────────▶ READY
     ▲                    │                 │                 │                │
     │ another key, or    │                 │ esc             ├─▶ DOUBT        │ close,
     ├─ esc, and nobody ──┘                 │                 │   not a        │ or talk
     │  has spoken                          ▼                 │   language     │ again
     │                                     KEPT ── write it ─▶│   you speak    │
     │                                      ▲                 │                │
     │                                      └─── no words ◀───┘                │
     └─────────────────────────────────────────────────────────────────────────┘

   CLOSED ◀── Dock icon, esc, close ──▶ FLOATER ◀── list button, Dock while busy ──▶ LIST
```

| Phase | On screen | Leaves when |
|---|---|---|
| idle | "Hold fn and talk" | the key goes down, or the microphone button is pressed |
| armed | "Mic on"; "No sound" and the microphone's name after 2.5 s | a voice is heard, or as listening |
| listening | bars that follow the voice, and the time | the key comes up, the next press if it was tapped, stop, or 5 minutes |
| writing | "Writing" | `lm hear` answers |
| ready | the words, where they went, and where they can go next | closed, or the next recording |
| doubt | "Heard as Malay", not typed | the same |
| kept | why there are no words ("Dropped", "No words found", "No answer from lm hear"), the length, and "Write it" | written, closed, or the next recording |
| problem | what went wrong and what clears it | closed, or the next recording; "Nothing heard" goes by itself |
| refused | "Microphone not allowed", and a button to the setting | the same |

Rules that hold in every state:

- The floater can be dragged by any part of it except the playback track and a box being typed in. The history is dragged by its top row.
- The panel cannot be closed while the microphone is on or the words are being written.
- Nothing said is lost. A recording is on disk from its first moment, in `~/.config/lm/dictate/unwritten`, and is let go
  only once its words are in the history. After esc, a failure or a crash it is a row there, with "Write it".
- Only a press where nobody spoke, under 3 seconds long, is thrown away.
- After a voice is heard, typing another key does not end the recording. The talk key, Stop, esc and the time limits do.
- The words are saved in the history before they are sent anywhere.
- When nothing came of a recording, the view goes back to what it was.
- With the panel itself in front there is no cursor to type at, so the words wait in ready.
- Words are typed in the order they were said. A later dictation waits for an earlier one's words, or for its failure. Frontdesk drafts do not wait.
- Words are typed in the app in front when they are ready. When that is not the app they were said in, `hear_desk.py --heard` fits them again
  for the new one: its preset counts, "wait" included, and the text selected in the first app is left out. The speech models do not run again.
- A recording cut off in its first second is kept when somebody speaks in it (`Recording.voice`), and thrown away when it holds only a tap of the key.
- A removed recording has the ending `.removed` until its 10 seconds of undo are over, so a restart in between does not bring it back.
- A press during a recording never starts a second one. A press while the last words are being written does, so you can
  go straight on.
- The panel eases to a new size, one step for each frame of the display. New words fade in where they will stay, and what they replace
  goes at once.
- What changes many times a second (the microphone's level, the player's place) redraws only the bars and the track. One level
  reading costs under 1 ms with 500 dictations in the history. Do not let it redraw the rows, which cost 37.
- Pressing the key wakes a speech model that has been idle for two minutes, so it is ready before you stop talking.
- The colour drifts while the microphone hears a voice or waits for one, and while words are being written. In any other state, "No sound"
  included, it makes one slow pass and rests. It costs about 4% of one CPU core while listening and nothing otherwise. Reduce Motion stops the drift.

Ready is an open gate. `Place` in `app/showing.swift` lists where words can go: the cursor, Frontdesk, the
clipboard. A new place is one case there and one branch in `Dictation.send`.

Play opens a track under the words. Click or drag on it, swipe sideways with two fingers, or press ← → to move two seconds.
The word being said is marked and the words around it stand out. Pointing at the track shows the words at that place
before you go there. The times come from `lm hear times`, which matches the shown words to a small timing model's
(about 1.5 seconds the first time, then kept beside the recording). In Hindi they are a guess from the pauses, and on
the owner's clips such guesses were up to 1.8 seconds out. The arrow keys work in both windows, after a click on the small one.

In the history: ↑↓ or j k choose, return types, ⌘C copies, space plays, e fixes the words, m marks, and ⌫ removes. ⌘Z puts a removed
one back for 10 seconds. ⌘F, ⌘K or / searches. The search picks its newest match; ↑↓ move while you type; return leaves the box, and a second
return types the words. Esc clears the search and goes back to the row you were on, then closes.

## Time limits and waking up

| What | Limit | Then |
|---|---|---|
| Writing the words | 90 s, and 3 s more for each second said | the recording is kept as "Took too long", with "Write it" |
| Loading the speech model | 60 s | the words are asked for anyway |
| Fitting the words to another app | 15 s | the words wait in the panel as they were heard |
| Word times for playback | 120 s | the track plays without lighting up the words |
| Saving a setting | 120 s | Settings shows "Not saved" |
| Learning a name | 60 s | the fix stays, the name is not learned |
| Hands free with nobody talking | 40 s | the recording ends and is written |
| One recording | 5 minutes | it is written |

"Writing" shows a clock after 6 seconds. A model that was idle has to load first, which takes about 2 seconds, and longer when the Mac is busy.

With no window open the app looks at its permissions every five minutes, or every three seconds until it has both, and does nothing else.
The history keeps the newest 500 dictations.

## Speaking to Frontdesk

Open with "Frontdesk, ..." or "Hey Frontdesk" while you hold the key, and the words become Frontdesk drafts instead of being
typed. The panel shows the card number and its place.

```bash
lm hear desk                      # listen until Enter, then save drafts
lm hear desk memo.m4a             # from a recording
lm hear desk --text "..." --dry-run --json   # the cards, saving none
```

| Part | How it is decided |
|---|---|
| Is it for the desk? | The words open with "Frontdesk" and a pause, or with hey, okay, tell or ask and then "Frontdesk" (`is_for_desk`). A sentence that only mentions Frontdesk is typed as usual. |
| How many cards | The words say: another place is named, or a sentence opens with "Also", "Another thing", "And can". Anything else stays with the matter before it. |
| Kind | A question is an ask, a remark such as "I like" or "note that" is a note, and the rest are tasks. |
| Place | The one place the words name, by its name or by the name of an agent that works there. "Also ..." with no place goes with the card before it. Otherwise none or several means unsorted. |
| Frontdesk stops halfway | The drafts it made are named, and only the words of the others come back, in the row and on the clipboard. |
| Sent? | Never. Every card is a draft, and only the owner sends one. |

No model runs. On 39 of the owner's past cards the small one chose the wrong place 17 times and the right one 14. If Frontdesk is down, the words
are copied to the clipboard. The code is `hear_desk.py` and the test `tests/test_desk.py`.

## Speaking into a form

One spoken line can fill several fields. A program sends the form and gets back a value for each field it heard about.
bfb is the first to use it.

```bash
lm hear form --fields form.json                      # listen until Enter
lm hear form --fields form.json --text "high, by Friday" --json
lm hear form --fields - --no-save --json < form-and-words.json     # {"fields": [...], "text": "..."}
lm hear form --warm                                                # load the models while the person is still talking
```

```json
{"fields": [{"id": "sev", "label": "Severity", "type": "select", "options": ["Low", "High"], "value": "Low"},
            {"id": "due", "label": "Fix by", "type": "date"}]}
{"ok": true, "text": "high, by Friday", "left": "", "never": [],
 "fills": [{"id": "sev", "label": "Severity", "value": "High", "was": "Low", "said": "high"},
           {"id": "due", "label": "Fix by", "value": "2026-12-25", "was": "", "said": "by Friday"}]}
```

| Part | How it is decided |
|---|---|
| Types | HTML input types: text, textarea, email, url, tel, number, date, month, time, datetime-local, checkbox, select, radio, select-multiple. Also longtext, choice, many and yesno. A few other names for these are understood, a field with options is always a choice, and anything else is text. At most 60 fields. |
| Values | Text, except a list for several choices and true or false for a tick. A choice comes back as the option's value. A field that would not change is left out. |
| Which field | The small local model pairs words with fields. It can only name fields the form has. |
| The value | Checked in code. A choice must be on offer, and dates, times, numbers, addresses and lengths are worked out from the words. A value nobody said is dropped. |
| A "not" | A choice or a tick is left as it is when the words name another choice, or say not to: "do not remove it", "not high". |
| `left` | Sentences, or parts of one, that no field took. The caller shows them. Short ones with no day or number in them are dropped. |
| `never` | Passwords, PINs, one-time codes and card numbers. "PIN code" alone is a postal code, and with "bank", "card" or "ATM" beside it a secret. The model does not see them and they are never filled. |
| Privacy | With `--no-save` no audio, words or field values reach any history or log. On stdin they do not show in `ps` either. |
| Submit | Never. The caller lists the changes with an undo. |

"Friday" is the next one and "next Friday" the one in the week after. A time with no am or pm from 1 to 6 is the afternoon.
"Quarter to" counts back from the hour that is named. Am and pm belong to that hour: "quarter to twelve pm" is 11:45, and "am" 23:45. A part of the day
belongs to the time itself: 11:45 in the morning, 23:45 at night. "Quarter to one" alone is 12:45, and at night 00:45.

On 32 made-up lines, 89 values were right, 3 wrong and 1 missed, in about 5 seconds a line (`python3 probe/hear/forms.py`).
The second half of those lines was written to be hard, and three faults it showed were then fixed, so expect a little less
on a form it has not seen. The code is `hear_form.py` and the test `tests/test_form.py`.
