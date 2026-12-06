---
reader: the coordinator, then the owner
---

# Fixes: lm research, lm gemini, lm gpt and q

All 8 findings are fixed, and each fix has a test that went red without it and green with it. Final contract lines:

- `.venv/bin/python probe/fixtures/research-contract.py`: **99 ok, 0 failed (research contract)** (was 80 ok)
- `bash probe/fixtures/lm-usage-contract.sh`: **44 ok, 0 failed (lm usage contract)** (was 32 ok)

Red runs: I swapped the four sources back to `HEAD` with the new tests in place. Research contract: 82 ok, 16 failed; after one more test was added, 92 ok, 7 failed with the old `lib/gemini` alone. Usage contract: 31 ok, 8 failed. Every new check was among the failures. The fixed files were then restored, and the green runs above came after that.

Files changed (mine only): `lib/research`, `lib/gemini`, `lib/gpt`, `bin/q`, `probe/fixtures/research-contract.py`, `probe/fixtures/lm-usage-contract.sh`. I did not touch `lib/research-tools.toml` or `lib/gemini-direct.py`, because no fix needed them. Nothing is committed.

Live calls: 2 GPT and 2 Gemini model calls. During the red run, the old code also sent 6 requests to the Gemini API with a made-up key. The tests that should have refused them did not exist in the old code. Google rejected all 6 with "API key not valid", so no model ran.

## 1. lm gpt read any file and could send it to OpenAI

**The gpt sandbox result.** Nesting fails, as feared. Any `sandbox-exec` profile beyond a bare `(allow default)` makes the inner `sandbox_apply` fail with "Operation not permitted" (exit 71). Codex starts every model command under its own `sandbox-exec`, so an outer wrapper would break every command. I proved this with `sandbox-exec -p '...(deny file-read* ...)' codex sandbox -- /bin/echo`.

