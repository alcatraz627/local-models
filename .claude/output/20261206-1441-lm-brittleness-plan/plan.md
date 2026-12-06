---
reader: owner
---

# lm brittleness: a plan grouped by kind of problem

Each lm tool hard-codes one way of working, and you cannot get past it when the job needs something else. That is the class you called brittleness.

This plan groups your seven asks with the matching feedback found elsewhere. It puts them in order and names the model for each step.

## What to do

Start with model access and opencode today:

1. Build one list of models that every lm tool reads.
2. Add the latest Gemini and GPT models to it.
3. Give `lm gemini` an effort setting and a system prompt.
4. Make `lm opencode` read the same list, so Gemini 4 models work there.

These are small. They fix the gemini and opencode complaints you hit every day, and the later groups build on them.

After that, the order is:

1. Finish model access, then a Sol review of it.
2. Run the research audit and the harness audit (Opus).
3. Hold one Fable planning session that covers research and the harness together, because both turn on which sources and tools a model may use.
4. Get a Sol review of that plan.
5. Hold the planning sessions for phone access and for transcription.

## Which model does what

| Model | Use it for |
|---|---|
| Fable | Design work with many open choices |
| Opus | Builds and audits that must be reliable |
| Sol | An independent review by a different kind of model (gpt-6.2-sol through Codex) |

## Two calls for you

1. Which framing governs harness work? You said earlier that local models are helpers for what Claude does badly. More recently you said a local model inside a loop with a check can run without limit. Research and the harness need the newer view, so I suggest the newer view wins.
2. Should GPT work in opencode? It needs an OpenAI API key. I suggest GPT stays Codex-only until you tell me a key exists.

This plan also puts the brittleness work ahead of the order you set for vision and transcription, so tell me if you disagree.

## What the code does today

These facts were checked this session.

`lm gemini -m` already picks the model, but the choices come from a fixed list. There is no effort setting and no system prompt option. Every call is read-only and stays inside the current folder.

The research prompt always says to use web search. On your vg question it gave no source for any answer, and it never said it had read the vg code. `q --web` is a top-five web search fetch.

In opencode, the Google section lists only Gemini 3 models, so gemini-4-neon cannot be picked there. There is no OpenAI section either.

lm has no GPT lane. Codex runs gpt-6.2-sol at medium effort.

## Feedback found beyond the seven asks

| Where | What it adds |
|---|---|
| A held Frontdesk card | lm q and gemini feel limited and clunky; file gcc proposals from cards |
| A Frontdesk card sent to csync | Wake Mac models from the phone, manage warm state, show server status |
| An open gcc proposal | Write routing guidance for each lane |
| The state doc | The routing policy is unwritten; the tool standard is at 2 of 6 steps |
| The gemini history | gemini-4-neon failed 3 times on 4 December |
| Project memory | You wanted `lm gemini` much more robust |

The Frontdesk card also asks for gcc proposals to be filed from a card with a small model call. That belongs to Frontdesk, not lm. Frontdesk already has a small-model helper (the clerk), off by default, which is the natural home.

## The groups

### Model access

One list of models that every tool reads. Today each tool keeps its own copy, and the copies drift.

| Step | Gate | Model |
|---|---|---|
| One model list | short plan | Opus |
| Latest models | audit | Opus |
| Effort and system prompt | none | Opus |
| A GPT lane | none | Opus |
| Gemini reliability | probe first | Opus |
| Review of the whole group | review | Sol |

#### One model list

The list covers local tiers, Gemini and GPT. `lm models` shows all of it. The opencode settings and the gemini model list are generated from it.

#### Latest models

Ask each command-line tool what it accepts on this login, rather than typing names in by hand. Probe each model with one call before listing it.

#### Effort and system prompt

Add `--effort` for the thinking level. Add `--system FILE` or `--raw`. Give each mode a default system prompt.

First check what gemini-cli exposes. Where it falls short, the direct-API path takes over.

#### A GPT lane

`lm gpt` runs through Codex. It takes a model and an effort level, and it is read-only by default. It uses the same flag names as `lm gemini`.

#### Gemini reliability

Find out why neon failed on 4 December. Then make a failed call try the next model with a visible note, instead of stopping with an error.

### lm opencode, fully usable

| Step | Gate | Model |
|---|---|---|
| Providers from the model list | none | Opus |
| One task per provider | audit | Opus |

#### Providers from the model list

The list covers Gemini 4, GPT through an API key if one exists, and the local tiers. Check that each provider reads its key from the same place `lm gemini` does.

#### One task per provider

