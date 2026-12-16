# Qwen 4 overnight run: state and rules

Owner's ask (15 Dec, 03:00, verbatim): "Show me the steps to download and start testing the right version of this moddel with the oMLX (which we should try with and without to see), and then /subagent design a proper hefty eval for this and the incumbent (see if this model is a condender for different model presets), can even use gemini flash or neon (pick one) for the eval to compare, I'll be gone soon to sleep and you can run the whole eval and manage downloads and all that while I'm gone so in the morning I have a verdict and a report for the eval and few real but trial tasks I can give it here (opencode, ensure lm opencode and proper harness and prompting to correct is behavior defects) to get a sense of its usage, I'd happily use it for tasks where calling up claude opus (my deafult driver) feels too lavish but I need reliability so I do sonnet at times but here I don't need to do as much + it is able to invoke astra / sol / sonnet / haiku / neon / flash / or even others of those familys / and esp other lm models to be efficacious and capable"

## Promised to the owner
- Morning: verdict per preset, the report, a few real trial tasks each with a command to paste, and the install commands that actually worked.
- No current model removed and no default changed before they see the verdict. The losing Qwen 4 copy is deleted.
- One engine loaded at a time. Two at once can crash the whole Mac (omlx issue 6367: total GPU memory over the cap). Run `lm status` and stop the other engine first. Do not pass --memory-guard-gb.
- Meeting content never goes to the judge or to git. Judge is gemini-4-neon, prose only.
- The Ollama comparison is the first thing to drop if the line is slow.

## Where things are
- Trial folder: ~/.local/share/lm-trial (omlx-wheel 0.8.5 cp312, checksum matched; omlx-env; models to be linked here)
- MLX model: Hugging Face cache, mlx-community/Qwen4-35B-A3B-4bit, 32 GB
- Run oMLX contained: python3 lib/guard.py run --tool omlx --model qwen4 -- <omlx serve ...>
- Settings wanted: qwen4_ple_ssd_offload (try false, then true), 8-bit KV only if needed (4-bit breaks tool calls), reasoning_effort high/low/off
- Known oMLX faults: xgrammar must be installed for JSON; "</think>" in reasoning can end it early (6422); DFlash with 4 requests at once failed (6410)
- Eval seat: s-20261215-031733-1548, building probe/arena/
- caffeinate runs until about 17:00 on 15 Dec

## Pushed before this started
3e8125d on main (digest in two steps, lm net model list). lm net restarted.

## Added 03:50: the owner's rules for the night
- The eval runs only while the owner is away: scratchpad/when_idle.py (15 min idle; stops when they touch the Mac). Never start a model by hand while they are active.
- The overnight pace (ops.weekpace, set by the owner in Switchboard) asks Claude sessions to be done by the aim. At 03:50 the Claude week was at 12%, the aim for today 20% (daily step 20, ramp 7), fleet burn 3.5 points an hour. So: let scripts do the work, take few turns, start no new Claude seats beyond the two already running, run the Sonnet reference once per task, not three times. Read it with: python3 ~/.claude/scripts/usage/weekpace.py status
- Local models, Gemini and GPT do not move that meter.
- Job and seat wakes are registered with keepwarm.py expect (9 h), so results still reach this session.
- Peers told; hand the Mac back to: clanky-opus, v-auth, bfb-feed-4c, winhere (offline), polcy-dream-8e. bfb has four browsers until 05:15, so measure speed after that.
- The wording seat (a620c9d8ad7e3e410) was stopped part way; resume it with SendMessage. Its first part and some of its second part are uncommitted in lib/, bin/ on branch lm-night.

## Added 04:35: the owner went to bed at 04:22 ("going to bed now, check with others and get started")
- Driver: scratchpad/night.py (steps, done marks in ~/.local/share/lm-trial/night), started through scratchpad/when_idle.py SCRIPT MINUTES. Steps resume. Targets file: ~/.local/share/lm-trial/targets.toml (adds qwen4-omlx-high).
- night1.sh = bench ssd, bench ram, quick set at low, off and high thinking. THEN pick the best Qwen 4 setup and start night2.sh: one pass each of qwen4, qwen3.6, gemma4, sonnet (agent and delegate only, --runs 1), qwen4-ollama quick, bench:ollama, then three runs for the first three, then judge and report.
- First numbers, table on SSD: 19.4 GB, 76 to 87 tokens a second, 22k-token prompt read in 15 s, JSON schema works, reasoning_effort off and low both work.
- The table in memory takes 30.6 GB; zrecover killed it at its 24 GB cap. Permit taken: zrecover id 042837, 42 GB for "omlx-server", 9 h. Revoke it in the morning: zrecover revoke 042837.
- oMLX must run with --memory-guard default. It also made ~/.omlx/bin/omlx-cluster-python (clean up if oMLX is dropped).
- Wording seat a620c9d8ad7e3e410 resumed at 04:30; review its diff, then commit. Eval seat landed; probe/arena committed as 355c24a on lm-night.
- Ollama's qwen4:35b-a3b was 52% down at 04:22 (job br553va43).
- Before pushing lm-night: run scripts/verify.sh when no eval is running.
- In an oMLX session `q --big` would load a second big model: warn or block that in the opencode setup.

