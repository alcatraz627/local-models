reader: owner

# Imagine Kit UI audit: every workflow, every state

Target: `imagine-kit/app.html` (1119 lines) served by `imagine-kit/kit.py`, read in full. Driven with Playwright on my own stand-in server (port 6285, `IMAGINE_KIT_FAKE=1`, throwaway data in this folder's `data/`, empty `net-empty/` so the owner's real `~/.config/lm/net` was never read). The owner's `imagine-kit/data` was never opened. Launcher: `run.sh MODE` in this folder. Every finding below cites a screenshot I read back. Shots live in `shots/` (and `shots/matrix/` for the width x size x theme sweep).

The short version: the page is solid on the happy path at 1440 wide with a short thread. It breaks where real use goes: long threads, a busy queue, long prompts, other machines, cloud keys, and narrow screens. The worst class is "the page says nothing": errors rendered off-screen, a send button that silently does nothing, failures hidden until the queue drains.

Stand-in limits, stated once: the fake engine draws flat squares (so no real portrait or landscape fit test), a fake download never flips a model to ready, a saved key never flips a cloud model to ready, and no provider can reject a key. Those paths are marked UNCONFIRMED in the table, with what the code says.

## 1. Capability list (from the code and a DOM walk)

| # | Capability | Where |
|---|---|---|
| C1 | Header: app name, open thread's name and image count, Rename, Delete thread (two presses) | app.html:319-340, 740-762 |
| C2 | Help popover ("How this works") | 323, 335-339 |
| C3 | View popover: text size Small/Medium/Large, theme switch (light/dark), remembered per browser; `?theme=` `?size=` override | 324-334, 1051-1071 |
| C4 | Thread rail: New thread, one tile per thread (newest activity first), tooltip with name and count | 343, 587-605 |
| C5 | Setup notice: model not downloaded (Download N GB), cannot run here, too large, cloud key needed (steps, key box, Save key) | 520-552 |
| C6 | "Image N is ready" offer (Show it, Dismiss) for renders that land while busy or in another thread | 945-986 |
| C7 | Image detail: prompt, style, a disclosure with model/size/steps/seed/time/machine, "Made from" source thumbnails | 771-785 |
| C8 | Image actions: Try again, Mark an area, Compare (with first source), Star, Save (download), More | 786-801 |
| C9 | More menu: 3 more tries, Same start new words, Check what changed, Use as source, Delete (two presses) | 795-801 |
| C10 | Stage: image fit to the canvas, marking overlay, compare tag, source view with "Back to image N" | 764-770, 811-813 |
| C11 | Writing box mode: "About image N" vs "New image" segment, with variants (marked area, same start, a source) | 355-358, 626-640 |
| C12 | Source images in the box: up to four, add by panel, file picker, drop or paste anywhere, library of past uploads, remove (x) | 359, 370-377, 608-668, 914-921, 1034-1041 |
| C13 | Rework them / Start loosely, with Keep strength slider | 360-368 |
| C14 | Improve my words (local model or template) with Undo | 378-379, 1042-1050 |
| C15 | Options: style, tries 1-4, width, height, steps, seed; button label says what is set | 380-394, 651-655 |
| C16 | Model button and panel: model state rows, "Runs on" machine picker, label says where the words go | 401-406, 501-518, 566-576 |
| C17 | Main button: Make image / Make N images / Rework this / Combine these / Start from this / Change image N / Change the area / Change this source / Make with the same start; Cmd or Ctrl+Enter | 656-657, 905-912, 1019 |
| C18 | Foot strip: the thread's images (oldest left), then one card per queued or running request with Stop (two presses), then the last failure with Dismiss | 411-415, 670-721, 822-825 |
| C19 | Draft survives reload: words, style, sources, Rework/Start | 477-491 |
| C20 | Escape: closes panel, then More, then mark or same-start, then New image mode | 1007-1016 |
| C21 | Narrow layout (860 px and below): page scrolls, threads across the top with names, offer fixed at bottom | 257-287 |

## 2. Coverage, workflow x state

checked = exercised and it held · failed = exercised and it broke (finding number) · UNCONFIRMED = could not induce, reason given.

