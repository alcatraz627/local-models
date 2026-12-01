# Indictment: image kit reader fixes and the added-part note (8880038, a954d9b)

**Verdict: worse than reported.** The note's plumbing is sound: every `--tries --json` line parses, multi-source edits pick the right scene, recolours never trigger it, and the suite passes (89 OK). But the note often measures the wrong part of the picture. On the kit's own real render of the calibration prompt it measured a wall, not the balloon. Its 0.65 line also flags a dog that was always in an unedited photo. The reader fixes in 8880038 leave one worse failure in the paths a person uses. For a text edit that removes or replaces words, `check` now **fails the correct picture and passes the failed one**.

Runs used the stand-in engine (`IMAGINE_KIT_FAKE=1`) with data in `/tmp/notecli1` and `/tmp/notecli2`. The engine was patched in-process to write chosen real renders or drawn signs, so the real `kit.cli` code ran. OCR came from the real `mac-ocr`. Nothing was rendered, and nothing in `imagine-kit/data` was written. Scripts: `/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/dd3f11de-e176-465b-a337-2f601570339a/scratchpad/note/` (`sweep.py`, `kitdata.py`, `one.py`, `native.py`, `cli.py`, `reader.py`). Region overlays: the `ov/` folder there, plus `k33.png`.

## Findings

| Rank | Evidence | Anchor | Claim refuted | What is broken | Proof |
|---|---|---|---|---|---|
| 1 | EXECUTED | Hard rule 2; 8880038 "checks stop failing right pictures" | Quoted words after a cue are words the picture should show | When an edit removes or replaces words, the quoted word it gets rid of becomes required text. A correct removal fails and a failed removal passes. The same happens with "instead of 'X'", "replace 'X' with 'Y'", "not 'Bakry'" and "translate 'EXIT'". | F1 |
| 2 | EXECUTED | 8880038 "refined prompts keep the newest number"; goal "work WITH" | A refine asks for its newest value | The newest-value rule covers counts only. A text refine asks for the old words and the new words together, so a correct refine always fails. A count refine reads "add two more" as a total of 2. | F2 |
| 3 | EXECUTED | Hard rule 2; docs/12 "A change over 40% ... gets no note" | The largest changed component is the added thing | klein redraws areas the prompt never mentioned. On the kit's own real render #33 (same prompt as the balloon calibration) the "added part" is the right-hand wall, and the balloon is never measured. M1's component is the teapot plus the spot where the mug was. A removal (E6) is measured as an added part, 0.2 short of firing. A mood restyle that changed 34% of the frame gets "The added part is smoother ... pasted in". | F3 |
| 4 | EXECUTED | Hard rule 2 (trust is a check, not a number fitted to 9 pictures); standing constraint "ALL possible cases" | 0.65 separates "does not fit" from a good match | A dog that was **always in the unedited photo** measures 0.40, lower than the balloon the owner failed (0.46). The note fired on both pet composites outside the three calibration scenes (0.39 and 0.55). PT2 looks natural to the reviewing agent and to me. The metric is flagging fur against foliage. | F4 |
| 5 | EXECUTED | asks.py docstring "Quotes used for tone ... are left alone" | Scare quotes are not asked for | A quote right after "to" or "with", or within six words after sign, logo or wordmark, still becomes required text. On a photo with no text these give pass=False: "a cafe with 'warm' lighting", "a neon sign in a 'retro' style", "turn the walls to 'sage' green". | F5 |
| 6 | EXECUTED + CITED | Goal "share the ./imaging tooling"; AGENTS.md:71 | `gen --tries N --json` ends with `{"summary"}` | If the prompt has no measurable ask (every add or composite prompt tested), no summary line is printed, even when every try carries a note. An agent that waits for the summary line never gets one. | F6 |
| 7 | EXECUTED (reader) | Goal "work WITH"; standing constraint | (implicit) the reader catches the asks a person would want checked | Common text asks are missed: `a sign: OPEN`, `says OPEN` with no quotes, `titled "Dune"`, `'Joe's Diner'`, `chalkboard, "Coffee $3"`. A colour word that describes something else becomes a count: "two red-haired women" gives 2 red women, "2 white wine glasses" gives 2 white glasses, "four black and white cats" gives 4 black cats. A miss is honest (no verdict). Whether the false counts fail a real picture is UNCONFIRMED. | F7 |

### F1: text edits invert the verdict

