---
reader: the main agent, then the owner
---

# Phone access, slice 1: the Mac half of waking models over lm net

<!-- sessions: phone-slice1@2026-12-06 -->

Slice 1 is built, tested, and committed. Nothing is pushed and main is untouched.

| What | Result |
|---|---|
| Branch | `worktree-agent-aeeb3d92b10c9e35f` |
| Code commit | `5ba3fc0`, with this report committed on top |
| Contract suite | 26 tests pass, 13 of them new |
| New tests watched red | 20 breaks applied one at a time, all 20 caught |
| Live wake and release | worked against the real Ollama server |
| `verify.sh` last line | `55 checks passed, 0 failed` |

One thing is still unconfirmed. The installed lm net service on port 5119 runs main's code. It picks this branch up only after a merge and a restart of `gcc-lm-net`. Until then, plan acceptance checks 3 to 5 (curl to port 5119, `lm net log 5`) are UNCONFIRMED.

## What was built

Three new calls on lm net:

| Call | Who may use it | What it does |
|---|---|---|
| `GET /v1/status` | any approved device | Lists loaded models, tiers, server state and free memory |
| `POST /v1/warm` | a device marked with manage | Loads one tier or model for a set number of minutes |
| `POST /v1/release` | a device marked with manage | Unloads one model now |

Status returns, for each loaded model, its name, size, `expires_at`, whether it is pinned, and minutes until unload. For each tier it gives the model, the cap, and whether it is installed and loaded. It also says whether the server is up, how much memory is free, and whether this device may manage. It reads from the model server through `warm status --json`, and it never waits behind a vision job or a wake.

The code lives in `lib/lmnet.py`: `Host.status`, `Host.loaded`, `Host.wake`, `Host.release`, and the manage branch in `do_POST`.

The supporting changes:

| Piece | Change |
|---|---|
| Manage mark | `lm net manage NAME` and `lm net unmanage NAME` (`Devices.mark`). Approval never sets it, and `lm net devices` shows it |
| `warm on ... --json` | One JSON line, and a fixed exit code per failure |
| warm load deadline | `WARM_LOAD_TIMEOUT` in `config.sh`: 300s by default, 120s from lm net |
| `warm status --json` | Gains an `installed` list, null while the server is down |
| `mem-room --need-gb MODEL` | The need figure its grants use, whatever the cap |
| Docs | The `lm net` and `warm` rows, CAPABILITIES section 8, the exit-code table, and both help texts |

The warm exit codes fit the suite's existing exit-code table:

| Exit | Code |
|---|---|
| 1 | load_failed |
| 2 | bad_lease |
| 10 | server_down |
| 11 | model_missing |
| 13 | load_timeout |
| 14 | low_memory |

lm net maps these exit codes and never reads warm's wording.

The mem-room need figure is weights plus 8 GB, capped at 48. When the idle server is down, mem-room reads the model's manifest on disk instead. That matters because the server is down most of the time.

Every refusal reaches the device as JSON `{ok:false, code, plain}`:

| Code | HTTP status |
|---|---|
| not_manager | 403 |
| server_down | 503 |
| model_missing | 404 |
| low_memory | 503 |
| bad_lease | 400 |
| bad_model | 400 |
| pinned | 409 |
| load_timeout | 504 |
| load_failed | 502 |
| release_failed | 502 |

The docs changes: the `lm net` and `warm` rows in `lib/verbs.toml` were regenerated into `docs/CAPABILITIES.md` and the man pages. CAPABILITIES section 8 has a short new paragraph, and the exit-code table has two new rows. The `warm -h` note now says that a device marked with manage is the one exception to "GUI hosts must not toggle".

## Sol's findings

All tests are in `probe/fixtures/net-contract.py`. The runner that applied the 20 breaks is `/private/tmp/claude-501/s/167469125275/scratchpad/mutate.py`.

