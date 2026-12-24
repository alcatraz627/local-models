---
reader: the owner deciding what to fix in the image tools, or an agent extending the eval
---

# Image generation eval

This is the design of the eval for the local image tools, `lm imagine` and the studio (`lm studio`). It says what the tools can do today, what the eval asks of them, and how each answer is checked. The eval exists to be run again after every change, so a change shows up as named tasks that got fixed or broke.

How to run it is in `probe/imagegen/README.md`.

## What it measures

The owner's measure is result per unit of their effort, counting rework. An image that takes three tries costs more than a slower one that lands first time.

So the eval reports two things for every task:

- **Usable.** How many seeds gave an image that did what was asked. One seed is one try.
- **Seconds per usable image.** The median render time, times the tries it took to get one.

It reports no single score. A total stops moving once most tasks pass, while the hard ones stay broken.

## What is installed

Measured from the caches on 2026-11-29, not taken from the docs.

| Model | On disk | Reached by | Can rework a source |
|---|---|---|---|
| FLUX.2 klein 4B | 15 GB | `lm imagine -m flux2`, studio default | yes, studio only |
| Qwen-Image | deleted 2026-12-01 | was the `lm imagine` default; `-m qwen` re-downloads it | no |

Not installed: FLUX.1 schnell and dev. `lm imagine -m schnell` refuses with the download command.

The two tools share the weights and nothing else.

| | `lm imagine` (`bin/imagine`) | Studio (`imagine-kit/kit.py`) |
|---|---|---|
| mflux version | 0.19.0 | 0.18.0 |
| Default model | Qwen-Image, 20 steps, guidance 4 | klein, 4 steps |
| klein steps | 8 | 4 |
| Prompt rewrite | `--enhance` | `improve`, the Improve my prompt button |
| Rework from an instruction | no | yes |
| Marked area, combined sources | no | yes |

## The settings a person can turn

### lm imagine

| Setting | What it does |
|---|---|
| `-m` | picks the model and its default steps |
| `--enhance` | a small language model rewrites the idea first |
| `--style` | adds a fixed list of style words |
| `--steps`, `--guidance`, `--seed`, `-W`, `-H`, `--quant` | passed to mflux |
| `--neg` | a negative prompt, kept only for Qwen-Image and dev |
| `--from`, `--strength` | start from an image and drift from it |
| `refine N` | same seed, the prompt plus a few words |
| `critique` | a vision model's opinion of a result |

Three things about these are easy to miss.

- `--enhance` gives up after 20 seconds and then draws the original words with no notice.
- `--neg` is dropped for klein, though the klein program accepts a negative prompt.
- klein has no download check. The check that refuses a half-downloaded model needs a repo name, and the klein line sets none.

### Studio

| Setting | What it does |
|---|---|
| `--model` | klein or Qwen-Image |
| `--from`, up to four | rework the sources from an instruction |
| `--loose` | start from one source and drift |
| `--area` | keep a change inside a box |
| `--style` | adds one style sentence, never on a rework |
| `--steps`, `--seed`, `--size` | passed to mflux |
| `improve` | a language model, or a template, rewrites the words |
| `check N` | the share of pixels a rework changed |

Things to know:

- A rework comes back at 1024 pixels on its long side, whatever the source's size.
- A marked area is cut out with a 25% margin, reworked alone and blended back. The model never sees the rest.
- `improve` runs at temperature 0.4, so the same idea is rewritten differently each time.
- The command line has no guidance and no negative prompt.
- Only klein can rework. Qwen-Image has no edit program set.

Neither tool looks at its own result. `critique` and `check` run only when asked, and nothing retries.

The line each of these comes from is under Sources.

## The tasks

37 tasks in 13 classes. A stack is one tool with one group of settings, for example the studio with klein at 4 steps.

