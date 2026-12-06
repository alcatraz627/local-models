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

# lm gpt keeps Codex read-only. A stand-in codex records the arguments it was given,
# so this needs no model: sandbox, approvals, the user's rules and config, apps and
# hooks must all be locked, and the prompt must come after `--` so it is never a flag.
STUB="$(mktemp -d -t lm-gpt-stub)"
printf '%s\n' '#!/bin/bash' 'printf "%s\n" "$@" > "$(dirname "$0")/args"' \
  'while [ $# -gt 0 ]; do [ "$1" = -o ] && { printf stub > "$2"; break; }; shift; done' > "$STUB/codex"
chmod +x "$STUB/codex"
PATH="$STUB:$PATH" "$LM" gpt -- --version </dev/null >/dev/null 2>&1
args="$(tr '\n' ' ' < "$STUB/args" 2>/dev/null)"
for want in "-s read-only" 'approval_policy="never"' "--ignore-user-config" "--ignore-rules" "--disable apps" "--disable hooks" "--disable plugins" "-- --version "; do
  case "$args" in *"$want"*) ok "lm gpt passes $want to codex" ;; *) bad "lm gpt codex args lack $want" "$args" ;; esac
done
rm -rf "$STUB"

# The same verbs still answer when asked properly.
out="$(NO_COLOR=1 "$LM" more </dev/null 2>&1)"; [ -n "$out" ] && ok "lm more still prints the overview" || bad "lm more"
out="$(NO_COLOR=1 "$LM" examples </dev/null 2>&1)"; [ -n "$out" ] && ok "lm examples still prints the showcase" || bad "lm examples"
out="$(NO_COLOR=1 "$LM" -V </dev/null 2>&1)"; case "$out" in "lm "[0-9]*) ok "lm -V prints the name and a version" ;; *) bad "lm -V" "$out" ;; esac

printf '%d ok, %d failed (lm usage contract)\n' "$PASS" "$FAIL"
[ "$FAIL" = 0 ]
