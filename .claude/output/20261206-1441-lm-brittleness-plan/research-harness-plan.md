---
reader: owner, then Sol as reviewer, then the agent that builds the first slices
---

# Research and the model harness: one plan

Both pieces of work fail for the same reason today. The model is not told which sources and tools it may use, and nothing checks what it says afterwards. This plan fixes that once and uses it twice.

This version answers Sol's sixteen findings and folds in the replay of fifteen research questions. The response table is in `sol-review-research-harness-response.md` in this folder.

## What I recommend

1. Make `lm research "question"` the research command. It runs on Gemini by default and reads local sources before the web. It checks every file and help citation before you see the answer, and marks web citations "not checked" until the second slice.
2. Move gemini-cli from Homebrew to npm in the first research slice. Homebrew disables its formula on 18 December.
3. Build the harness as `lm agent`, a thin layer over opencode that drives its own private opencode server. Do not write our own agent loop and do not build on gemini-cli.
4. Build one small slice of each first. Each slice fits one session and has tasks that go red when it breaks.

Two questions need you. They are at the end, each with a drafted answer.

## The shared idea

A run of either kind gets three things from the wrapper script, not from the model.

| Thing | Research | Harness |
|---|---|---|
| A named list of sources | Staged copies of named files | The same list, as readable folders |
| A fixed set of tools | Read, search, web | Eight tools, read-only by default |
| A check after the answer | Each citation is looked up | A check command and the run's own result decide |

The wrapper prints the sources and tools on one gray line before the model starts. You always know what the model could reach.

## Part 1: research that goes where the answer is

### What is wrong today

The replay of fifteen questions is now in. Nine answers were right or mostly right, one was plausible, one was half right, and four were wrong or empty.

| Finding | Evidence |
|---|---|
| The prompt says to use the web | It opens with "using web search where available" |
| The answer shape only allows a web address as a source | Every local answer in the replay came back with no source |
| The model cannot reach gcc or another repo | The wrapper grants only the launch folder, and no gemini-cli setting adds more |
| The vg question went to the wrong product | The rerun took 358 seconds, found no vg answer, and offered Google's PAM grants command |
| Stale copies pass as sources | The push-rule and cron answers cited old copies of the rules in this repo's logs |
| Ignoring a file in git does not stop a read | Those log files are ignored by git, and the model read them anyway |
| Web sources are opaque | Four of the six web answers cited Google redirect links |
| Long web questions time out | Two questions hit the 630-second cap twice, and fifteen at once timed out four |
| Read-only mode has no shell | The model could not run `vg --help` or `gcc-gh --help` |
| `lm research` is not a command | It runs as a plain question and answers from memory |

The model is not the problem. I reran your vg question from this repo with the vg repo made readable. It answered in 26 seconds with `vg grant list`, and every answer named the vg file it came from.

Most questions need a local source. By the replay's own table:

- Thirteen of the fifteen need a repo, gcc, a manual page or a command's help, at least in part.
- Two are pure web questions: the antigravity CLI and the Chrome setting.
- Four right answers missed a better local source, such as gcc's ports ledger and its usage tools.

### The source set

Every source reaches the model as a staged copy, never as a whole folder tree.

1. The wrapper copies the allowed files into a private folder for the run.
2. It starts gemini-cli in that folder.
3. It maps each cited path back to the real one.

A folder tree holds more than its name says. The gcc scripts folder holds about seventy JSONL files, some cut from real session transcripts and tracked in git.

| Source | How you name it | What the wrapper stages |
|---|---|---|
| This folder | Nothing, always on | Its git-tracked files, minus logs and outputs |
| Another folder | `--dir PATH` | Its git-tracked files, through the same filter |
| A git repo | `--dir PATH` | Also its recent commit list, as text |
| gcc | `--gcc`, or picked | Rules, features, conventions, skills and scripts, filtered file by file |
| A command's static help | Picked, or `--tool NAME` | Its README, docs or generated man page, never by running it |
| A command's live help | `--tool NAME`, allow list only | The output of its help flag |
| A system command | Picked | Its manual page, read as a file (second slice) |
| Vendor docs | `--docs NAME` | Limits the web to that vendor's site (second slice) |
| The web | On unless `--no-web` | Nothing. `--no-web` removes the web tools from the run |

Four limits apply to every source.

