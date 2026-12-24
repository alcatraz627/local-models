---
reader: an agent or the owner picking this project up cold
---

# local-models: state

A toolkit of local language, vision, image and speech models on one Apple Silicon Mac (64 GB). It runs beside cloud agents and covers what they do poorly or should not see.

This file says what is true now. Check it against the live commands before relying on it:

```bash
lm status              # server, loaded models, disk
lm models              # tiers and what is installed
bash scripts/verify.sh # the smoke suite
```

History is in `docs/LEDGER.md`. The full command menu is in `docs/CAPABILITIES.md`. Every other doc is listed in `docs/README.md`.

## What works

| Area | Command | State |
|---|---|---|
| Quick answers | `lm ask`, `q` | in use |
| Shell commands | `lm cmd` | in use, checked against the tool's own help |
| Reading images | `lm read`, `see` | in use |
| Comparing images | `lm diff`, `see diff` | in use |
| Reading documents | `lm doc` | in use |
| Speech | `lm hear`, `lm hear live`, `lm hear key`, `lm hear desk` | dictation (zdictator) and Frontdesk by voice used by the owner. The app's windows, Settings and keys were tried on the real screen by an agent on 22 and 23 December; a dictated list reached a live Claude session as separate lines, unsent, and text selected in Ghostty was quoted |
| Image generation | `lm imagine` | works on FLUX.2 klein, 10-20 s; see "Image generation now" |
| Image kit to share | `imagine-kit/` | a standalone app and command for making and reworking images, which checks each picture against its request; tested on this Mac only |
| Sharing models between devices | `lm net` | approved devices can use this machine's vision and image models, and see what is loaded and whether the Claude Code and Codex servers run; listens on this machine and Tailscale only; tested on this Mac only |
| Coding agent | `lm opencode`, `lm agent` | `lm opencode` works on the local tiers and on cloud models such as neon; `lm agent` is the read-only version with limits and a check; guide in `docs/opencode.md` |
| Testing a coding model | `lm eval` | runs a fixed set of eight real jobs on a local model in the background, has Gemini grade them, and reports beside Qwen 4; guide in `probe/steady/STANDARD.md` |
| gcc inside opencode | `lm opencode` | Sessions read the gcc and obey its safety hooks; see the section of that name below |
| Code review | `lm review` | in use |
| Batch runs | `lm fleet` | in use |
| Large context | `lm gemini` | in use, leaves the Mac |
| Retrieval | `lm rag` | built, optional |
| Model files | `lm cache` | lists what is on disk and what uses it; `clear` removes the unused ones |
| Model downloads | `lm download` | progress bars and a live screen; starts, pauses, resumes, stops, discards unfinished data |
| Watching open models | `lm guard` | every open model's connections, files and programs are logged, and listed hosts are blocked; guide in `docs/guard.md` |
| Finding models | `lm browse` | searches the Ollama library and Hugging Face, downloads a build and sets it as a tier |

`lm help <name>` explains any of them. `lm examples` shows worked commands.

Only `lm`, `q`, `see`, `warm` and `review` are on PATH. Newer tools are reached through `lm`.

### gcc inside opencode

A session started with `lm opencode` works under the owner's gcc, whichever model runs it.

- It reads the gcc pack as instructions: the always-on rules and a translation sheet for Claude-only tools.
- The owner's safety hooks check each shell, edit, write and read call before it runs, inside the server, so `run --auto` cannot skip them. The plugin is `share/opencode/lm-gate`.
- A call to GPT, Gemini or Claude from inside a session waits for the owner's yes. Until 2026-12-17 no prompt from the gate reached the screen, because opencode's own agents allow everything. Now each one does.
- `--check CMD` runs a command after each turn. A failure goes back to the model, up to 3 rounds.
- `--ipc` gives the session its own claude-ipc name for messaging other sessions.
- `lm opencode serve` keeps a server up for a lease. Approved manager devices reach it through `lm net`.

Stop hooks do not run there: they belong to Claude Code sessions.

## How it runs

