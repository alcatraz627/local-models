---
reader: the owner first, then a reviewer model
status: plan only, no code changed
---

<!-- sessions: catchup-usab-7e@2026-12-07 -->

# lm as the one door: gcc inside opencode, the phone, coding servers, sub-agents

## What you decide

Four calls, each with a default applied (silence means the default):

1. **Coding servers from the phone go through the csync Mac agent's signed rows, which call
   `lm rc`.** One implementation on the Mac (`lm rc start|stop|status claude|codex`), two front
   doors: your terminal, and the phone with your fingerprint signature. Default: yes.
2. **Two on-demand services, off at login, `gcc-claude-rc` and `gcc-codex-rc`,** registered with
   `gcc-schedule` so Switchboard lists them. No LaunchAgent that starts at login. Default: yes.
   (This is phone-plan question 4, still open.)
3. **Upgrade opencode 2.2.5 to the current 2.3.x before building the gcc feed.** Sol found that
   2.3.1 restores the `CLAUDE.md` fallback and the plugin hook surface is unproven in 2.2.5.
   Default: yes, after slice 0 runs the same probe on both.
4. **Which models the phone's main chat model may hand work to.** Default: every local tier and
   the Gemini names; GPT only when you name it per chat, because it is the scarce one.

## The short answers to your notes

