# Eval suite audit: does each suite drive a right decision?

Owner ask: "review and update our entire eval suite", and on this plan: "are you sure the plan is good enough to actually get useful results and suggestions?"

What makes an audit useful here is the lesson from the vision-plan review on 2026-11-30. Reading found nothing; all ten real findings came from running the suite against a case where the right answer was already known (a real klein hand reading "5", a mutated generator, a stale prompt). So every question below is answered by a run or a count, not by reading the suite's own description of itself.

## Scope: the suites that score models

These decide something (which model is default, which to keep or delete, what the image eval trusts). The contract tests (`probe/fixtures/*`, `imagine-kit/tests`, `cmdcheck`) check code, not models, and are out of scope except where a model suite leans on them.

| Suite | Decision it should drive |
|---|---|
| `probe/vision` (44 cases) | default read model; which read methods to use |
| `probe/imagegen` (37 tasks) | image stack choice; which tasks a machine may score |
| `probe/hear` | transcription and diarization model choice (hear phase) |
| `probe/textcmp` | text model choice for `q` tiers |
| `probe/candidates` | keep or delete a trialled model |
| `probe/bench` | speed and memory facts behind tier choices |

## The six questions, each with its instrument

| # | Question | How it is answered |
|---|---|---|
| Q1 | Which decision does this suite drive, and did it drive it? | Find the decision record (config.sh comment, docs/reviews, model-notes.md row) that cites the suite's numbers. No citation means the suite decides nothing. |
| Q2 | Does it go red on a failure we have actually seen? | List known real failures for the lane (atone log, review files, STATE.md, owner complaints in checkpoints). Run each through the suite. A known failure the suite passes is the top finding. |
| Q3 | Does it tell models apart? | From existing results: per-case spread across models. Cases every model passes or every model fails carry no signal; a suite where models land within noise of each other cannot choose between them. Report n and confidence, not just a percentage. |
| Q4 | Is its truth trustworthy? | Where truth comes from (parameters, a person, a model). Mutate the truth or the generator and check the suite goes red. |
| Q5 | Is the harness honest? | Run the four faults found in the vision harness against each suite: stale cached inputs, setup faults scored as model failures, too few distinct samples, a learned instrument counted as a measurement. |
| Q6 | Does it cover what people actually ask? | Sample real use from the histories (`logs/see-history.jsonl` 4,163 rows, `logs/q-history.jsonl` 4,045, `outputs/imagine-history.jsonl`), cluster by kind of question, and mark which clusters have no case. This is where most of the "add this" suggestions come from. |

## Output

One file per suite: a scorecard row per question (held, gap, or broken, each with its run or count), then a ranked fix list where every item names the decision it improves. Then the fixes, then a second review round on the fixed suites, per the owner's standing rule ("use those to improve and then get another round of review").

## How it runs

| Stage | Lane | Model | Why |
|---|---|---|---|
| Q1 and Q6 history mining for all suites | main agent | opus | cheap counts over local files; shared across suites |
| Q2-Q5 for vision, imagegen, hear | one seat each, worktree | opus, high | judgment and execution; these drive real model choices |
| Q2-Q5 for textcmp, candidates, bench | one seat each, worktree | sonnet, high | smaller suites, more mechanical |
| fixes | main agent | opus | authoring stays with the main agent |
| second round | one adversarial seat per fixed suite | opus | the round that has found defects every time |

Cost estimate: the vision-plan review seat used about 180k tokens. Three opus seats plus three sonnet seats at that size is roughly $25-35, plus a second round of similar size after fixes. The cheaper shape: run vision and imagegen first (they block the current work), then decide whether the rest earn a seat.

## Not this audit

Rewriting suites whose decision is no longer live, and the contract tests. A suite that drives no decision is reported as such, and deleting it is the owner's call.
