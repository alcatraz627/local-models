# #23 lm settings: build report

Status: built and pushed to main in two commits. Final verification lines are at the bottom.

## What the owner can do now

`lm settings` lists every setting with its value and where it came from. `lm settings set q.render glow` makes q print through glow.
Every setting has a flag that wins for one call, and the flag, then an environment variable, then `~/.config/lm/settings.toml`, then the default decide the value.
Before a model runs, the tool prints one dim stderr line naming each value that differs from the default, tagged `(settings)`, `(env)` or `(flag)`.
Real run on a pseudo-terminal, with a temporary settings file holding `max_ctx = 8000`:

```
max ctx 8000 (settings) · ⏱ 1m (flag)        (the whole line dim; command: q -m small --timeout 60 "say hi in two words")
```

## Fixtures first: the red run

`probe/fixtures/settings-contract.py` was written before any other file. First run, with no schema:

```
FAIL lib/settings.toml does not exist (/Users/alcatraz627/Code/local-models/lib/settings.toml)
settings-contract: 1 failure(s), 0 checks passed
```

After the schema and resolver existed but before the tools were wired it failed 12 checks (the see, warm and opencode precedence checks, the picks line on a terminal, A5 get and export); each was a real gap or a rig mistake, fixed until it read 465 of 465.

## The contract (one file, 465 checks)

| Check | What it does |
|---|---|
| A1 | Reads each tool's parsed flags through `help-contract.py` (`parsed_flags` on its `SCREENS` entry, plus the opencode launcher arm read from `bin/lm`). Every flag needs a schema row or an `[[exempt]]` entry with a reason. Self-tests: a planted flag, a rotted exempt entry and an exempt entry with no reason must each fail. |
| A2 | Every row names a flag or positional its tool parses. A planted row must fail. Also: the row's variable is defined in `config.sh`, and its default equals `config.sh`'s. |
| A3 | One setting per tool, file then env then flag then no file: q.model, review.model, see.model, warm.lease, gemini.model, gpt.model, agent.timeout, opencode.model. |
| A4 | The picks line on a pseudo-terminal (`script -q`) is dim and tags `(settings)` and `(flag)`; with `LM_PROGRESS` it is on stderr only; absent under `--json`, with no terminal, when nothing differs, and under `LM_QUIET`; once each for review, see, gemini, gpt, opencode and agent. |
| A5 | `set` refuses a bad choice, unknown key, bad bool, unknown model and bad duration, naming the valid values; plus get, list --json, path, export, reset, reset all, bare `lm settings` on a terminal, and `-h`. |
| Render | q, gpt and review: the setting sends the answer through a stand-in glow on a terminal, `--no-glow` beats it, the default does not, `--glow` beats the default. lm agent: `print_answer` unit check (the run itself needs a real opencode answer). |

Stand-ins: a model-server stand-in (records POST bodies), stand-in gemini, codex, opencode, glow and launchctl, and a temporary symlink tree of the repo with its own `logs/`, so no history row lands in the real logs. No model loads.

## The schema (`lib/settings.toml`, 44 settings)

| Tool | Keys (flag) |
|---|---|
| model classes | models.small (-m), models.big (--big), models.code (--code), models.sweep (-m), models.vision (see -m), models.image (imagine -m) |
| q | model (-m), effort (--effort), think (--think/--no-think), web (--web/--no-web), diy (--diy/--no-diy), stats (--stats/--no-stats), max_ctx (--max-ctx), timeout (--timeout), render (--glow/--no-glow) |
| see | model (-m), render (--glow/--no-glow/--raw) |
| review | model (-m), full (--full/--no-full), render |
| warm | lease (TIME, bare `warm on`), lease_named (TIME, `warm on NAME`) |
| gemini | model, effort, timeout, render, quiet (--quiet/--no-quiet), fallthrough (--fallthrough/--no-fallthrough), fallback_local (--fallback-local/--no-fallback-local) |
| gpt | model, effort, timeout, render |
| agent | model, child_model, timeout, web, skills, think (each with a `--no-` form), ask, gcc, render |
| opencode | model (-m), gcc (--gcc) |

Exempt, each with its reason in the file: per-call inputs (--file, --ctx, --dir, --system, --region, --crop, --repo ...), modes that pick the job (--ui, --ocr, --findings, --preflight, --discover ...), `--mlx` (shorthand for -m), q `--route/--no-route` and gemini `--direct/--cli` (no flag restores "automatic", so a standing choice could not be undone), and opencode `--check`, `--ipc`, `--standalone`, `--auto`.

## What changed per tool

- `config.sh`: applies the settings file first as environment variables, only for variables nothing set (guarded so a process tree does it once, about 30 ms when the file exists), defines `LM_SETTINGS_FILE`, and defines one variable per new setting.
- `bin/_lib.sh`: `lm_bool` and `lm_picks`.
- `bin/q`, `bin/review`, `bin/see`, `bin/warm`, `lib/gemini`, `lib/gpt`: start from the variables, then parse flags; new negation flags; `--no-glow` and `--raw` (see, review, gemini, gpt); gpt gains `--glow`; each prints its picks line before a model runs. review passes `--glow` or `--no-glow` to q explicitly so review.render, not q.render, decides.
- `lib/agent`: starts from the variables, gains `--glow/--no-glow/--raw` and the `--no-` forms, stores `glow` in `spec.json` so `lm agent answer` renders the same way, prints the picks line before the header.
- `bin/lm`: the `settings` verb, and the opencode settings applied **before** the opencode arm (a `-m` or `--gcc` typed on the call wins; otherwise `LM_OPENCODE_MODEL` and `LM_OPENCODE_GCC` are prepended as the flags). No line inside the arm was changed.
- `lib/verbs.toml` entry, `bash scripts/gen-verbs.sh` (man, zsh, tldr, CAPABILITIES), help-contract spec row for `lm settings`, `docs/settings.md` and its row in `docs/README.md`.
- `~/.config/lm/settings.toml` exists with a header and no values (nobody gave values; `lm settings set` writes them).

