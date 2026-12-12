# Plan: qwen3.8:27b for the big seat, and one speculative decoding measurement

## Today

- The big seat is `gemma4:26b` (`config.sh`, `BIG_MODEL`). Its saved results: 11 of 14 on `probe/textcmp`
  (`probe/textcmp/results/big.json`) and `probe/runs/gemma4_26b-20260911-203937.md`.
- Speculative decoding has never been measured here. `docs/LEDGER.md` records a claim of +74% on the MLX path,
  and an earlier finding that draft-model decoding is slower on llama.cpp.
- 99 GB of models on disk, 47 GB of memory free, Ollama 0.40.22.

## Models

Ollama lists `qwen3.8:27b` and `qwen3.8:27b-mtp-q4_K_M`, 18 GB each. MTP is the model's own draft head, and the
model is dense, the case where drafting should pay. Disk goes to about 135 GB, inside the 150 GB target.

## Step 1: pull and look

Pull both. `ollama show` each. Read the server log to see which runner loads each and whether it reports drafting.
If the MTP tag shows no drafting at all, the measurement's answer is "not available on this build"; record that.

## Step 2: big seat

- `python3 probe/textcmp/run.py qwen3.8:27b` (14 exact-answer questions).
- `lm probe qwen3.8:27b` (9 judgment items). Read every answer beside the incumbent's and mark it.
- Read each failed answer before counting it, since the scorer has failed correct answers on format before.

Rule (the owner's, `docs/model-refresh-guide.md`): it wins only if it passes every case `gemma4:26b` passes and
some that it does not. A win is reported, and the default is not changed. Anything else, including a tie, is a
loss. Limit: neither check measures long prose or long context, which is what the big seat is for.

## Step 3: decoding speed

`measure.py` beside this file: three prompts (code, prose, a list), three timed runs each after a warm-up,
temperature 0, 8k context, one model loaded at a time. It reads Ollama's own `eval_count / eval_duration`.

The claim holds if the MTP tag's median tokens per second is at least 1.2 times the plain tag's on the same
runner. It is reported per prompt, since drafting gains depend on how predictable the text is.

## Step 4: record and prune

- A row in `docs/model-notes.md` and the log table of `docs/model-refresh-guide.md`.
- Update the two rows in `docs/STATE.md` and the item in `docs/LEDGER.md`.
- `ollama rm` the MTP tag always (it was pulled for the measurement). `ollama rm qwen3.8:27b` if it loses.

## Not in scope

No default changes, no environment changes to the Ollama server, no other models, no Claude sub-agents.
