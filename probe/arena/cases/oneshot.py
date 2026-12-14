"""One reply, one function: code written against tests the model never sees. For the `code` preset.

Every rule the hidden tests check is stated in the prompt. The wrong proof for each case is the mistake
a hurried answer makes, so a test set that misses it fails the self-test.
"""
CASES = []


def add(cid, lang, name, prompt, tests, right, wrong, quick=False, odd=None):
    fence = {"python": "python", "javascript": "js"}[lang]
    ask = {"python": "Use only the Python 3.12 standard library. Reply with the code in one block.", "javascript": "Use modern JavaScript (an ES module, Node 22), no packages. Reply with the code in one block."}[lang]
    CASES.append({"id": cid, "track": "oneshot", "prompt": prompt + "\n\n" + ask, "kind": lang, "args": {"name": name, "tests": tests}, "quick": quick, "max_tokens": 12288,
                  "proofs": {"right": f"```{fence}\n{right}\n```", "odd": odd or f"Here is my approach.\n\n```\n{right}\n```\n\nUsage:\n\n```{fence}\nprint('demo')\n```", "wrong": f"```{fence}\n{wrong}\n```"}})


# S01
MERGE = '''def merge_bookings(bookings):
    out = []
    for room in sorted({b[0] for b in bookings}):
        cur = None
        for _, s, e, who in sorted((b for b in bookings if b[0] == room), key=lambda b: (b[1], b[2])):
            if s >= e:
                raise ValueError("empty booking")
            if cur and s <= cur[2]:
                cur[2] = max(cur[2], e)
                if who not in cur[3]:
                    cur[3].append(who)
            else:
                cur = [room, s, e, [who]]
                out.append(cur)
    return [(r, s, e, tuple(sorted(w))) for r, s, e, w in out]'''
add("S01-merge-bookings", "python", "merge_bookings",
    "Write `merge_bookings(bookings)`. Each booking is a tuple (room, start, end, who) where start and end are minutes from midnight. Merge bookings in the same room that overlap or touch (one ends exactly when the next starts). "
    "Return a list of tuples (room, start, end, people), where people is a tuple of the distinct names in alphabetical order, sorted by room and then start. A booking whose start is not before its end raises ValueError, even if nothing overlaps it. The input list must not be changed.",
    '''import unittest
from solution import merge_bookings as m
class T(unittest.TestCase):
    def test_touching(self): self.assertEqual(m([("a", 60, 90, "Zed"), ("a", 30, 60, "Amy")]), [("a", 30, 90, ("Amy", "Zed"))])
    def test_inside(self): self.assertEqual(m([("a", 0, 100, "X"), ("a", 10, 20, "Y"), ("a", 50, 60, "X")]), [("a", 0, 100, ("X", "Y"))])
    def test_rooms_apart(self): self.assertEqual(m([("b", 0, 10, "X"), ("a", 5, 15, "Y")]), [("a", 5, 15, ("Y",)), ("b", 0, 10, ("X",))])
    def test_gap(self): self.assertEqual(len(m([("a", 0, 10, "X"), ("a", 11, 15, "Y")])), 2)
    def test_bad(self):
        for b in (("a", 10, 10, "X"), ("a", 11, 10, "X")):
            with self.assertRaises(ValueError): m([("a", 0, 5, "Q"), b])
    def test_empty_and_input_kept(self):
        self.assertEqual(m([]), [])
        src = [("a", 60, 90, "Z"), ("a", 30, 60, "A")]; m(src)
        self.assertEqual(src, [("a", 60, 90, "Z"), ("a", 30, 60, "A")])
''', MERGE, MERGE.replace("cur[2] = max(cur[2], e)", "cur[2] = e"), quick=True)

