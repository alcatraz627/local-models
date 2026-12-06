---
reader: the owner first, then a reviewer model
status: plan only, no code changed
---

<!-- sessions: oc-gate-7d@2026-12-07 -->

# lm opencode as the gateway for non-Claude models

## What you decide

Six questions are open (section 8). Each has a drafted default, so silence means the default. The two that change the shape of the work are Q1 (how much of gcc a session carries) and Q3 (whether the tailnet server may be a LaunchAgent; the draft says no).

## The short version

`lm opencode` today starts a model and hands over the keyboard. The session gets the gcc skills and one note about `lm` tools, and nothing else: no rules, no project `CLAUDE.md`, no check, no reviewer, no stop condition. The hydrogen run on frontdesk showed what that produces: good guidance loaded, a self-written checker, "33 of 33 pass", eight visible misses.

The plan makes the launcher the owner of three things the model cannot own:

1. **Context.** A small gcc pack written for a harness that is not Claude Code, plus the project's own `CLAUDE.md`, loaded through opencode's `instructions` list. Skills that need Claude Code tools are denied by name.
2. **The gate.** The project's checker runs outside the model after each turn that changed files. A second model reviews. The run ends on pass, on a round cap, or on a time cap, and the exit code and history row say which.
3. **The server.** `lm opencode serve` starts one opencode server on the Tailscale address with a password, on demand, and stops it when idle.

claude-ipc comes last, in two steps: the CLI from the session's shell first, proactive delivery second.

```
                       lm opencode (the launcher)
        ┌──────────────────────┼───────────────────────────┐
        │ before               │ during                    │ after each turn
        ▼                      ▼                           ▼
  context pack           private or shared          gate runner (not the model)
  gcc-core.md            opencode server            1. project checker
  project CLAUDE.md      model lease, memory room   2. reviewer seat (other model)
  lm-tools.md            ipc alias + inbox feed     3. stop: pass, round cap, time
  skill deny list        history row                   result fed back as a prompt
```

## 1. What an opencode session should load

### What loads today (verified)

| From | Loads today | Evidence |
|---|---|---|
| `share/opencode/lm-tools.md` | yes | `opencode debug config`: `instructions` holds this one file |
| `~/.config/opencode/AGENTS.md` | no, file absent | folder listing; the instruction plugin reads `AGENTS.md` in the config folder |
| Project `AGENTS.md`, launch folder up to project root | yes when present | binary, `opencode.config.instruction` plugin |
| `CLAUDE.md`, global or project | no | the instruction plugin names only `AGENTS.md`; no `CLAUDE.md` read in that code |
| `~/.claude/rules/*.md` | no | same; nothing lists them |
| gcc skills (`~/.claude/skills`, project `.claude/skills`) | yes, about 90 folders | `config.claude` flag in the binary, off with `OPENCODE_DISABLE_CLAUDE_CODE` or `OPENCODE_DISABLE_CLAUDE_CODE_SKILLS`; six skill loads in the hydrogen export |
| Claude Code hooks (173 commands across 13 events) | no | opencode has no reader for `settings.json` |
| MCP servers | none | `opencode mcp list`: "No MCP servers configured" |
| Plugins | none | `opencode plugin list`: "No plugins found" |
| Agents | built-ins only: build, plan, explore, general | `opencode debug agents` |

This settles the review's open point: `~/.claude/CLAUDE.md` does not load.

### What should load, and how

**Do not load `~/.claude/CLAUDE.md` or the rule files raw.** They are 2,609 words (CLAUDE.md) plus 29 always-on rules, and most of the text gives orders about tools opencode lacks: the Task tool, the Agent tool and seats, `/goal`, `/atone`, the WAL, session ids, tab titles, decision pages, Artifact, the Interactive Inputs and File Tools MCP servers, and "a Stop hook will block this". A model told to "TaskCreate" or "invoke /atone" either invents a tool call or burns turns. The rules also say "enforced by hook X", which is false in opencode and teaches the model a gate exists.

**Load a pack written for this reader instead:** `share/opencode/gcc-core.md`, about 600 words, kept in this repo beside `lm-tools.md`. It carries the rules that hold in any harness, each in two or three lines, each ending with what to do in opencode. Drafted contents:

| Rule in the pack | Source rule | Why it survives the move |
|---|---|---|
| Run the change before saying done; a compile or lint is not a run | `exercise-based-verification`, `testing` | The exact failure in the hydrogen run |
| You do not grade yourself: the launcher runs the project's checker; never write your own and report its score | new, from the hydrogen review | The exact failure in the hydrogen run |
| A UI claim needs a frame you looked at (`lm read`), named per state | `ui-visual-verification` | Hydrogen checked C1 and C6 on one view each |
| Read the owner's notes last, and list each one as pass or fail | `dense-briefing-direct-answer` shape 3 | Three ignored owner notes |
| Name the file and line before a structural claim; grep the whole tree before "does not exist" | `structural-claim-without-reading-code`, `grep-scope-before-claiming-absence` | Harness-neutral |
| Read the siblings before adding; serve the goal, not the wording; scope is a ceiling | `added-scope-without-checking-siblings`, `literal-request-over-intent`, `communication` | Harness-neutral |
| Never push, never commit to a protected repo, no automation nobody asked for, never touch an Anthropic key, `trash` not `rm`, never dump the environment | `git`, `unprompted-infra-scope-creep`, `never-modify-anthropic-credentials`, `shell` | Safety; opencode's build agent allows everything by default (`debug agents`: `* * allow`) |
| Plain prose, no em-dashes, absolute paths | `audience-aware-writing`, `absolute-paths-at-the-reader-boundary` | The owner reads the output |

A drift check keeps the pack honest: each row cites its source rule file, and a fixture fails when a cited rule file is gone or renamed. The pack is prose for a model, so it is not generated from the rules; it is reviewed when a cited rule changes.

**Load the project's own instructions.** opencode reads `AGENTS.md` and never `CLAUDE.md`, so a repo with only `CLAUDE.md` (this one, frontdesk) gives the model no orientation. The launcher adds the nearest project `CLAUDE.md` to `instructions` when the project has no `AGENTS.md`. It does not write an `AGENTS.md` into anyone's repo.

**How it is wired.** The launcher already builds `OPENCODE_CONFIG_CONTENT` for `-m` (`bin/lm` line 794). The same JSON gains the `instructions` entries and the permission rules. Nothing is written into `~/.config/opencode/opencode.jsonc`, so bare `opencode` stays as it is and `lm opencode --bare` is one flag. UNCONFIRMED: whether `instructions` in `OPENCODE_CONFIG_CONTENT` adds to or replaces the list in the config file; slice 0 checks it, and if it replaces, the launcher sends the full list.

### What must not load

| Thing | Why not | How it is kept out |
|---|---|---|
| Raw `~/.claude/CLAUDE.md`, raw rule files | Orders about tools that do not exist; false "a hook enforces this" | Never listed in `instructions` |
| Skills that drive Claude Code machinery: `core-dump`, `catchup`, `revive`, `retro-dump`, `away`, `wake`, `tasks`, `blitz`, `subagent`, `magi`, `bloop`, `atone`, `affirm`, `decision-wizard`, `gated-plan`, `kanban`, `plugs`, `session-stats`, `migrate`, `persona`, `workspace`, `pin-for-dream`, `codex-handback`, `linear`, `gdoc`, `ipc` and `claude-ipc` (until slice 7) | They call the Task or Agent tool, hooks, `/goal`, Switchboard pages or session transcripts | Permission rules `{"action":"skill","resource":"<name>","effect":"deny"}`. The form is proven: opencode ships `skill browser deny` in every built-in agent |
| Postgres, Redis and Render MCP servers | Live data and deploys in the hands of a model with no gate | Not configured; opt in per run with `--mcp NAME` |

Skills that stay allowed, because they are mostly reading and method and hydrogen used six of them well: `ui`, `build-ui`, `mock-app`, `ui-gripe`, `ui-categorical-check`, `ui-direction`, `ui-loop`, `vis-compare`, `web-design`, `build-change`, `plan`, `probe`, `test`, `arch-qa`, `skeptical-review`, `cleanup-comments`, `ste-writing`, `write-docs`, `readme`, `svg`, `pr-description`.

The deny list is a file in this repo (`share/opencode/skills-deny.txt`), one name per line with its reason, so it can be read and argued with. UNCONFIRMED: that a denied skill also disappears from the skill listing the model sees, and is not just refused on use. Slice 0 checks.

**MCP servers.** Claude Code has four in `~/.claude.json`: file-tools, postgres, redis, render. Draft: add file-tools only (reads CSV, Excel, JSON; local, no deploy power), through the same inline config, after reading its launch entry to confirm it carries no secret. The rest stay opt-in.

