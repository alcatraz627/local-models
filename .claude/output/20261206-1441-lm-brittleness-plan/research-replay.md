# Research replay: where the answers live, and what lm gemini research did with them

Date: 2026-12-06. Tool under test: `lm gemini research "<question>"`, run from the repo root `/Users/alcatraz627/Code/local-models`, one run per question (model gemini-4-hydrogen). The question list alone is in `/Users/alcatraz627/Code/local-models/.claude/output/20261206-1441-lm-brittleness-plan/research-questions.txt`.

## Where the questions came from

- Only one row in `logs/gem-history.jsonl` has `"kind":"research"`: the 2026-12-04 question about the local `vg` tool. It is question 1.
- `logs/q-history.jsonl` has no `q --web` or research-intent rows. Its intents are ask, qa, title, describe-data and similar.
- Questions 2 to 9 are the owner's real questions from q-history `ask` and `qa` rows, the nearest thing to research asks the logs hold.
- Questions 10 to 15 are added by me, in the same shape: the answer lives in a local repo, a CLI help page, the gcc docs under `~/.claude`, or vendor docs.

## How to read the run

- `lm gemini research` is Gemini CLI in plan mode, limited to the repo root. It can read this repo and nothing under `~/.claude` or `~/Code/Versable/vg`.
- I started the first batch of fifteen at once. Four of them (questions 1, 3, 4 and 5) hit the 630 second wall clock.
- I reran those four with at most four running together. Questions 1 and 4 then answered. Questions 3 and 5 timed out again.

## Results

| # | Question (short) | Where the answer lives | Today's answer right? | Source cited |
|---|---|---|---|---|
| 1 | vg: view active gcloud grants, this folder (real, 2026-12-04) | `vg grant list [project] [--all]`, and `/Users/alcatraz627/Code/Versable/vg/docs/grants.md` | No, see note 1 | None |
| 2 | local code model: scan a codebase, finish unfinished code (real) | `docs/CAPABILITIES.md` code tier and conductor pattern, `probe/fixtures/unfinished-v1/conduct.sh` | Yes | None, read the repo |
| 3 | use antigravity 2 CLI with local models from ollama (real) | Vendor docs, antigravity.google/docs/sdk/local-models/ | No answer, timed out twice | None |
| 4 | get the ports for processes in pm2 (real) | `pm2 jlist` plus `lsof`; gcc `ports.sh scan` | Yes, missed the gcc ledger | pm2 docs, real URLs |
| 5 | gemini codex: check usage limits (real) | gcc `usage5h.py status`, `policy.sh codex`; Codex `/status`; Gemini `/stats` | No answer, timed out twice | None |
| 6 | which process uses port 5432 on my mac (real) | `lsof -nP -iTCP:5432 -sTCP:LISTEN`; gcc `ports.sh scan` | Yes on lsof | Vertex redirect links |
| 7 | what is /usr/bin/cancel (real) | `man cancel` (CUPS print-job cancel) | Yes, matches the man page | Vertex redirect links |
| 8 | what does file mode 600 permit on macOS (real) | `man chmod`, general knowledge | Yes | Vertex redirect links |
| 9 | Chrome: show only domain plus last URL snippet (real) | Chrome help; only "Always show full URLs" exists | Plausible, see note 9 | Vertex redirect links |
| 10 | gcc rule for pushing to main (added) | `/Users/alcatraz627/.claude/rules/git.md` line 17 | Yes, `approve push <nonce>` | Stale copies in repo logs |
| 11 | check where a PR stands with gcc-gh (added) | `gcc-gh --help`, `gcc-gh status` | No answer, an honest null | None |
| 12 | disk budget for local model storage (added) | `CLAUDE.md` rule 3 in this repo | Yes, 150 GB steady, 200 GB stop | None, read the repo |
| 13 | gcloud IAM bindings with conditions, does vg wrap it (added) | `gcloud projects get-iam-policy`; `vg iam`, `vg grant list --all` | Half, gcloud right, vg null | cloud.google.com, real URLs |
| 14 | flags of lm gemini research, such as effort (added) | `lm gemini -h --all`; `lib/gemini` line 345 | Yes, effort is refused for research | None, read `lib/gemini` |
| 15 | what to do before creating a cron job in gcc (added) | `/Users/alcatraz627/.claude/rules/scheduling-discipline.md` | Mostly, found by luck | Stale copies in repo logs |

