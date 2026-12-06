# ACP probe: would driving Google models over ACP make lm more usable?

**Verdict: drop.** ACP gives no measurable speed gain, and for opencode the HTTP API that `lm agent` already uses is richer; only gemini-cli gains something (approvals, visible thinking) that `lm gemini` as a one-shot web and context lane does not need.

Everything below was measured on 2026-12-06 with model `gemini-4-neon`, gemini-cli 0.72.0, opencode 2.2.5. Cloud use: 25 prompts (20 timing, 5 capability checks); the `info` handshakes made no model calls. A tool turn makes more than one model request behind one prompt, so the request count is higher than 25. No keys were printed. Every process was killed (`pgrep` for `gemini --acp`, `opencode acp`, `opencode serve --stdio` returns nothing).

## 1. Spec version and methods

Both agents answered `initialize` with `protocolVersion: 1`. The raw message logs are the `*.jsonl` files in `/private/tmp/claude-501/s/167469125275/scratchpad/acp-probe/`.

Source for the method names: the `@agentclientprotocol/sdk` bundled inside gemini-cli, in `/Users/alcatraz627/.local/share/gemini-cli/lib/node_modules/@google/gemini-cli/bundle/gemini-3QGW7DCE.js` lines 14736-14762:

- `PROTOCOL_VERSION = 1`
- Agent methods: `initialize`, `authenticate`, `session/new`, `session/load`, `session/prompt`, `session/cancel`, `session/close`, `session/fork`, `session/list`, `session/resume`, `session/set_mode`, `session/set_model`, `session/set_config_option`
- Client methods: `session/update`, `session/request_permission`, `fs/read_text_file`, `fs/write_text_file`, `terminal/*`

gemini-cli's own page is `.../bundle/docs/cli/acp-mode.md` (it points to agentclientprotocol.com; I did not fetch the site). Observed differences: gemini-cli picks the model with `-m` and also offers `session/set_model` (unstable); opencode exposes model, effort and mode as `configOptions` (`session/set_config_option`) and takes the model from `OPENCODE_CONFIG_CONTENT`. opencode also advertises `session/list|fork|resume|close|delete` and `_meta opencode/child-session-updates`.

## 2. Timings (seconds, one run each, n=1)

ACP column: same session, five prompts in a row. One-shot column: five separate processes. Model latency swings 2-6 s between identical prompts, so differences under about 1 s are noise.

| Prompt | gemini ACP first token / total | `lm gemini -m neon` total | opencode ACP first token / total | `opencode run --standalone` total |
|---|---|---|---|---|
| 1 ready (cold: spawn + initialize + session/new + prompt) | 5.10 / 5.37 (init 0.80, session/new 0.03) | 4.35 | 5.77 / 5.80 (init 0.23, session/new 0.39) | 3.16 |
| 2 17*23 | 3.73 / 3.99 | 3.93 | 2.46 / 2.49 | 3.47 |
| 3 capital of France | 4.57 / 4.75 | 4.08 | 4.29 / 4.29 | 3.00 |
| 4 synonym of fast | 2.40 / 2.68 | 4.71 | 2.30 / 2.32 | 6.10 |
| 5 opposite of cold | 1.75 / 2.04 | 4.24 | 3.10 / 3.11 | 3.47 |
| Mean, prompts 2-5 | 3.11 / 3.37 | 4.24 | 3.04 / 3.05 | 4.01 |

Reading: warm ACP turns beat a fresh process by roughly 0.9 s (gemini) and 1.0 s (opencode), about the size of the noise. Turn 1 over ACP is not faster than a one-shot. The first-token numbers equal the total on short answers because the whole reply arrives as one `agent_message_chunk`; there is nothing to stream on a one-word answer. First-token for the one-shot calls was not measured (their CLIs print only at the end).

## 3. Capability checks

