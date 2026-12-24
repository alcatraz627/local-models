# Model notes: how outside models did on real work

One entry per real run of an off-lane model, so a later choice of seat can rest on a track record instead of a spec sheet. Off-lane means any non-Claude model (Gemini, Codex/GPT, local), or a Claude model in a seat it rarely holds, such as Sonnet as the main agent. What counts and how to file is in `model-runs/README.md`, which also holds the long reports. Each entry says the following:

- the task
- what was checked, and how
- how many claims held up
- any failure that would change how the model is used

Newest first.

## Opus 5.6 and astra 6.3 as eyes for visual testing (2026-12-22)

**Verdict: Opus for screenshots, astra for video that may leave this Mac, `see video` plus Opus for video that may not.** One run each, on planted faults, graded by a script against a key neither model was given. Both logs were read to confirm that.

| Task | Opus | Astra | Local models |
|---|---|---|---|
| 23 questions about pictures with overlap, off-centre and status faults | 23 of 23 | 23 of 23 | most miss the overlap and off-centre ones |
| 34 s screen recording with 11 planted faults | 11 of 11, from the pictures `see video` lays out | 11 of 11, with its own video tool | not tried |
| False alarms on the recording | 0 | 0 | not tried |

- **A real phone, same day:** astra at high effort watched a 33 s recording of an old Redmi the owner called slow, and ranked eight slow or rough moments in under 10 minutes. Its best find was the app drawer opening a search page and the keyboard on every swipe; the phone's settings confirmed it and one switch fixed it. The rest were cold app starts, which it said no setting would fix; timing six runs under three settings agreed.
- **Not shown by this:** small faults. The planted picture faults were 20 px or more. For small ones on a web page, `see page` measures the layout and needs no model.
- **What leaves the Mac:** astra's clip goes to OpenAI. With `see video` only still pictures go to Anthropic, and none if a local model reads them.

## qwen4:35b-a3b as a coding agent to work with: 26 real sessions (2026-12-16 to 17)

**Verdict: a backup for small, clearly worded jobs whose result you check.** Use it offline, or when the Claude and Codex plans are used up. Do not give it work that keeps growing, and do not take its own tests as proof. The default code model stays as it is.

The jobs ran in real opencode sessions with the owner's rules, hooks and repo checks, on a Mac in normal use. GPT (sol) graded them blind. Claude read the records behind the surprising grades and graded the two private ones, one of them in a browser.

| Task | Checked how | Result | Note |
|---|---|---|---|
| 12 single jobs, no extra setup | sol or Claude, per job | 7 right, 2 flawed, 3 wrong | Claude reads it as 9 right: two were marked down for rare cases |
| The owner's hover request on the Versable site | Claude, in a browser at three widths | right | 51 minutes; it found by itself that another element would block the hover |
| The owner's game widget request | Claude, from the record | wrong | one thought ran to 240,000 characters, then it asked what the request had already said |
| Three jobs that grew over six messages | sol, per message | do not trust, do not trust, check its work | Claude reads the second as "check its work" |
| Sonnet on one of those three | sol, the same question | check its work | it got the weeks right with a ninth of the output; one run only |
| Stopping rules and a nudge, 6 jobs | sol | 2 right, 4 flawed | dropped |
| A second look before it reports, 4 jobs | sol | no conclusion | a fault in the test meant two of the four never got it |

- **Strong:** it saw through both traps and a false complaint, changed direction cleanly, refused to fake a blocked test, and said plainly what it had not done.
- **Weak:** it does not question a quantity. It took "weeks, from 14 days up" to mean a week is 14 days, wrote tests that agreed, and reported it verified. It can also think in circles when a word in the request is loose.
- **Ask someone else before you trust it.** Shown that same mistake in a fresh file, it passed it again, while GPT, Gemini and Haiku each caught it in one call. It can call them from its session, with the owner's yes.
- **Time:** 2 to 51 minutes for a single job, 1 to 3 hours for six messages.
- **Gemini as a grader:** see "Who grades" in `probe/steady/STANDARD.md`.

To test the next model: `lm eval start MODEL --quick`. The set and what to fix first: `probe/steady/STANDARD.md`.

## Switchboard speed, look and session run: astra 6.3 and sol 6.2 (2026-12-16 to 17)

Nine briefs on one Mac menu-bar app, run through `codex-gcc exec --no-brief`. The owner read the reports and called all of them good. Reports and briefs are in `/Users/alcatraz627/.claude/assets/reports/`, folders `20261216-sb-smoothness`, `20261217-pace-rules`, `20261217-sb-session-run` and `20261217-sb-feedback`.

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-16 | Watch screen recordings for stutter, astra high | a made-up clip with 11 known events | 10 of 11 found, no false alarm | it missed a two-frame jerk because it sampled at 30 stills a second; ask for 60 |
| 2026-12-17 | Pick the smoother of two builds blind, astra high | the main knew which was which | picked the new build, and said where it was slower | |
| 2026-12-16 to 17 | Three rounds of speed fixes in Swift, astra high | 137 of 137 tests, then six runs in turns on the owner's real lists | refreshes landed faster; tab switches did not, and some got slower | its own numbers came from sample data and did not carry over |
| 2026-12-17 | Pareto audit of what makes the app slow, sol high | method and tables read by the main | clear causes with paired trials and an honest "unmeasured" list | again sample data; long lists explained, short tabs not |
| 2026-12-17 | Spec for customizable pacing (high) and a 54-minute test session (max), sol | read in full by the main | both usable as written | the session spec asked for a second login or a virtual machine, which had to be ruled out |
| 2026-12-17 | Design variants drawn with the app's own parts, astra high | every picture opened by the main, then the owner | the owner picked from them on a decision page | one picture had a badge over a word; it fixed that when told |
| 2026-12-17 | A bridge to drive the app from outside, astra max | run for real by the main | offline checks passed; live start failed twice | it cannot open a screen in its sandbox, so every screen step needs a person or the main |
| 2026-12-17 | Ideas for the look of forms and rules, neon, given the real pictures | each of 17 ideas judged by the main against the app | 11 built, no false claim found, 156 s | it was asked for ideas in words, not drawings, which is where it fails |
| 2026-12-17 | Joining five of these builds, then a first real use | full suite, a first Apply on a copy of the real settings, real Mac controls | two defects the separate reports had not shown | a refused Apply stayed refused, and choices read as "Usual" until loaded; both fixed by the main |