| Class | Tasks | What a person asked for | How it is checked |
|---|---|---|---|
| count | A1 to A3 | exactly 3, 5 and 8 shapes of one colour | objects counted by pixel measurement |
| layout | A4 to A6 | left and right, opposite corners, above and below | the centre of each coloured object |
| color | A7, A8 | a blue banana; a green apple beside a red pear | share of the frame in each colour family |
| negation | N1 | a street with no people and no cars | a vision model's read |
| text | X1 to X4 | one word, three words, a headline with a subtitle, a price | Apple Vision reads the words |
| style | ST1 to ST3 | the watercolour, anime and photo styles | a vision model's read, then a person |
| people | P1, P2 | an open hand; two people shaking hands | P1: SAM 3 counts the digits, and a hand with five waits for a person. P2: a person |
| edit | E1 to E7 | recolour, add, remove, make it night, a large photo | colour inside the object's box, change outside it; a recolour must sit on the object's own shape and keep its shading, a removal must carry the surround's grain, night must be more than one brightness curve |
| area | R1 to R4 | a change kept inside a marked box | zero changed pixels outside the box and its margin; an added object (R2, R4) waits for a person |
| multi | M1, M2 | an object from one photo placed in another | the scene's edges kept, the object's colour present, then a person |
| loose | L1 | a watercolour of a photo | the photo's edges kept, most pixels changed |
| repeat | C1 | the same request and seed twice | identical pixels |
| reworded | A2w, A3w, N1w, X3w | four of the tasks above, with the prompt rewritten by hand | the same check as the task it rewords |

The exact prompts, boxes and limits are in `probe/imagegen/tasks.json`. The ids are what `run.py --tasks` takes.

The reworded tasks try a prompt fix before anyone builds it. Where the reworded prompt does better, a rewrite rule in the tools could do the same for every prompt of that kind.

### Why the prompts look the way they do

The adherence prompts ask for flat shapes on a plain white background. That is what lets a script count and place the objects. A photo of five apples would need a model to count them, and a model's count is not evidence.

The edit tasks start from four fixed photos in `probe/imagegen/sources/`. klein drew them once. Each has one object of a colour nothing else in the photo has, so its box and its colour can be measured before and after.

### What one setting changes

Some stacks differ from another in one setting. The report pairs them and counts the renders that setting fixed and broke.

| Pair | The one difference |
|---|---|
| `kit-klein` and `kit-klein-s8` | 8 steps in place of 4 |
| `kit-klein` and `kit-klein-improve` | Improve my prompt |
| `cli-flux2` and `cli-flux2-enhance` | `--enhance` |
| `kit-klein` and `cli-qwen` | Qwen-Image in place of klein |

## How an answer is trusted

Model confidence is never a check. Each check has one of three levels, and the level decides which status a render can get.

| Level | What it is | Best status it can give |
|---|---|---|
| measured | pixel counts, pixel differences, colour shares, Apple Vision text | `pass` |
| a model's read | one closed question to the local vision model | `vlm-pass` |
| a person | a recorded verdict | `human-pass` |

Rules that follow:

- A measured failure always wins.
- A measurement that cannot read an image gives `unmeasurable`. It never counts as usable.
- A task with a person's slot stays `needs-human` until someone looks.
- A crash inside a check is "cannot tell", not a failed image.

The measurements are the repo's own instruments: the `see count` measurer in `lib/measure.py`, and `mac-ocr`, which `see --ocr` wraps. They are called directly so a run of 160 images does not fill the `see` history.

The selftest holds each check to both sides: a picture it must pass and one it must fail.

A second agent then tried to break the checks and found nine ways to get a wrong pass. Each is closed and has its own picture in the selftest:

- two shapes that touch, counted as one
- a marked-area edit whose margin was painted over
- an object "removed" by recolouring it
- a sign that says more than the words asked for
- a faint tint over a whole edited image
- a coloured backdrop taken for a missing object
- an object near the middle taken for one in a corner
- a sky blue that was named gray
- a person's verdict carried over to a new image

Twelve guards were also broken on purpose, one at a time, and each turned its own check red.

### Where the first run corrected the checks

Two checks failed good images in the first run, and one passed a bad read. All three were found by opening the images.