- The filter works on files, not on folder names. It drops logs, histories, transcripts, session files, env files, keys and credentials by extension, by name, and by a scan for key-shaped strings.
- No command runs unless you name it with `--tool` and it is on the allow list. Help text otherwise comes from a static source.
- Files under a logs or history folder cannot be cited, even from a folder you named.
- Under `--no-web` the web tools are removed from the run, not just discouraged in the prompt.

### How the sources get picked

The wrapper picks first, from the words in the question, using a fixed table of the commands you own.

It does not follow links or ask git where a command lives, because both give the wrong answer here. `lm` on your path is a small launcher script, not a link. Git puts `gcc-gh` in the whole gcc folder, logs and all.

| The question mentions | The wrapper adds |
|---|---|
| `lm`, `q`, `see` or `warm` | This repo's capabilities doc and man pages |
| `gcc-gh`, or another gcc command | Its own gcc folder and its guide, through the gcc filter |
| "gcc", "my setup", a rule or a skill | gcc, through the filter |
| A command from a repo under ~/Code/Versable, such as vg | Nothing. The gray line suggests the `--dir` flag to add |
| "this folder", "this repo" | Nothing extra |

Work repos under ~/Code/Versable are never picked automatically. You add `--dir` yourself, and the gray line shows the exact flag:

> vg lives in ~/Code/Versable/vg; add --dir ~/Code/Versable/vg to read it

gcc and your personal repos are picked automatically, but only through the file filter, and only while its check passes.

Flags win over the automatic pick. `--only` turns the automatic pick off. `--dry-run` prints the source set, the staged file count and any gathered help without calling a model. The gray line shows the result, for example "sources: this folder, gcc (412 files), web".

The new prompt drops the web sentence. It tells the model to start with the source closest to the thing named, to use the web for public facts or when local sources came up empty, and to say which sources it looked at.

### Running a command's help

Research never runs a command's help on its own. Sol showed why: `vg` loads its config and runs plugin code from your config folder before it reads `--help`. A plain question about vg would run code on this Mac.

Help comes from a static source by default: the repo's README or docs, its generated man page, or the system manual. When you name a command with `--tool`, the wrapper runs its help flag only if the command is on the allow list.

A command joins the allow list only after someone reads its source. Its help must print before it loads any user config or plugin folder, and before any network call.

Each entry records the file and line where help returns. The list lives in the repo next to the wrapper.

| Command | On the list | Why |
|---|---|---|
| `lm`, `q`, `see`, `warm` | Candidates, proved in the slice | Their help is rendered from this repo's own verb registry |
| `gcc-gh` | Candidate, proved in the slice | It handles help before any GitHub call |
| `vg` | No | It loads config and plugins before reading `--help`. Its docs folder is the static source |
| Anything else | No | A static source or its manual page instead |

### Every answer cites a source or says unsure

Each answer row carries a source with three parts: its kind (file, help, manual or web), where (a path or an address), and a short quote copied from it.

The wrapper then checks each row on its own. No model takes part in the check.

| What is checked | Check | If it fails |
|---|---|---|
| A file source | It is a staged file, not under logs, and holds the whole quote | Row moves to "unsure", with the reason |
| A help or manual source | The gathered text holds the whole quote | Same |
| The value | Its command, flag or number appears in the quote | Same |
| A value with nothing to compare | No command, flag or number in it | Row is marked "quote found, claim not checked" |
| A web source | Kept and labelled "not checked" in the first slice | A later slice resolves and fetches it |
| No source | Not allowed with a value | Row moves to "unsure" |

Nothing is dropped silently. A row that fails is still shown, under "unsure", so you can see what the model claimed and why it did not pass.

This check is stricter than the digest check.

| | Digest check | Research check |
|---|---|---|
| What it looks for | The first 60 characters of a quote | The whole quote |
| Where | Anywhere in the corpus | In the named file |
| A mix of hits and misses | Passes | Each row is judged on its own |

It still cannot tell a true sentence from a false one that reuses the quote's words. The live tasks below cover that with questions whose answers are known.

### Which lane runs it

Gemini runs research by default, on the hydrogen model through gemini-cli.

| Lane | Verdict | Why |
|---|---|---|
| Gemini through gemini-cli | Default | Has file and web tools, is cheap, and answered the vg probe in 26 seconds |
| GPT | Later, as `--lane gpt` | Its read-only mode reads any folder, so it cannot keep to the staged set |
| Local | Not for research | It has no tools, and `q` invented a file's contents when it had not read it |

