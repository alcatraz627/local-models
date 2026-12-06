---
reader: owner, then whoever commits or re-attacks lm research
---

# lm research: response to the slice 1 attack report

All 19 defects are fixed: 3 high, 8 medium and 8 low. Each fix has a test in `probe/fixtures/research-contract.py`, which grew from 29 checks to 80. Nothing is committed.

Changed files:

- `lib/research`
- `lib/gemini`
- `lib/research-tools.toml`
- `lib/verbs.toml` (one exit-code sentence)
- `probe/fixtures/research-contract.py`

I did not touch `lib/agent` or `probe/fixtures/agent-contract.py`.

## Defects

| # | Fix in one line | Test block | Red | Green |
|---|---|---|---|---|
| 1 | wider filter by name, folder and content; dry run names refusals | A1 (6 checks) | yes | yes |
| 2 | the quote must be one passage on word edges | A2 (2 rows) | yes | yes |
| 3 | work-root files refused by realpath unless a `--dir` holds them | A3 (4 checks) | yes | yes |
| 4 | git runs with exec-capable config overridden and no user or system config | A4 | yes | yes |
| 5 | each file's realpath must sit under its source root | A5 | yes | yes |
| 6 | numbers whole with units; flags exact and case-sensitive | A6 (6 rows) | yes | yes |
| 7 | the value's words must be in the quote; bare command heads checked | A7 (2 rows, 2 true rows) | yes | yes |
| 8 | control characters stripped; `real` only from the manifest | A8 (3 checks) | yes | yes |
| 9 | lib/gemini finds the run folder and arms its trap first | A9 | yes | yes |
| 10 | credential and catch-all folders not read as "this folder" | A10 (3 checks) | yes | yes |
| 11 | gcc only as its own word; gcc-gh gets its narrow source | A11 (3 checks) | yes | yes |
| 12 | tools run from a pinned path with a clean PATH | A12 | yes | yes |
| 13 | rotated logs, `.out` files and dumps refused, cited or staged | A13 (2 checks) | yes | yes |
| 14 | a second, independent scan added (my call: build it) | A14, plus R7 | yes | yes |
| 15 | line numbers replaced by a quoted help branch | A15 | yes | yes |
| 16 | `--flag=value`, empty question, empty `--only`, repeats | A16 (6 checks) | yes | yes |
| 17 | the reply parser tries each JSON object | A17 (3 checks) | yes | yes |
| 18 | a trailing period no longer hides a repo name | A18 | yes | yes |
| 19 | the consent and sources lines print on every run | R8 (new check) | yes | yes |

## What changed, by defect

### 1. File filter

- **By name:** `env.*`, `.envrc`, `.pgpass`, `.htpasswd`, `.dockercfg`, `auth.json`, `known_hosts`, `*.tfstate`, `*.tfvars`, `*.kdbx`, `*.jks`, `*.p8`, `*.ppk` and `*.har` are refused. So is any path naming cookie, passw, id_dsa, id_ecdsa, kubeconfig, keychain or wallet.
- **By folder:** `.ssh`, `.gnupg`, `.aws`, `.azure`, `.docker`, `.kube`, `gcloud`, `.env`, `env` and `venv`.
- **By content shape:** `sk_live_`, `hf_`, `rnd_`, `npm_`, `glpat-`, `ya29.`, `GOCSPX-`, `whsec_`, JWTs, `Bearer` tokens, `user:pw@` URLs, `client-key-data:`, the docker `"auth"` field and the PGP private block.
- **Secret fields:** a new check refuses a field whose name says it holds a secret, when it is set to a literal value.
  - Names it watches: password, pwd, `_PASS`, secret, token, credential, and an api, access, private or client key.
  - Values: short values count for password names.
  - Skipped as code references: `os.environ[...]`, `${...}`, `self.x`, and bare variables in code.
- **Dry run:** it now lists `staged` and `refused`, each refusal with its reason. Hidden or denied folders the walk skips are named as folders.

### 2. Quote as one passage

The quote must appear in the file as one contiguous passage. Only whitespace, `**`, backticks and curly quotes are evened out. Case is kept, and `...` is matched as plain text. The match must start and end on word edges, so "m is fine" no longer matches inside "form is fine".

### 3. Work root

- The `Stage` is given the `--dir` folders that sit at or inside the work root.
- The walk prunes any folder under the work root, by realpath, unless one of those `--dir` folders holds it.
- `add_file` refuses a file whose realpath is under the work root. This holds whatever the folder order or the 4000-file cap.

### 4. Git config

