---
reader: the owner, and the agent that runs the next model trial
---

# Qwen 4 speed and overthinking, and a tier refresh

What to change about Qwen 4, whether each model tier still holds, and the next trial. This is web research plus our own December records. No local model ran for it, so no default has changed.

## Answers

| Question | Answer |
|---|---|
| How to speed up Qwen 4 | Update Ollama first. No new model needed. |
| How to make it less paranoid | Cap its thinking per answer. Ollama cannot do that yet. |
| Is the NVIDIA build better | No, and it cannot run on a Mac. |
| Is something better out | Perhaps: Muse Glimmer 1.5. Test it before spending more time on Qwen 4. |

## Making Qwen 4 faster

| Option | Expected gain | Call |
|---|---|---|
| Update Ollama, 0.40.22 to 0.40.25 | 8 to 15% | do first |
| Ollama's build with the DFlash2 draft model | 12 to 40% | wait for a bug fix |
| oMLX, a different engine | unclear on this Mac | only for the thinking cap |
| MTPLX 3.0, another engine | large, by its author's account | not now |

**Update Ollama.** The gain is the maintainers' own measurement on a faster Mac, using the draft-model build. Long prompts also read about 5% faster. The code model gains too in its NVFP4 build, 6 to 13%.

**The DFlash2 build.** A draft model guesses ahead and Qwen checks the guesses. It helps short chats most. In a coding session it has a bug: past about 2,048 tokens, a tool call with a true or false argument makes it read the whole prompt again. That cost one user about 25 seconds at 24,000 tokens.

**oMLX.** It ran at 76 to 87 tokens a second here in December and held 19.4 GB. Two engines with a large model each can crash the Mac, so it is a swap and not an addition.

**MTPLX.** Its author reports 203 tokens a second on a faster Mac. Nobody else's figures were found, and it means another 36 to 38 GB download.

## Making it less paranoid

Our December coding tasks point at one fix, a limit of 4,096 thinking tokens per answer:

| Setup | Passed |
|---|---|
| All 23 tasks, with the limit, oMLX | 22 |
| All 23 tasks, no limit, Ollama as `lm opencode` runs it | 21, with 2 false "done" |
| The 8 hardest, with the limit | 7 |
| The 8 hardest, no limit | 3 |

The limit was chosen after failures on those 8 tasks, so they flatter it.

| Option | Call |
|---|---|
| Limit thinking per answer | best lead |
| Swift-Qwen4, a retrained version | second |
| Lower the thinking level | done, it is already on low |
| Raise `presence_penalty` | only for a session that loops |

**The limit.** Ollama has an open request for it, still active on 21 December. oMLX has it today.

**Swift-Qwen4.** Its makers claim about half the thinking and better coding scores, measured at the highest thinking level. At low, which we use, it lost 2 points on their science test. No independent check was found.

**`presence_penalty`.** Qwen suggests it against endless repetition, and warns of mixed languages and slightly worse answers.

Neither of the first two fixes its other fault, trusting a wrong quantity (it made a week 14 days long). An outside review catches that.

## The NVIDIA build

It is Qwen 4 made smaller, not retrained. It supports only NVIDIA Blackwell cards on Linux. Its scores match the full model within about 2 points on six tests.

NVFP4, its number format, is what this Mac already uses: `ollama show qwen4:35b-a3b` says `quantization nvfp4`.

## Muse Glimmer 1.5

Meta's 30B model, Apache 2.0, 19 GB in Ollama 0.40.25. Its card compares both models at their highest thinking level:

| | Glimmer 1.5 | Qwen 4 |
|---|---|---|
| DeepSWE v1.1, coding | 74.1 | 63.0 |
| Terminal-Bench 4.1 | 34.9 | 21.2 |
| Output tokens a task | 66,200 | 205,100 |
| Attacks that got through (lower is better) | 1.3% | 6.5% |

**The catch is speed.** It uses all 30B parameters for each token, where Qwen 4 uses about 3B. This Mac's memory moves 307 GB a second, so a 19 GB model tops out near 16 tokens a second before drafting. With a third of the tokens, a task might take about as long as on Qwen 4. That is arithmetic, not a measurement.

