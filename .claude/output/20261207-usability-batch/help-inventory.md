# Help-text inventory for the lm suite

Read-only audit, 2026-12-07. No repo file was edited. Everything below cites either a source `file:line` or a capture `file:line`.

## 0. What was captured and how

Captures live in `/Users/alcatraz627/Code/local-models/.claude/output/20261207-usability-batch/help-captures/`.

- `lm-<tool>.txt` and `lm-<tool>.ansi.txt`: `lm <tool> -h` then `lm <tool> -h --all`, both in one file. Plain files ran with `NO_COLOR=1` and a piped stdout. ANSI files ran inside a pty (`script -q /dev/null`), because every shell renderer gates colour on `[ -t 1 ]` (`bin/_lib.sh:43-47`); `FORCE_COLOR` is honoured nowhere (rg over bin/ and lib/ finds no read of it). `lm.txt` is `lm -h`.
- `q.txt`, `see.txt`, `review.txt`, `warm.txt`: the PATH tools (`q -h`, `see -h` ...), same two variants.
- `bare-<name>.txt` and `.ansi.txt`: the no-argument print, only where bare invocation prints help or a read-only listing. Files: `bare-lm`, `bare-lm-more`, `bare-lm-models`, `bare-lm-status`, `bare-lm-examples`, `bare-lm-help`, `bare-lm-help-ask`, `bare-lm-help-count`, `bare-lm-doctor`, `bare-lm-timeline`, `bare-lm-last`, `bare-lm-how`, `bare-lm-find`, `bare-lm-cmd`, `bare-lm-read`, `bare-lm-diff`, `bare-lm-doc`, `bare-lm-ask`, `bare-lm-imagine`, `bare-lm-hear`, `bare-lm-fleet`, `bare-lm-gemini`, `bare-lm-gpt`, `bare-lm-rag`, `bare-lm-ui-verify`, `bare-lm-agent`, `bare-lm-bench`, `bare-lm-probe`, `bare-q`, `bare-see`, `bare-warm`, plus `bare-lm-net-help` and `bare-lm-studio-help` (the output of `lm net help` and `lm studio help`, which differ from their `-h`).
- Bare invocation SKIPPED because it would run something: `lm fast` (loads the small model), `lm again` (re-asks a model), `lm review` / `review` (reviews the diff on a model), `lm opencode` (starts opencode), `lm studio` (starts a server and opens a browser), `lm net` (opens network state), `lm index` (builds an index), `lm research` (bare run goes to the argument parser, not shown to print help). No model, network call or long job was started at any point.
- Tools reachable as `lm <tool>` (from `bin/lm:714-851` and `lm -h`, `lm more`): front-door verbs `ask cmd read diff doc again find fast status how help more models doctor timeline last examples capabilities`; tools `q imagine hear see review probe fleet index gemini research gpt ui-verify rag bench opencode agent studio net warm`. PATH tools: `q see review warm` (`lm doctor` checks exactly `lm q warm see review`, `bin/lm:319`). `imagine` and `hear` are NOT on PATH, only `lm imagine` and `lm hear`. Note `lm -h --all` is byte-identical to `lm -h` (`lm.txt:1-24` vs the second variant); the front door has no hidden rows.

## 1. Table: tool, renderer, defects

Defect codes are the class letters of section 2.

