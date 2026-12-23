---
reader: the owner, or anyone setting up opencode against this suite's local models
---

# opencode on the local models

opencode is a terminal coding agent. This page explains how to run it on the models in this suite, which model to pick, and what to do when it fails.

## Start it

```bash
lm opencode                                  # the code model, interactive
lm opencode -m big                           # another tier: small, big, code, sweep
lm opencode run --auto "fix the failing test" # one task, no screen
lm opencode -m google/gemini-4-hydrogen      # a cloud model; nothing local is loaded
```

Use `lm opencode`, not bare `opencode`. The launcher does three things a bare run does not:

1. It starts the model server. The server stops itself when idle, so a bare `opencode` usually finds nothing listening and fails with `ECONNREFUSED`.
2. It holds the model you chose for the session (four hours at most, set by `LM_OPENCODE_LEASE`). Without that the model unloads after every turn and reloads on the next one.
3. It asks zrecover for memory room. zrecover stops a model server that grows past 20 GB, and the big and code models are larger than that once loaded. The launcher takes a grant for those models for the session and gives it back on exit.

Everything after `lm opencode` is passed to opencode unchanged, apart from `-m`, where a tier word is turned into the model's name.

opencode 2 accepts a model only after `run` or `mini`, so the launcher moves `-m` there for you. For the full screen it starts a private opencode server with that model set, because the shared background server ignores a model picked by one client. `-m` with any other opencode command is refused.

Cloud models need a working key in opencode's own store. opencode 2 keeps it in its database, and a key in the config file or the environment does not replace it. If a Google model says "API key not valid", put in the key `lm gemini` uses (`~/.gemini/.env`) with `opencode auth logout google`, then `opencode auth login google`.

`lm opencode` always names the model itself, the code tier when you give no `-m`. The default in opencode's own config is used only by a bare `opencode`.

A session on a local model runs inside `lm guard`: its connections, files, programs and tool calls are logged, and listed hosts are blocked. It cannot open links or other apps, and a browser does not start in it. See `guard.md`.

## Which model

Each model was given the same task through opencode: read a file, write a second file with the lines reversed.

| `-m` | Model | Loaded size | Result | Use it for |
|---|---|---|---|---|
| `code` (default) | `qwen3.6:35b-a3b-mtp-q4_K_M` | 28 GB | passed, 41 s | quick edits you will read yourself: 1 of 8 standard jobs right |
| `glimmer` | `muse-glimmer-1.5:30b-nvfp4` | 19 GB | passed, 219 s with loading | real coding work: 4 of 8 standard jobs right, about three times slower |
| `big` | `gemma4:26b` | 21 GB or more | passed, 25 s | explaining code, writing prose and docs |
| `small` | `gemma4:e4b-it-qat` | under the 20 GB limit | passed, 20 s | quick single-file edits and questions |
| `sweep` | `granite4:tiny-h` | 8 GB | passed, 9 s | simple mechanical edits |
| | `qwen2.5-coder:3b` | 3 GB | failed | nothing here: it prints tool calls as text and never edits a file |

The code model's size is zrecover's reading at full load. The big model's is the 21.4 GB at which zrecover once stopped it, and it grows with use, so the real peak is not known. The small model's was not measured.

One short task is a floor, not a ranking. It shows that a model can call tools through opencode. It does not show how a model holds up over a long session.

`small` means `gemma4:e4b-it-qat`, not the `gemma4-e4b-warm` model that `q` uses. The warm one is built with an 8k context, which is smaller than opencode's own instructions.

## Muse Glimmer 1.5

`lm opencode -m glimmer` runs it as it was tested on 22 December 2026. It matched or beat Qwen 4 and the code model on all eight standard jobs. It is the owner's default for `lm opencode` since 2026-12-24, set with `lm settings set opencode.model glimmer`; the shipped default stays `code`, and `lm settings reset opencode.model` goes back to it. Look over its work: three of the eight needed a check or a fix, and one was wrong. Results: `docs/model-notes.md`.

## Qwen 4, with its own setup

The owner had it deleted on 22 December 2026. The setup stays in `lib/models.py` for anyone who downloads it again: `lm opencode -m qwen4` runs Qwen 4 with the settings that did best in the arena (`probe/arena/`). Plain Qwen 4 thinks too long and skips edge cases, so do not judge it by a bare `opencode` run.

