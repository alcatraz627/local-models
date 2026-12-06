---
reader: the owner, and the agent that plans the lm harness next
---

# What existing agent tools already give toward an lm harness

opencode on a cloud model already covers most of the six asks. It is also the only tool here that can run a local model as an agent.

- gemini-cli covers the asks on cloud only, because it cannot talk to Ollama.
- On local models the agent loop is the weak part. Runs ended empty or wrong and still reported success.
- lm fleet has the one thing the agents lack, a mechanical check per item. It caught every wrong answer in its run.

Every finding below comes from a small real task run on 2026-12-06, not from a feature list. The cloud model was gemini-4-neon. The local models were the sweep tier (granite4:tiny-h) and, where sweep produced nothing, the small tier (gemma4:e4b-it-qat). No big or code tier was loaded.

## Ask by tool

Each cell gives yes, partly or no, with a short reason. "Local" means sweep unless the cell says small.

| Ask | opencode, cloud | opencode, local | gemini-cli, cloud | gemini-cli, local | lm fleet (local only) |
|---|---|---|---|---|---|
| 1. Plans before acting | partly: plan agent on request | partly: small only, generic | yes: plan mode, intent notes | no: cannot run | no |
| 2. Sub-agents, good defaults | yes: cloud parent, local child | partly: never reported back | yes: parallel generalists | no | partly: fixed fan-out |
| 3. Small tool set | partly: 21 tools | partly: misused one | partly: 8 to 15 tools | no | no: no tools |
| 4. Writes, then uses own tools | yes: reused next session | no: clobbered inputs (small) | yes: reused next session | no | no |
| 5. Asks the owner | partly: headless cancels | partly: same | partly: ask in text, resume | no | partly: review after run |
| 6. Shows its thinking | no: signature only | yes on small, none on sweep | partly: saved summaries | no | no |

Two opencode facts cut across every row.

- opencode marks every run as succeeded and exits 0, even when nothing was written. All 19 logged runs from this audit show exit code 0.
- Killing an opencode run does not stop the agent. It keeps working inside opencode's background service until the session is deleted.

## 1. The model plans before acting

Neither agent plans on its own in its default mode, but both plan well when asked.

opencode on cloud:

- The default agent went straight to reading and writing on a two-file task. Both numbers were right (28 and 11).
- The plan agent read the file and wrote a four-step plan ending in a verify step.
- Continuing that session with the build agent carried out the plan, including the verify step.
- opencode 2.2.5 has no todo tool.

gemini-cli on cloud:

- Even in auto_edit mode it called its update_topic tool before acting. Each call states a title, a summary and an intent.
- In plan mode it read the files and saved a plan with verification commands under its own temp folder. It did not touch the data.
- Its docs say a headless plan-mode run approves its own exit from plan mode and then switches to yolo. This run did not exit, so that path was not exercised.

Local models in opencode's plan agent:

- Sweep returned nothing.
- Small returned a plan without reading the file first, then asked for approval.

## 2. Sub-agents with good defaults

opencode can already run a cloud parent that hands work to a local child. That is the closest thing on this Mac to the harness the owner described.

opencode on cloud:

- It dispatched two general sub-agents in parallel. Each counted correctly and the parent reported both.
- Children inherit the parent's model unless an agent file names another.
- The general sub-agent cannot ask the owner or start sub-agents of its own. The explore sub-agent is read-only.
- A project agent file naming the sweep model was picked up at once.
- The cloud parent handed a sum to that local child. The child ran awk and returned 28. The parent checked the file itself and agreed.

opencode with a local parent:

- Sweep called the counting agent twice, one after the other. It then said both were still running and never gave the numbers.
- Small's first sub-agent call failed on a missing argument. It fell back to running wc itself.

gemini-cli on cloud:

- It dispatched two generalist sub-agents in parallel and reported 5 and 11.
- Its defaults are 30 turns, 10 minutes and no sub-agent recursion.
- Child transcripts are saved to disk. The live JSON stream shows only that each child succeeded.
- A custom gemini sub-agent can name only a Gemini model.

lm fleet is not a sub-agent system. It fans one fixed prompt across files. Its defaults are two workers (four at most), a per-item timeout and a model lease. Each worker saves its result before returning.

## 3. A small tool set covering most cases

All three give either too many tools or none, and the local models misuse the extras.

| Tool | What the model gets | What happened |
|---|---|---|
| opencode | 21 tools: 13 core and 8 housekeeping | Sweep sent Python to the JavaScript-only execute tool and stopped |
| gemini-cli, yolo | 15 tools | Used read, write, shell and sub-agents correctly |
| gemini-cli, default headless | 8 tools | Write and shell tools are removed when nobody can approve |
| lm fleet | No tools | One intent prompt with the file as context, text back |

Two more opencode details matter for a planner.

- Tools can be narrowed per agent with permission rules, as the built-in agents show.
- The skill tool also reads the gcc's skills folder. The small model quoted a gcc skill description while reasoning.

## 4. Models write, then use, their own tools

Both cloud agents did this end to end. No local model did.

On cloud:

- opencode wrote a column-sum script, made it executable, and ran it on two files (28 and 26).
- It then added a note about the script to the folder's AGENTS.md.
- A fresh cloud session, asked a plain question, found the note and ran the script.
- gemini-cli did the same with a column-minimum script and a GEMINI.md note. A fresh session ran that script too.

On local models:

