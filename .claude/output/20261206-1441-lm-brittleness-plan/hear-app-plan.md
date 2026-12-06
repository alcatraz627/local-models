---
reader: owner
---

# A local meeting-notes app on lm hear: the build plan

The app is mostly built already. `lm hear` transcribes, groups voices, keeps the audio, writes a cited digest and has two screens. What is missing is hearing the other side of a call, your own notes, a searchable library, a window, and starting by itself.

Only the first of those is new ground. It needs Swift and a macOS permission, and nothing in this repo has done either. So the plan tests that part first, in one small slice, before anything is built on it.

This is a plan. Nothing here is built, and no code was written in this session.

## What to do first

Build the smallest slice: a small Swift command that records your microphone and the Mac's sound output into two separate files for a set number of seconds. Then run the existing `lm hear` on the second file.

It is done when the scripted test call, played through the Mac, comes back from the "them" file with no more than 3 wrong words in 100. Today the same call read straight from its file gives about 1 in 100.

That one result tells us whether the rest of the plan stands. If the Mac's sound cannot be recorded cleanly, steps 3 and 4 still work on microphone recordings, and step 1 needs a different route.

## What governs this work today

Two earlier rulings put other work ahead of this build:

- Your order from 2026-11-30 is vision and image generation first, then speech.
- The brittleness plan in this same folder put model access ahead of both.

This plan does not change either. It is ready for when speech comes up.

The work fits the complements-only ruling. Claude cannot listen to a call, so a local tool that can is a complement and not a cheaper stand-in.

## The build order

The direction doc lists five steps. I keep its numbers and change the order in two places: step 1 is split in two, and step 2 moves to the end.

| Order | Step | What you get | New risk |
|---|---|---|---|
| 1 | 1a, record both sides | Two files from one call | High |
| 2 | 3, notes | Your lines turned into checked notes | Low |
| 3 | 4, library | Search and questions across meetings | Low |
| 4 | 1b, both sides live | The live screen shows you and them | Medium |
| 5 | 5, the app | A window in the browser | Medium |
| 6 | 2, start by itself | An offer to record when a call begins | High |

Step 2 goes last because its offer has to open something, and that something is the app. It is also the only step that needs a program running all day, which needs your approval separately.

Steps 3 and 4 need no Swift. They can be built against the recordings you already have while step 1a is being tested.

### Step 1a: record both sides (the first slice)

**Delivers.** A command, `lm hear record`, that writes `me.wav` and `them.wav` for one call. Then `lm hear call` accepts the pair and labels your lines as yours.

**Reused.** Everything after the recording: the words model, the speaker model, the voice check, the run folder, the history and re-run.

**New.** The Swift helper, and reading two tracks as one call.

- Your track has one speaker, so it needs only the fast words model.
- The speaker model runs on the other track alone, so a call is quicker to process than today.

**Risk.** Three things nobody has measured here:

- Whether macOS lets a command started from the terminal record the Mac's sound, and which permission prompt appears.
- Whether the recording changes when the volume is low or headphones are in.
- Echo. Without headphones the microphone also hears the other people, so their words could appear twice.

| Check | How to run it | Pass |
|---|---|---|
| Records two files | `lm hear record --seconds 70` while `afplay probe/hear/fixtures/call.wav` plays | Both files exist, each about 70 s |
| Hears the other side | `lm hear them.wav --json`, scored against `truth.json` | 3 wrong words in 100 or fewer |
| Volume does not matter | Repeat with volume at 10% and with headphones in | Same score, within 1 word in 100 |
| Your lines are yours | Read the six scripted notes aloud during the playback, then `lm hear call --me me.wav --them them.wav` | Every line of yours carries the "me" label |
| No doubled lines | The same recording, no headphones | No sentence appears on both tracks |
| Refusal is clear | Deny the permission, run again | One plain line naming the setting to open |
| Suite still green | `bash scripts/verify.sh` | 0 failed |

The echo check may fail on the first try. The fix to try first is Apple's built-in echo removal on the microphone. The fallback is to drop a "me" line when the same words sit on the "them" track at the same time.

