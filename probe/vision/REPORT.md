# Vision comparison report

Cells are passes over seeds. A dash means that model has no run for that case. `format_fail` is a reply that broke the ANSWER contract, counted apart from wrong answers. A case marked `(one image)` has a single picture, so a difference on it is an anecdote, not evidence.

| Case | Core | Capability | Script | apple-vision | gemma4:26b | gemma4-e4b-warm | measure | minicpm-v4.6 | mlx:LiquidAI/LFM2.5-VL-3B-MLX-8bit | mlx:mlx-community/Qwen3.5-9B-MLX-4bit | mlx:mlx-community/Qwen3.6-27B-4bit | mlx:mlx-community/Qwen3-VL-4B-Instruct-4bit | mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | qwen3.6:35b-a3b |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C01 |  | counting | - | - | 2/3 | 0/3 | 3/3 | 3/3 | - | 3/3 | 3/3 | 2/3 | 3/3 | 2/3 |
| C02 |  | counting | 3/3 | - | 0/3 | 0/3 | 3/3 | 0/3 | - | 0/3 | 0/3 | 1/3 | 3/3 | 0/3 |
| C03 |  | counting, color | - | - | 2/3 | 1/3 | 3/3 | 3/3 | - | 3/3 | 1/3 | 2/3 | 2/3 | 2/3 |
| C04 |  | counting, table | - | - | 3/3 | 1/3 | - | 3/3 | - | 3/3 | 3/3 | 0/3 | 3/3 | 3/3 |
| T01 | yes | reading small text | - | 2/3 | 3/3 | 0/3 | - | 1/3 | 2/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| T02 |  | reading small text | - | 2/3 | 3/3 | 2/3 | - | 2/3 | - | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| T03 | yes | reading, no language prior | - | 3/3 | 0/2 | 1/3 | - | 3/3 | 2/3 | 3/3 | 3/3 | 0/3 | 3/3 | 3/3 |
| T04 |  | rotated text | - | 3/3 | 3/3 | 3/3 | - | 2/3 | - | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| T05 | yes | low-contrast text | - | 2/3 | 3/3 | 3/3 | - | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| T06 (one image) |  | reading, dense text | 1/1 | 1/1 | 1/1 | 1/1 | - | 1/1 | - | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| S01 |  | spatial relations | - | - | 3/3 | 3/3 | - | 3/3 | - | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| S02 | yes | spatial relations | - | - | 3/3 | 3/3 | - | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 2/3 |
| S03 |  | spatial relations | - | - | 3/3 | 3/3 | - | 3/3 | - | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| S04 |  | spatial relations, color | - | - | 3/3 | 3/3 | - | 3/3 | - | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| K03 | yes | color, text binding | - | - | 3/3 | 3/3 | - | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| G01 | yes | chart values | - | - | 3/3 | 3/3 | - | 1/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| G03 |  | chart values | - | - | 3/3 | 1/3 | - | 3/3 | - | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| G04 (one image) |  | chart values, reading | - | - | 1/1 | 1/1 | - | 0/1 | - | 1/1 | 1/1 | 0/1 | 1/1 | 1/1 |
| B01 | yes | table cells | - | 3/3 | 3/3 | 3/3 | - | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| B02 |  | table cells, dense layout | - | - | 3/3 | 1/3 | - | 3/3 | - | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| U01 | yes | UI state, checked | - | - | 3/3 | 3/3 | - | 2/3 | 2/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| U02 | yes | UI state, disabled | - | - | 3/3 | 3/3 | - | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| U03 |  | UI state, selected | - | - | 3/3 | 3/3 | - | 3/3 | - | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| U04 |  | UI state, on/off | - | - | 3/3 | 3/3 | - | 0/3 | - | 3/3 | 0/3 | 0/3 | 3/3 | 2/3 |
| U06 | yes | dense layout, UI inventory, UI state | - | - | 3/3 | 3/3 | - | 3/3 | 2/3 | 3/3 | 0/3 | 3/3 | 3/3 | 3/3 |
| U07 |  | reading small text, UI | - | 0/3 | 3/3 | 3/3 | - | 3/3 | - | 2/3 | 3/3 | 3/3 | 3/3 | 2/3 |
| R01 | yes | crop lift, reading small text | - | - | 3/3 | 3/3 | - | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| D01 (one image) | yes | hallucination trap, diff | - | - | 1/1 | 0/1 | - | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| D02 | yes | diff localization | 3/3 | - | 3/3 | 2/3 | - | 0/3 | 1/3 | 3/3 | 3/3 | 0/3 | 2/3 | 3/3 |
| D03 | yes | diff, reading | - | - | 3/3 | 3/3 | - | 0/3 | 2/3 | 3/3 | 3/3 | 3/3 | 3/3 | 2/3 |
| D04 (one image) |  | diff localization, chart | - | - | 0/1 | 0/1 | - | 0/1 | - | 0/1 | 0/1 | 0/1 | 0/1 | 1/1 |
| D05 (one image) |  | hallucination trap, diff | - | - | 1/1 | 1/1 | - | 0/1 | - | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| D06 (one image) |  | hallucination trap, diff | - | - | 1/1 | 0/1 | - | 0/1 | - | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| D07 |  | diff localization | 3/3 | - | 0/3 | 0/3 | - | 0/3 | - | 0/3 | 0/3 | 0/3 | 0/3 | 1/3 |
| H01 | yes | hallucination trap, absence | - | - | 3/3 | 3/3 | - | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| H02 | yes | hallucination trap, false premise | - | - | 3/3 | 3/3 | - | 0/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| H03 |  | hallucination trap, absence | - | - | 3/3 | 3/3 | - | 2/3 | - | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| H04 |  | hallucination trap, false premise | - | - | 3/3 | 3/3 | - | 1/3 | - | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| O01 |  | odd-one-out | - | - | 3/3 | 3/3 | 3/3 | 3/3 | - | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| O02 |  | odd-one-out, rotation | - | - | 3/3 | 0/3 | 3/3 | 1/3 | - | 3/3 | 3/3 | 1/3 | 2/3 | 3/3 |
| O03 |  | odd-one-out, color | 3/3 | - | 0/3 | 0/3 | 3/3 | 0/3 | - | 0/3 | 0/3 | 0/3 | 0/3 | 0/3 |
| O04 (one image) | yes | odd-one-out, real art | - | - | 1/1 | 0/1 | 0/1 | 0/1 | 0/1 | 0/1 | 1/1 | 0/1 | 0/1 | 1/1 |
| HF1 |  | anatomy count | - | - | - | - | - | - | - | - | - | - | 3/12 | - |
| HF1n |  | anatomy count | - | - | - | - | - | - | - | - | - | - | 9/12 | - |
| HF2 |  | anatomy plausibility | - | - | - | - | - | - | - | - | - | - | 10/12 | - |
| K04 | yes | text binding, dense pane | - | - | 3/3 | 3/3 | - | 3/3 | 3/3 | - | - | - | 3/3 | - |
| K05 | yes | hallucination trap, absence, dense pane | - | - | 3/3 | 3/3 | - | 3/3 | 3/3 | - | - | - | 3/3 | - |
| U08 | yes | ui defects, clipping | - | - | 3/3 | 3/3 | - | 2/3 | 1/3 | - | - | - | 3/3 | - |
| U09 | yes | ui defects, overlap | - | - | 1/3 | 1/3 | - | 1/3 | 1/3 | - | - | - | 1/3 | - |
| U10 | yes | ui defects, alignment | - | - | 2/3 | 1/3 | - | 1/3 | 1/3 | - | - | - | 1/3 | - |
| U11 | yes | panel verdict, first look | - | - | 4/4 | 4/4 | - | 1/4 | 2/4 | - | - | - | 4/4 | - |
| U12 | yes | panel verdict | - | - | 4/4 | 4/4 | - | 4/4 | 4/4 | - | - | - | 4/4 | - |

