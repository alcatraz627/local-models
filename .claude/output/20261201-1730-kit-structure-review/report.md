---
reader: agent
---

# Image kit: structural gaps, and the workspace and examples design under pressure

Fable seat, read-only review, 2026-12-01 (kit.py line numbers as of 17:40; each cite names its function). Saved by the main session because the seat could not write files.

## A. Structural gaps, ranked by value to the owner

1. **A check never leads to the next picture.** A single `gen` returns unchecked (`cli`). `--tries` checks, prints and stops. `HINTS` is two sentences, shown only when every try fails (`tries_summary`). Tries asked from the page are never checked. Change: a failed ask returns a `next` request (the rewrite as data), one follow-up kind `fix N` runs it, and `--tries` stops at the first pass.
2. **Use cases have no home in the kit.** What works is spread over the steps bump inside `plan`, `HINTS`, `STYLES`, `EDIT_SYSTEM`, PROMPTING.md, and the use-case table in plan.md. Change: `recipes/*.json`, each with a prompt with slots, defaults, explicit asks and the fix on failure; `./imagine recipe NAME`, and `recipe save N NAME`. The repo's `intents/` is the sibling. Explicit asks also reach the check types the request reader never emits.
3. **Three doors, three behaviours.** The command line's `check` reports asks, notes, change and what was not checked. The page's Check returns the change only. `render` checks nothing, so a record carries `checks` only if someone ran the command. Tries cap at 8 in one door and 4 in the other. Change: one `check_all(id)`, called at the end of `render` and by both doors, stored on the record.
4. **The record cannot move, and two writers can corrupt it.** Rows hold absolute paths, so a collection cannot be renamed, exported or handed over. `_hist_lock` is a thread lock, while `add_entry` rewrites the whole file: the command line and the server, as two processes, can issue one id twice or drop a row. AGENTS.md calls the file append-only. Change: store names relative to the collection folder and resolve on read; take a file lock around read-modify-write.
5. **The person's judgment is never recorded.** The only signal is `star`. `checks.py` knows human-pass and human-fail, but the kit cannot record "bad, because". Change: `judge N good|bad "why"` writes `verdict` on the record, and `history` counts verdicts per recipe and model.
6. **A second person cannot tell what works on their machine.** `mac-ocr` is not installed by `install.sh`, and its refusal names no fix. `doctor` tests what a render needs, not what a check needs. The install clones the whole repo. Change: `doctor` runs the checks on the shipped examples and prints one line per check.

## B. Workspaces and built-in examples: what breaks, and the change

1. **One `current` file, many processes.** A command-line `use` cannot see the server's queue, and an agent's `use` moves the owner's page. Change: `current` is the default for new processes; the server keeps its own in memory, follows the file only with no job queued or running, and reports it in `/api/state`. Agents use `IMAGINE_KIT_WORKSPACE`.
2. **Rebinding five globals is not atomic.** `plan` resolves sources when a job is queued, but `render` and `add_entry` read `OUT` and `HISTORY` when it runs. Refuse on queued jobs too; swap under the queue and history locks; hold the paths in one object swapped by one assignment. Clear ended jobs on a switch (their entry ids point into the old workspace).
3. **`DATA` does two jobs.** `keys.json` reads `DATA`; rebound per workspace, keys vanish on a switch and a workspace delete trashes them. Split a root (keys, `workspace.json`, `workspaces/`) from the workspace paths.
4. **Ids.** With numbering per workspace, `#12`, the page's address and its saved draft point at a different picture after a switch. Keep one counter across workspaces, so a stale number gives `no_such_image`.
5. **Rename and delete.** Rename changes the name only, never the folder. Deleted workspaces go to `data/workspaces/.trash/`, not `data/trash`.
6. **Sources** stay per workspace; a path from another workspace is already copied in (`resolve_source`).
7. **Seeding contradicts "Default untouched"** and breaks every caller that needs an empty folder (test_kit.py, `ui_check.sh` first-run shots, the page's empty state, `probe/imagegen/run.py`, `lib/lmnet.py`). Change: seed a new workspace and a first-run empty Default only; `./imagine examples add` on request; an off switch in `Settings` for harnesses, with one test that seeds. Mark rows by key (`"example": "count"`).
8. **Example rows need rewriting when seeded:** paths to this workspace, and the time. A follow-up copies the record's model, so a keys-only user gets `model_missing`; fall back to `default_model()`. Keep files small.
9. **Delete.** Refuse in `remove_entry`, the one choke point. Thread delete loops it, and follow-ups join an example's thread, so filter first, remove the rest, return `kept`. The page ignores a refused delete: tell the owner while the page is deferred.
10. **Tests, each seen red first:** a switch refused with a queued job; a job queued in A never writes into B; keys survive a switch; an example survives image delete and thread delete; a stale id after a switch is `no_such_image`.
