---
reader: the owner
---

# Plan: wake and manage this Mac's models from the csync phone app

<!-- sessions: phone-plan@2026-12-06 -->

Planning only. No code, service or setting was changed by this plan. I did not reach the Pi or the phone, so anything about their live state is marked UNCONFIRMED.

This version was revised after Sol's review. Every finding is closed here or in the slice 1 build, and `phone-review-response.md` in this folder answers each one.

## Recommendation

Give `lm net` on this Mac three new calls (status, wake, release) and let the Pi's assistant pass them on for the phone.

- The phone already trusts the Pi.
- The Pi becomes one more approved `lm net` device, reached over Tailscale only.
- The Mac keeps its own rules. Every wake is a timed lease, nothing is pinned from a phone, and every call lands in the request log.
- Starting or stopping a coding server on the Mac needs your signature from the phone, as Switchboard actions do today. The Pi alone cannot do it.

```
 csync app (Android)
      |  mesh token, as today
      v
 Pi assistant  ---------- new: /mac/status, /mac/wake, /mac/release
      |  its own lm net identity, approved once on the Mac, Tailscale only
      v
 lm net on the Mac (port 5119, already running at login)
      |  new: /v1/status, /v1/warm, /v1/release
      v
 warm on / warm off / warm status      claude-rc and Codex servers
 (the same commands you type)           (later slice, signed Switchboard rows)
```

Three things I found that change the shape of the work:

1. No Claude Code or Codex remote server runs on this Mac today, and nothing on the Mac is set up to start one. That half of the card is new building, not a status read.
2. The Pi screen in the app already has Stop and "Open in Claude" for the Pi's coding servers. Stop sits inside the three-dot menu, and the Codex row has no way to open anything. I think that is what the card's complaint is about, and question 1 asks you to confirm.
3. The assistant already has a "Mac (small, no tools)" model, served by a separate small service.
   - That service lives in the csync repo, on port 5125, with its own token.
   - It is stopped in pm2 right now, and that is why the app shows the Mac model as asleep.
   - This plan folds it into `lm net`, so there is one door into the Mac's models and not two.

## Who does what

| Repo | Work |
|---|---|
| local-models | The three new `lm net` calls, a "may manage" mark on a device, tests, docs |
| csync, Pi assistant | Relay routes, the Pi's `lm net` identity, plain reasons when the Mac is away |
| csync, Mac agent | Signed start and stop for the coding servers, slice 5 |
| csync-hub, phone app | A Models section on the Mac page, later the coding server rows |
| gcc | Two named on-demand services for the Mac's coding servers, later slice |

## The Mac side

All three calls live in `lm net` beside the vision and image calls. They answer JSON with a fixed `code` on every refusal, so the Pi and the phone never read meaning out of a sentence.

| Call | What it does |
|---|---|
| `GET /v1/status` | Loaded models with size and unload time, tiers that can be woken, server up or down, free memory |
| `POST /v1/warm` | Loads one named tier or installed model for a set time. Runs the same `warm on` you type |
| `POST /v1/release` | Unloads one named model now. Never `all` |

Rules the calls keep:

- A wake always carries a time. The longest is 2 hours for the small model and 60 minutes for any other, and there is a minimum above zero. `lm net` enforces these itself, because `warm` treats them as defaults only. "Forever" is refused from the network.
- Waking a model that is already loaded resets its timer. That is how the phone extends a lease.
- A model you pinned at the Mac with `forever` keeps its pin. A wake never shortens it.
- In a later slice, status also reports the coding servers' state.
- A pinned model shows as pinned, and the phone cannot release it. Neither can it release a model you loaded at the Mac yourself.
- Status never waits behind a running image or vision job. A wake does not queue either. It checks free memory itself before loading, and refuses with `low_memory`. It does not lean on the memory watchdog, which acts only after pressure has risen.
- Status reads the loaded list from the model server itself, as `warm status --json` does. No second state file.
- Switching a device off holds even if a request from it is in flight at that moment.
- Approving the Pi works even when it was named ahead of time and then shown as waiting.

`warm on` gains a `--json` answer. It names "model not installed" and "the memory guard stopped the load" as two codes, gives the load a deadline, and says "server down" only when the server did not answer.

