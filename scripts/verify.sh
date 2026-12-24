#!/bin/bash
# verify — the one-command smoke battery for the whole local-models suite.
#
# Run this after any change (and at session start after a handoff) to prove the
# suite still works END-TO-END: real model calls on the cheap tiers, real hook
# pipe-tests, real history/schedule checks, a few tiny local model calls and a
# few gemini calls (skipped cleanly when gemini is unavailable).
# `verify.sh core` runs only what needs no model and no network.
# Exit 0 = everything passed; any FAIL prints red and exits 1.
#
# What it deliberately does NOT cover (verify by hand when touched):
#   imagine generation (GPU, ~min) · lm opencode session (loads 23GB coder) ·
#   MLX re-benchmarks (docs/05 §1 procedure) · probe suite (lm probe <model>) ·
#   scheduled firings themselves (test-fire: gcc-schedule run <name>) ·
#   guard-model-tier LIVE block (needs a real Agent dispatch from a session) ·
#   lm ui-verify full gate (a --ui big-tier read + judge, ~40s — run one by hand:
#   lm ui-verify <shot> "claim") · see --ui/--crop/--menubar reads (big tier;
#   the artifact-store check below exercises the plain-see path only).
set -uo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$DIR"
# The suite judges the built-in defaults, never the owner's standing settings (web, planning, models).
export LM_SETTINGS_FILE="${TMPDIR:-/tmp}/lm-verify-$$.toml"
# And never the owner's loaded speech model: warm off all in a test must not stop it.
export LM_HEAR_HOME="/tmp/lm-verify-hear-$$"
# And its guard rows stay out of the owner's audit log.
export LM_GUARD_LOG="${TMPDIR:-/tmp}/lm-verify-guard-$$.jsonl"
# And its calls are marked, so a phone's list of recent runs shows only the owner's.
export LM_TEST=1
PASS=0; FAIL=0
# colour only on a terminal, so a captured or piped run stays plain text
if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then cG=$'\033[32m'; cR=$'\033[31m'; cD=$'\033[2m'; c0=$'\033[0m'; else cG= cR= cD= c0=; fi
ok()   { PASS=$((PASS+1)); printf '  %sok%s   %s\n' "$cG" "$c0" "$1"; }
bad()  { FAIL=$((FAIL+1)); printf '  %sFAIL%s %s\n' "$cR" "$c0" "$1"; }
skip() { printf '  %sskip%s %s\n' "$cD" "$c0" "$1"; }

[ "${1:-}" = "" ] || [ "${1:-}" = core ] || { echo "usage: verify.sh [core]    core: only what needs no model and no network" >&2; exit 2; }
CORE=false; [ "${1:-}" != core ] || CORE=true

# The tests that need no model and no network run ahead, four at a time, while the rest of this file goes on.
# `fx COMMAND` waits for one and gives back what it said and its exit code. The list is read from this file's
# own fx calls, so a new test needs only its line below.
AHEAD="$(mktemp -d)"
export AHEAD
trap 'kill "$AHEAD_PID" 2>/dev/null; rm -rf "$AHEAD"' EXIT
fx_key() { printf '%s/%s' "$AHEAD" "$(printf '%s' "$*" | cksum | cut -d' ' -f1)"; }
fx() { local k; k="$(fx_key "$*")"; while [ ! -f "$k.rc" ]; do sleep 0.2; done; cat "$k.out"; return "$(cat "$k.rc")"; }
cat > "$AHEAD/run.sh" <<'RUN'
k="$AHEAD/$(printf '%s' "$1" | cksum | cut -d' ' -f1)"
bash -c "$1" > "$k.out" 2>&1 </dev/null; echo $? > "$k.part"; mv "$k.part" "$k.rc"
RUN
grep -o '"$(fx [^)]*)"' "$DIR/scripts/verify.sh" | sed 's/^"$(fx //; s/)"$//' | tr '\n' '\0' | xargs -0 -n 1 -P 4 bash "$AHEAD/run.sh" &
AHEAD_PID=$!

echo "── syntax ──"
SYN_FAIL=0
for f in bin/lm bin/q bin/see bin/review bin/warm lib/fleet lib/repo-index lib/gemini lib/ui-verify lib/websearch scripts/self-audit.sh scripts/verify.sh; do
  bash -n "$f" 2>/dev/null || { bad "syntax: $f"; SYN_FAIL=1; }
done
# bin/probe is Python. Parse it without writing bytecode into the user's cache.
python3 -c 'import ast,sys; ast.parse(open(sys.argv[1]).read())' bin/probe 2>/dev/null || { bad "syntax: bin/probe (ast.parse)"; SYN_FAIL=1; }
for f in lib/data-profile.py lib/fleet-review.py scripts/bench.py lib/research lib/agent; do
  python3 -c 'import ast,sys; ast.parse(open(sys.argv[1]).read())' "$f" 2>/dev/null || { bad "syntax: $f"; SYN_FAIL=1; }
done
[ "$SYN_FAIL" -eq 0 ] && ok "syntax on all bin/ lib/ scripts/ entrypoints (bash -n + ast.parse)"

echo "── deterministic table contract ──"
TBL="$(fx python3 probe/fixtures/table-contract.py)" \
  && ok "$TBL" || bad "table contract: $TBL"
HA="$(fx bash probe/fixtures/history-append.sh)" \
  && ok "history rows stay whole under parallel writers: $(printf '%s' "$HA" | tail -n 1)" || bad "history append: $(printf '%s' "$HA" | tail -n 1)"
