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

The microphone is on before the speech model loads, so the first words are kept. When one person was talking, the whole of it is read again at the end and written out with lists laid out, on the screen and in `note.md`.

Notes mode keeps the audio in the run folder. Afterwards, `lm hear call <that audio.wav>` adds speakers and a digest.

What it has been tested on:

- The cutting logic, on generated audio with known pauses (`probe/hear/check.py --unit`).
- The whole path after the microphone, by playing the scripted call into it in place of the mic. Nine lines came out, one per sentence, with one wrong word.
- The microphone itself delivers audio to the repo's Python.

Not yet tested: a real voice spoken into the microphone. The speakers were muted during the build, so the loop could not be closed.

It hears the microphone only. On a video call it hears you, and hears the others only if they play through the speakers.

## Dictation, Frontdesk and forms by voice

The dictation key, `lm hear desk` and `lm hear form` have their own folder: [dictation/README.md](../dictation/README.md).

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

## A phone talking to this Mac

A phone sends sound while the person talks and gets the words back as they are said: `GET /v1/hear/stream` on `lm net`, upgraded to a WebSocket. The Mac side is built (`lib/hear_stream.py`). The phone side is csync's: a keyboard and a recogniser other apps can pick, running on the Redmi and not released yet.

Measured on the Redmi over Wi-Fi on 24 December, through the live service, with the 12 public clips (421 words) handed to the phone as sound files at speaking speed. The word counts were scored again here from the raw texts.

| Who hears | First word: middle, worst | After the end: middle, worst | Words wrong |
|---|---|---|---|
| This Mac, run 1 | 0.67 s, 1.06 s | 0.12 s, 0.40 s | 16 |
| This Mac, run 2 | 0.68 s, 1.09 s | 0.15 s, 0.34 s | 16 |
| The phone's own recogniser | 0.96 s, 1.21 s | 0.17 s, 0.21 s | 109 |
| Gboard | not measured: it needs the clips played aloud | | |

A crowded Mac is slower: with the load above 100, the first word took 1.4 s in the middle and the last came 1.2 s after the end. The phone then shows its own words until the Mac's arrive. Not measured: a person at the real microphone, noise, and mobile data.

```
phone                                   Mac
  │ upgrade + device headers             │
  │─────────────────────────────────────>│ 101, or a plain JSON refusal
  │<──────────────────────────── ready ──│
  │ start ──────────────────────────────>│
  │ sound, sound, sound ────────────────>│
  │<────────────── partial, partial ─────│  while a sentence is open
  │<────────────────────────── final ────│  at each pause
  │ stop ───────────────────────────────>│
  │<──────────────── final (if any) ─────│
  │<─────────────────────────── done ────│
```

### Opening the line

- Headers are those of every `lm net` call: `Authorization: Bearer SECRET` and `X-LM-Device: NAME`. Any approved device may talk; it needs no "may manage" mark.
- A refusal comes before the upgrade as `{"ok": false, "code", "plain"}`: `no_identity` 401, `waiting` 403, `switched_off` 403, `bad_request` 400.
- Opening loads the speech model when it is not loaded. It then stays for the `hear.keep_warm` setting, and each dictation gives it that time again.
- Open the line when the keyboard shows. A cold load took 5 s on 24 December, and the first words wait for it.
- The Mac pings every 15 s without sound. It closes the line after two pings with no answer, or 5 minutes without a message.
- One line carries many dictations, one at a time.

### Phone to Mac

| Frame | Body | Notes |
|---|---|---|
| text | `{"type":"start","id":"UUID","from_ms":0,"context":["csync"]}` | `context` holds names to spell right: at most 50, optional. `from_ms` is for a dropped line |
| | `"tidy":true,"app":"com.whatsapp","one_line":false` in the same `start` | optional. Asks for the whole text, laid out for that app. `one_line` true keeps lists as words |
| binary | signed 16-bit little-endian sound, 16 kHz, mono | 50 or 100 ms a frame. Any even length up to 64 KB works, so kept sound can go in a burst |
| text | `{"type":"stop"}` | reads what is left, then `done` |
| text | `{"type":"cancel"}` | throws it away, then `done` with `cancelled` true |

