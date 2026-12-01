reader: owner

# Studio UI audit: why the last session kept failing

The session treated "mature UI" as a reskin plus a test pass. The real problem is the page's interaction model. Neither the design step nor the checks looked at that.

Sources read:

| What | Where |
|---|---|
| Checkpoint | `_20261121-studio-fix-7c.claude.md` |
| Mock indictment | `.claude/output/20261120-2254-adversarial-review/indictment.md` |
| Real-page indictment | `.claude/output/20261120-2338-adversarial-review/indictment.md` |
| Screenshots | the two indictment folders |
| The page | `imagine-kit/app.html` |

## 1. No state model, so every fix moved the bug

The page keeps "where the reader is" in loose variables that background code rewrites.

| Piece | What it does | Where |
|---|---|---|
| `thread`, `selected`, `mark`, `fresh` | loose globals for the reader's place | `app.html:333-336` |
| `setInterval(refresh, 1000)` | once-a-second poll that rewrites them | `app.html:905` |
| job-finished handler | moves `selected` and keeps `mark` | `app.html:735` |
| `innerHTML` templates | rebuild whole regions | `app.html:468-658` |

That one cause sits behind both reviews' worst counts.

- In the mocks it lost scroll, focus and slider drags.
- In the real page a new thread's image is never shown.
- The chip switches image while you type.
- A marked area jumps to another image.
- A rename in progress is wiped.

The second prosecutor wrote: "fixing each symptom will not retire the class." The session still fixed nine counts one symptom at a time.

## 2. The design phase was skipped, and no direction was picked

The checkpoint says no `/ui-direction` sheet or memo was written. It also says `/build-ui` was not run. Its words: "the two adversarial reviews carried that weight." Reviews find bugs. They do not decide what the product is.

- The four mocks were "four arrangements of one feature set, not four product ideas" (first indictment, count 13).
- The owner never ruled on a variant, and the decision page went stale.
- Task #21 converted the real page "to the chosen direction" with nothing chosen.
- The checkpoint says the real page "follows none of them exactly."
- The palette, amber accent and icon set are the agent's pick, with no ruling.
- Amber is also the warning hue (count 12).

## 3. It got more cumbersome, against the ask

The owner said the mocks were "sooo cumbersome." In the rewrite, making a new image (the commonest job) needs a hidden step. That step is the small "x" in the chip, which has only a tooltip. Five common actions take one more click than on the old page (count 5).

## 4. Visuals judged on fake content

Every real-page screenshot uses the stand-in engine's flat colour squares.

- The page reads as a generic dark admin template.
- It has grey panels, a grid of text-link actions, a large empty right column, and the image boxed in a frame.
- Mature image tools are image-first. Here the controls dominate.
- At 1440 by 800 the image runs under the writing box and the strip is off screen (count 7).
- The cause is `.frame img { max-height: min(60vh, 820px) }` at `app.html:112`, which ignores the box height.
- No layout was read with a real portrait or landscape image.

## 5. Checks were for show, and the lesson did not carry over

- On the mocks, the self-test stayed green with two core features broken on purpose.
- The session wrote down "my own checks were the weak point." Then it repeated the mistake on the real page.
- The walk uses synthetic events and never acts during a landing render.
- It stays green with the draft fix removed (mutation m4).
- It stops reporting at its first failure (count 9).
- Of 63 kit tests, one touches the page, and it checks the title text.
- Green results were reported as evidence twice. Both times the prosecutor showed they were not.

## 6. Too much in one session

One session held four mocks, a review, fixes, a full real-page rewrite, a second review and more fixes. The real page was rewritten before the mocks were accepted.

## What to change before touching pixels again

1. **Make one explicit view-state object.** It holds the open thread, the selected image, what the box is about, and the marked area. One rule governs it: background events (the poll, a finished render) never change what the user owns. They add to the strip or show a "new image ready" badge. They never move the user. This retires counts 1 to 3 as a class. A small no-build reactive library would make "redraw only what changed" free. The rule matters more than the tooling.
2. **Run the direction step for real.** Use real renders, never `imagine-kit/data/`. Show two or three image-first layouts and get one owner ruling on layout and palette. The two open calls (box default, accent) fold in here.
3. **Then build.** Use checks with real mouse and keyboard input while a render is in flight. Break each check on purpose before trusting it green.
