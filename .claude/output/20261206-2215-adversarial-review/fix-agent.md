---
reader: the coordinator who commits this, then the owner
---

# Fixes in lm agent and the opencode share files

All 10 findings are fixed in `lib/agent`, `probe/fixtures/agent-contract.py`, `share/opencode/lm-tools.md` and `docs/opencode.md`. The contract ends with **`lm agent contract: 31 of 31 passed`** (24 before, 7 added). Each of the 7 new tests was run against HEAD's `lib/agent` in a scratch tree and failed there (0 of 7 passed). Nothing was committed, and `scripts/verify.sh` was not run.

Live checks used 4 neon calls. All three root searches the review saw refused now pass with 0 refusals and correct, spot-checked citations.

## Per finding

| # | Finding | What changed | Test (in agent-contract.py) | Red on HEAD | Green now |
|---|---|---|---|---|---|
| 1 | Root grep refused in real repos | The guard no longer walks folders itself. It runs the same `rg` opencode uses, with opencode 2.2.5's own filter flags plus `--files` (read from the binary: grep is `--hidden [--glob=include] --glob=!**/.git/**`, glob is `[--hidden] --glob=PATTERN [--glob=!**/.*]`). That gives the exact file set: `.gitignore` applies, symlinks are not followed, and braces and `!` mean what ripgrep says. The env matches the private server's (`XDG_CONFIG_HOME` = private config, so `~/.config/git/ignore` does not apply on either side). Glob advice says "leave hidden off" only when hidden is on and every hit is dot-named. Refusals name up to 3 files | `test_search_scope_is_what_ripgrep_would_open` | yes: `. holds 8 secret-shaped file(s)` for a repo whose only secrets are gitignored | yes |
| 1b | Secret word in a doc filename | `*credential*`, `*secret*` and `*keychain*` no longer mark a `.md/.mdx/.markdown/.rst/.adoc` file. A folder so named, `credentials.json`, `.env` and keys still count. This is a policy call I made (see "Decisions" below) | same test (`is_secret_name` asserts) | yes | yes |
| 2 | `--child-model` | The child spec is built by the same `model_spec()` as the parent, so it has `provider`. `Runner.start` leases every local model and fetches the Google key when either model is Google | `test_child_model_spec_and_preparation` | yes: `KeyError: 'provider'` | yes |
| 3 | GPT model exits 10 with no hint | `unsupported_cloud()` refuses any non-Google cloud parent or child before starting anything: exit 11, a sentence naming what works, and "use lm gpt" for `openai/`. JSON with `--json`. I did not wire OpenAI: the private server would need a credential copied in, and Codex's ChatGPT login is not an opencode credential | `test_non_google_cloud_model_is_refused_with_a_hint` | yes: rc 10 | yes |
| 4 | Leases | `take_lease` reads `/api/ps` first. A pinned model, or one held for at least the run's 60m, is borrowed with no `warm on`. Otherwise the run leases it, recording `until` and any shorter lease it extended (`prior_end`) in `state.json`. On release, `release_lease` leaves the model loaded when it is pinned or leased past ours, or when another live run uses it. It restores an extended shorter lease with `warm on M Ns`, and otherwise runs `warm off`. `mark_dead` releases a dead runner's recorded leases. A failed `warm on` records no lease | `test_leases_release_only_what_the_run_took`, plus a direct probe on HEAD with a stub `warm` | yes. The test fails on a missing name, so the behavior was also shown directly: HEAD ran `on gemma4:e4b-it-qat 60m` and `off gemma4:e4b-it-qat` on a model the owner had pinned; the new code makes no `warm` call | yes |
| 5 | lm-tools.md "You are running on a local model" | Reworded so it holds for local and cloud models. The `lm imagine` line no longer assumes a local model | none (copy text; the owner's testing rule forbids tests for copy) | n/a | read back |
| 6 | Help: default, leaves the Mac, tokens and cost | Help names neon as the default, says the task and files leave this Mac, lists Google-only cloud models, `--`, and exit 12. The history row gains `tokens` (input, output, reasoning, cache_read, cache_write), summed over the main session and every child session's export. `cost` is null: opencode reports 0 because its catalog has no price for gemini-4-* | `test_history_is_owner_only_and_counts_tokens` (tokens part, via the stand-in model's usage) | yes | yes; the live rows hold real counts, such as 24488 in and 432 out |
| 7 | `--json` errors, `--` | New `fail()` prints one JSON line on stdout when JSON was asked for: bad `--dir` (code `no_such_folder`, exit 12), missing opencode (exit 11), an unusable model (exit 11), and every `answer` failure (exit 12). `--` ends the flags, and `--json` after it is part of the task | `test_json_errors_and_end_of_flags` | yes | yes |
| 8 | state.json race | `cmd_run` no longer reads and rewrites `state.json` after starting the runner, so the runner is its only writer from then on. The follower and the Ctrl-C stop get the runner's pid straight from `Popen` as a fallback, so a runner that dies before writing its pid is still seen as dead | `test_runner_state_is_not_overwritten_by_the_launcher` (asserts no write after the runner starts, and that attach gets the pid) | yes: the launcher wrote `state.json` | yes |
| 9 | History file mode | `append_line` creates the file 0600, and tightens an existing 0644 file on the next write | same history test | yes: 0o644 | yes; the live history is 0o600 |
| 10 | What opencode gets from gcc | New section in `docs/opencode.md`, read from opencode 2.2.5's source and `opencode debug config`. Skills load: the compatibility plugin reads `<each .claude dir>/skills` and nothing else. `CLAUDE.md` never loads: the instruction plugin reads the config's `instructions`, `~/.config/opencode/AGENTS.md` (absent here) and project `AGENTS.md` files only. Rules and hooks do not load | none (doc) | n/a | n/a |