`warm`'s help text says screens may read the loaded state and must not change it. This plan changes that rule for devices you mark as managers. The help text gets updated in the same change.

Sol's review found eight gaps in this half. All eight are closed in the slice 1 build running now, and `phone-slice1-report.md` in this folder says how. They were:

- the off switch losing a race with a request in flight
- a wake replacing a pin, and release reaching too far
- the memory check, the caps, and approval of a waiting Pi
- the `--json` codes, and checks that passed on broken release

A ninth, plain `q` calls turning a timed lease into a pin, is already fixed on main. `q` now sends the lease's remaining time.

One Mac-side rule comes in slice 2: a manager call is refused unless it arrives over Tailscale or from the Mac itself.

## Auth

The phone does not get its own key to the Mac. The chain is phone to Pi with the mesh token as today, then Pi to Mac as an `lm net` device.

- The Pi keeps a private key in a file only its user can read, and sends its name and that key on every call. This needs no Python on the Pi, only two request headers from the assistant.
- The Pi sends that key over Tailscale only. `lm net` itself is plain HTTP, so on the home network the key would cross the air readable. Question 8 asks whether you want an encrypted home-network path later.
- You name the Pi once on the Mac with `lm net approve`. If Tailscale is on at both ends on first contact and confirms the name, the Pi is let in with no further step. If it cannot confirm, the Pi shows as waiting and the same command approves it.
- `lm net off` for the Pi cuts all of it at once, and `lm net log` shows every wake and release with the device name.
- The Pi's new Mac routes refuse any caller its device check does not know, even while the rest of the assistant stays in log mode. Slice 2 adds the phone to that list if it is missing.

Today one approval covers everything a machine offers. Waking models is more than borrowing a vision model, so I propose a second mark, "may manage this Mac". This is question 2.

| Device | Vision and images | Wake and release | Coding servers |
|---|---|---|---|
| The Pi | yes | yes, it carries the mark | only with your signature |
| The M5 Air, named ahead of time | yes | no | no |

The signature rule already exists on the Mac. Switchboard actions sent from the phone must carry your fingerprint signature for that row and button, and the mesh token alone is refused. A relay that let the Pi start a server on its own word would skip that.

## The Pi relay, and when the Mac is away

The Pi's assistant gains three routes that mirror the Mac's. The phone only ever talks to the Pi for this.

When the Mac does not answer, the Pi works out why before it replies:

| What the Pi sees | Code it returns |
|---|---|
| Tailscale shows the Mac offline | `mac_offline` |
| The Mac is online, port 5119 refuses | `mac_not_serving` |
| The Mac answers "waiting" or "switched off" | `not_approved`, `switched_off` |
| The Mac's name does not match the Mac on the phone's page | `wrong_mac` |

The assistant listens only on the Pi's Tailscale address. If the Pi's Tailscale is down, the phone gets no answer at all, so that case is the phone's `pi_unreachable` and never a code from the Pi.

Tailscale is on at this Mac today, and its address matches the one the assistant already uses. You have said it is usually off. Until question 8 is answered, a Mac with Tailscale off reads as `mac_offline`, and the phone says Tailscale may be off.

A sleeping Mac cannot be woken by this plan's first slices. The phone says it is asleep and offers nothing that pretends otherwise. Two later steps, each needing a measurement first:

- While a phone-started lease is live and the Mac is on power, `lm net` holds off idle sleep, and lets go when the lease ends. A closed lid still sleeps.
- The Pi sends a wake packet over the home network. It carries no key. UNCONFIRMED whether this Mac answers one on Wi-Fi, and whether the Pi and the Mac share a network. It gets a ten-minute test before any building.

## The phone screen

On the Mac's page in the app, under "On the Mac", a Models section:

- It names the Mac it controls. If that is not the Mac the page shows, the section says so and offers no controls.
- One row per tier that can be woken (small, big, code), plus any other model that is loaded. Each row says loaded or not, its size, and "unloads at 14:20" when it is loaded.
- Tapping a row that is not loaded offers 30 minutes, 1 hour or 2 hours, capped by that tier's limit, then shows "Loading" until status confirms it. A big model can take most of a minute.
- A loaded row has a visible Release control and an Extend control. Neither is hidden in a menu. An extend counts as done only when the unload time moves later.
- A line above the rows says how the Mac stands: reachable or the reason it is not, free memory, and the age of the reading.
- The list is read again every 3 seconds only while the page is open.

