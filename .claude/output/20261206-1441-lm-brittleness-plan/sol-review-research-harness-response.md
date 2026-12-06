---
reader: owner
---

# Response to Sol's review of the research and harness plan

Sol found 16 problems in the plan: 6 high, 8 medium and 2 low. Fifteen are accepted, one is partly accepted, and none is rejected.

I checked each finding against the code or file it names before deciding. Every one held, apart from one part of the last.

Sol's main point was that several checks pass on broken work. Each check named below now has a stated way to go red, and the plan says what happens when a check cannot go red.

The owner question about auto-picking work repos stays, with a new drafted answer. There is no new owner question.

## High

| Finding | Decision | What changed in the plan |
|---|---|---|
| 1. Auto-pick can send work files and transcripts to Gemini | Accepted | Sources are staged file by file, work repos need `--dir`, and the gcc list check fails on the raw folders |
| 2. Collecting help can run vg's plugin code | Accepted | No help runs on its own. `--tool` works only for an allow list, vg is off it, and a check proves nothing ran |
| 3. The read and folder limits are unproven | Accepted | Outside folders are denied and plugins are off. The write task needs a denied write, and the folder task uses a canary |
| 4. A headless question is cancelled | Accepted | The layer runs its own client so the question stays open. The pause task fails if it is cancelled |
| 5. Stop checks pass with nothing running | Accepted | The stop and timeout tasks start a child and a tick script first, and require both gone afterwards |
| 6. The private server's state and key are undefined | Accepted | A new section settles both. Stop deletes only its own session, and a new task checks the key |

## Medium

| Finding | Decision | What changed in the plan |
|---|---|---|
| 7. Citation checks pass on empty or false answers | Accepted | Whole quotes, row by row, with the value in the quote. The replay is the expected-source fixture |
| 8. `--no-web` and `--dir` are untested | Accepted | `--no-web` removes the web tools, and both have their own task. The local-question task must go red first |
| 9. The command-to-repo rule is wrong for lm and gcc-gh | Accepted | A fixed table of owned commands replaces links and git roots. The gcc-gh task needs a file citation |
| 10. The entry-point task misses registry, help and JSON | Accepted | `research` gets its own registry entry. The drift test, help and the new JSON shape join the task |
| 11. The gemini-cli formula is disabled on 18 December | Accepted | Move to npm in the first slice, with the direct API as the next step. A backend task checks it |
| 12. Exit status ignores backend failures | Accepted | Exit needs the check, a nonempty answer and opencode's own code. The sum task adds failure cases |
| 13. The sub-agent task passes with no children | Accepted | It needs two child sessions in the export. A new task tests depth, count, edits and time |
| 14. The step-line task passes with lines printed at the end | Accepted | It times each line's arrival through a pipe and needs an intent line first |

## Low

| Finding | Decision | What changed in the plan |
|---|---|---|
| 15. The history and fleet facts are wrong | Accepted | The plan says what `lm opencode` already logs, and that fleet defaults to two and caps at four |
| 16. The 358-second run is misdescribed | Partly accepted | The row now says it offered a Google product. The diagnosis stands, see below |

## Why finding 16 is only partly accepted

Sol is right on two facts.

- The run did return one non-null answer. It was Google's PAM grants command, a different product from vg.
- gemini-cli can take extra folders from its settings file, not only from the wrapper's flag.

The plan's diagnosis still holds. The settings file on this Mac sets no extra folders. The replay shows the same run could not read vg or gcc, and said so in its own "unsure" text. The plan now states both facts and keeps the diagnosis.

## The fallback for gemini-cli

The formula file confirms Sol's date, and adds the replacement Homebrew names. It is marked deprecated, disabled on 18 December 2026, and points to the antigravity CLI.

A disabled formula keeps the installed copy but blocks installs and upgrades. The copy here would freeze at 0.66.0 while npm is at 0.72.0. The npm package is live, not deprecated, and is what the formula installs anyway.

| Step | When | What happens |
|---|---|---|
| 1. npm | First research slice | Install gemini-cli from npm and remove the Homebrew copy. Nothing else changes |
| 2. Direct API | If Google stops serving gemini-cli | Staged files go in the prompt, and the citation check stays. No web until a web tool exists |
| 3. antigravity CLI | After a probe | Only once it shows a read-only headless mode, a folder list and web search |

GPT through `lm gpt` is not the fallback for automatic research. Its read-only mode reads any folder on this Mac, so it cannot keep to the staged set or to the rule about work repos.