| Check | gemini-cli 0.72 over ACP | opencode 2.2.5 over ACP |
|---|---|---|
| Thinking streams | Yes. `agent_thought_chunk` updates: 3 in the write-file turn, 18 in the web-search turn. Absent on trivial prompts. | Not seen. No `agent_thought_chunk` in any run (only trivial prompts and one write; not conclusive). The HTTP path has `session.reasoning.ended`, which `lm agent` already shows. |
| Permission arrives as `session/request_permission` | Yes, with default settings. Options `proceed_always` (allow_always), `proceed_once` (allow_once), `cancel` (reject_once), plus a `diff` (oldText `old\n`, newText `hello\n`). Log: `/private/tmp/claude-501/s/167469125275/scratchpad/acp-probe/gemini-perm-deny.jsonl` | Only if the config says ask. With the owner's config the write ran with no request (`opencode-perm-deny.out.json`: file became `hello`). With `permission {"edit":"ask","bash":"ask"}` it arrived with options `once`, `always`, `reject` and a diff. Log: `opencode-perm-ask.jsonl` |
| Client can deny | Yes. File stayed `old`. The model was told the call was cancelled and replied in text (turn ended `end_turn`). | Yes. File stayed `old`. The whole turn ended `stopReason: cancelled`, with no model reply after the refusal. |
| Google web search kept | Yes. Tool `google_web_search` arrives as `tool_call` kind `search` titled `Searching the web for: "..."`, then `completed`. Two searches ran, then `web_fetch` (kind `fetch`) which failed. | Not tested (budget). |
| Cancel mid-answer | Yes. `session/cancel` notification sent after 2 message chunks (83.40 s into a tool-heavy turn): prompt returned `stopReason: cancelled` 0.03 s later, and 0 updates arrived in the next 1.5 s. Session reuse after cancel was not tested (budget). | Not tested (budget). Stop reason `cancelled` does exist (seen after the denial). |
| Model selection | `-m gemini-4-neon` works though `availableModels` does not list it (`currentModelId` showed it). | `google/gemini-4-neon` took effect via `OPENCODE_CONFIG_CONTENT`. The `model` config option also lists every `ollama/...` model, so one session list covers local and cloud. |

Client quirks hit while probing (each is a cost of adoption):

1. gemini-cli reads the target file through `fs/read_text_file` before it asks permission, and a client that returns ENOENT for a new file makes the write fail with no permission request at all (my first run). A real client must serve that call properly.
2. `opencode acp` rejects `--standalone`. It spawns its own `opencode serve --stdio --port 0` child per client, so it is private by construction, but it is a different startup path from the `opencode serve` that `lm agent` controls.
3. The two agents differ on every setup detail (modes `default/autoEdit/yolo/plan` vs `build/plan`, permission option ids, model selection, what a denial means), so "one protocol" still needs a per-agent adapter.

## 4. Usability verdict

| Owner ask | Over ACP | Beats what exists? |
|---|---|---|
| Ask-me-for-approval | Works on both, with a diff. gemini by default; opencode only with `permission` set to ask. | opencode: no. `lm agent` already gets `permission.asked` with an `action` field and decides per path in the guard (`/Users/alcatraz627/Code/local-models/lib/agent` lines 967-989); ACP's request has no such action field, so that logic would have to be rebuilt from `kind` and paths. gemini: yes, `lm gemini` headless has no approval path. |
| Visible thinking | gemini yes, as updates. | opencode: no gain, `lm agent` already shows reasoning (lines 1038-1043). gemini: new, but `lm gemini` is a one-shot lane and nobody watches it think. |
| Faster multi-turn | About 1 s per turn, within noise. | Not meaningfully. |
| One protocol for several agents | Real but partial: one JSON-RPC client drove both, and opencode's list even includes the ollama models. | Costs an adapter per agent anyway (section 3). Today the owner uses two agents; a third is not on the table. |

**Cost to adopt:** a client of about 200 lines (`acp_client.py` is that, stdlib only) plus a UI for approvals and thinking in `lm`, plus per-agent adapters and tests. It does not remove the HTTP path, because sub-agent and child-session control in `lm agent` is richer there.

**Recommendation: drop.** If the owner later wants interactive gemini-cli sessions (approve a write, watch it think), build only that, as a small gemini-only `--approve` mode on this client; do not move `lm agent` off opencode's HTTP API.

## 5. Files

- Client: `/private/tmp/claude-501/s/167469125275/scratchpad/acp-probe/acp_client.py` (usage in its docstring: `acp_client.py gemini|opencode info|timing|perm-deny|perm-allow|perm-ask|search|cancel`)
- One-shot timer: `/private/tmp/claude-501/s/167469125275/scratchpad/acp-probe/oneshot.py`
- Raw message logs (every JSON-RPC message with timestamps): `/private/tmp/claude-501/s/167469125275/scratchpad/acp-probe/*.jsonl`
- Scenario outputs: `/private/tmp/claude-501/s/167469125275/scratchpad/acp-probe/*.out.json`
- Caveats: n=1 per cell; the permission-denied gemini turn took 31 s end to end (latency spike, not ACP); the first gemini permission attempt was a client bug (quirk 1) and is counted in the 25.
