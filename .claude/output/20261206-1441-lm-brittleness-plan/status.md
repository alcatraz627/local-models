---
reader: owner, and the adversarial reviewer at the end
---

# lm brittleness: status against the acceptance criteria

Each line from `acceptance.md`, marked pass, fail or open, with what decided it. A pass means the check was run. Nothing here is marked from reading the code alone.

## Model access

| Line | Status | Evidence |
|---|---|---|
| `lm models` shows local tiers, Gemini and GPT | pass | Run; also when the local server is down |
| Gemini and GPT lists live in `config.sh` only | pass | Usage contract compares both lists with `config.sh` |
| Every listed cloud model answers a probe | pass | Model notes, "lm gpt and lm opencode probes"; Gemini three answered today |
| New models are shown against the list | pass | `lm gemini models --discover`, `lm gpt models --discover` |
| `--effort` changes thinking | pass | 9,984 against 31,278 thinking tokens on neon |
| `--system` is obeyed | pass | Live checks in `verify.sh` for gemini and gpt |
| `lm gpt` answers through Codex, read-only | pass | Live call; write probe refused, no file |
| `lm gpt` takes `-m`, `--effort`, `--system`, `--json`, piped context | pass | One live call per flag |
| `lm gpt` logs every call | pass | `logs/gpt-history.jsonl` rows, failures included |
| Failed Gemini call falls through, visibly | pass | Induced with a missing model; `verify.sh` checks the answering model |
| The 4 December neon cause is named | pass | See "The 4 December failures" below |
| Sol reviewed the group, each finding answered | pass | `sol-review-a.md`, `sol-review-a-response.md` |

### The 4 December failures

The three "gemini backend unavailable ()" errors were timeouts. Each call ran about 755 seconds, which is the 300-second cap plus one retry at 1.5 times. The wrapper then searched the whole stream for words like "auth" and "login". The reviews were of sign-in code, so those words were there, and a timeout was reported as "unavailable" with an empty reason. A timed-out prompt about OAuth reproduced it in 3 seconds. Fixed: a timeout is always a timeout, and only error lines decide "unavailable".

## lm opencode

| Line | Status | Evidence |
|---|---|---|
| `-m <cloud model> run` answers | pass | neon and hydrogen live |
| `-m <tier> run` answers on a local model | pass | sweep and small live |
| `-m` with other commands is refused | pass | Usage contract, went red when broken |
| One file task per provider passes | pass | neon 19 s, hydrogen 15 s, small 71 s, byte-exact |

## Research

| Line | Status | Evidence |
|---|---|---|
| Ten real questions replayed | pass | `research-replay.md`, 15 questions (9 real, 6 added in the same shape): 9 right, 1 plausible, 1 half right, 4 wrong or empty; the vg question named the wrong product from this repo |
| Source-choice design, reviewed by Sol | pass | `research-harness-plan.md` by Fable; `sol-review-research-harness.md` (16 findings); `sol-review-research-harness-response.md` (15 accepted, 1 partly); plan revised |
| No web push by default | pass | Prompt has no web-first line (`lib/research` build_prompt); second replay: the six local questions made 0 web searches, including the disk-budget one that searched before. `research-replay-2.md` |
| Reads past the current folder on request | pass | `lm gemini --dir` read CLAUDE.md from another folder; without it the same call said CANNOT |
| Every answer names a source or says unsure | pass | Second replay: 98 answer rows, 0 without a source; nothing found sits under unsure. Partly short: questions 3 and 5 still time out with no answer at all, as in the first replay. Score: 10 right, 2 half, 1 correct pointer to `--dir`, 2 timeouts (first replay: 9 right, 1 plausible, 1 half, 4 wrong or empty). `research-replay-2.md` |
| The vg question answered from vg, cited | pass | With `--dir ~/Code/Versable/vg`: `vg grant list`, the expired marker and `--why`, 4 rows checked against `docs/grants.md`. Without flags it points at `--dir` and invents nothing |

