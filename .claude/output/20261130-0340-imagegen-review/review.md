# Adversarial review of 38b3c64 (image gen: klein default, quoted-word readback)

Reviewer: sonnet seat, read-only, no model loaded, `lm imagine` not run. Probes live beside this file in `h/` and `tc_probe.py`.
Loop and memory probes run the verbatim lines of bin/imagine (`sed -n 498,510p`, line 470) against stand-in mflux and text-check scripts (`h/run.sh`, `h/mem.sh`).

## Findings, ranked

### 1. The tool says "same matching as the eval", and it is not (docs claim false; accepts wrong images)
`lib/text-check.py:12` says "The matching is the same as probe/imagegen/checks.py check_text". It is looser. `check_text` (`probe/imagegen/checks.py:297-307`) also requires the words to stand together (`whole`) and bounds extra words (`extra <= p.get("extra", 0)`). `text-check.py:30-36` `in_order` only needs the words in order, anywhere.
Repro: `tc.in_order(tokens("NO EXIT"), tokens("NO PARKING\nEMERGENCY EXIT"))` returns True (`tc_probe.py`, "scattered words"). A sign saying "NO PARKING / EMERGENCY EXIT" passes for the request "NO EXIT", so no redraw happens. Extra garbage text around the phrase (the "a line of garbage text" failure the eval itself recorded) also passes.
Fix: copy the `whole` test (phrase tokens contiguous in `got`), and either bound extra words or drop the "same as" sentence.

### 2. Vacuous pass: phrases with no A-Z/0-9 characters are always "found"
`tokens()` (`text-check.py:21-22`) keeps only `[A-Z0-9$.']`. A quoted phrase of non-ASCII or punctuation gives an empty token list, and `in_order([], got)` is True with any image, even blank.
Repro: `tc.quoted('a banner "日本語"')` gives `['日本語']`, tokens `[]`, `in_order` True. The same for `"!!!"` and `"€5"` partly (only "5" is checked). The result line then says `text found "日本語"` for an image that may contain nothing. This is a false assurance, the exact thing the feature exists to stop.
Fix: if a phrase has no tokens, report it as unchecked (exit 2 style, no "found"), never found.

### 3. Quote detection fires on things that are not lettering, and costs 3 renders
`bin/imagine:499` is true for any two `"` anywhere; `text-check.py:27` pairs them blindly.
- Inch marks: `a 24" monitor on a desk and a 5" phone` gives `HAS_QUOTE=true` (`h/case.sh`) and the phrase `monitor on a desk and a 5`. Real run on A4 baseline image: `text-check.py ... "a 24\" monitor on a desk and a 5\" phone"` exits 1, `missing: ["monitor on a desk and a 5"]`. So it redraws 3 times, and the real quoted word (if any) is shifted out of the check. kit.py:576 also gives 8 steps on the same prompt (2x slower, harmless otherwise).
- Scare quotes: `a "vintage" car` is checked as lettering; on an image with no text `text-check.py` exits 1 (`missing: ["VINTAGE"]`, run on A2 image with `five "VINTAGE" apples`). Three renders, final image flagged "missing" in red though nothing was wrong.
- Mixed quote styles (`“OPEN"`, `"OPEN”`): bash `case` says no quote (`h/case.sh`), Python regex (`["“]...["”]`) says there is one. So no check runs, though the two files claim the same rule. Minor.
Fix: tell scare/inch quotes apart (require the quoted span to follow a lettering verb, or ignore a quote that follows a digit), and share one regex between kit.py, text-check.py and the bash case, for instance by letting text-check.py decide (exit 2 means "nothing to check", bash skips on that).

### 4. A crash in text-check.py is read as "the words are missing" and triggers redraws
`bin/imagine:506` treats `tc == 1` as "missing". An uncaught Python exception also exits 1 (e.g. `subprocess.TimeoutExpired` at `text-check.py:48` after 60 s, mac-ocr emitting non-JSON that starts with `{`, a `json.loads` error at line 49). stderr is discarded (`2>/dev/null`), so nothing says why.
Repro (`h/run.sh crash 'a sign "A"'`): text-check exits 1 with empty stdout, so 3 renders run (`seed=1`, `264512685`, `552191271`), the history gets `text_check: null`, and the user sees "the quoted words did not come out" three times.
Fix: wrap `main()` in a try/except that exits 3 (cannot check), or have bash require non-empty JSON stdout plus `tc == 1` before retrying.