### Mac to phone

| `type` | Fields | Meaning |
|---|---|---|
| `ready` | `warm` | sent at once. With `warm` false the model is loading, and sound sent meanwhile is kept |
| `partial` | `id`, `n`, `text`, `settled` | the open sentence so far, in place of the last partial. The first `settled` UTF-16 units were the same in two reads; draw the rest lighter |
| `final` | `id`, `n`, `text`, `from_ms`, `to_ms` | sentence `n`, counted from 0. It never changes, and may correct words its partials called settled |
| `read` | `id`, `to_ms` | the Mac has dealt with the sound up to `to_ms`, new words or not. It comes after each read, and every 0.5 s of sound with nothing to read in it. Only its absence means the Mac is slow |
| `tidying` | `id` | sent after `stop` when `tidy` was asked for: the sentences are all there, and the whole text is being made |
| `done` | `id`, `to_ms`, `finals`, `cancelled`, `text` | everything is read, in `finals` sentences. Clear a partial that got no final. `text`, with `tidy`, goes in place of all the finals of this `start`. Without it they stand |
| `error` | `id`, `code`, `plain`, `retry` | this dictation is over and the line stays open |

Times are milliseconds of sound since the dictation began, counted in samples. Ignore fields and types you do not know.

| Error `code` | `retry` | When |
|---|---|---|
| `bad_sound` | false | an odd number of bytes |
| `bad_order` | false | sound before `start`, a second `start`, or a message that cannot be read |
| `model_failed` | true | the model would not load, or failed twice |
| `low_memory` | true | this Mac has too little free memory to load it |
| `busy` | true | two other dictations are open |
| `too_long` | false | more than 10 minutes in one dictation |

Nothing said is no error: `done` comes with `finals` 0.

### When the line drops

The phone keeps its sound from the last `final`'s `to_ms`. On a new line it sends `start` with `from_ms` set to that time, then the kept sound in one burst, then carries on. `n` starts at 0 again. The Mac remembers nothing between lines.

### How the words come so soon

The open sentence is read again from its start each time 0.2 s more has arrived. The English model does that alone, because it is about five times faster. What finishes a sentence depends on what is said:

- **English, no names sent.** The English model's words are final. The other model reads once, to tell the language.
- **English, with names sent.** Both models read it, so names come out right. When that takes over 0.8 s, the English model's words stand.
- **Another language.** After 1.5 s of it, both models do every read.

| Sound | Both models | English model alone |
|---|---|---|
| 1 s | 0.16 s | 0.03 s |
| 3 s | 0.21 s | 0.05 s |
| 6 s | 0.30 s | 0.07 s |
| 12 s | 0.91 s | 0.18 s |

`python3 probe/hear/stream.py CLIP.wav --words "THE WORDS"` says a recording at speaking speed and prints when each word came. Measured on 24 December on this Mac, with the Mac very busy (load 34 to 41) and no network between:

| 12 clips from six talks, 9 to 16 s each | First word | Last word after the end |
|---|---|---|
| No names sent | 0.4 to 1.1 s | 0 to 0.8 s in eleven, 1.1 s in one |
| Six names sent, four of the clips | 0.5 to 1.2 s | 0.4 to 1.7 s |

The first-word time counts from the start of the clip, the silence before the voice included. Against the talks' subtitles 16 of 421 words differ. Most are words spoken past the end of the subtitle, or changes its writer made; two look misheard. The phone's microphone, the network and Hindi are not tested.

### The whole text, laid out

With `tidy`, the sound is read again after `stop`, in stretches of up to 28 s that end at a pause, with this Mac's list of names. The words then go through the Mac's own dictation steps (`dictation/pipeline.py`): lists on lines of their own, "scratch that", changes of mind. The app's preset decides the rest (`lm hear presets`). Slash commands, paths and screenshots stay words, because they are the Mac's.

| 136 clips of talks, 4,502 words (2026-12-24) | Wrong, clips alone | Wrong, joined to 45 s |
|---|---|---|
| sentence by sentence | 1.82% | 2.75% |
| in one piece | 1.49% | 1.91% |
| in stretches of up to 28 s | 1.49% | 1.75% |
| the same, with lost sentences put back, as it runs | not run | 1.95% |

