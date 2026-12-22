---
reader: the owner, picking what to build next
---

# What dictation could understand next

Ranked by how often the owner already types the thing. Written 22 December 2026.

**How it was ranked.** 6,484 prompts typed into Claude Code over 90 days were counted on this Mac, by shape only.
Then ten test lines were spoken by a computer voice through `lm hear`, to see what comes out today.

**How each one would work.** Fixed rules in `spoken.py`, no model, so they take no time and never reword a sentence.
A rule fires only on a clear mark. The words as first heard are always kept, and the flag marks a wrong guess.

## In every app

| # | You say | It types | Why | Today |
|---|---|---|---|---|
| 1 | "new line", "new paragraph" | the break | 31% of prompts have several lines | built |
| 2 | "bullet, check the logs. Bullet, ..." | a `-` list | 11% have one | built |
| 3 | "one, ... two, ... three, ..." | a numbered list | 6% have one | built |
| 4 | "open bracket ... close bracket" | `( ... )` | 23% have an aside in brackets | built |
| 5 | "quote ... unquote" | `"..."` | 10% quote something | built |
| 6 | "idle arrow armed arrow listening" | `->` | 7% use one | built, for two or more in a row; the owner also talks about arrows in interfaces |
| 7 | "all caps not" | `NOT` | 8% stress a word this way | built |
| 8 | "scratch that" | takes back the last sentence | 4% correct themselves midway | built |
| 9 | a stray "uh", "um" or "ah" | nothing | in 2 of the first 12 dictations | built |

## In a Claude session

| # | You say | It types | Why | Today |
|---|---|---|---|---|
| 10 | "slash catchup" | `/catchup` | 26% of prompts start with a command | works |
| 11 | "PR number 471", "FD 75", "VER 230" | `PR #471`, `FD-75`, `VER-230` | 8% name a pull request or issue | built |
| 12 | "state dot M D" | `docs/STATE.md`, when this project has just one | 9% name a file | the name is right, the folder is missing |
| 13 | "tilde slash code slash ..." | `~/Code/...`, when it exists | 8% have a path | built |
| 14 | "this screenshot", "my last screenshot" | the words, then the path of the newest one | 5% point at a picture | built |
| 15 | "capture this window" | takes the picture, types its path | the same 5% | typed as words; needs the Screen Recording permission |
| 16 | "about this: ..." with text selected | the selection as a quote, then your words | common when answering a long reply | built |

## By app

The app in front is already known. In a browser the site would be needed too.

| Where | What changes |
|---|---|
| Ghostty with Claude | Everything above. A new line must not send the prompt: Claude Code takes ctrl+J for that. |
| Ghostty at a shell prompt | Lower case, no full stop, "dash dash" flags and paths. Never presses Return. Telling it from Claude needs the tab's title. |
| Slack and other chat | No full stop at the end. Built. |
| Email and documents | Paragraphs, straight sentences, no `->` or `/`. |
| Search and address bars | No capital, no full stop, and nothing that would press return. Built. |
| A web form | The page half already exists in bfb. |

## Getting names right

The voice test heard csync as "psync" and "telk sync". Names matter more than any mark, because a wrong one sends work to the wrong place.

| # | Idea | From |
|---|---|---|
| 17 | Correct a word in the panel once, and it joins the names `lm hear` always knows. Built on 22 December | Wispr Flow's dictionary, which learns your words by itself |
| 18 | Know the names of the live agents and projects by itself. Built on 22 December. File names could follow | Claude Code's own voice mode adds the project and branch names |

## Going further

| # | Idea | Note |
|---|---|---|
| 19 | "send it" as the very last words presses Return | Aqua Voice does this, and only at the very end. Off until you ask, since a mistake cannot be taken back. |
| 20 | "Tell csync ..." reaches that agent without changing tab | 4% of prompts mention messaging another agent. Best as a draft you confirm. |
| 21 | Words appearing while you talk. Built | Each sentence is read once it ends, the open one again and again, and the whole clip once more at the end. |
| 22 | Your own endings: words go to a script | VoiceInk "Custom Commands". One more place in the panel, such as a note. |

## Looked at and left out

| Not this | Because |
|---|---|
| A model that rewrites your tone or tidies sentences | Claude reads rough speech well, and a rewrite can change what you meant |
| camelCase and snake_case by voice | 1.4% of prompts have such a name, and the project's own names (18) cover them |
| Reading the whole screen for context | A lot of access for a gain that names and the selection already give |
| Fixing "to csync, sorry, to bfb" by rule | Claude understands it, and a wrong cut loses words. "Scratch that" is the safe form. |
| A wake word | The key is quicker, and the microphone stays off |

## Suggested order

1. **Marks:** 1 to 9, 11 and 13. Built on 22 December.
2. **Names:** 17 and 18. Built on 22 December.
3. **Files and pictures:** 12 and 15. 14 and 16 are built.
4. **By app:** the shell prompt. Chat and search are built.
5. **When the rest is trusted:** 19, 20 and 22.

## Sources

Read on 22 December 2026. These are the makers' own pages, so they say what a tool does, not how well.

- Wispr Flow: [lists, line breaks and taking words back](https://docs.wisprflow.ai/articles/5373093536-how-do-i-use-smart-formatting-and-backtrack), [for developers](https://wisprflow.ai/developers). It leaves text unformatted in coding-agent terminals, which is where this app is used most.
- Aqua Voice: [realtime mode and "send it"](https://aquavoice.com/realtime)
- Superwhisper: [custom modes, copied and selected text](https://superwhisper.com/docs/modes/custom.md)
- VoiceInk: [triggers by app, site or word](https://tryvoiceink.com/docs/mode-triggers), [custom commands](https://tryvoiceink.com/docs/custom-commands)
- Claude Code: [voice dictation](https://code.claude.com/docs/en/voice-dictation.md), [new lines in a prompt](https://code.claude.com/docs/en/interactive-mode.md). Its own voice mode sends the audio to Anthropic; this one keeps it on the Mac.
- Talon: [community commands](https://github.com/talonhub/community), for spoken formatting
- [Whisper-Streaming](https://github.com/ufal/whisper_streaming): committing words once passes agree