It is an option, not the default. In 26 real sessions (December 2026) it was a fair backup for small, clearly worded jobs, and not safe with work that keeps growing:

- Plain single jobs: 7 of 12 graded right, in 2 to 51 minutes each.
- Six-message jobs: none could be handed on without checking.
- Its blind spot is quantities. It made a week 14 days long, wrote tests that agreed, and called it verified. Work out one example yourself, or have it ask GPT, Gemini or Claude for a review (see "Asking a stronger model").
- If it circles for more than 15 minutes, ask "Where are you, and what is left?"

Its memory climbs to about 32 GB in a long session, and the memory guard can stop it if the Mac runs short. The full results are in `model-notes.md`. To test another model the same way, use `lm eval`.

| What is set | Value | Why |
|---|---|---|
| Thinking | low | High thinks itself out of room on long agent tasks. Off needs more turns and breaks code. |
| Rules | `share/opencode/qwen4.md` | Runs got faster and used fewer tokens. The edge-value rule came from a repeated miss. |
| `lm gemini` falling back to a local model | off in every local session | The session already holds a large model. |

The setup is the `TUNED` table in `lib/models.py`. `lm opencode`, `lm opencode serve` and `lm agent` all read it, and the rules page goes to the first two. To tune another model, add a row there. A value you set yourself in `OPENCODE_CONFIG_CONTENT` wins over it.

Model sizes: lm asks zrecover for room for models in Ollama's MLX format too, which Qwen 4 is. Their runner is matched by the model's name.

## Images, speech and large documents

The chat models cannot read a recording or a very large file, and they read images less well than the vision model. opencode reaches those through `lm`, in its shell. The file `share/opencode/lm-tools.md` tells the agent which command does what, and the opencode config loads it into every session.

Tested: an agent on the code model was asked for the text in an image. It ran `lm read` on the file and wrote the right text.

`lm imagine` is left out on purpose. It needs about 44 GB, and a session already holds its own model.

## Asking a stronger model

A session can ask GPT (`lm gpt`), Gemini (`lm gemini`, `lm research`) or Claude (`claude -p`) for a plan or a review. **Every such call stops and waits for your yes.** The prompt shows the command and says which plan it uses. It waits even when opencode is set to accept permissions by itself. Under `run`, `--auto` or `lm opencode serve` nobody is there to ask, so the call is refused and the model carries on without it.

The small local model (`q -m small`) and the image, speech and document tools need no approval.

The rule is `outside_model` in `lib/hookbridge.py`. It reads the command line, so it catches a model that follows the rules, and not one that hides the call inside a script.

## What a session gets from gcc

`lm opencode` packs the owner's gcc into every session it starts. The gcc files go in as instructions (`lib/gccpack.py`), and the owner's safety hooks run inside the server (`share/opencode/lm-gate`). A bare `opencode` gets the skills but neither of those, so the launcher is what makes a session work under the gcc.

| From gcc | Loaded? |
|---|---|
| Skills in `~/.claude/skills` and the project's `.claude/skills` | yes |
| `~/.claude/CLAUDE.md` | yes at `full` and `core` |
| The project's `CLAUDE.md` | yes at `full` and `core`, when the project root holds no `AGENTS.md`, which opencode reads itself |
| The always-on rules in `~/.claude/rules/` | yes at `full` |
| The atone summary and both memory indexes | yes at `full` |
| The allowlisted PreToolUse hooks of `~/.claude/settings.json` | yes, every session |
| Stop hooks and every other hook in `settings.json` | no |

The level is `full` for a cloud model and the large local tiers, and `core` for `small` and `sweep`, whose context is short. `--gcc full|core|off` overrides it, and the `opencode.gcc` setting stands in when you type no flag.

- `full`: the translation sheet (`share/opencode/gcc-translation.md`, which maps each Claude Code tool to its opencode shape), `~/.claude/CLAUDE.md`, every always-on rule (each file in `~/.claude/rules` whose header has no `paths:`), the atone summary, both memory indexes, and the project's `CLAUDE.md`.
- `core`: the sheet, `~/.claude/CLAUDE.md` and the project's `CLAUDE.md`.
- `off`: none of them.

The files are named in place, never copied, so a session always reads the current text. A skill that leans on a rule or a gate finds the rule at `full` and the gate in every session.

