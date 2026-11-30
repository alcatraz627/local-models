"""Paths, the case catalog and seed rules shared by every script in this folder."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
CATALOG = ROOT / "cases.json"
SEE = REPO / "bin" / "see"
FIXTURES = ROOT / "fixtures"

# Cases built from a fixed repo image, or with no randomness worth a second look.
# They get one seed (0); everything else gets seeds 0, 1, 2.
FIXED_SEED_CASES = {"G04", "D01", "D04", "D05", "D06", "O04", "T06"}
DEFAULT_SEEDS = (0, 1, 2)
# The hand cases decide whether a vision read may score hands in the image eval, so three images
# are far too few: twelve seeds cover every digit count from 3 to 7 at least twice, and seeds 6-11
# draw the hard shapes (a stub finger, fingers held together, uneven lengths).
WIDE_SEED_CASES = {"HF1", "HF1n", "HF2"}
WIDE_SEEDS = tuple(range(12))
# The status-menu cases have two answers each over four panels, so each answer appears twice and a
# model that always gives one answer scores half, not two thirds.
FOUR_SEED_CASES = {"U11", "U12"}


def load_cases(path=None):
    return json.loads(Path(path or CATALOG).read_text())


def case_map(path=None):
    return {c["id"]: c for c in load_cases(path)}


def seeds_for(case_id, wanted=None):
    """The seeds to build or run for a case: the ones asked for, or the case's own default when none were."""
    if case_id in FIXED_SEED_CASES:
        return (0,)
    if wanted is None:
        if case_id in FOUR_SEED_CASES:
            return (0, 1, 2, 3)
        return WIDE_SEEDS if case_id in WIDE_SEED_CASES else DEFAULT_SEEDS
    return tuple(wanted)


def parse_seeds(text):
    """`--seeds 0,1,2` as a tuple, or None when the flag was not given, so each case keeps its default."""
    return tuple(int(s) for s in text.split(",")) if text else None


def case_dir(case_id, seed, root=None):
    return Path(root or FIXTURES) / case_id / f"s{seed}"


def load_truth(case_id, seed, root=None):
    return json.loads((case_dir(case_id, seed, root) / "truth.json").read_text())


def result_dir():
    path = ROOT / "results"
    path.mkdir(parents=True, exist_ok=True)
    return path


def slug(value):
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", value.lower())).strip("-")