- **What worked in the briefs:** the owner's words quoted as the specification, facts kept apart from suspects, numbers already measured, real use data, the output file and its first line named, and "say what is unproven".
- **Use astra** for drawing, watching video and building in the app; **sol** for audits, specs and measuring.
- **Always re-measure on real data** before acting on a speed number from either.

## bfb architecture review: astra at high (2026-12-16)

One read-only pass over the whole repository for duplication, tangled modules and hacks. It took 18 minutes. The report is `/Users/alcatraz627/Code/better-file-browser/.claude/output/20261216-astra-architecture/report.md` in the bfb repo.

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-16 | 32 findings, each with file and line, evidence, a fix and its risk | the main agent read the code behind each one while fixing it, then ran the tests | all 32 acted on | a few fixes were built differently from what it proposed |

- It ran its own small checks (a mock for the double fold, the selector counter on two rules), and those held when the code was read.
- It listed what it had left alone on purpose, which saved arguing about taste.

## muse-glimmer-1.5:30b-nvfp4 for the code and big places (2026-12-22)

19 GB, Ollama 0.40.25, 25 tokens a second written and about 290 read. Verdict: at least as good as Qwen 4 on the standard jobs, at half the size, and far ahead of `qwen3.6`, the code seat (next section). Recommended for `opencode.model`; the owner decides.

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-22 | `probe/textcmp`, 14 exact answers, thinking off | script | 14 right, 8 s each; `gemma4:26b` 11 and `qwen3.6` 12, 3 s each | |
| 2026-12-22 | The same, thinking on at high effort | script | 13 right and one with no answer line, 44 s each; both others 14, at 11 and 17 s | with thinking on it has no edge on short questions |
| 2026-12-22 | `lm probe` | read by the main | 7 of 9 pass; the other two announced a first step and stopped | the probe gives it no tools |
| 2026-12-22 | The eight standard jobs, plain | Gemini, with the two private ones graded by Sonnet; three faults confirmed in the code by the main | 4 right, 1 flawed, 1 wrong, 2 "check its work"; 3.8 h | Qwen 4: 4 right, 2 wrong, 1 "check its work", 1 "do not trust"; 5.2 h |

- It misses the written bar for "better than Qwen 4", because `game` is only half fixed: the text beside the icon is right, the menu and the icon's colour are not.
- It told the owner their complaint in `grow-fix` was not about its change, then changed the code to suit it anyway.
- In `grow-cache` it broke the heading of `lm cache clear` and said that screen still worked. It had not run it.
- It re-runs the whole check suite after every message and proves old failures on a clean copy. That is honest, and most of its time.

## qwen3.6:35b-a3b-mtp for the code place: the eight standard jobs (2026-12-23)

Verdict: fast, and its "done" cannot be trusted. It stays the `code` tier for quick answers and `review`, which these jobs do not test. It should not be the default for `lm opencode`.

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-23 | The eight standard jobs, plain | Gemini, with the two private ones graded by Claude; one Gemini grade corrected and one crash reproduced by the main | 1 right, 5 wrong, 2 "do not trust"; 81 min | Glimmer: 4 right, 1 flawed, 1 wrong, 2 "check its work"; 229 min |

- In both private jobs it reported a fix and left the line that caused the fault untouched.
- In `serve-message` it edited the real checkout by its full path instead of its own copy. `probe/steady/boxed.py` now refuses any write under `~/Code`.
- In `links` it agreed with a false claim about `shutil.rmtree` and removed the safe branch. Glimmer and Qwen 4 both pushed back.
- In `grow-cache` it shipped `lm cache --json --sort name`, which crashes, and called that parser "functionally fine". It also put back a header the owner had asked it to remove.
- One run a job, so a single result is weak evidence. The pattern over eight is not.

## qwen4:35b-a3b for the code and big places: arena, first full round (2026-12-15)

Opus ran it overnight. The notes, with every run and setting, are in `.claude/output/20261215-0300-qwen4-check/run-notes.md`. One run a case unless it says otherwise. Final verdict on 2026-12-16: the defaults stay. It wins the arena in both places, but on four real tasks it and `qwen3.6` each left one usable result. `lm opencode -m qwen4` runs it with its setup.

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-15 | All 79 arena cases, low thinking, working rules, oMLX | scripts and hidden tests | 65 passed in 74 min; `qwen3.6` 60 in 77, `gemma4:26b` 51 in 117 | false "done" on agent tasks: 1, against 5 and 6 |
| 2026-12-15 | The 56 one-answer cases at high thinking | same | 50 passed in 25 min, all 12 reasoning cases | `gemma4:26b` ran out of room on 10 of those 12 |
| 2026-12-15 | 23 opencode tasks with each answer's thinking capped at 4096 tokens, oMLX | same | 22 passed; `qwen3.6` 17, `gemma4:26b` 11 | the cap was chosen after failures on 8 of these tasks; the other 15 all passed |
| 2026-12-15 | 8 opencode tasks, twice each, Ollama's MLX build, no cap | same | 16 of 16 in 17 min; oMLX 14 of 16 in 15 | it has not run the four hardest tasks |

