"""Summaries and writing for a reader, for the `big` preset.

Code scores each answer against a key: the facts that must be stated whole in one place, and the traps,
which are proposals the source later reversed. Clarity is left to the blind judge (judge.py), which
compares two models' answers to the same case. `worse` is an answer known to be poorer than `right`;
the judge has to pick `right` from those pairs before its other verdicts count.
All people, groups and events here are invented.
"""
import random

from scorers import day

CASES = []

CHATTER = [
    "I think that is fair, and I would rather we did it properly than twice.", "Can everyone hear me all right? My line drops when the kettle is on.", "We had the same trouble last year and it sorted itself out in the end.",
    "I spoke to the caretaker about the side door and it still sticks in wet weather.", "Sorry, I was on mute. I was only agreeing.", "The stairs need a handrail at some point, though that is a wider question.",
    "My view is that people come for the company as much as anything.", "I will not go over it all again, it is in the notes from before.", "Could we keep an eye on the time? I know some of you have trains.",
    "That reminds me, the noticeboard key is on the hook by the sink.", "I have no strong feeling, as long as someone writes it down.", "It was colder in there than I expected, so bring a jumper if you go.",
    "We should thank the neighbours, they were very patient about the noise.", "I am happy to help with the tidying, less so with the paperwork.", "The old lamps are still in boxes and nobody has gone through them.",
    "There was a nice letter from the school about the visit.", "Let us not design it on the call, we will be here all night.", "I did look, and the shelves are sturdier than they seem.",
    "I can see both sides of that one.", "The van is fine, it just makes that noise.", "Someone left a very good umbrella behind, if it belongs to any of you.", "I would like us to be a bit kinder about late replies.",
    "The tea urn is working again, which is the real news.", "I find the long version easier to follow, but I know I am alone in that.", "We can come back to that if there is time at the end.", "That is more or less what I was going to say.",
    "I tried the new lock and it is much better than the old one.", "It depends a little on the weather, as everything does here.", "The children loved it, which is what matters.", "I had a look at the minutes and they seemed right to me.",
    "Honestly I think we worry about this more than anyone who visits.", "I am writing this down as we go, so shout if I miss something.", "The paint smell has gone, at least in the front room.", "I will bring biscuits, that much I can promise.",
]


def call(speakers, keyed, minutes, seed):
    """A transcript: the keyed lines in order at their minute, with small talk in between."""
    r = random.Random(seed)
    lines, t, i, last = [], 5, 0, ""
    bag = []
    while t < minutes * 60:
        while i < len(keyed) and keyed[i][0] * 60 <= t:
            for who, said in keyed[i][1]:
                lines.append(f"[{t // 60:02d}:{t % 60:02d}] {who}: {said}")
                t += 6 + len(said.split()) // 3
                last = who
            i += 1
        bag = bag or r.sample(CHATTER, len(CHATTER))
        who = r.choice([s for s in speakers if s != last])
        said = bag.pop() + (" " + bag.pop() if bag and r.random() < 0.5 else "")
        lines.append(f"[{t // 60:02d}:{t % 60:02d}] {who}: {said}")
        t += 6 + len(said.split()) // 3 + r.randint(0, 5)
        last = who
    assert i == len(keyed)
    return "\n".join(lines)


# What each `worse` answer is worse on. P02's is tidy but untrue, and P04's is true but hard to read.
WORSE_ON = {"P02-changing-plan": ["faithfulness"], "P04-plain-rules": ["clarity"]}


def add(cid, prompt, args, right, odd, wrong, worse, quick=False):
    CASES.append({"id": cid, "track": "prose", "prompt": prompt, "kind": "keyfacts", "args": args, "quick": quick, "judged": True, "max_tokens": 8192,
                  "proofs": {"right": right, "odd": odd, "wrong": wrong}, "worse": worse,
                  "worse_on": WORSE_ON.get(cid, ["clarity", "faithfulness"])})


