---
reader: owner
---

# Response to Sol's review of the meeting-notes plan

Sol found 17 problems in the meeting-notes plan: 8 high, 8 medium and 1 low. All 17 are accepted, and the plan now closes each one. I checked every finding against the code it names before deciding, and none was wrong.

The scorer finding was measured again with a read-only test. Sol's number held: an edit with five words out and five in scores 2.9 in 100, and the true error is 5.7.

One drafted answer changed because its premise was false. The 20 voice clips no longer wait for the Swift helper, since `lm hear live` can record them today. No new question for you came out of this review.

## High

| Finding | Decision | What changed in the plan |
|---|---|---|
| 1. Meeting text could leave the Mac | Accepted | New section: every hear command refuses a model server that is not this Mac, with a check that goes red without the guard |
| 2. The scorer passes twice the allowed error | Accepted | A true error scorer comes first, the baseline is re-measured, and a planted edit must fail the old scorer |
| 3. The two tracks have no shared clock | Accepted | One combined device for both tracks, a beep check for offset and drift, and timed prompts for the six notes |
| 4. A re-run keeps only one track | Accepted | The run folder keeps both tracks; a check moves the originals away and re-runs |
| 5. The words model loses times and text on long tracks | Accepted | Your track is cut at pauses first; a 25-minute check confirms each note keeps its time |
| 6. `lm status` cannot see speech models | Accepted | Memory is proven by a sampler; step 1b teaches `lm status`, with a check that is red today |
| 7. Another web page could start a recording | Accepted | The app checks where a request came from and needs a fresh secret; `curl` checks prove both |
| 8. "Never records unasked" passes on a buffered capture | Accepted | The watcher holds no microphone permission; checks watch for the helper program, not only for files |

## Medium

| Finding | Decision | What changed in the plan |
|---|---|---|
| 9. Whole-Mac sound records unrelated apps | Accepted | The tap is on the call app alone, with a check that a second sound stays out; build steps named |
| 10. Note checks reward swapped owners and repeats | Accepted | The answer key links owner, action and date; the long call is scored on distinct facts |
| 11. A re-run would index a meeting twice | Accepted | A meeting is one recording by audio fingerprint; a check re-runs and audits a call, then finds it once |
| 12. Library answers can pass while made up | Accepted | Its own index, added to one meeting at a time; each sentence's quote is checked, and a stand-in proves it |
| 13. `--json` cannot drive a live call | Accepted | Live calls use the screen's existing shared folder; checks for restart and real capture added |
| 14. The microphone signal cannot tell a call from dictation | Accepted | The signal is microphone and speakers together; dictation is a nag check; the off check includes a login |
| 15. Voice clips wait needlessly, and names are dropped | Accepted | Clips are recorded now and scored for intent too; passing names is fixed first, with a check |
| 16. Keeping audio ignores the text copies | Accepted | Notes skip the `q` history, `lm hear forget` removes every copy, and your call 3 now covers the text |

## Low

| Finding | Decision | What changed in the plan |
|---|---|---|
| 17. Test commands do not run as written | Accepted | Commands use the venv Python, the fixture generator runs first, and a live speech check replaces "suite still green" |

## Sources

- Sol's review: `sol-review-hear.md` in this folder.
- Finding 1: `config.sh:18`, `lib/rag.py:24`, `bin/q:952-958`.
- Finding 2: `lib/hear.py:302-319`, `probe/hear/check.py:34-37`; scratch probe on 2026-12-06 gave 0.0287 scored, 0.0575 true, 174 words.
- Finding 3: `lib/hear_live.py:59`; `probe/hear/fixtures/truth.json` notes carry no call times.
- Finding 4: `lib/hear.py:63-74`, `lib/hear.py:384-398`, `lib/hear.py:437-444`.
- Finding 5: venv `qwen3_asr.py:1331-1352` (8192 tokens, 1200 s chunks), `qwen3_asr.py:1468-1503`; `lib/hear.py:204`.
- Finding 6: `bin/lm:221-228` matches `mlx_(vlm|lm)` only; `bin/hear:61` runs `lib/hear.py`.
- Finding 7: `imagine-kit/kit.py:2029-2034` checks Host only.
- Finding 8: `lib/hear_live.py:264-272` opens the input before the WAV.
- Finding 9: Apple, "Capturing system audio with Core Audio taps".
- Finding 10: `truth.json` keyword groups; `probe/hear/check.py:310-313`.
- Finding 11: `lib/hear.py:503-507`, `lib/hear.py:575-578`.
- Finding 12: `lib/rag:25`, `lib/rag.py:110-135`.
- Finding 13: `lib/hear_live.py:220-260`, `lib/hear-screen:97-110`.
- Finding 14: `AudioHardware.h:918`; `~/.claude/scripts/schedule/schedule.sh:1277-1295`.
- Finding 15: `docs/STATE.md:75`; venv `qwen3_asr.py:1383` deletes the extra options; `lib/hear.py:185-186`.
- Finding 16: `bin/q:1063-1070`; no option in `bin/q` skips the history.
- Finding 17: `ls -l probe/hear/check.py` shows no execute bit; `scripts/verify.sh:204`; `.gitignore:4`.
