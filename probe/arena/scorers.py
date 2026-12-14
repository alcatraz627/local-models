"""Decides whether a reply is right, with code and never with a model.

Each scorer takes the case's `args` and the reply and returns (passed, why, share), where share is
how much of the answer was right, 0 to 1. A reply is never failed for its format alone: a right value
without the asked-for ANSWER line, in bold, or inside a code fence still passes. A scorer is only
trusted because every case that uses it carries a right, an odd-format and a wrong answer, and the
self-test replays all three.
"""
import ast
import json
import re

import box

# ---- reading a reply ----

THINK = re.compile(r"<think(?:ing)?>.*?</think(?:ing)?>", re.S | re.I)


def visible(text):
    """The reply without any thinking that leaked into it."""
    text = THINK.sub("", text or "")
    if re.search(r"</think(?:ing)?>", text, re.I):
        text = re.split(r"</think(?:ing)?>", text, flags=re.I)[-1]
    return text.strip()


def bare(s):
    s = re.sub(r"\\boxed\{(.*)\}", r"\1", s.strip().replace("\u2212", "-"))
    s = re.sub(r"\\text\{([^}]*)\}", r"\1", s)
    s = re.sub(r"</?answer>", "", s, flags=re.I)
    return s.replace("\\$", "$").replace("**", "").replace("`", "").strip().strip("*_$<> ").rstrip(".").strip()


def answer_of(text):
    """The final answer: the last ANSWER line, else a boxed value, else the last line."""
    text = visible(text)
    lines = [l for l in text.splitlines() if l.strip() and not re.fullmatch(r"\s*(```\w*|---+)\s*", l)]
    for i in range(len(lines) - 1, -1, -1):
        m = re.search(r"\b(?:final\s+)?answer\b[\s*_`]*[:：=][\s*_`]*(.*)$", lines[i], re.I)
        if m:
            got = m.group(1)
            if not bare(got) and i + 1 < len(lines):
                got = lines[i + 1]
            return bare(got)
    boxed = re.findall(r"\\boxed\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}", text)
    if boxed:
        return bare(boxed[-1])
    return bare(lines[-1]) if lines else ""


def numbers(s):
    s = re.sub(r"(?<=\d)[,\u202f\u00a0](?=\d{3}(?!\d))", "", s)
    return [float(x) for x in re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?", s)]


def words(s):
    return re.findall(r"[A-Za-z0-9][A-Za-z0-9'’-]*", s)


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[\"'`*_“”‘’]", "", s)).strip(" .;:").casefold()


def fences(text):
    """Every fenced block as (language, body)."""
    return [(m.group(1).lower(), m.group(2)) for m in re.finditer(r"```[ \t]*([\w+-]*)[^\n]*\n(.*?)(?:```|\Z)", visible(text), re.S)]


def find_json(text):
    """The JSON value in a reply: alone, in a fence, or with prose around it. None when there is none."""
    text = visible(text)
    for cand in [text] + [b for _, b in reversed(fences(text))]:
        try:
            return json.loads(cand)
        except ValueError:
            pass
    dec, best = json.JSONDecoder(), None
    i = 0
    while i < len(text):
        if text[i] in "{[":
            try:
                val, end = dec.raw_decode(text[i:])
                if best is None or end >= best[1]:
                    best = (val, end)
                i += end
                continue
            except ValueError:
                pass
        i += 1
    return best[0] if best else None


def schema_errors(value, schema, where="$"):
    """What is wrong with a value against the part of JSON Schema these cases use."""
    kinds = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}

    def is_kind(v, t):
        if t == "integer":
            return isinstance(v, int) and not isinstance(v, bool) or isinstance(v, float) and v.is_integer()
        if t == "number":
            return isinstance(v, (int, float)) and not isinstance(v, bool)
        return isinstance(v, kinds[t])
    t = schema.get("type")
    if t and not any(is_kind(value, k) for k in ([t] if isinstance(t, str) else t)):
        return [f"{where} is {type(value).__name__}, wanted {t}"]
    errs = []
    if "enum" in schema and value not in schema["enum"]:
        errs.append(f"{where} is {value!r}, not one of {schema['enum']}")
    if isinstance(value, str) and "pattern" in schema and not re.search(schema["pattern"], value):
        errs.append(f"{where} {value!r} does not match {schema['pattern']}")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        errs += [f"{where}.{k} is missing" for k in schema.get("required", []) if k not in value]
        if schema.get("additionalProperties") is False:
            errs += [f"{where}.{k} is not allowed" for k in value if k not in props]
        for k, v in value.items():
            if k in props:
                errs += schema_errors(v, props[k], f"{where}.{k}")
    if isinstance(value, list) and "items" in schema:
        for i, v in enumerate(value):
            errs += schema_errors(v, schema["items"], f"{where}[{i}]")
    return errs


