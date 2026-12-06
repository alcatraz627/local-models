---
reader: owner, then the agent that builds it
---

# One model vocabulary for every lm tool

Today each lm tool reads `-m` its own way. They accept different names, only some take short names, and a wrong name either fails late or quietly runs the wrong thing. zsh completion offers model names for `q` alone, and only the four tier names. The fix is one resolver that every tool calls, one command that lists the valid names, and completion built from that command.

## What each tool accepts today

| Tool | Default | Accepts | Short names | A wrong name | zsh completion |
|---|---|---|---|---|---|
| `q` | small | tiers, any Ollama name | tiers | passed to Ollama, fails at load | tiers only |
| `review` | code | passed to `q` | tiers | as `q` | none |
| `lm fleet` | small | tiers, any Ollama name | tiers | fails at load; `-m` with no value is not caught | none |
| `warm` | small | tiers, any Ollama name | tiers | fails at load | none |
| `see` | the vision model | any Ollama name; `--mlx` | none | fails at load | none |
| `imagine` | flux2 | flux2, schnell, qwen, dev | none | caught late | none |
| `lm gemini` | hydrogen | Gemini list in config.sh | yes, by unique substring | sent to Google, fails there | none |
| `lm gpt` | sol | GPT list in config.sh | yes, by unique substring | sent to Codex, fails there | none |
| `lm research` | hydrogen | passed to `lm gemini` | as gemini | as gemini | none |
| `lm opencode` | code | tiers, Gemini names, `google/`, `ollama/`, installed names | tiers, Gemini | refused, lists valid names | none |
| `lm agent` | neon | neon, hydrogen, tiers, `google/`, `ollama/` | some | refused, lists valid names | none |
| `lm net warm` (phone) | none | tier or Ollama name | tiers | refused as model_missing | n/a |

The names come from `config.sh`: the four tiers (small, big, code, sweep), `VISION_MODEL`, `IMAGINE_MODEL`, `GEMINI_MODELS`, `GPT_MODELS`, plus whatever Ollama has installed.

## The design

1. **One resolver, `lib/models`.** It takes a tool name and a value, and returns the full model name and its kind (local, gemini, gpt, image, vision). Each tool declares which kinds it can run. Short names match in one way everywhere: an exact name, a tier alias, or a unique part of a listed name ("neon", "sol", "flux"). A name that is ambiguous, unknown, or of a kind the tool cannot run fails at once with the valid names for that tool, and says which other tool runs it ("sol is a GPT model: lm gpt -m sol").
2. **One way to see the valid names.** `lm models --for TOOL` prints the names that tool accepts, grouped by kind, with the default marked. `-m` with no value, or `-m ?`, prints the same list and exits 0. `--json` gives it to scripts.
3. **Completion from the same source.** The zsh completions for `q`, `see`, `warm` and every `lm` job that takes `-m` call `lm models --for TOOL --names`, so completion always matches what the tool accepts, installed Ollama models included. It must stay fast: config names without a network call, Ollama names from a short-lived cache.
4. **Help that shows the names.** Each tool's help line for `-m` names its default and two or three examples drawn from the same list, so the help cannot drift from what works.

## Checks

- A contract test per tool: a short name resolves, a wrong-kind name fails with the pointer to the right tool, an unknown name lists the valid ones, `-m` with no value lists and exits 0.
- The zsh completion for `-m` offers the same names `lm models --for TOOL --names` prints, for each tool.
- Every existing contract and `scripts/verify.sh` still pass.