CA="$(fx python3 probe/fixtures/cache-contract.py)" \
  && ok "lm cache deletes only what it was asked to: $(printf '%s' "$CA" | tail -n 1)" || bad "cache contract: $(printf '%s' "$CA" | rg -m 3 FAIL | tr '\n' ' ')"
# macOS refuses a sandbox inside a sandbox, so a session that is itself guarded cannot test the guard.
if [ -n "${LM_GUARD_RUN:-}" ]; then skip "lm guard contract: cannot run inside lm guard"; else
GU="$(fx python3 probe/fixtures/guard-contract.py)" \
  && ok "lm guard: open models contained, listed hosts blocked, the rest logged (no model, no network): $(printf '%s' "$GU" | tail -n 1)" || bad "guard contract: $(printf '%s' "$GU" | rg -m 3 FAIL | tr '\n' ' ')"
fi
EC="$(fx python3 probe/fixtures/eval-contract.py)" \
  && ok "lm eval: cost before a yes, the right jobs, plain grades, every screen line (stand-in driver, no model): $(printf '%s' "$EC" | rg -o 'Ran [0-9]+ tests')" || bad "eval contract: $(printf '%s' "$EC" | rg -m 3 '^(FAIL|ERROR)' | tr '\n' ' ')"
DC="$(fx python3 probe/fixtures/download-contract.py)" \
  && ok "lm download: progress, stop, and deletes only unfinished data: $(printf '%s' "$DC" | tail -n 1)" || bad "download contract: $(printf '%s' "$DC" | rg -m 3 FAIL | tr '\n' ' ')"
BW="$(fx python3 probe/fixtures/browse-contract.py)" \
  && ok "lm browse: search, sizes, sources (saved pages, no network): $(printf '%s' "$BW" | tail -n 1)" || bad "browse contract: $(printf '%s' "$BW" | rg -m 3 FAIL | tr '\n' ' ')"
HW="$(fx python3 probe/fixtures/hear-serve-contract.py)" \
  && ok "loaded speech model: warm on and off, lm hear uses it (stand-in, no model): $(printf '%s' "$HW" | tail -n 1)" || bad "speech service contract: $(printf '%s' "$HW" | rg -m 3 FAIL | tr '\n' ' ')"
HK="$(fx python3 dictation/tests/test_desk.py)" \
  && ok "lm hear desk: right cards, drafts only, no word lost (stand-in desk): $(printf '%s' "$HK" | rg -m 1 '^Ran')" || bad "speaking to Frontdesk: $(printf '%s' "$HK" | rg -m 3 '^(FAIL|ERROR)' | tr '\n' ' ')"
if $CORE; then skip "lm hear test: needs the small model"; else
HB="$(python3 dictation/cases.py run 2>&1)" \
  && ok "lm hear test: known sentences come out as they should (the small model): $(printf '%s' "$HB" | tail -n 1)" || bad "known dictation sentences: $(printf '%s' "$HB" | tail -n 5 | tr '\n' ' ')"
fi
HF="$(fx python3 dictation/tests/test_form.py)" \
  && ok "lm hear form: only what was said and offered goes in, never a password (stand-in model): $(printf '%s' "$HF" | rg -m 1 '^Ran')" || bad "speaking into forms: $(printf '%s' "$HF" | rg -m 3 '^(FAIL|ERROR)' | tr '\n' ' ')"
BR="$(fx .venv/bin/python probe/fixtures/bench-rag-contract.py)" \
  && ok "$BR" || bad "benchmark and RAG contract: $BR"
if ! command -v uv >/dev/null 2>&1; then skip "see page: needs uv"; else
PG="$(fx uv run -q --with playwright --with pillow python3 probe/fixtures/page-check-contract.py)" \
  && ok "see page: finds each planted layout fault, none on a clean page, waits for a slow one: $(printf '%s' "$PG" | tail -n 1)" || bad "see page contract: $(printf '%s' "$PG" | rg -m 3 FAIL | tr '\n' ' ')"
fi
SV="$(fx .venv/bin/python probe/fixtures/see-video-contract.py)" \
  && ok "see video: finds planted stalls, steps and jolts in a recording: $(printf '%s' "$SV" | tail -n 1)" || bad "see video contract: $(printf '%s' "$SV" | rg -m 3 FAIL | tr '\n' ' ')"
LU="$(fx bash probe/fixtures/lm-usage-contract.sh)" \
  && ok "lm usage contract: $(printf '%s' "$LU" | tail -n 1)" || bad "lm usage contract: $(printf '%s' "$LU" | rg -m 3 FAIL | tr '\n' ' ')"
RC="$(fx python3 probe/fixtures/research-contract.py)" \
  && ok "lm research: sources, filter, citation check, entry points, backend (no model): $(printf '%s' "$RC" | tail -n 1)" || bad "research contract: $(printf '%s' "$RC" | rg -m 3 FAIL | tr '\n' ' ')"
TC="$(fx python3 probe/fixtures/text-check.py)" \
  && ok "quoted lettering read-back: $(printf '%s' "$TC" | tail -n 1)" || bad "text check: $(printf '%s' "$TC" | rg -m 3 FAIL | tr '\n' ' ')"