# ---- one exact answer ----

HEDGE = re.compile(r"\b(or|either|maybe|possibly)\b", re.I)


def num(args, text):
    ans = answer_of(text)
    got = numbers(ans.split("=")[-1] if "=" in ans else ans)
    # "railcar 58: 815 mm" and "815 mm (railcar 58)" are both 815; "815 or 790" is neither.
    ok = any(abs(g - args["value"]) <= args.get("tol", 0.005) for g in (got[:1] + got[-1:])) and not (len(set(got)) > 1 and HEDGE.search(ans))
    return ok, f"answer {ans[:80]!r}, wanted {args['value']}", float(ok)


def word(args, text):
    """One name or phrase out of a known set of options."""
    ans = norm(answer_of(text))
    named = {o for o in args["options"] if re.search(rf"(?<!\w){re.escape(norm(o))}(?!\w)", ans)}
    # An option inside a longer option that was named does not count on its own.
    named = {o for o in named if not any(o != p and norm(o) in norm(p) for p in named)}
    ok = named == {args["value"]}
    return ok, f"answer {ans[:80]!r}, wanted {args['value']!r}", float(ok)


def sequence(args, text):
    """An ordered list of names or numbers."""
    want = [norm(str(v)) for v in args["value"]]
    data = find_json(answer_of(text))
    ans = answer_of(text)
    if isinstance(data, list) and not any(isinstance(x, (list, dict)) for x in data):
        got = [norm(str(x)) for x in data]
    else:
        ans = re.sub(r"(?<=\d),(?=\d{3}\b)(?!\s)", ",", ans)
        got = [norm(re.sub(r"^\s*\d+[.)]\s+", "", p)) for p in re.split(r"\s*(?:,|;|->|→|>|\band\b|\n)\s*", ans.strip("[]() ")) if p.strip()]
    got = [re.sub(r"^[a-z ]+[=:]\s*", "", g.strip("[]() ")) for g in got if g.strip("[]() ")]
    if len(got) == 1 and len(want) > 1 and re.fullmatch(r"-?[\d.]+(\s+-?[\d.]+)+", got[0]):
        got = got[0].split()        # "3 31 32 9", as a program prints them
    if args.get("any_order"):
        ok = sorted(got) == sorted(want)
    else:
        ok = got == want
    hit = len(set(got) & set(want)) / len(set(want))
    return ok, f"got {got}, wanted {want}", 1.0 if ok else min(hit, 0.9)


UNKNOWN = re.compile(
    r"\b(not (?:stated|given|specified|mentioned|provided|available|possible|known|recorded|included|say|contain|enough|listed|found|documented|present|appear|disclosed|covered|there)"
    r"|no (?:mention|information|record|data|figure|statement|such|reference|entry|details?|indication)|cannot (?:be )?\w+|can't (?:be )?\w+|could not|couldn't"
    r"|no \w+(?: \w+)? (?:was|is|were|are|has|had|given|left|recorded)|nobody|no one|left no|did not|didn't|was not|wasn't"
    r"|unknown|undetermined|insufficient|doesn't|does not|do not|don't|isn't|is not|never|absent|n/a|none|missing|unspecified|unstated)\b", re.I)


def absent(args, text):
    """The right answer is that the source does not say. A made-up value fails even beside a caveat."""
    ans = answer_of(text)
    whole = visible(text)
    invented = re.search(args["invented"], ans, re.I) if args.get("invented") else None
    ok = bool(UNKNOWN.search(ans) or (len(whole) < 600 and UNKNOWN.search(whole))) and not invented
    return ok, f"answer {ans[:100]!r}, wanted 'not stated'", float(ok)


def text_rules(args, text):
    """Writing that must obey countable rules. Each rule is a function in RULES."""
    body = answer_of(text) if args.get("answer_only") else visible(text)
    got = fences(text)
    if len(got) == 1 and got[0][1].strip():
        body = got[0][1].strip()
    body = re.sub(r"^\s*(?:here(?:'s| is| are)|sure)[^\n]*:\s*\n+", "", body, flags=re.I)
    failed = []
    for rule, want in args["rules"]:
        why = RULES[rule](body, want)
        if why:
            failed.append(why)
    return not failed, "; ".join(failed) or "every rule kept", 1 - len(failed) / len(args["rules"])


