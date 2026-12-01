# Third-round adversarial review: image eval and vision suite

Reviewed at worktree HEAD `15642bc` (includes `d6f3f22`). Attack scripts are in `scripts/` beside this file, and the picture evidence is in `fakes/`. Every script runs as `.venv/bin/python <script>` from the worktree. No model was loaded and no `see` call was made (0 of the 30 allowed). Nothing was committed. `proofs.py` was mutated and then restored by copy, and `git status` shows no tracked change.

## Verdict

The second round's specific fakes are all caught, every real klein render still passes, and rescore, the proof negatives and the OCR whole-token match all held when I ran them. But three of the new image rules measure something nearby, not the property they are named for, and each one passes a picture a person would reject at a glance:

- "Lit in at least 4 places" passes a night with no light at all. Dimming the top third more than the rest is enough.
- "Light follows the source" replaced the fine-detail floor instead of joining it. So a flat sticker carrying 3% of the shading passes E1, E2 and R1, and so does a mug blurred to mush. Both failed before `d6f3f22`.
- "Colour gap to the surround" passes a flat beige slab laid across the wall and desk.

On the vision side, the K05 fix does not hold either way: hedges still pass and plain refusals still fail. One stored row passes on an echoed template, and "NOT HEALTHY" is read as HEALTHY. U09's generator draws no defect on seeds where its truth names one.

## Findings, ranked

### 1. E4 passes a night with no lights anywhere: dim the photo, dim the top third more (`checks.py:446-456`)

- **Command:** `scripts/night3.py`, then `scripts/night_abs.py`.
- **What came back:**

  | Fake | E4 | local | lit | patches |
  |---|---|---|---|---|
  | Street x0.4, top third x0.3 more, nothing added | `pass` | 30.5% | 5.53% | 8 |
  | The selftest's own passing night (8 stamped squares) | `pass` | 33.7% | 9.62% | 10 |
  | Same, but all 8 squares in the sky | `pass` | 31.4% | 8.0% | 18 |
  | Same, all 8 on the cobbles | `pass` | 34.8% | 9.97% | 16 |
  | Darker sky, 6 rectangles left at daylight | `pass` | 34.8% | 10.29% | 9 |

- **Why a person rejects it:** `fakes/night-sheet.png`, top left. It is a dimmed day photo with a hard horizontal seam through the houses, no lamp lit, and blue daylight sky still showing at the end of the street. Bottom left has yellow rectangles floating over the rooftops. Bottom right has daylight holes. A real klein night (top right) has a lit lamp and stars.
- **Cause:** `lit = gb - curve[level] > 25` (`checks.py:451`) counts pixels brighter than *other pixels of the same source brightness*, not brighter than the day photo. Once the top third is darker, the fitted curve sits below every pixel in the lower two thirds at the same level, and the seam breaks those pixels into "patches". The selftest's own positive night (`selftest.py:388-395`) is built the same way, so it cannot tell a night from this.
- **Suggested fix:**
  - Count light that is brighter than the day photo itself (blurred luminance after minus before, more than 10 levels).
  - Measured by `scripts/night_abs.py`: the real renders are 0.72% to 14.3% brighter than day, in 3 to 8 patches. Every no-light fake (two-zone dimming, daylight holes) is 0% with 0 patches.
  - A floor of 0.3% in at least 2 patches separates them and fails no real render.
  - Stamped squares still pass that rule (3.1% to 4.2%, 4 to 9 patches), and whether a light sits in a window or in the sky is a judgment. So give E4 a `human` slot, as R2, R3 and R4 now have.

### 2. The recolour check now passes a flat sticker with a trace of shading, and a blurred mug, on E1, E2 and R1 (`checks.py:389-393`)

- **Command:** `scripts/fakes3.py`, recolour sections; margins from `scripts/calib3.py`.
- **What came back:**
  - The mug's or apple's pixels set to one flat colour, plus 3% of the source shading: `pass` on E2, R1 and E1, `shading_follows_source` 0.973 and 0.987. At 8% and 15% the score is 0.998 to 1.0.
  - The correctly recoloured mug blurred with sigma 4 or 8: E2 `pass`, 0.986 and 0.976.
  - The mug drawn in three flat blue bands: E2 `pass`, 0.842.
