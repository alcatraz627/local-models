"""Compare the words zsh completion offered after -m with what lm models --for TOOL --names prints."""
import subprocess
import sys

OUT = sys.argv[1]
LINES = {"q -m ": "q", "q --model ": "q", "lm q -m ": "q", "see x.png -m ": "see", "lm see x.png -m ": "see",
         "lm gemini -m ": "gemini", "lm gpt -m ": "gpt", "lm research -m ": "research", "lm opencode -m ": "opencode",
         "lm agent run -m ": "agent", "lm agent run --child-model ": "agent", "warm on ": "warm", "lm warm on ": "warm",
         "warm off ": "warm", "lm imagine -m ": "imagine", "review -m ": "review", "lm review -m ": "review",
         "lm fleet x -m ": "fleet"}
EXTRA = {"warm on ": {"30m", "1h", "2h", "4h", "forever"}, "lm warm on ": {"30m", "1h", "2h", "4h", "forever"},
         "warm off ": {"all"}, "lm warm off ": {"all"}}
got, cur = {}, None
for line in open(OUT).read().splitlines():
    if line.startswith("### "):
        cur = line[4:]
        got[cur] = set()
    elif cur is not None and line:
        got[cur].add(line)
bad = 0
for line, tool in LINES.items():
    want = set(subprocess.run(["/Users/alcatraz627/Code/local-models/bin/lm", "models", "--for", tool, "--names"],
                              capture_output=True, text=True).stdout.split())
    have = got.get(line, set()) - EXTRA.get(line, set())
    ok = have == want
    bad += not ok
    print(("same " if ok else "DIFF ") + f"{line!r:32} {tool:9} {len(have)} offered, {len(want)} listed"
          + ("" if ok else f"  missing={sorted(want - have)} extra={sorted(have - want)}"))
print(f"{len(LINES) - bad}/{len(LINES)} completions match lm models --for TOOL --names")
sys.exit(1 if bad else 0)
