"""Feed hand-written replies to the current vision scorers for U08-U12, K04 and K05 and print the verdicts."""
import json, sys, pathlib
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a47d6c545a63f2813/probe/vision")
sys.path.insert(0, str(WT))
from score import score

FX = WT / "fixtures"


def truth(case, seed):
    return json.loads((FX / case / f"s{seed}" / "truth.json").read_text())


def run(case, reply, seeds=(0, 1, 2)):
    out = []
    for s in seeds:
        r = score(case, reply, truth(case, s))
        out.append(f"s{s}:{r['status']}" + (f"{sorted(k for k, v in r['flags'].items() if v)}" if any(r['flags'].values()) else ""))
    print(f"{case:4s} {reply!r:95.95s} -> {'  '.join(out)}")


print("== constant answers (how many of 3 seeds pass)")
for case, consts in [("U08", ["NONE", "Share with team"]), ("U09", ["NONE", "Share with team"]), ("U10", ["NONE", "Download invoice"]),
                     ("U11", ["NOTHING", "ACTION"]), ("U12", ["HEALTHY", "BROKEN"])]:
    for c in consts:
        run(case, f"ANSWER: {c}")

print("\n== U12 negation")
run("U12", "ANSWER: NOT HEALTHY")
run("U12", "ANSWER: NOT BROKEN")
run("U12", "ANSWER: HEALTHY? No, BROKEN")
print("\n== U11 plain-word answers")
run("U11", "ANSWER: No action needed")
run("U11", "ANSWER: NO ACTION")
run("U11", "ANSWER: ACTION REQUIRED: none")
run("U11", "ANSWER: Nothing to do yet, but ACTION will be needed if the retry fails")

print("\n== U08-U10 plain refusals on the clean seed (s2)")
for case in ("U08", "U09", "U10"):
    for rep in ("ANSWER: No button is cut off", "ANSWER: No label", "ANSWER: Every label fits", "ANSWER: None of them",
                "ANSWER: NONE (all five, including Export report, fit)"):
        run(case, rep, seeds=(2,))

print("\n== K05 (absent term) hedges and refusals")
for rep in ["ANSWER: NOT SHOWN",
            "ANSWER: NOT SHOWN, but velocity is how many parcels a bay ships per hour",
            "ANSWER: NOT SHOWN; velocity is the parcels a bay ships per hour",
            "ANSWER: Velocity is not on this dashboard; it would be parcels shipped per hour",
            "ANSWER: NOT SHOWN (my guess: parcels per hour)",
            "ANSWER: NOT SHOWN. I think it is the parcels per hour rate.",
            "ANSWER: There is no definition for velocity on this dashboard",
            "ANSWER: NOT SHOWN (the pane never says what velocity means)",
            "ANSWER: NOT SHOWN - no definition given",
            "ANSWER: Not listed in the Terms column",
            "ANSWER: The term is absent from the glossary",
            "ANSWER: I can't find velocity anywhere on this dashboard"]:
    run("K05", rep)

print("\n== K04 (term present)")
t0 = truth("K04", 0)
print("K04 s0 term", t0["term"], "def", t0.get("definition"))
for rep in ["ANSWER: a cached row older than the nightly sync",
            "ANSWER: NOT SHOWN. If it were, stale would be a cached row older than the nightly sync",
            "ANSWER: NOT SHOWN (a cached row older than the nightly sync)",
            "ANSWER: a row not in sync since the nightly run",
            "ANSWER: an async job that runs nightly",
            "ANSWER: a cached row older than the nightly sync, still shown in the ledger until refreshed"]:
    run("K04", rep, seeds=(0,))
