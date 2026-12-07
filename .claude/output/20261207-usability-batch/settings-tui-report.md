# #26 the -i form and the settings screen: build report

Status: built, verified and pushed to main in one commit (89adcd1). D1, D2 and D3 pass.

## What the owner can do now

- `lm q -i "hi"` (and the same on see, review, lm gemini, lm gpt, lm agent run, lm opencode) opens a screen of that tool's settings.
  Each row shows the value the call would use and where it came from. Enter edits by type: a choice or model opens a picker, a
  yes/no flips in place, a list of models (`agent.helpers`) marks several with tab, a number or length is typed.
- `r` runs the call with each edited setting passed as its flag, so the dim picks line shows it as `(flag)`.
  `s` saves the edits to the settings file after a yes. `u` puts a row back, `x` drops every edit, escape leaves without running
  (it asks first when edits are showing).
- bare `lm settings` on a terminal opens the same screen over every setting, grouped by tool. A pipe or `--json` still gets the list.
- With no terminal, `-i` prints one line and exits 2, for every tool.

## Frames (captured with smoke.sh, installed names, 100 columns)

q opened by `lm q -i hi`:

```
  lm q: no changes, r runs it as typed.           │ q.model
▌   model          small              default     │ ──────────────────────────────────────────────
▌   effort         low                default     │ value     small
▌   think          off                default     │ was       small (default)
▌   web            off                default     │ default   small
▌   diy            off                default     │
▌   stats          on                 default     │ ── WHAT IT DOES ──────────────────────────────
▌   max ctx        16000              default     │ the model q answers with
▌   timeout        0                  default     │
▌   render         raw                default     │ ── IT TAKES ──────────────────────────────────
                                                  │ a model name; enter lists the ones it runs
                                                  │ ── ON THE CALL ───────────────────────────────
                                                  │ -m  --model
                                                  │ LM_Q_MODEL
                                                  │ ── THE COMMAND ───────────────────────────────
                                                  │ lm q hi
──────────────────────────────────────────────────│
  enter change    u     put back  x     drop all  │
  r     run       s     save      esc   leave     │
```

A choice picker (enter on effort):

```
  q.effort                                        │ q.effort
  enter picks, esc leaves it as it is             │ ──────────────────────────────────────────────
▌ ●  low                                          │ value     low
▌    medium                                       │ was       low (default)
▌    high                                         │ default   low
                                                  │ ── WHAT IT DOES ──────────────────────────────
                                                  │ how hard q thinks: low is off, medium and high
                                                  │ turn thinking on
──────────────────────────────────────────────────│
  enter pick        esc   no change               │
```

After picking medium, then `s` (the save question is a box over the screen):

```
  lm q: 1 change, 1 not saved.                    │ q.effort
▌   effort         medium             edited      │ value     medium
▌   think          off                default     │ was       low (default)
▌   timeout        0              ╭─ Save these settings? ────╮ng on
▌   render         raw            │                           │
                                  │ q.effort: medium, was low │
                                  │ y save   n not yet        │
                                  ╰───────────────────────────╯
                                                  │ lm q --effort medium hi
```

A number typed (max ctx 60), the command line follows the edit:

```
  lm q: 1 change, 1 not saved.                    │ q.max_ctx
▌   max ctx        60                 edited      │ value     60
                                                  │ was       16000 (default)
                                                  │ lm q --max-ctx 60 hi
```

A list row, two models marked with tab in `lm agent run -i "a task"`:

```
  lm agent run: 1 change, 1 not saved.            │ agent.helpers
▌   helpers        neon,hydrogen      edited      │ value     neon,hydrogen
▌   timeout        10m                default     │ was       not set (default)
                                                  │ lm agent run --helpers neon,hydrogen 'a task'
```

`lm settings` (first 24 rows of 34; the heading rows are not edit targets):

```
  Nothing to save.                                     │ models.small
▌ MODEL CLASSES                                        │ ──────────────────────────────────────────────
▌   small          gemma4-e4b-warm    default          │ value     gemma4-e4b-warm
▌   big            gemma4:26b         default          │ was       gemma4-e4b-warm (default)
...
▌ Q                                                    │ ── NOTE ──────────────────────────────────────
▌   model          small              default          │ a tier word is defined here; q -m big uses this model
▌   effort         high               saved            │
```

## Acceptance

| Row | Result | Proof |
|---|---|---|
| D1 `lm q -i "hi"` shows q's settings; editing model and running uses the edited model | pass | `python3 probe/fixtures/settings-contract.py`, checks B8: the form is driven in tmux (`lm q -i hi`, enter, `j`, enter, `r`) and the stand-in model server records `POST /api/chat` with the big model. The picks line on that run reads `model big (flag)`. |
| D2 every row type edits correctly, by keys | pass (list: see below) | B8 to B11 press the keys in a real terminal and read the frame: choice (effort to high), bool (think toggles, `2 changes`), typed number (max ctx 8000), model picker (big), list (agent helpers, two marked), save (`s`, `y` writes `effort = "medium"` to the file, row says `saved`), run, leave with a box (`Leave without running?`, then `y` exits 0 and runs nothing), and the `lm settings` screen. B1 to B6 check the logic without a terminal: edits become flags, the typed flag is replaced, words after `--` are untouched, a bad choice, number or model is refused naming what works, and every bool and choice row of the seven tools edits to a flag its tool parses. |
| D3 no TTY refuses in one line, never hangs | pass | B7: each of q, see, review, gemini, gpt, agent run and opencode with `-i` and no terminal exits 2 with a single stderr line containing "needs a terminal" and no stdout, in under 15 s. Bare `lm settings` with no terminal prints the list. |

