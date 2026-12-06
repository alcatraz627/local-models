#!/usr/bin/env bash
# lm-usage-contract: a typed-wrong word after a read-only lm verb is refused with exit 2.
# Model-free: every command below only prints help or refuses, so no model loads,
# nothing downloads and nothing leaves this Mac. Set LM_UNDER_TEST to check another copy.
# Run: bash probe/fixtures/lm-usage-contract.sh
set -uo pipefail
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
refused "lm gemini --effort bad value" gemini --effort extreme "hi"
refused "lm gemini research --effort" gemini research --effort low "hi"
refused "lm gemini --dir not a folder" gemini --dir /nonexistent-lm-dir "hi"
refused "lm gemini --dir with --effort" gemini --dir "$ROOT" --effort low "hi"
refused "lm gemini second --file" gemini --file "$ROOT/config.sh" --file "$ROOT/CLAUDE.md" "hi"
refused "lm gpt missing --system file" gpt --system rules/missing.md "hi"
refused "q second --file" q --file "$ROOT/config.sh" --file "$ROOT/CLAUDE.md" "hi"

# --effort and --system go over the API, which cannot read files: a prompt that names one
# is refused before the call, and so is --dir with context big enough to go over the API.
# A made-up key makes any call that slips through fail at once and cost nothing.
GEMTMP="$(mktemp -d -t lm-gem-contract)"
export GEMINI_API_KEY="not-a-real-key" LM_GEMINI_LOG="$GEMTMP/gem-history.jsonl"
refused "lm gemini --effort with a file in the prompt" gemini --effort high "look at $ROOT/config.sh and list the tiers"
err="$(NO_COLOR=1 "$LM" gemini --system "be brief" "summarize $ROOT/config.sh" 2>&1 </dev/null)"
case "$err" in *"--file $ROOT/config.sh"*) ok "the refusal says to pass the file with --file" ;; *) bad "the --system refusal names --file" "${err:0:200}" ;; esac
python3 -c 'print("x" * 210000)' > "$GEMTMP/big.txt"
refused "lm gemini --dir with context that goes over the API" gemini --dir "$ROOT" --file "$GEMTMP/big.txt" "hi"
unset GEMINI_API_KEY LM_GEMINI_LOG

# q --research hands over to lm research wherever it sits among the flags.
out="$(NO_COLOR=1 "$ROOT/bin/q" --json --research -h </dev/null 2>/dev/null)"; rc=$?
case "$rc:$out" in "0:lm research:"*) ok "q --json --research reaches lm research" ;; *) bad "q --json --research (rc=$rc)" "${out:0:120}" ;; esac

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
PATH="$STUB:$PATH" "$LM" gpt -- --version </dev/null >/dev/null 2>&1
args="$(tr '\n' ' ' < "$STUB/args" 2>/dev/null)"
for want in 'default_permissions="lm_gpt_read"' 'approval_policy="never"' "--ignore-user-config" "--ignore-rules" "--disable apps" "--disable hooks" "--disable plugins" "-- --version "; do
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

# The same verbs still answer when asked properly.
out="$(NO_COLOR=1 "$LM" more </dev/null 2>&1)"; [ -n "$out" ] && ok "lm more still prints the overview" || bad "lm more"
out="$(NO_COLOR=1 "$LM" examples </dev/null 2>&1)"; [ -n "$out" ] && ok "lm examples still prints the showcase" || bad "lm examples"
out="$(NO_COLOR=1 "$LM" -V </dev/null 2>&1)"; case "$out" in "lm "[0-9]*) ok "lm -V prints the name and a version" ;; *) bad "lm -V" "$out" ;; esac

printf '%d ok, %d failed (lm usage contract)\n' "$PASS" "$FAIL"
[ "$FAIL" = 0 ]