## Real-repo probes

### Guard alone (no model), HEAD against now

| Repo, search | HEAD | Now |
|---|---|---|
| local-models `grep .` | refused, too large (4.4 s) | allowed (0.06 s) |
| local-models `grep . *.py` | refused, too large | allowed |
| frontdesk `grep .` | refused (1 file) | allowed |
| frontdesk `glob **/*.js` | refused | allowed |
| `~/.claude` `grep rules *.md` | refused | allowed |
| `~/.claude` `grep rules` | refused | allowed |
| `~/.claude` `grep skills` | refused | allowed |
| `~/.claude` `grep . *.md` | refused, too large | allowed |
| `~/.claude` `grep scripts` | refused (18) | still refused (9) |
| read `rules/never-modify-anthropic-credentials.md` | refused | allowed |

Script: `/private/tmp/claude-501/s/167469125275/scratchpad/guardreal.py`

### Live neon runs (own runs folder and history)

1. **local-models, root grep:** 26 s, 7 steps, 0 refusals. It cited `lib/agent:327` (`name = (name or "neon").strip()`), which I checked. The review's figure was 77 s with 4 refusals.
2. **frontdesk, root glob and root grep:** 51 s, 12 steps, 0 refusals. I checked one citation, `web/app.js:1016-1019` (refresh polls `/api/projects`). The review's figure was 100 s with 2 refusals.
3. **`~/.claude`, grep on rules with include `*.md`:** 20 s, 1 step, 0 refusals. It found `rules/never-modify-anthropic-credentials.md` and quoted its title and forbidden surfaces correctly. The review's figure was 114 s with 6 refusals.
4. **A plain "say ok":** passed in 5 s. This call was spent by mistake: a short tool timeout backgrounded the command instead of failing it. It was meant for a live `--child-model` run.

Logs: `/private/tmp/claude-501/s/167469125275/scratchpad/live1.txt` to `live4.txt`, and `live-history.jsonl` (mode 0600, tokens present).

### What happens to the token, session and credential files in `~/.claude`