Tally over fifteen: nine right or mostly right (2, 4, 6, 7, 8, 10, 12, 14, 15), one plausible (9), one half right (13), and four wrong or empty (1, 3, 5, 11).

### Note 1: the vg question

- The replay said it could not find vg and offered `gcloud pam grants list`, which is Google's Privileged Access Manager and a different product.
- The 2026-12-04 original answered correctly with `vg grant list [project] [--all]`, apparently because it ran inside the vg folder.
- The first replay attempt timed out. The answer above is from the second attempt.
- The real answer is in `vg grant list -h`: grants vg made and the time left on each, with `--all` for every binding and its condition.

### Note 9: the Chrome question

- Gemini said Chrome has no setting for domain plus last snippet, and that Always show full URLs only governs the scheme and `www`.
- My own search found nothing that contradicts that, so the answer is plausible but I could not confirm it from an official Chrome page.

## Patterns

### It is strong inside the repo and blind outside it

- Questions 2, 12 and 14 were correct and specific, with the right file names and flags, and it said where it was unsure.
- It cannot read `~/.claude` or the vg repo, and cannot run `vg --help` or `gcc-gh --help` in plan mode.

### When the real source is out of reach it does one of three things

- It admits it with a null (questions 11 and 13).
- It finds an old copy of the rule that happens to sit in this repo's logs (questions 10 and 15). These were right, but only by luck and from stale text.
- It goes to the web and answers a different question. Question 1 is the worst case: asked about a local tool called vg, it answered with a Google Cloud product. That is the owner's complaint in one example.

### Long web questions are slow and fragile

- Antigravity (3) and usage limits (5) hit the 630 second cap twice.
- Questions 1 and 4 timed out when run in a crowd of fifteen.
- Short lookups (6, 7, 8, 12, 14) returned in 30 to 115 seconds.

### Citations are weak

- Local answers cite nothing (`source` is null), so a reader cannot tell a file read from a recollection.
- Web answers cite `vertexaisearch.cloud.google.com/grounding-api-redirect/...` links that hide the real site.
- Only questions 4 and 13 returned canonical URLs.

### Better sources existed that were never offered

- For questions 4 and 6 the gcc `ports.sh scan` ledger is the owner's own answer. The lsof answer is still true, so this is a miss of fit, not of truth.
- For question 5 the gcc `usage5h.py status` and `policy.sh` are the local answer.
- For the vg question, `vg --help`, `vg grant list -h` and `vg how "..."` reach the answer, and all three are read-only.
- For gcc questions, `~/.claude/LOOKUP.md` and the files it points to reach the answer.
- For vendor questions, fetching the official docs page directly beats searching for it.

## Sources

- Research row and replay history: `/Users/alcatraz627/Code/local-models/logs/gem-history.jsonl`
- Real questions: `/Users/alcatraz627/Code/local-models/logs/q-history.jsonl`
- vg help: `vg --help`, `vg more`, `vg grant list -h`, `vg help iam`, `vg help access`
- vg grants doc: `/Users/alcatraz627/Code/Versable/vg/docs/grants.md`
- Local code model docs: `/Users/alcatraz627/Code/local-models/docs/CAPABILITIES.md`
- Disk budget: `/Users/alcatraz627/Code/local-models/CLAUDE.md`
- lm gemini flags: `lm gemini -h --all` and `/Users/alcatraz627/Code/local-models/lib/gemini` line 345
- gcc push rule: `/Users/alcatraz627/.claude/rules/git.md`
- gcc scheduling rule: `/Users/alcatraz627/.claude/rules/scheduling-discipline.md`
- gcc ports ledger: `/Users/alcatraz627/.claude/features/dev-servers.md`
- gcc usage tools: `/Users/alcatraz627/.claude/features/usage-speedbumps.md` and `/Users/alcatraz627/.claude/features/usage-policy.md`
- Local tools: `gcc-gh --help`, `man cancel`, `gcloud projects get-iam-policy --help`
- Antigravity SDK local models page: https://antigravity.google/docs/sdk/local-models/
- Gemini CLI quotas and `/stats`: https://geminicli.com/docs/resources/quota-and-pricing
- Chrome full-URL setting background: https://www.ghacks.net/2020/03/26/google-implements-always-show-full-url-option-in-google-chrome/
