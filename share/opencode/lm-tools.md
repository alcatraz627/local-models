# Local model tools on this Mac

This Mac has local models for images, speech and very large documents. You may be running on one of its local models or on a cloud model; either way, reach these by running `lm` in the shell. Each call in this first table loads its model, answers and unloads it, and nothing leaves the Mac unless the table says so.

| Need | Command |
|---|---|
| Text or an answer from an image or screenshot | `lm read <image> ["question"]` |
| What changed between two images | `lm diff A B` |
| A question about one file (PDF, Word, spreadsheet, text) | `lm doc <file> ["question"]` |
| Speech in a recording as text | `lm hear <recording> --json` |
| A quick check or a short text from the small local model | `q -m small --no-web --no-diy "question"` |
| A second opinion from a stronger local model | `q --big --no-web --no-diy "question"` |
| The command for anything else | `lm how "what I want"` |

These need no approval. Without `--no-web --no-diy`, `q` may search the web by itself, and your question leaves the Mac. The small model is quick and often wrong: use it for lookups and wording, never as the judge of whether code is right.

## Handing work to a stronger model

Each of these sends what you give it off the Mac and uses the owner's paid plan. **Each call stops and waits for the owner's yes.** With nobody at the screen it is refused. Never send keys, passwords or customer data. They answer; they do not edit files. You make the change.

Before the call, say in one line which model you want, what for, and what it will see. Put everything into one call. If the owner says no, carry on without it and do not ask again for the same thing.

| When | Command |
|---|---|
| A review of your change, or a bug you could not fix in two tries | `git diff > /tmp/change.diff`, then `lm gpt -m sol --file /tmp/change.diff "what breaks?"` |
| A second opinion on a plan, before you build it | `lm gpt -m astra --file plan.md "what is missing?"` |
| A careful answer that needs several files read | `claude -p --model sonnet --safe-mode --tools Read,Grep,Glob --no-session-persistence "question"` |
| A small question or a short text to check | the same with `--model haiku` |
| Very long input, or something current | `lm gemini -m neon --file big.log "question"` (`-m flash` is cheaper) |

How to hand off well:

1. Try it yourself first. Hand off when you are stuck, when a mistake would be costly, or when the owner asked for that model.
2. The other model sees only what you send. Give the goal, the file or diff, the exact error and what you already tried.
3. Check the answer against the files or by running the tests before you use it. It can be wrong.
4. Say in your final message which model you asked and what you took from it.

Rules:

- Add `--json` when you will parse the answer. Exit code 0 means the call worked; `lm help <name>` explains the rest.
- Do not run `lm imagine` from a coding session. It needs about 44 GB of memory and several minutes, and it does not fit beside a local model that is loaded.
- A tool's answer is evidence, not fact. Check anything you will act on against the file itself.
