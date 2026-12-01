#!/usr/bin/env bash
# usage: run.sh MODE PROMPT [seed-given]
set -eo pipefail
W=/Users/alcatraz627/Code/local-models/.claude/output/20261130-0340-imagegen-review/h
echo "$1" > "$W/mode"; rm -f "$W/n" "$W/renders.log"
DIR=$W; BIN=$W/fakebin.sh; MODEL_ARGS=(); STEPS=8; QUANT=8; WIDTH=1; HEIGHT=1; GUID_ARGS=(); EXTRA=()
OUT=$W/out.png; SEED=1; SEED_GIVEN=${3:-false}; eY=; eRs=
PROMPT="$2"
eval "$(sed -n 498,510p /Users/alcatraz627/Code/local-models/bin/imagine)"
echo "--- after loop: rc=$rc tc=${tc:-unset} attempt=$attempt tries=$tries HAS_QUOTE=$HAS_QUOTE"
echo "renders:"; cat "$W/renders.log"
echo "file on disk: $(cat $OUT)  recorded SEED=$SEED"
echo "TEXT_CHECK=[$TEXT_CHECK]"
tcj=$( [ -n "$TEXT_CHECK" ] && printf '%s' "$TEXT_CHECK" | jq -c '{found: (.found // []), missing: (.missing // []), tries: '"$attempt"'}' 2>/dev/null ) || tcj=""
echo "history text_check = [${tcj:-null}]"