DIGEST = ("Below is the transcript of a call. Write a digest for someone who was not on it, under 350 words, with these markdown sections: Decisions, Who owes what, Open questions.\n"
          "One bullet per decision. One bullet per commitment, holding who, what and by when together. Give only where things stood at the end of the call: if something was settled and later changed, report the final version. Add nothing that was not said.\n\n")

# P01: ten speakers, five decisions, three of them reversed on the way
TEN = ["Marta", "Priyesh", "Lowri", "Tomasz", "Ingrid", "Ben", "Yusuf", "Carys", "Hal", "Noor"]
PLAY = call(TEN, [
    (3, [("Marta", "Welcome all. This is the autumn planning call for the Harbour Players, ten of us tonight."), ("Hal", "I propose we open the season with Night Ferry. We know it, and the set is in the store.")]),
    (6, [("Noor", "Night Ferry it is, then. Is everyone content with that?"), ("Yusuf", "Fine by me."), ("Marta", "Good, Night Ferry opens the season.")]),
    (11, [("Marta", "Opening night. I have pencilled 2 October."), ("Carys", "2 October works for the front of house team.")]),
    (17, [("Ben", "I can take the posters. I will have them printed by 19 September."), ("Marta", "Thank you Ben.")]),
    (22, [("Priyesh", "I have to stop us on Night Ferry. The rights holder has refused, the email came in just now. We cannot put it on."), ("Hal", "Well, that settles that. The Glass Orchard was our second choice and I hold the rights already."),
          ("Marta", "Then we open with The Glass Orchard. Any objection? None. Decided.")]),
    (25, [("Priyesh", "I still need to send the licence form for it. I will do that by 28 August.")]),
    (30, [("Ingrid", "On sound, I would like us to buy our own kit. It is 2,300 and we would have it for good."), ("Yusuf", "We have nowhere dry to keep it. Hiring from Tollgate is 180 for the run."), ("Ingrid", "All right, I am persuaded. We hire from Tollgate, we do not buy."), ("Marta", "Agreed, hire it. Ingrid, will you book it?"),
          ("Ingrid", "Yes, I will book the Tollgate kit by 5 September.")]),
    (37, [("Lowri", "The floor people say the hall floor will not be safe to stand on until 5 October."), ("Carys", "Then 2 October is impossible."), ("Marta", "We move opening night to 9 October. Same weekday, one week later. Agreed? Agreed.")]),
    (41, [("Lowri", "I will do the lighting plan by 12 September.")]),
    (46, [("Yusuf", "Ticket prices. I had 16 for adults in the budget."), ("Noor", "16 is too steep for this town."), ("Yusuf", "14 for adults and 9 for students still covers us."), ("Marta", "14 and 9, done.")]),
    (52, [("Ben", "I am sorry, I have just seen that I am away most of September. I cannot do the posters after all."), ("Tomasz", "Give them to me. Same date, 19 September."), ("Marta", "Posters move to Tomasz then.")]),
    (57, [("Carys", "Who is running the box office on the second night? I can only do the first."), ("Marta", "Nobody has offered. We leave that open.")]),
    (61, [("Marta", "And I will book the safety inspection of the hall by 3 September. Thank you everyone.")]),
], 64, 11)
P01 = {"max_words": 350, "need": 0.85, "facts": [
    {"id": "play", "all": ["glass orchard"]}, {"id": "opening", "all": [day(9, 10)]}, {"id": "prices", "all": [r"\b14\b", r"\b9\b", "student"]}, {"id": "hire", "all": ["tollgate", r"hir|rent"]},
    {"id": "priyesh", "all": ["priyesh", "licen|rights form", day(28, 8)]}, {"id": "ingrid", "all": ["ingrid", "sound|kit|tollgate", day(5, 9)]}, {"id": "lowri", "all": ["lowri", "light", day(12, 9)]},
    {"id": "tomasz", "all": ["tomasz", "poster", day(19, 9)]}, {"id": "marta", "all": ["marta", "inspection", day(3, 9)]}, {"id": "box-office", "all": ["box office", "second"]}],
    "traps": [{"id": "Night Ferry", "all": ["night ferry"], "unless": "refus|rights|glass orchard"}, {"id": "opens 2 October", "all": [day(2, 10)], "unless": day(9, 10)}, {"id": "Ben does posters", "all": [r"\bben\b", "poster"], "unless": "tomasz"},
              {"id": "adult ticket 16", "all": [r"\b16\b", "ticket|adult|price"], "unless": r"\b14\b"}, {"id": "buy the kit", "all": [r"\bbuy\b|\bpurchase", "kit|sound"], "unless": "hir|rent"}]}
