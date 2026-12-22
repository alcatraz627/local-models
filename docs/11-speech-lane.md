---
reader: the owner, or an agent about to use or extend the speech tools
---

# Speech lane: `lm hear`

`lm hear` turns speech into text on this Mac. Nothing leaves the machine.

It also lets you check the text without listening to the audio again.

It is the first slice of two goals:

- understand a recorded call
- speak to the computer and have it work out what you meant

## What you can do today

```bash
lm hear memo.m4a                     # the words
lm hear call.mp4 --speakers          # who said what, with times
lm hear call call.mp4                # the same, plus a digest of what the call meant
lm hear intent memo.m4a              # what a spoken note is asking for (it runs nothing)
lm hear intent --text "open slack"   # the same, from text
lm hear check call.mp4               # two unrelated transcribers, and where they disagree
lm hear live                         # talk into the microphone, press Enter, get the words
lm hear live --intent                # the words, and what you were asking for
lm hear live --notes                 # keeps listening; prints each sentence as you finish it
```

| Add | To get |
|---|---|
| `--json` | one JSON object |
| `--context "Priya, Speedway, PIM"` | names and terms spelled right |

Input is any audio or video file macOS can open: mp4, mov, m4a, mp3, wav. webm and mkv go through `lib/any-audio.py`, a decoder that `uv` fetches once and that runs on this Mac.

Each run is saved under `outputs/hear/<time>-<name>/` and logged to `logs/hear-history.jsonl`.

## Two models for the words

`lm hear` reads each recording with two models and joins them (`lib/hear_pair.py`).

| Heard by | What it decides |
|---|---|
| Qwen3-ASR 0.6B | The language, which listed names were said, every language but English, and whether anyone spoke |
| Cohere Transcribe 2 nano | The English words, without "uh" and "um" |

A name goes into the English words only where both models heard the same sound but wrote different words. If the second model is missing, the first works alone and says so.

On the owner's own recordings (2026-12-22):

| | Qwen alone | Qwen with names | Cohere nano | Both |
|---|---|---|---|---|
| Listed names right in the read lines | 6 of 9 | 9 of 9 | 2 of 9 | 9 of 9 |
| "watch build", said twice | "watch bell" | "watch bell" | right | right |
| A 70-second unscripted note | sense lost in places | sense lost in places | reads as said | reads as said |
| Hindi | right | nearly right | garbage | nearly right |
| A cough | Chinese words | nothing | nothing | nothing |

A list of 40 names, 28 of them never said, added none of them to these clips. The full-size Cohere model was no better on these clips, uses 2.8 GB and was deleted. mlx-audio comes from GitHub until Cohere support is released (`requirements-mac.txt`).

## Names on a recorded Meet call

A Google Meet recording shows who is talking. In speaker view the speaker fills the frame with their name bottom left. During a screen share they sit in a tile on the right with their name under it. `lib/meeting.py` reads those labels and puts names on the numbered voices from `lm hear --speakers`.

```bash
lm hear meeting build call.mp4 --context "names, terms"   # every step below; prints the folder
# lm hear meeting <verb> is lib/meeting.py <verb>; the steps one by one:
lm hear call.mp4 --speakers --json > result.json
python3 lib/meeting.py names result.json call.mp4          # writes meeting/turns.jsonl and names.json
python3 lib/meeting.py turns DIR --name Priya --grep "export|load sheet"
python3 lib/meeting.py around DIR t0236 -n 4              # a turn with its neighbours
```

| Piece | What it does |
|---|---|
| `lib/frames.swift` | Frames at chosen times, no ffmpeg |
| `meeting.py names` | Reads labels, binds names to voices |
| `meeting.py turns`, `around` | Turns by name, word or time |
| `meeting.py verify DIR DRAFT` | Fails a quote not in its cited turn |
| `meeting.py candidates DIR` | Small model marks possible feedback, commitments, decisions, plans |
| `meeting.py sections DIR` | Big model splits the call into topics |
| `meeting.py relisten DIR 46:13 46:36` | Hears one stretch again with another model |
| `meeting.py compare DIR MEET.txt` | Lines our transcript up against Meet's |
| `meeting.py mine CALLS --ontology FILE` | Heard-as spellings, across calls, ready to add to the ontology |
| `lib/meeting.test.py` | The rules, with no video; run by `scripts/verify.sh` |

