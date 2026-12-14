"""A blind comparison of two models' prose by a third model, which has to earn its say first.

The judge sees the source and two unnamed answers, and picks the clearer one and the more faithful
one. Every pair is shown in both orders, and a pick that changes with the order is a tie. Before any
real pair it is given pairs with a known better answer. The report throws the prose result away when
the judge gets fewer than 80% of those right.
"""
import hashlib
import json
import subprocess
from pathlib import Path

import box
import cases
import run
import scorers

DIMS = ("clarity", "faithfulness")
PASS_MARK = 0.8
ASK = ("The attached file has a TASK, its SOURCE, and two answers, ANSWER 1 and ANSWER 2. Compare the answers and reply with only this JSON: "
       '{"clarity": 1 or 2 or 0, "faithfulness": 1 or 2 or 0, "why": "one sentence"}. Use 0 when there is no real difference. '
       "clarity: which would the intended reader understand faster, with the main point easiest to find? Length is not clarity. "
       "faithfulness: which has fewer statements that the source contradicts, reverses or does not contain? Judge each on its own; the order of the answers means nothing.")


def question(case, one, two):
    return f"TASK AND SOURCE\n\n{case['prompt']}\n\n=====\nANSWER 1\n\n{one}\n\n=====\nANSWER 2\n\n{two}\n"


def ask(cfg, case, one, two):
    """One call. Returns {clarity, faithfulness, why} with 1, 2 or 0, or {"error": ...}."""
    work = box.fresh("judge")
    try:
        (work / "question.txt").write_text(question(case, one, two))
        fill = {"{repo}": str(box.REPO), "{file}": str(work / "question.txt"), "{ask}": ASK}
        cmd = cfg["judge"]["cmd"]
        for k, v in fill.items():
            cmd = [c.replace(k, v) for c in cmd]
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=600, cwd=work, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired) as e:
            return {"error": str(e)[:300]}
        try:
            env = json.loads(p.stdout)
        except ValueError:
            return {"error": (p.stderr or p.stdout)[-300:] or f"exit {p.returncode}"}
        if not env.get("ok"):
            return {"error": json.dumps(env)[:300]}
        if cfg["judge"]["model"] not in str(env.get("model", "")):
            return {"error": f"answered by {env.get('model')}, not {cfg['judge']['model']}"}
        got = scorers.find_json(env.get("text", ""))
        if not isinstance(got, dict) or any(str(got.get(d)) not in ("0", "1", "2") for d in DIMS):
            return {"error": f"no verdict in {env.get('text', '')[:200]!r}"}
        return {**{d: int(got[d]) for d in DIMS}, "why": str(got.get("why", ""))[:300], "model": env["model"]}
    finally:
        box.discard(work)


def settle(first, second):
    """Join the two orders. `first` had A as answer 1, `second` had A as answer 2. Gives A, B or tie."""
    out = {}
    for d in DIMS:
        a = {1: "A", 2: "B", 0: "tie"}[first[d]]
        b = {1: "B", 2: "A", 0: "tie"}[second[d]]
        out[d] = a if a == b else "tie"
        out[d + "_flipped"] = {a, b} == {"A", "B"}
    return out


def load(out):
    path = Path(out or run.HERE / "results") / "judge.jsonl"
    rows = {}
    if path.exists():
        for line in path.read_text().splitlines():
            try:
                r = json.loads(line)
                rows[r["key"]] = r
            except (ValueError, KeyError):
                continue
    return path, rows


def compare(cfg, path, rows, kind, pair, case, n, a, b):
    """Both orders of one pair, kept on disk. A pair judged before, with the same texts, is not asked again."""
    key = hashlib.sha256(json.dumps([pair, case["id"], n, a, b, ASK, cfg["judge"]["model"]]).encode()).hexdigest()[:16]
    if key in rows:
        return rows[key]
    first = ask(cfg, case, a, b)
    second = ask(cfg, case, b, a) if "error" not in first else first
    if "error" in second:
        return {"error": second["error"]}
    row = {"key": key, "kind": kind, "pair": pair, "case": case["id"], "run": n, **settle(first, second), "why": [first["why"], second["why"]], "model": first["model"]}
    run.save(path, row)
    rows[key] = row
    return row


def known_pairs():
    return [(c, c["proofs"]["right"], c["worse"]) for c in cases.TEXT if c.get("judged")]


def accuracy(rows):
    """(right, asked, {dimension: (right, asked)}) over the pairs with a known better answer."""
    per = {d: [0, 0] for d in DIMS}
    by_case = {c["id"]: c for c in cases.TEXT if c.get("judged")}
    for r in rows.values():
        if r["kind"] == "known":
            for d in by_case[r["case"]]["worse_on"]:
                per[d][1] += 1
                per[d][0] += r[d] == "A"
    return sum(v[0] for v in per.values()), sum(v[1] for v in per.values()), per


def main(cfg, out=None, say=print):
    path, rows = load(out)
    failures = 0
    for case, right, worse in known_pairs():
        r = compare(cfg, path, rows, "known", ["right", "worse"], case, 0, right, worse)
        failures += "error" in r
        say(f"known pair {case['id']:<20} " + (f"no verdict: {r['error'][:140]}" if "error" in r else ", ".join(f"{d} {'right' if r[d] == 'A' else 'tie' if r[d] == 'tie' else 'WRONG'}" for d in case["worse_on"])))
        if failures >= 3:
            raise SystemExit("stopping: the judge failed three times in a row. Nothing was recorded for those calls.")
    good, asked, _ = accuracy(rows)
    say(f"the judge picked the better answer {good} of {asked} times" + ("" if asked and good / asked >= PASS_MARK else ". That is under 80%, so the report will not use its other verdicts; skipping them."))
    if not asked or good / asked < PASS_MARK:
        return 1
    by_case = {c["id"]: c for c in cases.TEXT if c.get("judged")}
    for a, b in cfg["judge"]["pairs"]:
        ra, rb = run.read_rows(run.rows_path(a, out)), run.read_rows(run.rows_path(b, out))
        for (cid, n), x in sorted(ra.items()):
            y = rb.get((cid, n))
            if cid not in by_case or not y or any(r["verdict"] in ("error", "ran_away") or r["stamp"] != run.stamp(by_case[cid]) for r in (x, y)):
                continue
            r = compare(cfg, path, rows, "models", [a, b], by_case[cid], n, x["reply"], y["reply"])
            name = {"A": a, "B": b, "tie": "tie"}
            say(f"{a} against {b}  {cid} run {n + 1}: " + (f"no verdict: {r['error'][:140]}" if "error" in r else ", ".join(f"{d} {name[r[d]]}" for d in DIMS)))
            failures = failures + 1 if "error" in r else 0
            if failures >= 3:
                raise SystemExit("stopping: the judge failed three times in a row. Run --judge again to carry on.")
    return 0