## Tiers

| Seat | Now | Call |
|---|---|---|
| code | `qwen3.6:35b-a3b-mtp-q4_K_M` | keep, test Glimmer |
| big | `gemma4:26b` | keep, test Glimmer |
| small | `gemma4-e4b-warm` | keep |
| sweep | `granite4:tiny-h` | keep |
| vision | Qwen3-VL-8B 4-bit | keep |
| speech | Qwen3-ASR 0.6B | keep, test Cohere Transcribe 2 |
| option | `qwen4:35b-a3b`, 35 GB | keep until the trial |
| Gemini | hydrogen, neon, 3.8-flash | keep |
| GPT | sol 6.2, astra 6.3, terra 6.1, luna 6 | keep |

**Code and big.** The code model reported 5 false "done" in 23 December tasks. `gemma4:26b` came last in that arena, 51 of 79. One Glimmer download tests both seats. After that, try the code model's own NVFP4 build, for speed only.

**Small and vision.** The searches turned up no Gemma 5 and no Qwen4-VL.

**Speech.** Cohere Transcribe 2 is Apache 2.0 and has Mac builds. Its small version is 0.56 GB. Reported English error is 4.39%, or 5.22% for the small one. The test needs the owner's recordings first.

**GPT and Gemini.** `lm gpt models --discover` offers nothing newer. The Gemini list was read from `config.sh` and not checked with Google.

**Left out.** Mistral 5 Nano (95B) and DeepSeek V4.1 Flash do not fit. Glimmer beats Inkling 2 Mini on every coding row of Meta's table. MiniCPM5-15B has few Mac results so far.

## The next round

It needs a quiet Mac. Disk is at 132 GB and would peak near 151 GB.

| Step | Time | Stop when |
|---|---|---|
| 1. Update Ollama, run `scripts/verify.sh`, compare speed | about 30 min | verify fails; go back to 0.40.22 |
| 2. Pull `muse-glimmer-1.5:30b-nvfp4`, run `lm probe` and `probe/textcmp` | about 30 min, plus 19 GB | it fails, or runs under 15 tokens a second |
| 3. `lm eval start muse-glimmer-1.5:30b-nvfp4 --quick` | about 2 h, maybe more | it fails all three jobs |
| 4. The other five jobs | about 3 h, maybe more | |
| 5. Keep Glimmer or Qwen 4, delete the other | minutes | |

Model calls, steps 3 and 4 together:

| Who | Calls |
|---|---|
| Gemini | 6 grades, plus any questions the model asks |
| Claude | 2 grades, the owner's private jobs |
| Codex | none |

If Glimmer loses, the thinking limit and Swift-Qwen4 are next, on `stores`, `game` and `grow-fix`.

## Sources

Read on 22 December 2026. Glimmer, Swift, MTPLX and Cohere figures are their makers' own. Some of Meta's rows cite Artificial Analysis.

- Ollama: [releases](https://github.com/ollama/ollama/releases), [speed work](https://github.com/ollama/ollama/pull/20340), [DFlash2 timings](https://github.com/ollama/ollama/issues/20425), [DFlash2 bug](https://github.com/ollama/ollama/issues/20517), [thinking limit](https://github.com/ollama/ollama/pull/17566)
- Qwen 4: [Qwen's card](https://huggingface.co/Qwen/Qwen4-35B-A3B), [NVIDIA's build](https://huggingface.co/nvidia/Qwen4-35B-A3B-NVFP4), [Swift-Qwen4](https://huggingface.co/ukisai/Swift-Qwen4-35B-A3B-GGUF), [an outside thinking test](https://nerdleveltech.com/qwen4-overthinking-local-agent-budget)
- Engines: [MTPLX](https://github.com/youssofal/MTPLX), [December roundup](https://llmcheck.net/blog/state-of-open-source-local-llms-december-2026/)
- Others: [Muse Glimmer 1.5](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-NVFP4), [Cohere Transcribe 2](https://hol.org/blog/cohere-transcribe-2)
- Ours: `docs/model-notes.md`, `probe/steady/STANDARD.md`, `.claude/output/20261215-0300-qwen4-check/run-notes.md`