| What the image showed | What the check said | Change |
|---|---|---|
| a red cube left of a blue sphere, joined by one soft shadow | no red object, no blue object | objects are found by colour, not by standing out from the background |
| a street made dark, every building in place | layout lost | edges are measured against their own neighbourhood, so darkness does not hide them |
| a hand with four fingers, and one with six | the vision model answered "5" both times | a question to that model never decides a people or style task; a count by SAM 3 may fail a hand (below) |

The 2026-11-30 audit then scored crude fakes with the real task checks, and 7 of 9 passed on measurement. A second, third and fourth review built new fakes against the fixes, and some passed again each time; the table carries every round. Each fake is now a selftest picture that must not pass, and each new rule has its own fake that breaks only it.

| Fake | What let it pass | Change |
|---|---|---|
| the object's box painted one flat colour (E1, E2, E3, R1); then a flat sticker of the object's shape with grain added | only the colour's share of the box was measured; then only the amount of detail | `recolour`: the new colour must sit on the old object's shape (real edits: under 2% off it; the fakes: 28%), and the object's brightness pattern must follow the source's (real 0.93 to 0.99, floor 0.8; grain or stripes about 0, inverted shading -1) |
| "make it night" as the photo made darker (E4); then the same moved 4 px, half tinted, or with one lit square | darker plus same layout; then any pixel off the curve | `local`: at least 8% of pixels beyond the best single brightness curve (real 20 to 58%; dimming 0%), no shift (real 0 px), and light in at least 4 patches covering 3% or more (real 8 to 21 patches, 7 to 20%) |
| "remove the mug" as a grey smear (E6); then a darkened patch of laptop | fewer edges where the mug stood; then only the amount of grain | `continuous`: the patch must have 0.5 to 1.5 of the surround's fine grain (real 0.88 to 0.99; smear 0.27; noise 18.6) and be within 20 levels of its colour (real 4 to 6; pasted patches 56 to 130) |
| a blue rectangle for a teapot, a red disc for a balloon, noise for a framed picture, a red square for a round sign (M1, M2, R2, R3, R4) | colour present, nothing outside the box changed | a person's slot gates the task; no measurement here can tell a teapot from a blue shape |
| the apple turned green on an all-black frame (E7) | E7 had no check on the rest of the picture | `preserve`, as E1 has |
| a third review's fakes: a flat sticker keeping a trace of the shading, a blurred mug, a cartoon mug in three bands, a night with no lights, a slab of the surround's average colour over the wall-desk line | a matching pattern with almost nothing left of it; light only relative to the fitted curve; one average for the whole box | `recolour` also needs half the contrast and half the fine detail kept, and a pattern match of 0.88 (real 0.93 or more); `local` needs places brighter than the day photo, in 2 or more patches; `continuous` needs the patch's brightness, row by row, to follow the strip beside it (real 0.69 to 0.74); E4 waits for a person, since where a light sits is a judgment |
| a fourth review's fakes (below) | grain, a box share, a copied strip | detail in place, the whole object, no outline |

#### The fourth review's fakes

Five fakes passed after the third round's fixes. Each now fails on a rule of its own.

| Fake | New rule | Limit | Real renders | Fakes |
|---|---|---|---|---|
| blurred or banded mug, grain added | detail sits where the source's did | 0.8 or more | 0.86 to 0.97 | 0.26 to 0.68 |
| mug left 40% grey | grey on the mug's own pixels | 8% at most | under 4% | 13 to 32% |
| handle still red | old colour left on the mug | 2% at most | 0% | 8% |
| strip beside the box, copied in | outline sharpness against the surface beyond | 6 at most | 1.1 to 1.2 | 19 to 39 |

Grain raised the amount of detail without being the mug's own. Coverage was measured as a share of the box, and the mug fills only 60% of it. A copy of the strip follows its rows perfectly, which the row rule rewarded.

## How a round works

1. Run the baseline set and keep its folder.
2. Change one thing in the tools.
3. Run the same set under a new name.
4. `run.py compare OLD NEW` names every render that was fixed, regressed, or stayed broken.

