---
reader: the owner, and any agent deciding where a piece of work should run
---

# Where work runs: local, Gemini, GPT or Claude

Each lane is good at a different shape of job. Pick the lane by the job's shape, not by price alone. A cheap lane used for the wrong job costs more in rework than the lane saves.

## The short version

| Lane | Use it for | Never give it |
|---|---|---|
| Local models (`q`, `lm fleet`, `lm opencode -m small`) | Tight loops with a mechanical check: classify, extract, count, fix until a test passes | Judgment, final claims, anything nothing checks |
| Gemini (`lm gemini`) | Huge context and web lookups: a whole repo, a long document, a broad sweep | Secrets, or a final verdict on a large code change |
| GPT (`lm gpt`) | A second opinion from a different kind of model: plan review, code review | Bulk work; it is the scarcest lane |
| Claude | Judgment, design, the final claim, and anything the owner will act on | Nothing; it is the default when unsure |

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

GPT, through Codex, is smarter than Gemini and a different kind of model from Claude. That makes it the best independent reviewer, but it is scarcer than Claude.

- Good: reviewing a plan or a diff that Claude wrote. In review after review it found real problems a Claude pass had missed.
- `lm gpt` runs read-only. It is for opinions, not for changing files.

## Claude

Claude decides. A Claude main agent can hand off review rounds and mechanical passes to the other lanes, but the final claim, any judgment the owner will act on, and every change to a file stay with Claude.

## The same flags in every lane

Switching lanes should not mean learning new flags. These mean the same thing everywhere they apply.

| Flag | q | lm gemini | lm gpt | lm opencode |
|---|---|---|---|---|
| `-m` model, short names allowed | yes | yes | yes | yes, with `run` or `mini` |
| `--effort low/medium/high` | yes (thinking off or on) | yes | yes, and higher levels a model offers | no, set inside opencode |
| `--system` text or file | yes | yes | yes | no, use its agent files |
| `--file` | yes | yes | yes | no, it reads the folder |
| `--dir` read another folder too | no, one file at a time | yes | not needed, it can read anywhere | no, start it in that folder |
| `--json` | yes | yes | yes | no |
| `--think` show the reasoning | yes | no | no | `run --thinking` |

## How to hand work off

1. Name the check before the handoff. If nothing but a model will check the answer, keep the work in Claude.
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
