reader: owner, and the agent fixing the kit page

# Imagine Kit UI re-audit (round 2)

Target: `imagine-kit/app.html` (1280 lines) and `imagine-kit/kit.py` after commits 5180d39, f4cb06d, e6238a9, read as one diff and then in full. Driven with Playwright in an isolated browser context against my own stand-in server on port 6287, throwaway data in this folder's `data/` (41 seeded images: one 25-image thread, 15 one-image threads, one 600-character prompt) and `data-empty/`, `net-empty/` or `net-remote/` (one machine at an address nothing answers). Launcher: `run.sh MODE [DATA]`; seeder: `seed.py`. Every screenshot named below is in `shots/` and was read back. The owner's `imagine-kit/data` was never opened.

The short version: the round-1 fixes mostly hold on the path they were written for, and five are clean. But one fix (the one-line header title) broke the whole desktop layout for any thread whose name is wider than the header, which is the default for every unnamed thread with a long first prompt. The page then grows to 1139 to 6020 px wide and the main button, the image tools, Help and View all leave the screen. Several other fixes work only in the state they were tested in: the failure notice clips its own advice, the "key saved" line never shows while an image is open, the rail still shifts under the pointer when a new thread lands, and a reload restores the words but not the marked area they were about.

## 1. Round-1 findings, re-tested

fixed = held under attack · partly = the named case works, a sibling case still fails · not fixed · regressed = the fix made something worse.

