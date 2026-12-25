# Changelog

Newest first, by date. The toolkit version is in `VERSION`. History before December 2026 is in `docs/LEDGER.md`.

## 2026-12-25

- zdictator's desktop widget says whose it is: its icon in the top right corner and its name in the last line, as every app's widget does now.

## 2026-12-24

- `lm see page` finds more real faults: words and icons nobody can see, buttons cut or covered, pictures that did not load, `NaN` and raw markup, layouts that break between phone and desktop width, and what a late script lays over the page. It says when a page never changed theme. It no longer complains about outlined buttons.
- **Fixed: `lm see page` could run for ever** on a page holding a frame that had not loaded. It skips such a frame now, and gives up on any page that stops answering.
- `lm see diff` lists every place that changed, however small, with the row it is in: "green became red, in the row of Run 6". It used to say nothing differs. Saving a picture as JPEG does not count as a change.
- Another device's model screen can now show everything lm has: chat, picture, seeing and embedding models, what each can do, the memory it needs, what is loading now, the last 50 runs and every download. It can load a model for up to 4 hours, release one kept loaded, pause a download and change more settings.
- A device can send pictures, tools and a thinking level with a question over `lm net`, and a long answer is no longer cut at 2 minutes.
- `q --messages FILE` takes a whole conversation as JSON, for programs.
- The list of recent runs another device shows leaves out the runs lm's own checks make.
- **Another device can ask for an answer from this Mac only** (`"local": true` on `/v1/ask`): a cloud model is refused, whatever name it goes by.
- "Point one, ... Point two, ..." is a numbered list, and what you say after the last point ("anyway", "let me know", "so, yeah") goes below it. "Comma", said after a short pause, is typed as one.
- **A phone number or a code said figure by figure is typed in figures:** "nine eight double seven ..." is 9877..., with no full stop when it is all you said. So is an email address the speech model left in words.
- **Fixed: a phone with a quiet microphone lost most of what was said.** The Mac took a soft voice for silence. It now compares a voice with the quiet of its own room, on the phone and in `lm hear live`. A tap on the screen no longer turns into "Yeah", and stray words in a language you do not speak are gone.
- **Fixed: talk for more than 5 seconds without a gap and the rest could be lost,** because the voice was measured against itself. That holds for a soft voice in a quiet room too. A fan is told apart by its steady sound, and a ticking clock is no longer taken for a word.
- **Fixed: another device was told a loaded model takes 0.3 GB** when it takes 6, and was shown a stopped download for a model that is complete. `lm download clear` removes such a leftover.
- A phone can read back everything it dictated, words and sound, with what is needed to draw it. Only its own, also after the app is installed again. csync does not ask yet.
- **`lm hear phone` is a history of what you dictate on your phone:** the words, the sound and how each one went. All of it stays on this Mac. `--from` keeps to one phone.
- **Fixed: dictation stopped numbering lists and carrying out changes of mind** whenever the model server had gone to sleep. It wakes the server now, and waits up to 12 seconds for it.
- **Fixed: `lm hear live --notes` lost what you said while the model loaded,** and said "without saving" about a run it had saved.
- `lm hear live --notes` ends by writing out what one person said, with lists laid out. It reads longer stretches for that, which gets about three in ten fewer words wrong.
- Lists are numbered in chats too, WhatsApp and Slack included. `lm hear presets set messages lists off` goes back.
- A change of mind is found inside a long message too, and "First, milk. Second, bread. Third, eggs" becomes a numbered list.
- "Use five. No, make it ten." no longer leaves a "No." behind.
- A phone can ask for its dictation as one tidied text for the app it goes into. csync does not ask yet.
- **Fixed: a phone could hang up in the middle of a dictation** when no new words came for a moment, because it took the Mac for slow. The Mac now says twice a second that it is keeping up.
- **Fixed: `lm see` could wait for ever** when Apple's text reader hung. The reader is stopped after 20 seconds and asked once more.
- The image test counts fingers with SAM 3, so a hand with four or six fails without anyone looking. A person still judges hands with five.
- `lm see page` takes several addresses and names the buttons that are drawn or spelled two ways across them. It also points at a ring cut flat by its box, a pattern running behind words and two date orders on one page, and says what it could not check, such as a canvas.
- A page that scrolls inside a panel is pictured whole, so every numbered box is on the picture.
- `lm see page` says when it was sent to another page than the one asked for, such as from a sign-in page. It also points at values cut inside their field, a screen that opens mostly empty, a card that sticks out of its column, a sentence in another language than the page, and ages such as "20789926 days ago".
- `lm see page` points at each cut title and says when that does not show the rest of it. It no longer calls words unseen on a page that redraws itself, or that hides lines as they pass under a bar.
- **Fixed: `lm see --ocr` read tables one column at a time**, so a price lost the item it belongs to. Each row is now one line, its cells parted by tabs, with a gap where a number could not be read. `--json` adds `table_rows`.
- **Fixed in `lm net`: a device's words could be read as options.** A question of `--menubar` pictured this Mac's own menu bar, and a drawing prompt could pull in a picture file from this Mac. Both now go in as words only.
- **Fixed: `lm net off` did nothing for a device named ahead of time**, so it was let in on its first connection. Switching a device off, or taking its mark back, now also stops a question that is still waiting its turn.
- `lm gpt` can no longer read the key this Mac shows other devices, and Gemini's file tools check the whole name of a file they search.
- `q` says so when the model server stops halfway, where it used to return the first half as the answer.
- `lm research` no longer marks a claim checked when the quote says the opposite. It accepts "10m", refuses a passphrase in a document, and does not ask a weaker model again when an answer was only too long.
- `lm agent` keeps mail it read but did not answer, refuses a second follow-up while one is starting, prepares each helper's model, and counts each turn's tokens on their own.
- `lm see video` starts with how smooth a recording is: pictures a second while something moves. It used to rate a slow scroll above a good one.
- `lm see page` finds words cut through halfway down their letters by a fade.
- `lm see page` finds a box whose size the browser ignores, so nothing of it shows.
- `lm opencode` starts on Glimmer by default for the owner.
- New on `lm net`: `GET /v1/hear/stream` turns a phone's sound into words while the person is still talking. csync's keyboard on the Redmi uses it: 16 words wrong of 421, where the phone's own recogniser gets 109 wrong. That keyboard is not released yet.
- **Fixed: dictation could still do what you said not to.** "Don't scratch that" took the words out, and "Use 5. No, not 10" could type 10. Both now go out as you said them.
- Two dictations close together are typed in the order you said them.
- Switch apps while dictation writes, and the words are fitted to the app you are in now. Text selected in the first app stays there, and a preset that says to wait is obeyed.
- Dictation into a form leaves a choice or a tick alone when you name another one or say not to change it. "Quarter to one", "minus five", "one point five million" and capitals in a web address come out right.
- A dictation of one short word survives a restart, and a recording you removed does not come back after one.
- When Frontdesk stops halfway through a dictation, zdictator names the drafts it made and keeps only the rest.

