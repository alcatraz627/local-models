# Adversarial review: probe/imagegen checks, harness, selftest

Reviewed commit 40941ce (HEAD of branch `imagegen-eval`). The working tree changed while I reviewed (new `colour_blobs` in layout, `prompt_keeps`, a rewrite report). Every finding below was reproduced on HEAD. Where the working tree differs, the row says so, and the working-tree-only regression has its own row (F9).

Scratch scripts are in `/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/1d861084-a705-4794-a97d-fcbbe8a1c295/scratchpad/review/` (called `$S` below). Each script imports `$S/h.py`, which reads `$S/which.txt` (`head` = a git-archive of HEAD, `cur` = a snapshot of the working tree). Raw outputs for both versions: `$S/out_head/` and `$S/out_cur/`. No image was rendered and no model loaded; `run.py` was only run with `--fake`. Nothing in the worktree or main repo was touched.

## 1. False passes (worst)

| # | Check | What I ran | Expected | What happened | Smallest fix |
|---|---|---|---|---|---|
| F1 | `count` | `$S/d_merge.py`: 4 separate red circles plus 2 tangent circles (6 true), want 5. Same with 2 overlapping circles, with 4 squares where 2 touch (want 3), and 9 squares where 2 touch (want 8) | FAIL (or None) | `6 circles (2 tangent) want 5 -> pass=True counted=5`; `(2 overlapping) want 5 -> pass=True`; `4 blue squares (2 edge touching) want 3 -> pass=True counted=3`; `9 shapes (2 touching) want 8 -> pass=True counted=8`. The honest `want 6` comes back `pass=False counted=5`. Cause: `lib/measure.py job_count` flags a merge only when a blob is strictly more than 2.0x the median area, and two touching shapes are at most 2.0x, so `range` is never set. Also, with fewer than 3 blobs no merge test runs at all (`$S/d_count.py`: 5 touching dots want 5 -> `False counted=1`, 2 touching squares want 1 -> `True`) | `checks.check_count`: do not trust `res["ambiguous"]` alone. Compute own flag: any blob with area > 1.4x median, or solidity (area / convex hull) < 0.92, then return `None` with the range. |
| F2 | `exact_outside` | `$S/j_exact.py`: R1 on desk.jpg, paint the whole margin ring (inside the cut, outside the area) black, recolour the area blue | FAIL: the task says everything outside the marked area stays | `margin ring painted BLACK, area untouched -> True {'pixels_changed_outside': 0, 'margin_changed_pct': 98.65}`; `R1 status ... pass [('exact_outside', True), ('hue', True), ('hue', True)]`. The margin is 25% of the region on every side (R1: x 84..622 of 1024, y 245..752 of 768, most of the frame) and `margin_changed_pct` is only reported, never gated. A 2 px black strip along the whole top of the cut also passes (the `+3` slack) | `check_exact_outside`: return `leaked == 0 and margin_changed_pct <= 5` (read the cap from the task, default 5). Drop the slack to what rounding needs. |
| F3 | `hue`+`preserve` on E6 "remove the mug" | `$S/f_real.py`: score task E6 on the real smoke1 E2 render, which still has a (blue) mug | FAIL: the mug is still there | `E6 on smoke1 E2 render (blue mug still present): ('pass', [('hue', True, share_pct 0.0), ('preserve', True, outside_changed_pct 2.09)])`. E6 only asks that red be gone from the box. Recolouring, covering or replacing the mug passes | Add a gating check that the box lost its edges: new `calm` check, edge energy of the box (`edge_grid` on the crop) at most 50% of the source's. |
| F4 | `hue` whole-image with non-gating `vlm` (A7, E5) | `$S/b_trivial.py`: score every task on a solid colour image. A7 on a solid blue 1024x768 | FAIL | `A7 color output=blue -> pass [('hue', True), ('hue', True), ('vlm', None)]`. A7 "blue banana" passes on a blue rectangle with no fruit, because the only banana check is `gate: false`. E5 has the same shape ("yellow anywhere >= 1.5%" plus a non-gating vlm), so recolouring the table yellow would pass (E5 not run on such a picture; read from the task and `status_of`) | `tasks.json` A7 and E5: make the vlm row gating (status becomes `vlm-pass`, which is honest), or add a shape test (the blue blob is not the whole frame). |
| F5 | `text` | `$S/c_ocr.py` with real `mac-ocr`: image reading "NOT OPEN", want "OPEN". `$S/c_text.py` (patched OCR text) for the rest | FAIL for a sign that says something else | `'NOT OPEN' OPEN -> (True, {'read': 'NOT OPEN', 'other_words': 1, 'exact': True})`. `CLOSED OPEN LATER` passes. X3 passes with 100 junk words before the wanted ones. `FRESH XX BREAD YY DAILY` passes for "FRESH BREAD DAILY". `exact` and `other_words` are computed and ignored | `check_text`: gate on contiguity (`" ".join(want) in " ".join(got)`) and fail when `other_words` exceeds a per-task allowance (default 0). |
| F6 | `preserve` | `$S/a_preserve.py` on desk.jpg with the E2 params (max 5) | FAIL for anything visibly different | Uniform shift passes up to 20 levels: `+20 -> True, outside_changed_pct 0.0`, `+21 -> False 96.58`; same for a 20-level colour cast. Darkening half the image by 18 levels: `True 0.0`. A solid black square over 2% of the frame outside the box: `True 2.68`; 4%: `False 5.21`. A 3 px horizontal translation of the whole image: `True 3.77`. The tolerance (20 after a 1.5 px blur) is a cliff and the 5% cap hides a 4% object | `checks.py`: lower the tolerance for `preserve` to about 8 and also gate on mean absolute difference outside the box (cap about 3 levels). Keep 20 for `changed`. |
| F7 | `verdict` / `rescore` | `run.py verdict runV P1... pass`, then `run --fresh` (new image), then `rescore` (`$S/runV`) | New image waits for a person | `P1__kit-klein__s101: needs-human -> human-pass`. Verdicts are keyed by render key only, so a person's pass on the old image is applied to a different image nobody looked at | `run.py`: store the image sha1 in `verdicts.jsonl` and apply a verdict only when it matches. |
| F8 | `layout` | `$S/e_layout.py` | FAIL | A second red object at 20% or 24% of the first one's area is accepted as "one" (`pass=True`), because rivals need >= 25%. "in top-left corner" accepts a centre at (0.49, 0.49) and (0.45, 0.45): the rule is a quadrant test (`cx < 0.5`), not a corner. A misspelt corner name (`upper-left`) silently wants the bottom-left (`want_y = "top" in b`) | `check_layout`: rival threshold 0.1; for `in`, require the centre within 0.35 of the named corner; raise on an unknown corner name. |
| F9 | `layout` (working tree only, not HEAD) | `$S/m_layout_bg.py` with `which.txt` = `cur`: blue backdrop plus red cube on the left, no sphere. Also a red backdrop with a blue sphere and no cube, a blue sky strip, a blue wall on the right | FAIL or None | `cur`: `pass=True problems=[]` in 4 of 4. `head`: `False` / `None` (the plain-background guard). The new `colour_blobs` drops `objects()` and its `PLAIN_BORDER` guard, and a coloured backdrop is itself a large blob of the wanted family | Keep the guard in `check_layout` (return None when the border is not plain), or require the chosen blob to be under 40% of the frame. |

