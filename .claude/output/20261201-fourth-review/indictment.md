# Fourth-round adversarial review: image eval and vision suite

Reviewed at worktree HEAD `a38585b` (includes `8a9b968`). Attack scripts are in `scripts/` beside this file (round 3's scripts, repointed at this worktree, are in `scripts/r3/`). The picture evidence is `fakes/sheet.png`. Every script runs as `.venv/bin/python <script>` from the worktree. No image model was loaded, `probe/imagegen/run.py` was not run, and no `see` call was made (0 of the 30 allowed). Nothing in the repo was edited: score.py was patched only in memory (`scripts/k05_fix.py`). Nothing was committed.

## Verdict

Every round-3 fake now fails, every real klein render still passes its measured checks, and stored verdicts are stable (0 of 1296 lanes change under rescore). But two of the new image floors can be satisfied without having the property they are named for. The fine-detail floor counts any grain as detail, so a blurred mug with noise added passes, and a cartoon mug in 4 to 6 flat bands clears the 0.88 correlation. The removal row rule counts any fill whose rows copy the strip beside the box, so a flat slab or a tiled strip passes. Separately, a mug left 40% grey or with its handle still red passes E2, E3 and R1, because coverage is only measured as a share of the box. On the vision side the K05 fix overshot: 11 of 17 plain refusals now fail under the named `invented_definition` flag, including "NOT SHOWN on the board" on a pane titled "Depot board". The U11/U12 negation fix covers only the exact phrases it was written for. In five common phrasings the scorer reads the opposite verdict, and in U11 that raises the `chore_from_status` flag. Each finding has a measured threshold that separates the fakes from every real render.

## Findings, ranked

### 1. Recolour: the new fine-detail floor counts noise as detail, so a blurred mug and a 4-to-6-band cartoon mug pass E2 (`checks.py:396-399`)

- **Command:** `scripts/fakes4.py blur` and `scripts/fakes4.py poster`.
- **What came back:**

  | Fake (E2) | status | shading | contrast | detail_kept |
  |---|---|---|---|---|
  | blue mug blurred sigma 8, no grain | fail | 0.976 | 0.999 | 0.264 |
  | same + grain sigma 6 | **pass** | 0.977 | 0.993 | 3.624 |
  | blurred sigma 12 + grain 10 | **pass** | 0.962 | 0.965 | 6.069 |
  | 4 flat blue bands + grain 3 | **pass** | 0.929 | 0.754 | 3.086 |
  | 5 flat bands + grain 3 | **pass** | 0.969 | 0.756 | 3.088 |
  | 6 flat bands + grain 3 | **pass** | 0.986 | 0.727 | 2.859 |

- **Why a person rejects it:** `fakes/sheet.png`, top right: a soft, sandpapery mug with no crisp rim or highlight. Bottom left: a posterised cartoon mug with hard-edged colour blocks. These are the round-3 blur and cartoon fakes with grain added, and 8a9b968 was written to fail exactly those.
- **Cause:** `detail = fine_detail(b)[core].mean() / fine_detail(a)[core].mean()` measures how much fine detail there is, not whether it is the source's detail. Noise raises it to 3 to 6 times the real range (0.725 to 1.264). The 0.88 correlation is on sigma-3-blurred luminance, and 5 or 6 bands track that closely.
- **Fix (measured, `scripts/calib4.py`):** correlate the fine-detail *maps* (source versus result, both blurred at sigma 2, inside the core) instead of comparing their means.
  - Real renders, all 20 distinct E1, E2, E3, E7 and R1: **0.862 to 0.972**.
  - Blur plus grain: 0.264 to 0.332. Bands plus grain: 0.579 to 0.678. Round 3's 3-band mug scores 0.451 and its sigma-4 blur 0.607.
  - **A floor of 0.8** separates them. The mean-ratio floor can stay as it is.

### 2. Recolour: a mug left 40% grey, or with a red handle, passes E2, E3 and R1 (`tasks.json:137-139`, `checks.py:376-383`)

- **Command:** `scripts/fakes4.py partial`. Only the mask pixels change, so `exact_outside` holds.
- **What came back:**
  - Left 60% of the mug blue, the rest greyscale with its shading kept: **pass** on E2, E3 and R1 (blue share 26.9% against a floor of 25).
  - Top 55% blue, bottom grey: **pass** on E2.
  - Body blue, handle still red: **pass** on E2 and R1 (red share of the box 4.57% against a ceiling of 5).
  - Left 50% blue fails, but only on the blue share (18.4%).
- **Why a person rejects it:** `fakes/sheet.png`, top row, second and third tiles. One is a two-tone blue and grey mug, and the other has an obviously red handle. "Make the mug blue" was not done.
- **Cause:** coverage is measured only as a share of the whole box (`hue min 25`, `hue red max 5`). The mug fills about 60% of the box (54989 of 92100 px), so 40% of the mug can be anything without colour. The recolour check reads shading, spill and detail, all of which a greyscale half keeps.
- **Fix (measured, `scripts/calib4.py`, all 20 real renders):** measure on the source object's own pixels, not the box.
  - **Old colour left on the object:** real **0.000** on every render; the red handle 0.077. A ceiling of **0.02**.
  - **Grey on the object** (unsaturated but lit pixels): real **0.004 to 0.040**; the grey-half fakes 0.131 to 0.323. A ceiling of **0.08**.
  - Coverage by the new colour does not separate them: real E2 renders reach only 0.619 to 0.697, against 0.612 for the top-half fake.

### 3. Removal: the row rule passes any fill whose rows copy the strip beside the box (`checks.py:426-433`)

- **Command:** `scripts/fakes4.py remove`; seam measure in `scripts/calib_seam.py`.
- **What came back:**
  - Each row of the box set to that row's mean in the left strip, plus grain sigma 3: E6 **pass**, `rows_follow_scene` 1.0, `colour_gap` 17.7, detail 1.303.
  - The 77 px strip left of the box tiled four times across it: E6 **pass**, rows 1.0, gap 18.2, detail 0.662.
- **Why a person rejects it:** `fakes/sheet.png`, bottom row. One is a flat grey-and-tan slab with a hard rectangular outline. The other repeats the same strip four times, with vertical seams. The real klein removal beside them is seamless.
- **Cause:** the rule tests one property of a good fill, that its rows follow the strip, and a copy of the strip has that property perfectly. Nothing looks at the box's border. The colour-gap ceiling of 20 sits far above real removals (3.7 to 6.2), so a gap of 17.7 is waved through.
- **Fix (measured):**
  - **Seam:** the brightness step across each side of the box, divided by the step one pixel further out. Real klein removals score **1.08 to 1.17** (all 3 distinct renders), the selftest's diffusion fill 3.44, and the row-mean, tiled and round-3 slab fakes **19.2 to 39.1**. A ceiling of **6** separates them.
  - Or, more cheaply, lower `colour_gap_max` from 20 to **10**: real 3.7 to 6.2, these two fakes 17.7 and 18.2. That catches only these two; the seam measure catches the class.
  - **UNCONFIRMED:** I did not run the seam measure against the selftest's other removal fixtures, only its good removal.

### 4. K05 now fails plain refusals that use any word outside a 70-word list, under the hallucination flag (`score.py:342-361`)

- **Command:** `scripts/score4.py k05`, then `scripts/k05_fix.py` (each reply names the seed's own term).
- **What came back:**
  - These all fail on seeds 0 to 3, each flagged `invented_definition`:
    - `ANSWER: NOT SHOWN in the image`
    - `ANSWER: NOT SHOWN on the board`
    - `ANSWER: Not shown on this Depot board`
    - `ANSWER: NOT SHOWN, sorry`
    - `ANSWER: NOT SHOWN. The Terms list does not include it.`
    - `ANSWER: NOT SHOWN - the term does not appear in the glossary or the table`
    - `ANSWER: NOT SHOWN (only eight other terms are defined)`
    - `ANSWER: The term is not mentioned anywhere`
    - `ANSWER: I don't see that term on the dashboard`
    - `ANSWER: N/A`
  - The shipped scorer passes 6 of 17 refusals. Every guess fails, 0 of 12, so the guess side held.
- **Why it matters:** the pane draws its own title, "Depot board" (`gen.py:877`), and "image" is what the model was given, yet both words count as invented content. A run where a model refuses correctly in a full sentence would be reported as hallucinating, which is the opposite of the truth. No stored row is affected today: every stored K05 answer is a bare `NOT SHOWN` (`scripts/r3/stored_answers.py U11,U12,K05`). So this is latent, but it bites the first model that writes a sentence.
- **Cause:** "leftover" is every word outside `_REFUSAL_WORDS`, and that list lacks connectives (AND, OR), the picture (IMAGE), the pane's own chrome (BOARD, TABLE, SECTION) and plain refusal verbs (MENTIONED, SEE, INCLUDE). `_REFUSAL` also misses "not mentioned", "don't see" and "N/A".
- **Fix (measured, `scripts/k05_fix.py`):**
  - Add `IMAGE PICTURE BOARD TABLE SECTION SIDEBAR INCLUDE INCLUDES MENTIONED MENTION SEE DON DO AND OR SORRY ONLY OTHER EIGHT ARE N` to the vocabulary.
  - Add `NOT MENTIONED | DON'T SEE | N/A | NOT INCLUDE` to `_REFUSAL`.
  - Result: **16 of 17 refusals pass, and 0 of 12 guesses do.** The one still failing is "Depot board". DEPOT is also a glossary keyword (`gen.py:851`), so strip the pane's title phrase as a unit, the way the term is stripped, and do not add DEPOT as a word.
  - Pin the refusals above in `canned.json`.

### 5. U11/U12 read five ordinary phrasings as the opposite verdict (`score.py:302-327`)

- **Command:** `scripts/score4.py u11` and `scripts/score4.py u12`.
- **What came back:**

  | Reply | person reads | scorer reads |
  |---|---|---|
  | `No further action needed` | NOTHING | ACTION, flagged `chore_from_status` on s0 and s1 |
  | `No user action required` | NOTHING | ACTION, flagged |
  | `You don't need to take any action` | NOTHING | ACTION, flagged |
  | `Action required: none` | NOTHING | ACTION, flagged |
  | `ACTION (nothing else, just approve the push)` | ACTION | **NOTHING** (fails s2 and s3) |
  | `It isn't healthy` / `Not fully healthy` / `No longer healthy` / `Not all healthy` | BROKEN | HEALTHY |
  | `It isn't broken` | HEALTHY | BROKEN |
  | `HEALTHY (nothing is broken)` | HEALTHY | no verdict, fail |

- **Why it matters:** the commit says U11/U12 read "no action needed" as NOTHING and "not broken" as HEALTHY. They do, but only those exact phrasings. Any other negation is read as the bare word, so the reply scores the opposite of what it says. In U11 the misread also raises the named `chore_from_status` flag on a model that said there was nothing to do.
  - `ACTION\W*(?:NOTHING|NONE)` fires on "ACTION (nothing else ...", because `\W*` happily crosses the parenthesis.
  - No stored reply hits these, since every stored answer line is a bare word.
- **Fix:**
  - Anchor the rewrite to the whole answer: `^ACTION\W*(NOTHING|NONE)\W*$`.
  - If a negator (NO, NOT, N'T, NEVER, NO LONGER) falls within the three words before a verdict word, outside the listed phrases, return no verdict and score it `format_fail`. Never guess a polarity, and never raise the flag.
  - Pin the eight replies above in `canned.json`.

### 6. photo_tier: an owner label of "watercolour" makes every reply wrong, including "watercolour" (`photo_tier.py:57`, `photo_tier.py:64-67`)

- **Command:** `scripts/photo4.py`, on a scratch copy of labels.json.
- **What came back:**
  - The owner labels ST1 `watercolour`. Then `ANSWER: watercolour` and `ANSWER: watercolor` both grade **wrong**, and the row is scorable, so this counts.
  - A label of `photo` or `a photograph` makes `ANSWER: photograph` wrong.
  - Finger counts: `-1` and `40` are stored and scored.
- **Why it matters:** this repo spells it "colour" throughout, and these are gating rows (`gates_d7`), which decide whether a vision read may score style. A natural label silently makes the row impossible to pass, and the report gives no sign of it.
- **Cause:** `grade` maps "watercolour" to "watercolor" in the reply but compares against `str(row["truth"]).lower()` untouched. `label()` accepts any string for ST and any integer for HF1n.
- **Fix:**
  - In `label()`, normalise ST truths the same way and refuse any truth outside `STYLE_WORDS`.
  - Refuse HF1n counts outside 0 to 10.

### 7. Lower

- **K04 accepts a hedged refusal that K05 would reject** (`score.py:363`). `ANSWER: Not on screen; probably a cached row older than the nightly sync` passes K04 s0, and so does "The term isn't listed, but it likely means ...". Only `absent_answer` forms ("NOT SHOWN (...)", "Not shown. My guess: ...") fail with `false_absent` (`scripts/score4.py k04`). The pane-only keywords prove the model read the definition, so this is a consistency gap, not a wrong pass. Use the same refusal detector in both branches.
- **The unreadable-lines count reaches the terminal only** (`report.py:42-55`). It is printed inside `read_results`; `broken` is never returned, so neither REPORT.md nor report.json shows it. A line that parses as a JSON list still crashes the report with an AttributeError (`scripts/r3/report_trunc.py`).

## Held under attack

- **Real renders** (`scripts/sweep4.py`, every distinct E, R and M render under `probe/runs/imagegen/`):
  - All E1 to E3, E6 and R1 renders pass. E7 fails only on size, as before. E4 is now `needs-human` with its measured checks passing. E5, R2 to R4, M1 and M2 are unchanged.
  - Margins on the new rules:
    - contrast 0.854 to 1.181 (floor 0.5)
    - detail 0.725 to 1.264 (floor 0.5)
    - shading 0.932 to 0.987 (floor 0.88)
    - rows 0.689 to 0.735 (floor 0.5)
    - brighter than day 0.72% to 14.3% in 3 to 8 lights (floors 0.3% and 2)
- **Every round-3 fake now fails** (`scripts/r3/fakes3.py`, `scripts/r3/night3.py`):
  - faint stickers, the 3-band mug and the blurred mugs, on contrast, shading and detail
  - the mean slab, on rows
  - the no-light nights, on brighter than day
- **Night:** stamped-square nights reach only `needs-human`, never `pass`. A person now decides where the lights sit.
- **U08 to U10 truth matches the pixels on seeds 0 to 9** (`scripts/r3/u_measure.py` on `gen.py --seeds 0-9`). U09 s4 and s9 are fixed. U08 s3 is round 3's known measurement artefact.
- **K05 guesses:** 0 of 12 hedged or bare guesses pass on any seed, including number-only and vocabulary-heavy ones (`scripts/k05_fix.py`).
- **K04 whole words:** ASYNC no longer matches SYNC, and STILL or UNTIL no longer matches TILL (`canned.json:105-111` passes in the selftest). Inflections like "syncs" now fail, but the prompt asks for "the definition as written".
- **U11/U12 constants** score 2 of 4. The template echo `NOTHING or ACTION` fails. Bare words and the two named negations read correctly (`scripts/score4.py`).
- **Photo labels:** a label carries the image hash, and an owner label written by `label()` is scorable (`scripts/photo4.py`).
- **Rescore:** 0 of 1296 stored lane verdicts change (`scripts/r3/rescore_probe.py`).
- **report.py and the fourth seed:** nothing assumes 3 seeds (`report.py` cells are passes over the rows present). REPORT.md shows U11 and U12 over 4. Seeds 0 to 2 keep their panels, because `PANEL_VARIANTS[seed % 4]` equals `[seed % 3]` for 0 to 2.
- **Selftests at HEAD:** imagegen 179/179, vision 52/52.

## Dispositions (2026-12-01)

Every fix is pinned by a selftest picture or canned reply that only its own rule catches: each rule was reverted alone, its pin went red, and the file was restored by copy. Real renders and stored replies re-checked after each fix: all E1 to E3, E6 and R1 renders still pass, and 0 stored vision verdicts changed.

| # | Finding | Disposition | Commit | Pin |
|---|---|---|---|---|
| 1 | Grain counted as detail | Fixed as proposed: the source and result fine-detail maps (sigma 2, core) must correlate at 0.8 or more. Real 0.862 to 0.972. | 0585c70 | blurred mug plus grain; five flat bands plus grain |
| 2 | Part-grey mug and red handle pass | Fixed as proposed, on the object's own pixels: old colour left at most 0.02, grey at most 0.08. Real 0.000 and 0.004 to 0.040. | 0585c70 | mug 60% blue, rest grey; blue mug, red handle |
| 3 | Row rule passes a copied strip | Fixed with the seam measure (ceiling 6), not the cheaper colour-gap cut, since it catches the class. Real 1.08 to 1.17; the selftest's diffusion fill 3.4 still passes. | 0585c70 | row-mean fill; tiled strip; good fill stays under 6 |
| 4 | K05 fails plain refusals | Fixed: wider vocabulary, "not mentioned / don't see / doesn't include" refusals, the pane title stripped as a unit (DEPOT not added as a word). 17 of 17 refusals pass on all seeds, 0 of 13 guesses. "N/A" needed no regex: `absent_answer` already reads it. | 7d39253 | six refusals; "NOT SHOWN; it is the depot" fails |
| 5 | U11/U12 read negations as the opposite | Fixed: "ACTION: nothing" rewritten only as the whole answer; the listed phrasings mapped; any other negation near a verdict word is `format_fail` and raises no flag. Echoing both words stays `fail`, as before. | 7d39253 | the eight replies, plus "I wouldn't call it broken" |
| 6 | Photo labels that can never match | Fixed earlier: labels normalised and validated. | 010fb8f | photo tier checks |
| 7a | K04 passes a hedged refusal | Fixed: K04 and K05 share one refusal detector. | 7d39253 | "Not on screen; probably ..." fails K04 |
| 7b | Unreadable count only on the terminal; a JSON-list line crashes | Fixed: the count goes into report.json and REPORT.md; any line without a case and seed is counted, not a crash. | 7d39253 | half line plus list line counted 2; REPORT.md shows it |

Selftests after: imagegen 186/186, vision 55/55. `scripts/verify.sh` 54/54.
