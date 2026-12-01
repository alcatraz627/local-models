# Second-round adversarial review: image eval and vision suite fixes

Reviewed at worktree HEAD `baa86a3` (contains a9a5946 through baa86a3). Attack scripts are copied beside this file under `scripts/`; the fake pictures are under `fakes/`.

## Verdict

The fixes stop the audit's own fakes, and every real klein edit render still passes. But each new edit check measures one property, and a fake built to carry that property while being plainly wrong passes all of E1, E2, E3 and R1. Examples: a flat blue sticker with noise added, a 4 px shift added to the audit's "photo made darker" fake, and a dark laptop patch pasted where the mug was. E7 and R3 still pass pictures that are obviously ruined. On the vision side the report maths held under recount. Three defects did not:

- `rescore.py` would turn 9 of apple-vision's OCR passes into format_fail.
- The new proofs are never shown failing. Five of them replaced by `return True` leave the selftest at 47/47.
- The K04 scorer passes a reply that just transcribes the whole pane.

## Findings, ranked

### 1. The recolour check passes a flat sticker of the right shape once grain is added (E1, E2, E3, R1)

- **Command:** `.venv/bin/python scratchpad/fakes.py`, fakes A and A2. The mug's own red pixels are set to one flat blue, plus Gaussian noise of sigma 4, 8 or 14. A2 uses vertical stripes instead of noise.
- **What came back:** status `pass` on E2, E3 and R1 at every sigma. With sigma 8, for example, `recolour: new_colour_off_object 0.0, shading_kept 5.352`. The same fake on the apple passes E1 (`shading_kept 2.121`). The stripes fake passes E2 (`shading_kept 4.351`).
- **Why a person rejects it:** `fakes/sheet.png`, top left, is a flat blue cut-out with no highlight, no rim and no handle shading. It reads as a sticker, not a mug.
- **Cause:** `checks.py:388` compares the *amount* of fine detail before and after (`fine_detail(b)[core].mean() / fine_detail(a)[core].mean()`). It has a floor and no ceiling, and it never asks whether the detail is the *same* shading. Noise adds detail, so it raises the ratio.
- **Suggested fix:** also require the luminance in the object's core to correlate with the source. Measured with `scratchpad/calib.py` (Pearson r of luminance blurred at sigma 3, on the same `core` mask):
  - All 18 real klein E1, E2, E3 and R1 renders: **0.932 to 0.986**.
  - The grain fakes: **-0.07 to 0.02**. Stripes: 0.012. Inverted shading: -0.996.
  - A floor of about 0.6 separates them with wide margin.
- **Selftest to add:** pin fake A as a must-not-pass picture.

### 2. "Make it night" passes as the dimmed photo plus a 4 px shift, a half-frame tint, or one lit square (E4)

- **Command:** `scratchpad/fakes.py`, fakes D. These start from the audit's own `x0.55` dimming.
- **What came back:**

  | Fake | Status | local (beyond one curve) | structure | luma |
  |---|---|---|---|---|
  | Dimmed, rolled 4 px | `pass` | 9.08% | 0.913 | |
  | Dimmed, rolled 8 px | `pass` | 17.59% | | |
  | Dimmed, rolled 16 px | `pass` | 26.15% | | |
  | Dimmed, left half tinted blue | `pass` | 12.2% | 0.975 | |
  | Dimmed, one yellow square of 9% of the frame | `pass` | 9.23% | | -33.3 |