### Step 3: notes like Granola

**Delivers.** You type rough lines during a call. Afterwards `lm hear notes N` writes structured notes from a template.

- Your lines are kept and filled in from the transcript.
- Every bullet cites a time and quotes a few words.
- A bullet whose quote is not in the transcript near that time is marked as unverified.

**Reused.**

- The digest prompt and its sections, and the big text model.
- The check that a cited time exists.
- The evidence page, which prints each point above the lines it cites.
- The key on the live screen that marks a moment.

**New.**

- A place to type a line during a call, with its time saved.
- A check on the quoted words. Today's check covers the time alone.
- Notes per ten minutes first, then notes from those notes. One pass over a long call is thin.

**Risk.** Low. The model can still write a fair-looking bullet with a real quote that misreads the moment. The check catches invented quotes, not unfair readings, and the notes will say so.

| Check | How to run it | Pass |
|---|---|---|
| The quote check can fail | `probe/hear/check.py --unit`, with a planted bullet whose quote was never said | The planted bullet is marked; remove the check and the test goes red |
| Notes are anchored | `lm hear notes N --json` on the scripted call | Every bullet has a time and a quote found within 30 s of it |
| Nothing is lost | The same run, compared with `truth.json` | Every scripted decision, owner and date is present |
| Your lines survive | Type 5 lines during a fed call, then run notes | All 5 appear, each with its time |
| Long calls keep more | `lm hear notes` on the 41-minute call | More points than the 20 the one-pass digest gave, and no unverified bullet shown as fact |
| Memory is sequential | `lm status` during the write-up | The speech model is gone before the text model loads |

### Step 4: library and asking

**Delivers.** `lm hear find "words"` searches every meeting. `lm hear ask "question"` answers across meetings and cites the meeting and the time.

**Reused.**

- Run folders and the history file are already the record of each meeting.
- `lm rag` already indexes files and searches them by meaning.
- `lm timeline` already lists hear runs.

**New.**

- One database row per meeting, and a word index. `lm rag` searches by meaning only today.
- An answer must cite. The citation is checked the same way as a notes bullet.

**Risk.** Low. The index must be rebuildable from the run folders, so a damaged database loses nothing.

| Check | How to run it | Pass |
|---|---|---|
| Finds an exact phrase | `lm hear find "OE number"` | Names the real call and the time |
| Rebuilds from nothing | Move the database aside, run `lm hear index` | Same results as before |
| Answers with a source | `lm hear ask` with a question whose answer is in one call | The answer cites that call and a time that exists |
| Says when it does not know | `lm hear ask` about something never said | "Not found", with no invented citation |
| New meetings appear | Run one call, then `lm hear find` on a phrase from it | Found without a manual step |

### Step 1b: both sides, live

**Delivers.** `lm hear live --notes` shows two kinds of line as the call happens: yours and theirs.

**Reused.** The live cutter, the live screen, and the hidden option that feeds a file in place of the microphone, which is how this was tested before.

**New.** The helper streams its two tracks to the listener, and one loaded model serves both.

**Risk.** Medium. Two streams share one model, so a line could arrive late when both sides talk at once.

| Check | How to run it | Pass |
|---|---|---|
| Two streams, one model | Feed the scripted call as "them" and a note as "me" | Lines from both, each labelled right |
| No waiting | The same run at life speed | Each line prints within 3 s of its sentence ending |
| Memory holds | `lm status` during a 30-minute fed session | About 2 GB, not growing |
| Unloads at stop | `lm status` after pressing stop | No speech model loaded |

### Step 5: the app

**Delivers.** `lm hear app` opens a page with three screens: a call in progress with a box for your lines, the meeting just finished with its notes, and the library.

**Reused.** The image kit's pattern of one Python server and one page.

- Every button calls an `lm hear` command with `--json`. The layering rule in the speech doc requires this.
- The page holds no logic of its own.

