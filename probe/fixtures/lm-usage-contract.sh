#!/usr/bin/env bash
# lm-usage-contract: a typed-wrong word after a read-only lm verb is refused with exit 2.
# Model-free: every command below only prints help or refuses, so no model loads,
# nothing downloads and nothing leaves this Mac. Set LM_UNDER_TEST to check another copy.
# Run: bash probe/fixtures/lm-usage-contract.sh
set -uo pipefail
# Inside lm guard, lm gpt hands its question to the guard, which asks the real GPT. These checks use a stand-in.
unset LM_GUARD_URL
# And inside an opencode session, that session's own setup would be added to the one checked here.
unset OPENCODE_CONFIG_CONTENT
LM="${LM_UNDER_TEST:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/bin/lm}"
PASS=0; FAIL=0
ok()  { PASS=$((PASS+1)); printf '  ok   %s\n' "$1"; }
bad() { FAIL=$((FAIL+1)); printf '  FAIL %s\n' "$1"; [ -n "${2:-}" ] && printf '       got: %s\n' "$2"; return 0; }

# refused LABEL ARGS...: exit 2, a sentence on stderr, nothing on stdout.
ERRF="$(mktemp -t lm-usage-contract)"; trap 'rm -f "$ERRF"' EXIT
refused() {
  local label="$1" out err rc; shift
  out="$(NO_COLOR=1 "$LM" "$@" 2>"$ERRF" </dev/null)"; rc=$?
  err="$(cat "$ERRF")"
  if [ "$rc" = 2 ] && [ -z "$out" ] && [ -n "$err" ]; then ok "$label: exit 2, a sentence on stderr"; else bad "$label (rc=$rc)" "${out:0:80}${err:0:120}"; fi
}

refused "lm --zz-nope"          --zz-nope
refused "lm status --zz-nope"   status --zz-nope
refused "lm models --zz-nope"   models --zz-nope
refused "lm doctor --zz-nope"   doctor --zz-nope
refused "lm last --zz-nope"     last --zz-nope
refused "lm timeline --zz-nope" timeline --zz-nope
refused "lm more --zz-nope"     more --zz-nope
refused "lm examples --zz-nope" examples --zz-nope
# opencode 2 takes a model only after run or mini; elsewhere lm opencode refuses -m before starting anything.
if command -v opencode >/dev/null 2>&1; then
  refused "lm opencode -m with models" opencode -m google/gemini-4-neon models
fi

# The cloud model lists come from config.sh, and every tool that shows them agrees.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
want_gpt="$(bash -c "source '$ROOT/config.sh'; echo \"\$GPT_MODELS\"")"
want_gem="$(bash -c "source '$ROOT/config.sh'; echo \"\$GEMINI_MODELS\"")"
got_gpt="$("$LM" gpt models --json </dev/null 2>/dev/null | jq -r '.models | join(" ")' 2>/dev/null)"
got_gem="$("$LM" gemini models --json </dev/null 2>/dev/null | jq -r '.models | join(" ")' 2>/dev/null)"
[ -n "$want_gpt" ] && [ "$got_gpt" = "$want_gpt" ] && ok "lm gpt models matches GPT_MODELS in config.sh" || bad "lm gpt models" "$got_gpt"
[ -n "$want_gem" ] && [ "$got_gem" = "$want_gem" ] && ok "lm gemini models matches GEMINI_MODELS in config.sh" || bad "lm gemini models" "$got_gem"
lanes="$("$LM" models --json </dev/null 2>/dev/null | jq -r '[(.gemini // [] | map(.name) | join(" ")), (.gpt // [] | map(.name) | join(" "))] | join("|")' 2>/dev/null)"
[ "$lanes" = "$want_gem|$want_gpt" ] && ok "lm models shows both cloud lanes from config.sh" || bad "lm models cloud lanes" "$lanes"
refused "lm gpt -m unknown model" gpt -m gpt-0-nosuch "hi"
refused "lm gpt --effort not offered" gpt -m gpt-6-luna --effort ultra "hi"
# Every gemini case below runs against an address nothing listens on, with a made-up key, so a
# call that slips past its refusal fails at once and costs nothing.
GEMTMP="$(mktemp -d -t lm-gem-contract)"
export LM_GEMINI_API="http://127.0.0.1:9" GEMINI_API_KEY="not-a-real-key" LM_GEMINI_LOG="$GEMTMP/gem-history.jsonl"
refused "lm gemini --effort bad value" gemini --effort extreme "hi"
refused "lm gemini research --effort" gemini research --effort low "hi"
refused "lm gemini --dir not a folder" gemini --dir /nonexistent-lm-dir "hi"
refused "lm gemini --dir with --direct" gemini --dir "$ROOT" --direct "hi"
refused "lm gemini --dir with ingest" gemini --dir "$ROOT" ingest "$ROOT/config.sh"
refused "lm gemini --session with a path" gemini --session ../elsewhere ask "hi"
refused "lm gemini --cli (gemini-cli is gone)" gemini --cli "hi"
refused "lm gemini second --file" gemini --file "$ROOT/config.sh" --file "$ROOT/CLAUDE.md" "hi"
unset LM_GEMINI_API GEMINI_API_KEY LM_GEMINI_LOG
refused "lm gpt missing --system file" gpt --system rules/missing.md "hi"
refused "q second --file" q --file "$ROOT/config.sh" --file "$ROOT/CLAUDE.md" "hi"