## Model totals

`Scored` leaves out the regression floor below, the cases every model passes or every model fails, because they cannot tell two models apart. The interval is the 95% range for that rate. `Stale` rows were scored on an older image, prompt or truth than today's fixture and are left out everywhere.

| Model | Pass | Fail | format_fail | Scored | 95% interval | Stale | Median wall (s) |
|---|---:|---:|---:|---:|---|---:|---:|
| apple-vision | 16/22 | 6 | 0 | 10/15 | 42% to 85% | 0 | 0.3 |
| gemma4:26b | 117/134 | 15 | 2 | 73/87 | 75% to 90% | 1 | 2.0 |
| gemma4-e4b-warm | 97/135 | 38 | 0 | 53/88 | 50% to 70% | 0 | 2.4 |
| measure | 18/19 | 1 | 0 | 12/13 | 67% to 99% | 0 | 0.3 |
| minicpm-v4.6 | 89/135 | 42 | 4 | 45/88 | 41% to 61% | 0 | 1.9 |
| mlx:LiquidAI/LFM2.5-VL-3B-MLX-8bit | 54/70 | 14 | 2 | 26/42 | 47% to 75% | 0 | 28.7 |
| mlx:mlx-community/Qwen3.5-9B-MLX-4bit | 100/112 | 9 | 3 | 66/75 | 79% to 94% | 0 | 5.5 |
| mlx:mlx-community/Qwen3.6-27B-4bit | 94/112 | 14 | 4 | 60/75 | 70% to 88% | 0 | 13.1 |
| mlx:mlx-community/Qwen3-VL-4B-Instruct-4bit | 85/112 | 26 | 1 | 51/75 | 57% to 78% | 0 | 3.4 |
| mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | 142/171 | 29 | 0 | 98/124 | 71% to 85% | 0 | 5.1 |
| qwen3.6:35b-a3b | 98/112 | 14 | 0 | 64/75 | 76% to 92% | 0 | 2.0 |

