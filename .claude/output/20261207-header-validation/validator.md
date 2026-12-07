ISSUES-FOUND: 4 major, 3 minor, several nits; the answer still prints twice on local-model runs, and held notes show up late, get lost on Ctrl-C, and the header can run far past 100 columns.

Range validated: aa69b18..f898e62 (HEAD at start was f898e62; other sessions have since committed on top, e.g. b67c6fc, which I did not validate).

How I ran it: the real working tree had another session's uncommitted edits to lib/style.py and probe/fixtures/style-contract.py when I started (its style-contract run was red mid-edit), so I extracted f898e62 with `git archive` into `/private/tmp/claude-501/s/026713688491/scratchpad/lm` and ran everything there. Mutations were applied to that copy and undone by re-extracting the originals. I never edited a file in /Users/alcatraz627/Code/local-models.

Baselines on the f898e62 copy: `probe/fixtures/agent-contract.py` 32 of 32 pass (90s), `probe/fixtures/style-contract.py` 7 of 7 pass.

## Ranked findings

### 1. MAJOR: the answer still prints twice on local-model runs (B9 fails for the owner's main case)

`follow()` holds only the LAST note and drops it if the answer starts with it (lib/agent:1352-1358). A local run that took its own lease writes one more note after the answer: `cleanup()` calls `self.step("note", release_lease(...))` (lib/agent:1192-1193) from `finish()` before the result and `done` state are written (lib/agent:1153). That note ("unloaded gemma4:e4b") becomes the held one, so the answer note is flushed to stderr when it arrives, and the answer then prints again on stdout.

Repro (synthetic run folder driven through the real `follow()`, `scratchpad/follow_probe.py`):

```
stderr:  > The sum is 28.
         > unloaded gemma4:e4b
         finished · 1 steps · ...
stdout:  The sum is 28.
```

Same duplicate with `--think` (a `think` step is logged after the answer note, lib/agent:1151-1152), and with a final message of two text parts (`Part A`, `Part B`: the answer starts with Part A, so Part B is printed as a note and again as the answer). The shipped test never sees it: the fake provider has kind "test", takes no lease, and has no `--think`. Every cold local run (the `○` case) takes a lease, so the duplicate the owner complained about is unfixed exactly where they use it most.

Suggested fix: hold the last note that came from the model (skip lease, think and runner notes when choosing what to hold), or compare against the answer's lines rather than only the final step.

### 2. MAJOR: intent lines now appear only after the next step finishes (live-view regression)

Each note is held until another step line arrives (lib/agent:1344-1353). The next step line is printed when a tool COMPLETES, so "what the model is about to do" is no longer shown while a long tool runs. Same script on both commits (`scratchpad/live_probe.py ... slownote`: note, glob, then note + `shell sleep 8`):

```
aa69b18:  1.3s  > Second intent before a long tool.     9.5s  · shell sleep 8
f898e62:  8.8s  > Second intent before a long tool.     8.8s  · shell sleep 8
```

The note arrives 7.5s later than before, together with the tool result. The H7 test only checks that the first intent line comes before the first tool line (it passes because the first note is released by the first tool). Mutation A3 (never flush the held note on a later step) was caught only by H7, so that guard is thin: it does not cover this delay.

### 3. MAJOR: the header is not two short lines when `--check` or `--dir` is realistic (B1 only holds for the bare run)

lib/agent:1570-1581 puts the full `--check` command on line 1 and every folder path on line 2, with no cap. Measured through `header()` (`scratchpad/width_probe.py`):

| Case | Line 1 | Line 2 |
|---|---|---|
| bare cloud run | 39 | 64 |
| `--check "bash scripts/verify.sh" --web` | 72 | 64 |
| the recompute check from agent-contract.py | 176 | 64 |
| three `--dir` folders under ~/Code/versable | 39 | 170 |

A local parent must have `--check` (lib/agent:1525), so every local run carries a check command on line 1. The owner's complaint was a line too long to read; this moves the length around instead of bounding it. Suggest truncating the check with an ellipsis (it is already in spec.json and the footer says pass or fail) and showing folders as `~/a +2` past a width.

### 4. MAJOR (judgment call, owner's words): the deviation drops yellow-for-cold and green-for-warm