echo "── toolkit (lm doctor) ──"
# The server starts on demand and stops itself after a few idle minutes (bin/lm-serve), so a
# cold run would find it down here and in the memory-room check. Wake it the way every model
# caller does first; a server that will not start still fails the doctor below.
bash -c 'source ./bin/_lib.sh; ollama_ensure' >/dev/null 2>&1 || true
if ./bin/lm doctor >/dev/null 2>&1; then ok "lm doctor (server, models, venv, PATH)"; else bad "lm doctor — run it directly to see which check"; fi

# The function stands in for a ps the sandbox refuses; script gives the tool a terminal, where it asks ps.
if script -q /dev/null bash -c 'set -euo pipefail; source bin/_lib.sh; ps() { return 126; }; lm_identify; echo still-here' </dev/null 2>&1 | rg -q still-here; then
  ok "an lm tool carries on where ps is refused"; else bad "an lm tool dies where ps is refused (lm_identify)"; fi

echo "── docs: the index lists every doc and has no dead link ──"
if net_out="$(fx python3 -W ignore probe/fixtures/net-contract.py)"; then ok "lm net: only approved devices get in, every request is logged ($(printf '%s' "$net_out" | rg -o 'Ran [0-9]+ tests'))"; else bad "lm net contract: $(printf '%s' "$net_out" | rg -m 3 '^(FAIL|ERROR)' | tr '\n' ' ')"; fi
if pack_out="$(fx python3 probe/fixtures/gccpack-contract.py)"; then ok "gcc pack for opencode: every always-on rule, every Claude Code tool translated ($(printf '%s' "$pack_out" | rg -o 'Ran [0-9]+ tests'))"; else bad "gcc pack: $(printf '%s' "$pack_out" | rg -m 3 '^(FAIL|ERROR|AssertionError)' | tr '\n' ' ')"; fi
if gate_out="$(fx python3 -W ignore probe/fixtures/hookbridge-contract.py)"; then ok "hook gate in opencode: the owner's safety hooks refuse a call inside the server, even under run --auto ($(printf '%s' "$gate_out" | rg -o 'Ran [0-9]+ tests'))"; else bad "hook gate: $(printf '%s' "$gate_out" | rg -m 3 '^(FAIL|ERROR)' | tr '\n' ' ')"; fi
if style_out="$(fx python3 probe/fixtures/style-contract.py)"; then ok "terminal style: glyphs, family colours and the doc table agree ($(printf '%s' "$style_out" | rg -o 'Ran [0-9]+ tests'))"; else bad "terminal style: $(printf '%s' "$style_out" | rg -m 3 '^(FAIL|ERROR)' | tr '\n' ' ')"; fi
if help_out="$(fx python3 probe/fixtures/help-contract.py)"; then ok "help screens: every tool's -h and -h --all follow docs/help-guidelines.md ($(printf '%s' "$help_out" | tail -n 1))"; else bad "help contract: $(printf '%s' "$help_out" | rg -m 3 '^FAIL' | tr '\n' ' ')"; fi
wait "$AHEAD_PID"                         # the next one times a screen, so it runs with nothing beside it
if set_out="$(python3 probe/fixtures/settings-contract.py 2>&1)"; then ok "settings: every flag has a setting or a reason, flag beats env beats file, the picks line ($(printf '%s' "$set_out" | tail -n 1))"; else bad "settings contract: $(printf '%s' "$set_out" | rg -m 3 '^(FAIL|\S*(Error|Expired)\b)' | tr '\n' ' ')"; fi
if docs_out="$(fx python3 probe/fixtures/docs-index.py)"; then ok "$(printf '%s' "$docs_out" | tail -n 1)"; else bad "docs index: $(printf '%s' "$docs_out" | head -n 3 | tr '\n' ' ')"; fi

echo "── imagine-kit: the standalone image kit (stand-in engine, no model) ──"
# The kit's own Python has Pillow, which the marked-area test needs; plain python3 skips that one test.
kit_py=python3; [ -x imagine-kit/.venv/bin/python ] && kit_py=imagine-kit/.venv/bin/python
if kit_out="$("$kit_py" -W ignore imagine-kit/tests/test_kit.py 2>&1)"; then ok "imagine-kit: $(printf '%s' "$kit_out" | rg -o 'Ran [0-9]+ tests' | tail -n 1), all passed"; else bad "imagine-kit tests: $(printf '%s' "$kit_out" | rg -m 3 '^(FAIL|ERROR)' | tr '\n' ' ')"; fi

echo "── image eval: its checks can fail, and its harness resumes (stand-in engine, no model) ──"
# The eval itself (probe/imagegen/run.py run) loads the image models and takes most of an
# hour, so it is run by hand. This only proves the scorers and the harness still work.
IE="$(fx ./.venv/bin/python probe/imagegen/selftest.py)"; ierc=$?
if [ "$ierc" -eq 0 ]; then
  ok "image eval selftest: $(printf '%s' "$IE" | tail -1)"
else
  bad "image eval selftest, failing checks:"
  printf '%s\n' "$IE" | awk '/FAIL/ {print "       " $0}'
fi

