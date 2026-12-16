# Qwen 4 working-session eval: where it stands

Updated 16 Dec 2026, 15:45. For whoever picks this up, the same agent after a compaction included.

## The owner's orders, 16 Dec 2026, word for word

- 12:50: "Alright, write this down, set up all 3 and run step 1 right now"
- About 15:05, after the call: "Allow qwen to be answered by you please, this is stupid to cancel the task, we don't wanna tune the behavior towards never asking for clarificastion"
- "checks are broken: sigh, like I said, a real run"
- "I AM NOT DEPLOYING IT IN A PIPELINE I AM SEEKING FOR IT TO BE A CODING AGENT I CAN WORK WITH. How far can we and should we allow the context to go for this machine? And how do we add continuity support? [...] I don't see a reason to make it context restricted on principle, or not giving it a proper compaction mechanism even if we have to build and tune that"
- "you WILL MAKE DO AND FIND A WAY TO GET THIS EVAL DONE PROPERLY ON A BUSY MAC and another agent will check your work so you're not lyign to me"

So: never ask for a quiet Mac again. No hard stop, no token budget, no artificial context limit. Asking a question is never marked down. An independent agent checks the raw evidence. The dictation key, voice clips and restart reminders are snoozed until the owner brings them up. Do not raise them.

## What is true now (16:00)

- `probe/steady/` holds everything. NOTHING IS COMMITTED YET: `probe/steady/`, `share/opencode/ipc-bin/ps`, `scripts/verify.sh`, `probe/fixtures/rc-contract.py`, and this folder. `.claude/output/actions-budget.json` and the deleted `glow` are not ours: leave them out.
- `session.py` is the new way to run: a real opencode server with the owner's rules and hooks, which pauses on questions, permissions and finished turns, and I reply as the owner would. `start JOB --arm ARM`, then `wait RUN` in the background wakes me; `say`, `allow`, `refuse`, `accept`, `show`. First run is the plumbing proof.
- `run.py` with `relay.py`, `jobs.py`, `selftest.py` is the older screen: short jobs with a token budget. Self-test passes. Only for comparing fixes cheaply. Pilot scores: `results/pilot/rows.jsonl`.

### Context, measured with the owner's apps open

| Tokens | Memory | Reading | Writing | Next turn | Codes found |
|---|---|---|---|---|---|
| 66,805 | 25 GB | 352/s | 38/s | 0.5 s | 2 of 2 |
| 133,217 | 27 GB | 498/s | 35/s | 1.0 s | 2 of 2 |
| 190,485 | 30 GB | 342/s | 27/s | 0.4 s | 3 of 3 |
| toward 256,000 | | | | | stopped by room.py: swap went from 0.6 to 10.5 GB |

So sessions use 190,000. Qwen 4's own limit is 1,048,576 tokens; 262,144 was Ollama's default. Memory is the wall.

### Running helpers

- `room.py qwen4:35b-a3b 8h`: marks Qwen slow-only in zrecover and stops it itself at critical pressure or 8 GB of swap growth. Without it, zrecover's `pressure_first` rule kills Ollama first, 20 s into a mild warning. Restart it when its 8 h end (about 23:55).
- `bin/lm-serve` started by hand with `OLLAMA_KV_CACHE_DIR=~/.local/share/lm-trial/kv OLLAMA_KV_CACHE_DISK_SIZE=40GB OLLAMA_KV_CACHE_POLICY=warm LM_IDLE_EXIT_SECS=36000`. Policy "balanced" (the default) wrote nothing to disk; "warm" is being tried. To test: grow a conversation, stop the runner, ask again, and see whether it reads everything again. At the end: stop this server, delete the kv folder, revoke grant 151037.

### The sandbox, fixed in the product

`lm opencode` sessions could not run `ps`, which broke the download, network and rc checks. A raw `ps` would have let a model read other programs' environments, API tokens included (proved with a planted value), so `share/opencode/ipc-bin/ps` is a safe one that never shows an environment. The gate plugin already puts that folder first on PATH. `verify.sh` now prints `skip` for the guard contract inside the guard. rc-contract's own PATH now finds the safe ps. Still to check inside a live session: which python3 it finds (one pilot found 3.9, which lacks tomllib), and the remaining failures of the recorded run in `verify-output.txt`. Docs to update: `docs/guard.md`.

## Pilot findings worth keeping

- Plain Qwen 4 finished 1 of 7 short jobs. In three of the six failures the work was already right or the proof already found. In two it ran `git stash` on its own finished edits while chasing an unrelated failure.
- Fix A (stopping rules) turned the trap job from 23,800 tokens and no answer into 6,230 tokens and a right one. Fix C also got it right, at 15,400. B and D hit bugs of mine, since fixed, and have not been rerun.
- Still to add to A: never stash or undo your own work to check an unrelated failure; and ask when only the owner can decide.

## Next, in order (16:25)

Done since 16:00: the runner is proven on practice sessions (question, permission path, background wake, early accept refused, killed model came back); an independent review (`review-harness.md`) was answered; the sandbox's own failures are down from 11 to 0; GPT grades repo jobs blind, a Claude reviewer grades the private ones.

1. Counted sessions: `session.py plan first --jobs claims,break-save,count,stores,links,unused,serve-message,agent-limits,room-latest,doc-tables,hover,game --arms plain,A+C`, then `next`, `wait`, reply as the owner, `accept`, `grade`, until the plan is done. About 10 minutes each.
2. Never look at a live run's setup or verdict. The rules for playing the owner are in `probe/steady/README.md`.
3. Watch the disk cache: does it keep to 40 GB, and does it write much while the model stays loaded? Then decide whether `bin/lm-serve` gets it.
4. Fix D (compaction) on one long session. It was repaired after the review and has not met a real compaction since.
5. Reviewer again on the results, then the verdict in `docs/model-notes.md` and `docs/opencode.md`. Tell the owner plainly what failed.
6. At the end: stop the hand-started server and `room.py`, revoke grant 151037, delete `~/.local/share/lm-trial/kv` and `/private/tmp/lm-steady`.
