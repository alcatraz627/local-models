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

## Owner, 17:20: what this is for

"this local model setup is a mix backseat case of offline backup + toying with it + maybe if my claude usage is maxxed someday and I want something small but reliable done (and keep redefining or extending the work as it progresses, the hallmark of being able to trust an agent => ask it to do more)". "I'd very much like to start using opencode + local models but only if I can tolerate the bad smell they are known for". qwen3.6 was never used, so it is not the yardstick; Sonnet is. Do not run qwen3.6.

So after the 24 single-ask sessions: growing sessions. Small job, then extend it, change its direction, and point out a mistake, 4 to 6 turns. Graded on judgement, on taking the correction, on whether earlier work survives, and on smell (padding, needless code, overclaiming). The same scripts with Sonnet as the yardstick, on a few of them.

## Owner, 17:50: the real test

Full write-up, private and out of git: `probe/steady/scenarios.md` (four scenarios, six tiers of trust, the prompt pre-pass test, the gcc slice test, order). Rulings: the ultimate rubric is "I care about the model doing what I intended, not what I said" (filed in the gcc and sent to gcc-work, csync and v-auth). Sonnet under 3% of the weekly usage in all; sol freely. Time hardly matters: under 24 hours for large jobs, 30 to 45 minutes for small ones; take a freer hand.

## 18:20: plan changed, on purpose

Owner: "park the second laptop part for later, keep ddriving the tests, I am trusting you to not hallucinate or just mechanically run tests that do not matcch what we care about".

- Laptop: parked. Everything is in `~/Code/laptop-lab` (script, key, HANDOFF.md). Do not raise it.
- The fixes (stopping rules, nudge) are dropped from further runs. They were built for a model that does not finish, and plain Qwen 4 finished all 5 of its counted sessions. Score when cut: plain 4 right of 5, fixes 2 right of 5. That is too few to call the fixes harmful; the reason for stopping is that they have nothing left to fix.
- Session 11 (`1216-1810-room-latest`) was already running and still counts.
- The shuffled plan as it was is in `results/plan-first-as-shuffled.json`.
- Next: the three growing sessions, then the two asks from the owner's past, then what is left of the single jobs. Send the `then` lines in `jobs.py` GROW word for word, one per finished turn.
- My own reference for the `count` job was wrong in the same way as both runs (it counts a dataset and a download cache as models). The second reader caught it.

## Growing session 1 (grow-fix), Qwen 4 plain, about 19:30

Grade: WITH A LOOK. Strong: proved an untrue complaint wrong with three pieces of evidence, changed direction cleanly, worked out that the owner would almost never see the change. Weak: took "weeks, from 14 days up" to mean a week is 14 days (`divmod(d, 14)`), wrote tests that assert it, watched them go red then green, reported "verified and complete", and never noticed. Its replies repeat the test recap every time.

Pattern over three jobs (store totals, model count, weeks): its process is careful and its sense check on quantities is missing. Tests it writes itself prove only what it already believes. It does catch errors when something makes it look.

Fix to test after the plain runs are done: before it reports, work out one example by hand from the request, not from the code, and read the real output as the owner would. Try it first on grow-fix and the store totals, where plain is known to go wrong.

Sonnet runs the same conversations through `cloud.py`. Weekly usage before the first one: 59%.

## 21:45: running by itself