| Tool | Renderer (file:line) | Defects seen |
|---|---|---|
| `lm` (front door) | `lib/verbs.py:102-112` screen_front, rows via `row()` `lib/verbs.py:55-67`; footer text `lib/verbs.toml:31` | B1 wraps at `lm.txt:10-11`, `:13-14`, `:20-21`, `:22-23`; D4 help-job list differs from `lm help`; E6 no `--version`, `--capabilities`, `ask`, `studio`, `hear` |
| `lm more` (overview) | `lib/verbs.py:115-131` screen_more, fixed `ljust(22)` and `ljust(43)`; data `lib/verbs.toml:27-50` | B2 nine lines over 100 columns; B5 omits `hear` and `studio`; D5 `warm on` called a pin; A1 title text; C-none |
| `lm more -h`, `lm how -h`, `lm help -h`, `lm status -h`, `lm doctor -h`, `lm timeline -h`, `lm last -h`, `lm find -h`, `lm fast -h`, `lm again -h`, `lm ask -h`, `lm cmd -h`, `lm read -h`, `lm diff -h`, `lm doc -h`, `lm examples -h`, `lm capabilities -h`, `lm models -h` | `bin/lm:615-715` verb_help (rows via `_cmd`/`_note` in `bin/_lib.sh:76-112`) | A3 only a USAGE section, never EXAMPLES; B1 wraps; B3 blank-continuation line in `lm cmd` (`lm-cmd.txt:7-8`); D3 tool lists disagree; `lm more -h` is a one-row page that restates the verb (`lm-more.txt:4-5`) |
| `lm help` (index), `lm help <job>`, `lm opencode`, `lm studio`, `lm net`, `lm gemini` topic pages (`lm help gemini`) | `bin/lm:27-36` help_job, `lib/verbs.py:134-168` screen_help, rows `w=44`; data `lib/verbs.toml:149-1260` | A3 section is START, not USAGE/EXAMPLES; A1 title form `lm help <x>`; B1 every row wraps (53-column description); B6 label over 44 pushes the description to its own line (`lm-opencode.txt:9-10`); H1/H2 hides the real command list; D2 `lm help imagine` says 1-2 minutes |
| `q` | `bin/q:43-102` show_help; `list_intents` `bin/q:30-41`; footer `bin/_lib.sh:60-65` | C1 USAGE rows and examples interleaved after EXAMPLES in `--all`; B1/B7 wraps; G DEFAULTS wall; E1 `restart` and `--` undocumented; jargon "Tier W" |
| `see` | `bin/see:59-117` show_help | C1; B1; E2 `history --json`, `--` undocumented; G NOTES 4 lines |
| `review` | `bin/review:26-50` show_help; no `_more`, no `--all` | B1; E3 `history`, `show N` subcommands undocumented; `-h --all` is the same text as `-h` |
| `warm` | `bin/warm:225-248` inline in the dispatcher | C1; D1 the 2h-versus-60m contradiction; B1; G NOTES 5 lines |
| `lm imagine` | `bin/imagine:131-178` show_help | C1; A1 header says `imagine` not `lm imagine`; B3 trailing-space and blank lines (`lm-imagine.txt:12`, `:50`); D2; E4 `history --json`; mixes `lm imagine` and `imagine` (`lm-imagine.txt:52`) |
| `lm hear` | `bin/hear:12-46` show_help | A1 header has three spaces and no dash; A3 topic headings, heading text coloured as one yellow run; C2 footer overstates; E5 `voices` verb and `--as voices` undocumented |
| `lm gemini` | `lib/gemini:96-132` show_help | C1; B1; E7 `--all` and `--discover` and `models discover` undocumented; G option rows of 3-4 lines |
| `lm gpt` | `lib/gpt:33-57` show_help | B2 line 3 is a 118-column unwrapped line (`lm-gpt.txt:3`); C1; E7 `--all` undocumented, `--discover` only under `--all` |
| `lm fleet` | `lib/fleet:31-56` show_help; no `_more` | A3 OPTIONS comes before EXAMPLES (`lm-fleet.txt:11` vs `:23`); A1 header `fleet`; B1/B7 `#` continuation lines (`:25-30`); `--all` meaningless |
| `lm ui-verify` | `lib/ui-verify:33-58` show_help; no `_more` | B3 blank continuation lines (`lm-ui-verify.txt:12`, `:48`); B6 two-line rows (`:5-8`); `-h, --help` listed as an option row |
| `lm rag` | `lib/rag:31-52` show_help; no `_more` | B4 misaligned row (`lm-rag.txt:5`); B3 blank lines (`:12`, `:14`); B2 NOTES 119 columns (`:26`); `-h` listed as an option row |
| `lm index` | `lib/repo-index:112-121` inline | A1 header `index`; A3 USAGE + NOTES only |
| `lm research` | `lib/research:879-929` HELP string + `help_text()` | A1 colon title; A2 no colour at all; A3 USAGE, OPTIONS, NOTES with a different column (16); G NOTES 18 lines; E8 `--no-fallthrough` undocumented |
| `lm agent` | `lib/agent:1215-1240` `usage()` | A1 no separator; A2 yellow title only, colour gated on stderr (`lib/agent:98`), leaks escapes into a redirected stdout; A3 no headings; G 15-line prose block; blank trailing line; bare `lm agent` prints usage to stdout with exit 2 |
| `lm probe` | `bin/probe:96-105` inline print in Python | A2 no colour; A3 no headings; A1 header is a usage line; flags thin |
| `lm bench` | `scripts/bench.py:81-86` argparse | A1/A2 argparse format and palette; B-none; flags have no help text (`lm-bench.txt:11-14`) |
| `lm net` | `-h`: `bin/lm:822` to help_job (registry); `lm net help`: `lib/lmnet.py:798-855` | H1 `-h` shows 6 rows while the real help lists 16 commands; B2 104-108 column lines in the real help (`bare-lm-net-help.txt:19`, `:39-42`) |
| `lm studio` | `-h`: `bin/lm:820` to help_job; `lm studio help`: `imagine-kit/kit.py:2143` | H2 real help names the command `./imagine` and its header `imagine:` (`bare-lm-studio-help.txt:2`, `:5`); B2 (`:23`, `:37`) |
| `lm opencode` | `bin/lm:764` to help_job | H3 shows five examples, no flag list; B1/B6 |
| `lm models` (default print) | `bin/lm:365-440` lm_models | F1 mixed list formats; B2 152-column line |
| `lm status` (default print) | `bin/lm:230-272` | F2 third model-table format |
| `lm examples` (default print) | `bin/lm:66-165`, `_help_row $C 53` | B1; D6 repeats; B4 multibyte misalignment; A3 colon section titles |