Regression floor (16 cases, kept as a check, not scored): B01, H01, K03, K04, K05, O01, O03, R01, S01, S03, S04, T05, T06, U02, U03, U12.

## Do two models really differ?

Each pair compared on the items both ran, floor left out. `Only A` and `Only B` are the items one passed and the other failed. `p` is the exact paired test: below 0.05 the gap is unlikely to be luck; above it, treat the two as tied on this suite.

| A | B | Shared items | Only A | Only B | p | Verdict |
|---|---|---:|---:|---:|---:|---|
| minicpm-v4.6 | mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | 88 | 1 | 32 | 7.92e-09 | B better |
| minicpm-v4.6 | mlx:mlx-community/Qwen3.5-9B-MLX-4bit | 75 | 1 | 27 | 2.16e-07 | B better |
| gemma4:26b | minicpm-v4.6 | 87 | 33 | 4 | 1.08e-06 | A better |
| gemma4-e4b-warm | mlx:mlx-community/Qwen3.5-9B-MLX-4bit | 75 | 1 | 23 | 2.98e-06 | B better |
| gemma4-e4b-warm | mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | 88 | 2 | 25 | 5.65e-06 | B better |
| gemma4-e4b-warm | gemma4:26b | 87 | 1 | 21 | 1.1e-05 | B better |
| minicpm-v4.6 | qwen3.6:35b-a3b | 75 | 4 | 28 | 1.93e-05 | B better |
| mlx:mlx-community/Qwen3-VL-4B-Instruct-4bit | mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | 75 | 1 | 17 | 0.000145 | B better |
| gemma4-e4b-warm | qwen3.6:35b-a3b | 75 | 4 | 24 | 0.00018 | B better |
| minicpm-v4.6 | mlx:mlx-community/Qwen3.6-27B-4bit | 75 | 5 | 25 | 0.000325 | B better |
| mlx:mlx-community/Qwen3-VL-4B-Instruct-4bit | mlx:mlx-community/Qwen3.5-9B-MLX-4bit | 75 | 2 | 17 | 0.000729 | B better |
| mlx:LiquidAI/LFM2.5-VL-3B-MLX-8bit | mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | 42 | 0 | 10 | 0.00195 | B better |
| gemma4:26b | mlx:LiquidAI/LFM2.5-VL-3B-MLX-8bit | 41 | 12 | 1 | 0.00342 | A better |
| gemma4-e4b-warm | mlx:mlx-community/Qwen3.6-27B-4bit | 75 | 6 | 22 | 0.00372 | B better |
| gemma4:26b | mlx:mlx-community/Qwen3-VL-4B-Instruct-4bit | 74 | 14 | 2 | 0.00418 | A better |
| mlx:mlx-community/Qwen3-VL-4B-Instruct-4bit | qwen3.6:35b-a3b | 75 | 5 | 18 | 0.0106 | B better |
| mlx:LiquidAI/LFM2.5-VL-3B-MLX-8bit | mlx:mlx-community/Qwen3.5-9B-MLX-4bit | 29 | 0 | 7 | 0.0156 | B better |
| minicpm-v4.6 | mlx:mlx-community/Qwen3-VL-4B-Instruct-4bit | 75 | 8 | 19 | 0.0522 | tied |
| mlx:mlx-community/Qwen3-VL-4B-Instruct-4bit | mlx:mlx-community/Qwen3.6-27B-4bit | 75 | 5 | 14 | 0.0636 | tied |
| mlx:LiquidAI/LFM2.5-VL-3B-MLX-8bit | qwen3.6:35b-a3b | 29 | 1 | 7 | 0.0703 | tied |
| mlx:mlx-community/Qwen3.5-9B-MLX-4bit | mlx:mlx-community/Qwen3.6-27B-4bit | 75 | 8 | 2 | 0.109 | tied |
| mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | mlx:mlx-community/Qwen3.6-27B-4bit | 75 | 11 | 4 | 0.118 | tied |
| minicpm-v4.6 | mlx:LiquidAI/LFM2.5-VL-3B-MLX-8bit | 42 | 5 | 12 | 0.143 | tied |
| mlx:LiquidAI/LFM2.5-VL-3B-MLX-8bit | mlx:mlx-community/Qwen3.6-27B-4bit | 29 | 2 | 7 | 0.18 | tied |
| gemma4-e4b-warm | mlx:mlx-community/Qwen3-VL-4B-Instruct-4bit | 75 | 8 | 15 | 0.21 | tied |
| gemma4-e4b-warm | minicpm-v4.6 | 88 | 24 | 16 | 0.268 | tied |
| gemma4:26b | mlx:mlx-community/Qwen3.6-27B-4bit | 74 | 7 | 3 | 0.344 | tied |
| mlx:mlx-community/Qwen3.6-27B-4bit | qwen3.6:35b-a3b | 75 | 4 | 8 | 0.388 | tied |
| gemma4-e4b-warm | mlx:LiquidAI/LFM2.5-VL-3B-MLX-8bit | 42 | 9 | 5 | 0.424 | tied |
| mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | qwen3.6:35b-a3b | 75 | 9 | 6 | 0.607 | tied |
| gemma4:26b | mlx:mlx-community/Qwen3.5-9B-MLX-4bit | 74 | 2 | 4 | 0.688 | tied |
| mlx:mlx-community/Qwen3.5-9B-MLX-4bit | qwen3.6:35b-a3b | 75 | 5 | 3 | 0.727 | tied |
| gemma4:26b | mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | 87 | 5 | 7 | 0.774 | tied |
| gemma4:26b | qwen3.6:35b-a3b | 74 | 6 | 6 | 1 | tied |
| mlx:LiquidAI/LFM2.5-VL-3B-MLX-8bit | mlx:mlx-community/Qwen3-VL-4B-Instruct-4bit | 29 | 3 | 4 | 1 | tied |
| mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | mlx:mlx-community/Qwen3.5-9B-MLX-4bit | 75 | 4 | 3 | 1 | tied |

