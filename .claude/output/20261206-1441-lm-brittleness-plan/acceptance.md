---
reader: owner, and the adversarial reviewer at the end
---

# lm brittleness: acceptance criteria

Each line below is true or false after the work. Each names the check that decides it. A line passes only when its check was run, not when the code looks right.

The plan these come from is `plan.md` in this folder. The status of each line is kept in `status.md`.

## Model access

| What must be true | How it is checked |
|---|---|
| `lm models` shows the local tiers, the Gemini models and the GPT models | Run it; every lane prints with its default marked |
| The Gemini and GPT lists live in one place, `config.sh` | `lm gemini models` and `lm gpt models` print exactly what `config.sh` holds |
| Every listed cloud model answers one probe call | A probe run, recorded in the model notes |
| New models a provider offers but the list lacks are shown | A discovery command lists them against `config.sh` |
| `lm gemini --effort` changes how hard the model thinks | Thinking tokens at low and high on the same hard question |
| `lm gemini --system` is obeyed | The live check in `verify.sh` |
| `lm gpt "prompt"` answers through Codex, read-only | A live call, plus a write attempt that is refused |
| `lm gpt` takes `-m`, `--effort`, `--system`, `--json` and piped context | One live call per flag |
| `lm gpt` logs every call, successes and failures | Rows in `logs/gpt-history.jsonl` |
| A failed Gemini call tries the next listed model once and says so | An induced failure falls through, with a visible note and the served model in history |
| The cause of the neon failures on 4 December is named | A sentence with its log evidence in the status file |
| Sol has reviewed this group and each finding is fixed or answered | The review file and a response table |

## lm opencode

| What must be true | How it is checked |
|---|---|
| `lm opencode -m <cloud model> run` answers | A live call on neon and hydrogen |
| `lm opencode -m <tier> run` answers on a local model | A live call on a local tier |
| `-m` with any other opencode command is refused | The usage contract |
| One small file task passes on each provider | A task per provider, results in the model notes |

## Research

| What must be true | How it is checked |
|---|---|
| At least ten real research questions are replayed, with where each answer lived | The replay report |
| A design for choosing sources exists and Sol reviewed it | The design file and the review file |
| Research no longer pushes the model to the web by default | The prompt text, and a local question answered without a web search |
| Research can read past the current folder when asked | `--dir` on a question whose answer is in another repo |
| Every research answer names its source, or says it is unsure | Rerun of the replay set; no answer row without one |
| The vg question is answered from the vg code or docs, cited | Rerun of that question |

## Model harness

| What must be true | How it is checked |
|---|---|
| What opencode, gemini-cli and `lm fleet` already give for the six asks is measured | The audit report, from real runs |
| A harness plan settles build or extend, the tool set and the acceptance tasks | The plan file, written by Fable |
| Sol reviewed the harness plan and each finding is answered | The review file and a response table |
| The plan's first slice is built and passes its own acceptance tasks | Its tasks run, plus a /bloop validator report |

## Ergonomics

| What must be true | How it is checked |
|---|---|
| q, gemini, gpt and opencode share `-m`, `--effort`, `--system` and `--json` where each makes sense | A flag table in the docs, and the usage contract tries each one |
| A usability audit tried real tasks against the complaints | The audit report |
| The routing policy is written, and the state doc points to it | The doc, and the state row closed |
| The routing proposal is updated with what landed | The proposal's update trail |

## Phone access

| What must be true | How it is checked |
|---|---|
| A plan with csync covers waking models, warm state and server status | The plan file, written by Fable, reviewed by Sol |
| This Mac answers a status request with warm models and whether claude-rc and Codex servers run | A request from an approved device |
| This Mac wakes a named model on request | A request, then the model shows warm |
| A device that is not approved is refused | A request without approval |

## Transcription

| What must be true | How it is checked |
|---|---|
| A plan for the Granola-like app gives acceptance checks for each of its five steps | The plan file, written by Fable |
| Sol reviewed that plan and each finding is answered | The review file and a response table |

## Frontdesk

| What must be true | How it is checked |
|---|---|
| The ask to file gcc proposals from a card reaches the Frontdesk project | A card on Frontdesk addressed to it |

## Every change

| What must be true | How it is checked |
|---|---|
| `scripts/verify.sh` passes before each push | Its last line before each push |
| Each fix has one test that fails without it | The test, and a run with the fix removed |
| Nothing secret is committed | `git status` before each add |