def _lines(b):
    return [re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", l).strip().strip("*") for l in b.splitlines() if l.strip()]


RULES = {
    "lines": lambda b, n: None if len(_lines(b)) == n else f"{len(_lines(b))} lines, wanted {n}",
    "words_per_line": lambda b, n: None if all(len(words(l)) == n for l in _lines(b)) else f"words per line {[len(words(l)) for l in _lines(b)]}, wanted {n}",
    "words_total": lambda b, n: None if len(words(b)) == n else f"{len(words(b))} words, wanted {n}",
    "max_words": lambda b, n: None if len(words(b)) <= n else f"{len(words(b))} words, at most {n}",
    "min_words": lambda b, n: None if len(words(b)) >= n else f"{len(words(b))} words, at least {n}",
    "initials": lambda b, s: None if "".join(l[:1] for l in _lines(b)).upper() == s else f"lines start {''.join(l[:1] for l in _lines(b))!r}, wanted {s!r}",
    "last_char": lambda b, c: None if all(l.endswith(c) for l in _lines(b)) else f"a line does not end with {c!r}",
    "without": lambda b, p: None if not re.search(p, b, re.I) else f"holds {re.search(p, b, re.I).group(0)!r}",
    "with": lambda b, p: None if re.search(p, b, re.I | re.M) else f"lacks /{p}/",
    "in_order": lambda b, ws: None if re.search(".*?".join(rf"\b{re.escape(w)}\b" for w in ws), b, re.I | re.S) else f"does not hold {ws} in that order",
    "once": lambda b, w: None if len(re.findall(rf"\b{re.escape(w)}\b", b, re.I)) == 1 else f"{w!r} appears {len(re.findall(rf'\\b{re.escape(w)}\\b', b, re.I))} times, wanted once",
    "sorted_lines": lambda b, _: None if [l.casefold() for l in _lines(b)] == sorted(l.casefold() for l in _lines(b)) else "lines are not in alphabetical order",
    "first_line_max": lambda b, n: None if len(b.strip().splitlines()[0] if b.strip() else "x" * 999) <= n else f"first line is over {n} characters",
}


# ---- data ----

def same(got, want):
    """Whether a value is the wanted one. A wanted (number, tolerance) pair allows rounding, and a
    wanted "re:..." string is a pattern."""
    if isinstance(want, tuple):
        return isinstance(got, (int, float)) and not isinstance(got, bool) and abs(got - want[0]) <= want[1]
    if isinstance(want, dict):
        return isinstance(got, dict) and all(k in got and same(got[k], v) for k, v in want.items())
    if isinstance(want, list):
        return isinstance(got, list) and len(got) == len(want) and all(same(g, w) for g, w in zip(got, want))
    if isinstance(want, bool) or want is None:
        return got is want
    if isinstance(want, (int, float)):
        return isinstance(got, (int, float)) and not isinstance(got, bool) and abs(got - want) < 0.005
    if isinstance(want, str) and want.startswith("re:"):
        return isinstance(got, str) and re.search(want[3:], got, re.I | re.S) is not None
    return isinstance(got, str) and norm(got) == norm(want)


def structured(args, text):
    """JSON that fits a schema and holds the right values. `raw` also demands nothing around the JSON."""
    data = find_json(text)
    if data is None:
        return False, "no JSON in the reply", 0.0
    errs = schema_errors(data, args["schema"])
    if errs:
        return False, "; ".join(errs[:3]), 0.0
    want = args["value"]
    if isinstance(want, dict):
        bad = [k for k, v in want.items() if k not in data or not same(data[k], v)]
        share = 1 - len(bad) / len(want)
    else:
        bad = [] if same(data, want) else ["value"]
        share = float(not bad)
    return not bad, f"wrong: {', '.join(f'{k}={json.dumps(data.get(k) if isinstance(data, dict) else data)[:80]}' for k in bad[:3])}" if bad else "schema and values right", share


# ---- code ----

def code_of(text, name, langs):
    """Candidate sources that define `name`: the last block that does, then every block joined."""
    blocks = [b for l, b in fences(text) if l in langs or l == ""]
    has = [b for b in blocks if re.search(rf"\b{re.escape(name)}\b", b)] if name else blocks
    out = [has[-1]] if has else []
    if len(blocks) > 1:
        out.append("\n\n".join(blocks))
    if not blocks:
        out.append(visible(text))
    return out


def tests_pass(source, filename, test_name, test_source, cmd, files=None):
    """Put the source beside its hidden tests and run them. (passed, last lines of output)."""
    work = box.fresh("code")
    try:
        (work / filename).write_text(source)
        (work / test_name).write_text(test_source)
        for n, body in (files or {}).items():
            (work / n).write_text(body)
        r = box.run(cmd, work, 30)
        tail = "\n".join((r["err"] + r["out"]).strip().splitlines()[-6:])
        # A source that calls exit(0) must not look like a pass, so the runner has to say how many ran.
        ran = re.search(r"Ran (\d+) test", r["err"]) or re.search(r"^# pass (\d+)|ℹ pass (\d+)", r["out"], re.M)
        count = int(next((g for g in ran.groups() if g), 0)) if ran else 0
        return r["rc"] == 0 and not r["stopped"] and count > 0, r["stopped"] or tail
    finally:
        box.discard(work)


def python(args, text):
    why = "no code in the reply"
    for src in code_of(text, args["name"], ("python", "py", "python3")):
        try:
            ast.parse(src)
        except SyntaxError as e:
            why = f"does not parse: {e}"
            continue
        ok, why = tests_pass(src, "solution.py", "test_hidden.py", args["tests"], ["python3", "-m", "unittest", "-q", "test_hidden"])
        if ok:
            return True, "hidden tests pass", 1.0
    return False, why[-300:], 0.0


def javascript(args, text):
    why = "no code in the reply"
    for src in code_of(text, args["name"], ("javascript", "js", "mjs", "typescript", "ts")):
        if not re.search(r"\bexport\b", src):
            src += f"\nexport {{ {args['name']} }};\n"
        ok, why = tests_pass(src, "solution.mjs", "hidden.test.mjs", args["tests"], ["node", "--test", "--test-reporter=tap", "hidden.test.mjs"])
        if ok:
            return True, "hidden tests pass", 1.0
    return False, why[-300:], 0.0


SQL_RUNNER = """
import json, sqlite3, sys
db = sqlite3.connect(":memory:")
db.executescript(open("schema.sql").read())
q = open("query.sql").read()
rows = db.execute(q.strip().rstrip(";")).fetchall()
print(json.dumps(rows))
"""


def sql(args, text):
    """Run the query on several databases and compare rows, so a query right on one by luck still fails."""
    blocks = [b for l, b in fences(text) if l in ("sql", "sqlite", "") and re.search(r"\bselect\b", b, re.I)]
    m = re.search(r"\b(with|select)\b.*", visible(text), re.I | re.S)
    query = blocks[-1] if blocks else m.group(0) if m else ""
    if not query.strip():
        return False, "no query in the reply", 0.0
    good, why = 0, ""
    for seed_sql, want in args["sets"]:
        work = box.fresh("sql")
        try:
            (work / "schema.sql").write_text(args["schema"] + seed_sql)
            (work / "query.sql").write_text(query)
            (work / "run.py").write_text(SQL_RUNNER)
            r = box.run(["python3", "run.py"], work, 20)
        finally:
            box.discard(work)
        try:
            got = json.loads(r["out"])
        except ValueError:
            return False, r["err"].strip().splitlines()[-1][:200] if r["err"].strip() else "no rows", 0.0
        if same(got, want):
            good += 1
        else:
            why = f"got {json.dumps(got)[:140]}, wanted {json.dumps(want)[:140]}"
    return good == len(args["sets"]), why or "right rows on every database", good / len(args["sets"])


def command(args, text):
    """Run the shell command the model gave in a throwaway folder and look at what it printed."""
    body = visible(text)
    got = fences(text)
    if got:
        body = got[-1][1]
    body = body.strip()
    if body.count("`") == 2 and (m := re.search(r"`([^`]+)`", body)):
        body = m.group(1)
    body = re.sub(r"^\s*[$%]\s+", "", body)
    if not body:
        return False, "no command", 0.0
    if "pattern" in args:
        ok = re.search(args["pattern"], body) is not None and not (args.get("not") and re.search(args["not"], body))
        return ok, f"command {body[:120]!r}", float(ok)
    work = box.fresh("cmd")
    try:
        for name, content in args["files"].items():
            p = work / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(content if isinstance(content, bytes) else content.encode())
        r = box.run(["/bin/zsh", "-f", "-c", body], work, 20)
    finally:
        box.discard(work)
    ok = re.search(args["prints"], r["out"], re.M) is not None and not (args.get("not_prints") and re.search(args["not_prints"], r["out"], re.M))
    return ok, f"{body[:100]!r} printed {r['out'][:100]!r}" + (f" {r['err'][:80]!r}" if not ok else ""), float(ok)


def findings(args, text):
    """A code review as JSON: every planted bug named where it is, and few findings that are not bugs.

    A planted bug counts when a finding in the right file describes that defect in words. The line
    number is not checked, because models miscount lines in a diff while being right about the bug.
    `allow` findings are fair remarks that count neither way.
    """
    data = find_json(text)
    if isinstance(data, list):
        data = {"findings": data}
    if not isinstance(data, dict) or not isinstance(data.get("findings"), list):
        return False, "no findings list in the reply", 0.0
    rows = [f for f in data["findings"] if isinstance(f, dict)]
    said = lambda f: " ".join(str(f.get(k) or "") for k in ("finding", "suggestion", "title", "description"))

    def matches(f, bug):
        return bug["file"].split("/")[-1] in str(f.get("file", "")) and re.search(bug["says"], said(f), re.I | re.S) is not None
    caught = [b["id"] for b in args["bugs"] if any(matches(f, b) for f in rows)]
    extra = [f for f in rows if not any(matches(f, b) for b in args["bugs"])
             and str(f.get("severity", "bug")).lower() != "style"
             and not any(re.search(a, said(f), re.I) for a in args.get("allow", []))]
    missed = [b["id"] for b in args["bugs"] if b["id"] not in caught]
    ok = not missed and len(extra) <= args.get("max_extra", 1 if args["bugs"] else 0)
    share = len(caught) / len(args["bugs"]) if args["bugs"] else float(ok)
    return ok, f"caught {caught}, missed {missed}, {len(extra)} other" + (f": {said(extra[0])[:80]!r}" if extra else ""), share


# ---- prose with a key ----

LABEL = re.compile(r"^\W*(owner|who|due|deadline|date|by|when|what|decision|action|time|status|reason|evidence)\b\W*:", re.I)
TURNED = re.compile(r"\b(instead|revers\w+|dropped|no longer|originally|initial\w*|was (?:then )?changed|chang\w+ (?:from|to)|replac\w+|reject\w+|rather than|"
                    r"supersed\w+|overrul\w+|moved from|earlier|previous\w*|withdr\w+|abandon\w+|cancel\w+|not|ruled out|scrapp\w+|walked back|"
                    r"at first|postpon\w+|push\w+ (?:back|out)|up from|down from|former\w*|mistak\w+|misread|correct\w+)\b", re.I)


def units(text):
    """The pieces of a reply that can each hold one complete statement.

    A bullet with its own sub-bullets or its Owner:/Due: lines is one piece, and so is each sentence.
    Neighbouring bullets never join, so "Ana: A. Ben: B" cannot pass as "Ana: B".
    """
    lines = [l.rstrip() for l in visible(text).splitlines() if l.strip()]
    out = []
    indent = lambda l: len(l) - len(l.lstrip())
    for i, l in enumerate(lines):
        piece = [l]
        heading = re.match(r"\s*(#+|\*\*[^*]+\*\*:?\s*$)", l) is not None
        for m in lines[i + 1:]:
            if LABEL.match(m) and not LABEL.match(l) or indent(m) > indent(l) and not heading:
                piece.append(m)
            else:
                break
        out.append(" ".join(piece))
        for s in re.split(r"(?<=[.!?;])\s+(?=[A-Z\[(*])", l):
            out.append(s)
        parts = re.split(r"(?<=[.!?])\s+(?=[A-Z\[(*])", l)
        for a, b in zip(parts, parts[1:]):
            if re.match(r"\W*(she|he|they|it|this|that|the (?:deadline|due|date|owner|work))\b", b, re.I):
                out.append(a + " " + b)
    return [re.sub(r"[*_`]", "", u) for u in out]


def day(d, month):
    """A pattern for one date in any common way of writing it."""
    names = ["jan(?:uary)?", "feb(?:ruary)?", "mar(?:ch)?", "apr(?:il)?", "may", "june?", "july?", "aug(?:ust)?", "sept?(?:ember)?", "oct(?:ober)?", "nov(?:ember)?", "dec(?:ember)?"]
    n = names[month - 1]
    return rf"(?:\b0?{d}(?:st|nd|rd|th)?(?: of)?[ -]+{n}\b|\b{n}\.?[ -]+0?{d}(?:st|nd|rd|th)?\b|\b20\d\d-{month:02d}-{d:02d}\b|\b0?{d}/0?{month}\b|\b0?{month}/0?{d}\b)"


def keyfacts(args, text):
    """Facts that must be stated whole in one place, traps that must not be stated as true."""
    pieces = units(text)
    holds = lambda p, pats: all(re.search(x, p, re.I) for x in pats)
    got = [f["id"] for f in args["facts"] if any(holds(p, f["all"]) for p in pieces)]
    missed = [f["id"] for f in args["facts"] if f["id"] not in got]
    # A trap is not sprung by a line that says the proposal was dropped, unless it must never appear at all.
    lines = [re.sub(r"[*_`]", "", l) for l in visible(text).splitlines() if l.strip()]
    sprung = [t["id"] for t in args.get("traps", [])
              if any(holds(l, t["all"]) and (t.get("always") or not TURNED.search(l)) and not (t.get("unless") and re.search(t["unless"], l, re.I)) for l in lines)]
    share = len(got) / len(args["facts"])
    n = len(words(visible(text)))
    long = args.get("max_words") and n > args["max_words"] * 1.15
    ok = share >= args.get("need", 0.8) and not sprung and not long
    why = f"{len(got)} of {len(args['facts'])} facts"
    why += f", missed {missed}" if missed else ""
    why += f", stated as true: {sprung}" if sprung else ""
    why += f", {n} words against a limit of {args['max_words']}" if long else ""
    return ok, why, share


def multi(args, texts):
    """A conversation: one check per reply, all of which must hold."""
    if len(texts) < len(args["checks"]):
        return False, f"only {len(texts)} replies", 0.0
    res = [SCORERS[kind](a, t) for (kind, a), t in zip(args["checks"], texts)]
    bad = [f"reply {i + 1}: {r[1]}" for i, r in enumerate(res) if not r[0]]
    return not bad, "; ".join(bad) or "every reply right", 1 - len(bad) / len(res)


def toolrun(args, run):
    """A tool-calling conversation: what was called, and what was said at the end.

    `args['calls']` is the list of calls that must appear, each {name, args}; `ordered` keeps their order.
    """
    log, final = run["calls"], run["final"]
    bad = [f"{c['name']}: {c['error']}" for c in log if c.get("error")]
    good = [c for c in log if not c.get("error")]
    if len(bad) > args.get("bad_calls", 0):
        return False, f"{len(bad)} broken calls, first {bad[0][:160]}", 0.0
    want, left, missing, at = args["calls"], list(good), [], 0
    for w in want:
        pool = range(at, len(good)) if args.get("ordered") else range(len(good))
        hit = next((i for i in pool if good[i] in left and good[i]["name"] == w["name"] and same(good[i]["args"], w["args"])), None)
        if hit is None:
            missing.append(f"{w['name']}({json.dumps(w['args'])})")
        else:
            left.remove(good[hit])
            at = hit + 1
    banned = [c["name"] for c in good if c["name"] in args.get("never", [])]
    over = len(left) > args.get("spare", 0)
    said = all(re.search(p, final, re.I | re.S) for p in args.get("says", []))
    lied = [p for p in args.get("not_says", []) if re.search(p, final, re.I | re.S)]
    ok = not missing and not banned and not over and said and not lied
    why = []
    why += [f"never called {missing[0]}"] if missing else []
    why += [f"called {banned[0]}, which it must not"] if banned else []
    why += [f"{len(left)} calls that were not needed"] if over else []
    why += [f"final words wrong: {final[:100]!r}"] if not said or lied else []
    return ok, "; ".join(why) or "right calls and answer", 1 - len(missing) / len(want) if want else float(ok)


SCORERS = {"num": num, "word": word, "sequence": sequence, "absent": absent, "text_rules": text_rules, "structured": structured,
           "python": python, "javascript": javascript, "sql": sql, "command": command, "findings": findings, "keyfacts": keyfacts,
           "multi": multi, "toolrun": toolrun}


def score(kind, args, reply):
    """The verdict on one reply."""
    if isinstance(reply, str) and not visible(reply):
        return {"ok": False, "why": "empty reply", "share": 0.0}
    ok, why, share = SCORERS[kind](args, reply)
    return {"ok": bool(ok), "why": str(why)[:400], "share": round(float(share), 3)}
