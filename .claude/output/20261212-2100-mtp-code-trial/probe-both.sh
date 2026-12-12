#!/bin/bash
# Runs lm probe on the current code model and the drafting one, one after the other.
cd "$(dirname "$0")" || exit 1
lm=/Users/alcatraz627/Code/local-models/bin/lm
"$lm" probe qwen3.6:35b-a3b --out "$PWD/probe-base.md"
echo "base: exit $?"
"$lm" probe qwen3.6:35b-a3b-mtp-q4_K_M --out "$PWD/probe-mtp.md"
echo "mtp: exit $?"