A change to a check is not a change to the tools. After editing `checks.py`, run `rescore` on the old run first, so both runs are scored the same way.

## First baseline, 2026-11-29

171 renders, 169 of them drawn. The run is kept in `probe/runs/imagegen/baseline1/` in the main checkout, and its `summary.md` has every row.

| What was asked | klein, 4 steps, usable seeds | Note |
|---|---|---|
| 3 shapes | 3 of 3 | |
| 5 shapes | 0 of 3 | drew 6, 4 and 7 |
| 8 shapes | 0 of 3 | drew 4 every time |
| left and right, corners, above | 9 of 9 | |
| one word of text, a price | 6 of 6 | |
| three words of text | 1 of 3 | "DALY" for "DAILY"; 3 of 3 at 8 steps |
| a headline with a small subtitle | 0 of 3 | 0 of 10 across every klein stack |
| no people and no cars | 1 of 3 by a model's read | parked cars appear |
| recolour, add, remove, make it night | 12 of 12, two of them by a model's read | |
| the same on a 2048 pixel photo | 0 of 1 | comes back at 1024 |
| a marked area | 5 of 5 | 0 pixels changed outside the area and its margin |
| two photos combined | 4 of 4 | the teapot took the mug's place |
| a watercolour of a photo, by a loose start | 0 of 1 by a model's read | came back as a photo |
| a hand, two people | waits for a person | both hands have the wrong number of fingers |

What one setting changed, over the same task and seed:

| Setting | Renders it fixed | Renders it broke | Pairs |
|---|---|---|---|
| 8 steps in place of 4 | 1 | 0 | 12 |
| Improve my prompt | 3 | 0 | 26 |
| `--enhance` | 2 | 3 | 24 |

Qwen-Image drew nothing. Two renders gave no image in 30 minutes each, and a third was stopped by the memory guard 15 seconds in, at 33 GB, with the desktop in ordinary use.

## A note for an added thing that does not fit

The kit's `check` adds a note, never a verdict, when an edit adds one thing whose fine detail stands out from the scene. It compares the added part with the busier part of the rest of the picture.

| Render | Person's verdict | Ratio | Note |
|---|---|---|---|
| Balloon in the sky (2 pictures) | fail, does not fit | 0.46 to 0.48 | smoother, may look pasted in |
| Round sign made red (2) | fail, bad photoshop | 0.80 | none |
| Teapot on the desk (3) | pass | 1.45 to 1.69 | none |
| Framed picture, called better | pass | 9.2 | none |
| Framed picture, called too detailed | pass | 12.3 | busier, may stand out |

- A thing with exactly the scene's grain measures about 0.8, so the sign's 0.80 cannot be told from a good match. The sign's fault is flat colour, which the recolour checks cover.
- The limits (0.65 and 10) are fitted to these 9 pictures from 3 scenes. That is why it is a note.
- A change over 40% of the picture is a restyle or relight and gets no note.
- It runs only on edits with a marked area. Without one, klein repaints so much that the largest change is often not the addition: on a whole-image balloon edit it measured a repainted wall.
- Smooth subjects read low on their own: an unedited dog photo measures 0.40. An added animal may draw the note when it fits.

## What it does not cover yet

- The cloud models and drawing on another machine. The owner left them out of this round.
- The studio's page. The eval drives the command line, which sends the same request.
- Looks. Beyond the person's slot on eight renders, nothing judges whether an image is good.
- Faces staying the same person across an edit. The 2026-12-01 page showed the people and pet edits without their source photos, so the owner could not judge them. The owner did note that the dog and cat edit (PT2) looks uncannily smooth in its textures.
- Qwen-Image. It never finished a render here: none of the baseline's, and on 2026-12-01 two more gave no image in 30 minutes each, with ordinary apps open. It was deleted that day. The default switched to klein because Qwen-Image could not run on this Mac's memory, not on any quality comparison.
- Sizes other than 1024 by 1024 and 1024 by 768.

## Proposal: check hands against a skeleton

