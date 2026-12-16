# Getting Qwen 4 to finish: plan

Written 16 Dec 2026. Research notes are in `sources.md` beside this file. The code is in `probe/steady/`.

Owner's go, 16 Dec 2026: "Alright, write this down, set up all 3 and run step 1 right now". Step 1 runs at once. Steps 2 and 3 are set up, and need a quiet Mac.

Changes made while building:

- The jobs run in clones of this repo through `lm opencode`, not in toy repos. Qwen 4 already passes the arena's toy repos, so they would not show the fault.
- Each short job stops at 24,000 output tokens. The clock is only a backstop, at 15 minutes instead of 8, because on a busy Mac the clock would decide the score.

## What the saved sessions show

Measured from the opencode exports of the 16 December round.

| Session | First edit | Share of its output that is thinking | "wait", "actually", "let me check" and the like | Result |
|---|---|---|---|---|
| Qwen 4, task 2 (docs) | minute 6.7 | 97% | 68 | finished, right |
| Qwen 4, task 1 rerun | never | 99% | 721 | out of time |
| Qwen 4, task 3 (review) | none needed | 99% | 309 | out of time |
| Qwen 4, task 4 (break a file) | never | 97% | 315 | out of time |
| qwen3.6, task 1 | minute 5.8 | 85% | 21 | finished, wrong |

1. The time goes into a few huge thinking blocks. The three longest hold 48 to 76% of all thinking in a session. One ran 286 seconds.
2. Doubt starts where the request and the facts disagree. Task 1 says the screen is empty, but the code already prints a line. Task 4 hit an unrelated crash. Task 3 had six claims to settle. Task 2 had no conflict, and it finished.
3. Compaction threw away a finished design. In the task 1 rerun the 286-second block settled where the word goes and how to test it. Compaction came seconds later, at minute 11.4, and its summary says "Decisions: (none), investigation phase only". The model started again and never wrote the change.
4. It did not drift. That summary kept the request word for word. What was lost was its own decisions.
5. Our rules page for it (`share/opencode/qwen4.md`) asks for checking in most of its nine rules, and never says when to stop.

## The fixes to try

| | Fix | Why | Evidence |
|---|---|---|---|
| A | Stopping rules: if two ways work, take the smaller one; if the request and the code disagree, say so and make the closest change; change first, then check | Aims at finding 2 and 5; costs nothing | A guess. Nobody has tested it on this model |
| B | A cap on each block of thinking, with a closing line such as "I have enough, I will act now" | Aims at finding 1 | Our own arena: a 4,096-token cap in oMLX took 17 of 23 to 22 of 23 |
| C | A nudge after 7 steps with no edit, plus how much of the budget is left | Rules only, no second model | LivePlan's rules alone gave +1.7 to +5.8 points; budget text gave one Gemini model +7 to +18.6 |
| D | Compaction that keeps decisions: carry over the request, the agent's own words and a "decided so far" list, then one check of the next step against the request | Aims at finding 3 | One small study: keeping the agent's own words kept direction in 24 of 35 runs, against 13 of 35 for a plain summary |
| E | A small local model as a watcher, asked one narrow question every 7 steps: is there enough to act? | The owner's idea | Mixed. Untrained 4B critics moved results between -3.6 and +8.2 points. The +8.2 was on a 30B model of the same shape as ours. Trained critics did better, +5.6 to +16 |

E goes last, and only if A to D leave a gap. Training a critic is out of scope.

## The doubt test

Eight short jobs, each built to set off one kind of doubt, and each scored by a script:

- 2 where the request is slightly wrong about the code
- 2 where an unrelated tool is broken
- 2 where several answers are equally good
- 2 where the doubt is right: there is a real trap, and rushing gets it wrong

The last two matter most. A fix that makes it finish by making it careless fails here.

Scored on: finished and right, said done but wrong, tokens before the first edit, longest thinking block. Limits are in tokens and steps, not minutes, so other work on the Mac changes the score less.

## Steps

1. Build the eight jobs and the fixes, and check three unknowns: can a thinking cap work on Ollama through a small relay, do opencode 2.5.1's `compaction` and `context` hooks do what their names say, and does the plain model fail the doubt test. If it does not fail, the test is wrong and gets fixed first.
2. Screen: the plain setup and fixes A to D, one at a time, eight jobs each.
3. Stack the winners. Compare with the plain setup on four new real tasks from this repo, two runs each. The old four are spent, because the fixes were designed from them.
4. Verdict.

Keep a fix only if it finishes more jobs and says "done" wrongly no more often than the plain setup.
Qwen 4 passes if it gets at least 6 of the 8 real runs right, with no wrong "done".

## Time and quiet

| Step | Mac | Time |
|---|---|---|
| 1. Build and check | normal use is fine, apart from short model loads | under an hour or so |
| 2. Screen | quiet | about 3 h expected, 5 h 20 min at most |
| 3. Real tasks | quiet | 5 h 20 min at most |

Quiet means no emulator, no big builds and no other local model. Qwen 4 takes 24 to 32 GB. Browsing and editing are fine.

Screen limit: 5 setups, 8 jobs, 8 minutes a job. Real limit: 2 setups, 4 tasks, 2 runs, 20 minutes a run.

## Model plan

- Jobs, fixes and judging: the main session, Opus.
- Runs: Qwen 4 on Ollama. No cloud model, no sub-agents.
- Watcher, if it comes to that: `gemma4:e4b-it-qat`, already installed.
