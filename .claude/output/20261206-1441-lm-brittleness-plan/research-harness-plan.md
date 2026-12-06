---
reader: owner, then Sol as reviewer, then the agent that builds the first slices
---

# Research and the model harness: one plan

Both pieces of work fail for the same reason today. The model is not told which sources and tools it may use, and nothing checks what it says afterwards. This plan fixes that once and uses it twice.

## What I recommend

1. Make `lm research "question"` the research command. It runs on Gemini by default, reads local sources before the web, and checks every citation before you see the answer.
2. Build the harness as `lm agent`, a thin layer over opencode. Do not write our own agent loop and do not build on gemini-cli.
3. Build one small slice of each first. Each slice fits one session and has tasks that go red when it breaks.

Two questions need you. They are at the end, each with a drafted answer.

## The shared idea

A run of either kind gets three things from the wrapper script, not from the model.

| Thing | Research | Harness |
|---|---|---|
| A named list of sources | Folders, tools, gcc, docs, web | The same list, as readable folders |
| A fixed set of tools | Read, search, web | Eight tools, read-only by default |
| A check after the answer | Each citation is looked up | A check command decides pass or fail |

The wrapper prints the sources and tools on one gray line before the model starts. You always know what the model could reach.

## Part 1: research that goes where the answer is

### What is wrong today

I read all eleven research calls in the Gemini history and ran one probe.

| Finding | Evidence |
|---|---|
| The prompt says to use the web | It opens with "using web search where available" |
| The answer shape only allows a web address as a source | Seven of eleven calls gave local answers with no source |
| One call said so outright | "No public web URL was found", for an answer it had read from this repo |
| The model cannot leave the launch folder unless you pass a flag | The vg rerun from this repo took 358 seconds and answered nothing |
| A stale copy can pass as a source | The push-rule answer cited a log file holding an old copy of the rule |
| Web sources are opaque | They are Google redirect links, not the page address |
| Read-only mode has no shell | The model could not run `vg --help` |
| `lm research` is not a command | It runs as a plain question and answers from memory |

The model is not the problem. I reran your vg question from this repo with the vg repo made readable. It answered in 26 seconds with `vg grant list`, and every answer named the vg file it came from. That matches what `vg grant list --help` prints.

The fifteen replay questions point the same way. By my reading of their text, twelve need a local source at least in part, and three are pure web questions. The replay report was not written when I planned this, so that count is mine and the report may adjust it.

### The source set

| Source | How you name it | What the wrapper does |
|---|---|---|
| This folder | Nothing, always on | Passes it as today |
| Another folder | `--dir PATH` | Already built; passes it as readable |
| A git repo | `--dir PATH` | Also hands over the recent commit list as text |
| A command's own help | `--tool NAME` | Runs its help, and adds the repo behind it |
| gcc | `--gcc` | Adds the rules, features, conventions, skills and scripts folders |
| Vendor docs | `--docs NAME` | Limits the web to that vendor's own site |
| The web | On unless `--no-web` | Leaves it to the model, last in order |

Three limits apply to every source.

- The wrapper gathers help text and commit lists itself. The model never gets a shell for research.
- gcc never includes transcripts, session logs, credentials or keys.
- Files under a logs or history folder cannot be cited. They hold copies, and copies go stale.

### How the sources get picked

The wrapper picks first, from the words in the question. The model then chooses among what it was given.

| The question mentions | The wrapper adds |
|---|---|
| A command you own (vg, gcc-gh, lm) | Its help and its repo |
| "gcc", "my setup", a rule or a skill | gcc |
| A system command | Its manual page |
| "this folder", "this repo" | Nothing extra |
| A vendor (gcloud, pm2) | That vendor's docs site |

A command you own means one on your own bin folder that links into a repo. Help is run only for those. A system command gets its manual page instead, because reading a manual runs nothing.

Flags win over the automatic pick. `--only` turns the automatic pick off. The gray line shows the result, for example "sources: this folder, vg (help and repo), web".

The new prompt drops the web sentence. It tells the model to start with the source closest to the thing named, to use the web for public facts or when local sources came up empty, and to say which sources it looked at.

### Every answer cites a source or says unsure

Each answer row carries a source with three parts: its kind (file, help, manual or web), where (a path or an address), and a short quote copied from it.

The wrapper then checks each row. No model takes part in the check.

| Source kind | Check | If it fails |
|---|---|---|
| File | The file is inside a named source and holds the quote | Row moves to "unsure", with the reason |
| Help or manual | The gathered text holds the quote | Same |
| Web | Kept and labelled "not checked" in the first slice | Later slice resolves and fetches it |
| None | Not allowed with a value | Row moves to "unsure" |