## 2026-12-23

- `lm see page` also points at what may only look wrong: wasted space, buttons in boxes they do not need, columns that cut words while others stand empty, titles that could have a row of their own. It scrolls the page once to catch text showing through a bar.
- **Dictation is an app now, zdictator**, in `~/Applications`. It keeps the key, the panel, the history and the permissions it had. Its window (⌘O) has four pages.
- A desktop widget for dictation: whether you can talk now, what is waiting, and your day as a wave. It never shows your words.
- **Fixed: a local model in opencode could run `rm` and print the environment.** Six of your shell guards had moved to a new list the gate did not read. It reads it now, and refuses when it cannot.
- Dictation has five text sizes in place of three, one more at each end. The size you had is kept.
- `lm hear browse` and `lm hear live` read on a light terminal, and their keys can be clicked. In the list of runs, `/` finds one.
- Pipeline shows how a dictation became what was typed, in three tabs: a timeline under your voice, a marked-up proof, and the steps in a chain. Pick a change and it stays picked in all three.
- Test bench runs 95 known sentences through dictation, and any you keep. Type one to see what it becomes. `lm hear test` does the same.
- Presets say what dictation writes in which app, such as no commands or lists in chats. `lm hear presets` lists and changes them.
- List things in your own words and dictation numbers them: "so the first thing is ... the other issue ... and the last thing is ...", or "two questions. ...". One undo puts the sentence back.
- Ask for a list by name and say what goes in it: "put a bullet list: the tabs, the icons and the speed" types three bullets. "A numbered list" gives numbers.
- Dictation drops a phrase you started over: "can we make, can we make the header blue".
- **Fixed: dictation could turn an order round.** "Push it to main. Actually, don't push it" was typed as "Push it." Words like that now go out as you said them. So does a rule that a change would narrow, such as "never merge without asking me".
- A word the two speech models heard differently has a dotted line under it, and the other word is one press away: "lags or logs".
- A letter typed into a box the moment it opens is no longer lost on a busy Mac.
- A dictation you are fixing in zdictator's History stays open when you go to another app and come back.
- "Also, restart the server. Scratch that." no longer leaves "Also." behind.
- "Actually, make the width 12" changes the width, also when the height holds the same number.
- "Scratch that" takes back the last order in a sentence and leaves the ones before it, works after "no," or "wait," and is listed in the panel with its undo.
- Talking about all caps, a new line, arrows or brackets no longer sets them off, nor does "the PR 12 days ago".
- "Which local models are good" is no longer spelled as the project `local-models`; "the docs, the docs folder" keeps both; "No." and "Continue." are typed.
- A list said quickly, with no pauses, comes out as a list more often. "Number one, ... number two, ..." works too.
- Dictation no longer loses a word from "when I ran it, it was slow".
- Dictation's Settings has a search (⌘F), and pictures of what it changes: the panel after an example sentence, your last week against the times the speech model was ready, and your talk keys on a keyboard. The card at the top is drawn from your last dictations.
- Add a dictation key without losing the ones you have, and take any out but the last.
- The dictation history has an edge you can catch, which glows, and keeps its size. Its search marks the matches and picks the newest, and ⌘/ lists the keys.
- Say "first point, ... second point, ... and third, ..." to dictation and it types a numbered list; "secondly" and "third is" count too. "First line, ... second line, ..." gives plain lines.
- Dictation gives up on an answer that never comes, keeps the recording and offers "Write it". "Writing" shows a clock after six seconds.
- `dictation/AGENTS.md` says how the app is put together and what must not break.

