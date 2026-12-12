# lm download: see and manage model downloads

Owner, verbatim: "Is there a way to see and manage the downloads in lm itself? I wanna make lm be my gateway to
all of this too, similar to the cache work I asked you to do".

## Why build it

- `lm` has no download verb. `lm cache` lists only finished Ollama models. Cost: an interrupted pull leaves
  gigabytes nothing shows. Check: `lm download` lists them and `lm download clear` frees them.
- Today a 36 GB pull was cut four times and needed two throwaway scripts to finish. Check: `lm download start`
  retries and survives a closed terminal.
- Seen on disk: Ollama 0.40.22 writes part files as `blobs/*.tmp`, while `bin/lm-serve` looks for `*-partial*`.
  Cost: a long pull is cut as "idle". Check: the server log shows no idle stop while a `.tmp` file is fresh.

Kind of change: a new capability.

## How this repo already does it

| Decision | Here today | Evidence | Plan |
|---|---|---|---|
| Verb wiring and help | a `lib/` module, a case in `bin/lm`, an entry in `verbs.toml`, a help spec | `bin/lm` `cache)` case; `lib/cache.py` | follow |
| Delete confirmation | the gcc yes/no prompt, `--yes` with no terminal | `lib/cache.py` `confirm` | reuse |
| State between calls | a folder under `~/.config/lm/`, override env var for tests | `lib/rc.py` `STATE` | follow |
| Work started elsewhere | named and left alone | `lib/rc.py` `others`, `stop` | follow |
| Background work | its own process session, stop by signalling it | `imagine-kit/kit.py` `download` | follow |
| Hugging Face filters | one `--include` per pattern | `imagine-kit/kit.py` `download` | follow |
| Talking to Ollama | `ollama_ensure`, then the server | `bin/_lib.sh` | HTTP API only: a bare `ollama` call can start the desktop app, which happened today |

## What must keep working

| Must still hold | Why | Check that fails if lost |
|---|---|---|
| `lm cache` lists and clears as before | shipped today | `cache-contract.py` |
| `lm cache clear` never deletes a model still downloading | it is unused until something names it | `download-contract.py` |
| A download lm did not start is never stopped or deleted while running | someone else owns it | `download-contract.py` |
| Finished models survive `lm download clear` | layers are shared and re-downloads cost hours | `download-contract.py`, and a dry run on the real store |
| `lm studio download` unchanged | separate kit | `imagine-kit/tests/test_kit.py` |
| The server still stops when nothing runs | nothing stays warm | server log after the pull ends |
| The disk budget warns and never blocks | `CLAUDE.md` hard rule 3 | read of the start message |

## The shape

```
lm download [list] [--json]          downloads and their progress, lm's and others'
lm download start NAME [--include P] in the background; also resumes
lm download stop NAME                lm's own only; part files stay
lm download clear [NAME...]          delete unfinished data [--dry-run] [--yes]
```

`NAME` with a `/` and no `:` is a Hugging Face repo; anything else is an Ollama tag (`hf.co/...` included).
`lib/download.py` holds it: a record per download in `~/.config/lm/downloads/`, and one detached worker that
pulls, retries five times and writes progress. Ollama layers are loose when no file under `manifests` or
`manifests-v2` mentions them. If any manifest cannot be read, or any pull is running, nothing of Ollama's is
deleted.

## What runs first

`lm download` on the real machine while today's pull is in flight: it must name `qwen3.8:27b`, show bytes, and
say lm did not start it.

## Order and limits

1. Module, then tests with a stand-in Ollama server and downloader.
2. Cache protection and the `lm-serve` part-file pattern.
3. Wiring, help, docs, changelog.

Not touched: the image kit's downloader, the download hints inside `see` and `imagine`, any default model.
