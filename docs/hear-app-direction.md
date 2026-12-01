---
reader: the owner, and the agent that runs the planning session
---

# A Granola-like app on top of lm hear: direction

The owner wants `lm hear` to become a local app that sits through a meeting and writes it up, the way Granola does, with nothing leaving the Mac. This is the general direction agreed on 2026-12-01. **Next step: a fable planning session** that turns it into a plan with acceptance checks for each step. Nothing here is built yet.

## What already exists

`lm hear` covers most of the pipeline. See `docs/11-speech-lane.md`, "The end state".

| Part | State |
|---|---|
| Live transcription | `lm hear live`, Qwen3-ASR 0.6B, with a live cutter |
| Speaker grouping | On recordings, VibeVoice-ASR plus a voice check that joins labels for one person |
| Times, raw backup, history, re-run | Yes |
| A digest that cites times | `lm hear call` |
| A live screen and a list of past runs | `lm hear live --notes`, `lm hear browse` |

## What is missing, in build order

1. **Hear both sides.** Today only the microphone is recorded. A small Swift helper records system audio through ScreenCaptureKit beside the mic, on separate tracks. Separate tracks also say which lines are the owner's.
2. **Start by itself.** The helper notices a meeting app or a calendar event and offers to record. It never records without a click, because the other people have not agreed to it.
3. **Notes like Granola.** The owner types rough lines during the call. Afterwards a local model writes structured notes from a template (decisions, actions, open questions), filled in from the transcript. Every bullet cites a time, and a check confirms the quoted words are in the transcript there. A bullet that fails is marked, not shown as fact.
4. **Library and asking.** Each meeting is a folder and a database row, with full-text search and questions across meetings through `lm rag`. It joins `lm timeline`, history and show like every `lm` tool.
5. **The app.** First a local web app served by Python, as the image kit is, with the Swift helper for capture and permissions. A native SwiftUI app later, only if the web one proves itself.

```
 mic ──► "me" track        system audio ──► "them" track   (Swift helper)
              └────────────┬────────────┘
                           ▼
        lm hear: live words, then speakers and a cited digest
                           ▼
        notes: the owner's lines + transcript ──► cited notes, checked
                           ▼
        library: SQLite + full-text search + lm rag
```

## To settle in the planning session

- How well it hears the owner's voice. Twenty recorded clips are already an open item in `docs/STATE.md`.
- Memory: live transcription is about 2 GB; the write-up model loads only after the call, under a memory grant.
- Whether the parked speech trials (Nemotron 3.5 Transcribe, Granite Speech 5.0, Voxtral Transcribe 2, Nemotron 3 Diarization) should replace the live or speaker model first.
- Templates the owner actually wants, and where notes go afterwards (a file, Slack, a calendar note).
- Steps 1 and 2 carry the new risk (Swift, macOS permissions, system audio). Steps 3 and 4 mostly reuse what exists.