### lib/frames.swift

It uses AVFoundation, which ships with macOS. It is built to `outputs/.bin/frames` on first use.

### meeting.py verify

A quoted phrase must appear word for word in the turn its line cites. Mark a cut with "...". A quote with no turn id is reported too.

### meeting.py candidates and sections

The small local model sweeps the call in chunks for anything that might be feedback, a commitment, a decision or a plan. It over-includes on purpose, because a Claude seat then judges from the raw turns around each candidate.

The small model sometimes repeats one line until its output is cut off. A chunk that does not parse is retried as two halves.

Both commands write to `DIR/layer2/`, with the model and prompt hash beside the output. On the 50-minute call the sweep found 97 spans in 7 chunks, and two chunks needed the halving retry.

### meeting.py relisten

It cuts one stretch from the run's audio, hears it again with the word model, and prints both versions. It changes nothing.

On the team call one turn read as "I'll" repeated 80 times. Heard again, it was a question about which PIES and ACES versions to follow.

### meeting.py compare

It aligns our transcript with a Meet transcript export, word by word. It reports three things:

- the share of words both transcripts have;
- the share of shared words both credit to the same person, by first name;
- how often each term is spelled right on each side, plus "heard as" candidates where Meet wrote something else in the spot our transcript has a known term.

`--terms` takes one term per line, or a call-notes ontology (`- Name: Full Name; ... heard as: ...`). The candidates feed that ontology's `heard as` lists.

On the 7 Dec team call: 89.4% word agreement and 99.7% speaker agreement over 8,105 words. Meet's names are exact, so that figure checks our frame-OCR names independently.

### meeting.py mine

It reads the compare results of several calls and lists the heard-as spellings worth adding to the ontology. A spelling has to recur, in 2 calls or 3 times in all (`--min-calls`, `--min-times`), and spellings the ontology already lists are dropped. Case and dots don't count, so "A.P." and "a p" are one spelling.

A one-word spelling that is an ordinary English word, such as "pin" for PIM or "one" for a short first name, is held back in its own list. Swapping it for the name everywhere would corrupt normal sentences. The word list is macOS's `/usr/share/dict/words`.

It takes a folder of calls (each with a `run.json` pointing at its lm hear run), meeting folders, or compare.json files. Over 6 past calls it proposed 8 spellings, led by a customer name Meet split into two words (5 calls, 21 times), and held back 6 common words.

### How names are bound

- It samples each turn of 2 s or more three times, weighted to the second half, because the highlight trails the voice.
- Names are taken most-read first. A misread close to a name already on the roster, or a first name alone, folds into that name. Anything else read twice or more joins the roster, and a one-off read is dropped. A higher bar dropped a quiet person on a 3-minute clip, and their turns went to the previous speaker's tile.
- The narrow label regions are what keep the shared screen's own text out.
- Two real people with very similar names would be folded into one. That has not happened yet.
- A voice takes a name when the name has 60% of its readable frames.
- When a voice's top name belongs more strongly to another voice, it takes its own runner-up name. Two voices may share a name, which repairs a quiet person split into several voices.

On a 50-minute team call (2026-12-07), 7 voices were named with 6 people in the roster. A third of the frames were screen share, and 96% of 257 checked turns agreed with their voice's name. Transcription took 17.6 minutes at a 15 GB peak.

## Speaking to it live

`lm hear live` listens on the Mac's microphone. To dictate into any app, use [the dictation key](#the-dictation-key).

| Mode | What happens |
|---|---|
| `lm hear live` | Records until you press Enter, then prints what you said. About 2 s after you stop. |
| `lm hear live --intent` | The same, plus what kind of request it was. |
| `lm hear live --notes` | Keeps listening until Ctrl-C. Prints each sentence a moment after you finish it. |

Notes mode cuts your speech at the pauses. A short command needs a real pause (0.8 s) to end, so it stays whole. Once you have been talking for six seconds, the gap between two sentences is enough.

Notes mode keeps the audio in the run folder. Afterwards, `lm hear call <that audio.wav>` adds speakers and a digest.

What it has been tested on:

