#!/usr/bin/env python3
"""Ask a vision model about real generated renders whose answers a person supplies, and score only those.

The generated cases know their truth from their own parameters. These renders do
not: a person has to say how many fingers a klein hand really has, or whether a
render reads as a watercolour. labels.json holds them. A row is scored only once
it carries a truth from the owner (rows marked gates_d7 accept no other labeller,
because the agent that judged these images cannot also be their check); every
other row is listed as waiting for a label, never guessed.

The report also prints what one constant answer would score on the labelled rows.
If "4" scores 5 of 6, the label set cannot tell a reader from a guess, and it says so.

    photo_tier.py run --model mlx:mlx-community/Qwen3-VL-8B-Instruct-4bit
    photo_tier.py report
"""

import argparse
import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path

from common import REPO, ROOT, SEE, result_dir, slug
from score import score

LABELS = ROOT / "labels.json"
CONTRACT = {"HF1n": " End your reply with exactly one line of the form: ANSWER: <integer>",
            "ST": " End your reply with exactly one line of the form: ANSWER: <one word>"}
STYLE_WORDS = ("photograph", "watercolor", "anime", "render")


def rows():
    return json.loads(LABELS.read_text())["rows"]


def image_sha(path):
    return hashlib.sha256((REPO / path).read_bytes()).hexdigest()[:16]


def scorable(row):
    """A row counts only with a truth, and a gating row only with the owner's."""
    if row.get("truth") is None:
        return False
    return row.get("labelled_by") == "owner" or not row.get("gates_d7")


def grade(row, reply):
    if row["case"] == "ST":
        said = {w for w in STYLE_WORDS if w in reply.lower().replace("watercolour", "watercolor").split("answer:")[-1]}
        return said == {str(row["truth"]).lower()}
    return score(row["case"], reply, {"count": int(row["truth"])})["status"] == "pass"


def constant_best(labelled):
    """The best score any single fixed answer gets on the labelled rows, per question kind."""
    out = {}
    for case in sorted({r["case"] for r in labelled}):
        truths = Counter(str(r["truth"]) for r in labelled if r["case"] == case)
        answer, hits = truths.most_common(1)[0]
        out[case] = {"answer": answer, "hits": hits, "of": sum(truths.values())}
    return out


def results_path(model):
    """Kept in their own folder: the case report and rescore read every .jsonl in results/ as case rows."""
    folder = result_dir() / "photo"
    folder.mkdir(exist_ok=True)
    return folder / f"{slug(model)}.jsonl"


def run(model):
    path = results_path(model)
    done = set()
    if path.is_file():
        done = {(r["image"], r["image_sha"]) for r in map(json.loads, path.read_text().splitlines())}
    for row in rows():
        sha = image_sha(row["image"])
        if (row["image"], sha) in done:
            print(f"skip {row['image']} (already asked)")
            continue
        ask = row["question"] + CONTRACT[row["case"]]
        out = subprocess.run([str(SEE), str(REPO / row["image"]), ask, "--json", "-m", model],
                             capture_output=True, text=True, timeout=420)
        try:
            env = json.loads(out.stdout)
        except ValueError:
            env = {}
        if out.returncode == 12 or env.get("ok") is False or not env:
            raise SystemExit(f"stopping: `see` could not run on {row['image']} (exit {out.returncode}), nothing recorded")
        with path.open("a") as fh:
            fh.write(json.dumps({"model": model, "image": row["image"], "image_sha": sha, "reply": env.get("text", "")}) + "\n")
        print(f"asked {row['image']}")


def report():
    labelled = [r for r in rows() if scorable(r)]
    waiting = [r for r in rows() if not scorable(r)]
    print(f"{len(labelled)} labelled rows, {len(waiting)} waiting for the owner's label")
    for case, best in constant_best(labelled).items():
        warn = "  <- a guess scores this well, so these labels cannot rank models" if best["hits"] * 2 > best["of"] else ""
        print(f"  constant answer {best['answer']!r} on {case}: {best['hits']}/{best['of']}{warn}")
    for path in sorted((result_dir() / "photo").glob("*.jsonl")):
        answers = {}
        for rec in map(json.loads, path.read_text().splitlines()):
            answers[(rec["image"], rec["image_sha"])] = rec
        model = next(iter(answers.values()))["model"] if answers else path.stem
        scored = [(r, answers.get((r["image"], image_sha(r["image"])))) for r in labelled]
        asked = [(r, a) for r, a in scored if a]
        passed = sum(grade(r, a["reply"]) for r, a in asked)
        print(f"{model}: {passed}/{len(asked)} on labelled rows ({len(labelled) - len(asked)} labelled rows not yet asked)")


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--model", required=True)
    sub.add_parser("report")
    a = p.parse_args()
    run(a.model) if a.cmd == "run" else report()


if __name__ == "__main__":
    main()
