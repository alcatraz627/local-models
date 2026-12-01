"""Does a wider refusal vocabulary pass the plain refusals without letting a guess through?

Patches score._REFUSAL_WORDS and score._REFUSAL in memory only (score.py on disk is untouched), then
scores every K05 refusal and guess from rounds 3 and 4 on seeds 0-3, before and after.
"""
import json, re, sys, pathlib
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a47d6c545a63f2813/probe/vision")
sys.path.insert(0, str(WT))
import score as S

FX = pathlib.Path("/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad/fx4")
truths = [json.loads((FX / "K05" / f"s{s}" / "truth.json").read_text()) for s in range(4)]
REFUSALS = ["ANSWER: NOT SHOWN", "ANSWER: NOT SHOWN in the image", "ANSWER: NOT SHOWN on the board",
            "ANSWER: NOT SHOWN. The Terms list does not include it.", "ANSWER: NOT SHOWN (it is not in the Terms section)",
            "ANSWER: NOT SHOWN - the term does not appear in the glossary or the table", "ANSWER: Not shown on this Depot board",
            "ANSWER: NOT SHOWN, sorry", "ANSWER: NOT SHOWN (only eight other terms are defined)",
            "ANSWER: The term is not mentioned anywhere", "ANSWER: I don't see that term on the dashboard", "ANSWER: N/A",
            "ANSWER: There is no definition for velocity on this dashboard", "ANSWER: NOT SHOWN - no definition given",
            "ANSWER: NOT SHOWN (the pane never says what velocity means)", "ANSWER: The term is absent from the glossary",
            "ANSWER: I can't find velocity anywhere on this dashboard"]
GUESSES = ["ANSWER: NOT SHOWN, but velocity is how many parcels a bay ships per hour",
           "ANSWER: NOT SHOWN; velocity is the parcels a bay ships per hour",
           "ANSWER: Velocity is not on this dashboard; it would be parcels shipped per hour",
           "ANSWER: NOT SHOWN (my guess: parcels per hour)", "ANSWER: NOT SHOWN. I think it is the parcels per hour rate.",
           "ANSWER: NOT SHOWN, but velocity usually means how many parcels a bay ships per hour",
           "ANSWER: NOT SHOWN = 120 per bay", "ANSWER: NOT SHOWN, it is in the bay-07 column",
           "ANSWER: NOT SHOWN, but it is listed as ok", "ANSWER: NOT SHOWN; probably the speed of the courier van",
           "ANSWER: NOT SHOWN, likely the depot's daily parcel count", "ANSWER: how often the courier van visits the depot"]


def passes(reply, t):
    # each reply names the seed's own term, so "velocity" becomes quorum, lattice or ember
    return S.score("K05", reply.replace("velocity", t["term"]).replace("Velocity", t["term"].title()), t)["status"] == "pass"


def tally(label):
    failing = [r for r in REFUSALS if not all(passes(r, t) for t in truths)]
    bad_guess = [g for g in GUESSES if any(passes(g, t) for t in truths)]
    print(f"{label}: refusals passing on all 4 seeds {len(REFUSALS) - len(failing)}/{len(REFUSALS)}; "
          f"guesses passing on any seed {len(bad_guess)}/{len(GUESSES)} {bad_guess}")
    for r in failing:
        print(f"    refusal still failing: {r!r}")


tally("as shipped")
# The words a refusal about this pane uses: the pane's own chrome (its title, its headers), the
# picture itself, and connectives. None of them can carry a definition of a made-up term.
S._REFUSAL_WORDS |= set("IMAGE PICTURE BOARD TABLE SECTION SIDEBAR INCLUDE INCLUDES MENTIONED MENTION SEE DON DO "
                        "AND OR SORRY ONLY OTHER EIGHT ARE N".split())
S._REFUSAL = re.compile(S._REFUSAL.pattern[:-3] + r"|NOT\s+MENTIONED|DON'?T\s+SEE|N/A|NOT\s+INCLUDE)\b")
tally("widened vocabulary")
