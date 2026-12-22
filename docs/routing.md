---
reader: the owner, and any agent deciding where a piece of work should run
---

# Where work runs with Claude Code or Codex as the primary driver

Each lane is good at a different shape of job. Pick the lane by the job's shape, not by price alone. A cheap lane used for the wrong job costs more in rework than the lane saves.

## The short version

| Lane | Use it for | Never give it |
|---|---|---|
| Local models (`q`, `lm fleet`, `lm opencode -m small`) | Tight loops with a mechanical check: classify, extract, count, fix until a test passes | Judgment, final claims, anything nothing checks |
| Gemini (`lm gemini`) | Huge context and web lookups: a whole repo, a long document, a broad sweep | Secrets, or a final verdict on a large code change |
| Gemini with checked sources (`lm research`) | A question about this repo, gcc or a named folder, where each claim must come back with a quote that was looked up in the file | A question whose answer is how a whole feature behaves across many files (use `lm agent`), or anything you will not read the "unsure" rows of |
| Read-only agent (`lm agent run`) | A question a model has to explore several files to answer, on a Google cloud model by default; a local tier only with a `--check` you supply. GPT models cannot drive it; use `lm gpt` | Changing files (use `lm opencode`), or a question one file answers |
| opencode (`lm opencode`) | Work that edits files, on a local tier or a cloud model such as `-m neon` | A plain question (it has no read-only limit and no check of its own) |
| GPT (`lm gpt`) | A GPT second opinion on a plan or code change | Bulk work; it is the scarcest lane |
| Primary session (Claude Code or Codex) | Judgment, design, verification and the final claim | Work outside the owner’s authorization |

## Local models

Local models are free and private, and they can run without limit, but they are weak. They are worth using only inside a loop where something other than the model checks each answer, and a wrong answer is retried or dropped.

What the evidence says:

- With a judge, `lm fleet` caught every wrong sum the sweep model gave. Without one, all three wrong answers would have passed.
- Left to themselves in opencode, the small and sweep models returned nothing, used the wrong tool, or overwrote their input files, and opencode still reported success.
- `q` answers a question about a file it was not given by inventing one. It now warns when a prompt names a file it has not read.

## Gemini

Gemini is cheap and, for practical purposes, unlimited, but narrow. Use it for breadth.

- Good: reading a whole repo or a long document, digests whose quotes are checked against the source, web lookups.
- Weak: reviewing large changes. On thousands of changed lines, neon and hydrogen stopped without an answer, and only flash replied.
- Calls that fail now try the next listed model once and say so.

## GPT

GPT runs through Codex. It gives a Claude-led task a review from another provider. In a Codex-led task it supplies a second review from OpenAI.

- Good: reviewing a plan or a diff that Claude wrote. In review after review it found real problems a Claude pass had missed.
- `lm gpt` runs read-only. It is for opinions, not for changing files.
- Read-only means it cannot write. It is not fenced to the current folder the way `lm agent` and `lm research` are: Codex can read other paths on this Mac, secret files included, and what it reads goes to OpenAI. Start it in the folder that holds the work and do not ask it to open files outside it.

## Which of agent, research, opencode, gemini and gpt

Five tools overlap on "have a model look at my code". Pick by what you want back.

| You want | Pick | Why |
|---|---|---|
| An answer to an open question that needs several files read, and the exit code to reflect a check you wrote | `lm agent run "question"` | It is read-only, has time limits, never reads secret-shaped files, and `--check` decides pass or fail |
| An answer about lm, gcc or a repo with each claim tied to a quote the tool looked up | `lm research "question"`, with `--gcc` or `--dir PATH` | Rows whose quote is not in the cited file move to "unsure". It is slower (up to seven minutes) and withholds some files by name or content; it says how many on stderr |
| Files changed, or a long interactive coding session | `lm opencode` | It can edit and run commands. Use `-m neon` for a cloud model, or a local tier to keep the work on this Mac |
| A whole repo or a very long document in one prompt, or a web lookup | `lm gemini` | Largest context; sends everything to Gemini |
| A GPT second opinion on a plan or diff | `lm gpt` | Read-only and scarce; save it for reviews |

Inside an `lm opencode` session, a call to GPT, Gemini or Claude waits for the owner's yes, and is refused when nobody is at the screen. The small local model needs none.

If two fit, take the read-only one. `lm opencode` and `lm agent` use the same harness, but only `lm agent` limits what the model can do.

## Visual testing

Measure first, then have a model judge what the measuring cannot settle.

| You have | Pick | Leaves this Mac |
|---|---|---|
| A web page | `see page ADDRESS`, then read its boxed screenshots | nothing until a cloud model reads them |
| A screenshot | the Claude session itself (Opus); `see --ocr` for exact text | the picture, to Anthropic |
| A recording that may leave | astra through Codex, asked to look at 60 stills a second | the clip, to OpenAI |
| A recording that may not | `see video CLIP`, then read its pictures in the Claude session | still pictures, to Anthropic |

Local vision models are for reading text and facts. Most of them miss overlapping and off-centre items. The scores are in `docs/model-notes.md`.

## The primary session

The session the owner chose owns edits, verification and the final claim. Either driver can delegate review and mechanical checks. When Codex calls `lm gpt`, the reviewer also uses OpenAI. Choose a different provider when provider independence matters.

## The same flags in every lane

Switching lanes should not mean learning new flags. These mean the same thing everywhere they apply.

| Flag | q | lm gemini | lm gpt | lm opencode | lm research | lm agent |
|---|---|---|---|---|---|---|
| `-m` model, short names allowed | yes | yes | yes | yes, short Gemini names and tiers; a GPT name is refused | yes, Gemini | yes: `neon`, `hydrogen`, a local tier, `google/MODEL`; no GPT |
| `--effort low/medium/high` | yes (thinking off or on) | yes, but it sends the call straight to the API, which has no file or web tools; a prompt that names a file is refused, so pass it with `--file` | yes, and higher levels a model offers | no, set inside opencode | no | no |
| `--system` text or file | yes | yes, with the same API limit as `--effort` | yes | no, use its agent files | no | no |
| `--file` | yes | yes | yes | no, it reads the folder | no, name sources with `--dir` or `--gcc` | no, it reads the folder and each `--dir` |
| `--dir` read another folder too | no, one file at a time | yes | not needed: it reads anywhere except key and credential stores | no, start it in that folder | yes, repeatable | yes, repeatable |
| `--json` | yes | yes | yes | no | yes | yes |
| `--think` show the reasoning | yes | no | no | `run --thinking` | no | yes |

## How to hand work off

1. Name the check before the handoff. If nothing but a model will check the answer, keep the work in the primary session.
2. Send the smallest input that carries the job: a diff, not a repo; a file, not a folder.
3. Read what comes back as evidence to verify, never as a result.

## Sources

| What | Where |
|---|---|
| Owner's framing of each lane | gcc proposal `prop-20261204-143220-37`, 2026-12-04 |
| Earlier ruling on local models as helpers only | project memory `project_complements_only_doctrine.md`, 2026-08-30 |
| Local models with and without a check | `.claude/output/20261206-1441-lm-brittleness-plan/harness-audit.md` |
| Gemini on large changes, GPT as reviewer | `docs/model-notes.md` |
| q inventing a file's contents | `.claude/output/20261206-1441-lm-brittleness-plan/usability-audit.md` |
