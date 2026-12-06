# Usability batch plan (#21 to #26)

<!-- sessions: catchup-usab-7e@2026-12-07 -->

Status: DRAFT. The help sections (#21, #22) wait on `help-inventory.md` in this folder.
Owner's ask (2026-12-07, verbatim fragments): "class of issues, audit and fix and write
guidelines"; "tests to fail if a command does not have all its options and versions covered";
"everything that is tuneable by a flag should be covered by a setting and every setting should
be overrideable by a flag, with the picks printed properly in dimmed gray text line as used";
"don't one-shot it, design and test properly".

## What exists today (evidence)

- Settings: none for the owner. `config.sh` defaults, overridden by environment variables
  (`lib/models.py:91`: "a value already in the environment wins"). No settings file, no picks line.
- Markdown rendering: `--glow` exists on q (`bin/q:86`), see (`bin/see:110`), review
  (`bin/review:46`), lm gemini (`lib/gemini:126`). Missing on lm agent, lm gpt, lm opencode.
- Run header: one line, `lib/agent:1526-1528`. "check: none" is the `--check CMD` post-run
  command; with no `--check`, the footer's "passed" (`lib/agent:1388`) only means finished.
- Duplicate answer: the step stream prints every model text note as `  > ...` on stderr
  (`lib/agent:1310`, kind "note"), and `finish_output` prints the answer again on stdout
  (`lib/agent:1387`). The last note IS the answer.
- warm: one tier or one model per call; a name fragment works only when it matches one model.
  `warm -h --all` says default 2h in USAGE and 60m in a later row (both true, see #25).
- TUI library: `~/.claude/scripts/tui/` (fzf list-and-preview, tui_choose, tui_pick_many,
  tui_confirm, tui_read_tty, tuikit dialog and legend, smoke.sh, lint.py). Python in .venv has
  rich and tomllib, no textual or prompt_toolkit.

## #23 lm settings

Design:
1. **One schema, one store.** `lib/settings.toml` declares each setting once: key, type
   (choice, bool, text, number, duration, list), choices or a choices command, the flag that
   overrides it, the env var, which tools read it, a one-line meaning, the built-in default.
   The owner's values live in `~/.config/lm/settings.toml` (beside `~/.config/lm/net`).
2. **Precedence:** flag > env var > settings file > built-in default. One resolver,
   `lib/settings.py`, used by Python tools directly and by shell tools through
   `settings.py export <tool>`, which prints assignments only for vars not already set, so an
   env var still beats the file.
3. **Picks line.** Every model-running command prints one dim stderr line before the run, TTY or
   LM_PROGRESS only: the resolved values that differ from the built-in default, each tagged
   with where it came from, e.g. `model small · glow on (settings) · effort high (flag)`.
   Never on stdout, never under --json.
4. **Rendering setting:** `render = raw | glow` per tool (q, gemini, gpt, agent, opencode run,
   see, review), with `--glow` and a new `--raw` as the flag pair. lm agent and lm gpt gain
   `--glow`.
5. **First keys** (the rest come from the flag inventory): default model per tool and per
   family class (local small/big/code, gemini, gpt), effort, timeout, render, lm agent tools
   (web, skills, think, ask, child model), warm lease length.
6. `lm settings` non-interactive verbs: `list`, `get KEY`, `set KEY VALUE` (validated against
   the schema), `reset KEY|all`, `path`. Bare `lm settings` on a TTY opens the TUI.

Acceptance:
- A1 Every flag a tool parses that takes a value or toggles behaviour has a schema row, or sits
  on a named exempt list (-h, --json, --all, verbs). Contract test fails on a planted flag.
- A2 Every schema row names a flag the tool really parses. Contract test fails on a planted row.
- A3 For one setting per tool: file value used; env beats file; flag beats both. Tested.
- A4 The picks line shows on a TTY run, tags settings and flag sources, absent under --json
  and when stdout is piped with stderr not a TTY.
- A5 `lm settings set` refuses a value outside the schema and names the valid ones.

## #24 run header and footer

Target shape (lm agent; same two lines for lm q, gemini, gpt, opencode run):

```
☁ gemini-4-hydrogen  ⊘ read-only  ⏱ 10m
  ⚒ read grep glob sub-agents ask  ▸ ~/Code/local-models  # 4c06
```

Every field carries a glyph instead of a word label (owner, bfb comments on this plan,
2026-12-07: "Icon, everywhere"). The model name is coloured by its family, two shades:

- The glyph and the family part of the name (`gemini`) take the family colour; the variant
  (`-4-hydrogen`) takes a lighter or darker shade of the same hue, so family reads first.
- The glyph says where it runs: `●` local warm (family colour, bright), `○` local cold (family
  colour, dim; a load is needed), `☁` external. The provider is implied by the family colour,
  so the words "google" and "external" go.
- Every other glyph is coloured one step dimmer than the text it labels, never the same weight.
- Glyphs fall back to ASCII (`*`, `o`, `^`, `T`, `>`, `#`) when the locale is not UTF-8 or
  `LM_ASCII=1`.
- "check" shows only when `--check` was given, as `✓ <cmd>`.
- Time cap as `⏱ 10m` (human duration, not "cap 600s").
- Run id shortened to its last segment in the header; the full id stays in the footer.
- Footer: `finished` instead of `passed` when no --check ran.
- The duplicate answer: hold the latest text note; print it only when a later step follows, and
  drop it if it equals the final answer.
- Paths shown with `~`.

### The terminal style standard (lands as `docs/terminal-style.md`)

One table every lm tool reads from `lib/style.py` (Python) and `bin/_lib.sh` (shell), so a glyph
or colour is defined once. The contract test in #22 fails when a tool prints a label word where
the standard has a glyph, or defines its own colour code.

| Meaning | Glyph | ASCII | Colour |
|---|---|---|---|
| local, warm | `●` | `*` | family, bright |
| local, cold | `○` | `o` | family, dim |
| external | `☁` | `^` | family |
| read-only | `⊘` | `RO` | dim |
| can edit | `✎` | `RW` | yellow |
| time cap | `⏱` | `T` | dim |
| tools | `⚒` | `+` | dim |
| folder | `▸` | `>` | dim |
| run id | `#` | `#` | dim |
| check given | `✓` | `v` | dim; green or red in the footer |
| web on | `⌁` | `w` | dim |

Family colours (256-colour, with a bright and a dim shade each): gemini blue, gpt green,
qwen violet, gemma teal, llama orange, deepseek cyan, other grey. Exact codes are picked in the
build by rendering every family on a dark and a light background and reading the screenshot.

### Acceptance for #24

Written in the format every section of this plan now uses: ID, the state it covers, the command
that exercises it, and the line that passes. Each is a check a person can run in under a minute.

| ID | State | Run | Passes when |
|---|---|---|---|
| B1 | any run, 100-column terminal | `lm agent run -m neon "hi"` | header is exactly two lines, neither wraps |
| B2 | local model warm | `warm on small 5m`, then `lm agent run -m small "hi"` | first glyph is `●` in the gemma colour |
| B3 | local model cold | `warm off all`, then the same run | first glyph is `○`, dim |
| B4 | external model | `lm agent run -m hydrogen "hi"` | first glyph is `☁` in the gemini colour; no word "google" or "external" |
| B5 | family shading | the B4 run | `gemini` and `-4-hydrogen` carry two different shades of one hue (read from the ANSI capture) |
| B6 | glyphs everywhere | every header and footer of lm q, gemini, gpt, agent, opencode run | no label word from the standard's Meaning column appears in place of its glyph |
| B7 | glyph weight | the B4 run, ANSI capture | every glyph's colour is dimmer than the text beside it |
| B8 | ASCII fallback | `LC_ALL=C lm agent run -m neon "hi"` and `LM_ASCII=1` | only ASCII characters in the header |
| B9 | answer once | any TTY run | the answer text appears once on screen |
| B10 | no --check | the B1 run | footer says `finished`, no `check` field in the header |
| B11 | with --check | `lm agent run --check "true" ...` and `--check "false"` | header shows `✓ true`; footer says passed, then failed |
| B12 | dark and light | B4 on a dark and a light terminal profile, screenshots read | every glyph and name legible on both |

## #25 warm families and lists

- `warm on small code 1h`, `warm on qwen gemma 30m`: every word that is not a duration is a
  model, tier or family. A family is a name fragment; it loads every installed model it names
  only with `--all-matches`, otherwise it lists the matches and asks for one (an accidental
  `warm on qwen` must not load 60 GB).
- Before loading several, sum their sizes against free memory and refuse with the numbers when
  they do not fit (the existing exit 14 low_memory).
- `warm off` takes the same lists.
- The 2h vs 60m lines are both true (small uses `WARM_KEEP_ALIVE=2h`, `config.sh:16`; other
  tiers use `DEFAULT_LEASE=60m`, `bin/warm:27`), but the help reads as a contradiction. Say
  it in one row: "default lease: small 2h, other models 60m".

Acceptance:
- C1 Two tiers in one call both load, one lease each.
- C2 An ambiguous family lists its matches and loads nothing without --all-matches.
- C3 A set that does not fit is refused before any load, with sizes shown.

## #26 the -i form (after #23)

Built on the gcc TUI library, not a new framework: the fzf list-and-preview shape
(`tui/new-screen.sh`). Rows are the command's settings with their current value and source;
the preview pane holds the meaning and valid values. Enter edits the row by its type: a choice
opens `tui_choose`, a bool toggles in place, a list opens `tui_pick_many`, text and numbers use
`tui_read_tty`. `r` runs the command with the edited values passed as flags (so the picks line
shows them as flag picks), `s` saves them to settings, `esc` leaves without running.
`lm settings` with no args is the same screen over every setting, grouped by tool.

Design and test steps: mock the two screens as text frames first and check them with the owner
only if a taste call is open; build with `new-screen.sh`; `lint.py`; `smoke.sh` for each screen
and with `--keys` for each edit path; headless fallback (no TTY) prints why and exits 2.

Acceptance:
- D1 `lm q -i "hi"` shows q's settings, editing model and running uses the edited model.
- D2 Every row type edits correctly (choice, bool, list, text), smoke-tested by keys.
- D3 No TTY: refuses with a one-line reason, never hangs.

## #21, #22 help

Pending the inventory. Shape so far: fix the shared renderer (rows never wrap: the meaning
column truncates to the terminal width or moves under the flag on narrow terminals, one list
format per screen, a fixed section order), move hand-written help (lm agent) onto it, write
`docs/help-guidelines.md`, and a contract test per tool in the vg style.

## Build order

#24 header (small, self-contained) → #21 renderer + guidelines → #22 contract tests →
#23 settings (needs the flag inventory from #22) → #25 warm → #26 -i form. Each slice: build,
its tests, `scripts/verify.sh`, commit, push. A /bloop validator pass on #23 and #26.

## Open calls (owner)

None blocking. Defaults applied: TUI on the gcc fzf library rather than a new Python TUI
framework; settings file in `~/.config/lm/settings.toml`; ambiguous family loads nothing
without `--all-matches`.
