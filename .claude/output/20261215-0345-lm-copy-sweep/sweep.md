# lm copy and behaviour sweep (partial)

## Read receipts
- language-quality.md: "A status is a word, a chip, a dot or a number. It is never a sentence that narrates the state in an agent's voice."
- help-guidelines.md: "NOTES are short. Each note is at most two lines at 100 columns."
- git show HEAD: "a key with nothing to do no longer opens a box" (commit 90b7dc9).

## Table
| file:line | before | class | after / why it stays |
|---|---|---|---|
| lib/settings_form.py save step | "Nothing to save" box when nothing differs | A | key does nothing |
| lib/hear-screen-helper.py browse_flow enter | "Nothing to read" box | A | key does nothing |
| lib/hear-screen-helper.py browse_flow voices | box "No voices to recheck ... Press s to add them first" | A | takes the obvious meaning: runs the speaker-label flow (same confirm dialog) |
| lib/download.py pause | "X is not downloading, so there is nothing to pause" | B | "X is not downloading" |
| lib/download.py resume | "there is no paused download of X to resume" | B | "X is not paused" |
| lib/download.py stop (needs yes) | "nothing stopped: stop discards what arrived, so pass --yes (or use pause)" | B | "stop deletes the unfinished data; add --yes" |
| lib/download.py start | "downloading X in the background; lm download shows progress" | B | "downloading X" |
| lib/download.py pause ok | "paused X; what arrived is kept, and lm download resume X continues" | B | "paused X; lm download resume X continues it" |
| lib/download.py clear (needs yes) | "nothing deleted: pass --yes to delete without being asked" | B | "add --yes to delete" |
| lib/download.py stop on finished | "X has finished downloading; lm cache clear X deletes it" | B | "X is finished; ..." (see Needs a decision) |
| lib/verbs.toml notes (help again, deterministic, warm, server restart) | explanatory tails ("so retyping never helps", "Nothing stays loaded on its own", "so retrying is usually enough") | B | cut to the fact |
| settings_form "Not kept", "Saved. One more step"; cache/download needs-yes, guard blocks, net, memory limits | refusals that protect | stays | unchanged |

Counts: A fixed 3, B fixed 10 (strings listed above; 4 verbs.toml notes).
Not swept in full: bin/imagine, bin/see, lib/agent, lib/research, lib/meeting.py, lib/lmnet.py, lib/guard.py, imagine-kit. Only the grep passes for refusal phrases ("leaves it alone", "not started by", "nothing to", "so there is") and every notice()/dialog() call were covered. Those files are UNCONFIRMED as clean.

## Needs a decision
1. lib/rc.py stop: a server started by pm2 or the Codex app answers "left alone: running outside lm rc (pid ...)". Suggest: kill by pid after the same confirm, as download now does. Risk: pm2 restarts it, and it may belong to another app.
2. lib/download.py stop on a finished model refuses and names lm cache clear. Suggest: `stop NAME --yes` on a finished model runs the cache delete, as the d key already does. JSON code already_done must then be dropped for that case.
3. lib/download.py clear on a running download says stop it first. Suggest: stop it, then clear, after the confirm.

## Checks
- probe/fixtures/download-contract.py: 34/34 checks passed
- help-contract.py: 49 screens and 53 pages, every rule held
- settings-contract.py: 605 checks, every one held
- probe/hear/check.py --unit (.venv python): 63/63 passed
- lib/hear-screen.test.py: 20 tests OK
- verbs-drift.py: 832/833, FAIL "-h left logs/ and outputs/ untouched [logs/guard-history.jsonl]". I believe the running guard service wrote that file, not my edit (no guard code touched). UNCONFIRMED: not re-run on a clean tree.
- smoke.sh -- lm download -w: PASS. Not run: smoke for settings and hear browse screens, style/cache/browse/net contracts (UNCONFIRMED). The hear voices fallthrough and the settings save no-op have no new test.

# Part 2 (rest of the suite, three decisions)

## Three decisions (all done)
| Decision | Change | Test |
|---|---|---|
| a. rc stop of another tool's server | lib/rc.py: `stop` takes `--yes`; with no terminal and no --yes refuses `needs_yes` naming pid and parent; else `pm2 stop <name>` (name from `pm2 jlist` by pid or parent pid) or SIGTERM, then waits up to 20 s. New env `LM_RC_PMBIN` (declared in config.sh) | rc-contract.py: three tests replace "left alone" (needs_yes then stop; pm2 stand-in must get `pm2 stop claude-rc` and no kill). Stand-in pgrep now lists only live non-zombie pids |
| b. download stop of a finished model | lib/download.py `stop`: runs `cache.py clear NAME` (its own confirm on a terminal, `--yes` passes through); no terminal and no --yes still `needs_yes` | download-contract.py: old "refuses" check replaced by needs_yes check plus "stop --yes deletes a finished model" via an LM_CACHE_OLLAMA_RM stand-in (records name, removes manifest) |
| c. download clear NAME of a running one | `clear` confirms, then `stop`s it; bare `clear` unchanged; no terminal and no --yes is `needs_yes` | download-contract.py: two new checks |
Also: usage rows and verbs.toml text for stop and clear, `--yes` row on `lm rc`.