# q --research hands over to lm research wherever it sits among the flags.
out="$(NO_COLOR=1 "$ROOT/bin/q" --json --research -h </dev/null 2>/dev/null)"; rc=$?
case "$rc:$out" in "0:lm research "*) ok "q --json --research reaches lm research" ;; *) bad "q --json --research (rc=$rc)" "${out:0:120}" ;; esac

# q --effort on a stopped server starts the server before asking whether the model thinks.
# A stand-in launchctl that cannot start anything keeps the server down, so q must say the
# server is down, not that the model cannot think.
QSTUB="$(mktemp -d -t q-stub)"
printf '#!/bin/bash\nexit 1\n' > "$QSTUB/launchctl"; chmod +x "$QSTUB/launchctl"
err="$(PATH="$QSTUB:$PATH" OLLAMA_HOST=http://127.0.0.1:9 NO_COLOR=1 "$ROOT/bin/q" --no-route --effort high "hi" 2>&1 </dev/null)"; rc=$?
case "$err" in *"cannot think"*) bad "q --effort on a stopped server (rc=$rc)" "${err:0:200}" ;; *DOWN*) ok "q --effort on a stopped server says the server is down, not that the model cannot think" ;; *) bad "q --effort on a stopped server (rc=$rc)" "${err:0:200}" ;; esac
rm -rf "$QSTUB" "$GEMTMP"

# lm gpt keeps Codex read-only. A stand-in codex records the arguments it was given,
# so this needs no model: sandbox, approvals, the user's rules and config, apps and
# hooks must all be locked, and the prompt must come after `--` so it is never a flag.
STUB="$(mktemp -d -t lm-gpt-stub)"
printf '%s\n' '#!/bin/bash' 'printf "%s\n" "$@" > "$(dirname "$0")/args"' \
  'while [ $# -gt 0 ]; do [ "$1" = -o ] && { printf stub > "$2"; break; }; shift; done' > "$STUB/codex"
chmod +x "$STUB/codex"
PATH="$STUB:$PATH" "$LM" gpt -m astra -- --version </dev/null >/dev/null 2>&1
args="$(tr '\n' ' ' < "$STUB/args" 2>/dev/null)"
for want in 'default_permissions="lm_gpt_read"' 'approval_policy="never"' "--ignore-user-config" "--ignore-rules" "--disable apps" "--disable hooks" "--disable plugins" "-- --version " "-m gpt-6.3-astra "; do
  case "$args" in *"$want"*) ok "lm gpt passes $want to codex" ;; *) bad "lm gpt codex args lack $want" "$args" ;; esac
done