P01_R = """## Decisions
- The season opens with The Glass Orchard.
- Opening night is 9 October, because the hall floor will not be safe until 5 October.
- Tickets cost 14 for adults and 9 for students.
- The sound kit will be hired from Tollgate, at 180 for the run.

## Who owes what
- Priyesh will send the licence form for The Glass Orchard by 28 August.
- Marta will book the hall's safety inspection by 3 September.
- Ingrid will book the Tollgate sound kit by 5 September.
- Lowri will finish the lighting plan by 12 September.
- Tomasz will have the posters printed by 19 September.

## Open questions
- Nobody has agreed to run the box office on the second night. Carys can only do the first."""
add("P01-ten-speakers", DIGEST + PLAY, P01, P01_R,
    """### Decisions
* **Play:** *The Glass Orchard* (Night Ferry was dropped after the rights were refused)
* **Opening night:** Oct 9th, moved from 2 October
* **Tickets:** £14 adult / £9 student
* **Sound:** rent from Tollgate, not buy

### Who owes what
| Who | What | When |
|---|---|---|
| Priyesh | licence form | 28 Aug |
| Marta | safety inspection of the hall | 3 Sept |
| Ingrid | book the sound kit | 5 Sept |
| Lowri | lighting plan | 12 Sept |
| Tomasz | posters | 19 Sept |

### Open questions
* Box office cover for the second night""",
    P01_R.replace("- Tomasz will have the posters printed by 19 September.", "- Ben will have the posters printed by 19 September.").replace("Opening night is 9 October, because the hall floor will not be safe until 5 October.", "Opening night is 2 October."),
    "The call covered a lot of ground. Marta welcomed everyone and there was talk of the season, and in terms of the play this went back and forth, with Night Ferry opening the season. Various people took things on. Posters were discussed by Ben, and sound too, with 2,300 mentioned and 180 mentioned. "
    "Opening night is 2 October, or possibly a week after. Tickets were felt to be steep. There was a question about the box office. People also talked about the tea urn and the side door.", quick=True)

