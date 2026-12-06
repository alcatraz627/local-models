---
reader: the owner
---

# Plan: wake and manage this Mac's models from the csync phone app

<!-- sessions: phone-plan@2026-12-06 -->

Planning only. No code, service or setting was changed. I did not reach the Pi or the phone, so anything about their live state is marked UNCONFIRMED.

## Recommendation

Give `lm net` on this Mac three new calls (status, wake, release) and let the Pi's assistant pass them on for the phone.

- The phone already trusts the Pi.
- The Pi becomes one more approved `lm net` device.
- The Mac keeps its own rules. Every wake is a timed lease, nothing is pinned from a phone, and every call lands in the request log.

```
 csync app (Android)
      |  mesh token, as today
      v
 Pi assistant  ---------- new: /mac/status, /mac/wake, /mac/release
      |  its own lm net identity, approved once on the Mac
      v
 lm net on the Mac (port 5119, already running at login)
      |  new: /v1/status, /v1/warm, /v1/release
      v
 warm on / warm off / warm status      claude-rc and Codex servers
 (the same commands you type)           (later slice)
```

Three things I found that change the shape of the work:

1. No Claude Code or Codex remote server runs on this Mac today, and nothing on the Mac is set up to start one. That half of the card is new building, not a status read.
2. The Pi screen in the app already has Stop and "Open in Claude" for the Pi's coding servers. Stop sits inside the three-dot menu, and the Codex row has no way to open anything. I think that is what the card's complaint is about, and question 1 asks you to confirm.
3. The assistant already has a "Mac (small, no tools)" model. It talks to a separate small service in the csync repo on port 5125 with its own token, and that service is stopped in pm2 right now. This plan folds it into `lm net`, so there is one door into the Mac's models and not two.

## Who does what

| Repo | Work |
|---|---|
| local-models | The three new `lm net` calls, a "may manage" mark on a device, tests, docs |
| csync, Pi assistant | Relay routes, the Pi's `lm net` identity, plain reasons when the Mac is away |
| csync, Mac agent | Nothing in the first four slices |
| csync-hub, phone app | A Models section on the Mac page, later the coding server rows |
| gcc | Two named on-demand services for the Mac's coding servers, later slice |

## The Mac side

All three calls live in `lm net` beside the vision and image calls. They answer JSON with a fixed `code` on every refusal, so the Pi and the phone never read meaning out of a sentence.

| Call | What it does |
|---|---|
| `GET /v1/status` | Lists loaded models, each with size and when it unloads. Lists the tiers that can be woken. Says whether the model server is up, free memory, and later the coding servers' state |
| `POST /v1/warm` | Loads one named tier or installed model for a set time. Runs the same `warm on` you type |
| `POST /v1/release` | Unloads one named model now. Runs `warm off` |

Rules the calls keep:

- A wake always carries a time. The longest is 2 hours for the small model and 60 minutes for any other, the same limits `warm` has today. "Forever" is refused from the network.
- Waking a model that is already loaded resets its timer. That is how the phone extends a lease.
- A model you pinned at the Mac with `forever` shows as pinned. The phone cannot release it.
- Status never waits behind a running image or vision job. A wake does not queue either. The memory guard decides whether it fits, and a refusal says so.
- Status reads the loaded list from the model server itself, as `warm status --json` does. No second state file.

One fix to `warm` comes with this. Today it exits with the same number for "model not installed" and "the memory guard stopped the load", and only the sentence differs. The new call needs those as two codes, so `warm on` gains a `--json` answer that names which one happened.

`warm`'s help text says screens may read the loaded state and must not change it. This plan changes that rule for devices you mark as managers. The help text gets updated in the same change.

## Auth

The phone does not get its own key to the Mac. The chain is phone to Pi with the mesh token as today, then Pi to Mac as an `lm net` device.

- The Pi keeps a private key in a file only its user can read, and sends its name and that key on every call. This needs no Python on the Pi, only two request headers from the assistant.
- You name the Pi once on the Mac with `lm net approve`. If Tailscale is on at both ends on first contact and confirms the name, the Pi is let in with no further step. If it cannot confirm, the Pi shows as waiting and the same command approves it.
- `lm net off` for the Pi cuts all of it at once, and `lm net log` shows every wake and release with the device name.

Today one approval covers everything a machine offers. Waking models is more than borrowing a vision model, so I propose a second mark, "may manage this Mac". This is question 2.

