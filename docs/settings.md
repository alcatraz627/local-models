---
reader: the owner changing a default, or someone adding a flag to an lm tool
---

# Settings: a flag made permanent

Every flag that expresses a preference has a setting, and every setting has a flag that wins for one call.
`lm settings` lists them, shows where each value comes from, and changes them.

## Which value wins

1. The flag typed on the call.
2. An environment variable (`LM_Q_EFFORT`, `GEMINI_MODEL`, and so on), so a script can still force a value.
3. The owner's file, `~/.config/lm/settings.toml` (`LM_SETTINGS_FILE` in `config.sh` moves it).
4. The default in `lib/settings.toml`, which is what the tool did before settings existed.

`config.sh` applies the file first, as environment variables, and only for variables nothing set. That is how
a tool sees the owner's value without any settings code of its own: it reads its variable, then parses its flags.

## Using it

```
lm settings                       every setting, its value and its source
lm settings list agent            one tool
lm settings set q.render glow     q prints its answers through glow
lm settings set agent.web on      lm agent may search the web on every run
lm settings reset q.render        back to the default
```

`set` checks the value against the schema and refuses one the setting does not take, naming the ones it does.
Model settings are checked the way `-m` checks them, so a typo lists the models that exist.

For any model setting `set` also says where the name comes from: on this Mac (size and path), a
cloud provider, or a download (size and the command to fetch it). The `models.*` settings accept a
name that will not run yet. On a terminal `set` asks before saving one; a script gets a warning and
the value is saved. A name that is not on this Mac is looked up at ollama.com or huggingface.co.

A number setting has a lowest value and no highest one; `q.max_ctx` takes whole numbers only.

## The -i form and the settings screen

`-i` on q, see, review, lm gemini, lm gpt, lm agent run and lm opencode opens a screen over that call:

```
lm q -i "hi"        q's settings, then run the call with the edits as flags
lm settings         every setting, grouped by tool, to change and save (a pipe still gets the list)
```

Each row shows the value the call would use and where it came from. Enter changes a row by its type:

| Row type | What enter does |
|---|---|
| yes or no | flips it in place |
| choice | opens a box with the choices |
| model | opens a box with the models on this Mac and in the cloud; type to narrow, or type another name |
| list of models (`agent.helpers`) | the same box, where tab marks several |
| number, length | opens a box that says what the setting takes |

The box sits over the screen. A refused value stays in it with the reason, and esc or ctrl-c closes
it with nothing changed. A typed model name, or one that will not run, is looked up and shown before
it is kept.

The keys on the screen:

| Key | Does |
|---|---|
| `r` | runs the call with each edited setting passed as its flag, so the picks line shows it as `(flag)` |
| `s` | saves the edits to the settings file, after a yes |
| `u`, `x` | put one row back, or drop every edit |
| escape | leaves without running; with edits showing it asks first |

With no terminal, `-i` says so in one line and exits 2.

How it is built:

1. `lib/settings-form` is the screen (fzf). `lib/modal.py` is the box, `lib/modelinfo.py` says where a model is.
2. Each step the screen asks is one word of `lib/settings_form.py`, so the logic runs without a terminal.
3. A tool starts the form with `lm_form` in `bin/_lib.sh` and needs no other change.

## The picks line

Before a model runs, a tool prints one dim line on stderr naming each value that differs from the default and
where it came from: `effort high (settings) · ⏱ 30s (flag)`. It shows on a terminal, or when a caller sets
`LM_PROGRESS`; never on stdout and never under `--json`. A tool that starts another says it once
(`LM_PICKS_SHOWN`). The settings that redefine a tier word (`models.big`) are not shown, because the header of the run
already names the model that runs.

## What is not a setting

A flag is exempt when it is input for one call (a file, a folder, a region, prompt text), a mode that picks the
job (`--ui`, `--ocr`, `--findings`), or a machine output selector. Each exempt flag sits in an `[[exempt]]` entry in
`lib/settings.toml` with its reason. A choice that has no flag for its automatic state (`q --route`, `--direct`)
is exempt too, because a standing choice could not be undone for one call.

Two limits worth knowing:

- `--raw` already means "no system prompt" in q, so q prints as it is with `--no-glow`. Every other tool takes
  `--no-glow` and `--raw`.
- A boolean setting can be turned off for one call only where the flag has a negation (`--no-web`,
  `--no-think`, `--stats`).

## Adding a flag

1. Add the row to `lib/settings.toml` (or an `[[exempt]]` entry with a reason).
2. Define its variable in `config.sh`, empty unless the tool already had a default there.
3. Read the variable in the tool as the starting value, before its flags are parsed.
4. Add the flag, and a negation if it is a boolean, to the tool's help.

`probe/fixtures/settings-contract.py` fails on a flag with no row, a row with no flag, a variable missing from
`config.sh`, a default that disagrees with `config.sh`, and a tool that ignores its variable.