| # | Closed by | Proving test |
|---|---|---|
| 3 | a cross-process file lock | `test_switching_a_device_off_wins_over_a_request_already_in_flight` |
| 4 | a residency check before loading | `test_a_wake_never_cuts_a_pin_or_a_longer_lease_short` |
| 6 | one exact model per release | `test_a_release_unloads_exactly_the_one_model_named` |
| 7 | a memory check before loading | `test_a_wake_that_cannot_fit_in_free_memory_is_refused_before_anything_loads` |
| 8 | approve picks the real device row | `test_approving_a_device_named_ahead_of_time_leaves_one_row_for_it` |
| 9 | minutes bounded by tier | `test_a_wake_takes_only_a_bounded_time` |
| 10 | load deadline, codes from exit status | `test_each_way_a_load_fails_reaches_the_device_as_its_own_code`, and `WarmCodes` |
| 11 | exact assertions on wake, release and status | the release, approval and status tests |

### 3: the owner's `off` survives a request in flight

Every read-and-change of `devices.json` holds a cross-process `flock` on `devices.lock` (`Devices.held`). The CLI's `off` waits for a request in flight, then applies its change on top.

The test runs the real CLI `off` in a second process while a request holds the list. It went red when the flock was removed.

### 4: a wake never cuts a pin or a longer lease short

Before loading, `wake` reads what is loaded:

- A model pinned forever returns `changed:false, why:"pinned"`.
- A model whose lease outlasts the ask returns `changed:false, why:"longer_lease"`.
- In both cases warm is not called.

The test went red with either check removed.

### 6: release takes one exact model

`pick_model` takes one tier word or one exact model name. It refuses:

- `all` and `forever`
- anything containing `..`
- any name outside `[A-Za-z][A-Za-z0-9._:/-]`, which also blocks quote injection into warm's JSON

Release resolves the name to the loaded model's exact name and calls `warm off <that name>`. A pinned model is refused with `pinned`.

The test went red when release sent `all`, when `all` was accepted, and when the pinned check was removed.

### 7: a wake that cannot fit is refused up front

When the model is not already loaded, `wake` compares `mem-room --need-gb` with free memory and refuses with `low_memory` before warm runs. The free-memory figure is the same one `lm net` and `mem-guard` use. If the memory guard kills a load midway, warm itself reports that, with exit 14.

The proof is the memory test plus the `killed` case in `WarmCodes`. It went red with the check removed, and red when warm reported a guard kill as model_missing.

### 8: approving a device named ahead of time leaves one row

`decide` prefers the row that has a key, which is the real device. Approving it drops the keyless placeholder of the same name and carries over its manage mark.

The test approves through the real CLI. It went red when the placeholder was kept.

### 9: wakes are bounded

`minutes` must be a true integer, from 1 to 120 for the small model and 1 to 60 for any other. Strings, floats, booleans, null and "forever" are refused with `bad_lease`.

The test went red with the cap removed.

### 10: loads have a deadline, and failures are told apart by exit code

warm's curl now runs with `-m $WARM_LOAD_TIMEOUT`. Curl exit 28 means `load_timeout`. Any other transport failure means `server_down`.

After an error body, warm decides the cause in this order:

1. The model is gone from the model list: model_missing.
2. The guard killed a model since the load started: low_memory.
3. Otherwise: load_failed.

lm net adds its own backstop at `load_timeout + 15s`, and maps exit codes only.

Two tests cover this. The lm net test checks the mapping. `WarmCodes.test_each_failed_load_names_its_cause_with_a_fixed_exit_code` runs the real `bin/warm` against a stand-in Ollama. They went red under four breaks:

- codes collapsed to load_failed
- lm net's own deadline removed
- warm's `-m` removed
- warm's post-error model-list check removed

### 11: the tests assert exact outcomes

- The release response names the released model and the models still loaded. `released:false` with `server:"down"` cannot be mistaken for success.
- Status tells "server down" apart from "up with nothing loaded".
- The release test checks the exact `warm off` argument, and that a second loaded model survives in both the response and the stand-in's state.
- `test_approval_alone_does_not_let_a_device_wake_or_release_models` refuses a non-manager on wake AND release, with no warm call made.

These went red with the manager check removed, the status approval check removed, or the pinned flag removed.

### Two more guards

- `test_the_tier_names_match_config_sh` keeps lmnet's tier names equal to `config.sh`.
- `WarmCodes` checks that plain-text mode stays plain text, and that a finished load reports `expires_at`.

