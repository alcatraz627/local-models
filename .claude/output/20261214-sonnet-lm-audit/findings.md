# Audit of the 12 December lm work (Sonnet 5.5, commits 7e3f721 to cedd689)

Scope: `lm cache`, `lm download`, `lm browse`, the settings boxes, the loaded speech model, and the code-tier switch. Every changed source file was read. Each defect below was first shown by a failing check or a live run, then fixed.

**Verdict:** the structure is sound and follows the suite's patterns: one test file per tool, stand-ins for every store, the shared help renderer, registry entries. The weak spot is what happens with two of something, or when something is slow or down.

## Defects, worst first

| # | What went wrong | Where | Shown by | Fix |
|---|---|---|---|---|
| 1 | `lm opencode` with no `-m` failed: the code tier moved to a new tag and the old model was deleted, but opencode's own config still named it | `bin/lm`, opencode arm | live run: `model 'qwen3.6:35b-a3b' not found` | lm always names the model; also in `lm opencode serve`; the config updated |
| 2 | `lm download stop A` deleted the part files of B, which was paused | `lib/download.py` `stop` | new check, red before | files stay while another Ollama download is unfinished, and the reply says so |
| 3 | The speech server did not answer while it read a recording, so status said nothing was loaded and the hourly job could start a second one over it | `lib/hear_serve.py` `serve` | new check, red before | calls are answered on their own threads; recordings stay on the model's thread |
| 4 | A model site that failed was shown as "no local build" | `lib/browse.py` `builds_of` | new check, red before | "size not read" |
| 5 | `lm download stop` on a finished download reported that it had deleted unfinished data | `lib/download.py` `stop` | new check, red before | refused, pointing to `lm cache clear` |
| 6 | Refusals under `--json` were plain text in `lm download` and `lm cache`; `clear` had no `--json` | both | new checks, red before | JSON everywhere |
| 7 | The undo line after giving a model a job reset to the default, not to what you had | `lib/browse.py` `act` | read | names the previous value |
| 8 | Code chose its path by searching an error's wording | `lib/modelinfo.py` `online` | read | the error carries `missing` |
| 9 | Six variables were read but not declared in `config.sh`, against the repo's convention | `download`, `cache`, `browse` | new check | declared, and checked from now on |
| 10 | `warm auto -h` ran the job instead of explaining it | `bin/warm` | new check, red before | prints help |
| 11 | Three docs still named the old code model, one the wrong small model | `docs/` | new check | fixed, and checked from now on |
| 12 | `lm download search` signed its messages "lm browse" | `lib/browse.py` | new check, red before | fixed |

One check had a name it did not test: "a model whose sizes cannot be read" used a model whose sizes could be read. That is how 4 got through.

## Left as it is

- A bare `lm cache clear` treats a model you downloaded but gave no job as unused. It lists everything and asks first, and the download says so.
- A download retries five times on every error, a wrong name included. It costs about 20 seconds.
- `lint.py` reported two findings on `lib/download-screen`. Both were false: the screen does read its list first, and its repeating `load:` is the once-a-second refresh. The lint was corrected.
- Not looked at: the picker and the live screen on a real terminal. Their tests and the smoke suite pass.

## Result

`bash scripts/verify.sh`: 75 passed, 0 failed.