```
$ cli.py (gen --from sale.png "Remove the word 'SALE' from the sign"; check N), real mac-ocr
--- correct removal (sign now reads "50% OFF")
$ imagine check '10'
  out: Asked for the words "SALE": read "50% OFF".          <- fails the right picture
--- failed removal (sign unchanged)
$ imagine check '11'
  out: Asked for the words "SALE": read exactly that.       <- passes the wrong picture
--- "Make the sign say 'CLOSED' instead of 'OPEN'", correct edit
$ imagine check '12'
  out: Asked for the words "CLOSED": read exactly that.
  out: Asked for the words "OPEN": read "CLOSED".
```

Reader output for other edit wording (`reader.py`):

```
edit "Erase the text 'DRAFT' from the page"                         -> ['the words "DRAFT"']
edit "Replace the banner text 'SALE' with 'NEW'"                    -> ['the words "SALE"', 'the words "NEW"']
edit "Translate the sign 'EXIT' to Spanish"                         -> ['the words "EXIT"']
edit "Fix the typo: the sign should read 'Bakery' not 'Bakry'"      -> ['the words "Bakery"', 'the words "Bakry"']
```

The cause is `quoted()` in asks.py. It skips a phrase only when the word just before it is "from" (`before[-1] == "from"`). Otherwise any cue word in the six words before the quote makes it an ask. "word", "text", "sign" and "banner" are all cues, and verbs such as remove, erase, instead of, replace and not are never read. Only "change 'X' to 'Y'" and "from 'X' to 'Y'" are handled. When the check passes the failed removal, the check is wrong in the direction hard rule 2 forbids, and it is no better than a model's guess.

### F2: refine keeps the old text; "add N more" becomes N

```
$ imagine refine '13' "make it read 'CLOSED'"     (#13 was "a sign that reads 'OPEN'"; result shows CLOSED)
$ imagine check '14'
  out: Asked for the words "OPEN": read "CLOSED".
  out: Asked for the words "CLOSED": read exactly that.
$ imagine refine '15' 'add two more red circles'  (#15 was "three red circles on white"; result has 5)
$ imagine check '16'
  out: Asked for 2 red circles: counted 5. Not 2.
```

`follow_up("refine")` still joins the two prompts (now `"a sign that reads 'OPEN'. make it read 'CLOSED'"`). The newest-wins step in `counts()` was added for counts only, and `quoted()` has no such step. The poster refine `"headline 'SALE'. change the headline to 'NEW IN'"` asks for both too.

### F3: the "added part" is often something else

The kit's own history, entry #33 ("Add a red hot air balloon in the sky.", seed 101). Its source `data/sources/bcb26d5cfef273a6.jpg` is the same file as `probe/imagegen/sources/street.jpg` (the kit stored my copy of street.jpg under the same hash):

```
$ one.py kit img-1796119286-101.png bcb26d5cfef273a6.jpg k33.png
resized False moved% 38.07 components 298 top sizes % [12.66, 10.88, 3.24, 1.87, 1.06]
bbox 0.729 0.025 0.999 0.999
({'ratio': 0.29, 'share': 0.1365}, None) The added part is smoother than the rest of the picture (0.29 of its detail), so it may look pasted in.
```

In `k33.png` I looked at the whole frame. The magenta (largest) component is the full right-hand wall, which klein repainted pink. The cyan second component is the lower half of the left wall, repainted turquoise. The balloon, top centre, carries no mark. The note gives the right sentence by accident, about the wrong region, and the 0.29 is the wall's number. The probe's R2 render of the same task did land on the balloon (`ov/round2__R2__kit-klein__s101.png`), so whether the note measures the added thing depends on how much else klein happened to repaint.

From `sweep.py` and the overlays:

- **M1 and M2, all 8 renders:** the component is the teapot, the empty spot where the red mug was, and streaks of desk reflection, with share 0.15 to 0.18 (`ov/baseline1__M1__kit-klein__s202.png`). The ratio describes that mix.
- **E6 "Remove the mug", 4 renders:** the vacated spot is measured as "the added part", at 0.85 to 0.87. That is 0.2 above the line where the kit would tell a person a removal "may look pasted in". Nothing in `check_notes` reads the prompt, so it cannot know the edit added nothing.
- **Kit history #28, "Make it more depressing and multi-layered":** `{'ratio': 0.14, 'share': 0.3445}` gives a NOTE. A mood restyle that touched 34% of the frame is under the 40% cap, so it gets "The added part is smoother". docs/12 says a change over 40% is a restyle, but restyles under 40% are not caught. I did not view this image (personal content); numbers only.

