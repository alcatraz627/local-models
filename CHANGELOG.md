# Changelog

Newest first, by date. The toolkit version is in `VERSION`. History before December 2026 is in `docs/LEDGER.md`.

## 2026-12-12

- `lm cache` lists the model files on disk with what uses each one, and `lm cache clear` removes the unused ones.
- `lm imagine -m qwen` now checks for the model its library loads, `Qwen/Qwen-Image-2512`.
- `lm research` runs on the project's Python when the system one is too old.
- `lm download` shows every model download with a progress bar, and starts, pauses, resumes, stops and clears them.
- `lm download --watch` is a live screen with keys to pause, resume and stop.
- `lm browse` searches the Ollama library and Hugging Face, shows sizes, downloads a build and gives it a job. You can add your own sources.
- The model server no longer counts itself idle while requests or downloads are running.

## 2026-12-09

- The Gemini lane calls Google's API directly, without `gemini-cli`.
- A server holding Ollama's port is named instead of causing a bare failure.
- `lm rc` leaves remote servers it did not start alone.

## 2026-12-08

- `lm hear meeting` turns a recorded call into names, topic notes and answers whose quotes are checked.

## 2026-12-07

- Every setting can be changed with `lm settings`, or in a form with `-i`.
- `lm opencode` runs under the owner's rules and safety hooks, and can serve approved devices.
- `lm rc` starts and stops the Claude Code and Codex remote servers, and `lm propose` drafts a proposal.
- One help layout and one model naming scheme across every tool.

## 2026-12-06

- Added `lm agent`, a read-only agent with limits and a check, `lm research` with checked citations, and `lm gpt`.
- `lm net` lets a marked device read, wake and release models.

## 2026-12-03

- The Gemini lane moved to the Gemini 4 models.

## 2026-12-01

- The image kit checks each picture against its request, with workspaces, recipes and a hand check.
- Added HiDream as an optional slow model. Qwen-Image was deleted after it never finished a render.