## 2. Defect classes, every instance

### A. Inconsistent identity: titles, colour, sections

**A1. Title line has at least seven forms.** Shared shape is a bold-cyan name, a dim em-dash separator and a summary (`bin/q:44`, `bin/see:60`, etc.). The exceptions:
- `lm hear   turn speech into text ...`: three spaces, no separator (`lm-hear.txt:2`, source `bin/hear:13`).
- `lm research: answer a question ...`: colon (`lm-research.txt:2`, source `lib/research:879`).
- `lm agent a model as a read-only agent ...`: just a space, name in plain yellow (`lm-agent.txt:2`, source `lib/agent:1217`).
- `probe <model> [--out PATH]   check whether ...`: a usage line as the title, no tool name styling (`lm-probe.txt:2`, source `bin/probe:97`).
- `lm help opencode ...`, `lm help studio ...`, `lm help net ...`: separator form but the title names the help page, not the command (`lm-opencode.txt:2`, `lm-studio.txt:2`, `lm-net.txt:2`).
- Bare tool name although the user typed `lm <tool>`: `imagine` (`lm-imagine.txt:2`, `bin/imagine:133`), `fleet` (`lm-fleet.txt:2`, `lib/fleet:32`), `index` (`lm-index.txt:2`, `lib/repo-index:113`), `warm`, `q`, `see`, `review` (correct for PATH tools only).
- argparse block for `lm bench` (`lm-bench.txt:2-14`).
- `lm studio help` titles itself `imagine: ...` and shows `./imagine` as the command (`bare-lm-studio-help.txt:2`, `:5-11`, source `imagine-kit/kit.py:2143-2153`).

**A2. Colour is applied by different rules.** From `*.ansi.txt` (SGR scan of each file):
- Shared palette (`bin/_lib.sh:43-47`): title name bold cyan (`1;36`), description dim (`2`), section headings bold yellow (`1;33`), `_cmd` labels cyan (`36`), `_opt` labels green (`32`), example `$` dim and the example command in the default colour.
- `lm help <job>`, `lm opencode -h`, `lm studio -h`, `lm net -h` use `row()` which colours EVERY row label cyan, including example commands (`lib/verbs.py:55-67`, `:160`). In a tool's own `-h` the same kind of example command is uncoloured (`bin/_lib.sh:93-104`). So the same `lm imagine refine 12 "warmer light"` is cyan on `lm help imagine` and plain on `lm imagine -h`.
- `lm agent -h`: only the title, in plain yellow `33`; the rows and prose have no colour (`lm-agent.ansi.txt`, source `lib/agent:98-99`). It decides colour from `sys.stderr.isatty()` although it prints to stdout, so `lm agent -h > file` run in an interactive terminal writes 4 escape bytes into the file (reproduced: ESC count 4 for agent, 0 for `lm warm -h`).
- `lm research -h`, `lm probe -h`: no escape bytes at all in a pty (`lm-research.ansi.txt`, `lm-probe.ansi.txt`).
- `lm bench -h`: argparse's own palette (`1;34`, `1;35`, `1;32`, `1;36`, `33`), unlike every other tool.
- `lm hear -h`: the whole section heading including its descriptive tail is yellow, e.g. `SPEAK  into this Mac's microphone` (`bin/hear:14`), where every other tool colours only a one-word heading.
- `lm gpt -h` line 3 is dim prose directly under the title (`lm-gpt.txt:3`); `lm research -h` has a plain, uncoloured second line (`lm-research.txt:3`); no other tool has a second title line.