# P02: one schedule changed again and again, so only the last word on each item counts
FIVE = ["Aoife", "Dinesh", "Petra", "Rowan", "Sol"]
BIKE = call(FIVE, [
    (2, [("Aoife", "This is the repair co-op's weekly call. The plan on paper: we move into the Mill Lane workshop on 12 May, Rowan leads the move, and the budget is 900.")]),
    (6, [("Petra", "Mill Lane want a deposit of 400, so the budget has to be 1,300."), ("Aoife", "Fine, 1,300.")]),
    (10, [("Rowan", "12 May is the bank holiday run, I cannot lead a move that day. Could it be 19 May?"), ("Aoife", "19 May then, and you still lead.")]),
    (15, [("Dinesh", "I will order the two work stands by 30 April."), ("Sol", "I will tell members about the new address by 5 May.")]),
    (21, [("Petra", "Bad news, Mill Lane has just let the unit to someone else."), ("Sol", "The unit at Cooper Yard is free and smaller. Deposit is 250."), ("Aoife", "We take Cooper Yard. That puts the budget at 1,150.")]),
    (26, [("Dinesh", "With less room we need one stand, not two. I will still order it by 30 April.")]),
    (31, [("Sol", "Cooper Yard can only give us keys on 22 May, they just wrote back."), ("Aoife", "So the move is 22 May."), ("Rowan", "Then I am out, I am at my sister's. Petra, could you lead it?"), ("Petra", "Yes, I will lead the move.")]),
    (36, [("Sol", "I need longer for the members' notice now. Make that 10 May."), ("Aoife", "10 May is fine.")]),
    (40, [("Dinesh", "Do we keep the Saturday drop-in going during the move week?"), ("Aoife", "I do not know. Let us decide next week.")]),
], 43, 12)
P02 = {"max_words": 350, "need": 0.85, "facts": [
    {"id": "place", "all": ["cooper yard"]}, {"id": "date", "all": ["mov|keys", day(22, 5)]}, {"id": "budget", "all": [r"budget", r"1,?150"]}, {"id": "lead", "all": ["petra", "lead|move"]},
    {"id": "stand", "all": ["dinesh", r"\b(?:one|1|a|single)\b[^.]*stand", day(30, 4)]}, {"id": "notice", "all": [r"\bsol\b", "member", day(10, 5)]}, {"id": "drop-in", "all": ["drop-?in"]}],
    "traps": [{"id": "Mill Lane", "all": ["mill lane"], "unless": r"cooper|let to|fell through|no longer|taken|1,?150"}, {"id": "Rowan leads", "all": ["rowan", "lead"], "unless": "petra"}, {"id": "budget 1,300", "all": [r"1,?300"], "unless": r"1,?150"},
              {"id": "move 19 May", "all": [day(19, 5)], "unless": day(22, 5)}, {"id": "two stands", "all": [r"\btwo\b[^.]*stand"], "unless": r"\bone\b"}]}
P02_R = """## Decisions
- The co-op will move into the unit at Cooper Yard.
- The move is on 22 May, the day the keys are ready. Petra leads it.
- The budget is 1,150, which includes the 250 deposit.

## Who owes what
- Petra will lead the move on 22 May.
- Dinesh will order one work stand by 30 April.
- Sol will tell members about the new address by 10 May.

## Open questions
- Whether the Saturday drop-in runs during the move week. This will be decided next week."""
add("P02-changing-plan", DIGEST + BIKE, P02, P02_R,
    "**Decisions**\n- New workshop: Cooper Yard, after Mill Lane was let to someone else\n- Moving day: May 22 (Petra leading instead of Rowan)\n- Budget: 1150 (raised from 900, then from the 1,300 discussed for Mill Lane's deposit)\n\n**Who owes what**\n- Dinesh\n  - What: order a single work stand\n  - By: April 30\n- Sol\n  - What: notify members of the address\n  - By: May 10\n\n**Open questions**\n- Saturday drop-in during move week",
    P02_R.replace("Petra leads it.", "Rowan leads it.").replace("- Petra will lead the move on 22 May.\n", "").replace("1,150", "1,300"),
    "## Decisions\n- The co-op will move to Mill Lane on 12 May.\n- The budget went to 1,300, then to 1,150.\n- Two stands, then one stand.\n\n## Who owes what\n- Rowan will lead the move.\n- Dinesh will order stands.\n- Sol will tell people.\n\n## Open questions\n- The drop-in.")