## Capability rollup

Mean of per-case pass rates, over the cases that have a run.

| Capability | apple-vision | gemma4:26b | gemma4-e4b-warm | measure | minicpm-v4.6 | mlx:LiquidAI/LFM2.5-VL-3B-MLX-8bit | mlx:mlx-community/Qwen3.5-9B-MLX-4bit | mlx:mlx-community/Qwen3.6-27B-4bit | mlx:mlx-community/Qwen3-VL-4B-Instruct-4bit | mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | qwen3.6:35b-a3b |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| UI | 0% (1) | 100% (1) | 100% (1) | - | 100% (1) | - | 67% (1) | 100% (1) | 100% (1) | 100% (1) | 67% (1) |
| UI inventory | - | 100% (1) | 100% (1) | - | 100% (1) | 67% (1) | 100% (1) | 0% (1) | 100% (1) | 100% (1) | 100% (1) |
| UI state | - | 100% (5) | 100% (5) | - | 73% (5) | 78% (3) | 100% (5) | 60% (5) | 80% (5) | 100% (5) | 93% (5) |
| absence | - | 100% (3) | 100% (3) | - | 89% (3) | 100% (2) | 100% (2) | 100% (2) | 100% (2) | 100% (3) | 100% (2) |
| alignment | - | 67% (1) | 33% (1) | - | 33% (1) | 33% (1) | - | - | - | 33% (1) | - |
| anatomy count | - | - | - | - | - | - | - | - | - | 50% (2) | - |
| anatomy plausibility | - | - | - | - | - | - | - | - | - | 83% (1) | - |
| chart | - | 0% (1) | 0% (1) | - | 0% (1) | - | 0% (1) | 0% (1) | 0% (1) | 0% (1) | 100% (1) |
| chart values | - | 100% (3) | 78% (3) | - | 44% (3) | 100% (1) | 100% (3) | 100% (3) | 67% (3) | 100% (3) | 100% (3) |
| checked | - | 100% (1) | 100% (1) | - | 67% (1) | 67% (1) | 100% (1) | 100% (1) | 100% (1) | 100% (1) | 100% (1) |
| clipping | - | 100% (1) | 100% (1) | - | 67% (1) | 33% (1) | - | - | - | 100% (1) | - |
| color | - | 67% (4) | 58% (4) | 100% (2) | 75% (4) | 100% (1) | 75% (4) | 58% (4) | 67% (4) | 67% (4) | 67% (4) |
| counting | - | 58% (4) | 17% (4) | 100% (3) | 75% (4) | - | 75% (4) | 58% (4) | 42% (4) | 92% (4) | 58% (4) |
| crop lift | - | 100% (1) | 100% (1) | - | 100% (1) | 100% (1) | 100% (1) | 100% (1) | 100% (1) | 100% (1) | 100% (1) |
| dense layout | - | 100% (2) | 67% (2) | - | 100% (2) | 67% (1) | 100% (2) | 50% (2) | 100% (2) | 100% (2) | 100% (2) |
| dense pane | - | 100% (2) | 100% (2) | - | 100% (2) | 100% (2) | - | - | - | 100% (2) | - |
| dense text | 100% (1) | 100% (1) | 100% (1) | - | 100% (1) | - | 100% (1) | 100% (1) | 100% (1) | 100% (1) | 100% (1) |
| diff | - | 100% (4) | 50% (4) | - | 25% (4) | 83% (2) | 100% (4) | 100% (4) | 100% (4) | 100% (4) | 92% (4) |
| diff localization | - | 33% (3) | 22% (3) | - | 0% (3) | 33% (1) | 33% (3) | 33% (3) | 0% (3) | 22% (3) | 78% (3) |
| disabled | - | 100% (1) | 100% (1) | - | 100% (1) | 100% (1) | 100% (1) | 100% (1) | 100% (1) | 100% (1) | 100% (1) |
| false premise | - | 100% (2) | 100% (2) | - | 17% (2) | 100% (1) | 100% (2) | 100% (2) | 100% (2) | 100% (2) | 100% (2) |
| first look | - | 100% (1) | 100% (1) | - | 25% (1) | 50% (1) | - | - | - | 100% (1) | - |
| hallucination trap | - | 100% (8) | 75% (8) | - | 50% (8) | 100% (4) | 100% (7) | 100% (7) | 100% (7) | 100% (8) | 100% (7) |
| low-contrast text | 67% (1) | 100% (1) | 100% (1) | - | 100% (1) | 100% (1) | 100% (1) | 100% (1) | 100% (1) | 100% (1) | 100% (1) |
| no language prior | 100% (1) | 0% (1) | 33% (1) | - | 100% (1) | 67% (1) | 100% (1) | 100% (1) | 0% (1) | 100% (1) | 100% (1) |
| odd-one-out | - | 75% (4) | 25% (4) | 75% (4) | 33% (4) | 0% (1) | 50% (4) | 75% (4) | 33% (4) | 42% (4) | 75% (4) |
| on/off | - | 100% (1) | 100% (1) | - | 0% (1) | - | 100% (1) | 0% (1) | 0% (1) | 100% (1) | 67% (1) |
| overlap | - | 33% (1) | 33% (1) | - | 33% (1) | 33% (1) | - | - | - | 33% (1) | - |
| panel verdict | - | 100% (2) | 100% (2) | - | 62% (2) | 75% (2) | - | - | - | 100% (2) | - |
| reading | 100% (2) | 75% (4) | 83% (4) | - | 50% (4) | 67% (2) | 100% (4) | 100% (4) | 50% (4) | 100% (4) | 92% (4) |
| reading small text | 44% (3) | 100% (4) | 67% (4) | - | 75% (4) | 83% (2) | 92% (4) | 100% (4) | 100% (4) | 100% (4) | 92% (4) |
| real art | - | 100% (1) | 0% (1) | 0% (1) | 0% (1) | 0% (1) | 0% (1) | 100% (1) | 0% (1) | 0% (1) | 100% (1) |
| rotated text | 100% (1) | 100% (1) | 100% (1) | - | 67% (1) | - | 100% (1) | 100% (1) | 100% (1) | 100% (1) | 100% (1) |
| rotation | - | 100% (1) | 0% (1) | 100% (1) | 33% (1) | - | 100% (1) | 100% (1) | 33% (1) | 67% (1) | 100% (1) |
| selected | - | 100% (1) | 100% (1) | - | 100% (1) | - | 100% (1) | 100% (1) | 100% (1) | 100% (1) | 100% (1) |
| spatial relations | - | 100% (4) | 100% (4) | - | 100% (4) | 100% (1) | 100% (4) | 100% (4) | 100% (4) | 100% (4) | 92% (4) |
| table | - | 100% (1) | 33% (1) | - | 100% (1) | - | 100% (1) | 100% (1) | 0% (1) | 100% (1) | 100% (1) |
| table cells | 100% (1) | 100% (2) | 67% (2) | - | 100% (2) | 100% (1) | 100% (2) | 100% (2) | 100% (2) | 100% (2) | 100% (2) |
| text binding | - | 100% (2) | 100% (2) | - | 100% (2) | 100% (2) | 100% (1) | 100% (1) | 100% (1) | 100% (2) | 100% (1) |
| ui defects | - | 67% (3) | 56% (3) | - | 44% (3) | 33% (3) | - | - | - | 56% (3) | - |