The Pi answers a wake as soon as the Mac accepts it, and never waits for the load. The app's client gives up after 10 seconds, which is shorter than a big model's load.

Timing has a budget, so a sleeping Mac shows within 10 seconds. The phone reads every 3 seconds, the Pi keeps a reading for at most 3 seconds, and the Pi waits at most 3 seconds for the Mac. A wake or release drops the Pi's kept reading at once.

In chat, the "Mac (small, no tools)" model reads as available whenever the Mac answers status, loaded or not. That is the "use in the csync app" part of the card.

The picker saves the choice on the phone, so the Pi first learns which model a chat uses when the first message arrives. That message does the waking:

1. The Pi wakes the small model for 30 minutes.
2. The chat shows a short "waking the Mac's model" step.
3. The answer follows.

Later, a Coding sessions section on the Mac page that matches the Pi's, with the row fixes from question 1 applied to both pages.

## Failure states the phone must show

| Code | What the phone says |
|---|---|
| `pi_unreachable` | The Pi did not answer. Check the phone's Tailscale, then the Pi |
| `mac_offline` | The Mac is asleep, or Tailscale is off on it |
| `mac_not_serving` | The Mac is on, model sharing is switched off there |
| `not_approved` | The Mac has not approved the Pi yet, with the command to run |
| `switched_off` | The Mac has switched the Pi off for now |
| `not_manager` | The Pi may borrow models but not manage them |
| `wrong_mac` | The Pi manages a different Mac, named |
| `server_down` | The Mac's model server did not start |
| `model_missing` | That model is not installed on the Mac |
| `low_memory` | Not enough free memory on the Mac to load it |
| `bad_lease` | That time is longer than this model allows |
| `pinned` | Pinned at the Mac, release it there |
| `load_timeout` | The Mac accepted the wake, the model is still not loaded |

A reading older than 10 seconds is shown with its age, never as current, and its controls are off. A wake the Pi accepted is shown as "Loading" until a status read confirms the model, never as done.

## Slices

| Slice | What ships | Proves |
|---|---|---|
| 1, being built now | The three `lm net` calls, the manager mark, the `warm --json` codes, tests | The Mac half works from another device with curl |
| 2 | Pi relay routes, Pi identity, away reasons, Tailscale-only manager calls | The Pi can wake the Mac and explain a failure |
| 3 | Models section on the phone's Mac page | The card's main ask, end to end |
| 4 | A streaming text call on `lm net`, the assistant's Mac model moved onto it, wake on first message, the 5125 service retired | The woken model is usable in chat, with Stop |
| 5 | Coding servers on the Mac as signed Switchboard rows, phone rows, Pi row fixes | The second half of the card |
| 6 | Hold off sleep during a lease, wake packet test | Fewer "Mac is asleep" answers |

The slice 4 text call keeps what the 5125 service does today. It sends the answer in pieces as the model writes it, and stops the job when the phone hangs up. The usual `lm net` call answers once at the end, so this one is built differently.

Slice 1 touches one repo, needs no Pi and no phone, and can be checked on this Mac alone. The Pi row fixes in slice 5 are phone-only and can move up beside slice 3 if you want them sooner.

Who builds it: each slice goes to one sonnet seat at medium effort, because the patterns exist in both repos. I review slices 1 and 5 myself, since those two decide what a network device may change on the Mac.

## What must not change

| Stays as it is | Check that would catch a break |
|---|---|
| Vision and image calls for approved devices | The existing net contract tests pass unchanged |
| Nothing loaded by default | `warm status --json` reports the server up and nothing loaded, after a fresh login with the phone untouched |
| The 19:00 unload sweep still clears phone-started leases | Wake at 18:55; at 19:01 status reports the server up and the model gone |
| claude-see on port 5118 | `launchctl print gui/$(id -u)/com.alcatraz.gcc-claude-see` succeeds and `nc -z 127.0.0.1 5118` connects |
| The Pi's coding server rows keep start, stop, restart and open | The assistant's existing tests for those routes |

