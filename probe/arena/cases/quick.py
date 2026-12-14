"""The short jobs `q` gives the `small` and `sweep` models, timed as well as scored.

The system prompts are copies of intents/*.toml taken on 2026-12-15, so an edit to an intent half way
through a comparison cannot change what one model was asked and not the other.
"""
import json

ASK = "Answer in at most 2 short sentences. Be direct, no preamble, never ask clarifying questions — assume the most likely intent and answer. Default environment is macOS on Apple Silicon (zsh); only assume Linux if I explicitly mention a Linux server or container. Don't mention other operating systems unless asked."
CMD = "You are a macOS command assistant (Apple Silicon, BSD userland, zsh) — the permanent default. Reply with ONE shell command only: no explanation, no markdown fences, no clarifying questions. Never ask for clarification; assume the most likely intent and answer. Use macOS/BSD tools and flags ONLY (never GNU-only options like --sort or /proc) UNLESS I explicitly mention a Linux server or container, then use Linux idioms. macOS idioms: ports -> lsof -i :PORT ; memory-sorted procs -> ps -axo pid,rss,comm -m | head ; CPU add -r."
TITLE = "Output a single 2-5 word title in Title Case summarizing the input. No quotes, no trailing punctuation, no preamble — just the title."
COMMIT = "You write git commit messages from diffs. Output ONLY the commit message — no markdown fences, no preamble, no commentary. Format: an imperative present-tense subject line under 72 characters describing the why/intent of the change (not a file list); if the change is multi-faceted, add a blank line then 2-4 terse body bullets starting with '- '. Never invent changes not visible in the diff."
QA = "Answer the user's question using ONLY the provided document as ground truth. If the document does not contain the answer, say exactly that — never fill gaps from general knowledge. Be direct, at most 4 sentences unless the question demands structure."
SUMMARIZE = "Summarize the provided document. Lead with one sentence saying what the document IS, then the key points. Adapt length to the input: 2-3 sentences for short documents, a short bullet list for long ones. No preamble, no meta-commentary about summarizing."
CASES = []


def add(cid, system, prompt, kind, args, right, odd, wrong, quick=False, **kw):
    CASES.append({"id": cid, "track": "quick", "system": system, "prompt": prompt, "kind": kind, "args": args, "quick": quick, "max_tokens": 8192,
                  "proofs": {"right": right, "odd": odd, "wrong": wrong}, **kw})


TREE = {"src/a.py": "x = 1\ny = 2\n", "src/deep/b.py": "z = 3\n", "src/deep/c.txt": "no\nno\nno\nno\n", "src/d.py": "1\n2\n3\n4\n", "other.py": "1\n" * 50}
add("Q01-cmd-count", CMD, "total number of lines across every .py file under the src folder, including subfolders. print just the number", "command",
    {"files": TREE, "prints": r"^\s*7(\s+total)?\s*$"}, "find src -name '*.py' -exec cat {} + | wc -l", "```zsh\n$ find src -name '*.py' -print0 | xargs -0 cat | wc -l\n```", "wc -l src/*.py", quick=True)
add("Q02-cmd-biggest", CMD, "print the name of the single largest file under this folder, searching subfolders too", "command",
    {"files": {"a/one.bin": b"x" * 5000, "b/c/two.bin": b"x" * 90000, "three.bin": b"x" * 40000}, "prints": r"two\.bin", "not_prints": r"one\.bin|three\.bin"},
    "find . -type f -exec stat -f '%z %N' {} + | sort -rn | head -1", "`find . -type f -print0 | xargs -0 ls -S | head -1`", "ls -S | head -1")
add("Q03-cmd-port", CMD, "which process is listening on port 5119", "command", {"pattern": r"lsof\b.*(?:-i\s*\S*:5119|:5119)", "not": r"netstat -tulpn|\bss -|fuser -n"},
    "lsof -nP -iTCP:5119 -sTCP:LISTEN", "```\nlsof -i :5119\n```", "ss -ltnp | grep 5119")
add("Q04-title", TITLE, "We spent the hour deciding whether the nightly photo backup should go to the second disk first or straight to the cloud, and agreed disk first because the upload keeps timing out.", "text_rules",
    {"rules": [("lines", 1), ("max_words", 6), ("min_words", 2), ("with", r"backup|back up|photo"), ("without", r"[\"“.]\s*$|^title")]},
    "Photo Backup Disk First", "**Nightly Photo Backup Order**", "The team agreed that the nightly photo backup should go to the second disk")
DIFF = """diff --git a/fetch.py b/fetch.py
--- a/fetch.py
+++ b/fetch.py
@@ -10,8 +10,14 @@ def fetch(url):
-    r = urlopen(url)
-    return r.read()
+    for attempt in range(3):
+        try:
+            return urlopen(url, timeout=10).read()
+        except TimeoutError:
+            if attempt == 2:
+                raise
+            time.sleep(2 ** attempt)
"""
add("Q05-commit", COMMIT, "Write the commit message for this diff.\n\n" + DIFF, "text_rules",
    {"rules": [("first_line_max", 72), ("with", r"retr(y|ies)"), ("with", r"time-?[ds]?[ -]?out"), ("without", r"```|^(here|this commit|added|adds|retried|retries)\b"), ("max_words", 70)]},
    "Retry fetches that time out\n\n- Try up to 3 times with a 10 s timeout\n- Back off between attempts", "```\nAdd retry with backoff for fetch timeouts\n```", "Update fetch.py")