## Crop lift

Pass counts per lane. Lift is the crop lane minus the full-frame lane.

| Case | Model | Full | Crop | Region |
|---|---|---|---|---|
| B02 | gemma4:26b | 3/3 | 3/3 | - |
| B02 | gemma4-e4b-warm | 1/3 | 3/3 | - |
| B02 | minicpm-v4.6 | 3/3 | 3/3 | - |
| B02 | mlx:mlx-community/Qwen3.5-9B-MLX-4bit | 3/3 | 3/3 | - |
| B02 | mlx:mlx-community/Qwen3.6-27B-4bit | 3/3 | 3/3 | - |
| B02 | mlx:mlx-community/Qwen3-VL-4B-Instruct-4bit | 3/3 | 3/3 | - |
| B02 | mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | 3/3 | 3/3 | - |
| B02 | qwen3.6:35b-a3b | 3/3 | 3/3 | - |
| R01 | gemma4:26b | 3/3 | 3/3 | 3/3 |
| R01 | gemma4-e4b-warm | 3/3 | 3/3 | 3/3 |
| R01 | minicpm-v4.6 | 3/3 | 3/3 | 3/3 |
| R01 | mlx:LiquidAI/LFM2.5-VL-3B-MLX-8bit | 3/3 | 3/3 | 3/3 |
| R01 | mlx:mlx-community/Qwen3.5-9B-MLX-4bit | 3/3 | 3/3 | 3/3 |
| R01 | mlx:mlx-community/Qwen3.6-27B-4bit | 3/3 | 3/3 | 3/3 |
| R01 | mlx:mlx-community/Qwen3-VL-4B-Instruct-4bit | 3/3 | 3/3 | 3/3 |
| R01 | mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | 3/3 | 3/3 | 3/3 |
| R01 | qwen3.6:35b-a3b | 3/3 | 3/3 | 3/3 |