The owner said: "use a colored icon for in-house model run (yellow for cold, green for warm)". The committed build colours the glyph by family and only dims it when cold (lib/style.py:121-123, docs/terminal-style.md:24). Warm and cold local models therefore differ by shape (`●` vs `○`) and brightness; there is no green and no yellow anywhere. I do not read the later doc comment ("a specific color per model provider ... another around it from the ascii symbol to the -4-hydrogen") as cancelling an explicit statement about state colours: it is about the family colour of the name, and both can hold (state colour on the glyph, family colour on the name). So this drops something they asked for. A follow-up commit (b67c6fc, "Local model glyph: green when loaded, yellow when it still has to load") now exists; I did not validate it. One thing to check in it: in the uncommitted diff I saw before it landed, `STATE["warm"]` was 34, which is also the gpt family colour (lib/style.py FAMILIES), so a gpt `☁` and a warm local `●` would be the same green and only shape tells them apart.

### 5. MINOR: Ctrl-C loses the held note

`attach()`'s `on_int` calls `finish_output()` directly (lib/agent:1587-1590); `held_note` is a local of `follow()` and is never flushed. Repro (`live_probe.py ... interrupt`, SIGINT at 9s while a `sleep 20` tool runs): `steps.log` ends with `{"kind": "note", "text": "Last intent before the interrupt."}` but stderr shows only the first intent, the glob step, and `stopped · 1 steps ...`. The last thing the model said before the stop is missing from the screen.

### 6. MINOR: a failing `lm_style` aborts the `lm opencode` launch under `set -e`

bin/lm:813 is an assignment whose value holds a command substitution: `_oc_lease="  $(lm_style glyph time) ..."`. Its exit status is the substitution's, and bin/lm runs under `set -eo pipefail` (bin/lm:9). `scratchpad/sete.sh` with a bad LM_ROOT_DIR: the `printf ... "$(lm_style ...)"` shape survives, the assignment shape exits 2 before opencode starts. Low odds (needs python3 or style.py broken, and a TTY), but a decorative header should not be able to stop a coding session. The gemini and gpt footers use only the printf shape and are safe (both end in `exit 0`).

### 7. MINOR: guard gaps, found by mutation

| Mutation (on the copy) | Result |
|---|---|
| variant shade uses the base code (lib/style.py:123) | style-contract RED (good) |
| `LM_ASCII` ignored | style-contract RED (good) |
| locale chain cut to `LANG` only | style-contract RED (good) |
| `LC_CTYPE` dropped from the locale chain | still GREEN: LC_CTYPE and LC_ALL=UTF-8-with-LANG=C are untested |
| NO_COLOR/TERM=dumb check removed (style.py:53) | still GREEN when stderr is not a tty (as under verify.sh): the NO_COLOR test calls `style.model(...)` with the default stream, so it is vacuous off a terminal |
| answer printed on every note, no hold (lib/agent:1344-1353) | agent-contract RED (header test counts the answer twice) |
| never flush held note on a later step | agent-contract RED (H7 only) |
| never print the held note at `done` when it is not the answer (lib/agent:1360-1361) | still GREEN (intent lost when the answer is empty) |
| drop the held-note flush before a question pause (lib/agent:1363-1365) | still GREEN (live check on the original shows `> I need a choice.` is displayed, so the code works, it is just unguarded) |

Nothing tests `lm_style`, the q footer, the gemini footer, the gpt footer or the opencode launch line, so B6 and B8 for those tools are unguarded. I exercised them by hand (below).

### 8. MINOR: leftovers outside the new standard

- lib/gemini-stream.py still hard-codes `✓`, `✗`, `→`, `…`, `·` and cyan/red codes (lines 61, 80-96, 110); under `LM_ASCII=1` the live view still prints non-ASCII. The model line and answer label did change.
- lib/research:875 still prints the old footer shape (`model · Nms · lm gemini show -1`), so the gemini family now has two footer styles.
- docs/q-spec.md:71 still documents the old q footer (`· <in> in / <out> out · <tok/s> · <s>`).
- `docs/terminal-style.md:10` says a glyph is one step dimmer than its text, but the model glyph (warm and external) is full colour and the footers print glyphs inside an already dim line, so the glyph is the same dimness as the text there. B7 holds for the lm agent header glyphs only.

### Nits

- `style.ascii_only()`: `LM_ASCII=0` counts as set and forces ASCII (style.py:65). `LC_ALL=en_US` (no codeset) is ASCII. With no locale variables the answer comes from `locale.getpreferredencoding`, which is always UTF-8 on this Python 3.15.
- `split_model`: only the first `/` is stripped (`a/b/gemini-3` becomes family "other"); `gptq-model` matches gpt (no word boundary); `""` and `"google/"` print a bare glyph. `model()` raises KeyError on an unknown `where`.
- `duration`: 59.96 prints `60.0s`; under 100ms prints `0s` (the gpt footer for 95ms shows `⏱ 0s`); a stopped run recovered by `mark_dead` has `secs: None` and prints `⏱ 0s`.
- Family colours: gemini 33 and deepseek 39 are both bright blues, close enough to confuse in a small glyph.
- The footer says `finished` for exit 0 while `lm agent -h` still says "Exit: 0 passed" (lib/agent:1238).
- `lm_style` adds a ~20ms python start per call (4 per footer); not noticeable.

