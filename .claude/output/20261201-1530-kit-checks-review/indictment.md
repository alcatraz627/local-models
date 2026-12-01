# Indictment: image kit checks (958c19e, 17edfd3, d31d839)

**Verdict: worse than reported.** The plumbing holds: the kit is standalone, "cannot tell" never becomes a pass, the page is unchanged, and the verify guard can fail. The request reader does not hold. On ordinary prompts it fails pictures that are correct, and then `--tries` tells the person to rewrite a prompt that was already right. Claims 2, 6 and 9 are refuted. Claims 3 and 5 are true but leave gaps (a silent drop, a fix nobody can act on). The agent contract in AGENTS.md is now stale.

All runs used the stand-in engine (`IMAGINE_KIT_FAKE=1`) with data in `/tmp/kitreview/data*`. Pictures were drawn with PIL as stand-ins for real renders, and OCR came from a fake `mac-ocr` on PATH (`/tmp/kitreview/fakebin/mac-ocr`). Driver scripts: `/tmp/kitreview/drive.py`, `tries.py`, `noscipy.py`, `checkjson.py`, `quotes.py`, and `/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/dd3f11de-e176-465b-a337-2f601570339a/scratchpad/read_prompts.py`.

## Findings

| Rank | Evidence | Anchor | Claim refuted | What is broken | Proof |
|---|---|---|---|---|---|
| 1 | EXECUTED + CITED | Hard rule 2; claim 2; standing constraint "ALL possible cases" | "Reader never false-fails" | When no colour is given, a count check counts **every** object on a plain background and ignores the noun (checks.py:214). Any prompt that names two kinds of thing fails a correct picture. The reader also counts numbers that describe parts of one thing, and idioms. | F1 below |
| 2 | EXECUTED | claim 2, hard rule 2 | "Reader never false-fails" | A number inside quoted text is read as a count too. A poster that says "5 cats" must show 5 objects. | F2 |
| 3 | EXECUTED | claim 9, hard rule 2 | "`check N` on an edit with quoted words is sensible" | Any quoted word, scare quotes included, becomes required text that must be the **only** text in the image (extra=0, checks.py:310). Several quotes are joined and must appear in order, side by side. "change 'OPEN' to 'CLOSED'" demands both words, so a perfect edit fails. | F3 |
| 4 | EXECUTED + CITED | claim 2; goal "work WITH" | "Reader never false-fails" | `refine` joins the old prompt and the change into one (kit.py:1266), and the reader reads both. A refine from five circles to three can never pass every check. | F4 |
| 5 | EXECUTED + CITED | Goal: "share the ./imaging tooling with someone else" | (implicit) agent contract unchanged | AGENTS.md:44,66 says `check N --json` returns `changed_pct`. It now returns `{"asks":[...],"change":{...}}`. A prompt-only image used to fail with `nothing_to_compare` and now exits 0. AGENTS.md was not touched in any of the three commits. | F5 |
| 6 | EXECUTED | README "checks each"; standing constraint | "A cannot-tell is never a pass" (survives, but goes silent) | When the checks cannot load, `gen --tries` swallows the error (kit.py:1649-1650): exit 0, no check lines, no summary. An install made before scipy was added hits this. The kit suite also fails under the `python3` fallback that verify.sh:63 uses when there is no kit venv. | F6 |
| 7 | EXECUTED | claim 6 | "gen --tries --json is machine-readable" | Every line parses as JSON, but each try's record is printed *before* it is checked, so stdout carries no per-try checks, only a prose summary. When every check is "cannot tell", the summary still says "None passed every check." and gives no reason, so a caller cannot tell "failed" from "nothing could be measured". | F7 |
| 8 | EXECUTED + CITED | claim 5; goal "share" | "Text check works for shared users" | It is honest (it says "cannot tell"), but the reason it gives names `mac-ocr`, a tool from the owner's Homebrew setup (`/opt/homebrew/bin/mac-ocr`). No kit doc mentions it (rg finds 0 hits outside checks.py), install.sh does not install it, and it cannot exist on Linux. There is no fix line. | F8 |

### F1: count checks fail correct pictures

The reader, on realistic prompts:

