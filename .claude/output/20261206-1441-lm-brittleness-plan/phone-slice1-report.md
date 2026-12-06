---
reader: the main agent, then the owner
---

# Phone access, slice 1: the Mac half of waking models over lm net

<!-- sessions: phone-slice1@2026-12-06 -->

Slice 1 is built and committed on branch `worktree-agent-aeeb3d92b10c9e35f`. The code commit is `5ba3fc0`, and this report is committed on top of it. Nothing is pushed and main is untouched. The contract suite passes (26 tests, 13 of them new), and every new test was watched going red under a matching break. A real wake and release of the sweep model worked against the live Ollama server. `verify.sh` ends with `55 checks passed, 0 failed`.

The installed lm net service on port 5119 still runs main's code. It picks this up only after a merge and a restart of `gcc-lm-net`, so plan acceptance checks 3 to 5 (curl to port 5119, `lm net log 5`) are UNCONFIRMED until then.

## What was built

- **`GET /v1/status`** answers any approved device. It returns the loaded models (name, size, `expires_at`, `pinned`, minutes until unload), each tier with its model, its cap, and whether it is installed and loaded, plus server up or down, free memory, and whether this device may manage. It reads from the model server through `warm status --json`, and it never waits behind a vision job or a wake. (`lib/lmnet.py`, `Host.status`, `Host.loaded`)
- **`POST /v1/warm`** takes `{"model" or "tier", "minutes"}`, and **`POST /v1/release`** takes `{"model"}`. Both need the new manage mark. (`Host.wake`, `Host.release`, plus the manage branch in `do_POST`)
- **The manage mark:** `lm net manage NAME` and `lm net unmanage NAME` (`Devices.mark`). Approval never sets it, `lm net devices` shows it, and the help text documents it.
- **`warm on ... --json`** prints one JSON line and exits with a fixed code per failure, fitted into the suite's exit-code table: 1 load_failed, 2 bad_lease, 10 server_down, 11 model_missing, 13 load_timeout, 14 low_memory. lm net maps these exit codes and never reads warm's wording.
- **Other warm changes.** Loads now have a deadline (`WARM_LOAD_TIMEOUT` in `config.sh`: 300s by default, and lm net passes 120s). `warm status --json` gains an additive `installed` list, which is null while the server is down.
- **mem-room** gains `--need-gb MODEL`, the same need figure its grants use (weights plus 8 GB, capped at 48), reported whatever the cap. When the idle server is down it reads the model's manifest on disk. That matters because the server is down most of the time.
- **Refusal codes** reach the device as JSON `{ok:false, code, plain}`: not_manager 403, server_down 503, model_missing 404, low_memory 503, bad_lease 400, bad_model 400, pinned 409, load_timeout 504, load_failed 502, release_failed 502.
- **Docs.** The `lm net` and `warm` rows in `lib/verbs.toml` were updated and regenerated into `docs/CAPABILITIES.md` and the man pages. I also added a short paragraph in CAPABILITIES section 8, two rows in the exit-code table, and updated the `lm net help` and `warm -h` text. The warm note now says that a device marked with manage is the one exception to "GUI hosts must not toggle".

## Sol's findings, each with how it is closed and the test that proves it

Test names are in `probe/fixtures/net-contract.py`. "Red" names the break the test caught. A scratch runner applied 20 breaks one at a time, and all 20 were caught (`/private/tmp/claude-501/s/167469125275/scratchpad/mutate.py`).