**A3. Section names and order differ.**
- Standard: USAGE, EXAMPLES, OPTIONS, NOTES (`see`, `gemini`, `gpt`, `review`, `imagine`, `rag`, `ui-verify`).
- `warm`: USAGE, EXAMPLES, NOTES, no OPTIONS (`warm.txt:4-50`).
- `fleet`: USAGE, OPTIONS, EXAMPLES (`lm-fleet.txt:4`, `:11`, `:23`). Every sibling puts EXAMPLES before OPTIONS.
- `imagine`: adds MODELS between OPTIONS and NOTES (`lm-imagine.txt:71`).
- `q --all`: adds INTENTS, DEFAULTS, CONFIGURATION (`q.txt:105`, `:128`, `:134`).
- `hear`: topic headings (SPEAK, TRANSCRIBE, UNDERSTAND, CHECK, PAST RUNS) then OPTIONS (`lm-hear.txt:4-30`).
- `index`: USAGE and NOTES only. `research`: USAGE, OPTIONS, NOTES with no EXAMPLES. `agent`, `probe`: no headings.
- All `lm <verb> -h` (timeline, last, find, status, models, doctor, ...): only USAGE (`bin/lm:638`), and `lm cmd -h` puts an example under USAGE (`lm-cmd.txt:7`).
- Registry job pages: START only (`lm-opencode.txt:4`, `lm-studio.txt:4`, `lm-net.txt:4`), no USAGE.
- `lm examples`: section titles with a colon and the tool name, such as `THE DAILY JOBS: lm` (`bin/lm:71`), and no `$` prefix on rows, unlike every `-h` EXAMPLES block.

### B. Wrapping, width, alignment

**B1. Rows wrap onto a second line (shared renderer).** The wrap width is fixed at 100 columns, and the label column is 32 (`_cmd`, `_opt`, `bin/_lib.sh:91-92`) so a description gets 65 characters (`bin/_lib.sh:79`). Instances in the default `-h` (first variant) of each capture:
- `lm.txt:10-11`, `:13-14`, `:20-21`, `:22-23`.
- `warm.txt:5-6` ("default is" then `2h` alone on the next line), `:12-13`.
- `q.txt:6-7`, `:8-10`, `:12-13`, `:20-21`.
- `see.txt:5-6`, `:7-8`, `:16-17`, `:20-22`.
- `review.txt:13-14`, `:16-17`.
- `lm-imagine.txt:13-14` and `:17-19`; `lm-gemini.txt:7-8`, `:9-10`; `lm-fleet.txt:25-30`.
- Registry pages use label width 44, so description width is 53 and nearly every row wraps: `lm-opencode.txt:5-14` (all five rows), `lm-net.txt:5-16` (five of six rows), `lm-studio.txt:6-7`, `bare-lm-help.txt:8-9` and every row of `bare-lm-help-ask.txt:6-9`.
- Verb pages: `lm-timeline.txt:5-6`, `lm-models.txt:7-8`, `:9-10`, `lm-how.txt:5-10`, `lm-read.txt:5-6`, `lm-diff.txt:5-6`, `lm-again.txt:5-6`, `lm-help.txt:6-7`, `lm-status.txt:5-6`, `lm-cmd.txt:5-6`, `lm-ask.txt:5-6`.

