# Model notes: how outside models did on real work

One entry per real run of an off-lane model, so a later choice of seat can rest on a track record instead of a spec sheet. Off-lane means any non-Claude model (Gemini, Codex/GPT, local), or a Claude model in a seat it rarely holds, such as Sonnet as the main agent. What counts and how to file is in `model-runs/README.md`, which also holds the long reports. Each entry says the following:

- the task
- what was checked, and how
- how many claims held up
- any failure that would change how the model is used

Newest first.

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
| 2026-12-06 | gemini-4-neon thinking level, one hard counting question | thinking tokens and time | 9,984 tokens and 74 s at low, 31,278 and 219 s at high; same answer | the level reaches the model over the API, not through gemini-cli |
| 2026-12-06 | opencode file task (reverse the lines of a file), one run per provider | the output file compared byte for byte | gemini-4-neon 19 s, gemini-4-hydrogen 15 s, local small tier 71 s; all passed | needed a working Google key in opencode's own store |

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
| 2026-10-22 | Same harness, Qwen3.6-27B 4-bit on MLX | as above | 94/112, 13.1 s median; beats Qwen3-VL-8B on 3 cases, loses on 4 (counting, UI inventories with invented elements) | pruned |
| 2026-10-22 | 42-case vision harness, 3 seeds, 7 models | generated truths, meaning-based scorers, every failing cell read | Qwen3-VL-8B 101/112, Qwen3.5-9B 100, qwen3.6:35b 98, gemma4:26b 97, Qwen3-VL-4B 85, gemma4-e4b 78, minicpm-v4.6 74 | `docs/reviews/20261022-model-comparison.md` |
| 2026-10-21 | Name the odd motif of 12 on the Affinity rug-border fixture | case.json truth (motif 9) | minicpm said 3, Qwen3-VL said 6: both wrong | Counting and comparing many small shapes is a measuring job; a pixel script found motif 9 |
