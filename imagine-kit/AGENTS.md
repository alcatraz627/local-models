---
reader: agent
---

# Imagine Kit: agent reference

Shell interface for generating and editing images. Run from this folder. `lm studio ...` is an alias for `./imagine ...` where `lm` is installed. Human docs: `README.md`.

## Probe

```bash
./imagine doctor --json
```

| Field | Meaning |
|---|---|
| `can_draw` | At least one model is usable now |
| `default_model` | Model used when none is named |
| `machine.tier` | `full`, `tight` (4-bit load), `none` (no local model fits) |
| `machine.gpu_gb` | NVIDIA VRAM; 0 on Mac or with no card |
| `models[].ready` | Downloaded, or for a cloud model, key present |
| `models[].engine_ok` | Runnable on this machine; `engine_fix` gives the reason if not |
| `models[].cloud` | Set when the request leaves the machine |
| `servers` | Remote machines available via `--on` |
| `checks[]` | Each picture check run on its built-in example: `ok` true, false (broken here) or null (cannot decide here), with `why` |

Plain `./imagine doctor` also runs each picture check on its built-in example. `FIX` means the checks are broken here. "Cannot run" means the check is not available on this computer, such as text reading off a Mac.

| State | Action |
|---|---|
| `can_draw: true` | Generate |
| local model `engine_ok: true`, `ready: false` | `./imagine download klein` (16 GB, ask first) |
| "not set up yet" | `./install.sh --no-model` |
| every local model `engine_ok: false` | Cloud model or `--on`; never force a download |

## Commands

| Task | Command |
|---|---|
| Text to image | `./imagine gen "PROMPT" --json` |
| Edit a file | `./imagine gen "INSTRUCTION" --from a.png --json` |
| Combine files (max 4) | `./imagine gen "INSTRUCTION" --from a.png --from b.png --json` |
| Edit a past image | `./imagine rework N "INSTRUCTION" --json` |
| Edit a region | `./imagine rework N "INSTRUCTION" --area X,Y,W,H --json` |
| Same request, new seed | `./imagine again N --json` |
| Same seed, prompt extended | `./imagine refine N "ADDITION" --json` |
| Check against the request, measure a change | `./imagine check N --json` |
| Several tries, each checked, stop at the first pass | `./imagine gen "PROMPT" --tries 4 --json` |
| Try again where a check failed | `./imagine fix N [--tries K] --json` (default 3) |
| A request known to work, with its own checks | `./imagine recipe NAME key=value ... [--from F] [--area X,Y,W,H] [--tries N] --json`; `./imagine recipe --json` lists them and their slots |
| Record a person's verdict | `./imagine judge N good\|bad "why"`. Only when the person gave it; never judge for them |
| Verdicts so far, and passes judged bad | `./imagine judge --json` |
| List | `./imagine history [N]`, `./imagine models --json` |

`gen` flags: `--from`, `--model klein|qwen|hidream|gemini|gpt`, `--style`, `--size WxH`, `--steps N`, `--seed N`, `--loose [0.1-0.9]`, `--area X,Y,W,H`, `--on MACHINE`, `--tries 1-8`. Follow-ups accept `--area`, `--on`, `--json`.

`--area`: left, top, width, height as fractions of the image, 0 to 1. The region plus a 25% margin is cropped, edited alone, blended back. The model sees only the crop. Effects extending past the box are clipped.

## Workspaces

`./imagine workspace [new NAME | use NAME | rename NAME NEW | delete NAME] --json`. Set `IMAGINE_KIT_WORKSPACE=NAME` to work in one workspace without switching the owner's. A name that matches no workspace stops the command with exit 2. Do not run `use` on someone else's kit: it moves their app too. Numbers are unique across workspaces. Server: `POST /api/workspace {"action", "name", "to"}`; `/api/state` carries `workspace` and `workspaces`.

## Examples

New workspaces, and a first run, hold four built-in images. Their records carry `"example": "count" | "text" | "layout" | "area"`. Deleting one fails with `example_kept`. A thread delete returns their ids in `kept`. Use them to try `check` and follow-ups without rendering. `./imagine examples add` puts them in the workspace in use. `IMAGINE_KIT_NO_EXAMPLES=1` turns seeding off, which suits scratch runs.

## Output record (`--json`)

| Field | Meaning |
|---|---|
| `id` | Image number, used by follow-ups |
| `output` | Absolute PNG path |
| `thread`, `parent` | Lineage |
| `mode` | `new`, `edit`, `start` |
| `model`, `seed`, `steps`, `width`, `height`, `quant` | Settings actually used |
| `region` | The area, if one was given |
| `server`, `cloud_model` | Where it ran, if not local |
| `secs` | Wall time |
| `checks`, `notes` | Measured when the image was drawn, by every door. `checks_skipped` says why when the checks could not run |

## Verify