### F4: the 0.65 line flags real animals

```
$ native.py kit pet-dog-alt.jpg 0.35 0.32 0.78 0.68     (unedited CC0 photo, box on the dog)
pet-dog-alt.jpg box (0.35, 0.32, 0.78, 0.68) ratio 0.4
$ sweep.py ...
PT1 (dog onto bench, 2 sources)  scene=scene-bench.jpg  ratio 0.39  NOTE "may look pasted in"
PT2 (cat beside dog, 2 sources)  scene=pet-dog-alt.jpg  ratio 0.55  NOTE "may look pasted in"
R2  (balloon, owner: "does not fit")                     ratio 0.46 / 0.48
```

The box around the dog also takes in some grass, which raises its number, so the dog alone is under 0.40. A photographed dog that nobody edited scores lower than the balloon the line was fitted to catch. Agent-reviewed verdicts on PT1 and PT2 are pass. On PT2 I read a ginger cat lying naturally beside the dog, with light and focus that match, and no paste look. On PT1 the dog is a little softer than the sunlit leaves, and a person could go either way. Count over every real edit render that exists (59 rows, 3 runs): the note fired on 6 rows, which are 5 distinct images. Three are the owner-failed balloon (correct), one is the frame the owner called too detailed (correct), and two are pet composites that a reviewer passed. Outside the 3 calibration scenes it fired on 2 of 2 additions. Recolours fired 0 of 23.

### F5: scare quotes are still read as text

```
$ python -c (asks.read + checks.run on photos with no text, real mac-ocr)
"a cafe with 'warm' lighting"      -> [('the words "warm"', False)]
"a neon sign in a 'retro' style"   -> [('the words "retro"', False)]
"turn the walls to 'sage' green"   -> [('the words "sage"', False)]
reader: "a logo in a 'flat' style" -> text "flat";  "a wordmark for a bakery, 'friendly' and round" -> text "friendly"
```

`before[-1] in ("to", "with")` treats any quote after "to" or "with" as text. The cue set includes sign, logo, wordmark and label, which also describe the object being drawn, so a style word quoted near them becomes required text. Under `--tries`, each of these false fails produces "None passed every check" and the text hint to rewrite a prompt that was correct.

### F6: no summary line when only notes fire

```
$ imagine gen 'Add a red hot air balloon in the sky.' --from street.jpg --tries 2 --json --seed 1
  out: [json ok] {record #1}
  out: [json ok] {"id": 1, "checks": [], "notes": ["The added part is smoother ... (0.48 ...)"]}
  out: [json ok] {record #2}
  out: [json ok] {"id": 2, "checks": [], "notes": ["... (0.46 ...)"]}
  (no {"summary"} line; same for the PT2 composite run)
```

AGENTS.md:71 says the output ends with `{"summary"}`. `tries_summary` returns None when no try has a check (kit.py:803-805), and it never looks at notes. In text mode the run also ends without a closing line. For the add and composite prompts the note was built for, the reader finds no ask, so this is the usual case and not an edge.

### F7: reader misses and colour-word counts

```
new 'a sign: OPEN'                                  -> []
new 'a shop sign that says OPEN in red neon'        -> []
new 'a cafe chalkboard, "Coffee $3"'                -> []
new 'a book cover titled "Dune"'                    -> []
new "a sign that reads 'Joe's Diner'"               -> []
new '3 apples and 2 pears on a white table'         -> []
new 'two red-haired women in a studio'              -> ['2 red women']
new '2 white wine glasses on a black table'         -> ['2 white glasses']
new 'four black and white cats on a white background' -> ['4 black cats']
new 'two golden retrievers on a white backdrop'     -> ['2 yellow retrievers']
```

The misses are honest, but they are the everyday form of a sign or label request. On a plain backdrop the count instrument measures colour blobs, so the colour-word counts would count hair, rims or patches. UNCONFIRMED: no correct stand-in was drawn for these. "two golden retrievers" gave `None` (cannot tell) on the busy dog photo.

## Failed attacks

