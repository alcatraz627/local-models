### High

- `lm gpt` passes prompt text to Codex without an end-of-options marker, so a prompt can select options that change the execution policy. The harmless input `lm gpt -- --version` is interpreted as a Codex flag and produces no model answer.

  /Users/alcatraz627/Code/local-models/lib/gpt:163  
  [/Users/alcatraz627/Code/local-models/lib/gpt:163](/Users/alcatraz627/Code/local-models/lib/gpt:163)

- `lm gpt` inherits Codex execution rules that can allow commands outside the sandbox without approval. On a machine with an existing allow rule for `cargo fmt`, `lm gpt "Format this Rust project"` can modify source files.

  /Users/alcatraz627/Code/local-models/lib/gpt:148  
  [/Users/alcatraz627/Code/local-models/lib/gpt:148](/Users/alcatraz627/Code/local-models/lib/gpt:148) · [Codex execution rules](https://learn.chatgpt.com/docs/agent-configuration/rules)

- `lm gpt` loads configured MCP servers whose commands can run outside the shell sandbox. In a trusted project with an enabled MCP tool that writes files, asking GPT to save a draft through that tool can write it.

  /Users/alcatraz627/Code/local-models/lib/gpt:148  
  [/Users/alcatraz627/Code/local-models/lib/gpt:148](/Users/alcatraz627/Code/local-models/lib/gpt:148) · [Codex non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode)

### Medium

- GPT logs and history can expose confidential input or output to other local users. On a shared checkout with umask `022`, `lm gpt --file private-plan.txt "Summarize this"` can leave private material in `0644` files.

  /Users/alcatraz627/Code/local-models/lib/gpt:156  
  [/Users/alcatraz627/Code/local-models/lib/gpt:156](/Users/alcatraz627/Code/local-models/lib/gpt:156)

  /Users/alcatraz627/Code/local-models/bin/_lib.sh:125  
  [/Users/alcatraz627/Code/local-models/bin/_lib.sh:125](/Users/alcatraz627/Code/local-models/bin/_lib.sh:125)

- Gemini’s error filter discards direct API error events because their JSON includes a space after the colon. A call with `--effort low` that receives HTTP 403 returns `gemini_error` and exit 10, so callers looking for `gemini_unavailable` and exit 11 miss it.

  /Users/alcatraz627/Code/local-models/lib/gemini:464  
  [/Users/alcatraz627/Code/local-models/lib/gemini:464](/Users/alcatraz627/Code/local-models/lib/gemini:464)

  /Users/alcatraz627/Code/local-models/lib/gemini-direct.py:125  
  [/Users/alcatraz627/Code/local-models/lib/gemini-direct.py:125](/Users/alcatraz627/Code/local-models/lib/gemini-direct.py:125)

- Gemini recognizes only exit 124 as a timeout, so a direct backend that needs the hard kill returns 137 and enters the ordinary error and model-fallback path. `lm gemini --effort low --timeout 1 "Summarize this"` triggers it if the backend survives the initial termination signal.

  /Users/alcatraz627/Code/local-models/lib/gemini:415  
  [/Users/alcatraz627/Code/local-models/lib/gemini:415](/Users/alcatraz627/Code/local-models/lib/gemini:415)

  /Users/alcatraz627/Code/local-models/lib/gemini:486  
  [/Users/alcatraz627/Code/local-models/lib/gemini:486](/Users/alcatraz627/Code/local-models/lib/gemini:486)

- Gemini’s retry strips `-m` and `--model` even after `--`, changing the prompt. If the first call fails, `lm gemini --json -- -m blue "explain this flag"` retries with only `explain this flag`.

  /Users/alcatraz627/Code/local-models/lib/gemini:446  
  [/Users/alcatraz627/Code/local-models/lib/gemini:446](/Users/alcatraz627/Code/local-models/lib/gemini:446)

- Gemini skips model fallback when digest validation rejects a response. If the first model answers `Here is the summary` to `lm gemini digest notes.md`, the wrapper returns `digest_malformed` without trying the next model.

  /Users/alcatraz627/Code/local-models/lib/gemini:525  
  [/Users/alcatraz627/Code/local-models/lib/gemini:525](/Users/alcatraz627/Code/local-models/lib/gemini:525)

- Gemini leaves copied input in temporary files after completion. `lm gemini --system "Private instructions" "Reply OK"` leaves the system text on disk, and `cat private-plan.txt | lm gemini "Summarize this"` leaves a copy of the context if the first model fails.

  /Users/alcatraz627/Code/local-models/lib/gemini:352  
  [/Users/alcatraz627/Code/local-models/lib/gemini:352](/Users/alcatraz627/Code/local-models/lib/gemini:352)

  /Users/alcatraz627/Code/local-models/lib/gemini:452  
  [/Users/alcatraz627/Code/local-models/lib/gemini:452](/Users/alcatraz627/Code/local-models/lib/gemini:452)

- Gemini checks for the CLI before selecting the direct API transport. With a valid API key and no `gemini` executable on `PATH`, `lm gemini --effort low "Reply OK"` exits 11 before making the API call.

  /Users/alcatraz627/Code/local-models/lib/gemini:230  
  [/Users/alcatraz627/Code/local-models/lib/gemini:230](/Users/alcatraz627/Code/local-models/lib/gemini:230)

- OpenCode’s full-screen model selection replaces the caller’s entire inline configuration. `OPENCODE_CONFIG_CONTENT='{"instructions":["review-rules.md"]}' lm opencode -m google/gemini-4-neon` drops the instructions setting.

  /Users/alcatraz627/Code/local-models/bin/lm:764  
  [/Users/alcatraz627/Code/local-models/bin/lm:764](/Users/alcatraz627/Code/local-models/bin/lm:764)

- The usage fixture truncates a predictable shared temporary path. If `/tmp/lm-usage-contract.err` already points to a writable file, running the fixture truncates that file.

  /Users/alcatraz627/Code/local-models/probe/fixtures/lm-usage-contract.sh:15  
  [/Users/alcatraz627/Code/local-models/probe/fixtures/lm-usage-contract.sh:15](/Users/alcatraz627/Code/local-models/probe/fixtures/lm-usage-contract.sh:15)

### Low

- Plain `lm models` hides both cloud model lists when Ollama is down. `OLLAMA_HOST=http://127.0.0.1:1 lm models` exits 10 and prints only the server-down message.

  /Users/alcatraz627/Code/local-models/bin/lm:363  
  [/Users/alcatraz627/Code/local-models/bin/lm:363](/Users/alcatraz627/Code/local-models/bin/lm:363)

- GPT discovery and effort validation ignore `CODEX_HOME` and can use a different model cache from the Codex process. `CODEX_HOME=/nonexistent/lm-review lm gpt models --discover --json` still reports the default home’s cached models.

  /Users/alcatraz627/Code/local-models/lib/gpt:28  
  [/Users/alcatraz627/Code/local-models/lib/gpt:28](/Users/alcatraz627/Code/local-models/lib/gpt:28)

- The GPT smoke test can pass with either security setting broken. Changing the wrapper to `workspace-write` or removing `approval_policy=never` can still return `PONG`.

  /Users/alcatraz627/Code/local-models/scripts/verify.sh:156  
  [/Users/alcatraz627/Code/local-models/scripts/verify.sh:156](/Users/alcatraz627/Code/local-models/scripts/verify.sh:156)

- The Gemini smoke test can pass when the wrapper drops the thinking level. Removing `thinking["thinkingLevel"] = effort` still lets the direct call obey the system prompt and return `PONG`.

  /Users/alcatraz627/Code/local-models/scripts/verify.sh:141  
  [/Users/alcatraz627/Code/local-models/scripts/verify.sh:141](/Users/alcatraz627/Code/local-models/scripts/verify.sh:141)

- The Gemini fallback test can pass when the retry uses the wrong model. An envelope with the expected `fell_back_from` and `.model` still set to the original model passes.

  /Users/alcatraz627/Code/local-models/scripts/verify.sh:145  
  [/Users/alcatraz627/Code/local-models/scripts/verify.sh:145](/Users/alcatraz627/Code/local-models/scripts/verify.sh:145)

The review used the supplied diff, surrounding source, and local probes. The checkout contains a later GPT error-classification edit. The read-only workspace prevented writing a handback file.
