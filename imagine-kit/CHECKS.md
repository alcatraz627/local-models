---
reader: developer
---

# What `check` can tell you

`./imagine check N` measures picture N against its request. No model is involved, so the answer is the same whichever engine drew the picture and however many times you ask. A check that passes means one measurable part of the request came out right. It never means the picture looks right.

Try it on the built-in examples: in a fresh kit, `./imagine check 1` through `./imagine check 4`.

## Reading the report

```
Asked for 5 red circles: counted 5.
12.0% of the marked area changed. Nothing outside it changed.
Note: The added part is smoother than the rest of the picture (0.4 of its detail), so it may look pasted in.
Not checked: how it looks, hands. Look at it yourself.
```

| Line | Meaning |
|---|---|
| `Asked for ...: counted / read / yes` | One part of the request, measured. Passed |
| `Asked for ...: ... Not 5.` or `no.` | Measured, and it came out wrong |
| `Asked for ...: cannot tell.` | The check could not measure it on this picture. This is never a pass |
| `% changed` | Only for edits. How much of the picture moved |
| `Note:` | Worth a look. Never decides pass or fail |
| `Not checked:` | What no check looked at. Always includes how it looks |
| `Nothing in this request can be measured.` | No part of the request matched a check. This is not a pass |

## What it measures, and what it misses

| You asked for | It measures | It cannot see |
|---|---|---|
| A number of things with a colour: "five red circles" | Separate shapes of that colour | Things with no colour named ("five cats"), shape or spacing, things on a busy background |
| Words: `a sign that reads "OPEN"` | Reads the text back and compares it letter for letter | Font, size, placement. Off a Mac it uses Tesseract, which can pass a picture but never fails one: on photos it misses about half the words Apple's reader finds, so a miss there reads "cannot tell" |
| Where things are: "a red cube on the left and a blue sphere on the right" | The centres of the two coloured shapes, on a plain background | Anything without a colour word, or depth (in front of, behind) |
| An edit inside `--area` | The share that changed inside and outside the area. Outside must be 0 | Whether the change inside is the right one |
| A recolour inside `--area`: "make the mug blue" | The new colour sits on the object's own shape and keeps its shading | Recolours without `--area`. A white, grey or black thing, or one already that colour, reads "cannot tell". "A red collar" adds a thing and is not read as a recolour |
| A removal inside `--area`: "remove the cup" | The spot has far fewer edges than before, and its grain matches the surface around it | Removals without `--area`, or the wrong object removed |
| One hand: "an open hand, palm out" | Five digits, counted by SAM 3 as one mask per finger. It is a vision model, so the line says so. It matched all 12 hands a person had labelled, with four, five and six digits. Needs `./install.sh --sam3` | Two hands, fists and gloves; whether the fingers look natural; nails, skin and colour |
| Night: "make it night" | Parts of the scene changed in ways plain dimming cannot explain, and the layout stayed | Whether it looks like night |

Counts are read only for new images. Words that are going away are never asked for: in `remove the word "OPEN"` nothing is checked, and in `replace the sign with one that says "CLOSED"` only "CLOSED" is.

## When a check fails

Every picture is checked when it is drawn, so `gen` already prints its check lines. `./imagine fix N` draws a failed picture again with new seeds, up to three tries, and stops at the first that passes. For a failed count it also adds "Arranged in one row, evenly spaced." when the prompt names no arrangement.

| Failure | Usually means | Try |
|---|---|---|
| Wrong count | The model merged or dropped shapes | Spell out the arrangement: "in one row", "in two rows of four". `--tries 4` checks each try and names the ones that passed |
| Words read differently | Long text or rare words came out garbled | Shorter text, one line per pair of quotes. Qwen-Image is best at text |
| Layout no | The objects swapped sides or overlap | Another seed (`again N`), or `--tries 4` |
| Something changed outside the area | Should not happen. The area is cropped, edited and blended back | Report it as a kit bug |
| Very little changed in a whole-image edit | The instruction was probably ignored | Reword the instruction as one change, and say what to keep |
| Recolour no | The new colour spilled past the object, or the object went flat | Another seed, and look at where the colour landed |
| Removal no | The spot was smeared rather than filled, or the object is still there | Another seed, and make sure the area covers the whole object |
| Cannot tell | The background is too busy, or a needed tool is missing | Look at the picture yourself |

## What no check covers

When you judge a picture yourself, record it: `./imagine judge N bad "why"`. Plain `./imagine judge` lists pictures that passed every check but that you judged bad. Those show what the checks miss.

Faces, style, the look of hands and overall quality are not measured. The hand check counts digits only. A person judged 46 renders while the checks were built, and these were the faults they found most often. When the request mentions people, hands or a style, the report adds them under "Not checked". Look at the picture before you use it.

The note about an added thing ("may look pasted in", "may stand out") compares the fine detail of the added part with the scene. The limits come from nine renders a person judged. A real photo once measured past the limit, so treat a note as a reason to look closer.
