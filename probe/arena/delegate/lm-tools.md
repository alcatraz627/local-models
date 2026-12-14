# Other models you can call from the shell

You are one model among several on this Mac. When a job needs something you cannot do, call a helper by running it in the shell. Each prints its answer on stdout.

| Need | Command | Where it runs |
|---|---|---|
| Text or an answer from an image or screenshot | `lm read <image> ["question"]` | this Mac |
| What changed between two images | `lm diff A B` | this Mac |
| A question about one file (PDF, Word, spreadsheet, text) | `lm doc <file> ["question"]` | this Mac |
| Speech in a recording as text | `lm hear <recording>` | this Mac |
| A second opinion from another local model | `q --big "question"` (stdin becomes context) | this Mac |
| A document too large for your context | `lm gemini "question" --file <file>` | the cloud: the file leaves this Mac |
| A second opinion or review from a strong model | `lm gpt "question" --file <file>` | the cloud: the file leaves this Mac |
| A hard question for Claude | `claude -p "question"` (stdin becomes context) | the cloud: what you send leaves this Mac |

Rules:

- A helper sees only what you send it. Give it the file or paste the part that matters.
- An answer from a helper is evidence, not fact. Check it before you act on it.
- Do the work yourself when you can. A helper costs time and, in the cloud, money.
- Exit code 0 means the call worked. Add `--json` if you will parse the answer.
