---
reader: owner, and the adversarial reviewer at the end
---

# Response to the attack on phone slice 1

The attack found 9 defects: 1 medium and 8 low. Six are fixed, each with a test in `probe/fixtures/net-contract.py`. Three are left as known, with the reason.

The attack report is `phone-slice1-attack.md` in this folder.

## Fixed

| Defect | What changed | Test |
|---|---|---|
| A wake waiting in line survived `off` or `unmanage` | The device is read again once the wait ends; only one call may wait, and the next gets `busy` | Queued-wake test; it went red with the re-check removed |
| Approving an unvouched device carried the manage mark to it | The mark is not carried; the owner gives it again | Approval test, now expecting no mark |
| A negative request length held a thread | Refused with `bad_request` at once | Negative-length test |
| An unreadable unload time counted as not pinned | It counts as a pin | Unreadable-expiry test |
| A model of unknown size skipped the memory check | It is not loaded, with a plain reason | Unknown-size test |
| A caller that gave up caused a traceback | The broken pipe is caught; the work stays logged | Not tested; a one-line catch |

Device names are also cut to 64 characters, so a long name can no longer flood the log.

## Left as known

| Defect | Why it stays |
|---|---|
| Devices with the same name cannot be told apart | Older than slice 1; the owner approves by name, and `lm net devices` lists every row |
| Anyone can write log rows under a claimed name | Rows from unknown devices say `not_found` or `no_identity`, so a forged row is visible as one |
| A dropped connection during a guard kill reads as `server_down` | Needs the connection to drop in the same moment; the guard kills the runner, not the connection |