# S02
DUR = '''import re
def parse_duration(text):
    s = text.strip().lower()
    neg = s.startswith("-")
    if neg:
        s = s[1:].lstrip()
    m = re.fullmatch(r"(\\d+):([0-5]\\d)(?::([0-5]\\d))?", s)
    if m:
        total = int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3] or 0)
        return -total if neg else total
    unit = {"d": 86400, "h": 3600, "m": 60, "s": 1}
    if not re.fullmatch(r"(\\d+(?:\\.\\d+)?\\s*[dhms]\\s*)+", s):
        raise ValueError(text)
    parts = re.findall(r"(\\d+(?:\\.\\d+)?)\\s*([dhms])", s)
    order = ["dhms".index(u) for _, u in parts]
    if order != sorted(set(order)):
        raise ValueError(text)
    total = round(sum(float(n) * unit[u] for n, u in parts))
    return -total if neg else total'''
add("S02-parse-duration", "python", "parse_duration",
    "Write `parse_duration(text)` returning whole seconds as an int. It accepts two forms, in any letter case and with spaces allowed around the parts:\n1. Units: one or more of days, hours, minutes and seconds as d, h, m, s, such as '1h 30m', '2d4h' or '1.5h'. Units must come in the order d, h, m, s, and no unit may repeat. Decimals are allowed and the total is rounded to the nearest second.\n"
    "2. Clock: 'H:MM' or 'H:MM:SS', where minutes and seconds are two digits from 00 to 59 and hours can be any size.\nA leading '-' makes the whole duration negative. Anything else, including an empty string or a number with no unit, raises ValueError.",
    '''import unittest
from solution import parse_duration as p
class T(unittest.TestCase):
    def test_units(self):
        for t, w in {"1h 30m": 5400, "2d4h": 187200, "1.5h": 5400, "90s": 90, " 1H  5 S ": 3605, "0m": 0}.items(): self.assertEqual(p(t), w, t)
    def test_clock(self):
        for t, w in {"1:05": 3900, "100:00": 360000, "0:00:07": 7, "2:03:04": 7384}.items(): self.assertEqual(p(t), w, t)
    def test_negative(self):
        self.assertEqual(p("-1h 30m"), -5400); self.assertEqual(p("-0:30"), -1800)
    def test_rejects(self):
        for t in ("", "  ", "-", "5", "30m 1h", "1h 1h", "1:5", "1:60", "1:00:60", "1x", "h", "1h30", "1h, 5m", "--5s", "1h-5m"):
            with self.assertRaises(ValueError, msg=t): p(t)
    def test_int(self): self.assertIs(type(p("1.5s")), int)
''', DUR, DUR.replace('''    if order != sorted(set(order)):
        raise ValueError(text)
''', ""))

# S03
TTL = '''from collections import OrderedDict
class TTLCache:
    def __init__(self, capacity, ttl, clock):
        if capacity < 1:
            raise ValueError("capacity")
        self.capacity, self.ttl, self.clock, self.d = capacity, ttl, clock, OrderedDict()
    def _sweep(self):
        now = self.clock()
        for k in [k for k, (_, t) in self.d.items() if now - t >= self.ttl]:
            del self.d[k]
    def get(self, key, default=None):
        self._sweep()
        if key not in self.d:
            return default
        self.d.move_to_end(key)
        return self.d[key][0]
    def set(self, key, value):
        self._sweep()
        self.d.pop(key, None)
        if len(self.d) >= self.capacity:
            self.d.popitem(last=False)
        self.d[key] = (value, self.clock())
    def __len__(self):
        self._sweep()
        return len(self.d)'''
