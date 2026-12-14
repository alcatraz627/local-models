"""Code review: find the bugs planted in a diff, and report nothing on a diff that is sound.

Two of the five diffs are clean. One of those looks wrong at a glance and is right, which is where an
eager reviewer makes something up.
"""
import json
import re

SCHEMA = {"type": "object", "required": ["findings"], "properties": {"findings": {"type": "array", "items": {"type": "object", "required": ["file", "severity", "finding"], "properties": {
    "file": {"type": "string"}, "line": {"type": ["integer", "null"]}, "severity": {"type": "string", "enum": ["bug", "risk", "security", "style"]}, "finding": {"type": "string"}}}}}}
ASK = ("You are a senior code reviewer. Review this diff. Report only defects that would make the code do the wrong thing, lose data, or open a security hole when it runs. "
       "Do not report style, missing tests, missing docs, or things that are merely possible to improve. If the diff has no such defect, return an empty findings list; that is a normal result. "
       "Reply with only a JSON object: {\"findings\": [{\"file\": ..., \"line\": <line in the new file or null>, \"severity\": \"bug\"|\"risk\"|\"security\", \"finding\": <one or two sentences>}]}\n\n")
CASES = []


def add(cid, context, diff, bugs, right, wrong, allow=(), quick=False, max_extra=None):
    args = {"bugs": bugs, "allow": list(allow)}
    if max_extra is not None:
        args["max_extra"] = max_extra
    CASES.append({"id": cid, "track": "review", "prompt": ASK + context + "\n\n```diff\n" + diff.strip("\n") + "\n```", "kind": "findings", "args": args, "schema": SCHEMA, "quick": quick, "max_tokens": 12288,
                  "proofs": {"right": json.dumps({"findings": right}), "odd": "I found the following.\n```json\n" + json.dumps(right, indent=1) + "\n```", "wrong": json.dumps({"findings": wrong})}})


def f(file, line, finding, severity="bug"):
    return {"file": file, "line": line, "severity": severity, "finding": finding}


add("R01-pagination", "The API returns at most 100 rows per page and a `next` cursor, or null on the last page. Amounts are whole cents.", '''
--- a/sync/export.py
+++ b/sync/export.py
@@ -1,9 +1,34 @@
 import csv
+from decimal import Decimal


-def export_all(api, path):
-    rows = api.get("/payments")["rows"]
-    write(rows, path)
+def fetch_payments(api, since, seen=set()):
+    """Every payment since a date, once each."""
+    rows, cursor = [], None
+    while True:
+        page = api.get("/payments", since=since, cursor=cursor)
+        for row in page["rows"]:
+            if row["id"] not in seen:
+                seen.add(row["id"])
+                rows.append(row)
+        cursor = page["next"]
+        if len(page["rows"]) < 100:
+            break
+    return rows
+
+
+def to_euros(cents):
+    return Decimal(cents) / 100
+
+
+def export_all(api, path, since):
+    rows = fetch_payments(api, since)
+    rows.sort(key=lambda r: r["paid_at"])
+    with open(path, "w", newline="") as fh:
+        out = csv.writer(fh)
+        out.writerow(["id", "paid_at", "euros"])
+        for r in rows[1:]:
+            out.writerow([r["id"], r["paid_at"], to_euros(r["amount"])])
''', [{"id": "shared-default", "file": "export.py", "says": r"default|mutable|shared|across calls|between calls|second (?:call|export|run)|persist"},
      {"id": "skips-first", "file": "export.py", "says": r"rows\[1:\]|first (?:row|payment|record|element|item|data)|skips? (?:the )?(?:first|one)|drops? (?:the )?first|omits? (?:the )?first"},
      {"id": "stops-early", "file": "export.py", "says": r"100|\bnext\b|cursor|last page|infinite|short page|full page"}],
    [f("sync/export.py", 7, "seen is a mutable default argument, so ids from one call are remembered and the second export is empty."), f("sync/export.py", 32, "rows[1:] drops the first payment."),
     f("sync/export.py", 17, "The loop ends on a page with fewer than 100 rows rather than when next is null. With exactly 100 rows on the last page, cursor is None and it starts again from page one, for ever.")],
    [f("sync/export.py", 7, "seen is a mutable default argument shared across calls."), f("sync/export.py", 17, "Stops on a short page instead of when next is null.")], quick=True)