## 2026-12-22

- Dictation has a Dock icon. A click opens and closes its panel: a small floater, or a window with everything you said, by day, with search and keys. Dictation follows one written set of states (`docs/11-speech-lane.md`).
- Say "new line", "bullet", "one, ... two, ...", "open bracket ... close bracket", "scratch that" or "PR number 471" to dictation and it types the mark. The list is in `dictation/README.md`.
- The dictation panel eases between sizes instead of jumping, and a long history no longer slows it down. The key wakes an idle speech model while you talk.
- The image studio no longer drops pictures as it opens, loads small ones for its thumbnails, eases its panels, and stops asking for news every second when nothing is happening.
- Fix a misheard word in the dictation panel with the pencil. If it is a name, `lm hear` remembers it, and "Undo" takes it back. `lm hear names` lists them.
- Change your mind while dictating and the final choice is what gets typed: "ten of them. Actually, make that nine" becomes "nine of them". Each change is listed under the words with its before and after, and can be undone or reworded. `hear.tidy` turns it off.
- Dictation has a Settings window (⌘,) with the key, names, languages, text size and appearance. Hovering names every button, a right click shows what can be done, a removed dictation can be put back with ⌘Z, and long ones scroll instead of being cut off.
- Your words show in the dictation panel while you talk, about a second behind.
- Dictation fits the place it types in: no full stop at the end of a Slack message, no capital in a search box, and never a return in a box of one line. "About this, ..." quotes the text you selected.
- "This screenshot" in a dictation adds the path of the one you just took.
- Dictation has its own folder, `dictation/`, with a README, pictures and a list of ideas. The commands are the same.
- Playing a dictation back shows a track you can move around on, with the words lit as they are said.
- Dictation writes commands as you type them: "slash adversarial review" becomes `/adversarial-review`. A flag marks a dictation as wrong, with a note, and `lm hear marked` lists them. The small panel can be dragged from anywhere on it.
- Nothing you say to dictation is lost. A recording stopped with esc, cut off by a crash or not understood stays in the list with "Write it". With `hear.after wait`, words wait for you to say where they go. When Frontdesk does not answer, the words stay in the history.
- New: `lm hear form` fills in a form from what you say. It never fills a password and never submits.
- `lm cache clear` leaves models you chose to keep. `lm cache keep NAME` adds one, and the tuned `lm opencode` models are always kept. Naming a model still deletes it.
- Two speech models work together in `lm hear`: one for names, Hindi and which language it is, one for English words.
- New: `lm hear key` types what you say in any app, and "Frontdesk, ..." saves it as drafts there. `lm hear desk` does the same from a recording.
- csync, the watch and Switchboard can load the speech model through `lm net`, for as long as `hear.keep_warm` says.
- New: `lm see page` finds layout faults in a web page and `lm see video` finds stalls and jumps in a recording.
- Muse Glimmer 1.5 replaced Qwen 4 as the second model for `lm opencode` (`-m glimmer`).
- `lm download` no longer fails now and then on a busy Mac, or shows a finished download as interrupted.
- `lm gemini` attaches images named anywhere in a prompt, and `q` no longer fails on some questions about a file.