**B2. Lines wider than 100 columns (no wrapping at all).**
- `lm more` overview rows are never wrapped: `bare-lm-more.txt:11` (128), `:12` (127), `:16` (121), `:17` (101), `:22` (118), `:24` (136), `:42` (122), `:44` (110). Cause: fixed `ljust(22)` with no `wrap()` call, `lib/verbs.py:121`; examples `ljust(43)` `:125`; footer `lib/verbs.toml:46-50`.
- `lm gpt -h` line 3: 118 columns (`lm-gpt.txt:3`, `:21`; source `lib/gpt:35` is a bare `printf`).
- `lm rag -h` NOTES: 119 columns (`lm-rag.txt:26`, `:55`; source `lib/rag:49` is a bare `printf`).
- `lm models`: tiers line 152 columns (`bare-lm-models.txt:10`), tail line 115 (`:19`).
- `lm net help`: 104-108 columns (`bare-lm-net-help.txt:19`, `:39`, `:40`, `:42`).
- `lm studio help`: 101 and 110 columns (`bare-lm-studio-help.txt:23`, `:37`).

**B3. Blank or whitespace-only continuation lines.** An example with an empty description prints its command and then a line of five spaces (`bin/_lib.sh:93-105`, called with `''`):
- `lm-cmd.txt:7-8` and `:17-18` (source `bin/lm:677`).
- `lm-ui-verify.txt:11-12`, `:47-48` (source `lib/ui-verify:39`).
- `lm-rag.txt:11-12`, `:13-14`, `:40-43` (source `lib/rag:39-40`).
- `lm-imagine.txt:12` (trailing spaces after the command, source `bin/imagine:141`) and `:49-50` (source `bin/imagine:152`).
- `bare-lm-more.txt:36`: `lm imagine --enhance "a cozy reading nook"` has an empty description (source `lib/verbs.toml:41`).

**B4. Multi-byte characters misalign the description column.** `printf '%-*s'` under macOS bash 3.2 pads by bytes, so a label holding `…` or similar is two columns short: `lm-rag.txt:5` (`lm rag index <dir|file.md>…` starts its description two columns left of every other row), and `bare-lm-examples.txt:26` (`q --format SCHEMA "classify: …"`, source `bin/lm:90`; its description starts at column 54 while the rows above and below start at 56, measured). Same bug class in `bin/_lib.sh:86`, `:101`.

**B5. Registry rows omitted from the listing.** `lm more` does not list `hear` or `studio` even though both have `more_label` rows (`lib/verbs.toml:834`, `:996`; `more_order` `lib/verbs.toml:35` omits them). `lm -h` footer "everything else: ..." also omits `hear` and `studio` (`lib/verbs.toml:474`).

**B6. Label over the label width pushes the description to its own line.** `_help_row` and `row()` print the label alone and the description on the next line when `len(label) > w` (`bin/_lib.sh:82-84`, `lib/verbs.py:61-63`). Instances: `lm-opencode.txt:9-10` (45-character label against width 44), `lm-opencode.txt:11-12`, `lm-studio.txt:6-7`, `lm-ui-verify.txt:5-8`, `lm-agent.txt:4-6` (hand-wrapped), `bare-lm-help-ask.txt:9` family. Example rows do the same at 44 (`bin/_lib.sh:97-100`): `see.txt:16-17`, `q.txt:20-21`, `lm-fleet.txt:25-30`, `lm-imagine.txt:13-14`, `:17-19`.

**B7. Example comments get a 51-character column.** `_ex` fixes the comment column at 49 so `avail = 100 - 49` (`bin/_lib.sh:95`); most example comments longer than that wrap under a 49-space indent: `warm.txt:12-13`, `q.txt:20-21`, `review.txt:13-14`, `:16-17`, `see.txt:21-22`, `lm-fleet.txt:29-30`.

### C. The `--all` mechanism

**C1. Hidden rows are appended to the section that is open, so USAGE rows land in EXAMPLES.** `_more` only toggles hiding (`bin/_lib.sh:59`); the hidden rows are written in source order after the visible EXAMPLES block, with no heading. Instances: `warm.txt:31-44` (the `warm on [model] [time]`, `warm off [tier|model|all]`, `warm status --json`, `warm on ... --json` and `warm restart` rows sit directly under the `$ warm on code 4h` example, with `$` examples interleaved), `q.txt:47-61`, `see.txt:49-77`, `lm-gemini.txt:39-46`, `lm-gpt.txt:33`, `lm-imagine.txt:43-52`. Sources: `bin/warm:235-243`, `bin/q:57-69`, `bin/see:74-103`, `lib/gemini:109-115`, `lib/gpt:45-46`, `bin/imagine:146-152`.

