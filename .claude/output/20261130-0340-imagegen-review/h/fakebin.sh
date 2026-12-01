#!/usr/bin/env bash
# stand-in for mflux: records each render and writes the seed it was given into the output file
seed=""; out=""
while [ $# -gt 0 ]; do
  case "$1" in --seed) seed="$2"; shift 2 ;; --output) out="$2"; shift 2 ;; *) shift ;; esac
done
echo "render seed=$seed" >> "$(dirname "$0")/renders.log"
echo "image-from-seed-$seed" > "$out"
