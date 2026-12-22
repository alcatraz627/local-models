# local-models — orientation for an agent with no context

A local LLM + vision + image-gen toolkit for one Apple Silicon Mac (M5 Pro, 64 GB). Most
model calls run locally; `lm gemini` and `q --web` use the network. You are usually the
*user* of these tools, not just their maintainer.

**Read in this order:** `docs/STATE.md` (current state + what's pending, kept current; history in `docs/LEDGER.md`) →
`docs/CAPABILITIES.md` (the full menu with copy-paste examples) → the design doc for
whatever you're touching (`docs/03` to `docs/11`). `docs/README.md` indexes every doc and holds
the rules for adding one. A new doc needs a row there or `scripts/verify.sh` fails.

## The three hard rules

1. **Nothing stays warm by default.** Models load per request and unload after it.
   `warm on` is a bounded lease (2h for the companion, 60m for other tiers); only an
   explicit `forever` pins. There is no scheduled morning warm-up (owner, 2026-10-22:
   the models are not used on most days). The 19:00 `warm off all` sweep is the backstop.
2. **Trust = a task-appropriate check, never model confidence.** A schema or a nonempty
   response proves only that transport worked. Exact table facts come from the deterministic
   profiler. Other consequential claims need a source check, executable judge, or human review.
3. **Disk budget, reasoned not enforced.** Local-model storage stays under 150 GB in
   steady state, 200 GB absolute. The two stores that count are `~/.ollama/models` and
   `~/.cache/huggingface`; the repo itself is ~1 GB and does not. This is a policy you
   reason about before every pull, deliberately NOT a blocking code check: a guard that
   hard-fails a pull produces hard-to-trace output, so the ladder lives here as doctrine
   instead. Read it before pulling a model, and act on the band you land in:
   - **≤150 GB** target. Pull within it freely.
   - **150–180 GB** fine transiently (157 does not hurt); steady state should trend back under 150.
   - **180 GB** name what you delete before adding anything new.
   - **195 GB** prune existing models before any new work; treat pruning as the task.
   - **200 GB** hard stop. No new pulls until something is deleted.
   - **Eval and trial exception, up to 250 GB** (owner, 2026-11-30). Models pulled to test or
     compare candidates may take the total past 200 GB, up to 250 GB, while the trial runs. The
     trial is not finished until its decision is recorded and the losers are deleted, so the total
     ends back inside the ladder above. Name the deletion plan when the pull starts, not after.

   The way you stay under it is the pull-probe-prune loop: pull a candidate, probe it,
   delete the loser, never accumulate. Measure the current footprint with
   `du -sh ~/.ollama/models ~/.cache/huggingface` before a pull that would add real GB.

## Layout

| Path | What |
|---|---|
| `bin/` | the CLIs — `q` `see` `review` `warm` `lm` are on PATH; `imagine` and the rest are reached as `lm <tool>` |
| `imagine-kit/` | the standalone image kit (`lm studio`): app, CLI, checks, recipes, workspaces. Own `README.md`, `AGENTS.md`, `CHECKS.md`; uses nothing else in this repo |
| `dictation/` | zdictator, the dictation app, and what it feeds: the key, spoken commands, Frontdesk and forms by voice. Own `README.md`, `AGENTS.md` (read before changing it), `HOW-IT-WORKS.md`, `IDEAS.md`, tests |
| `lib/` | the non-CLI machinery — extractors, ledgers, gates (`vis-compare.py`, `vis-ledger.py`, `asset-verify.py`, `findings-gate.py`, `e8-dom.py`) |
| `intents/` | intents-as-data — a `q` intent is a TOML (system prompt + tier + ctx need) |
| `probe/fixtures/` | model-free behavior checks (`vis-battery.py`, `table-contract.py`) |
| `scripts/verify.sh` | **the one command that says whether the suite works** (about 10 minutes) |
| `docs/` | numbered design docs; `STATE.md` is the live one |
| `logs/`, `outputs/` | JSONL histories + run artifacts — **these are the agent API** |
| `config.sh` | model tiers + defaults. Read it before assuming a model name |

## Verify before you believe

```bash
bash scripts/verify.sh                              # live smoke suite
.venv/bin/python probe/fixtures/vis-battery.py      # model-free image battery (53 assertions)
python3 probe/fixtures/table-contract.py            # table row and error contract
.venv/bin/python probe/fixtures/bench-rag-contract.py # benchmark and chunk boundaries
.venv/bin/python imagine-kit/tests/test_kit.py       # the image kit, stand-in engine, no model
```

**Use `.venv/bin/python` for code that needs repo dependencies** such as PIL and sqlite-vec.
A green battery is the bar for any change to `lib/`.

## Gotchas that have bitten before

- **`imagine` refuses to run on a half-downloaded model.** That is deliberate: a partial HF
  cache silently re-enters a multi-GB fetch and looks exactly like a slow render (it once
  burned 38 minutes at 2% CPU). The preflight prints the exact `hf download` command. Note
  `hf --include` takes **one pattern per flag** — extras become positional filenames and
  silently override the filter.
- **Histories are the API.** `logs/{q,see,fleet,gem,compare}-history.jsonl` +
  `outputs/imagine-history.jsonl` record every run, successes *and* failures. Build on
  those, not on parsing prose.
- **Constrained decoding beats prose parsing** — `q --format SCHEMA`, `see --ui --json`,
  `review --findings` all return schema-valid `.data`. But **the 35b code tier ignores
  Ollama's format constraint** — pin `-m small` when you need schema compliance.
- **The judge never assigns status words.** In the visual-compare loop, `fixed` /
  `persisting` / `regressed` are set comparisons computed by `lib/vis-ledger.py`. A model
  is contractually barred from inventing them, exactly as it is barred from inventing a
  measurement.
- **Scores are not progress.** In a convergence loop, region/pixel metrics *saturate* the
  moment composition moves — a round once fixed 3 of 5 divergences while grid-delta rose
  93.8% → 100%. Read progress from the ledger's transitions. The tool says so in-band.

## The visual-compare stack (the newest, largest capability)

Answers **"does B faithfully imitate A?"** — for a rebuilt UI, a regenerated icon, a
re-rendered image. Three layers, strict roles: **scripts measure, models judge, the ledger
tracks.**

```
see diff A B --json     L1 · $0 evidence — text/colour/hash/shape. CANNOT fabricate.
   ↓
/vis-compare A B        L2 · Claude judges vs your taste policy (gcc skill) →
   ↓                         looks-worse | neutral | improvement | not-worth-chasing
/vis-compare --loop     L3 · fix → re-render → re-compare → ledger → converge or stall
```

Design + honest built-vs-deferred inventory: `docs/10-visual-compare-design.md`.
The taste policy is user-owned and lives in gcc: `~/.claude/skills/vis-compare/policy.md`.

## Working norms

- **Fixtures first.** A guard that would catch the capability failing lands *before* the
  capability — and you must watch it go **red** before you trust it green. Twice, a
  validator deleted a load-bearing mechanism and the suite stayed green because the fixture
  was blind to it by construction.
- **Adversarial validation is the gate.** Non-trivial work goes through `/bloop`, whose
  sub-agent tries to *break* the change. Across its first 8 runs it found a real defect
  every single time, always after a self-review that felt complete.
- **Commit and push freely, `main` included** (owner, 2026-11-30). Commit each verified
  logical unit and push it; no approval is needed. Verification still comes first: a
  commit carries green `scripts/verify.sh` and the tests for what it touches.
