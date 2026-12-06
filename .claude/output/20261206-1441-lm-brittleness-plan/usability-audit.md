# lm text lanes: usability audit (2026-12-06)

I tried 22 real tasks on the three text lanes, guessing flags the way the owner would.

- Lanes: `q`, `lm gemini` and the bare `lm "question"` mode.
- Models: the small and sweep local tiers and cloud Gemini. The big and code tiers were never loaded.
- Prior audit for shape: `.claude/output/20261022-lm-usability/audit.md`.
- No repo file was edited.

## Verdict

The complaints are mostly true, but the shape of the problem is narrower than "limited". Both lanes work when you use the right flag. The pain is that the two lanes share ideas and not flag names, and that several silent behaviours turn a good request into a confident wrong answer.

1. Gemini has the flags and `q` does not.
   - `lm gemini` and `lm gpt` both take `-m`, `--effort`, `--system` and `--file`, and they work.
   - `q` has no `--effort`, no `--system` and no way to see its default prompt.
2. The wrong answer that costs the most is `q "read <path> ..."` with an existing file. It invented a heading ("Introduction", real heading "# claude-ipc") and printed no warning, because routing is off when any flag is set or stdin is not a terminal (`bin/q:301`).
3. "Why can't a model reach outside its workspace" has a concrete cause. A plain `lm gemini` call goes through gemini-cli, which refuses paths outside the launch folder, and the wrapper offers no flag to widen it (`lib/gemini:139`). `q` never reads a folder at all.
4. Research is slow and silent.
   - `lm gemini research` took about 9 minutes with no output, then gave the right answer (19) with a source.
   - Three other sessions had research calls running at the same time.
   - There is no `q --research` and no `lm research`. The second one quietly answers from memory.

## Method and limits

My shell has no terminal, so some behaviour that only a person at a prompt sees was not exercised.

- Routing runs only when stdin is a terminal and no flag is set. I forced it with `--route`.
- History scoped to "my terminal" says "none of your calls". I used `--all` and entry numbers.
- The gray stats line, the live step lines and `q again` as a word are terminal-only. They are UNCONFIRMED here.
- About 30 local calls and 17 Gemini calls were made.
- Other sessions share the same histories, so some entry numbers belong to them.

## Tasks