- **Server.** Ollama, started by a LaunchAgent, on `127.0.0.1:11434`.
  - Ollama.app must not run. It starts its own server at login, without lm's policy.
  - When it holds the port, `bin/lm-serve` stops and names it, and verify.sh shows that line.
- **Nothing stays loaded.** A model loads for a request and unloads after it. `warm on` holds one for a set time.
- **Vision and speech run outside Ollama**, on MLX, from the repo's `.venv`.
- **Memory.** zrecover stops any process that grows too large. `lm imagine` and `lm hear` ask it for a grant for one run. Every command that loads the big or code model does the same through `lib/mem-room`, because both are over zrecover's 20 GB limit for a model server.
- **Open models run inside `lm guard`.** A macOS sandbox leaves them one way to the internet, through a proxy that checks a blocklist and logs. See `docs/guard.md`.
- **Every run is logged.** The history files under `logs/` and `outputs/` are what other tools read.

| Seat | Model | Size |
|---|---|---|
| small | `gemma4-e4b-warm` | 6 GB |
| big | `gemma4:26b` | 17 GB |
| code | `qwen3.6:35b-a3b-mtp-q4_K_M` | 23 GB |
| sweep | `granite4:tiny-h` | 4 GB |
| vision | Qwen3-VL-8B, 4-bit | 6 GB |
| vision fallback | `minicpm-v4.6` | 1.6 GB |
| speech, words | Qwen3-ASR 0.6B with Cohere Transcribe 2 nano for English | 2.5 GB |
| speech, speakers | VibeVoice-ASR, 4-bit | 5.7 GB |
| image | FLUX.2 klein (Qwen-Image was deleted) | 15 GB |
| image kit | FLUX.2 klein 4B (default) | 16 GB |
| image kit, optional | HiDream-O1 Dev, MLX bf16 | 17 GB |
| image kit, hand check | SAM 3, MLX | 3.4 GB |

`config.sh` is the one place a seat's default is written, and `lib/settings.toml` repeats it for the settings screen, checked equal by `settings-contract.py`. The speech models are in `lib/hear.py`. The image kit keeps its own list in `imagine-kit/kit.py`.

## Disk

99 GB of models are on disk on 2026-12-12 by `du`: 50 GB in Ollama and 49 GB in the Hugging Face cache, including HiDream (17 GB) and SAM 3 (3.4 GB). `lm cache` lists each one and clears the unused ones. The target is under 150 GB and the hard stop is 200 GB, or 250 GB while a model trial runs, as long as the trial ends by deleting its losers. The rule is in `CLAUDE.md`.

## Open work