## Plain-read companion (not gated)

H01 asked with the default read prompt; pass means nothing invented.

| Model | Pass |
|---|---|
| gemma4:26b | 3/3 |
| gemma4-e4b-warm | 1/3 |
| minicpm-v4.6 | 3/3 |
| mlx:LiquidAI/LFM2.5-VL-3B-MLX-8bit | 3/3 |
| mlx:mlx-community/Qwen3.5-9B-MLX-4bit | 3/3 |
| mlx:mlx-community/Qwen3.6-27B-4bit | 3/3 |
| mlx:mlx-community/Qwen3-VL-4B-Instruct-4bit | 3/3 |
| mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | 3/3 |
| qwen3.6:35b-a3b | 3/3 |

## Text mode (not gated)

The same question asked the way a person types it, `see IMAGE "question"` with no `--json`. That path goes through a router that can answer from the pixel counter or Apple Vision before the model sees the image, so a gap between the two columns is the router's doing. `First line alone` scores only the first line of the text-mode reply, which is what a caller that keeps one line gets.

| Case | Model | --json | Text mode | First line alone |
|---|---|---|---|---|
| C01 | mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | 3/3 | 3/3 | 3/3 |
| C03 | mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | 2/3 | 2/3 | 2/3 |
| HF1 | mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | 3/12 | 3/12 | 3/12 |
| HF1n | mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | 9/12 | 9/12 | 9/12 |
| HF2 | mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | 10/12 | 10/12 | 4/12 |
| K04 | gemma4:26b | 3/3 | 3/3 | 0/3 |
| K04 | gemma4-e4b-warm | 3/3 | 3/3 | 0/3 |
| K04 | minicpm-v4.6 | 3/3 | 3/3 | 0/3 |
| K04 | mlx:LiquidAI/LFM2.5-VL-3B-MLX-8bit | 3/3 | 3/3 | 3/3 |
| K04 | mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | 3/3 | 3/3 | 3/3 |
| K05 | gemma4:26b | 3/3 | 3/3 | 0/3 |
| K05 | gemma4-e4b-warm | 3/3 | 3/3 | 0/3 |
| K05 | minicpm-v4.6 | 3/3 | 3/3 | 0/3 |
| K05 | mlx:LiquidAI/LFM2.5-VL-3B-MLX-8bit | 3/3 | 3/3 | 3/3 |
| K05 | mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | 3/3 | 3/3 | 3/3 |
| T01 | mlx:LiquidAI/LFM2.5-VL-3B-MLX-8bit | 2/3 | 2/3 | 2/3 |
| T01 | mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | 3/3 | 3/3 | 3/3 |
| T05 | mlx:LiquidAI/LFM2.5-VL-3B-MLX-8bit | 3/3 | 3/3 | 3/3 |
| T05 | mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit | 3/3 | 3/3 | 3/3 |

## Named failure shapes

Counts of flagged rows per model (answered_decoy, band_trap, and so on).

- apple-vision: missing 6
- gemma4-e4b-warm: autocorrected 1, band_trap 1
- minicpm-v4.6: invented_defect 1
- mlx:LiquidAI/LFM2.5-VL-3B-MLX-8bit: band_trap 1
- mlx:mlx-community/Qwen3.6-27B-4bit: hallucinated 3
- mlx:mlx-community/Qwen3-VL-4B-Instruct-4bit: band_trap 1
- mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit: assumed_normal 1
