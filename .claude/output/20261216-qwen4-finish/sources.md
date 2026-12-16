# What the research says about agents that check too much

Read by a Sonnet seat on 16 Dec 2026. Papers are preprints unless noted. [S] marks a number that came from a model's summary of a long page, not from text it quoted, so check it before relying on it.

| Source | What it tested | Result | Limit for us |
|---|---|---|---|
| [Steer, Don't Solve](https://arxiv.org/abs/2606.21811) | Qwen3 4B and 8B critics watching larger coding agents, every 5 or 10 steps | Trained: +5.6 to +16.0 points on SWE-bench Verified; GLM-4.7-Flash 30B-A3B went 21.6 to 37.6. Untrained 4B: -3.6 to +8.2 | Trained on critiques written by Opus. The untrained 8B kept to the format 43% of the time and invented commands in 19% [S] |
| [LivePlan](https://arxiv.org/abs/2608.06701) | Rules that spot 7 steps in one phase, then advice from a large model | Rules alone +1.7 to +5.8 on SWE-bench Pro; with a large advisor +5 to +15 | The large gains need a much stronger advisor |
| [Process-centric monitoring](https://arxiv.org/abs/2512.02393) | "You may be stuck in {phase}" after about 5 steps with no edit [S] | Devstral 10.9 to 17.8% on runs picked because they failed [S] | Picked failures flatter the gain |
| [Budget Tracker](https://arxiv.org/abs/2511.17006) | Budget used and left, shown every turn | Gemini 3 Flash on SWE-bench Verified: 36.8 to 55.4 with 50 calls, 63.0 to 70.0 with 70 [S] | Hosted models only |
| [PAUSE](https://arxiv.org/abs/2610.29870) | Stops the first edit and has a planner write one plan | +14.8 to +16.8 [S in part] | GPT-5.6 as planner, and it never fires if the agent never edits |
| [Same Model, Different Harness](https://arxiv.org/abs/2608.26218) | Qwen3.6 35B-A3B, 4-bit, on llama.cpp: shorter tool output, loop rules, safer commands | 43 to 72 of 169 solved with a 20k context | No gain with a 262k context, and the loop rules were not tested alone |
| [Wait... what was I doing?](https://arxiv.org/abs/2611.38421) | Three ways to compact one real session, 35 runs each, Qwen3.8 27B | Kept its direction: 24 of 35 when the agent's own words were kept, 13 of 35 with a model-written summary | One session, no solve rate. Restating the task was not tested |
| [TokenEconomizer](https://arxiv.org/abs/2610.22732) | Loop rules plus a judge, to cut cost | 18 to 31% cheaper, about the same solve rate [S] | Fires on errors and repeats, so it would miss quiet over-thinking |
| [NoWait](https://arxiv.org/abs/2506.08343) (EMNLP Findings 2025) | Blocks words such as "Wait" and "Hmm" while thinking | 27 to 51% shorter thinking; on one math set accuracy went 68 to 67 | Search summary only, paper not opened. Maths, not coding |
| [Qwen4 35B-A3B on 9 real bugs](https://agihunt.info/p/1a242d055673ef884ef3ccefc2f) | One developer's private test, second-hand report | 17 fixes, none judged wrong; 10 of 27 tries gave no fix; 88% of tokens were thinking; first edit at step 44 | Small and second-hand, but the same fault we saw. No cure was tested |

Thinking caps on Ollama: the stock build has none that we found. There is an [open proposal](https://github.com/ollama/ollama/issues/17561) and a [pull request](https://github.com/ollama/ollama/pull/17566); whether it has been merged was not checked. llama.cpp has `--reasoning-budget` with a closing message.

opencode 2.5.1, the installed version, contains `compaction`, `context` and `model.request` session hooks. That was read from the program's text. None has been tried.
