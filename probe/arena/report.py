"""Turns the saved rows into REPORT.md: which model should hold which place, and how sure that is.

A preset's model is replaced only under the owner's rule: at least as good on every case and better on
some. Three runs of a case are few, so the report also works out how many cases would look worse if the
two models were equally good, and says so when the difference could be luck.
"""
import itertools
import math
import random
import statistics
import time
from pathlib import Path

import cases
import judge
import run

# How much each track counts towards a preset's score. Agent work leads `code`, because that is the
# work the owner would hand over.
WEIGHTS = {"code": {"agent": 50, "delegate": 20, "oneshot": 10, "review": 10, "tools": 10}, "big": {"prose": 35, "reason": 25, "longctx": 25, "tools": 15},
           "small": {"quick": 70, "tools": 30}, "sweep": {"quick": 70, "tools": 30}}


def interval(rate, n):
    """A 95% range for a pass rate, counting cases and not runs, since runs of one case rise and fall together."""
    if not n:
        return 0.0, 1.0
    z = 1.96
    mid = (rate + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(rate * (1 - rate) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, mid - half), min(1.0, mid + half)


def table_of(rows):
    """case -> {track, passes, runs, stamp, rows}, leaving out calls that never reached the model."""
    out = {}
    for r in sorted(rows.values(), key=lambda r: (r["case"], r["run"])):
        if r["verdict"] == "error":
            continue
        c = out.setdefault(r["case"], {"track": r["track"], "pass": 0, "n": 0, "stamp": r["stamp"], "rows": []})
        c["pass"] += r["verdict"] == "pass"
        c["n"] += 1
        c["rows"].append(r)
    return out


def as_bad_by_luck(cell_a, cell_b, gap):
    """The chance that B trails A by `gap` passes or more when both really pass this case equally often."""
    n, m = cell_a["n"], cell_b["n"]
    p = (cell_a["pass"] + cell_b["pass"]) / (n + m)
    dist = lambda k: [math.comb(k, i) * p ** i * (1 - p) ** (k - i) for i in range(k + 1)]
    da, db = dist(n), dist(m)
    return sum(da[i] * db[j] for i in range(n + 1) for j in range(m + 1) if i - j >= gap)


def could_be_luck(diffs):
    """The chance of a total difference this large when the two are equal: flip each case's sign at random."""
    diffs = [d for d in diffs if d]
    if not diffs:
        return 1.0
    seen = abs(sum(diffs)) - 1e-9
    if len(diffs) <= 14:
        sums = [abs(sum(s * d for s, d in zip(signs, diffs))) for signs in itertools.product((1, -1), repeat=len(diffs))]
    else:
        r = random.Random(0)
        sums = [abs(sum(r.choice((1, -1)) * d for d in diffs)) for _ in range(20000)]
    return sum(s >= seen for s in sums) / len(sums)


def clear_gap(n):
    """How many passes apart two models must be on a case, out of n runs each, before it counts."""
    return 1 if n == 1 else 2 if n <= 4 else math.ceil(n * 0.45)


def versus(a, b, tracks):
    """Challenger b against incumbent a, case by case, on cases both were shown in the same form."""
    out = {"worse": [], "better": [], "close": [], "same": 0, "luck": 0.0, "stale": [], "uneven": []}
    diffs = []
    for cid in sorted(set(a) & set(b)):
        x, y = a[cid], b[cid]
        if x["track"] not in tracks:
            continue
        if x["stamp"] != y["stamp"]:
            out["stale"].append(cid)
            continue
        n = min(x["n"], y["n"])
        if x["n"] != y["n"]:
            out["uneven"].append(cid)
            x, y = ({**c, "n": n, "pass": sum(r["verdict"] == "pass" for r in c["rows"][:n])} for c in (x, y))
        gap = clear_gap(n)
        d = y["pass"] - x["pass"]
        diffs.append(d / n)
        out["luck"] += as_bad_by_luck(x, y, gap)
        label = f"{cid} {x['pass']}/{n} to {y['pass']}/{n}"
        if d <= -gap:
            out["worse"].append(label)
        elif d >= gap:
            out["better"].append(label)
        elif d:
            out["close"].append(label)
        else:
            out["same"] += 1
    out["cases"], out["p"], out["net"] = len(diffs), could_be_luck(diffs), sum(diffs) / len(diffs) if diffs else 0.0
    return out


def standing(t, tracks):
    """One model's numbers over some tracks."""
    cells = [c for c in t.values() if c["track"] in tracks]
    if not cells:
        return None
    rows = [r for c in cells for r in c["rows"]]
    rate = sum(c["pass"] / c["n"] for c in cells) / len(cells)
    lo, hi = interval(rate, len(cells))
    writing = [(r["out_tokens"], r["secs"] - (r.get("ttft") or 0)) for r in rows if r.get("out_tokens", 0) > 20 and r["track"] not in ("agent", "delegate") and r["secs"] > (r.get("ttft") or 0)]
    return {"cases": len(cells), "runs": len(rows), "rate": rate, "lo": lo, "hi": hi, "solid": sum(c["pass"] == c["n"] for c in cells), "never": sum(c["pass"] == 0 for c in cells),
            "mixed": sum(0 < c["pass"] < c["n"] for c in cells), "ran_away": sum(r["verdict"] == "ran_away" for r in rows), "false_done": sum(r["verdict"] == "false_done" for r in rows),
            "secs": statistics.median(r["secs"] for r in rows), "ttfa": statistics.median([r["ttfa"] for r in rows if r.get("ttfa")] or [0]), "think": statistics.median(r.get("think_tokens") or 0 for r in rows),
            "guess": any(r.get("think_guess") for r in rows), "tps": sum(o for o, _ in writing) / sum(s for _, s in writing) if writing else None}


def weighted(t, preset):
    """A preset's score out of 100, or None when a track is missing."""
    total = 0.0
    for track, w in WEIGHTS[preset].items():
        s = standing(t, [track])
        if s is None:
            return None
        total += w * s["rate"]
    return total


def verdict(v, whole):
    """The owner's rule applied to one comparison: (short verdict, the sentence that explains it)."""
    if not v["cases"]:
        return "No verdict", "the two share no finished cases"
    sure = v["p"] < 0.05
    luck = f"Two equal models would show about {v['luck']:.1f} worse cases by luck."
    if v["worse"]:
        n = len(v["worse"])
        lead = "" if not sure else " It is ahead overall, beyond luck." if v["net"] > 0 else " It is behind overall, beyond luck."
        return "Keep the incumbent" if not (sure and v["net"] > 0) else "Rule not met, though ahead overall", f"worse on {n} case{'s' * (n > 1)}, better on {len(v['better'])}. {luck}{lead}" + ("" if sure else " The sample cannot tell the two apart overall.")
    if not v["better"]:
        return "No reason to swap", "worse on none and better on none. The sample cannot tell the two apart."
    if not whole:
        return "Not finished", f"better on {len(v['better'])} and worse on none so far, but some tracks have not been run"
    return ("Meets the swap rule" if sure else "Meets the swap rule, weakly"), f"better on {len(v['better'])} and worse on none. " + ("The gain is beyond luck." if sure else f"The gain could still be luck (chance {v['p']:.2f}).")


def pct(x):
    return f"{100 * x:.0f}%"


def build(cfg, out=None):
    targets = {}
    for name in cfg["targets"]:
        t = table_of(run.read_rows(run.rows_path(name, out)))
        if t:
            targets[name] = t
    if not targets:
        raise SystemExit("no saved rows yet. Run a target first: run.py --target NAME")
    L = ["# Arena report", "", f"Written {time.strftime('%Y-%m-%d %H:%M')} from {sum(c['n'] for t in targets.values() for c in t.values())} scored runs of {len({c for t in targets.values() for c in t})} cases.", "",
         "## Verdict by preset", "",
         "The rule: a challenger replaces an incumbent when it is at least as good on every case and better on some. With three runs, a case counts as worse or better only when the two are two or more passes apart.", ""]
    compared = []
    for preset, inc in cfg["presets"].items():
        tracks = [t for t, ps in cases.TRACKS.items() if preset in ps]
        if inc not in targets:
            L += [f"- **{preset}**: no verdict, because the incumbent ({inc}) has not been run."]
            continue
        rivals = [n for n in targets if n != inc and n not in cfg["presets"].values() and cfg["targets"][n].get("base_url")] or [n for n in targets if n != inc and cfg["targets"][n].get("base_url")]
        mine = weighted(targets[inc], preset)
        for name in rivals:
            v = versus(targets[inc], targets[name], tracks)
            want = {c["id"] for c in cases.TEXT if c["track"] in tracks} | ({t.id for t in run.tasks.load()} if preset == "code" else set())
            short, why = verdict(v, want <= set(targets[inc]) and want <= set(targets[name]))
            score = weighted(targets[name], preset)
            marks = f" Score {score:.0f} against {mine:.0f} out of 100." if score is not None and mine is not None else ""
            L += [f"- **{preset}**, {name} against {inc}: **{short}**. {why[0].upper() + why[1:]}{'' if why.endswith('.') else '.'}{marks}"]
            compared.append((preset, inc, name, v))
    agentic = {n: standing(t, ["agent", "delegate"]) for n, t in targets.items()}
    agentic = {n: s for n, s in agentic.items() if s}
    if agentic:
        L += ["", "### Could it take work you give Sonnet today?", "", "Agent and delegation tasks only. \"Every time\" means all runs of a task passed, which is what reliable means here. \"Said done, was not\" is the failure that costs you most, since nothing warns you.", "",
              "| Model | Every time | Sometimes | Never | Said done, was not | Ran away | Median time |", "|---|---|---|---|---|---|---|"]
        for n, s in sorted(agentic.items(), key=lambda x: -x[1]["solid"]):
            L += [f"| {n} | {s['solid']} of {s['cases']} | {s['mixed']} | {s['never']} | {s['false_done']} of {s['runs']} runs | {s['ran_away']} | {s['secs']:.0f} s |"]
        ref = next((n for n in agentic if cfg["targets"][n].get("agent") == "claude"), None)
        if ref is None:
            L += ["", "The Sonnet reference has not been run, so this table cannot say how far any model is from it."]
        for n in agentic:
            if ref and n != ref:
                v = versus(targets[ref], targets[n], ["agent", "delegate"])
                L += ["", f"{n} against {ref}: worse on {len(v['worse'])} of {v['cases']} tasks, better on {len(v['better'])}. " + ("The gap is beyond luck." if v["p"] < 0.05 else "The sample cannot tell the two apart.")]
    L += ["", "## By track", "", "Pass rate is the mean over cases. The range is a 95% interval that counts cases, not runs. Speed is tokens written a second after the first one, and is left out for agent work.", ""]
    for track in run.ORDER:
        got = [(n, standing(t, [track])) for n, t in targets.items()]
        got = [(n, s) for n, s in got if s]
        if not got:
            continue
        L += [f"### {track} ({', '.join(cases.TRACKS[track])})", "", "| Model | Pass rate | Range | Passed every run | Ran away | Median time | First answer word | Thinking tokens | Tokens a second |", "|---|---|---|---|---|---|---|---|---|"]
        for n, s in sorted(got, key=lambda x: -x[1]["rate"]):
            L += [f"| {n} | {pct(s['rate'])} | {pct(s['lo'])} to {pct(s['hi'])} | {s['solid']} of {s['cases']} | {s['ran_away']} of {s['runs']} | {s['secs']:.1f} s | {s['ttfa']:.1f} s | {'about ' if s['guess'] and s['think'] else ''}{s['think']:.0f} | {f'{s['tps']:.0f}' if s['tps'] else ''} |"]
        L += [""]
    L += ["## Cases won and lost", ""]
    for preset, inc, name, v in compared:
        L += [f"### {preset}: {name} against {inc}", "", f"- Worse on {len(v['worse'])}: {'; '.join(v['worse']) or 'none'}", f"- Better on {len(v['better'])}: {'; '.join(v['better']) or 'none'}",
              f"- One run apart, not counted: {'; '.join(v['close']) or 'none'}", f"- The same: {v['same']}", f"- Chance of an overall gap this large between equal models: {v['p']:.2f}", ""]
        if (v["worse"] or v["close"]) and name in cfg["targets"]:
            ids = ",".join(x.split("-")[0] for x in v["worse"] + v["close"])
            if len(ids) < 200:
                L += [f"To settle the doubtful ones, run them nine times: `python3 probe/arena/run.py --target {inc},{name} --case {ids} --runs 9`", ""]
        if v["stale"]:
            L += [f"- Left out, because the two were shown different versions of the case: {', '.join(v['stale'])}", ""]
        if v["uneven"]:
            L += [f"- Compared on the fewer of the two run counts: {', '.join(v['uneven'])}", ""]
    L += ["## Failures worth reading", "", "Read these before trusting a count. Full replies are in results/<target>/rows.jsonl, and agent diffs in results/<target>/agent/.", ""]
    for n, t in targets.items():
        bad = [(cid, r) for cid, c in sorted(t.items()) for r in c["rows"] if r["verdict"] != "pass"]
        seen, shown = set(), 0
        for cid, r in bad:
            if cid not in seen and shown < 25:
                seen.add(cid)
                shown += 1
                L += [f"- {n}, {cid}, run {r['run'] + 1}: {r['verdict'].replace('_', ' ')}. {' '.join(r['why'].replace('|', '/').split())[:180]}"]
    L += ["", "## The judge", ""]
    _, jr = judge.load(out)
    good, asked, per = judge.accuracy(jr)
    if not asked:
        L += ["The judge has not been run, so nothing here speaks to how clear the writing is. Run `run.py --judge`."]
    else:
        L += [f"Given pairs with a known better answer, {next(iter(jr.values()))['model']} picked the better one {good} of {asked} times (" + ", ".join(f"{d} {a} of {b}" for d, (a, b) in per.items()) + ")."]
        if good / asked < judge.PASS_MARK:
            L += ["", "**That is under 80%, so the prose comparison cannot be used.** The key-fact scores in the prose track above are code and still stand."]
        else:
            L += ["", "| Pair | On | First wins | Second wins | Ties | Changed with the order |", "|---|---|---|---|---|---|"]
            pairs = sorted({tuple(r["pair"]) for r in jr.values() if r["kind"] == "models"})
            for p in pairs:
                mine = [r for r in jr.values() if r["kind"] == "models" and tuple(r["pair"]) == p]
                for d in judge.DIMS:
                    k = [r[d] for r in mine]
                    L += [f"| {p[0]} against {p[1]} | {d} | {k.count('A')} | {k.count('B')} | {k.count('tie')} | {sum(r[d + '_flipped'] for r in mine)} |"]
            if not pairs:
                L += ["", "No pair of models has been judged yet."]
    L += ["", "## What this cannot tell", ""]
    everyone = [cid for cid in set.intersection(*[set(t) for t in targets.values()]) if all(t[cid]["pass"] == t[cid]["n"] for t in targets.values())] if len(targets) > 1 else []
    if everyone:
        L += [f"- {len(everyone)} cases were passed by every model on every run, so they separate nobody: {', '.join(sorted(everyone))}."]
    twins = sorted({f"{n} {cid}" for n, t in targets.items() for cid, c in t.items() if c["n"] > 1 and c["rows"][0]["track"] not in ("agent", "delegate", "quick", "longctx") and len({str(r["reply"]) for r in c["rows"]}) == 1 and len(str(c["rows"][0]["reply"])) > 80})
    if twins:
        L += [f"- {len(twins)} long answers came back word for word the same in every run, so those repeats are one run and not three: {', '.join(twins[:8])}{' and more' if len(twins) > 8 else ''}."]
    short = {n: sum(1 for c in t.values() if c["n"] < run.RUNS) for n, t in targets.items()}
    if any(short.values()):
        L += ["- Some cases have fewer than three runs: " + ", ".join(f"{n} {k}" for n, k in short.items() if k) + "."]
    lost = {n: sum(r["verdict"] == "error" for r in run.read_rows(run.rows_path(n, out)).values()) for n in targets}
    if any(lost.values()):
        L += ["- Calls that never reached the model are left out, not counted against it: " + ", ".join(f"{n} {k}" for n, k in lost.items() if k) + ". Run the target again to fill them."]
    refused = sorted({n for n, t in targets.items() for c in t.values() for r in c["rows"] if r.get("schema_refused")})
    if refused:
        L += [f"- The server for {', '.join(refused)} refused a JSON schema, so the schema was only in the prompt there."]
    L += ["- Three runs of a case tell a reliable task from a lucky one only roughly: a task that works two times in three passes all three runs 30% of the time.",
          "- The agent tasks are small repositories, minutes each. They do not show how a model holds up over hours in a large one.",
          "- Everything is invented and in English. Speech, images and your own files are not covered. Vision has its own eval, probe/vision.",
          "- Speeds hold for this Mac, this engine and the settings in targets.toml, with nothing else loaded.", ""]
    return "\n".join(L)


def main(cfg, out=None):
    text = build(cfg, out)
    path = Path(out) / "REPORT.md" if out else run.HERE / "REPORT.md"
    path.write_text(text)
    print(text.split("## By track")[0].strip())
    print(f"\nfull report: {path}")
    return 0