## Added checks (item 3)
- settings-contract.py "B5 saving unchanged settings does nothing: no box, no question" (imports settings_form with notice and dialog patched).
- hear-screen.test.py "the voices key on a run with no labels asks about adding them" (heading "Do run 2 over with speaker labels?").
- Not mutation-tested (no revert-and-watch-red run): both are UNCONFIRMED as guards. The hear one asserted a real heading, so it ran the new path.

## Rows per file (A = behaviour, B = copy, 0 = read in full, nothing to change)
| File | Rows | What |
|---|---|---|
| lib/rc.py | A1 | stop takes over others' servers (above) |
| lib/download.py | A2 B8 (part 1 had A0) | decisions b, c; copy in part 1 |
| lib/hear.py | A1 B1 | `again --as voices` on an unlabelled run no longer errors `no_speakers`, it prints "run N has no speaker labels; adding them" and adds them (code kept in the JSON schema only as dead path: no test, UNCONFIRMED). Hint line shortened |
| lib/hear-screen-helper.py, settings_form.py | A3 (part 1) | boxes removed |
| lib/cache.py | B3 | needs_yes text "add --yes to delete"; missing-name error; "still downloading; lm download stop ends it" |
| lib/browse.py | B1 | "no build has X in its name; add the model's name..." |
| lib/guard.py | B1 | not-contained line cut to one short line (the web-check fact kept) |
| lib/ocserve.py | B1 | "serving DIR for 8h" |
| bin/q | B5 | history, again and -c scoping messages shortened |
| bin/see | B4 | clipboard, ocr, mlx schema note, mlx memory refusal (kept, shortened) |
| bin/review | B1 | no-changes line |
| bin/warm | B1 | "server down, nothing resident" |
| bin/lm | B4 | timeline, last, server-down lines |
| bin/_lib.sh | B2 | call-number lines |
| bin/imagine | B2 | half-downloaded model: lecture dropped, command kept; memory refusal shortened |
| imagine-kit/kit.py | B1 | start line |
| lib/verbs.toml | B4 (part 1) + rc/download rows | regenerated with gen-verbs.sh |
| lib/agent, lib/research, lib/lmnet.py, lib/meeting.py, lib/settings.py, lib/propose.py, lib/dictate.py, lib/hear_live.py, lib/settings.toml, bin/hear | 0 | read the message strings: refusals that protect (research scans, net approval and memory, wrong-model names) or already one short line. lmnet's phone-facing plain sentences left as the csync app shows them |

Totals this part: A 4 (rc, download x2, hear.py), B about 30 strings.

## Checks (all run with nice -n 15, one at a time, none skipped for time)
- download-contract 37/37; rc-contract 7 OK; settings-contract 605 held (first run caught my undeclared LM_RC_PM2, renamed LM_RC_PMBIN and declared it; second run clean); help-contract every rule held; style-contract 10 OK; cache-contract 17/17; browse-contract 30/30; agent-contract 40/40; guard-contract 53/53; dictate-contract 8 OK; net-contract (.venv) 51 OK; hear check --unit 63/63 and hear-screen.test.py 21 OK (earlier).
- research-contract: 108 ok, 3 failed: "research with a refused key exits 11", "a bad model and a refused key both clean the staged folder", "an auth failure points at the API key file". All three are lm gemini key-refusal paths (rc=0 where 11 is expected, and one run answered "by the LOCAL big tier"). I touched no gemini or research file (git status), so I believe these predate my work; UNCONFIRMED, not re-run on a clean tree.
- verbs-drift: 832/833 on three runs (start, after the edits, at the end). The one failure repeats every time: "-h left logs/ and outputs/ untouched [logs/guard-history.jsonl]". So it is not a one-off from a running download.
- smoke: lm hear browse PASS (2013 characters). lm q -i (settings form) PASS. lm download -w PASS. lm cache, lm rc and bare lm print and exit (smoke says "no screen"); read their output: fine. lm browse FAIL "screen is blank" at capture: the picker was still on "searching for popular models ...", a network search, so UNCONFIRMED (I only changed one error string in browse.py). `lm settings` has no -i flag; the form is `lm q -i`.

## Needs a decision
- q/lm history, again and -c with no call of yours from this terminal: they say "none from this terminal; --all takes everyone's". Could fall back to everyone's automatically when the caller has no terminal. I left it because "mine" scope is a design of the history tools.
- `lm download stop` with a terminal now relies on cache.py's own confirm, so the question wording there is cache's ("Delete N for good").
- A peer (bfb-feed-4c) asked via claude-ipc whether it may start browsers; that was addressed to whoever measures speed, so I left it unanswered for you.