- `git_files` and `add_git_log` run git with `-c core.fsmonitor=false -c core.hooksPath=/dev/null -c core.pager=cat -c log.showSignature=false -c core.untrackedCache=false --no-pager`.
- The environment drops every `GIT_*` variable and adds `GIT_CONFIG_NOSYSTEM=1`, `GIT_CONFIG_GLOBAL=/dev/null` and `GIT_OPTIONAL_LOCKS=0`.
- `git log` also gets `--no-show-signature --no-ext-diff --no-textconv`.
- `lib/gemini` no longer runs `git rev-parse` in the caller's folder for a research run.

### 5. Symlinked folder mid-path

`add_file` compares the file's realpath with its source root's realpath and names the refusal.

### 6. Numbers and flags

- A number is read whole (`\d+([.,]\d+)*`) and may not be followed by `.digit` or `,digit` in the quote. So 1.5.0 does not match 1.5.1, and 150 does not match 150,000.
- A unit after the number (GB, MB, ms, h, %, and so on) must follow it in the quote too.
- Flags match case-sensitively and whole, so `--all` does not match `--all-projects`.

### 7. The claim itself

- Every meaningful word of the value must be in the quote. Stopwords are ignored, negations are kept, and words are lightly stemmed. If a word is missing, the row is at most `quote_only` and the reason names the missing words.
- A command head from the known table written outside backticks must also be in the quote, or the row is `unsure`. The table is lm, vg, gcc-gh, gh, git and gemini. The names q, see and warm are also English words, so they count only before a flag or before on, off or status.
- The prompt now asks for one unbroken quote and a value written in the quote's own words.

### 8. Model text

`post` keeps only `kind`, `where` and `quote` from the model's source and sets `real` from the manifest alone. Control characters are stripped from model text in `post`, and again in `_render`: C0 except newline and tab, DEL, C1, and bidi and zero-width characters.

### 9. Staged folder cleanup

`lib/gemini` reads the `_research-run` folder before any check that can exit, and arms an EXIT trap at once. `lib/research` also rejects a non-numeric `--timeout` before it stages anything.

### 10. Sensitive working folders

Nothing is read as "this folder" when you run from:

- `~` or `/`
- any hidden folder in your home except `~/.claude`
- `~/Library`
- `~/Downloads`, `~/Desktop` or `~/Documents`, or a non-git folder inside them

A note names `--dir`, which still reads all of these when you mean it.

### 11. gcc trigger words

gcc is picked for `gcc` as its own token (not `gcc-gh`), for "my setup", or for rule or skill next to gcc or claude. A gcc-gh question gets only `scripts/gcc-gh` and `features/gcc-gh.md`.

### 12. Pinned tool paths

`research-tools.toml` pins each tool's file, such as `{root}/bin/lm` and `{gcc}/scripts/gcc-gh/gcc-gh`. The help runs from that path, with only absolute PATH entries and the private run folder as its working folder. R11 now reaches gcc-gh through a stand-in gcc, set with the existing `LM_RESEARCH_GCC_ROOT`.

### 13. Rotated logs and dumps

The filter refuses rotated logs (`.log.1`, `.log-2026`, `.jsonl.1`), `.out` and `.ndjson` files, dumps (`dump*.sql`, `.dump`, `.bak`, `.sql.N`) and core files. The citation check also refuses a cited file with a rotated-log name.

### 14. Second scan

I chose to build a second scan rather than reword the docs.

- **The test:** it uses a different test from the filter, not more patterns for the same one. It flags a run of 32 or more characters that mixes upper case, lower case and digits, with entropy of at least 4.5 bits per character.
- **What it does:** it drops each flagged copy and names it as refused.
- **The final re-read:** it runs both tests over the staged copies, and the run stops if anything is still flagged. The docs now say this catches a staging fault. They no longer call it a gate.
- **Docs:** the help NOTES say both filters are best effort and point to `--dry-run`. The `verbs.toml` exit-code text is updated to match.
- **Evidence:** R7 also goes red when the second scan is removed, because gcc holds random-looking files.

### 15. Help line references

Each tool now has a `help_branch`, a quoted line the test finds in the pinned file, and a `help_returns` that names the branch instead of a line number.

### 16. Flag edges

- `--dir=`, `--tool=`, `--model=` and `--timeout=` are accepted. `-m=x` gets a message naming the right forms.
- `lm research ""` and `--dry-run` with no question exit 2 in both text and JSON mode. No arguments at all still prints help and exits 0.
- `--only` with nothing named exits 2.
- A repeated `--tool` or `--dir` is used once.