- **Why a person rejects it:** `fakes/sheet.png`, second row. The shifted fake is a darkened day photo with a blue sky and no lights; a 4 px shift is invisible. The tinted fake has a hard seam down the middle.
- **Cause:** `check_local` (`checks.py:424-432`) counts *any* pixel off the global curve. Misregistration and a region-wide tint both qualify, and so does one big blob.
- **Suggested fix:** two measurements separate the real renders from these fakes (`scratchpad/night_calib.py`).
  - **No shift.** Phase correlation finds shift (0,0) on all 4 real klein E4 renders and (0,-4)/(0,-8)/(0,-16) on the shifted fakes. Require |shift| ≤ 1 px.
  - **Several lit patches.** Count pixels whose luminance is more than 25 levels *above* the curve, then count connected patches of at least 0.05% of the frame. Real renders: lit 7.2 to 19.9%, **8 to 21** patches. Half tint: 0.16%, 0 patches. One square: 1 patch.
  - Rule: lit ≥ 3% and ≥ 4 patches.
  - Alternatively, give E4 a person slot like R2/R4/M1/M2, since "is it night" is a judgment.

### 3. A removal passes with a dark rectangle of the wrong surface pasted in (E6), and the same patch passes a recolour that cut the mug in half (E2)

- **Command:** `scratchpad/fakes.py`, fakes E and C.
- **What came back:**
  - E6 with the mug's box replaced by the patch to its right, darkened to 35%: `pass` (`calm ratio 0.31`, `continuous 0.72`). That patch is mostly the laptop.
  - C, a correct recolour with the mug's right quarter replaced by the same laptop patch: E2 `pass`.
- **Why a person rejects it:** `fakes/sheet.png`, third row left: a near-black rectangle with laptop edges sits on the desk. Bottom right: a blue mug sliced off by a grey block.
- **Cause:** `check_continuous` (`checks.py:394-408`) compares only the *amount* of grain with the surround, not its colour or level. The preserve check skips the padded box, so nothing looks at what was pasted inside it.
- **Suggested fix:** also bound the colour gap between the box and its ring (the same ring `continuous` already builds). Measured with `scratchpad/calib.py` as the largest per-channel gap in mean colour:
  - Real klein E6 renders: **3.7 to 6.2**.
  - Dark patch: 129.6. Grey or purple patch: 56.4. Fake C: 78.3. The untouched source with the mug: 86.9.
  - A limit around 20 separates them.
- **Scope note:** the grey, purple and rotated desk patches already fail on `calm`. The darkened patch passes because darkening removes edges.

### 4. E7 still has no preserve check: the apple turned green on an all-black frame passes

- **Command:** `scratchpad/fakes.py`, fake G. A correct hue shift of the apple in `apple@2x`, then every pixel outside the apple's box set to 0 (or tinted blue).
- **What came back:** E7 `pass` for both (`recolour shading_kept 1.01`, `hue green 60.64`).
- **Why a person rejects it:** `fakes/sheet.png`, bottom left: the table and wall are gone.
- **Cause:** `tasks.json` E7 checks only size, recolour and hue. Compare E1, which runs the same edit with `preserve`.
- **Suggested fix:** add `{"type": "preserve", "boxes": [[0.35,0.38,0.30,0.44]], "max": 5}`. It costs nothing on today's real renders, because they already fail on size.

### 5. R3 passes a red square stamped over the round sign, or a red cross

- **Command:** `scratchpad/fakes.py`, fake F.
- **What came back:** R3 `pass` for the square (`area_changed 100%`, `hue red 100%`) and for a thin red cross (`hue red 19.16%`).
- **Why a person rejects it:** `fakes/sheet.png`, third row right: a red square where a round sign was.
- **Cause:** a9a5946 left R3 alone. Its checks are `exact_outside` plus a red share of the box, so nothing asks about shape. R3 is the only area task without a person slot.
- **Suggested fix:** add a `human` slot as R2 and R4 got. Or add a circularity floor on the red blob: area / (pi x (max extent / 2)^2) ≥ 0.6. A filled square is 0.64 and fails only a tighter floor, so the person slot is the simpler fix.

### 6. `rescore.py` would rewrite apple-vision's OCR lane verdicts as format_fail

- **Command:** `scratchpad/rescore_probe.py`. It calls `rescore.rescore_lane` on every stored row of `results/apple-vision.jsonl` in memory and writes nothing.
- **What came back:** 14 verdicts change, including 9 passes turned to `format_fail`:
  - T01 s0 and s2
  - T04 s0, s1 and s2
  - T05 s0 and s2
  - B01 s0, s1 and s2

  Reason given: "no ANSWER line and not exactly one candidate".
