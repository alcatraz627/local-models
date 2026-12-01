---
reader: Aakarsh
---

# Imagine studio and lm opencode: review and plan

Neither the studio nor `lm opencode` runs on Linux or Windows today. Nothing in this document is built. It says where the two tools stand after your test run, and proposes an order of work for the six things you asked about.

## What you decided in your review

You commented on this plan on 2026-11-20. Your answers, and what each one changes:

| Topic | Your answer | What it changes |
|---|---|---|
| Where a render runs | Both modes, picked from a dropdown of available servers. This machine is always one of them. Your M5 Pro can offer itself as a surrogate. | The studio gets a server picker. |
| Device approval | The M5 Air is approved from the start. Other devices ask once. One approval covers everything for that device and can be switched off or on later. | A device list with one switch per device. |
| A home for this | A new part of `lm` for network, policy and settings, grown step by step. Throttling is parked. Proper logs are kept. | A new `lm` area, proposed name `lm net`. claude-see becomes its first general service. |
| Windows | WSL is acceptable if `lm` guides or does the setup and only asks permission. Native is welcome only if the capability is worth the complexity. | WSL first. Native is a later probe. |
| Test machine | No Linux or Windows machine is ready. A Windows laptop can be set up, or a cloud VM can be started with `vg`. | A cloud VM for Linux. The laptop for the WSL setup flow. |
| The Mac experience | It must not get worse. Its success is why friends asked for the tool. | The Mac engine stays as it is. Other engines are added beside it. |
| Cloud image models | Add Gemini and GPT image models. Use a key when one is present. Guide a non-technical person through setup when it is not. | Two more engines and a key setup screen. |
| Feedback on an area | Select an area of any image and comment on it, including earlier images and source images. | A new feedback tool. Section 3 says how. |
| Survey | Look at what existing tools do well before the UI audit. | A survey runs first. Its report is linked in Sources. |
| `see` and `lm` | A tool can stand alone and also live inside `lm`, as long as living inside adds value. | The studio follows the same pattern. |
| How far to go cross-platform | Your call was left to this plan. | Studio and opencode now. The shared parts are written portably so the rest of the suite can follow. |

One thing in the page has to change with the cloud models. The help text says nothing leaves this Mac. With a cloud model chosen, your picture and prompt go to Google or OpenAI, so each model must say plainly where it runs.

## Proposed order of work

Each slice goes through `/bloop`, with its test written first and watched failing before the change lands.

1. Fix the three defects the test run exposed, and write down everything the studio can do today, so nothing is lost in later rebuilds.
2. Put a seam around the image engine and add a hardware probe. The Mac engine stays behind the seam unchanged, and its render times from the last session are the bar it must still meet.
3. Start `lm net`: the list of servers, device approval and logs. Fold claude-see into it, then let the studio render on a chosen server.
4. Read the survey, run the UI audit, get your decision on a direction, then build threads, a queue, a source library and area comments.
5. Add the Gemini and GPT image engines with guided key setup.
6. Add the optional helpers for prompt writing and result checking, and bring the studio and its models under `lm`.
7. Probe the Linux engine on a cloud VM, then build the WSL setup that `lm` walks a person through. Try native Windows last, and only keep it if it is cheap.

The main session writes all of it. The only sub-agents are the `/bloop` validators, on sonnet at medium effort, because they only attack a finished change.

## What your test run showed

In the studio you made three reworks from uploaded photos, each taking 12 to 16 seconds. Two were deleted within a minute. None of the three used "Change it" or "Try again", so the iterate loop went unused.

In opencode there was one session of 213 seconds, started from the kit folder, which ended cleanly. The opencode log keeps only the duration and the exit code, so what the session did is not visible.

The run exposed three defects:

- The details file saved beside each image is empty. It holds the word `null` and nothing else.
- Deleting an image moves the picture to the kit's trash folder and leaves its details file behind.
- A style preset is added to the end of an edit instruction. Your first rework was sent to the model as "Make him happy. Rendered as photorealistic…", and a style sentence works against an instruction that is meant to change one thing.

## 1. Linux and Windows

The image engine is the blocker. The kit draws with mflux, which runs on Apple's MLX and so only on a Mac with an M-series chip. The installer refuses any other machine, and the kit's self-check looks for the same thing.

Some smaller pieces are Mac-only too:

- The kit asks macOS for the amount of memory.
- It uses the macOS image tool to convert uploads and read their size.
- It stops a render and measures disk use in ways Windows does not support.
- The installer and the launcher are bash scripts.

The rest already works anywhere: the server, the history, the page and the prompt improver are plain Python and HTML.

The plan has three parts:

1. Separate the engine from the rest of the kit behind one seam that covers planning a render, building its command, reading progress and cancelling.
2. Try two candidate engines on a real Linux machine before choosing one: diffusers on PyTorch, and stable-diffusion.cpp. Whether either reworks images well with FLUX.2 klein has not been checked.
3. Replace the macOS-only calls with portable ones (Pillow for images) and write the installer in Python.

For `lm opencode` the picture is better:

- opencode and Ollama themselves run on all three systems.
- The `lm` wrapper around them is bash and asks the Mac's memory guard for room. Linux is a small port. Windows means WSL or a rewrite.
- The portable parts are the opencode settings file and the tool instructions it points at.

## 2. Low memory and weak CPU

Today the kit loads a lighter 4-bit copy of the model on a Mac with under 24 GB, and adds a low-memory flag at 18 GB or less. That path has never been run. Below 16 GB the kit offers nothing.

The plan is a hardware probe that picks one of four tiers.

| Tier | Machine | What runs |
|---|---|---|
| Full | 24 GB or more | klein at 8-bit |
| Tight | 16 to 24 GB | klein at 4-bit, with the low-memory flag |
| Small | 8 GB or CPU-only | a turbo-class model at 512 pixels |
| Remote | anything | the page runs locally and a stronger machine renders |

Remote is the real answer for weak machines, and it is the same work as the tailnet item below.

For opencode on a small machine, only the small and sweep models fit, and the smallest coding model already failed to make tool calls. The guide should say to use a cloud model there.

## 3. Studio UI audit

These findings come from reading the code and your run, not from screenshots. The proper audit goes through `/ui`: the list of what the studio does today, then a confusion audit on real screenshots, a direction memo for you to decide on, and then the build plan.

- There are no threads. Each image records which image it came from, but the page shows one flat strip of everything.
- There is no queue. The kit draws one image at a time, and a second request is turned away with an error.
- There are no variations and no comparison: no batch of tries, no view of the source beside the result, no zoom.
- Feedback is thin. One single-line box reworks the image. A second kind of follow-up, keeping the starting point and changing the prompt, exists in the engine but has no button.
- Sources are fragile. Reloading the page loses the ones you added, and earlier uploads cannot be picked again although they are still on disk.
- The prompt improver replaces your text with no undo, and it chooses its language model by guessing from the name.
- The page asks for the whole history every second, which will not hold up once there are threads.

### Commenting on an area of an image

Yes, this is possible, and it makes the studio's checking stronger too.

How it would work for you:

- Drag a box on any image: the latest result, an earlier image in the thread, or a source image.
- Type a comment for that box. An image can carry several boxes.
- The boxes and comments are saved with the thread, so they are still there after a reload.

How a box becomes a change, in the order they should be tried:

1. **Cut, change, put back.** The kit cuts out the boxed area with some margin, reworks only that piece, and blends it back. Everything outside the box is the original pixels, so it cannot drift.
2. **Describe the place.** The kit adds where the box is to the instruction and reworks the whole image. This is simpler and keeps the piece in context, but the rest can shift.
3. **Use the model's own mask.** The GPT image model accepts a mask for edits, so on that engine the box is passed directly.

Which of the first two gives better results on the local model has not been tried. That is a probe before it is a build.

Why checking gets stronger: with a box, `see diff` can measure the area outside it. "The rest stayed the same" becomes a measurement and stops being a model's opinion.

## 4. lm models and lm see inside the studio

The kit has to keep working alone, so this is an optional helper. It uses `lm` when `lm` is installed, plain Ollama when it is not, and the built-in template last.

For prompting, the improver gets a model picker, and a new critique step reads the result and drafts the next instruction.

For checking, `see diff` compares the source with the result after a rework and shows what changed in about a second, with no model involved. A model then reads both and answers two questions: did the requested change happen, and did the rest stay the same.

Two limits apply. The model reports evidence and never a pass or fail word, as this project's rules require. On a small machine the vision model and the image model have to load one after the other.

## 5. Tailnet and claude-see

claude-see already exists. It is a small service on your Mac, protected by a token, that lets the designer's Claude ask your Mac's vision model to look at a picture. It runs one job at a time with a short queue and refuses a job when memory is short.