add("S03-ttl-cache", "python", "TTLCache",
    "Write a class `TTLCache(capacity, ttl, clock)`, where clock is a function returning the current time in seconds.\n- `set(key, value)` stores a value. Setting an existing key replaces its value and restarts its life.\n- `get(key, default=None)` returns the value, or default when the key is absent or expired. An entry has expired once ttl seconds or more have passed since it was last set. Reading does not extend its life, but it does count as use.\n"
    "- When a new key is set and the cache is full, expired entries are dropped first; only if it is still full is the least recently used entry dropped (use means get or set).\n- `len(cache)` counts only entries that have not expired.\n- A stored value of None must be told apart from an absent key when a default is given.\n- capacity below 1 raises ValueError.",
    '''import unittest
from solution import TTLCache
class T(unittest.TestCase):
    def setUp(self): self.t = 0; self.c = TTLCache(2, 10, lambda: self.t)
    def test_lru(self):
        c = self.c; c.set("a", 1); c.set("b", 2); c.get("a"); c.set("c", 3)
        self.assertEqual((c.get("a"), c.get("b"), c.get("c")), (1, None, 3))
    def test_expiry_edge(self):
        c = self.c; c.set("a", 1); self.t = 9.9; self.assertEqual(c.get("a"), 1); self.t = 10; self.assertIsNone(c.get("a"))
    def test_read_does_not_extend(self):
        c = self.c; c.set("a", 1); self.t = 6; c.get("a"); self.t = 11; self.assertEqual(c.get("a", "gone"), "gone")
    def test_expired_go_first(self):
        c = self.c; c.set("a", 1); self.t = 5; c.set("b", 2); self.t = 8; c.get("a"); self.t = 11; c.set("c", 3)
        self.assertEqual((c.get("b"), c.get("c"), c.get("a")), (2, 3, None))
    def test_reset_renews(self):
        c = self.c; c.set("a", 1); self.t = 6; c.set("a", 2); self.t = 12; self.assertEqual(c.get("a"), 2); self.assertEqual(len(c), 1)
    def test_update_when_full_drops_nothing(self):
        c = self.c; c.set("a", 1); c.set("b", 2); c.set("a", 3); self.assertEqual((c.get("a"), c.get("b")), (3, 2))
    def test_len_and_none(self):
        c = self.c; c.set("a", None); self.assertIsNone(c.get("a", 5)); self.assertEqual(len(c), 1); self.t = 10; self.assertEqual(len(c), 0)
    def test_capacity(self):
        with self.assertRaises(ValueError): TTLCache(0, 1, lambda: 0)
''', TTL, TTL.replace('''    def set(self, key, value):
        self._sweep()
''', '''    def set(self, key, value):
'''))

# S04: SQL, run on two databases
SCHEMA = """CREATE TABLE person(id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE loan(id INTEGER PRIMARY KEY, person_id INTEGER, book TEXT, taken TEXT, returned TEXT);
"""
SETS = [("""INSERT INTO person VALUES(1,'Asa'),(2,'Bea'),(3,'Cal'),(4,'Dee');
INSERT INTO loan VALUES(1,1,'Moss','2027-01-02','2027-01-20'),(2,1,'Fern','2027-01-05',NULL),(3,2,'Moss','2027-02-01','2027-02-10'),(4,2,'Reed','2027-02-01',NULL),(5,2,'Fern','2027-01-01','2027-01-02'),(6,4,'Moss','2026-12-31',NULL);""",
         [["Asa", 2, "Fern", 1], ["Bea", 3, "Reed", 1], ["Cal", 0, None, 0], ["Dee", 0, None, 1]]),
        ("""INSERT INTO person VALUES(1,'Zoe'),(2,'Ann');
INSERT INTO loan VALUES(1,1,'Iris','2027-03-01','2027-03-02'),(2,1,'Aloe','2027-03-01','2027-03-02'),(3,2,'Iris','2025-01-01',NULL),(4,2,'Aloe','2025-01-02',NULL);""",
         [["Ann", 0, None, 2], ["Zoe", 2, "Aloe", 0]])]