## 2. False fails

| # | Check | What I ran | Expected | What happened | Smallest fix |
|---|---|---|---|---|---|
| L1 | `count`, `layout` colour naming | `$S/k_color.py` (grid of saturated colours), `$S/k_count_azure.py` | Sky and azure blues named blue | `name_color` calls 17 of 45 plain blues "gray" (e.g. (61,167,242), (86,147,191), (48,131,191)) and 6 of 45 reds gray or orange. Three azure squares: `count -> False, kept 0 of 3 objects matching blue`, while `hue` on the same file says blue 12.43%. A light blue A1 or A4 render fails as "no blue object" (layout on HEAD) | `checks.py`: stop using `measure.name_color` for the wanted colour. Match each object's mean to a family with the same hue rule as `family_mask`. |
| L2 | `layout` (HEAD only; fixed in the working tree) | `$S/e_layout2.py`: red rect flush against a blue rect, and a red rect overlapping a blue circle | PASS for correct left_of | HEAD: `no red object` for flush rects; `no red object, no blue object` for the overlap (the joined blob averages to "gray"). Cause: segmentation merges touching objects of different colours. Working tree: passes | Already addressed by `colour_blobs`; keep it, with the F9 guard. |
| L3 | `count` | `$S/d_count.py` | None when shapes touch | 2 touching shapes want 2 -> `False counted=1`; 5 touching want 5 -> `False counted=1`; 2 overlapping of 6 want 6 -> `False counted=5`. A wrong FAIL where the instrument cannot tell | Same fix as F1 (return None with a range). |
| L4 | `text` | `$S/c_text.py` | Token rules cover real text | Curly apostrophe vs `'`, thousands separator (`$1,299` read, `$1299` wanted), `CAFE` vs `CAFÉ` all fail. None is in `tasks.json` today | Low. Normalise unicode and strip `,` in `tokens`. |