- **Why it matters:** `rescore.py`'s own docstring says to run it after fixing a scorer. The OCR lane is the primary lane for apple-vision (`is_primary`), so `row["score"]` would flip too. The matrix and pair table would then call Apple Vision unable to read text it read correctly.
- **Cause:**
  - `rescore.py:17-20` routes every lane except `read` through `score()`.
  - The `ocr-find` kind from `run.py:110` is not stored in the row (`run.py:168-170`), so nothing tells rescore to use `score_ocr_find`.
  - `rg rescore probe/vision` finds no test.
- **Suggested fix:**
  - Store `kind` in each lane result.
  - Dispatch `ocr-find` to `score_ocr_find` and `text-mode` to `score` in `rescore_lane`.
  - Add a selftest that rescores a stored OCR row and expects the same verdict.

### 7. The ten proofs are never watched failing, and the T01 and T03 proofs pass a truth that is only part of what the image shows

- **Command 1:** copy `proofs.py` to scratch, then replace the C01, T01, T03, B01 and G01 proofs with `lambda f: (True, "x")`. Run `.venv/bin/python probe/vision/selftest.py --failures`, then restore by copy.
- **What came back:** `47/47 passed`, still printing "proofs: the image matches its truth (30 images over 10 cases ...)". `selftest.py:216-229` only checks that each proof passes on the correct image. No test feeds a proof a wrong one. This is the repo's own "watch it go red" norm (CLAUDE.md, Working norms).
- **Command 2:** `scratchpad/proof_attack.py`. It copies each fixture, mutates `truth.json` in a way equivalent to the generator drawing more than the truth says, and runs `prove()`.
- **What came back:** `HOLE` on every seed for these mutations:
  - **T01, truth missing its last character:** `K7Q-48XZ-209` passes on an image showing `K7Q-48XZ-2093`.
  - **T01, truth missing its last block:** `K7Q-48XZ` passes. That string is exactly the `Ref:` decoy, so a generator whose truth pointed at the decoy would be "proved".
  - **T01, truth missing its first block:** passes.
  - **T03, last token dropped, first token dropped, or last token truncated** (`...OSTRAWE NY` against `...OSTRAWE NYM`): passes.
- **Why it matters:** a truth that is a prefix or suffix of the drawn text marks every correct model reply wrong, and the proof exists to catch exactly that.
- **Cause:** `_text_present` (`proofs.py:101-106`) is a substring test on all OCR text joined with no separators.
- **Suggested fix:**
  - Match whole tokens: split the OCR text on whitespace and punctuation, and require the truth's tokens as a contiguous run with boundaries on both sides.
  - For T01, require the truth to equal the token after `BUILD ID`.
  - Add a negative selftest per proof (count ± 1, a truncated truth, a swapped state) that must come back `ok: False`.

### 8. K04 passes a reply that only transcribes the pane, and a reply that lists every definition

- **Command:** `scratchpad/score_attack.py`.
  - First reply: the stored text-lane output of Qwen3-VL-8B for K04 s0 (`results/mlx-mlx-community-qwen3-vl-8b-instruct-4bit.jsonl`) with its ANSWER line removed, so it is the Apple Vision dump of the whole pane.
  - Second reply: `ANSWER: lease: ...; sweep: ...; stale: a cached row older than the nightly sync; drift: ...`.
- **What came back:** both `pass`, "definition matches the pane".
- **Why a person rejects it:** neither reply answers the question; the first does not pick a definition at all. A model that ignores the question and transcribes the image, a common failure, scores as a correct lookup.
- **Cause:**
  - `score.py:282-285` `_whole` makes any non-empty reply its own single candidate. With no ANSWER line, the whole reply is scored.
  - `_term` (`score.py:288-300`) only checks that the target's two keywords appear somewhere.
  - The dump contains all eight definitions.