## What held under attack

1. Held-note logic through the real `follow()` (15 synthetic runs, `scratchpad/follow_probe.py`) plus real runs against the stand-in model: multi-line answer prints once; last note different from the answer is printed before the answer; a tool step after a note releases it in order (no step lost or reordered); child notes (tag prefix) never match the answer and print; an empty answer prints the note; a pause on a question prints the held note then the question (live run: `> I need a choice.` then `? Which file?`); `--json` prints nothing new. The only losses are findings 1 (duplicates), 2 (delay) and 5 (Ctrl-C).
2. `ascii_only()`: LC_ALL=UTF-8 only, LC_CTYPE=UTF-8 only, LANG=en_US.utf8, LANG=C.UTF-8, LC_ALL=C over LANG=en_US.UTF-8, POSIX all behave as the C library would. `use_color` is False for a stream with no `isatty`, one whose `isatty` raises ValueError, and under NO_COLOR or TERM=dumb even with LM_FORCE_COLOR.
3. `split_model` on `""`, `"google/"`, `ollama/qwen3:30b`, `GPT-6`, `gemma`, `xgemini`, `Gemma4`: no exception, sensible family (nits above).
4. `LM_ROOT_DIR` is exported by `bin/_lib.sh:14` and is absolute in all four callers because each computes `DIR` with `cd ... && pwd` (lib/gemini:27, lib/gpt:17, bin/q:20, bin/lm:10) before sourcing it. gemini and gpt footers cannot be killed by a style failure. Footers print only on a TTY (`[ -t 2 ]` in gemini and gpt, `sys.stderr.isatty()` in q). Real TTY runs via `script`: `lm gemini -m neon` shows the live model line, the answer ONCE, and `☁ gemini-4-neon  ⏱ 6s · gemini-cli · # lm gemini show -1`; with `LM_ASCII=1` it is `^ ... T 4.3s ... #`; `lm gemini -m neon --json` has clean JSON on stdout and empty stderr; one `q -m small` run showed `○ gemma4-e4b-warm  81 in / 2 out · 98 tok/s · ⏱ 1.7s · # q show 1`; the exact lm gpt footer statement run under `set -e` with stand-in values printed correctly and the script continued.
5. gemini-stream.py: `follow FILE PID --no-answer` parses correctly; `lm gemini watch` (no `--no-answer`) still shows `answer: ok`; `render` with `--color` takes the colour path.
7. Nothing parses the old header or footer text except docs (finding 8) and agent-contract.py, which the commit updated. No code reads stderr for "passed".
8. B5 (gemini 33 vs 67, one hue) and B8 for the agent header confirmed from ANSI and ASCII captures.

## UNCONFIRMED

- B2 and B3 live (warm and cold local agent run): not run (no model loads allowed); the warm/cold choice rests on `ollama_expiry` (lib/agent:1570) and the code path was only exercised with the stand-in (kind "test" shows `○`).
- B12 and the render of the glyphs themselves (`⏱ ☁ ⚒ ⌁` width and emoji-versus-text presentation on the owner's terminal, dark and light): no screenshot was read.
- lm gpt real run: not made (scarce); footer checked by running its exact statement.
- Real Ctrl-C from an interactive TTY: I sent SIGINT to a piped run, which takes the same `on_int` path.

## Artifacts

Created and still present: everything under `/private/tmp/claude-501/s/026713688491/scratchpad/` (the f898e62 and aa69b18 extractions `lm/` and `lm-base/`, the two tarballs, the probe scripts `follow_probe.py`, `live_probe.py`, `style_probe.py`, `width_probe.py`, `sete.sh`, `gptfooter.sh`, `mutate.py`, and the `script` captures). The copy's own logs hold 4 gemini rows and 1 q row. Temp folders `followprobe-*` in the system temp dir were trashed. Not mine: `lm-agent-contract-wsvwpk0s` in the system temp dir and its runner (pid 11100, a run of the REAL tree's lib/agent) belong to another session's test run. The real repo's `git status` shows only other sessions' changes (bin/_lib.sh, bin/lm, lib/agent, lib/verbs.*, new lib files); none are mine. No commits, no pushes.