### 17. Reply parsing

`parse_reply` tries a JSON decode at each `{`. It takes the first object that has `answers`, or else the first object.

### 18. Trailing period

`words_of` also keeps each word with a trailing `.`, `_` or `-` stripped, so "vg." matches the repo list.

### 19. Consent line

The sources line and the "leaves this Mac" line print to stderr on every run. They are dimmed only on a terminal.

## How red and green were checked

1. **Tests first.** I wrote all the new checks and ran them against the unfixed code: 37 ok, 42 failed. Three new checks passed there. The manifest `real` check is a regression guard that was already right. The other two passed for an empty reason: the dry run had no `staged` field yet, or the first filter was not the part under test.
2. **Mutation run.** A missing output field is weak evidence of red. So for every fix, a script took the fix back out in a scratch copy of the repo, ran the contract there, and recorded which checks went red. I used a copy because the live `lib/research` was serving the replay script.
   - Script: `/private/tmp/claude-501/s/167469125275/scratchpad/fix-research/mutate.py`
   - Output: `/private/tmp/claude-501/s/167469125275/scratchpad/fix-research/mutate.log`
3. **Two first-pass misses, both fixed.**
   - Defect 12 has two independent layers: the pinned path, and the clean PATH with a private working folder. Removing only one left the test green, so the recorded mutation removes both.
   - Defect 17's first test could not tell "the object with answers" from "the first object". I added a case with a decoy object first.
   - Both mutations then went red.

## Effect on real sources

Running the old and new filters over the real trees:

| Tree | Kept before | Kept now | Newly refused |
|---|---|---|---|
| gcc | 1724 | 1711 | 13 |
| this repo | 298 | 294 | 4 |

The 13 gcc files:

- docs that show `--password` usage
- a `package-lock.json` and two `viewer.html` files, caught by the second scan
- two runtime-notes with `token:` lines
- a test fixture that holds a key shape

The 4 here:

- `docs/opencode.md` and `lib/agent`, for `"apiKey": "ollama"`
- one research doc
- the research contract itself, which holds fake key shapes on purpose

A first draft refused 44 gcc files, mostly on `pass_rate`, `bypass` and `tokens`, so I tightened the field names before keeping it. The comparison script is at `/private/tmp/claude-501/s/167469125275/scratchpad/fix-research/compare.py`.

The attack's own scripts against the new code:

- `deny.py` refuses every listed case except six. Three are public material, kept on purpose: `a.crt`, `a.cer` and `pem_pub.md`. `c9.md` is an `os.environ` lookup and is correctly kept. Two are let through: `a/tmp/x.txt`, and `c4.md`, whose value is 3 characters followed by a space.
- `cite.py` gives `unsure` or `quote_only` on every fabricated row.

## Live call

I used 1 of the 2 allowed calls: `lm research --only --no-web --dir docs`, asking about the disk-budget bands.

- 3 rows came back `checked`, against `docs/STATE.md`, the audit doc and the refresh guide.
- 1 row came back `quote_only`: its value said "Checked" and its quote did not, which is what the new claim check is for.
- With stderr piped, stderr still carried the sources line and the "leaves this Mac" line. That confirms defect 19 live.

## Left, and why

- **Replay results straddle the change.** The replay script (`scripts/research-replay.py`) was making live calls through the live `lib/research` while I edited it. Its later questions ran the stricter citation check, and a call may have caught the file between two edits. Treat that replay's counts as a mix of old and new until it is re-run.
- **Some A4 keys are set but do not fire.** A4 sets `log.showSignature`, a pager and `diff.external`. The test commit is unsigned and git runs with no terminal, so those keys would not fire even unguarded. Only fsmonitor is proven red by mutation. The overrides for the rest are in place, and a `-c` setting beats every config file.
- **Not attempted:** the case-insensitive filename collision and the plan-mode write question, both listed as untested in the attack report. A symlink swap between the realpath check and the open is also still possible. Opening with `O_NOFOLLOW` would close it.
- **Temp folders left alone.** `$TMPDIR` still holds old leaked `lm-research-*` folders from before this fix and one `research-contract-*` folder from a contract run I stopped early. Some may belong to live replay runs, so I left them all.

## Final lines

- `.venv/bin/python probe/fixtures/research-contract.py`: `80 ok, 0 failed (research contract)`
- `bash scripts/verify.sh`: `62 checks passed, 0 failed` (exit 0). Its research line reads `lm research: sources, filter, citation check, entry points, backend (no model): 80 ok, 0 failed (research contract)`. This run started after the last code edit.