The gate is a server plugin every session carries. Before every tool call but a few that touch nothing themselves (`question`, `skill`, `subagent`, `todowrite`, `todoread`; a sub-agent's own calls are checked too), it asks `lib/hookbridge.py`, which runs the PreToolUse hooks of the owner's `~/.claude/settings.json` that the allowlist in `share/opencode/hook-bridge.txt` names, including the shell guards listed in `~/.claude/scripts/hooks/bash-guards.json`. The call is shaped the way Claude Code would hand it to them: shell as Bash, write as Write, edit as Edit, and a patch split into its per-file calls. A hook's refusal reaches the model as the tool's error. A hook that wants the owner gets opencode's own prompt on a screen, which its auto-accept setting does not answer, or a refusal under `run` or `--auto`. The gate fails closed: a hook that cannot run counts as a refusal. `--check CMD` adds one more: a project check that runs after each turn, its failure going back to the model for up to 3 rounds.

The gate also sets up the model's shell. Its wrappers in `share/opencode/ipc-bin` come first on PATH, and `share/opencode/zsh/.zshenv` keeps them there: it runs the owner's own `~/.zshenv`, whose `path_helper` line would put the system folders in front, then restores the order. Without it the model got macOS's Python 3.9 instead of Homebrew's.

`lm opencode serve` carries the same pack and gate (`--gcc`, default `full`). `lm agent` is the exception: its private server loads none of the owner's plugins or skills, and `--gcc` (default `off`, the `agent.gcc` setting) adds the pack after the harness's own instructions.

opencode itself reads instructions from three places only:

- the `instructions` list in its config, which the launcher fills with the pack behind `share/opencode/lm-tools.md`
- `~/.config/opencode/AGENTS.md`, which does not exist on this Mac
- the `AGENTS.md` files from the launch folder up to the project root

It never looks for `CLAUDE.md`, and its Claude Code compatibility reads only the `skills` folder under each `.claude` folder. Everything else in `~/.claude` reaches a session only through the `instructions` list or the gate plugin, both added by the launcher. The skills switch off with `OPENCODE_DISABLE_CLAUDE_CODE=1`. `lm agent` sets it unless you pass `--skills`.

What opencode itself does was read from opencode 2.2.5's own source (its instruction and compatibility plugins) and from `opencode debug config`. What the launcher adds was read from `bin/lm`, `lib/gccpack.py`, `lib/hookbridge.py` and `share/opencode/lm-gate`. Neither rests on a model's account of its own context.

## Setup on a new Mac

1. Install opencode: `brew install opencode`.
2. Put this in `~/.config/opencode/opencode.jsonc`:

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "provider": {
    "ollama": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "Ollama (local)",
      "options": { "baseURL": "http://127.0.0.1:11434/v1", "apiKey": "ollama" },
      "models": {
        "qwen3.6:35b-a3b-mtp-q4_K_M": { "name": "Qwen3.6 35B-A3B (code tier)", "limit": { "context": 262144, "output": 32768 } },
        "gemma4:26b":        { "name": "Gemma4 26B (big tier)",       "limit": { "context": 262144, "output": 16384 } },
        "gemma4:e4b-it-qat": { "name": "Gemma4 E4B (small tier)",     "limit": { "context": 131072, "output": 8192 } },
        "granite4:tiny-h":   { "name": "Granite4 Tiny (sweep tier)",  "limit": { "context": 262144, "output": 8192 } }
      }
    }
  },
  "instructions": ["~/Code/local-models/share/opencode/lm-tools.md"],
  "model": "ollama/qwen3.6:35b-a3b-mtp-q4_K_M"
}
```

3. Check it: `opencode models` lists four `ollama/` names, and `lm opencode run --auto "say ok"` answers.

The key is a placeholder. The local server needs none, and the client library refuses an empty one.

opencode also lists every other model Ollama has installed. Those work if you name them in full (`-m ollama/<name>`), with no display name or size limit set.

## When it fails

| What you see | Cause | Fix |
|---|---|---|
| `ECONNREFUSED` | The server is not running. | Start through `lm opencode`. |
| The model answers once, then every turn takes 30 s | Nothing is holding the model. | Start through `lm opencode`, or run `warm on code 4h` first. |
| Long silence, then a connection error, on `big` or `code` | zrecover stopped the load. `zrecover log 10 --kind kill` shows it. | Start through `lm opencode`. For a bare run: `warm on code 4h`, which takes the grant too. |
| Two sessions share a model | The model stays loaded until the last one closes. | Nothing to do. |
| You switched model inside opencode and it is slow | Only the model named at launch is held. | Quit and start again with `-m`. A switch to `big` or `code` still has its memory grant, so it is slow but not killed. |
| The model prints JSON instead of editing | That model cannot call tools. | Pick one from the table above. |

## Memory

A granted model can still be shed. The grant lifts the size limit for that one model only. If the Mac itself runs short of memory, zrecover acts as it always does, so a session cannot freeze the machine.

The server gives every model a 262k context, and the memory for it is reserved at load. The code model takes 28.0 GB that way and 23.4 GB with a 64k context. Lowering the server default would save that on every load, at the cost of cutting off any request longer than the new limit. It is not changed today.

## lm agent: a read-only agent with limits

`lm agent run "task"` runs a model as an agent through opencode, with limits the model cannot change. It is the first slice of the harness plan: read mode only.

```bash
lm agent run "which file sets the port?"                 # neon, the default parent; leaves this Mac
lm agent run --dir ~/Code/other "compare the two configs" # adds a folder it may read
lm agent run -m small --check ./check.sh "sum column n"  # a local parent needs a check
lm agent run -- "-v means what here?"                    # after --, everything is the task
lm agent answer RUN "b.txt"                              # answer a run paused on a question
lm agent stop RUN                                        # end it and everything it started
lm agent ps                                              # runs working or waiting
lm agent run --ipc lmtest-3fa9 "say hello"               # also talks on claude-ipc as lmtest-3fa9
lm agent continue RUN "and the second file?"             # another turn, same session (--ipc runs)
lm agent wake RUN                                        # hand it the mail waiting for its name
```

What a run gets:

- Its own opencode server, with private config, data and key folders. None of your opencode plugins, MCP servers, agents or `~/.claude` skills load (`--skills` turns skills on). The Google key is copied in memory from opencode's own store (`opencode auth export google`) into the private server, and the private folder is deleted when the run ends.
- Models: Google cloud models (neon by default, hydrogen, any `google/` name) and the local tiers. `--child-model` takes the same names, and the run prepares both models: the key for a cloud one, a lease for a local one.
- No GPT. A GPT or other cloud model is refused with exit 11, because only Google's key is copied in. Codex signs in with a ChatGPT login that opencode cannot use. `lm gpt` is the GPT lane.
- A lease on a local model only when nobody else holds it. A model someone pinned, or leased for longer than the run's hour, is used as it is. See "Leases" below for what happens at the end.

`--ipc NAME` lets a run talk on claude-ipc under its own name:

- The private server gets exactly one MCP server, claude-ipc's, started with `CLAUDE_IPC_ALIAS=NAME`, `IPC_RUNTIME=opencode` and `IPC_MODEL=<the run's model>`, so every message it sends shows "opencode, MODEL" in the receiver's frame. The launching session's own claude-ipc identity is stripped from the server's environment. The model may use the talk tools (send, check, reply, ack, update, accept, decline, cancel, await, status, list, history, board) and not `ipc_register` or `ipc_compose`, and its sub-agents get none. Without `--ipc` the private config is unchanged.
- NAME is registered as a service name, so mail waits for it between turns and after the run ends. `claude-ipc` and `bun` must be on PATH; `LM_AGENT_IPC_MCP` (a JSON list or a command line) names the MCP server's command when it cannot be found beside the claude-ipc binary.
- The run keeps its session in `outputs/agent/RUN/private`, without the key (the key is removed from it at the end of every turn and copied in fresh for the next). `lm agent continue RUN "text"` sends one more turn into that session. It never starts a new session: if the session cannot be reopened it fails and says so. `lm agent stop RUN` ends the session folder and releases NAME.
- `lm agent wake RUN` claims the mail waiting for NAME and sends each message as a turn, with a line naming the sender and message id and asking the agent to answer with `ipc_reply`. It prints a line per message. Nothing calls it for you: no daemon, no schedule; a parent or a watcher runs it.

