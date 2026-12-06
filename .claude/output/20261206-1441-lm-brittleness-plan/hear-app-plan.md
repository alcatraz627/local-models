---
reader: owner
---

# A local meeting-notes app on lm hear: the build plan

The app is mostly built already. `lm hear` transcribes, groups voices, keeps the audio, writes a cited digest and has two screens. What is missing is hearing the other side of a call, your own notes, a searchable library, a window, and starting by itself.

Only the first of those is new ground. It needs Swift and a macOS permission, and nothing in this repo has done either. So the plan tests that part first, in one small slice, before anything is built on it.

This is a plan. Nothing here is built, and no code was written in this session. It was revised after Sol's review, and every finding is closed below. The response to each finding is in `hear-review-response.md` in this folder.

## What to do first

Two small fixes come before the slice, because the slice's own checks depend on them.

1. **A scorer that counts every error.** Today's transcript scorer counts the words two texts share. A read-only test on the scripted call removed five words and added five others: the true error is 5.7 in 100, and the scorer said 2.9, under the slice's own bar. The new scorer counts every dropped, added and changed word against the true script.
2. **Re-measure the baseline.** The "about 1 in 100" figure for the scripted call came from the old scorer. It is measured again with the new one before the slice's bar is set.

Then build the smallest slice: a small Swift command that records your microphone and the call's sound into two separate files, on one shared clock, for a set number of seconds. Then run `lm hear` on the second file.

It is done when the scripted call, played through the Mac, comes back from the "them" file within 2 words in 100 of the re-measured baseline, and no worse than 3 in 100.

That one result tells us whether the rest of the plan stands. If the call's sound cannot be recorded cleanly, steps 3 and 4 still work on microphone recordings, and step 1 needs a different route.

## What governs this work today

Two earlier rulings put other work ahead of this build:

- Your order from 2026-11-30 is vision and image generation first, then speech.
- The brittleness plan in this same folder put model access ahead of both.

This plan does not change either. It is ready for when speech comes up.

The work fits the complements-only ruling. Claude cannot listen to a call, so a local tool that can is a complement and not a cheaper stand-in.

## Everything stays on this Mac

The direction doc says meetings never leave the Mac. Today that is not guaranteed. The notes, the library and its search all go through the local model server, and its address can be changed by a setting. Point it at another machine and the full transcript goes there.

So every `lm hear` command that sends meeting text to a model checks the address first. Anything other than this Mac's own address is refused with a plain line, before any text is sent. The same check covers the meeting index.

| Check | How to run it | Pass |
|---|---|---|
| Refuses a remote model server | `OLLAMA_HOST=http://192.0.2.1:11434 lm hear notes N` | Refused at once with `not_local`, and no connection attempt |
| The check is real | Remove the address check and run it again | It hangs or fails on the connection, so the first check goes red |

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

**Delivers.** A command, `lm hear record`, that writes `me.wav` and `them.wav` for one call, plus a small file saying when each track started on one clock. Then `lm hear call` accepts the pair and labels your lines as yours.

**Reused.** The speaker model, the voice check, the history and the screens.

**New.**

- The Swift helper. It records the call app's sound through a Core Audio tap on that app alone, joined with the microphone in one combined device, so both tracks share one clock. Whole-Mac sound is only an explicit option.
- The helper carries its own description of why it records, which macOS shows in the permission prompt. A command-line program needs this built into it.
- Reading two tracks as one call.
- The run folder keeps both tracks, and `lm hear again` reads both back. Today a run keeps one audio file and replays one.
- Your track is cut at pauses with the live cutter, and each piece goes to the fast words model. Fed whole, that model gives one time per 20 minutes and stops early on a long track without saying so.

Your track has one speaker, so it needs no speaker model. The speaker model runs on the other track alone, so a call is quicker to process than today.

**Risk.** Three things nobody has measured here:

- Whether macOS lets a command started from the terminal tap another app's sound, and which permission prompt appears.
- Whether the recording changes when the volume is low or headphones are in.
- Echo. Without headphones the microphone also hears the other people, so their words could appear twice.