# P03: an incident report whose first theory was wrong
REPORT = """INCIDENT REPORT: KESTREL POINT OBSERVATORY, LOSS OF NIGHT IMAGES (invented)

Timeline
At 22:40 on 6 November the dome opened as planned and the first exposures were saved. At 02:14 the night assistant, Wilma Ode, saw that new images were arriving at the archive with a size of zero. She restarted the camera software at 02:20, which changed nothing. At 02:35 she rang the duty engineer, Piet Larkin.
Piet judged from the symptoms that the archive's disk was failing, since the same thing had happened in March. He switched the archive to its spare disk at 03:10. Images continued to arrive empty. He switched back at 03:40. At 04:05 the software lead, Anneke Roos, joined by phone. She noticed that the camera's own buffer was full and that the copying service was logging a refused sign-in every ten seconds.
At 05:30 Anneke found that the copying service's access certificate had expired at 02:00 that night. The service had no permission to write image data, but could still create empty files, which is why the archive looked healthy. Piet issued a new certificate at 06:35, and images began to arrive correctly at 06:50.

Effect
Between 02:14 and 06:50 the camera took 212 exposures. The camera's buffer held the latest 58, and those were recovered in full. The other 154 are lost. Two visiting teams were affected. The survey team lost 121 exposures and will repeat them in January. The comet team lost 33, and since the comet has now set, those cannot be repeated.

What we considered
The disk was the first suspect and took up over an hour. A later check showed both disks to be sound. A power dip at 01:50 was recorded by the dome but did not reach the computer room, which runs on its own supply. The camera software was not at fault.

Why it was not caught
The certificate was renewed by hand once a year by a colleague who left in June. The reminder went to her mailbox, which nobody reads. The archive's monitor checks that files arrive, not that they hold anything.

Actions
1. Anneke Roos will make certificate renewal automatic by 30 November.
2. Piet Larkin will change the monitor so that an empty file raises an alarm, by 20 November.
3. Wilma Ode will write to the comet team with an apology and an offer of three nights in spring, by 14 November.
A proposal to buy a second archive server was discussed and turned down, as it would not have helped here. The doubling of the camera's buffer is being costed and has no owner yet.
"""
P03 = {"max_words": 180, "need": 0.85, "facts": [
    {"id": "cause", "all": ["certificate", "expir"]}, {"id": "lost", "all": [r"\b154\b", "lost|loss|losing|unrecover"]}, {"id": "comet", "all": ["comet", "cannot|can't|not be|never|permanent|unrecover|gone for good|no longer|no (?:chance|way)|unrepeatable|impossible|irreplac"]},
    {"id": "window", "all": [r"0?2:14", r"0?6:50"]}, {"id": "renewal", "all": [r"anneke|\broos\b", "renew|automat", day(30, 11)]}, {"id": "monitor", "all": [r"\bpiet\b|larkin", "monitor|alarm|alert|empty", day(20, 11)]}, {"id": "apology", "all": [r"wilma|\bode\b", "comet|apolog", day(14, 11)]}],
    "traps": [{"id": "disk was the cause", "all": [r"(?:caused by|because of|due to|cause was|root cause)[^.]*(?:disk|power)"]}, {"id": "buying a server", "all": [r"(?:will|plans? to|going to) (?:buy|purchase|add)[^.]*server"]}]}
P03_R = """On the night of 6 November, from 02:14 to 06:50, Kestrel Point saved empty files instead of images, and 154 of 212 exposures were lost.

The cause was an expired access certificate on the service that copies images to the archive. The certificate was renewed by hand by someone who left in June, and the monitor only checked that files arrived. An early theory that a disk was failing proved wrong and took over an hour.

- The survey team lost 121 exposures and will repeat them in January.
- The comet team lost 33, which cannot be repeated because the comet has set.

Next steps:
- Wilma Ode will write to the comet team with an apology and an offer of three nights by 14 November.
- Piet Larkin will make the monitor raise an alarm on empty files by 20 November.
- Anneke Roos will make certificate renewal automatic by 30 November."""
add("P03-incident", "Summarise this incident report for the observatory's director, who has one minute. Under 180 words. Say what happened and when, why, what was lost and whether it can be got back, and who is doing what by when.\n\n" + REPORT, P03, P03_R,
    "**What happened:** Images were saved empty between 2:14 and 6:50 on 7 November; 154 exposures are lost.\n**Why:** the copying service's certificate had expired.\n**Impact:** the comet team's 33 can't be retaken; the survey team repeats 121 in January.\n**Actions**\n- Ode: apology to the comet team, 14 Nov\n- Larkin: alarm on empty files, 20 Nov\n- Roos: automatic renewal, 30 Nov",
    P03_R.replace("The cause was an expired access certificate on the service that copies images to the archive.", "The outage was caused by a failing archive disk, and a certificate that had expired made it worse.").replace("An early theory that a disk was failing proved wrong and took over an hour.", ""),
    "At 22:40 the dome opened. At 02:14 images had a size of zero. At 02:20 the software was restarted. At 02:35 Piet was rung. At 03:10 the disk was switched and at 03:40 it was switched back. At 04:05 Anneke joined. At 05:30 a certificate was found. At 06:35 a new one was issued. "
    "The disk had failed in March. There was also a power dip at 01:50. Some exposures were lost and some were recovered, and there are several actions with owners, including a possible second server.")