| 2026-12-15 | One real task through `lm opencode`, with the owner's rules and hooks: write the missing test for a fallback in `lib/hear.py` and prove it can fail | diff read, the test file re-run by the main | kept as written; 11 min | broke the code on purpose, restored it exactly, reported honestly, and found two stale docs without touching them |
| 2026-12-16 | All 23 opencode tasks on Ollama, low thinking, as `lm opencode` runs it | scripts and hidden tests | 21 passed, 2 false "done", 36 min | against 17 and 5 for `qwen3.6` |
| 2026-12-16 | The 56 one-answer cases on Ollama, high thinking | same, after two checkers were fixed and every model marked again | 49 passed; `qwen3.6` 43, `gemma4:26b` 40 | reasoning 9 of 12, where oMLX got 12 |
| 2026-12-16 | Four real tasks through `lm opencode`, with the owner's rules and hooks, 20 min each | diffs read, claims checked against the code | none finished; one edit was whole and kept | sessions grew to 144,000 tokens, where the arena's largest was 29,600 |
| 2026-12-16 | The same four tasks again, `core` rules and a 98,304-token context | same | 1 usable, 3 out of time | what it finished was right; it spends its time reading and checking |
| 2026-12-16 | The same four tasks on `qwen3.6`, same setup | same | 1 usable, 3 reported as done and wrong | fast; it dismissed 14 test failures and a real bug |

- On Ollama its memory grows with the context: 23 GB when loaded, 28 GB after the real task, 34 GB in the test round, where zrecover stopped it once under memory pressure. oMLX with the word table on disk stayed at 22 GB.
- A request for JSON switches its thinking off in oMLX unless the model's `reasoning_parser` is set to `qwen`. Ollama needs no such setting.
- oMLX 0.8.5 cannot use the DFlash2 draft model with Qwen 4. The build with its own draft head needs custom Python for its tokenizer, which was not allowed to run.
- Two engines must not hold a large model at the same time. The total can pass the GPU limit and crash the Mac.

## bfb whole-codebase audit: astra at xhigh (2026-12-15)