| Workflow | State | Result | Evidence |
|---|---|---|---|
| First run | no data, no model downloaded | failed F18, F3 (empty-state copy says press a disabled-looking button) | 01, 02 |
| First run | press Make image while model missing | checked (message shown, duplicates top notice) | 02 |
| Download | progress | failed F18 | 04 |
| Download | stop (two presses) | failed F18, F7 (truncated "1 s" under Confirm stop) | 05, 06 |
| Download | completes | UNCONFIRMED: fake download never flips ready; code shows no success message (app.html:705) | 07 |
| Download | fails | UNCONFIRMED: fake download cannot fail; code would route it through the failure notice (706-708) | |
| New image | happy path, Cmd+Enter, box cleared | checked | 22 |
| New image | new thread, first image rendering | failed F8 | 27, 28 |
| New image | lands while reader is in another thread | checked (offer appears) | 29 |
| New image | lands while typing in same thread | failed F25 (earlier requests land silently) | 24 |
| Change image | instruction, Cmd+Enter | checked | 22 |
| Try again / 3 more tries | queued | checked; failed F12 when model is blocked | 22, 62 |
| Same start, new words | mode switch, Escape out | checked | 67 |
| Sources | add by file, panel, library | checked | 35, 38 |
| Sources | non-image file (.txt, text named .png) | checked (clear message), failed F1 in a long thread (message off-screen) | 36 |
| Sources | huge file (91 MB, 6000 px) | checked: accepted at once, no size note (UNCONFIRMED what the model does with it) | 37 |
| Sources | more than four | failed F19 (extras dropped silently, empty panel) | 38, 39 |
| Sources | drop or paste a non-image | failed F19 by code (1040-1041 filter silently); synthetic drop not run | |
| Sources | Start loosely with several | failed F19 | 40 |
| Improve my words | empty box, rewrite, undo | checked | 41, 42 |
| Options | style, tries, size, steps, seed | checked; failed F3 with out-of-range numbers | 43, 44, 45 |
| Mark an area | draw | checked; failed F10 (whole window dims) | 16, 17, 18 |
| Mark an area | redraw, single click, clear, Escape | failed F11 | 19 |
| Mark an area | on a source image | checked | 68 |
| Mark an area | keyboard only | failed F11 (pointer only, 838-855) | |
| Compare | toggle on and off | checked | 15 |
| Check what changed | result | checked; failed F24 (shifts image) | 14 |
| Star | toggle, strip badge | checked | 13 |
| Save | download link | checked (structure: `a[download]`, 793); browser save dialog not exercised | |
| More menu | open, Escape, outside press, with model panel | checked (prior #5 fixed) | 13 |
| Delete image | arm, wait, confirm | failed F16 (no feedback, no undo) | 20, 21 |
| Use as source | from image, from a source view | checked; failed F21 | 69 |
| Threads | new, switch | checked; failed F9 (rail reorders, selected off-screen) | 10, 11, 23, 29 |
| Threads | read a thread's name on desktop | failed F2 | 30 |
| Threads | rename: very long | failed F14 (silent cut at 80, mid-word) | 47 |
| Threads | rename: empty | failed F14 (4-line header) | 48 |
| Threads | rename: emoji | checked | 49, 50 |
| Threads | rename abandoned by switching thread | failed F16-class (typed name lost silently) | |
| Threads | delete (two presses), what is left | checked; failed F16 ("Delete all 1 image", no feedback) | 50, 51 |
| Threads | delete while its render runs | checked (prior #3 fixed: job stopped, thread stays gone) | 70 |
| Threads | many (17) | failed F2, F9, F17 (tab stops) | 10 |
| Queue | nine jobs | failed F7, F1 (cards run off-screen) | 22 |
| Queue | stop one waiting | checked; failed F7 (cannot tell which one) | 25 |
| Queue | stop all | failed F7 (no control exists) | |
| Queue | failure mid-queue | failed F6 | 32, 33 |
| Queue | page reload mid-render | checked (draft kept, cards back); failed F25 (offer lost, place lost without `?open`) | 26 |
| Model | ready | checked | 11 |
| Model | not downloaded | checked | 03 |
| Model | cannot run on this computer | checked; failed F22 (CLI command in copy) | 59, 60 |
| Model | not enough memory | checked; failed F12 | 61, 62 |
| Model | cloud, needs a key | checked; failed F13 | 55, 56 |
| Model | key too short | checked (message) | 57 |
| Model | key saved | UNCONFIRMED: the stand-in keeps cloud models missing; code shows no confirmation (547) | 58 |
| Model | bad key rejected by provider | UNCONFIRMED live (stand-in cannot reject); code-confirmed F5 (no way to replace a saved key) | |
| Model | "a change uses the model that made it" | failed F13 (discoverable only as a footnote; dot contradicts words) | 56 |
| Runs on | remote machine listed and auto-picked | checked; failed F4 | 63 |
| Runs on | remote failure | failed F4 (raw `KeyError: 'url'` from my malformed servers.json) | 64 |
| Help | open, content | checked | 52 |
| View | sizes, theme | checked | 53 |
| Widths x sizes x themes | 1440, 1024, 768, 390 x sm, md, lg x dark, light (24 combos, measured) | checked: no sideways scroll, no clipped controls; failed F15 at 768 and 390 | matrix/ |
| Textarea width 880-960 at md and lg | | checked (prior #4 fixed: 392-733 px) | 54 |
| Keyboard | tab order, focus rings | failed F17 | 65, 66 |
| Keyboard | Escape order, focus return | checked (prior #8 fixed) | |
| Keyboard | Enter in rename saves; Enter in key box | checked rename; failed F23 key box (no handler) | |
| Screen reader labels | names on icon buttons, live regions | checked names; failed F23 (live region ticks every second) | |
| Contrast | dark and light text tokens | checked (4.6 to 8.5:1); failed F23 placeholder 3.3:1 dark | |
| Loading vs skeleton | first render, any render | failed F8 | 28 |
| Phone | ready offer while typing | failed F15 (fixed bar covers the foot) | 71 |
| Real photo layout (portrait, landscape) | | UNCONFIRMED: the stand-in draws small squares and the page never upscales; real outputs not available without reading personal data | |

## 3. Findings, ranked by damage

### F1. In a long thread, errors and progress render off-screen
- **What a person sees:** in a thread with about 18 or more images, they add a .txt file and nothing happens. The refusal exists, but at x 1893 to 2163 on a 1440 wide window. Queue cards and render failures go to the same place. The default image (the newest) is also off-screen: the strip starts at the oldest and never scrolls to the selected one, so no thumbnail shows a ring.
- **Why it hurts:** the commonest long-running session hides every message the page has. People repeat the action or assume it worked.
- **Evidence:** `shots/36-upload-non-image-dark.png`, `shots/34-long-thread-strip-dark.png`, `shots/53-view-panel-dark.png` (image 46 open, no ring visible), `shots/70-after-delete-thread-with-source-dark.png`; measured `#fail .notice` left 1893, viewport 1440. Cause: one horizontal scroller holds strip, then progress, then failure, app.html:184-185 and 411-415; no scroll-into-view in renderResult, app.html:822-825.
- **Class:** layout / state
- **Fix direction:** give progress and failure their own slot outside the scrolling strip (pinned left or above it), and scroll the selected thumbnail into view.

### F2. Thread names cannot be read on a desktop
- **What a person sees:** a column of thumbnails. Hovering shows a 2 px white sliver at the rail edge; the name tooltip is cut off.
- **Why it hurts:** with real photos of one subject, threads look alike, and the only label is unreachable. The open thread's name is in the header, every other thread is a guess.
- **Evidence:** `shots/30-rail-hover-tooltip-dark.png`, `shots/29-ready-offer-other-thread-dark.png` (sliver at x 73). `.rail { overflow: auto }` app.html:103 clips the side tooltip placed at `left: calc(100% + 10px)` app.html:112; names are `display: none` at desktop, app.html:109.
- **Class:** affordance / layout
- **Fix direction:** render the rail tooltip in a layer outside the scroller, or show names (a widenable rail).

### F3. "Make image" silently does nothing when an option is out of range; Cmd+Enter sends it anyway
- **What a person sees:** with width 100, steps 999 or seed -5 typed in Options and the panel closed, pressing the amber button does nothing at all. No message, no outline. Pressing Cmd+Enter instead sends it, and the server queues three 999-step renders.
- **Why it hurts:** a dead main button with no explanation, and a keyboard path that sends what the button refused (999 steps on a real model is most of an hour per image).
- **Evidence:** `shots/44-options-set-invalid-dark.png`, `shots/45-send-invalid-options-dark.png`; console "An invalid form control with name='' is not focusable" x3; API state showed job step 121 of 999. Inputs with min/max inside a hidden panel, app.html:388-391; form submit relies on native validation, app.html:1018; Cmd+Enter calls `submit()` directly, app.html:1019; no clamp server side (kit.py plan).
- **Class:** state / affordance
- **Fix direction:** validate in `submit()`, open Options and mark the bad field with words; clamp steps, size and seed on the server too.

### F4. "Sent to Google" while the words actually go to another machine
- **What a person sees:** on a computer that cannot draw, the page picks the remote machine under Runs on, and the model button reads "Gemini image · sent to Google". The request goes to the remote machine. A malformed machine entry then shows `KeyError: 'url'`.
- **Why it hurts:** the label exists so "nothing leaves the computer unannounced" (app.html:564-565). Here it names the wrong destination. The raw Python error is a machine token in front of a person.
- **Evidence:** `shots/63-remote-runs-on-panel-dark.png`, `shots/64-remote-fail-dark.png`. Label chooses cloud first, app.html:568; server chooses the machine first, kit.py:621 (`ENGINES["remote" if p.get("server") ...]`). The KeyError came from my fixture with `host` instead of `url`, but any bad entry surfaces the same way (kit.py:1225-1226 wraps every exception as its text).
- **Class:** state / inconsistency
- **Fix direction:** compute the label from the same rule the server routes by, and say both hops when there are two; translate internal errors into words.

### F5. A saved cloud key can never be replaced from the page
- **What a person sees (code path):** once a key is saved, the key box never appears again. If the provider later rejects it, the error says "did not accept the key. Check the key, or make a new one" and there is nowhere to paste a new one.
- **Why it hurts:** a revoked or mistyped key strands the cloud models; the only fix is editing `data/keys.json` or an env var. This repo's own last commit records a revoked stored OpenAI key.
- **Evidence:** UNCONFIRMED live (the stand-in cannot reject a key). Code: key box only when `m.cloud && !m.ready`, app.html:525 and 535; rejection message kit.py:972. Saving gives no confirmation either, app.html:547.
- **Class:** affordance
- **Fix direction:** a "Change key" (and "Forget key") row for each cloud model in the model panel; a one-line "Key saved" on success.

### F6. A failure in the middle of the queue is hidden, and the typed words are lost
- **What a person sees:** first of three requests fails; its card vanishes and nothing is said while the other two run. When the queue empties, one notice appears for three failures. The words typed for the first request ("make the wall blue") are not put back, because two Try again presses came after.
- **Evidence:** `shots/32-fail-first-failed-dark.png` (no notice, two cards left), `shots/33-fail-all-failed-dark.png` (one notice, empty box). Notice gated on an empty queue, app.html:707; one `lastSent` overwritten by every send, app.html:863 and 709-712.
- **Class:** state
- **Fix direction:** mark the failed card in place with its words and a Retry; keep words per job, not per page.

### F7. Queue cards are anonymous, and there is no stop-all
- **What a person sees:** nine identical cards reading "Waiting its turn". Which is the lighthouse, which is the rework? The words are only in a tooltip, and that tooltip is clipped by the strip (white sliver above the card). Confirm stop squeezes the state to "Waiting its turr" without an ellipsis. Stopping twelve jobs takes 24 presses.
- **Evidence:** `shots/22-queue-many-jobs-dark.png`, `shots/23-job-card-hover-tooltip-dark.png`, `shots/25-stop-armed-waiting-dark.png`, `shots/05-download-stop-armed-dark.png`. Card body has state and Stop only, app.html:683-689; `.foot` overflow clips the tooltip, app.html:184 and 191; `.state` overflow hidden without ellipsis, app.html:190. No stop-all control anywhere.
- **Class:** state / affordance
- **Fix direction:** show a short form of the words (or the image it reworks) on each card; add Stop all.

### F8. A new image has no loading state; the page keeps telling you to press the button you just pressed
- **What a person sees:** after Make image in a new thread, the stage still says "Write what you want in the box below and press Make image", the header says "A new thread", the rail has no tile, and the only sign of work is a small card bottom left.
- **Evidence:** `shots/28-new-thread-rendering-dark.png`. Empty state ignores pending jobs, app.html:731-736; rail lists only threads with images, app.html:589.
- **Class:** state (loading identity, skeleton missing)
- **Fix direction:** a placeholder tile in the stage and the rail with the prompt and progress, and copy that says it is drawing.

### F9. The rail reorders and repaints under the pointer
- **What a person sees:** a render lands in another thread and every tile shifts down one row; the thread you were about to click is now a different one. A thread's tile also changes picture each time an image lands. Opening a thread does not scroll its tile into view (shot 11: the open thread has no visible ring).
- **Evidence:** `shots/22-queue-many-jobs-dark.png` vs `shots/23-job-card-hover-tooltip-dark.png` (bicycle thread jumps to the top), `shots/29-ready-offer-other-thread-dark.png`, `shots/11-thread-bicycle-open3-dark.png`. Order is history order newest first, app.html:589; tile shows the last image, app.html:596-598. This is the remaining open part of the 2026-11-21 audit's "background events never move the user" rule.
- **Class:** state / layout
- **Fix direction:** keep a stable order (creation, or pinned while the pointer is over the rail) and scroll the open thread into view.

### F10. Marking an area dims the whole window
- **What a person sees:** after drawing a box, the header, the rail and the image toolbar all go dark as if a modal opened. Only the box and the strip stay lit.
- **Evidence:** `shots/18-mark-done-dark.png`. `.mark { box-shadow: 0 0 0 9999px ... }` app.html:134 inside `.frame` with no clipping, app.html:129.
- **Class:** layout / affordance
- **Fix direction:** clip the shade to the image (`overflow: hidden` on `.frame`, or an SVG mask).

### F11. Marking is fragile: a click cancels it silently, redrawing takes three presses, and there is no keyboard path
- **What a person sees:** in marking mode, a click on the image (instead of a drag) quietly leaves marking mode with no area and no word. To redraw an area: press the mark button (clears), press it again, then drag. Dragging on an existing area does nothing.
- **Evidence:** `shots/19-mark-after-single-click-dark.png`; state after click `[null, false]`. pointerup ends marking unconditionally, app.html:850-855; the button toggles clear/start, app.html:807; only pointer events, app.html:838-849.
- **Class:** affordance / a11y
- **Fix direction:** stay in marking mode after a too-small drag with a hint; let a new drag replace the area; offer a keyboard way (arrow keys move and resize a default box).

### F12. Try again ignores the "cannot draw" rule
- **What a person sees:** the page says in red that FLUX.2 klein is too large for this computer and greys the main button, yet Try again in the toolbar queues and runs a render on it.
- **Evidence:** `shots/62-low-ram-try-again-light.png` (image 47 made). `follow()` sends without `blocked()`, app.html:804-805 and 884-886; only `submit()` checks, app.html:906-908.
- **Class:** inconsistency / state
- **Fix direction:** route every send through one gate.

### F13. The model button contradicts itself after picking a model while an image is open
- **What a person sees:** pick Gemini while a klein image is open. The button reads "FLUX.2 klein 4B · on this computer" with a red dot, a large "Gemini needs a key" notice pushes the image down 100 px, and the panel highlights Gemini. The rule that a change uses the image's own model is a footnote.
- **Evidence:** `shots/55-gemini-picked-on-klein-image-dark.png`, `shots/56-model-panel-mismatch-dark.png`. Dot from `currentModel()`, app.html:506; words from `drawer()`, app.html:567; setup notice from `currentModel()`, app.html:521.
- **Class:** inconsistency
- **Fix direction:** dot and notice follow `drawer()`; in the panel, mark the row that will draw this change and say why.

### F14. Long titles break the header, the phone rail and renaming
- **What a person sees:** saving an empty name makes the 500-character first prompt the title: the header grows to four lines (103 px) and the same text appears again below it. On a phone, one long unnamed thread makes the thread row 437 px tall. A long name is cut at 80 characters mid-word ("goes in th") without warning, in a 250 px input.
- **Evidence:** `shots/48-rename-empty-result-dark.png`, `shots/matrix/390-sm-dark.png` (rail button heights end in 421 px), `shots/47-rename-long-dark.png`. Title fallback app.html:471; header has no clamp, app.html:115; phone names unclamped, app.html:277; cut at 80, kit.py:317.
- **Class:** layout
- **Fix direction:** clamp titles to one or two lines with the full text on hover; `maxlength="80"` on the input; refuse an empty name or say it reverts to the prompt.

### F15. On tablet and phone the image is below the first screen
- **What a person sees:** at 768 and 390 wide, the first screen is header, thread row, toolbar and prompt text. The image starts at 731 to 980 px, under the fold at every text size. On a phone, the "ready" offer is a fixed bar over the bottom of the screen.
- **Evidence:** `shots/matrix/768-lg-dark.png`, `shots/matrix/390-sm-dark.png`, `shots/71-phone-ready-offer-while-typing-dark.png`; measured image tops 731/814/901 (768) and 764/850/980 (390). Order set by app.html:257-287 (topline before stage).
- **Class:** layout
- **Fix direction:** image first on narrow screens, details collapsed under it, threads in a drawer.

### F16. Destructive and finishing actions give no feedback and no undo
- **What a person sees:** delete an image or a whole thread and it just disappears; files go to `data/trash/` but nothing on the page can bring them back. Stopping a request, finishing a download and leaving a half-typed rename by switching thread are also silent. The confirm label reads "Delete all 1 image".
- **Evidence:** `shots/21-after-delete-image-dark.png`, `shots/50-delete-thread-armed-dark.png`, `shots/51-after-delete-thread-dark.png`, `shots/06-download-stopped-dark.png`. Handlers app.html:818-821, 749-756, 670-672; label app.html:746.
- **Class:** state
- **Fix direction:** a toast with Undo (restore from trash); "Delete this image" / "Delete 3 images" copy.

### F17. Keyboard focus looks exactly like "selected"
- **What a person sees:** tab onto a thread and two tiles carry the same 2 px amber ring, the open one and the focused one. Same in the strip. Every thread and every image is its own tab stop (16 threads, 26 images in my data).
- **Evidence:** `shots/66-focus-rail-dark.png`; computed focus outline solid 2px rgb(242,184,75) on an item with `aria-current=false`. Focus style app.html:50-51; selected style app.html:106 and 166; tab walk of 40 stops in the transcript.
- **Class:** a11y / inconsistency
- **Fix direction:** a distinct focus ring (offset, text colour) and arrow-key movement inside the rail and strip with one tab stop each.

### F18. The download flow loses its context
- **What a person sees:** press Download and the explanatory notice vanishes; what is left is "3 of 16 GB · 1 s" with no name, next to a stale red "cannot draw yet" error from before. Stop says nothing and the button returns as "Download 16 GB" (no "resume"). The notice appearing and disappearing moves the stage by 62 px.
- **Evidence:** `shots/04-download-in-progress-dark.png`, `shots/06-download-stopped-dark.png`, `shots/02-first-run-press-make-blocked-dark.png`. Notice hidden while downloading, app.html:542; failure notice never cleared when a download starts, app.html:549 and 716-719.
- **Class:** state
- **Fix direction:** keep the notice and put the progress and Stop inside it; clear stale errors on a new action.

### F19. Source-image edges
- **What a person sees:** with four sources the + button opens an empty floating box. Choosing four files when one is already in drops the last one silently. Dropping or pasting a non-image does nothing. In Start loosely, sources 2 to 4 still look active though only the first is used, and the tool icons wrap to their own row.
- **Evidence:** `shots/39-add-photo-when-full-dark.png`, `shots/38-four-sources-dark.png`, `shots/40-start-loosely-dark.png`. app.html:660-661 (panel contents hidden, button kept), 915 (slice), 1040-1041 (silent filter).
- **Class:** affordance / state
- **Fix direction:** disable + at four with a tooltip, say "Only 4 fit; 1 left out", say "That file is not an image" on drop, dim unused sources in Start loosely.

### F20. A restored draft forgets what it was for
- **What a person sees:** words typed for a new image come back after a reload as a change instruction for whatever image opens ("test" in "About image 8"). One press of the amber button reworks the wrong thing.
- **Evidence:** `shots/59-no-engine-dark.png`. Draft saves words, style and sources, not the mode or the image, app.html:478-491.
- **Class:** state
- **Fix direction:** save the mode and the image with the draft, or restore the words into New image mode.

### F21. Source view and "Use as source" give four different answers to "what are my words about"
- **What a person sees:** on a source with Use as source pressed: the stage tag says "A source of image 2", the greyed segment says "About image 2", "New image" is pressed, and the button says "Rework this". In source view the More menu has one item.
- **Evidence:** `shots/68-view-source-dark.png`, `shots/69-use-as-source-dark.png`. app.html:630-640, 795-801.
- **Class:** inconsistency
- **Fix direction:** when sources are in the box, return the stage to the image and let the segment read "New image from 1 source".

### F22. Machine and terminal words in the page
- **What a person sees:** "Use a machine that can draw for this one: ./imagine servers"; "cannot draw yet" for a model that will never run here; the model row says "Runs on a 16 GB Mac" right after "Cannot run on this computer".
- **Evidence:** `shots/59-no-engine-dark.png`, `shots/60-no-engine-model-panel-dark.png`. kit.py:853 (engine_fix), app.html:569, 510.
- **Class:** state (copy)
- **Fix direction:** words for actions on the page; "cannot draw here" when it never will.

### F23. Accessibility gaps
- **What a person sees or hears:** the progress region is `aria-live` and its text changes every second ("· 7 s"), so a screen reader talks continuously during a render. The prompt placeholder (it carries the instructions) is about 3.3:1 in dark. Model state is a red or green dot only. Enter in the key box does nothing.
- **Evidence:** app.html:413 with 703; placeholder rgb(117,117,117) on #252527 measured; dot app.html:513; key box has no key handler, app.html:532.
- **Class:** a11y
- **Fix direction:** announce only state changes; raise placeholder contrast; add a word beside the dot; Enter saves the key.

### F24. Small shifts and dead tokens
- **What a person sees:** "Check what changed" pushes the image down 18 px. The rail stays 76 px at Large text (the `--rail` size token is defined per size and never used). The theme control is a blind toggle: it never shows the current theme and cannot go back to following the system.
- **Evidence:** `shots/14-check-result-dark.png`, `shots/15-compare-on-dark.png`; app.html:17, 35-36 vs 102; 1051-1057.
- **Class:** layout / inconsistency
- **Fix direction:** put the measurement in an overlay; use the token or delete it; a three-way Light / Dark / System control.

### F25. Results the reader asked for can land unannounced, and a reload loses your place
- **What a person sees:** after sending a change and then pressing Try again, the change's result slips into the strip (often off-screen, see F1) with no offer, because only the latest request is tracked. A reload or a second tab opens the most recent thread, not the one you were on.
- **Evidence:** `shots/24-landed-while-typing-dark.png` (images 22 and 23 landed, no offer). app.html:953 (`lastSent` only), 590 (thread chosen by recency); the URL never records the open image.
- **Class:** state
- **Fix direction:** track every followed job for the offer; put the open thread and image in the URL.

## 4. Prior audit items

From `.claude/output/20261123-2240-studio-box-adversarial/indictment.md`:

| # | Item | Status | Evidence |
|---|---|---|---|
| 1 | Thread delete leaves source, mark, compare, check behind | fixed | `shots/70-...` (no tag, mark null); `letGo()` app.html:448-451 |
| 2 | Armed thread delete survives navigation | fixed | navigated away, waited, came back: button back to icon |
| 3 | Deleted thread returns when its render lands | fixed | job "stopped", thread absent after 10 s; kit.py:1371 |
| 4 | Textarea squeezed at 861 to 1000 px | fixed | 392 to 733 px measured at 880 and 960, md and lg |
| 5 | Model panel and More open together | fixed | More then model: More closed |
| 6 | Failure grows the foot and moves the image | fixed | foot top 815.8 and image top 273.9 unchanged after failure |
| 7 | Tests never press the model or View panels | not re-checked (test suite out of scope for this audit) | |
| 8 | Focus falls to body after Escape or a pick in panels | fixed for the model panel | Escape returned focus to `modelBtn` |
| 9 | `ui_room.js` measures the stage, not the image | not re-checked | |

From `.claude/output/20261121-studio-ui-audit/audit.md`:

| Item | Status | Evidence |
|---|---|---|
| §1 No state model; background events move the reader | partly fixed: a `view` object and landing rule exist (app.html:428-451, 945-966); still open for the rail reorder (F9), off-screen strip growth (F1), and unannounced landings (F25) | |
| §3 New image hidden behind a chip "x" | fixed: "New image" is always visible beside "About image N" | `shots/11-...` |
| §4 Image runs under the writing box at 1440 x 800 | fixed in code (container query, app.html:131); UNCONFIRMED with real portrait and landscape images | |
| §4 Controls dominate, generic admin look | still open as a taste call; not re-judged here | |
| §2 Amber doubles as the warning hue | fixed: warnings and blocked states are red; amber is the main button and selection | `shots/59-...`, `shots/61-...` |

## Cleanup

Server on 6285 stopped. My browser tab closed. The 91 MB test image was moved to the trash; the rest of `data/` and `fixtures/` stay here for reruns with `run.sh`.