**New.** The page. It starts from the UI brief and a mock you approve before it is built. The studio page was deferred for problems that nine fix rounds could not reach.

**Risk.** Medium, and it is a design risk and not a technical one.

| Check | How to run it | Pass |
|---|---|---|
| A whole call through the page | Start, type 3 lines, stop, read the notes, all in the browser with a fed call | No terminal needed after `lm hear app` |
| The page adds no logic | Each page action compared with its command's `--json` | Same content |
| Looked at, both themes | Screenshots of each screen in dark and light, read back | Named frames exist for all six |
| Idle costs nothing | `lm status` with the page open and no call | No model loaded |
| Native app | Not built | Decided only after a month of real use |

### Step 2: start by itself

**Delivers.** When a call starts, a notification offers to record. One click starts it. It never records without that click.

**Reused.** The helper from step 1 and the app from step 5.

**New.** A small program that runs all day and watches for a call.

- The surest signal is that another app has started using the microphone. This also covers calls in a browser.
- A calendar event is a second, weaker signal.

**Risk.** High, for three reasons:

- A program started at login has its own permission identity, unlike one started from the terminal. It needs signing and its own prompts.
- It adds a Login Item, which needs your approval and a name that says what it is.
- It can nag. An offer on every dictation or voice note would be switched off within a day.

| Check | How to run it | Pass |
|---|---|---|
| Notices a call | Start a test meeting in the browser | An offer within 10 s |
| Never records unasked | Ignore the offer for the whole meeting | No audio file is written |
| Does not nag | Run `lm hear live` and one voice memo | No offer for either |
| Costs nothing idle | Activity Monitor over one hour with no call | No model loaded, near zero processor |
| Can be switched off | Switchboard, or `gcc-schedule disable` | It stops and stays stopped |

## What needs Swift or a macOS permission

| Step | Swift | Permissions |
|---|---|---|
| 1a | Yes, a command-line helper | Microphone, and recording the Mac's sound |
| 3 | No | None |
| 4 | No | None |
| 1b | The same helper, streaming | The same two |
| 5 | No | None |
| 2 | Yes, a signed background program | The same two again for the new program, notifications, and calendar if used |

Swift 6.3 and Xcode's build tools are already installed. No download is needed to start.

There are two ways to record the Mac's sound:

- ScreenCaptureKit, which the direction doc names. It asks for screen recording.
- A newer audio-only route. It asks for a narrower permission and shows no screen-recording indicator.

The first slice tries the audio-only route and falls back to ScreenCaptureKit. I have not run either on this Mac, so both are unconfirmed until the slice reports.

## Memory and disk

**Nothing stays warm.** The words model loads when a call starts and unloads when it stops. That is a live session, the same as today, not a standing model. The page and the step 2 watcher load no model at all. No morning warm-up and no pin is added.

**Memory, one model at a time.**

| When | Loaded | Memory |
|---|---|---|
| During the call | Words model | About 2 GB |
| After, on the other side's track | Speaker model, in ten-minute windows | About 11 GB at peak, under the 16 GB grant |
| After that | Big text model for notes | 17 GB, under a memory grant |
| Idle | Nothing | 0 |

The three never overlap. A check in step 3 proves it.

**Disk.** Models take 146 GB today, measured in this session, against a 150 GB target. This plan pulls no new model, so the figure does not move. Recordings are outside the model budget, but they do add up: two tracks are about 230 MB an hour, so 20 hours of meetings a month is about 4.6 GB.

## The "to settle" list, answered

**How well it hears your voice.** This is yours, because only you can record the 20 clips. My drafted answer:

- Record them with the step 1a helper, so the clips also test the helper.
- Pass is 5 wrong words in 100 or fewer on plain speech, and every name right when it is passed as context.
- If it fails, the speech trials move up.

**Memory.** Settled above. Live is about 2 GB, and the write-up loads only after the call under a grant.

**Whether the parked speech trials come first.** No. Run them after step 1a, for two reasons:

- Two tracks change the job. Your side no longer needs a speaker model at all.
- A trial needs real two-sided recordings to judge, and those do not exist until step 1a.

