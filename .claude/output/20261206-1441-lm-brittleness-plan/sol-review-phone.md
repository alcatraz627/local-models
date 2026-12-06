## High severity

1. **Auth and LAN fallback — the Pi’s manager credential would cross the home network in plaintext.** `lm net` binds plain HTTP on every interface and accepts a reusable bearer key. The proposed LAN fallback would carry the same credential that later authorizes coding-server controls.

   [/Users/alcatraz627/Code/local-models/lib/lmnet.py:383](/Users/alcatraz627/Code/local-models/lib/lmnet.py:383)  
   /Users/alcatraz627/Code/local-models/lib/lmnet.py:383  
   /Users/alcatraz627/Code/local-models/lib/lmnet.py:332  
   /Users/alcatraz627/Code/local-models/lib/lmnet.py:135

2. **Auth, slice 5, and question 7 — the proposed relay bypasses the Mac’s existing owner-signature requirement for service controls.** In its default device mode, the Pi assistant accepts any reachable caller with the mesh token. The Mac would then see the approved Pi as the caller. The existing Mac Switchboard endpoint requires an owner signature for the specific service action, which constrains the routing decision in question 7.

   [/Users/alcatraz627/Code/Claude/csync/agent/switchboard.go:142](/Users/alcatraz627/Code/Claude/csync/agent/switchboard.go:142)  
   /Users/alcatraz627/Code/Claude/csync/agent/switchboard.go:142  
   /Users/alcatraz627/Code/Claude/csync/assist/main.go:222  
   /Users/alcatraz627/Code/Claude/csync/assist/devices.go:97  
   /Users/alcatraz627/Code/Claude/csync/assist/devices.go:149

3. **Auth — `lm net off` can lose a race to an incoming request and leave the manager enabled.** A request can read an approved row, the CLI can save `off`, and the request can then overwrite the file with its old snapshot while updating `last_seen`. The locks are process-local. The existing test changes the state on the server’s own instance, so it misses the CLI race.

   [/Users/alcatraz627/Code/local-models/lib/lmnet.py:135](/Users/alcatraz627/Code/local-models/lib/lmnet.py:135)  
   /Users/alcatraz627/Code/local-models/lib/lmnet.py:135  
   /Users/alcatraz627/Code/local-models/lib/lmnet.py:157  
   /Users/alcatraz627/Code/local-models/lib/lmnet.py:493  
   /Users/alcatraz627/Code/local-models/probe/fixtures/net-contract.py:77

4. **Mac-side pin protection — a phone wake can replace an owner’s `forever` pin with a finite timer.** `warm on` writes a new `keep_alive` even if the model is already loaded. The plan protects pins on release only, and acceptance check 1 exercises only that refusal.

   [/Users/alcatraz627/Code/local-models/bin/warm:24](/Users/alcatraz627/Code/local-models/bin/warm:24)  
   /Users/alcatraz627/Code/local-models/bin/warm:24  
   /Users/alcatraz627/Code/local-models/bin/warm:128

5. **Timed leases and slice 4 — ordinary inference can turn a timed phone lease into an indefinite pin.** The current Mac text service invokes `lm`, and `q` sends `keep_alive: -1` whenever the model is resident. This also affects local `q` calls after a slice 1 wake. Acceptance check 11 can pass because it checks the reply and log entries without rechecking expiry.

   [/Users/alcatraz627/Code/local-models/bin/q:825](/Users/alcatraz627/Code/local-models/bin/q:825)  
   /Users/alcatraz627/Code/local-models/bin/q:825  
   /Users/alcatraz627/Code/local-models/bin/q:911  
   /Users/alcatraz627/Code/Claude/csync/local-model/server.mjs:65

6. **Mac-side release — forwarding the target directly to `warm off` gives the phone broader unload authority than the plan specifies.** `all` is a control argument that unloads every resident model and releases its memory grants. The single-model path also lacks a lease-ownership check, so it can stop a locally started model.

   [/Users/alcatraz627/Code/local-models/bin/warm:139](/Users/alcatraz627/Code/local-models/bin/warm:139)  
   /Users/alcatraz627/Code/local-models/bin/warm:139