## Not built, by instruction or by scope

- **Finding 1.** I built no LAN or plain-HTTP fallback. lm net still binds plain HTTP on every interface, as before.
- **Finding 2.** The Pi relay (slice 2) must address it. The Pi assistant accepts any caller that has the mesh token, and the Mac will see every such call as the approved, managing Pi. The Mac's Switchboard requires an owner signature for service actions, which bears on question 7 before slice 5.
- **Finding 5.** I left `bin/q` alone, as asked. Until it is fixed, a `q` call against a model the phone woke can turn the lease into a pin (`keep_alive: -1`).

## The live wake and release

The setup:

- This branch's server ran in-process on a free loopback port, with a scratch device list and log.
- It drove the real `bin/warm` against the real Ollama.
- The installed service was not touched.
- Script: `/private/tmp/claude-501/s/167469125275/scratchpad/live_wake.py`

The final run, at 16:31:

1. Before the manage mark, a wake was refused with `not_manager`.
2. Status answered: server up, 30.7 GB free, the sweep tier installed and not loaded.
3. `POST /v1/warm {"model":"sweep","minutes":1}` returned `changed:true` in 0.8s.
4. `bin/warm status --json` showed `granite4:tiny-h` loaded, expiring at `2026-12-06T16:32:09.442156+05:30`. That is 60 seconds after the call at 16:31:09.
5. `POST /v1/release {"model":"granite4:tiny-h"}` returned `released:true, resident:[]`.
6. `bin/warm status --json` showed `"resident":[]`.

The log holds four rows for device `testpi`:

| Call | Result |
|---|---|
| warm | refused, not_manager |
| status | ok |
| warm | ok, `sweep 1` |
| release | ok, `granite4:tiny-h` |

An earlier run, before I renumbered the exit codes, gave the same result from a cold server. It started the server, and the load took 2.1s.

## verify.sh

The last line is `55 checks passed, 0 failed`.

That run had a worktree-only setup, because a fresh worktree has neither venv and its PATH wrappers point at main:

- the main checkout's `.venv` and `imagine-kit/.venv` linked into the worktree
- the worktree's `bin` first on PATH

I trashed both links before committing.

A plain run without that setup gave `54 passed, 2 FAILED`. Neither failure comes from this change:

- `lm doctor` failed only its "on PATH: lm/q/warm/see/review -> this checkout" checks. Main's doctor passes those.
- The imagine-kit tests failed on `No module named 'numpy'` and `'PIL'` under system python. The same tests pass 144/144 with the kit's own venv.

## Left open

- **The phone's 10-second timeout.** The Android assistant client times out after 10 seconds (Sol 10), and a cold big-model wake here can take up to 120s. Slice 2 or 3 must have the Pi answer "accepted" and then poll `/v1/status`, not hold the phone's request open.
- **Release has no lease-ownership check.** A managing device can release any finite lease, including one started at the Mac. Only `forever` pins are protected, as the plan specifies.
- **"Pinned" is inferred.** A model counts as pinned when its unload time is more than a year away. That matches `keep_alive -1`, where Ollama reports a far-future time. I did not check a live `forever` pin on the current Ollama.
- **Every status call is logged.** A phone page polling every few seconds will grow `logs/net-history.jsonl` quickly. The plan puts a 10-second cache on the Pi.
- **The Windows file lock is untested.** On Windows the device-list lock falls back to `msvcrt`, and that path was not run.
- **Exit codes changed for local callers.** A guard-killed `warm on` used to exit 11 and now exits 14. An unexplained Ollama error now exits 1 instead of 11. A search of the repo found nothing that branches on warm's 11.
- **A small mem-room fix.** The size check `[[ "${bytes:-0}" =~ ... ]]` let an empty size through as a shell error when the server was down. It is fixed.
- **Where this report lives.** The worktree tooling would not let me write into the shared checkout. This file is in the worktree at `.claude/output/20261206-1441-lm-brittleness-plan/phone-slice1-report.md`, committed on the branch. It reaches the shared checkout's folder when the branch is merged.
