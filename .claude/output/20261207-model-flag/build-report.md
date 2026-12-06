---
reader: coordinator, then the owner
---

# Build report: one model vocabulary for every lm tool

**verify.sh last line:** `62 checks passed, 0 failed` (run after the last code change; the usage contract line inside it reads `112 ok, 0 failed`).

Every lm tool that takes a model now reads it through one resolver, `lib/models.py`. Ten tools
are covered; lm net warm was left as it is (see "Left, and why").

Each covered tool now behaves the same way:

1. It takes a tier word, a short name (`neon`, `sol`, `flux2`), a full name, or a piece of a
   name that only one model has.
2. `-m` with no name lists the valid names and exits 0.
3. An unknown name is refused with exit 2 and the valid names.
4. A name that another tool runs is refused with the command that runs it.
5. `lm models --for TOOL` prints the same list, and zsh completion is built from it.

## What was built

| Piece | Where | What it is |
|---|---|---|
| The resolver | `lib/models.py` (new) | `resolve`, `list`, `help`, `tools` for every tool |
| The shared `-m` handler | `bin/_lib.sh` `model_arg` | what each bash tool calls for `-m` |
| The resolver runner | `bin/_lib.sh` `models_py` | runs `lib/models.py` |
| The list command | `bin/lm` | `lm models --for TOOL [--names] [--describe] [--json]` |

### The resolver

It is stdlib only and runs on the system Python 3.9 as well. Model names come from two places:

- `config.sh`, sourced through bash, so a value set in the environment still wins.
- The installed Ollama models, read from Ollama's manifest folder on disk. That needs no
  server call and no network.

When the manifest folder is missing, it asks `/api/tags` with a 0.5 s cap and caches the
answer for 60 s. When neither can be read, a local name is passed on as typed rather than
refused. Help text uses config names only, so help and the generated pages read the same on
every machine.

### The shared handler

`model_arg TOOL ARGC VALUE [CODE]` sets `MODEL_PICK` and `MODEL_KIND`. With no value, or `?`,
it lists and exits 0. On a refusal it prints the message, adds the error envelope in `--json`
mode, and exits 2.

### What stayed

- `resolve_tier` stays for internal tier lookups: `--big`, `--code`, `q again`, lm doctor.
- `model_from_list` stays for normalising a `GEMINI_MODEL` or `GPT_MODEL` env default.
- The resolver applies the same rule they do (exact name first, then the one name that
  contains it), now in one place.
- Plain `lm models` now ends with a pointer to `--for`, and `lm models -h` explains the names.

## Per tool: -m before and after

Both runs had the model server unreachable and launchctl stubbed, so nothing loaded. The
"after" column is what `probe/fixtures/lm-usage-contract.sh` now asserts.

| Tool | Bad name, before | Bad name, after | No name, before | No name, after |
|---|---|---|---|---|
| `q` | exit 10 later | exit 2, names | exit 2 | list, exit 0 |
| `review` | passed to q | exit 2, names | exit 2 | list, exit 0 |
| `lm fleet` | exit 11 later | exit 2, names | exit 1, silent | list, exit 0 |
| `warm on NAME` | exit 10 later | exit 11, names | none | `warm on '?'` lists |
| `see` | exit 10 later | exit 2, names | exit 2 | list, exit 0 |
| `lm imagine` | passed to mflux | exit 2, names | exit 2 | list, exit 0 |
| `lm gemini` | exit 2, no pointer | exit 2, pointer | exit 2 | list, exit 0 |
| `lm gpt` | exit 2, no pointer | exit 2, pointer | exit 2 | list, exit 0 |
| `lm research` | accepted | exit 2, names | exit 2 | list, exit 0 |
| `lm opencode` | own wording | shared wording | exit 2 | list, exit 0 |
| `lm agent` | own wording | shared wording | exit 2 | list, exit 0 |

### Examples of the new refusals

```
$ q -m sol "hi"
q: 'sol' is a GPT model (gpt-6.2-sol). q runs a local model. Use: lm gpt -m sol
  q -m takes: small* big code sweep minicpm-v4.6 gemma4:e4b-it-qat  (* = default)
  q -m with no name, or lm models --for q, lists each with its full name

$ see shot.png -m sweep
see: 'sweep' is a local model that does not read images (granite4:tiny-h). ... Use: q -m sweep
```

### Notes per tool

- **q, review, lm fleet.** `-m` goes through `model_arg`. The help line and new examples come
  from the resolver. review gained an EXAMPLES section.
- **warm.** The name resolves before the server is touched. Every refusal keeps exit 11
  `model_missing`, the code lm net reads, so lm net's code table is unchanged.
- **see.** It takes MLX models and local models that read images: the configured vision models,
  or a manifest with a projector layer. `-m sweep` now says that model reads no images.
- **lm imagine.** `klein` and `flux2-klein` resolve to `flux2`. `org/name` passes through as a
  Hugging Face repo.
- **lm gemini, lm gpt.** Both gained EXAMPLES. lm gpt keeps its own `gpt_bad_model` code.
- **lm research.** It resolves before staging and passes the full name on. `--dry-run` now
  prints `model: ...`. Its help line is generated.
- **lm opencode.** The old case block and the helpers `oc_no_gpt`, `oc_installed` and
  `oc_unknown_model` were replaced by `model_arg`. GPT names are still pointed at `lm gpt`.
- **lm agent.** `resolve_model` calls the resolver. `fake/` test models and `provider/model`
  are unchanged, and `openai/...` still exits 11 unavailable. `--child-model` lists too.

### Defaults, unchanged

