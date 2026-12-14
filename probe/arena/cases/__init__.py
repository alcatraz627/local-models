"""The case set. A text case is a dict in one of these modules; an agent task is a folder."""
from . import longctx, oneshot, prose, quick, reason, review, tools

# Which presets each track speaks for. The first preset is the one it counts towards in the verdict.
TRACKS = {
    "oneshot": ["code"], "review": ["code"], "tools": ["code", "big", "small", "sweep"], "quick": ["small", "sweep"], "reason": ["big"],
    "prose": ["big"], "longctx": ["big"], "agent": ["code"], "delegate": ["code"],
}
TEXT = [c for m in (quick, tools, oneshot, review, reason, prose, longctx) for c in m.CASES]
