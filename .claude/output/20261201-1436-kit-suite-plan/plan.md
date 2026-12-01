---
reader: owner
---

# The image kit as a suite you work with

The owner's ask, 2026-12-01: "I just want an overall well-rounded suite I can work WITH (instead of hammering an image model raw) for various use cases, and even share the ./imaging tooling with someone else to use and bring their own keys. Ofc a claude session can steer but I want to build up the suite DESPITE it."

## The gap in one line

The kit draws well enough and is easy to share, but it cannot tell you when a picture got your request wrong. All of that knowledge lives in the eval (`probe/imagegen/checks.py`), which only an agent runs. So today the person, or a Claude session, is the checker, and the way to a good picture is more tries by hand.

## What the kit already has

Threads, a queue, 1 to 4 tries per request, marked-area edits, Compare, Improve my prompt, seven styles, a prompting guide, and Gemini and GPT models with your own key. It also has a Check that reports how much of the picture changed. It is standalone (`imagine-kit/` uses nothing else in the repo), and it installs on Mac and on Linux with an NVIDIA card.

## Use cases, and what the kit can check for each

| Use case | Example | Can be checked without a model | Exists in the eval | In the kit today |
|---|---|---|---|---|
| A number of things | "five red circles" | count of objects of a colour, on a plain background | yes | no |
| Words in the picture | a poster, a sign, a price | read the text back and compare | yes, Mac only (Apple's text reader) | no |
| Where things are | "red cube left of a blue ball" | positions of coloured objects | yes | no |
| Product shot on a plain background | a mug on white | background plain, one object | partly | no |
| Recolour one thing in a photo | "make the mug blue" | colour on the object, shading kept, rest unchanged | yes | change % only |
| Remove a thing | "remove the mug" | the area looks like its surroundings, no outline | yes | change % only |
| Add a thing, or put A into B | "put the teapot on the desk" | the rest unchanged; the thing itself needs eyes | partly | change % only |
| Relight or restyle a photo | "make it night" | layout kept; local lights, not one dimming | yes | no |
| Hands | an open hand | finger lengths in order, fingertips not crowded (probe below) | no | no |
| Faces staying the same person | a smile edit | not checkable without a model | no | no |
| Taste: does it look good | any | no | no | no |

The last two stay with the person. Everything above them is a measurement the eval already makes or is about to.

## The proposal

Move the checks into the kit, and let it use them on every picture it makes.

1. **It reads your request for things it can check.** It finds a number and an object, quoted words, left/right/above, a colour on an object, and "remove", using plain rules and no model, so it works the same with every engine, including Gemini and GPT on someone else's key.
2. **It checks the picture and says what it found.** "Asked for 5 circles, counted 6." "Asked for 'RUN IT YOURSELF', read 'run it youreef'." "Could not tell: the background is busy." It never claims a pass it did not measure.
3. **It keeps the tries that pass.** With 4 tries, it shows the ones that passed first. If none pass, it says what failed, so the next prompt can say so. This is the "pick, don't fix" route from the hand proposal, used for everything.
4. **It suggests the fix it knows.** The eval found prompt shapes that work better: spell out the arrangement for counts (A2w passed 2 of 3 where A2 passed 0 of 3), keep text short, edit one thing at a time. When a check fails, the kit offers the matching rewrite from the prompting guide.

The command line gets it first: `./imagine gen` and `./imagine check N` report the checks, and `--keep-best` keeps passing tries. The page is deferred (owner, 2026-12-01), so it is not touched unless the owner lifts that.

## Couplings the owner should know

- **The page.** The checks would matter most on the page, which the owner deferred. The command line and the record (`data/history.jsonl`) carry them until then.
- **Cloud models.** The eval is local only by the owner's ruling (2026-11-29). The checks themselves need no key, so they work on Gemini and GPT pictures someone else draws; this plan spends no key.
- **Text on Linux.** Reading text back uses Apple's text reader. On Linux the text check would say "cannot tell" until a reader such as Tesseract is added.
- **One copy of the checks.** The kit must stay standalone, so the checks move into `imagine-kit/` and the eval imports them from there. Two copies would drift.
- **Hand check dependency.** MediaPipe adds about 70 MB (it brings OpenCV). It would be an optional install; without it the hand check says "cannot tell".

## Checks derived from the owner's complaints

Method from `~/.claude/conventions/animation-guide.md` section 8: a check exists because someone could complain, and one note names a class. The owner's notes on the 2026-12-01 renders page are the complaints.

| Complaint, in the owner's words | Class | Claim a check can test | Instrument | State |
|---|---|---|---|---|
| "3 fingers + 1 thumb = 4 digits" (r05) | wrong number of parts | five digits on one hand | fingertip crowding plus finger length order (probe) | probing |
| "spacing between fingers is so even its straight up wrong" (r15) | too regular to be real | gaps between fingertips vary | spread of the gaps | probing |
| "No faces in the frame, just the chin" (r25 to r30) | subject cut by the edge | the asked subject is whole inside the frame | face or person box touching the top edge | not built; needs a detector |
| "Looks like a bad photoshop edit, stands out" (r37) | an added thing does not belong | the changed area matches its surroundings | grain, sharpness, contrast and colour cast inside the change against a ring around it | not built; measurable |
| "the small frame is too detailed against the main image" (r39) | same class as r37 | as above, on detail | fine-detail level inside against outside | not built; measurable |
| "The hot air does not fit coherently visually" (r35) | same class as r37 | as above | as above, plus light direction (hard) | partly measurable |
| "the sky looks incomplete" (r41) | unfinished regions | no flat, detail-free patch where the scene has detail | detail map holes | not built; measurable, may misfire on real skies |
| "uncanny in smoothness of textures" (r34) | too smooth to be real | texture detail at photo levels | fine-detail level against real photos | not built; needs a real-photo baseline |
| "teapot is flipped" (r22) | mirrored object | the placed object keeps its source orientation | match the object against its source both ways | not built; measurable with the source |
| watercolour and anime called slop (r41, r42) | taste | none | the person | stays with the person |

Three of these (r35, r37, r39) are one class: something added to a picture that does not belong. That is the next check worth building, because every add and place edit hits it and it can be measured without a model.

Every `check` report should also say what it did not check, so a pass is not read as "looks good": "Not checked: how it looks, faces, hands."

## Slices, in order

1. The checks move into the kit as one module; the eval imports it; both test suites still pass.
2. The request reader for counts and quoted text, `./imagine check N` reporting them, with tests built from the eval's own fakes.
3. `--keep-best` on `gen`, and the record keeps each try's check result.
4. Position, recolour, remove and relight, read from the request.
5. ~~The hand check~~ Dropped: the keypoint probe failed on real photos (docs/12, "What the probe found"). A digit count waits for the SAM 3 trial. In its place: the "added thing does not belong" check for r35, r37 and r39.
6. A short guide section: what the kit checks, what it cannot, and how to read a failure.

Each slice ends with the kit's tests, the eval's selftest, `scripts/verify.sh`, and a review round, per the owner's standing order.


## Owner ask, 2026-12-01 evening (verbatim)

"Add some examples to the image kit that can't be deleted + other things like workspaces to manage image collections (basic workspaces, CRUD and rename and switch, no auth). How about you note it down and keep going with all you have in your list, drive through compaction, feel free to call adv review subagents but not too many, and if you want maybe one or two fable subagents for ideation or streamlining or diagnosing fundamental/structural gaps"

Order now: workspaces, built-in examples, the not-checked line, more of the request read (position, recolour, remove, relight), the checks guide, then the older list (Linux text reading, SAM 3 digit counts, vision plan steps, model trials, eval-suite review). The page stays deferred: workspaces and examples land in the data, command line and server, and the page shows the current workspace without code changes.