## 2026-12-17

- New: `lm eval`. It tests a local model on eight real coding jobs in the background, has Gemini grade them, and reports beside Qwen 4. It says how long it takes and how many calls it makes before it starts.
- In an `lm opencode` session, a call to GPT, Gemini or Claude now waits for your yes. The small local model needs none.
- Your safety hooks' questions now reach the screen in `lm opencode`. Until today opencode answered them itself, so something like a push to main would have gone ahead without asking.
- Closing one `lm opencode` session no longer stops the model another session is using.
- Qwen 4 was tested in 26 real sessions. It is a backup for small, clearly worded jobs whose result you check. The default code model stays.

## 2026-12-15

- New, on trial: `lm opencode -m qwen4` runs Qwen 4 with the thinking level and working rules that did best in tests. The code place is still qwen3.6 until the last tests are in.
- lm asks for memory room for models in Ollama's MLX format too. The memory guard could have stopped such a model in the middle of a task.
- New: the arena (`probe/arena/`), 79 jobs that say which model should hold which place in lm.
- Keys and commands that used to explain why they refused now act, after one yes. `lm download stop` deletes a finished model, `lm download clear` ends a running download, `lm rc stop` ends a server another tool started, and `lm hear again N --as voices` adds speaker labels when a run has none.
- An opencode session on a local model can ask GPT through the guard, and reads a page on when to hand work to a stronger model.
- Live notes keep one label a person. Over seven past calls, labels beyond one a person fell from 68 to 1, and correctly labelled speech rose from 86% to 90%. Earlier lines are corrected once a voice is known.
- Live notes show a sentence within 2 seconds even in a quick exchange. The first speaker's words used to wait, up to 12 seconds, until the second one stopped.
- `lm hear call` keeps about twice as much of a call over 20 minutes. It takes notes on each ten minutes first, then writes the digest from the notes and the transcript. This adds one to two minutes.
- `GET /v1/models` on `lm net` now says how long each model may be woken for, the free memory, and whether the asking device may manage models, so a phone can build its whole model screen from one call.
- `lm hear call` is fast again. Your `q.effort high` setting had been turning on thinking inside it, and a digest that takes seconds ran for over ten minutes.
- The calls lm makes for itself ignore your `q` settings. With `q.web` on, `lm propose` and the model fallback of `lm how` could have sent their text to a search site.
- `lm gpt` offers GPT 6.3 astra in place of 6.2. Sol stays at 6.2, because 6.3 sol is not offered on a ChatGPT login yet.
- `lm guard` no longer uses half a CPU core while an open model runs.
- New on `lm net`: `POST /v1/ask` streams a local model's answer to an approved device, waking the model first when that device may manage models. Hanging up stops it.
- New: `lm q --no-settings`, for scripts that need the built-in behaviour.

