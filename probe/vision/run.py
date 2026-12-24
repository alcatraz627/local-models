#!/usr/bin/env python3
"""Run catalog cases against one model through `see` and append scored result rows.

    run.py --model minicpm-v4.6 --core --dry-run     # print the commands only
    run.py --model gemma4:26b --cases C01,T01        # run two cases, seeds 0 1 2
    run.py --model apple-vision --cases T06          # OCR lane only, no model
    run.py --model measure --cases C02,O03           # `see count` / `see odd`, no model

One JSON line per (case, seed) goes to results/<model-slug>.jsonl. Pairs already
present for that model are skipped unless --fresh, but only when the fixture they
were scored on is the same one the generator builds today. OCR-lane runs are model
independent and go to results/apple-vision.jsonl, once.

A broken setup (a missing venv, a model `see` cannot reach) stops the run instead of
being recorded, because it says nothing about the model.
"""

import argparse
import hashlib
import json
import re
import shlex
import subprocess
import time

from common import SEE, case_dir, case_map, load_cases, parse_seeds, result_dir, seeds_for, slug
from gen import generate_one
from score import score, score_blank_read

TIMEOUT_S = 420
OCR_MODEL = "apple-vision"
BIG_OLLAMA_GB = 7
# The model-free measuring lane: `see count` / `see odd` answer these cases by pixel measurement.
MEASURE_MODEL = "measure"
MEASURE_CASES = ("C01", "C02", "C03", "O01", "O02", "O03", "O04")
# Plain `see IMAGE "question"` with no --json goes through a router that can answer from the
# pixel counter or Apple Vision before any model sees the image. Real callers use that path, and
# --json skips it, so these cases also run once in text mode as an ungated lane.
TEXT_MODE_CASES = ("HF1", "HF1n", "HF2", "C01", "C03", "T01", "T05", "K04", "K05")


def resident_big_ollama():
    """The `ollama ps` line of a resident model of 7 GB or more, else None."""
    # Ask the server first: with none running, `ollama ps` would start the Ollama app.
    if subprocess.run(["curl", "-s", "-m", "3", "http://127.0.0.1:11434/api/version"], capture_output=True).returncode == 7:
        return None
    out = subprocess.run(["ollama", "ps"], capture_output=True, text=True, timeout=15)
    if out.returncode:
        raise RuntimeError("`ollama ps` failed, so resident memory is unknown; not starting an MLX run")
    for line in out.stdout.splitlines()[1:]:
        m = re.search(r"(\d+(?:\.\d+)?)\s*(GB|MB)\b", line)
        if m and float(m.group(1)) / (1024 if m.group(2) == "MB" else 1) >= BIG_OLLAMA_GB:
            return line.strip()
    return None


def lanes(case, folder, model):
    """The `see` invocations for one case: a list of {name, cmd, gated, kind}."""
    mode = case["mode"]
    prompt = (folder / "prompt.txt").read_text().strip()
    see, img = str(SEE), str(folder / "image.png")
    tail = ["--json", "-m", model]
    truth = json.loads((folder / "truth.json").read_text())
    if model == MEASURE_MODEL:
        if case["id"] not in MEASURE_CASES:
            raise ValueError(f"the measure lane does not cover {case['id']}")
        if mode == "odd":
            return [dict(name="main", cmd=[see, "odd", img, "--json"], measure=True)]
        cmd = [see, "count", img, "--json"]
        if case["id"] == "C02":
            cmd.append("--filled-only")
        if case["id"] == "C03":
            cmd += ["--color", truth["color"]]
        return [dict(name="main", cmd=cmd, measure=True)]
    if mode == "diff":
        return [dict(name="main", cmd=[see, "diff", str(folder / "a.png"), str(folder / "b.png"), prompt, *tail])]
    if mode == "ui-json":
        return [dict(name="main", cmd=[see, img, "--ui", *tail])]
    if mode == "read":
        return [dict(name="main", cmd=[see, img, *tail])]
    if mode == "crop":
        return [dict(name="full", cmd=[see, img, prompt, *tail]),
                dict(name="crop", cmd=[see, img, "--crop", truth["crop"], prompt, *tail]),
                dict(name="region", cmd=[see, img, "--region", "right", prompt, *tail])]
    if mode == "qa+crop":
        return [dict(name="full", cmd=[see, img, prompt, *tail]),
                dict(name="crop", cmd=[see, img, "--crop", truth["crop"], prompt, *tail])]
    if mode == "ocr+read":
        return [dict(name="main", cmd=[see, img, prompt, *tail])]
    if mode in ("qa", "odd"):
        out = [dict(name="main", cmd=[see, img, prompt, *tail])]
        if case["id"] == "H01":
            out.append(dict(name="read", cmd=[see, img, *tail], gated=False, kind="blank-read"))
        if case["id"] in TEXT_MODE_CASES:
            out.append(dict(name="text", cmd=[see, img, prompt, "-m", model], gated=False, kind="text-mode"))
        return out
    raise ValueError(f"unsupported mode {mode!r} for {case['id']}")