Leases. At the end, a run gives back only the lease it took:

- It leaves the model loaded if another run uses it, or if someone pinned or leased it for longer since.
- It puts back an earlier, shorter lease that it extended.
- Otherwise it unloads the model.

A run whose runner died has its lease given back by `ps` or `stop all`.
- Tools: read, grep, glob, the `lm-child` sub-agent and a question to you. Writes, edits and every other tool are denied. `--web` adds web search and fetch.
- No shell. An allow list of commands matched as text could not be made safe. Quoting, wildcards and pager options turned "read-only" commands into writes and code execution.
- Folders: the launch folder plus each `--dir`, not the rest of a git repo around them. The layer decides every read, grep and glob itself. It follows symlinks to where they really lead and refuses anything outside those folders.
- Sub-agents: two at once, ten minutes each, read-only, no grandchildren, and they cannot ask you. A sub-agent stopped at its cap makes the run fail, since the answer lacks its work.
- A ten-minute cap on working time (`--timeout`). Time spent waiting on your answer does not count. A paused run keeps its question open for a day.

Secret files are never read. A secret-shaped name means an env file (`.env`, `.env.local`), a key (`*.pem`, `*.key`, `id_rsa`), a credential (`*credential*`, `*secret*`, `auth.json`) or a folder such as `.ssh`. The match ignores letter case and looks through symlinks. A document (`.md`, `.mdx`, `.rst`, `.adoc`) whose name merely contains credential, secret or keychain is about that topic, so it is readable; `credentials.json` or a folder named `secrets` still counts.

