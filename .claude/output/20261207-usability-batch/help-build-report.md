# Help build report, 2026-12-07

Status: partial. Every help screen is on one renderer and the contract is green. The full `scripts/verify.sh` was green except two checks I did not cause (below), and I did not re-run all of it after the last small edits.

## 1. The red run (fixtures first)

`probe/fixtures/help-contract.py` was run against an untouched checkout of HEAD (a detached worktree, since removed). Result: 2131 failures across 42 screens and 46 pages. Full output: `/Users/alcatraz627/Code/local-models/.claude/output/20261207-usability-batch/help-contract-red-run.txt`. Breakdown of what it caught: 458 wrapped or stacked rows at 100 columns, 65 flags or subcommands the parser accepts that no screen names, and about 1000 more for titles in the old shape, em-dashes, hidden rows not kept in place, closing lines that miscount, notes over two lines, missing USAGE or EXAMPLES, colour outside the table, and exit codes.

## 2. What was built

- `lib/helpfmt.py` is the one renderer. Shell tools collect rows with `_title _sec _cmd _opt _ex _note` and print with `_help_end` (one python3 call, stdlib only, so display width is measured in characters and bash 3.2 byte padding is gone). `_more` starts hidden rows, `_less` ends them. Python tools (`lib/verbs.py`, agent, research, probe, bench, net) import `Screen`. The kit stays standalone and carries a small copy of the same rules.
- Width: `COLUMNS`, else the terminal, else 100. Label column per section from the longest label. A row that does not fit stacks (label, then description indented). Titles and the closing line wrap under themselves on narrow terminals. Notes are separated by a blank line and wrap at 100 at most.
- `--all` keeps every hidden row inside its own section; the closing line is `lm agent -h --all   3 more rows in OPTIONS, 1 in NOTES` and is absent when nothing is hidden.
- Title is `name · summary` with a dim `·`. Colour follows stdout; `LM_FORCE_COLOR` now also turns it on in `bin/_lib.sh` so colour can be checked without a terminal.
- `lib/model-table.py` prints the one models table (MODEL, RUNS ON, SIZE, ROLE; glyph and family colour from `lib/style.py`, which I did not touch). `lm models` and `lm status` both use it. Cloud rows carry no size. The role column also says which tool each Gemini name is the default for (D7).

## 3. What changed per tool

- Front door (`lm`, `lm more`, `lm help`, `lm help <job>`, `lm examples`, `lm --capabilities`): rebuilt in `lib/verbs.py` on the renderer. New registry fields `front_examples`, `front_options`, `front_notes`, `help_index_notes`. `lm more` now lists ask, hear and studio. `lm examples` has single-word headings, `$` rows and no duplicates.
- Verb pages (`bin/lm` `verb_help`): every verb now has USAGE, EXAMPLES and, where it has flags, OPTIONS; `lm again --dry-run` and the `lm models` flags are named.
- q, see, review, warm, imagine, hear, gemini, gpt, fleet, rag, index, ui-verify: rewritten in shape, hidden rows moved inside their sections, undocumented flags and subcommands added (q restart and `--`, see history and `--`, review history and show, imagine history --json, hear voices, gemini --all and --discover, gpt --discover, research --no-fallthrough).
- warm: one default stated once ("default lease: small 2h, others 60m"), `--all-matches` and the multi-name form documented (per the lead's note).
- agent: the 15-line wall is now rows and short notes; `--gcc` and `ps --brief` are named.
- research: the 18-line NOTES moved to a new section of `docs/CAPABILITIES.md` ("What `lm research` reads and how it checks"); help keeps two short notes.
- probe, bench: own renderer calls; bench no longer uses argparse help.
- net: `-h` and `lm net help` are one screen; the HTTP API block now lives in `docs/CAPABILITIES.md` section 8.
- studio: `lm studio -h` and `lm studio help` name `lm studio`; the kit takes `IMAGINE_KIT_NAME`.
- opencode: a real `-h` instead of a registry page (also names `--gcc`, added by another change).
- Registry and intent text shortened to fit one line each; em-dashes and jargon (MoE, envelope, "pin") removed; D2 (image time) now says 10 to 20 seconds everywhere; D5 fixed.
- Contradictions and gaps from the inventory handled: D1 to D8, E1 to E10, H1 to H4, F1, F2. Not mechanically checked: "a default is stated once" (no generic detector; warm was fixed by hand).
- `lib/verbs.py tool_rows` (feeds completion and man pages) now runs help at `COLUMNS=300` so it never reads stacked rows. `lib/models.py help_line` is now one short line.

## 4. Mutation tests (bin/review, each restored by copying the original back)

| Planted | Result |
|---|---|
| `--zz-planted` arm in the parser | RED: "the parser accepts --zz-planted but neither -h nor -h --all names it" |
| a 140-character `--full` row | RED: "wrapped or stacked row at 100 columns" (two lines) |
| a note running to 4 lines | RED: "a note is 4 lines (two at most)" |
| a hidden `review planted` usage row printed under EXAMPLES | RED: "row 'review planted' in EXAMPLES is not an example" |
| restored | GREEN: `help-contract: 42 screens and 46 pages, every rule held` |

## 5. Final runs

- `python3 probe/fixtures/help-contract.py` (run in about 6 s, 8 workers): `help-contract: 42 screens and 46 pages, every rule held`
- `.venv/bin/python probe/fixtures/verbs-drift.py`: `746/746 checks passed`
- `python3 probe/fixtures/research-contract.py`: `99 ok, 0 failed (research contract)`
- `bash probe/fixtures/lm-usage-contract.sh`: `110 ok, 2 failed`. The two failures are `lm opencode -m neon resolves` and `-m big resolves`. They come from another agent's uncommitted work in the same tree (the gcc block in `bin/lm` that adds `--standalone` before `run`). I did not stage those hunks.
- `bash scripts/verify.sh` (full, started before my last edits): `63 passed, 2 FAILED`. The two were those opencode checks and the research contract text check, which I then fixed (`lm research ` title) and re-ran green. I did not repeat the full run: UNCONFIRMED that the whole suite is green end to end.
- Wired into verify: `scripts/verify.sh` line "help screens: every tool's -h and -h --all follow docs/help-guidelines.md".

## 6. Commits (pushed to main)

- f736232 One help renderer for every lm tool, and a contract that checks it
- 6ca7c41 Move every tool's -h onto the shared help renderer
- 2f536c5 lm front door, verb pages and models table use the shared renderer

`git diff --stat -G "AIza|sk-|ghp_|BEGIN .*PRIVATE KEY"` printed nothing before committing. Shared files (`lib/agent`, `lib/lmnet.py`, `bin/lm`) were staged hunk by hunk so another agent's unfinished work (agent steps, `/v1/models`, opencode gcc) was left uncommitted.

## 7. Not done or deferred

- UNCONFIRMED: full `verify.sh` green after the last edits (see above).
- DEFERRED: `docs/help-guidelines.md` does not yet describe `_more`/`_less` or `lib/helpfmt.py`; it is the lead's file.
- DEFERRED: "a default is stated once" has no automatic check.
- The env-access hook nudged on `COLUMNS`, `NO_COLOR`, `TERM` and `LM_FORCE_COLOR` reads in `lib/helpfmt.py` and the contract. These are terminal-environment variables (as in `lib/style.py`), not config values, so they stay out of `config.sh`.
- The contract's `lm help <job>` pages route `q see warm probe ui-verify index bench` to the tool's own screen, as `help_job` already did.
