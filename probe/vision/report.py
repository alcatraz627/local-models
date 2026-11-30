#!/usr/bin/env python3
"""Turn every results/*.jsonl file into REPORT.md and report.json.

The matrix has one row per case and one column per model, each cell the pass
count over seeds. Beside it: a per-capability rollup, the format_fail count and
median wall time per model, the script-baseline column, crop lift, and the
non-gated H01 plain-read companion. When a (model, case, seed) appears twice
(a --fresh rerun), the latest line wins.
"""

import argparse
import json
import math
import statistics
from collections import defaultdict

from common import FIXED_SEED_CASES, ROOT, load_cases
from gen import generate_one
from run import MEASURE_MODEL, OCR_MODEL, fixture_stamp
from score import score

SCRIPT_TAG = "script_beats_model"


def current_stamps(cases, keys):
    """Today's fixture stamp for each (case, seed) that has a row, built the way run.py builds it."""
    by_id = {c["id"]: c for c in cases}
    stamps = {}
    for cid, seed in keys:
        if cid in by_id:
            stamps[(cid, seed)] = fixture_stamp(generate_one(cid, seed, by_id[cid]))
    return stamps


def read_results(cases=None):
    """Every model's rows, latest per (case, seed), keeping only rows scored on today's exact fixture.

    A row with no stamp, or a stamp from an older image, prompt or truth, would score a model on
    something it was never shown. Those rows are counted per model as stale and left out.
    """
    models = {}
    broken = {}
    for path in sorted((ROOT / "results").glob("*.jsonl")):
        for line in path.read_text().splitlines():
            try:
                row = json.loads(line)
                key = (row["case"], row["seed"])
            except (ValueError, TypeError, KeyError, AttributeError):
                # a half-written or foreign line: counted, so an interrupted run is visible instead of silently older
                broken[path.stem] = broken.get(path.stem, 0) + 1
                continue
            models.setdefault(row.get("model", path.stem), {})[key] = row
    if broken:
        print("unreadable result lines, left out: " + ", ".join(f"{k} {v}" for k, v in sorted(broken.items())))
    if cases is None:
        return {m: list(rows.values()) for m, rows in models.items()}, {}, broken
    fresh, stale = keep_fresh(models, current_stamps(cases, {k for rows in models.values() for k in rows}))
    return fresh, stale, broken


def keep_fresh(models, stamps):
    """Split each model's rows into those scored on today's fixture and a count of the rest."""
    fresh, stale = {}, {}
    for m, rows in models.items():
        fresh[m] = [r for k, r in rows.items() if k in stamps and r.get("fixture") == stamps[k]]
        stale[m] = len(rows) - len(fresh[m])
    return fresh, stale


def wilson(passed, n, z=1.96):
    """The 95% interval for a pass rate measured on n items."""
    if not n:
        return None
    p = passed / n
    mid, half = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (mid - half) / (1 + z * z / n), (mid + half) / (1 + z * z / n)