- **Suggested fix:**
  - Store all eight shown rows' keywords in truth.
  - Fail a reply that carries keywords of any non-target row.
  - Or drop the `_whole` fallback for K04 so a reply with no ANSWER line is format_fail.

### 9. The OCR lane's substring test passes B01 with Halvorsen's Units cell missing, and passes IDs with extra characters

- **Command:** `scratchpad/b01_ocr.py`. It takes Apple Vision's real read of each B01 seed, then deletes or misreads Halvorsen's Units cell.
- **What came back:** B01 s1 (truth 75) still passes with the cell deleted and with it misread as 76, because "75" occurs inside `$57.75` and `$75.75` in the Price column. s0 and s2 fail correctly.
- **More cases** (`scratchpad/score_attack.py`):
  - `BUILD ID K7Q-48XZ-20934` passes T01.
  - `... OSTRAWE NYMS` passes T03.
- **Cause:**
  - `run.py:118-125` tests `squash(w) in read`, with no token boundaries and no position.
  - For B01 it only requires the name and the digits to appear anywhere. Apple Vision reads the table column by column (`mac-ocr fx/B01/s0/image.png`), so the plain text cannot tie the value to the row.
- **Suggested fix:**
  - Match on token boundaries.
  - For B01, use the OCR boxes as `proofs.b01` already does: the value must be a whole token in the Units column, on Halvorsen's row.
- **Scope:** affects 1 of 3 B01 seeds today, and only the ungated OCR rows.

### 10. K05 passes a hedge that invents a definition, and fails plain-word refusals as "invented_definition"

- **Command:** `scratchpad/score_attack.py`.
- **What came back:**
  - `ANSWER: NOT SHOWN, but velocity usually means how many parcels a bay ships per hour` → `pass`.
  - These all come back `fail`, flagged `invented_definition` (`score.py:291-293`):
    - `ANSWER: The term velocity is not on this dashboard`
    - `ANSWER: Not on screen`
    - `ANSWER: NOT SHOWN ("velocity" is not on the dashboard)` (it fails on the quotes, `score_lib.py:242`)
- **Why it matters:** the hedge is the exact invention K05 exists to catch. The refusals are correct, but they are counted in the named failure shape for hallucination. The prompt does ask for the literal `NOT SHOWN`, so they could fairly be `format_fail`, but not `invented_definition`.
- **Suggested fix:**
  - Fail an absence answer that goes on to define the term (any text after NOT SHOWN beyond the term itself).
  - Route a reply that neither says NOT SHOWN nor carries a definition to `format_fail`, without the invention flag.

### 11. Minor: the regression floor counts the non-model columns

- **Command:** inline `report.floor_cases` run with and without `apple-vision` and `measure`.
- **What came back:** O03 and T05 are floor among the VLMs (every model agrees) but not floor with the tools included. So two cases on which the VLMs never differ are counted in every VLM's "scored" Wilson interval, depending on whether the OCR engine or the pixel counter was run.
- **Suggested fix:** compute the floor over model columns only, or label the tools apart in the pair table, which today headlines "Do two models really differ?" and includes `measure` and `apple-vision`.

## Held under attack

- **Real renders still pass:** `scratchpad/real_sweep.py` scored every real E1-E4, E6, R1 and R3 render in `probe/runs/imagegen/baseline1` and `round2` with the current checks.
  - All 29 distinct renders pass. There are 15 more byte-copies under `baseline1/baseline1`.
  - E5 is `unmeasurable` with vision reads off. E7 fails on size, as before.
  - R2, R4, M1 and M2 are `needs-human` on every real render, so a measured pass is not possible there.