**C2. The footer overstates and miscounts.** "shows the other N rows (every flag, the rest of the examples)" is one fixed sentence (`bin/_lib.sh:63`). `lm hear -h` hides only three NOTES lines but the footer still says "every flag, the rest of the examples" (`lm-hear.txt:36`, source `bin/hear:40`). `lm gpt -h` hides one usage row plus OPTIONS and NOTES; the number counts rows, not sections.

**C3. Tools that accept `--all` but have nothing behind it, or reject the concept.** `lm -h --all`, `lm fleet -h --all`, `lm review -h --all` (`review.txt:36-71`, same text as `:1-35`), `lm rag`, `lm ui-verify`, `lm index`, `lm research`, `lm agent`, `lm probe` print the same text; no footer tells the reader there is nothing more. Meanwhile `--all` in `q`, `see`, `gemini`, `gpt` is also a history-scope flag (`bin/q:305`, `lib/gemini:220`, `lib/gpt:100`), so `-h --all` means two different things in one suite.

### D. Contradictions

**D1. warm default lease: 2h versus 60m.** `warm.txt:5-6` says "default is 2h" (source `bin/warm:229`, which prints `$WARM_KEEP_ALIVE`, set at `config.sh:16` to `2h`). `warm.txt:31` says "default 60m" (source `bin/warm:236`, `DEFAULT_LEASE="60m"` at `bin/warm:27`). Both are real, for different commands: bare `warm on` or `warm on 1h` uses the small model with `WARM_KEEP_ALIVE` (`bin/warm:153`, `:162-166`), while `warm on MODEL` with no time uses `DEFAULT_LEASE` (`bin/warm:157`, `:175`). The help never says which command each default belongs to. The same rule is in a code comment only (`lib/lmnet.py:51-53`, 120 minutes for small, 60 for others). `lm fast 1h` adds a third default of 1h (`bin/lm:694`, `:738`).

**D2. Image time.** `lm imagine -h` says "flux2 takes 10-20 seconds" (`lm-imagine.txt:5`, `bin/imagine:135`); `lm help imagine` says "about 1-2 minutes with the default model" (`lib/verbs.toml:823`); `lm studio` metadata says "10 to 30 per image" (`lib/verbs.toml:1003`); `lm examples` says "10-20 s" (`bin/lm:135`).

**D3. Which tools the timeline covers.** `lm timeline -h` lists q, see, imagine, fleet, gemini, hear, gpt, agent, opencode (`bin/lm:644`, `:647`). `lm more` lists the same without `hear` (`lib/verbs.toml:1051`; `bare-lm-more.txt:24`). `lm find` error says "q, see, gemini, gpt, agent, opencode or imagine" (`bin/lm:604`). `lm examples` says "q, see, imagine, fleet, gemini" (`bin/lm:160`).

**D4. `lm help` job list.** The front door lists "ask, cmd, doc, read, diff, count, again, find, web, fast, failed" (`lib/verbs.toml:446`, `lm.txt:20-21`); `lm help` and `lm help -h` list the same plus `status` (`bin/lm:674`, `lib/verbs.toml:32`; `lm-help.txt:6-7`).

**D5. "pin".** `lm more` says `lm warm on` will "pin the small model" (`lib/verbs.toml:44`; `bare-lm-more.txt:39`) while `warm on` takes a 2h lease and only `forever` pins (`warm.txt:31-32`, project rule 1 in `CLAUDE.md`).

**D6. Tool help that is not tool help.** `lm help` says "Tool help: lm help q|see|imagine|review|warm|probe|ui-verify|index|bench" (`lib/verbs.toml:33`; `bare-lm-help.txt:18`). `help_job` routes only `q see warm probe ui-verify index bench` to the tool's own `-h` (`bin/lm:27-34`). `lm help imagine` and `lm help review` show a three-row registry page instead (output of `lm help imagine`: three rows; see also `lm more` footer `lib/verbs.toml:47`, which says per-command help exists "for q, see, imagine, review, warm, gemini, fleet").

**D7. The Gemini default differs by tool.** `lm gemini` and `lm research` default to hydrogen (`lm-gemini.txt:50`, `lm-research.txt:20`); `lm agent` defaults to neon (`lm-agent.txt:11`). Each page states its own default correctly, but `lm models` shows a single starred default for the Gemini lane (`bare-lm-models.txt:11`), so a reader cannot tell the agent differs.