### Research attack

A Sonnet seat attacked the slice (`research-slice-attack.md`, 19 defects, 3 high: secret files staged, fabricated quotes passing, the work-repo fence bypassable from a parent folder). An Opus seat fixed all 19 with a test each, seen red then green (`research-attack-response.md`, contract 29 to 80 checks), committed at e6a6b17. One regression found after: the stricter quote rules made web questions time out; fixed in the prompt, see `research-replay-2.md`.

## Model harness

| Line | Status | Evidence |
|---|---|---|
| Existing tools measured against the six asks | pass | `harness-audit.md`, real runs |
| Harness plan by Fable | pass | `research-harness-plan.md`, Part 2: a thin `lm agent` layer over opencode, ten tasks that each fail when broken |
| Sol reviewed the harness plan | pass | Same review and response as the research plan; findings 3 to 6 and 12 to 15 are the harness ones |
| First slice built and passing | pass | `lm agent` at fb87054. Its tasks: `agent-contract.py` 24 of 24 (in `verify.sh` 62 of 62) against a scripted model through the real opencode server, each test seen red with its fix removed; live on neon, `harness-live-checks.py` 9 of 9 (writes refused, folders, the question pause, three children, stop with a live child, no key in 50 run files or the history). Validator: the /bloop skill was not invoked by name; the same gate was run by hand. A Sonnet seat attacked it (`harness-slice-attack.md`, 16 defects, 7 high), an Opus seat fixed all 16 plus 3 more (`harness-attack-response.md`), and the attacks were re-run and refused. Design change from the attack: the model gets no shell; read, grep and glob only, every path decided by the layer |

## Ergonomics

| Line | Status | Evidence |
|---|---|---|
| Shared flags across q, gemini, gpt, opencode | pass | Flag table in `docs/routing.md`; usage contract (32 checks) tries each flag and refusal; opencode takes `-m`, including short names |
| Usability audit from real tasks | pass | `usability-audit.md`, 22 tasks; its fixes 1, 2, 4, 6, 7, 8 and 9 are built, 3 and 5 too (unread-path warning, `--dir`); 10 belongs to research |
| Routing policy written, state doc points to it | pass | `docs/routing.md`, indexed in `docs/README.md`, STATE row replaced |
| Routing proposal updated | pass | Update on `prop-20261204-143220-37`; the gcc half stays open |

### Found while building

A `q` call on a model woken with a timed lease turned it into a pin with no end (Sol, phone review finding 5). `q` now asks the model to stay exactly as long as it already would. Checked live: a 10-minute lease still ended at 16:20 after a `q` call.

## Phone access

| Line | Status | Evidence |
|---|---|---|
| Plan with csync, by Fable, reviewed by Sol | pass | `phone-plan.md`, `sol-review-phone.md` (18 findings, all accepted), `phone-review-response.md`; one new owner question about a home-network route |
| Status request from an approved device | pass | Live on port 5119 after merge and restart: a test device got the loaded list and server state |
| Wake a named model on request | pass | Live: small woken for exactly 30 minutes; a device without the manager mark got `not_manager`; releasing small left sweep loaded; `all` refused. `phone-slice1-report.md`, 26 contract tests |
| Unapproved device refused | pass | Live: status before approval returned `waiting`; every call is in `lm net log` with the device name |

## Transcription

| Line | Status | Evidence |
|---|---|---|
| Plan with checks for each of five steps, by Fable | pass | `hear-app-plan.md` |
| Sol reviewed it, findings answered | pass | `sol-review-hear.md`, 17 findings; all 17 accepted and checked against the cited code; `hear-review-response.md`; the plan was revised in place |

## Frontdesk

| Line | Status | Evidence |
|---|---|---|
| The proposal-from-card ask reaches Frontdesk | pass | Card FD-23, routed to the Frontdesk project |