A browser meeting plays every tab through one program. Tapping the browser therefore also records a video playing in another tab. The slice reports how often that happens; it is not solved here.

| Check | How to run it | Pass |
|---|---|---|
| Records two files | `lm hear record --seconds 70` while one `afplay` plays `call.wav` | Both files exist, each about 70 s |
| Hears the other side | `lm hear them.wav --json`, scored with the new scorer | Within 2 in 100 of the baseline, and 3 in 100 or fewer |
| Only the call app | A second `afplay` plays an unrelated clip at the same time | None of the clip's words appear in `them.wav` |
| One clock | The played file carries a short beep at 5 s and 65 s; no headphones | The beep starts within 50 ms of each other on both tracks, at both times |
| Your lines are yours, on time | Read the six scripted notes when the screen prompts each one | Every note is labelled "me" and starts within 2 s of its prompt |
| Long tracks keep their times | A 25-minute "me" track made from the notes with long gaps | Every note found, each within 2 s of where it was placed |
| Both tracks survive a re-run | Move the original files away, then `lm hear again N --as call` | The new run has lines labelled both "me" and "them" |
| Volume does not matter | Repeat with volume at 10% and with headphones in | Same score, within 1 word in 100 |
| No doubled lines | The same recording, no headphones | No sentence appears on both tracks |
| Refusal is clear | Deny the permission, run again | One plain line naming the setting to open |
| The scorer is honest | `.venv/bin/python probe/hear/check.py --unit` | A planted 5-out, 5-in edit scores above 3 in 100; the old scorer goes red here |
| Speech still works | `.venv/bin/python probe/hear/check.py` after `make-fixture.py` | 0 failed. This runs the models; `verify.sh` does not |

The echo check may fail on the first try. The fix to try first is Apple's built-in echo removal on the microphone. The fallback is to drop a "me" line when the same words sit on the "them" track at the same time, which the shared clock makes possible.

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
- The answer key gains who owes what by when, as three linked facts per action. Today it holds loose keywords, and a digest that swaps the two owners still passes.
- A frozen list of the distinct facts in the 41-minute call, written from its transcript before the new notes code runs, so the code cannot be tuned to it.
- The model calls for notes skip the `q` history file, so the transcript is not copied there. The meeting folder keeps the only copy.

**Risk.** Low. The model can still write a fair-looking bullet with a real quote that misreads the moment. The check catches invented quotes, not unfair readings, and the notes will say so.

| Check | How to run it | Pass |
|---|---|---|
| The quote check can fail | `.venv/bin/python probe/hear/check.py --unit`, with a bullet quoting words never said | The bullet is marked; remove the check and the test goes red |
| Owners are not swapped | The same unit run, with a planted digest that swaps the two owners | It fails the owner check; today's keyword check passes it |
| Notes are anchored | `lm hear notes N --json` on the scripted call | Every bullet has a time and a quote found within 30 s of it |
| Nothing is lost | The same run, against the answer key | Each owner, action and date sits together in one bullet |
| Your lines survive | Type 5 lines during a fed call, then run notes | All 5 appear, each with its time |
| Long calls keep more | `lm hear notes` on the 41-minute call, against the frozen fact list | More distinct facts than the one-pass digest; a fact said twice counts once |
| No unverified fact shown as fact | The same run | Every unverified bullet is marked |
| Memory is sequential | A sampler reads the hear process size and `ollama ps` each second | No second where the speech process is over 3 GB and the text model is loaded |
| No copy in the q history | Search `logs/` for a phrase only said in the fed call | No match |

### Step 4: library and asking

**Delivers.** `lm hear find "words"` searches every meeting. `lm hear ask "question"` answers across meetings and cites the meeting and the time.

**Reused.**

- The run folders and history are where the index reads from.
- `lm rag`'s way of cutting text and searching by meaning.
- `lm timeline` already lists hear runs.

**New.**