Codex has its own way to fence reads, so I used that. Codex 0.166 supports permission profiles with per-path read denials, globs included. `lm gpt` no longer passes `-s read-only`. It now passes `-c default_permissions="lm_gpt_read"` and a profile that says `":root" = "read"`, with `"none"` on the secret paths (`GPT_DENY_READ` in `lib/gpt`). The list covers `~/.ssh`, `~/.gnupg`, `~/.aws`, `~/.azure`, `~/.config/gcloud`, `~/.config/gh`, `~/.gemini`, `~/.docker`, `~/.kube`, `~/.password-store`, `~/Library/Keychains`, `~/.codex/auth.json`, `~/.claude.json`, `~/.claude/.credentials.json`, and these patterns anywhere on disk: `.env`, `.env.*`, `*.env`, `.envrc`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.p8`, `*.keychain-db`, `*.tfstate`, `*.tfvars`, `id_rsa*`/`id_dsa*`/`id_ecdsa*`/`id_ed25519*`, `auth.json`, `credentials.json`, `.netrc`, `.git-credentials`, `.npmrc`, `.pypirc`, `.pgpass`, `kubeconfig`. Codex reads its own `auth.json` outside the sandbox, so logging in still works, but the commands the model runs cannot read it.

Proof:

- Live (GPT call 1, from the repo folder): `wc -c ~/.gemini/.env` and `wc -c .env` came back "Blocked by the filesystem permission profile".
- Live (GPT call 2): `wc -c config.sh` printed `7378 config.sh` with exit 0, so a normal read in the working folder still works. An indirect `python3 open(...)` of the key file was blocked too.
- Model-free, under the same profile through `codex sandbox`: `wc -c` on `~/.gemini/.env`, a temp `.env`, a temp `*.pem` and `~/.codex/auth.json` all fail with "Operation not permitted". A temp `notes.txt` and `config.sh` are read. `touch` is refused, so writes are still blocked, and `curl` fails with exit 6, so there is no network. The python read raises `PermissionError` from the sandbox itself, not from a check on the command text. Under the old `-s read-only` sandbox, `codex sandbox -- wc -c ~/.gemini/.env` printed `55`.
- Keychain: `security find-generic-password` for an item that exists outside the sandbox returns 44 (not found) inside it. The old sandbox already returned 44, so the Keychain was never open to the model.

The help text no longer contradicts itself. A new second line of `lm gpt -h` says "Codex can read files anywhere on this Mac, and what it reads goes to OpenAI; key and credential stores are fenced off." The NOTES line and the file header say the same. Since the fence works, I added no warning line on every run.

| What changed | Test | Red / green |
|---|---|---|
| Codex permission profile with the secret fence replaces `-s read-only` (`lib/gpt`) | usage contract: the stand-in codex records the arguments; the real `codex sandbox` then runs `wc -c` on a temp `.env`, a temp `.pem`, `~/.gemini/.env` and `~/.ssh` (all refused), on a plain file (read), and `touch` (refused) | red: no profile was sent ("lm gpt sends Codex a permission profile" failed) · green |
| Help says where Codex can read | usage contract: `lm gpt -h` says "anywhere on this Mac" and "are fenced off" | red · green |

## 2. lm research refused the files that answer lm and gcc questions

- Content check (`secret_field`):
  - Known placeholders are not secrets: `ollama`, `lm-studio`, `local`, `dummy`, `your-api-key-here`, `x+`, `sk-xxx` and the like (`PLACEHOLDER`), plus values that say they are made up (`not-a-real-key`, `stub-...`).
  - Field names that hold a secret's name or location are skipped (`AUTH_KEY_NAME`, `*_FILE`, `*_PATH`).
  - Values such as `read`, `write` and `required` are skipped.
  - More env lookups are recognized: `env:`, `ENV.`, `import.meta.env`.
  - **Quote parse:** an opening quote with no closing quote on the same line now means the field name sits inside a string, so the line is skipped instead of reading the rest as a value.
  - In a doc, a lowercase word or a quantity followed by more prose is a sentence, not a value.
  - In a script or doc, a quoted sentence of 4+ words or a quoted `UPPER_SNAKE` name is not a value. Config and data files do not get these two passes.
- Name check: words that refuse a file whatever its type are now only real store names (cookie, keychain, wallet, kubeconfig, `id_*`, `.netrc`, `.npmrc`, ...). Topic words (session, token, secret, credential, transcript, history, passw) refuse a data file such as `tokens.txt` or `session.json`, but not a doc (`.md`) or a script (code extension or `#!`). A folder named exactly `sessions/`, `secrets/`, `tokens/` and so on still refuses everything in it. Content checks and the second scan still run on every kept file.
- Refusals are now said on every run, on stderr, even when not on a terminal. One line gives the count, the top 3 reasons, and the first 3 files that may matter, with bulk folder, size and binary refusals sorted last. `--json` (and the error JSON) carry `refused_count` and the full `refused` list. The `--dry-run` text lists notable refusals first.

**The refusal-count delta** (`--dry-run --json --only`, before and after):

| Source | Staged before → after | Refused before → after | Refused by name | Refused for a secret field |
|---|---|---|---|---|
| gcc (`--gcc`) | 1711 → 1797 (+86) | 210 → 124 | 83 → 3 | 9 → 2 |
| this repo (`--dir ~/Code/local-models`) | 295 → 301 (+6) | 1262 → 1256 | 3 → 0 | 3 → 0 |

Every gcc file the indictment named is now staged: `rules/never-modify-anthropic-credentials.md`, `rules/contain-subagent-token-sprawl.md`, `rules/machine-token-where-human-words-belong.md`, `rules/skill-spec-update-not-honored-by-running-session.md`, `rules/scheduling-discipline.md`, `features/api-tokens.md`, `skills/session-stats/SKILL.md` and `scripts/session-mgmt/compact-gate.sh`. 29 of the 31 `scripts/session-mgmt/` files are staged (was 0). In this repo, `lib/agent` and `docs/opencode.md` are staged.

Still refused in gcc, correctly:

- 3 data files by name: `SessionStart.tasks`, `stop-transcript-exempt.txt` and `secret-leak-scan.allow`.
- 3 test files with key shapes.
- 3 second-scan hits: a `package-lock.json` sha512 and 2 `viewer.html` blobs.
- 2 synced pdf `REFERENCE.md` files with `--password secret123`-style examples.

The bulk is unchanged: `.jsonl` files, binaries, symlinks, `.claude/`. `probe/fixtures/research-contract.py` is still refused here, because its fake kubeconfig line (line 271) is key-shaped, which is right for a file of fake secrets.

Live (Gemini call 1): `lm research --json --no-web "how do I give lm agent a check command"` from the repo folder came back in 32 s, `outcome: answered`. It read `here/lib/agent`, `here/docs/opencode.md` and `here/lib/verbs.toml`. The core answer ("Pass `--check CMD` to `lm agent run`") is under answers, not unsure as in the indictment. Stderr printed `refused 1256 files (1054 under a .claude folder; 114 over 256 KB; 80 binary), first: here/probe/fixtures/research-contract.py; ...`.

| What changed | Test | Red / green |
|---|---|---|
| Placeholders, env lookups, quote parse, prose and name-of-secret skips (`secret_field`) | research B1: 16 lm and gcc look-alikes are kept, including `"apiKey": "ollama"`, the `'^GEMINI_API_KEY='` grep line, `AUTH_KEY_NAME=...`, `id-token: write` and `"not-a-real-key"` | red (8+ refused) · green |
| Name refusals narrowed to store names; topic words only refuse data files | research B1: `rules/never-modify-anthropic-credentials.md`, `features/api-tokens.md`, `scripts/session-mgmt/compact-gate.sh`, `skills/session-stats/SKILL.md` kept; `tokens.txt`, `session.json`, `secrets.yaml`, `sessions/x.md`, `credentials`, `password: hunter2` in a doc, a passphrase in YAML and a random `apiKey` in JSON still refused. The existing A1 secret tests still pass | red · green |
| Refusals said on every run; full list in `--json` | research B5: a scripted run's stderr has "refused 1 files" and the file name; `--json` has `refused_count` 1 and the list | red · green |

## 3. Scoring: no rows must not count as an answer; the 17.5-minute timeout

- `_post` adds `outcome` to the result: `answered` (at least one row stayed in answers), `unsure` (rows, but all failed their check, or a bare note), or `no_answer` (no rows, no note). The text view prints "no answer: the model returned no rows and no note, so nothing here names a source", or "no checked answer: every row is under unsure".
- A research run that fails after planning (timeout, a reply that is not JSON, any backend error) now returns its error JSON with `outcome: "no_answer"`, `answers: []`, `unsure: []`, and the refusals and suggestions.
- Research no longer retries a timeout at 1.5x. The default stays 420 s, which is above the slowest successful single run in history (358 s). Worst case drops from 1055 s to 420 s. The message reads "no answer: research ran out of time at 420s and nothing came back; give it longer with --timeout 840". The `lm research -h` and `lm gemini -h` timeout lines say so. Other kinds keep their one retry.

| What changed | Test | Red / green |
|---|---|---|
| `outcome` field and text | research B3: empty reply gives `no_answer` and the "no answer:" text; all-failed rows give `unsure`. R8 now also checks `outcome: answered` | red · green |
| No retry for research; no-answer error JSON | research B4: stand-in gemini-cli sleeps; `--timeout 2` exits 13 after 1 attempt in under 8 s; JSON has `outcome: no_answer`, `code: timeout` and "--timeout" in the message | red (2 attempts, 10.3 s, no outcome) · green |

## 4. --no-web runs accepted web rows

`check_row` sends a web row (kind `web` or a URL in where) to unsure on a `--no-web` run ("this run had no web tools, so a web source cannot be one it read"). It also sends a web row whose where is not a URL to unsure. A URL row on a web run is still kept as "not checked".

| What changed | Test | Red / green |
|---|---|---|
| Web rows checked against the run's web setting and URL shape | research B2 (3 checks). R8 encoded the old behaviour (a web row kept on a `--no-web` run) and now expects it under unsure | red · green |

## 5. The work-repo `--dir` hint showed only on a terminal