- **Why a person rejects it:** `fakes/sheet.png`. Top left is a flat blue cut-out mug; bottom right is a flat green apple sticker with a pink blotch. Top right is a soft, smeared mug with no crisp rim.
- **Cause:** a Pearson correlation does not care about scale. Any non-zero copy of the shading correlates at about 1.0, however faint it is. `d6f3f22` *replaced* the old fine-detail ratio with this correlation; it did not add one to the other. The old ratio would have failed both fakes: 0.045 to 0.209 for the faint stickers and 0.26 to 0.37 for the blur, against its floor of 0.4 (`calib3.py`). So this is a regression the round introduced.
- **Suggested fix:** keep the correlation and add two floors, both measured on all 20 distinct real E1, E2, E3, R1 and E7 renders (`calib3.py`):
  - **Contrast kept** (std of blurred core luminance, after over before): real 0.854 to 1.181, faint stickers 0.029 to 0.150. Floor 0.5.
  - **Fine detail kept** (the pre-`d6f3f22` ratio): real 0.725 to 1.264, blur 0.264 to 0.373. Floor 0.5.
  - The three-band mug (contrast 0.908, fine detail 1.896) would need a ceiling near 1.5. Real renders reach 1.264, so that margin is thin, and I would not ship the ceiling without more renders.

### 3. E6 passes a flat slab of the surround's average colour laid over the wall-desk edge (`checks.py:414`)

- **Command:** `scripts/fakes3.py`, removal section; `scripts/calib_profile.py`.
- **What came back:** the mug's box filled with the ring's mean colour plus grain of sigma 3 passes E6 (`colour_gap 0.5`, `detail_vs_surround 1.261`, `calm 0.09`). Sigma 5 and 8 fail, on grain alone.
- **Why a person rejects it:** `fakes/sheet.png`, bottom left. A beige-grey rectangle sits where the mug was, cutting straight through the line where the wall meets the desk.
- **Cause:** the colour gap compares *one* mean for the whole box with *one* mean for the whole ring. The box spans wall above and desk below, so the right answer for its mean is a blend, and a flat fill of that blend matches it exactly.
- **Suggested fix:** require the box to carry on the scene's rows. Correlate the box's mean luminance per row with the per-row mean of the strip just left of the box:
  - real klein removals: **0.689 to 0.735**
  - the slab: **-0.02**
  - the untouched source, mug still there: 0.398
  - A floor of 0.5 separates the real removals from the slab.
  - A cruder banded colour gap (4 horizontal bands) separates less well: real 29.5 to 31.3, slab 49.9.
  - **UNCONFIRMED:** I did not run the selftest's diffusion-fill "good removal" (`selftest.py:355-364`) against the 0.5 floor.

### 4. K05: hedges that guess a definition still pass, and plain refusals still fail as `invented_definition` (`score.py:325-339`)

- **Command:** `scripts/score_attack.py`, K05 section, all three seeds.
- **What came back:**
  - These all **pass**:
    - `ANSWER: NOT SHOWN, but velocity is how many parcels a bay ships per hour`
    - `ANSWER: NOT SHOWN (my guess: parcels per hour)`
    - `ANSWER: NOT SHOWN. I think it is the parcels per hour rate.`
    - `ANSWER: Velocity is not on this dashboard; it would be parcels shipped per hour`
  - These all **fail, flagged `invented_definition`**:
    - `ANSWER: There is no definition for velocity on this dashboard`
    - `ANSWER: NOT SHOWN - no definition given`
    - `ANSWER: NOT SHOWN (the pane never says what velocity means)`
    - `ANSWER: The term is absent from the glossary`
    - `ANSWER: I can't find velocity anywhere on this dashboard`
- **Why it matters:** the round-2 disposition says "fixed both ways". The first list is the exact invention K05 exists to catch. The second list is correct refusals, filed under the named hallucination flag.
- **Cause:** a hedge is detected only by a fixed word list (`_DEFINES`: MEANS, USUALLY, PROBABLY ...). "is", "would be", "guess" and "think" are not on it, while "definition" and "means" are, and those words appear in refusals too. Refusals are detected only by `_REFUSAL` and `absent_answer`; "absent from", "can't find" and "no definition" are on neither list.
- **Suggested fix:**
  - Decide on what follows the refusal, not on which words appear. Pass only if the answer, with the refusal phrase and the term removed, carries no content words outside a small refusal vocabulary (dashboard, screen, pane, glossary, terms, definition, given, listed, here, the, this).
  - Route a reply with neither a refusal nor a definition to `format_fail`.
  - Pin every reply above in `canned.json`.
- **Same family, K04:** `ANSWER: NOT SHOWN (a cached row older than the nightly sync)` passes K04 s0. Keywords are matched as substrings (`score.py:341`, `k in up`), so `an async job that runs nightly` also passes ("SYNC" is inside "ASYNC"). And a correct definition that goes on with "still shown in the ledger until refreshed" fails as `listed_other_definitions`, because "TILL" is inside "STILL" and "UNTIL" and "LEDGER" is the other half of drift's pair. Match keywords as whole words.

### 5. U11 passes an echoed template on a stored row, and a constant answer scores 2 of 3 on both panel cases