| Tool | When it is refused |
|---|---|
| read | The path, or where its symlink leads, has a secret-shaped name |
| grep | ripgrep would open a secret-shaped file for it. A narrower path or an `include` such as `*.py` or `*.{py,ts}` gets past this |
| glob | ripgrep would list a secret-shaped name for it |

A grep or glob is judged on exactly the files it would touch. The layer asks the same ripgrep opencode uses, with the same filter flags plus `--files`, so:

- `.gitignore` and the other ignore files apply. A `.venv` or `node_modules` with an `.env` inside no longer blocks a root grep.
- Symlinks inside the folder are not followed, so they do not count.
- An include or glob pattern means what ripgrep says it means, braces and `!` included.
- A glob pattern that matches a folder name, such as `*`, lists files under that folder even when `.gitignore` ignores it. That is ripgrep's rule, and the check follows it.

The refusal names up to three of the files, so the model can leave them out.

Listing a folder with read still shows such names, never their contents.

`stop` and `answer` take a run id, or a suffix at least four characters long that only one run ends with. `lm agent ps` and `stop all` clean up any run whose runner died. They end its server and tool processes and delete its private folder. `ps --json` shows each run's runner and server pid.

The exit code comes from the run, not the model.

| Exit | Meaning |
|---|---|
| 0 | passed |
| 1 | the check failed, the answer was empty, or a sub-agent hit its cap |
| 4 | paused on a question |
| 10 | the backend failed |
| 11 | the model or key is missing, or the model is not one lm agent can drive |
| 12 | no such folder or run |
| 13 | timed out |
| 130 | stopped |

A backend failure or an empty answer never reaches the check, so an always-pass check cannot turn it into a pass. The answer is the text of the model's last message only. A line it wrote before an earlier tool call never counts.

Step lines print on stderr while the run works, one per finished tool call, with a `>` line for each note the model writes before its steps. `--think` adds the model's reasoning, or one line saying the model gave none. Each run leaves `outputs/agent/<run>/` (steps, events, transcript, answer, result) and one row in `logs/agent-history.jsonl`, readable by you alone. The row holds the run's token counts (input, output, reasoning, cache), summed over the main session and its sub-agents. Its `cost` stays empty, because opencode has no price for these models.

With `--json`, every refusal also prints one JSON line on stdout: a bad `--dir`, a missing opencode, an unusable model, a failed `answer`.

The contract is checked without a real model by `probe/fixtures/agent-contract.py`, which drives the real opencode server with a scripted stand-in model.

## Where the pieces are

| Piece | Path |
|---|---|
| The launcher | `bin/lm`, under `opencode)` |
| The memory grant | `lib/mem-room` |
| The agent's tool list | `share/opencode/lm-tools.md` |
| Session records | `logs/opencode-history.jsonl` |
| The agent layer | `lib/agent`; its runs in `outputs/agent/`, its history in `logs/agent-history.jsonl` |
| opencode's config | `~/.config/opencode/opencode.jsonc` |

Reviewed 2026-11-20.