The settings contract now reads 528 checks, every one held (465 before).

Guard proofs (mutate, watch red, restore, watch green):

| Mutation | Result |
|---|---|
| `build_argv` stops stripping the typed flag | RED, 3 B1 checks (`['--model','code','-m','big','hi']`) |
| escape with edits leaves without asking | RED, B5 and B9 |
| `-i` row removed from q's help | RED in help-contract, 2 failures ("the parser accepts -i but neither -h nor -h --all names it") |

## Smoke and lint

- `python3 ~/.claude/scripts/tui/lint.py lib/settings-form lib/settings_form.py`: 2 files read, 0 findings.
- `smoke.sh -- lm q -i hi`, `lm see -i`, `lm review -i`, `lm gemini -i`, `lm gpt -i`, `lm opencode -i`, `lm agent run -i "a task"`, `lm settings`: each PASS (non-blank, no startup error).
- `smoke.sh --keys` PASS for: choice (`j Enter`, `j Enter`), bool (`j j Enter`), number (`j j j j Enter`, `8 0 0 0 Enter`), model (`Enter`, `j Enter`), run (`r`), save (`s`), leave (`Escape`), list (`Tab Tab Enter`), and the settings screen (8 `j`, `Enter`, `j j Enter`).
- Other contracts after the change: help-contract (45 screens, 49 pages, every rule held), lm-usage-contract.sh 115 ok 0 failed, verbs-drift 779/779 (after `scripts/gen-verbs.sh`), docs-index 92/92, agent-contract 39 of 39.

## How it is built

- `lib/settings-form`: the fzf screen on the owner's shape (list left, fixed preview right, legend footer, questions as boxes, place kept after an edit). It follows links to find its helper, refuses with one line when there is no terminal or no fzf.
- `lib/settings_form.py`: every step as one word (`init`, `rows`, `header`, `detail`, `values`, `kind`, `try`, `flow`, `finish`, `save --confirmed`, `argv`). The state lives in a temporary folder for one form. `build_argv` strips the typed flag for an edited row (and `--big`/`--code` for q's model) and puts the new flag after a leading `run` or `ask` word.
- `bin/_lib.sh`: `lm_wants_form` and `lm_form`; each shell tool adds one line near the start of its flag parsing. `lib/agent` imports `settings_form.run_form`. `bin/lm` handles opencode in the block that already applies its settings.
- One shared helper, not a copy per tool: the seven tools differ only by the rows the schema gives them.
- `-i` is documented in each tool's `-h`; the help contract lists it as a parsed flag for the seven specs, and the settings contract exempts it globally (a mode of the call, not a preference).

## Things you should know

- Hook nudge (surfaced as the rules ask): the env-access hook flagged the new `LM_FORM_STATE` read in `lib/settings_form.py`. It is a process-tree handoff for one form (like `LM_PICKS_SHOWN`), not a configurable value, so it is not in `config.sh`.
- A flag cannot say "unset": a row whose edited value is empty (gemini.effort, gpt.effort) offers only its choices, so a run cannot clear a standing value. Saving back to the default does remove the key.
- A bool is passed as `--no-x` only where the tool has that negation; every bool in the schema has one (B6 checks the bool rows of all seven tools).
- Another agent committed `agent.helpers` (type `models`) during this work; the form treats it as the list row type.
- Run through smoke.sh, tmux gives `python3` as the system 3.9, which has no `tomllib`. That broke `lm settings` and the picks line there (not the form, which sets Homebrew first like `config.sh`). I ran those smokes with `env PATH=/opt/homebrew/bin:...`. In your own terminal `python3` is Homebrew's. `lm agent run -i` now says "needs Python 3.11" instead of a traceback on the old one.
- The commit subject is 93 characters (the hook only noted it); not amended because it was already pushed.

## UNCONFIRMED

- Colour: smoke reads text only, so the amber `edited`, green `saved` and the dim source words are unverified here.
- The `lm opencode -i` run path (`r`) was not exercised against a real opencode; the contract checks its argument building (`run --gcc core ...`) and the screen opens.
- The `lm gemini -i` and `lm gpt -i` run paths and `lm see -i` / `lm review -i` run paths are covered by argument building and the shared `lm_form`; only q's run was driven end to end against the model stand-in.
- The `list` row type: the only list setting is `agent.helpers`; its picker and edit were driven, saving it was not.
- Terminals narrower than 100 columns: the legend fits at 100; at 80 it would be cut with `··`.

## Commit

- 89adcd1 -i opens a settings form over a call, and lm settings opens the same screen for every setting