```
$ .venv/bin/python scratchpad/read_prompts.py imagine-kit
'two kids playing with 3 balls' -> [count 2 kids, count 3 balls]
'a woman with two children'     -> [count 2 children]
'a tree with 3 branches'        -> [count 3 branches]
'a car with its 2 headlights on'-> [count 2 headlights]
'the 2 towers of a bridge'      -> [count 2 towers]
'a cat with nine lives'         -> [count 9 lives]
'20 dollars in coins'           -> [count 20 dollars]
'five guys burger'              -> [count 5 guys]
'4 seasons in one frame'        -> [count 4 seasons]
'a dog with 4 puppies on grass' -> [count 4 puppies]
```

Measured on correct stand-in pictures (white background, separate shapes):

```
$ .venv/bin/python /tmp/kitreview/drive.py imagine-kit
--- two kids and 3 balls, drawn correctly (2 tall + 3 small shapes)
    pass=False  Asked for 2 kids: counted 5. Not 2.
    pass=False  Asked for 3 balls: counted 5. Not 3.
--- a woman with two children, drawn correctly (3 figures)
    pass=False  Asked for 2 children: counted 3. Not 2.
--- a tree with 3 branches (one tree)
    pass=False  Asked for 3 branches: counted 1. Not 3.
--- a cat with nine lives (one cat)
    pass=False  Asked for 9 lives: counted 1. Not 9.
```

The cause is checks.py:214, `mine = [o for o in objs if not p.get("color") or o["color"] == p["color"]]`. The noun is never used in measuring. That worked for the eval's curated prompts ("five red circles on white"), but the kit runs it on whatever a person types. The plain-background gate (checks.py:123) turns busy photos into "cannot tell", which limits the damage to plain-backdrop pictures. Those are exactly what `--style product` asks for: "a studio product photograph on a plain backdrop" (kit.py:110). NOT_SEPARATE (asks.py:24) is a short word list and does not cover branches, headlights, towers, lives or seasons. UNCONFIRMED: real renders were not made. The mechanism is shown on stand-ins.

### F2: numbers inside quotes become counts

```
'a poster that says "5 cats"'   -> [count 5 cats, text "5 cats"]
"a banner reading 'Top 10 tips'"-> [count 10 tips, text "Top 10 tips"]

--- a poster that says "5 cats" (one poster)
    pass=False  Asked for 5 cats: counted 1. Not 5.
```

counts() (asks.py:40) scans the whole prompt and does not skip the spans that quoted() returns.

### F3: quoted words, in new pictures and edits

```
'a "vintage" style photo of a car' -> [text "vintage"]
"a 'cozy' cabin in the woods"      -> [text "cozy"]
'a so-called "smart" fridge'       -> [text "smart"]
"a rock 'n' roll poster"           -> [text "n"]
"a cafe sign 'Joe's Diner'"        -> []           (the sign's words are missed)

--- edit: change the sign from 'OPEN' to 'CLOSED', OCR reads 'CLOSED'
    pass=False  Asked for the words "OPEN CLOSED": read "CLOSED".
--- edit: make the sign read 'CLOSED', OCR reads 'CLOSED' + hours line
    pass=False  Asked for the words "CLOSED": read "CLOSED Mon-Fri 9-5".
--- she says 'HI' and he says 'BYE'; OCR order BYE then HI
    pass=False  Asked for the words "HI BYE": read "BYE HI".
--- a poster that says "5 cats" (OCR read nothing)
    pass=False  Asked for the words "5 cats": no text could be read.
```

A scare-quoted word in a picture with no text gets the last branch above ("no text could be read", pass False). The kit's own hint on a text failure is "put each line in its own quotes" (kit.py HINTS). read() then joins those lines into one string that must appear together and in order (asks.py:87, checks.py:308), so following the hint produces more of these failures. In an edit, the source photo's other text (opening hours, labels) always counts as extra words.

### F4: refine reads both prompts

```
--- refine of 'five red circles' with 'make it three red circles', drawn with 3
    prompt='five red circles on white. make it three red circles' mode=new
    pass=False  Asked for 5 red circles: counted 3. Not 5.
    pass=True  Asked for 3 red circles: counted 3.
```

`follow_up("refine")` builds `f"{e['prompt'].rstrip('.')}. {change}"` (kit.py:1266). Only `mode == "edit"` turns off counting (asks.py:79), and a refine of a prompt-only image has mode `new`.

### F5: the agent contract changed and AGENTS.md did not

```
$ .venv/bin/python /tmp/kitreview/checkjson.py imagine-kit
check 8 --json rc=0 top-level keys=['asks', 'change'] 'changed_pct' at top level: False
check 1 --json rc=0 top-level keys=['asks'] 'changed_pct' at top level: False
```