7. **Mac-side memory rules and Risks — the memory guard cannot provide the promised pre-load refusal.** The current `lm net` check is a generic 2 GB floor inside the job queue. `warm` requests a best-effort grant, and the watchdog acts after pressure rises by killing the largest model process, which can be doing unrelated local work. A wake that bypasses the queue needs its own admission behavior.

   [/Users/alcatraz627/Code/local-models/scripts/mem-guard.py:213](/Users/alcatraz627/Code/local-models/scripts/mem-guard.py:213)  
   /Users/alcatraz627/Code/local-models/scripts/mem-guard.py:213  
   /Users/alcatraz627/Code/local-models/lib/lmnet.py:31  
   /Users/alcatraz627/Code/local-models/lib/lmnet.py:222  
   /Users/alcatraz627/Code/local-models/bin/_lib.sh:386

## Medium severity

8. **Auth enrollment — repeating `lm net approve <Pi>` can leave the Pi waiting indefinitely.** If the Pi was named ahead of time and its first connection cannot be vouched for, the server adds a pending row alongside the expected row. The CLI selects the first matching row and leaves an expected row unchanged. The existing test avoids this case by forgetting and recreating the device.

   [/Users/alcatraz627/Code/local-models/lib/lmnet.py:157](/Users/alcatraz627/Code/local-models/lib/lmnet.py:157)  
   /Users/alcatraz627/Code/local-models/lib/lmnet.py:157  
   /Users/alcatraz627/Code/local-models/lib/lmnet.py:135  
   /Users/alcatraz627/Code/local-models/probe/fixtures/net-contract.py:89

9. **Mac-side lease limits — the current CLI does not enforce the claimed caps.** The 2-hour and 60-minute values are defaults. I exercised the TTL validator in isolation and it accepted `0`, `3h`, `4h`, and `forever`. The network handler needs explicit bounds, including a positive minimum.

   [/Users/alcatraz627/Code/local-models/bin/warm:81](/Users/alcatraz627/Code/local-models/bin/warm:81)  
   /Users/alcatraz627/Code/local-models/bin/warm:81  
   /Users/alcatraz627/Code/local-models/bin/warm:22  
   /Users/alcatraz627/Code/local-models/bin/warm:54  
   /Users/alcatraz627/Code/local-models/config.sh:13

10. **Mac-side JSON errors and loading state — adding `--json` alone can preserve wrong diagnoses and leave a wake hanging.** The load request has no deadline. A transport failure reports server down, and an Ollama error body is classified by whether *any* watchdog kill appeared in the last 90 seconds. The existing Android assistant-action client times out after 10 seconds, shorter than the planned cold-load window.

    [/Users/alcatraz627/Code/local-models/bin/warm:26](/Users/alcatraz627/Code/local-models/bin/warm:26)  
    /Users/alcatraz627/Code/local-models/bin/warm:26  
    /Users/alcatraz627/Code/csync-hub/app/src/main/java/com/csync/hub/MeshClient.java:521

11. **Acceptance checks 1, 4, and 9, and the evening sweep check — the checks can pass with broken release behavior.** The negative manager test covers wake only. An empty resident list also passes when Ollama is down, and unloading every model passes when small is the only model loaded. `warm off` suppresses stop errors, so the checks need to assert the response, server health, exact released target, and survival of a second model.

    [/Users/alcatraz627/Code/local-models/bin/warm:139](/Users/alcatraz627/Code/local-models/bin/warm:139)  
    /Users/alcatraz627/Code/local-models/bin/warm:139  
    /Users/alcatraz627/Code/local-models/bin/warm:157

12. **Pi relay and acceptance checks 6–8 — the smoke test uses the wrong listener and never exercises a real relay mutation.** The assistant binds its Tailscale IPv4 address, so `127.0.0.1:8791` cannot reach it. With Pi Tailscale down, the phone cannot get `pi_offline` from that listener. The live checks call status only, and check 8 accepts `mac_offline` even if the LAN fallback was never attempted. It also omits restoring Mac Tailscale.

    [/Users/alcatraz627/Code/Claude/csync/assist/main.go:132](/Users/alcatraz627/Code/Claude/csync/assist/main.go:132)  
    /Users/alcatraz627/Code/Claude/csync/assist/main.go:132  
    /Users/alcatraz627/Code/Claude/csync/assist/main.go:50

