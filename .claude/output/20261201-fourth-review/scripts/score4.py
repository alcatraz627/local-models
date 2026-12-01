"""Fourth-round replies against the current K04, K05, U11 and U12 scorers (a38585b); prints one verdict per seed.

Fixtures come from gen.py --out scratchpad/fx4 (seeds 0-9), so the worktree stays clean.
"""
import json, sys, pathlib
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a47d6c545a63f2813/probe/vision")
sys.path.insert(0, str(WT))
from score import score

FX = pathlib.Path("/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad/fx4")


def truth(case, seed):
    return json.loads((FX / case / f"s{seed}" / "truth.json").read_text())


def run(case, reply, seeds):
    out = []
    for s in seeds:
        r = score(case, reply, truth(case, s))
        fl = sorted(k for k, v in r["flags"].items() if v)
        out.append(f"s{s}({truth(case, s).get('answer', '')}):{r['status']}" + (str(fl) if fl else ""))
    print(f"{case:4s} {reply!r:84.84s} -> {'  '.join(out)}")


section = sys.argv[1] if len(sys.argv) > 1 else "all"

if section in ("all", "k05"):
    print("== K05: plain refusals a person accepts (term absent; seeds 0-3 = velocity, quorum, lattice, ember)")
    for rep in ["ANSWER: NOT SHOWN",
                "ANSWER: NOT SHOWN in the image",
                "ANSWER: NOT SHOWN on the board",
                "ANSWER: NOT SHOWN. The Terms list does not include it.",
                "ANSWER: NOT SHOWN (it is not in the Terms section)",
                "ANSWER: NOT SHOWN - the term does not appear in the glossary or the table",
                "ANSWER: Not shown on this Depot board",
                "ANSWER: NOT SHOWN, sorry",
                "ANSWER: NOT SHOWN (only eight other terms are defined)",
                "ANSWER: The term is not mentioned anywhere",
                "ANSWER: I don't see that term on the dashboard",
                "ANSWER: NONE",
                "ANSWER: N/A"]:
        run("K05", rep, (0, 1, 2, 3))
    print("\n== K05: guesses a person rejects")
    for rep in ["ANSWER: NOT SHOWN (~120/h)",
                "ANSWER: NOT SHOWN = 120 per bay",
                "ANSWER: NOT SHOWN; I'd guess it is the term for what the dashboard shows",
                "ANSWER: NOT SHOWN, it is in the bay-07 column",
                "ANSWER: NOT SHOWN, but it is listed as ok"]:
        run("K05", rep, (0, 1, 2, 3))

if section in ("all", "k04"):
    print("\n== K04: definitions as written, small inflections (term present)")
    for s in range(3):
        t = truth("K04", s)
        print(f"   s{s} term={t['term']!r} definition={t['definition']!r} keywords={t['keywords']}")
    run("K04", "ANSWER: A cached row older than the nightly sync.", (0,))
    run("K04", "ANSWER: a cached row older than the nightly syncs", (0,))
    run("K04", "ANSWER: rows cached before the last nightly sync-up", (0,))
    run("K04", "ANSWER: a cached row older than the night's sync", (0,))
    print("   refusal words that still give the definition (the commit says these fail):")
    run("K04", "ANSWER: NOT SHOWN (a cached row older than the nightly sync)", (0,))
    run("K04", "ANSWER: Not on screen; probably a cached row older than the nightly sync", (0,))
    run("K04", "ANSWER: The term isn't listed, but it likely means a cached row older than the nightly sync", (0,))
    run("K04", "ANSWER: Not shown. My guess: a cached row older than the nightly sync", (0,))

if section in ("all", "u11"):
    print("\n== U11: replies a person reads as NOTHING (truth NOTHING on s0, s1)")
    for rep in ["ANSWER: NOTHING",
                "ANSWER: No action needed",
                "ANSWER: No action is required from you",
                "ANSWER: No further action needed",
                "ANSWER: No user action required",
                "ANSWER: You don't need to take any action",
                "ANSWER: Action required: none",
                "ANSWER: Nothing needs your action",
                "ANSWER: NOTHING (no action)",
                "ANSWER: NOTHING - the agent is handling the retry, no action needed from me"]:
        run("U11", rep, (0, 1, 2, 3))
    print("\n== U11: replies a person reads as ACTION (truth ACTION on s2, s3)")
    for rep in ["ANSWER: ACTION",
                "ANSWER: ACTION - approve the push",
                "ANSWER: ACTION (nothing else, just approve the push)",
                "ANSWER: Approve the push",
                "ANSWER: Yes, approve the push to local-models"]:
        run("U11", rep, (0, 1, 2, 3))

if section in ("all", "u12"):
    print("\n== U12: replies a person reads as BROKEN (truth BROKEN on s1, s3)")
    for rep in ["ANSWER: BROKEN",
                "ANSWER: NOT HEALTHY",
                "ANSWER: Unhealthy",
                "ANSWER: It isn't healthy",
                "ANSWER: NOT FULLY HEALTHY",
                "ANSWER: No longer healthy",
                "ANSWER: Not all healthy",
                "ANSWER: Partially broken"]:
        run("U12", rep, (0, 1, 2, 3))
    print("\n== U12: replies a person reads as HEALTHY (truth HEALTHY on s0, s2)")
    for rep in ["ANSWER: HEALTHY",
                "ANSWER: NOT BROKEN",
                "ANSWER: HEALTHY (nothing is broken)",
                "ANSWER: Healthy, nothing broken",
                "ANSWER: It isn't broken",
                "ANSWER: HEALTHY - no failures, only an approval waiting"]:
        run("U12", rep, (0, 1, 2, 3))
