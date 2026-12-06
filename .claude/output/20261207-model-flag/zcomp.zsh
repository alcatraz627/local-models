#!/bin/zsh -f
# Drive real zsh completion in a pseudo-terminal and record every word it offers.
# Usage: zcomp.zsh OUTFILE "command line to complete" ...
# Each line is typed and TAB pressed; the words compadd received are appended to OUTFILE
# under a "### <line>" header. compadd is wrapped, so the full completion system runs.
zmodload zsh/zpty
REPO=/Users/alcatraz627/Code/local-models
OUT=$1; shift
: > $OUT
: > $OUT.raw
RC=/private/tmp/claude-501/s/167469125275/scratchpad/zrc2
cat > $RC <<EOF
PS1='> '
fpath=($REPO/share/zsh \$fpath)
path=($REPO/bin \$path)
autoload -Uz compinit; compinit -u -d $RC.dump
compadd() {
  local -a __hits
  builtin compadd -O __hits "\$@"
  (( \$#__hits )) && print -l -- "\${__hits[@]}" >> $OUT
  builtin compadd "\$@"
}
zstyle ':completion:*' menu no
bindkey '^I' complete-word
print READY-\$+functions[compadd]
EOF
for line in "$@"; do
  zpty z "zsh -f -i"
  zpty -w z "source $RC"
  zpty -r z junk '*READY-1*'
  zpty -r z junk '*> '
  print -- "### $line" >> $OUT
  zpty -w -n z "$line"$'\t'
  sleep 4
  while zpty -r -t z junk; do print -rn -- "$junk" >> $OUT.raw; done
  zpty -d z
done