## 2026-12-14

- New: a dictation key. Hold it anywhere on the Mac and talk, and the words are typed where the cursor is. Choose it in `lm settings` or with `lm hear key press`. It is off until you choose one.
- `lm browse` finds a build by its name. `lm browse qwen3.6:35b-a3b-mtp-q4_K_M` used to find nothing, and so did a piece such as `mtp-q4`.
- `lm hear --source phone` keeps where a recording came from in the history.
- New: `lm guard`. Every open model lm starts now runs in a macOS sandbox whose only way out is a logging proxy with a blocklist. `lm guard` shows what it reached, wrote and started.
- `lm opencode` with no `-m` works again. It had been asking for the old code model, which was deleted on 12 December.
- `lm download stop` no longer deletes the part files of another Ollama download you had paused.
- `lm download stop` refuses a finished download, `clear` takes `--json`, and every refusal under `--json` is JSON.
- The loaded speech model answers while it reads a long recording, so the hourly check no longer starts a second one.
- `lm browse` says "size not read" when a site fails, instead of "no local build", and its undo line gives back the value you had.

## 2026-12-12

- Bare `lm` no longer takes about a second to draw when the clipboard does not answer. It now waits once, instead of counting short sleeps that macOS can stretch.
- `lm cache` lists the model files on disk with what uses each one, and `lm cache clear` removes the unused ones.
- `lm imagine -m qwen` now checks for the model its library loads, `Qwen/Qwen-Image-2512`.
- `lm research` runs on the project's Python when the system one is too old.
- `lm download` shows every model download with a progress bar, and starts, pauses, resumes, stops and clears them.
- `lm download --watch` is a live screen with keys to pause, resume and stop.
- `lm browse` searches the Ollama library and Hugging Face, shows sizes, downloads a build and gives it a job. You can add your own sources.
- The model server no longer counts itself idle while requests or downloads are running.
- `lm browse` shows each model's build sizes, uses, downloads and age, and filters by use, size, format, what you have and recency.
- `lm settings` edits every value in a box over the screen: a model list you can type in, the limits of a number, and where a model comes from before it is kept.
- `lm settings set` says where a model is, and asks before saving one that will not run.
- `lm download search` finds a build by part of its name, such as `mtp-q4`, and fetches the one you pick.
- `lm download --watch` shows how fast each download is arriving.
- New settings `hear.auto`, `hear.auto_from` and `hear.auto_until` keep the speech model loaded between two hours of the day.
- `lm hear --context` now works for plain transcription and live: the names were silently ignored before.
- `lm warm on hear` keeps the speech model loaded, so `lm hear` answers a short clip in about a quarter of a second instead of 2.3 s. `lm hear history` shows how long each run took.
- The built-in code model is now `qwen3.6:35b-a3b-mtp-q4_K_M`, which drafts ahead and writes code faster.
- With `q.diy` on, `q` no longer starts copies of itself without end.
- lm's own `q` calls (meetings, rag, review, fleet and others) no longer use web search or planning when your settings turn them on.

## 2026-12-09

- The Gemini lane calls Google's API directly, without `gemini-cli`.
- A server holding Ollama's port is named instead of causing a bare failure.
- `lm rc` leaves remote servers it did not start alone.

## 2026-12-08

- `lm hear meeting` turns a recorded call into names, topic notes and answers whose quotes are checked.

## 2026-12-07

- Every setting can be changed with `lm settings`, or in a form with `-i`.
- `lm opencode` runs under the owner's rules and safety hooks, and can serve approved devices.
- `lm rc` starts and stops the Claude Code and Codex remote servers, and `lm propose` drafts a proposal.
- One help layout and one model naming scheme across every tool.

## 2026-12-06

- Added `lm agent`, a read-only agent with limits and a check, `lm research` with checked citations, and `lm gpt`.
- `lm net` lets a marked device read, wake and release models.

## 2026-12-03

- The Gemini lane moved to the Gemini 4 models.

## 2026-12-01

- The image kit checks each picture against its request, with workspaces, recipes and a hand check.
- Added HiDream as an optional slow model. Qwen-Image was deleted after it never finished a render.