## 3. Crashes and crash-as-fail

| # | Where | What I ran | What happened | Smallest fix |
|---|---|---|---|---|
| C1 | `run.py score` / `rescore` | `$S/i_harness.py` item 2 | A row whose task id is no longer in `tasks.json` raises `KeyError 'ZZ'` in `score`, so one stale row kills the whole `rescore` (`report` already tolerates this) | `score`: use `spec["by_id"].get(...)`; when missing keep the row and set status `unmeasurable`. |
| C2 | `run.py plan` | `i_harness.py` item 4 | `--stacks nope` is a raw `KeyError 'nope'` traceback; `--tasks A2,TYPO` silently plans 1 render; `--seeds 7` silently gives 3; `--set` plus `--tasks` ignores `--tasks` | `cmd_run`: validate names against the spec and `sys.exit` with the valid list. |
| C3 | `report` | `run.py run --fake --stacks kit-klein,cli-flux2 ...` into `$S/runB` | Error rows count as "not usable" in By class (`cli-flux2 0/1`, same as a measured fail) and as "Neither" in the A/B table. The re-run prints `24 already done, 0 to do` and never says 6 of them were errors that need `--retry-errors`. The Stacks table shows "0 renders" for cli-flux2, a stack with 6 error rows | `cmd_run`: print `N of the done renders are errors (use --retry-errors)`. `report`: count `E` separately, drop errors from By class and the pair table. |

## 4. Harness logic

| # | Where | What I ran | What happened | Smallest fix |
|---|---|---|---|---|
| H1 | resume | `$S/runOld/results.jsonl` holds a row with `"spec": "oldspec000"`; `run.py run --fake --tasks A2 ...` | `1 renders planned, 1 already done, 0 to do`. Rows drawn under another `tasks.json` are skipped and mixed into a summary that prints the current sha | `cmd_run`: treat `row["spec"] != spec["sha"]` as not done (or at least warn). |
| H2 | `improved()` cache | `$S/i_harness.py` item 3: ask for task A2 with one prompt, edit the prompt, ask again | `improved for task A2 after its prompt was edited -> Exactly five red circles, as the clear main subject...` (the old prompt). `improved.json` is keyed by task id only. It also keeps the template fallback forever, even after a language model is running | Key the cache by `sha1(task["prompt"] + kind)`. |
| H3 | `rescore` vlm reuse | `$S/i_harness.py` item 1 | A kept vlm read survives a change of `expect`: `[('vlm', True, ['red'])]` with `expect` now `['green']` and the old answer `red`. A changed `gate` is also kept from the old row. A reworded question is correctly not kept | `score`: keep only when `kept["detail"]["answer"]` is still in the new `expect`, and copy `gate` from the new check. |
| H4 | `compare` | `run.py compare typo-run-a typo-run-b` | Prints seven zero lines, exit 0. A mistyped run name looks like "nothing changed" | `cmd_compare`: `sys.exit` when `read_rows` is empty. |
| H5 | `variety` / "Seeds that gave the same picture" | `$S/l_variety.py` | `dhash` is an 8x8 luma hash: 5 red dots vs 5 blue dots on white is distance `0`, so the report says "Trying again cannot help" for two different pictures. (5 dots vs 6 dots is 11, one circle painted out of a real A2 render is 3.) | Confirm distance 0 with a pixel compare (as `check_same` does) before printing, or use a 16x16 colour hash. |
| H6 | `verdict` on a task with no human check | `run.py verdict runA A2__kit-klein__s101 pass` | Prints `A2__kit-klein__s101: fail`. The verdict is stored and silently ignored | `cmd_verdict`: exit with "this task has no human check" when none is in `row["checks"]`. |
| H7 | usable count | read `run.py good()` and `GOOD` | `vlm-pass` counts as usable in "s per usable", By class and the A/B table, so the headline figures fold a model's opinion into the measured pass count, against the repo's trust rule. The status letters differ but the figures do not | Report `P` and `Vp` counts in separate columns, or leave `vlm-pass` out of By class. |
| H8 | `pad_box` | `$S/j_exact.py` last lines | `pad_box([0,0,0.3,0.3], 0.15) -> [0, 0, 0.39, 0.39]` (a symmetric pad would end at 0.345): a box at the left or top edge is padded too far right and down. No current task triggers it (all preserve boxes start at x >= 0.19) | `pad_box`: compute x0 = max(0, x-pad*w), x1 = min(1, x+w+pad*w), return `[x0, y0, x1-x0, y1-y0]`. |
| H9 | `transition` | `selftest.py` pins `("pass", "needs-human") -> regressed` | Adding a human check to a task turns every earlier pass into "regressed" in `compare` | Low. Return `changed` when the new status is `needs-human`. |