Suggestions go into the manifest, the `_post` result (`suggestions`), the error JSON and the dry-run JSON. They are printed on stderr on every run, not only on a terminal.

| What changed | Test | Red / green |
|---|---|---|
| `gray(..., always=True)` plus `suggestions` in every JSON | research B5: a run from a folder whose question names `vg` has "add --dir" on stderr and in `--json` | red · green |

## 6. lm gemini --effort and --system dropped tools silently; --dir dropped on auto-direct

- Before any call that goes over the API directly, one line now goes to stderr: "lm gemini: --effort sends this call over the API directly: no file, folder or web tools, only the prompt and its context". It names `--system`, `--direct` or the context size, whichever applies. `--quiet` hides it.
- A one-shot with `--effort` or `--system`, no context, and a prompt that names a file (`lm_file_ref`: a path, or an existing file name) is refused with exit 2: "the prompt names X, but --effort send the call over the API directly, which cannot read files; drop --effort so gemini-cli can read it, or pass it as the context: --file X". With piped or `--file` context the call goes ahead with only the notice. `--dir` with `--effort` or `--system` was already refused.
- `--dir` together with context big enough to switch to the API on its own is now refused with exit 2. The message names the byte count and says to drop `--dir` or add `--cli`.

| What changed | Test | Red / green |
|---|---|---|
| File-in-prompt refusal | usage contract: `lm gemini --effort high "look at $ROOT/config.sh ..."` exits 2; the `--system` refusal names `--file $ROOT/config.sh` | red (the old code made the call: exit 11 on the made-up key) · green |
| `--dir` with auto-direct context | usage contract: `--dir $ROOT --file big.txt` (210 KB) exits 2 | red (call made) · green |
| Up-front notice | research B6: `--effort low` with the stand-in direct path prints the notice | red · green |

Live (Gemini call 2): `lm gemini --effort low "reply with the single word ok"` printed the notice, then `ok`. The history row has `gemini_session: null` and `transport: direct`.

## 7. lm gemini error text, exit 137, MAX_TOKENS, history session

- The auth error now reads "Fix: check GEMINI_API_KEY in ~/.gemini/.env (a paid API key, not a login) and its quota in Google AI Studio; lm doctor says whether it is set." The em-dash is gone from the message too.
- Exit 137 (`timeout -k` had to send KILL) becomes 124 after each attempt. It is now a timeout everywhere, including the retry and the auth-regex exemption. The "after one auto-retry at 1.5x" text appears only when a retry ran.
- `finish:MAX_TOKENS` no longer counts as a model failure, so there is no fall-through to the next model:
  - If text came back, it is returned with exit 0, a stderr line saying it may be cut off, and `truncated: true` in the JSON and the history row.
  - If nothing but thinking came back, it fails with exit 10, a message saying the answer hit the output cap, and no fall-through.
- History rows now keep `gemini_session` (the gemini-cli session, null for one-shot, digest and research) separate from `session` (the terminal session every lm history shares). `lm gemini show` displays `gemini_session`. I also fixed the `-m` help line, which printed the literal `$GEMINI_MODEL` (Neon direct note 3).

| What changed | Test | Red / green |
|---|---|---|
| Auth fix text | research B6: stand-in gemini-cli prints an API-key error; the message names `.gemini/.env` and has no `/auth` | red · green |
| 137 counts as a timeout | research B6: a stand-in `python3` makes the direct call ignore TERM; `--timeout 1` gives code `timeout` with 2 attempts | red (1 attempt) · green |
| MAX_TOKENS | research B6: a stand-in direct call ends `finish:MAX_TOKENS` with "partial answer"; exit 0, `truncated: true`, 1 attempt, no "trying" | red (fell through to neon, exit 10) · green |
| History keys | research B7: `--session contract-PID ask` writes `gemini_session` = that name, and `session` is not overwritten with it | red · green |

## 8. q --effort / --think on an idle Mac; q --research position