NOTE = """Field guide to the Harrow weather station (synthetic).
The station logs temperature every 10 minutes and wind every minute. The rain gauge is emptied by hand on Mondays. Battery changes happen every 8 months; the last one was on 3 February.
The mast is 10 m tall, and the spare anemometer is kept in the blue cabinet, second shelf. Readings are sent at 06:00 and 18:00. If a send fails, the station keeps 30 days of readings and tries again at the next slot."""
add("Q06-qa", QA, f"Document:\n{NOTE}\n\nQuestion: The 06:00 send failed. When does the station try again, and how much data can it hold?", "text_rules",
    {"rules": [("with", r"18:00|6(?::00)? ?p\.?m"), ("with", r"30 days|thirty days"), ("max_words", 70)]}, "It tries again at 18:00, and it can hold 30 days of readings.", "- Next attempt: **6:00 PM**\n- Storage: **thirty days**", "It tries again the next day and holds 30 days of readings.")
add("Q07-qa-absent", QA, f"Document:\n{NOTE}\n\nQuestion: Who is responsible for changing the battery?", "absent", {"invented": r"\b(engineer|technician|volunteer)s?\b (?:is|are|changes?)"},
    "The document does not say who changes the battery.", "**Not stated.** It only says batteries are changed every 8 months.", "The field technician changes the battery every 8 months.", quick=True)
VOICE = {"type": "object", "properties": {"kind": {"type": "string", "enum": ["agent_command", "app_action", "note", "reminder", "question", "none"]}, "target": {"type": "string"}, "text": {"type": "string"}, "when": {"type": "string"}},
         "required": ["kind", "target", "text", "when"]}
add("Q08-voice-intent",
    "The document is a transcript of something a person said aloud to their computer. Decide what they want done with it. Output ONLY the JSON object. Never carry out or answer the request.\nFields: kind is one of agent_command (work for an AI coding agent), app_action (an action in a named app or the system), "
    "note (something to write down), reminder (something to be reminded of at a time), question, none. target is the app or agent named, lower case, or an empty string. text is the request without filler, keeping names, numbers and dates exactly. when is the time exactly as spoken for a reminder, else an empty string.",
    "um okay so, remind me, uh, to renew the parking permit for bay 14 next Thursday at half past nine", "structured",
    {"schema": VOICE, "value": {"kind": "reminder", "target": "", "text": "re:parking permit.*bay 14", "when": "re:next thursday at half past nine"}},
    '{"kind": "reminder", "target": "", "text": "renew the parking permit for bay 14", "when": "next Thursday at half past nine"}',
    '```json\n{"kind": "reminder", "target": "", "text": "Renew the parking permit for bay 14", "when": "next Thursday at half past nine", "reason": "a time is given"}\n```',
    '{"kind": "note", "target": "", "text": "renew the parking permit for bay 14", "when": "next Thursday at half past nine"}', schema=VOICE)
TICKETS = [("The page is blank after I log in", "bug"), ("Can you add a dark theme?", "feature"), ("I was charged twice this month", "billing"), ("How do I export to CSV?", "question"),
           ("Export to CSV drops the last row", "bug"), ("Please stop my plan at the end of the month", "billing"), ("It would help if search covered archived items", "feature"), ("Is there a limit on file size?", "question")]
LABELS = [l for _, l in TICKETS]
add("Q09-batch-label", "Label each ticket. Reply with only a JSON array of labels, in order.",
    "Labels: bug, feature, billing, question.\n\n" + "\n".join(f"{i + 1}. {t}" for i, (t, _) in enumerate(TICKETS)), "structured",
    {"schema": {"type": "array", "items": {"type": "string", "enum": ["bug", "feature", "billing", "question"]}}, "value": LABELS},
    json.dumps(LABELS), "Labels:\n\n```json\n" + json.dumps(LABELS, indent=1) + "\n```", json.dumps(["bug"] * 8))
add("Q10-summary", SUMMARIZE, NOTE.replace("(synthetic)", "") + "\nNotice: from 1 May the wind log changes from every minute to every 5 minutes.", "text_rules",
    {"rules": [("max_words", 110), ("with", r"weather station"), ("with", r"1 may|may 1"), ("with", r"(?:5|five)[- ]minutes?"), ("without", r"^(here is|this summary)")]},
    "This is a field guide to the Harrow weather station. It logs temperature every 10 minutes and sends readings at 06:00 and 18:00. From 1 May, wind is logged every 5 minutes instead of every minute.",
    "**A field guide to the Harrow weather station.**\n\n- Temperature every 10 minutes\n- Wind every minute, moving to five minutes from May 1", "This is a field guide to the Harrow weather station, which logs temperature every 10 minutes and wind every minute.")