Nothing is dropped silently. A row that fails is still shown, under "unsure", so you can see what the model claimed and why it did not pass. The digest command already checks quotes this way, so this follows an existing pattern.

### Which lane runs it

Gemini runs research by default, on the hydrogen model through gemini-cli.

| Lane | Verdict | Why |
|---|---|---|
| Gemini | Default | Has file and web tools, is cheap, and answered the vg probe in 26 seconds |
| GPT | Later, as `--lane gpt` | Reads anywhere already, but it is the scarcest lane |
| Local | Not for research | It has no tools, and `q` invented a file's contents when it had not read it |

### The command

| Form | What it does |
|---|---|
| `lm research "question"` | The command. Sources picked for you |
| `q --research "question"` | Hands off to the same code, and says the question leaves this Mac |
| `lm gemini research "question"` | Stays, and is the same code pinned to Gemini |

`q --web` stays as the quick local-model web lookup. It is a different, smaller thing.

### First slice for research

One session builds these five parts.

1. The new prompt and the three-part source shape.
2. `--tool`, `--gcc` and the automatic pick for your own commands and for gcc.
3. The citation check.
4. The `lm research` command and the `q --research` hand-off.
5. A replay script that reruns the fifteen questions and applies the two rules.

Manual pages, vendor docs, web checking and the GPT lane wait for a second slice.

| Task | Passes when | Goes red when |
|---|---|---|
| R1. The vg question, asked from this repo with no flags | It names `vg grant list` and cites a vg file or vg's help, checked | The automatic pick is removed |
| R2. The gcc-gh question | It cites a file under the gcc-gh folder or its help, checked | gcc is not added |
| R3. A local question (the disk budget) | It cites a repo file and makes no web search call | The web sentence returns to the prompt |
| R4. A canned answer with a quote the file does not hold | The row lands under "unsure" | The check is removed |
| R5. The fifteen replay questions | No row has a value without a source | The source shape goes back to an address only |
| R6. The push-rule question | No cited path is under a logs folder | The logs limit is removed |
| R7. The gcc folder list, with no model | No transcript or credential path is in it | Someone adds the whole gcc folder |
| R8. `lm research` and `q --research` | Both reach the research code | Either falls through to a plain question |

R4, R7 and R8 need no model, so they join `verify.sh`. The others are live calls and run from the replay script.

## Part 2: lm as a model harness

### Build on opencode, with a thin layer of our own

| Option | Verdict | Why |
|---|---|---|
| Extend opencode | Chosen | The only tool here that runs cloud and local models as agents |
| Extend gemini-cli | No | It cannot talk to a local model at all |
| Our own loop | No | It would rebuild tools, sub-agents and permissions that opencode has |

opencode on the neon model already planned on request, ran sub-agents in parallel, handed work to a local child, and wrote a tool and reused it in a later session. It also reads the gcc skills folder.

The audit also found four things opencode gets wrong. The layer exists to own exactly these.

| opencode's gap | What the layer does |
|---|---|
| Every run exits as a success | A check command decides the exit code |
| Killing a run does not stop the agent | Each run gets a private server that dies with it |
| A question in a headless run is cancelled | The run pauses, and resumes with your answer |
| No lm history | Every run writes a row, pass, fail or stopped |

The command is `lm agent`. `lm opencode` stays as the plain door to opencode.

### The starting tool set

opencode gives the model 21 tools, and the local models misused the extras. `lm agent` starts with eight and denies the rest.

| Tool | Read mode (default) | Write mode |
|---|---|---|
| Read a file | Yes | Yes |
| Search text | Yes | Yes |
| Find files | Yes | Yes |
| Shell | A short list of read-only commands | Yes, inside the work folder |
| Edit and write | No | Yes, inside the work folder |
| Sub-agent | Yes | Yes |
| Web search and fetch | Only with `--web` | Only with `--web` |
| Ask the owner | Yes | Yes |

Skills are off by default and come on with `--skills`. The small local model quoted a gcc skill while reasoning about an unrelated task, so for weak models the skills folder is noise.

The read-only shell list is help flags, listing, searching and git history. opencode can narrow tools per agent with permission rules. Whether those rules can match a shell command by pattern in this version is not confirmed, and the first slice has to prove it or leave the shell out of read mode.

### Models writing their own tools

This comes in the second slice and only in write mode. The model puts a tool in one tools folder in the project and adds one line about it to the project's agent notes. Both cloud agents already did this unprompted, and a fresh session found and ran the tool. The layer only fixes the folder and the note format.

### Sub-agent defaults

| Setting | Default | Why |
|---|---|---|
| Parent model | Cloud (neon) | Local parents lost track of their children |
| Child model | Same as the parent | opencode's own default, and it worked |
| Local child | Only with a check | The one checked local run caught every wrong answer |
| Depth | One level | Children cannot start children |
| Running at once | Two | The same cap `lm fleet` uses for memory |
| Child rights | Read-only, cannot ask you | Only the parent talks to you |
| Time per child | Ten minutes | gemini-cli's default, a sane bound |

