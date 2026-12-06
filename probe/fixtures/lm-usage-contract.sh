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
refused() {
  local label="$1" out err rc; shift
  out="$(NO_COLOR=1 "$LM" "$@" 2>/tmp/lm-usage-contract.err </dev/null)"; rc=$?
  err="$(cat /tmp/lm-usage-contract.err)"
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

# The same verbs still answer when asked properly.
out="$(NO_COLOR=1 "$LM" more </dev/null 2>&1)"; [ -n "$out" ] && ok "lm more still prints the overview" || bad "lm more"
out="$(NO_COLOR=1 "$LM" examples </dev/null 2>&1)"; [ -n "$out" ] && ok "lm examples still prints the showcase" || bad "lm examples"
out="$(NO_COLOR=1 "$LM" -V </dev/null 2>&1)"; case "$out" in "lm "[0-9]*) ok "lm -V prints the name and a version" ;; *) bad "lm -V" "$out" ;; esac

printf '%d ok, %d failed (lm usage contract)\n' "$PASS" "$FAIL"
[ "$FAIL" = 0 ]
