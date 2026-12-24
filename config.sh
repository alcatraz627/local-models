# Local-models V1 config — sourced by bin/* scripts.
# One place to change which model is the warm companion and how it behaves.

# The owner's settings (lib/settings.py, `lm settings`). The file's values are applied first, as
# environment variables, and only for variables nothing has set; so every default below that reads
# "${VAR:-default}" sees the owner's value, and a variable set by hand or a flag still wins.
# Empty means the file is the owner's alone (default ~/.config/lm/settings.toml); the settings
# contract test points it at a temporary file.
LM_SETTINGS_FILE="${LM_SETTINGS_FILE:-$HOME/.config/lm/settings.toml}"; export LM_SETTINGS_FILE
if [ -z "${LM_SETTINGS_LOADED:-}" ]; then
  LM_SETTINGS_LOADED=1; export LM_SETTINGS_LOADED
  if [ -f "$LM_SETTINGS_FILE" ]; then
    eval "$(PATH="/opt/homebrew/bin:$PATH" python3 "${BASH_SOURCE[0]%/*}/lib/settings.py" export)" || true
  fi
fi

# Model size tiers — `q -m <alias>` / `q --big` resolve these; any other -m
# value is passed through literally. All on-demand-loaded except the warm small.
#   small = the warm companion (snappy, default)   big = heavier MoE for reasoning
#   code  = coding/tool-use specialist             (chosen for fast MoE shapes, not
# dense — this 307GB/s machine is bandwidth-bound; see docs/03 + the model-tiers research)
WARM_MODEL="${WARM_MODEL:-gemma4-e4b-warm}"   # = small
BIG_MODEL="${BIG_MODEL:-gemma4:26b}"          # MoE (3.8B active): ~30-45 tok/s, best prose + long-ctx
CODE_MODEL="${CODE_MODEL:-qwen3.6:35b-a3b-mtp-q4_K_M}"   # MoE: strongest local tool-calling + coding
OPENCODE_SMALL_MODEL="${OPENCODE_SMALL_MODEL:-gemma4:e4b-it-qat}"   # small inside lm opencode and lm agent

# Nothing stays resident by default (owner, 2026-10-22: models "are not used on
# most days"). A bare `warm on` is a 2h lease, so a forgotten pin unloads itself;
# `warm on small forever` is the explicit opt-in to stay until `warm off`.
WARM_KEEP_ALIVE="${WARM_KEEP_ALIVE:-2h}"
# Seconds `warm on` waits for a model to finish loading before it gives up (exit 14).
# lm net passes a shorter one, because a device is waiting on the answer.
WARM_LOAD_TIMEOUT="${WARM_LOAD_TIMEOUT:-300}"

OLLAMA_HOST="${OLLAMA_HOST:-http://127.0.0.1:11434}"

# Toolkit version — reported by `lm status --json` (api_version covers the
# machine contract separately; bump that only on breaking changes).
read -r LM_VERSION < "${BASH_SOURCE[0]%config.sh}VERSION" 2>/dev/null || LM_VERSION=unknown   # written in VERSION only

# Default image-gen model for `imagine` (override per call with `imagine -m <name>`).
# Registry names: schnell (fast) · flux2 (balanced) · qwen (best text) · dev · or any HF repo.
IMAGINE_MODEL="${IMAGINE_MODEL:-flux2}"   # FLUX.2 klein: 10-20 s, and the only model that finished every eval task (docs/12-imagegen-eval.md). qwen needs ~44 GB free and timed out at 30 min on 2026-11-29

# Local vision model for `see` (read images/screenshots → text).
# minicpm-v (~5.5GB, ollama-native): OCR-strong default. On a 4-screenshot fidelity
# test against native-vision ground truth (claude-instances) it transcribed verbatim
# text/commands/counts that gemma4:26b MISSED ("reads the shape, not the words"), with
# no hallucinated controls. Trade-off: gemma4:26b (17GB) is the stronger general-scene
# reasoner — use `see -m gemma4:26b` for that. (qwen3-vl image path hangs in ollama #16264.)
VISION_MODEL="${VISION_MODEL:-minicpm-v4.6}"   # swapped 2026-09-11: 4.6 beats minicpm-v on UI structure (read ACTIVE 43/DONE 97 the old one missed), hallucinates nothing, at 1.6GB vs 5.5GB. Evidence: .claude/output/20260911-model-survey/case1a-minicpm46.md. Old minicpm-v kept installed as fallback.

# Ollama model for structure-heavy vision. Since 2026-09-12 `see --ui` uses this ONLY
# when UI_DEFAULT_MLX=0; by default --ui routes to the MLX Qwen3-VL model (below).
# `see diff` still uses this for its structure read. gemma4:26b was measured better at
# structure/state than minicpm-v on the 2026-07-08 dashboard test. `see -m` overrides.
UI_VISION_MODEL="${UI_VISION_MODEL:-$BIG_MODEL}"

# MLX-VLM vision model for `see --mlx` / `see -m mlx:<repo>` — a higher-accuracy UI
# path that runs OUTSIDE ollama via mlx-vlm (installed in .venv). Qwen3-VL-8B tied
# gemma4:26b perfectly on UI-structure fixtures at ~6GB vs 17GB (2026-09-11 survey,
# .claude/output/20260911-model-survey/). Ollama's Qwen3-VL path is broken on Apple
# Silicon (#16264), so MLX-VLM is the required runtime. Loads fresh each call (no
# keep_alive); NEVER run it while a big ollama model is resident — that combo OOM'd
# the machine once. scripts/mem-guard.py guards against it.
UI_VISION_MLX="${UI_VISION_MLX:-mlx-community/Qwen3-VL-8B-Instruct-4bit}"

# Route a plain `see --ui` (no explicit -m) through the MLX Qwen3-VL model by default,
# so the common UI-read path does NOT load the 17GB gemma4:26b tier (memory reclaim,
# owner 2026-09-12). `see diff` still uses UI_VISION_MODEL. Set UI_DEFAULT_MLX=0 to
# revert `see --ui` to the ollama UI_VISION_MODEL.
UI_DEFAULT_MLX="${UI_DEFAULT_MLX:-1}"

# Plain `see` reads (no --ui, no diff, no explicit -m) also go to the MLX Qwen3-VL
# model: it passed 101 of 112 vision checks against minicpm-v4.6's 74
# (docs/reviews/20261022-model-comparison.md; owner approved 2026-10-22). VISION_MODEL stays
# the fallback: `see` re-runs on it when a big ollama model is resident (the co-load
# OOM risk) or the MLX read fails. Set READ_DEFAULT_MLX=0 to read with VISION_MODEL.
READ_DEFAULT_MLX="${READ_DEFAULT_MLX:-1}"

# Sweep/grunt model for high-throughput batch work (lm fleet). granite4:tiny-h is
# ~1.5x faster than the warm companion (1B active), but chatty as a free agent — only
# trustworthy behind constrained decoding + the fleet Judge gate (2026-09-11 survey).
SWEEP_MODEL="${SWEEP_MODEL:-granite4:tiny-h}"

# Embedder for `lm rag` (local vector index; 274MB, 768-dim, on-demand load).
RAG_EMBED_MODEL="${RAG_EMBED_MODEL:-nomic-embed-text}"

# Gemini lane (`lm gemini`) — the abundant-context complement (wrapper-only, read-only).
# GEMINI_MODEL is the default model; `lm gemini -m <model>` overrides per call.
# GEMINI_MODELS is the pick-list `lm gemini` validates against and shows, so a typo
# errors early instead of burning a call. The latest models (owner, 2026-12-03): Gemini 4
# Hydrogen, the fast tier, is the default; Neon is the opt-in stronger seat for high-stakes
# digests. gemini-3.8-flash stays as the cheap fallback. gemini-4-argon is gone: Google
# stopped serving it to new users by 2026-12-03. Pro-class models (Carbon) stay excluded
# by owner choice.
GEMINI_MODEL="${GEMINI_MODEL:-gemini-4-hydrogen}"
GEMINI_MODELS="${GEMINI_MODELS:-gemini-4-hydrogen gemini-4-neon gemini-3.8-flash}"
# Every gemini call goes to Google's API through lib/gemini-direct.py (gemini-cli was retired
# on 2026-12-09). Empty means Google's own address; the tool-loop test points it at a stand-in.
LM_GEMINI_API="${LM_GEMINI_API:-}"

# GPT lane (`lm gpt`): OpenAI models through the Codex CLI, read-only. GPT is scarcer
# than Gemini and a different kind of model, so it is for second opinions and reviews.
# GPT_MODELS is the pick-list; `lm gpt models --discover` compares it with what this
# Codex login offers. Each listed model answered a probe call on 2026-12-06.
GPT_MODEL="${GPT_MODEL:-gpt-6.2-sol}"
GPT_MODELS="${GPT_MODELS:-gpt-6.2-sol gpt-6.3-astra gpt-6.1-terra gpt-6-luna}"

# lm net: other devices using this machine's models, and this one using theirs
# (lib/lmnet.py, which mirrors these defaults so it also runs with no bash).
# LM_NET_HOME holds this device's key, its server list and the devices it has
# approved; it sits outside the repo because it is per-machine and private.
LM_NET_HOME="${LM_NET_HOME:-$HOME/.config/lm/net}"
LM_NET_PORT="${LM_NET_PORT:-5119}"            # claimed in the gcc port ledger as lm-net; 5118 is claude-see
LM_NET_LOG="${LM_NET_LOG:-}"                  # empty means logs/net-history.jsonl in this repo
LM_NET_NAME="${LM_NET_NAME:-}"                # empty means this machine's host name
LM_NET_SEE="${LM_NET_SEE:-}"                  # empty means bin/see; the contract test points it at a stand-in
LM_NET_Q="${LM_NET_Q:-}"                      # empty means bin/q, which answers /v1/ask; likewise
LM_NET_GEMINI="${LM_NET_GEMINI:-}"            # empty means lib/gemini, for a managing device that asks a Gemini model
LM_NET_IMAGINE="${LM_NET_IMAGINE:-}"          # empty means imagine-kit/imagine, the kit that draws for other devices

# warm on with several models checks they fit together first (lib/warm_plan.py). Empty means
# measure free memory; a number in GB stands in for it, which the warm contract test uses.
WARM_FREE_GB="${WARM_FREE_GB:-}"

# lm propose (lib/propose.py): empty means bin/q and ~/.claude/scripts/propose.sh; the contract
# test points them at stand-ins so it never calls a model or files a real proposal.
LM_PROPOSE_Q="${LM_PROPOSE_Q:-}"
LM_PROPOSE_SH="${LM_PROPOSE_SH:-}"

# lm rc (lib/rc.py): the Claude Code and Codex remote servers. Empty means the real
# LaunchAgents folder, ~/.config/lm/rc for the per-start lease file, launchctl and pgrep
# themselves; the contract test points all four at stand-ins so it never touches launchd or
# sees a real server.
LM_RC_AGENTS="${LM_RC_AGENTS:-}"
LM_RC_HOME="${LM_RC_HOME:-}"
LM_RC_LAUNCHCTL="${LM_RC_LAUNCHCTL:-}"
LM_RC_PGREP="${LM_RC_PGREP:-}"
LM_RC_PMBIN="${LM_RC_PMBIN:-}"

# The hook gate in lm opencode (lib/hookbridge.py, share/opencode/lm-gate): empty means the
# owner's ~/.claude/settings.json; the contract test points it at a stand-in settings file.
LM_HOOK_SETTINGS="${LM_HOOK_SETTINGS:-}"
# Set to 1 by lm opencode for `run`, which has no screen: a hook that wants the owner refuses.
LM_GATE_HEADLESS="${LM_GATE_HEADLESS:-}"
# lm opencode --check CMD: the command run after each finished turn, its round cap and time
# limit, and the JSONL file the plugin records each round in (set per session by lm opencode).
LM_GATE_CHECK="${LM_GATE_CHECK:-}"
LM_GATE_ROUNDS="${LM_GATE_ROUNDS:-3}"
LM_GATE_CHECK_SECS="${LM_GATE_CHECK_SECS:-300}"
LM_GATE_LOG="${LM_GATE_LOG:-}"
# lm opencode --ipc: the claude-ipc name the session holds for its lifetime (set by lm opencode).
LM_GATE_IPC_ALIAS="${LM_GATE_IPC_ALIAS:-}"
# Where those leases live (one .pid and one .md per name); the contract test points it at a stand-in.
LM_IPC_HOME="${LM_IPC_HOME:-}"
# lm agent --ipc: the command that starts the claude-ipc MCP server; empty means the one beside claude-ipc.
LM_AGENT_IPC_MCP="${LM_AGENT_IPC_MCP:-}"
# lm opencode serve (lib/ocserve.py): where the leased server's state lives (empty means
# ~/.config/lm/oc-serve); lm net reads the same file to reach it.
LM_OC_SERVE_HOME="${LM_OC_SERVE_HOME:-}"
# Where lm browse searches and where lm settings looks up a model name that is not on this Mac
# (lib/browse.py and lib/modelinfo.py mirror these); the contract tests point them at stand-ins.
LM_BROWSE_OLLAMA="${LM_BROWSE_OLLAMA:-https://ollama.com}"
LM_BROWSE_HF="${LM_BROWSE_HF:-https://huggingface.co}"
LM_BROWSE_REGISTRY="${LM_BROWSE_REGISTRY:-https://registry.ollama.ai}"
# Your added lm browse sources, one a line (empty means ~/.config/lm/sources), and lm's record of
# each download (empty means ~/.config/lm/downloads).
LM_SOURCES_FILE="${LM_SOURCES_FILE:-}"
LM_DOWNLOAD_HOME="${LM_DOWNLOAD_HOME:-}"
# Tests: stand-ins for the process list, the hf command, the wait between tries, and ollama rm.
LM_DOWNLOAD_PS="${LM_DOWNLOAD_PS:-}"
LM_DOWNLOAD_HF="${LM_DOWNLOAD_HF:-}"
LM_DOWNLOAD_RETRY_SECS="${LM_DOWNLOAD_RETRY_SECS:-}"
# Where lm eval keeps its rounds (default: probe/steady/results). The driver is a stand-in for tests.
LM_EVAL_HOME="${LM_EVAL_HOME:-}"
LM_EVAL_DRIVER="${LM_EVAL_DRIVER:-}"
LM_CACHE_OLLAMA_RM="${LM_CACHE_OLLAMA_RM:-}"
# Where the loaded speech model listens (lib/hear_serve.py; empty means ~/.config/lm). Tests move it.
LM_HEAR_HOME="${LM_HEAR_HOME:-}"
# lm warm auto: the hear.auto settings (empty means off, from 09:00, until 19:00).
LM_HEAR_AUTO="${LM_HEAR_AUTO:-}"; LM_HEAR_FROM="${LM_HEAR_FROM:-}"; LM_HEAR_UNTIL="${LM_HEAR_UNTIL:-}"
# How long the speech model stays loaded once started, and the names every recording is read with
# (empty means the hear.keep_warm, hear.names and hear.languages settings).
LM_HEAR_KEEP_WARM="${LM_HEAR_KEEP_WARM:-}"; LM_HEAR_NAMES="${LM_HEAR_NAMES:-}"; LM_HEAR_LANGUAGES="${LM_HEAR_LANGUAGES:-}"
# Dictation makes the edits you would have typed: the hear.tidy setting (empty means on).
LM_HEAR_TIDY="${LM_HEAR_TIDY:-}"
# lm cache keep: the models.keep setting, what a bulk lm cache clear leaves alone.
LM_MODELS_KEEP="${LM_MODELS_KEEP:-}"
# lm hear desk: the Frontdesk command (empty means the one in ~/Code/Claude/frontdesk).
LM_DESK="${LM_DESK:-}"
# lm hear key: the hear.key, hear.after and hear.dock settings (empty means off, type, on), and stand-ins for the LaunchAgents folder,
# ~/.config/lm/dictate, launchctl and swiftc, so the contract test never installs anything.
LM_HEAR_KEY="${LM_HEAR_KEY:-}"; LM_HEAR_AFTER="${LM_HEAR_AFTER:-}"; LM_HEAR_DOCK="${LM_HEAR_DOCK:-}"
LM_DICTATE_AGENTS="${LM_DICTATE_AGENTS:-}"; LM_DICTATE_HOME="${LM_DICTATE_HOME:-}"
LM_DICTATE_LAUNCHCTL="${LM_DICTATE_LAUNCHCTL:-}"; LM_DICTATE_BUILD="${LM_DICTATE_BUILD:-}"; LM_DICTATE_APPS="${LM_DICTATE_APPS:-}"
# lm see page: seconds before it gives up on a page that stopped answering (empty means 45 a view, and 45 to start).
LM_SEE_PAGE_LIMIT_S="${LM_SEE_PAGE_LIMIT_S:-}"
# lm see: seconds before Apple's text reader is stopped and asked once more (empty means 20; 99 reads in 100 take under 1).
LM_SEE_OCR_LIMIT_S="${LM_SEE_OCR_LIMIT_S:-}"
# lm hear phone: where every dictation from a phone is kept (empty means outputs/hear/phone). Tests point it elsewhere.
LM_HEAR_PHONE_HOME="${LM_HEAR_PHONE_HOME:-}"
# Tests: non-empty puts a stand-in where the speech model would load.
LM_HEAR_FAKE="${LM_HEAR_FAKE:-}"

# lm guard (lib/guard.py, which mirrors these): every open model runs inside it. LM_GUARD=off turns
# it off for one call, and the log says so. LM_GUARD_HOME holds your own block and allow lists and
# the downloaded public list (empty means ~/.config/lm/guard); LM_GUARD_LOG is the log (empty means
# logs/guard-history.jsonl). The contract test points the last four at stand-ins.
LM_GUARD="${LM_GUARD:-on}"
LM_GUARD_HOME="${LM_GUARD_HOME:-}"
LM_GUARD_LOG="${LM_GUARD_LOG:-}"
LM_GUARD_FEED="${LM_GUARD_FEED:-}"
LM_GUARD_OPENCODE_DB="${LM_GUARD_OPENCODE_DB:-}"
# Set by the guard for the process inside it: the run's id, and where to reach the guard itself.
LM_GUARD_RUN="${LM_GUARD_RUN:-}"
LM_GUARD_URL="${LM_GUARD_URL:-}"

# Terminal look (lib/style.py, which mirrors these defaults). LM_ASCII=1 swaps every glyph for
# plain ASCII; LM_FORCE_COLOR=1 keeps colour when the stream is not a terminal (captures, tests).
LM_ASCII="${LM_ASCII:-}"
LM_FORCE_COLOR="${LM_FORCE_COLOR:-}"

# One variable per setting in lib/settings.toml (see `lm settings list`). Empty means "the tool's
# own default"; a value here, in the environment, or in the owner's settings file is what the
# tool starts from, and its flag wins for one call. Booleans read true/false, on/off, 1/0.
WARM_LEASE_DEFAULT="${WARM_LEASE_DEFAULT:-}"   # warm on NAME: the lease with no time given (empty: 60m)
LM_Q_MODEL="${LM_Q_MODEL:-}"; LM_Q_EFFORT="${LM_Q_EFFORT:-}"; LM_Q_THINK="${LM_Q_THINK:-}"
LM_Q_WEB="${LM_Q_WEB:-}"; LM_Q_DIY="${LM_Q_DIY:-}"; LM_Q_STATS="${LM_Q_STATS:-}"
LM_Q_MAX_CTX="${LM_Q_MAX_CTX:-}"; LM_Q_TIMEOUT="${LM_Q_TIMEOUT:-}"; LM_Q_RENDER="${LM_Q_RENDER:-}"
LM_SEE_MODEL="${LM_SEE_MODEL:-}"; LM_SEE_RENDER="${LM_SEE_RENDER:-}"
LM_REVIEW_MODEL="${LM_REVIEW_MODEL:-}"; LM_REVIEW_FULL="${LM_REVIEW_FULL:-}"; LM_REVIEW_RENDER="${LM_REVIEW_RENDER:-}"
LM_GEMINI_EFFORT="${LM_GEMINI_EFFORT:-}"; LM_GEMINI_TIMEOUT="${LM_GEMINI_TIMEOUT:-}"; LM_GEMINI_RENDER="${LM_GEMINI_RENDER:-}"
LM_GEMINI_QUIET="${LM_GEMINI_QUIET:-}"; LM_GEMINI_FALLTHROUGH="${LM_GEMINI_FALLTHROUGH:-}"
LM_GEMINI_FALLBACK_LOCAL="${LM_GEMINI_FALLBACK_LOCAL:-}"
LM_GPT_EFFORT="${LM_GPT_EFFORT:-}"; LM_GPT_TIMEOUT="${LM_GPT_TIMEOUT:-}"; LM_GPT_RENDER="${LM_GPT_RENDER:-}"
LM_AGENT_MODEL="${LM_AGENT_MODEL:-}"; LM_AGENT_CHILD_MODEL="${LM_AGENT_CHILD_MODEL:-}"; LM_AGENT_HELPERS="${LM_AGENT_HELPERS:-}"; LM_AGENT_TIMEOUT="${LM_AGENT_TIMEOUT:-}"
LM_AGENT_WEB="${LM_AGENT_WEB:-}"; LM_AGENT_SKILLS="${LM_AGENT_SKILLS:-}"; LM_AGENT_THINK="${LM_AGENT_THINK:-}"
LM_AGENT_ASK="${LM_AGENT_ASK:-}"; LM_AGENT_GCC="${LM_AGENT_GCC:-}"; LM_AGENT_RENDER="${LM_AGENT_RENDER:-}"
LM_OPENCODE_MODEL="${LM_OPENCODE_MODEL:-}"; LM_OPENCODE_GCC="${LM_OPENCODE_GCC:-}"
