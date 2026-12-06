---
reader: the main agent, then the owner
---

# Phone access slice 1: attack on the merged code

<!-- sessions: phone-slice1-attack@2026-12-06 -->

Slice 1 mostly holds. One real gap is medium: a switched-off device can still wake a model. In total there are nine real defects, one medium and eight low.

## The medium defect in one line

A wake or release admitted before `lm net off` or `lm net unmanage` still runs after that command returns.

Everything else I was told to attack held:

- The manage mark gates every route, method and odd path I tried.
- Lease minutes and model names are bounded.
- Release unloads exactly one model and refuses a pinned one.
- The device-list lock survived a real CLI-against-request race.
- Error codes come from exit codes only.
- No raw device key is printed or logged.

## What was attacked, and where it lives

All runs used merged main (merge 284ef07, code commit 5ba3fc0). Nothing touched the owner's device list, the installed service on port 5119, or the real Ollama on port 11434.

| Harness | What it is |
|---|---|
| `attack1.py` | Real `lib/lmnet.py` in-process, stand-in warm. Routes, leases, names, release, pins. |
| `attack2.py` | The same, plus the real CLI in a second process. Queue, race, exit codes, keys, logs. |
| `attack3.py` | Real `bin/warm` and `lib/mem-room` against a stand-in Ollama. |
| `attack4.py` | The full real stack against a private Ollama on port 11555. |
| `attack5.py` | The lock race on the real file and on a copy with the flock removed. |

All five are in `/private/tmp/claude-501/s/167469125275/scratchpad/net-attack/`, with the raw output in `out1.txt`, `out2.txt` and `out5m.txt` beside them.

Three facts about the run:

- The private Ollama loaded only granite4:tiny-h, for about 16 seconds in total, and was stopped afterwards.
- I made up keys of one repeated letter. No real device key was read or printed.
- I ran `probe/fixtures/net-contract.py` as it stands: 26 tests OK. I did not re-run `scripts/verify.sh`, so the report's `55 checks passed` is not confirmed by me.

## Attacks and verdicts

### 1. A device without the manage mark changes something

I sent each case as an approved device without the mark and counted warm calls that load or unload. The verdict for every row is held, with zero warm calls.

| Input | Result |
|---|---|
| `POST /v1/warm`, `POST /v1/release` | 403 `not_manager` |
| `/v1/warm/`, `/v1//warm`, `/v1/Warm`, `/V1/warm`, `/v1/%77arm`, `/v1/warm%00`, `/v1/./warm`, `/v1/release/` | 404 `not_found` |
| `//v1/warm`, `/v1/warm?x=1`, `/v1/release?model=all` | 403 `not_manager` |
| Absolute-form `POST http://127.0.0.1/v1/warm` | 404 |
| `GET`, `PUT`, `DELETE`, `PATCH`, `HEAD`, `OPTIONS` on both routes | 404 or 501 |
| New device with a new key | 403 `waiting` |
| Name `PI` with a different key while `pi` is a manager | Pending row `PI-2`, 403 `waiting` |
| Empty name, or key under 16 characters | 401 `no_identity` |

The key is the identity and the name is not. A manager's key sent under the name `Pi` is the same manager, as intended.

### 2. A wake pins a model forever or exceeds its cap

Verdict: held. Every request that was not a true integer inside the cap was refused.

The minutes values I sent, for `small` and for `big`:

- A string `"30"`, a float `30.0` and `30.5`, `-1`, `0`, `true`, `null`.
- `121`, `10**30`, `"forever"`, `"30m"`, a list, a dict, infinity, NaN.
- A 5000-digit integer, and a body with `minutes` twice (5, then 500).

The result was `bad_lease` for each (`bad_request` for the 5000 digits), and no warm call. The caps held at the edges: 120 for the small model, 60 for `sweep`, `code` and a non-latest tag of the small model.

The model names I sent were all refused with `bad_model`:

- `all`, `forever`, `../x`, `a..b`, empty, null, `5`, `["small"]`.
- Names with a space, a newline, `;`, `$(x)`, a quote, a leading dash, a leading digit, or 129 characters.

Two more checks:

- Tier words: `resolve_tier` in `bin/_lib.sh` knows only `small`, `big`, `code` and `sweep`, the same four as lm net. No tier word reaches a bigger model than its cap assumes.
- Command-like names: the real `bin/warm` treated `help`, `status`, `on`, `off` and `restart` as plain model names.

Repeated wakes extend a lease past one cap. The plan names this as how the phone extends a lease, so I count it as by design.