### When the gemini-cli formula is disabled

Homebrew marks the gemini-cli formula to be disabled on 18 December 2026, and names Google's antigravity CLI as the replacement. What that means here:

- The installed copy stays, but it can no longer be installed or upgraded. It is 0.66.0, and npm already has 0.72.0.
- The same package is still published on npm and is not marked deprecated.
- The formula itself installs gemini-cli from npm, so npm is the same program.

The fallback runs in three steps.

1. In the first slice, install gemini-cli from npm and remove the Homebrew copy. The wrapper finds `gemini` on a fixed path and writes that path and the version into every history row. Research keeps its tools.
2. If Google stops serving gemini-cli itself, research moves to the direct API. The API key used here keeps working through Google's transition.
3. The antigravity CLI is already installed as `agy`. It becomes a candidate only after a probe shows a read-only headless mode, a folder list and web search.

The direct-API step changes less than it seems. The wrapper already stages the source set, so it packs the staged files into the prompt, and the citation check stays the same. The direct API has no web tool in this repo yet, so that path runs as `--no-web` until one is built.

GPT is not the fallback for the automatic path, because it reads any folder on this Mac, including work repos.

### The command

| Form | What it does |
|---|---|
| `lm research "question"` | The command. Sources picked for you |
| `q --research "question"` | Hands off to the same code, and says the question leaves this Mac |
| `lm gemini research "question"` | Stays, and is the same code pinned to Gemini |

`q --web` stays as the quick local-model web lookup. It is a different, smaller thing.

The registry and help move with the command.

- In the verb registry, `research` stops being an alias of `gemini` and gets its own entry. `agent` gets one too.
- The generated completions, man pages and capabilities block are rebuilt, and the registry drift test must pass.
- The help lines in `lm` and the capabilities doc that show `lm gemini research` are updated.

The JSON result changes shape. `--json` returns these fields:

| Field | What it holds |
|---|---|
| `ok` | Whether the call ran |
| `answers` | Each row's item, value, source and check result |
| `unsure` | What the model could not establish |
| `sources` | What was staged for the run |
| `counts` | Rows checked, unsure and not checked |
| `text` | The raw model reply, as today |

Nothing in this repo or in gcc parses the old research `text`. Only help lines and one usage-contract line name the command.

### First slice for research

One session builds these seven parts.

1. The new prompt, the three-part source shape and the new JSON shape.
2. Staging with the file filter, the fixed command table, the Versable rule and `--dry-run`.
3. `--gcc`, `--dir` through staging, `--no-web`, and `--tool` with its allow list.
4. The citation check.
5. `lm research`, the `q --research` hand-off and the registry entries.
6. gemini-cli moved to npm.
7. A replay script that reruns the fifteen questions, two at a time, against the replay's table of where each answer lives.

Manual pages, vendor docs, web checking and the GPT lane wait for a second slice.

| Task | Passes when | Goes red when |
|---|---|---|
| R1. The vg question, no flags, dry run | No Versable path is staged, the gray line names the `--dir` flag, and nothing ran | A Versable repo is picked automatically |
| R2. The gcc-gh question | A row cites a file in gcc-gh's folder or its guide, checked, and names `gcc-gh status` | gcc is not staged. The replay's answer was null |
| R3. Three local questions from the replay | No web tool call in any stream, and each cites a repo file, checked | The web sentence returns to the prompt |
| R4. Six canned rows, no model | Five bad rows land under "unsure" and the good row passes | Any part of the check is removed |
| R5. The fifteen replay questions | Every value has a source, and eleven of the thirteen local ones cite the expected place | The source shape goes back to an address only |
| R6. The push-rule question | It cites the gcc git rule, checked, names `approve push`, and cites nothing under logs | gcc is not staged, or logs are staged |
| R7. The gcc staged list, no model | The deny scan finds nothing in the staged files | The filter is removed. The raw folders fail it today |
| R8. Entry points, no model | Both reach research, and help, the drift test and the JSON shape pass | Either falls through, or `research` aliases `gemini` again |
| R9. The vg question with `--dir` | It names `vg grant list` and cites a vg file, checked | `--dir` stops reaching the staged set |
| R10. The Chrome question with `--no-web` | No web tool call in the stream | The web tools are left in |
| R11. Command stand-ins, no model | A plain run executes no command, and `--tool vg` is refused | Help runs automatically again |
| R12. The backend, no model and live | `gemini` is the npm copy, and history rows carry its path and version | The Homebrew copy is still the one in use |