### 5. The last try is kept, even when an earlier try was better
Every try writes the same `$OUT` (`bin/imagine:503-505`). `h/run.sh worse 'a sign "A" and "B"'`: try 1 found "A" and missed "B"; tries 2 and 3 found nothing. Result: file on disk is `image-from-seed-480659208` (try 3), history says `found: [] missing: [A, B]`, and the 1-of-2 image is gone. With `--seed` omitted the person cannot get it back except by reading the seed from stderr output scrolled earlier.
The seed recorded matches the file on disk (good), but the best try is discarded.
Fix: render to `$OUT.try$n`, keep the one with the most phrases found (ties: earliest), and move it to `$OUT` after the loop.

### 6. Text-check metadata is dishonest when no check ran
`bin/imagine:524` builds `tcj` from any non-empty `TEXT_CHECK`, including exit 2 and exit 3 outputs. Repro: `h/run.sh noocr 'a sign "A"'` gives history `text_check = {"found":[],"missing":[],"tries":1}`; `h/run.sh noquote 'a sign "" empty'` gives the same. A reader of the history (or a later tool) sees "checked, nothing quoted, nothing missing", not "not checked because mac-ocr is missing". The result line prints nothing in these cases, so the run finishes cleanly, which is fine, but the row should say `{"checked": false, "why": ...}` or `null`.
Fix: only build `tcj` when `tc` is 0 or 1.

### 7. The memory gate dies silently or prints a blank when `memory_pressure` misbehaves
`bin/imagine:470` runs under `set -eo pipefail` (line 17).
- `memory_pressure` exits non-zero (stub: `h/mem.sh fail`): the whole script exits 1 at the assignment with no message at all (pipefail makes the substitution fail, errexit fires). Output: only `Exit code 1`.
- It exits 0 but prints no `free percentage` line (`h/mem.sh empty`): `FREE_GB=""`, `${FREE_GB:-0}` is 0 so it refuses with `this Mac has  GB free now.` (blank number) and exit 13. `IMAGINE_SKIP_MEM_CHECK=1` is the only way out.
Real memory_pressure currently works (`h/mem.sh real` gives 54), so this is a robustness gap, not a live bug. Fix: `FREE_GB=$(... ) || FREE_GB=""`, and when `FREE_GB` is empty skip the check with one stderr note instead of refusing.

### 8. The "free" figure is likely generous, so the gate may not catch the case it was written for (UNCONFIRMED against a real qwen run)
`memory_pressure` reported `free percentage: 73%` in the same moment its page counts showed only about 5 GB of free pages (329413 x 16 KiB) and about 28 GB if inactive + speculative + purgeable are added (1531233 + 1276 + 15296 pages). So the gate computes about 46-54 GB "free" and lets qwen (GRANT_GB 44) start, while the 2026-11-29 failures came from zrecover stopping qwen at 33 GB of use on a similar machine state. The comment at `bin/imagine:469` says the figure "counts memory it can reclaim at once"; I could not show that this is enough for an MLX allocation, and I did not run qwen. If it is wrong, the gate passes and the 30-minute failure returns. At least log the figure in the history row so it can be checked against outcomes.
Note on scope: the gate only runs when `GRANT_GB > 32` (`bin/imagine:468`), so flux2 and schnell (32) are never blocked wrongly (held), but `dev` and any HF-repo name (`*)` case, line 41-ish) also skip it despite 12B+ weights.

### 9. zrecover grant regex is built from an unescaped filename
`bin/imagine:482` interpolates `$(basename "$OUT")` into a regex used with Python `re.search` on the full command line (`reaper.py:304`). `h/grant.py` results for `-o` paths:
- `my pic (1).png`, `a+b.png`, `pic[2].png`, `c++.png`, `x$y.png`, `img*.png`: the grant does NOT match its own process, so the run is capped at 8 GB (the exact failure the grant exists to prevent).
- `(bad.png`: invalid regex, `zrecover allow` dies, `|| ZGRANT=""` swallows it, the run proceeds with only the "no zrecover grant" note.
- `a|b.png`: alternation makes the pattern match any cmdline containing `b.png`, an over-grant.
- Unanchored: `img-1.png` also matches `xxximg-1.png.old`.
Default output names (`img-<epoch>.png`) are safe, so this only bites with `-o`. Fix: `python3 -c 'import re,sys;print(re.escape(sys.argv[1]))'` or sed-escape the name, and end with `( |$)`.