**D8. Duplicate examples with different captions.** `lm examples` lists `git diff | q commit` twice (`bin/lm:85`, `:93`), `q summarize --file report.pdf` twice (`bin/lm:86`, `:96`), and `see --menubar "which app is focused?"` twice (`bin/lm:100`, `:114`), each with a different description.

### E. Flags and subcommands the parser accepts but help never mentions

- **E1 `q`:** `restart` (`bin/q:256`, help row says only `q on | off | status`, `q.txt:47`); `--` end-of-options (`bin/q:299`, undocumented).
- **E2 `see`:** `history --json` (`bin/see:180-182`); `--` (`bin/see:309`).
- **E3 `review`:** `review history` and `review show N` (`bin/review:78-97`); `--model` long form and `--` (`bin/review:54`, `:57`).
- **E4 `imagine`:** `history --json` (`bin/imagine:346-348`).
- **E5 `hear`:** the `voices` verb and `--as voices` (`lib/hear.py:462-464`, handled `:508-519`); `lm-hear.txt:28` lists `--as call` only "a call digest, an intent or a check".
- **E6 `lm` front door:** `--version|-V|version` (`bin/lm:847`), `--capabilities` (`bin/lm:722`, listed in neither `lm -h` nor `lm more`), `lm ask` (`bin/lm:726`), `lm timeline --tool gem|img` aliases (`bin/lm:461`).
- **E7 `gemini` and `gpt`:** `--all` (`lib/gemini:220`, `lib/gpt:100`) and `--discover` (`lib/gemini:225`, `:259` `models discover`; `lib/gpt:101` appears only as a hidden usage row `lm gpt models --discover`, `lm-gpt.txt:33`).
- **E8 `research`:** `--no-fallthrough` (`lib/research:1042`), not in the OPTIONS block (`lm-research.txt:12-25`).
- **E9 `opencode`, `net`, `studio`:** `-h` shows only a handful of examples. `lm net -h` shows 6 rows (`lm-net.txt:5-16`), while the parser takes also `devices`, `off`, `on`, `unmanage`, `forget`, `servers`, `remove`, `ping`, `read`, `diff`, `--port`, `--bind` (`lib/lmnet.py:805-830`). `lm studio -h` shows 4 rows and the real command list is under `lm studio help` (`kit.py:2143+`). `lm opencode -h` hides every flag; the env var `LM_OPENCODE_LEASE` (`bin/lm:803`) is documented nowhere in help.
- **E10 `bench`:** options have no help text (`lm-bench.txt:11-14`, `scripts/bench.py:83-86`), no defaults shown although `--timeout` defaults to 120 and `--repeat` to 1.

### F. Mixed list formats (`lm models`, `lm status`)

**F1. `lm models` prints four formats under one command** (`bare-lm-models.txt`):
1. Disk models as a table: `    name  size  tier`, with a `●` column and a header "models on disk" (`:2-9`, source `bin/lm:403-412`).
2. Tiers as one inline sentence with `=` and `·` separators (`:10`, source `bin/lm:413-414`).
3. Cloud lanes as inline space-separated names with a `*` default marker (`:11-12`, source `bin/lm:356-363`).
4. Image models as a second table with different columns (`id`, name, status prose) (`:13-18`, source `bin/lm:416-421`), which prints "0 GB, ready" for `gemini` and "not downloaded (0 of 0 GB)" for `gpt` (`:17-18`), nonsense for cloud rows.
Plus a dim tail naming `lm models --for TOOL` (`:19`). The disk table shows no header row, so column meaning is unlabelled.

**F2. `lm status` prints a fifth format.** Its "models on disk" table has id hash, size, age and "tier sweep" columns (`bare-lm-status.txt:8-14`), overlapping the `lm models` table with different columns and `tier <x>` versus bare `<x>`.

### G. Walls of prose over three lines