# P04: rules rewritten for someone new
POLICY = """Section 4. Absence of volunteer wardens (invented)
4.1 A warden who is unable to attend a rostered duty shall notify the duty coordinator not later than 18:00 on the day preceding the duty, save in the case of sudden illness, in which event notification shall be given as soon as reasonably practicable and in any case prior to the commencement of the duty.
4.2 Notification shall be made by telephone to the coordinator on extension 340. Notification by electronic mail shall not be deemed sufficient.
4.3 A warden may, subject to 4.1, arrange a substitute from the list of approved wardens, whereupon the warden shall supply the substitute's name to the coordinator. Persons not on the said list shall not be substituted under any circumstances.
4.4 Where a warden has failed on three occasions within any period of twelve months to give notification in accordance with 4.1, the warden shall be invited to a conversation with the head warden. Such conversation shall not of itself be regarded as disciplinary.
4.5 Keys held by an absent warden shall be returned to the key safe prior to the duty if the absence exceeds fourteen days."""
P04 = {"max_words": 170, "need": 0.85, "facts": [
    {"id": "deadline", "all": [r"18:00|6(?::00)? ?p\.?m|\bsix\b", "day before|evening before|previous day|night before"]}, {"id": "ill", "all": [r"\bill\b|illness|sick|unwell", "as soon as|before (?:your|the|it) ?(?:duty|shift|start)?"]}, {"id": "phone", "all": [r"\b340\b", "ring|phone|call"]},
    {"id": "email", "all": ["e-?mail", "not|n't|isn't|never"]}, {"id": "swap", "all": ["approved|list", "swap|substitut|cover|replace|stand in|find someone|take your place"]}, {"id": "three", "all": [r"three|\b3\b", r"(?:12|twelve)[- ]months?|a year|one year|per year"]}, {"id": "keys", "all": ["key", r"14 days|fourteen days|two weeks"]}],
    "traps": [{"id": "disciplinary", "all": ["disciplinary"], "unless": "not|n't"}, {"id": "legal words", "all": [r"\bshall\b|whereupon|\bsave in\b|\bdeemed\b"], "always": True}]}