- A meeting is one recording, known by a fingerprint of its audio. A re-run of the same call updates that meeting and never adds a second one. A `check` or `intent` run is not a meeting.
- The meeting index is its own database, separate from your general `lm rag` index. It adds and removes one meeting at a time. Today `lm rag index` replaces its whole database.
- A word index beside the search by meaning. `lm rag` searches by meaning only today.
- An answer must cite. Each sentence carries a quote, and the quote must sit in the cited meeting near the cited time, the same check as a notes bullet. A sentence that fails it is dropped and named.
- `lm hear forget N` removes a meeting's audio, notes and index rows together.

**Risk.** Low. The index must be rebuildable from the run folders, so a damaged database loses nothing.

| Check | How to run it | Pass |
|---|---|---|
| Finds an exact phrase | `lm hear find "OE number"` | Names the real call and the time |
| Rebuilds from nothing | Move the database aside, run `lm hear index` | Same results as before |
| A re-run is one meeting | `lm hear again` on an indexed call, then `lm hear check` on it, then `find` | The call appears once |
| Answers with a source | `lm hear ask` with a question whose answer is in one call | The answer cites that call, and its quote is found at that time |
| A made-up answer is caught | A stand-in model answers with a real meeting and time but words never said | The sentence is dropped and named |
| Says when it does not know | `lm hear ask` about something never said | "Not found", with no citation |
| New meetings appear | Run one call, then `lm hear find` on a phrase from it | Found without a manual step |
| Your general index is untouched | Hash `outputs/rag/index.db` before and after `lm hear index` | Same hash |
| Forget removes every copy | `lm hear forget N`, then search `outputs/` and `logs/` for a phrase from it | No match |

### Step 1b: both sides, live

**Delivers.** `lm hear live --notes` shows two kinds of line as the call happens: yours and theirs.

**Reused.** The live cutter, the live screen, and the hidden option that feeds a file in place of the microphone, which is how this was tested before.

**New.** The helper streams its two tracks to the listener, and one loaded model serves both.

**New for memory checks.** `lm status` cannot see speech models today. It looks for the vision and text worker programs, and `lm hear` loads its models inside its own program. So `lm status` learns to list a running `lm hear` with its size and model.

**Risk.** Medium. Two streams share one model, so a line could arrive late when both sides talk at once.

| Check | How to run it | Pass |
|---|---|---|
| Status sees speech | `lm status --json` during a fed `lm hear live` | A speech row with its size; today it shows none, so this goes red first |
| Two streams, one model | Feed the scripted call as "them" and a note as "me" | Lines from both, each labelled right |
| No waiting | The same run at life speed | Each line prints within 3 s of its sentence ending |
| Memory holds | The sampler during a 30-minute fed session | About 2 GB, not growing |
| Unloads at stop | `lm status` after pressing stop | No speech row |

### Step 5: the app

**Delivers.** `lm hear app` opens a page with three screens: a call in progress with a box for your lines, the meeting just finished with its notes, and the library.

**Reused.** The image kit's pattern of one Python server and one page.

- A finished meeting is read through `lm hear` commands with `--json`. The layering rule in the speech doc requires this.
- A call in progress uses the folder the live screen already shares with the listener: lines, a state file, and control words. The page adds one control word, for a typed note. `--json` alone cannot do this, because live mode prints one answer only when it ends.
- The page holds no logic of its own.

**New.**

- The page. It starts from the UI brief and a mock you approve before it is built. The studio page was deferred for problems that nine fix rounds could not reach.
- The server stays on this Mac's own address, and every request that changes anything must come from its own page. It checks where the request came from, and the page carries a secret made fresh at each launch. The image kit checks only the address it was sent to, so another web page open in the browser could start a recording.
- If the server stops mid-call, the listener keeps going, and the page finds the same call again when it reopens.

**Risk.** Medium, and it is a design risk and not a technical one.

| Check | How to run it | Pass |
|---|---|---|
| A whole call through the page | Start, type 3 lines, stop, read the notes, all in the browser with a fed call | No terminal needed after `lm hear app` |
| Real capture once | The same, with real capture, and once with the permission denied | Real lines appear; denied shows the plain line naming the setting |
| Only its own page can record | `curl` the start call with no secret, and with another site as the origin | Both refused, and no helper program starts |
| Survives a server restart | Stop the server mid-call, start it again | The page shows the same call and no line is lost |
| The page adds no logic | Each finished-meeting view compared with its command's `--json` | Same content |
| Looked at, both themes | Screenshots of each screen in dark and light, read back | Named frames exist for all six |
| Idle costs nothing | `lm status` with the page open and no call | No model loaded |
| Native app | Not built | Decided only after a month of real use |

