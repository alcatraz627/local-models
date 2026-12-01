#!/usr/bin/env bash
# the FREE_GB line from bin/imagine:470 run under set -eo pipefail with a stand-in memory_pressure
set -eo pipefail
W=/Users/alcatraz627/Code/local-models/.claude/output/20261130-0340-imagegen-review/h
mkdir -p "$W/fake"
case "$1" in
  absent)  rm -f "$W/fake/memory_pressure"; PATH="$W/fake:/usr/bin:/bin:/opt/homebrew/bin" ;;  # real one lives in /usr/bin, so shadow with failing stub
  fail)    printf '#!/bin/sh\nexit 1\n' > "$W/fake/memory_pressure"; chmod +x "$W/fake/memory_pressure"; PATH="$W/fake:$PATH" ;;
  empty)   printf '#!/bin/sh\nexit 0\n' > "$W/fake/memory_pressure"; chmod +x "$W/fake/memory_pressure"; PATH="$W/fake:$PATH" ;;
  real)    : ;;
esac
GRANT_GB=44; MODEL=qwen; eRed=; eRs=
eval "$(sed -n '470p' /Users/alcatraz627/Code/local-models/bin/imagine)"
echo "reached after FREE_GB assignment: FREE_GB=[${FREE_GB-unset}]"
if [ "${FREE_GB:-0}" -lt "$GRANT_GB" ]; then
  printf 'imagine: %s needs about %s GB of free memory, and this Mac has %s GB free now.\n' "$MODEL" "$GRANT_GB" "$FREE_GB"
fi