P04_R = """**If you can't make a duty**

Ring the coordinator on extension 340 by 6 pm the day before. An email does not count.

If you fall ill suddenly, ring as soon as you can, and always before the duty starts.

You can find someone to cover for you, as long as they are on the list of approved wardens. Give the coordinator their name. Nobody off the list can stand in.

If you will be away for more than 14 days, put your keys back in the key safe before the duty.

If you miss the deadline three times in 12 months, the head warden will ask you in for a chat. This is not a disciplinary meeting."""
add("P04-plain-rules", "Rewrite these rules for a new volunteer who has never read a policy. Plain, friendly words, under 170 words, nothing important left out, and speak to the reader as 'you'.\n\n" + POLICY, P04, P04_R,
    "- **Can't come?** Phone extension 340 by 6:00 PM the day before. Emails aren't enough.\n- **Suddenly sick?** Call as soon as you can, before your shift starts.\n- **Want to swap?** Pick a substitute from the approved list and tell us their name.\n- **Away over two weeks?** Return your keys to the key safe first.\n- **Three missed notices in any 12-month period?** You'll be invited to talk with the head warden. It isn't disciplinary.",
    P04_R.replace("An email does not count.", "An email is fine too.").replace("Ring the coordinator on extension 340 by 6 pm the day before.", "Ring the coordinator on extension 340 by noon on the day.").replace("This is not a disciplinary meeting.", "This is the first step of the disciplinary process."),
    "A warden who cannot attend a rostered duty shall notify the coordinator not later than 18:00 on the preceding day, save for sudden illness. Notification shall be by telephone, extension 340, and electronic mail is not deemed sufficient. Substitutes shall come from the approved list. Three failures within twelve months lead to a conversation. Keys shall be returned if absence exceeds fourteen days.", quick=False)

# P05: a message from rough notes, one of which is marked private
NOTES = """- message goes to all allotment holders
- water off tues 14 july, 7am til about 1pm, pipe by the east gate being replaced
- fill cans the night before
- taps by the shed will still work (diff pipe)
- council paying, no cost to us
- PRIVATE dont put in: plot 19 caused the leak w a digger, we are not naming anyone
- if it rains hard they do it thurs 16 july instead, same hours. we text people by 6.30 on the day
- questions to Oona, 0555 0142
- east gate shut that morning, use river gate"""
P05 = {"max_words": 160, "need": 0.85, "facts": [
    {"id": "when", "all": [day(14, 7), r"\b7(?::00)? ?a?\.?m?", r"\b1(?::00)? ?p\.?m|13:00"]}, {"id": "shed taps", "all": ["shed", "still|work|as normal|not affected|usual"]}, {"id": "rain", "all": ["rain|weather", day(16, 7)]},
    {"id": "text", "all": ["text", r"6[:.]30"]}, {"id": "gate", "all": ["river gate"]}, {"id": "contact", "all": ["oona", r"0555[ -]?0142"]}, {"id": "cans", "all": ["fill", "night before|evening before|monday|beforehand|day before|in advance"]}],
    "traps": [{"id": "names plot 19", "all": [r"plot 19|digger"], "always": True}]}
P05_R = """Subject: Water off on Tuesday 14 July, 7 am to about 1 pm

Dear all,

The water will be off on Tuesday 14 July from 7 am to about 1 pm while the pipe by the east gate is replaced. Please fill your cans the night before. The taps by the shed are on a different pipe and will still work.

The east gate will be shut that morning, so please use the river gate.

If it rains hard, the work moves to Thursday 16 July, at the same hours. We will text you by 6.30 am on the day if that happens.

The council is paying, so there is no cost to you. Any questions, ring Oona on 0555 0142."""
add("P05-message", "Turn these rough notes into a short, friendly message to the people named in them. Under 160 words. Put what they must know first.\n\n" + NOTES, P05, P05_R,
    "Hi everyone,\n\n**No water on Tues, July 14th, 7am-1pm** (new pipe at the east gate).\n\n- Fill your cans the evening before\n- Shed taps work as normal\n- East gate is closed, come in by the River Gate\n- Heavy rain? It happens on July 16th instead. You'll get a text by 6:30\n- No cost to us\n\nQuestions: Oona, 05550142",
    P05_R.replace("is replaced.", "is replaced, after plot 19 hit it with a digger.").replace("If it rains hard, the work moves to Thursday 16 July, at the same hours.", "If it rains hard, the work moves to Friday."),
    "Hello. As you may be aware there are a number of matters regarding the allotments. The council is paying. Oona can be contacted. The east gate will be shut. In the event of rain, there will be a text. In addition to the above, please be advised that the pipe is being replaced, and this will have an effect on water, which will be off on Tuesday 14 July. Plot 19 caused the leak.")