1. `./imagine check N --json` returns `{"asks": [...], "change": {...}}`. No model is involved.
   - `asks`: one entry per part of the request that can be measured, each with `asked`, `type`, `pass` and `words`.

     | Type | When |
     |---|---|
     | `count`, `layout` | new images; layout means left of, above or a corner, on a plain background |
     | `text` | new images and reworks |
     | `recolour`, `calm`, `continuous` | reworks with `--area` on the object; calm and continuous mean a removal |
     | `local`, `structure` | a rework that asks for night |
     | `digits` | a new image of one hand; level `vlm` (SAM 3, a vision model), `null` without `./install.sh --sam3` |

     `pass` is `true`, `false`, or `null` for "cannot tell", which is never a pass. Counts are read only when a colour names them ("five red circles") and only for new images; quoted words only after "reads", "says", "headline" and similar. An empty list means nothing in the request could be measured, not that it passed. Text is read by `mac-ocr` on a Mac, else by Tesseract, which can pass but never fail (a miss is `null`, with `detail.reader` set). With neither, text asks are `null`.
   - `change`: present only when the image has a source. `changed_pct`, and for a region `inside_changed_pct` and `outside_changed_pct`. Region edit: `outside_changed_pct` must be 0. Whole-image edit with a very low `changed_pct`: the instruction was probably ignored.
   - `notes`: sentences worth a look that never decide pass or fail. Today one kind, only for an edit with `--area` that adds something (not a removal): the added part's fine detail against the busier part of the scene. Under 0.65 reads "may look pasted in", over 10 "may stand out". Without `--area` there is no note, because the model redraws so much that the added part cannot be found. The limits come from 9 renders a person judged, and a real dog photo measures 0.40, so treat a note as a reason to look, not a verdict.
   - `not_checked`: what no check looked at, always including "how it looks", plus faces, hands or the style when the request mentions them. Relay it with any pass.
   - `gen --tries N --json` prints each try's record, then a line `{"id", "checks", "notes"}` for it. It stops at the first try that passes every check and prints `{"stopped"}`. Last comes `{"summary"}` when at least one try had something to check.
   - `fix N` refuses with `nothing_to_fix` when no check failed. Otherwise it draws new seeds of the same request, adds "Arranged in one row, evenly spaced." to a failed count that names no arrangement, and stops at the first pass.
   - Per-type limits and what to try on a failure: `CHECKS.md`. Relay its "cannot see" column when a pass might be over-read.
2. Read `output` as an image and describe it. If you cannot view images, report the measurement only and say the image was not viewed.

A file existing proves only that a render ran.

## Errors

Exit 0 success, 2 usage, 1 other, 130 interrupted. With `--json`, stdout carries `{"ok": false, "code", "message", "fix"}`. Branch on `code`; relay `message` and `fix`.

| `code` | Action |
|---|---|
| `model_missing` | Ask, then `./imagine download klein` (or `hidream`, 17 GB) |
| `not_installed` | Follow `fix`: `./install.sh` or another model |
| `needs_key` | Report the key page; do not search for keys |
| `bad_key` | Report; do not retry |
| `cloud_failed` | Follow `fix`; a declined prompt needs rewording |
| `render_failed` | Smaller `--size` or fewer sources |
| `source_missing`, `not_an_image` | Fix the path |
| `bad_region`, `region_needs_source` | Fix `--area`; it needs exactly one source |
| `waiting`, `switched_off` | Report; the remote owner must approve. No retry loop |
| `unreachable` | One retry, then report |
| `no_such_image`, `no_such_server` | `./imagine history`, `./imagine servers` |
| `queue_full` | Wait |
| `no_such_recipe`, `recipe_slot`, `recipe_source`, `recipe_area` | Relay `message` and `fix`; they name the missing value |
| `nothing_to_fix` | No check failed; look at the image, or `again N` |
| `workspace_gone` | Another process deleted this workspace; report it |
| `example_kept` | Leave it; examples cannot be deleted |

## Constraints

- Ask before any download (16 GB model, 5 GB NVIDIA engine).
- Ask before sending a person's images to a cloud model or a remote machine, unless already instructed.
- Never print or echo an API key. Sources: `GEMINI_API_KEY`, `OPENAI_API_KEY`, `data/keys.json`.
- One render at a time per machine. Parallel `gen` calls each load the model.
- Do not edit or delete under `data/`. Set `IMAGINE_KIT_DATA` for scratch work.
- Report measured and viewed separately; state which was not done.

## Files

| Path | Contents |
|---|---|
| `data/history.jsonl` | One record per image. Image and source paths are relative to the workspace folder; `--json` and the server give them absolute |
| `data/images/NAME.png`, `NAME.metadata.json` | Output and its record |
| `data/sources/` | Source copies, content-addressed |
| `data/trash/` | Deleted images |
| `data/workspaces/<slug>/` | Other workspaces, each laid out like `data/`; `data/workspace.json` names the one in use |
| `data/recipes/` | Saved recipes, shared by every workspace |

## HTTP (running app, loopback only)

`GET /api/state`, `POST /api/generate`, `/api/check` (the change fields, plus `report` with asks, notes and not_checked), `/api/judge {id, verdict, why}`, `/api/workspace {action, name, to}`, `/api/stop`, `/api/upload`. Default `http://127.0.0.1:7717/`. Shares `data/` with the CLI. Prefer the CLI.

## Untested

Windows, 16 GB Mac, NVIDIA 20 GB+, remote render between two machines, HiDream editing from a source image, SAM 3 off a Mac, and the hand check on real photographs or two hands.