The studio is reachable only from the machine it runs on. It listens on the local address and turns away requests that name any other host. Reading images from it needs no token.

The plan is to give the studio the same shape as claude-see: a token, one job plus a short queue, and a refusal when memory is short. Another machine can then render on yours. A studio running elsewhere can also call claude-see to check its results.

## 6. One toolkit: lm holds the studio and opencode

You added this while the review was being written. It asks for three things:

- The models behind opencode and the studio are managed through `lm`.
- Each has proper help and examples.
- The toolkit holds both coherently.

You wrote "managed via lm see". This plan reads that as the `lm` front door (`lm models`, `lm status`, `lm warm`), because `see` is the vision command. Please correct it if you meant the vision command.

Where things stand today:

- `lm opencode` is a proper `lm` command with its own help.
- The studio is not. It starts only from its own folder.
- The studio's two image models are listed inside the kit, where `lm models` and `lm status` cannot see them.
- `lm imagine` uses this repo's own engine, separately from the kit.

Two of your earlier instructions set the shape. The kit must still work alone on a machine with no `lm`, and nothing new goes on PATH. So `lm` wraps the kit, and the kit never depends on `lm`.

The plan has four parts:

1. A studio command under `lm` that starts the kit's app, with help and examples generated the same way as every other `lm` command.
2. One model list. `lm models` and `lm status` show the image models (downloaded or not, size, memory needed) and which models opencode is set up to use. Both are read from the kit and from the opencode settings, with no second copy to drift.
3. Downloading, removing and granting memory for image models go through the same `lm` paths as the language models, so the 150 GB disk budget counts them in one place.
4. The examples, man page and tldr pages gain studio and opencode rows, guarded by the existing check that the help matches the commands.

This comes after the engine seam, because the seam is what gives the kit a model list a program can read.

## Sources

Written on 2026-11-20 in session catch-imgen-7c. Paths are relative to `/Users/alcatraz627/Code/local-models` unless they start with `~`.

Your test run:

- Studio history, three rows, each with no parent image: `imagine-kit/data/history.jsonl`
- opencode session of 213 seconds: last row of `logs/opencode-history.jsonl`
- The empty details file: `imagine-kit/data/images/img-1795171754-435921834.metadata.json`
- Details files left behind after delete: two in `imagine-kit/data/images/` whose pictures are in `imagine-kit/data/trash/`
- Where the style sentence is added in every mode: `imagine-kit/kit.py` lines 304 to 307

Mac-only pieces of the kit, all in `imagine-kit/kit.py` except the installer:

- The mflux programs the kit calls: line 66
- Memory read through `sysctl`: line 110
- Disk use measured with `st_blocks`: line 132
- Image conversion and size through `sips`: lines 250 and 275
- Stopping a render with `os.killpg`: line 454
- The Apple Silicon check using `os.uname`: lines 850 and 851
- The installer's refusal on other machines: `imagine-kit/install.sh` line 29

Low memory: the 4-bit and low-memory choices are `imagine-kit/kit.py` lines 380 to 383.

Studio page and server:

- The parent image is recorded at `imagine-kit/kit.py` line 382; the flat strip is `imagine-kit/app.html` line 353
- One job at a time: `imagine-kit/kit.py` line 567
- The follow-up with no button ("refine"): `imagine-kit/kit.py` line 544
- The improver overwriting the text: `imagine-kit/app.html` line 412; its model guess: `imagine-kit/kit.py` line 320
- The once-a-second fetch: `imagine-kit/app.html` line 446
- The local-only address: `imagine-kit/kit.py` line 692; the host check on requests: line 650
- The kit's own model table: `imagine-kit/kit.py` lines 59 to 80

Your review: ten comment threads on this file, answered through `bfb-docs comments` on 2026-11-20.

Survey of existing image tools (written by a sub-agent, to be read before the UI audit): `.claude/output/20261120-studio-plan/studio-tools-survey.md`

Other tools:

- The `lm opencode` wrapper: `bin/lm` lines 703 to 746; its help entry is in `lib/verbs.toml`; the tool instructions are `share/opencode/lm-tools.md`
- claude-see: `~/Code/Claude/Affinity/claude-see/README.md` and `server.mjs` beside it, port 5118
- The help-matches-commands check: `probe/fixtures/verbs-drift.py`