# The sandbox profile lm gpt hands Codex fences off key files and still reads the rest.
# The real `codex sandbox` runs commands under the exact profile the stand-in recorded,
# so this proves the fence with Codex's own sandbox and no model call.
if command -v codex >/dev/null 2>&1; then
  prof=(); prev=""
  while IFS= read -r a; do
    if [ "$prev" = -c ]; then case "$a" in default_permissions=*|permissions.*) prof+=(-c "$a") ;; esac; fi
    prev="$a"
  done < "$STUB/args"
  FENCE="$(mktemp -d -t lm-gpt-fence)"
  printf 'NOT_A_REAL_KEY=1\n' > "$FENCE/.env"; printf 'fake\n' > "$FENCE/server.pem"; printf 'plain notes\n' > "$FENCE/notes.txt"
  if [ "${#prof[@]}" -lt 4 ]; then
    bad "lm gpt sends Codex a permission profile" "$args"
  elif [ -n "${LM_GUARD_RUN:-}" ]; then
    # macOS refuses a sandbox inside a sandbox, so every read would fail and prove nothing.
    echo "  --   lm gpt's sandbox: cannot be tested inside lm guard"
  else
    for f in "$FENCE/.env" "$FENCE/server.pem" "$HOME/.gemini/.env" "$HOME/.ssh"; do
      out="$(codex sandbox "${prof[@]}" -- /usr/bin/wc -c "$f" 2>&1)"; rc=$?
      case "$f" in "$FENCE"/*) name="a temp ${f##*/}" ;; *) name="${f/#$HOME/~}" ;; esac
      case "$rc:$out" in 0:*) bad "lm gpt's sandbox refuses $name" "rc=$rc $out" ;; *) ok "lm gpt's sandbox refuses $name" ;; esac
    done
    out="$(codex sandbox "${prof[@]}" -- /usr/bin/wc -c "$FENCE/notes.txt" 2>&1)"
    case "$out" in *12*notes.txt*) ok "lm gpt's sandbox still reads an ordinary file" ;; *) bad "lm gpt's sandbox reads an ordinary file" "$out" ;; esac
    out="$(codex sandbox "${prof[@]}" -- /usr/bin/touch "$FENCE/new" 2>&1)"
    [ ! -e "$FENCE/new" ] && ok "lm gpt's sandbox writes nothing" || bad "lm gpt's sandbox wrote a file" "$out"
  fi
  rm -rf "$FENCE"
fi
rm -rf "$STUB"

# lm gpt's help says where Codex can read, the same thing the sandbox does.
out="$(NO_COLOR=1 "$LM" gpt -h </dev/null 2>&1)"
case "$out" in *"anywhere on this Mac"*"are fenced off"*) ok "lm gpt -h says it reads anywhere but key stores" ;; *) bad "lm gpt -h read scope" "${out:0:200}" ;; esac

# Every tool reads -m the same way (lib/models.py): a short name resolves, a name another tool
# runs is refused with that tool's command, an unknown name lists the valid ones, and -m with
# no name lists them and exits 0. A stand-in Ollama folder decides what counts as installed,
# the model server and the Gemini API are unreachable and launchctl cannot start one, so nothing
# loads; gemini's history log says which model a call would have used, and the stand-in opencode
# only records what it was given.
MV="$(mktemp -d -t lm-models-contract)"
MAN="$MV/ollama/manifests/registry.ollama.ai/library"
mkdir -p "$MAN/zz-fixture" "$MAN/zz-eyes" "$MV/bin" "$MV/hf"
printf '{"layers":[{"mediaType":"application/vnd.ollama.image.model"}]}' > "$MAN/zz-fixture/1b"
printf '{"layers":[{"mediaType":"application/vnd.ollama.image.projector"}]}' > "$MAN/zz-eyes/1b"
printf '#!/bin/bash\nexit 1\n' > "$MV/bin/launchctl"
printf '#!/bin/bash\nprintf "%%s\\n" "$@" >> "%s/opencode-args"\nprintf "%%s" "$OPENCODE_CONFIG_CONTENT" > "%s/opencode-config"\nprintf "%%s" "$LM_GATE_HEADLESS" > "%s/opencode-headless"\n' "$MV" "$MV" "$MV" > "$MV/bin/opencode"
chmod +x "$MV/bin/launchctl" "$MV/bin/opencode"
MENV=(env PATH="$MV/bin:$PATH" OLLAMA_MODELS="$MV/ollama" OLLAMA_HOST=http://127.0.0.1:9 NO_COLOR=1
      HF_HOME="$MV/hf" LM_GEMINI_API=http://127.0.0.1:9 GEMINI_API_KEY=not-a-real-key LM_GEMINI_LOG="$MV/gem.jsonl")
AGENT="$ROOT/lib/agent"
m_run() { OUT="$("${MENV[@]}" "$@" 2>"$ERRF" </dev/null)"; RC=$?; ERR="$(cat "$ERRF")"; }
m_lists() { # LABEL ARGS...: -m with no name prints the names and exits 0
  local label="$1"; shift; m_run "$@"
  case "$RC:$OUT" in "0:"*"takes any of these"*" *"*) ok "$label lists the names and exits 0" ;; *) bad "$label lists the names (rc=$RC)" "${OUT:0:100}${ERR:0:120}" ;; esac
}
m_points() { # LABEL RC POINTER ARGS...: a name another tool runs is refused with that tool's command
  local label="$1" want="$2" ptr="$3"; shift 3; m_run "$@"
  case "$RC:$ERR" in "$want:"*"$ptr"*"takes:"*) ok "$label points to $ptr" ;; *) bad "$label points to $ptr (rc=$RC)" "${ERR:0:200}" ;; esac
}
m_unknown() { # LABEL RC ARGS...: an unknown name lists what the tool takes
  local label="$1" want="$2"; shift 2; m_run "$@"
  case "$RC:$ERR" in "$want:"*"no model called"*"takes:"*"*"*) ok "$label lists the valid names" ;; *) bad "$label lists the valid names (rc=$RC)" "${ERR:0:200}" ;; esac
}
m_accepts() { # LABEL RC ARGS...: a short name gets past the name check to the step after it
  local label="$1" want="$2"; shift 2; m_run "$@"
  [ "$RC" = "$want" ] && ok "$label is accepted (exit $want comes from the next step)" || bad "$label accepted (rc=$RC, want $want)" "${ERR:0:200}"
}
CODE_TIER="$(python3 "$ROOT/lib/models.py" resolve q code 2>/dev/null)"; CODE_TIER="${CODE_TIER#* }"
BIG_TIER="$(python3 "$ROOT/lib/models.py" resolve q big 2>/dev/null)"; BIG_TIER="${BIG_TIER#* }"