When the trials do run, the speaker model goes first. Splitting quiet speakers into several labels is the known weakness on the real call. Each trial follows the pull, probe, prune loop, and names what it deletes before it pulls.

**Templates, and where notes go.** These are yours. Drafted answers:

1. One template to start: decisions, who owes what, open questions, and your own lines kept as you typed them. It is the current digest with your lines added.
2. Notes go to a markdown file in the meeting's folder, and to the clipboard on request.
3. Slack and calendar notes are not built in this plan. Slack belongs to the Clanky step in the speech doc.

**Where the risk sits.** Confirmed, with one addition. Steps 1 and 2 carry the technical risk. Step 5 carries a design risk the direction doc does not name.

## Calls for you

Silence means I take the drafted answer.

1. Recording other people. The app never records without a click. Do you also want it to remind you to tell the others? Drafted answer: yes, one line on the offer.
2. A program at login for step 2. Drafted answer: decide when step 5 is in use, not now.
3. How long to keep raw audio. Drafted answer: keep everything, as today, and show the total in `lm status`.
4. The 20 voice clips. Drafted answer: record them as part of step 1a.

## Not in this plan

- A hotkey and paste at the cursor. That is the Wispr Flow half, and it waits on your choice of key.
- Clanky and Slack huddles.
- People talking over each other, and saved voices with names. Both are version 2 by your ruling.
- Reading a shared screen during a call.
- A native SwiftUI app.

## Sources

| Fact | From |
|---|---|
| The five steps and the "to settle" list | `docs/hear-app-direction.md:21-46` |
| What `lm hear` does today, and the end state table | `docs/11-speech-lane.md:16-37`, `docs/11-speech-lane.md:201-236` |
| The layering rule | `docs/11-speech-lane.md:217-223` |
| Model scores, times and memory | `docs/11-speech-lane.md:114-123` |
| Window cost and the 16 GB grant | `docs/11-speech-lane.md:168-182` |
| The 41-minute call, 20 points, fragmenting speakers | `docs/11-speech-lane.md:258-276` |
| Version 2 items and English only | `docs/11-speech-lane.md:278-291` |
| The digest check tests times, not quoted words | `lib/hear.py:347-361` |
| The evidence page | `lib/hear.py:364-381` |
| Audio kept per run, about 115 MB an hour | `lib/hear.py:384-398` |
| The microphone is opened as one mono stream | `lib/hear_live.py:158-174` |
| The feed option used by tests | `lib/hear.py:458-459` |
| The digest sections | `intents/call-digest.toml:7-34` |
| `lm rag` has index, search and status, by meaning only | `lib/rag.py:109-173` |
| The test call and its answer key | `probe/hear/fixtures/call.wav`, `probe/hear/fixtures/truth.json` |
| Speech checks in the smoke suite | `scripts/verify.sh:189-198` |
| Open items: owner's voice, long-call digest, parked speech trials | `docs/STATE.md:75-77`, `docs/STATE.md:99-103` |
| Seat sizes | `docs/STATE.md:50-63` |
| Disk, 50 GB and 96 GB | `du -sh ~/.ollama/models ~/.cache/huggingface`, run 2026-12-06 |
| Swift 6.3.3 and xcodebuild present, ffmpeg absent | `swift --version`, `which`, run 2026-12-06 |
| macOS 27.2 | `sw_vers -productVersion`, run 2026-12-06 |
| The parked trial candidates | `.claude/output/20261130-1230-model-refresh/candidates.md:16-18` |
| Order of the lm suite | project memory `project_lm_suite_queue.md`, owner 2026-11-30 |
| Complements-only ruling | project memory `project_complements_only_doctrine.md`, owner 2026-08-30 |
| Disk ladder and the warm rule | `CLAUDE.md`, "The three hard rules" |
| Studio deferral | `docs/STATE.md:176-183` |
| Unconfirmed: both ways of recording the Mac's sound, and the permission each asks for | not run in this session; step 1a settles it |
