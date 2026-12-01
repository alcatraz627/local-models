---
reader: the owner, or an agent choosing an image model
model: HiDream-O1-Image-Dev (mlx-community bf16 port)
role: image generation, against FLUX.2 klein 4B
date: 2026-12-01
verdict: Better than klein at counts, words and hands, and about 8 times slower. Kept.
---

# HiDream-O1-Image-Dev against klein 4B

## What to take from it

HiDream follows a request more closely than klein. Of 9 measured parts of the eval's prompts, it passed 7 and klein passed 5. It drew an open hand with five digits on all 4 seeds, against 2 of 4 for klein, and it shows none of the red fingertips and banded joints the owner flagged in klein's hands. It costs about 100 s per 1024 image against klein's 12 s. It ignores "plain white background" on flat prompts (it draws grey), and it adds things nobody asked for: a man's photo on a poster, invented lines on a menu.

Use klein for quick drafts and edits. Reach for HiDream when the count, the words or the hands matter more than the wait.

## The run

HiDream ran from the community MLX port, in its own venv, against klein at the same seed and size.

| Item | Value |
|---|---|
| Port | `mlx-community/HiDream-O1-Image-Dev-mlx-bf16`, 17.5 GB, MIT licence |
| Runner | The generator script shipped in the model repo |
| Venv | mlx 0.32.5, mlx-vlm 0.8.1, transformers 5.24. The port's README warns newer versions can break it. These worked |
| HiDream settings | 1024x1024, 28 steps (the Dev default), seed 101 |
| klein settings | 4 steps, 8-bit, the same seed and size |
| Memory | The zrecover guard kills both generators unless a grant covers them. HiDream ran under a 32 GB grant |
| Prompts | The image eval's ten new-image tasks (A1 to A4, X1 to X4, P1, C1), plus seeds 102 to 104 for P1 |

## How it was checked

Each picture went through the kit's own checks (`imagine-kit/checks.py`), so the pass counts need no model judgment. Hands, the bicycle and the look of each picture were judged by eye from the contact sheets below. The first reading of the hands, from the contact sheet, counted klein's seed 102 as five digits. SAM 3 later counted six, and the full-size image has six: a second thumb-like digit on the right. The table carries the corrected count. Not checked: edits, other sizes, and the owner's taste. HiDream can edit from a reference image, but that was not tried.

| Task | Asked | HiDream | klein |
|---|---|---|---|
| A1 | 3 blue squares | pass | pass |
| A2 | 5 red circles | pass | fail (6) |
| A3 | 8 green triangles | fail (a tiled pattern) | fail (4) |
| A4 | red cube left of blue sphere | pass | pass |
| X1 | "OPEN" | pass | pass |
| X2 | "FRESH BREAD DAILY" | fail (extra invented lines) | fail ("DALY") |
| X3 | "LOCAL MODELS", "run it yourself" | pass, pass | pass, fail ("youresf") |
| X4 | "$24.99" | pass | pass |
| P1, 4 seeds | an open hand, five digits | 4 of 4 | 2 of 4 (seed 101 has four digits, seed 102 six) |

One klein render first came back as a truncated file, because the guard had killed it part way. It was deleted and redrawn before counting.

![Ten tasks: HiDream top row, klein bottom row](20261201-hidream-o1-dev-sheet.jpg)

![The open hand on four seeds: HiDream top, klein bottom](20261201-hidream-o1-dev-hands.jpg)

## Where its judgment was thin

- On flat vector prompts it draws a grey background and muted colours, though the prompt says plain white and solid colours.
- It fills space: a portrait on a typographic poster, three menu lines under a three-word sign.
- Its hands have whitish caps on the fingertips and heavily wrinkled skin. Five digits every time, but not yet a natural hand.

## Use it for, avoid it for

Use it for a new picture where a count, a short text or a hand has to be right, and a two-minute wait is fine. Avoid it for flat graphics on white, quick iteration, and anything the kit's area edit must touch, until it is wired into the kit.
