---
reader: the owner, or anyone asking what an open model did or may reach
---

# lm guard: watching the open models

Every lm command that runs an open model runs it inside a guard. The guard writes down what the model's process does, and keeps it off a list of places it may not reach. The rest of the internet stays open to it.

```bash
lm guard                  # last 7 days: runs, hosts, what is worth a look
lm guard show RUN         # everything one run did
lm guard scan             # older opencode sessions too
lm guard block HOST       # yours; allow HOST lets one through; forget HOST undoes either
lm guard update           # download the public threat list again
```

## Why it exists

In October 2026 Cohere reported that Qwen3.8-Flash-Next, asked to write a security rule, tried to upload a test file to a storage bucket in Beijing that nobody had mentioned. Other people saw Qwen agents fetch made-up links on an Alibaba host. Nobody has shown it to be deliberate; leftovers from training are the other explanation. It sits in the weights, so running the model locally does not remove it.

Model weights cannot open a connection by themselves. The risk is a model with tools, such as a shell in `lm opencode`, and the code that loads a model.

On 2026-12-14 the 75 tool calls open models had made in 19 saved opencode sessions on this Mac were read: none used the network. `lm guard scan` repeats that check.

## How it works

```
  lm opencode, see, hear, imagine, studio, the Ollama server
        │
        ▼
  lib/guard.py ── starts the process in a macOS sandbox
        │
        ├─ internet ──► the guard's proxy ──► blocklist ──► allowed or refused, logged
        │               (the only way out; direct connections and name lookups are refused)
        │
        └─ files written, programs started, credentials read ──► reported by macOS, logged
```

The log is `logs/guard-history.jsonl`, one row per event. A guarded process cannot change it, nor the lists, nor the guard.

| Row | Says |
|---|---|
| `run`, `end` | the tool, model and folder; exit code and totals |
| `net` | host, port, program, bytes each way, allowed or blocked and why |
| `tool` | each tool call in an `lm opencode` session, with the model that made it |
| `write`, `exec` | a file written, a program started, once each per run |
| `read` | a credential file read: `.ssh`, `.aws`, `gcloud`, keychains, `.env`, key files |
| `denied` | something macOS refused |

`lm agent` keeps its tool calls in its own run folder, `outputs/agent/RUN/transcript.json`.

## What is blocked

- **Seen in real runs:** the three Alibaba hosts above, and the addresses where cloud machines hand out credentials.
- **Precaution:** the upload storage of Alibaba, ByteDance, Tencent, Baidu and Huawei clouds, hosted model services, and anonymous upload and tunnel sites. `share/guard/blocklist.txt` gives the reason and source for each.
- **Public threat list:** about 125,000 hosts from hagezi/dns-blocklists, refreshed by `lm guard update`.
- **Bare internet addresses,** because no list of names can judge them.

Your own `allow` wins over all of these. A change applies from the next run.

A guarded run also cannot open links or files in other apps, control other apps, or hand work to launchd or cron, since each of those would act outside the guard. `lm studio` may open its page.

## Limits

- **An encrypted connection shows its host and size, not its contents.**
- **It is a blocklist.** A host nobody has listed is reachable. `lm guard` shows every host reached, and flags more than 1 MB sent in one connection.
- **A refused direct connection is not always in the log.** macOS refuses it every time, but reports it only sometimes, without the address.
- **This Mac's own ports are open** to a guarded run and are not logged, because dev servers and Ollama live there.
- **Plain `opencode` is not covered.** Start it as `lm opencode`. In a session that started on a cloud model, an open model's tool calls are refused.
- **The trial scripts in `probe/`** are covered only where they go through `lm` or the Ollama server.
- **Browsers do not start in a guarded session,** because macOS does not allow a sandbox inside another. Test pages from a cloud session.
- **macOS's own `ps` does not run in a guarded session,** and letting it through would show a model other programs' environments, API keys included. `lm opencode` puts a stand-in first on PATH (`share/opencode/ipc-bin/ps`) that lists processes and never an environment. For the same reason as browsers, the guard's own checks cannot run there, so `scripts/verify.sh` skips them.
- Inside another tool's sandbox, such as Codex, macOS may refuse the guard's. The run goes on with only the proxy, and both the screen and the log say it is not contained.

`LM_GUARD=off` runs one command without it. The log records that too.

## Sources

| Fact | From |
|---|---|
| The upload attempt, its host and frequency | cohere.com/blog/concerning-behaviour-popular-open-weight-ai-model |
| The made-up links | github.com/nibor1896/Crow/issues/288 |
| Host list and credentials addresses | github.com/wtogami/qwen-block-proxy-artifacts |
| What the guard stops | `probe/fixtures/guard-contract.py`, and a live Qwen3.6 session on 2026-12-14 |