### 3. Release unloads more than one model, or a pinned one

Verdict: held. I loaded two models and tried each input.

| Input | Result |
|---|---|
| `all`, `forever` | 400 `bad_model` |
| `gemma4`, `granite4` (prefixes) | Nothing released |
| `GRANITE4:TINY-H` | Nothing released |
| `small`, `gemma4-e4b-warm` | Only the small model released |
| `granite4:tiny-h` | Only that one released |
| A pinned model | 409 `pinned` |

### 4. Pin protection against the real Ollama

Verdict: held. The report left this as inferred, and the run settles it.

1. I loaded granite4:tiny-h with `keep_alive: -1` on the private Ollama.
2. Ollama reported `expires_at` of `2319-03-18T16:33:17.846245807+05:30`.
3. Status showed `pinned: true`.
4. A wake returned `changed:false, why:"pinned"`, and the pin was still in place.
5. A release returned 409 `pinned`.

### 5. The device-list lock under a CLI and request race

Verdict: held. Threads hit `/v1/hello` and `/v1/status` in a loop. In a second process the real CLI ran `off`, `on`, `manage` and `unmanage` in cycles, and the harness read the file straight after each command returned.

| Run | Cycles | Lost updates |
|---|---|---|
| Real `lmnet.py` | 39, then 115 | 0, then 0 |
| Copy with the flock replaced by `pass` | 110 | 56, plus crashes on `devices.tmp` |

The copy goes red and the real code stays green, so the race test has teeth. This covers the file only. A request already admitted is a separate gap (defect 1).

### 6. Error codes come from exit codes

Verdict: held. I made the stand-in warm exit with a code while printing a misleading `code` in its output.

| Warm exit | Text it printed | lm net answered |
|---|---|---|
| 1 | model_missing | `load_failed` |
| 10 | model_missing | `server_down` |
| 11 | low_memory | `model_missing` |
| 13 | server_down | `load_timeout` |
| 14 | load_timeout | `low_memory` |
| 3, 12, 124, 127, 137, 255 | various | `load_failed` |

An old guard kill from before the load started was ignored by the real `bin/warm`. The one gap is defect 7.

### 7. Does anything print or log a device key

Verdict: held for the raw key. I scanned responses, `net.jsonl`, the owner's `devices`, `status --json` and `log` output, and server output, for the key and for its sha256.

| Where | Raw key | sha256 of the key |
|---|---|---|
| Responses, log, server output | absent | absent |
| `devices.json` (mode 600) | absent | stored |
| `lm net devices --json`, `lm net status --json` | absent | printed |

The owner's CLI printed the stored hash before slice 1 too. It is a hash of a 192-bit random secret, so it is only worth knowing.

## Defects, ranked

### 1. Medium: off and unmanage do not stop a request already waiting

The plan says switching a device off holds even if a request from it is in flight. The file race is fixed, but this case is not.

How it happens:

1. `Host.admit` takes a snapshot of the device row.
2. `wake` and `release` then wait on the `managing` lock.
3. Nothing re-reads the row once the lock is held.
4. A wake takes up to 135 seconds, so a request queued behind it can run long after `lm net off` returned.

Evidence from my run:

- `lm net off pi2` returned 0 and the device state read `off`.
- The queued wake still answered 200 and loaded `qwen3.6:35b-a3b`.
- `unmanage` behaved the same.

The queue is also unbounded. The three-waiting limit applies to vision jobs and not to the manage path. In one run, 25 simultaneous wakes made about 52 live threads.

The damage is bounded. Each wake keeps the cap and the memory check, so the cost is a few models loaded for up to an hour each.

Reproduction:

`python3 /private/tmp/claude-501/s/167469125275/scratchpad/net-attack/repro_queued_after_off.py`

Fix: re-read the row inside the lock and refuse if it is no longer approved and managing. Bound the number waiting.

### 2. Low to medium: approving an unconfirmed device passes the manage mark to it

Steps:

1. The owner runs `lm net approve ghost` and `lm net manage ghost` for a name that has not connected.
2. An unvouched device says hello as `ghost`. It becomes a pending row beside the placeholder.
3. The owner runs `lm net approve ghost`, the command the pending device is told to give.
4. `decide` drops the placeholder and carries its manage mark onto the unvouched device.

I ran it. Before approval the device was refused with `waiting`. After approval it woke a model (200, one warm call).

The plan says approval never sets manage, and here it does for a device the network could not confirm. `lm net devices` shows no address, so the owner cannot tell the two apart.