- **Multi-source scene choice holds.** M1 (4 renders), M2 (4), PT1 and PT2 all picked the scene source, not the object source (`scene_is_first` false for M1 and PT1, where the scene is listed second).
- **`--tries --json` is machine-readable.** Every stdout line parsed across 2 JSON runs (8 lines), each try carries `notes`, and `check N --json` returns `{"asks", "notes", "change"}`.
- **Recolours and relights do not trigger it.** 0 of 23 recolour renders (E1, E2, E3, E7, R1, R3, PE2) fired, ratios 0.80 to 5.17. E4 (night) and L1 (watercolour) are skipped by the 40% cap.
- **The doc's calibration table reproduces.** R2 0.46 and 0.48, R3 0.80 and 0.83, R4 9.16 and 12.34, M1 and M2 1.40 to 1.69, as in docs/12.
- **No new crash.** `check_notes` raises on a missing output or source, but `check_change` already opens the same files in the same `check` call, so no new failure path is added. `gen --tries` always has its files.
- **`check N` text output** shows notes as `Note: ...` after the change line, matching AGENTS.md:70.
- **Suite:** `imagine-kit/.venv/bin/python -W ignore imagine-kit/tests/test_kit.py` ran 89 tests, OK.

## Verdict

The note is honest about being a note, and its wiring into `check` and `--tries` is correct. What it measures is weaker than the commit says. "The added part" is just the largest region klein changed, and klein repaints walls, desks and the spot an object left. On the kit's own real render the note described a wall. The 0.65 line, fitted to one balloon, also catches a real photographed dog. So a note now appears on good composites, for reasons a person cannot check, and that teaches them to ignore it. The bigger problem is in 8880038. The text reader has no idea of removal or replacement, so for "remove the word SALE" the kit fails the right picture and passes the wrong one. Refines repeat the same mistake for text. Under hard rule 2 that is worse than finding nothing. The fix direction is the owner's call. Options are to read removal and replacement verbs (or say "cannot tell" for any edit whose prompt names text to drop), to apply newest-wins to text, and to tie the note to the region the prompt names, or show the measured region, before trusting its number.

Coverage: files=12 checks=note-sweep-59-real-renders,kit-history-edits,region-overlays,native-object-ratio,multi-source-scene-pick,tries-json-parse,tries-summary-notes-only,check-text-and-json,text-edit-remove-replace,text-refine,count-refine,scare-quote-false-fail,reader-misses,colour-word-counts,missing-file-paths,suite skipped=real-model-renders,page-and-api-behaviour(unchanged, not re-run),kit-history-images-1-12(output files missing on disk),viewing-kit-#28(personal content) findings=7
Observations: Notes are not written to history (`check_asks` stores `checks`, `check_notes` stores nothing), so the deferred page cannot show them without measuring again. `tries_summary` can say "Passed every check: #1" for a try that carries a "may look pasted in" note. That is by design (a note never decides), but nothing points the person at the note. In the stand-in runs, a `refine` finished in the same second as its parent and kept its seed, so it wrote over the parent's image file (`img-<ts>-<seed>.png`). Real renders take longer, so this is likely only a stand-in effect, and I did not chase it. The kit's history entries 1 to 12 point at images no longer on disk. The harness blocked writing at the main-tree path, so this report is in the worktree at the same relative path. Before the block, `mkdir` left one empty folder in the main tree: /Users/alcatraz627/Code/local-models/.claude/output/20261201-1627-kit-note-review


## Dispositions (commit c750e73, the second review fixes)

| Finding | Disposition |
|---|---|
| Text edits ask for words that should be gone (remove, instead of, replace, not, translate) | fixed, with a test where only that rule stops the false ask |
| Refine of quoted words asks for old and new | fixed: new quoted words in a refine replace the old ones |
| "add two more red circles" read as a total | fixed: a number with more, another or extra leaves that thing uncounted |
| Note measures the wrong region on whole-image edits (kit render #33: a wall, not the balloon) | fixed: note only on marked-area edits, measured inside the box |
| Note on removals | fixed: removals get no note |
| Mood restyle under 40% noted | fixed by the area rule (whole-image edits get no note) |
| Real animals read below 0.65 | recorded in AGENTS.md and docs/12; not fixed (needs more judged pictures) |
| Scare quotes after to, with or near sign and logo | fixed: to and with only after a change verb in a rework; sign, logo, banner, wordmark removed as cues |
| AGENTS.md promises a summary line that is not always printed | fixed in the doc |