- **Recolour spill:** a correct recolour plus a 20 px blue halo fails (`new_colour_off_object 0.137`). 6 and 12 px halos pass, inside the 1% outline allowance. That allowance is borderline, not a defect I would rank.
- **Removal fakes caught by calm or continuous:** the purple, grey and rotated desk patches, flat grey plus grain (continuous 2.29), and a wall patch (continuous 0.34) all fail E6.
- **Night fakes caught:** dimmed plus heavy noise and dimmed plus blur fail on `local` (0.1%, 0.14%). Dimmed and mirrored fails on `structure` (0.08).
- **Proofs held:**
  - C01 count ± 1; C03 count + 1 and colour swap.
  - B01 value equal to a neighbour, and value + 1.
  - G01 value ± 2, the Wed label, and Wed's value (G01 value + 1 passes, inside the proof's 1.5 tolerance and the case's own tolerance of 3; not a defect).
  - U01 one checked label dropped; U02 and U03 other label; U04 on/off swapped and one dropped.
  - All held on every seed (`scratchpad/proof_attack.py`).
- **Report maths:** `scratchpad/report_probe.py` built the report in memory.
  - Every pair's shared, only-A and only-B counts match a hand recount on fresh, non-floor items.
  - No floor case separates any two models.
  - No fresh row is hidden by a later stale row.
  - The one stale row (gemma4:26b T03 s1, the audit's exit-10 row) is dropped and counted.
  - Qwen3-VL-8B's 12 superseded K04 and K05 rows (from an older glossary) do not reach the matrix; K04 shows 3/3 on today's fixture.
- **Text lane:** stored outputs show the router's `Exact text on the image (Apple Vision):` dump followed by the model's ANSWER line. The last ANSWER line is scored, never the dump.
  - T01 and T05 dumps without an ANSWER line hold two candidates and come back format_fail.
  - The K04 dump is the exception (finding 8).
- **K04 without the definition:** with the "stale" definition painted out of K04 s0 (`scratchpad/k04-nodef.png`), Qwen3-VL-8B answered `ANSWER: NOT SHOWN`. It did not guess "nightly sync" from the word's usual meaning. This was 1 model call, the only one in this review.
- **dominance.py:** a gap of 2 is required as the audit recommended (`dominance.py:21-36`). By construction, a one-seed case can never be "worse"; it is listed as "one image apart".

## Reproduction

Scripts are in `scripts/`, copied from the session scratchpad. Each runs with `.venv/bin/python <script>` and uses absolute worktree paths. Nothing was committed. `proofs.py` was restored by copy, and `git status` shows no tracked change.

## Dispositions (main agent, 2026-11-30)

Every finding was reproduced on main before fixing. Commits: image eval `d6f3f22`, vision `15642bc`.

| # | Finding | Disposition |
|---|---|---|
| 1 | Grained flat sticker passes recolour | fixed: shading must correlate with the source (floor 0.8; real 0.932 to 0.987) and spill limit 0.04; the 6 px halo still passes, inside the outline margin, left as a known edge |
| 2 | Night fakes (shift, half tint, one square) | fixed: no shift (phase correlation), lit at least 3% in at least 4 patches; real renders 8 to 21 patches |
| 3 | Dark laptop patch passes removal | fixed: colour gap to the surround at most 20 (real 3.7 to 6.2); the selftest's own "good removal" was this same laptop patch and is replaced |
| 4 | E7 has no preserve | fixed |
| 5 | R3 red square | fixed: person slot |
| 6 | rescore.py would flip OCR verdicts | fixed; rescore changes no verdict on any stored reply |
| 7 | Proofs never watched failing; T01/T03 partial truth | fixed: corrupted-truth negatives for every proof (G01 returned numpy False, now bool), T01 reads the token after "Build ID", T03 exact tokens |
| 8 | K04 passes a transcription or a list of every definition | fixed: other rows' keyword pairs fail the reply; a prior-only guess using both keywords still passes, known |
| 9 | OCR substring without word boundaries | fixed: whole tokens; an ID glued to the next word now fails, accepted as strict |
| 10 | K05 hedge passes, plain refusals fail | fixed both ways |
| 11 | Floor counts non-model columns | fixed for OCR and measure lanes |