Not built. The owner's labels on 2026-12-01 failed every hand render, and the faults were about bones, not pixels: four digits where five were asked, a half-length stub between two fingers, a palm too wide, a thumb shaped like a finger, fingers spaced too evenly, and index, middle and ring fingers of the same length. The owner's direction was to start from the skeleton as a way to check and to generate, without replacing how hands are drawn now.

### The check

Find the hand's joints with a small keypoint model, then measure the skeleton against simple anatomy. Each of the owner's faults becomes a number with a limit:

| Owner's fault | Card | What to measure |
|---|---|---|
| Bones broken overall | r14 | each finger's three segments, shortening toward the tip; joint angles inside a human range |
| Four digits, or a sixth stub | r05, r06, r07 | digits found, by a separate count (see the caveat below) |
| A stub finger | r06 | each finger's length against its neighbours; a stub is under half |
| Fingers too thick near the base | r06 | each segment's width against its length, read from the outline |
| Palm too wide | r11 | palm width over palm length |
| Thumb too long, set like a finger | r05, r11 | thumb length over index length, the thumb's base against the wrist, and its lower segment's width |
| Named fingers not distinct, two fingers merged | r05, r11 | the length order (middle longest, little shortest), each finger's width, and one outline per digit |
| Spacing too even | r15 | how much the gaps between fingertips vary |
| Two hands merging | r30 | one outline per hand, and five digits on each |

One caveat decides the design: the skeleton cannot count digits.

- A hand keypoint model such as MediaPipe Hands always returns 21 points, five chains of four, so it fits five fingers to any hand-like shape.
- That claim is from the model's documentation and is the first thing to probe.
- The count must come from something that can disagree: fingertips on the hand's outline, or a segmenter such as SAM 3 (tried below).
- The skeleton then checks proportions only.

### What the probe found

The probe ran MediaPipe's hand landmarker on the 10 owner-labelled hand renders and on 10 real CC0 hand photographs. The skeleton is not a usable check on its own.

| Finding | Evidence |
|---|---|
| It always returns five fingers | 21 points at 87 to 99% confidence on every four- and six-digit render |
| A missing digit can show as two fingertips on one finger | one four-digit render had two tips 0.6 apart where real gaps were about 2 |
| That gap does not separate real hands from bad ones | real five-finger hands measured 0.76 to 1.42 (a relaxed or holding hand bunches the fingers); bad renders 0.60 to 1.61 |
| Finger length order caught 2 of 6 four-digit renders | and passed every real hand |
| It found no hand in 5 of the 10 real photographs | a dark background, a hand holding a flower, an elderly hand at the frame edge |

So MediaPipe is not added to the kit. A digit count needs an instrument that segments fingers, or a person. The probe script, overlays and photo manifest are in Sources.

### SAM 3 counts digits (2026-12-01)

SAM 3, a segmenter asked for "finger", returned one mask per digit on every owner-labelled hand. It is a learned detector, so its count is a vision-model read (level `vlm`), never a measurement.

| Set | Prompt "finger" | Prompt "fingertip" |
|---|---|---|
| 12 renders the owner labelled (four, five and six digits) | 12 of 12 exact | 2 of 12 |
| 8 trial hands the main agent counted | 7 of 8; the miss was the agent's error | 2 of 8 |
| 12 drawn hands, three to seven digits (2026-12-24) | 12 of 12 exact; lowest mask score over both sets 0.77 | not tried |

- The one disagreement was klein's seed 102 in the HiDream trial. The main agent counted five from a contact sheet; SAM 3 counted six, and the full-size image has six.
- It catches the renders the vision models misread: every four-digit hand that the default read called five.
- Cost: 3.4 GB of weights (`mlx-community/sam3-image`), a runner from `github.com/Deekshith-Dade/mlx_sam3` in its own Python 3.13 environment, about 0.7 s an image once loaded, and a 6-minute first download.
- Memory: about 8 GB at its peak on one picture, which is where this Mac's own memory guard (`zrecover`) stops a job. A batch must hand memory back between pictures (`mx.set_cache_limit`), or it is stopped at the second or third.
- Not yet tried: real photographs, two hands in one picture, and hands holding things.

