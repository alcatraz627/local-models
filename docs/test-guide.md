---
reader: an agent or person adding or changing an lm tool
---

# Testing an lm tool

Each tool has one test file, `probe/fixtures/<tool>-contract.py`. It runs the real command against throwaway folders and stand-ins, and `scripts/verify.sh` runs it. A change adds its checks to that file; only a new tool gets a new one.

## The template

```python
#!/usr/bin/env python3
"""Checks that lm TOOL <does its job> and <never does the harm it could>.

Nothing real is touched: <each stand-in, named>.
"""
import json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))          # bool: a None here breaks the count at the end
    if not ok:
        print(f"FAIL {name}  {detail}")


with tempfile.TemporaryDirectory() as d:
    tmp = Path(d).resolve()
    env = dict(os.environ, LM_TOOL_HOME=str(tmp))     # every store it writes, declared in config.sh

    def run(*args):
        return subprocess.run([sys.executable, str(ROOT / "lib" / "tool.py"), *args], env=env,
                              capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)

    p = run("nope", "--json")
    check("a refusal under --json is JSON", p.returncode == 2 and p.stdout.startswith('{"ok": false'), p.stdout + p.stderr)

print(f"{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)
```

Write the check first and watch it fail on the code as it is. A check that has never failed may be checking nothing.

## What to cover

Each row is a defect that shipped in December 2026 with its suite green.

| Ask | What got through |
|---|---|
| What happens to the other one? Make two of the thing, act on one, look at both. | `lm download stop A` deleted the part files of B, which was paused. The test only ever had one download. |
| Does it answer while it is busy? | The speech server looked gone during a long recording, so a second one was started. The stand-in always finished at once. |
| Is "could not read it" told apart from "there is none"? Make the far side fail. | `lm browse` showed "no local build" when the site was down. |
| Does the check test what its name says? | A check named "a model whose sizes cannot be read" used a model whose sizes could be read. |
| Does the question reach a person? | The hook gate's prompts in `lm opencode` were answered by opencode itself for ten days. Every test ran with no screen. |
| Does the plain command work, with no flags? | `lm opencode` failed for two days. Every test passed `-m`. |
| When a name or default changes, who else holds the old one? | The same failure: another config still named a deleted model. |
| Is each refusal the right shape? Try every verb with a bad word and `--json`. | Some refusals printed plain text to a program expecting JSON. |
| Does the code branch on the wording of an error? | `modelinfo` searched a message for "no model or user". Carry a field on the error instead. |

## Before calling it done

1. `python3 probe/fixtures/<tool>-contract.py`
2. Run the command itself once, with no flags, on the real thing.
3. A command that starts an open model goes through `lib/guard.py run`, and `lm guard log` shows its run. See `guard.md`.
4. `bash scripts/verify.sh`
