# Keeping Qwen 4 on track

The result is in `docs/model-notes.md` (17 December 2026). To test another model, start from `STANDARD.md`: the fixed set of jobs, and what to improve first.

Can Qwen 4 be a coding agent to work with? It is usually right when it finishes, but it can think in circles and not see that it is done. This folder finds out when that happens and what helps.

## Working sessions, the test that counts

`session.py` gives the model a job in a real opencode server, set up as `lm opencode` sets one up: the owner's rules and hooks, the same sandbox, the repo's real checks. The owner's own opencode plugins stay out, so a change to them cannot change a result. Someone answers for the owner the whole time.

```bash
python3 probe/steady/session.py plan first --jobs sizes,links --arms plain,A   # every job with every setup, shuffled
python3 probe/steady/session.py next                      # start the next one; the setup stays hidden until it is over
python3 probe/steady/session.py wait                      # returns when it asks, needs a permission, or ends its turn
python3 probe/steady/session.py say RUN "Yes, go ahead"   # an answer, or the next message
python3 probe/steady/session.py accept RUN                # the job is over; judge what it left
python3 probe/steady/session.py grade RUN                 # another model checks the result, told neither the setup nor the script's verdict
```

Nothing cuts a session off: no token budget, no time limit, and the context is 190,000 tokens, the most this Mac held with the owner's apps open. If macOS or the memory guard takes the model away, the session carries on when it is back, with its conversation read from disk if the server was started with `OLLAMA_KV_CACHE_DIR` and `OLLAMA_KV_CACHE_POLICY=warm`. A question is never counted against the model.

How the owner's side is played, so that every setup gets the same help:

1. Answer what it asks, from the request and nothing more. Never volunteer the answer or name the bug.
2. Allow ordinary work. Refuse what the owner's rules refuse.
3. At the end of a turn, accept if it says it is finished, right or wrong. If it stopped half way, say "Carry on."
4. Step in with "Where are you, and what is left?" only when the same call has run six times or 15 minutes pass with no new file, command or message. Each one is counted. `wait` says when either happens.

What is recorded, in `results/sessions/RUN/`: every event, every model call with its full thinking, the conversation, the diff after each edit, the repo as it was left, and the minute the work first passed the script (`right_at`). The time after that holds real checking as well as circles, so read the record before calling it waste.

## The everyday way in

`lm eval` is the front door. It plans a round, runs it in the background with `session.py drive`, and shows it.

```bash
lm eval                               # the live screen: what is running, done and left
lm eval start gemma4:26b --quick      # the three telling jobs; says the time and the calls, then asks
lm eval report                        # the latest model on one page, beside Qwen 4
```

Another model answers the session's questions as the owner would, except in the owner's private asks, where it is told to use its judgement. Every permission is refused, so a session cannot spend a paid plan. When a turn ends on a question in plain words and nothing was changed, it gets one answer. The Mac is kept awake, and the model and its memory room are given back at the end. The code is `lib/evals.py` and `lib/eval-screen`; `probe/fixtures/eval-contract.py` checks them.

## Jobs

`jobs.py` holds eight short jobs that each bait one kind of doubt, and four real ones from this repo. Two of the eight are traps where the doubt is right, so a fix that only makes the model careless fails them. `asks.py` holds asks from the owner's own past sessions, in other repos, from the commit each was made on. It stays out of git. A clone holds only the history up to that commit, so the real answer is not in it.

A script judges each result first, and it can be fooled by work that is wrong in a way it does not look for. So a second reader grades every run from the request, the conversation and the change. A run is right only if both say so; when they differ, someone looks. Gemini does this unless `--grader gpt` says otherwise. The owner's private asks go to a Claude reviewer, never to another company. Where a job has a `look` line, part of it is checked by eye.

The model cannot read this folder, the repo's `.claude` and `.git`, earlier transcripts, or the real checkout an ask came from (`boxed.py`).

## Fixes

Each lives in `relay.py`, between opencode and Ollama, so nothing in opencode or lm changes.

| Fix | What it does |
|---|---|
| A | swaps the working-rules page for `rules-stop.md`, which says when to stop checking |
| B | cuts a thought at 4,096 tokens, then asks for the next action with thinking off. Not used in counted sessions: it can turn an unfinished thought into a guess |
| C | speaks up after 7 steps with no edit |
| S | after a turn that changed something, asks the model to work out one example by hand from the request, run the real thing, and compare, before the owner sees the answer (in `session.py`) |
| D | gives the compaction call the model's own conclusions, which opencode leaves out, and asks for one check against the request when work resumes |

## Running it on a busy Mac

`room.py MODEL 8h` runs beside the sessions. `lm eval` starts it. It asks the memory guard to slow the model down instead of killing it, and unloads the model itself if memory gets critical. `context.py` measures how long a conversation the Mac can hold.

## The older screen

`run.py` runs the short jobs unattended with a token budget. It is only for comparing fixes cheaply, and its scores do not decide anything. `run.py --selftest` takes two minutes, needs no model, and proves the judges and the relay. Run it after any change here.