- A fresh sweep session ignored the note and used awk. The answer was still right.
- Asked to write a column-maximum script, sweep returned nothing.
- Small wrote a script that printed the letter c.
- Small then overwrote both input files with test data of its own and ran for more than three minutes.
- After its client was killed, the session kept going in opencode's background service. It rewrote the input files again until the session was deleted.

## 5. Optionally asks the owner for input or approval

Neither agent can ask live in a headless run. Both can take an answer on a resumed session.

- opencode's question tool was called and then cancelled. The cancel message told the model to assume and continue, and it did.
- An opencode read that needs approval was rejected in the same way.
- gemini-cli has no ask tool in headless mode. The model asked in plain text and ended its turn.
- Resuming that gemini session with the answer worked. It wrote the chosen word to the file.
- opencode's continue flag gives the same resume path.
- The interactive screens of both tools do prompt for approval. That was not tested here.

lm fleet asks nothing during a run. Its sample, verdict and audit commands record a person's review afterwards. The audit of the small-tier run showed all three items unreviewed.

## 6. A clearer view of the model's thinking

The small local model gives the clearest view. The cloud model gives almost none.

- With the cloud model, opencode's thinking flag showed nothing. Its events carry only an encrypted thought signature and a reasoning token count.
- gemini-cli's live stream has no thoughts. It does save a short summary of each thought, a subject and a description, to its session files.
- gemini-cli's update_topic notes are visible as they happen.
- With the thinking flag, opencode printed the small model's full reasoning. It showed exactly why its sub-agent call went wrong.
- The sweep model produced no reasoning tokens.
- lm fleet records text, token counts and timing per item, and no reasoning.

## What the mechanical check showed

A judge script caught every wrong local answer that the default gate would have passed.

The run asked each local model for the sum of a column in three files. The judge recomputed each sum.

| Model | Answers | Real sums | Judge result |
|---|---|---|---|
| sweep | 25, 22, 140 | 28, 26, 243 | 0 of 3 pass |
| small | 28, 26, and 243 with working shown | 28, 26, 243 | 2 of 3 pass |

The default envelope gate would have passed all six answers. Small's third answer was right, but the judge keeps digits only, so the shown working failed it. A judge is part of the contract and has to state the answer format it accepts.

## What the shared proposal says local models are for

The proposal frames local models as free but weak. Inside a proper harness with a tight task, a mechanical check and a retry, they can run essentially without end.

- Judgment, final claims and secrets must never go to them.
- The looped-harness jobs are the backlog for the next phase of the lm suite.

The runs above agree. Local models failed silently whenever nothing checked them, and the one run with a judge caught every wrong answer.

## Sources

- opencode 2.2.5: `opencode run --help`, `opencode debug agents`, `opencode debug config`, `opencode session export <id>`. Sessions in the scratch project: ses_db528aa8fffe10xSRGl5QGF6Ae (cloud task), ses_db5283706ffeZnV7libx8DPztx and ses_db527e878ffeS68iLmKcz8Kp0f (sweep empty, then the execute failure), ses_db52435c4ffe5lKSMvMK4Ohw3g (parallel sub-agents), ses_db523837cffeSDAyklbCHV9xWO with child ses_db523467affenvb45QGNfPHDDb (cloud parent, local child). The runaway small session was ses_db5206b59ffecyqHXU6y8GdY9m, deleted to stop it.
- opencode run log: /Users/alcatraz627/Code/local-models/logs/opencode-history.jsonl (19 runs from the scratch folder, all rc 0).
- opencode launcher: /Users/alcatraz627/Code/local-models/bin/lm, the opencode case. Setup notes: /Users/alcatraz627/Code/local-models/docs/opencode.md
- opencode reads the skills folder: the string `.claude/skills/` in /opt/homebrew/bin/opencode, and the small model's reasoning quoting the gcc subagent skill.
- gemini-cli 0.66: `gemini --help`. Docs under /opt/homebrew/Cellar/gemini-cli/0.66.0/libexec/lib/node_modules/@google/gemini-cli/bundle/docs, notably core/subagents.md, cli/plan-mode.md (non-interactive section), core/local-model-routing.md and tools/todos.md.
- gemini-cli sessions and thought summaries: /Users/alcatraz627/.gemini/tmp/harness-audit/chats/ (the reuse run is session-2026-12-06T10-32-78f1e001.jsonl). The saved plan: /Users/alcatraz627/.gemini/tmp/harness-audit/8ed13563-b4a2-47f6-accb-02d4ed48ba13/plans/add-doubled-column-to-data.md
- gemini-cli against Ollama: GOOGLE_GEMINI_BASE_URL set to the local server returned ModelNotFoundError 404. Its local-model routing uses Gemma only as a routing classifier.
- lm fleet: /Users/alcatraz627/Code/local-models/lib/fleet. Run records: /private/tmp/claude-501/s/167469125275/scratchpad/harness-audit/fleet-sweep and fleet-small, with judge-sum.sh in the same folder. A cloud model name fails with "could not load gemini-4-neon".
- Scratch task files: /private/tmp/claude-501/s/167469125275/scratchpad/harness-audit/ (data files, notes.txt, tools/, .opencode/agents/counter.md, AGENTS.md, GEMINI.md).
- Proposal prop-20261204-143220-37: `bash /Users/alcatraz627/.claude/scripts/propose.sh show prop-20261204-143220-37`
