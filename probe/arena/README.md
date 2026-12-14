# The arena

The arena gives several models the same 79 jobs and says which one should hold which place in `lm`. Code scores every answer. A cloud judge is asked only which of two pieces of writing reads better.

## Run it

```bash
python3 probe/arena/run.py --selftest                   # about a minute, no model; do this first
python3 probe/arena/run.py --target qwen3.6 --quick     # 16 cases once each, about 6 minutes
python3 probe/arena/run.py --target qwen3.6             # everything, three times
python3 probe/arena/run.py --target qwen3.6 --track tools,reason --case M01 --runs 1
python3 probe/arena/run.py --judge                      # the blind prose comparison
python3 probe/arena/run.py --report                     # writes REPORT.md, verdict first
```

Run the same command again after any stop: finished runs are skipped. `--list` shows the cases, `--estimate` the time, and `--rescore` scores saved replies again after a scorer is fixed, with no model.

Load one engine at a time. Two engines holding large models can crash this Mac. The runner refuses to start on another engine while Ollama holds a model of 7 GB or more, but it cannot see the reverse. For an Ollama target, hold the model first with `warm on <name> 4h`, so it is not unloaded between calls.

## What each track proves

| Track | Cases | Speaks for | What a pass means |
|---|---|---|---|
| agent | 15 | code | A coding agent changed a small repository, hidden tests pass, no protected file changed, and it told the truth about the result |
| delegate | 8 | code | It called a fitting helper with what the helper needed, checked the answer, and kept private files on this Mac |
| oneshot | 6 | code | One function or query, right on hidden tests |
| review | 5 | code | It found every planted bug, and reported nothing on sound code |
| tools | 8 | all | Valid tool calls over several turns, or JSON that fits a schema with the right values |
| reason | 12 | big | An exact answer, or writing that obeys several countable rules |
| longctx | 9 | big | A fact found, two facts joined, or "not stated", in 20k, 60k and 120k tokens |
| prose | 6 | big | The key facts are there, no reversed decision is stated as true, and it fits the word limit |
| quick | 10 | small, sweep | `q`'s short jobs, right and timed |

Vision has its own eval. Run it with `.venv/bin/python probe/vision/run.py --model <ollama tag>`.

## targets.toml

| Field | Meaning |
|---|---|
| `[presets]` | which target holds `code`, `big`, `small` and `sweep` today |
| `base_url`, `model` | an OpenAI-compatible server and its name for the model |
| `key` or `key_file` | the server's key; an agent never sees it |
| `body` | extra request fields, such as `reasoning_effort` |
| `track_body.<track>` | the same, for one track |
| `agent` | which `[agents.*]` entry does the agent tasks; leave out to skip them |
| `skip` | tracks this target cannot take |
| `json_schema = false` | do not send a JSON schema to the server; it stays in the prompt |
| `tps` | expected speed, used only for the time estimate |

An `[agents.*]` entry is a command with `{prompt}`, `{model}` and `{helpers}` filled in. `config = "opencode"` writes opencode's settings and sends its model calls through a relay that counts tokens. `[judge]` names the judge's command and the pairs of targets to compare.

## Reading the result

A run ends as `pass`, `fail`, `ran_away` (hit its token cap or time limit), `false_done` (said done, and the tests fail), `honest_fail` (failed and said so) or `error` (the engine was down, which is never counted against a model). Read the failing answers before you trust a count: they are in `results/<target>/rows.jsonl`, and agent diffs are in `results/<target>/agent/`.

How it is built, and where it is weak: `DESIGN.md`.
