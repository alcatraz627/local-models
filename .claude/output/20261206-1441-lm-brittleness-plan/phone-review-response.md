---
reader: owner
---

# Response to Sol's review of the phone plan

Sol found 18 problems in the phone plan: 7 high, 10 medium and 1 low. All 18 are accepted, and none is rejected.

- Nine change the plan itself, and each now has a step or a check that fails on the broken case.
- Eight sit in the Mac half, which the slice 1 build is closing in code right now.
- One, `q` turning a timed lease into a pin, is already fixed on main.

I checked each finding against the code it names before deciding. Every one held.

Two owner questions moved. Question 7's draft changed, because the Mac already demands your signature for server actions, and only its agent checks it today. Question 8 is new: whether the Pi should reach the Mac over the home network when Tailscale is off. The question text for 1 gained a fact, and its draft is unchanged.

## High

| Finding | Decision | What changed in the plan |
|---|---|---|
| 1. The Pi's key would cross Wi-Fi readable | Accepted | Manager calls go over Tailscale only, the Mac refuses them otherwise, and new question 8 asks about a home path |
| 2. The relay skips your signature for server actions | Accepted | Coding servers need your signature; question 7's draft now puts them in the Mac agent as Switchboard rows |
| 3. `lm net off` can lose a race | Closed in the slice 1 build, see phone-slice1-report.md | The Mac rules now say switching off holds with a request in flight |
| 4. A phone wake can replace a pin | Closed in the slice 1 build, see phone-slice1-report.md | The Mac rules say a wake never shortens a pin; check 1 tests it |
| 5. `q` turns a timed lease into a pin | Closed on main | `q` now sends the remaining lease time; check 11 confirms the unload time holds |
| 6. Release can unload everything | Closed in the slice 1 build, see phone-slice1-report.md | Release takes one model, never `all`, and not one you loaded yourself |
| 7. The memory guard cannot refuse before loading | Closed in the slice 1 build, see phone-slice1-report.md | The wake checks memory itself; the risk line names the watchdog's limit |

## Medium

| Finding | Decision | What changed in the plan |
|---|---|---|
| 8. Re-approving a waiting Pi can fail | Closed in the slice 1 build, see phone-slice1-report.md | The Mac rules say approval works for a Pi named ahead and then waiting |
| 9. The caps are defaults, not limits | Closed in the slice 1 build, see phone-slice1-report.md | `lm net` enforces the caps and a minimum; check 1 tests zero |
| 10. Wrong error codes and a hanging wake | Closed in the slice 1 build, see phone-slice1-report.md | The phone half is now a rule: the Pi answers a wake at once |
| 11. Checks pass with broken release | Closed in the slice 1 build, see phone-slice1-report.md | Checks 4 and 9 and the sweep check now assert server up and a second model surviving |
| 12. The relay check uses the wrong address | Accepted | Checks use the Pi's Tailscale address, wake and release through it, and restore Tailscale |
| 13. A cached reading can hide a sleeping Mac | Accepted | A 3-second timing budget, a wake clears the cache, and an extend needs a later unload time |
| 14. The page and the relay can mean different Macs | Accepted | Status names its Mac, a mismatch shows `wrong_mac` with no controls, and the Go test covers it |
| 15. The "asleep" label is misdiagnosed | Accepted | The cause is the stopped 5125 service; the first chat message wakes the model, not the picker |
| 16. The chat check passes without streaming or Stop | Accepted | Slice 4 keeps streaming and stop-on-hang-up, and check 11 tests both |
| 17. The coding check skips Codex and the browser fallback | Accepted | Check 12 tests the Claude app, Codex start and stop, and your signature |

## Low

| Finding | Decision | What changed in the plan |
|---|---|---|
| 18. The claude-see check does not exist | Accepted | A real check on the launchd job and port 5118, watched red once |

## Sources

- Sol's review: `sol-review-phone.md` in this folder. The slice 1 build: `phone-slice1-report.md` in this folder.
- Finding 1: `lib/lmnet.py:332-334` (bearer key), `lib/lmnet.py:386` (binds every interface, plain HTTP).
- Finding 2: csync `agent/switchboard.go:142-155`; csync `assist/main.go:222-230`, `assist/devices.go:149-153`.
- Finding 5: `bin/q:866-870` keeps a lease's remaining time, on main 2026-12-06.
- Findings 3, 4, 6 to 11: `lib/lmnet.py:135`, `:157`, `:222`; `bin/warm:24`, `:26`, `:81`, `:139`, `:157`; `scripts/mem-guard.py:213`; csync-hub `MeshClient.java:521-526`.
- Finding 12: csync `assist/main.go:50-55`, `:132` (listens on the Tailscale address).
- Finding 13: the plan's old 10-second Pi cache, in its Risks section.
- Finding 14: csync-hub `DevicePages.java:767-790` (picks a Mac from a mixed roster).
- Finding 15: csync `assist/local.go:52-61`, `local-model/server.mjs:96`, `assist/chat.go:67-75`; csync-hub `MainActivity.java:4112-4118`.
- Finding 16: csync `local-model/server.mjs:54-92`; `lib/lmnet.py:351`.
- Finding 17: csync `assist/pi_agents.go:31-36`, `ops/pi-control/codex-rc.service:9-17`; csync-hub `DevicePages.java:469`.
- Finding 18: `rg "claude-see|5118" scripts/verify.sh` found nothing; `~/Library/LaunchAgents/com.alcatraz.gcc-claude-see.plist:5`.