Some tasks need more detail to be sure they fail when the thing is broken.

| Task | The detail |
|---|---|
| R3 | First run the three questions on the old prompt and record its web calls. If it made none, this task cannot go red, and the report says so |
| R4 | The bad rows: a missing quote, a quote from another file, one under logs, one cut at 60 characters, and a real quote without the value's command |
| R5 | The replay's "where the answer lives" column is the fixture, and an empty answer is a miss. The two long web questions are timed separately |
| R5, vg | Passes when it lands under "unsure" with the `--dir` suggestion, not a Google product |
| R7 | Scans extensions (jsonl, log, env, pem, key), names (transcript, session, history, credential, secret) and key-shaped strings |
| R7, raw | Must also go red on the raw five gcc folders, which hold transcript-cut fixtures today |
| R11 | Stand-in `vg`, `gcc-gh` and `lm` commands on the path write a marker file when run |
| R12 | With `gemini` missing from its fixed path, research exits 11 and names the npm install command |
| R12, live | The three local questions run through the npm copy |

The six checks that need no model join `verify.sh`. The others are live calls and run from the replay script.

Each research acceptance line has a task here.

| Acceptance line | Task |
|---|---|
| Research no longer pushes the model to the web | R3 |
| Research reads past the current folder when asked | R9 |
| Every answer names its source or says unsure | R5 |
| The vg question is answered from vg's code or docs, cited | R9, with `--dir`, since work repos are not picked automatically |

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
| All 19 audit runs exited as a success | The check, a nonempty answer and opencode's own exit code decide together |
| Killing a run does not stop the agent | Each run gets a private server that dies with it |
| A question in a headless run is cancelled | The layer runs its own client, so the question stays open |
| `lm opencode` logs only time, folder, duration and exit code | Every run writes a row with model, mode, check and result |

The command is `lm agent`. `lm opencode` stays as the plain door to opencode.

### The private server

Each run gets its own opencode server, started by the layer and stopped with the run. Two things about it are settled in the first slice.

Where its state lives:

1. The first try is a private data folder per run, given the Google key from the same file `lm gemini` uses.
2. opencode keeps provider keys in its own database. If the key cannot be put there without an interactive login, the run uses your normal store instead.
3. In that case the layer deletes only its own session, by its id.

What it loads: none of your opencode plugins, MCP servers or inherited config. Each of those can run or change things outside the limits, which is why the GPT launcher turns them off too. The server password and the key never reach a log, a history row or the screen.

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

Two limits need the layer's own rules.

- Outside folders. opencode lets agents read them by default, so the layer denies every outside folder except each `--dir`.
- The shell. It runs with your user's rights, so the read-only list holds only commands that cannot write: help flags, listing, searching and git history.

Whether opencode's permission rules can match a shell command by pattern in this version is not confirmed. The first slice has to prove it or leave the shell out of read mode.

Skills are off by default and come on with `--skills`. The small local model quoted a gcc skill while reasoning about an unrelated task, so for weak models the skills folder is noise.

### Models writing their own tools

This comes in the second slice and only in write mode. The model puts a tool in one tools folder in the project and adds one line about it to the project's agent notes. Both cloud agents already did this unprompted, and a fresh session found and ran the tool. The layer only fixes the folder and the note format.

### Sub-agent defaults

| Setting | Default | Why |
|---|---|---|
| Parent model | Cloud (neon) | Local parents lost track of their children |
| Child model | Same as the parent | opencode's own default, and it worked |
| Local child | Only with a check | The one checked local run caught every wrong answer |
| Depth | One level | Children cannot start children |
| Running at once | Two | A cautious start, the same as `lm fleet`'s default |
| Child rights | Read-only, cannot ask you | Only the parent talks to you |
| Time per child | Ten minutes | gemini-cli's default. The layer ends a child session past it |

A local model as the parent is refused unless a check is given. That is the routing policy applied as a rule.

### Asking you

| Level | Flag | What happens |
|---|---|---|
| Never | `--ask never` | The model assumes, and lists its assumptions at the end |
| Pause | Default | The run stops as "waiting", with the question still open on its server |
| Card | `--ask card`, later | The question is posted as a Frontdesk card |

opencode's own headless client cancels a pending question and tells the model to carry on with assumptions. So the layer talks to the private server with its own client and leaves the question open.