- The cutting logic, on generated audio with known pauses (`probe/hear/check.py --unit`).
- The whole path after the microphone, by playing the scripted call into it in place of the mic. Nine lines came out, one per sentence, with one wrong word.
- The microphone itself delivers audio to the repo's Python.

Not yet tested: a real voice spoken into the microphone. The speakers were muted during the build, so the loop could not be closed.

It hears the microphone only. On a video call it hears you, and hears the others only if they play through the speakers.

## The dictation key

Hold one key anywhere on the Mac, talk, and let go. The words are typed where the cursor is.

| What you do | What happens |
|---|---|
| Hold the key, talk, let go | The words appear at the cursor. |
| Tap the key, talk, tap again | The same, with your hands free. |
| Press esc while it listens | It stops. If you had said anything, the recording is kept and "Write it" turns it into words. |
| Click Dictation in the Dock | Its panel opens, and closes on the next click. |

Two settings change this: `hear.after` (`type`, or `wait` to be shown the words and choose where they go)
and `hear.dock` (on by default; off removes the Dock icon).

Set several keys at once with `lm hear key fn right-option`. Many other keyboards handle Fn inside the
keyboard, so the Mac never sees it; right ⌥ works on those.

With `hear.languages` set, words heard in any other language are shown and not typed. The language is
always detected, never forced: told to expect English, the model turned a cough into a list of names.

```bash
lm hear key press                # press the key you want in the window that opens
lm hear key right-option         # or name it; ctrl+option+space works too
lm hear key                      # the key, and what is still needed before it works
lm hear key off                  # stop it and take it out of login
```

The same choice is in `lm settings`, under LM HEAR, with a list of suggestions and "press another key".

It is off until you choose a key. Choosing one builds a small program, `gcc-lm-dictate`, and starts it
at login under that name. Switchboard lists it. macOS asks for two permissions the first time:

| Permission | What it is for | Without it |
|---|---|---|
| Microphone | Recording what you say, only while the key is in use. | Nothing works. |
| Accessibility | Typing the words, and noticing a modifier pressed alone. | A combination still works and leaves the words on the clipboard. A key such as right ⌥ does nothing. |

Every dictation is an ordinary `lm hear` run. Its audio and words are kept, and it shows in
`lm hear history` with the microphone it used. `hear.auto` keeps the speech model loaded, which takes
the wait after you let go from about 2 seconds to a quarter of one.

| File in `share/dictate/` | Holds |
|---|---|
| `machine.swift` | every state and rule, with no screen or microphone |
| `dictate.swift` | keys, microphone, `lm`, typing, the Dock |
| `floater.swift` | both views and the icon |
| `aura.swift` | the slow colour behind the panel |
| `playback.swift` | the player: its track, and the words lighting up |
| `windows.swift` | the two windows, and `--picture` and `--show` for looking at any state |
| `Vendor/ClaudeMacKit/` | the shared Mac menu and backdrop; edit them in the kit, never here |

`lib/dictate.py` builds and installs it. The test is `probe/fixtures/dictate-contract.py`, with a stand-in
for launchd, so it never touches your key.

### The dictation panel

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

Asked for by the owner, not built yet:

- New lines and bullet points by voice. A new line typed into a Claude session sends it, so this needs a paste or shift+return.
- "Capture this screenshot" and the like, understood as an instruction.
- Words appearing while you still talk, with a clean-up pass at the end, if it works well. One 18-second clip took 33 seconds
  on 22 December and the next, as long, took 1, so find that wait first.

Rules that hold in every state:

- The floater can be dragged by any part of it except the playback track.
- The panel cannot be closed while the microphone is on or the words are being written.
- Nothing said is lost. A recording is on disk from its first moment, in `~/.config/lm/dictate/unwritten`, and is let go
  only once its words are in the history. After esc, a failure or a crash it is a row there, with "Write it".
- Only a press where nobody spoke, under 3 seconds long, is thrown away.
- Once somebody has spoken, no other key can end the recording except esc.
- The words are saved in the history before they are sent anywhere.
- When nothing came of a recording, the view goes back to what it was.
- With the panel itself in front there is no cursor to type at, so the words wait in ready.
- A press during a recording never starts a second one. A press while the last words are being written does, so you can
  go straight on.