AGENTS.md:66 says "`./imagine check N --json` returns `changed_pct`, and for a region `inside_changed_pct` and `outside_changed_pct`". `git show --stat` for the three commits lists README.md and no AGENTS.md. A Claude session a shared user points at AGENTS.md will read `changed_pct` at the top level and not find it.

### F6: gen --tries goes silent when the checks cannot load

```
$ /usr/bin/python3 /tmp/kitreview/noscipy.py /tmp/kitreview/fresh/imagine-kit /usr/bin/python3
===  ['gen', 'five red circles on white', '--tries', '2'] rc 0
stdout: #1  .../img-...png
    klein · 4 steps · seed 569141686 · 1024x1024 · 0 s
#2  .../img-...png
    klein · 4 steps · seed 767351076 · 1024x1024 · 0 s
===  ['check', '1'] rc 1
stderr: imagine: The picture checks cannot load (No module named 'numpy').
  Run: ./install.sh
```

`check` tells the person what to do. `--tries` says nothing. install.sh adds scipy only when it runs again (install.sh:96), so a kit installed before 958c19e and then updated has no scipy, and hits this path. Same cause in the suite:

```
$ /usr/bin/python3 -W ignore /tmp/kitreview/fresh/imagine-kit/tests/test_kit.py
Ran 81 tests ... FAILED (failures=1, errors=1, skipped=4)
ERROR: test_a_request_with_nothing_measurable_gives_no_checks  (No module named 'numpy')
FAIL:  test_gen_with_tries_checks_each_and_sums_up  (0 != 3)
```

The other 79 tests pass or skip under system python as designed. verify.sh:63 falls back to `python3` when there is no `imagine-kit/.venv`. The two new tests do not skip the way their neighbours do.

### F7: --tries --json

```
$ .venv/bin/python /tmp/kitreview/tries.py imagine-kit
=== gen ['five red circles on white', '--tries', '3', '--seed', '40', '--json'] rc 0
  JSON ok: {'prompt': ..., ...} | has checks: False      (x3)
  JSON ok: {'summary': 'None passed every check. Counts come out right more often ...'}
=== gen ['a sign that reads "OPEN"', '--tries', '2', '--json'] rc 0   (no mac-ocr)
  JSON ok: {...} | has checks: False   (x2)
  JSON ok: {'summary': 'None passed every check.'}
```

`run()` prints the record (kit.py:1611) before `check_asks` writes `checks` onto it (kit.py:1648). The per-try results exist only in history.jsonl. When every check is "cannot tell", the summary is "None passed every check." with no reason, even though none of them failed.

### F8: the text check on a shared machine

```
--- no mac-ocr on PATH
    pass=None  Asked for the words "OPEN": cannot tell. mac-ocr is not installed, so the text cannot be read without a model
$ which mac-ocr  ->  /opt/homebrew/bin/mac-ocr
$ rg -n "mac-ocr|ocr" imagine-kit -g '!checks.py'  ->  (no output)
```

It is honest, and claim 3 holds on this path. But a person on Linux will never get a text check, and a person on another Mac is told to install a tool the kit never names or provides.

### REASONED (1)

`./imagine check N` used to only read the history. It now writes it (`update_entry`, kit.py:790). `_hist_lock` is a `threading.Lock` (kit.py:281), so it does not cover another process. A `check` run while the page server is saving a render can lose one of the two writes. Each write is a whole-file read-then-replace (kit.py:322-326). The same race already existed for CLI `gen` with the server running, but `check` is new to it.

## Failed attacks

