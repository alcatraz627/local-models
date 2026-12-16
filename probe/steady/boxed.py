"""Starts a session in lm guard, as `lm opencode` does, with the eval's answers out of the model's sight.

    boxed.py HIDE[:HIDE...] SHOW[:SHOW...] MODEL command...

HIDE folders cannot be read from inside, apart from the SHOW folders within them.
"""
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))
import guard  # noqa: E402


def main(hide, show, model, *cmd):
    rules = guard.profile
    q = lambda paths: " ".join(f"(subpath {guard.quote(os.path.realpath(p))})" for p in paths.split(":") if p)
    extra = f"(deny file-read* file-write* {q(hide)} (regex #\"/\\.claude/projects/.*\\.jsonl$\"))\n" + (f"(allow file-read* {q(show)})\n" if show else "")
    guard.profile = lambda *a: rules(*a) + extra
    return guard.run("opencode", model, False, list(cmd))


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