- The colour drifts while the microphone is on or words are being written. In any other state it makes one slow pass and
  rests. It costs about 4% of one CPU core while listening and nothing otherwise. Reduce Motion stops the drift.

Ready is an open gate. `Place` in `floater.swift` lists where words can go: the cursor, Frontdesk, the
clipboard. A new place is one case there and one branch in `Dictation.send`.

Play opens a track under the words. Click or drag on it, swipe sideways with two fingers, or press ← → to move two seconds.
The word being said is marked and the words around it stand out. Pointing at the track shows the words at that place
before you go there. The times come from `lm hear times`, which matches the shown words to a small timing model's
(about 1.5 seconds the first time, then kept beside the recording). In Hindi they are a guess from the pauses, and on
the owner's clips such guesses were up to 1.8 seconds out.

The words are written as you would type them to a Claude session (`lib/spoken_names.py`):

| Said | Typed |
|---|---|
| "slash adversarial review" | `/adversarial-review`, for any skill in `~/.claude/skills` and Claude Code's own commands |
| "ipc equals csync" | `ipc=csync` |
| "dash dash force" | `--force` |

The flag marks a dictation as wrong, with a note if you want one. `lm hear marked` lists them with the recording and the
words as they were first heard.

In the list: ↑↓ or j k choose, Return types, ⌘C copies, Space plays, m marks, Delete removes on the second press,
⌘F or / searches, and esc clears the search, then closes.

### Speaking to Frontdesk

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
| Place | The one place the words name, by its name or by the name of an agent that works there. None or several means unsorted. |
| Sent? | Never. Every card is a draft, and only the owner sends one. |

No model runs. On 39 of the owner's past cards the small one chose the wrong place 17 times and the right one 14. If Frontdesk is down, the words
are copied to the clipboard. The code is `lib/hear_desk.py` and the test `probe/fixtures/hear-desk-contract.py`.

`--no-save` on any `lm hear` call keeps no audio and no words, for a program that keeps its own.

### Speaking into a form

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
| Types | HTML input types: text, textarea, email, url, tel, number, date, month, time, datetime-local, checkbox, select, radio, select-multiple. Also longtext, choice, many and yesno. Any other type is text. |
| Values | Text, except a list for several choices and true or false for a tick. A choice comes back as the option's value. A field that would not change is left out. |
| Which field | The small local model pairs words with fields. It can only name fields the form has. |
| The value | Checked in code. A choice must be on offer, and dates, times, numbers, addresses and lengths are worked out from the words. A value nobody said is dropped. |
| `left` | Sentences no field took anything from. The caller shows them, so no word is lost. |
| `never` | Passwords, PINs, one-time codes and card numbers. The model does not see them and they are never filled. |
| Privacy | With `--no-save` no audio, words or field values reach any history or log. On stdin they do not show in `ps` either. |
| Submit | Never. The caller lists the changes with an undo. |

"Friday" is the next one and "next Friday" the one in the week after. A time with no am or pm from 1 to 6 is the afternoon.

On 32 made-up lines, 89 values were right, 3 wrong and 1 missed, in about 5 seconds a line (`python3 probe/hear/forms.py`).
The second half of those lines was written to be hard, and three faults it showed were then fixed, so expect a little less
on a form it has not seen. The code is `lib/hear_form.py` and the test `probe/fixtures/hear-form-contract.py`.

## Keeping the model loaded

```bash
lm warm on hear forever    # or a time: lm warm on hear 2h
lm warm status             # shows it, its memory and when it ends
lm warm off hear           # warm off all does this too
```

While it is up, `lm hear <clip>` and `lm hear live` use it (`lib/hear_serve.py`, a private socket
under `~/.config/lm`). Without it they load the model themselves, as before. Each run records
`warm`, `load_ms` and `asr_ms` in the history, and `lm hear history` shows the time taken.
The 19:00 `warm off all` sweep turns off a model you loaded yourself.

With no time given it stays loaded for `hear.keep_warm`, 30 minutes unless you change it. Csync and the
watch start it through `lm net` with the same setting (`docs/CAPABILITIES.md`, "From another device").

### Names it should know

```bash
lm settings set hear.names "Cloud Run, Ollama, csync"
```

