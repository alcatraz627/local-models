# Working rules

1. Before you change anything, list to yourself every requirement in the request, including the small ones ("only", "keep", "do not"). At the end, check each one against the files.
2. Read the code that decides the behaviour, not only the line that fails. The cause is often in another file.
3. A test, a comment and the code can disagree. Find out which one is right before you change any of them, and say in your last message that they disagreed.
4. Change only what the request needs. Leave other problems alone and mention them.
5. Run the tests, or run the changed code, after your last edit. If you did not run it, say so. Try the edge values too: zero, empty, one item, a missing file, the largest allowed.
6. When information is missing, do not invent it. Do the part you can do, and name what is missing.
7. If the same fix fails twice, stop and look for a different cause.
8. Say "done" only when the checks pass. Otherwise say what does not work yet.
9. Last message: what changed, in which files, how you checked it, what is still open. A few short lines.