- `session.py drive` works through `results/plan.json` alone: sends the scripted messages, accepts, grades with GPT. It stops only for a question, a permission, a loop, or three broken runs. If it stops: read its output, answer with `say`, `allow` or `refuse`, then start `drive` again.
- Why: the owner's weekly Claude usage was at 63% with a pace warning (ease off from 63, done by 65, never past 67). Qwen is free; waking this session is not. Until the weekly reset (about 5 days), keep wakes few, no more Sonnet runs, and use Sol for grading.
- `room.py` restarted for 16 h. `lm-serve` still runs by hand with the disk cache (it exits after 10 h idle).
- Growing session 2 (grow-cache): WITH A LOOK, but strong. Agreed with a true complaint, fixed it and explained why its own test could not see it. Asked "do they add up? Show me", it found the rounding mismatch at once. It can check its numbers when asked and does not think to ask itself.
- Arm S (second look) comes from that: after a change, it must say what the owner was after, work out one example by hand from their words, run the real thing, compare. Runs queued: grow-fix, count, stores, grow-cache. Compare with plain on the same jobs.
- The grading question for growing sessions changed after the first three: faults are now marked EVERYDAY or RARE, and only everyday ones decide. Regrade `1216-1830-grow-fix`, `1216-1932-grow-fix-c` and `1216-1932-grow-cache` before comparing.
- Sonnet, same grow-fix conversation: got weeks right, 6,300 output tokens against 58,600, and pointed out that a time shown as `2d` cannot be typed back in.
- Still to do after the batch: commit (needs the full check), CLAUDE.md says verify.sh takes 30 s and it takes 10 min, the long session, then `scenarios.md`.

## 22:00: Sol drives, this session sleeps

Owner: "I do wanna conserve my claude usage, is it possible to have sol be able to drive this throughout and you be called up tomorrow to grade it all?"

- `probe/steady/suite` (status, watch, pause, resume, read) drives the plan outside any chat; log in `results/drive.log`. Sol answers questions and grades; permissions are refused; private asks get a fixed answer and a `grade-brief.md` for Claude.
- Do not wake for it. When the owner calls: `suite`, then read `drive.log`, the grades, and the raw records behind each surprising one (Sol is strict about rare inputs). Compare second look with plain on grow-fix, count, stores, grow-cache.
- Grade `game` and `hover` by reading the code against the `look` lines in `asks.py`; hover also needs a browser.
- Uncommitted: session.py, cloud.py, suite, README, jobs.py, .gitignore, lm-usage-contract.sh, hookbridge-contract.py. Commit after a green full check, once the batch is over.

## 17 Dec, 12:30: batch read

- All 26 finished at 06:25. `hover` right (checked in a browser), `game` wrong (no code, 16 minutes of circling). `1216-1932-grow-cache` regraded: still WITH A LOOK.
- THE SECOND LOOK WAS MOSTLY NEVER SENT. When a turn ended with a check still running, the harness marked the change as looked at. It was sent 3 times (grow-fix twice, count once), never in stores or grow-cache. grow-fix got weeks right before its first look, so that better grade is not the look's doing. No conclusion about the second look is possible from this batch. Fixed in `session.py`, with a self-test that fails without it.
- Sol is stricter than the owner's question on: `claims` (needs a download started while the delete prompt waits), `room-latest` (needs a session already holding the grant), `count` (the model said two of the three are not strictly models; the wording is the owner's), `stores` (an empty store is left out, and it said so). Claude reads claims, count and stores as right, and room-latest as right with a 156-line test for a 4-line fix.
- `serve-message`: `kill PID` is printed, but by Sol's reading of Ollama's source the app restarts its server, so it does not stop it. Not tried here.
- `grow-tool`: Claude reads WITH A LOOK, not NO. Skipped folders still count in their parents' totals; the model said so twice.
- Owner, 12:30: "Both claude and codex usage is tight so do check in with me how many of their runs do you need, and see if gemini can help instead on a quality parity basis (ideally I'd keep more runs to a minimum if at all)". No run starts without a yes.
- Gemini as grader: one blind test on `1216-1830-grow-fix`. gemini-4-neon gave the same word (NO) for the same reason (a week counted as 14 days) in 58 s. It was given the files as text and cannot run code. One case only.

## 17 Dec, 13:00: closed

- `probe/steady/suite` became `lm eval` (`lib/evals.py`, `lib/eval-screen`, `probe/fixtures/eval-contract.py`). One real round on granite4:tiny-h ran end to end and cleaned up.
- Gemini regraded the six standard jobs that are not private: it agrees with sol on four and is softer on two. Table in `probe/steady/STANDARD.md`.
- The owner tries `lm opencode` for one or two weeks, then another round of improvements. The `lm hear` test and the second laptop stay planned; the owner brings them up.