| # | How it is closed | Test, and the break it caught |
|---|---|---|
| 3 | Every read-and-change of `devices.json` holds a cross-process `flock` on `devices.lock` (`Devices.held`), so the CLI's `off` waits for a request in flight, then applies on top of it | `test_switching_a_device_off_wins_over_a_request_already_in_flight` runs the real CLI `off` in a second process while a request holds the list. Red when the flock is removed |
| 4 | Before loading, `wake` reads residency. A model pinned forever returns `changed:false, why:"pinned"`, and one whose lease outlasts the ask returns `why:"longer_lease"`. warm is not called in either case | `test_a_wake_never_cuts_a_pin_or_a_longer_lease_short`. Red with either check removed |
| 6 | `pick_model` takes one tier word or one exact name, and refuses `all`, `forever`, anything with `..`, and any name outside `[A-Za-z][A-Za-z0-9._:/-]` (which also blocks quote injection into warm's JSON). Release resolves to the resident row's exact name and calls `warm off <that name>`. A pinned model is refused with `pinned` | `test_a_release_unloads_exactly_the_one_model_named`. Red when release sends `all`, when `all` is accepted, and when the pinned check is removed |
| 7 | When the model is not already loaded, `wake` compares `mem-room --need-gb` with free memory (the same figure `lm net` and `mem-guard` use) and refuses with `low_memory` before warm runs. A guard kill during the load is told apart by warm itself (exit 14) | `test_a_wake_that_cannot_fit_in_free_memory_is_refused_before_anything_loads`, and the `killed` case in `WarmCodes`. Red with the check removed, and red when warm reports a guard kill as model_missing |
| 8 | `decide` prefers the row that has a key. Approving it drops the keyless placeholder of the same name and carries over its manage mark | `test_approving_a_device_named_ahead_of_time_leaves_one_row_for_it`, which approves through the real CLI. Red when the placeholder is kept |
| 9 | `minutes` must be a true int from 1 to 120 for the small model and 1 to 60 for any other. Strings, floats, booleans, null and "forever" are refused with `bad_lease` | `test_a_wake_takes_only_a_bounded_time`. Red with the cap removed |
| 10 | warm's curl has `-m $WARM_LOAD_TIMEOUT`: exit 28 means `load_timeout` and any other transport failure means `server_down`. After an error body, the cause comes from the model list (gone means model_missing), then a guard kill since the load started (low_memory), otherwise load_failed. lm net adds its own backstop of `load_timeout + 15s` and maps exit codes only | `test_each_way_a_load_fails_reaches_the_device_as_its_own_code` (lm net side) and `WarmCodes.test_each_failed_load_names_its_cause_with_a_fixed_exit_code`, which runs the real `bin/warm` against a stand-in Ollama. Red when codes collapse to load_failed, when lm net's deadline is removed, when warm's `-m` is removed, and when warm's post-error model-list check is removed |
| 11 | The release response names the released model and the models still loaded, and `released:false` with `server:"down"` is distinct from success. Status tells "server down" apart from "up with nothing loaded" | The release test asserts the exact `warm off` argument and that a second model survives in both the response and the stand-in's state. `test_approval_alone_does_not_let_a_device_wake_or_release_models` refuses a non-manager on wake AND release, with no warm call. `test_status_is_for_approved_devices_and_tells_down_from_empty`. Red with the manager check, the status admit, or the pinned flag removed |

Two more guards: `test_the_tier_names_match_config_sh` keeps lmnet's tier mirror equal to `config.sh`, and `WarmCodes` checks that the text mode stays plain text and that a finished load reports `expires_at`.

## Not built, by instruction or by scope

- **Finding 1:** I built no LAN or plain-HTTP fallback. lm net still binds plain HTTP on every interface, as before.
- **Finding 2:** the Pi relay (slice 2) must address it. The Pi assistant accepts any caller that has the mesh token, and the Mac will see every such call as the approved, managing Pi. The Mac's Switchboard requires an owner signature for service actions, and that bears on question 7 before slice 5.
- **Finding 5:** I left `bin/q` alone, as asked. Until it is fixed, a `q` call against a model the phone woke can turn the lease into a pin (`keep_alive: -1`).

## The live wake and release

I ran this branch's server in-process on a free loopback port, with a scratch device list and log. It drove the real `bin/warm` against the real Ollama. The installed service was not touched. Script: `/private/tmp/claude-501/s/167469125275/scratchpad/live_wake.py`. Final run, 16:31:

- Before the manage mark, a wake was refused with `not_manager`. Status answered with server up, 30.7 GB free, and the sweep tier installed and not loaded.
- `POST /v1/warm {"model":"sweep","minutes":1}` returned `changed:true` in 0.8s, with `expires_at 16:32:09`. `bin/warm status --json` then showed `granite4:tiny-h` resident, expiring at `2026-12-06T16:32:09.442156+05:30`, 60 seconds after the call at 16:31:09.
- `POST /v1/release {"model":"granite4:tiny-h"}` returned `released:true, resident:[]`, and `bin/warm status --json` then showed `"resident":[]`.
- The log holds four rows for device `testpi`: warm refused (not_manager), status ok, warm ok (`sweep 1`), and release ok (`granite4:tiny-h`).

An earlier run, before I renumbered the exit codes, gave the same result with the server cold (it started the server, and the load took 2.1s).

## verify.sh

The last line is `55 checks passed, 0 failed`. That run had the main checkout's `.venv` and `imagine-kit/.venv` linked into the worktree, and the worktree's `bin` first on PATH, because a fresh worktree has neither venv and its PATH wrappers point at main. I trashed both links before committing.

A plain run without those gave `54 passed, 2 FAILED`. Neither failure comes from this change:

- `lm doctor` failed only its "on PATH: lm/q/warm/see/review -> this checkout" checks. Main's doctor passes those.
- The imagine-kit tests failed on `No module named 'numpy'` and `'PIL'` under system python. The same worktree tests pass 144/144 with the kit's own venv.

## Left open

- **The phone's 10-second timeout.** The Android assistant client times out after 10 seconds (Sol 10), and a cold big-model wake here can take up to 120s. Slice 2 or 3 must have the Pi answer "accepted" and poll `/v1/status`, not hold the phone's request open.
- **Release has no lease-ownership check.** A managing device can release any finite lease, including one started at the Mac. Only `forever` pins are protected, as the plan specifies.
- **"Pinned" is inferred.** A model counts as pinned when its unload time is more than a year away. That matches `keep_alive -1` (Ollama reports a far-future time), but no current Ollama release was checked against a live `forever` pin.
- **Every status call is logged.** A phone page polling every few seconds will grow `logs/net-history.jsonl` quickly. The plan puts a 10-second cache on the Pi.
- **Windows file lock untested.** The device-list lock falls back to `msvcrt` on Windows, and that path was not run.
- **Behaviour changes for local callers.** A guard-killed `warm on` used to exit 11 and now exits 14, and an unexplained Ollama error exits 1 instead of 11. A search of the repo found nothing that branches on warm's 11. I also fixed a mem-room check (`[[ "${bytes:-0}" =~ ... ]]`) that let an empty size through as a shell error when the server was down.
- **Where this report lives.** The worktree tooling would not let me write into the shared checkout, so this file is in the worktree at `.claude/output/20261206-1441-lm-brittleness-plan/phone-slice1-report.md` and committed on the branch. It reaches the shared checkout's folder when the branch is merged.
