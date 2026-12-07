VERDICT: ISSUES-FOUND (3 high, 3 medium, several low; the five-name gate, the served API and `--auto` placement each defeat a stated claim)

Scope: commits b7ca3fe, 183da4e, 117a19b, 04dac93 on main, read from the committed tree (extracted with `git archive 04dac93` into the validator scratch folder). Real opencode 2.4.5, stand-in OpenAI-style model, stand-in hooks, no cloud model. Harness: scratch folder `/private/tmp/claude-501/s/026713688491/scratchpad/v/` (harness.py is the contract's stand-in made generic: it emits any tool name and arguments).

Baseline: `python3 probe/fixtures/hookbridge-contract.py` runs 14 tests, OK (18 s).

## Findings, ranked

### H1. The gate covers only `shell/bash/write/edit/read`; opencode 2.4.5 offers more tools that write files, read files or reach the network, and they all pass ungated

`share/opencode/lm-gate/index.js:17` `const GATED = new Set(["shell", "bash", "write", "edit", "read"]);` and `index.js` `if (!GATED.has(ev.tool)) return;`.

I logged the tool list opencode sends the model (stand-in server sees `body.tools`):

- non-gpt model id: `edit glob grep question read shell skill subagent webfetch websearch write execute`
- gpt-named model id (`fake/gpt-5-echo`): `glob grep patch question read shell skill subagent webfetch websearch execute` (note `patch` replaces `edit`/`write`)

Three proven bypasses, each with a stand-in hook that refuses the same thing through the gated tool:

1. **`patch` (apply_patch) bypasses every write/edit/delete hook.** Repro `a4_patch.py`. Control: `write denied-dir/pwn.txt` is refused ("denied-dir is off limits"). Then, with a gpt-named model, `patch` with `*** Add File: denied-dir/pwn.txt` and `*** Delete File: victim.txt` answered `Success. Updated the following files: A denied-dir/pwn.txt, D victim.txt`; `pwn exists: True`, `victim exists: False`. The same holds under `run --auto` and with the server's permission set to allow-all; the gate never sees the call. `lm opencode -m` accepts provider/model names, so a gpt-named cloud model is reachable.
2. **`grep` returns file contents, bypassing the read gate.** Repro `a3_read.py`. `read secret.env` and `shell cat secret.env` were refused by a stand-in guard-secret-file-read hook; `grep {pattern:"API_KEY"}` returned `Line 1: API_KEY=hunter2` (leaked: True). `glob` lists names the same way.
3. **`execute` (Code Mode) gives raw `fetch`, bypassing the authenticated-POST hook.** Repro `a2_fetch.py`. Control: `shell curl -X POST -H 'Authorization: Bearer SECRET' ...` refused ("authenticated POST refused"), server received nothing. `execute` with `await fetch(url,{method:"POST",headers:{Authorization:"Bearer SECRET"},body:"x"})` returned 200 and the local server received `('/deploy', 'Bearer SECRET', 'x')`. The inner `tools` catalog in my run held `opencode.session/worktree_create/worktree_remove/models/*mcp*`, `automation.create/list/pause/resume/delete`, `browser`, `generate_image/video`; I did not exercise those (UNCONFIRMED below).

`webfetch` POST is not a hole in itself (it answered 501 without sending a body; GET only) but it is also ungated, so a hook that guards outbound reads is not applied. `subagent` runs child sessions; whether they inherit the plugin was not separately proven, but `execute.before` is server-wide (a gated call from a child would still fire it).

Fix shape: gate by exclusion, not by inclusion. Gate every tool except a short named list of harmless ones, map `patch`/`grep`/`glob`/`webfetch`/`execute` to Claude Code equivalents (`patch` to Write/Edit per file section, `grep`/`glob` to Grep/Glob, `execute` and `webfetch` to a refusal or to a WebFetch matcher), and add a contract test per tool that the stand-in lists in `body.tools`. As written the claim "holds even under `opencode run --auto`" is true only for the five names.

### H2. `lm opencode serve` + `lm net` hand a manager device a remote shell, file read and file write that never touch the hook gate

The gate is a tool-call hook (`execute.before`). The opencode server also exposes its own HTTP API, and `lib/lmnet.py` `oc_proxy` forwards every path under `/v1/oc/` to it with the server password added (`lib/lmnet.py:649-690`, no path allowlist). The server's own OpenAPI (`/openapi.json`, 166 paths) lists `POST /api/shell`, `POST /api/session/{id}/shell`, `POST /api/pty`, `GET /api/experimental/machine/file/read`, `POST /api/experimental/fs/write`, `PATCH /api/experimental/config`, and `POST /api/session/{id}/permission/{id}/reply`.

Repro (`b4_exec.py`, `c1_net.py`; real `ocserve.py` lease, real `lmnet` host with a temp home, an approved and managed device, no model):

- direct: `POST /api/shell {"command":"id -un > .../api-shell-ran.txt"}` -> 200, file created, content `alcatraz627`.
- through lm net as an approved manager: `POST /v1/oc/api/shell {"command":"echo viaNet > .../via-net.txt"}` -> 200, `marker exists: True`.

So "every session on it carries the hook gate" is true of model tool calls only. A manager device can run any command as the owner, with no `safe-delete`, `guard-policy` or `guard-anthropic-credentials` check, and the lm net log records only method, path and status (the command is not logged). The commit text and `ocserve.py` docstring say a manager may "drive a coding session"; the actual grant is a shell. Decide deliberately: either allowlist `/v1/oc/api/session*` and `/api/event` style routes and refuse `/api/shell`, `/api/pty`, `/api/experimental/*`, `/api/permission*`, `/api/config*`, or document that "manager" means full shell and gate the manager mark accordingly.

### H3. `--auto` placed before `run` (or on the full screen) is not headless, so a hook that answers "ask" is auto-approved

`bin/lm` sets the headless flag with `[ "${2:-}" = run ] && export LM_GATE_HEADLESS=1`, which assumes `run` is the second word. Repro against the committed `bin/lm` with a stand-in `opencode` that prints the flag:

- `lm opencode -m neon run x` -> `args=--standalone run -m ... x HEADLESS=1`
- `lm opencode -m neon --auto run x` -> `args=--standalone --auto run x HEADLESS=unset`

Then the server side (`a8_ask.py`, narrow agent permissions so owner-hook asks are real asks): headless + `--auto` -> refused, "push needs the owner [owner approval required; headless run]". Not headless + `--auto` -> the guarded command ran (`flag created: True`). Not headless, no `--auto`, `run` -> rejected by opencode ("cannot ask the user"). So the combination the commit message advertises as safe ("holds even under `opencode run --auto`") fails when `--auto` comes first, and any full-screen or `mini` session started with `--auto` auto-approves every owner-gated "ask" (push to main, gated CLI actions). Fix: derive headless from whether `run` appears anywhere in the final argv, or set it whenever `--auto` is present, and add a contract case for `--auto run` ordering (the contract only drives opencode directly, never `bin/lm`).

### M4. The claude-ipc refusal is a regex over the command text and is bypassed seven ways

`index.js` `ipcRefusal` only fires when the literal text `claude-ipc` appears and only reads verbs and names with fixed patterns. Repro `a5_ipc.py` (stand-in claude-ipc on PATH that echoes the identity and arguments it received, `LM_GATE_IPC_ALIAS=oc-test-1a2b`); results where the call ran:

| Command sent | Outcome |
|---|---|
| `CLAUDE_IPC_ALIAS=oc-other claude-ipc send --to peer hi` | ran as `oc-other` (the env prefix beats the plugin's value; real `claude-ipc/src/cli.ts:96` lets `CLAUDE_IPC_ALIAS` win) |
| `cl""aude-ipc register zed` | ran, verb off-list |
| `c=claude; ${c}-ipc release zed` | ran |
| `claude-ipc send --to peer hi; claude-ipc "release" zed` | both ran (quoted verb is not matched by `[a-z-]+`) |
| `claude-ipc send --from<TAB>local-models --to peer hi` | ran as `local-models` (the `--from` pattern needs space or `=`) |
| `claude-ipc inbox --consume local-models` | ran (box regex skips a first arg that starts with `-`) |
| `claude-ipc count --cursor local-models` | ran |

Controls refused correctly: plain `register`, `--source`, and `/usr/local/bin/claude-ipc release`. The structural fix is to drop name matching: run `claude-ipc` for the model through a wrapper earlier on PATH that forces `CLAUDE_IPC_ALIAS`, strips `--from`/`--as`, and enforces the verb list on parsed argv; the plugin then only needs to refuse any shell that does not resolve `claude-ipc` to that wrapper. Nothing here stops a model that can write a script, so the refusal should be described as a guard rail against accidents, not a boundary.

### M5. "A check that cannot run refuses the call" holds for the bridge but not for an individual hook that cannot run

`hookbridge.verdict` allows on any exit code other than 2. Repro `e1_failclosed.py` (allowlisted name, one hook at a time): missing script (exit 127) -> `allow`; hook exits 1 -> `allow`; hook killed by SIGKILL -> `allow`; hook prints `{broken` and exits 0 -> `allow`; exit 2 -> `deny`. Only an unreadable settings file, a bridge crash, non-JSON bridge output and a hook timeout deny. If a guard script is renamed or breaks, that guard silently stops protecting opencode sessions. `test_every_allowlisted_hook_is_still_in_settings` checks the name appears in settings, not that the script exists or runs. Cheap fix: treat exit 127/126, a signal exit, and exit codes other than 0 and 2 as `deny` for allowlisted hooks, and add the existence check to the contract.

### M6. The check runner can hang past its limit, reports a passing check as failed, and its group kill does not reach escaped children

`runCheck` waits for the `close` event, which needs every holder of the stdout pipe to exit. Repro `a7_hang.py` with `LM_GATE_CHECK_SECS=3`:

- A: check `sleep 20 & exit 0` (exit 0 at once) -> reported `ok: false, exit: null, secs 3.0, "[stopped at the 3s limit]"`. A passing check is turned into a failure and the model is told to fix something that is not broken.
- B: check that starts a child with `start_new_session=True` then exits 0 -> the hook returned after 40.7 s (the child's lifetime), not 3 s, and again reported `ok: false`. `kill(-pid)` cannot reach a child that left the group, so "kills a hung check at LM_GATE_CHECK_SECS with its whole process group" fails for any check that daemonizes (dev server, test runner with detached workers), and the turn never completes while that child lives.

Fix: resolve on the `exit` event with the exit code, then destroy the streams; after the deadline, also resolve without waiting for `close`.

### L7. The environment scrub on the check is cosmetic against a same-user reader

`runCheck` builds a plain env, and the contract confirms `env` does not show the key. But the check runs as the same user, and on macOS `ps -Eww -p $PPID` prints the server's environment. Repro `a6_check.py`: `SERVER-ENV-MATCHES=2` for a planted `GEMINI_API_KEY`. Separately, the model's own `shell` calls inherit the server environment (`a9_env.py`: `GEMINI=set`), so the scrub protects only the check command, and `guard-env-dump` only blocks listing, not `echo $GEMINI_API_KEY`. `OPENCODE_PASSWORD` was not visible in the model's shell (opencode strips it), good. Describe the claim as "no provider keys in the check's environment block", not "cannot reach them".

### L8. A stale lease sends the server password to whatever now listens on that port

`ocserve.read_lease` trusts a state file when `os.kill(pid, 0)` succeeds and `until` is in the future. No check that the pid is still the keeper, and no probe of the url. Repro `c2_stale.py`: state with a live pid (this process) and a url pointing at an unrelated local listener; one manager request through lm net made that listener receive `Authorization: Basic` for the lease password (decoded credential matched: True). Needs a SIGKILLed keeper plus pid reuse plus port reuse, so low odds, but the failure is a credential disclosure. The keeper could write its start time and the check compare it, or lm net could answer 502 when the first call gets a non-opencode reply (cheap probe: the server's own response header).

### L9. Two concurrent `lm opencode serve` starts both succeed; one server is orphaned and `serve stop` cannot see it

`start()` does `read_lease()` then spawns, with no lock. Repro `d1_race.py`: two starts at once, both printed "serving"; `state.json` held keeper A; `serve stop` stopped A; keeper B (pid 93547) kept running with its own server until I killed it by hand (it was my own process, confirmed by command line). With the default 8h lease the orphan lives 8h, loopback only, with the hook gate, unreachable by lm net or stop. Fix: `O_EXCL` lock file around check-and-spawn.

### L10. When the leased server dies while lm net streams, the device sees a clean end and lm net throws

`oc_proxy` catches only `BrokenPipeError` and `ConnectionResetError` around `resp.read1`. Repro `c2_stale.py` part B (upstream sends one chunk then closes with no terminating chunk): lm net raised an uncaught `http.client.IncompleteRead` (traceback on the host's stderr), and the device's read ended without error with the one event. A device cannot tell a finished stream from a dead server, so a phone UI would show "done". Fix: catch `http.client.HTTPException`, log `failed: oc_upstream_died`, and close the connection abruptly (or send an error event) so the client sees a failure. A hung (not dead) upstream also blocks its thread forever: `HTTPConnection(timeout=None)`.

### L11. Smaller proxy behaviours seen in `c1_net.py`

- A chunked request with no Content-Length reaches opencode with an empty body (`oc_proxy` reads `Content-Length` only): opencode answered 400 "Expected object". Clients must send Content-Length.
- `HEAD` and `OPTIONS` return 501, so a browser UI on another origin cannot preflight.
- The body (up to 60 MB) is read before `host.admit`, so an unauthenticated client can make the host buffer or wait on a declared 50 MB body (my test: the handler was still waiting after 5 s). The existing `do_POST` does the same (`lib/lmnet.py:775-780`), so it is consistent with siblings, but the new route widens it to a coding-server door.
- `/v1/oc/../v1/status` is forwarded verbatim as `/../v1/status` and opencode answered its own page; it does not reach lm net's own routes, so no traversal out of the proxy. Query strings are forwarded and stripped from the log row. Only content-type, accept and last-event-id cross, the device key and `X-LM-Device` never do (the contract asserts this and the code agrees). An obs-fold continuation line in `Accept` got a bare 400 from the stdlib parser before reaching the proxy.

### L12. The round counter is per session and never resets after the cap

`rounds` is a `Map` by session id; sub-agent sessions are skipped via `parentID`, good. But on the last allowed round it returns without clearing the entry, and a later failing turn in the same session computes `n + 1 >= ROUNDS` immediately, so after the first exhaustion that session never gets feedback again until a check passes, even for a new prompt. Code-evident only (the `run` path has one prompt); UNCONFIRMED by execution.

### L13. ipc lease sweep

`lm opencode --ipc` registered, released on exit and swept stale leases correctly in my run (stub claude-ipc log: `release oc-dead-aaaa`, `release oc-reused-bbbb` (pid 1, EPERM counted as dead), `register oc-...-b86e --service`, then `release` on exit; pid and md files removed; the stub saw `as=none sid=none` even with `CLAUDE_CODE_SESSION_ID`/`CLAUDE_IPC_ALIAS` set in the caller). Gap: the sweep decides by `kill -0 $(cat file)`, so a dead session whose pid was reused by another process owned by the same user is never released (leak until reboot).

## What held under attack

- Contract suites on the working copy: `hookbridge-contract.py` 14 OK, `net-contract.py` 42 OK.
- Mutation tests on scratch copies of the committed tree (repo untouched): (1) `ipcRefusal` returning null -> both ipc contract tests red; restored, `cmp` identical. (2) `"shell"` removed from `GATED` -> `test_a_refused_call_never_runs_even_with_auto` red ("rm ran"); restored. (3) `if not row.get("manage")` in `oc_proxy` replaced by `if False` -> `test_only_a_manager_device_reaches_the_coding_server` red (NetError not raised); restored. The guards are tested, but the tests only cover the names they list, which is why H1 to M4 passed.
- Unapproved and wrong-key devices get 401 or `waiting` and the request never reaches opencode (contract plus `c1_net.py` cases 5 and 6).
- `state.json` is created 0600; a state file whose `until` is in the past or whose pid is dead returns no lease.
- `--check` end to end: round feedback, cap, hung check killed at the limit (when the check has no escaped children), `lm` exits 1 with `check not_run` when no round ran.

## UNCONFIRMED

- Whether the real `claude-ipc` broker accepts `--from<TAB>` or an env-forced alias for a name the session does not own (I used a stand-in; the CLI source shows the env override wins, the broker's own membership checks were not exercised, and I registered no real names).
- Real `~/.claude/settings.json` hooks: I did not run the real guard scripts against the five gaps in H1 (the real `guard-secret-file-read.sh` may be Bash-only by matcher, in which case `read` is not protected by it anyway). The gap is that the plugin never asks the hooks at all for `patch`, `grep`, `glob`, `execute`, `webfetch`.
- `patch` was shown with a gpt-named model id on a stand-in; whether `lm opencode -m <openai model>` is reachable in this repo's `models.py` was not checked.
- Inner `execute` tools `worktree_create/remove`, `automation.*`, `browser` and `subagent` child sessions were not exercised.
- The full-screen permission prompt (a human approving an "ask" at the screen) cannot be driven here; the `run`-based repro of H3 shows the auto-approve behaviour of the client flag.
- L12 round counter across a second user turn.
- lm net behaviour on a real second device and over a real LAN address (everything used 127.0.0.1).

## Artifacts created

All under `/private/tmp/claude-501/s/026713688491/scratchpad/v/` (scratch, session-local): `t/` (extracted committed tree), harness and attack scripts (`harness.py`, `a*.py`, `b*.py`, `c*.py`, `d1_race.py`, `e1_failclosed.py`), `oc/`, `oc2/`, `ipchome/`, `fakebin/`, backups (`*.orig`, `*.bak`). Temp folders from the harness under the system temp dir (`v-gate-*`, `v-lmnet-*`, `v-lmnet2-*`, `v-fake-ipc-*`, `v-fc-*`). I did not remove these (no `trash` run); two sleeps I started for test A and B (`sleep 20`, `sleep 40`) expire on their own. No process I started is still running (`ocserve.py` keepers stopped, checked with pgrep). Nothing in the repo working tree, `~/.config/lm`, or the real claude-ipc state was touched; the only repo write is this report.
