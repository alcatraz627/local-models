---
reader: the coordinator, then the owner
---

# Fixes: lm front door, lm net and the docs

Nothing is committed. Changed: `bin/lm`, `lib/lmnet.py`, `lib/verbs.toml`, `probe/fixtures/net-contract.py`, `docs/routing.md`, `docs/STATE.md`, `docs/CAPABILITIES.md`, and the files `scripts/gen-verbs.sh` regenerates (`share/man/man1/lm.1`, `share/zsh/_lm`, the tldr pages, the verbs block in `docs/CAPABILITIES.md`).

**After the commit the owner must run** `launchctl kickstart -k gui/501/com.alcatraz.lm-net`. The live LaunchAgent still runs the old code and still listens on every address until it restarts. I did not restart it.

## Findings

| # | Fix | Checked by | Red then green |
|---|---|---|---|
| 1 | `lm net serve` no longer binds 0.0.0.0 | two net-contract tests, one real run | yes |
| 2 | `/v1/status` reports claude-rc and Codex | net-contract test | yes |
| 3 | `lm net log` shows detail; bad `--port` exits 2 | two net-contract tests | yes |
| 4 | `lm models` prints tiers with the server down | run with a dead host | run only |
| 5 | `lm opencode -m` resolves names, records the model | runs, plus a stub opencode | run only |
| 6 | `lm how`, `lm more`, `lm opencode -h` find the new tools | `lm how --json`, drift test | run, drift |
| 7 | timeline, last, find and doctor cover gpt, agent, opencode | runs | run only |
| 8 | routing and state docs | read back, drift test | n/a |

### 1. Bind address

- It listens on 127.0.0.1 plus the address from `tailscale ip -4`, never 0.0.0.0.
- With Tailscale absent or down it listens on localhost only, and the start-up text says so.
- A Tailscale address this machine cannot bind also falls back to localhost, with a line.
- `--bind ADDR` overrides. The new functions are `listen_addresses`, `open_servers` and `tailscale_ip` in `lib/lmnet.py`.
- Tests: address choice with a stand-in `tailscale`, and a real bind attempt on an address the machine does not hold. Red before (no such functions), green after.
- Real run: `lm net serve --port 5391` printed "Listening on this machine and on Tailscale (100.65.206.85), not on the home network."

### 2. Status reports the coding servers

- `/v1/status` now carries `coding: {claude_rc, codex}` as true, false or null. Null means the process list could not be read, and is never reported as stopped.
- It is a `pgrep -f` check with no model call. Patterns: `claude.* remote-control`, and `codex.* (remote-control|app-server .*--listen)`. `LM_NET_PGREP` replaces the program in tests.
- The test uses a stand-in `pgrep` over a process-list file: nothing running, claude, the codex daemon, a plain stdio `codex app-server` (not counted), and a missing `pgrep` (null).
- Red: removing the one line gave `KeyError: 'coding'`. Green with it restored.
- `lm net help`, `verbs.toml` and `docs/CAPABILITIES.md` say it too.

### 3. Log detail and the port flag

- `lm net log` prints the detail, for example `[small 30]`.
- `--port` missing, non-numeric or outside 1 to 65535 exits 2 with a sentence naming `--port`, and no traceback. Run: `lm net serve --port abc`.
- Two tests, both red before and green after.

### 4. `lm models` with the server down

Text mode prints the tiers from `config.sh`, marked "none loaded: the server is down", then the cloud lanes, and still exits 10. Checked with `OLLAMA_HOST=http://127.0.0.1:9 lm models`. No fixture.

### 5. `lm opencode -m`

- A GPT name (short, full or `openai/...`) exits 2. It says opencode has no OpenAI provider here and points at `lm gpt -m NAME` and `lm opencode -m neon`.
- An unknown bare name exits 2 and lists tiers, Gemini names and the `provider/model` form. A name with `:` or one installed in the model server still passes as a literal local model.
- A cloud launch no longer calls `ollama_ensure`.
- The history row now holds `model`, `tty` and `session`.
- `lm opencode run --help` reaches opencode's own help, takes no lease and writes no row. Only a leading `-h`, `--help` or `help` shows lm's help.
- Checked: `-m sol`, `-m luna`, `-m hydrogenn` and `-m openai/gpt-6.2-sol` all exit 2 with the message. `-m neon run hi` against a stub `opencode` on PATH passed `run -m google/gemini-4-neon hi`, recorded the model, and left `warm status` empty.
- Cleanup: my test rows were removed from `logs/opencode-history.jsonl`. One early `run --help`, before the help fix, leased the code model; the exit trap released it (`warm status` showed nothing resident).

### 6. Discoverability

- `cloud_words` in `lib/verbs.toml` gains gpt, codex, openai, agent, research, gcc and repo, so cloud jobs can be suggested when the words name them.
- Keywords added for agent, research, gpt and opencode. `more_order` gains gpt and net, and the `lm more` front-door line names the new tools.
- The `lm opencode` summary, usage, help line and note say it runs cloud models and point at `lm agent`. Agent got a `fill`.
- `lm how --json` now returns `lm agent run ...`, `lm research ...` and `lm gpt ...` for the three review phrasings. Two ordinary phrases still pick the same jobs.

### 7. Histories and doctor

- `lm timeline`, `lm last` and `lm find` read the gpt, agent and opencode histories (`--tool gpt|agent|opencode`). `lm last gpt` uses `lm gpt show`; the others print the row.
- `lm last hear` works.
- `lm doctor` has optional checks for `codex` and `opencode`.
- Checked: `timeline --all --tool` for each of the three, `last hear --all`, `last gpt --all`, `find hello`, and `doctor` (all checks passed).

### 8. Docs

- `docs/routing.md`: lane-table rows for research, agent and opencode; a section "Which of agent, research, opencode, gemini and gpt"; research and agent columns in the shared-flags table; the `--effort` and `--system` API limit on `lm gemini`.
- `docs/STATE.md`: the stale research, harness and phone line replaced with the current state and pointers to the plan status and this review folder. The tool and net rows and the bind paragraph are updated.
- `docs/CAPABILITIES.md`: net status text, bind, and opencode and agent examples.

## Left, and why

- **The Codex daemon pattern is unconfirmed.** Nobody has run `codex remote-control start` here and no such process runs now. The pattern comes from `codex app-server --help`. UNCONFIRMED: the real daemon's argv. A plain stdio `codex app-server`, the Claude Code plugin's helper, deliberately does not count.
- **The routing doc says `lm gpt` is not fenced to the current folder.** That matches `lib/gpt` today and the Opus run. If agent B fences it, change that bullet and the `--dir` cell.
- **`cloud_words` is broad.** "repo" and "research" now enable cloud jobs in `lm how`. They appear only when their own keywords match. The owner may want a narrower list.
- **Tailscale not up at LaunchAgent start** means localhost only until a restart. The start-up line says so. I did not build a retry loop.
- **`imagine-kit/README.md:72`** still says "LAN or Tailscale" for a remote machine. It is not my file, and it is now Tailscale unless `--bind` is used.
- Old opencode history rows carry no tty or session, so they show only with `--all`.

## Test lines

```
python3 probe/fixtures/net-contract.py
Ran 35 tests in 14.428s
OK

.venv/bin/python probe/fixtures/verbs-drift.py
727/727 checks passed

bash probe/fixtures/lm-usage-contract.sh
32 ok, 0 failed (lm usage contract)
```

`scripts/verify.sh` was not run, as instructed.
