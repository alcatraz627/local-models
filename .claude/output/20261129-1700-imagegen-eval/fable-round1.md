<!-- sessions: imagegen-eval-round1@2026-11-29 -->

# Image generation eval, round 1

Branch `imagegen-eval` in the worktree `/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-af682d4cec8e60cca` , three commits, nothing pushed. The baseline run is kept at `/Users/alcatraz627/Code/local-models/probe/runs/imagegen/baseline1/` (main checkout, ignored by git, 136 MB).

## What is true now

- **The eval exists and has run on real renders.** 37 tasks, 169 images drawn, each scored by measurement where one exists. Result file: `/Users/alcatraz627/Code/local-models/probe/runs/imagegen/baseline1/summary.md` , rows in `results.jsonl` beside it.
- **klein (FLUX.2 klein 4B) is the stack that works.** Layout, colour binding, one-word text, edits, marked areas and two-photo combines all passed. It fails counts above three, text beyond one short line, "no X" requests, hands, and it shrinks large photos on edit.
- **Qwen-Image, the `lm imagine` default, drew nothing.** Three attempts, no image. Two ran 30 minutes each with no result. The third was stopped by zrecover after 15 seconds at 33 GB for memory pressure, with the desktop in ordinary use.
- **Prompt rewriting cuts both ways.** `--enhance` fixed 2 renders and broke 3. The studio's Improve my prompt fixed 3 and broke 0.
- **The marked-area claim holds.** Five real renders, 0 pixels changed outside the area and its margin.

Blocked on the owner: seven renders wait for a person's verdict (styles, hands, people). Nothing else waits.

## Installed models and render times

Checked in the caches, not the docs.

| Model | On disk | Reached by | Render time measured in this run |
|---|---|---|---|
| FLUX.2 klein 4B | 15 GB | studio default; `lm imagine -m flux2` | 4 steps: 10 to 11 s on a quiet machine, median 16 s during the baseline. 8 steps: 20 s. Rework: 17 to 19 s. Marked area: 17 to 23 s. Two sources: 26 to 27 s |
| Qwen-Image | 49 GB | `lm imagine` default; studio `--model qwen` | UNCONFIRMED. No render finished. Last recorded success is 292 s on 2026-11-12 in `outputs/imagine-history.jsonl` |

- Not installed: FLUX.1 schnell and dev. mflux programs for Qwen edit, Kontext, Fill and Z-Image are present with no weights.
- Disk: 50 GB Ollama plus 80 GB HuggingFace, 130 GB. No model was pulled or deleted.
- The two tools run different mflux versions: 0.19.0 for `lm imagine`, 0.18.0 for the studio.
- klein peak memory: 8.5 GB resident, from `/usr/bin/time -l`. This likely undercounts GPU memory.
- The same request and seed gave identical pixels twice on both tools (task C1).

## What each path can do, and its settings

| | `lm imagine` (`bin/imagine`) | Studio (`imagine-kit/kit.py`) |
|---|---|---|
| Default | Qwen-Image, 20 steps, guidance 4 (`config.sh:26`, `bin/imagine:41`) | klein, 4 steps (`kit.py:73`) |
| klein steps | 8 (`bin/imagine:43`) | 4 |
| Prompt rewrite | `--enhance`: gemma4-e4b-warm, temperature 0, keyword style, 20 s limit (`bin/imagine:105` to `:117`) | `improve`: first gemma model in Ollama, temperature 0.4, sentences (`kit.py:477` to `:498`) |
| Rework from an instruction | no | yes, klein only; Qwen-Image has no edit program (`kit.py:81`) |
| Marked area, up to four sources | no | yes (`kit.py:658`, `:583`) |
| Negative prompt | Qwen-Image and dev only; dropped for klein (`bin/imagine:420`) | none |
| Looks at its own result | `critique`, a vision model's opinion, on request | `check`, pixel share changed, on request |

Read from the code and not reproduced:

- `--enhance` falls back to the typed words with no warning when the rewrite takes over 20 s (`bin/imagine:113`, `:117`). In this run it did not happen: all 12 tasks drawn with `--enhance` show a rewritten prompt in the summary.
- `lm imagine -m flux2` has no download check, because the klein line sets no repo name (`bin/imagine:43`).

Read from the code and reproduced: a rework is returned at 1024 pixels on the long side (`kit.py:451`, `:551`). See E7.

## The eval

Harness: `probe/imagegen/` on the branch. Design doc: `docs/12-imagegen-eval.md` . Guide: `probe/imagegen/README.md` .

