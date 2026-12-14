# Voice clips: 20 recordings for scoring `lm hear`

Read the same five lines into four microphones, about ten minutes in all. Every speech score so far
comes from synthetic voices and one real call, so this is what shows how well it hears you, and which
microphone hears you best.

## The five lines

Read them as you would normally talk. A slip is fine; say the line again as a new clip.

1. Remind me to check the Cloud Run deploy tomorrow at half past four.
2. Open the local models repo, run verify dot sh, and tell me what failed.
3. Note to self: Ollama unloads the small model after thirty minutes, so keep it warm before the demo.
4. What changed in csync since Friday, and did the watch build go out?
5. Search for a Qwen three point six build under twenty gigabytes, then ask Claude to review it.

## The four microphones

| Microphone | What to do, once per line |
|---|---|
| Mac | `lm hear live`, read the line, press Enter. |
| Bose | Connect them, choose them in System Settings, Sound, Input. Then the same as the Mac. |
| Watch | The csync watch app: tap to talk and read the line. It already sends the clip to `lm hear`. |
| Phone | Record all five in the phone's own recorder, one file each, and share them to the Mac with csync. Then run `lm hear FILE --source phone` on each. |

The csync phone app has no record button of its own, which is why the phone goes through its recorder.

## Afterwards

Nothing to send. Each clip keeps its audio in `outputs/hear/` and a row in `lm hear history`. The
microphone is in brackets at the end of the row. Watch clips are the rows whose file starts with `csync-hear`.
Ask for the scoring when the clips are in.