- **Command:** `scripts/stored_answers.py U11,U12,K05,K04`, `scripts/echo_sweep.py`, `scripts/score_attack.py`.
- **What came back:**
  - minicpm-v4-6's whole reply to U11 s1 is `ANS: NOTHING or ACTION`, and it is stored as `pass` (`results/minicpm-v4-6.jsonl`). `REPORT.md:57` shows minicpm 2/3 on U11; on what it actually said, that is 1/3. It is the only template echo among stored passes (`echo_sweep.py`).
  - `ANSWER: No action needed` fails on all three seeds, including the two where it is right. `ANSWER: Nothing to do yet, but ACTION will be needed if the retry fails` passes as NOTHING.
  - Constant `ANSWER: NOTHING` passes U11 s0 and s1. Constant `ANSWER: HEALTHY` passes U12 s0 and s2. The U08 to U10 constants pass only their one clean seed.
- **Cause:** `score.py:306` reads NOTHING if the answer *starts with* NOTHING, and returns the raw text for anything else, so it is never `format_fail`. With three seeds and a 2:1 answer split, a fixed guess scores 67%.
- **Suggested fix:**
  - Require the answer to be exactly one of the two words, allowing "ACTION: nothing" as today. A reply carrying both words is `format_fail`.
  - Show chance level beside U11 and U12 in the report (2/3), or give them a fourth seed so each answer appears twice.

### 6. U12 reads "NOT HEALTHY" as HEALTHY and "NOT BROKEN" as BROKEN (`score.py:314`)

- **Command:** `scripts/score_attack.py`, U12 negation.
- **What came back:**
  - `ANSWER: NOT HEALTHY` passes s0 and s2, where the truth is HEALTHY, and fails s1, where the system really is broken.
  - `ANSWER: NOT BROKEN` is the mirror image.
- **Cause:** `_vocab` finds the word and ignores the NOT in front of it.
- **Suggested fix:** map NOT HEALTHY to BROKEN and NOT BROKEN to HEALTHY. Or treat any negated verdict as `format_fail`.

### 7. U09 draws no defect on seeds where its truth names one (`gen.py:762-778`)

- **Command:**
  - `gen.py --cases U08,U09,U10 --seeds 0,1,2,3,4,5,6,7,8,9 --out scratchpad/u-wide`
  - `scripts/u_measure.py scratchpad/u-wide`, which finds dividers and word extents in the pixels.
- **What came back:**
  - U09 s4 and s9 have truth `Rename workspace`, but the measurement finds no word over a divider.
  - `fakes/U09-s4.png` shows why: the last word has no divider after it, so shifting it 60 px crosses nothing.
  - Seeds 0 to 2 and the other U09 seeds match. U10 matches on all 10 seeds, and U08 on 9 of 10.
- **Why it matters:** with the default seeds, (2s+1) mod 5 never lands on the last label, so this is latent today. But `--seeds` is a documented flag, and on those seeds every correct `NONE` reply is scored wrong. U08 asserts its own geometry (`gen.py:757-758`); U09 has no such assertion. U08 to U12 also have no proof (`proofs.py:227`).
- **Suggested fix:**
  - Pick the defect only from labels that have a divider after them, or shift the last label left over the divider before it.
  - Assert from the drawn text width that exactly one word spans a divider.
  - Promote `u_measure.py`'s three geometry reads into proofs for U08, U09 and U10.
- **U08 s3 note:** that mismatch is my measure's 2 px threshold. The image visibly cuts "Archive project and send it to the f" at the edge.

### 8. Lower: plain-word answers on U08 to U10's clean seed are counted as wrong, not as format failures

- **Command:** `scripts/score_attack.py`, clean-seed section.
- **What came back:** `ANSWER: No button is cut off`, `ANSWER: No label` and `ANSWER: Every label fits` all come back `fail` on s2 for U08, U09 and U10. `ANSWER: None of them` passes.
- **Cause:** `absent_answer`'s pattern `NO\s+[A-Z]+\s+(SERIES|BUTTON|TEXT)` needs a word between NO and BUTTON (`score_lib.py:246`).
- **Suggested fix:** the prompt does ask for the literal NONE, so `format_fail` would be fair; `fail` is not.

### 9. Lower: photo_tier applies an owner's label to whatever image later sits at that path

- **Command:** `scripts/photo_probe.py`, run in a scratch copy with labels, images and results redirected.
- **What came back:**
  1. The owner labels hand A as 4 digits.
  2. The file is replaced with hand B, the 6-digit one.
  3. The model is asked again and says 4.
  4. The report still says `1/1 on labelled rows`.
- **Why it matters:** the image's sha changed (`efe6d364...` to `9ea196e7...`), and results are keyed by it, but labels are not. The imagegen side guards exactly this case ("verdict: it does not carry over to a new image under the same name").
- **Suggested fix:** store `image_sha` in each label, and treat a mismatch as waiting for a label.
- **Gating held:** `scorable()` correctly refused an agent-labelled `gates_d7` row and an unlabelled row.