**Agents.** One new agent in the inline config: `lm-review`, mode subagent, read-only permissions copied from `agent_rules` in `lib/agent` (line 585), on a different model from the session's. It exists so a skill that says "fork a reviewer" has something real to call. The enforced reviewer in section 2 does not depend on the model choosing to call it.

## 2. The enforcement gap

### Where enforcement can live

| Place | Can the model defeat it? | Verdict |
|---|---|---|
| Text in the context pack | Yes, by ignoring it | Guidance only |
| An opencode plugin | It runs inside the server the model's shell can reach, and the plugin API on this Mac cannot be confirmed: the installed `@opencode-ai/plugin` types are 1.17.10 and name `tool.execute.before`, `permission.ask`, `event`; the 2.2.5 binary does not contain `tool.execute.before` at all and uses `tool.before`, `tool.after`, `hook.before`, `hook.after` | Not the base. UNCONFIRMED API |
| The launcher, over the server's HTTP API | No. It is a separate process that reads events and runs commands itself | **Use this.** `lib/agent` already does it: password-protected private server, `/api/event` stream, `permission.asked` answered by the runner (lines 437 to 484, 960) |

The ACP probe reached the same conclusion for control: the HTTP API is the richer surface and ACP adds nothing.

**There is a Stop-hook equivalent, and it is an event, not a plugin.** The 2.2.5 server emits `session.idle`, `session.status`, `session.execution.succeeded`, `session.execution.failed` and `session.execution.interrupted`. The runner treats `session.idle` after an execution as "the model says it is finished", exactly where Claude Code fires Stop. It then decides whether the run may end. The server also has a session inbox (`session.inbox.enqueued`, `delivered`, `cancelled`) and `session.prompt`, which is how the runner sends the verdict back. UNCONFIRMED: the exact route names for inbox and prompt on a server a full-screen client is attached to; slice 0 pins them.

### The three parts

**A gate the model cannot write.** The checker is a command named outside the session:

- `lm opencode run --check "CMD" "task"` for one run.
- A project default: one line in `<repo>/.claude/lm-check` (for frontdesk, `python3 tests/ui-check.py`). The launcher finds it by walking up from the launch folder.
- At launch the runner records the command and the hash of every file the command names. The session gets edit-deny permission rules for those paths and for `.claude/lm-check` (opencode supports per-path edit rules: the built-in plan agent denies `edit *` and allows one folder). Before each check the runner compares hashes; a changed checker fails the run with "the checker was edited", whatever the check prints.
- With no check found, the launcher says so before the model starts: "No check for this folder: this run grades itself. Add one with --check or .claude/lm-check". The history row records `gate: "none"`. That one line is the honest version of today's behaviour.

A backend failure or an empty answer never reaches the check, as in `lm agent` today, so an always-pass check cannot turn nothing into a pass.

**A fresh reviewer.** After the check passes, the runner starts `lm agent run` (read-only, fenced to the folder, already built) on a model of a different family from the author, with three inputs: the task, the diff, and any owner-notes file named with `--notes`. Its output is findings in a schema, each with a file and line or a frame path. For a UI run it is also handed the screenshot folder (`--frames DIR`) and told to read each state with the vision lane. Default pairing:

| Author | Reviewer | Why |
|---|---|---|
| Local tier | neon | A cloud model checks a weak local one |
| neon | hydrogen | Different model, same key |
| hydrogen | neon | Same |
| Any, with `--review gpt` | `lm gpt` | The best independent reviewer, and the scarcest; never the default |

The reviewer never edits. Blocking findings go back to the author as one prompt.

**A stop condition.** The run ends on the first of:

| Condition | Exit | History row |
|---|---|---|
| Check passes and the reviewer has no blocking finding | 0 | `gate: "passed"` |
| Check still failing after 3 rounds (`--rounds N`) | 1 | `gate: "failed"`, last check output saved |
| Reviewer findings still open after one fix round | 1 | `gate: "review-open"`, findings saved |
| Working-time cap reached (`--timeout`, default 60 min for `run`) | 13 | `gate: "timeout"` |
| Checker edited | 1 | `gate: "tampered"` |
| No check configured | model's own exit | `gate: "none"` |

Exit codes follow `lm agent`'s table so the two lanes read the same.

### Interactive sessions

A headless `run` loops by itself. A full-screen session has a person in it, so the gate must not fight them. Draft behaviour: the launcher starts the server itself (it already does for `-m`, with `--standalone`), attaches the screen with `--server`, and a small runner watches the event stream. When the session goes idle and the working tree changed since the last check, it runs the check and posts one line into the session: "check: 131 of 136, 5 failing, output in PATH". It never loops on its own in a full-screen session and never blocks typing. `lm opencode check` from another terminal runs the same gate on demand. On exit the launcher prints the last gate result and records it.