13. **Status cache and acceptance check 10 — a cached success can keep controls enabled after sleep and miss the ten-second target.** A reading taken just before sleep can survive the entire ten-second cache window, followed by the next phone poll and upstream timeout. The same policy can make an old loaded row appear to confirm an extension while showing the old expiry.

    [/Users/alcatraz627/Code/local-models/.claude/output/20261206-1441-lm-brittleness-plan/phone-plan.md:210](/Users/alcatraz627/Code/local-models/.claude/output/20261206-1441-lm-brittleness-plan/phone-plan.md:210)  
    /Users/alcatraz627/Code/local-models/.claude/output/20261206-1441-lm-brittleness-plan/phone-plan.md:210  
    /Users/alcatraz627/Code/local-models/.claude/output/20261206-1441-lm-brittleness-plan/phone-plan.md:141

14. **Phone Mac page — the page can identify one Mac while the relay controls another.** Android chooses from a roster that can contain replaced machines and other people’s Macs. The relay has one upstream and the plan specifies no identity check tying it to the Mac named on the page.

    [/Users/alcatraz627/Code/csync-hub/app/src/main/java/com/csync/hub/DevicePages.java:767](/Users/alcatraz627/Code/csync-hub/app/src/main/java/com/csync/hub/DevicePages.java:767)  
    /Users/alcatraz627/Code/csync-hub/app/src/main/java/com/csync/hub/DevicePages.java:767

15. **Phone chat and slice 4 — the plan misdiagnoses the current “asleep” label and omits the picker change needed for wake-on-pick.** The 5125 health route returns OK independently of model residency. The conversation picker saves locally, and the Pi first sees the model selection on `/chat`.

    [/Users/alcatraz627/Code/csync-hub/app/src/main/java/com/csync/hub/MainActivity.java:4112](/Users/alcatraz627/Code/csync-hub/app/src/main/java/com/csync/hub/MainActivity.java:4112)  
    /Users/alcatraz627/Code/csync-hub/app/src/main/java/com/csync/hub/MainActivity.java:4112  
    /Users/alcatraz627/Code/Claude/csync/assist/local.go:52  
    /Users/alcatraz627/Code/Claude/csync/local-model/server.mjs:96  
    /Users/alcatraz627/Code/Claude/csync/assist/chat.go:67

16. **Slice 4 text migration — “say hi” can pass after losing streaming and Stop.** The current service emits deltas and kills the job on disconnect. The normal `lm net` handler waits for the job to finish before sending one JSON response. The migration needs explicit coverage for incremental output and cancellation.

    [/Users/alcatraz627/Code/Claude/csync/local-model/server.mjs:54](/Users/alcatraz627/Code/Claude/csync/local-model/server.mjs:54)  
    /Users/alcatraz627/Code/Claude/csync/local-model/server.mjs:54  
    /Users/alcatraz627/Code/Claude/csync/local-model/server.mjs:92  
    /Users/alcatraz627/Code/local-models/lib/lmnet.py:351

17. **Slice 5, question 1, and acceptance check 12 — the check leaves Codex untested and needs to distinguish the Claude app from its browser fallback.** The Pi code already answers the technical part of question 1. It deliberately provides no Codex session URL, and Android opens Claude’s HTTPS URL with a generic view intent. Codex’s start command exits after launching a separate daemon, so a Claude process check cannot establish Codex readiness or shutdown.

    [/Users/alcatraz627/Code/Claude/csync/assist/pi_agents.go:31](/Users/alcatraz627/Code/Claude/csync/assist/pi_agents.go:31)  
    /Users/alcatraz627/Code/Claude/csync/assist/pi_agents.go:31  
    /Users/alcatraz627/Code/csync-hub/app/src/main/java/com/csync/hub/DevicePages.java:469  
    /Users/alcatraz627/Code/Claude/csync/ops/pi-control/codex-rc.service:9

## Low severity

18. **What must not change — the cited `claude-see` check does not exist.** The suite runs an isolated `lm net` fixture, and its launchd health loop checks only the Ollama job. The separate `claude-see` LaunchAgent can fail while the suite stays green.

    [/Users/alcatraz627/Code/local-models/scripts/verify.sh:339](/Users/alcatraz627/Code/local-models/scripts/verify.sh:339)  
    /Users/alcatraz627/Code/local-models/scripts/verify.sh:339  
    /Users/alcatraz627/Code/local-models/scripts/verify.sh:59  
    /Users/alcatraz627/Library/LaunchAgents/com.alcatraz.gcc-claude-see.plist:5

The review was read-only. Live Mac service behavior, Pi reachability, and phone behavior remain **UNCONFIRMED**.