Every recording, dictation included, is read with this list, beside any `--context`. On the owner's five
test lines it fixed all three misheard terms.

### On by the clock

```bash
lm settings set hear.auto on            # also in the lm settings screen, under LM HEAR
lm settings set hear.auto_from 09:00
lm settings set hear.auto_until 19:00   # the same hour as auto_from means all day
```

The hourly job `lm-hear-auto` runs `lm warm auto`, and a change to these settings applies at once.
A model you loaded yourself is left alone. `lm warm off hear` keeps it off until the next window.
`lm warm off all`, the 19:00 sweep included, frees it now; inside the set hours the next hourly
check loads it again.

Measured on this Mac, 2026-12-12, on recent 3 to 6 second clips:

| | Loaded | Loading each time |
|---|---|---|
| Whole `lm hear` command | 0.20 to 0.27 s | 2.3 s (4.0 s for the first) |
| Of that, loading the model | none | 1.7 to 1.8 s |
| Of that, transcribing | 0.09 to 0.16 s | 0.11 to 0.19 s (1.8 s for the first) |

Held, idle: 1.84 GB of memory and 0.01 processor-seconds in a minute. Loading it takes 1.8 s.

## Better words, or words while you talk (trial, 2026-12-12)

30 clips of read English with known words (466 words, LibriSpeech). Scripts and figures:
`.claude/output/20261212-2300-hear-trial/`. The sample is small and easier than real dictation, so
a few tenths of a percent mean nothing.

| Model | Words wrong | Seconds a clip | Peak memory |
|---|---|---|---|
| Qwen3-ASR 0.6B (in use) | 3.4% | 0.14 | 2.8 GB |
| Qwen3-ASR 1.7B 8-bit | 3.2% | 0.22 | 3.9 GB |
| Parakeet TDT 0.6B v3 | 3.9% | 0.03 | 3.6 GB |
| Nemotron 3.5 streaming 0.6B 8-bit | 4.9% | 0.13 | 1.0 GB |
| Voxtral Mini 4B Realtime 4-bit, whole clip | 4.9% | 4.3 | 5.9 GB |

- **No model is worth a second pass.** The larger Qwen is not measurably better here.
- **Streaming does not help short clips.** Fed at speaking speed, Voxtral gave its last words 0.96 s
  after the speech ended (3.8% wrong on 10 clips). The loaded 0.6B model answers a short clip in
  0.2 to 0.27 s. It reads about 40 times faster than speech, so only dictation of a minute or more
  would gain from streaming. Nemotron's library call takes a whole file, so it was not fed live.
- **Names are what helps.** `--context "Raspberry Pi, csync"` fixed misspelled names at no cost in
  time. Until this day it did nothing for plain words: the model reads the list as `hotwords`.
  Whether a long list makes the model hear names that were not said is untested.

## The two screens

Both are built on the shared terminal kit, so they look and behave like the other tools.

| Screen | Opens with | Shows |
|---|---|---|
| Live | `lm hear live --notes` | Each line as it is heard, with its time and speaker. The sentence still being spoken sits at the bottom. |
| Past runs | `lm hear browse` | Every run, newest first, with the digest and transcript of the highlighted one beside it. |

Keys on the live screen:

| Key | Does |
|---|---|
| space | pause and resume. A paused session hears and records nothing. |
| m | mark this moment. The mark goes into the transcript. |
| f | follow the newest line, or stay where you are reading |
| s | stop and save |
| d | stop, then write a digest with speakers |
| q | asks whether to stop |

Keys on the past-runs screen:

| Key | Does |
|---|---|
| enter | read the digest or transcript in full |
| s | do the run over with speaker labels |
| c | do the run over as a call, with a digest |
| v | recheck who is who by voice |
| o | open the run's folder |

Every redo asks first, uses the audio kept with the run, and makes a new run.

For a pipe or a log, `lm hear live --notes --plain` prints plain lines, and `lm hear history` lists runs.

The history holds about 35 runs of test audio from the day this was built. The owner ruled on 2026-11-12 to leave them: they are useful as examples. Tests since then write to a throwaway history.

## Telling voices apart

A voice print is 256 numbers that stay close for one person and move apart for another.

