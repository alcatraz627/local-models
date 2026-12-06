---
reader: owner, and the adversarial reviewer at the end
---

# Response to Sol's review of the model-access work

Sol (gpt-6.2-sol, effort high, through `lm gpt`) reviewed the model-access and opencode change. It found 3 high, 9 medium and 5 low problems. 16 are fixed and 1 is answered without a code change.

The review itself is `sol-review-a.md` in this folder.

## High

| Finding | What was done | Proof |
|---|---|---|
| A prompt starting with `--` was read as a Codex flag | The prompt now goes after `--` | Usage contract: `lm gpt -- --version` reaches Codex as a prompt |
| Codex exec rules could run commands outside the sandbox | Codex runs with `--ignore-rules` | Usage contract checks the flag; it went red with the flag removed |
| MCP servers and apps could write outside the sandbox | User config, apps, plugins, hooks, memories and browser tools are off | A live call listed no MCP tools; the write probe was refused and no file appeared |

## Medium

| Finding | What was done | Proof |
|---|---|---|
| GPT logs could be readable by other users | `lm gpt` and `lm gemini` run with umask 077 | Code; new files are owner-only |
| Gemini missed API error events with a space after the colon | The filter accepts both spellings | Code |
| A hard-killed call (exit 137) was not a timeout | 137 counts as a timeout | Code |
| A retry stripped `-m` from after `--` | Words after `--` are kept as they are | Code |
| A digest that was not JSON skipped the fallback | It now tries the next model first | Code |
| Copies of the system prompt and context stayed in temp files | They are removed on exit, and before a retry | Code; the exit-code test below caught a slip in this fix |
| The gemini CLI was required for direct API calls | Not required when `--effort`, `--system` or `--direct` is given | Code |
| `lm opencode -m` replaced the caller's inline config | The model is merged into it | Stand-in opencode printed the merged config, with and without one set |
| The usage contract wrote to a fixed `/tmp` path | It uses a private temp file | Code |

## Low

| Finding | What was done | Proof |
|---|---|---|
| `lm models` hid the cloud lanes when the local server was down | They print first | Run against an unreachable server |
| GPT discovery ignored `CODEX_HOME` | The cache path follows it | Code |
| The GPT smoke test passed with the sandbox settings broken | A model-free check asserts every isolation flag | Contract went red with one flag removed |
| The fallback test passed if the retry used the wrong model | It also checks the answering model | `verify.sh` |
| The gemini effort test passed with the level dropped | Answered, not changed: a model-free check would need a stand-in API | The token comparison in the model notes is the evidence |

## A slip found while fixing

The new exit trap in `lib/gemini` returned 1 when it had nothing to delete. Under `set -e` that turned every gemini error code into 1. The usage contract caught it (two refusals came back as 1, not 2), and the trap now always returns 0.
