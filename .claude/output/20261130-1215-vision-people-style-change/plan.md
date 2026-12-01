# Vision lane: trustworthy reads on people, hands and style

The owner asked (verbatim): "if the vision tool failed for it, that is also something to diagnose and improve in the suite we get for the vision tool ... as a part of the lm suite." This plan covers that work. It comes before `lm hear`, which waits until vision and image gen work properly.

Kind of change: **behaviour**. The default vision read gives wrong answers on a whole class of images, and its test suite cannot see that.

Revised 2026-11-30 after an Opus adversarial review (`.claude/output/20261130-1432-adversarial-review/indictment.md`, 10 findings). The biggest change: drawn hands alone can no longer clear the bar. The real klein renders must read right too, because the review showed the drawn hands pass under a neutral wording while the real klein hand still reads "5".

## Why there is work to do

| What we see | What it costs | What shows it is fixed |
|---|---|---|
| The default read (`config.sh:62` `READ_DEFAULT_MLX`, MLX Qwen3-VL-8B) answered "5" for both klein hands in `probe/runs/imagegen/baseline1` (P1). Seed 101 shows a thumb plus three fingers; seed 202 shows six digits, one a short stub partly hidden behind its neighbours. Two agents judged that by eye (the main agent and the review seat); the owner has not checked. | The image eval cannot score hands or style. `docs/12-imagegen-eval.md` already bans the vision read from those tasks, so they wait for a person every round. | Both klein hands read their true count through the chosen read, and the drawn cases pass too (D7). |
| A neutral question ("How many fingers does the hand in this image have?") fixes most drawn hands but not the klein hands. With the eval's wording ("counting the thumb") the model gets 2 of 6 drawn hands right; neutral, 5 of 6. The klein s101 hand stays "5" either way. | The drawn cases mostly measure the question's wording, not the visual failure. | Harder drawn hands (D1b) that fail the way klein hands fail, under the neutral wording too. |
| The same model called the anime lighthouse "render" (ST2, baseline1). | The style tasks are not measurable either. | A style case the chosen read passes. |
| A plain-text `see hand.png "how many fingers?"` never reaches a model: the exact-first router (`bin/see:435-450`) sends any "how many" question to the blob counter, which answers "1" and prints "exact, no model ran". `--json` skips that router, so the suite and the eval never see it. | A person asking `see` a count of parts of one object gets a confident wrong number marked exact. | D6b. |
| `probe/vision` had 42 generated cases and none of a body part, a person or a style. | The suite reported Qwen3-VL-8B at 101 of 112 and could not see this failure. | The report has rows for the new capability, in both tiers. |

**Not claimed, to watch:** N1 "people or cars" answered yes on 2 of 3 streets. Parked cars may really be there (baseline1 notes "parked cars appear"), so that may be a correct read.

## How the repo already does this

| Decision | How it is done today | Evidence | Plan |
|---|---|---|---|
| Where truth comes from | The generator's own parameters, never a model's guess | `probe/vision/README.md` first paragraph, `gen.py` | Adopt. Finger counts come from drawn hands whose count is a parameter, and since `e336a51` each drawn hand proves its count from its own pixels (`gen.py count_digits`) or the build fails. |
| Scoring | The last `ANSWER:` line, normalised; `format_fail` is counted apart | `score_lib.py`, `score.py` `score()` | Adopt. |
| Running models | `run.py --model M --cases ...`, resumable JSONL per model | `probe/vision/run.py`, `results/` | Adopt. Since `e336a51` a result is reused only if it was scored on the same images and prompt, and a setup fault stops the run instead of being recorded. |
| Script baselines | A deterministic instrument beside the models when it can win | `baselines.py`; the `measure` column in REPORT.md | Adopt for a hand-landmark script if one installs under 100 MB. A learned detector (SAM 3) is not a baseline; see D5. |
| A model's read in the image eval | One closed question through plain `see`, never deciding people or style | `probe/imagegen/checks.py` `check_vlm`; doc 12 | Kept until D7's bar is met. |
| Trust level of an eval check | Each check type declares its level; only deterministic instruments are "measured" | `checks.py` `LEVELS`, enforced at import since `e336a51` | Any new check type (SAM 3, a landmark script) declares its level when it is added. |
| Human labels | `run.py verdict` rows with free text | `probe/imagegen/run.py verdict` | Adopt for the photo-like tier. Each label names who made it. |
| Choosing the default model | A measured comparison, then the owner approves the switch | `config.sh:57-61`, `docs/reviews/20261022-model-comparison.md` | Adopt. Any default change is proposed with its numbers. |