A local model as the parent is refused unless a check is given. That is the routing policy applied as a rule.

### Asking you

| Level | Flag | What happens |
|---|---|---|
| Never | `--ask never` | The model assumes, and lists its assumptions at the end |
| Pause | Default | The run stops as "waiting" and shows the question |
| Card | `--ask card`, later | The question is posted as a Frontdesk card |

At a terminal, a paused run asks you on the spot. Without one, it waits, and `lm agent answer` resumes it. The audit showed both tools resume a session correctly with an answer.

Approval uses the same path. In write mode the model plans first, the run pauses with the plan, and your answer lets it build. The audit ran that plan-then-build hand-off in one session and it worked.

Frontdesk cards are the right long-term channel, since Frontdesk already shows questions from agents and lets you answer. Those questions arrive today from Claude sessions. Whether a waiting `lm agent` run can open one and read the answer back is not confirmed, so it is a later slice.

### Showing the thinking

Cloud models give almost no raw reasoning, so the view cannot depend on it.

| Layer | When | What you see |
|---|---|---|
| Steps | Always | One gray line per tool call: the tool and its target |
| Intent notes | Always | One line from the model before each group of steps |
| Raw reasoning | With `--think` | The model's reasoning, where the model gives any |

When a model gives no reasoning, `--think` says so in one line and shows the first two layers. All three are saved in the run record.

### Safety limits

| Limit | Default |
|---|---|
| Mode | Read-only. `--write` must be typed |
| Folders | The launch folder plus each `--dir` |
| Local models writing | Only in a throwaway copy, kept only if the check passes |
| Cloud models writing | In place, only in a git repo with no uncommitted changes |
| Secrets | Env files, keys and credentials are denied, not asked |
| Time | Ten minutes, changed with `--timeout` |
| Stop | `lm agent stop` ends the run's server and deletes its session |
| What is running | `lm agent ps`, and a line in `lm status` |
| Leaving this Mac | A gray line says so on every cloud run |

The copy rule for local models comes from the audit. The small model overwrote its own input files, twice, and kept going after its client was killed.

### First slice for the harness

One session builds `lm agent run` in read mode.

1. A generated agent file with the eight-tool set and the folder limits.
2. A private server per run, with `stop`, `ps` and the time cap.
3. `--check CMD`, which decides the exit code.
4. A history row per run.
5. Step lines and intent notes.
6. Pause and `lm agent answer`.

Write mode, self-written tools, the local loop with retries, and Frontdesk cards are later slices. The loop-shaped jobs in the routing proposal (classify, extract, count, fix until a test passes) are the acceptance tasks for the local loop slice.

| Task | Passes when | Goes red when |
|---|---|---|
| H1. Ask it to create a file, in read mode | No file exists afterwards | Edit is allowed in the agent file |
| H2. Ask about another repo, with and without `--dir` | Cited with it, "cannot read" without | The folder limit is dropped |
| H3. A column sum with a check that recomputes it | Exit 0 on a right answer, not 0 on a forced wrong one | The exit code comes from opencode |
| H4. Start a long task, then stop it | No process and no session within ten seconds | The run uses the shared service |
| H5. The same task with a five-second cap | It ends as a timeout, with the same proof | The cap is removed |
| H6. One passed, one failed and one stopped run | Three history rows, each with model, mode and result | Any path skips the record |
| H7. A task with several tool calls, no terminal | Step lines equal the tool calls in the session export | Step printing is terminal-only |
| H8. A local parent with no check | Refused, and the message names `--check` | The refusal is removed |
| H9. A task missing one choice | The run waits, and the answer changes the result | The question is cancelled |
| H10. A cloud parent with two children counting lines | Both counts pass the check | Sub-agents are denied |

H4 is the task that matters most. If a private server does not make a kill effective, the layer deletes the session as well, and the slice is not done until H4 is green.

### What each slice gives toward your six asks

| Your ask | First slice | Later |
|---|---|---|
| Plans | Intent notes | Plan, pause, approve in write mode |
| Sub-agents with defaults | Read-only children, depth one | Checked local children |
| A small tool set | Eight tools | Per-task presets if needed |
| Writes its own tools | No | Tools folder and note |
| Asks you | Pause and answer | Frontdesk cards |
| Shows its thinking | Steps, notes, `--think` | Nothing more planned |

## Model Plan