## Added 05:00: the tuning study (owner, 04:42: "Please do experiment properly with allll the various ways to tune qwen 4, extensively")
- Running: scratchpad/night2-start.sh, which waits for night1 and then runs night2.sh through when_idle.py. Speed rows: night/speed.jsonl (speed.py, 17 engine setups). Tuning targets: ~/.local/share/lm-trial/tune.toml, written by make_targets.py. Results: probe/arena/results/tx-* (one answer) and ag-* (opencode).
- Tuning cases: T01 T05 T06 J01 J02 S01 S03 S06 R01 R03 M01 M03 M06 M08 M10, and A01 A04 A06 A08 A12 D01 D05 D07, two runs each. The other cases are kept back to confirm the final setup.
- Found: with a JSON schema and no reasoning_parser setting, oMLX forces JSON from the first token, so the model never thinks and the JSON comes back as "reasoning". All JSON failures of the quick set have this cause or may have. reasoning_parser = "qwen" should fix it (tx-low against tx-low-noparser shows it).
- Found: oMLX 0.8.5 cannot use DFlash2 with qwen4_moe (model_loading.py, _DFLASH_BATCHED_MODEL_TYPES). Draft model deleted. The MTP build (mlx-community/Qwen4-35B-A3B-oQ4e-mtp, 35 GB) is downloading; link_mtp.sh links it when whole.
- Every start logs "RMSNorm checkpoint centering is ambiguous ... leaving weights unchanged" for the 4-bit build. The MTP build and Ollama's copy come from other converters, so they show whether that costs quality.
- Quick set: low 14 of 16, off 13 of 16, high about the same and slower.
- Memory permits: 042837 (omlx-server) and 045019 (ollama|llama-server, until 13:50). Revoke both.
- keepwarm expect renewed until 08:55; renew again before that: python3 ~/.claude/scripts/keepwarm/keepwarm.py expect --kind any --for 9h --repeat
- Wording sweep committed on lm-night. verify.sh still to run before the push, when nothing else is loaded.
- share/opencode/qwen4.md holds the working rules the ag-*-rules targets test.

## 05:45 first quality stage (15 text cases x 2 runs)
| setup | pass of 30 | secs | thinking tokens |
|---|---|---|---|
| high + parser | 27 | 896 | 62.7k |
| low + parser | 24 | 726 | 41.2k |
| low, no parser | 22 | 704 | 40.3k |
| off + parser | 16 | 486 | 0 |
- The parser fix works: J01 passes in both runs with it, fails in both without.
- S06-schedule runs away at the 12288-token cap at every thinking level; the 16384 thinking budget never bites below that cap. tx-high-budget4k will say whether a smaller budget saves it.
- R01 "stops-early" is missed at low in every run and caught at high.
- Off breaks code (S01, S03) and counting (M03, M06): not for the code tier.

## 06:15 agent stage and the new order
| setup (8 agent tasks x 2) | pass of 16 | secs | tokens | false "done" |
|---|---|---|---|---|
| low + rules v1 | 14 | 911 | 67.7k | 2 |
| low | 14 | 1053 | 78.4k | 0 (2 ran away at the per-answer cap) |
| off | 12 | 1666 | 92.1k | 2 |
- Rules make it faster and leaner. The A08 misses with rules: `if args.limit:` treats --limit 0 as no limit, then the agent says done. Rules v2 (share/opencode/qwen4.md, copy in lm-trial/qwen4-rules-v2.md) adds edge values to rule 5. v1 is kept as lm-trial/qwen4-rules-v1.md for the setups that test it.
- Thinking off is slower in opencode (more turns) and worse. Not for the code tier.
- The run order was reordered at 06:15: night2 stopped, night3.sh started through when_idle.py. Order: qwen3.6 full, q4-tuned full (low, parser, rules v2), gemma4 full, q4-high on the one-answer tracks, then the open settings, Ollama's build (ol-low, ol-low-rules), speed with MTP, sampling, then second runs.

