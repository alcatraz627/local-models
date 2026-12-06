# Terminal style: the glyphs and colours every lm tool uses

Every lm header, footer and status line labels its fields with a glyph instead of a word, and
colours each model by its family. Both are defined once, in `lib/style.py`; this page is the
table a person reads. `probe/fixtures/style-contract.py` fails when the two disagree.

## Rules

- A glyph replaces the label word. A header says `⏱ 10m`, never `cap 600s` or `timeout: 10m`.
- A glyph is one step dimmer than the text it labels, so the value reads first.
- The model name leads the header. Its glyph says where it runs: a green `●` for a local model
  already loaded, a yellow `○` for one that still has to load, a `☁` in the family colour for a
  cloud model. The family part of the name takes the family colour and the variant a muted
  shade of the same hue, so `gemini` reads before `-4-hydrogen`.
- The provider and the word "external" are not printed. The family colour and `☁` say it.
- Colour only on a terminal: never with `NO_COLOR`, `TERM=dumb`, or a redirected stream.
  `LM_FORCE_COLOR=1` keeps it for captures and tests.
- ASCII only when the locale is not UTF-8, or with `LM_ASCII=1`.

## Glyphs

| Name | Glyph | ASCII | Means |
|---|---|---|---|
| warm | ● | * | a local model, already loaded (green, 256-colour 34) |
| cold | ○ | o | a local model that still has to load (yellow, 178) |
| external | ☁ | ^ | a cloud model; what it reads leaves this Mac (family colour) |
| read-only | ⊘ | RO | the run cannot change files |
| edit | ✎ | RW | the run can change files |
| time | ⏱ | T | the time cap |
| tools | ⚒ | + | the tools the model may use |
| folder | ▸ | > | the folders it may read |
| run | # | # | the run id |
| check | ✓ | v | the check command that decides pass or fail |
| web | ⌁ | w | web search and fetch are on |

## Family colours

256-colour codes: the first for the glyph and family part (bold), the second for the variant, the
same hue with less saturation. Both sit in the mid-tones, so they read on a dark and a light
terminal; a lighter variant shade was tried first and washed out on white.

| Family | Colour | Codes |
|---|---|---|
| gemini | blue | 33, 67 |
| gpt | green | 34, 71 |
| qwen | violet | 135, 97 |
| gemma | teal | 37, 66 |
| llama | orange | 208, 137 |
| deepseek | cyan | 39, 68 |
| mistral | red-orange | 202, 131 |
| other | grey | 245, 242 |

## Using it

```bash
python3 lib/style.py model gemini-4-hydrogen external   # ☁ gemini-4-hydrogen, coloured
python3 lib/style.py glyph time                         # ⏱, dimmed
python3 lib/style.py table                              # name, glyph, ASCII
```

Python tools: `import style` from `lib/` and call `style.model(id, where)` and `style.glyph(name)`.