| Class | Tasks | Asked for | Checked by |
|---|---|---|---|
| count | A1 A2 A3 | exactly 3, 5, 8 shapes of one colour | pixel count of objects (measured) |
| layout | A4 A5 A6 | left and right, opposite corners, above | centre of each coloured object (measured) |
| color | A7 A8 | blue banana; green apple beside red pear | colour share (measured) plus what the object is (a model's read) |
| negation | N1 | a street with no people and no cars | a model's read |
| text | X1 to X4 | one word, three words, headline with subtitle, a price | Apple Vision reads the words (measured) |
| style | ST1 to ST3 | watercolour, anime, photo | a person |
| people | P1 P2 | an open hand; two people shaking hands | a person |
| edit | E1 to E7 | recolour, add, remove, make it night, large photo | colour in the object's box, change outside it, edges, size (measured) |
| area | R1 to R4 | a change kept inside a marked box | zero changed pixels outside the box and margin (measured) |
| multi | M1 M2 | an object from one photo placed in another | scene edges kept, object colour present (measured) |
| loose | L1 | a watercolour of a photo | layout kept (measured), style changed (a model's read) |
| repeat | C1 | same request and seed twice | identical pixels (measured) |
| reworded | A2w A3w N1w X3w | four tasks with the prompt rewritten by hand | the original task's check |

Status words keep the three kinds of evidence apart: `pass` and `fail` come only from measurements, `vlm-pass` and `vlm-fail` from the local vision model, `needs-human` until a person records a verdict. `unmeasurable` means the instrument could not read the image and never counts as usable.

Each task reports usable seeds out of seeds tried, and render seconds per usable image. No aggregate score. `run.py compare OLD NEW` names every render as fixed, regressed, persisting or holding.

### How to run it

```
cd /Users/alcatraz627/Code/local-models        # after the branch is merged or checked out
.venv/bin/python probe/imagegen/selftest.py --failures       # model-free, 129 checks
.venv/bin/python probe/imagegen/run.py list
.venv/bin/python probe/imagegen/run.py run --set smoke       # 4 renders
.venv/bin/python probe/imagegen/run.py run --set baseline --run round2
.venv/bin/python probe/imagegen/run.py compare baseline1 round2
.venv/bin/python probe/imagegen/run.py rescore baseline1     # after a change to checks.py or tasks.json
.venv/bin/python probe/imagegen/run.py verdict baseline1 P1__kit-klein__s101 fail "four fingers"
```

- A run resumes: give the same `--run` name. This was exercised for real, the baseline was stopped and continued twice.
- The selftest is in `scripts/verify.sh` . The real run is not.
- In a worktree the two environments are missing. I linked them (`.venv` and `imagine-kit/.venv` , untracked symlinks, left in place).

## Baseline results

173 renders planned, 169 drawn, 2 failed to run, 2 never started (all four are Qwen-Image). Cells: one status per seed, then usable seeds. P pass, F fail, ? unmeasurable, Vp and Vf a model's read, H waiting for a person.

| Task | studio klein, 4 steps | studio, 8 steps | studio + Improve | `lm imagine -m flux2` | same + `--enhance` |
|---|---|---|---|---|---|
| A1 three shapes | P P P 3/3 | P | P P | P P | P P |
| A2 five shapes | F F F 0/3 | F | F P | F F | P P |
| A3 eight shapes | F F F 0/3 | F | P ? | F F | F F |
| A4 left, right | P P P 3/3 | P | P P | P P | P P |
| A5 corners | P P P 3/3 | P | P P | P P | P P |
| A6 above | P P P 3/3 | P | P P | P P | P P |
| A7 blue banana | Vp Vp Vp | Vp | Vp Vp | Vp Vp | Vp Vp |
| A8 green apple, red pear | Vp Vp Vp | Vp | Vp Vp | Vp Vp | Vp Vp |
| N1 no people, no cars | Vp Vf Vf | | | | |
| X1 one word | P P P 3/3 | P | P P | P P | P P |
| X2 three words | F F P 1/3 | P | P F | P P | F F |
| X3 headline, subtitle | F F F 0/3 | F | F F | F F | F F |
| X4 a price | P P P 3/3 | P | P P | P P | F P |

| Task | studio klein, 4 steps |
|---|---|
| E1 recolour, plain scene | P P |
| E2 recolour, busy scene | P P |
| E3 same edit in four words | P P (and P P after Improve) |
| E4 make it night | P P |
| E5 add a banana | Vp Vp |
| E6 remove the mug | P P |
| E7 edit a 2048 px photo | F |
| R1 to R4 marked areas | P P, P, P, P |
| M1, M2 combine two photos | P P, P P |
| L1 loose start, watercolour | Vf |
| C1 same seed twice | P (both tools) |
| ST1 to ST3, P1, P2 | H, 7 renders |
| A2w five, arrangement spelled out | F P P 2/3 |
| A3w eight, arrangement spelled out | F F F 0/3 |
| N1w absence said as what is there | Vf Vp Vf |
| X3w subtitle asked for larger | F F F 0/3 |

One setting changed, same task and seed:

| Setting | Fixed | Broke | Both usable | Neither | Pairs |
|---|---|---|---|---|---|
| 8 steps in place of 4 | 1 | 0 | 8 | 3 | 12 |
| Improve my prompt (studio) | 3 | 0 | 18 | 5 | 26 |
| `--enhance` (`lm imagine`) | 2 | 3 | 15 | 4 | 24 |

Samples are small (one to three seeds). Read these as counts, not rates.

## The three claims

1. **Installed and runnable, and how long.** klein: installed, runnable, 10 to 20 s. Qwen-Image: installed, did not complete a render today. Evidence: rows `A2__cli-qwen__s101` and `X1__cli-qwen__s101` ("no result after 1800 s"), and `zrecover log` at 2026-11-30T03:15:05: `kill pid 23585 33.0G python mflux-generate-qwen ... pressure=4 swap=3.2G` .
2. **Does prompt enhancement improve adherence.** Mixed for `--enhance` : it fixed five-shapes on both seeds (its rewrite says "scattered randomly", which breaks the model's habit of drawing a 2 by 3 grid) and broke three text renders ("BRREAD", a line of garbage text, "$24.999"). Its rewrites add "moody, cinematic, shallow depth of field" to a chalkboard menu. The studio's Improve, which writes sentences, fixed 3 and broke 0. Both rewrites drop the word "exactly" every time. The rewritten prompts are in the summary under "What the rewrite sent to the model".
3. **Marked-area edits leave the outside unchanged.** True on five real renders: around an object (two seeds), an added object in the sky, a box 6% of the image wide, and a box in the corner. Each: 0 pixels differing outside the area plus its 25% margin, compared exactly, not within a tolerance. One visible limit, by design: the red mug's reflection on the desk stays red after the mug turns blue ( `images/R1__kit-klein__s101.png` ), because the reflection is outside the box.

## Ranked failures

Ranked by what they cost a person. Images are under `/Users/alcatraz627/Code/local-models/probe/runs/imagegen/baseline1/images/` .

| # | Failure | Evidence | Kind of fix |
|---|---|---|---|
| 1 | The default `lm imagine` model gives no image on this desktop, and takes up to 30 minutes to fail | 0 of 3 Qwen-Image attempts; zrecover kill line above | default and tuning; small feature |
| 2 | Text past one short line is wrong | X3: 0 of 10 across every klein stack, always the small subtitle ("youresf", "yoursesth"). X2 at 4 steps: 1 of 3 ("DALY") | tuning; review loop; new feature |
| 3 | Counts above three are wrong | A2: drew 6, 4, 7. A3: drew 4 on every seed and every stack that kept the wording | prompt; review loop for flat art only |
| 4 | `--enhance` damages text prompts | 3 of 8 text pairs broken, 0 fixed | prompt |
| 5 | A rework of a large photo comes back smaller | E7: 2048 by 1536 in, 1024 by 768 out | new feature |
| 6 | "No X" is ignored | N1: cars on 2 of 3 seeds (I opened s202: parked cars). Reworded by hand: still 2 of 3 | tuning experiment |
| 7 | Hands | P1 s101 has four fingers, s202 has six, by my viewing. Left as `needs-human` for the owner | none cheap |
| 8 | A loose start ignores the style asked for | L1: asked for a watercolour, got a photo with small drift | tuning |
| 9 | The guidance is wrong in two places | Help says Qwen-Image takes "about 1-2 minutes" ( `bin/imagine` ). `imagine-kit/PROMPTING.md` says klein "cannot draw reliable lettering"; it drew one word and a price 6 of 6 | docs |

A finding about checking, not about the models: the local vision model answered "5" fingers for both wrong hands, called an anime render "render", and correctly called the loose start a photograph. It is useful as a second opinion and cannot be the gate for people or style.

## Proposed round 2, ranked by gain per effort

| # | Fix | Kind | Effort | How the eval shows it worked |
|---|---|---|---|---|
| 1 | Make klein the `lm imagine` default. Before loading Qwen-Image, check for memory room and refuse with a sentence | default, small feature | small | add the default as a stack; `cli-qwen` rows stop being E or become a fast, named refusal |
| 2 | When the prompt has quoted text, use 8 steps, read the result with Apple Vision, and draw again up to 3 times if the words are missing | tuning, review loop | small to medium | X2 on the studio goes from 1 of 3 toward 3 of 3 (8 steps gave 3 of 3 here); seconds per usable stays honest because retries count. X3 will stay red, which is the signal for fix 5 |
| 3 | Rewrite the `--enhance` instruction: sentences, quoted text and numbers kept word for word, an explicit arrangement for counts, no mood words on text prompts | prompt | small | the pair table's "broke" goes from 3 to 0, and A2 holds at 2 of 2 |
| 4 | Print a measured check after a render where one applies: quoted words found or missing, pixels outside a marked area | review | small | no status change; it removes the person's own inspection step. The checks already exist in `probe/imagegen/checks.py` |
| 5 | Small text: get one clean Qwen-Image measurement first, then choose between routing text prompts to it and drawing the text with a font after the render | new feature | medium | X3 and X3w, 0 of 13 today |
| 6 | Return a rework at the source's size | new feature | medium | E7 |
| 7 | Pass a negative prompt and guidance through for klein and measure whether it listens | tuning experiment | small | N1; unknown whether the distilled model honours it |
| 8 | Counts above five: no cheap fix found. Spelled-out arrangement got five to 2 of 3 and eight to 0 of 3 | | | A3, A3w |

No fix was implemented this round. The reworded tasks are hand tests of prompt fixes, not changes to the tools.

## Commits on `imagegen-eval`

| Hash | What |
|---|---|
| `40941ce` | The harness: tasks, checks, runner, selftest, four source photos. `lm imagine` gains `IMAGINE_HISTORY` so a test run stays out of the numbered history and away from `prune` |
| `62048e8` | Nine wrong passes found by a reviewer closed, each with a selftest picture. `docs/12-imagegen-eval.md` , the folder README, four reworded tasks, the selftest in `scripts/verify.sh` |
| `9e71f40` | A timed-out render is stopped whole. Runs store relative paths. First baseline written into `docs/12` |

Files added or changed: `probe/imagegen/{run.py,checks.py,selftest.py,tasks.json,README.md,sources/}` , `docs/12-imagegen-eval.md` , `docs/README.md` (one row), `scripts/verify.sh` (one block), `bin/imagine` (one line). `docs/STATE.md` , `imagine-kit/app.html` and `~/.claude` were not touched.

## How the eval was checked

- Selftest: 129 of 129. Twelve guards were broken on purpose, one at a time, and each turned its own check red.
- One sonnet reviewer (1 of the 3 sub-agents allowed) tried to break the scorers and found nine wrong passes. Its report: `/Users/alcatraz627/Code/local-models/.claude/output/20261129-1700-imagegen-eval/sonnet-checks-review.md` . All nine are fixed. Of its lower-priority notes, the unicode text cases and the error rows in the per-class counts are not addressed.
- I opened about 30 renders and compared each with its status. Three checks were wrong and were changed: layout failed a correct cube-and-sphere image (objects joined by a shadow), the layout measure failed a correct night edit, and the count check called five separate circles of unequal size unmeasurable. One task was wrong: the loose start passed on layout alone while the image was still a photo, so its style read now decides. After each change the whole baseline was rescored from the same images.

## A defect of mine during the run

The first harness stopped only the shell of a render that passed its time limit. When the first Qwen-Image render hit 30 minutes, its model process kept running and the harness started the second one, so two Qwen-Image processes were alive together for up to 30 minutes. That broke the one-big-model rule and makes the second Qwen-Image row worthless as a measurement. Fixed in `9e71f40` : the whole process group is stopped, the harness checks before every render that no model is drawing, and the selftest proves the old behaviour leaves a process behind and the new one does not. Nothing was left loaded: `pgrep` and `ollama ps` were empty afterwards.

## UNCONFIRMED

- UNCONFIRMED: Qwen-Image render time and quality today. No render finished. Whether the first 30 minute stall was memory pressure or another cause is not known.
- UNCONFIRMED: `bash scripts/verify.sh` as a whole was not run. It calls Gemini, which was off limits, and a worktree has no `logs/` . Run in its place: the selftest command the new block calls (129 of 129), `bash -n scripts/verify.sh` , `probe/fixtures/docs-index.py` (80 of 80), `probe/fixtures/history-append.sh` (ok).
- UNCONFIRMED: the `full` set (379 renders) and the `cli-qwen-enhance` stack were not run.
- UNCONFIRMED: the `--enhance` silent fallback and the studio's template fallback (no Ollama) were not reproduced.
- UNCONFIRMED: A7, A8, E5, N1 and L1 rest on a vision model's read. I opened one image of each of A7, A8, N1 and L1 and agreed with it.
- UNCONFIRMED: `imagine-kit/tests/test_kit.py` was not re-run. No kit file changed.
- The seven `needs-human` renders are listed at the end of `summary.md` with the command to record a verdict.

## Hook notices seen during the work

- env-access: fired on `run.py` and `selftest.py` . They only pass the parent environment on to the commands they start, plus two named settings. No convention file was written; how this repo wants environment reads done is the owner's call.
- git-add enumeration and commit-subject length: both acted on (the second commit was amended to a shorter subject; nothing was pushed).
- seat header: the reviewer was dispatched without a seat header, with the five clauses in its brief.

The shared scratch folder `scratchpad/kitdata` was later reused by the parent. Nothing in this report cites it.