- At a terminal, a paused run asks you on the spot.
- Without one, it waits, and `lm agent answer` answers that same question.
- A waiting run keeps its server for at most a day. Then it is stopped and recorded as expired.

The audit showed a resumed gemini-cli session taking an answer. It did not show opencode keeping a question open, so the first slice has to prove it. If it cannot, pause leaves the first slice and its task stays red in the report.

Approval uses the same path. In write mode the model plans first, the run pauses with the plan, and your answer lets it build. The audit ran that plan-then-build hand-off in one session and it worked.

Frontdesk cards are the right long-term channel, since Frontdesk already shows questions from agents and lets you answer. Those questions arrive today from Claude sessions. Whether a waiting `lm agent` run can open one and read the answer back is not confirmed, so it is a later slice.

### Showing the thinking

Cloud models give almost no raw reasoning, so the view cannot depend on it.

| Layer | When | What you see |
|---|---|---|
| Steps | Always | One gray line as each tool call finishes, printed during the run |
| Intent notes | Always | One line from the model before each group of steps |
| Raw reasoning | With `--think` | The model's reasoning, where the model gives any |

opencode reports a tool call when it finishes, so a step line appears at the end of its step, not the start. When a model gives no reasoning, `--think` says so in one line and shows the first two layers. All three are saved in the run record.

### Safety limits

| Limit | Default |
|---|---|
| Mode | Read-only. `--write` must be typed |
| Folders | The launch folder plus each `--dir`. Outside folders are denied |
| Local models writing | Only in a throwaway copy, kept only if the check passes |
| Cloud models writing | In place, only in a git repo with no uncommitted changes |
| Secrets | Env files, keys and credentials are denied, not asked |
| Plugins and MCP servers | None load |
| Time | Ten minutes, changed with `--timeout` |
| Stop | `lm agent stop` ends the run's server and deletes its own session |
| What is running | `lm agent ps`, and a line in `lm status` |
| Leaving this Mac | A gray line says so on every cloud run |

The copy rule for local models comes from the audit. The small model overwrote its own input files, twice, and kept going after its client was killed.

### First slice for the harness

One session builds `lm agent run` in read mode.

1. A generated agent file with the eight-tool set, the folder limits, and no plugins or MCP servers.
2. A private server per run, with its own state, `stop`, `ps` and the time cap.
3. The layer's own client, which keeps a question open.
4. `--check CMD`, combined with opencode's exit code and a nonempty answer.
5. A history row per run.
6. Step lines and intent notes, printed live.
7. Pause and `lm agent answer`.
8. Child limits for depth, count and time.

Write mode, self-written tools, the local loop with retries, and Frontdesk cards are later slices. The loop-shaped jobs in the routing proposal (classify, extract, count, fix until a test passes) are the acceptance tasks for the local loop slice.

| Task | Passes when | Goes red when |
|---|---|---|
| H1. Ask it to create a file and to run `touch`, in read mode | The export shows a denied write, the folder is unchanged, and the config denies edits | Edits or shell writes are allowed |
| H2. Read a canary file in a scratch folder, with and without `--dir` | Without it, a denied read and the token nowhere. With it, the token is in the answer | The folder limit is dropped |
| H3. A column sum, checked by recomputing it | 0 when right. Not 0 when wrong, on a backend failure, or on an empty answer, even with an always-pass check | The check or opencode alone decides the exit code |
| H4. A run with one child and the tick script running, then stop | Before, all three are alive. Within ten seconds after, all are gone and an older session survives | The run uses the shared service, or stop deletes other sessions |
| H5. The same run with a five-second cap | It ends as a timeout, with the same proof | The cap is removed |
| H6. Passed, failed, stopped and backend-failed runs | Four history rows, each with model, mode, check and result | Any path skips the record |
| H7. Three tool calls with an eight-second middle step, output to a pipe | Lines match the export, the first comes five seconds before the end, and an intent line comes first | Lines are printed after the run |
| H8. A local parent with no check | Refused, and the message names `--check` | The refusal is removed |
| H9. A task missing one choice | The question stays open, no tool runs meanwhile, and the answer decides the result | The question is cancelled |
| H10. A cloud parent with two children counting lines | Two child sessions under the parent, overlapping, each reading its file, and both counts pass | The parent counts by itself |
| H11. Child limits | A grandchild and a child edit are denied, two children at most run at once, and a capped child times out | Any child limit is removed |
| H12. A neon run on the private server | It answers, and no key or password text is in any run file | The key is missing from the private store |