Run one task through `lm opencode run` for each provider. Record the results in the model notes.

### Research that goes where the answer is

Your vg question shows the class. It was about a local tool, and the prompt pushed the model to the web. The model could not reach the vg source, the gcc docs or the gcloud docs.

| Step | Gate | Model |
|---|---|---|
| Replay real questions | audit | Opus |
| Source choice | plan | Fable |
| Review of the design | review | Sol |
| Build, then rerun the replay | build | Opus |

#### Replay real questions

Take about ten research questions from the histories, the vg one included. For each one, record where the answer actually lived: the repo, git, gcc, vendor docs or the web.

#### Source choice

The model picks its sources from a named set:

- a wider folder, through `--dir`
- gcc
- a git repo
- a docs site
- the web

Every answer cites its source, and nothing pushes the model toward the web by default.

### lm as a model harness

You asked for six things:

1. planning
2. sub-agents with good defaults
3. a small set of tools that covers most cases
4. models that write and use their own tools
5. optional asks to you for input or approval
6. a clearer view of the model's thinking

The first decision is where the harness lives. opencode already has agents, sub-agents, tools and permission prompts. gemini-cli has tools and approval modes. A harness of our own costs the most, but it fits the "local model in a loop with a check" shape best.

| Step | Gate | Model |
|---|---|---|
| Try what exists | audit | Opus |
| Plan the harness | plan | Fable |
| Review the plan | review | Sol |
| Build in slices through /bloop | build and review | Opus |

#### Try what exists

Test opencode, gemini-cli and `lm fleet` against each of the six asks. Use one local model and one Gemini model on this Mac.

#### Plan the harness

The plan settles these:

- extend an existing tool, or build our own
- the starting tool set
- sub-agent defaults
- how a model asks you (Frontdesk cards fit)
- how thinking is shown

The loop-shaped jobs named in the routing proposal become its acceptance tasks.

### Ergonomics across every lm tool

This runs alongside the groups above.

| Step | Gate | Model |
|---|---|---|
| Same flag names | short plan | Opus |
| Usability audit | audit | Opus |
| Routing policy | none | Opus |

#### Same flag names

q, gemini, gpt and opencode share `-m`, `--effort`, `--system`, `--dir`, `--think` and `--json`. This also finishes the tool-standard steps it touches.

#### Usability audit

Try real tasks on these complaints, the same way as the October usability audit.

#### Routing policy

Write the open routing policy item in the state doc. Close the routing proposal with it.

### Remote use from the phone

This crosses into the csync repo.

| Step | Gate | Model |
|---|---|---|
| Plan with csync | plan | Fable |
| Status and wake endpoint here | build | Opus |

#### Plan with csync

The Pi passes a wake request to the Mac. The phone shows warm state, and whether the claude-rc and Codex servers are up.

`lm net` and warm leases already exist. csync already recommends a token-gated service on the Mac. Tailscale being off on this Mac is the known obstacle.

#### Status and wake endpoint here

A small endpoint built on `warm`.

### Productizing transcription

| Step | Gate | Model |
|---|---|---|
| The planning session already booked | plan | Fable |
| Review of that plan | review | Sol |

## Sources

| What | Where |
|---|---|
| The seven asks | Owner message, 2026-12-06 |
| Helper-only view | Owner, 2026-08-30; project memory `project_complements_only_doctrine.md` |
| Loop view | Owner, 2026-12-04, in gcc proposal `prop-20261204-143220-37` |
| Vision and transcription order | Owner, 2026-11-30, project memory `project_lm_suite_queue.md`; vision steps parked 2026-12-01 |
| lm q and gemini card | Frontdesk card `5c9145ef`, held, unsorted |
| Phone wake card | Frontdesk card `65d1a6dd`, delivered to csync |
| Routing policy and tool standard | `docs/STATE.md` lines 80 and 81 |
| Neon failures | `logs/gem-history.jsonl`, 2026-12-04; self-audit `logs/self-audit/20261206.md` |
| Gemini model flag | `lib/gemini` line 158; model list at line 35; read-only call at line 127 |
| Research prompt | `lib/gemini` line 276; vg call 2026-12-04 16:53 UTC |
| q web search | `bin/q` lines 766 to 772 |
| opencode Google models | `~/.config/opencode/opencode.jsonc` lines 48 to 55 |
| Codex model | `~/.codex/config.toml` lines 1 to 3 |
| Direct-API path | `lib/gemini-direct.py` |
| Csync service pattern | `csync/docs/timers-reminders-assistant-plan.md` line 73 |
| October usability audit | `.claude/output/20261022-lm-usability/` |