A long read is compared with the sentences before it is used. One that lost a sentence, or loops, is read again sentence by sentence: a model that takes a stretch for English drops the Hindi in it. That happened in 7 of the 48 joined recordings.

- A 55 s recording took 4.2 s after `stop` with the small model not loaded. The longest wait for that model is 12 s, and then the words come without the change. Each long read adds about 1.2 s, so 5 minutes can take 30 s.
- `tidying` comes again after each long read. Hang up when none came for 20 s, not 20 s after the first.
- `cancel` works until `done`. `text` can be empty: everything said was taken back, or was "um".
- Wait for `done` while `tidying` was sent. 5.13 does not ask for it, because it hangs up 1.6 s after `stop`.

### Telling a voice from the room

A phone's microphone can be thirty times quieter than another's. The owner's sends a voice at a level of 60 to 340 in 16-bit sound, where the first rule wanted 131, so most of it was taken for silence. A voice is now anything three times louder than the quietest moment of the last five seconds, and at least 20 (`hear_stream.Background`, also used by live notes). Two limits on that:

- Someone may talk for five seconds without a gap, so a quietest moment more than twice as loud as the known room is their voice. The room is known from a quiet held for 0.24 s (a Mac's microphone gives 0.1 to 0.2 s of pure silence while it switches on, which is no room), and is known to be louder only once the sound has returned to that level a second apart. Without that second test the start of a soft voice was learned as the room step by step, and everything after 5 s was lost. Against the rule before it, 299 recordings differ in 489 of 268,185 frames, and no phone recording in its sentences by more than a frame.
- A sound that keeps within a third of one level for 3 s, such as a fan, is the room.

A sentence needs four loud frames, 0.12 s. The shortest one-word answers in three made voices ("it") had five.

| Words wrong, sentence by sentence | Before | Now |
|---|---|---|
| 136 clips of talks as recorded | 1.82% | 1.82% |
| 20 of them, a tenth as loud | 5.4% | 1.6% |
| 20 of them, a thirtieth as loud | 49.8% | 1.9% |
| 20 s of plain noise at six levels | one false sentence | none |

- A piece shorter than 1.35 s is read by both models with every name. The English model alone hears "Yeah" in a tap on the screen. 18 of 18 one-word answers in three made voices still came through.
- A read in a language outside `hear.languages` is read again as English.

### Beside Gboard, and on open speech sets

Six clips of talks played aloud by the Mac to a Redmi Note 10 Pro beside it, 24 Dec 2026, 196 words:

| Keyboard | Words wrong | First word, middle of the clips it heard |
|---|---|---|
| csync voice, through this Mac | 6 | 1.1 s |
| Gboard's microphone | 165; nothing at all on three clips | 1.45 s |

csync voice was a test build, and its button was pressed by hand where it had opened without listening.

`probe/hear/sets.py` fetches and measures two open sets through the phone's own path:

| Set, 120 clips each | Every word | Without fillers |
|---|---|---|
| `disfluency`: hesitating, self-correcting speech, one speaker | 7.6% wrong | 4.8% |
| `edacc-indian`: casual conversation, three speakers of Indian English | 12.0% wrong | 9.7% |

- Tidying brought 10 of the 120 hesitating clips nearer to what was meant and none further: 201 words off as heard, 184 once tidied.
- Most of the words counted wrong are "you know" and the like, which the speech model leaves out. Some of EdAcc's own transcripts are wrong.
- 0.3 s of silence after the end does not help: 357 words wrong without it, 362 with it, over both sets. A last word that is missing was cut by the clip.

### Numbers said figure by figure

Partials, finals and the tidied text all write them in figures (`spoken.exact`), with no `tidy` needed. While a number may still go on, its words count as not settled. Of 18,762 past prompts it would have changed none.

### What is kept

Everything, because the owner wants a history (2026-12-24). It stays on this Mac, in `outputs/hear/phone/`, readable by the owner only. Nothing deletes it. A minute of sound is about 2 MB.

| File in a dictation's folder | Holds |
|---|---|
| `dictation.json` | the words, every message with its time, whether the model was loaded, the longest gap in the sound, how it ended and what the line said |
| `sound.wav` | what the phone sent |
| `phone-sound.wav` | sound the phone heard alone and sent later |

`lm hear phone` lists them, `lm hear phone 3` shows one in full and `--play` plays it. With more than one phone, `--from NAME` keeps to one. `lm net log` still gets one row a dictation.

A phone tells its own side with `POST /v1/hear/told`, with the usual headers. The Mac cannot see what was typed, so this is how a fault in the typing shows.

| Field | Meaning |
|---|---|
| `id` | the dictation's id, as in `start`. The only field that must be there |
| `typed` | the words that ended up in the box |
| `app` | the app they went into |
| `ended` | how it ended, in a few words: `stop`, `box changed`, `mac away` |
| `states` | `[[ms, "Listening"], ...]`, each state shown and when |
| `heard_by` | `["mac"]`, `["phone"]` or both |
| `sound` | base64 of 16 kHz mono 16-bit sound, for a dictation the Mac did not hear |

Other fields are kept as they come. All but the sound may be 512 KB together. When the Mac heard the dictation too, both sides end up in one folder, whichever came first. `began` (ms since 1970) and `seconds` date a dictation the Mac did not hear.

A phone reads its own dictations back, those it no longer has included, with the usual headers. Another device's are `404 no_such_dictation`. An app installed again counts as a new device and waits for the owner's approval; after that it also gets what it dictated before, because it comes from the same Tailscale address under the same name.

| Call | Answer |
|---|---|
| `GET /v1/hear/history?many=50&before=KEY` | `kept` (how many there are), `dictations` newest first, and `more`: the `before` of the next page, or null. Each has `key`, `id`, `began` (ms since 1970), `seconds`, `result`, `words`, `app`, `sound` (whether there is any). 200 a page at most |
| `GET /v1/hear/history/KEY` | that one in full. `sentences`: `[{text, from_ms, to_ms}]` counted from the start of the sound. `levels`: 200 numbers from 0 to 100, how loud it was from start to end. `phone`: what the phone told |
| `GET /v1/hear/history/KEY/sound` | the sound, a 16 kHz mono 16-bit WAV |

`key` names one recording. A dictation that was picked up again after its line went has one `id` and two keys.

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

## Newer models against today's pair (trial, 2026-12-24)

136 clips from six recorded talks (4,502 words, checked against their human subtitles) and 41 of the owner's own
recordings. `probe/hear/trial.py` runs the clips and evens out numbers and spellings before it counts. The Mac was
busy, so compare the times with each other only.

| Model | Words wrong in talks | Milliseconds a clip | Peak memory | On the owner's voice |
|---|---|---|---|---|
| Today's pair (Qwen3-ASR and Cohere nano) | 1.5% | 1,388 | 3.2 GB | |
| Cohere nano alone | 1.5% | 234 | 0.7 GB | best: "check the logs", "sub agent", "architecture diagram" |
| Granite Speech 5.0 470M TurboCTC | 1.6% | 26 | 1.4 GB | worst: "check the las", "subvision", "textural diagram"; sentences start in lower case |
| Nemotron Labs Unified 0.6B, 8-bit | 1.8% | 746 | 1.1 GB | not run |
| Whisper large v3 turbo | 1.3% | 620 | 2.6 GB | drops commas and capitals, "agent" as "aged"; up to 10 s on a long clip |

- **Today's pair stays.** Whisper's lead in the talks is 10 words of 4,502, and it may have been trained on them. The
  owner's voice decides, and there Cohere nano is ahead.
- **The pair hears English no better than Cohere nano alone.** Qwen earns its place by telling the language and by
  the listed names, so a phone is right to show nano's words first and wait for the pair only then.
- **Granite is nine times faster at reading, and that buys little.** A phone's first words wait for the sound to be
  spoken more than for the reading.
- **Not measured:** full-size Cohere and Parakeet were stopped by the memory guard; both lost earlier trials. Hindi has
  no talks with human subtitles in six checked.

The four new models were deleted.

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
| 2. A hotkey, built | [The dictation app](../dictation/README.md). In use since 22 December 2026. | Choose a key and allow its two permissions. |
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