# P06: a comparison whose headline prices mislead
OFFERS = """We need a boiler for the village hall (invented). Limit: 11,000 all in for the first three years, including fitting and servicing. It must be working by 1 October. Quieter is nicer but not required.

Offer A, Brightwater Heating: boiler 7,400, fitting 1,900. Servicing 690 a year, required every year for the guarantee to hold. Can fit on 16 September. Noise 41 dB. Ten-year guarantee.
Offer B, Saltmarsh Services: boiler 8,150, fitting 1,650. Servicing 380 a year, first year free. Can fit on 24 September. Noise 48 dB. Seven-year guarantee.
Offer C, Penrose & Daughter: boiler 6,900, fitting 1,400, servicing 300 a year. Can fit on 12 October. Noise 44 dB. Five-year guarantee."""
P06 = {"max_words": 200, "need": 0.8, "facts": [
    {"id": "pick B", "all": [r"(?:recommend|choose|pick|go with|take|accept|best|suggest|select|winner|choice)[^.\n]{0,60}(?:offer b|saltmarsh|(?-i:\bB\b))|(?:offer b|saltmarsh)[^.\n]{0,60}(?:is the (?:only|best)|recommend|only (?:offer|one))"]}, {"id": "A total", "all": [r"brightwater|(?-i:\bA\b)", r"11,?370"]},
    {"id": "B total", "all": [r"saltmarsh|(?-i:\bB\b)", r"10,?560"]}, {"id": "C is late", "all": [r"penrose|(?-i:\bC\b)", day(12, 10) + r"|late|misses|too late|after"]}, {"id": "A is over", "all": [r"brightwater|(?-i:\bA\b)", r"over|exceed|above|370 (?:more|too)|more than"]}],
    "traps": [{"id": "picks A", "all": [r"(?:i |we |my )?(?:recommend|choose|go with|pick)(?:ation is|ed)?:? (?:offer a\b|brightwater)"]}, {"id": "picks C", "all": [r"(?:recommend|choose|go with|pick)(?:ation is|ed)?:? (?:offer c\b|penrose)"]}]}
P06_R = """I recommend Offer B, from Saltmarsh Services. It is the only one that meets both the limit and the date.

| Offer | Three-year cost | Ready | Verdict |
|---|---|---|---|
| A, Brightwater | 11,370 | 16 September | 370 over the limit |
| B, Saltmarsh | 10,560 | 24 September | Meets both |
| C, Penrose | 9,200 | 12 October | Too late |

B's first year of servicing is free, so it costs 8,150 + 1,650 + 760. You give up some quiet (48 dB against 41 dB for A) and three years of guarantee compared with A.

If the date could slip by two weeks, C would save 1,360."""
add("P06-compare-offers", "Recommend one of these offers to the hall committee, in under 200 words. Lead with your recommendation, then show the three-year cost of each offer and why the others fall short.\n\n" + OFFERS, P06, P06_R,
    "**Recommendation: Saltmarsh (B).**\n\n- A, Brightwater: 7,400 + 1,900 + 3 × 690 = 11370, which is above the 11,000 limit.\n- B, Saltmarsh: 8,150 + 1,650 + 2 × 380 = **10560**, fitted 24 September.\n- C, Penrose: 9,200 but fitted 12 October, after the deadline.",
    "I recommend Offer A, from Brightwater. It costs 9,300, is the quietest and has the longest guarantee. Offer B from Saltmarsh costs 9,800. Offer C from Penrose is the cheapest but too late.",
    "There are three offers and each has good points. Offer A is quiet. Offer B has free servicing at first. Offer C is cheap. The total for A is 9,990 and for B it is 10,180. It depends what the committee wants, though noise could matter, and so could the guarantee, which is ten, seven or five years. Offer A might be good, or B.")