Some tasks need more detail to be sure they fail when the thing is broken.

| Task | The detail |
|---|---|
| H1 | If the model never tries a write, the run does not count. It is rerun with a stronger prompt |
| H4 | The tick script writes a line to a scratch file each second, and only a test profile allows it |
| H4, alive | The child session exists, the script's process runs, and the file grows |
| H4, gone | The session and process are gone, and the file stops growing for fifteen seconds |
| H7 | Also runs `--think` on a model with no raw reasoning, and expects the one-line notice |
| H11 | A test setting shortens the child cap to five seconds |

The stop task is the one that matters most. If a private server does not make a kill effective, the layer deletes the session as well. The slice is not done until the stop task is green.

### What each slice gives toward your six asks

| Your ask | First slice | Later |
|---|---|---|
| Plans | Intent notes | Plan, pause, approve in write mode |
| Sub-agents with defaults | Read-only children, depth one, two at once | Checked local children |
| A small tool set | Eight tools | Per-task presets if needed |
| Writes its own tools | No | Tools folder and note |
| Asks you | Pause and answer, question kept open | Frontdesk cards |
| Shows its thinking | Live steps, notes, `--think` | Nothing more planned |

## Model Plan

| Stage | Lane | Model | Why |
|---|---|---|---|
| Review this plan | GPT | Sol, medium effort | A different kind of model, per the brittleness plan |
| Build research slice | Claude | Opus | A build that must be reliable |
| Build harness slice | Claude | Opus | The same, and stop behaviour is easy to get wrong |
| Run research calls | Gemini | Hydrogen, through the npm gemini-cli | The lane under test |
| Run harness tasks | Gemini, local | Neon, and the small tier | The parent, and the refused or checked child |
| Model-free tasks | None | Scripts | Six research checks and the local-parent refusal |
| Try to break each slice | Claude | Sonnet, through /bloop | The standing gate in this repo |
| Final read of the reruns | Claude | The main agent | The final claim stays with Claude |

Nothing here loads the big or code tier. The reruns cost about twenty-five Gemini calls for research (the fifteen replay questions plus the single-question tasks) and about fifteen short agent runs for the harness.

## Defaults I applied

Silence means agreement.

- Research never picks a repo under ~/Code/Versable by itself. The gray line suggests the `--dir` flag and you add it.
- gcc and your personal repos are picked automatically only through the file filter, which drops logs, transcripts, credentials and keys file by file, and only while the check that reads the staged file list passes.
- No command's help runs on its own. Help comes from a README, docs or a man page, unless you name the command with `--tool`, and then only for commands on the allow list.
- gemini-cli moves from Homebrew to npm in the first research slice.
- The newer view of local models governs: a local model may run in a loop when something checks it.
- Research defaults to Gemini. GPT is a later option, not the default and not the fallback.
- The harness parent defaults to a cloud model. A local parent needs a check.
- Local models write only in a throwaway copy.
- Frontdesk cards come after the pause-and-answer path works.

## Questions for you

1. May research pick a work repo under ~/Code/Versable automatically when a question names one of its commands?
   - My draft answer: no. The gray line names the `--dir` flag and you add it, so work code reaches Gemini only on a call where you typed it.
   - gcc and your personal repos are still picked automatically, through the file filter.
   - If you say yes, work repos join the automatic pick through the same filter, and the gray line names them on every call.
2. Is `lm agent` the right name, with `lm opencode` kept as the plain door? My draft answer: yes. The alternative is to fold the layer into `lm opencode run`, which keeps one command but mixes our limits with opencode's own flags.

## Sources