## Mutation tests (each restored by copying the original back)

| Mutation | Result |
|---|---|
| Precedence: the file overrides an environment variable (`export_lines` skips the "already set" test) | RED, 10 failures (A3 env-beats-file for all 8 tools, A5 list and export) |
| Picks-line TTY gate removed (bash and python gates) | RED, "A4 no terminal and no LM_PROGRESS prints no picks line" |
| Schema: q.max_ctx names `--max-ctx-zz` | RED, A1 and A2 |
| Tool wiring: q ignores `LM_Q_MODEL` | RED, A3 q file value and env |

The TTY gate exists twice (`lm_picks` in bash, `show_picks` in python); the mutation removes both, because either alone is covered by the other.

## Things you should know

- **`--raw` conflict.** The brief asked for a new `--raw` as the render flag. q already has `--raw` meaning "no system prompt: the bare model", so changing it would break parity. q takes `--no-glow`; every other text tool takes `--no-glow` and `--raw`.
- **Opencode.** Wired by prepending flags before the arm (see above); the lead can replace that with a direct read of `LM_OPENCODE_MODEL` and `LM_OPENCODE_GCC` in the arm. My A1 reads the arm's flags, so the lead's new `--check`, `--ipc`, `--auto` and `--standalone` needed exempt entries (added). A new opencode flag now fails the contract until it has a row or an entry.
- **Stale generated files.** HEAD's `docs/CAPABILITIES.md`, `share/man/man1/lm.1` and `share/zsh/_lm` were behind the lead's opencode `usage` change in `lib/verbs.toml` (verbs-drift was red at HEAD); regenerating fixed them, so commit 1 carries that diff too.
- The picks line does not show the `models.*` tier definitions (the run header names the model that runs).
- A settings `gemini.effort` applies to one-shot and digest calls only and is dropped for the others and with `--dir`; the picks line can still show it.
- Usage contract now reads 114 checks; I added none, the extra two came from other work in the tree.

## DEFERRED or UNCONFIRMED

- DEFERRED: the TUI (bare `lm settings` on a terminal prints the list).
- DEFERRED: tools outside the eight (imagine, hear, fleet, research, rag, ui-verify, bench, studio, net, rc, propose, probe, index). Only `models.image` touches imagine, for A2.
- UNCONFIRMED: real glow rendering for gpt, gemini, agent and see (stand-in glow and, for agent, a unit check); the real q run did not use glow.
- UNCONFIRMED: the picks line from gemini, gpt, see, review, agent and opencode on a terminal with real backends; checked with stand-ins and `LM_PROGRESS` only.
- The two known failures of `scripts/verify.sh` (mem-room grant, a Gemini timeout) are not mine.

## Commits

See the bottom of this file.

## Final green runs (after the second commit)

```
python3 probe/fixtures/settings-contract.py          settings-contract: 465 checks, every one held
python3 probe/fixtures/help-contract.py              help-contract: 45 screens and 49 pages, every rule held
bash probe/fixtures/lm-usage-contract.sh             115 ok, 0 failed (lm usage contract)
.venv/bin/python probe/fixtures/verbs-drift.py       779/779 checks passed
python3 -W ignore probe/fixtures/agent-contract.py   lm agent contract: 35 of 35 passed
python3 -W ignore probe/fixtures/net-contract.py     Ran 46 tests ... OK
python3 probe/fixtures/docs-index.py                 docs index: 92/92 checks passed
```

verbs-drift failed once, on "bare lm sees an image on the clipboard with a clipboard probe that answers in 30 ms", while scripts/verify.sh and three other contracts were running at the same time; it passed 779/779 on the rerun, so it is load timing, not this change.

## Commits (both on main, pushed)

- 6a064df lm settings: one schema, one resolver, and the settings verb
- 22769e3 Every flag has a setting: q, see, review, warm, gemini, gpt, agent, opencode

Secret scan (`git diff --stat -G "AIza|sk-|ghp_|BEGIN .*PRIVATE KEY"` and `rg` over the new files) was empty before each commit. Only my own paths were staged; the lead's untracked `.claude/output/20261207-gateway-validation/` was left alone.

## Full scripts/verify.sh

Started in the background after the second commit, output in /private/tmp/claude-501/s/026713688491/scratchpad/verify-full.txt. Result is appended below if it finished before this report was handed back.

### scripts/verify.sh result

`66 passed, 1 FAILED`. The one failure is the known one, `lm gemini --system/--effort` timing out at 135 s. The mem-room grant check passed this time. The settings line in that run read:

```
ok   settings: every flag has a setting or a reason, flag beats env beats file, the picks line (settings-contract: 465 checks, every one held)
```

The help screens line, the verbs registry line (779/779) and the docs index (92/92) were also ok in that run.
