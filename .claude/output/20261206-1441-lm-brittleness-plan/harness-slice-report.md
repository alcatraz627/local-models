---
reader: owner, then the agent that finishes the harness slice
---

# Harness slice 1: lm agent

`lm agent run` is built and works against the real opencode server. It was tested with a scripted stand-in model, not with neon.

- Ten tests cover the plan's tasks one to eleven, and all ten pass.
- Breaking the code on purpose turned each guard red except one, the process kill under stop.
- No live model run happened. The coordinator paused the work on the usage limit first.

## What to do next

1. Run the live checks on neon. The key check comes first: no key or password text may appear in the run folder or the history.
2. Then rerun the write, folder, question and sub-agent tasks on neon, and the stop task with a real child.
3. Run `bash scripts/verify.sh` and name any check that also fails on main.
4. Send the slice through `/bloop`, as the acceptance line asks.

## What is built

| Piece | What it is |
|---|---|
| `lib/agent` | The layer, with run, answer, stop and ps. Python, standard library only |
| `bin/lm` | The `lm agent` door, and one line in `lm status` while runs are live |
| `lib/verbs.toml` | The registry entry. The generated surfaces were rebuilt |
| `probe/fixtures/agent-contract.py` | The model-free test, now part of `scripts/verify.sh` |
| `docs/opencode.md` | A new section, "lm agent" |

## How a run works

1. The command writes a run folder and starts a runner process that lives apart from the terminal.
2. The runner starts its own opencode server with private config, data and cache folders.
3. None of the owner's opencode plugins, MCP servers, agents or Claude skills load.
4. For a Google model, the runner copies the key from opencode's own store into the private server, in memory. It never prints it.
5. The runner follows the server's events with its own client. That client leaves a question open instead of cancelling it.
6. The terminal prints one line per finished tool call, and a `>` line for each note the model writes first.
7. At the end the runner reads the answer and runs the check.
8. It decides the exit code, writes one history row, saves the transcript, and ends the server and everything under it.
9. It then deletes the private folder, which held the run's copy of the key.

## What reading opencode's source settled

The plan left one question open: can opencode match a shell command by pattern? It can.

- Rules are checked last match first. A tool whose last rule is a blanket deny is not offered to the model at all.
- The layer starts each agent with a deny on everything, then allows the read set. The model sees six tools: read, grep, glob, shell, question and subagent.
- Each command in a pipeline is checked on its own. Read mode allows a fixed list of reading commands.
- After that list, it denies redirects, variables, absolute and parent paths, and the write flags of find and sort.
- Child sessions copy their parent session's rules. So the rules live on the two agents, not on the session.
- The two-children limit works by making each sub-agent start ask first. The runner approves while fewer than two run, and holds the rest.

## Each task and its test

All tests are in the fixture file. The mutation script broke one thing at a time and ran the matching test.

| Task | What the test checks | Broken on purpose | Red |
|---|---|---|---|
| H1, writes | A write and a `touch` both fail, and no file appears | The first rule allows everything | yes |
| H2, folders | Without `--dir` the canary token appears nowhere; with it, it is in the answer | Outside folders allowed | yes |
| H3, exit | Right sum 0, wrong sum 1, provider error 10 and empty answer 1, even with an always-pass check | Check ignored; provider error counted as an answer; empty answer allowed | yes, all three |
| H4, stop | Child, tick script and growing file before; within ten seconds after, all gone, and an older paused run survives and still answers | The layer's own process kill removed | no |
| H5, time cap | A six-second cap ends the run as a timeout, with the same proof | The cap check removed | yes |
| H6, history | Passed, failed, provider-failed and stopped runs each leave a row | Stopped runs not recorded | yes |
| H7, live lines | Through a pipe, a note line comes first, and the first step line arrives over five seconds before the end | Lines held until the run ends | yes |
| H7, no reasoning | `--think` on a model with no reasoning prints the one-line notice | The notice removed | yes |
| H8, local parent | Refused with exit 2, the message names `--check`, and nothing starts | The refusal removed | yes |
| H9, question | Exit 4, the question stays open, no tool runs meanwhile, and the answer decides the result | The question cancelled instead of held | yes |
| H10 and H11, children | Three children, at most two at once, each reading its file, the slow one capped, no grandchild, no write | Three children allowed at once | yes; removing the child time cap also went red, and so did allowing a grandchild |
| H12, key | Not built as a test; it needs a live neon run | none | not run |

The H4 break stayed green, and that is a real finding. opencode ends its own tool processes when the server's input closes. So the layer's extra kill is a second safeguard that this test does not reach. A sharper break, skipping the server shutdown entirely, was not run before the pause.

One bug was found and fixed. Two runs started in the same second could sort in the wrong order, so "the newest run" picked the wrong one. Run names now carry milliseconds.

## Known limits

- The parent is still offered opencode's skill tool. It has nothing to load, since skills are off, but opencode appends its own rule for it after the config.
- The launch folder's whole git repo counts as inside, because opencode treats the repo as one project.
- Shell commands may only use relative paths. Other folders are reached through the read tools.

## Checks that ran

| Check | Result |
|---|---|
| `python3 probe/fixtures/agent-contract.py` | 10 of 10 passed |
| The mutation script | see the table above |
| `probe/fixtures/verbs-drift.py` | 717 of 717 passed |
| `bash scripts/verify.sh` | not run, paused |
| Live neon runs | none, paused |

UNCONFIRMED: the key path, from `opencode auth export google` into the private server, has not carried a real neon call.

## Sources

| What | Where |
|---|---|
| opencode source read | github.com/anomalyco/opencode tag v2.2.5: `packages/core/src/permission.ts`, `tool.ts`, `session.ts`, `file-access.ts`, `tool/plugin/shell.ts`, `tool/plugin/subagent.ts`, `packages/cli/src/server-process.ts`, `run/noninteractive.ts` |
| Mutation script | `/private/tmp/claude-501/s/167469125275/scratchpad/harness-build/mutate.py` |
| Mutation log | `/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/9afc181f-6eca-40d1-9f3f-8ec58eb501ef/tasks/beizomfae.output` |
| Branch | `worktree-agent-a58800efeb3c4c9d7`; the sha is the commit that adds this file |