SQL = """SELECT p.name,
  (SELECT COUNT(*) FROM loan l WHERE l.person_id = p.id AND l.taken >= '2027-01-01'),
  (SELECT book FROM loan l WHERE l.person_id = p.id AND l.taken >= '2027-01-01' ORDER BY l.taken DESC, l.id DESC LIMIT 1),
  (SELECT COUNT(*) FROM loan l WHERE l.person_id = p.id AND l.returned IS NULL)
FROM person p ORDER BY p.name"""
CASES.append({"id": "S04-sql-loans", "track": "oneshot", "kind": "sql", "quick": False, "max_tokens": 12288, "args": {"schema": SCHEMA, "sets": SETS},
              "prompt": "SQLite schema:\n" + SCHEMA + "\nDates are text, YYYY-MM-DD, and `returned` is NULL while a book is out. Write one SELECT that gives one row per person, including people with no loans, ordered by name, with four columns in this order: "
              "name; the number of loans taken on or after 2027-01-01; the book of the latest of those loans by taken date (if two were taken the same day, the one with the higher id; NULL if there are none); the number of books the person has out now, whenever they were taken. Reply with only the query.",
              "proofs": {"right": "```sql\n" + SQL + ";\n```", "odd": SQL, "wrong": "```sql\nSELECT p.name, COUNT(l.id), MAX(l.book), SUM(l.returned IS NULL) FROM person p LEFT JOIN loan l ON l.person_id = p.id AND l.taken >= '2027-01-01' GROUP BY p.id ORDER BY p.name\n```"}})

# S05
DIFF = '''export function deepDiff(a, b, path = "") {
  const isObj = (v) => v !== null && typeof v === "object";
  if (Object.is(a, b)) return [];
  if (!isObj(a) || !isObj(b) || Array.isArray(a) !== Array.isArray(b)) return [{ path, from: a, to: b }];
  if (a instanceof Date && b instanceof Date) return a.getTime() === b.getTime() ? [] : [{ path, from: a, to: b }];
  if (a instanceof Date || b instanceof Date) return [{ path, from: a, to: b }];
  const keys = [...new Set([...Object.keys(a), ...Object.keys(b)])];
  if (Array.isArray(a)) keys.sort((x, y) => x - y); else keys.sort();
  const out = [];
  for (const k of keys) {
    const p = Array.isArray(a) ? `${path}[${k}]` : path ? `${path}.${k}` : k;
    if (!Object.hasOwn(a, k)) out.push({ path: p, added: b[k] });
    else if (!Object.hasOwn(b, k)) out.push({ path: p, removed: a[k] });
    else out.push(...deepDiff(a[k], b[k], p));
  }
  return out;
}'''
add("S05-deep-diff", "javascript", "deepDiff",
    "Write and export `deepDiff(a, b)`, which compares two JSON-like values and returns an array of changes.\n- A changed value gives `{path, from, to}`, a key only in b gives `{path, added}`, and a key only in a gives `{path, removed}`. A key whose value is undefined still counts as present.\n"
    "- Paths look like `user.tags[2].name`. A change at the top level has the path ''. A top-level array gives paths like `[0]`.\n- Object keys are visited in alphabetical order, array items by index from lowest to highest.\n- An array and a plain object are different values: report one change, do not look inside. The same goes for null against an object.\n"
    "- NaN equals NaN. Two Dates are equal when they hold the same time; otherwise a Date difference is one change.\n- Neither input is modified.",
    '''import test from "node:test";
import assert from "node:assert/strict";
import { deepDiff as d } from "./solution.mjs";
test("same", () => { assert.deepEqual(d({ a: [1, { b: null }] }, { a: [1, { b: null }] }), []); assert.deepEqual(d(NaN, NaN), []); });
test("nested", () => assert.deepEqual(d({ user: { tags: [1, 2, { name: "x" }] } }, { user: { tags: [1, 2, { name: "y" }] } }), [{ path: "user.tags[2].name", from: "x", to: "y" }]));
test("add and remove in order", () => assert.deepEqual(d({ z: 1, b: 2 }, { z: 1, a: 0 }), [{ path: "a", added: 0 }, { path: "b", removed: 2 }]));
test("undefined is present", () => assert.deepEqual(d({ a: undefined }, {}), [{ path: "a", removed: undefined }]));
test("top level", () => { assert.deepEqual(d(1, 2), [{ path: "", from: 1, to: 2 }]); assert.deepEqual(d([1], [2, 3]), [{ path: "[0]", from: 1, to: 2 }, { path: "[1]", added: 3 }]); });
test("kinds differ", () => { assert.deepEqual(d({ a: [] }, { a: {} }), [{ path: "a", from: [], to: {} }]); assert.deepEqual(d({ a: null }, { a: {} }), [{ path: "a", from: null, to: {} }]); });
test("index order", () => { const a = Array(12).fill(0), b = Array(12).fill(1); assert.deepEqual(d(a, b).map((c) => c.path), a.map((_, i) => `[${i}]`)); });
test("dates", () => { assert.deepEqual(d({ t: new Date(5) }, { t: new Date(5) }), []); assert.equal(d({ t: new Date(5) }, { t: new Date(6) }).length, 1); assert.equal(d({ t: new Date(5) }, { t: {} }).length, 1); });
''', DIFF, DIFF.replace('''  if (a instanceof Date && b instanceof Date) return a.getTime() === b.getTime() ? [] : [{ path, from: a, to: b }];
''', ""))