| # | Finding | Status | Evidence (screenshot, measurement) |
|---|---|---|---|
| F1 | Errors and progress off-screen in a long thread | partly | `03-nonimage-long-thread`: refusal visible at x 972-1422 and the strip keeps image 40 in view. But with a failure on screen, progress is squeezed to 100-276 px and the running card's Stop is cut off (`06-progress-and-failure-together`, measured line 276 px wide, content 823 px). See N3. |
| F2 | Thread names unreadable on desktop | fixed | `02-robot-thread`, `13-rail-tip-long-name`: the name shows beside the rail on hover and on keyboard focus. Nit: no length cap, a long name makes a 346 px tall tip over the image details (N14). |
| F3 | Make image silent on an out-of-range option | fixed | `19-option-step-mismatch`: Options opens at Width with focus and a message; Cmd+Enter takes the same path. Server refuses a seed past 2^31 in words (`20-seed-too-big-server-refusal`). Nit: width 1000 is in range; the message says "out of range" for a step mismatch. |
| F4 | "Sent to Google" while the words go to another machine | fixed | `38-remote-gemini-label`: "Gemini image · on studio-mac, then Google", tooltip names both hops, matching kit.py:635. `40-remote-unreachable`: failure in words ("The other machine did not answer"), words put back. UNCONFIRMED: a real remote forwarding to a cloud model (no second machine). |
| F5 | A saved key can never be replaced | partly | `35-model-panel-change-key`, `36-change-key-box`: Change and Forget exist, Enter saves (`33-key-enter-short`). But the "key is saved" line never appears while an image is open: `keyNote` is set (measured) and the notice shows the image's model instead (`37-after-key-save-change-mode`). Cause app.html:570 and 585: after saving, the notice is about `drawer()`, which is the open image's local model. |
| F6 | Mid-queue failure hidden, words lost | partly | `05-first-failure-mid-queue`: announced while others run, "make the wall blue" put back, failures counted. But the count also counts an unrelated message (N5), only the last of six failed requests is named, and the notice cuts its own text mid-line (N4). |
| F7 | Anonymous queue cards, no stop-all | partly | `04-queue-six`: cards show words and "Stop all 6" exists. But five follow-up cards (Try again x2, 3 more tries) all read "a long thread: a portrait o..." because a follow-up's label is the original prompt (kit.py:1365, app.html:797). Stop all also stops a model download (N11). |
| F8 | No loading state for a new image | partly | `09-new-thread-drawing`: stage and header now say "Drawing ...". The rail still has no tile for the thread, and the box below still says "The first image of a new thread" with Make image, which would start a second new thread (app.html:743, 1034). |
| F9 | Rail reorders under the pointer | partly | `10a`/`10b`: pointer on "a desert road"; a new thread lands in the background and every tile moves down 60 px, so the pointer is now on "a paper lantern festival". Newest-made-first order (app.html:654-656) still inserts at the top. A tile's picture still changes with every landing (robot tile turns green in `25-check-what-changed`). The scroll-into-view half works (narrow row centred in `matrix-768-md-dark`). |
| F10 | Marking dims the whole window | fixed | `16-mark-drawn`: shade stays on the image. |
| F11 | Marking fragile, no keyboard | partly | Measured: a click with an area marked keeps it; a new drag replaces it (`17-mark-redrawn`). No keyboard path: only pointer handlers, app.html:972-991. |
| F12 | Try again ignores "cannot draw" | fixed | `28-lowram-try-again-light`: Try again, 3 more tries and Same start all refuse with words, no job queued. |
| F13 | Model button contradicts itself | partly | The dot, label and notice now agree (`29-pick-gemini-on-klein-image-light`). But picking Gemini while an image is open changes nothing visible, so the pick looks ignored; and the notice now changes with the About/New image switch up to a second late and moves the image (N8). |
| F14 | Long titles break header, phone rail, rename | regressed | Header clamp (app.html:124) causes N1, the worst defect on the page. Phone and tablet rail still unclamped: one long name makes the thread row 454-617 px tall (`matrix-768-md-dark`, `matrix-390-md-light`). Rename `maxlength=80` works. |
| F15 | Image below the first screen on tablet and phone | not fixed (not attempted) | Image top 723 to 963 px at 390 wide, 735 to 945 at 768 (measured, all sizes, both themes); `matrix-390-md-light`. |
| F16 | No feedback or undo on delete | partly | Copy fixed ("Delete the thread and its 27 images", `27-delete-thread-armed`). Delete still silent, no undo (`26-after-delete-image`). Deleting an image also leaves a false measurement on screen (N2). |
| F17 | Focus looks like "selected" | partly | `14-focus-rail`, `15-focus-strip`, `48-focus-on-open-tile-light`: a distinct outer ring, both themes. Still one tab stop per tile: 65 visible stops in a 25-image thread. |
| F18 | Download flow loses its context | not fixed (not attempted) | `42-downloading`: explanation gone, stale "cannot draw yet" error beside "3 of 16 GB". Completion UNCONFIRMED (stand-in never flips ready). |
| F19 | Source-image edges | partly | `21-five-more-sources`: "Only four images fit, so 2 were left out"; non-images named; + disabled at four. Start loosely still leaves sources 2-4 looking active and pushes the tools to their own row (`22-start-loosely-four`). The disabled +'s tooltip is unreadable (N10). |
| F20 | Restored draft forgets what it was for | partly | Whole-image and new-image drafts restore correctly. A draft written for a marked area comes back as a whole-image change: "make the hat red" returns as "About image 40 / Change image 40", mark null (`18-draft-mark-lost-after-reload`). Same start and source view are not saved either (app.html:514-517). |
| F21 | Four answers to "what are my words about" | not fixed (not attempted) | `24-use-source-from-source-view`: tag "A source of image 46", greyed "About image 46", "New image" pressed, button "Rework this", and the hint still says the result joins this thread as a change. |
| F22 | Terminal words in the page | partly | "cannot draw here" wording fixed. The notice now says "pick it under Runs on, beside the main button (in a terminal: ./imagine servers)" on a computer with no other machines, where Runs on does not exist (`34-no-engine-no-servers`, `#whereWrap` hidden measured). Runs on lives inside the model panel, not beside the button. Rows still read "Cannot run on this computer ... Runs on a 16 GB Mac" (`35-model-panel-change-key`). kit.py:845, 868; app.html:552, 590. |
| F23 | Accessibility gaps | partly | Progress no longer ticks aloud (app.html:443); placeholder now #5c5c63 light, #a4a4aa dark (measured); Enter saves a key. An image the page shows directly on landing is announced to nobody (`#ready` is only used for offers, app.html:1118-1121). Model rows remain colour-dot only for state. |
| F24 | Small shifts and dead tokens | partly | Rail scales with text size (rail tiles 50/56/62 px measured). Check what changed still pushes the image down 17 px (274 to 291, `25-check-what-changed`). Theme control still a blind toggle. |
| F25 | Results land unannounced; reload loses place | not fixed (not attempted) | Sent "make it night", then Try again: image 44 joined the strip with no offer, only 45 was offered (measured strip 25 to 26 with no offer). Reload opened the most recent thread, not the open one (`08-reload-dismissed-failure-back`), unless a draft names an image. |

