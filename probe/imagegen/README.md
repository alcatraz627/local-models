---
reader: an agent or the owner about to run or extend the image-generation eval
---

# Image generation eval

When a person asks the local image tools for something, how often is the first image usable, and what does a usable one cost in render time? This folder measures that.

- It draws a fixed set of tasks through `imagine-kit/imagine` and `bin/imagine`, the two commands a person uses.
- It scores each result by measurement.
- The design and the reasons are in `docs/12-imagegen-eval.md`.

Everything runs with the repo's Python, `.venv/bin/python`.

## Check the eval itself (no model)

    .venv/bin/python probe/imagegen/selftest.py

The selftest draws small pictures with known answers. For each check it proves three things:

- the right picture passes
- the wrong picture fails
- a picture it cannot read gets "cannot tell", never a guess

It then runs the harness end to end on the studio's stand-in engine. `scripts/verify.sh` runs it too.

## Run it

    .venv/bin/python probe/imagegen/run.py list                       # tasks, stacks, sets
    .venv/bin/python probe/imagegen/run.py run --set smoke            # 4 renders, about a minute
    .venv/bin/python probe/imagegen/run.py run --set baseline --run NAME
    .venv/bin/python probe/imagegen/run.py run --tasks X1,X2 --stacks kit-klein,cli-qwen --seeds 1
    .venv/bin/python probe/imagegen/run.py run --set baseline --dry-run

A run is a folder, `probe/runs/imagegen/NAME/`. It is not committed.

| In the folder | Holds |
|---|---|
| `images/` | every image drawn |
| `results.jsonl` | one row per render, with its checks |
| `summary.md`, `summary.json` | the report |
| `verdicts.jsonl` | what a person said about an image |

Stopping and starting:

- Give the same `--run NAME` again and it draws only what is missing.
- `--max-minutes` and `--max-renders` stop it cleanly on purpose.
- `--retry-errors` draws again the renders that failed to run. Without it they stay as they are.

A run folder can be moved or copied. Its rows name their images relative to the folder. The first baseline is kept in the main checkout at `probe/runs/imagegen/baseline1/`.

Memory:

- It draws one image at a time.
- Before every render it checks that no other `mflux-generate` process is alive, and stops if one is.
- A render that gives no image in 30 minutes is stopped, along with the model it started.
- A real run loads the image models: 8 GB for klein, about 40 GB for Qwen-Image. That is why it is never part of `scripts/verify.sh`.

In a git worktree the two Python environments are missing, and the harness says so. Link them once from the main checkout:

    ln -s <main>/.venv .venv
    ln -s <main>/imagine-kit/.venv imagine-kit/.venv

## Read the result

    .venv/bin/python probe/imagegen/run.py report NAME
    .venv/bin/python probe/imagegen/run.py compare OLD NEW

`report` prints one cell per task and stack: a status per seed, how many seeds were usable, and the render seconds spent per usable image.

`compare` lists each render as fixed, regressed, persisting or holding between two runs. Those words come from comparing the two result files. No model chooses them.

Read progress from `compare` and from the task table. The per-class counts stop moving once most tasks pass.

| Status | Meaning | Usable |
|---|---|---|
| `pass` | every deciding check was a measurement, and all passed | yes |
| `fail` | a measured check failed | no |
| `unmeasurable` | a measurement could not read this image | no |
| `vlm-pass` | the deciding check was a local vision model's read, and it said yes | yes, marked |
| `vlm-fail` | the same, and it said no | no |
| `needs-human` | every automatic check passed; no person has looked yet | no |
| `human-pass`, `human-fail` | a person's recorded verdict | `human-pass` only |
| `error` | the render produced no image | no |

To record a verdict on a `needs-human` image, open it and run:

    .venv/bin/python probe/imagegen/run.py verdict NAME KEY pass|fail "what you saw"

## Change a check without drawing again

    .venv/bin/python probe/imagegen/run.py rescore NAME [--vlm]

`rescore` runs the checks again on the images a run already has. Use it after changing `checks.py` or a threshold in `tasks.json`. Without `--vlm` it keeps the vision-model reads it already has.

## Files

| File | Job |
|---|---|
| `tasks.json` | the tasks, the source images, the stacks and the named sets |
| `checks.py` | one scorer per check type, and the rule that turns checks into a status |
| `run.py` | plans, draws, scores, resumes, reports, compares |
| `selftest.py` | the model-free checks of all of the above |
| `sources/` | four photos the edit tasks start from, drawn once by klein and kept fixed |

A stack is a command plus its settings, for example the studio with klein at 4 steps.

## Add a task

Add an object to `tasks` in `tasks.json`.

1. Give it an `id`, a `class`, a `kind` (`gen`, `edit` or `repeat`), a `prompt` and `checks`.
2. For an edit, name its `sources`. Add `area` for a marked area or `loose` for a loose start.
3. Give it a measured check wherever one exists.
4. Mark a `vlm` check `"gate": false` when it is only a second opinion.
5. Run the selftest. It fails on an unknown check type, a box outside the image, or a task that nothing decides.

| Check | Measures | Level |
|---|---|---|
| `count` | N objects of one colour on a plain background, with the `see count` measurer | measured |
| `layout` | coloured objects left of, above, or in a corner | measured |
| `text` | the exact words, in order, read by Apple Vision | measured |
| `hue` | the share of a region in one colour family, with a floor or a ceiling | measured |
| `preserve` | how much changed outside the boxes an edit was allowed to touch | measured |
| `changed` | that an edit changed its target at all | measured |
| `calm` | that a removed object left a patch with far fewer edges | measured |
| `exact_outside` | zero changed pixels outside a marked area and its margin | measured |
| `structure` | the result keeps a source's layout of edges | measured |
| `luma` | the image got darker or lighter by a set amount | measured |
| `size` | the result has the source's pixel size | measured |
| `same` | two renders with one seed are identical | measured |
| `vlm` | a local vision model's one-word answer to a closed question | a model's read |
| `human` | a slot for a person | a person |

Reviewed 2026-11-29.
