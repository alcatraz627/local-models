# Kit round 4 adversarial review

This reviews commit 81e16e3. A Sonnet seat ran it on 2026-11-30. The seat could not write files, so the parent saved its report here. Its screenshots are in `shots/`.

It found 14 defects. Nine of the claims it attacked held.

| Id | Severity | What it found | What was done |
|---|---|---|---|
| A1 | medium | On short screens the setup notice hides most of the image. The toasts cover the notice's buttons. | Fixed. The notice sits in the page flow below 760 px of height. The toasts moved to the foot of the stage. |
| A2 | medium | A second delete drops the first Undo. | Fixed. Each delete keeps its own Undo row. |
| A3 | medium | Undo opens the restored image and moves typed words onto it. | Fixed. It opens the image only when nothing is in hand. Otherwise it offers Show it. |
| A4 | medium | A saved draft wins over the address. Editing the address in an open tab does nothing. | Fixed. The address wins. The page follows address edits. |
| A5 | medium | On a phone the toasts cover the send button. | Fixed. On a phone the toasts sit at the top. |
| A6 | low | A reload while a render runs loses its offer. | Fixed. Running renders are followed after a reload. |
| A7 | low | A new offer replaces an earlier one. | Fixed. The offer counts the others. |
| A8 | low | Stopping a download from its card says nothing. | Fixed. |
| A9 | low | The download notice promised a draw that the button refuses. | Fixed. The words changed. |
| A10 | low | Keyboard users cannot reach Undo in time. | Fixed. Focus moves to Undo. The timer waits while Undo has focus or the pointer. |
| A11 | low | On a phone the tab order differs from the visual order. | Open. Moving the notice in the markup breaks the wide layout. |
| A12 | low | Undo does not bring back removed sources or stopped requests. | Open. |
| A13 | low | The restore call accepts bad input and can restore half a set. | Fixed. It checks the ids and restores all or none. |
| A14 | low | Download progress shows twice. The card starts at "0 of 0 GB". | Partly fixed. The card says "Starting the download". |