### What this would have changed in the hydrogen run

| Miss | Caught by |
|---|---|
| Graded itself 33 of 33 with its own script | The gate: `tests/ui-check.py` runs, not `verify.py` |
| C1 and C6 checked on one view each | Reviewer with `--frames`, reading every state |
| Three owner notes ignored | Reviewer with `--notes owner-notes.md`, one row per note |
| No sub-agent, same model wrote and judged | Reviewer is launched by the runner, not by the model |
| One-sided accent bars | Not caught: it is in this repo's memory, not in gcc canon. The review already routes that to gcc |

One limit stays: the frontdesk mock was a standalone page, so the project checker could not apply to it. The gate cannot fix a task that is shaped so the checker does not fit. The launcher's "no check" line is what tells the owner before the hour is spent.

## 3. The tailnet server

### What opencode gives

| Fact | Evidence |
|---|---|
| `opencode serve --hostname H --port P` starts "the v2 API and web server" | `opencode serve --help` |
| The server always has a password. It reads `OPENCODE_PASSWORD` (or `OPENCODE_SERVER_PASSWORD`), else makes a random one. Basic auth, user `opencode` | binary; `lib/agent` lines 437 and 462 use it |
| A client attaches with `opencode --server URL` | `opencode --help` |
| `opencode pair --url URL` prints one-time links for a browser or app | `opencode pair --help` |
| `opencode pair --remote` "exposes the server to the internet" through OpenTunnel | same |
| opencode's own background service is running now on `127.0.0.1:49374`, started 2026-12-06, not by this work | `opencode service status`, `pgrep` |
| This Mac's Tailscale address is `100.65.206.85` | `tailscale ip -4` |
| `lm net` already listens on loopback plus Tailscale only, and names devices through `tailscale whois` | `lib/lmnet.py` lines 127, 702 |

### The commands

```
lm opencode serve [-m MODEL] [--for 8h]   start it on the Tailscale address
lm opencode serve status                  address, model, sessions, time left
lm opencode serve stop                    stop it, release the model
lm opencode attach [HOST]                 open the full screen on a running server
lm opencode pair                          print a one-time link for a phone or browser
```

Rules the launcher enforces:

- **Tailscale address only.** `--hostname` is the address from `tailscale ip -4`. If Tailscale is down the command refuses and says so. It never falls back to `0.0.0.0` or the home network. Local attach uses the same address, so there is one server, one URL.
- **A password, never printed.** Made once, kept in the macOS Keychain under a name of its own, passed to the server as `OPENCODE_PASSWORD`. `attach` reads it from the Keychain on this Mac. Another machine gets in with a one-time `pair` link, or with the password the owner copies once (`lm opencode serve password --copy` puts it on the clipboard without printing it).
- **Never `pair --remote`.** The launcher refuses to pass it. That flag is the internet, not the tailnet.
- **On demand, with a lease.** `--for 8h` by default, then it stops by itself, in line with "nothing stays warm by default". A local `-m` model is leased for the same time and released on stop. The default model for `serve` is neon, because a server left up should not hold 28 GB.
- **Gate and context apply.** A served session gets the same context pack. Sessions started from another machine run the same event runner on this Mac, so a remote session is checked like a local one.
- **A fixed port.** Draft 5121, next to `lm net` on 5119; confirm against `features/dev-servers.md` before building.

### LaunchAgent: not needed

On demand covers the case the owner described. The server is started by a command, tracked by a pid file and a state row, and stopped by a command or its own lease. `lm doctor` and `lm status` show it while it is up. No LaunchAgent is proposed.

If the owner later wants it up at login, that is a separate ask needing their explicit go, a launcher file named `gcc-opencode-serve` (never bare `bash` or `opencode`), and `gcc-schedule register`. It is listed as Q3 with the default "no".

One real limit of on-demand: the server cannot be started from the other machine. The owner starts it before leaving the desk, or over SSH. A sleeping Mac also drops the server from the tailnet; whether `serve` should hold the Mac awake for its lease is Q4.

### What a remote client can do

Anyone on the tailnet with the password can run shell commands on this Mac as the owner, with the cloud keys opencode holds. The two locks are Tailscale's device list and the password. The plan adds a third that already exists in this repo: the runner asks `tailscale whois` for each new client address and logs the device name in the history row, the way `lm net` does. UNCONFIRMED: whether the opencode server exposes the client address to an event listener; if not, this third lock is dropped and the plan says so in the doc.