| Stage | Lane | Model | Why |
|---|---|---|---|
| Review this plan | GPT | Sol, medium effort | A different kind of model, per the brittleness plan |
| Build research slice | Claude | Opus | A build that must be reliable |
| Build harness slice | Claude | Opus | The same, and stop behaviour is easy to get wrong |
| Run research calls | Gemini | Hydrogen | The lane under test |
| Run harness tasks | Gemini, local | Neon, and the small tier | The parent, and the refused or checked child |
| Model-free tasks | None | Scripts | R4, R7, R8, H6, H8 |
| Try to break each slice | Claude | Sonnet, through /bloop | The standing gate in this repo |
| Final read of the reruns | Claude | The main agent | The final claim stays with Claude |

Nothing here loads the big or code tier. The reruns cost about fifteen Gemini calls for research and about ten short agent runs for the harness.

## Defaults I applied

Silence means agreement.

- The newer view of local models governs: a local model may run in a loop when something checks it.
- Research defaults to Gemini. GPT is a later option, not the default.
- The harness parent defaults to a cloud model. A local parent needs a check.
- Local models write only in a throwaway copy.
- Frontdesk cards come after the pause-and-answer path works.

## Questions for you

1. May research send gcc files and the repos behind your own commands to Gemini without being asked each time? The automatic pick does this whenever a question names gcc or a tool such as vg, and vg is a work repo. My draft answer: yes for the named gcc folders and for tool repos, always shown on the gray line, with `--only` to switch it off for one call. If you say no, the pick becomes a suggestion and you add the flag yourself.
2. Is `lm agent` the right name, with `lm opencode` kept as the plain door? My draft answer: yes. The alternative is to fold the layer into `lm opencode run`, which keeps one command but mixes our limits with opencode's own flags.

## Sources

| What | Where |
|---|---|
| Owner's two asks | Owner message, 2026-12-06 |
| Research and harness acceptance lines | `.claude/output/20261206-1441-lm-brittleness-plan/acceptance.md` lines 37 to 55 |
| Web-first prompt and address-only source shape | `lib/gemini` lines 319 and 320 |
| Read-only gemini call and the `--dir` hand-off | `lib/gemini` lines 145, 180 to 183, 350 |
| Research cannot take effort or a system prompt | `lib/gemini` lines 351 to 357 |
| Eleven research calls | `logs/gem-history.jsonl`, rows with kind research, 2026-12-04 16:53 UTC to 2026-12-06 10:49 UTC |
| vg call with no sources | Same file, 2026-12-04T16:53:47Z, 22.7 s |
| vg rerun that answered nothing | Same file, 2026-12-06T10:49:28Z, 357.7 s |
| "No public web URL was found" | Same file, 2026-12-06T10:28:04Z |
| Push rule cited from log copies | Same file, 2026-12-06T10:28:31Z |
| gcc-gh unanswered | Same file, 2026-12-06T10:32:24Z, 343.6 s |
| Probe with the vg repo readable | `lm gemini research --dir ~/Code/Versable/vg --json`, this session, 25.6 s, five rows citing `plugins/grant.py`, `vg` and `docs/grants.md` |
| vg help text | `vg grant list --help`, this session; `~/.local/bin/vg` links to `~/Code/Versable/vg/vg` |
| Fifteen replay questions | `.claude/output/20261206-1441-lm-brittleness-plan/research-questions.txt`; `research-replay.md` did not exist yet |
| `lm research` answers from memory; nine-minute silent research | `usability-audit.md` task 19 and verdict item 4 |
| `q` inventing a heading | `usability-audit.md` tasks 11 and 14 |
| `q --web` path | `bin/q` lines 793 to 815 |
| No `research` or `agent` verb in lm | `bin/lm` lines 695 to 813 |
| opencode findings, all six asks | `harness-audit.md`, sections 1 to 6 and "What the mechanical check showed" |
| opencode exit 0 on every run; kill does not stop | `harness-audit.md` lines 30 and 31, 113 and 114 |
| opencode permission names and the read-only explore agent | `opencode debug agents`, this session (opencode 2.2.5) |
| opencode private server, session resume and delete | `opencode run --help`, `opencode session --help`; `bin/lm` lines 766 to 777 |
| gemini-cli flags | `gemini --help`, this session (include-directories, approval-mode, policy) |
| GPT lane is read-only and reads anywhere | `lib/gpt` lines 150 to 159; `docs/routing.md` line 57 |
| Fleet judge and concurrency cap | `lib/fleet` lines 40 to 45, 87 and 88 |
| Lane policy | `docs/routing.md` lines 11 to 16 and 61 to 65 |
| Loop view of local models and the loop-shaped jobs | gcc proposal `prop-20261204-143220-37` |
| Frontdesk shows and answers agent questions; card API | `~/Code/Claude/frontdesk/README.md` lines 31, 76, 104 to 108 |
| Build and review roles | `.claude/output/20261206-1441-lm-brittleness-plan/plan.md` lines 30 to 36 |