m_lists   "q -m"                 "$LM" q -m
m_points  "q -m neon"   2 "lm gemini -m neon"   "$LM" q -m neon "hi"
m_unknown "q -m zz-nosuch" 2                    "$LM" q -m zz-nosuch "hi"
m_accepts "q -m qwen"   10                      "$LM" q --no-route -m qwen "hi"
m_accepts "q -m zz-fix (an installed name, by a piece)" 10 "$LM" q --no-route -m zz-fix "hi"

m_lists   "review -m"            "$LM" review -m
m_points  "review -m sol" 2 "lm gpt -m sol"     "$LM" review -m sol
m_unknown "review -m zz-nosuch" 2               "$LM" review -m zz-nosuch
err="$(printf 'x = 1\n' | "${MENV[@]}" "$LM" review -m qwen 2>&1)"
case "$err" in *"model=$CODE_TIER "*) ok "review -m qwen reviews on $CODE_TIER" ;; *) bad "review -m qwen resolves" "${err:0:200}" ;; esac

m_lists   "lm fleet -m"          "$LM" fleet summarize "$ROOT/config.sh" -m
m_points  "lm fleet -m flux2" 2 "lm imagine -m flux2" "$LM" fleet summarize "$ROOT/config.sh" -m flux2
m_unknown "lm fleet -m zz-nosuch" 2             "$LM" fleet summarize "$ROOT/config.sh" -m zz-nosuch
m_accepts "lm fleet -m qwen" 11                 "$LM" fleet summarize "$ROOT/config.sh" -m qwen

m_lists   "warm on ?"            "$LM" warm on "?"
m_points  "warm on neon" 11 "lm gemini -m neon" "$LM" warm on neon
m_unknown "warm on zz-nosuch" 11                "$LM" warm on zz-nosuch
m_accepts "warm on qwen" 10                     "$LM" warm on qwen

m_lists   "see -m"               "$LM" see -m
m_points  "see -m sol" 2 "lm gpt -m sol"        "$LM" see /nonexistent-zz.png -m sol
m_points  "see -m sweep (reads no images)" 2 "q -m sweep" "$LM" see /nonexistent-zz.png -m sweep
m_unknown "see -m zz-nosuch" 2                  "$LM" see /nonexistent-zz.png -m zz-nosuch
m_accepts "see -m zz-eyes (an installed vision model)" 12 "$LM" see /nonexistent-zz.png -m zz-eyes
m_accepts "see -m mlx" 12                       "$LM" see /nonexistent-zz.png -m mlx