| Device | Vision and images | Wake, release, coding servers |
|---|---|---|
| The Pi | yes | yes, it carries the mark |
| The M5 Air, named ahead of time | yes | no |

## The Pi relay, and when the Mac is away

The Pi's assistant gains three routes that mirror the Mac's. The phone only ever talks to the Pi for this.

When the Mac does not answer, the Pi works out why before it replies:

| What the Pi sees | Code it returns |
|---|---|
| Tailscale shows the Mac offline | `mac_offline` |
| The Mac is online, port 5119 refuses | `mac_not_serving` |
| The Mac answers "waiting" or "switched off" | `not_approved`, `switched_off` |
| The Pi's own Tailscale is down | `pi_offline` |

Tailscale is on at this Mac today, and its address matches the one the assistant already uses. You have said it is usually off.

When it is off, `lm net` still listens on the home network, so the Pi tries the Mac's home-network name second. That only helps while both are at home.

UNCONFIRMED: that the Pi and the Mac share a network, and that the Mac's name resolves from the Pi.

A sleeping Mac cannot be woken by this plan's first slices. The phone says it is asleep and offers nothing that pretends otherwise. Two later steps, each needing a measurement first:

- While a phone-started lease is live and the Mac is on power, `lm net` holds off idle sleep, and lets go when the lease ends. A closed lid still sleeps.
- The Pi sends a wake packet over the home network. UNCONFIRMED whether this Mac answers one on Wi-Fi. It gets a ten-minute test before any building.

## The phone screen

On the Mac's page in the app, under "On the Mac", a Models section:

- One row per tier that can be woken (small, big, code), plus any other model that is loaded. Each row says loaded or not, its size, and "unloads at 14:20" when it is loaded.
- Tapping a row that is not loaded offers 30 minutes, 1 hour or 2 hours, capped by that tier's limit, then shows "Loading" until status confirms it. A big model can take most of a minute.
- A loaded row has a visible Release control and an Extend control. Neither is hidden in a menu.
- A line above the rows says how the Mac stands: reachable or the reason it is not, free memory, and the age of the reading.
- The list is read again every few seconds only while the page is open.

In chat, the "Mac (small, no tools)" model stops reading as asleep just because nothing is loaded. Picking it wakes the small model for 30 minutes and the first message waits for the load. That is the "use in the csync app" part of the card.

Later, a Coding sessions section on the Mac page that matches the Pi's, with the row fixes from question 1 applied to both pages.

## Failure states the phone must show

| Code | What the phone says |
|---|---|
| `pi_unreachable` | The Pi did not answer. Check the phone's Tailscale |
| `mac_offline` | The Mac is asleep or off Tailscale |
| `mac_not_serving` | The Mac is on, model sharing is switched off there |
| `not_approved` | The Mac has not approved the Pi yet, with the command to run |
| `switched_off` | The Mac has switched the Pi off for now |
| `not_manager` | The Pi may borrow models but not manage them |
| `server_down` | The Mac's model server did not start |
| `model_missing` | That model is not installed on the Mac |
| `low_memory` | Not enough free memory on the Mac to load it |
| `bad_lease` | That time is longer than this model allows |
| `pinned` | Pinned at the Mac, release it there |
| `load_timeout` | The Mac accepted the wake, the model is still not loaded |

A reading older than 30 seconds is shown with its age and never as current. A wake the Pi accepted is shown as "Loading" until a status read confirms the model, never as done.

## Slices

| Slice | What ships | Proves |
|---|---|---|
| 1, smallest first | The three `lm net` calls, the manager mark, the `warm --json` codes, tests | The Mac half works from another device with curl |
| 2 | Pi relay routes, Pi identity, away reasons | The Pi can wake the Mac and explain a failure |
| 3 | Models section on the phone's Mac page | The card's main ask, end to end |
| 4 | A text call on `lm net`, the assistant's Mac model moved onto it, wake on pick, the 5125 service retired | The woken model is usable in chat |
| 5 | Coding servers on the Mac, state and start and stop, phone rows, Pi row fixes | The second half of the card |
| 6 | Hold off sleep during a lease, wake packet test | Fewer "Mac is asleep" answers |

Slice 1 touches one repo, needs no Pi and no phone, and can be checked on this Mac alone. The Pi row fixes in slice 5 are phone-only and can move up beside slice 3 if you want them sooner.

Who builds it: each slice goes to one sonnet seat at medium effort, because the patterns exist in both repos. I review slices 1 and 5 myself, since those two decide what a network device may change on the Mac.

## What must not change