# Plain `see --ocr` is most of what people run, so the OCR lane also reads every case whose
# image carries exact text. These are scored on whether Apple Vision's text holds each string
# the image shows, exactly; the question-answering scorers do not apply to raw OCR output.
OCR_TARGETS = {
    "T01": lambda t: [t["text"]], "T02": lambda t: [t["text"]], "T03": lambda t: [" ".join(t["tokens"])],
    "T04": lambda t: [t["text"]], "T05": lambda t: [t["text"]], "U07": lambda t: [t["value"]],
    "B01": lambda t: [t["row"], str(t["value"])],
}


def ocr_lane(folder, case_id=None):
    lane = dict(name="ocr", cmd=[str(SEE), str(folder / "image.png"), "--ocr", "--json"])
    if case_id in OCR_TARGETS:
        lane["kind"] = "ocr-find"
    return lane


def squash(text):
    return " ".join(text.upper().split())


def score_ocr_find(case_id, text, truth):
    """Pass when every exact string the image shows is in the OCR text (case and line breaks aside)."""
    want = OCR_TARGETS[case_id](truth)
    read = squash(text)
    # Whole tokens only: "75" inside "$57.75", or an ID with a character too many, is not a read of the cell.
    edge = r"[A-Z0-9.$,+-]"
    missing = [w for w in want if not re.search(f"(?<!{edge}){re.escape(squash(w))}(?!{edge})", read)]
    return {"status": "pass" if text.strip() and not missing else "fail",
            "why": f"missing {missing}" if missing else f"read all of {want}", "flags": {"missing": missing},
            "answer": read[:200], "source": "ocr"}


def parse_envelope(stdout):
    try:
        return json.loads(stdout)
    except ValueError:
        start = stdout.find("{")
        try:
            return json.loads(stdout[start:]) if start >= 0 else {}
        except ValueError:
            return {}


def execute(lane, case_id, truth):
    started = time.monotonic()
    try:
        proc = subprocess.run(lane["cmd"], capture_output=True, text=True, timeout=TIMEOUT_S)
        code, stdout, stderr = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        code, stdout, stderr = 124, (exc.stdout or b"").decode() if isinstance(exc.stdout, bytes) else (exc.stdout or ""), "timeout"
    wall_ms = round((time.monotonic() - started) * 1000)
    env = {} if lane.get("kind") == "text-mode" else parse_envelope(stdout)
    text, data = env.get("text") or "", env.get("data")
    if lane.get("kind") == "text-mode":
        text = stdout
    if lane.get("measure") and isinstance(data, dict):
        # an ambiguous measurement is an honest non-answer, so it must not score as a pick
        text = f"ANSWER: {data['answer']}" if data.get("answer") is not None else "ANSWER: ambiguous"
    if lane.get("kind") == "blank-read":
        verdict = score_blank_read(text)
    elif lane.get("kind") == "ocr-find":
        verdict = score_ocr_find(case_id, text, truth)
    else:
        verdict = score(case_id, text, truth, data)
    # `see` reports its own failures as an envelope with ok:false (a dead server, an MLX crash, a missing
    # model, a bad image), and exit 12 means a prerequisite is missing. A failure with no envelope at all
    # means it never got as far as asking. None of these is the model answering, so none is scored.
    setup_broken = code == 12 or env.get("ok") is False or (code not in (0, 124) and not env)
    result_extra = {}
    if lane.get("kind") == "text-mode":
        # A caller that keeps only the first line of plain output gets this, whatever the last line says.
        result_extra["first_line"] = stdout.strip().split("\n", 1)[0][:200]
    return {"name": lane["name"], "cmd": shlex.join(lane["cmd"]), "text": text, "data": data, "wall_ms": wall_ms,
            "see_exit_code": code, "stderr": stderr[-400:], "gated": lane.get("gated", True), "score": verdict,
            "setup_broken": setup_broken, **result_extra}


def scored(results):
    """The lane results, or a stop if `see` itself could not run, so a setup fault never counts against a model."""
    broken = [r for r in results if r.pop("setup_broken")]
    if broken:
        r = broken[0]
        raise SystemExit(f"stopping: `see` could not run (exit {r['see_exit_code']}), nothing recorded.\n"
                         f"  {r['cmd']}\n  {r['stderr'].strip()}")
    return results


def already_done(path):
    """(case, seed) -> the fixture stamps already scored for it. A row with no stamp adds None, which never counts as done."""
    seen = {}
    if path.exists():
        for line in path.read_text().splitlines():
            try:
                row = json.loads(line)
                seen.setdefault((row["case"], row["seed"]), set()).add(row.get("fixture"))
            except (ValueError, KeyError):
                continue
    return seen