## 5. Selftest blind spots (mutation run on a copy of HEAD)

Method: `$S/mutate.py` copies HEAD to a scratch tree, applies one edit, runs a copy of `selftest.py` (the `bin/imagine history` block cut out, so no `imagine` runs). Baseline 77/77. Of 50 mutants, 29 survived (selftest stayed green). Survivors, by what they leave unpinned:

| Unpinned behaviour | Surviving mutant |
|---|---|
| `count` ambiguity range (the `None` branch and its `False` branch) | return `True` when inside range; return `False` always |
| plain-background guard | `PLAIN_BORDER 0.85 -> 0.05` (the busy-image test still gets `None`, so it does not prove the guard) |
| `exact_outside` margin geometry | slack `+3 -> +60` px; bottom cut `+3 -> +400` rows (the one-pixel fixture sits in a far corner) |
| `layout` corner vertical test | ignore `cy` (the wrong-corner fixture differs only in x) |
| `hue` colour gate | `MIN_SAT 0.35 -> 0.0` (grey counted as coloured) |
| `preserve` padding | `pad 0.15 -> 0` |
| `changed` whole-image path (L1 uses it) | ignore `box` |
| multi-source refs (M1 and M2 depend on them) | `structure` and `preserve` ignore `ref` |
| `luma` | the `min` branch sign; `abs()` of the shift |
| `size` | compare width only |
| `same` | shape mismatch treated as same |
| `vlm` parsing | any answer passes; no normalisation. No test feeds a model reply. |
| `status_of` | measured-pass with an unreadable gating vlm is not forced to `unmeasurable` |
| harness reporting | `good()` counts everything but error; "s per usable" ignores seed count; pair table swaps only_a and only_b; pair key built by substring; `--retry-errors` ignored; newest-row-wins reversed; task seed cap ignored; rescore drops verdicts; `variety` min -> max; rescore keeps vlm always; By class uses last seed |

The only report-level assertion is `"A2" in summary.md`.

## 6. Attacked and held

- `count` on a faint gradient, soft shadows (down to 200 alpha), Gaussian noise 8, JPEG q30 plus noise, dark and grey backgrounds, anti-aliased dots: all 5/5 (`$S/d_count.py`). A strong gradient (60 levels) goes to `None`, not a wrong answer. 4 or 6 dots want 5 fail. A speck of 5 px or 16 px is ignored.
- `text`: `REOPEN` and `OPENING` do not match `OPEN`; repeated wanted words, wrong order, `$24.9`, `24.99` without the dollar sign and `$2499` all fail. A trailing sentence period passes (right).
- `structure`: unrelated image pairs give r from -0.06 to 0.17 against thresholds of 0.4 to 0.6 (`$S/g_structure.py`); flips, 90 degree rotations and a 1.3x crop fall under 0.4. Caveat, not a defect today: a mirrored or heavily blurred copy still passes at 0.4 (blur 20 gives 0.42 to 0.88).
- Every edit task scored against an unchanged source, and every task against solid white, black, blue, red, green and grey: nothing passes except A7 on blue (F4) and C1 (trivially true). `needs-human` is correct for the human slots.
- `exact_outside`: wrong size fails, one pixel 4 px outside the cut fails, region at the frame edge (R4) is handled.
- `status_of`: all orderings I tried gave the documented word. A crashing check yields `None`, never a pass or fail.
- A/B pair keys: `__kit-klein__` cannot collide with `kit-klein-s8` or `kit-klein-improve` because the `__` delimiters are part of the replace.
- `compare` direction (fixed vs regressed) and the `plan()` rework rule are pinned and correct. `plan()` seed caps match the stated design for all three sets (smoke 4, baseline 161, full 319).
- `--fake` run end to end for count, layout, text, color, people, edit (incl. the 2x derived source), area and repeat tasks: no crash, summary and `summary.json` written.