| Used for | How |
|---|---|
| A long call | Every speaker label gets a print. Labels at 0.88 or closer are joined. A label with under 20 s of speech joins its closest voice at 0.70, and only if no other voice is nearly as close. |
| Live notes | Each line joins the closest voice heard so far, or starts a new one. A voice becomes a speaker after 8 to 30 s of speech, and its earlier lines get the number then. Two voices that grow alike are joined. |
| A quick exchange | A stretch is cut at a pause when the voices on each side are clearly different and each side is at least 1.5 s. |
| An old run | `lm hear again N --as voices` rechecks its labels in seconds, with no transcribing. A run with no labels is transcribed again with them. |

The thresholds come from the real call. Two halves of one person's speech scored 0.96 to 0.99. Two different people on the same line scored 0.82.

Live labels were chosen on seven past calls (14 to 56 minutes) whose speakers are known, each scored with it left out of the choice:

| | Before | Now |
|---|---|---|
| Labels beyond one a person, over the seven calls | 68 | 1 |
| Labelled speech that has the right person | 86% | 90% |
| Speech left without a label, mostly people who barely spoke | 0% | 3% |

At life speed on five minutes of a real call, 60 of 61 sentences showed within 2 s of ending, and the slowest took 2.02 s. On top of that comes the pause that ends a sentence, a third of a second to 0.8 s.

No names are stored, and no print is kept after the run. Saved voices are version 2.

## Which model does which job

| Job | Model | Why this one | Measured on the scripted call (65 s) |
|---|---|---|---|
| words, language, names | Qwen3-ASR 0.6B (MLX, bf16) | 30 languages, takes a list of names | 1.1% word error, 2.6 s, 2 GB |
| words, English | Cohere Transcribe 2 nano (MLX, 8-bit) | hears the owner's English best | 0.7 GB, about 100 times real time |
| who spoke | VibeVoice-ASR 4-bit (MLX, 5.7 GB on disk) | one model for words, speakers and times | 1.7% word error, 3 of 3 speakers, 12 of 12 turns, 15 s, 6 GB |
| second opinion | Parakeet TDT 0.6B v3 (MLX) | unrelated to the other two, has sentence times | one wrong word ("off" for "of") |
| telling voices apart | WeSpeaker ResNet34 (MLX, 26 MB) | small, fast, the one pyannote uses | same person 0.96 to 0.99, two people on one line 0.82 |
| digest | `gemma4:26b` through `q --intent call-digest` | long context, best local prose | kept every decision, owner and date; named nobody who was not named aloud |
| intent | `gemma4-e4b-warm` through `q --intent voice-intent`, schema-constrained | small and obeys the schema | 6 of 6 spoken notes |

Two speaker-splitting models were tried and dropped:

- Sortformer v2.1 found every turn boundary but merged the two male voices into one speaker.
- Sortformer v1 missed most of one speaker's words.

Both are still in the Hugging Face cache (0.5 GB together). `hf cache delete` removes them.

## How to know a transcript is right

A transcript nobody has listened to is a claim. These are the checks, cheapest first.

### 1. Audio with a known answer

`probe/hear/make-fixture.py` speaks a scripted three-person call and six voice notes with macOS voices. The true words, speakers and intents are in its `truth.json`.

| Command | What it tests | Time |
|---|---|---|
| `probe/hear/check.py` | the real models against the truth | about a minute |
| `probe/hear/check.py --unit` | the scoring code itself, no model; part of `scripts/verify.sh` | a second |

### 2. Two unrelated transcribers

`lm hear check FILE` runs Qwen3-ASR and Parakeet over the same audio. It reports the share of words they agree on and shows samples of where they differ.

Two different models rarely make the same mistake. A disagreement marks a spot where one of them is wrong.

`--against result.json` judges an earlier transcript, such as the speakers one, against both.

### 3. Digest citations

A call over 20 minutes is digested in two steps. The model first takes notes on each ten minutes, and any note that cites no line from its own stretch is dropped. It then writes the digest from those notes and the full transcript together. The notes are kept as `digest-notes.md` in the run folder. If either step fails or runs past three minutes, the one-pass digest is written instead, and `digest_steps` in the JSON says which you got (2 or 1).