- `lm agent -h`: a 15-line unbroken paragraph block of rules, limits and exit codes (`lm-agent.txt:11-25`, source `lib/agent:1226-1239`).
- `lm research -h` NOTES: 18 lines (`lm-research.txt:27-45`, source `lib/research:879-921`).
- `lm q -h --all` DEFAULTS: 5 lines (`q.txt:128-132`), with `_note` text at `bin/q:98`.
- `warm -h --all` NOTES: 5 lines (`warm.txt:46-50`).
- `lm gpt -h --all` NOTES: 4 lines (`lm-gpt.txt:46-49`); `see -h --all` NOTES: 4 lines (`see.txt:114-116`); `lm gemini` `--timeout` row: 3 lines (`lm-gemini.txt:61-63`); `--direct | --cli` row: 4 lines (`:73-76`).
- Verb pages with 3-line notes: `lm-how.txt:11-13`, `lm-models.txt:11-13`, `lm-opencode.txt:16-18`.

### H. Help that is unreachable or points elsewhere

- **H1 `lm net`:** `-h` is intercepted at `bin/lm:822`; the full help is `lm net help` (`lib/lmnet.py:861`). Neither page tells you about the other.
- **H2 `lm studio`:** same split (`bin/lm:820` versus `imagine-kit/kit.py:2143`), and the second names its command `./imagine`.
- **H3 `lm opencode -h`:** shows only five lm-specific examples; opencode's own flags need `lm opencode run --help`, which no screen says (the sentence exists only in `lib/verbs.toml:944`, `inputs`, which is shown by `lm --capabilities`, not by `-h`).
- **H4 `lm help imagine` / `review`:** see D6.

### I. Jargon and phrasing for a human reader

- "Tier W warm toggle (= warm)" (`q.txt:47`, source `bin/q:58`); "envelope gate; optional content judge" (`bare-lm-more.txt:10`, `lib/verbs.toml:732`); "heavier MoE, on demand" (`bin/lm:83`).
- `lm agent -h` first row is a six-token wrapped usage line (`lm-agent.txt:4-6`) with no description.

## 3. How the renderer decides width

- Shell renderer: `HELP_W=100` is a fixed constant (`bin/_lib.sh:56`). Row description width is `HELP_W - w - 3`, floored at 30 (`bin/_lib.sh:79`); `_ex` uses `HELP_W - 49` (`bin/_lib.sh:95`); `_note` uses `HELP_W - 2` (`bin/_lib.sh:109`). The terminal width is never read: no `COLUMNS`, `tput cols`, `stty size`, `shutil.get_terminal_size` anywhere in bin/ or lib/ except the unrelated `lib/hear-screen:77`.
- Python renderer: `HELP_W = 100` duplicated (`lib/verbs.py:24`); `row()` `lib/verbs.py:55-67`, `note()` `:70-71`. The comment at `lib/verbs.py:56` says it mirrors `_help_row`, and indeed the width logic is a hand copy, with different label widths per screen (32 in front `lib/verbs.py:107`, `:110`; 22 in more `:121`; 44 in help `:140`, `:160`).
- Hand-written help ignores the constant: `lib/agent` (own string, lines about 95 columns), `lib/research` (`textwrap.wrap(..., 74)` at `lib/research:927` plus fixed text), `lib/lmnet.py` (`HELP`), `imagine-kit/kit.py`, `bin/probe`, `scripts/bench.py` (argparse chooses its own width from `COLUMNS`, default 80).
- Multi-byte labels are measured in bytes under bash 3.2 (B4).
- Colour switch: shell renderer `[ -t 1 ]` plus `NO_COLOR` and `TERM=dumb` (`bin/_lib.sh:43-47`); verbs.py gets colour only when the wrapper passes `--color` (`bin/lm:23`, `lib/verbs.py:989`); `lib/agent` checks stderr (`lib/agent:98`); `lib/research` checks stdout (`lib/research:847`); `lib/hear-screen` and the kit have their own.

## 4. Fix targets that cover the most classes

1. One shared help function (or one registry-driven renderer) used by every tool: fixes A1, A2, A3, B1, B3, B6, C1, C2, H3 at once. The registry `lib/verbs.toml` already has `usage`, `examples` and `inputs` per job but `screen_help` prints only `examples` (`lib/verbs.py:156-160`).
2. Make `--all` close each section before appending (print the hidden USAGE rows under USAGE), or drop `--all` and let each section expand in place.
3. Read `COLUMNS` (cap at 100) in both renderers, and wrap `lm more` and the unwrapped `printf` notes.
4. Fix the contradictions D1 to D6 at their source strings, since each is a single line.