**Decision (2026-12-24): SAM 3 may fail a hand on its count; it never passes one.** The bar was 90% of the drawn hands, every owner-labelled hand, and no "5" on a hand that is not five. It read 24 of 24 different hands (95% lower bound 86%). Qwen3-VL-8B, asked in words, read 9 of the 12 drawn hands with the neutral question and 3 of 12 with the test's own. So P1 and P1w use the count: a wrong number is `vlm-fail`, five waits for a person to judge the joints, and a person's verdict outranks the count.

**Decision (2026-12-24): style stays with a person.** The bar was every owner-named style picture read right. The six files are three different pictures, because baseline1 and round2 are pixel for pixel the same. Qwen3-VL-8B reads the watercolour and the photograph right and calls the anime lighthouse a "render", so it misses the bar. No other reader was measured.

Colour and surface faults stay with the person: redness not spread through the fingers (r08), an oily sheen on the joints (r09), fingernails that differ on one hand (r25, r28).

The acceptance bar needs hands that should pass as well as hands that should fail, because every hand the owner judged on 2026-12-01 failed, and a check that always says "fail" would match them all.

- Real hand photographs (CC0, several poses and skin tones) must pass every measure.
- Each owner-failed hand (r05 to r10, and r11 to r16, r30 where the note names a fault) must fail on the measure its note names, not only on some other measure.
- Each measure is reported alone, so one that fails everything shows up on the real photographs.

### Generating with it

Two ways in, in order of cost:

1. **Pick, don't fix.** Draw several seeds and keep the one whose skeleton scores best. This changes nothing about how a hand is drawn; the check only chooses.
2. **Draw from a skeleton.** Give klein's edit mode a reference image of a correct hand pose (a rendered skeleton or a plain photo of a hand) and ask for a photograph in that pose. Whether klein follows a pose from a reference image is unknown and needs a probe before any build.

### Prompt side

Task P1w rewords P1: a hairless hand and wrist (the owner, r09: "just go hairless its fine"), and each digit named with its length and where the thumb sits. It is a separate task so the owner's verdicts on P1 stay attached to the images they judged.

## Sources

| Fact | From |
|---|---|
| Installed models and sizes | `du -sh` on the two cache folders under `~/.cache/huggingface/hub` |
| mflux versions | the `dist-info` folder in each environment |
| The klein program's options | `mflux-generate-flux2 --help`, `mflux-generate-flux2-edit --help` |
| The hand skeleton probe, 2026-12-01 | MediaPipe hand landmarker 1.2.3, script and overlays in the session scratchpad; photos and licences in `.claude/output/20261201-1436-hand-photos/manifest.md` |
| Efficacy as the measure | owner |
| Baseline figures | `probe/runs/imagegen/baseline1/summary.md` and `results.jsonl` |
| The memory guard stopping Qwen-Image | `zrecover log`, the line at 2026-11-30T03:15:05 |
| The nine wrong passes | `.claude/output/20261129-1700-imagegen-eval/sonnet-checks-review.md` |
| `lm imagine` models and default steps | `bin/imagine:33` to `:47`; the klein line is `:43` |
| `--enhance`, its 20 second limit and its silent fallback | `bin/imagine:105`, `:113`, `:117` |
| `--neg` kept only for Qwen-Image and dev | `bin/imagine:420` |
| `refine` adds words to the same seed | `bin/imagine:390` |
| Studio models, steps and the missing Qwen edit program | `imagine-kit/kit.py:64` to `:85` |
| A rework's size follows a 1024 long side | `imagine-kit/kit.py:451`, `:551` |
| `improve` and its temperature | `imagine-kit/kit.py:477`, `:490` |
| No style sentence on a rework | `imagine-kit/kit.py:557` |
| The marked area and its margin | `imagine-kit/kit.py:645`, `:658` |
| `check` and its threshold | `imagine-kit/kit.py:692`, `:707` |

Reviewed 2026-11-29.