Counts: fixed 5 (F2, F3, F4, F10, F12) · partly 15 · not fixed 4 (F15, F18, F21, F25) · regressed 1 (F14).

## 2. New findings, ranked by damage

### N1. A long thread name pushes the whole desktop page off the screen (regression from F14)
- **What a person sees:** open any thread whose name is wider than the header. The page becomes wider than the window: the main button is cut ("Change im"), the image tools, Help, View and the "ready" offer are off to the right, and the page scrolls sideways. A legal 80-character name does it at 1024 wide in Medium and Large text; an unnamed thread with a 600-character first prompt does it at every desktop width (page 4628 px wide at 1440, 6020 px at 1024 Large).
- **Why it hurts:** unnamed threads take their first prompt as the name (app.html:507), and long prompts are normal, so the first thing a person sees can be a page with no visible button.
- **Evidence:** `01-long-thread-1440-dark` (no image, no box, no tools on screen), `12-80char-name-1024-md-dark`, `matrix-1024-lg-light`; measured scrollWidth 1139 (1024 md), 1298 (1024 lg), 4628 (1440 sm, long prompt). Cause: `.head h2 { white-space: nowrap }` app.html:124 inside `body { display: grid }` with no column template, app.html:41, so the auto column grows to the title's full width.
- **Fix direction:** `body { grid-template-columns: minmax(0, 1fr) }` (measured: page back to 1024, main button right edge 989, Help at 966), and give `.head` `flex: 1 1 0`. Add a probe for scrollWidth with a long title to the screen check.

### N2. Deleting an image leaves a false measurement under the next one
- **What a person sees:** run Check what changed on image 46 ("100.0% changed from its first source"), delete 46. Image 45 opens with the same line under it, though 45 was made from the prompt alone and has no source.
- **Why it hurts:** the page states a measurement about an image that was never measured, which is exactly the kind of claim the kit is built not to make.
- **Evidence:** `26-after-delete-image-1440-dark` (taken right after the delete) and `27-delete-thread-armed-1440-dark` (image 45, "From the prompt alone", "Measured: 100.0%..."). The delete handler app.html:950-953 resets the selection but not `checkSay`; letGo() and the strip click do reset it.
- **Fix direction:** clear `checkSay` (and compare) wherever the selected image changes, in one place.

### N3. With a failure on screen, the running request's Stop is cut off
- **What a person sees:** three requests queued and one fails. The failure takes half the band; progress gets 276 px for 823 px of cards; the running card is cut mid-word and its Stop is hidden; no scrollbar shows.
- **Evidence:** `06-progress-and-failure-together-1440-dark`; measured line 688-964, first card 806-1035. At the moment of the first failure the line was 100 px wide for a 230 px card. app.html:200 (`.foot { overflow: hidden }`), 213-214 (`#fail` fixed at min(30em, 50%), `.line` max 50%).
- **Fix direction:** progress keeps a minimum of one full card; the failure shrinks first, or moves above the band.

### N4. The failure notice cuts its own advice in half
- **What a person sees:** the second line of a failure, the part that says what to do, is sliced through the middle or missing: "Use a photo or picture file, such as JPEG or", "Remove one from the writing box to add", "It may be asleep, switched off..." invisible, a counted failure shows two and a half lines.
- **Evidence:** `05-first-failure-mid-queue`, `07-failcount-after-upload-refusal`, `21-five-more-sources`, `40-remote-unreachable`. app.html:216-217: the notice is one tile high and its words scroll inside with no sign that they do.
- **Fix direction:** let the notice grow (the band can grow upward over the strip without moving the image) or put the fix line in a tooltip; never a hidden inner scroll.