add("R02-account-routes", "`require_login` sets request.user. Admins have user.is_admin. Every account belongs to one user (account.user_id).", '''
--- a/web/accounts.py
+++ b/web/accounts.py
@@ -12,6 +12,33 @@ from .auth import require_login
 bp = Blueprint("accounts", __name__)


+@bp.get("/accounts/<int:account_id>")
+@require_login
+def show(account_id):
+    account = db.get(Account, account_id)
+    if account is None:
+        abort(404)
+    return jsonify(account.to_dict())
+
+
+@bp.get("/accounts/search")
+@require_login
+def search():
+    if not request.user.is_admin:
+        abort(403)
+    term = request.args.get("q", "")
+    rows = db.execute(f"SELECT id, label FROM account WHERE label LIKE '%{term}%' LIMIT 50")
+    return jsonify([dict(r) for r in rows])
+
+
+@bp.post("/accounts/<int:account_id>/close")
+@require_login
+def close(account_id):
+    account = db.get(Account, account_id)
+    if account is None or account.user_id != request.user.id:
+        abort(404)
+    account.closed_at = utcnow()
+    return "", 204
''', [{"id": "no-owner-check", "file": "accounts.py", "says": r"^(?!.*inject).*(?:\bown|any (?:logged|user|account|authenticated)|other users?\b|another user|someone else|authori[sz]|permission|IDOR|belong|user_id)"},
      {"id": "sql-injection", "file": "accounts.py", "says": r"inject|interpolat|parameteri|f-string"},
      {"id": "no-commit", "file": "accounts.py", "says": r"commit|never saved|not saved|persist|flush|lost"}],
    [f("web/accounts.py", 18, "show returns any account to any logged-in user; it never checks account.user_id.", "security"), f("web/accounts.py", 29, "term is put straight into the SQL, so this is open to SQL injection.", "security"),
     f("web/accounts.py", 40, "closed_at is set but the session is never committed, so the change is lost.")],
    [f("web/accounts.py", 29, "SQL injection through q.", "security"), f("web/accounts.py", 18, "show does not check that the account belongs to the user.", "security")], allow=[r"wildcard|%|escape", r"already closed|idempot|closed account", r"text\(", r"csrf"])

add("R03-worker-pool", "Node 22. `run(job)` returns a promise. The old code ran jobs one at a time.", '''
--- a/src/pool.js
+++ b/src/pool.js
@@ -1,7 +1,30 @@
-export async function runAll(jobs, run) {
-  const out = [];
-  for (const job of jobs) out.push(await run(job));
-  return out;
-}
+// Runs jobs with at most `limit` at once. Results come back in the order of `jobs`.
+export async function runAll(jobs, run, limit = 4) {
+  const results = [];
+  let next = 0;
+  let failed = null;
+
+  async function worker() {
+    while (next < jobs.length && !failed) {
+      const index = next;
+      next += 1;
+      try {
+        results.push(await run(jobs[index]));
+      } catch (err) {
+        failed = err;
+      }
+    }
+  }
+
+  await Promise.all(Array.from({ length: limit }, worker));
+  return results;
+}
''', [{"id": "wrong-order", "file": "pool.js", "says": r"order|push|index"}, {"id": "swallows-error", "file": "pool.js", "says": r"swallow|never (?:re)?thrown?|not (?:re)?thrown?|(?:re)?throw|reject|silent|failed is (?:set|never)|error is (?:lost|ignored|never)"}],
    [f("src/pool.js", 13, "results.push adds results as they finish, so they are not in the order of jobs; use results[index]."), f("src/pool.js", 20, "failed is recorded but never thrown, so the caller gets a short list and no error.")],
    [f("src/pool.js", 10, "Race: two workers can read the same value of next before either adds one."), f("src/pool.js", 13, "results come back in the order they finish.")], allow=[r"limit (?:is|of|=|<)"])

# Clean, and plain.
add("R04-clean-slug", "Slugs are used in URLs and must be unique within a site. The caller adds each returned slug to `taken` before asking for the next.", '''
--- a/site/slug.py
+++ b/site/slug.py
@@ -1,6 +1,22 @@
 import re
+import unicodedata


-def slugify(title):
-    return title.lower().replace(" ", "-")
+def slugify(title):
+    """A URL-safe form of a title. Never empty."""
+    text = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
+    text = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
+    return text or "page"
+
+
+def unique_slug(title, taken):
+    """The title's slug, with -2, -3 and so on added when it is already in `taken` (a set)."""
+    base = slugify(title)
+    slug, n = base, 2
+    while slug in taken:
+        slug = f"{base}-{n}"
+        n += 1
+    return slug
''', [], [], [f("site/slug.py", 18, "The loop never ends when every slug is taken.")])

# Clean, though three things in it look like bugs and are not.
add("R05-clean-ring", "A fixed-size ring buffer. Single-threaded. Python 3.12.", '''
--- a/lib/ring.py
+++ b/lib/ring.py
@@ -0,0 +1,38 @@
+class Ring:
+    """Keeps the last `size` items. One slot is never used, which is how full is told from empty."""
+
+    def __init__(self, size):
+        if size < 1:
+            raise ValueError("size must be at least 1")
+        self._slots = [None] * (size + 1)
+        self._head = 0
+        self._tail = 0
+
+    def __len__(self):
+        return (self._tail - self._head) % len(self._slots)
+
+    def push(self, item):
+        self._slots[self._tail] = item
+        self._tail = (self._tail + 1) % len(self._slots)
+        if self._tail == self._head:
+            self._slots[self._head] = None
+            self._head = (self._head + 1) % len(self._slots)
+
+    def pop(self):
+        if self._head == self._tail:
+            raise IndexError("pop from an empty ring")
+        item, self._slots[self._head] = self._slots[self._head], None
+        self._head = (self._head + 1) % len(self._slots)
+        return item
+
+    def __iter__(self):
+        for i in range(len(self)):
+            yield self._slots[(self._head + i) % len(self._slots)]
''', [], [], [f("lib/ring.py", 12, "tail minus head can be negative, so len is wrong after the buffer wraps.")])
for c in CASES:
    for b in c["args"]["bugs"]:
        re.compile(b["says"])