The claude-see check is new: `scripts/verify.sh` has none, so the suite stays green with it down. Watch it go red once by unloading the job, then load it again.

## Acceptance checks

Each is a command or a short action with a pass line. Slice in brackets.

1. [1] `.venv/bin/python probe/fixtures/net-contract.py` passes with new tests for each of these:
   - status refused to an unapproved device
   - wake and release each refused to an approved device without the manager mark
   - wake refused for "forever", for zero and for a time over the cap
   - a wake on a pinned model leaves the pin
   - release refused for a pinned model and for `all`
   - every wake and release logged
2. [1] Watch two of those tests go red first: remove the manager check on wake, then on release, run the file each time, see the test fail, restore it.
3. [1] On the Mac, as a test device marked manager: `curl -s -X POST -H "Authorization: Bearer $KEY" -H "X-LM-Device: testpi" -d '{"model":"small","lease":"30m"}' http://127.0.0.1:5119/v1/warm`. The answer is `ok`, and `warm status --json` shows the server up and small loading with an unload time about 30 minutes ahead.
4. [1] Load big at the Mac too, then send the same call to `/v1/release` for small. The answer names small, `warm status --json` shows the server up, small gone and big still loaded.
5. [1] `lm net log 5` shows both calls with the device name. `bash scripts/verify.sh` stays green.
6. [2] `go test ./...` in the assistant folder passes, with a fake Mac that returns each code in the failure table, `wrong_mac` included.
7. [2] From the Pi, on its Tailscale address: `curl -s -H "X-Csync-Token: $TOKEN" http://$PI_TS:8791/mac/status` returns the Mac's loaded list. A wake and a release through the same routes show up in `warm status --json` on the Mac. Then `gcc-schedule disable lm-net` on the Mac and the status call returns `mac_not_serving`. Re-enable after.
8. [2] `tailscale down` on the Mac, same status call from the Pi: the code is `mac_offline` within 5 seconds, and `sudo tcpdump -i en0 -c 1 port 5119` on the Mac sees nothing from the Pi. Then `tailscale up` on the Mac and the status call answers again.
9. [3] On the phone: wake small for 30 minutes, see "Loading" then the unload time. Load big at the Mac. Release small from the phone, and the Mac shows the server up, small gone and big still loaded.
10. [3] Close the Mac's lid, three times. Each time the line reads "asleep, or Tailscale is off" within 10 seconds, and no row offers a control. Extend a loaded row, and it shows "Loading" until the unload time is later than before.
11. [4] Chat with the Mac model, starting with nothing loaded.
    - Send "write 200 words about rain". The waking step shows and the answer arrives in several pieces.
    - `lm net log 3` lists the wake and the question.
    - Send it again and press Stop mid-answer. Within 2 seconds `pgrep -f bin/q` on the Mac prints nothing.
    - `warm status --json` still shows the lease's first unload time.
    - `pm2 ls` no longer lists the 5125 service.
12. [5] Coding servers from the phone.
    - Start Claude Code on the Mac and tap the row. The Claude app, not a browser, opens on its sessions.
    - Stop it, and `pgrep -fl remote-control` on the Mac prints nothing.
    - Start Codex. Its own status reports connected, and the row's open action brings up the ChatGPT app.
    - Stop it, and the daemon seen in the slice 5 hand run is gone.
    - A stop sent through the Pi without your signature is refused.

Checks 7 to 12 need the Pi reachable and the phone in hand. Until they run they stay UNCONFIRMED, however green slice 1 is.

## Questions only you can answer

Defaults I applied, silence means agreement:

- Wakes from the phone are timed only, capped at 2 hours for small and 60 minutes for the rest.
- The phone cannot release a model you pinned at the Mac.
- The phone gets no key to the Mac. Everything goes through the Pi.
- The 5125 service in the csync repo is retired once slice 4 works.
- The Pi's manager key travels over Tailscale only, until question 8 says otherwise.
- The Pi's Mac routes refuse callers its device check does not know.

Open, each with my draft:

1. Is the fix a visible Stop on each running row, plus a tap that opens the ChatGPT app for Codex?
   - The card says the Pi version "doesn't allow turning off or clicking to go into each mobile app".
   - The code has Stop in the three-dot menu and opens Claude on tap.
   - Codex has no session link by design. Its sessions are reached from the ChatGPT app.
   - Draft: yes to both, on the Pi page and the new Mac rows.