### N5. The failure count counts things that are not failures
- **What a person sees:** a .txt is refused ("That file is not an image"), then one render fails. The notice says "2 requests failed" and the refusal is gone.
- **Evidence:** `07-failcount-after-upload-refusal-1440-dark`. app.html:833 counts any content in `#fail` as a prior failure.
- **Fix direction:** count failed jobs, not notice contents; keep a refusal separate from job failures.

### N6. A dismissed failure comes back on every reload and in every new tab
- **What a person sees:** dismiss "...robot gar... failed", reload: it is back, now over a different thread with nothing to say which.
- **Evidence:** `08-reload-dismissed-failure-back-1440-dark`. `showError.seen` lives in page memory only, app.html:830-834; the server keeps the failed job in `state.jobs`.
- **Fix direction:** announce only failures that happen while this page is open (ignore failures older than page load), or remember dismissals.

### N7. "The kit is not running" never clears when the kit comes back
- **Evidence:** `46-server-gone-dark`, then `47-server-back-notice-stays-dark`: the page is live again (threads, image, buttons) under the red "Start it again ... then reload this page". app.html:1087 sets it; nothing clears it on the next good refresh.
- **Fix direction:** clear an `offline` notice on the first successful `/api/state`.

### N8. Switching between "About image" and "New image" moves the image a second later (from the F13 fix)
- **What a person sees:** with a key missing for the picked model, press New image: nothing happens at the top for up to a second, then a 180 px key notice drops in and the image moves down 59 px (312 to 371). Press About image and it goes away again. Before that second, the top still says the other model's problem while the button names Gemini.
- **Evidence:** `31-new-image-mode-gemini-needs-key-light` (old klein notice, Gemini on the button) then `32-new-image-mode-after-refresh-light`. The setup notice follows `drawer()` (app.html:570) but only redraws on the 1 s refresh or a model change; the mode buttons do not call `renderSetup()` (app.html:1182-1185). The notices sit above the image (app.html:373), so every change in height moves it.
- **Fix direction:** call renderSetup with the mode switch, and float or reserve the notice so its arrival does not move the image.

### N9. Disabled "Add an image" shows an unreadable, see-through tooltip
- **Evidence:** `23-add-disabled-at-four-1440-dark`: the tooltip text runs into "Start loosely" and the Keep slider behind it. The tooltip is the button's `::after`, so it inherits `opacity: .55` from app.html:170.
- **Fix direction:** dim the icon, not the button (`#addPhoto[aria-disabled=true] svg { opacity: .55 }`).

### N10. Stop all also stops a 16 GB download
- **What a person sees:** a download and a render queued: "Stop all 2" sits beside them, and the confirm stops the download too. The page says nothing about the download in the button.
- **Evidence:** `43-stop-all-includes-download-dark`; app.html:814-821 (`live()` includes downloads).
- **Fix direction:** Stop all covers renders only, or says "Stop all, including the download".

### N11. Advice that cannot help: "pick another model" for a change
- **What a person sees:** on a computer that cannot run klein, with a klein image open, the notice says "You can still make images here: pick Gemini image or GPT image". Picking Gemini changes nothing; "Change image 45" stays blocked, because a change always uses the image's own model.
- **Evidence:** `34-no-engine-no-servers-dark`, `29-pick-gemini-on-klein-image-light` (Gemini picked, button still "klein · cannot draw here"). app.html:589-591 (advice), 611 (drawer rule).
- **Fix direction:** in change mode, say the image cannot be changed here and offer "Use as source" with a model that can draw, or New image.

### N12. The model panel says "Cannot run on this computer" for the model that is about to draw
- **What a person sees:** with Runs on set to studio-mac, the panel shows klein with a red dot and "Cannot run on this computer", while the model button says "FLUX.2 klein 4B · on studio-mac" with a green dot.
- **Evidence:** `39-remote-model-panel-dark` vs `40-remote-unreachable-dark`; row status ignores Runs on, app.html:552-555.
- **Fix direction:** row status and dot use the same rule as `blocked()` (app.html:613-618).

### N13. "Drawing ..." while the request is still waiting
- **Evidence:** `43-stop-all-includes-download-dark`: stage animates "Drawing a lighthouse" while its card says "Waiting its turn" behind a download. app.html:861-864 treats queued as drawing.
- **Fix direction:** "Waiting to draw ..." until the job is running.