**New precedent:** no case in the suite uses photo-like images with person-made labels. The suite's rule is truth from parameters, so the photo-like set stays a separate, smaller tier with a "labelled by" column, never mixed into the generated counts. It is still part of the D7 bar, because it is the only tier that shows the real failure.

## What must still be true afterwards

| Must still hold | Why | Check that would catch its loss |
|---|---|---|
| The existing 42 cases score as today for Qwen3-VL-8B | A prompt or route change could quietly hurt UI and text reads | `run.py --model mlx:...Qwen3-VL-8B --core --fresh`, then compare with the REPORT.md cells |
| `probe/vision/selftest.py` passes, including the new cases' own pass and fail replies | The harness is trusted only because each scorer is held to both sides | `.venv/bin/python probe/vision/selftest.py` |
| A drawn hand's truth matches what it shows | A generator bug would otherwise pass selftest (the review proved it) | `gen.py` raises when `count_digits` disagrees; mutation `fingers = digits` goes red (checked for `e336a51`) |
| `see --json` keeps its envelope (`ok`, `text`, `model`, `artifact`) | The image eval, fleet and other callers parse it | the `see --json envelope` rows in `scripts/verify.sh` |
| A plain `see` keeps its default model and fallback unless the owner approves a switch | Defaults were chosen on measured evidence | `git diff config.sh` is empty, or carries a dated owner approval |
| No MLX read runs beside a 7 GB+ Ollama model, through `run.py` or `see` | That combination once crashed the machine | `run.py` refuses; `see -m mlx:...` exits 12 with a stand-in `ollama ps` showing 9.1 GB (checked for `e336a51`); `scripts/mem-guard.py` unchanged |
| A vision read, or any learned detector, in the image eval gives at most `vlm-pass`, never `pass` | A model's read is not a measurement (CLAUDE.md hard rule 2) | `probe/imagegen/selftest.py`, 129 checks; `checks.py` refuses to load a check type with no level |
| Disk stays under 180 GB unless a named deletion comes first | The repo's disk ladder | `du -sh ~/.ollama/models ~/.cache/huggingface` before any pull |

## What to do, each with its check