m_lists   "lm imagine -m"        "$LM" imagine "a cat" -m
m_points  "lm imagine -m big" 2 "q -m big"      "$LM" imagine -m big "a cat"
m_unknown "lm imagine -m zz-nosuch" 2           "$LM" imagine -m zz-nosuch "a cat"
m_run "$LM" imagine -m schn "a cat"
case "$RC:$ERR" in "12:"*"schnell is not fully downloaded"*) ok "lm imagine -m schn runs schnell (stopped by the download check)" ;; *) bad "lm imagine -m schn resolves (rc=$RC)" "${ERR:0:200}" ;; esac
imagine_cases="$(sed -n '/^resolve_model()/,/^}/p' "$ROOT/bin/imagine")"
for n in $(python3 "$ROOT/lib/models.py" list imagine --names); do
  case "$imagine_cases" in *"$n"*) ok "lm imagine knows the listed image model $n" ;; *) bad "lm imagine has no case for $n" ;; esac
done

m_lists   "lm gemini -m"         "$LM" gemini -m
m_points  "lm gemini -m sol" 2 "lm gpt -m sol"  "$LM" gemini -m sol "hi"
m_unknown "lm gemini -m zz-nosuch" 2            "$LM" gemini -m zz-nosuch "hi"
m_run "$LM" gemini --no-fallthrough -m neon "hi"
_gm="$(tail -n 1 "$MV/gem.jsonl" 2>/dev/null | jq -r .model 2>/dev/null)"
[ "$_gm" = gemini-4-neon ] && ok "lm gemini -m neon runs gemini-4-neon" || bad "lm gemini -m neon resolves" "$_gm"

m_lists   "lm gpt -m"            "$LM" gpt -m
m_points  "lm gpt -m neon" 2 "lm gemini -m neon" "$LM" gpt -m neon "hi"
m_unknown "lm gpt -m zz-nosuch" 2               "$LM" gpt -m zz-nosuch "hi"

m_lists   "lm research -m"       "$LM" research -m
m_points  "lm research -m sol" 2 "lm gpt -m sol" "$LM" research -m sol "what is x"
m_unknown "lm research -m zz-nosuch" 2          "$LM" research -m zz-nosuch "what is x"
m_run "$LM" research --dry-run --only --no-web --dir "$ROOT/intents" -m neon "what is x"
case "$RC:$OUT" in "0:"*"model: gemini-4-neon"*) ok "lm research -m neon plans on gemini-4-neon" ;; *) bad "lm research -m neon resolves (rc=$RC)" "${OUT:0:100}${ERR:0:160}" ;; esac

m_lists   "lm opencode -m"       "$LM" opencode -m
m_points  "lm opencode -m sol" 2 "lm gpt -m sol" "$LM" opencode -m sol
m_unknown "lm opencode -m zz-nosuch" 2          "$LM" opencode -m zz-nosuch
: > "$MV/opencode-args"; m_run "$LM" opencode -m neon run --help
case "$(tr '\n' ' ' < "$MV/opencode-args")" in "--standalone run -m google/gemini-4-neon --help "*) ok "lm opencode -m neon runs google/gemini-4-neon" ;; *) bad "lm opencode -m neon resolves" "$(tr '\n' ' ' < "$MV/opencode-args")" ;; esac
# Every session carries the hook gate plugin, and a run (no screen) is marked headless.
case "$(jq -r '.plugin[]?' "$MV/opencode-config" 2>/dev/null)" in "$ROOT/share/opencode/lm-gate") ok "lm opencode loads the hook gate plugin" ;; *) bad "lm opencode loads the hook gate plugin" "$(head -c 200 "$MV/opencode-config")" ;; esac
[ "$(cat "$MV/opencode-headless")" = 1 ] && ok "lm opencode run is headless for the gate" || bad "lm opencode run is headless for the gate" "LM_GATE_HEADLESS='$(cat "$MV/opencode-headless")'"
# With no -m it names the code tier itself: opencode's own config once kept the name of a deleted model.
CODE_TIER="$(bash -c 'source "$1/config.sh"; echo "$CODE_MODEL"' _ "$ROOT")"
: > "$MV/opencode-args"; m_run "$LM" opencode run --help
case "$(tr '\n' ' ' < "$MV/opencode-args")" in "--standalone run -m ollama/$CODE_TIER --help "*) ok "lm opencode with no -m runs the code tier" ;; *) bad "lm opencode with no -m runs the code tier" "$(tr '\n' ' ' < "$MV/opencode-args")" ;; esac
: > "$MV/opencode-args"; m_run "$LM" opencode models --help
case "$(tr '\n' ' ' < "$MV/opencode-args")" in "models --help ") ok "lm opencode passes other commands through unchanged" ;; *) bad "lm opencode passes other commands through unchanged" "$(tr '\n' ' ' < "$MV/opencode-args")" ;; esac
: > "$MV/opencode-headless"; m_run "$LM" opencode -m neon --auto run --help
[ "$(cat "$MV/opencode-headless")" = 1 ] && ok "lm opencode --auto before run is headless too" || bad "lm opencode --auto before run is headless too" "LM_GATE_HEADLESS='$(cat "$MV/opencode-headless")'"
: > "$MV/opencode-args"; m_run "$LM" opencode -m big run --help
case "$(tr '\n' ' ' < "$MV/opencode-args")" in "--standalone run -m ollama/$BIG_TIER --help "*) ok "lm opencode -m big runs ollama/$BIG_TIER" ;; *) bad "lm opencode -m big resolves" "$(tr '\n' ' ' < "$MV/opencode-args")" ;; esac