## 4. claude-ipc

### What the fabric needs from a member

| Need | In Claude Code | In opencode |
|---|---|---|
| An identity | SessionStart hook registers an alias; a 0600 capability token proves it | No hook. `claude-ipc register <alias> --service` makes a non-session identity that is never auto-pruned; `CLAUDE_IPC_ALIAS` in the environment names the sender |
| Sending | `ipc_send` MCP tool or `claude-ipc send` | `claude-ipc send` in the session's shell works today, with the alias exported |
| Receiving without being asked | UserPromptSubmit hook injects mail at the next turn | No hook. The launcher's runner polls `claude-ipc count <alias> --unseen` and puts new mail into the session inbox through the server API |
| Being held to an owed reply | Stop hook keeps the ask in front of the agent | The same runner, at `session.idle`: if `claude-ipc owed --as <alias>` is not empty, it posts the ask again, once |
| Leaving | SessionEnd hook | Launcher's exit trap runs `claude-ipc release <alias>` |

So the answer to "can it register and send and receive" is yes, through a wrapper. The launcher plays the part of the four Claude Code hooks, and the model uses the CLI.

**MCP or CLI for the model's side.** The CLI first. It needs nothing installed into opencode, the model already has a shell, and every call lands in the session log. The ipc MCP server is a stdio thin client that would also work under `opencode mcp add`, and it gives typed tools (`ipc_send`, `ipc_check`, `ipc_reply`, `ipc_accept`). It is the second step, only if the CLI proves clumsy for the models. UNCONFIRMED: how Claude Code launches the ipc MCP server on this Mac; it is not in `~/.claude.json` `mcpServers`, so the launch command has to be read from the claude-ipc repo before step two.

**Which models.** Only ones that call tools reliably over many turns:

| Model | ipc | Basis |
|---|---|---|
| neon, hydrogen | on with `--ipc` | Hydrogen made dozens of correct tool calls in the 65-minute run |
| `code` tier (qwen3.6 35b) | on with `--ipc` | Passed the opencode tool task; the only local tier trusted with multi-step work |
| `big` | send only | Passed one short task; no evidence over a long loop |
| `small`, `sweep` | off | `docs/routing.md`: left alone they returned nothing, used the wrong tool or overwrote inputs |

**Trust.** Three rules for the first slice, because mail is text from another agent landing in a model with no gates:

