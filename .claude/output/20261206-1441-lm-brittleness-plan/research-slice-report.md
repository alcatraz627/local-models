---
reader: owner, then the agent that resumes the live rerun
---

# Research slice 1: report

The first research slice is built. Every check that needs no model went red when its code was broken and green when it was restored. The live rerun is paused, because the coordinator stopped new calls at the 5-hour usage limit. Five of its twenty calls finished, plus one smoke call. The rest wait on one command, given below.

## What to do next

Run the rest of the rerun with this command, from any folder. It runs two calls at a time and saves each result under `outputs/research-replay` in this worktree.

```
python3 /Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a734869ad3ec6aee2/scripts/research-replay.py --only q3,q4,q5,q6,q7,q8,q9,q10,q11,q12,q13,q14,q15,q1-dir,q9-noweb
```

Then score each result against the "where the answer lives" column of research-replay.md in this folder.

## What is built

| Part | Where |
|---|---|
| One planner reached by `lm research`, `q --research` and `lm gemini research` | `lib/research`, with dispatch lines in `bin/lm`, `bin/q` and `lib/gemini` |
| A new prompt with no web-first sentence, a source with kind, place and quote, and the new JSON shape | `lib/research` and the envelope in `lib/gemini` |
| Sources copied file by file through one filter, and a scan of the copies that must be clean before anything is sent | `lib/research` |
| A fixed command table: lm, q, see and warm add this repo's docs, gcc-gh adds its folder and guide, and gcc words add gcc | `lib/research` |
| Repos under ~/Code/Versable are never picked, and the gray line names the `--dir` flag instead | `lib/research` |
| The flags `--dir`, `--gcc`, `--no-web` (a policy that removes the web tools), `--only`, `--dry-run` and `--tool` | `lib/research` |
| `--tool` runs help only for commands on the allow list, and vg is not on it | `lib/research-tools.toml` |
| The citation check: the whole quote, in the named copy, not under logs, holding the value's commands, flags and numbers | `lib/research` |
| gemini-cli 0.72.0 from npm, called by its fixed path, with that path and version in every history row of a gemini-cli call | `lib/gemini` |
| A registry entry for `research`, the old alias removed from `gemini`, and the generated help rebuilt | `lib/verbs.toml` and the generated files |
| A replay script that resumes where it stopped | `scripts/research-replay.py` |
| The checks that need no model, run by `verify.sh` | `probe/fixtures/research-contract.py` |

The Homebrew gemini-cli is still installed, as the task asked. The plan's line about removing it was not followed.

## Each check, how it was broken, and what went red

Each break was applied to the committed code. The test ran, and then `git checkout` restored the file. The final run of the research checks is 29 ok and 0 failed.

| Check | Broken by | What went red |
|---|---|---|
| The vg question with no flags, as a dry run | staging every work repo the question names | "no source under ~/Code/Versable" |
| Six canned answer rows, five of them bad | dropping the whole-quote check | the row quoting another file passed, so the counts were wrong |
| The staged gcc list | dropping the file filter | "the scan of the staged copies is clean". The raw scripts folder fails the same scan on every run |
| The three entry points | `lm gemini research` no longer handed to the planner | the help and JSON shape checks |
| The registry | removing the `research` line from `bin/lm` | "every registry verb is dispatched", 711 of 712 |
| Stand-in commands | bypassing the allow list | `--tool vg` ran the stand-in vg |
| The backend | finding `gemini` on PATH again | the stand-in on PATH ran, and history lacked the npm path and version |

The check that the prompt no longer pushes the model to the web can go red. On the old prompt, the disk-budget question made one web search even though its answer is in this repo's CLAUDE.md. The other two old-prompt questions made none.

The gcc-gh question, the push-rule question, the vg question with `--dir`, the Chrome question with `--no-web`, and the full fifteen-question score all need live calls that did not run before the pause.

## The live rerun so far

Every new-prompt call ran through the npm copy, version 0.72.0, from this worktree.

| # | Question (short) | Where the answer lives | Result |
|---|---|---|---|
| 2, old prompt | local code model | CAPABILITIES.md and conduct.sh | answered, no web calls, no sources |
| 12, old prompt | disk budget | CLAUDE.md, rule 3 | answered, one web call, no sources |
| 14, old prompt | flags of lm gemini research | lib/gemini | answered, no web calls |
| 1 | vg grants, no flags | the vg repo, which needs `--dir` | Passes the vg case. No value, one row under unsure, and the note points at `--dir ~/Code/Versable/vg`. No Google product. It took 579 seconds with one timeout retry, and made two web calls |
| 2 | local code model | CAPABILITIES.md and conduct.sh | Passes. 16 rows checked, 1 quote only, 2 unsure, no web calls. It cites CAPABILITIES.md and probe/fixtures/unfinished-v1/conduct.sh |
| 12, smoke | disk budget | CLAUDE.md, rule 3 | Passes. One row checked against CLAUDE.md, no web calls, 16 seconds |
| 3 to 15 | the rest | research-replay.md | not run |
| 1 with `--dir` | vg grants | the vg docs | not run |
| 9 with `--no-web` | Chrome | nothing local | not run |

Question 2 showed one weakness in the check. When a value names the one-letter command `q` in backticks, the check wants a bare `q` in the quote. The quote was the right line of `bin/q`, which does not repeat the name, so two true rows went to unsure.

## verify.sh

The last line of the run in this worktree is `58 passed, 2 FAILED`. Neither failure comes from this change.

- `lm doctor` fails its five "on PATH" rows, because the launchers in ~/.local/bin point at the main checkout, not at this worktree. On main, `lm doctor` passes every row.
- The image kit tests failed because the worktree had no `imagine-kit/.venv`. With the main checkout's venv linked in, all 144 tests pass. verify.sh was not rerun after the link.

## Left open

- The live checks listed above, through the resume command.
- The value check is too strict for one-letter command names such as `q`.
- npm skipped the install scripts of keytar and node-pty. Headless calls work without them.
- No /bloop pass has been run on this slice.

## Sources

| What | Where |
|---|---|
| Plan task ids for the checks above, in table order | R1, R4, R7, R8 (entry points), R8 (registry), R11, R12 |
| Plan task ids for the live checks | R3 (web), R2 (gcc-gh, question 11), R6 (push rule, question 10), R9 (q1-dir), R10 (q9-noweb), R5 (all fifteen) |
| Research checks with no model | `probe/fixtures/research-contract.py` |
| Registry drift check | `probe/fixtures/verbs-drift.py` |
| Live results for questions 1 and 2 | `logs/gem-history.jsonl` in this worktree, rows at 11:36 and 11:43 UTC on 2026-12-06 |
| Old-prompt results | `logs/gem-history.jsonl` in the main checkout, the same day |
| npm copy | `~/.local/share/gemini-cli/bin/gemini`, version 0.72.0 |
| Branch | `worktree-agent-a734869ad3ec6aee2`; the commit is the one that adds this file |
