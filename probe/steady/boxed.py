"""Starts a session in lm guard, as `lm opencode` does, with the eval's answers out of the model's sight.

    boxed.py HIDE[:HIDE...] SHOW[:SHOW...] MODEL command...

HIDE folders cannot be read from inside, apart from the SHOW folders within them. Nothing under ~/Code
or this repo can be written: a job changes its own copy, which lives in the temporary folder.
"""
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
import guard  # noqa: E402


def folders(paths):
    return " ".join(f"(subpath {guard.quote(os.path.realpath(p))})" for p in paths)


def rules(hide, show=()):
    """The sandbox lines that keep a job inside its own copy. They go last, since a later line wins."""
    lines = [f"(deny file-write* {folders([Path.home() / 'Code', ROOT])})", f"(deny file-read* file-write* {folders(hide)})"]
    return "\n".join(lines + ([f"(allow file-read* {folders(show)})"] if show else [])) + "\n"


def main(hide, show, model, *cmd):
    usual = guard.profile
    split = lambda paths: [p for p in paths.split(":") if p]
    extra = '(deny file-read* file-write* (regex #"/\\.claude/projects/.*\\.jsonl$"))\n' + rules(split(hide), split(show))
    guard.profile = lambda *a: usual(*a) + extra
    return guard.run("opencode", model, False, list(cmd))


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