Every digest point must end with the transcript time it rests on. The tool reports points with no time, and times that are not in the transcript.

This proves a point is anchored. It does not prove the point is fair.

### 4. Digest evidence page

`digest-evidence.md` in the run folder prints each digest point with the transcript lines it cites underneath. Judging a point then takes a few seconds of reading.

### What none of these cover

- Whether a speaker label is the right person on real voices. The test voices are synthetic.
- Anything the digest left out. A digest can be accurate in every line and still miss the thing you cared about.

## Long recordings and the memory guard

The speakers model uses more memory the longer the audio is. A 41-minute call in one pass went past 29 GB, and zrecover stopped it. That is zrecover doing its job.

So `lm hear` reads long audio in 10-minute windows that overlap by one minute.

| Question | Answer |
|---|---|
| What does one window cost? | About 11.4 GB at peak and 145 s, when nothing else is using the GPU. |
| How do speakers stay the same person? | Numbers restart in every window. A new label is matched to the earlier label it shares the most talking time with in the shared minute. |
| What if someone is silent in the shared minute? | They cannot be matched. They get a new label, and the run says how many times that happened. |
| What if the run is killed? | Each finished window is already in `outputs/hear/.partial/`. Run the same command again and it starts at the first unfinished window. |
| What if the digest fails? | The transcript is saved anyway. |

`lm hear` asks zrecover for a 16 GB grant for its own process and hands it back on exit. The grant lifts the size cap only. zrecover still stops the process if the Mac runs short of memory, which is the intended order of things.

## What a spoken note is asking for

`lm hear intent` sorts a spoken note into one of six kinds.

| Kind | Example |
|---|---|
| `agent_command` | "Claude, run the test suite and tell me what fails." |
| `app_action` | "Open Slack and mute the general channel for one hour." |
| `note` | "Note to self. The rug border needs twelve motifs." |
| `reminder` | "Remind me to call the bank tomorrow at ten." |
| `question` | "What is the capital of Australia?" |
| `none` | "Hmm, okay, one second." |

It also returns the target it heard (`claude`, `slack`), the request with the filler removed, and the time for a reminder. When it is unsure between acting and not acting, it is told to choose `note` or `none`.

It never acts. Local models do not drive tools here (`docs/03-tool-orchestration-decision.md`). The classifier has to earn trust on your own voice before anything is wired to it.

## The end state

Set by the owner on 2026-11-12, after trying `lm hear live`. The basics work. This is what it has to become.

| Wanted | Today |
|---|---|
| A transcript that groups what was said by voice. Names are not needed. | Yes for recordings: a voice check joins labels that are one person (the real call went from 11 labels to 5). Live notes keep one label a person too (one label too many over seven past calls). Two people who sound alike can still share one until the recording is run through `lm hear call`. |
| Approximate timestamps. They need not be exact. | Yes. |
| The full raw recording kept as a backup. | Yes. Every run folder holds `audio.wav`, the 16 kHz copy, about 115 MB an hour. The original file is not copied. |
| The same everyday controls as every `lm` tool: history, show a past run. | Yes. `lm hear history`, `lm hear show N`, and rows in `lm timeline`. |
| Re-run a past run with different options, without recording again. | Yes. `lm hear again N --speakers` or `--as call`. |
| A better screen: clearer visuals, real controls, and no waiting. | Yes, first version. `lm hear live --notes` opens a live screen and `lm hear browse` lists past runs. Colours have not been looked at by a person yet. |
| Works like Granola: sits through a meeting and writes it up. | Partly. It hears the microphone only, and does not start by itself. |
| Works like Wispr Flow: speak anywhere and the words land where the cursor is. | No. There is no hotkey and no paste. |
| Clanky in Slack can use it for calls. | No. Nothing calls it yet. |

### The layering rule

The local meeting app and Clanky's call feature are layers on top of the `lm` suite. They are not separate builds.

- Anything either of them needs is added to `lm hear` first, behind `--json` and a stable run folder.
- The layer on top holds only what is its own: a window, a hotkey, a Slack message.
- If a layer needs logic the suite lacks, the suite grows. The layer does not carry its own copy.

### Order of work