| Id | Do this | Check |
|---|---|---|
| D1 | Done (`31017ef`, truth check `e336a51`). HF1 counts, HF2 asks "normal?", on drawn hands with 3 to 7 digits. | selftest 26/26; 280 hands over 2-8 digits all pass the pixel count |
| D1b | Done (`fec4473`): stub, together and uneven shapes on seeds 6-11, HF1n neutral case, twelve seeds. Qwen3-VL-8B under the neutral wording answered 5 on both together hands (6, 7 digits). Original spec: make the drawn hands fail the way klein hands fail: a short stub digit, uneven lengths, a digit partly behind its neighbour, fingers held together, thumb across the palm. Truth counts a digit when the pixel counter sees it; the counter's size floor is set with these shapes. Ask HF1 in two wordings: the eval's ("counting the thumb") and the neutral one, as separate cases, so wording and vision are measured apart. | `gen.py` builds 12 seeds per case with the pixel count agreeing; at least one of the hard shapes fails for Qwen3-VL-8B under the neutral wording (if none does, the shapes are still too easy) |
| D2 | Add a style case: the same scene drawn by script in flat cel style, a watercolour-like wash and a photo texture, with truth from the parameter | selftest canned pass and fail |
| D3 | Scaffold done (`9e4b81b`): `labels.json` and `photo/` hold the 12 gating renders with truth empty, waiting for the owner. Original spec: build the photo-like tier from existing renders: baseline1 and round2 P1, P2, ST1-3 plus E/R photos. Each row names who labelled it. The rows that gate D7 (every P1 hand and every ST render) are labelled by the owner, because the main agent already judged those images and cannot be their second check. The rest may be agent-labelled with an owner sample of 5. | `labels.json` has `labelled_by` on every row; every gating row says `owner`; the report shows the tier apart |
| D4 | Measure the four installed models on the new cases with the current prompt, seeds 0-11 | `results/<model>.jsonl` rows for HF, ST and photo-like items; REPORT.md columns |
| D5 | Try the read methods one at a time on the best two models: neutral wording, enumerate-then-count, a crop to the hand, a hand-landmark script if one installs under 100 MB, and SAM 3 (MLX, about 0.7 GB) as a mask counter. SAM 3 is a learned detector, so in the image eval it enters as level `vlm`, never `measured`. Its pull waits on the disk step below. Each method runs through `run.py`, never through a plain-text `see` (that route answers counts with the blob counter, D6b). | one REPORT.md row per method over both tiers; the method that changes the pass count is named |
| D6 | Put the winning method in the read path that asks such questions: a `see` flag or an eval-side prompt, whichever the numbers favour | the D7 bar holds through the named path |
| D6b | Done (`308f402`): parts questions and single-object images go to the model; measure-check 37/37 with 5 router checks red before the fix; a plain `see` on the 4-digit hand now answers "Four." Original spec: stop the exact-first router answering a count of parts of one object with the blob count. At minimum the blob counter declines when it finds one object and the question names parts ("fingers", "legs", "petals"); the case is a plain-text `see` on an HF fixture. | a plain-text `see HF1/s0 "how many fingers?"` no longer prints "1 ... exact"; the measure lane stays 32/32 |
| D7 | Let the image eval use a vision read for hands or style only if all three hold: (a) at least 90% of HF and ST cases over seeds 0-11, with every digit count 3-7 present at least twice, reported with n and the 95% lower bound; (b) every owner-labelled P1 hand and ST render reads its true answer; (c) no "5" on any hand that is not 5, in either tier. Otherwise keep the person slot and record the measured reason in doc 12. | doc 12 table updated with numbers; `checks.py` level change only if all three hold |
| D8 | Rerun the 42 existing cases on the chosen read (parity) | parity rows above |
| D9 | Adversarial review of the new cases and scorers (a seat tries to make a wrong answer pass) | the reviewer's findings file and their dispositions |

## The interface

- `gen.py`: `hand(seed, rng, digits, shape)` with the D1b shapes; `count_digits(im, skin)` checks every hand. `style_scene(seed) -> image.png, truth {"style": "cel"|"wash"|"photo"}`. PIL to draw, numpy and scipy only for the pixel check.
- `score.py`: `_hf1` counts with `_int_cands`. `_hf2` reads yes/no against `normal`. `_st` maps synonyms (anime/cel/cartoon, watercolour/wash/painting, photo/photograph).
- `cases.json` and `CATALOG.md`: HF1 (eval wording), HF1n (neutral wording), HF2, ST4, with capabilities "anatomy count", "anatomy plausibility" and "style".
- `probe/vision/labels.json` holds the photo-like tier: `{image, question, truth, labelled_by, gates_d7, note}`. Scored by the same scorers and reported in its own section.
- No change to `bin/see`'s read path until D5 names a method that wins; D6b touches only the exact-first router.

## Order of work, and what this does not touch

1. D1b and D2, then D3's owner labels (a short owner step: count the digits on the P1 hands and name each ST style).
2. D4, then D5 (experiments), then D6, D6b and D7 (decide), then D8 (parity), then D9 (review).
3. Commit and push after each verified step, under the repo's standing rule.

Not touched: `see --ui`, `see diff`, the OCR lane, the default model unless numbers justify a switch, and the image-gen stack.

**Chicken and egg.** The tool under test cannot label its own test images. Drawn hands carry their truth by construction and now prove it from their pixels. The photo-like tier needs a labeller who is neither the model under test nor the agent that already judged those images, so its gating rows are the owner's.

**Disk.** 130 GB after the owner-approved deletion of the unused 54 GB `Qwen-Image-2512` cache (2026-11-30). D5's pulls (SAM 3, a landmark package) fit inside the ladder; any trial model is deleted when its decision is recorded.

## Who does what

| Stage | Lane | Model | Why |
|---|---|---|---|
| D1b-D3 generators, scorers, labels | main agent; owner for gating labels | opus | authoring stays with the main agent; labels need an independent eye |
| D4-D5 runs | local models via `run.py` | Qwen3-VL-8B, gemma4:26b, qwen3.6:35b, minicpm-v4.6, then SAM 3 | the subjects of the test |
| D9 review | one sub-agent | sonnet, medium effort | adversarial read of the new cases |