def paired_p(only_a, only_b):
    """Exact two-sided McNemar test: how likely this split of disagreements is if the two models are equally good."""
    n = only_a + only_b
    if not n:
        return 1.0
    tail = sum(math.comb(n, k) for k in range(min(only_a, only_b) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def comparable(items):
    """The models proper. The OCR lane is scored on exact text and the measure lane is a pixel script, so neither
    decides whether a case can tell models apart, and neither is paired with a model."""
    return {m: v for m, v in items.items() if m not in (OCR_MODEL, MEASURE_MODEL)}


def floor_cases(items):
    """Cases that cannot tell models apart: every model that ran them passed every item, or failed every item."""
    per_case = defaultdict(list)
    for model_items in items.values():
        for (cid, _), ok in model_items.items():
            per_case[cid].append(ok)
    models_per_case = defaultdict(set)
    for m, model_items in items.items():
        for cid, _ in model_items:
            models_per_case[cid].add(m)
    return sorted(cid for cid, oks in per_case.items() if len(models_per_case[cid]) >= 2 and len(set(oks)) == 1)


def pairs(items, floor):
    out = []
    names = sorted(items)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            shared = [k for k in items[a] if k in items[b] and k[0] not in floor]
            if not shared:
                continue
            only_a = sum(items[a][k] and not items[b][k] for k in shared)
            only_b = sum(items[b][k] and not items[a][k] for k in shared)
            out.append({"a": a, "b": b, "shared": len(shared), "only_a": only_a, "only_b": only_b,
                        "p": paired_p(only_a, only_b)})
    return out


def tally(statuses):
    n = len(statuses)
    p = statuses.count("pass")
    return {"pass": p, "fail": statuses.count("fail"), "format_fail": statuses.count("format_fail"),
            "n": n, "rate": p / n if n else None}


def baseline_summary():
    path = ROOT / "baselines.json"
    out = {}
    if path.is_file():
        for row in json.loads(path.read_text()):
            out.setdefault(row["case"], []).append(row["score"]["status"] == "pass")
    return {cid: {"pass": sum(v), "n": len(v), "rate": sum(v) / len(v)} for cid, v in out.items()}


def build(catalog=None):
    cases = load_cases(catalog)
    results, stale, unreadable = read_results(cases)
    items = {m: {(r["case"], r["seed"]): r["score"]["status"] == "pass" for r in rows} for m, rows in results.items()}
    compared = comparable(items)
    floor = floor_cases(compared)
    matrix, stats, flags, lift, companion, textmode = {}, {}, {}, {}, {}, {}
    for model, rows in results.items():
        by_case = defaultdict(list)
        lanes = defaultdict(lambda: defaultdict(list))
        walls, flag_count = [], defaultdict(int)
        for row in rows:
            by_case[row["case"]].append(row["score"]["status"])
            if isinstance(row.get("wall_ms"), (int, float)):
                walls.append(row["wall_ms"])
            for k, v in (row["score"].get("flags") or {}).items():
                if v is True or (isinstance(v, list) and v):
                    flag_count[k] += 1
            for name, lane in (row.get("lanes") or {}).items():
                lanes[row["case"]][name].append(lane["score"]["status"])
                if name == "text" and "first_line" in lane:
                    first = score(row["case"], lane["first_line"], row["truth"])["status"]
                    lanes[row["case"]]["text_first_line"].append(first)
        matrix[model] = {cid: tally(s) for cid, s in by_case.items()}
        total = [s for sts in by_case.values() for s in sts]
        scored = [ok for (cid, _), ok in items[model].items() if cid not in floor]
        band = wilson(sum(scored), len(scored))
        stats[model] = {**tally(total), "median_wall_s": round(statistics.median(walls) / 1000, 1) if walls else None,
                        "stale_rows": stale.get(model, 0), "scored_pass": sum(scored), "scored_n": len(scored),
                        "scored_ci95": [round(band[0], 3), round(band[1], 3)] if band else None}
        flags[model] = dict(flag_count)
        for cid, ln in lanes.items():
            if "crop" in ln:
                lift.setdefault(cid, {})[model] = {name: tally(s) for name, s in ln.items()}
            if "read" in ln:
                companion.setdefault(cid, {})[model] = tally(ln["read"])
            if "text" in ln:
                textmode.setdefault(cid, {})[model] = {"json": tally(by_case[cid]), "text": tally(ln["text"]),
                                                       "first_line": tally(ln.get("text_first_line", []))}

    caps = defaultdict(list)
    for c in cases:
        for cap in c.get("capability", []):
            if cap != SCRIPT_TAG:
                caps[cap].append(c["id"])
    rollup = {}
    for model, m in matrix.items():
        rollup[model] = {}
        for cap, ids in sorted(caps.items()):
            rates = [m[i]["rate"] for i in ids if i in m and m[i]["rate"] is not None]
            if rates:
                rollup[model][cap] = {"rate": sum(rates) / len(rates), "cases": len(rates)}
    return {"models": list(matrix), "cases": [c["id"] for c in cases], "matrix": matrix, "model_stats": stats,
            "capability_rollup": rollup, "script_baseline": baseline_summary(), "crop_lift": lift,
            "plain_read_companion": companion, "text_mode": textmode, "flags": flags, "floor_cases": floor, "pairs": pairs(compared, floor),
            "unreadable_lines": unreadable}


def cell(t):
    return "-" if not t or not t["n"] else f"{t['pass']}/{t['n']}"


def markdown(data, catalog=None):
    cases = {c["id"]: c for c in load_cases(catalog)}
    models = data["models"]
    out = ["# Vision comparison report", "",
           "Cells are passes over seeds. A dash means that model has no run for that case. "
           "`format_fail` is a reply that broke the ANSWER contract, counted apart from wrong answers. "
           "A case marked `(one image)` has a single picture, so a difference on it is an anecdote, not evidence.", ""]
    if data.get("unreadable_lines"):
        out += ["Unreadable result lines, left out of every count (an interrupted or foreign write): "
                + ", ".join(f"{k} {v}" for k, v in sorted(data["unreadable_lines"].items())) + ".", ""]
    out += ["| Case | Core | Capability | Script | " + " | ".join(models) + " |",
            "|---|---|---|---|" + "---|" * len(models)]
    for cid in data["cases"]:
        b = data["script_baseline"].get(cid)
        caps = ", ".join(x for x in cases[cid]["capability"] if x != SCRIPT_TAG)
        name = f"{cid} (one image)" if cid in FIXED_SEED_CASES else cid
        row = [name, "yes" if cases[cid].get("core") else "", caps, f"{b['pass']}/{b['n']}" if b else "-"]
        row += [cell(data["matrix"][m].get(cid)) for m in models]
        out.append("| " + " | ".join(row) + " |")
    if models:
        floor = data["floor_cases"]
        out += ["", "## Model totals", "",
                "`Scored` leaves out the regression floor below, the cases every model passes or every model fails, "
                "because they cannot tell two models apart. The interval is the 95% range for that rate. "
                "`Stale` rows were scored on an older image, prompt or truth than today's fixture and are left out everywhere.", "",
                "| Model | Pass | Fail | format_fail | Scored | 95% interval | Stale | Median wall (s) |",
                "|---|---:|---:|---:|---:|---|---:|---:|"]
        for m in models:
            s = data["model_stats"][m]
            ci = f"{s['scored_ci95'][0]:.0%} to {s['scored_ci95'][1]:.0%}" if s["scored_ci95"] else "-"
            wall = s["median_wall_s"] if s["median_wall_s"] is not None else "-"
            out.append(f"| {m} | {s['pass']}/{s['n']} | {s['fail']} | {s['format_fail']} | {s['scored_pass']}/{s['scored_n']} "
                       f"| {ci} | {s['stale_rows']} | {wall} |")
        out += ["", f"Regression floor ({len(floor)} cases, kept as a check, not scored): {', '.join(floor) or 'none'}.", "",
                "## Do two models really differ?", "",
                "Each pair compared on the items both ran, floor left out. `Only A` and `Only B` are the items one passed and "
                "the other failed. `p` is the exact paired test: below 0.05 the gap is unlikely to be luck; above it, "
                "treat the two as tied on this suite.", "",
                "| A | B | Shared items | Only A | Only B | p | Verdict |", "|---|---|---:|---:|---:|---:|---|"]
        for pr in sorted(data["pairs"], key=lambda r: r["p"]):
            verdict = ("A better" if pr["only_a"] > pr["only_b"] else "B better") if pr["p"] < 0.05 else "tied"
            out.append(f"| {pr['a']} | {pr['b']} | {pr['shared']} | {pr['only_a']} | {pr['only_b']} | {pr['p']:.3g} | {verdict} |")
        out += ["", "## Capability rollup", "", "Mean of per-case pass rates, over the cases that have a run.", "",
                "| Capability | " + " | ".join(models) + " |", "|---|" + "---:|" * len(models)]
        caps = sorted({c for m in models for c in data["capability_rollup"][m]})
        for cap in caps:
            vals = [data["capability_rollup"][m].get(cap) for m in models]
            out.append(f"| {cap} | " + " | ".join(f"{v['rate']:.0%} ({v['cases']})" if v else "-" for v in vals) + " |")
    if data["crop_lift"]:
        out += ["", "## Crop lift", "", "Pass counts per lane. Lift is the crop lane minus the full-frame lane.", "",
                "| Case | Model | Full | Crop | Region |", "|---|---|---|---|---|"]
        for cid, per in data["crop_lift"].items():
            for m, ln in per.items():
                out.append(f"| {cid} | {m} | {cell(ln.get('full'))} | {cell(ln.get('crop'))} | {cell(ln.get('region'))} |")
    if data["plain_read_companion"]:
        out += ["", "## Plain-read companion (not gated)", "", "H01 asked with the default read prompt; pass means nothing invented.", "",
                "| Model | Pass |", "|---|---|"]
        for per in data["plain_read_companion"].values():
            for m, t in per.items():
                out.append(f"| {m} | {cell(t)} |")
    if data.get("text_mode"):
        out += ["", "## Text mode (not gated)", "",
                "The same question asked the way a person types it, `see IMAGE \"question\"` with no `--json`. That path "
                "goes through a router that can answer from the pixel counter or Apple Vision before the model sees the "
                "image, so a gap between the two columns is the router's doing. `First line alone` scores only the first line of "
                "the text-mode reply, which is what a caller that keeps one line gets.", "",
                "| Case | Model | --json | Text mode | First line alone |", "|---|---|---|---|---|"]
        for cid, per in sorted(data["text_mode"].items()):
            for m, t in per.items():
                out.append(f"| {cid} | {m} | {cell(t['json'])} | {cell(t['text'])} | {cell(t.get('first_line'))} |")
    named = {m: f for m, f in data["flags"].items() if f}
    if named:
        out += ["", "## Named failure shapes", "", "Counts of flagged rows per model (answered_decoy, band_trap, and so on).", ""]
        for m, f in named.items():
            out.append(f"- {m}: " + ", ".join(f"{k} {v}" for k, v in sorted(f.items())))
    return "\n".join(out) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--catalog")
    a = p.parse_args()
    data = build(a.catalog)
    (ROOT / "report.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    (ROOT / "REPORT.md").write_text(markdown(data, a.catalog))
    print(f"wrote {ROOT / 'REPORT.md'} and {ROOT / 'report.json'} ({len(data['models'])} models)")


if __name__ == "__main__":
    main()