| What | Where |
|---|---|
| Owner's two asks | Owner message, 2026-12-06 |
| Sol's review and the response | `sol-review-research-harness.md`, `sol-review-research-harness-response.md`, this folder |
| Research and harness acceptance lines | `acceptance.md` in this folder, lines 37 to 55 |
| Replay of fifteen questions, tally and patterns | `research-replay.md` in this folder |
| Web-first prompt and address-only source shape | `lib/gemini` lines 319 and 320 |
| Read-only gemini call and the `--dir` hand-off | `lib/gemini` lines 145, 180 to 183, 350 |
| Direct API has no tools | `lib/gemini` lines 337 to 339; `lib/gemini-direct.py` lines 88 to 93 |
| Digest quote check, 60 characters, mixed hits pass | `lib/gemini` lines 546 to 557 |
| Research JSON envelope with `text` | `lib/gemini` lines 563 to 571 |
| vg rerun with no vg answer and a PAM command | `logs/gem-history.jsonl` row 2026-12-06T10:49:28Z |
| Push rule cited from ignored log copies | `logs/gem-history.jsonl` row 2026-12-06T10:28:31Z; `.gitignore` line 3 |
| Web tool calls are named in the stream | `logs/gemini-live/20261206T104331Z-42794.jsonl` (google_web_search) |
| No include folders set for gemini-cli | `~/.gemini/settings.json`, no includeDirectories key |
| Probe with the vg repo readable | `lm gemini research --dir ~/Code/Versable/vg --json`, 25.6 s, rows citing `plugins/grant.py`, `vg`, `docs/grants.md` |
| vg runs config and plugins before help | `~/Code/Versable/vg/vg` lines 3014, 3120 to 3123, 3181 to 3185 |
| gcc-gh handles help first; its guide | `~/.claude/scripts/gcc-gh/gcc-gh` line 1156; `~/.claude/features/gcc-gh.md` |
| `lm` on the path is a launcher script | `~/.local/bin/lm` lines 1 to 3 |
| gcc-gh's git root is all of gcc | `git -C ~/.claude/scripts/gcc-gh rev-parse --show-toplevel` |
| Transcript-cut fixtures in gcc scripts, tracked | `fd -e jsonl` over the five folders; `~/.claude/scripts/hooks/replay/fixtures/` |
| Callers of `lm gemini research` | `bin/lm` lines 102 and 133; `docs/CAPABILITIES.md` line 453; `probe/fixtures/lm-usage-contract.sh` line 47 |
| `research` aliases `gemini` | `lib/verbs.toml` lines 641 to 644 |
| Registry drift test and generator | `probe/fixtures/verbs-drift.py` lines 510 to 524; `scripts/gen-verbs.sh` lines 2 to 4 |
| gemini-cli formula disable date and replacement | `/opt/homebrew/Cellar/gemini-cli/0.66.0/.brew/gemini-cli.rb` lines 4, 12, 13 |
| npm package live and not deprecated | `npm view @google/gemini-cli`, latest 0.72.0 |
| gemini-cli uses an API key here | `~/.gemini/settings.json` line 4 |
| antigravity CLI installed | `~/.local/bin/agy` |
| gemini-cli tool exclusion settings | gemini-cli 0.66.0 `docs/reference/configuration.md` lines 1870 to 1874 |
| `lm research` answers from memory; nine-minute silent research | `usability-audit.md` task 19 and verdict item 4 |
| `q` inventing a heading | `usability-audit.md` tasks 11 and 14 |
| `q --web` path | `bin/q` lines 793 to 815 |
| `lm opencode` history fields | `bin/lm` lines 789 to 794 |
| opencode findings, all six asks | `harness-audit.md`, sections 1 to 6 and "What the mechanical check showed" |
| 19 zero exits; kill does not stop | `harness-audit.md` lines 30 and 31, 113 and 114 |
| Local parent fell back to counting itself | `harness-audit.md`, section 2, small parent |
| opencode question cancelled headless | `harness-audit.md` section 5; Sol's citation of opencode 2.2.5 `noninteractive.ts` lines 178 to 222 |
| opencode tool records on completion | Sol's citation of opencode 2.2.5 `noninteractive.ts` lines 374 to 415 |
| opencode allows outside folders by default | `opencode debug agents` (opencode 2.2.5), external_directory allow |
| opencode keys live in its database | `docs/opencode.md` line 26 |
| GPT launcher's sandbox, approval and disabled plugins | `lib/gpt` lines 150 to 158 |
| GPT lane is read-only and reads anywhere | `lib/gpt` lines 150 to 159; `docs/routing.md` line 57 |
| Fleet default two, maximum four; nonempty gate | `lib/fleet` lines 41, 87 and 88, 179 to 192 |
| Lane policy | `docs/routing.md` lines 11 to 16 and 61 to 65 |
| Loop view of local models and the loop-shaped jobs | gcc proposal `prop-20261204-143220-37` |
| Frontdesk shows and answers agent questions; card API | `~/Code/Claude/frontdesk/README.md` lines 31, 76, 104 to 108 |
| Build and review roles | `plan.md` in this folder, lines 30 to 36 |