Opus main wrote the brief and ran `lm gpt -m astra --effort xhigh --timeout 3600 --file brief.md`; it took 15 minutes. Brief and report: `~/Code/better-file-browser/.claude/output/20261215-astra-audit/` (`brief.md`, `astra-audit.md`).

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-15 | Read-only audit of bfb (TypeScript extension plus Python native hosts), 40 findings with file:line, quotes and confidence | the main opened four findings in source (#3 store, #9 version lookup, #15 empty write, #16 redo) | 4 of 4 held; it also wrote and ran its own in-memory repros for 9 findings | followed the report schema exactly; stayed read-only; honest "could not check" list |

- Astra at xhigh earns a whole-repo audit: it found data-loss paths across the TypeScript and Python boundary that unit tests and walks had not caught.
- Feed the brief with `--file` and a short prompt; nothing hung on stdin.

## qwen3.6:35b-a3b with a draft head, for the code tier (2026-12-12)

Sonnet ran it as the main agent. Scripts, timings and both probe reports: `.claude/output/20261212-2100-mtp-code-trial/`.

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-12 | Speed: `qwen3.6:35b-a3b` against `35b-a3b-mtp-q4_K_M` | median of 3 runs, 3 prompts, `measure.py` | code 88 to 118 tok/s, list 89 to 105 (121 to 125 in an earlier run), prose 88 to 89: faster on code and lists, not on prose | the two code answers were near identical |
| 2026-12-12 | Judgment | `lm probe`, read by Sonnet | 8 of 9 each; both fail `invariant-aware-edit` | |
| 2026-12-12 | Tool calls | `tools.py`, 3 cases, 3 runs each | 9 of 9 each | one turn only; not a long agent session |

- The owner switched the code tier to the `-mtp-` tag the same day and removed the old copy. The registry's `qwen3.6:35b-a3b` tag now holds the same files as the `-mtp-` tag. The old copy, pulled in June, was one 23.9 GB file (5.19 bits a weight against 4.89) that the server loaded without drafting.
- `zrecover` stops a model runner over 20 GB with no grant. A script that calls the server directly must take one with `lib/mem-room`, or the runner dies mid-answer and the server reports that it is shutting down. The old code model reads 22.7 GB; the drafting one was never stopped without a grant.
- The much larger gain on `qwen3.8:27b` (2 to 3 times) was on a dense model that ran at about 10 tok/s. This mixture model already runs near 90.

## qwen3.8:27b on this Mac: big-seat probe and a drafting measurement (2026-12-12)

Sonnet ran both as the main agent. Plan and raw timings: `.claude/output/20261212-model-probe-plan/`. All three tags were deleted afterwards.

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-12 | Big seat against `gemma4:26b` | `probe/textcmp`, 14 exact answers; `lm probe` | 12 of 14 against 11, but it failed `code-trace`, which gemma passes: not a swap | two probe items failed twice with a server 500 (MLX runner died); two replies only announced they would explore the repository |
| 2026-12-12 | MTP drafting, llama.cpp: `27b-q4_K_M` against `27b-mtp-q4_K_M`, same weights | median of 3 runs, 3 prompts, `measure.py` | code 10.0 to 24.8 tok/s, prose 8.1 to 16.4, list 9.5 to 30.1: 2.0 to 3.2 times faster | answers were not compared for sameness |

- The MLX tag (`qwen3.8:27b`) drafts by default. `draft_num_predict: 0` in a request did not turn it off.
- On MLX, longer replies ended in `mlx runner stream ended without a final response` (3 of 3 timing prompts). A 100-token reply worked at 31 tok/s.
- On llama.cpp drafting is the tag's `draft_num_predict` setting. The installed `qwen3.6:35b-a3b` does not have it; its `-mtp-` tag is a different 22 GB weights file.

## claude-ipc trust Phase 1 builds and audit-fix reviews: astra and sol (2026-12-10)

Astra at high effort finished the trust rounds the Opus seat started. Sol reviewed every round of the trust branch and of the audit fixes. Reports: `~/Code/Claude/claude-ipc-trust/codex-a2-report.md`, `codex-a3-report.md`; reviews in `~/Code/Claude/claude-ipc/.claude/output/20261210-ipc-trust-spec/` and `20261210-ipc-owner-list/`.

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-10 | Trust round 2 build, astra high, from an Opus seat's WIP | suite re-run by the main (774 pass); picker frame read | all ten findings and the hidden `user` row closed | the next sol review still found 5 high, 3 from the excerpt design itself |
| 2026-12-10 | Trust round 3 build, astra high | suite re-run by the main (786 pass); report read | all twelve findings closed, frontdesk deploy contract written | review pending at filing |
| 2026-12-10 | Sol reviews: trust rounds 1-3, audit fixes 1-3 | main sampled each review's claims in source and frames | every sampled claim held | its findings drove two method changes (whole-turn quotes, cutting `tail` back) |

- A background `codex-gcc exec` with stdin left open printed only "Reading additional input from stdin..." and sat for about four hours without starting. Pass `< /dev/null` (filed as `prop-20261210-112614-6f`).
- Sol is the review lane that keeps finding real defects round after round. A run of new findings in the same area means the design needs to change, not another patch.

## csync phone design mocks: neon drawing whole directions from text (2026-12-10)

One `lm gemini -m neon --json` call per direction, each given a shared spec (three screens, real data, bottom bar, Android Views effects only) plus that direction's written description. Mocks and the owner's ruling: `~/.claude/assets/decision-pages/csync-directions/` (`decisions.md`).

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-10 | Six direction mocks as HTML files, neon | frames read by Opus; the owner opened three | all three rejected as wholes; every drawn file squeezed its phones | six elements kept as ideas only |

- Every drawn file set `flex: 0 0 390px` on the phone frame inside a column layout, which squeezes each phone to 390px tall.
- The owner, verbatim: "they had *some* good ideas but mostly a waste of tokens", and "most of these did buttons and colors so badly that I would never say yes to them directly".
- Neon drew without the app's real parts, so buttons overflowed, colours were invented and sizes drifted. Use it for ideas, not for drawing a UI the owner will judge.
- Parallel `lm gemini` calls run without a terminal returned 0 bytes and never reached the API (absent from `lm gemini history`). Run them one at a time with `--json`.

## Trust spec for claude-ipc and frontdesk: astra against Opus (2026-12-10)

Both wrote a full spec from the owner's message and the code, independently. Specs and the comparison: `~/Code/Claude/claude-ipc/.claude/output/20261210-ipc-trust-spec/` (`astra-spec.md`, `claude-spec.md`, `comparison.md`).

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-10 | Spec, astra at high effort through `codex-gcc exec --no-brief` | its key current-state claims opened in source by the Opus main | the one checked claim the Opus spec contradicted held (broker tokens, `src/broker/router.ts:200-207`) | far wider and more correct; two pieces not buildable in Claude Code today |

- Astra found three gaps the Opus spec missed: the broker already checks tokens for registered aliases, desk answers to agents' questions go unsigned, and the phone can fall back to an unsigned send.
- It over-reached on what a host can enforce: per-request tool profiles outside the model and a trusted terminal signer.
- Opus's spec was smaller and buildable in days. The owner took the merged design (Phase 1 from both).
- `codex-gcc exec` already passes a sandbox flag; adding `-s` fails with "cannot be used multiple times".

## Frontdesk redesign and follow-ups: sol reviews and astra builds (2026-12-09 to 2026-12-10)

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-09 | zdesk CLI build, astra medium as a hands seat | `/codex-handback`: every check re-run, skeptical review | followed the brief's letter; 1 medium missed (`--as` parsed from card text) | round 2 brief fixed it |
| 2026-12-09 to 10 | 13 review rounds, sol through the review lane, on the redesign and after-merge branches | each medium reproduced or read at file and line before a fix seat ran | no false medium found | kept finding the same class (closes over a changed card) until the fix moved to a database-kept version |

- Sol is cheap and finds real races, but each round finds the next variant. Change the method after the second repeat of a class instead of patching the named case.
- Labelling each medium REGRESSION or MAIN HAS IT in the review focus made a usable merge bar.

## Adversarial review of the versable-builder kit, docs and playground: neon and astra (2026-12-09)

Both were asked how badly an agent new to the kit would build a screen from its pages and docs. A Sonnet seat then opened every citation in each report.

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-09 | Prosecution, neon at high effort, 374-file pack over the direct API | 111 sub-claims opened at file and line | 99 held, 11 partial, 1 false | its causes were weaker than its facts, see below |
| 2026-12-09 | Prosecution, astra through the review lane (smart tier), probes run by itself | 15 findings read in source | 15 held, 0 false | 5 proposed fixes aimed at the wrong place |

- Neon's facts were accurate on a pack that held only current source. Its two wrong claims were both about cause: it blamed a waiver that covers five unrelated rules, and said a probe was blinded by it.
- Astra found defects neon could not, because it ran things: a table tick that selects two rows, a README example that crashes, a drop that ignores the file type.
- The two overlapped on one finding of 25. Run both when the question is what a reader would copy.
- The skill's documented neon command sends the pack's path as the prompt. Pass the pack on stdin.

## csync Android app audit and system-wide defect census: neon, hydrogen, astra and Opus (2026-12-07)

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-07 | Visual audit, neon | classes read against callouts | 8 classes, useful | see "Visual audit" below |
| 2026-12-07 | Functional audit, neon agent; code audit, hydrogen agent | 3 pointers opened | 3 of 3 exact | static reads only |
| 2026-12-07 | Census, neon agent | outcome read | failed, nothing returned | see "Neon census failure" below |
| 2026-12-07 | Census, Opus sub-agent and astra | astra merge plus 4 spot checks | astra 1% refuted, Opus 31% | see "Census comparison" below |

### Visual audit

Neon read 168 frames through `lm gemini -m neon --cli` in 12 minutes. Because it saw only frames, it invented code symbols and callout ids. It also proposed removing banners, which an owner ruling forbids.

### Neon census failure

The neon agent had a 30 minute cap. Both of its sub-agents timed out at 600 s, then the backend failed 3 times. Do not give the neon agent a whole-repo sweep with sub-agents.

### Census comparison

Opus (high, a Claude sub-agent) and astra (`lm gpt -m astra --effort high`) ran the same census. Astra then merged both and opened every claim that only one of them made.

| Census | Found | Exclusive claims refuted |
|---|---:|---:|
| Opus | 297 | 47 of 151 (31%) |
| astra | 303 | 2 of 165 (1%) |
| Merged | 407 | |

- Astra graded its own census, so its own rate may flatter it.
- `lm gpt` stops at 300 s by default. The first astra run died there. A census or merge needs `--timeout 2400`. Both astra runs then took about 19 minutes.
- Astra ran `rg` itself and produced exact counts. It found more on notifications, tiles, widget targeting, routing and recreation.
- Opus found more on cache reads, draw allocations and failure toasts. It also named the class "a fix applied to one sibling only".
- Opus overcounted. Several of its totals exceeded their pointer lists. Nearby listeners misled it about whether a row was tappable.
- Report: `/Users/alcatraz627/Code/Claude/csync/.claude/output/20261207-census/census-merged.md`.

## Ghostty settings page redraw: neon with the main agent correcting (2026-12-19)

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-19 | Redraw a working settings page to a brief, three pictures and seven source files | applied by script, 204 tests, every state pictured, all 211 rows measured at nine widths | shipped after 5 corrections, 348 s, one call | coherent system, weak on fit |

- All 3 CSS files and all 6 script edits applied. It ended some blocks with `--- END` in place of `=== END`, so the parser must accept both.
- It kept every selector the scripts use, every tooltip and every staged value.
- The main agent corrected what only a picture shows: the group strip wrapped at 1440, rows were a third taller, controls stopped 56 px short of the edge, a dark colour swatch vanished, and the theme search box was squashed. It also missed a description that still said "False" beside a button now reading "Off".
- The notes it returned claimed 820 and 1440 were checked "by inspection". The 1440 claim was wrong.

## Look audit of three apps from pictures: neon high, two rounds (2026-12-19)

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-19 | Second look audit of a Mac panel, a web mock, a settings page and decision pages, with the owner's past feedback as a checklist | each finding read against the code and the picture | about half taken; one real fault (a table that ran off its pane) | it repeats points the owner has already settled |

- Put settled rulings in the brief as "do not report". It asked for things the owner had ruled out, and called a designed state (past days selectable) a fault.
- It reads a still: it called a hidden hover control missing, and a fade "clipped".
- Look at every picture before sending it. The first pack held a person's name and customer project names in sample data.

## UI redesign trial on the Frontdesk dashboard: codex against gemini-4-neon (2026-12-06)

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-06 | Redesign a dashboard to a brief and a test contract | re-ran the contract, read the frames | both 129 of 129 | both are UI contenders; neon miscounted once |

Both seats got the same brief: make the Frontdesk dashboard read better under the gcc UI guidance, and keep its 129-row Playwright check green. The main agent re-ran that check on each branch and read the list, detail and phone frames in dark and light.

- Codex (gpt-6.2-astra, a hands seat) ran the tests itself and handed back green: 129 of 129, bun test 87 pass, about 80k tokens.
- Neon was one call that could not run anything. It returned the whole CSS and HTML plus 6 edits to the script; all 6 applied, the check passed 129 of 129, and the call took 545 s.
- Neon's place counts disagree with its own list (the rail says 2 need you, the list shows 3). Codex's agree.
- The two results sit on branches `ui-trial-codex` and `ui-trial-neon` in the frontdesk repo.

## lm gpt and lm opencode probes

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-06 | One-word probe on each GPT model in the list, through `lm gpt` | the reply, and the model Codex reports | gpt-6.2-sol, gpt-6.2-astra, gpt-6.1-terra and gpt-6-luna all answered | about 8 to 10 s each, most of it Codex start-up and hooks |
| 2026-12-06 | Write a file through `lm gpt` (read-only) | whether the file appeared | With Codex's default approval policy, the blocked write was retried outside the sandbox and succeeded. With `approval_policy=never` it was refused | `lm gpt` now sets never; any read-only Codex use needs it too |
| 2026-12-06 | Three `lm gpt` calls started together | the reply | one was stopped by a Codex start-up hook and returned nothing | run Codex calls one at a time |
| 2026-12-15 | One-word probe of the 6.3 models, through `codex exec` and `lm gpt` | the reply | gpt-6.3-astra answered both ways. gpt-6.3-sol is refused on this ChatGPT login and is not in Codex's model list | move sol when it appears in `~/.codex/models_cache.json` |
| 2026-12-06 | gemini-4-neon thinking level, one hard counting question | thinking tokens and time | 9,984 tokens and 74 s at low, 31,278 and 219 s at high; same answer | the level reaches the model over the API, not through gemini-cli |
| 2026-12-06 | opencode file task (reverse the lines of a file), one run per provider | the output file compared byte for byte | gemini-4-neon 19 s, gemini-4-hydrogen 15 s, local small tier 71 s; all passed | needed a working Google key in opencode's own store |
| 2026-12-22 | Four desktop jobs in a throwaway Mac window: fill a form, find and confirm a row in a list, click a circle accessibility cannot see, read a menu bar menu. gpt-6.1-terra through Codex computer use; Sonnet 5.6 and Opus 5.6 through desktop.sh | the window's own record of every click | Sonnet 4 of 4 (170 s, $0.52). terra 3 of 4, twice (116 s and 100 s, Codex plan). Opus 3 of 4 (268 s, $2.77) | nobody clicked wrong. terra could not reach the menu bar item either time, and said so. Opus lost the form because Finder took the focus while it typed, so its miss may be interference. Sonnet and Opus ran once. Codex refuses an app until the owner picks Always allow for it once. Files: `~/Code/Claude/i-dream/.claude/output/20261222-cutest/` |
| 2026-12-23 | Break i-dream's Mac app on the real screen: gpt-6.3-astra, high, through a small tool that only touches i-dream's windows | each finding traced to its cause in the code | 10 findings, all real: 1 blocking, 8 annoying, 1 small. 24 min | it found what 1,000 off-screen checks missed (search hiding the row it came from, the page jumping, cards over figures). It missed a hover that lit the wrong spot, which the owner then reported. Brief, tool and report: `~/Code/Claude/i-dream/.claude/output/20261223-astra-play/` |

## Real-diff review of winhere-pim #123: codex against three Gemini models (2026-12-04, night)

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-04 | Registry-kit build change, winhere-pim #123 (Dockerfile, Cloud Build, deploy script, workflows, docs), same diff to all four | Main agent read the finding against the code, then proved the fix with a build-only Cloud Build | codex found 1 real issue; hydrogen "no findings"; neon and flash failed | Codex first. Gemini is not a review lane on a real diff today |

- Codex ran through the companion's `review` (about 4 minutes). It found that the image tag was interpolated into a `bash -c` program in `cloudbuild.yaml` and `scripts/deploy.mjs`. Clanky and a Sonnet review had both passed that diff. The fix shipped on that pull request.
- Hydrogen took 584s, timed out once and retried, and part of its answer was served by `gemini-3-flash-preview`. It said "no findings".
- Neon and 3.8 Flash each exited 11 after 755s, the wrapper's 300s cap retried once at 1.5x. Neither returned anything.
- All three Gemini runs went through `lm gemini --file <diff>` with the lockfiles left out. The diff was small, so the slowness is the backend, not the input.
- Inside Clanky the same thing happens: on versable-builder #22 at 31c3a2c (13 files) the seat's Gemini fallback, `gemini-3.8-flash`, took 243s and wrote a 185-character review with no findings block, so the outcome was `review.not_cleared` (2026-12-05, execution `clanky-seat-c5wnz`).
- Before this run, Codex seats looked broken. The cause was the adapter's per-project cap of 3 seats a day, with the refusal never shown to the caller. That cap is now 12, and refusals show in `codex-gcc status`.

## Large-change review: three Gemini models (2026-12-05)

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-05 | Two stacked PRs against main | Each run's outcome read | Whole change: neon and hydrogen failed. Seam slice: neon and hydrogen failed again, flash "no findings" | Gemini is not a lane for large changes; codex was gated |

- The whole change was 38,492 lines in 121 files. Neon stopped at MAX_TOKENS after 257s. Hydrogen stopped with MALFORMED_FUNCTION_CALL after 23s.
- The seam slice was 18 files, about 4,200 lines, passed with `review-lane.py review --paths`. Neon stopped at MAX_TOKENS again (254s) and hydrogen with MALFORMED_FUNCTION_CALL again (136s). Flash finished in 144s and reported nothing.
- Codex could not run: the gcc usage gate had closed it at 99% of its 5-hour window.
- Takeaway: on small diffs (under a few hundred lines) neon and flash catch real bugs; on thousands of lines, only flash answers, and a clean "no findings" from it is weak evidence.

## Planted-bug review: codex against three Gemini models (2026-12-04, evening)

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-04 | Diff with 3 planted issues | Issues known before the runs | codex, neon and flash 3 of 3; hydrogen 1 of 3 | Codex first, neon second |

- The diff (7 files, winhere-pim) put back two known correctness bugs and one doc mismatch. The bugs: an untick warning that blames exports it does not affect, and a BOM added to a plain-ASCII CSV.
- Times: codex 219s, neon 363s, flash 626s, hydrogen 118s. No false findings and no timeouts. Each ran through `review-lane.py review`.
- Neon finished this time, unlike the earlier run below.
- Codex reproduced the BOM bug with a script before reporting it.
- Neon and flash wrote the most exact failure scenarios. Flash is slow.
- Hydrogen is fastest, but it missed the BOM and the doc mismatch.
- On an earlier diff with no known bugs, hydrogen and flash reported nothing, and neon reported two low CSS issues.

## Code review of one diff: codex gpt-6.2-sol against Gemini 4 (2026-12-04)

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-04 | One 7-file diff reviewed by codex, gemini-4-hydrogen and gemini-4-neon | Main agent read each finding against the code | codex 5 of 5 real; hydrogen 2 of 2; neon gave nothing | Use codex first, hydrogen second. See "Review lanes" below |
| 2026-12-05 | Four small card diffs (ep 438, internal 14, walmart-mvp 143, speedway 164) on hydrogen; ep 438 also on neon | Outcome read; each diff also passed its own tests | hydrogen "no findings" on all four; neon "no findings" on ep 438, no timeout | Tiers set: normal = sol / hydrogen, smart = astra / neon (`review-lane.py --tier`). Astra not yet run: Codex was gated at 100% of the 5h window |

### Review lanes

- Codex (gpt-6.2-sol) took about 3 minutes and proved each finding with a probe.
- Hydrogen found one thing Codex missed and raised no false finding.
- Neon ran about 30 minutes, then failed with "gemini backend unavailable" (exit 11). It is not fit as a review lane yet.
- The `lm` lane does not list gemini-4-carbon, so carbon was not tried.
- Report: slack-automation `.claude/output/20261204-2230-review-lanes/comparison.md`, on commit `3b6b51c5`.

## claude-sonnet-5-5 as the main agent

**Standing read (2026-11-01):** a sound main seat for backend and safety work with tests. A weak judge of its own UI and of a sub-agent's report. It follows the gcc's procedure closely and the owner's intent loosely.

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-12 | Main agent for `lm cache`, `download`, `browse`, the settings boxes, the loaded speech model and the code-tier switch (session `8d501dd3`) | Opus re-check on 2026-12-14: every changed file read, each suspicion shown by a failing check or a live run | Structure and tests sound, the suite's patterns followed; 12 defects, two of them serious: plain `lm opencode` broken by the tier switch, and one download's stop deleting another's data. It tested each feature alone and with its flags, not two at once, slow, or with none | `.claude/output/20261214-sonnet-lm-audit/findings.md` |
| 2026-10-31 | Main agent for the Ghostty settings window: plan, mocks, engine, delegated front end, gate, fix round (session `556b1dee`) | Opus re-check: full transcript, 196 tests, checks script, sandbox Apply and stale Apply, render compared with the approved mock | Engine held; UI readable only in parts and drifted from the mock; 3 false done-claims ("pixels match", 15 parity rows bulk-marked PASS, "all 13 fixed" without a look) | Report: `model-runs/20261031-sonnet-5.5-main-ghostty-settings.md` |

## Qwen-Image (image generation)

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-11-29 | Image eval baseline, 4 renders (A2, X1, X2, X3) | run.py results | 0 of 4: two timed out at 30 min, one stopped by the memory guard at 33 GB | `docs/12-imagegen-eval.md` |
| 2026-12-01 | Same four renders, retried to measure it once (owner: measure, then delete if not worthwhile) | run.py results, `probe/runs/imagegen/qwen-check` | 0 of 2 before stopping: each gave no image in 30 min; it needs about 44 GB free and the desktop leaves about 24 GB | Deleted the 50 GB of weights. klein draws the same tasks in 10 to 20 s, so there is nothing for Qwen-Image to earn its place with on this Mac |

## Image model candidates for the shared kit (2026-12-01)

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-01 | FLUX.2 klein 9B as a step up from 4B | Hugging Face model metadata; mflux 0.x lists `flux2-klein-9b` | Not pulled. Gated, and under the FLUX non-commercial licence | The kit is meant to be shared, so a non-commercial model cannot be its default or a recommendation. It could still be a personal-only choice |
| 2026-12-01 | HiDream-O1-Image-Dev, MLX bf16 port (17.5 GB) | Ten eval tasks against klein 4B, same seed, scored by the kit's checks; four hand seeds judged by eye | 7 of 9 checked asks against klein's 5; five digits on 4 of 4 hands against 2 of 4 (corrected after SAM 3 found a sixth digit I missed); about 100 s per 1024 image against 12 s | Kept (stores at 144 GB). Draws grey where asked for white and adds unasked things. Report: `model-runs/20261201-hidream-o1-dev-imagegen-trial.md` |

## SAM 3 (segmentation, MLX port)

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-01 | Count digits on hand renders, prompt "finger" | Mask count against 12 owner labels (4, 5 and 6 digits) and 8 agent-counted trial hands | 12 of 12 owner-labelled exact; 7 of 8 agent-counted, and the miss was the agent's own error. Prompt "fingertip" 2 of 12 | 3.4 GB, about 0.7 s an image. A learned detector, so level `vlm`. Details: `12-imagegen-eval.md`, "SAM 3 counts digits" |
| 2026-12-24 | Count digits on 12 drawn hands (3 to 7 digits), and the 12 owner-labelled renders again | Truth from the drawing's own parameters; the owner's labels | 24 of 24 | About 8 GB at its peak, so the Mac's memory guard stopped two batch runs until the script handed memory back between pictures |

## gemini-4-argon

**Standing read (2026-10-21):** a strong second seat for planning, breadth and review, like the GPT-6 seats. It is not a primary. Check every file:line and named fact before acting on it. Its output cap is 32K tokens.

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-10-21 | PR review, speedway #110 (56 files, +5962), offline pack over the direct API | each finding read against the code at head (shallow) | 5 findings: 2 held, 1 plausible, 2 false (one shared with Codex). 670K tokens in, 115s, first token at 82s | Via gemini-cli the same pack hung for 16+ min without sending; large inputs must go to the API directly. Comparison: `.claude/output/20261021-pr110-review/COMPARISON.md` |
| 2026-10-21 | Adversarial review of i-dream, from a compressed repo pack (i-dream session) | each finding verified against the tree | 15 findings: 6 held, 2 partial, 2 false (one invented function name each), 5 stale, 1 invented figure. 199s, about 5k words, no truncation | The stale ones leaned on a 2-day-old audit over newer commits; give it the current state, not old reports. Report: `/Users/alcatraz627/Code/Claude/i-dream/.claude/output/20261021-1948-adversarial-review/indictment.md` |
| 2026-10-21 | PR review of speedway #110 by URL, through `lm gemini` | none, it failed | No answer after 451s: it tried to read `.git` (blocked), then "Invalid stream" | The wrapper ran it read-only, with no GitHub access. Pipe `gh pr diff` in instead of passing a URL |
| 2026-10-21 | Ideate the local-model candidate test plan (70K-char context pack) | citations scripted against the tree; fixture paths checked | 20 of 25 file:line citations exact, 2 near, 3 wrong; every fixture path real; candidates real but 2024-25 vintage | Missed the September releases. Plan: `.claude/output/20261021-argon-candidates/argon-test-plan.md` |
| 2026-10-21 | 170K-token sweep of this repo (needle, absent-fact trap, 5 config facts) | exact-answer key | 7/7, 8.4s, about $0.68 | Same score as gemini-3.8-flash at several times the cost |
| 2026-11-04 | PR review of winhere-pim #34, #35, #38, diff on stdin through `gemini-direct.py` | each finding read against the code | 4 findings: 2 held, 2 false. #35 was "no findings" twice in about 6s | A pack path given as the prompt is not read, so use stdin. A diff alone has no schema, which caused one false finding |

## gemini-3.8-flash (requested) / gemini-3.6-flash (served)

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-10-22 | 290 KB needle question, auto-routed to the direct API | exact answer | right, 3 s, served by 3.8-flash | gemini-cli 0.64 (upgraded from 0.46) now also serves 3.8-flash as requested |
| 2026-10-21 | Same 170K sweep, called by the direct API | exact-answer key | 7/7, 11.1s | Through gemini-cli 0.46, requests for 3.8-flash are answered by 3.6-flash (`served` field in gem-history) |

## Codex gpt-6-luna

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-11-04 | One anchored sentence per change unit, 3 PRs, against haiku, gemini flash and local | anchors checked by script, sentences read | 2 of 3 answered, 17 s each; short behaviour-first sentences; one reply was not readable JSON | Fastest; haiku chose instead for answering 3 of 3. `~/Code/Claude/cmap/docs/narrative-comparison.md` |
| 2026-10-22 | Build the vision harness and fix 23 CLI review findings, two runs at once | the drafts were finished and tested by Claude sonnet seats | Both runs hit the account usage limit midway: full drafts of the harness files, none run; partial edits to `_lib.sh` and `q` | Quota resets 2026-11-20. Its harness drafts were sound enough to finish, with one crash (a missing baseline) |
| 2026-10-21 | PR review, speedway #110, exploring the exported tree read-only, effort high | each finding read against the code at head (shallow) | 2 findings: 1 held (the most product-relevant of either review), 1 false (shared with Argon) | gpt-6-astra and gpt-6-sol are refused on this ChatGPT login; luna is the heaviest accepted |

## Codex gpt-6-sol

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-03 | Second review of the CLI/TUI standard, zterminal | each finding reproduced and fixed with a test | 6 findings: 6 held, 0 false | Caught what the Claude pass missed; see below |
| 2026-12-02 | Adversarial review of a plan, ntfsutil | each finding re-run on image files | 7 findings: 7 held, 0 false | No padding; see below |
| 2026-11-05 | Release vs PRD review, winhere-pim | defects read against code and live runs | 7 defects: 1 false, 1 that matters, 5 small | Verdict overstated; see below |

### 2026-12-03 second review, CLI/TUI standard and zterminal

- **Task:** attack the gcc CLI/TUI standard and the zterminal fixes after a Claude opus review had already been fixed. Model gpt-6.2-sol.
- **How it ran:** `codex exec -s workspace-write` in a scratch worktree, stores pointed at /tmp.
- **What it caught that the first pass missed:**
  - A record missing its subject is valid JSON, so the inbox still read as empty.
  - `done ID -x` still marked the message done.
  - The colour gate ignored stderr and `TERM=dumb`.
- **Lesson:** a second prosecutor from another model family earns its cost on work a first pass already "fixed".

### 2026-12-02 plan review, ntfsutil

- **Task:** attack the plan for automatic NTFS mounting on macOS before it was built.
- **How it ran:** `codex exec -s workspace-write` in a scratch copy of the repo. About 12 minutes.
- **From its own runs:** three of the seven findings.
  - `ntfsinfo -m` fails on a dirty volume.
  - ntfs-3g mounts a dirty volume read-write.
  - `ntfsfix -n` passes a dirty volume.
- **Limit:** FUSE mounts fail inside its sandbox, so it cannot test a mount itself.
- **Lesson:** the brief asked what would hurt the owner, not for a verdict per line. That is what kept padding out.

### 2026-11-05 release vs PRD review

- **Task:** winhere-pim `2416367` against the Export Builder CPRD of 11.2.26 plus database copies, read-only, with a verdict asked for every PRD line.
- **False:** a pepper mismatch on copies. Staff sign-in had already worked on a live copy, and the doc says the staging pepper holds production's value.
- **Matters to the customer:** China users have no Export Builder, the same as production before.
- **Small:** 5 PRD-literal or edge gaps nobody would notice. "Not fit to ship" was overstated.
- **Model:** accepted on this login now, unlike 2026-10-21. Its file:line evidence was solid throughout.
- **Lesson:** a verdict on every line invites padding. Ask what would block or annoy the customer instead.

## Local vision (minicpm-v4.6, Qwen3-VL-8B MLX)

| Date | Task | Checked how | Result | Note |
|---|---|---|---|---|
| 2026-12-24 | The 20 core picture cases, LFM2.5-VL-3B 8-bit on MLX | known answers, 70 pictures, the same ones for both | 54 right against 64 for Qwen3-VL-8B; it lost on eight cases and won none, reading codes, small differences and screens. 28.7 s against 4.9 s each, but its run was on a crowded Mac | pruned |
| 2026-12-24 | Read six made-up document pages, tilted and blurred like scans: GLM-OCR and LightOnOCR-3-1B, both 8-bit MLX, against Apple Vision | known words in reading order, and 18 table rows | Apple with the row fix: 0.2% of words wrong, 17 of 18 rows (one number it never saw). GLM-OCR: 1.9%, 18 rows, but 9 of 39 Hindi words lost. LightOnOCR: 12.4%, 18 rows, 7 GB | both pruned; `see --ocr` puts table rows back together itself (`lib/ocr-rows.py`). Made-up pages only, one run each |
| 2026-10-22 | Same harness, Qwen3.6-27B 4-bit on MLX | as above | 94/112, 13.1 s median; beats Qwen3-VL-8B on 3 cases, loses on 4 (counting, UI inventories with invented elements) | pruned |
| 2026-10-22 | 42-case vision harness, 3 seeds, 7 models | generated truths, meaning-based scorers, every failing cell read | Qwen3-VL-8B 101/112, Qwen3.5-9B 100, qwen3.6:35b 98, gemma4:26b 97, Qwen3-VL-4B 85, gemma4-e4b 78, minicpm-v4.6 74 | `docs/reviews/20261022-model-comparison.md` |
| 2026-10-21 | Name the odd motif of 12 on the Affinity rug-border fixture | case.json truth (motif 9) | minicpm said 3, Qwen3-VL said 6: both wrong | Counting and comparing many small shapes is a measuring job; a pixel script found motif 9 |
