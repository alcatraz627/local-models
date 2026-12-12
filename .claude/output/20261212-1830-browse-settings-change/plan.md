# lm browse attributes and lm settings modals (session cache-lm-7a, 2026-12-12)

Owner, verbatim: "please update help and examples for all of these + run a [cut off] / lm browse -> Can you also show
the size and other attributes I may care about for the models, also is there some form of filtering by category that
can be available (iddeate on what categories make sense) / lm settings -> models.small prompt: can I see a tui list of
options to pick from and also the input within that? + validate the id before saving it please, warn me if it is not
valid and confirm saving, and if valid show the source (local, file path, download size; or api provider and other such
details) / q.max_ctx: show me what are the bounds available (screen showed `^[^C%`) / For all of this is it possible to
edit it in a modal in the TUI itself, build the tools for it if needed, ensure it works properly + test it"

State at start: all earlier work committed and pushed (8123345); suite 73/73. No Claude sub-agents.

## Settings (lib/settings_form.py, lib/settings-form)

- New `lib/modal.py`: one box over the fzf screen (runs inside `transform`, like tuikit.dialog): text input, optional
  list that filters as you type, "use what I typed" row, tab to mark several; esc and ctrl-c cancel cleanly (ISIG off).
- Every non-toggle edit uses it; no more `become` or bare `tui_read_tty` prompt.
- `models.*` rows get the installed models as options.
- New `lib/modelinfo.py`: name -> local path and size, cloud provider, downloadable size (registry / Hub), or unknown.
  Box shows it before keeping the value; unknown asks "keep anyway". `type = model` rows that validate() refuses stay
  refused (lm would ignore them at run time): say why in the box.
- Numbers: show min, "no upper limit", default, what 0 means. Durations and leases: accepted forms. Errors stay in the box.
- `lm settings set` for a model: print the source; unknown name warns, asks on a terminal.

## Browse (lib/browse.py)

- Per result: build sizes range and count (threaded variants()), whether the smallest fits 64 GB, downloads, updated,
  capabilities (Ollama card chips, HF tags), format, on disk.
- Categories, as words in each row (typing filters in the picker) and as flags: --cap vision|tools|thinking|embedding|
  code|speech, --fit small(<=8 GB)|medium(<=20)|large(<=36), --format ollama|mlx, --on-disk, --official.

## Help

lm cache, download, browse, settings: help text and examples in the tool and lib/verbs.toml; gen-verbs.sh.

## Checks

settings-contract.py, browse-contract.py (extend), scripts/verify.sh, tui smoke.sh by name with keys, lint.py.