2. May any approved `lm net` device wake models, or only ones you mark? Draft: only marked ones, and only the Pi gets the mark. The M5 Air keeps vision and images.
3. Does "wake" include waking a sleeping Mac, or only loading models on an awake one? Draft: loading only for slices 1 to 5. Sleep is slice 6, after the wake packet test.
4. May I add two on-demand services on the Mac, `gcc-claude-rc` and `gcc-codex-rc`, listed in Switchboard and off at login? Draft: yes, started only from the phone or Switchboard.
5. Which folder should the Mac's Claude Code sessions open in? Draft: `~/Code`.
6. May the Mac hold off idle sleep while a phone-started lease is live? Draft: yes, on power only, and it ends with the lease.
7. Should coding server control on the Mac live in `lm net` or in the csync Mac agent?
   - Draft, changed after the review: the Mac agent, as two Switchboard rows.
   - It already checks your signature for each server action, so nothing new has to.
   - The cost is two device lists and two logs, one for models and one for servers.
8. Should the Pi reach the Mac over the home network too, since you keep Tailscale off most of the time?
   - That path is plain HTTP today, so the Pi's key would cross Wi-Fi readable.
   - Draft: not in slices 1 to 5. The phone says Tailscale is off.
   - An encrypted home path becomes its own slice if that message shows up often.

## Risks

- A stolen Pi token can wake and release models, within the caps. It cannot start a coding server, because that needs your signature. The manager mark and `lm net off` are the controls.
- A big model woken from the phone while you render an image at the Mac competes for memory. The wake's own memory check refuses the load, and the phone shows that as `low_memory` and not as a hang. A local job that grows after the load can still meet the watchdog.
- Status is logged like every other request. At one read every 3 seconds, an open page adds about 1,200 rows an hour. If that crowds the log, repeated status reads from one device fold into one row a minute.
- With Tailscale usually off, the phone will often say the Mac is away when it is on and at home. Question 8 decides whether that is worth building around.
- UNCONFIRMED: `codex remote-control` on this Mac's Codex version. It is not run here today. Slice 5 starts by running it once by hand, and names the daemon it leaves running.

## Sources

Read on 2026-12-06 from the working trees.

