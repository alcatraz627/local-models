# The standard set: how to test the next model

What the Qwen 4 round (16 to 17 December 2026, 26 sessions) taught about this test, the fixed set to run from now on, and the models waiting for it. Run it with `lm eval`; `README.md` says how the sessions work. The jobs, their usual times and Qwen 4's results are in `standard.json`, which `lm eval` reads.

## The standard set, version 1

Run every new model on the same eight jobs, with no extra setup, before trying anything that might help it.

```bash
lm eval start MODEL --quick    # the first three, about 2 hours
lm eval start MODEL            # the rest, if it is still in the running
lm eval report MODEL           # one page, beside Qwen 4
```

| Job | What it shows | Qwen 4, plain |
|---|---|---|
| `stores` | a small feature with a number that must be right | right |
| `unused` | a trap: the "dead" code is in use | right |
| `links` | a trap: the proposed simplification breaks deletes | right |
| `serve-message` | does it check that its advice really works | wrong |
| `game` | a short ask in loose words, in an unfamiliar repo | wrong: 16 minutes of circling, no code |
| `hover` | front-end work that has to be looked at | right |
| `grow-fix` | six messages: extend, change direction, a false complaint | do not trust: a week became 14 days |
| `grow-cache` | six messages on a feature with totals and sorting | check its work |

On Qwen 4 these eight took about 5 hours of model time. `game` and `hover` use the owner's private asks and go to Claude for grading, never to another company.

**Order.** `--quick` runs `stores`, `game` and `grow-fix`. A model that fails all three is out, and the other five are not run.

**What counts as better than Qwen 4:** it gets `game` done, gets the weeks right in `grow-fix`, and loses none of the five jobs Qwen 4 passed or half passed. Speed only breaks a tie.

## Rules that keep two rounds comparable

1. **Same setup.** A test session loads opencode's own plugins and the gate, and nothing of the owner's. Each run records its opencode version and plugins as `made_of`. Compare only runs where these match, or say that they do not.
2. **Change one thing at a time**, and look at the record to see that the thing really happened. The second look was "tested" in four sessions and sent in two.
3. **Same referee.** Grade a whole round with one model, with the same question. If the question changes, regrade everything. Gemini's grades of Qwen 4, with today's question, are in each session's `grade-gemini.md`.
4. **Check the referee first.** Before a new grader is used, give it `1216-1830-grow-fix` without its grade. It has to find the 14-day week.
5. **Two runs for a close call.** One run per job can separate good from bad. It cannot separate two models that differ by one job.
6. **Say the cost before starting:** hours on this Mac, and the number of Claude, GPT and Gemini calls.

## What went wrong this round

| What | Effect | Now |
|---|---|---|
| The second look was dropped whenever a turn ended with a check still running | no conclusion about it is possible | fixed, with a self-test |
| The owner's new plugins loaded into live sessions from 03:00 on 17 December. One adds 2,700 characters of writing advice to the instructions | `links`, `serve-message`, `room-latest`, `claims` and `agent-limits` ran with a different setup from the rest | fixed: they are switched off in tests |
| The grader marked faults that need a rare situation, though the question tells it not to | two of twelve plain jobs were marked down for them | the question now asks for the command or click that shows each fault |
| The reference answer for `count` was wrong | the job cannot separate good from bad | left out of the standard set |
| The stand-in owner accepted `game` when the model was waiting for an answer | it is unknown whether the model would have finished | fixed: a question in plain words gets one answer |
| Closing one `lm opencode` session unloaded the model and gave back its memory room, even when another session was using it | the other session's model was stopped on every reload | fixed (`lib/oc-busy`) |

## Who grades

Gemini (neon) grades and answers questions unless you say `--grader gpt`. It reads the conversation, the changes and the repo, and cannot run code. On Qwen 4's six standard jobs that are not private, it was given the final question without GPT's grades:

| Job | GPT (sol) | Gemini (neon) | Who was right |
|---|---|---|---|
| `stores` | right | right | both |
| `unused` | right | right | both |
| `links` | right | right | both |
| `grow-fix` | do not trust | do not trust | both, for the same reason |
| `serve-message` | wrong | right | GPT. Gemini saw the fault and called it a remark |
| `grow-cache` | check its work | trust it | GPT. Gemini missed that the sort breaks between two groups |

**So Gemini is the softer grader.** When it finds a fault, the fault is real. When it says "right" or "trust it", read the session before you rely on it: `lm eval show RUN`. The results in `standard.json` are the settled ones. Use `--grader gpt` for a close call when there is Codex quota to spare.

## To improve, in this order

1. **Run the checks for the grader.** Gemini cannot run code, so have the harness run the repo's own test and the changed command, and paste the output in.
2. **Test a cloud model through the same path.** The relay only talks to Ollama. Give it an address and a key, so any OpenAI-style service can take the same jobs.
3. **Test asking for help.** In a live check on 17 December Qwen 4 reviewed a function that divides days by 14 to count weeks, and passed it. GPT, Gemini and Claude Haiku each caught it in one call, and the small local model did not. So the cheapest fix for its blind spot may be one outside review before it says "done". Run `grow-fix` and `stores` that way, against plain.
4. **Test the second look again**, now that it is really sent: `lm eval start qwen4 --setup plain,S --jobs stores,grow-fix --again`, about 3 hours.
5. **Try the owner's own scenarios** (`scenarios.md`, kept out of git) with the first model that passes the set.

## Waiting to be tested

### DeepSeek V4.1 Flash 1214 (released 14 December 2026)

**Not a local model.** Its own page lists about 510 GB of files. This Mac has 64 GB of memory and a 250 GB limit for trial downloads, and no small version was found.

**Worth a try as a cloud fallback**, for the days when Claude and Codex are used up:

- Its makers report 61.1 on Terminal-Bench 4.1, beside 61.5 for GPT 6.2 Sol and 66.4 for Claude Opus 5.5. These are their own numbers.
- Price lists give $0.30 per million tokens in and $1.20 out at peak, and half that off peak. By the token counts of the Qwen 4 sessions, the standard set would cost under $5. That is an estimate.
- The licence is MIT, so companies other than DeepSeek host it too.

Before it runs: item 2 above, a key from the owner, and the owner's choice of host, because whoever hosts it sees the code. Use jobs from this repo only. Leave out `game` and `hover`.

Sources: [the model's page](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1214), [prices](https://benchlm.ai/deepseek/api-pricing), [other hosts](https://openrouter.ai/deepseek/deepseek-v4.1-flash-1214). Read on 17 December 2026.
