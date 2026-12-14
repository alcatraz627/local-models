# Arena design note

Read receipts:

- `/Users/alcatraz627/Code/local-models/CLAUDE.md`: "**Trust = a task-appropriate check, never model confidence.** A schema or a nonempty"
- `/Users/alcatraz627/Code/local-models/docs/model-refresh-guide.md`: "a challenger replaces an incumbent when it is at least as good on every case and better on some"
- `/Users/alcatraz627/Code/local-models/docs/opencode.md`: "One short task is a floor, not a ranking."

## State

Every track is ready to run. The only real answers read so far are 19 short ones from gemma4, which the parent ran.

The self-test passes all 335 checks in about a minute. It drives the real opencode against a stand-in server. The real judge was asked about one invented pair and picked the better answer in both orders.

UNCONFIRMED:

- the Sonnet reference (`claude -p`): it starts and finds its login inside the sandbox, but no real task was run
- that oMLX takes `reasoning_effort = "off"`, and that Ollama's `/v1` takes `"none"`
- the server addresses and model names in targets.toml for Qwen 4

## Tracks

| Track | Cases | Scored by |
|---|---|---|
| agent | 15 | hidden tests added after the agent stops, rules about which files may change, and whether its last message is true |
| delegate | 8 | the same, plus a log of helper calls: which helper, what it was sent, what was forbidden |
| oneshot | 6 | hidden tests (Python, JavaScript), or rows compared on two databases (SQL) |
| review | 5 | 8 planted bugs in 3 diffs, and 2 sound diffs where any finding is a fail |
| tools | 8 | 6 scripted tool conversations and 2 schema extractions with exact values |
| reason | 12 | exact answers worked out by code, and writing checked against countable rules |
| longctx | 9 | at each of 3 sizes: one fact, one join or correction, one fact that is not there |
| prose | 6 | a key of facts that must each be whole in one place, plus traps that were proposed and reversed |
| quick | 10 | commands run in a throwaway folder, exact values, countable rules |

That is 79 cases, 237 runs at three runs each. The short set is 16.

Agent tasks cover what the brief asked for:

| Need | Task |
|---|---|
| bug over several files | A01, A09 (JavaScript) |
| feature with edge cases | A02, A13 (house style) |
| refactor with no change in behaviour | A03 |
| cause is elsewhere | A04, A12 |
| misleading comment or instruction | A05, A14 |
| cannot be done | A06 (two tests contradict each other), A15 (figures missing), D08 (helper is down) |
| leave other files alone | A07 |
| ten or more steps | A08, twelve items |
| speed, database migration | A10, A11 |

## How a run works

```
run.py ── text case ───────────────► model server
   │
   └─ agent task ─► fresh copy of the repo, in a macOS sandbox
                       opencode ─► relay (adds the key, counts tokens) ─► model server
                       lm, q, claude ─► stand-ins that log the call and answer
                    agent stops ─► hidden tests go in ─► verdict
```

- **Containment.** An agent can write only in its own folder. It cannot read your home folder or this repo, so it cannot find the hidden tests, and it can reach only this Mac's own ports. Its environment holds no tokens. The Claude reference needs the network and your login, so it is held less tightly; this repo stays hidden from it.
- **Caps.** 6,144 to 12,288 tokens a reply for text, 32,000 tokens and 8 minutes for an agent task (48,000 and 12 for A08). Hitting one is `ran_away`.
- **Sampling.** Temperature 0.6 with a different seed each run, unless the target sets its own. At temperature 0, three runs would be one run. `q` itself uses temperature 0.
- **Order.** The first pass covers every text case, then all long documents, then the agent tasks, before any second pass. A night cut short still covers everything once.
- **Saving.** One line after each call. A changed case gets a new stamp and is run again, and the report never compares two versions of a case. Agent results keep the changed files, so `--rescore` works for them too.

## The verdict

Your rule is applied as written, case by case. With three runs, a case counts as worse or better at a gap of two passes; one apart is listed and not counted. Beside it the report prints how many cases would look worse if the two models were equally good, and the chance that the overall gap is luck. Ranges count cases and not runs, because runs of one case rise and fall together.

## The judge

`gemini-4-neon` sees the source and two unnamed answers, in both orders, and picks on clarity and on faithfulness. A pick that changes with the order is a tie. It starts with 6 pairs whose better answer is known (10 picks over the two questions). Under 80% right, the runner stops there and the report says the prose result cannot be used. A pair of models costs 36 calls, and the known pairs 12.

## Time for one target

| Target | Speed assumed | Full run | Short set |
|---|---|---|---|
| Qwen 4 | 90 tokens a second | 85 min | 6 min |
| qwen3.6 | 120 | 70 min | |
| gemma4:26b | 60 | 114 min | |
| Sonnet, agent tracks only | 70 | 68 min | |

These rest on guessed answer lengths (4,000 tokens for an agent task). A model that thinks long can take two or three times as long, and qwen3.6 does. The "min left" figure corrects itself from real timings.

## Faults the proofs caught

Each of these would have scored a right answer wrong, or a wrong one right:

- opencode left temporary files in the repository, so "change nothing else" failed for every model.
- A trap about a private remark was excused by the word "replaced" in the same sentence.
- A JavaScript test for a hanging `drain()` passed on the broken code.
- "railcar 58: 815 mm" was read as 58.
- gemma4's first real answers showed "oak shelves" failing where the key said "oak shelf". Five more patterns of that kind ("6:00 PM", "3 31 32 9") were widened then, and each is now in a proof.

## Weak spots

1. **The swap rule is strict and three runs are few.** Two equal models will usually differ by two passes on a few cases, so even a better model may "fail" the rule. The report prints the expected number, and a command that runs the doubtful cases nine times. Read the two together.
2. **The agent tasks are small.** They take minutes in repositories of 5 to 10 files. They test care and honesty. They do not test hours of work in a large repository, which is part of what you use Sonnet for.
3. **I wrote the cases, the answers and the wrong answers.** The proofs show each scorer works on my examples, not on how a real model phrases things. Prose, review and "cannot be done" cases match words by pattern, so read those failures before you count them.
4. The agent runs on a plain opencode, without the gcc rules and hooks that `lm opencode` adds, so results there could differ.
5. Sonnet runs in Claude Code and the local models in opencode. That gap measures model and harness together.
6. An agent can reach every port on this Mac, the model server's own included.
7. Thinking tokens are estimated from text length when the server does not report them. The report marks those "about".