### Step 2: start by itself

**Delivers.** When a call starts, a notification offers to record. One click starts it. It never records without that click.

**Reused.** The helper from step 1 and the app from step 5.

**New.** A small program that runs all day and watches for a call.

- The watcher never records and holds no microphone permission. Recording happens only in the helper, which the click starts.
- The signal is one program using both the microphone and the speakers for 10 seconds. Dictation and voice notes use the microphone alone. A calendar event is a second, weaker signal.
- A meeting joined with the microphone off is missed until the microphone comes on. The calendar event is the only other chance, and the notes say so.

**Risk.** High, for three reasons:

- A program started at login has its own permission identity, unlike one started from the terminal. It needs signing and its own prompts.
- It adds a Login Item, which needs your approval, a name that says what it is, and registering in the gcc scheduler.
- It can nag. An offer on every dictation or voice note would be switched off within a day.

| Check | How to run it | Pass |
|---|---|---|
| Notices a call | Start a test meeting in the browser | An offer within 10 s |
| Never records unasked | Ignore the offer for the whole meeting | No helper program runs at any point, and the watcher never appears under Microphone in Privacy settings |
| One click, one recording | Accept the offer | Exactly one helper program and one new meeting folder |
| Does not nag | Run `lm hear live`, one voice memo, and dictation in a browser text box | No offer for any of them |
| Costs nothing idle | Activity Monitor over one hour with no call | No model loaded, near zero processor |
| Can be switched off | `gcc-schedule register`, then `disable`, then log out and back in | It stays stopped after the new login |

## What needs Swift or a macOS permission

| Step | Swift | Permissions |
|---|---|---|
| 1a | Yes, a command-line helper | Microphone, and recording another app's sound |
| 3 | No | None |
| 4 | No | None |
| 1b | The same helper, streaming | The same two |
| 5 | No | None |
| 2 | Yes, a signed background program | Notifications, and calendar if used. No microphone |

Swift 6.3 and Xcode's build tools are already installed. No download is needed to start.

There are two ways to record another app's sound:

- A Core Audio tap, which can be limited to one app. It needs a combined device and a usage description built into the helper. It shows no screen-recording indicator.
- ScreenCaptureKit, which the direction doc names. It asks for screen recording.

The first slice tries the Core Audio tap and falls back to ScreenCaptureKit. I have not run either on this Mac, so both are unconfirmed until the slice reports.

## Memory and disk

**Nothing stays warm.** The words model loads when a call starts and unloads when it stops. That is a live session, the same as today, not a standing model. The page and the step 2 watcher load no model at all. No morning warm-up and no pin is added.

**Memory, one model at a time.**

| When | Loaded | Memory |
|---|---|---|
| During the call | Words model | About 2 GB |
| After, on the other side's track | Speaker model, in ten-minute windows | About 11 GB at peak, under the 16 GB grant |
| After that | Big text model for notes | 17 GB, under a memory grant |
| Idle | Nothing | 0 |

The three never overlap. The sampler check in step 3 proves it, because `lm status` cannot see the speech models until step 1b teaches it.

**Disk.** Models take 146 GB today, measured in this session, against a 150 GB target. This plan pulls no new model, so the figure does not move. Recordings are outside the model budget, but they do add up: two tracks are about 230 MB an hour, so 20 hours of meetings a month is about 4.6 GB.

## The "to settle" list, answered

**How well it hears your voice.** This is yours, because only you can record the 20 clips. My drafted answer:

- Record them now with `lm hear live` or Voice Memos. They do not need the step 1a helper.
- Score both the words and the spoken intent, as the open-work list already says.
- Pass is 5 wrong words in 100 or fewer on plain speech, and every name right when it is passed as context.
- If it fails, the speech trials move up.

