# Is Qwen 4 worth a trial here? (15 December 2026)

Verdict: yes, for the code tier first and big second. Not pulled yet.

## Facts, with their source
- Qwen4-35B-A3B, about 3 to 4 December 2026, Apache 2.0, text and images, 1M context. (huggingface.co/Qwen/Qwen4-35B-A3B, ollama.com/library/qwen4)
- 35B plus a 20B word-lookup table ("n-gram", "engram") and a 2B draft head: 57B stored, so 4-bit is 32 GB (MLX) to 37 GB (Ollama), not 22 GB.
- Ollama tags are all 36 GB or more. Unsloth GGUF: 3-bit 28.7 to 30.9 GB, 4-bit 32 to 36.2 GB.
- vogella.com, measured on an M5 Pro with 64 GB (this machine's class), oMLX, mlx-community 4-bit, with a draft model: about 110 tok/s. Model memory 34.7 GB, or 22.6 GB with the table on SSD (`qwen4_ple_ssd_offload`), about 5% slower.
- theoyinbooke.substack.com, measured on an M5 Max 128 GB, LM Studio Q4_K_M, against Qwen3.6-35B-A3B: 98.5 against 124.2 tok/s; 136 against 1,606 median thinking tokens; median job 1.45 s against 12.15 s; app jobs 20 of 21 each; code tests 11 of 15 against 9; one coding task ran to the token cap in all 6 runs.
- Alibaba's own numbers (chart, read second-hand by betterclaw.io): DeepSWE 61.8 against 42.2 for Qwen3.8-27B; Terminal Bench 21.2 against 5.6; GPQA 86.9 against 89.2.
- The mlx-community card needs an unmerged mlx-lm pull request (#2141).
- No independent quality comparison against gemma4:26b was found.

## Others
- Gemma 5: not announced as of 8 December.
- Qwen3.8-Flash-Next: 125B plus a 51B table. Too big.
- Qwen4-Max: API only.
- Qwen3-Coder-Next 80B: 48 GB of weights. Too big beside the desktop.
- Qwen3.8-27B: already tried on 12 December and rejected.

## This Mac
- Ollama 0.40.22 (a blog says 0.40.21 is the minimum). 33 GB of memory available when idle. 98 GB of models on disk.

## Trial
1. Pull the MLX 4-bit build (32 GB); disk goes to about 130 GB, under the 150 GB target.
2. Run it with the table on SSD; measure memory and speed here.
3. Gate it: `lm probe`, `probe/textcmp`, then the three long call digests, against `qwen3.6:35b` and `gemma4:26b`. Watch for endless thinking.
4. If it wins code, it replaces qwen3.6 there. If it also matches gemma on prose and digests, one model can serve both tiers. Delete the losers the same day.

UNCONFIRMED: whether Ollama can keep the table on SSD. If not, lm needs a second engine (oMLX) for this model, and that cost counts against it.