- **Standalone (claim 1) holds.** `git archive HEAD imagine-kit`, unpacked alone in `/tmp/kitreview/fresh`, ran `RequestChecks` (9 tests) OK with the kit venv's interpreter. `rg "local-models|\.\./|parents\[|lib/measure|probe/"` over the kit's .py and .sh files finds only a comment and a test path inside the kit. measure.py imports only stdlib, numpy, PIL and scipy.
- **Style sentences are not read.** `check_asks` reads `e["prompt"]`, not `full_prompt` (kit.py:786). No STYLES text ever reaches the reader.
- **"Cannot tell" never passes (claim 3), apart from F6's silence.** `None` stays `None` in `ask_words` ("cannot tell"), in the `--json` output (`"pass": null`), on the history record, and in `tries_summary` (where `all()` treats None as not passing).
- **Page unchanged (claim 4) holds.** `/api/check` still calls `check_change` (kit.py:1487-1488). app.html:1095 shows only `r.words`, and app.html never reads `checks`. ui_landing.js:176 and ui_walk.js:70 assert `/Measured/` on the change path only.
- **The verify guard can fail (claim 8) holds.** I changed line 15 of imagine-kit/measure.py and `cmp` said "differ: char 622, line 15", exit 1. Restored from a copy, `cmp` was clean and `git status` empty.
- **scipy pin (claim 7) partly holds.** `uv pip compile --python-version 3.12 --python-platform x86_64-manylinux_2_28 --only-binary :all:` resolves scipy==1.18.1 with numpy==2.5.5 and pillow==12.2.0. UNCONFIRMED: no install or import on a real Linux box, and no resolve against the full torch/diffusers set.
- **Bounds.** `--tries 0` exits 2 with "--tries wants a number from 1 to 8."
- **Guards that held:** "a 4-panel comic", "1920s car", "top 10 list poster", "a pair of shoes", "six-pack", "5 o'clock", "a family of four", "a 50 year old man", "a 2x2 grid of photos", "an 8-bit sprite" and "two hands holding a cup" all read nothing.
- **The kit suite in the kit venv:** 81 tests OK.

## Verdict

Moving the checks into the kit was done cleanly. It stands alone, the measurer copy is guarded, and "cannot tell" stays honest. Slices 2 and 3 were proven on prompts written by the person who wrote the reader, which is the `[real-input-distribution]` trap. The eval's count check counts every object, which is safe only when the prompt names a single kind of thing on a plain background. The kit now applies it to anything a person types. The result is false fails on everyday plain-backdrop prompts (two kinds of thing, parts of one thing, idioms, numbers inside quotes, scare quotes, refines, edits with quoted words). `--tries` turns each false fail into "None passed every check" plus advice to change a prompt that was correct. That is the opposite of a suite a person can work with, and a fail the kit invents breaks hard rule 2 as surely as a model's guess would. The fix direction is the owner's call, not this review's: read fewer things (only "N [colour] shape-word" on a plain background, and nothing inside quotes) or say "cannot tell" more often. AGENTS.md also needs the new `check --json` shape before the kit is shared.

Coverage: files=15 checks=standalone-archive,reader-on-realistic-prompts,quote-edge-cases,count-on-correct-pictures,refine,edit-quoted-text,multi-quote-order,no-ocr,check-json-shape,tries-json-parse,tries-no-checks,suite-under-system-python,verify-guard-mutation,scipy-linux-resolve,page-api-and-ui-tests,style-text,tries-bounds skipped=real-model-renders,ui_*.js-browser-runs,full-verify.sh,linux-install findings=8
Observations: The "of" rule (asks.py:48) also hides real counts ("a bowl of 3 oranges", "a deck of 52 cards", "a 3d render of 2 chairs" read nothing). These are misses, not false fails, so they are not ranked. `check` exits 0 whether the checks pass or fail, so a script has to parse the JSON to know the result. probe/imagegen/checks.py reassigns HERE and ROOT after `globals().update` and gets the right repo root; checked, fine. The report was written inside the worktree because the harness blocked writing to the main tree. One empty folder was created at the main-tree path before that block: /Users/alcatraz627/Code/local-models/.claude/output/20261201-1530-kit-checks-review


## Dispositions (commit 8880038, the review fixes)

| Finding | Disposition |
|---|---|
| Counts with no colour fail correct pictures | fixed: a count is read only when a colour names it |
| Idioms and parts of one thing counted (branches, headlights, lives, dollars) | fixed: added to the parts-and-measures list |
| Number inside quoted text counted | fixed: quoted spans are removed before counting |
| Scare quotes read as required text | fixed: text only after a cue word (reads, says, headline, label, sign and similar) |
| Several quotes joined and order-bound; other text forbidden | fixed: one check per phrase, other text allowed |
| from OPEN to CLOSED asks for both | fixed: only the word after to |
| refine joins prompts, so old count stays | fixed: newest number for the same thing wins |
| AGENTS.md describes old check output | fixed |
| gen --tries silent when checks cannot load | fixed: says so once on stderr |
| Tests fail under the system python3 fallback | fixed: skipped without numpy, scipy and Pillow |
| --tries --json omits per-try checks | fixed: a {id, checks} line per try |
| All cannot-tell summary reads as a failure | fixed: says no try could be checked, and why |
| mac-ocr undocumented | fixed in README and AGENTS.md; Linux text reading still absent (deferred: needs a reader such as Tesseract) |
| scipy on Linux | UNCONFIRMED, unchanged |