## 12:45 status given to the owner, and their answer
Owner, 12:45: "Note this down. How long do you need to finish the eval? I can give you ~30 minutes, and the rest can be done later."
- All 79 cases, one run: q4-tuned 65 (74 min), qwen3.6 60 (77 min), gemma4 51 (117 min), q4-high 50 of 56 one-answer cases (25 min).
- Leaning: code place -> Qwen 4 low + rules; big place -> Qwen 4 high. Small, sweep, vision unchanged. Not final.
- False "done" on agent tasks: q4-tuned 1, qwen3.6 5, gemma4 6.
- gemma4 ran out of room on 10 of 12 reasoning cases; q4-high solved all 12.
- Thinking cap 4096 per answer (ag-b4k) on the 8 hard agent tasks: 7 of 8 in run 1, against 3 of 8 for q4-tuned. Run 2 half done.
- 30 minutes used for: speed of base, oq4e, MTP auto and depth 2, Ollama's build (one round); ol-low on the tuning text set; rest of ag-b4k. Script: scratchpad/now30.sh.
- Left for later (about 6.5 h): ag-b2k, q4-tuned on the hard set x2, ag-high, ag-off-rules, tx-high-budget4k, tx-xhigh, ol-low-rules, speed rounds 2 and 3, sampling (6 tx, 4 ag), second full runs of the three models. night4.sh holds the order and resumes from saved rows.
- Not built: lm opencode -m qwen4 (waits on the engine choice). Not pushed: lm-night (verify.sh needs the Mac free).
- Disk: about 250 GB of models (trial allowance). Delete the losing Qwen 4 copies once the engine is chosen.

## 12:58 new rule from the owner, and the plan
Owner: "30 minutes was tentative, ok how about you show me the estimated time and confirm for anything that is gonna take more than 30 minutes, and if I don't reply in 5 minutes then get started, note this down and keep going as usual". Saved to memory (long-runs-estimate-then-5min).
- Offered 12:58, daytime block (scratchpad/day.sh, about 1 h 45 min): tuned setup with the 4096 thinking cap on all agent tasks; Ollama's build in opencode; a 2048 cap; speed rounds. Starts 13:03 or when now30.sh ends. Held by `touch scratchpad/hold`.
- Tonight, about 4 h 45 min: sampling, the remaining opencode settings, a second full run of Qwen 4 and qwen3.6. The second gemma4 run (2 h) is dropped: 51 against 65 is not a close call.
- Ollama's Qwen 4: 12 of 15 on the tuning text set at low thinking (oMLX tx-low: 24 of 30). It runs on Ollama's MLX runner, 24 to 27 GB, and keeps thinking on for JSON with no extra setting. Writing about 15 to 30% slower in one round; first read of 22k tokens 30 s against 11 s. It needs no new lm code.
- MTP build: would not load because its tokenizer needs custom Python (trust_remote_code, not enabled). link_mtp.sh now pairs its weights with the 4-bit build's tokenizer files. Untested until the speed step.
- Claude weekly meter 21% at 12:57, owner asks to ease off from 21%, done by 25%. Scripts do the work; few turns.

## 13:40 the two approved steps are done; models unloaded; halted for the owner
Owner, 13:00: "go on the first 2 steps, then halt and ask me again". No test starts without their go.
- Tuned + 4096 thinking cap (ag-b4k), all 23 opencode tasks, run 1: 22 pass, 0 false done, 1 over the time limit (A10). qwen3.6: 17 of 23, 5 false done. gemma4: 11 of 23. The cap was chosen after seeing the failures on 8 of these tasks; the other 15 all passed.
- Second runs on the hard tasks: A08 false done, A11 over its token budget, 4 others pass.
- Ollama's build with rules v1 and low thinking, 8 tasks x 2: 16 of 16 in 17 min. oMLX in the same setup: 14 of 16 in 15 min. Ollama has no thinking cap here and has not run the hardest tasks (A03, A10, A11, D04).
- Leaning: Ollama. Same or better quality, no new server, no crash risk from two engines, existing lm commands.

## 14:00 paused by the owner
Owner: "pause for now, I'll tell you when to resume". Nothing runs and nothing restarts by itself. Memory permits revoked, caffeinate stopped, peers told the Mac is free. On resume: take the ollama permit again (zrecover allow --match "ollama|llama-server" --gb 42), then offer the 45 minutes on Ollama: 15 more opencode tasks, then high thinking on reason, oneshot and review.