| # | Task | First try | Result | Friction | Smallest fix |
|---|---|---|---|---|---|
| 1 | Pick a Gemini model by short name | `lm gemini -m flash "..."` | Refused, listed three full names | Only exact ids work, so `flash` and `neon` fail | Accept a unique substring |
| 2 | Pick model and effort on Gemini | `lm gemini -m gemini-3.8-flash --effort low "..."` | Worked, 1.8 s. `--effort max` gives a clear error | Default effort is not stated anywhere. `models` does not say which models think. `--json` omits the effort that `lm gpt` reports | Show effort in `--json` and in `models` |
| 3 | Same on a plain call | `lm gemini --json "..."` then again with `--effort` | 7.3 s then 1.8 s. Transport flipped from `cli` to `direct` | Adding `--effort` or `--system` silently drops tools and `@image` and changes the base prompt. Text mode never says | One gray line: model, effort, transport |
| 4 | Set effort on `q` | `q --effort high "..."` | Unknown flag | Gemini and gpt have it, `q` does not | Add `--effort` (or say what to use instead) |
| 5 | System prompt on Gemini | `lm gemini --system "Answer only in French" "..."` | Worked, also from a file | A typo'd path (`--system /nonexistent/x.md`) is sent as the prompt text and answered "Hello!" | Error when the value looks like a path and does not exist |
| 6 | System prompt on `q`, and see the default | `q --system "..."` | Unknown flag. `--raw` drops the prompt but cannot replace it. `q intents ask` ignores `ask` and prints the same list | The only way to change it is to write a TOML in `intents/` | Add `--system S` like gemini, and make `q intents ask` print the prompt |
| 7 | Pick a model on `q` | `q -m gemini ...`, `q -m smal ...` | Both: `model 'x' not available on the server`, exit 11 | The error does not list valid tiers, and `q -m sweep` worked | List `small big code sweep` in the error |
| 8 | File as context | `q --file docs/STATE.md "..."`, `lm gemini --file docs/STATE.md "..."` | Both worked | `q` prints a useful "read 16,000 of 19,100 chars" line. Gemini prints nothing about size | Keep the q line and give gemini the same |
| 9 | Two files at once | `--file a --file b` on both lanes | Both used only the last file, no warning | The first file is dropped silently | Reject a repeat, or concatenate with names |
| 10 | Piped stdin | `printf ... \| q "which row..."`, same on gemini | Both worked with no flag | None. This is the best moment of the audit | Leave it |
| 11 | Ask about another folder | `q "summarize what ~/Code/Claude/claude-ipc does"` | A guess from the folder name, no warning | A folder path is skipped by routing (`bin/q:347`), and `--file <dir>` says `no such file` | Say "that is a folder" and name `review <dir>` or `lm gemini digest <dir>` |
| 12 | Same, with a flag guess | `q --dir ...`, `lm gemini --dir ...` | Unknown flag on both | `digest <dir>` works but there is no short way to ask a question about a folder | Add `--dir` to gemini (pack, then ask) |
| 13 | Gemini reads outside the workspace | `lm gemini --cli "Read /Users/.../README.md ..."` | Refused: outside `/Users/alcatraz627/Code/local-models` | The advice ("launch the CLI from that project") is not an option from `lm`. No `--add-dir` | Pass an include-directories option, or add `--add-dir` |
| 14 | Read a file named in the prompt | `q "read /Users/.../README.md and give its first heading"` | Wrong answer ("Introduction"), no warning | No flag-free path routes when stdin is not a terminal, and any flag also turns routing off (`bin/q:262`). `--route` fixed it | Warn when the prompt names an existing file that was not read |
| 15 | Continue a conversation | `q -c "and redis?"`, `lm gemini -c "..."` | `q -c 4509 "..."` worked. `-c` on gemini is an unknown flag. `lm gemini ask "and postgres?"` ran 126 s and answered a different question | `ask` is a shared per-project session, so my follow-up landed in someone else's thread and used 33 tool calls and 2.2M input tokens | Add `-c` to gemini scoped to this terminal, and keep `ask` for repo sessions |
| 16 | JSON out | `q --json "..."`, then `--format '{"type":...}'` | Envelope fine. Inline schema fails with `no such schema file`. A file works and adds `.data`. `lm gemini --format` is unknown | Same idea, different support, and no typed output on gemini | Accept inline JSON for `--format`, and add it to gemini |
| 17 | See the thinking | `q --think "..."`, `lm gemini --thinking ...` | `q` printed nothing on small and `HTTP 400 from ollama` on sweep. Gemini has no flag, though the direct call asks for thoughts (`lib/gemini-direct.py:88`) | A flag that does nothing, or fails with a raw code, and no trace on gemini | Say "this model has no trace" and add `--think` to gemini |
| 18 | Find the last answer again | `lm find "postgres"`, `lm last`, `q show -1` | `find` works but prints `gemini#18` for ids 1868 and 1869. `lm gemini show 18` opens a July error | The handle is cut off, so the one thing you copy is wrong | Widen the id column |
| 19 | Research | `q --research "..."`, `lm research "..."`, `q --web`, `lm gemini research` | `q --research` unknown. `lm research` ran as a plain question and said "16.x". `q --web` said 19 with sources. `lm gemini research` took about 9 minutes and returned the right answer, 19, with a source URL | The wrong answer has no hint. Gemini research gives no progress without a terminal | Add the verb `research`, and a `--research` alias to q's web route |
| 20 | Recover from an error | `q models` with the server stopped, `q -m sweep --think` | `server down, start: launchctl ...` while `q "..."` starts it by itself. History rows show `[error: server_down]` with a remedy | `models` is stricter than the calls it describes | Let `models` start the server too |
| 21 | Flags on the bare verb | `lm --gemini "..."`, `lm -m sweep "..."` | `-m` worked. `--gemini` printed `q: unknown flag` | The error names `q`, not `lm`. No way to pick a cloud lane from the bare verb | Say `lm`, and suggest `lm gemini` |
| 22 | `q again` as documented | `q again --dry-run` | Unknown flag. `q --again --dry-run --all` worked | The help shows `q again` but without a terminal it is read as a prompt (UNCONFIRMED at a prompt) | Accept both forms in a pipe |