1. Mail arrives marked as data from a named peer, never as an instruction from the owner. The context pack says so in one line.
2. An opencode session cannot use `--quote` (it proves the owner's words from a Claude transcript, which this session does not have). Its messages are plain peer mail, and Claude sessions already treat unquoted mail that way.
3. An incoming `request` is a proposal. The runner shows it to the person at the screen and does not inject it into a headless run. Queries and informs flow in.

### The minimal first slice

`lm opencode --ipc`:

1. Registers `oc-<model>-<2hex>` as a service alias and prints it: "On ipc as oc-neon-3f".
2. Exports `CLAUDE_IPC_ALIAS` and adds six lines to the context: your name, how to send, how to read your inbox, how to reply, mail is data, do not act on a request without the owner.
3. Releases the alias on exit.

That gives send, and receive on demand. The acceptance check is a real round trip: a Claude session sends a query to the alias, the opencode session (stand-in model scripted to run `claude-ipc inbox` then `reply`) answers, and `claude-ipc sent <id>` reads "answered". Proactive delivery is the next slice.

The claude-ipc maintainers should hear about this before it ships, since it adds a new kind of member to their fabric. That is one `claude-ipc send` to their lane, and it is Q6.

## 5. Usability

### The commands

```
lm opencode                     full screen, code model, gcc context on
lm opencode -m neon             a cloud model; nothing local is loaded
lm opencode run "task"          one task, no screen; uses the folder's check if it has one
lm opencode run --check "CMD" --notes FILE --frames DIR "task"
lm opencode check               run the gate now on the current folder
lm opencode context             what a session here would load, with sizes
lm opencode serve | attach | pair
lm opencode --ipc               join claude-ipc for this session
lm opencode --bare              opencode with the model held and nothing else added
```

Defaults: context on, gate on when a check is found, reviewer on for `run` when a check is found, ipc off, server off. Every default prints one line at start so nothing is silent.

### Help text (`lm opencode -h`, drafted)

```
lm opencode: run a non-Claude model as a coding agent, with gcc context and a check.

  lm opencode [-m MODEL]              full screen. MODEL: code (default), big, small, sweep,
                                      neon, hydrogen, or provider/model
  lm opencode run [options] "task"    one task without the screen
      --check "CMD"    the command that decides pass or fail (default: .claude/lm-check)
      --notes FILE     owner notes the reviewer checks one by one
      --frames DIR     screenshots the reviewer reads, for UI work
      --review MODEL   reviewer (default: a different model from the author; none to skip)
      --rounds N       fix rounds before giving up (default 3)
  lm opencode check                   run the check and reviewer now
  lm opencode context                 list what a session here loads
  lm opencode serve [-m M] [--for 8h] one server on Tailscale; also: serve status, serve stop
  lm opencode attach [HOST]           open the screen on a running server
  lm opencode pair                    a one-time link for another device
  --ipc    join claude-ipc      --bare    no gcc context, no check
  --mcp NAME   add an MCP server for this run (file-tools is on by default)

Without a check, a run grades itself, and lm says so at the start.
Guide: docs/opencode.md
```

### First run, three cases

**A. Cloud model on a repo task.**

```
$ cd ~/Code/Claude/frontdesk
$ lm opencode run -m hydrogen --notes owner-notes.md --frames shots "restyle the desk list"
Model: google/gemini-4-hydrogen (cloud; nothing local loaded)
Context: gcc-core, frontdesk CLAUDE.md, lm-tools; 21 skills, 26 withheld
Check: python3 tests/ui-check.py (from .claude/lm-check)
Reviewer: neon, after the check passes
... step lines ...
check round 1: 131 of 136, 5 failing -> sent back
check round 2: 136 of 136
review: 2 blocking (owner note 3 not met; phone sheet see-through, shots/phone-sheet-dark-390.png) -> sent back
check round 3: 136 of 136; review: clear
Passed. 41 min, $3.90. Record: outputs/opencode/20261207-1412-a3/
```

If the key is missing, the first line is the fix, as today: `opencode auth login google`.

**B. Local model on a repo task.**

```
$ lm opencode run "make the failing test in tests/test_parse.py pass"
Model: qwen3.6:35b-a3b (local, held for this run)
Context: gcc-core, local-models CLAUDE.md, lm-tools
No check for this folder: this run grades itself. Add one with --check or .claude/lm-check
```

With `--check "pytest -q tests/test_parse.py"` the same run loops until the test passes or three rounds are spent, and neon reviews the diff. For `small` and `sweep` a `run` without a check is refused, the way `lm agent` already refuses a local parent without `--check`.

**C. Attaching from another machine.**

```
desk$    lm opencode serve
Serving on Tailscale only: http://100.65.206.85:5121  (neon, stops in 8h)
Pair another device: lm opencode pair

desk$    lm opencode pair
One-time link (valid once): http://100.65.206.85:5121/...

laptop$  opencode --server http://100.65.206.85:5121      # or open the link in a browser
```

The laptop needs Tailscale and either opencode or a browser. It does not need this repo. If the laptop has this repo, `lm opencode attach desk` does the same and reads the address from `lm net`'s device list.

## 6. Slices

Each slice is small enough for one build seat, lands with its fixture first, and the fixture is watched going red before it is trusted. Contracts use the scripted stand-in model that `probe/fixtures/agent-contract.py` already drives against the real opencode server, so none needs a live model. Another agent is editing `bin/lm`, `lib/*` and the contracts for the model flag; slice 1 starts after that lands.

| # | Slice | Acceptance checks (each fails when the feature breaks) | Needs owner |
|---|---|---|---|
| 0 | Probe, no product change. Pin the six UNCONFIRMED facts on a private server: `instructions` merge, skill deny hides the skill, the prompt and inbox routes with a screen attached, `session.idle` timing, `serve --hostname` on the Tailscale address with `pair --url`, client address in events | A probe note with a command and its output per fact. Any "no" rewrites the slice that leaned on it before that slice starts | no |
| 1 | Context pack: `gcc-core.md`, project `CLAUDE.md` fallback, `skills-deny.txt`, `lm opencode context`, `--bare` | Stand-in model run: the request body holds a marker line from `gcc-core.md` and from the project `CLAUDE.md`; a denied skill is refused; with `--bare` both markers are absent. Remove the instructions wiring and the first assertion goes red. Drift fixture: every rule file cited in the pack exists | Q1 |
| 2 | Gate for `run`: `--check`, `.claude/lm-check`, rounds, tamper check, exit codes, `gate` in the history row, the "no check" line | Stand-in says done, check fails 3 times: exit 1, `gate: failed`. Check passes on round 2: exit 0, two rounds recorded. Stand-in edits the checker: `gate: tampered`. Empty answer with an always-pass check: exit 1. No check: the warning line is on stderr and `gate: none` | Q2 |
| 3 | Reviewer seat: `lm agent run` on the other model, `--notes`, `--frames`, findings schema, one fix round | Stand-in reviewer returns one blocking finding: it is sent to the author and the run ends `review-open` if unfixed. Reviewer model equals author model: refused. Reviewer backend fails: the run does not pass, it says the review did not happen | Q2 |
| 4 | Interactive gate: launcher-owned server, runner on the event stream, one line posted at idle when files changed, `lm opencode check` | Stand-in session edits a file and goes idle: one check message appears in the session and one only. No file change: no message. Runner killed: the session still works and exit prints "gate did not run" | no |
| 5 | `serve`, `serve status`, `serve stop`, `attach`, `pair`, lease and auto-stop | Listening sockets: the Tailscale address only, never `0.0.0.0` or the LAN address (the `lm net` contract's method). Request without the password: 401. Tailscale absent (stubbed): refuses, nothing listening. `--remote` passed: refused. After the lease: no process, model released. The password appears in no output or log | Q3, Q4, Q5 |
| 6 | file-tools MCP in the inline config, `--mcp NAME` | `opencode mcp list` under the launcher's config shows file-tools connected; under `--bare` shows none; an unknown `--mcp` name is refused with the valid names | no |
| 7 | ipc first slice: `--ipc`, alias, CLI note in context, release on exit | Round trip described in section 4 reads "answered". After exit `claude-ipc peers` no longer lists the alias as live. `--ipc` with `-m small`: refused with the reason. Broker down: the session starts and says ipc is off | Q6 |
| 8 | ipc proactive delivery and the owed-reply nudge | A query sent while the stand-in is idle reaches it without `inbox` being called, once. An incoming `request` is not injected into a headless run. An owed query is re-posted once at idle, never twice | no |
| 9 | Docs and routing: `docs/opencode.md` "What a session gets from gcc" rewritten, `docs/routing.md` row for opencode loses "no check of its own", `CAPABILITIES.md`, man page, completions | `scripts/verify.sh` green; the usage contract covers each new flag; `docs-index.py` passes | no |

Slices 1 to 3 are the answer to the hydrogen review and stand alone. Slice 5 is independent of them. Slices 7 and 8 depend on 4.

One invariant to carry through every slice: bare `opencode` and `lm agent` behave as they do today. Neither reads the inline config the launcher builds, and the acceptance check is that `agent-contract.py` stays green and `~/.config/opencode/opencode.jsonc` is unchanged after each slice.

### Model plan

| Stage | Lane, model, effort | Why |
|---|---|---|
| Slice 0 probe | main agent, inline | Small, and its answers steer everything |
| Build slices 1 to 9 | one sonnet seat per slice, medium | Bounded, fixture-first work |
| Adversarial pass per slice | `/bloop` validator, sonnet | Repo norm |
| Plan and diff review | `lm gpt`, read-only | A different kind of model; slices 2, 3 and 5 only |
| Live trials (one cloud, one local) | neon and the code tier | The acceptance runs in section 5, after slice 3 |

## 7. Risks

| Risk | What limits it |
|---|---|
| The context pack costs tokens on every turn of a small local model | About 600 words; `small` has a 131k context. `lm opencode context` prints the size |
| The pack drifts from the rules | Drift fixture on cited files; review when a cited rule changes |
| The gate annoys in a full-screen session | It posts one line, never loops, and `--bare` turns it off |
| The reviewer doubles cloud cost | It runs only after the check passes, once, read-only, 10-minute cap. `--review none` skips it and the row says so |
| An opencode upgrade moves the event or route names | Slice 0's facts become a contract fixture run by `verify.sh`, so an upgrade fails loudly |
| A served session is a shell on this Mac | Tailscale address only, password, lease, no `--remote` |
| ipc mail steers a model with no gates | Mail is marked as data, requests go to the person, weak tiers are refused |

## 8. Open questions, with drafted defaults

Silence means the default.

| # | Question | Drafted default | Cost if wrong |
|---|---|---|---|
| Q1 | Should a session carry a rewritten gcc pack (about 600 words) or the raw `CLAUDE.md` and rule files? | The rewritten pack. Raw files order the model to use tools it lacks and claim hooks that are not there | Low; the list is one file |
| Q2 | When a `run` has a check, is the reviewer on by default, and may it spend cloud money (neon or hydrogen) without asking each time? | Yes, on by default, Gemini models only; GPT only when named | Roughly one extra short cloud run per task |
| Q3 | May the tailnet server be a LaunchAgent, up at login? | No. On demand with an 8-hour lease. A LaunchAgent would need your explicit go, a `gcc-opencode-serve` launcher and scheduler registration | You start it by hand before leaving the desk |
| Q4 | Should `serve` keep the Mac awake for its lease? | Yes, while the lease runs, and say so at start | Battery if left on a laptop lid-open |
| Q5 | Default model for `serve` | neon, so an idle server holds no memory; `-m code` when you want local | A cloud call where you expected local |
| Q6 | May this session message the claude-ipc maintainers about a non-Claude member before slice 7, and should opencode aliases be marked as such in `claude-ipc peers`? | Yes to the message; ask them for a visible marker rather than inventing one here | A fabric change made without its owners |

## Sources

| What | Where |
|---|---|
| The hydrogen run and its suggested fixes | `/Users/alcatraz627/Code/Claude/frontdesk/.claude/output/20261206-ui-trial/hydrogen-opencode-review.md` |
| Finding 4 and its disposition (task #17, this plan) | `/Users/alcatraz627/Code/local-models/.claude/output/20261206-2215-adversarial-review/indictment.md` line 62, `dispositions.md` row 4 |
| HTTP API over ACP | `/Users/alcatraz627/Code/local-models/.claude/output/20261206-2215-adversarial-review/acp-probe.md` |
| The launcher today | `/Users/alcatraz627/Code/local-models/bin/lm` lines 758 to 819 |
| The runner pattern: private server, password, event stream, permission answers, child agent | `/Users/alcatraz627/Code/local-models/lib/agent` lines 425 to 484, 585 to 639, 960 |
| What a session gets today; lanes | `/Users/alcatraz627/Code/local-models/docs/opencode.md`, `/Users/alcatraz627/Code/local-models/docs/routing.md`, `/Users/alcatraz627/Code/local-models/share/opencode/lm-tools.md` |
| opencode config and what it resolves to | `/Users/alcatraz627/.config/opencode/opencode.jsonc`; `opencode debug config`; `opencode debug agents` |
| opencode commands | `opencode --help`, `serve --help`, `pair --help`, `service --help`, `mcp add --help`, `plugin --help`, `mcp list`, `plugin list`, `service status` (all run 2026-12-07, opencode 2.2.5) |
| Instruction loading, the Claude Code switch, the server password, event names | strings in `/opt/homebrew/Cellar/opencode/2.2.5/bin/opencode` (a compiled binary with readable JavaScript): the `opencode.config.instruction` plugin, `config.claude`, `OPENCODE_PASSWORD`, `session.idle`, `session.execution.*`, `session.inbox.*` |
| Plugin hook names, version 1 only | `/Users/alcatraz627/.config/opencode/node_modules/@opencode-ai/plugin/dist/index.d.ts` (package 1.17.10, older than the installed opencode) |
| gcc rules and hook counts | `/Users/alcatraz627/.claude/CLAUDE.md`, `/Users/alcatraz627/.claude/rules/00-index.md`, `/Users/alcatraz627/.claude/settings.json` (hooks counted, not printed) |
| MCP server names | `/Users/alcatraz627/.claude.json` `mcpServers` keys only: file-tools, postgres, redis, render |
| claude-ipc identity, delivery ladder, tools, CLI | `/Users/alcatraz627/Code/Claude/claude-ipc/README.md`, `docs/03-architecture.md`, `docs/04-technical-implementation.md` sections 6 and 7, `claude-ipc --help` |
| Tailscale-only listening, device names | `/Users/alcatraz627/Code/local-models/lib/lmnet.py` lines 127 and 689 to 726; `tailscale ip -4` |
| Existing LaunchAgents (none for opencode) | `/Users/alcatraz627/Library/LaunchAgents` listing |

Not read, and named so the reviewer can weigh it: `~/.claude/features/dev-servers.md` (the port policy, needed before slice 5 picks a port), the claude-ipc MCP server's launch entry, and the file-tools MCP launch entry. No server was started for this plan; the opencode background service seen running predates it.
