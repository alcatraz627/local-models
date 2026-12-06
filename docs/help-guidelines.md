# Help screens: how every lm tool's -h reads

Every `-h` in the lm suite is one shape, printed by one renderer, and checked by
`probe/fixtures/help-contract.py`. A reader who has learned one screen can read all of them.
Glyphs and colours come from `docs/terminal-style.md`.

## The shape

```
lm agent · a read-only agent on a local or cloud model

USAGE
  lm agent run "task"              start a run and follow it here
  lm agent answer RUN "text"       answer the question a paused run asked

EXAMPLES
  $ lm agent run -m neon "where is the retry logic?"     # a cloud model, read-only
  $ lm agent run --check "pytest -q" "why does x fail"   # pass or fail decided by a command

OPTIONS
  -m, --model M                    the model; lm agent -m lists every name it takes
  --timeout 10m                    stop the run after this long (default 10m)

NOTES
  The run reads only the launch folder and any --dir you name.

  lm agent -h --all   3 more rows in OPTIONS, 1 in NOTES
```

1. **Title.** The command as typed, a dim `·`, then what it does for the reader in one line.
2. **Sections, in this order:** USAGE, EXAMPLES, OPTIONS, NOTES. A tool may add one section of
   its own (MODELS, INTENTS) between OPTIONS and NOTES. Headings are one uppercase word.
3. **One row is one line.** At 100 columns or wider, no row wraps. The description column is
   sized per section from its longest label; a description that does not fit is rewritten
   shorter or its detail moves to NOTES. Only a terminal narrower than 100 columns stacks the
   row (label on one line, description indented under it); nothing wraps mid-sentence.
4. **NOTES are short.** Each note is at most two lines at 100 columns. Anything longer belongs in
   a doc under `docs/`, named in one note.
5. **`--all` keeps each row in its own section.** The short screen hides rows; `--all` shows them
   in place. The closing line says how many rows are hidden and where, or is absent when nothing
   is hidden.
6. **Everything the parser accepts is on the screen.** Every subcommand in USAGE, every flag in
   OPTIONS (in the short screen or under `--all`), and every flag that takes a fixed set of
   values names them or the command that lists them.
7. **At least one example, and every example runs** as written.
8. **A default is stated once,** in the row it belongs to, naming the case: "default lease:
   small 2h, other models 60m", never two rows that each say "default".
9. **Help goes to stdout,** and colour is decided by whether stdout is a terminal.

## Colour

| Part | Colour |
|---|---|
| command name in the title | bold cyan |
| title summary, descriptions, notes, `$` and `#` comments | dim |
| section heading | bold yellow |
| USAGE label | cyan |
| OPTIONS label | green |
| example command | default |
| a model name in any row | its family colour (`lib/style.py`) |

## Words

Plain words for the reader. No em-dashes, no internal jargon ("MoE", "envelope", "tier W
toggle"), no "pin" for a lease. A row says what it does for the reader, not how it works.

## The check

`python3 probe/fixtures/help-contract.py` renders every tool's `-h` and `-h --all` at 100 columns
and fails on: a wrapped row, a section out of order, a note over two lines, a parsed flag or
subcommand missing from the screen, an example that does not parse, a hidden row printed
outside its section, an em-dash, or a colour applied outside this table.