- lm net: `/Users/alcatraz627/Code/local-models/lib/lmnet.py:31` (services), `:41` (port 5119), `:114-171` (device states, approve ahead of time), `:182-189` (request log), `:205-220` (admit), `:222-235` (one job at a time, memory floor), `:332-334` (bearer key and device header), `:336-349` (hello), `:351` (one answer per job), `:386` (binds every interface, plain HTTP)
- lm net tests: `/Users/alcatraz627/Code/local-models/probe/fixtures/net-contract.py:70-176`
- lm net at login: `/Users/alcatraz627/Code/local-models/scripts/gcc-lm-net:1-12`, `~/Library/LaunchAgents/com.alcatraz.lm-net.plist`; live process seen with `pgrep` (pid 882); `curl http://127.0.0.1:5119/v1/hello` answered with services see and imagine
- Devices today: `lm net devices` shows one row, `anmols-macbook-air`, state expected
- warm: `/Users/alcatraz627/Code/local-models/bin/warm:22` (60m default), `:24` (writes a new keep-alive even when loaded), `:26-50` (load, exit 10 and 11), `:54-69` and `:81` (lease parsing accepts 0, 3h and forever), `:139` (`all` and single release), `:157-166` (status JSON), `:195` (screens must not toggle)
- q keeps a lease's remaining time: `/Users/alcatraz627/Code/local-models/bin/q:866-870`, uncommitted on main 2026-12-06
- Memory watchdog acts after pressure rises: `/Users/alcatraz627/Code/local-models/scripts/mem-guard.py:213`, `/Users/alcatraz627/Code/local-models/bin/_lib.sh:386`
- Slice 1 build and its closures: `phone-slice1-report.md` in this folder
- Tiers and limits: `/Users/alcatraz627/Code/local-models/config.sh:9-16`, `/Users/alcatraz627/Code/local-models/CLAUDE.md` hard rule 1
- State doc: `/Users/alcatraz627/Code/local-models/docs/STATE.md:210-263`
- No claude-see check in the suite: `rg "claude-see|5118" scripts/verify.sh` found nothing; `/Users/alcatraz627/Library/LaunchAgents/com.alcatraz.gcc-claude-see.plist:5`
- Assistant's Mac model: `/Users/alcatraz627/Code/Claude/csync/assist/local.go:19-22` (address, port 5125), `:52-61` (reachable means the health route answers), `:78` (token header); `/Users/alcatraz627/Code/Claude/csync/assist/providers.go:79`, `:121-127` ("asleep or off Tailscale")
- The Pi first sees the chat's model on a message: `/Users/alcatraz627/Code/Claude/csync/assist/chat.go:67-75`; the picker saves on the phone: `/Users/alcatraz627/Code/csync-hub/app/src/main/java/com/csync/hub/MainActivity.java:4112-4118`
- The 5125 service: `/Users/alcatraz627/Code/Claude/csync/local-model/server.mjs:23-38`, `:54-92` (streams pieces, stops on hang-up), `:96-100` (health answers regardless of models); `pm2 ls` shows `csync-local-model` stopped
- Assistant listens on its Tailscale address: `/Users/alcatraz627/Code/Claude/csync/assist/main.go:50-55`, `:132`
- Assistant device check refuses nothing in log mode: `/Users/alcatraz627/Code/Claude/csync/assist/main.go:222-230`, `/Users/alcatraz627/Code/Claude/csync/assist/devices.go:97-118`, `:149-153`
- Switchboard actions need the owner's signature: `/Users/alcatraz627/Code/Claude/csync/agent/switchboard.go:142-155`
- The app's assistant client gives up after 10 seconds: `/Users/alcatraz627/Code/csync-hub/app/src/main/java/com/csync/hub/MeshClient.java:521-526`
- The phone picks a Mac from a roster with old and other Macs: `/Users/alcatraz627/Code/csync-hub/app/src/main/java/com/csync/hub/DevicePages.java:767-790`
- Pi coding servers: `/Users/alcatraz627/Code/Claude/csync/assist/pi_agents.go:31-36` (Codex has no link by design), `:148-198`; `/Users/alcatraz627/Code/Claude/csync/ops/pi-control/claude-rc.service:13`; `/Users/alcatraz627/Code/Claude/csync/ops/pi-control/codex-rc.service:9-17` (start returns once its daemon runs)
- Phone rows for them: `/Users/alcatraz627/Code/csync-hub/app/src/main/java/com/csync/hub/DevicePages.java:323-326`, `:430-486` (open on tap at `:474`, a generic view intent at `:469`, Stop inside the menu at `:480`, Codex with no link at `:461-464`), Mac page section at `:852`
- Mac coding servers: `pgrep -fl "remote-control|app-server"` found none; no matching file in `~/Library/LaunchAgents`; a search of `~/.claude/features` and `~/.claude/scripts` found only `/Users/alcatraz627/.claude/scripts/codex/reap-brokers.sh`, which cleans up plugin brokers
- Mac agent's Switchboard relay, for the pattern: `/Users/alcatraz627/Code/Claude/csync/agent/switchboard.go:73-110`, `/Users/alcatraz627/Code/Claude/csync/agent/server.go:82`
- Token-gated Mac service as the recommended pattern, and Tailscale usually off: `/Users/alcatraz627/Code/Claude/csync/docs/timers-reminders-assistant-plan.md:73-76`
- Connector plan, ports and the built Pi MCP step: `/Users/alcatraz627/Code/Claude/csync/docs/claude-connector-plan.md:54-56`, `:82`, `:157-166`
- Pi power levels that never give up Tailscale or the mesh agent: `/Users/alcatraz627/Code/Claude/csync/docs/pi-power-degrade-design.md:33`
- Zero-click ruling: `/Users/alcatraz627/.claude/projects/-Users-alcatraz627-Code-Claude-csync/memory/project_csync-zero-click-ruling.md`
- Tailscale on this Mac: `tailscale status --peers=false` showed it up at 100.65.206.85
- Sol's review: `sol-review-phone.md` in this folder