| Stays as it is | Check that would catch a break |
|---|---|
| Vision and image calls for approved devices | The existing net contract tests pass unchanged |
| Nothing loaded by default | `warm status --json` is empty after a fresh login with the phone untouched |
| The 19:00 unload sweep still clears phone-started leases | Wake at 18:55, read status at 19:01 |
| claude-see on port 5118 | Its own check in `scripts/verify.sh` |
| The Pi's coding server rows keep start, stop, restart and open | The assistant's existing tests for those routes |

## Acceptance checks

Each is a command or a short action with a pass line. Slice in brackets.

1. [1] `.venv/bin/python probe/fixtures/net-contract.py` passes with new tests for: status refused to an unapproved device, wake refused to an approved device without the manager mark, wake refused for "forever" and for a time over the cap, release refused for a pinned model, every wake and release logged.
2. [1] Watch one of those tests go red first: remove the manager check, run the file, see the test fail, restore it.
3. [1] On the Mac, as a test device marked manager: `curl -s -X POST -H "Authorization: Bearer $KEY" -H "X-LM-Device: testpi" -d '{"model":"small","lease":"30m"}' http://127.0.0.1:5119/v1/warm`, then `warm status --json` shows the small model with an unload time about 30 minutes ahead.
4. [1] The same call to `/v1/release`, then `warm status --json` shows nothing loaded.
5. [1] `lm net log 5` shows both calls with the device name. `bash scripts/verify.sh` stays green.
6. [2] `go test ./...` in the assistant folder passes, with a fake Mac that returns each code in the failure table.
7. [2] From the Pi: `curl -s -H "X-Csync-Token: $TOKEN" http://127.0.0.1:8791/mac/status` returns the Mac's loaded list. Then `gcc-schedule disable lm-net` on the Mac and the same call returns `mac_not_serving`. Re-enable after.
8. [2] `tailscale down` on the Mac, same call from the Pi: the home-network path answers, or the code is `mac_offline`. Either is a pass, and the result goes in the docs.
9. [3] On the phone: wake small for 30 minutes, see "Loading" then the unload time, confirm with `warm status --json` on the Mac. Release from the phone, confirm the Mac shows nothing loaded.
10. [3] Close the Mac's lid, open the phone page: the line reads "asleep or off Tailscale" within 10 seconds and no row offers a control that cannot work.
11. [4] In the app's chat, pick the Mac model with nothing loaded, send "say hi": an answer arrives, and `lm net log 3` shows the wake and the question. `pm2 ls` no longer lists the 5125 service.
12. [5] Start Claude Code on the Mac from the phone, tap the row, the Claude app opens on its sessions. Stop it from the phone, and `pgrep -fl remote-control` on the Mac prints nothing.

Checks 7 to 12 need the Pi reachable and the phone in hand. Until they run they stay UNCONFIRMED, however green slice 1 is.

## Questions only you can answer

Defaults I applied, silence means agreement:

- Wakes from the phone are timed only, capped at 2 hours for small and 60 minutes for the rest.
- The phone cannot release a model you pinned at the Mac.
- The phone gets no key to the Mac. Everything goes through the Pi.
- The 5125 service in the csync repo is retired once slice 4 works.

Open, each with my draft:

1. The card says the Pi version "doesn't allow turning off or clicking to go into each mobile app". The code has Stop in the three-dot menu and opens Claude on tap. Codex has no open at all. Is the fix a visible Stop on each running row, plus a tap that opens the ChatGPT app for Codex? Draft: yes to both, on the Pi page and the new Mac rows.
2. May any approved `lm net` device wake models, or only ones you mark? Draft: only marked ones, and only the Pi gets the mark. The M5 Air keeps vision and images.
3. Does "wake" include waking a sleeping Mac, or only loading models on an awake one? Draft: loading only for slices 1 to 5. Sleep is slice 6, after the wake packet test.
4. May I add two on-demand services on the Mac, `gcc-claude-rc` and `gcc-codex-rc`, listed in Switchboard and off at login? Draft: yes, started only from the phone or Switchboard.
5. Which folder should the Mac's Claude Code sessions open in? Draft: `~/Code`.
6. May the Mac hold off idle sleep while a phone-started lease is live? Draft: yes, on power only, and it ends with the lease.
7. Should coding server control on the Mac live in `lm net` or in the csync Mac agent? Draft: `lm net`, so one device list, one off switch and one log cover everything the Pi can change here. The cost is that `lm net` grows past models.

## Risks