### N14. Rail name tooltip has no length cap
- **Evidence:** `13-rail-tip-long-name-1440-dark`: a 346 px tall tip covers the image details. app.html:118 (no max-height or line clamp). A long-named thread near the top of the rail would also push the tip above the window (centred with translateY(-50%), app.html:119, 702), not induced.
- **Fix direction:** clamp to three lines with an ellipsis; keep the tip inside the window.

## 3. States I could not induce

- UNCONFIRMED: a download finishing or failing. The stand-in download never flips the model to ready and cannot fail.
- UNCONFIRMED: a real remote machine that answers, and a remote forwarding to a cloud model. Only the unreachable path ran.
- UNCONFIRMED: a provider rejecting a key, and a saved key turning a cloud model ready. In the stand-in, a cloud model's readiness ignores saved keys (kit.py:205).
- UNCONFIRMED: real portrait and landscape photos (the stand-in draws 256 px squares).
- UNCONFIRMED: phone "ready" offer covering the foot (F15 part); not re-run, app.html:298 unchanged.
- UNCONFIRMED: two failures inside one second. The counter reads only the newest failed job per refresh (app.html:830), so two at once would count as one; not induced.
- Keyboard-only marking: confirmed absent by code (app.html:972-991), not driven.

## Cleanup

Server on 6287 stopped; my isolated tab closed (the other tab, on 6286, belongs to another session and was not touched). `data/`, `data-empty/`, `fixtures/`, `net-remote/` stay here for reruns with `run.sh`. `data/keys.json` holds only the stand-in key "stand-in-key-not-real-0123456789".

## Round 3: screenshot check of the N8-N14 and F5 fixes (2026-11-30)

Run against `run.sh nokey | base | missingk | noengine | remote`, 1440x900 light unless noted. Shots are `shots/r3-*`.

| Item | Verdict | Evidence |
|---|---|---|
| F5 | fixed | `r3-11`: "The Google key is saved, on this computer only." shows with image 45 open (Change the Google key, Enter). |
| N8 | partly | `r3-03`, `r3-04`: the key notice follows the mode switch at once. The image still drops ~98 px when a top notice arrives (273 to 371), and the F5 confirmation moves it too (`r3-11`). Not changed: floating the notice is a layout call for the next round. |
| N9 | fixed | `r3-05`: solid, readable tooltip over a dimmed +. Disabled state forced with `aria-disabled`; the real four-source state was not induced. |
| N10 | fixed | app.html:839 and 847 leave downloads out; `r3-16`: a download plus one render shows no Stop all. |
| N11 | fixed | `r3-24`: "Image 49 was made with Qwen-Image, so it cannot be changed here. Use it as a source..." Nit: the engine line above it still says "pick it under Runs on" with no other machine set up (engine_fix comes from kit.py). |
| N12 | fixed | `r3-25`: with Runs on = studio-mac, klein and Qwen rows read "Draws on studio-mac" with green dots. |
| N13 | fixed | `r3-23` (1024 dark): a new thread queued behind three renders reads "Waiting to draw" and the header "A new thread, waiting its turn". |
| N14 | fixed after a follow-up | `r3-06`: three lines and in the window, but a sliver of a fourth line showed under the ellipsis (the clamp clipped at the padding edge). Vertical padding is now a same-colour border; `r3-07` shows a clean cut. |

New defect found and fixed: with Stop all showing, the progress line shrank with the image shelf and scrolled inside itself, so in a long thread only one and a half cards were visible (`r3-16`, `r3-17`). Now the shelf gives up room first (`flex-shrink: 100`) and cards narrow to 12em before the line scrolls. A 60% cap was tried and dropped because it left 430 px empty in a one-image thread (`r3-19`). Checked: 30-image thread with 3 renders at 1440 (`r3-21`) and 1024 dark (`r3-22`): every card whole, the open image still in the shelf; 8 renders (`r3-20`) fill the band and scroll.

Not checked here: the phone layout (F15, open), and the download card's finished state (the stand-in download never flips the model to ready).