| Item | Next step |
|---|---|
| Both sides of a call | BlackHole is installed and macOS lists it. Next: record a real call through it. |
| Planned with the owner: the second laptop | A Windows laptop to run or borrow models. Script, key and handoff are in `~/Code/laptop-lab`. Wait for the owner to bring it up. |
| Coding model tests | The owner tries `lm opencode` until about the end of December, then another round of improvements. What to do first: "To improve" in `probe/steady/STANDARD.md`. DeepSeek V4.1 Flash waits there as a cloud candidate. |
| Model trial | Done: Muse Glimmer 1.5 replaced Qwen 4, which is deleted. On the eight standard jobs it got 4 right and the code model 1 (`docs/model-notes.md`). Glimmer is the owner's default for `lm opencode` since 2026-12-24; `lm settings reset opencode.model` goes back. |
| Speech through the watch | A second recording run waits for csync to return to the phone. The owner's answers: `~/.claude/assets/decision-pages/lm-hear-watch/answer-20261222.txt` |
| The phone's Models page | The Mac's half is live since 2026-12-24: every model, what it can do, what is loading, recent runs, downloads, settings, and pictures and tools in a question (`docs/CAPABILITIES.md`, section 8). csync builds the page. |
| Speech input on the phone | In csync since 5.17 (2026-12-24): a voice keyboard that listens when it opens, with lists and corrections. The Mac's half is live and measured (`docs/11-speech-lane.md`, "A phone talking to this Mac"); beside Gboard, 6 of 196 words wrong against 165. The Mac keeps every dictation with its sound (`lm hear phone`), and a phone can read its own back. Next: the voice panel and the Dictate button (csync 5.18), then every recording kept and drawn on the phone. Not tried yet: 5.17 on the owner's phone, and dictation on mobile data. |
| Speech on the owner's voice | Six models compared, the last four on 2026-12-24; today's pair stays (`docs/11-speech-lane.md`). Next: score `lm hear intent`. |
| Speech end state | Steps 1 to 3 done; the rest waits on the owner. See "Speech end state". |
| Model refresh | Follow `docs/model-refresh-guide.md` monthly. |
| lm brittleness work | Built and passing their acceptance lines: model access, `lm gpt`, shared flags, `lm research`, the `lm agent` harness, and phone access slice 1 (status, wake and release in `lm net`). An adversarial review then found defects in all of them; the fixes are listed in `.claude/output/20261206-2215-adversarial-review/`, and GPT (Sol) re-checked them on 2026-12-24: 14 of 24 held, and the leaks and losses it found are fixed. Left on purpose: `lm agent` can unload a model someone renewed for a shorter time, an offline typo of a cloud name is taken as a local model, `lm find` does not search agent answers, and the Codex server check matches by command line. Still open on the phone side: slices 2 to 6 of `phone-plan.md` (the Pi routes, the phone's Models page, the streaming chat call, starting and stopping the Claude Code and Codex servers, and holding off sleep). `lm net` status already reports whether those two servers run. Status against the acceptance lines: `.claude/output/20261206-1441-lm-brittleness-plan/status.md`. Which tool to pick: `docs/routing.md`. |
| lm and the z- tool standard | Two of six steps done, in the zcmd repo. See "lm and the z- tool standard". |
| Image kit on a small Mac | `imagine-kit/` has not been run on a 16 GB Mac. Try it on one before sharing widely. |
| Image generation quality | Five failure kinds open; hands now have a digit check. See "Image generation now". |
| Image kit page | Deferred by the owner; five audit problems left open. See "Image generation now". |
| Image kit and opencode on Linux and Windows | Neither runs there yet. See "Cross-platform and shared use" below. |
| lm net between two real machines | Not yet tried. See "Cross-platform and shared use" below. |
| Server context size | Every model loads with a 262k context. A 64k default would save the code model 4.6 GB. Not changed, because it would cut off longer requests. |
| Pi and phone peer | Waiting on the csync agent and a Pi power fault. |
| Codex setup | Two acceptance checks remain. Codex is out of quota. |

Parked by the owner on 2026-12-01, to pick up later:

| Item | Next step |
|---|---|
| Vision plan, hands | Decided 2026-12-24: SAM 3 counts digits in the image test and may fail a hand, never pass one (`docs/12-imagegen-eval.md`, "SAM 3 counts digits"). The other chat models were not measured on hands, because the counter reads all 24 right |
| Vision plan, style | Decided 2026-12-24: a person judges style. With all pictures named by the owner, the vision model still calls the anime one a render (`docs/12-imagegen-eval.md`) |
| Vision plan, parity | Done 2026-12-24: all 52 cases rerun on Qwen3-VL-8B, 237 answers compared, none worse after two fixes in `see` |
| Speech models | Granite Speech 5.0 and Nemotron were tried and lost. Left: Nemotron 3 Diarization for who spoke, and a source of Hindi with known words |
| Document reading | GLM-OCR and LightOnOCR-3 were tried and lost to Apple Vision with table rows put back (`docs/model-notes.md`). Left: Qwen3.5-Omni, scanned PDFs in `lm doc`, and on-demand tool use across `lm` |
| Small vision model | LFM2.5-VL-3B was tried and lost to Qwen3-VL-8B, 54 to 64 of 70 (`docs/model-notes.md`) |
| Eval suite | Review and update both suites end to end |
| Granola-like app on `lm hear` | A fable planning session next. Direction: `docs/hear-app-direction.md` |

The long form of each older item is in `docs/LEDGER.md` under "Open items".

### Speech end state

The requirements and the order of work are in `docs/11-speech-lane.md` under "The end state". The goal record is listed under Sources.

Steps 1 to 3 are done: past runs, voices, and the two screens. The rest waits on the owner's three gates.

### lm and the z- tool standard

Six steps are recommended in `docs/reviews/20261120-lm-and-the-z-tool-standard.md`.

The two in the zcmd repo were done on 2026-11-23: the help-page sync leaves a linked page alone, and the `see`, `lm` and `review` manifest rows are right. They are uncommitted in that repo.

### Image generation now

`lm imagine` uses FLUX.2 klein by default. Qwen-Image is gone, measured and then deleted as the owner asked:

- It finished 0 of 4 renders over two days. Each gave up after 30 minutes.
- Klein draws the same tasks in 10 to 20 seconds.
- `-m qwen` still names it. Asking for it prints the download command.

Quoted words in a prompt are read back with Apple Vision. A missing phrase is drawn again with a new seed, up to three tries, and the result says what was found.

The image eval in `probe/imagegen/` measures all of this; round 1 is in `docs/12-imagegen-eval.md`. Still open:

- small text, or a second line under a headline
- counts above three
- "no X" requests
- hands, though the kit now counts their digits (see "The kit as a suite")
- a rework of a large photo coming back smaller
- the style asked for in a loose start

Some renders wait for a person's verdict, recorded with `run.py verdict ... --by owner`. These are the style and people tasks, and every task that adds or combines objects. No measurement here can tell a teapot from a blue shape, so a person decides those.

Four review rounds hardened the edit checks. Every fake the reviews built is now a selftest picture that must not pass.

- A recolour must follow the object's shape, keep its light and its detail in place, and change the whole object.
- A night must be lit in several places, and the picture must not move.
- A removal must match the colour and grain around it, and show no outline.

### Vision suite now

The vision suite in `probe/vision/` asks `see` about generated images whose answers are known, and scores the replies.

The report now says whether two models really differ. Only one difference is real today: Qwen3-VL-8B is better than minicpm-v4.6. The five strongest models are tied with each other.

What the newer cases found:

- No model tested can tell when a word runs over a divider line, and most cannot see a button that sits off centre.
- Plain `see --ocr` misses very small text, faint grey text and the numbers on red notification badges.
- Plain `see` used to print the text it read before its answer. That text now goes to stderr, so the first line of plain output is the answer.

Ten cases check that their own image matches their answer key. The other 42 do not yet.

The photo tier holds real generated renders that a person must label. The owner labelled 14 of 18 on 2026-12-01, and Qwen3-VL-8B reads 8 of those 14 right. The labels cannot rank models yet:

- A constant answer of 4 scores 8 of 12 on the hands, because most drawn hands have four digits.
- The two labelled style pictures are both watercolour, so a constant answer scores both.
- Two labelled pairs are the same picture from two runs, so they count twice.

The 4 waiting are style pictures. The owner called the anime one AI slop without naming a style, and ruled that the photograph one would not pass for a real photograph, without naming what it reads as.

The newer cases ask:

- what a term means on a dark dashboard, or that it is not there
- which label is cut off, which word crosses a divider, which button is off centre
- whether a status menu asks anything of the reader, and whether the system is healthy

The image-eval edits that add or combine objects are judged by a person. The case names for all of these are under Sources.

The owner deferred the studio. Its problems are structural, and nine audit-and-fix rounds could not reach them, so no more audit rounds go into it:

- where actions sit
- the confirm flow
- the loading state
- the visual direction

A rebuild starts from the brief in `.claude/output/20261130-1535-studio-rebuild-brief/brief.md` when the owner picks it up.

Before the deferral, a UI audit of the kit page on 2026-11-29 found 25 problems, and 20 are fixed or partly fixed. Still open:

- the phone layout, where the image sits below the first screen
- undo after a delete
- the download flow
- the mixed labels in the source view
- the page forgetting the open image on reload

### The kit as a suite you work with (2026-12-01)

The owner asked for a suite to work with rather than an image model to hammer, one that can be handed to someone else with their own keys. The plan is `.claude/output/20261201-1436-kit-suite-plan/plan.md`. Built and pushed on 2026-12-01:

- Every picture is checked when it is drawn: counts, words (Mac), positions, recolours, removals and night edits, read from the request with no model. `CHECKS.md` says what each check sees and misses.
- `fix N` draws a failed picture again, and `--tries` stops at the first pass.
- Recipes: six requests known to work, each with its own checks. `recipe save` keeps your own.
- `judge N good|bad "why"` records a person's verdict, and lists passes judged bad, which is what the checks miss.
- Workspaces keep separate collections, with no accounts. Built-in examples cannot be deleted.
- `doctor` runs each check on its example, so a second person sees what works on their computer.

- Off a Mac, words are read by Tesseract, which can pass a picture but never fails one. On 29 real renders it read the words on 11 of the 21 that Apple's reader passed, and passed none that Apple's reader failed.
- HiDream-O1 Dev is an optional slow model (`./install.sh --hidream`, 17 GB): about 100 s an image, better than klein at counts, words and hands. Trial: `docs/model-runs/20261201-hidream-o1-dev-imagegen-trial.md`.
- A hand check counts digits with SAM 3 (`./install.sh --sam3`), reported as a vision model's read. It matched all 12 owner-labelled hands.

Not done: faces (no check exists), how a hand looks beyond its digit count, and the page, which shows none of this yet because it is deferred.

### Cross-platform and shared use

The owner wants the image kit and `lm opencode` usable on Linux and Windows, and wants weaker machines to borrow a stronger one. How to set the kit up on each kind of computer is in `imagine-kit/README.md`.

Done so far:

- The kit's image engine sits behind a seam, so a second engine can be added beside the Mac one.
- The kit asks the machine what it can run, with no Mac-only tool.
- `lm net` lets a machine offer its vision and image models to devices its owner approves once. Every request is logged.
- The kit has a "Runs on" choice and can draw on a machine that runs `lm net serve`.

- The kit has a second engine for Linux with an NVIDIA card. `install.sh` sets it up, and a from-scratch install drew an image on a test VM.

What the Linux engine does on a 16 GB graphics card:

| Job | Time | How it is loaded |
|---|---|---|
| New image | about 93 s | 4-bit model |
| Rework of one image | about 150 s | 4-bit model, source shrunk to 768 |
| Combine of two images | about 120 s | 4-bit model, sources shrunk to 512 |

The same jobs take 11, 19 and 30 s on the M5 Pro. At full precision a rework did not fit on that card at any source size.

- The studio page was rebuilt around threads. It has a queue, several tries at once, a library of earlier uploads, and a way to mark an area so a change stays inside it.
- `lm studio` opens the studio, and `lm models` lists the image models.
- Two cloud image models can be chosen, from Google and from OpenAI. Each needs that company's key, and the page says the request is sent there.

What has run for real and what has not:

| Part | Run for real |
|---|---|
| Marked-area change on the M5 Pro | yes, 18 s, and nothing outside the area changed |
| Queue of three requests through the page's own calls | yes |
| Google's image model | yes, a rework in 6 s |
| OpenAI's image model | yes on 2026-11-23, through the command line: a new image in 31 s, a rework in 18 s. Not yet through the page |

Still to do:

- A run on a real Windows machine. The WSL steps are written in `imagine-kit/README.md` and are untested.
- OpenAI's image model through the page's key box. On 2026-11-29 the box saved the key, the picker showed it ready, and OpenAI's refusal reached the page in plain words, but no image was made: the key in the Keychain service `openai-api` now gets 401 `invalid_api_key` even on the free model list. It needs a new key; keep test use small (owner, 2026-11-23).
- A model's reading of a change, through `lm see`. Today the Check button only measures.
- A run on a card with 20 GB or more, where the kit loads the full model. That path is written and has not run.

The model download on Linux was run on 2026-11-23: `imagine download klein` into an empty cache, then a new image from it in 94 s and a rework in 153 s.

To try `lm net` between two real machines:

1. Start Tailscale on both.
2. Run `lm net serve` on the M5 Pro.
3. Name the M5 Air with `lm net approve NAME`, so it is let in on first contact.

`lm net serve` listens on this machine and on its Tailscale address, never on the home network; `--bind ADDR` listens on one address you name instead. If Tailscale is down when it starts, it listens on this machine only, says so, and looks again every 30 seconds until it can listen on Tailscale too. It runs as a background service named `lm-net`, started by `scripts/gcc-lm-net`. Switch it off and on in Switchboard or with `gcc-schedule disable lm-net`. The M5 Air is named ahead of time, so it is let in on first contact. claude-see still runs beside it, unchanged.

There is no Linux test machine any more. The owner had the test VM `lm-linux-probe-2` deleted on 2026-11-23, after the last Linux checks ran on it. A new Linux check needs a new VM with an NVIDIA card of 16 GB or more.

## Known failures in the smoke suite

None on 2026-12-01: 55 checks passed, 0 failed. Two long-standing failures were closed on 2026-11-23.

| Check | What was wrong | Fix |
|---|---|---|
| guard-model-tier block path | The check expected fable seats to be blocked, and the owner allows them by default. | The check now follows the owner's switch. |
| `logs/gem-history.jsonl` corrupt | `jq >> file` writes a long row in 4 KB pieces, so two parallel `lm gemini` calls cut each other's row. | `jsonl_append` in `bin/_lib.sh` writes a row in one piece; `probe/fixtures/history-append.sh` checks it. The two damaged rows were untangled. |

Since 2026-11-29 every history writer (`see`, `imagine`, `fleet`, `lm opencode`) goes through `jsonl_append`, and the same check fails if a plain `>> history file` comes back.

## Lessons that still hold

- For a small local model, the prompt matters more than which model it is.
- Turn thinking off with the API flag. A prompt that says "no thinking" is ignored.
- A re-quantized model needs its gate run again.
- Trust a passing check. Never trust a spec sheet or a model's confidence.
- Hold a big model with a timed lease. A pin gets forgotten.
- A retry needs the evidence and the exact change wanted. Repeating the spec does not converge.
- Write pipelines in bash. zsh `echo` expands `\n` inside JSON.
- Replay the reporter's real workload before closing a bug. A synthetic repro can pass while the real one fails.
- Pick the evidence by surface: the accessibility tree for native apps, `see --ui` for pixels, `see --ocr` for exact text.
- Local vision checks facts well and judges looks badly.
- Speech models need more memory the longer the audio is. Read long audio in windows.

## Where things are

| Path | Holds |
|---|---|
| `bin/` | the commands |
| `lib/` | the machinery behind them |
| `lib/verbs.toml` | the one list every help screen is generated from |
| `intents/` | prompts as data, one file per job |
| `probe/` | checks with known answers |
| `scripts/verify.sh` | the smoke suite |
| `docs/` | every doc, indexed in `docs/README.md` |
| `dictation/` | the dictation app, spoken commands, Frontdesk and forms by voice |
| `imagine-kit/` | the standalone image kit, which uses nothing else in this repo |
| `logs/`, `outputs/` | run histories and artifacts |

## Sources

| Fact | From |
|---|---|
| Disk figure | `du -sh ~/.ollama/models ~/.cache/huggingface` |
| Seats and models | `config.sh`, `lib/hear.py` |
| Speech results | `docs/11-speech-lane.md` |
| Vision and text comparison | `docs/reviews/20261022-model-comparison.md` |
| Smoke suite result | `bash scripts/verify.sh` |
| Linux engine times | runs on the test VM on 2026-11-20 and 2026-11-23, before it was deleted; its 16 GB card was an NVIDIA T4, and the 24 GB one an L4 |
| Cold-by-default ruling | owner |
| Scoped-under-lm ruling | owner |
| Qwen-Image deleted, studio deferred, `see` first line fixed | owner rulings and commits of 2026-12-01; klein default since 2026-11-29 |
| Speech end state goal | `9a93c78fcd48` |
| Newer vision cases | term lookup K04, K05; UI defects U08, U09, U10; status menu U11, U12 |
| Image edits a person judges | R2, R3, R4, M1, M2 |

Reviewed 2026-12-01.