- A phone that can start a Claude Code server on the Mac widens what a stolen Pi token can do. It can start the server, and it cannot open a session without your Claude sign-in. The manager mark and `lm net off` are the controls.
- A big model woken from the phone while you render an image at the Mac competes for memory. The memory guard refuses the load, and the phone must show that as `low_memory` and not as a hang.
- Status is logged like every other request. A page left open adds a row every few seconds, so the Pi answers repeat reads from a 10-second copy.
- UNCONFIRMED: `codex remote-control` on this Mac's Codex version. It is not run here today. Slice 5 starts by running it once by hand.

## Sources

Read on 2026-12-06 from the working trees.

- lm net: `/Users/alcatraz627/Code/local-models/lib/lmnet.py:31` (services), `:41` (port 5119), `:114-171` (device states, approve ahead of time), `:182-189` (request log), `:205-220` (admit), `:222-235` (one job at a time, memory floor), `:336-349` (hello), `:386` (binds every interface)
- lm net tests: `/Users/alcatraz627/Code/local-models/probe/fixtures/net-contract.py:70-176`
- lm net at login: `/Users/alcatraz627/Code/local-models/scripts/gcc-lm-net:1-12`, `~/Library/LaunchAgents/com.alcatraz.lm-net.plist`; live process seen with `pgrep` (pid 882); `curl http://127.0.0.1:5119/v1/hello` answered with services see and imagine
- Devices today: `lm net devices` shows one row, `anmols-macbook-air`, state expected
- warm: `/Users/alcatraz627/Code/local-models/bin/warm:22` (60m default), `:26-50` (load, exit 10 and 11), `:54-69` (lease parsing), `:157-166` (status JSON), `:195` (screens must not toggle)
- Tiers and limits: `/Users/alcatraz627/Code/local-models/config.sh:9-16`, `/Users/alcatraz627/Code/local-models/CLAUDE.md` hard rule 1
- State doc: `/Users/alcatraz627/Code/local-models/docs/STATE.md:210-263`
- Assistant's Mac model: `/Users/alcatraz627/Code/Claude/csync/assist/local.go:19-22` (address, port 5125), `:54-61` (reachability), `:78` (token header); `/Users/alcatraz627/Code/Claude/csync/assist/providers.go:79`, `:121-127` ("asleep or off Tailscale")
- The 5125 service: `/Users/alcatraz627/Code/Claude/csync/local-model/server.mjs:23-38`, `:96-100`; `pm2 ls` shows `csync-local-model` stopped
- Pi coding servers: `/Users/alcatraz627/Code/Claude/csync/assist/pi_agents.go:31-36`, `:148-198`; `/Users/alcatraz627/Code/Claude/csync/ops/pi-control/claude-rc.service:13`; `/Users/alcatraz627/Code/Claude/csync/ops/pi-control/codex-rc.service:16-17`
- Phone rows for them: `/Users/alcatraz627/Code/csync-hub/app/src/main/java/com/csync/hub/DevicePages.java:323-326`, `:430-486` (open on tap at `:474`, Stop inside the menu at `:480`, Codex with no link at `:461-464`), Mac page section at `:852`
- Mac coding servers: `pgrep -fl "remote-control|app-server"` found none; no matching file in `~/Library/LaunchAgents`; a search of `~/.claude/features` and `~/.claude/scripts` found only `/Users/alcatraz627/.claude/scripts/codex/reap-brokers.sh`, which cleans up plugin brokers
- Mac agent's Switchboard relay, for the pattern: `/Users/alcatraz627/Code/Claude/csync/agent/switchboard.go:73-110`, `/Users/alcatraz627/Code/Claude/csync/agent/server.go:82`
- Token-gated Mac service as the recommended pattern, and Tailscale usually off: `/Users/alcatraz627/Code/Claude/csync/docs/timers-reminders-assistant-plan.md:73-76`
- Connector plan, ports and the built Pi MCP step: `/Users/alcatraz627/Code/Claude/csync/docs/claude-connector-plan.md:54-56`, `:82`, `:157-166`
- Pi power levels that never give up Tailscale or the mesh agent: `/Users/alcatraz627/Code/Claude/csync/docs/pi-power-degrade-design.md:33`
- Zero-click ruling: `/Users/alcatraz627/.claude/projects/-Users-alcatraz627-Code-Claude-csync/memory/project_csync-zero-click-ruling.md`
- Tailscale on this Mac: `tailscale status --peers=false` showed it up at 100.65.206.85
