#!/usr/bin/env bash
echo "bash $BASH_VERSION"
for PROMPT in 'a sign "OPEN"' 'a sign “OPEN”' 'a sign “OPEN"' 'a sign "OPEN”' 'a sign "' 'an 8" plate' 'a 24" tv and 5" phone' "it's a sign" ''; do
  case "$PROMPT" in *\"*\"*|*“*”*) r=true ;; *) r=false ;; esac
  echo "[$PROMPT] HAS_QUOTE=$r"
done
