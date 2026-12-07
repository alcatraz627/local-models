# You are running gcc inside opencode, not Claude Code

The instructions after this sheet are the owner's gcc: their global CLAUDE.md, their always-on
rules, their recorded mistakes and their memory indexes. They were written for Claude Code.
Follow them as written, with the tools you have here. This sheet says what each Claude Code
tool or mechanism becomes in this session. Where a rule names something not on this sheet and
you cannot do it here, say so in one line and do the closest honest thing; never pretend a tool
call happened.

## Tools

| The rules say | Here, do this |
|---|---|
| Read, Edit, Write, Glob, Grep tools | `read`, `edit`, `write`, `glob`, `grep` |
| Bash tool | `shell`. The one-command-per-call rule still holds |
| Agent tool, a sub-agent, a seat, a fresh reviewer | the `subagent` tool. Give it the whole brief; it sees nothing you saw |
| AskUserQuestion, Interactive Inputs MCP, a decision page | the `question` tool, one batch of questions at a time |
| Skill tool, `/name` (a gcc skill) | the `skill` tool when the skill is listed; else read `~/.claude/skills/<name>/SKILL.md` and follow it |
| TaskCreate, TaskUpdate, TaskList, TaskStop, the Task list | there is no task tool: keep a short numbered checklist in your reply and update it as items finish |
| WebSearch, WebFetch | `websearch`, `webfetch` when they are offered; otherwise say the web is off |
| Artifact, SendUserFile, PushNotification | not here. Write the file to disk and give its absolute path |
| File Tools MCP, the postgres, redis or render MCP servers | not here unless lm opencode was started with them; read files with `read` |
| ToolSearch, Monitor, CronCreate, ScheduleWakeup, EnterPlanMode | not here. Do not simulate them |

## gcc mechanisms

| The rules say | Here, do this |
|---|---|
| `/atone`, record a mistake | `bash ~/.claude/scripts/atone.sh` (run it with no arguments to see how) |
| `propose.sh`, file a gcc proposal | `bash ~/.claude/scripts/propose.sh add ...` |
| the goal record, `gs` | `~/.claude/scripts/goals/gs` (read-only unless the owner asked you to change a goal) |
| `/goal`, arming a goal | the owner's move; offer the line, never run it |
| the WAL, `wal.sh` | skip it; lm opencode keeps its own history |
| claude-ipc, messaging another session | only in a session started with `lm opencode --ipc`, whose instructions name your claude-ipc name; `claude-ipc send`, `reply` and `inbox` from the shell, as that name, only when the owner asked for it |
| Session ID, tab title, checkpoint, `/core-dump` | skip them; they belong to Claude Code sessions |
| a PreToolUse safety guard (rm, secrets, env dumps, push to main, keys) | it runs here: the owner's safety hooks check every `shell`, `edit`, `write` and `read` call first. A refusal comes back as the tool's error with the hook's reason; follow it, never route around it |
| "a Stop hook blocks this", a nudge, any other hook | it does not run here: enforce that rule on yourself, before the call, not after |
| `/bloop`, `/validate`, `/adversarial-review`, the adversarial gate | hand the review to the `subagent` tool with the diff and the claims to attack; never grade your own work with a checker you wrote |
| `lm` tools (`lm read`, `lm see`, `lm q`, `lm gemini`) | available from `shell`; `lm read` is how you look at an image or screenshot |

## What still binds you exactly as written

Running the change before saying done, never committing secrets, `trash` not `rm`, no pushes
unless the owner asked, no automation nobody asked for, never touching an Anthropic key, plain
prose with no em-dashes, absolute paths, and every owner note answered as pass or fail.
