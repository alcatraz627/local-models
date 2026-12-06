# Local model tools on this Mac

This Mac has local models for images, speech and very large documents. You may be running on one of its local models or on a cloud model; either way, reach these by running `lm` in the shell. Each call loads its model, answers and unloads it, and nothing leaves the Mac unless the table says so.

| Need | Command |
|---|---|
| Text or an answer from an image or screenshot | `lm read <image> ["question"]` |
| What changed between two images | `lm diff A B` |
| A question about one file (PDF, Word, spreadsheet, text) | `lm doc <file> ["question"]` |
| Speech in a recording as text | `lm hear <recording> --json` |
| A second opinion from a stronger local model | `q --big "question"` |
| A document too large for your context, or web research | `lm gemini "question" --file <file>` (this sends the file off the Mac; ask the user first) |
| The command for anything else | `lm how "what I want"` |

Rules:

- Add `--json` when you will parse the answer. Exit code 0 means the call worked; `lm help <name>` explains the rest.
- Do not run `lm imagine` from a coding session. It needs about 44 GB of memory and several minutes, and it does not fit beside a local model that is loaded.
- A tool's answer is evidence, not fact. Check anything you will act on against the file itself.