### 10. --enhance risk the commit message cannot show: quoted example in the system prompt (UNCONFIRMED, needs a model run)
`bin/imagine:119-124` rule 2 contains a quoted example (`"five red circles in a single row, evenly spaced"`) and rule 1 says quoted words stay in double quotes. The old prompt said "no quotes" to stop the model wrapping its whole answer in quotes. If gemma wraps the prompt, or echoes the example, `HAS_QUOTE` becomes true on a non-text prompt, so `text-check` treats the whole sentence as lettering and redraws 3 times. I did not call the model (instructed not to). The claim "2 fixed, 0 broken" for text pairs is also not reproducible without it.
Fix: strip one pair of enclosing quotes from `enhance_prompt` output, and phrase the example without quotes.

### 11. Retry paths for verbs (observed from reading, lines 395-403 and 489-505)
- `redo N` and `refine N`: `SEED` comes from the entry, so `SEED_GIVEN=true` and there is no retry. Correct for redo (exact). For refine ("same seed, steer"), it is arguably right, but a refine that adds a quoted word will report missing and not redraw; the commit message does not say so.
- `vary N`: `SEED=""` so it retries up to 3. Good.
- `--from` rework: retried like a new generation. Fine.

### 12. Smaller
- `secs` / `ms` in the history include all tries with no per-try figure. The `time` line says e.g. `95s` for 3 renders of a 30 s model; only the `text` row says "3 of 3 tries" and only when OCR produced a result.
- `--steps` not asked + quotes: bin/imagine already defaults flux2 to 8 steps (line 50), so claim 6 only changes the studio (kit.py:576, klein default 4). Held for the tested cases; the inch-mark case above also gives 8 steps.
- Curly vs straight apostrophe: `tokens("DON'T PANIC")` vs `tokens("DON’T PANIC")` is False both ways (`tc_probe.py`), because `’` is not in `[A-Z0-9$.']`. A prompt typed with a smart apostrophe (macOS default in many apps) will be "missing" whenever the OCR returns a straight one, or vice versa, and cause 3 renders. I did not confirm which one Vision returns. Fix: map `’` to `'` in `tokens()`.
- `$24.99` read as `$24,99` or `$ 24.99` fails (`tc_probe.py`), which is correct strictness but makes price prompts retry; the real X4 image passed (`text-check.py` on X4 image: found).

## Claims that held under attack
- `bash -n bin/imagine` clean; kit tests: 67 run, OK (`imagine-kit/.venv/bin/python -W ignore imagine-kit/tests/test_kit.py`).
- Recorded seed is the seed of the image on disk after retries (`h/run.sh worse`: file `image-from-seed-480659208`, SEED=480659208).
- `--seed` given: one render, check only reports (`h/run.sh worse ... true`: 1 render, `tries=1`).
- Empty pair `""`: no phrases, exit 2, one render, no loop (`text-check.py` on X1 image: `{"quoted": []}`).
- Missing mac-ocr (exit 3): script finishes after one render with rc 0 (`h/run.sh noocr`); only the history row is misleading (finding 6).
- `set -e` does not kill the loop on any non-zero inside it (all `if`/`||` guarded; `$HAS_QUOTE && ! $SEED_GIVEN && ...` is safe in all four combinations, exercised in `h/run.sh`).
- The refusal does not touch flux2/schnell (`GRANT_GB` 32 is not `> 32`).
- Mixed bash 3.2 `case` with curly quotes works under `/bin/bash` and `env bash` (both 3.2.57, `h/case.sh`).
- Repeated phrase `"OPEN" ... "OPEN"` is checked independently and both pass on one occurrence (`tc_probe.py`, "two same"); same as the old eval behaviour, only noting it.
- Single-word quote, price, lowercase phrase vs uppercase image: matched correctly.
- kit.py regex gets 8 steps for straight and curly quotes, and an explicit `steps` wins (test `test_quoted_words_get_more_steps_unless_steps_were_asked_for`); unmatched single quote gives no change.

## Not verified
- Any actual render, the enhance model output, qwen behaviour under memory gate, what Vision returns for apostrophes.
