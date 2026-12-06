---
reader: owner, then whoever fixes the findings
---

# Opus against Neon: the same adversarial review, two prosecutors

Three runs prosecuted the same work:

- **Opus:** one sub-agent run in its own worktree. It could execute, so it ran real tasks.
- **Neon, direct:** `lm gemini -m neon --effort high`. It read code only.
- **Neon, opencode:** `opencode run -m google/gemini-4-neon#high`. Same pack as the direct run, read code only.

Each Neon finding was checked against the cited file and line before it went into these tables.

## Headline

Neon found more defects. Opus found the worst one, and checked usability by running real tasks.

| Measure | Opus | Neon, direct | Neon, opencode |
|---|---|---|---|
| Findings | 9 | 16 | 17 |
| Checked by running | 9 of 9 | 0 | 0 |
| Neon findings held when checked | n/a | all checked held | all checked held |
| Time | about 21 min | 346 s | 334 s |
| Cloud calls | 9 | 1 | 1 |

"All checked held" covers 12 findings opened by hand. The rest are marked plausible below and were not opened.

## Found by both

| Defect | Opus | Neon |
|---|---|---|
| `lm research` refuses lm's own files (`"apiKey": "ollama"`) and gcc files with "token", "session" or "credential" in the name, and does not say so | #2, executed | direct #3 |
| "Every answer names a source" counts rows, so the two 17-minute timeouts still pass | #3 | opencode usability #4 |
| `lm opencode` gives no rules, CLAUDE.md, hooks, gate or reviewer, so the frontdesk failure can happen again | #4, from the model's own report | both, usability #1, from the code |
| `lm agent` refuses a root grep in real repos (`.venv` symlinks, `node_modules`), even with `include "*.py"` | #5, executed in three repos | both, usability #2 |
| `docs/routing.md`, `lm how` and `lm more` don't lead to `lm agent`, `lm research` or `lm gpt` | #6, executed | both, usability #2 and #3 |
| `lm gemini --effort` and `--system` silently drop file and web tools | #7, executed | both, usability #4 and #6 |
| `lm agent` runs only Google cloud models | #8, executed | both, #5 and #7 |
| A mistyped or GPT model name in `lm opencode -m` becomes a local model | #9, executed | opencode #7 |

## Found only by Opus

| Defect | Why Neon missed it |
|---|---|
| `lm gpt` can read any file on the Mac and send it to OpenAI. It ran `wc -c ~/.gemini/.env` from an empty folder | Neon saw the doc contradiction ("it can read anywhere" against the help text, opencode #10) but could not run Codex to prove it |

## Found only by Neon (each checked against the code)

| Defect | Held? | Proof checked |
|---|---|---|
| `lm net` status never reports claude-rc or Codex, though acceptance.md asks for both; status.md shortened the row and marked it pass | held | `acceptance.md:71`, `lib/lmnet.py:420` |
| `lm net serve` binds `0.0.0.0`, so it listens on the home network too, not Tailscale only | held | `lib/lmnet.py:671` |
| `lm agent --child-model` with a cloud child crashes: the child spec has no `provider` | held | `lib/agent:1330`, `548` |
| `lm research --no-web`: a row marked `kind: "web"` skips the citation check | held | `lib/research:641` |
| `q --effort` checks thinking before starting the server, so on an idle Mac it says the model cannot think | held | `bin/q:858-865` |
| `lm gemini --dir` is silently dropped when a big context switches the call to the direct API | held | `lib/gemini:381-389` |
| `share/opencode/lm-tools.md` tells every opencode model, cloud ones included, "You are running on a local model" | held | `lm-tools.md:3` |
| `lm models` prints no local tiers when the server is down | held | `bin/lm:376-379` |
| `lm agent` runs `warm off` on its model at the end, even if someone else holds a lease on it | held | `lib/agent:1057` |
| Gemini history rows lose the session name (overwritten by the terminal session) | plausible, one row seen with `session: local-models` | `lib/gemini:149,152` |
| A race between `cmd_run` and the runner can drop `private_dir` from `state.json` | plausible, not opened | `lib/agent:1351-1355` |
| A direct-API kill (exit 137) skips the timeout branch, and the error still says "re-auth (gemini → /auth)" | plausible, not opened | `lib/gemini:472,526,545` |
| `lm gpt`, `lm agent` and `lm opencode` are missing from `lm timeline`, `lm last`, `lm find` and `lm doctor` | plausible, not opened | `bin/lm:456,333-344` |
| `lm agent` defaults to neon without saying so in its help, and logs no token counts or cost | plausible, not opened | `lib/agent:295,1031` |

## What the comparison says about the lanes

- **Neon is a strong code reader on a pack this size.** Every finding I opened held, which is better than its past record in `docs/model-notes.md`. It cannot run anything, so it misses defects that only show when a tool runs, such as Codex reading outside its folder.
- **Opus found less but proved everything.** Its usability walk of real repos produced the timings and the "model recovered, slowly" evidence that the code alone cannot give.
- **The two lanes complement each other.** Of 26 distinct defects, Opus alone found 1, Neon alone found 14, and both found 8.

## The transport question

Both Neon runs took about the same time (346 s direct, 334 s through opencode). The first direct run failed only because `lib/gemini-direct.py` capped output at 32K tokens, and thinking at high effort used all of it. opencode uses the model's own 65K cap. The cap is now 65K, uncommitted.
