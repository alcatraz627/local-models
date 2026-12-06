---
reader: owner
---

# Dispositions: the adversarial review of the lm brittleness work

Every held finding from the three reviews is fixed in commit 52ec4c7, with a test that fails without its fix. `scripts/verify.sh` passes 62 of 62. A few items are left on purpose, listed at the end.

## Opus findings

| # | Finding | Disposition |
|---|---|---|
| 1 | `lm gpt` reads any file, keys included | fixed: Codex permission profile fences key and credential stores; the `~/.gemini/.env` read is now blocked live |
| 2 | `lm research` hides lm's and gcc's own files | fixed: placeholders and doc names kept; gcc staged 1711 to 1797; refusals said on every run |
| 3 | No-row runs count as "names a source" | fixed: `outcome` is answered, unsure or no_answer; research stops at 420 s instead of 17.5 min |
| 4 | `lm opencode` gives no gcc rules, CLAUDE.md or hooks | documented in docs/opencode.md; loading them is task #17 (the gateway plan) |
| 5 | `lm agent` refuses root grep in real repos | fixed: follows ripgrep's .gitignore; 0 refusals in this repo, frontdesk and ~/.claude |
| 6 | New tools hard to find | fixed: `lm how`, `lm more`, `lm opencode -h` and docs/routing.md lead to them |
| 7 | `lm gemini --effort`/`--system` drop tools silently | fixed: one line up front; a prompt naming a file is refused |
| 8 | `lm agent` runs only Google models | fixed as a clear refusal pointing at `lm gpt` |
| 9 | Mistyped or GPT names in `lm opencode -m` | fixed: GPT names point at `lm gpt`; unknown names list the valid ones |

## Neon-only findings (checked against the code)

| Finding | Disposition |
|---|---|
| `lm net` status lacks claude-rc and Codex | fixed, live |
| `lm net` listened on the home network | fixed, live: localhost and Tailscale only |
| `--child-model` crash and missing setup | fixed, contract test; no live run yet |
| `--no-web` web rows skip the check | fixed |
| `q --effort` says "cannot think" on an idle Mac | fixed |
| `--dir` dropped on auto-direct | fixed: refused with a message |
| "You are running on a local model" sent to cloud models | fixed |
| `lm models` hides tiers when the server is down | fixed |
| `lm agent` unloads a model another holder leases | fixed |
| Gemini history session overwritten | fixed: `gemini_session` kept separately |
| state.json race | fixed |
| Exit 137 and the dead "re-auth" message | fixed |
| New lanes missing from timeline, last, find, doctor | fixed |
| `lm agent` default unnamed, no cost logging | fixed: help names neon; tokens and cost recorded when opencode reports them |
| MAX_TOKENS fell through to a weaker model | fixed (found during this round, not by a reviewer) |

## Left on purpose

- **`lm gpt` can still read work repos.** Key and credential stores are fenced, `~/Code/Versable` is not. One line in `GPT_DENY_READ` would fence it, if you want that.
- **Prose docs named "credential" or "secret" are readable by `lm agent`,** so gcc's rule files can be searched. Real secret stores are still refused. `DOC_SUFFIXES = ()` in `lib/agent` undoes it.
- **The Codex daemon pattern in `/v1/status` is unconfirmed,** because no Codex remote-control process has run here yet.
- **`--child-model` has had no live run.**
- **ACP:** dropped after the probe (`acp-probe.md`).