- **`*token*` and `*session*`:** `lib/agent` never matched these words, so `contain-subagent-token-sprawl.md`, `features/api-tokens.md`, `scripts/session-mgmt/*` and `skills/session-stats/` were always readable. Their grep refusals came only from the walk problems in finding 1. (`lm research` has its own word list, in agent B's file.)
- **`*credential*`:** `rules/never-modify-anthropic-credentials.md` is now readable and greppable, because the doc exemption applies.
- **`scripts/` still refuses a whole-folder grep.** Nine files are secret-shaped by name and not gitignored: `hooks/credential-ask-stop.test.sh`, `hooks/secret-leak-scan.test.py`, `hooks/secret-leak-scan.allow` and six more. These are scripts, not secrets. The doc exemption deliberately does not cover code, because a `secrets.py` or `secrets.sh` can hold real values. The model gets past this with `include: "*.md"` or a narrower path, and the refusal names the files.

## Decisions I made (revert in one line if unwanted)

- **Doc exemption.** Prose documents (`.md`, `.mdx`, `.markdown`, `.rst`, `.adoc`) named with credential, secret or keychain are readable. To revert, set `DOC_SUFFIXES = ()` in `lib/agent`.
  - Risk: a markdown file that really holds a credential under such a name would go to Google.
  - Why: those three words are the only patterns that are a topic rather than a file type, and the gcc rule that forbids changing the API key was unreadable.
- **ripgrep is required.** With no `rg` on PATH, grep and glob refuse ("ripgrep is not installed"). opencode itself would download its own copy in that case. I chose to fail closed rather than keep a second, approximate walker.
- **Borrowed leases.** A model pinned or leased for at least 60m is used without taking a lease. A model resident for less is leased, and the earlier lease is restored at the end.

## Needs from others

- **Agent C (`docs/CAPABILITIES.md`, `docs/routing.md`, `docs/STATE.md`):** if any of them restates lm agent's exit codes, add exit 12 ("no such folder or run"). Exit 11 now also covers "a model lm agent cannot drive (any non-Google cloud model)". The routing doc's lm agent row should say Google cloud and local models only, and to use `lm gpt` for GPT.
- **Agent C (`bin/lm`):** `lm agent` passes arguments through unchanged, so no change is needed. I checked that the four live runs went through `bin/lm agent run`.

## Left, and why

- **Live `--child-model` run: UNCONFIRMED.** The path through `bin/lm agent run --child-model` with a real cloud child was not run, because the fourth live call was spent by mistake. The fixed path (the spec from `cmd_run`, then `build_config`, then `Runner.start` preparing both models) is exercised in-process by `test_child_model_spec_and_preparation`.
- **Real Ollama and `warm` in the lease logic: UNCONFIRMED.** The release logic was run against a stub `warm` and a stubbed `/api/ps`. The `/api/ps` timestamp parse (Ollama's nanosecond `expires_at`) was not exercised against a live server.
- **Out of scope but seen:**
  - Step lines still cut refusal reasons at 100 characters.
  - The sample config in `docs/opencode.md` "Setup on a new Mac" is in opencode 1 format (`provider`, `npm`, `options`). `opencode debug config` shows the live file uses the opencode 2 shape (`providers`, `package`, `settings`).
  - Older paragraphs in `docs/opencode.md` (the memory section and others) trip the doc-shape hook. I reshaped only the sections I wrote.
- **No tests for findings 5, 6 (help text) and 10.** The owner's testing rule forbids tests for copy text.
- **A hook note on the test file.** The env-access hook flagged the `os.environ` patch in `agent-contract.py`. It only gives the test the stand-in provider URL that `build_config` already reads, so I did not route it through a config module.
- **Leftover scratch files.** The scratch tree `/private/tmp/claude-501/s/167469125275/scratchpad/oldroot/` (HEAD's agent plus a contract copy) stays for re-checking red.

## Contract

`python3 probe/fixtures/agent-contract.py` gave: `lm agent contract: 31 of 31 passed` (86 s). Python 3.15 prints ResourceWarnings for unclosed files in both old and new tests; they do not affect the result.