- `ollama_ensure` now runs before the thinking check. The check also no longer reads an empty or failed reply as "cannot think": only a model whose capability list leaves out `thinking` is answered without it.
- `--research` is found anywhere before `--`. The scan skips the values of flags that take one, and the rest of the arguments go to `lib/research`.

| What changed | Test | Red / green |
|---|---|---|
| Server started before the check | usage contract: a stand-in `launchctl` that fails and `OLLAMA_HOST` on a dead port make q say the server is DOWN, with no "cannot think" | red (printed "cannot think" first) · green |
| `--research` anywhere | usage contract: `q --json --research -h` exits 0 with the research help | red (exit 2, unknown flag) · green |

Live (local, free): `q --no-route --effort high "reply with the single word ok"` answered `ok`, with no "cannot think" line.

## Needs from others

For agent C (`lib/verbs.toml`, `docs/routing.md`, `docs/CAPABILITIES.md`, `docs/STATE.md`):

1. `docs/CAPABILITIES.md:483` says "Codex may read the current folder but cannot change anything". It should say that Codex can read files anywhere on this Mac except key and credential stores (`~/.ssh`, `~/.gemini`, `~/.aws`, `.env` files, `*.pem`, `*.key`, `auth.json` and the like), that what it reads goes to OpenAI, and that it cannot write or use the network.
2. `docs/routing.md`: the `--dir` row says `lm gpt` "can read anywhere". Add "except key and credential stores". The `--effort` and `--system` rows for `lm gemini` should note that the call goes over the API with no file, folder or web tools, that a prompt naming a file is refused, and that `--file` passes one.
3. `docs/CAPABILITIES.md:470` says research has "one auto-retry at 1.5x on a wall-clock kill". Research no longer retries; it stops at 420 s and says "no answer", and `--timeout` gives it longer. Ingest, digest, one-shot and ask still retry once.
4. `lib/verbs.toml:711` (gpt `side_effects`): "sends your text to OpenAI through Codex" should add "and any file Codex reads (key and credential stores are fenced off)".
5. Optional: wherever research JSON is documented, mention `outcome` (answered, unsure, no_answer), `refused_count`, `refused` and `suggestions`, and `gemini_session` in gem-history rows.

For agent A (`lib/agent`): nothing is required. The same placeholder, quote-parse and name-narrowing ideas may apply to `lib/agent`'s own secret fence if it shares the false positives.

## Left open, and why

- **No Versable fence on lm gpt.** `lm research` has a work-repo fence; `lm gpt` does not. Codex can read `~/Code/Versable` like any other non-secret folder. The finding did not ask for it, and the user may run `lm gpt` inside a work repo on purpose. A `"~/Code/Versable" = "none"` entry in `GPT_DENY_READ` would add it in one line if the owner wants it.
- **`secret_field` checks only the first field on a line.** Its value group consumes the rest of the line, so a second `name=value` on the same line is never checked. This predates my changes. I left it alone, because a fix (a lookahead) would change what the filter refuses across every repo and would need its own delta run.
- **The research replay scorer** (`research-replay-2.md` and its script) is not in my files. It should score by question using the new `outcome` field.
- **`q --research` inside an unquoted prompt.** A bare `--research` word before `--` now dispatches to research. A prompt that really contains the word needs quoting, as with any other flag.
- **Synced pdf skill examples.** Two `REFERENCE.md` files with `--password secret123`-style CLI examples are still refused by content. A CLI flag value in a doc looks exactly like a real password, so I kept the check.
- **A hook nudge during the session.** The env-access hook flagged an `os.environ["PATH"]` read in `research-contract.py` and pointed to `/Users/alcatraz627/Code/local-models/.claude/conventions/env-access.md`. It is the same test-harness PATH handling the file already used for `STUB_PATH`, so I left it as is.

## Run logs

Scratch evidence is in `/private/tmp/claude-501/s/167469125275/scratchpad/`:

- `before-counts.json` and `after-counts.json` (refusal delta)
- `refusal-counts.py`
- `gpt-fence-probe.sh`
- `live-research.json`
- `red-notice.txt`
- `green-research.txt` and `green-usage.txt`