The acceptance check has two halves. With no model, `gemini` must be the npm copy, every history row must carry its path and version, and a missing binary must exit 11 naming the npm command. Live, the three local replay questions must pass through the npm copy.

## Defaults I applied

These came from the main agent's two decisions and are now in the plan.

- Research never picks a repo under ~/Code/Versable by itself. The gray line suggests the `--dir` flag, and you add it.
- gcc and your personal repos are picked automatically only through a filter that drops logs, transcripts, credentials and keys file by file. A check reads the staged file list from disk. It must also fail on the raw gcc folders, which hold about seventy JSONL files today, some cut from real transcripts.
- No command's help runs automatically. Help comes from a README, docs or a man page. `--tool` runs help only for commands on an allow list the plan defines, and vg is not on it.
- gemini-cli moves to npm in the first research slice, as finding 11's first step.

## What the replay changed

The replay landed after the plan was written. It changed three counts and one check.

- Thirteen of fifteen questions need a local source, and two are pure web, not twelve and three.
- The tally is nine right or mostly right, one plausible, one half right and four wrong or empty.
- Four of six web answers cited redirect links.
- Fifteen questions at once timed out four, so the replay script now runs two at a time.

The replay also showed the model reading log files that git ignores. That is why the plan stages files rather than trusting folder rules.

## Sources

| What | Where |
|---|---|
| Sol's review | `sol-review-research-harness.md`, this folder |
| The revised plan | `research-harness-plan.md`, this folder |
| Finding 1: wrapper grants whole folders | `lib/gemini` lines 145, 180 to 183 |
| Finding 1: push-rule run read ignored logs | `logs/gem-history.jsonl` line 1894; `.gitignore` line 3 |
| Finding 1: transcript-cut fixtures tracked in gcc | `~/.claude/scripts/hooks/replay/fixtures/`; `git -C ~/.claude ls-files` |
| Finding 1: standing Gemini policy | `~/.claude/rules-provenance/model-tier-routing.md` line 135 |
| Finding 2: vg loads config and plugins before help | `~/Code/Versable/vg/vg` lines 3014, 3120 to 3123, 3181 to 3185 |
| Finding 3: outside folders allowed by default | `opencode debug agents`, opencode 2.2.5, external_directory allow |
| Finding 3: GPT launcher's sandbox and disabled plugins | `lib/gpt` lines 150 to 158 |
| Findings 4, 5, 13: audit evidence | `harness-audit.md` sections 2, 4 and 5, lines 30 and 31 |
| Finding 6: keys in opencode's database | `docs/opencode.md` line 26 |
| Finding 7: digest check, 60 characters, mixed passes | `lib/gemini` lines 546 to 557 |
| Finding 8: stream records web tool calls | `logs/gemini-live/20261206T104331Z-42794.jsonl` |
| Finding 8: tool exclusion setting | gemini-cli 0.66.0 `docs/reference/configuration.md` lines 1870 to 1874 |
| Finding 9: lm launcher and gcc-gh's git root | `~/.local/bin/lm` lines 1 to 3; `git -C ~/.claude/scripts/gcc-gh rev-parse --show-toplevel` |
| Finding 10: registry alias, drift test, generator | `lib/verbs.toml` lines 641 to 644; `probe/fixtures/verbs-drift.py` lines 510 to 524; `scripts/gen-verbs.sh` |
| Finding 10: JSON envelope and its callers | `lib/gemini` lines 563 to 571; `bin/lm` lines 102 and 133; `docs/CAPABILITIES.md` line 453 |
| Finding 11: formula dates and replacement | `/opt/homebrew/Cellar/gemini-cli/0.66.0/.brew/gemini-cli.rb` lines 4, 12, 13 |
| Finding 11: npm package | `npm view @google/gemini-cli`, latest 0.72.0, no deprecation |
| Finding 11: direct API has no tools; API key auth | `lib/gemini` lines 337 to 339; `~/.gemini/settings.json` line 4 |
| Finding 12: fleet's nonempty gate | `lib/fleet` lines 179 to 192 |
| Finding 15: history fields, fleet default and cap | `bin/lm` lines 789 to 794; `lib/fleet` lines 41, 87 and 88 |
| Finding 16: the run's answers | `logs/gem-history.jsonl` line 1927 |
| Finding 16: include folders setting, none set | gemini-cli 0.66.0 `docs/reference/configuration.md` line 1730; `~/.gemini/settings.json` |
| Replay tally and patterns | `research-replay.md`, this folder |
