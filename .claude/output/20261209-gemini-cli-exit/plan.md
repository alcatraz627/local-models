# lm gemini without gemini-cli

Owner, 2026-12-09: "migrate away from gemini-cli and ensure all works fine without it".

## Where the CLI is used today

Only `lib/gemini` calls it (`run_gemini`, the `cli` transport). `lib/gemini-direct.py` already answers
one-shot and digest calls over the API. What still needs the CLI:

| Path | CLI feature it uses | Replacement |
|---|---|---|
| one-shot (default transport) | file tools in the folder, web search | direct API with a tool loop: file tools in the folder, Google Search grounding |
| `--dir` | file tools in extra folders | the same tool loop with more roots |
| `ingest`, `ingest-repo`, `ask` | the CLI's session store | a history file per session, sent as prior turns |
| `research` (`_research-run`) | file tools in the staged folder; web tools unless `policy.toml` | the tool loop rooted at the stage, `--web` unless the policy file exists |
| `@image` in a prompt | the CLI's @path attachment | inline image parts |

Probe, 2026-12-09: the API takes `google_search` and function declarations in one call only with
`toolConfig.includeServerSideToolInvocations: true`; with it, gemini-4-hydrogen issued a `read_file` call.
`lm agent --web` on Gemini is not an option: opencode's web search came back "cancelled".

## Build

1. `gemini-direct.py`: `--root DIR` (repeatable; read_file, list_files, grep, confined to the roots,
   secret-shaped names refused), `--web`, `--history FILE`, `--image PATH`, `--max-steps N`. Tool events are
   written in the same stream-json shape (`tool_use` with `tool_name`, `tool_result`), so
   `gemini-stream.py` and `lib/research` `web_calls` read them unchanged. Search calls are named
   `google_web_search`.
2. `lib/gemini`: every call goes over the API. `--direct` keeps its meaning (no tools: prompt and context
   only). `--cli` is refused with a plain reason. No `GEMINI_BIN`, no install check, no session-reset path.
   The working folder is a root unless it is the home folder.
3. `bin/lm` doctor: the gemini line checks the key, not the CLI.
4. Docs: STATE, CAPABILITIES, help text.

## Status, 2026-12-09

- Built: gemini-direct.py tool loop, lib/gemini on the API only, stream reader, doctor line, README, CAPABILITIES, verify.sh gemini block, research/usage/settings contracts moved to a stand-in API.
- Validator: validator.md (19 findings). Fixed: 1-14, 16, 18, 19, plus the envelope `tools` field (17 in part). Not done: 15 (list_files now counts left-out entries; grep note in its description), 17's policy.toml note, the UNCONFIRMED items.
- Both gemini-cli installs are hidden for the proof: `~/.local/share/gemini-cli.disabled`, and Homebrew's `gemini-cli` unlinked (`brew link gemini-cli` restores it).
- Green with the CLI hidden: research-contract 111/111, lm-usage 115/115, settings 529/529, help contract, verbs 780/780, verify.sh 69/70 (the one failure is the Ollama.app port, task #47).

## Proof

- Model-free: a unit test of the tool loop against a stand-in API (read inside the root, refused outside it,
  secret name refused, history appended).
- Live, with the CLI folder moved aside: one-shot, a prompt naming a file, `--dir`, `@image`, ingest then ask,
  digest, research with and without web, `--effort` and `--system`.
- `scripts/verify.sh` gemini block, help contract, verbs drift.