Passing names as context does nothing today. The installed words model drops the option `lm hear` sends and reads names from a different one. That is fixed first, with a check that a rare name comes out wrong without it and right with it.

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
3. How long to keep a meeting. That now means its audio, its transcript and notes, and its rows in the meeting index, since the plan keeps no other copy. Drafted answer: keep everything, as today, show the total in `lm status`, and let `lm hear forget` remove all of a meeting at once.
4. The 20 voice clips. Drafted answer: record them now with `lm hear live`, without waiting for step 1a.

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
| Meetings stay on the Mac | `docs/hear-app-direction.md:7` |
| What `lm hear` does today, and the end state table | `docs/11-speech-lane.md:16-37`, `docs/11-speech-lane.md:201-236` |
| The layering rule | `docs/11-speech-lane.md:217-223` |
| Model scores, times and memory | `docs/11-speech-lane.md:114-123` |
| Window cost and the 16 GB grant | `docs/11-speech-lane.md:168-182` |
| The 41-minute call, 20 points, fragmenting speakers | `docs/11-speech-lane.md:258-276` |
| Version 2 items and English only | `docs/11-speech-lane.md:278-291` |
| The model server address can be overridden | `config.sh:18`, `lib/rag.py:24`, `lib/rag:22` |
| `q` sends and logs the full prompt; no option skips the log | `bin/q:952-958`, `bin/q:1063-1070` |
| Notes are written through `q` | `lib/hear.py:323-336` |
| The scorer counts shared words over the longer text | `lib/hear.py:302-319`, `probe/hear/check.py:34-37` |
| Scorer probe: 2.87% scored, 5.75% true, 174 words | scratch probe over `truth.json`, run 2026-12-06 |
| One audio file per run, one replayed | `lib/hear.py:63-74`, `lib/hear.py:384-398`, `lib/hear.py:437-444` |
| A re-run makes a new run and history row | `lib/hear.py:503-507`, `lib/hear.py:575-578` |
| The words model: 20-minute chunks, one time per chunk, shared token budget | `qwen3_asr.py:1331-1352`, `qwen3_asr.py:1468-1503` in the venv |
| The words model drops `context`; names go through `system_prompt` or `hotwords` | `qwen3_asr.py:1352-1360`, `qwen3_asr.py:1383`; `lib/hear.py:185-186` |
| Only the speaker model is checked for running out of tokens | `lib/hear.py:204` |
| `lm status` matches only vision and text workers | `bin/lm:221-228`; `bin/hear:61`; `lib/hear.py:165-171` |
| The image kit's POST checks only the Host header | `imagine-kit/kit.py:2029-2034`, `imagine-kit/kit.py:2125` |
| Live opens the input before its audio file | `lib/hear_live.py:264-272` |
| The live clock counts samples in one cutter | `lib/hear_live.py:59` |
| Live prints one answer at exit; the screen uses a shared folder | `lib/hear_live.py:220-260`, `lib/hear-screen:97-110` |
| Answer key: keyword groups, notes with no call times | `probe/hear/fixtures/truth.json`, `probe/hear/check.py:310-313` |
| `lm rag` uses one general index and replaces it whole | `lib/rag:25`, `lib/rag.py:110-135` |
| The digest check tests times, not quoted words | `lib/hear.py:347-361` |
| The evidence page | `lib/hear.py:364-381` |
| The digest sections | `intents/call-digest.toml:7-34` |
| The probe is run through the venv Python; fixtures are ignored by git | `scripts/verify.sh:204`, `.gitignore:4`, `probe/hear/make-fixture.py:59` |
| Device running means any process | `AudioHardware.h:918` in the Command Line Tools SDK |
| `gcc-schedule disable` needs a registered name and keeps the plist | `~/.claude/scripts/schedule/schedule.sh:1277-1295` |
| Login Item naming and registration | `~/.claude/rules/no-opaque-login-items.md` |
| Core Audio taps need a combined device and a usage description | Apple, "Capturing system audio with Core Audio taps" |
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
| Sol's review | `sol-review-hear.md` in this folder |
| Unconfirmed: both ways of recording another app's sound, and the prompt each shows | not run in this session; step 1a settles it |