**gcc into lm opencode.** You were right to push. The gateway plan's 600-word hand-written pack
was too thin, and I am replacing it. The real reason it was thin is that raw gcc text gives
orders about tools opencode lacks (TaskCreate, the Agent tool, /atone, "a Stop hook blocks
this"). That is fixable with translation, not by cutting. The new design feeds gcc nearly whole:
`CLAUDE.md`, every always-on rule, the atone TL;DR, both memory indexes, `LOOKUP.md` and the
skills, behind one translation sheet that maps each Claude Code tool to its opencode
counterpart or to the gcc shell script that does the same job. It also runs your real hooks,
the same scripts in `~/.claude/settings.json`, against opencode's tool calls. Measured size of
the always-on part: about 12,000 words, which is roughly 16,000 tokens (CLAUDE.md 2,609 words;
the 29 always-on rules about 9,000). That fits any cloud model and the local code tier.
`lm agent` stays isolated on purpose: it is the read-only harness, and its fence was the point
of the brittleness work. It can opt in to the same pack with `--gcc`.

**The phone and models.** This is already planned and half built:
`/Users/alcatraz627/Code/local-models/.claude/output/20261206-1441-lm-brittleness-plan/phone-plan.md`.
Slice 1 shipped (`lm net` status, wake and release with a manager mark). Slices 2 to 6 are open:
Pi relay routes, the phone's Models section, a streaming chat call, coding servers, and holding
off sleep. This plan folds in the two things you added: the full model list for the chat
picker, and sub-agents for the chat's main model.

**Is lm the right tool for starting claude and codex rc servers?** Yes for the Mac-side command,
no for the phone's authority. `lm` is where you already go for anything outside Claude Code, and
`lm net status` already reports whether those servers run (`lib/lmnet.py:142`). But a phone
must not start a coding server with a device key alone. The csync Mac agent already checks your
fingerprint signature for every Switchboard action (`csync/agent/switchboard.go:142-155`), so
the phone's start and stop go through it, and it runs `lm rc`. Same command, same log, one
signature gate.

**Sub-agents for the main model.** `lm agent` already has a sub-agent, `lm-child`, on one fixed
model (`lib/agent:627`). The change gives it one named sub-agent per allowed model (`lm-small`,
`lm-code`, `lm-neon`, ...), so the main model picks a model per hand-off the way Claude Code
picks one per Agent call. The phone's chat runs on that harness through the streaming call in
phone slice 4.

```
 you at the Mac            csync phone app
   |                          |  mesh token
   |                          v
   |                       Pi assistant ---- /mac/* relay (phone slice 2)
   |                          |  lm net device key, Tailscale only
   v                          v
  lm  ─────────────────── lm net :5119 ── status · warm · release · models · chat
   |                                          |                         |
   ├─ lm opencode  (gcc pack + hook bridge)   |              lm agent harness
   ├─ lm agent     (read-only, --gcc opt-in)  |              main model + lm-<model> children
   └─ lm rc start|stop|status claude|codex <──┘ via csync Mac agent, signed rows only
```

## Why there is work (evidence)

| Observation | Cost | Check that flips when done |
|---|---|---|
| opencode reads `AGENTS.md`, never `CLAUDE.md`; no `rules/*.md`; no hooks (gateway plan section 1, verified with `opencode debug config`) | The hydrogen run on frontdesk: graded itself 33 of 33 with its own checker, eight visible misses (`frontdesk/.claude/output/20261206-ui-trial/hydrogen-opencode-review.md`) | `lm opencode run` asked "which rules bind you about verification" quotes `exercise-based-verification`; a planted `rm -rf` is refused by `safe-delete.sh` |
| `lm agent` sets `OPENCODE_DISABLE_CLAUDE_CODE=1` and writes a 15-line instruction file (`lib/agent:449`, `INSTRUCTIONS` at `lib/agent:77`) | No gcc reaches the read-only harness at all | `lm agent run --gcc` shows the pack in `opencode debug config` of its private server |
| No command starts or stops a coding server on the Mac; `pgrep -fl remote-control` found none (phone-plan sources) | The phone card's second half has nothing to call | `lm rc start claude`, then `lm net status` reports `claude_rc: true` |
| `lm net` has no model list or chat call; routes are see, imagine, warm, release, status (`lib/lmnet.py:399-401`) | The csync chat picker shows one "Mac (small, no tools)" model from a separate service on 5125, stopped in pm2 | `GET /v1/models` lists every `-m` name with kind, size, warm state |
| `lm-child` has one model for the whole run (`lib/agent:627-630`) | The main model cannot pick a cheaper or stronger helper per task | A run whose prompt asks for a vision read and a code read starts two children on two models, both named in the result |

## What must not break

| Must still hold | Why it matters | Check that would catch its loss |
|---|---|---|
| `lm agent` without `--gcc` loads nothing from `~/.claude` | Its fence is the reason it is safe to point at any folder | `probe/fixtures/agent-contract.py` (31 tests) plus a new test: private server's `debug config` has one instruction file |
| `lm agent` never gets a shell, never edits | Read-only harness | Existing contract tests on `agent_rules` (`lib/agent:585`) |
| Bare `opencode` is unchanged | The owner uses it outside lm | `opencode debug config` from `~` before and after: identical |
| `lm net` refuses unapproved devices before dispatch (`lib/lmnet.py:305`) | Phone-facing door | `probe/fixtures/net-contract.py` (35 tests) unchanged |
| Nothing warm by default; a network wake is always a lease, never forever | Hard rule 1 | net-contract lease tests; `warm status --json` after login shows nothing loaded |
| Coding servers cannot start from a device key alone | A stolen Pi token must not start an agent with your login | New net test: `/v1/rc/start` does not exist on `lm net`; csync agent test: unsigned start refused |
| Work repos under `~/Code/Versable` are never auto-sent to a cloud model | Standing constraint | research contract A3; new test: `lm opencode -m neon` in a Versable folder refuses without `--dir` consent |
| The repo is public: no keys in generated packs or logs | Standing constraint | `git diff --stat -G "AIza\|sk-\|ghp_\|BEGIN .*PRIVATE KEY"`; pack builder test that a planted key in a memory file is redacted |
| `scripts/verify.sh` 62 of 62, usage contract 112 | Suite health | run both after each slice |

## How this repo already does these things

| Decision | Existing way | Evidence | Adopt or deviate |
|---|---|---|---|
| Config for an opencode run | Inline JSON, never the owner's config file | `bin/lm` `OPENCODE_CONFIG_CONTENT` near line 794; `build_config` at `lib/agent:622` | Adopt |
| Gating a model's tool call | Rule set to `ask`, the runner answers over HTTP after its own check | `lib/agent:871` (permission reply), `lib/agent:960` (`permission.asked`) | Adopt, and extend from paths to hooks |
| Network door to this Mac | `lm net`, device key plus device header, Tailscale or localhost | `lib/lmnet.py:305`, phone slice 1 | Adopt |
| Owner-signed remote actions | csync Mac agent, Switchboard rows | `csync/agent/switchboard.go:142-155` | Adopt |
| On-demand services | gcc scheduler and `gcc-schedule register`, named `gcc-*` | `rules/no-opaque-login-items.md` | Adopt |
| Model names | `lib/models.py`, one vocabulary for 11 tools | commit aa69b18 | Adopt for the model list and child agents |
| Running gcc hooks outside Claude Code | none found (`rg -l "hook_event_name" ~/Code` outside `.claude` found no caller) | | New precedent: the hook bridge |

## What gets built

| ID | Directive | Check |
|---|---|---|
| G1 | `lm opencode` loads the gcc pack through inline `instructions`: `CLAUDE.md`, every always-on rule, atone TL;DR, global and project memory indexes, the project's `CLAUDE.md` when it has no `AGENTS.md`. Files are read in place, never copied, so they never go stale | `opencode debug config` under `lm opencode` lists each file; a test asserts the list equals `rules/00-index.md`'s always-on set |
| G2 | A translation sheet (`share/opencode/gcc-translation.md`, loaded first) maps each Claude Code tool and gcc mechanism to what to do in opencode: TaskCreate to `todowrite`; Agent to the `lm-review` or `lm-<model>` sub-agents; `/atone`, `propose.sh`, `gs`, `claude-ipc`, `wal.sh` to the same shell scripts; "a hook enforces this" to "the lm bridge enforces this" or "nothing enforces this here, do it yourself", per hook | A fixture lists every tool name the always-on text mentions (`rg -o` over the pack) and fails on any without a row |
| G3 | Hook bridge: bash, edit and write are set to `ask`; the launcher builds Claude-hook JSON for each request and runs the matching PreToolUse hooks from `~/.claude/settings.json`, answering deny on exit 2 with the hook's message passed back to the model | Planted `rm x` is refused with `safe-delete.sh`'s message; planted `git push origin main` gets the push guard's text; a harmless `ls` passes |
| G4 | The bridge runs on an allowlist of hooks it can feed correctly (fields it cannot supply, like a Claude transcript path, rule a hook out), listed in a file with the reason per hook | A test that every hook on the list exits 0 on a benign call with bridge-built JSON |
| G5 | Stop hooks and the project checker run after each finished turn (with Sol's correlation fixes: subscription before submit, per-input completion, a deadline supervisor), and their output goes back to the model as the next prompt, up to a round cap | Sol's fixtures: dropped stream, hung checker, two sequential prompts, cancellation; none records `passed` |
| G6 | `lm agent --gcc` opts the read-only harness into G1 and G2; never G3 (no shell to guard) | agent contract: with and without the flag |
| G7 | `lm rc start`, `stop` or `status`, for `claude` or `codex` (`--dir ~/Code`), starting `claude remote-control` and `codex remote-control` as the two named on-demand services, with a lease like warm | `lm rc start claude`, `lm net status` says true, `lm rc stop claude`, `pgrep -fl remote-control` empty |
| G8 | `GET /v1/models` on `lm net`: every name from `lib/models.py` with kind (local, gemini, gpt), size, loaded or not, and whether it leaves the Mac | net-contract test; the Pi relay passes it to the chat picker (phone slice 2) |
| G9 | `lm agent` gains one sub-agent per allowed model, from settings, so the main model picks a helper per hand-off; the result lists each child with its model | Contract test with two children on two models; a child on a model not allowed is refused |
| G10 | Phone slice 4 (streaming chat on `lm net`) runs on the `lm agent` harness with G9's children, replacing the 5125 service | phone-plan acceptance 11, plus a chat that hands one part to a second model |

## The interfaces

```
lm opencode [--bare] [--gcc full|core|off] ...     default full for cloud and code tier, core for small
lm agent run --gcc ...                              opt-in, read-only
lm rc start|stop|status [claude|codex] [--dir D] [--for 8h] [--json]
GET  /v1/models  -> {models: [{name, kind, size_gb, loaded, unloads_at, leaves_mac}]}
POST /v1/chat    -> streamed steps and answer; body {model, children: [...], messages}
share/opencode/gcc-translation.md                  tool and mechanism map
share/opencode/hook-bridge.json                    allowlisted hooks with reasons
lib/hookbridge.py  run_hooks(event, tool, input, cwd) -> (allow|deny, message)
```

## First running slice

Slice 0 is a probe, not a feature, because three load-bearing facts are unproven on 2.2.5:
whether inline `instructions` add to or replace the config file's list; whether an `ask` on bash
reaches the HTTP permission API while the TUI is attached; and whether 2.3.x changes either.
Command: a throwaway script under the scratchpad that starts `opencode serve`, posts one prompt
asking the model to run `rm /tmp/lm-bridge-probe`, answers the permission request by running
`safe-delete.sh` with bridge-built JSON, and prints the verdict. Proof: the file still exists and
the model's transcript shows the hook's refusal text. Then the same on 2.3.x.

## Order

| Slice | Ships | Owner needed |
|---|---|---|
| 0 | Probe on 2.2.5 and 2.3.x | no |
| 1 | G1, G2, G6: the pack and the translation sheet | no |
| 2 | G3, G4: the hook bridge for PreToolUse | no |
| 3 | G5: Stop hooks and the checker, with Sol's fixes | no |
| 4 | G8: model list on `lm net` | no |
| 5 | G9: per-model children | call 4 |
| 6 | G7: `lm rc` and the two on-demand services | calls 1 and 2 |
| 7 | Phone slices 2 to 4 with G10 (Pi relay, Models section, streaming chat) | Pi and phone in hand for acceptance |

The usability batch (#21 to #26) runs alongside: settings (#23) is where call 4's allowed-model
list lives, and the run header (#24) shows the gcc pack level in its second line.

## Model plan

```
slice 0 probe        → main · opus · medium · needs judgment on what the probe proves
slices 1-4 build     → seat · sonnet · medium · patterns exist (build_config, net routes)
slice 2-3 review     → seat · sol (lm gpt) high + /bloop validator · the gate is the risky part
slice 6 review       → main · opus · decides what a network device can start
```

## Not touched

The tailnet opencode server (#19) stays as the gateway plan has it, revised per Sol's critical
finding (loopback plus tailnet-only HTTPS ingress, not a raw bind) before any build. claude-ipc
(#18) waits for slice 2, because the bridge decides how an opencode session reaches the ipc CLI.

## Not authorized by this plan

Writing `AGENTS.md` into anyone's repo; editing `~/.config/opencode/`; loading the postgres,
redis or render MCP servers by default; any login-time LaunchAgent; the phone starting a coding
server without your signature.

## Sources

- Gateway plan and Sol's review: `/Users/alcatraz627/Code/local-models/.claude/output/20261207-opencode-gateway/plan.md`, `sol-review.md` in the same folder
- Phone plan: `/Users/alcatraz627/Code/local-models/.claude/output/20261206-1441-lm-brittleness-plan/phone-plan.md`
- Word counts: `wc -w ~/.claude/CLAUDE.md ~/.claude/rules/*.md` on 2026-12-07
- Hooks per event from `~/.claude/settings.json`: PreToolUse 63, PostToolUse 31, Stop 15, UserPromptSubmit 28, SessionStart 9
- `codex --help` lists `remote-control` (experimental); `claude remote-control` runs on the Pi (`csync/ops/pi-control/claude-rc.service:13`)
- Plugin hook names were not found as literals in the 2.2.5 binary (`rg -a "tool.execute.before"`): UNCONFIRMED, which is why the bridge uses the proven permission path, not a plugin