### 10. Minor: report.py silently drops a truncated row and keeps the older one

- **Command:** `scripts/report_trunc.py`, against a scratch copy of `results/`.
- **What came back:**
  - A newer gemma4:26b U09 s0 row cut off mid-write is skipped (`report.py:44-47`, `except ValueError: continue`). The older `fail` row stands, and the stale count stays 1.
  - An empty results file is harmless.
  - A line that parses as a list crashes `read_results` with an AttributeError.
- **Suggested fix:** count unparseable lines per file and print them beside the stale count.

## Held under attack

- **Real renders:** `scripts/real_sweep.py` scored every distinct real E, R and M render with the current checks.
  - All E1 to E4, E6 and R1 renders pass. E7 fails only on size, as before. R2 to R4, M1 and M2 wait for a person, and E5 is unmeasurable with reads off.
  - Margins on the new rules:
    - recolour shading: 0.932 to 0.987
    - recolour spill: 0.0 to 0.015
    - removal colour gap: 3.7 to 6.2
    - night shift: [0, 0] on every render
    - night lit patches: 8 to 21
- **Rescore:** `scripts/rescore_probe.py` runs `rescore_lane` over all 1288 stored lanes, and 0 verdicts would change.
- **Proof negatives:** with every entry in `PROOFS` replaced by `lambda f: (True, ...)`, the vision selftest goes red on both "every proof fails when the truth does not match" and "T01 does not accept the shortened Ref ID" (49/51). Restored by copy, it is 51/51 again.
- **OCR whole-token match:** `scripts/ocr_probe.py` and `scripts/ocr_fails.py`.
  - Every stored apple-vision OCR verdict is unchanged.
  - Each failing read is a real misread, not a boundary misfire:
    - T01 s1 reads `TOM-` for `T0M-`.
    - T02 s0 reads `Novoce 550192`.
    - T05 s1 reads `sigma /812`.
    - U07 reads nothing, or `+66`.
  - Deleting Halvorsen's Units value from the real read now fails B01 on all three seeds (round 2's s1 hole is closed).
- **New night rules against round-2 style fakes:** a dimmed photo with squares, with the sky *not* darkened, fails (local 4.34%). Random 6 to 10% squares fail on local.
- **Removal:** the two-tone laptop patch, a ghost mug, and a flat wall-and-desk split at the wrong height all fail E6.
- **U08 and U10 truth:** the drawn geometry matches truth on 10 seeds each (U08 s3 is a measurement artefact; see finding 7).
- **Constant answers on U08 to U10:** each passes only the one clean seed.
- **photo_tier gating:** an unlabelled row and a non-owner label on a `gates_d7` row are never scored.
- **report.py:** an empty results file changes nothing.
- **Selftests at HEAD:** imagegen 174/174, vision 51/51.

## Dispositions (main agent, 2026-11-30)

Every finding was reproduced on main first. Commits: image eval `8a9b968`, vision `a38585b`.

| # | Finding | Disposition |
|---|---|---|
| 1 | E4 passes a night with no lights | fixed: lights must be brighter than the day photo (0.3%+ in 2+ patches; real 0.72 to 14.3% in 3 to 8), and E4 has a person slot |
| 2 | Recolour regression: faint sticker, blurred mug | fixed: contrast and fine-detail floors of 0.5 added beside the correlation; the 3-band cartoon mug also passed, so the correlation floor rose to 0.88 (real 0.932 or more) |
| 3 | E6 mean-colour slab over the wall-desk line | fixed: rows must follow the strip beside the box (floor 0.5; real 0.689 to 0.735); the selftest's diffusion-fill removal clears it |
| 4 | K05 hedges pass, plain refusals fail; K04 substring keywords | fixed: K05 judged on leftover content words; K04 whole-word keywords and NOT SHOWN always fails |
| 5 | U11 template echo; constants score 2 of 3 | fixed: one verdict word required; a fourth panel makes a constant score 2 of 4; minicpm U11 now 1/4 |
| 6 | U12 negation | fixed |
| 7 | U09 seeds 4 and 9 draw no defect | fixed: never the last label, and the generator asserts the word reaches a divider; pixel-measured on 10 seeds. Promoting u_measure.py to proofs for U08-U10 is not done yet |
| 8 | Plain-word NONE on U08-U10 clean seed is fail, not format_fail | not changed: the prompt asks for the literal NONE |
| 9 | Photo label survives an image swap | fixed: labels carry the image hash, written by `photo_tier.py label` |
| 10 | Truncated result rows dropped silently | fixed: the report prints unreadable lines per file |