m_lists   "lm agent run -m"      "$LM" agent run -m
m_points  "lm agent run -m sol" 2 "lm gpt -m sol" "$LM" agent run -m sol "x"
m_unknown "lm agent run -m zz-nosuch" 2         "$LM" agent run -m zz-nosuch "x"
OUT="$(env PATH=/usr/bin:/bin OLLAMA_MODELS="$MV/ollama" "$AGENT" run --json -m hydro "x" 2>"$ERRF" </dev/null)"; RC=$?
case "$RC:$OUT" in 11:*unavailable*) ok "lm agent run -m hydro is accepted (exit 11 comes from the missing opencode)" ;; *) bad "lm agent run -m hydro accepted (rc=$RC)" "${OUT:0:100}$(head -c 160 "$ERRF")" ;; esac

# lm models --for TOOL is the same list each tool shows, and --names is what completion offers.
m_run "$LM" models --for q --names
case "$RC:$OUT" in 0:*small*zz-fixture*) ok "lm models --for q --names gives tiers and installed names" ;; *) bad "lm models --for q --names (rc=$RC)" "${OUT:0:120}${ERR:0:120}" ;; esac
want_gdef="$(bash -c "source '$ROOT/config.sh'; echo \"\$GEMINI_MODEL\"")"
m_run "$LM" models --for gemini --json
case "$RC:$(printf '%s' "$OUT" | jq -r '[.models[] | select(.default) | .name] | join(" ")' 2>/dev/null)" in "0:$want_gdef") ok "lm models --for gemini --json marks the config default" ;; *) bad "lm models --for gemini --json (rc=$RC)" "${OUT:0:160}" ;; esac
m_run "$LM" models --for nosuch-tool
[ "$RC" = 2 ] && case "$ERR" in *"q review fleet"*) true ;; *) false ;; esac && ok "lm models --for an unknown tool names the tools" || bad "lm models --for nosuch-tool (rc=$RC)" "${ERR:0:160}"
for t in q see gemini gpt imagine fleet warm review opencode agent research; do
  h="$("${MENV[@]}" python3 "$ROOT/lib/models.py" help "$t" 2>/dev/null)"
  case "$h" in *"default "*"lists every name"*) ok "the $t model help names its default and how to list the rest" ;; *) bad "$t model help line" "$h" ;; esac
done
rm -rf "$MV"

# The same verbs still answer when asked properly.
out="$(NO_COLOR=1 "$LM" more </dev/null 2>&1)"; [ -n "$out" ] && ok "lm more still prints the overview" || bad "lm more"
out="$(NO_COLOR=1 "$LM" examples </dev/null 2>&1)"; [ -n "$out" ] && ok "lm examples still prints the showcase" || bad "lm examples"
out="$(NO_COLOR=1 "$LM" -V </dev/null 2>&1)"; case "$out" in "lm "[0-9]*) ok "lm -V prints the name and a version" ;; *) bad "lm -V" "$out" ;; esac

printf '%d ok, %d failed (lm usage contract)\n' "$PASS" "$FAIL"
[ "$FAIL" = 0 ]
