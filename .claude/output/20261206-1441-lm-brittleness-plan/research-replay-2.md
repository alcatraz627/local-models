---
reader: owner, and the adversarial reviewer at the end
---

# Research replay, second run

The fifteen questions from `research-replay.md` were run again through `lm research` after the attack fixes (e6a6b17) and one prompt change. Ten are answered right, two half right, one points you at `--dir` as designed, and two still time out, the same two that timed out in the first replay. Every one of the 98 answer rows names a source.

## The prompt change made during this run

The first full rerun timed out on four web questions (3, 7, 8 and 9) and took about 950 seconds on two more (4 and 5). Questions 7 and 8 had been answered in the first replay, so this was new. The stricter quote rules, added to stop fabricated citations, asked for an exact passage from every source, web pages included, so the model kept fetching pages to find one. Web rows are never checked anyway, so the prompt now applies the quote rules to files only and asks for the URL and a short snippet from the search result. With that change, 7 and 8 answered in about two minutes and 4 and 9 in three to five. The research contract stayed at 80 of 80.

## Scores

Runs 3, 4, 5, 7, 8 and 9 come from `outputs/research-replay-3` (after the prompt change); the rest from `outputs/research-replay-2`. Both folders hold one JSON file per run.

| # | Question (short) | Where the answer lives | First replay | Now | Web calls |
|---|---|---|---|---|---|
| 1 | vg grants, no flags | the vg repo, which needs `--dir` | wrong product | Points at `--dir ~/Code/Versable/vg`, no invented answer | 1 |
| 1, `--dir` | vg grants | vg `docs/grants.md` | not run | Right: `vg grant list`, the expired marker and `--why`, 4 rows checked against `dir-vg/docs/grants.md` | 0 |
| 2 | local code model | CAPABILITIES.md, conduct.sh | right | Right, from `config.sh`, `bin/q` and the docs; 14 rows quote only, 3 unsure | 0 |
| 3 | antigravity 2 CLI with ollama | vendor docs | timed out | Timed out at 1057 s, again | n/a |
| 4 | pm2 ports | `pm2 jlist` plus `lsof`; gcc `ports.sh` | half | Half: `pm2 jlist` and `pm2 show` right, still misses the gcc ports ledger | 7 |
| 5 | gemini and codex usage limits | gcc `usage5h.py`, `/status`, `/stats` | timed out | Timed out at 1056 s, again | n/a |
| 6 | port 5432 owner | `lsof`; gcc `ports.sh` | right | Right: `lsof -i :5432`, also cited from `intents/cmd.toml` | 3 |
| 7 | /usr/bin/cancel | `man cancel` | right | Right, cited from cups.org | 3 |
| 8 | file mode 600 | `man chmod` | right | Right, cited from ss64.com | 4 |
| 9 | Chrome domain plus path tail | Chrome help | plausible | Right: no such setting, the old flag was removed | 6 |
| 9, `--no-web` | the same | nothing local | not run | Unsure, no invented answer | 0 |
| 10 | gcc push-to-main rule | gcc `rules/git.md` | right, from stale logs | Right, from `gcc/rules/git.md` and `guard-git-push.sh` | 0 |
| 11 | gcc-gh PR status | gcc-gh help and guide | null | Right, from `features/gcc-gh.md` and the script, 3 rows checked | 0 |
| 12 | disk budget | CLAUDE.md rule 3 | right | Right, 2 rows checked | 0 |
| 13 | gcloud IAM conditions, does vg wrap it | gcloud docs; vg | half | Half: gcloud right from cloud.google.com, the vg part unsure because vg needs `--dir` | 8 |
| 14 | flags of `lm gemini research` | `lib/gemini` | right | Right, 12 rows checked | 0 |
| 15 | before a cron job in gcc | gcc scheduling rules | mostly, by luck | Right, from the gcc rules, 4 rows checked | 0 |

## Against the acceptance lines

- **No web push by default.** The six questions whose answer is local (2, 10, 11, 12, 14, 15) made no web search. The disk-budget question made one in the first replay and none now.
- **Every answer names its source or says unsure.** 98 answer rows across all runs, 0 without a source.
- **The vg question.** Without flags it names `--dir` and invents nothing. With `--dir ~/Code/Versable/vg` it answers from `docs/grants.md`, 4 rows checked.

## Still open

- Questions 3 and 5 time out (420 seconds, then one retry at 1.5 times). Both timed out in the first replay too. Each needs a vendor page or a gcc script that is not staged by default; the next step is to find out what the model does for those 17 minutes.
- Question 4 still misses the gcc ports ledger, because nothing in the question names gcc.
- Quote-only rows are common on question 2 (14 of 18), because the claim check wants every meaningful word of the value in the quote. That is strict by design, but it makes true rows read as unchecked.