## Flag names that differ for the same idea

| Idea | `q` | `lm gemini` | `lm gpt` |
|---|---|---|---|
| Pick a model | `-m small big code sweep` or an ollama tag | `-m` full model id | `-m` full model id |
| Effort | none | `--effort low medium high` | `--effort` plus `xhigh`, `max` per model |
| System prompt | none (`--raw` removes it) | `--system` text or file | `--system` text or file |
| File as context | `--file`, `--ctx` | `--file` | `--file` |
| Typed JSON | `--format FILE` plus `--json` | none (`--json` is an envelope only) | none |
| See thinking | `--think` | none | none |
| Continue | `-c [N]` | none (`ask` is a session) | none |
| Folder | none | `digest`, `ingest-repo` | none |
| Web | `--web` | `research` | none |

## Top ten fixes, ranked by how often the owner would hit them

1. **Say what ran.** After every call, print one gray line: model, effort and transport.
   - For gemini, transport means CLI or API.
   - It explains rows 3, 7 and 17 and the 4x speed gap, and it is cheap to build.
2. **Give `q` the same three flags as gemini.** Add `--system`, `--effort` and `q intents NAME` printing the prompt. The owner reaches for these on every direct call, and the guess currently fails (rows 4 and 6).
3. **Warn when a path in the prompt was not read.** If the prompt names a path that exists and no context was loaded (no terminal, a flag set, or a folder), print one line and say how to load it. This stops the invented "Introduction" answer (rows 11 and 14).
4. **Let routing run with flags.** `bin/q:262` turns routing off for any flag, so `-m sweep` quietly disables it. Only machine-mode flags should.
5. **Add `--add-dir` (and `--dir`) to gemini.** One flag fixes the outside-workspace complaint (row 13) and the folder question (row 12), and it matches what the owner asked for.
6. **Make `--think` honest.** Print "no trace from this model" or show the trace. Never print nothing or a raw `HTTP 400` (row 17), and add the flag to gemini.
7. **Accept short model names and list the valid ones in every refusal.** Substring match for gemini, and the tier list in `q -m` errors (rows 1 and 7).
8. **Repeat and typo guards.** Reject a second `--file`, and a `--system` path that does not exist (rows 5 and 9).
9. **Fix the truncated handle in `lm find`.** It prints `gemini#18` for a four-digit id (row 18).
10. **Make research a first-class verb.** Add `lm research` and `q --research`, show progress when there is no terminal, and put the default timeout and retry in the help (row 19). Also give gemini a `-c` that does not share a thread with other sessions (row 15).

## What worked and should not change

The errors that name the fix are the best part: `--effort takes low, medium or high, got 'max'`, `ask needs gemini-cli, which cannot take them`, and the `read 16,000 of 19,100 chars` line. Piped stdin without any flag, `lm find`, `q --json` envelopes and `lm gemini watch` also worked first time.

## Sources

- Repo files read: `bin/q` (lines 260-370), `lib/gemini` (lines 77-176, 333-353), `lib/gemini-direct.py` (lines 70-96), `lib/gpt` (help text).
- Help surfaces run: `lm -h`, `q -h --all`, `lm gemini -h --all`, `lm gpt -h --all`, `lm gemini models`, `q models`.
- Histories used: `q history --all`, `lm gemini history --all`, `lm gemini show 1873`, `q show -1 --all`, entries `q#4519`, `q#4523`, `q#4524` and gemini calls 1860 to 1887.
- Prior audit: `/Users/alcatraz627/Code/local-models/.claude/output/20261022-lm-usability/audit.md`.
- Scratch inputs: a one-line system prompt and a JSON schema in the session scratchpad.