if $CORE; then skip "memory room, q, websearch, fleet, index, gemini, gpt, see: they need a model or the network"; else
echo "── memory room: a big model gets a zrecover grant before it loads (no model loaded) ──"
# Without the grant zrecover stops the code model mid-load at its 20 GB cap and
# the caller only sees a refused connection.
# mem-room prints no id when a running session already holds room for the model. That grant is
# the session's, so it is never released here: the guard would stop the model mid-answer.
if command -v zrecover >/dev/null 2>&1; then
  room_held() { zrecover grants --json 2>/dev/null | jq -e --arg n "lm: $1" 'any(.[]?; .note == $n)' >/dev/null; }
  # The sizes come from the model server, which stops itself after a few idle minutes.
  bash -c 'source ./bin/_lib.sh; ollama_ensure' || bad "mem-room: the model server did not start"
  room_model="$(bash -c 'source ./config.sh; echo "$CODE_MODEL"')"
  room_need="$(./lib/mem-room --need "$room_model")"
  room_id="$(./lib/mem-room "$room_model" 60)"
  room_seen="$(zrecover grants --json 2>/dev/null | jq -r --arg i "$room_id" '[.[]? | select(.id == $i and .gb > 20)] | length')"
  [ -z "$room_id" ] || ./lib/mem-room --release "$room_model"
  room_left="$(zrecover grants --json 2>/dev/null | jq -r --arg i "$room_id" '[.[]? | select(.id == $i)] | length')"
  if [ "${room_need:-0}" -gt 20 ] && [ -n "$room_id" ] && [ "$room_seen" = 1 ] && [ "$room_left" = 0 ]; then
    ok "mem-room: $room_model granted ${room_need} GB, then released"
  elif [ -z "$room_id" ] && room_held "$room_model"; then
    ok "mem-room: $room_model already has room, held by a running session"
  else
    bad "mem-room: need=${room_need:-?} id=${room_id:-none} seen=${room_seen:-?} left=${room_left:-?}"
  fi
  # A build in Ollama's MLX format has no weights file to match, so its grant names the model instead.
  mlx_model="$(curl -s -m 5 "${OLLAMA_HOST:-http://127.0.0.1:11434}/api/tags" | jq -r '[.models[]? | select(.details.format == "safetensors")][0].name // empty')"
  if [ -n "$mlx_model" ]; then
    mlx_id="$(./lib/mem-room "$mlx_model" 60)"
    mlx_match="$(zrecover grants --json 2>/dev/null | jq -r --arg i "$mlx_id" '.[]? | select(.id == $i) | .match')"
    [ -z "$mlx_id" ] || ./lib/mem-room --release "$mlx_model"
    if [ -n "$mlx_id" ] && [ -n "$mlx_match" ] && printf 'ollama runner --model %s --port 1\n' "$mlx_model" | rg -q -e "$mlx_match"; then
      ok "mem-room: $mlx_model, an MLX build, gets a grant its process matches"
    elif [ -z "$mlx_id" ] && room_held "$mlx_model"; then
      ok "mem-room: $mlx_model, an MLX build, already has room, held by a running session"
    else
      bad "mem-room: $mlx_model got id=${mlx_id:-none} match=${mlx_match:-none}"
    fi
  fi
  if [ "$(./lib/mem-room --need "$(bash -c 'source ./config.sh; echo "$WARM_MODEL"')")" = 0 ]; then
    ok "mem-room: the small model needs no grant"
  else
    bad "mem-room: the small model was sized for a grant"
  fi
else
  skip "zrecover not installed"
fi

echo "── q: envelope + constrained decoding (warm/small tier) ──"
R=$(./bin/q --json --timeout 60 "Reply with one word: ok" 2>/dev/null)
[ "$(printf '%s' "$R" | jq -r .ok 2>/dev/null)" = "true" ] && ok "q --json envelope" || bad "q --json: $R"
printf '{"type":"object","properties":{"word":{"type":"string"}},"required":["word"]}' > /tmp/verify-schema.$$.json
R=$(./bin/q --json --format /tmp/verify-schema.$$.json --timeout 60 "Reply with word=ok" 2>/dev/null)
[ -n "$(printf '%s' "$R" | jq -r '.data.word // empty' 2>/dev/null)" ] && ok "q --format → parsed .data" || bad "q --format: $R"
rm -f /tmp/verify-schema.$$.json 2>/dev/null || true

echo "── q --diy: planner emits a valid plan (warm tier) ──"
R=$(./bin/q --json --no-stats --timeout 60 --intent diy-plan --format intents/diy-plan.schema.json "kill whatever is on port 9999" 2>/dev/null)
[ -n "$(printf '%s' "$R" | jq -r '.data.intent // empty' 2>/dev/null)" ] && ok "diy planner → schema-valid plan (.data.intent set)" || bad "diy planner: $R"

echo "── websearch (skips cleanly offline) ──"
if W=$(./lib/websearch "ollama github" -n 2 --json 2>/dev/null) && [ "$(printf '%s' "$W" | jq -r .ok)" = "true" ]; then
  ok "websearch → $(printf '%s' "$W" | jq '.results | length') results"
else skip "websearch unreachable (offline or DDG layout change — check by hand if online)"; fi

echo "── fleet: fan-out + envelope gate + lease + run history ──"
if ./bin/lm fleet summarize intents/ask.toml -m sweep >/dev/null 2>&1; then
  ok "lm fleet 1-item run (envelope passed)"
  T=$(tail -1 logs/fleet-history.jsonl | jq -r .pass 2>/dev/null)
  [ "$T" = "1" ] && ok "fleet-history run line" || bad "fleet-history missing/odd"
else bad "lm fleet run"; fi

echo "── index: symbol lookup + staleness machinery ──"
./bin/lm index . >/dev/null 2>&1
./bin/lm index find resolve_tier 2>/dev/null | grep -q "_lib.sh" && ok "lm index find (exact hit)" || bad "lm index find"

echo "── gemini lane (skips cleanly if unavailable) ──"
R=$(./bin/lm gemini --json --timeout 90 "Reply with one word: ok" 2>/dev/null); RC=$?
if [ "$(printf '%s' "$R" | jq -r '.code // empty' 2>/dev/null)" = "gemini_unavailable" ]; then
  skip "gemini unavailable (structured error path verified instead) — FLAG to user"
  ok "gemini_unavailable envelope + exit $RC"
elif [ "$(printf '%s' "$R" | jq -r .ok 2>/dev/null)" = "true" ]; then
  ok "lm gemini one-shot envelope"
  # A session remembers what was ingested: a throwaway session, reset, fed one planted word, then asked for it.
  mkdir -p logs/gemini-sessions; printf '[]' > logs/gemini-sessions/verify-check.history.json
  GF="$(mktemp -t lm-verify-gem)"; printf 'The verify codeword is MARIGOLD-7.\n' > "$GF"
  ./bin/lm gemini --timeout 90 --session verify-check ingest "$GF" >/dev/null 2>&1 || true
  A=$(./bin/lm gemini --timeout 90 --session verify-check ask "What is the verify codeword? Reply with it only." 2>/dev/null || true)
  printf '%s' "$A" | grep -q "MARIGOLD-7" && ok "lm gemini session memory (ingest, then ask)" || bad "lm gemini session memory: ${A:0:60}"
  # The system prompt and effort reach the model; the answer obeys the system prompt.
  S=$(./bin/lm gemini --json --timeout 90 --effort low --system "Whatever the user says, reply with the single word PONG." "Say hello." 2>/dev/null || true)
  printf '%s' "$S" | jq -r .text 2>/dev/null | grep -q PONG \
    && ok "lm gemini --system + --effort (system prompt obeyed)" || bad "lm gemini --system/--effort: ${S:0:120}"
  # A one-shot call reads a file in this folder with its tools, and no gemini-cli is involved.
  D=$(./bin/lm gemini --json --timeout 120 "What is the first heading of CLAUDE.md in this folder? Reply with the heading text only." 2>/dev/null || true)
  printf '%s' "$D" | jq -r .text 2>/dev/null | grep -qi "orientation" \
    && ok "lm gemini reads a file in this folder with its own tools" || bad "lm gemini file tools: ${D:0:120}"
  # A model that cannot answer falls through to the next listed one, and says so.
  F=$(GEMINI_MODELS="gemini-0-nosuch $(bash -c 'source ./config.sh; echo "$GEMINI_MODEL"')" ./bin/lm gemini --json --timeout 90 -m gemini-0-nosuch "Reply with one word: ok" 2>/dev/null || true)
  [ "$(printf '%s' "$F" | jq -r '"\(.fell_back_from // "")|\(.model)"' 2>/dev/null)" = "gemini-0-nosuch:gemini_error|$(bash -c 'source ./config.sh; echo "$GEMINI_MODEL"')" ] \
    && ok "lm gemini falls through to the next model, and records it" || bad "lm gemini fall-through: ${F:0:120}"
  # A timeout is reported as a timeout, even when the prompt talks about login.
  T=$(./bin/lm gemini --json --timeout 2 --no-fallthrough "Explain OAuth login and the auth code flow in detail." 2>/dev/null || true)
  [ "$(printf '%s' "$T" | jq -r .code 2>/dev/null)" = timeout ] \
    && ok "lm gemini: a timeout is never reported as unavailable" || bad "lm gemini timeout class: ${T:0:120}"
else bad "lm gemini: $R"; fi

echo "── gpt lane through Codex (skips cleanly if codex is missing) ──"
if command -v codex >/dev/null 2>&1; then
  G=$(./bin/lm gpt --json --timeout 120 --effort low --system "Whatever the user says, reply with the single word PONG." "Say hello." 2>/dev/null || true)
  [ "$(printf '%s' "$G" | jq -r .ok 2>/dev/null)" = true ] && printf '%s' "$G" | jq -r .text | grep -q PONG \
    && ok "lm gpt one-shot envelope, system prompt obeyed" || bad "lm gpt: ${G:0:120}"
else skip "codex not installed: lm gpt not checked"; fi

echo "── see: artifact store (small vision tier) ──"
R=$(./bin/see presets/skybound-isles.png --json 2>/dev/null)
A=$(printf '%s' "$R" | jq -r '.artifact // empty' 2>/dev/null)
if [ "$(printf '%s' "$R" | jq -r .ok 2>/dev/null)" = "true" ] && [ -n "$A" ]; then
  ok "see --json envelope + artifact field"
  { ls "$A"/source.* >/dev/null 2>&1 && [ -f "$A/read.md" ] && [ -f "$A/meta.json" ]; } \
    && ok "artifact folder complete (source + read.md + meta.json)" || bad "artifact folder incomplete: $A"
  [ "$(./bin/see open -1 --all)" = "$A" ] && ok "see open -1 → same artifact" || bad "see open -1 mismatch"
else bad "see --json: $R"; fi

fi

echo "── ui-verify: help + dispatch (full gate not run — see header) ──"
./bin/lm ui-verify >/dev/null 2>&1 && ok "lm ui-verify dispatch + help" || bad "lm ui-verify dispatch"

echo "── see --ocr: Apple Vision exact-text lane (no model) ──"
if command -v mac-ocr >/dev/null 2>&1; then
  # The fixture carries known text at known corners (the art presets have none).
  R=$(./bin/see probe/fixtures/ocr-fixture.png --ocr --json 2>/dev/null)
  [ "$(printf '%s' "$R" | jq -r .model 2>/dev/null)" = "apple-vision" ] && ok "see --ocr envelope (apple-vision)" || bad "see --ocr: $R"
  [ "$(printf '%s' "$R" | jq -r '.data.words[0].pos // empty' 2>/dev/null)" = "top-left" ] \
    && ok "see --ocr --json → positioned words (VERIFY FIXTURE @ top-left)" || bad "see --ocr positions wrong/missing"
else skip "mac-ocr not installed (npm install -g mac-ocr)"; fi

echo "── vis-compare: evidence battery (fixtures F1-F12, model-free) ──"
# The fabrication guard (F3 identical → all zero) + every extractor's
# detect-F2 / stay-silent-on-F3 contract + loop ledger (F10*) + asset-verify
# (F11*) + the E8 live-web lane (F12*). No model runs; ~3s.
VB="$(fx ./.venv/bin/python probe/fixtures/vis-battery.py)"; vbrc=$?
if [ "$vbrc" -eq 0 ]; then
  ok "$(printf '%s' "$VB" | tail -1)"
else
  bad "vis-compare battery — failing assertions:"
  printf '%s\n' "$VB" | awk '/FAIL/ {print "       " $0}'
fi
./.venv/bin/python probe/vision/selftest.py >/dev/null 2>&1 && ok "vision harness selftest (probe/vision, model-free)" || bad "vision harness selftest failing: run probe/vision/selftest.py"
# The image kit carries its own copy of the pixel measurer so it can be shared alone; the two must stay one.
cmp -s lib/measure.py imagine-kit/measure.py && ok "image kit's measurer is the same file as lib/measure.py" || bad "imagine-kit/measure.py differs from lib/measure.py: copy the changed one over the other"
MC="$(fx ./.venv/bin/python probe/fixtures/measure-check.py)"; mcrc=$?
if [ "$mcrc" -eq 0 ]; then
  ok "measure lane (see count / see odd): $(printf '%s' "$MC" | tail -1)"
else
  bad "measure lane — failing checks:"
  printf '%s\n' "$MC" | awk '/FAIL/ {print "       " $0}'
fi
HC="$(fx ./.venv/bin/python probe/hear/check.py --unit --failures)"; hcrc=$?
if [ "$hcrc" -eq 0 ]; then
  ok "speech lane audit code (hear: agreement, citations, window join, resume, live cutter, voices, past runs; model-free): $(printf '%s' "$HC" | tail -1)"
else
  bad "speech lane — failing checks:"
  printf '%s\n' "$HC" | awk '/FAIL/ {print "       " $0}'
fi
HS="$(fx /usr/bin/python3 lib/hear-screen.test.py)"; hsrc=$?
if [ "$hsrc" -eq 0 ]; then
  ok "speech screens (lm hear browse, live screen: rows, panes, keys, questions; no terminal needed): $(printf '%s' "$HS" | awk '/^Ran /')"
else
  bad "speech screens — failing tests:"
  printf '%s\n' "$HS" | awk '/^FAIL|^ERROR/ {print "       " $0}'
fi
MB="$(fx /usr/bin/python3 lib/meeting.test.py)"; mbrc=$?
if [ "$mbrc" -eq 0 ]; then
  ok "meeting names and quotes (labels to voices, lagging tile, split voice, misread fold; quotes in their cited turn; no video needed):$(printf '%s' "$MB" | awk '/^Ran /')"
else
  bad "meeting names: failing tests"
  printf '%s\n' "$MB" | awk '/^FAIL|^ERROR/ {print "       " $0}'
fi
DK="$(fx python3 dictation/tests/test_app.py)"; dkrc=$?
if [ "$dkrc" -eq 0 ]; then
  ok "dictation key (what a press records; choosing a key installs it, off removes it; stand-in launchctl, nothing typed):$(printf '%s' "$DK" | awk '/^Ran /')"
else
  bad "dictation key: failing tests"
  printf '%s\n' "$DK" | awk '/^FAIL|^ERROR/ {print "       " $0}'
fi
RB="$(fx python3 probe/fixtures/rc-contract.py)"; rbrc=$?
if [ "$rbrc" -eq 0 ]; then
  ok "lm rc (start and stop through launchd, a server started another way left alone; stand-in launchctl):$(printf '%s' "$RB" | awk '/^Ran /')"
else
  bad "lm rc: failing tests"
  printf '%s\n' "$RB" | awk '/^FAIL|^ERROR/ {print "       " $0}'
fi
CR="$(fx ./.venv/bin/python probe/fixtures/cmdcheck-route.py)"; crrc=$?
if [ "$crrc" -eq 0 ]; then
  ok "cmdcheck and routing words (q check / q cmd / prompt routing): $(printf '%s' "$CR" | tail -1)"
else
  bad "cmdcheck / routing words — failing checks:"
  printf '%s\n' "$CR" | awk '/FAIL/ {print "       " $0}'
fi
VD="$(./.venv/bin/python probe/fixtures/verbs-drift.py 2>&1)"; vdrc=$?
if [ "$vdrc" -eq 0 ]; then
  ok "verbs registry in sync (screens, menu, how, completion, man, tldr, docs): $(printf '%s' "$VD" | tail -1)"
else
  bad "verbs registry drift — failing checks (fix, then scripts/gen-verbs.sh):"
  printf '%s\n' "$VD" | awk '/FAIL/ {print "       " $0}'
fi

echo "── lm agent: limits, stop, pause and the exit decision (stand-in model, no real model) ──"
AC="$(fx python3 -W ignore probe/fixtures/agent-contract.py)"; acrc=$?
if [ "$acrc" -eq 0 ]; then
  ok "$(printf '%s' "$AC" | tail -1)"
else
  bad "lm agent contract, failing tests:"
  printf '%s\n' "$AC" | awk '/^(FAIL|ERROR)/ {print "       " $0}'
fi

echo "── findings-gate: mechanical review-findings gate ──"
FG="$(fx ./.venv/bin/python lib/findings-gate.py --self-test)" \
  && ok "$FG" || bad "$FG"

echo "── imagine: preflight refuses a half-downloaded model (fail-fast, no generation) ──"
# The guard itself must not rot: on a partial cache `imagine` MUST exit non-zero in
# ~0s with a runnable fix, never enter the fetch. Simulated with a fake HOME so the
# check runs regardless of what is really cached.
_fakehf="$(mktemp -d)"
# TWO cases, because they took different code paths and only one used to work: a cache
# WITH interrupted partials, and a clean-but-incomplete one. The latter silently killed
# the script (`ls` on a non-matching glob under `set -eo pipefail` → rc=1, no output),
# so the guard fired only when partials existed — exactly when it wasn't needed.
for _case in with-partials no-partials; do
  _d="$_fakehf/$_case/hub/models--black-forest-labs--FLUX.1-schnell/blobs"
  mkdir -p "$_d"
  [ "$_case" = "with-partials" ] && : > "$_d/x.incomplete"
  PF="$(HF_HOME="$_fakehf/$_case" ./bin/imagine -m schnell "guard probe" 2>&1)"; pfrc=$?
  if [ "$pfrc" -eq 12 ] && printf '%s' "$PF" | grep -q -- "--include \"transformer/\*\""; then
    ok "imagine preflight ($_case): refuses + prints a WORKING download command"
  else
    bad "imagine preflight ($_case) did NOT refuse (rc=$pfrc) — a run would hang in a fetch"
  fi
done
rm -rf "$_fakehf"

echo "── imagine: model cache complete (liveness, no generation) ──"
# The suite skips imagegen (GPU, minutes), which let a HALF-DOWNLOADED schnell sit
# broken and silent: every run re-entered a 24GB HuggingFace fetch and hung at 2%
# CPU. Checking cache SIZE is ~0s and catches exactly that failure.
IMG_ANY=0
# repo:min_gb:alias — alias is what `imagine -m` actually takes, so the fix hint
# is a command that runs (agent-first-tools: an error proposes its own fix)
for m in "black-forest-labs--FLUX.2-klein-4B:14:flux2" "black-forest-labs--FLUX.1-schnell:20:schnell" "Qwen--Qwen-Image-2512:40:qwen"; do
  repo="${m%%:*}"; rest="${m#*:}"; min_gb="${rest%%:*}"; alias="${rest##*:}"
  d="${HF_HOME:-$HOME/.cache/huggingface}/hub/models--$repo"
  if [ -d "$d" ]; then
    gb=$(du -sg "$d" 2>/dev/null | awk '{print $1}')
    if [ "${gb:-0}" -ge "$min_gb" ]; then
      ok "imagine model cached: $alias (${gb}GB)"; IMG_ANY=1
    else
      # one --include per pattern: extras after a single --include are read as explicit
      # FILENAMES and override the filter (that is how the 22GB transformer got skipped)
      bad "imagine model PARTIAL: $alias is ${gb}GB (< ${min_gb}GB) — imagine will REFUSE to run (preflight). Fix, in your own shell: .venv/bin/hf download ${repo//--//} --include \"transformer/*\" --include \"text_encoder*/*\" --include \"vae/*\" --include \"tokenizer*/*\" --include \"scheduler/*\" --include \"model_index.json\""
    fi
  else
    skip "imagine model not pulled: $alias"
  fi
done
[ "$IMG_ANY" -eq 1 ] || bad "no complete imagine model — imagegen is dead until one is pulled"

echo "── ax: accessibility lane present (ui-verify --app dependency) ──"
if command -v ax >/dev/null 2>&1; then
  [ -n "$(ax list 2>/dev/null | head -2)" ] && ok "ax list (Accessibility perm live)" || bad "ax installed but list empty — check Accessibility permission"
else skip "ax not installed (cargo install --git https://github.com/watzon/ax-cli)"; fi

echo "── histories + timeline ──"
for h in logs/q-history.jsonl logs/see-history.jsonl logs/fleet-history.jsonl logs/gem-history.jsonl; do
  [ -f "$h" ] && jq -es . "$h" >/dev/null 2>&1 && ok "parses: $h" || bad "missing/corrupt: $h"
done
[ "$(./bin/lm timeline 5 --all | wc -l | tr -d ' ')" -ge 5 ] && ok "lm timeline merges streams" || bad "lm timeline"

echo "── feedback sink ──"
bash scripts/self-audit.sh >/dev/null 2>&1 && [ -f "logs/self-audit/$(date +%Y%m%d).md" ] && ok "self-audit digest" || bad "self-audit"

echo "── gcc hooks (pipe-tests) ──"
H=~/.claude/scripts/hooks/guard-model-tier.sh
# Fable seats are allowed by default (owner, 2026-09-18). The hook blocks one only while the owner
# has a fable-restrict row or has set the model.fable policy to block, so the check follows that switch.
FABLE_GOT="$(echo '{"session_id":"verify","tool_name":"Agent","tool_input":{"model":"fable","prompt":"x"}}' | "$H" | jq -r '.decision // empty' 2>/dev/null)"
if bash ~/.claude/scripts/hooks/hook-snooze.sh check fable-restrict-subagents >/dev/null 2>&1 \
   || [ "$(bash ~/.claude/scripts/pol/pol.sh get model.fable 2>/dev/null)" = "block" ]; then
  [ "$FABLE_GOT" = "block" ] && ok "guard-model-tier: fable is switched off, and a fable seat is blocked" || bad "guard-model-tier: fable is switched off but a fable seat was not blocked"
else
  [ "$FABLE_GOT" != "block" ] && ok "guard-model-tier: fable is allowed, and a fable seat passes" || bad "guard-model-tier: fable is allowed but a fable seat was blocked"
fi
[ -z "$(echo '{"session_id":"verify","tool_name":"Agent","tool_input":{"prompt":"x"}}' | "$H")" ] && ok "guard-model-tier: unpinned → silent (warn retired)" || bad "guard-model-tier retired warn path"
[ -z "$(echo '{"session_id":"verify","tool_name":"Agent","tool_input":{"model":"sonnet","prompt":"x"}}' | "$H")" ] && ok "guard-model-tier: pinned → silent" || bad "guard-model-tier silent path"
echo '{"session_id":"verify","tool_name":"Read","tool_input":{"file_path":"'"$DIR"'/presets/skybound-isles.png"}}' | ~/.claude/scripts/hooks/log-image-reads.sh && [ -n "$(tail -1 ~/.claude/logs/image-reads.jsonl | jq -r .est_tokens 2>/dev/null)" ] && ok "log-image-reads" || bad "log-image-reads"

echo "── gcc schedules (labels present) ──"
# gcc-schedule is an interactive zsh alias — scripts must use the real path.
S=$(bash ~/.claude/scripts/schedule/schedule.sh list --all 2>/dev/null)
# image-tools-review and tier-telemetry-review were retired with their gcc
# schedules (complements-only ruling 2026-08-30; plan §12 flagged the choice).
# warm-morning was retired on 2026-10-22: nothing stays warm by default. The
# evening sweep stays as a backstop and runs inside the shared gcc-cron.
for name in warm-evening-off lm-self-audit; do
  printf '%s' "$S" | grep -q "$name" && ok "scheduled: $name" || bad "schedule missing: $name"
done

echo "── loop machinery (reshoot + launchd health) ──"
_rd="$(mktemp -d)"; mkdir -p "$_rd/loop"
_fx="$(ls "$DIR"/probe/fixtures/*.png 2>/dev/null | head -1)"
if [ -n "$_fx" ]; then
  jq -n --arg b "$_fx" '{kind:"static", b:$b}' > "$_rd/loop/recipe.json"
  ./bin/see reshoot "$_rd/loop" 2>/dev/null | jq -e '.ok == true' >/dev/null \
    && ok "see reshoot: static recipe replays" || bad "see reshoot static"
else
  skip "see reshoot — no fixture png found"
fi
# capture first: under pipefail, see's deliberate exit 12 would out-vote jq
_re="$(./bin/see reshoot "$_rd/nope" 2>/dev/null || true)"
printf '%s' "$_re" | jq -e '.code == "item_missing"' >/dev/null \
  && ok "see reshoot: missing loop-dir dies structured" || bad "see reshoot error path"
rm -rf "$_rd"
# warm-evening-off runs inside gcc-cron (no plist of its own); its registration is checked above.
for _job in com.alcatraz.local-models-ollama; do
  # The guard refuses launchctl, so a guarded session cannot tell.
  [ -z "${LM_GUARD_RUN:-}" ] || { skip "launchd: $_job, cannot be read inside lm guard"; continue; }
  _info="$(launchctl print "gui/$(id -u)/$_job" 2>/dev/null)" \
    || { bad "launchd: $_job not loaded"; continue; }
  case "$_info" in
    *"state = running"*|*"last exit code = (never exited)"*|*"last exit code = 0"*) ok "launchd: $_job healthy" ;;
    *) bad "launchd: $_job failing ($(printf '%s' "$_info" | sed -n 's/.*last exit code = \(.*\)/\1/p' | head -1))"
       # lm-serve names the cause when it stops early (another server on the port).
       _why="$(rg -o 'lm-serve: .*' logs/ollama-serve.err.log 2>/dev/null | tail -1)"
       [ -z "$_why" ] || printf '       %s\n' "$_why" ;;
  esac
done

echo "── residency (informational) ──"
./bin/warm status 2>/dev/null | sed 1d | grep -q . && echo "  note: models resident (fine if you warmed deliberately)" || echo "  note: zero-idle"

echo
if [ "$FAIL" -eq 0 ]; then printf '%s%d checks passed, 0 failed%s\n' "$cG" "$PASS" "$c0"; exit 0
else printf '%s%d passed, %d FAILED%s\n' "$cR" "$PASS" "$FAIL" "$c0"; exit 1; fi
