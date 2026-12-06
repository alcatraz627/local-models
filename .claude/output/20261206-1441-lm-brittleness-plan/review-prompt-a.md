You are reviewing a change to `lm`, a command-line toolkit for local and cloud models, in the repository you are running in. The diff is given as context. Read the surrounding code in the repository wherever the diff is not enough.

What the change claims to do:
1. `lm opencode -m X` works with opencode 2, which takes a model only after `run` or `mini`; for the full screen it starts a private server with the model set inline; `-m` with other subcommands is refused.
2. `lm gemini` gains `--effort low|medium|high` and `--system TEXT|FILE`, sent over the Gemini API directly because gemini-cli cannot take them; modes that need gemini-cli refuse them.
3. `lm gemini` stops reporting a timeout as "backend unavailable" (it used to match words like "auth" anywhere in the stream, including the model's tool output), and a failed one-shot, digest or research call is retried once on the next listed model, recorded as `fell_back_from`.
4. A new `lm gpt` runs OpenAI models through `codex exec`, read-only (sandbox read-only and approval_policy never), with `-m`, `--effort` (checked against Codex's model cache), `--system` (as developer_instructions), `--file`, piped context, `--json`, history, and `models --discover`.
5. `lm models` shows the Gemini and GPT lanes from `config.sh`.

List only real defects: wrong results, crashes, data loss, security holes (especially anything that could let `lm gpt` write or run outside the read-only sandbox, or leak a key), broken callers, and tests that would pass on broken code. For each: file:line, the defect in one sentence, a concrete failing input, and severity (high, medium, low). No style notes and no praise. If there are none, say "no findings".