| Step | What | Why here |
|---|---|---|
| 1, done | History, show and re-run for `lm hear`, and its rows in `lm timeline`. Every run keeps its raw audio. | Everything later reads past runs. Re-run needs the audio. |
| 2, done | Voices in live notes, and fewer split speakers on long calls. | The transcript is the product. |
| 3, done | The live screen: a list-and-preview layout, running text, key controls. | Needs steps 1 and 2 to have something to show. |
| 4 | A hotkey, and paste at the cursor. | The Wispr Flow half. Needs the owner's choice of key. |
| 5 | The other side of a call, and starting by itself. | The Granola half. Needs a system-audio device on this Mac. |
| 6 | Clanky. | A thin caller over what steps 1 to 5 built. |

Latency is a rule for every step, not a step of its own. Keep the speech model loaded during a live session, and print text as soon as a sentence ends.

## Where this goes next

The order matters, because each step is only worth building once the one before it has been measured on real audio.

| Step | What it is | Why it comes here |
|---|---|---|
| 1. Your voice | 20 short clips in your own voice: commands, notes, names, code terms, a noisy room. Score `lm hear` and `lm hear intent` on them. | Every number in this doc except the real call is from synthetic voices. |
| 2. A hotkey, built | [The dictation key](#the-dictation-key). In use since 22 December 2026. | Choose a key and allow its two permissions. |
| 3. Acting on the result | A table from kind and target to a handler. | Only worth wiring once step 1 says the classifier is right. |
| 4. Screen share in calls | Sample a frame when the picture changes and read it with `see`. | Lets a digest say what was on screen when something was said. |
| 5. The other side of a call | `lm hear live --notes` hears the microphone only. Hearing the call itself needs a system-audio device. | A setup step of its own, and your decision. |

Handlers for step 3, each showing what it is about to do before doing it:

- an agent command goes to a Claude session over claude-ipc
- a note is appended to a notes file
- an app action becomes a shortcut or an AppleScript

For step 5, mlx-audio already ships streaming models: `voxtral_realtime`, a streaming VibeVoice build and streaming Sortformer.

## What the first real call showed

A 41-minute onboarding call with several people, recorded from a video meeting, run on 2026-11-12.

| Measure | Result |
|---|---|
| Time to transcribe with speakers | 12 minutes, in 5 windows, 16 GB grant never exceeded |
| Words | 6,710 in 386 turns; speech covers 92% of the recording |
| Agreement between the three transcribers | 92 to 93% pairwise; word counts within 1% |
| What they disagree on | fillers ("um"), number formats, domain terms ("ACES and PIES" heard as "Asus and PIs") |
| Speakers | the two main voices kept one label each for the whole call (28 of 41 minutes) |
| Digest | 20 points; the ones checked against the transcript held; one cited time was a second off |

Two weaknesses came out of it:

- **Minor speakers fragment.** People who spoke little got a new label in each window: 8 unmatched labels, 11 in all. Matching by the shared minute only works for someone who talks during it. Fewer, longer windows or a voice-print match would fix this.
- **The digest was thin for a long call.** One pass over 45,000 characters gave about 20 points. Calls over 20 minutes now take the two steps described under "Digest citations". On six real calls that gave 38 to 56 points in 78 to 136 seconds, with no time that is not in the transcript. On the three calls also done in one pass, that pass gave 22 to 25 points. It still runs long, and in one of the two I read closely a settled matter was also listed as open.

Domain terms are the cheap win: pass them with `--context "ACES, PIES, OE number"`.

## Limits to keep in mind

- **English only, by choice.** The owner ruled on 2026-11-12 that nothing else is needed. Speech in another language stays in the raw recording, or is written out in Latin letters. No second language will be tested.
- **Crosstalk is untested.** The scripted call has clean turns. People talking over each other is uncommon and is version 2 work.
- **Speaker labels are numbers.** That is enough for now. A name appears in a digest only when the transcript shows who it belongs to.
- **Long calls are slow.** A call over about two hours takes roughly a quarter of its length and has not been run.

## Version 2, as ruled by the owner

| Item | What it means |
|---|---|
| Crosstalk | Handle two people talking at once, and test it. |
| Known voices | Save a label for a recognised voice and reuse it on a later call when the match is confident. Below that confidence, fall back to a number. |
