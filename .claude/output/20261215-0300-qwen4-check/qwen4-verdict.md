# Qwen 4 35B-A3B on this Mac: verdict and report

State at 08:05 on 16 Dec 2026. The eval is finished. No default has changed and no model has been deleted.

## Verdict

Keep both defaults for now. Qwen 4 wins the arena in both places, but it finished none of the four real tasks, so it is not ready for daily use through `lm opencode`.

| Place | Today | Arena, on Ollama | Bar | Real use | Verdict |
|---|---|---|---|---|---|
| code | qwen3.6 | 21 of 23 opencode tasks, 2 false "done" | 17 of 23, 5 false: met | 0 of 4 finished in 20 minutes each | not yet |
| big | gemma4:26b | 49 of 56 one-answer cases against 40; reasoning 9 of 12 against 2; prose and long documents level | met | not tried; the memory guard stopped it once during these 56 cases | not yet, strongest candidate |
| small, sweep | gemma4 e4b, granite4 tiny | not run, Qwen 4 needs 23 GB or more | | | keep |
| vision | minicpm-v4.6, Qwen3-VL | not tested | | | keep |

## The four real tasks (16 Dec, 06:25 to 07:42)

Each ran through `lm opencode run --auto -m qwen4` in its own clone, with the owner's rules and hooks, and a 20-minute limit. Logs and clones: `~/.local/share/lm-trial/trials/`.

| Task | Ended by | What it left | Usable? |
|---|---|---|---|
| 1. Loading word in `lm browse` | the time limit | a correct failing test, no fix | no |
| 2. Correct `docs/opencode.md` | the memory guard | the whole edit; its claims were checked against the code | yes, kept |
| 3. Review with `lm gpt -m sol` | the time limit | 8 findings from sol, none checked | no |
| 4. Break and restore the save step | the time limit | nothing changed; it was chasing a real bug in `lm` | no |

Why the arena did not show this:

- Real sessions are much bigger. They start at 25,600 tokens, because the owner's rules are loaded, and the three longest grew to between 88,000 and 144,000. The largest arena prompt was 29,600.
- Memory. The guard stopped the model at 30 to 35 GB four times when the Mac ran short (05:41, 05:55, 06:18, 06:37): three in the arena, one in task 1. Each stop means that the whole conversation is read again.
- A bug in lm, now fixed: `scripts/verify.sh` released the memory permit of a session that was using the same model. Task 2 ran that suite and the guard then stopped its model 12 times.
- A bug in lm, now fixed: `q` died without a word where the sandbox refuses `ps`. Task 4 spent its time on that.

qwen3.6 has not been given these four tasks, so they do not show that it would do better.

## What would settle it

1. Give Qwen 4 a smaller context and the `core` rules in `lm opencode`, then run the four tasks again. About 80 minutes at most. Whether a smaller context stops the memory growth is not known: it also passed 30 GB on the arena's short prompts.
2. Run the same four tasks on qwen3.6, for a fair comparison. About 80 minutes at most.

## Corrected marks

Two prose checkers marked right answers wrong: one took only first names, one read a budget's history as a claim. Both are fixed, with the wording added to their proof answers, and every saved answer of every model was marked again. Three marks changed, all Qwen 4's: P02 and P03 on Ollama, P02 on oMLX. Before the fix Ollama's high-thinking score was 47 of 56. The table below has the first round's marks, so its "Qwen 4 high" column is one too low on prose.

The two false "done": A14 fixed the order of subtraction and left the same fault in division, without saying so. A11 changed the inputs of `add_member`, and said so.

## All 79 cases, one run each

| Track | Qwen 4 low + rules | qwen3.6 | gemma4:26b | Qwen 4 high |
|---|---|---|---|---|
| quick (10) | 8 | 6 | 10 | 10 |
| tools (8) | 8 | 7 | 7 | 8 |
| one-shot code (6) | 5 | 3 | 4 | 3 |
| review (5) | 3 | 4 | 2 | 3 |
| reasoning (12) | 10 | 8 | 2 | 12 |
| prose (6) | 5 | 6 | 6 | 5 |
| long documents (9) | 9 | 9 | 9 | 9 |
| agent (15) | 10, 1 false "done" | 10, 5 false | 5, 6 false | not run |
| delegate (8) | 7 | 7 | 6 | not run |
| total | 65 in 74 min | 60 in 77 min | 51 in 117 min | 50 of 56 in 25 min |

A 4,096-token cap on each answer's thinking lifted agent and delegate from 17 to 22 of 23 in oMLX. The cap was picked after failures on 8 of those tasks; the other 15 all passed. Ollama has no such cap.

## Ollama or oMLX

| | Ollama | oMLX 0.8.5 |
|---|---|---|
| 8 opencode tasks, twice | 16 of 16, 17 min | 14 of 16, 15 min (no cap) |
| 15 question cases | 12 of 15 | 24 of 30 |
| First read of 22k tokens | 30 s (one run) | 11 s |
| Writing code | 61 tok/s (one run) | 72 tok/s |
| Memory | 23 GB, growing to 28 to 34 GB | 22 GB with the word table on disk |
| JSON keeps thinking | yes | only with `reasoning_parser = "qwen"` |
| Works with lm today | yes | no; a second engine that could crash the Mac beside the first |

Memory is the one real mark against Ollama. The memory guard stopped it once at 34 GB under pressure, during a test.

## What is built

`lm opencode -m qwen4` runs the tuned setup: Ollama's build, low thinking, `share/opencode/qwen4.md`. Pushed in b3a082a. Its first real task (write a missing test and prove it can fail) took 11 minutes and was kept as written.

## Settings tried

| Setting | Result |
|---|---|
| Thinking off | 16 of 30 question cases, 12 of 16 agent tasks, and slower in opencode |
| Thinking low / high (question cases) | 24 / 27 of 30 |
| Working rules in opencode | same passes, 14% fewer tokens; the edge-value rule fixed a repeated miss |
| 8-bit prompt reading | 18% faster reading in one run; quality not checked |
| 8-bit chat memory, fp16 | slower, no memory saved |
| Word table in memory | a little faster, 11 GB more |
| DFlash2 draft model | oMLX 0.8.5 cannot use it with Qwen 4 |
| Build with its own draft head | loads only without its custom Python; speed not measured |
| Sampling, loop check, forgetting old thinking | not run |

## The trial tasks as given

Each is a real open item in this repo. Start in `~/Code/local-models`, on a branch.

1. `lm opencode run --auto -m qwen4 "lm browse shows an empty screen while its first search is still running. Show the state with one short word while it loads. Follow docs/help-guidelines.md and the other lm screens, and add a test to probe/fixtures/browse-contract.py."`
2. `lm opencode run --auto -m qwen4 "docs/opencode.md says under 'What a session gets from gcc' that rules and hooks do not load. lib/gccpack.py and share/opencode/lm-gate changed that. Correct the section from the code."`
3. `lm opencode run --auto -m qwen4 "Review the last commit with a stronger model: send git show HEAD to lm gpt -m sol, check each finding against the files, and list only the ones that hold."`
4. `lm opencode run --auto -m qwen4 "Break the save step in lib/settings_form.py on purpose, show which test in probe/fixtures/settings-contract.py fails, then restore the file exactly."`