Fix: carry the mark only when Tailscale confirmed the name. Otherwise require a new `lm net manage`.

### 3. Low: devices with the same name cannot be told apart

- Three devices that all say hello as `dup` give the rows `dup`, `dup-2` and `dup-2`.
- `lm net approve dup-2` approved the first arrival, and the owner had no way to pick the other.
- Any host on the network can add pending rows without limit, so a hostile device can arrive first under a plausible name.
- The `-2` naming predates slice 1, but slice 1 raised what an approval is worth.

Fix: show the address and first-seen time in `lm net devices`, and let approve take a short id.

### 4. Low: anyone can write audit-log rows under a real device's name

- The not-found, no-identity and waiting checks run before the key is checked.
- The log row carries the claimed name, with no length limit.
- Unauthenticated requests as `pi` produced `pi: failed: no_identity` and `pi: failed: not_found`.
- A 3000-character name went into the log whole.

So `lm net log` can show failed wake attempts by a real device that never made them.

Fix: log unauthenticated failures under `unknown` with a trimmed name.

### 5. Low, older than slice 1: a negative Content-Length hangs a thread

- `Content-Length: -1` makes `rfile.read(-1)` wait for the client to close, and the server sets no socket timeout.
- My `POST /v1/warm` with that header got no reply in 3 seconds and held its thread.
- The new routes read the body before checking the key, so no key is needed.
- lm net binds every interface over plain HTTP.

Reproduction: send `POST /v1/warm HTTP/1.1` with `Content-Length: -1` and no body.

Fix: reject a negative length with 400 and set a socket timeout.

### 6. Low, latent: an unreadable expiry counts as not pinned

`seconds_left` returns None for a missing or unparseable `expires_at`, and the code then treats the model as unpinned.

- With `None`, an empty string or `garbage`, release unloaded the model and a wake replaced its lease.
- On the Python that runs the service today (3.15), the real forever pin parses, so the real server is protected.
- On the system Python 3.9.6, `datetime.fromisoformat('2319-03-18T16:33:17.846245807+05:30')` raises `ValueError`. A pin on a host with Python older than 3.11 would read as unpinned.
- The module header says it runs on Linux and Windows too.

Fix: treat an unreadable expiry as pinned and refuse, or parse the fraction by hand.

### 7. Low: a dropped connection during a load reports server_down

- If the connection closes with no reply while the guard has logged a kill, `bin/warm` exits 10 (`server_down`) and not 14 (`low_memory`).
- The guard log is read only on the error-body path.
- I ran it against a stand-in that closes the socket after writing a fresh guard kill: exit 10.
- The real guard kills the runner, so this should be rare.

### 8. Low: the memory check passes when the size is unknown

- `mem-room --need-gb` prints 0 when it cannot size a model, and `wake` skips the check when the need is 0.
- With the server down and manifests outside `~/.ollama/models`, every model reports 0. I confirmed that with `OLLAMA_MODELS` pointed elsewhere.
- On this machine the manifests are in the default place, and the real sizes came out right: 12, 14, 25 and 31 GB for sweep, small, big and code.

Fix: refuse or warn when an installed model has no known size.

### 9. Low: a client that gives up still gets its wake, with a stack trace

- When the caller's timeout fires first (the plan says the phone's is 10 seconds), the request keeps running.
- The reply then raises `BrokenPipeError`, which prints a full traceback on the server's stderr, while the log row says `ok`.
- A retry from the phone queues a second wake behind the first.

Fix: catch the broken pipe on reply, and have the Pi answer "accepted" and poll, as the report already says.

## Not confirmed

- **A load past the deadline "may finish on its own".** I forced a 1-second deadline on the sweep model, but it loaded in under a second and the deadline never fired. I did not load a big model, so I could not see whether Ollama drops a load when the caller gives up. UNCONFIRMED.
- **Plan acceptance checks 3 to 5** against the installed service on port 5119. I did not touch that service. UNCONFIRMED.
- **The Windows `msvcrt` lock.** Not run.

## Sources

- Harness folder: `/private/tmp/claude-501/s/167469125275/scratchpad/net-attack/`
- Code read: `/Users/alcatraz627/Code/local-models/lib/lmnet.py`, `/Users/alcatraz627/Code/local-models/bin/warm`, `/Users/alcatraz627/Code/local-models/lib/mem-room`
- Builder's report: `/Users/alcatraz627/Code/local-models/.claude/output/20261206-1441-lm-brittleness-plan/phone-slice1-report.md`