| Tool | Default |
|---|---|
| q, fleet, warm | small (gemma4-e4b-warm) |
| review | code; small with `--findings` |
| see | MLX Qwen3-VL |
| lm imagine | flux2 |
| lm gemini, lm research | hydrogen |
| lm gpt | sol |
| lm opencode | code |
| lm agent | neon |

The per-tool small tier is kept. `small` is gemma4-e4b-warm for q, fleet, warm and see, and
gemma4:e4b-it-qat (OPENCODE_SMALL_MODEL) for opencode and agent.

## Help and examples

Each tool's `-m` help line comes from `models.py help TOOL`. It names the default with its full
name, lists the other short names, and ends with "-m alone lists them all".

New examples:

- `q -m big`, `q -m qwen`
- `review src/ -m big`
- `lm fleet summarize -m sweep`
- `warm on qwen 30m`, `warm on '?'`
- `see shot.png -m big`
- `lm imagine -m qwen`
- `lm gemini -m neon --file`, `lm gpt -m astra`, `lm research -m neon`
- `lm opencode -m`, `lm agent run -m`
- `lm models --for gemini`, `lm models --for q --names`

In the registry (`lib/verbs.toml`), the opencode and agent usage lines now say `-m NAME`
instead of a partial hand-kept list. The `bad_model` remedy is no longer Gemini-only. Everything
was regenerated with `scripts/gen-verbs.sh` (zsh, man, tldr, the CAPABILITIES block).
`docs/CAPABILITIES.md` gained two lines on `lm models --for` and `-m` with no name.

## Completion

All four completion files are generated by `lib/verbs.py gen_zsh`, so the generator changed,
not the files.

- Each file defines `_lm_models TOOL`, which calls `lm models --for TOOL --names --describe`.
  That takes about 60 ms and reads only disk.
- It is wired to `q -m/--model`, `see -m/--model`, `warm on`, `warm off`, and in `_lm` to the
  verbs gemini, gpt, research, fleet, imagine, review, opencode and agent (`-m`, `--model`,
  `--child-model`), plus `lm models --for`.
- `_lm` is now `#compdef lm review`, so plain `review -m` completes too.

**Check: 18 of 18 match.** A real zsh ran in a pseudo-terminal (`zsh/zpty`, `compinit`, TAB
pressed, `compadd` wrapped to record what it received). For each of 18 command lines, the words
offered equal `lm models --for TOOL --names`: q, q --model, lm q, see, lm see, gemini, gpt,
research, opencode, agent -m, agent --child-model, warm on, lm warm on, warm off, imagine,
review, lm review, fleet. The harness and its capture sit beside this report: `zcomp.zsh`,
`zcheck.py`, `zout.txt`. It is not a verify.sh step, because it takes about 5 s per line.

## Tests, red then green

`probe/fixtures/lm-usage-contract.sh` gained one block; there is no new test file.

**What it checks, for each of the 11 tools:**

1. `-m` with no name lists and exits 0.
2. A name another tool runs is refused with that tool's command.
3. An unknown name lists the valid ones.
4. A short name is accepted.

**How a short name is proven.** Where a stand-in can record what the tool sent, the test checks
the full name:

| Tool | Evidence |
|---|---|
| review | prints `model=qwen3.6:35b-a3b` |
| lm gemini | a stand-in gemini binary receives `-m gemini-4-neon` |
| lm opencode | a stand-in receives `run -m google/gemini-4-neon` and `run -m ollama/gemma4:26b` |
| lm imagine | `-m schn` reaches the schnell download check |
| lm research | `--dry-run -m neon` prints `model: gemini-4-neon` |
| lm gpt | the existing codex stand-in now also checks `-m gpt-6.2-astra` |

Elsewhere, the exit code of the step after the name check proves the name got through. A
stand-in Ollama manifest folder fixes what counts as installed: `zz-fixture`, and `zz-eyes`
with a projector layer for see.

**Also checked:** `lm models --for` names, its JSON default, an unknown tool, each tool's help
line, and that every image name the resolver lists has a case in `bin/imagine`.

**Results:**

| Run | Result | Kept as |
|---|---|---|
| contract before the tools were wired | 72 ok, 40 failed | `contract-red.txt` |
| contract after | 112 ok, 0 failed | `contract-green.txt` |
| `verbs-drift.py` | 740/740 | |
| `agent-contract.py` | 31/31 | |
| `research-contract.py` | 99 ok, 0 failed | |

## Found on the way

- **lm fleet -m with no value** exited 1 with no message. `model_arg` fixes it.
- **lm imagine on a model never downloaded** (schnell, qwen or dev) exited 1 silently. In
  `preflight_cache`, the `find` on the missing blobs folder failed under `set -eo pipefail`.
  Fixed with `|| true`; it now prints the download command and exits 12.
- **A name collision.** bin/lm already has a function `lm_models` (the `lm models` verb), so the
  shared helper is named `models_py`.
- **Python 3.9.** lm agent runs on the system Python in one contract test, which rejects a
  backslash inside an f-string expression. The usage text builds that string first.

## Left, and why

- **lm net warm** (POST /v1/warm from a phone) is not changed. It is an HTTP field with a fixed
  refusal contract (`bad_model`, `model_missing`) that net-contract.py pins. It already maps
  tier words, and its status reply lists the tiers a phone may wake. It calls `warm on NAME`,
  which now resolves through the same file, and warm keeps exit 11 for every refusal.
- **`-m ?` in zsh.** An unquoted `?` is a glob (it matches one-letter file names, else "no
  matches found"). Bare `-m` is the documented form; the help writes `warm on '?'` quoted.
- **review --findings --json with a bad -m** prints the refusal as text only, because review
  has no MODE variable. q itself gives the JSON envelope.
- **The completion check** is a kept harness, not a verify.sh step, for the time it takes.