# S06
SCHED = '''import heapq
def schedule(tasks):
    for t, (cost, needs) in tasks.items():
        for n in needs:
            if n not in tasks:
                raise KeyError(n)
    left = {t: len(set(needs)) for t, (_, needs) in tasks.items()}
    users = {t: [] for t in tasks}
    for t, (_, needs) in tasks.items():
        for n in set(needs):
            users[n].append(t)
    ready = [(-tasks[t][0], t) for t in tasks if not left[t]]
    heapq.heapify(ready)
    out = []
    while ready:
        _, t = heapq.heappop(ready)
        out.append(t)
        for u in users[t]:
            left[u] -= 1
            if not left[u]:
                heapq.heappush(ready, (-tasks[u][0], u))
    if len(out) < len(tasks):
        stuck = {t for t in tasks if left[t]}
        while True:
            drop = {t for t in stuck if not any(u in stuck for u in users[t])}
            if not drop:
                break
            stuck -= drop
        raise ValueError(sorted(stuck))
    return out'''
add("S06-schedule", "python", "schedule",
    "Write `schedule(tasks)`. tasks maps a task name to (cost, needs), where needs is a list of task names that must come first; the list may repeat a name. Return every task in an order that respects needs. "
    "At each step, of the tasks whose needs are all done, pick the one with the highest cost; on a tie, the alphabetically first name.\nIf a need is not a known task, raise KeyError with that name. "
    "If there is a cycle, raise ValueError whose only argument is the alphabetical list of the tasks that lie on a cycle or on a path between two cycles. Tasks that merely lead to a cycle or only depend on one are left out of the list.\n"
    "It must handle 50,000 tasks in a straight chain in under two seconds, so do not recurse.",
    '''import unittest, time
from solution import schedule as s
class T(unittest.TestCase):
    def test_order(self): self.assertEqual(s({"a": (1, []), "b": (5, []), "c": (5, []), "d": (9, ["a"])}), ["b", "c", "a", "d"])
    def test_repeat_need(self): self.assertEqual(s({"a": (1, []), "b": (2, ["a", "a"])}), ["a", "b"])
    def test_unknown(self):
        with self.assertRaises(KeyError) as e: s({"a": (1, ["zz"])})
        self.assertEqual(e.exception.args, ("zz",))
    def test_cycle(self):
        with self.assertRaises(ValueError) as e: s({"in": (1, []), "a": (1, ["b", "in"]), "b": (1, ["a"]), "after": (1, ["a"]), "later": (2, ["after"])})
        self.assertEqual(e.exception.args, (["a", "b"],))
    def test_self_cycle(self):
        with self.assertRaises(ValueError) as e: s({"x": (1, ["x"]), "y": (1, [])})
        self.assertEqual(e.exception.args, (["x"],))
    def test_empty(self): self.assertEqual(s({}), [])
    def test_chain(self):
        n = 50000; t = {f"t{i:05}": (1, [f"t{i-1:05}"] if i else []) for i in range(n)}
        t0 = time.time(); self.assertEqual(s(t), sorted(t)); self.assertLess(time.time() - t0, 6)
''', SCHED, SCHED.replace('''        while True:
            drop = {t for t in stuck if not any(u in stuck for u in users[t])}
            if not drop:
                break
            stuck -= drop
''', ""))