def is_done(done, case, seed, stamp):
    """A pair is done only when a stored row was scored on today's exact fixture. A row with no stamp
    cannot prove that, so it is run again."""
    return stamp in done.get((case["id"], seed), set())


def folder_for(case, seed):
    """Rebuild the fixture every time. Generation is deterministic and quick, so this costs little and
    means an edited prompt or a changed generator is never scored on a stale image."""
    return generate_one(case["id"], seed, case)


def fixture_stamp(folder):
    """A fingerprint of exactly what the model is shown and scored against: images, prompt and truth."""
    h = hashlib.sha256()
    for f in sorted(folder.iterdir()):
        if f.is_file():
            h.update(f.name.encode() + b"\0" + f.read_bytes())
    return h.hexdigest()[:16]


def append(path, row):
    with path.open("a") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def row_for(model, case, seed, truth, results, stamp):
    primary = results[0]
    return {"model": model, "case": case["id"], "seed": seed, "fixture": stamp, "truth": truth, "text": primary["text"],
            "data": primary["data"], "wall_ms": primary["wall_ms"], "see_exit_code": primary["see_exit_code"],
            "score": primary["score"], "lanes": {r["name"]: r for r in results}}


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--model", required=True, help="Ollama tag, mlx:<hf-repo>, or apple-vision for the OCR lane only")
    p.add_argument("--cases", help="comma-separated case ids")
    p.add_argument("--core", action="store_true", help="the 20 core cases")
    p.add_argument("--seeds", help="comma-separated seeds (default: 0,1,2, or 0-11 for the hand cases)")
    p.add_argument("--dry-run", action="store_true", help="print the see commands, run nothing")
    p.add_argument("--fresh", action="store_true", help="rerun pairs that already have a result")
    p.add_argument("--catalog")
    a = p.parse_args()

    wanted = set(a.cases.split(",")) if a.cases else None
    cases = [c for c in load_cases(a.catalog) if (wanted is None or c["id"] in wanted) and (not a.core or c.get("core"))]
    if a.model == MEASURE_MODEL:
        cases = [c for c in cases if c["id"] in MEASURE_CASES]
    if wanted and wanted - {c["id"] for c in cases}:
        raise SystemExit("unknown case ids: " + ", ".join(sorted(wanted - {c["id"] for c in cases})))
    seeds = parse_seeds(a.seeds)
    ocr_only = a.model == OCR_MODEL

    if a.model.startswith("mlx:") and not a.dry_run:
        busy = resident_big_ollama()
        if busy:
            raise SystemExit(f"refusing MLX run, a large Ollama model is resident: {busy}")

    out_dir = result_dir()
    if not ocr_only:
        path = out_dir / (slug(a.model) + ".jsonl")
        done = {} if a.fresh else already_done(path)
        for case in cases:
            for seed in seeds_for(case["id"], seeds):
                folder = folder_for(case, seed)
                stamp = fixture_stamp(folder)
                if is_done(done, case, seed, stamp):
                    print(f"skip {case['id']} s{seed} (already in {path.name})")
                    continue
                truth = json.loads((folder / "truth.json").read_text())
                plan = lanes(case, folder, a.model)
                if a.dry_run:
                    for lane in plan:
                        print(f"[{case['id']} s{seed} {lane['name']}] {shlex.join(lane['cmd'])}")
                    continue
                results = scored([execute(l, case["id"], truth) for l in plan])
                append(path, row_for(a.model, case, seed, truth, results, stamp))
                print(f"ran {case['id']} s{seed}")

    ocr_path = out_dir / (slug(OCR_MODEL) + ".jsonl")
    ocr_done = {} if a.fresh else already_done(ocr_path)
    for case in cases:
        if case["mode"] != "ocr+read" and case["id"] not in OCR_TARGETS:
            continue
        for seed in seeds_for(case["id"], seeds):
            folder = folder_for(case, seed)
            stamp = fixture_stamp(folder)
            if is_done(ocr_done, case, seed, stamp):
                continue
            truth = json.loads((folder / "truth.json").read_text())
            lane = ocr_lane(folder, case["id"])
            if a.dry_run:
                print(f"[{case['id']} s{seed} ocr] {shlex.join(lane['cmd'])}")
                continue
            append(ocr_path, row_for(OCR_MODEL, case, seed, truth, scored([execute(lane, case["id"], truth)]), stamp))
            print(f"ran {case['id']} s{seed} (ocr lane)")

    if ocr_only and not any(c["mode"] == "ocr+read" or c["id"] in OCR_TARGETS for c in cases):
        raise SystemExit("apple-vision only runs cases with exact text: T01-T06, U07, B01")
    if not a.dry_run:
        print(f"results in {out_dir}")


if __name__ == "__main__":
    main()
