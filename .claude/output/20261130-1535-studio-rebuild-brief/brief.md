# Imagine studio: why the audits did not fix it, and the brief for when it resumes

Status: pause recommended on 2026-11-30 because the owner does not use it yet; the owner decides. This file is where the work restarts.

## The owner's words (2026-11-30)

"over so many audits things are still so bad, the delete->confirm are such a messy flow, the edit/delete/rename etc are scattered across the whole page, the ui has shitty loading indicators (sometimes the banned "..."), the grays and color scheme and shadows are all off-putting, its all a thorough mess. I don't think another audit shot would fix it."

## Why the audits did not fix it

Every round since the kit landed has been an audit followed by fixes in place: the last nine commits to `imagine-kit/app.html` are "fix the round N findings", "re-audit's new defects", and so on. An audit compares the page against itself and finds broken behaviour; each fix is local and keeps the structure it found. The owner's complaints are not broken behaviour. They are structure (where actions live), flow (confirm dialogs), a missing shared component (loading), and a missing visual direction (greys, shadows, palette). No number of audit rounds produces those, because no round was ever asked to choose them. 14 lines in `app.html` still contain "..." or "…" (`rg -c` on 2026-11-30), some of them loading text.

## The rebuild, in order

1. **Direction first.** Run `/ui-direction` on the studio: it reads the owner's rejection record first and ends in one memo the owner rules on. Palette, greys, elevation and type come from that memo as tokens, not from per-element fixes.
2. **One home for item actions.** Each image and each thread gets one actions menu (or one details panel) holding rename, edit, download, delete. Nothing else on the page carries item actions. Matches the stored ruling "rank controls by use; whole-object actions" (memory `feedback_studio_weight_follows_use`).
3. **Delete without a confirm.** Delete acts at once and offers Undo; the `/api/restore` endpoint built in round 4 already supports this. No confirm dialog anywhere.
4. **One loading component.** A single progress element with real numbers (step, percent, time left) or a skeleton, used everywhere. A lint check that fails on "..." or "…" in any user-facing string.
5. **Rebuild the screens against 1-4**, then one adversarial pass whose brief is the owner's five complaints above, each a pass/fail row.

## Parity to keep

Whatever the rebuild changes, these behaviours from the review rounds stay: reload keeps your place, Undo after delete, download stays in its notice, phone layout, one dismissable notice per setup problem, the 72 kit tests in `imagine-kit/tests/test_kit.py`.
