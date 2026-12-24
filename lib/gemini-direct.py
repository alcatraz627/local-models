#!/usr/bin/env python3
"""Answers one gemini call over Google's API: the whole gemini lane runs on this, with no gemini-cli.

It can give the model read-only file tools confined to named folders, Google Search, attached
files, and a session's earlier turns. The CLI it replaced sometimes sat for minutes on a large
context and did not always honor the model it was given; this names the model that really served
each call. Design, the move off the CLI and its adversarial review:
.claude/output/20261209-gemini-cli-exit/ (plan.md, validator.md).

Usage: gemini-direct.py [--effort low|medium|high] [--system-file F] [--root DIR]... [--web]
                        [--history FILE] [--image PATH]... [--max-steps N] <model> <prompt>
       (context, if any, on stdin)   ·   gemini-direct.py --list

Writes stream-json events to stdout (init, thought, tool_use, tool_result, message, result, error),
the shape lib/gemini-stream.py renders and lib/research reads. Exit codes: 0 answered, 2 bad usage,
10 API or network error, 11 the key is missing, refused or out of quota. The key comes from
GEMINI_API_KEY, else ~/.gemini/.env; it is never printed.
"""
import base64
import fcntl
import http.client
import json
import mimetypes
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

API = os.environ.get("LM_GEMINI_API") or "https://generativelanguage.googleapis.com/v1beta"
READ_CAP = 200_000       # characters a single read_file returns
LIST_CAP = 500           # entries a single list_files returns
GREP_CAP = 20_000        # characters a single grep returns
ATTACH_CAP = 20 * 2**20  # the API's inline limit for one request
# Names the file tools never open: keys, tokens and credential stores, wherever they sit.
SECRET_RX = re.compile(r"(^\.env|\.env$|\.envrc$|\.pem$|\.key$|\.p12$|\.pfx$|\.keystore$|\.kdbx$|"
                       r"^id_(rsa|dsa|ecdsa|ed25519)|credential|secret|token|(^|[._-])creds?([._-]|$)|"
                       r"service.?account|htpasswd|pgpass|tfstate|tfvars|kubeconfig|"
                       r"^auth\.json$|^\.netrc$|^\.npmrc$|^\.pypirc$)", re.I)
# Folders never entered, wherever they sit in a path. Compared case-folded: macOS disks ignore case.
SECRET_DIRS = {".ssh", ".gnupg", ".aws", ".gcloud", ".kube", ".docker", ".password-store", ".git", "secrets"}
HOME = os.path.realpath(os.path.expanduser("~"))


def emit(ev):
    sys.stdout.write(json.dumps(ev, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def api_key():
    """The key from the environment, else from ~/.gemini/.env (a dotenv line, export and comments allowed)."""
    key = os.environ.get("GEMINI_API_KEY", "")
    if key:
        return key
    try:
        with open(os.path.expanduser("~/.gemini/.env")) as f:
            for line in f:
                m = re.match(r"\s*(?:export\s+)?GEMINI_API_KEY\s*=\s*(.*)$", line)
                if m:
                    val = m.group(1).strip()
                    if val[:1] in "\"'":
                        return val[1:].split(val[0], 1)[0]
                    return val.split(" #", 1)[0].strip()
    except OSError:
        pass
    return ""


def api_ok():
    """Google's address, or a stand-in on this machine; anything else would receive the key."""
    u = urllib.parse.urlparse(API)
    return u.scheme == "https" or u.hostname in ("127.0.0.1", "localhost", "::1")


def list_models():
    """Print one JSON line per Gemini model this key can generate with, for discovery."""
    key = api_key()
    if not key:
        print("auth: no GEMINI_API_KEY in the environment or ~/.gemini/.env", file=sys.stderr)
        return 11
    url, token = f"{API}/models?pageSize=200", ""
    while True:
        req = urllib.request.Request(url + (f"&pageToken={token}" if token else ""), headers={"x-goog-api-key": key})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                page = json.load(resp)
        except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as e:
            print(f"model list failed: {e}", file=sys.stderr)
            return 10
        for m in page.get("models", []):
            if "generateContent" in m.get("supportedGenerationMethods", []):
                print(json.dumps({"model": m["name"].removeprefix("models/"), "name": m.get("displayName", ""),
                                  "thinking": bool(m.get("thinking"))}))
        token = page.get("nextPageToken", "")
        if not token:
            return 0


def secret_path(real):
    """Why a real path is never opened, or None: a secret-shaped name, or any part of it a secret folder."""
    parts = real.split(os.sep)
    if any(p.casefold() in SECRET_DIRS for p in parts):
        return "is inside a folder that holds keys or history and is never read"
    if SECRET_RX.search(os.path.basename(real)):
        return "has a secret-shaped name and is never read"
    return None


def contains_home(path):
    """True when a folder is the home folder or holds it: such a root would hand over every key and project."""
    real = os.path.realpath(path)
    return real == HOME or HOME.startswith(real.rstrip(os.sep) + os.sep)


# ── the file tools: read-only, inside the roots, never a secret, never what git ignores ──

class Files:
    """The folders the model may read, and the three tools that read them.

    A root that is or holds the home folder is dropped. Inside a git repository, a file git
    ignores (build output, logs, meeting recordings) is refused unless the root itself is
    ignored, which means the owner pointed at it on purpose. grep and list_files apply the
    same tests as read_file, so nothing refused there comes back by another route.
    """

    DECLS = [
        {"name": "read_file", "description": "Read a text file from the working folders. Paths are relative to the first folder.",
         "parameters": {"type": "OBJECT", "properties": {
             "path": {"type": "STRING"},
             "offset": {"type": "INTEGER", "description": "first line to return, from 1"},
             "limit": {"type": "INTEGER", "description": "how many lines"}}, "required": ["path"]}},
        {"name": "list_files", "description": "List a folder in the working folders; folders end in /. "
                                              "Secret-shaped and git-ignored entries are left out and counted.",
         "parameters": {"type": "OBJECT", "properties": {"path": {"type": "STRING"}}}},
        {"name": "grep", "description": "Search file contents with a regular expression; returns path:line:text. "
                                        "It skips hidden, git-ignored and secret-shaped files.",
         "parameters": {"type": "OBJECT", "properties": {
             "pattern": {"type": "STRING"}, "path": {"type": "STRING", "description": "a folder or file to search"}},
             "required": ["pattern"]}},
    ]

    def __init__(self, roots):
        self.roots, self.dropped = [], []
        for r in roots:
            (self.dropped if contains_home(r) else self.roots).append(os.path.realpath(r))
        self._ignored_root = {r: self._git_ignored(r, r) for r in self.roots}

    @staticmethod
    def _git_ignored(path, cwd):
        try:
            r = subprocess.run(["git", "-C", cwd if os.path.isdir(cwd) else os.path.dirname(cwd), "check-ignore", "-q", path],
                               capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return False
        return r.returncode == 0

    def root_of(self, real):
        return next((r for r in self.roots if real == r or real.startswith(r + os.sep)), None)

    def refused(self, real):
        """Why a path inside a root may not be read, or None."""
        why = secret_path(real)
        if why:
            return why
        root = self.root_of(real)
        if root and real != root and not self._ignored_root[root] and self._git_ignored(real, root):
            return "is ignored by git (logs, build output, private data) and is not read"
        return None

    def resolve(self, path):
        """The real path the model asked for, or raise ValueError saying why it may not be read."""
        if not isinstance(path, str):
            raise ValueError("path must be text")
        path = path.strip() or "."
        cands = [path] if os.path.isabs(path) else [os.path.join(r, path) for r in self.roots]
        inside = False
        for c in cands:
            real = os.path.realpath(c)
            if self.root_of(real) is None:
                continue
            inside = True
            why = self.refused(real)
            if why:
                raise ValueError(f"{path} {why}")
            if os.path.exists(real):
                return real
        raise ValueError(f"no such file or folder: {path}" if inside else f"{path} is outside the folders this call may read")

    def show(self, real):
        return os.path.relpath(real, self.roots[0]) if self.root_of(real) == self.roots[0] else real

    def read_file(self, path, offset=None, limit=None):
        real = self.resolve(path)
        if os.path.isdir(real):
            raise ValueError(f"{path} is a folder; use list_files")
        if not os.path.isfile(real):
            raise ValueError(f"{path} is not a regular file")
        start, count = max(1, int(offset or 1)), int(limit) if limit else None
        lines, total, size = [], 0, 0
        with open(real, encoding="utf-8", errors="replace") as f:
            for total, line in enumerate(f, 1):
                if total >= start and (count is None or len(lines) < count) and size <= READ_CAP:
                    lines.append(line.rstrip("\n"))
                    size += len(line)
        text = "\n".join(lines)
        cut = len(text) > READ_CAP
        return {"path": self.show(real), "first_line": start, "lines": len(lines), "total_lines": total,
                "text": text[:READ_CAP], **({"cut": f"cut at {READ_CAP} characters; read on with offset"} if cut else {})}

    def list_files(self, path="."):
        real = self.resolve(path)
        if not os.path.isdir(real):
            raise ValueError(f"{path} is a file; use read_file")
        names, hidden = [], 0
        for n in sorted(os.listdir(real)):
            full = os.path.join(real, n)
            if self.refused(os.path.realpath(full)):
                hidden += 1
                continue
            names.append(n + "/" if os.path.isdir(full) else n)
        out = {"path": self.show(real), "entries": names[:LIST_CAP]}
        if len(names) > LIST_CAP:
            out["more"] = len(names) - LIST_CAP
        if hidden:
            out["left_out"] = f"{hidden} secret-shaped or git-ignored entries"
        return out

    def grep(self, pattern, path="."):
        if not isinstance(pattern, str) or not pattern:
            raise ValueError("pattern must be non-empty text")
        real = self.resolve(path)
        p = subprocess.Popen(["rg", "-n", "--null", "--no-heading", "--max-count", "20", "--max-columns", "300", "-e", pattern, real],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        kept, size, cut = [], 0, False
        try:
            for line in p.stdout:
                file_part, sep, rest = line.rstrip("\n").partition("\0")     # a file's name may hold a colon
                if not sep or self.refused(os.path.realpath(file_part)):
                    continue
                entry = f"{self.show(os.path.realpath(file_part))}:{rest}"
                if size + len(entry) > GREP_CAP:
                    cut = True
                    break
                kept.append(entry)
                size += len(entry) + 1
        finally:
            p.kill()
            err = p.stderr.read()
            p.wait()
        if p.returncode == 2 and not kept and not cut:
            raise ValueError(f"grep failed: {err.strip()[:200]}")
        return {"matches": "\n".join(kept) or "no matches", **({"cut": True} if cut else {})}

    def call(self, name, args):
        if not isinstance(args, dict):
            raise ValueError("the arguments must be an object")
        if name == "read_file":
            return self.read_file(args.get("path"), args.get("offset"), args.get("limit"))
        if name == "list_files":
            return self.list_files(args.get("path") or ".")
        if name == "grep":
            return self.grep(args.get("pattern"), args.get("path") or ".")
        raise ValueError(f"no tool called {name}")


# ── one turn over the API ──

class ApiError(Exception):
    def __init__(self, msg, auth=False):
        super().__init__(msg)
        self.auth = auth


def http_error(e):
    try:
        msg = json.load(e).get("error", {}).get("message", f"HTTP {e.code}")
    except Exception:
        msg = f"HTTP {e.code}"
    # Google answers a bad key with 400 and these words; quota is 429. Both mean "unavailable".
    auth = e.code in (401, 403, 429) or (e.code == 400 and "API key" in msg)
    return ApiError(f"HTTP {e.code}: {msg}", auth=auth)


def stream_turn(key, model, body, deadline):
    """Send one request and stream its reply; returns (parts, usage, served, finish, grounding)."""
    url = f"{API}/models/{model}:streamGenerateContent?alt=sse"
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"x-goog-api-key": key, "Content-Type": "application/json"})
    parts, usage, served, finish, grounding = [], {}, "", "", {}
    try:
        with urllib.request.urlopen(req, timeout=max(30, deadline - time.time())) as resp:
            for raw in resp:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                chunk = json.loads(line[5:])
                if chunk.get("error"):
                    raise ApiError(f"in-stream error: {chunk['error'].get('message', chunk['error'])}")
                blocked = (chunk.get("promptFeedback") or {}).get("blockReason")
                if blocked:
                    raise ApiError(f"the prompt was blocked: {blocked}")
                usage = chunk.get("usageMetadata", usage)
                served = chunk.get("modelVersion", served)
                cand = (chunk.get("candidates") or [{}])[0]
                finish = cand.get("finishReason", finish)
                grounding = cand.get("groundingMetadata", grounding)
                for part in cand.get("content", {}).get("parts", []):
                    parts.append(part)
                    if part.get("thought") and part.get("text"):
                        emit({"type": "thought", "content": part["text"]})
                    elif part.get("text"):
                        emit({"type": "message", "role": "assistant", "content": part["text"], "delta": True})
    except urllib.error.HTTPError as e:
        raise http_error(e)
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise ApiError(f"network or stream error: {e}")
    return parts, usage, served, finish, grounding


def server_tool_events(parts, grounding, seen):
    """The searches Google ran for this turn, as tool_use events named the way the CLI named them.

    A query reported once in this call (SEEN) is not reported again: the grounding of a later turn
    repeats the searches an earlier turn already ran, and research counts these events.
    """
    queries = []
    for p in parts:
        args = (p.get("toolCall") or {}).get("args") or {}
        q = args.get("queries") or args.get("query")
        queries += q if isinstance(q, list) else ([q] if q else [])
    queries += (grounding or {}).get("webSearchQueries") or []
    n = 0
    for q in queries:
        if str(q) not in seen:
            seen.add(str(q))
            emit({"type": "tool_use", "tool_name": "google_web_search", "parameters": {"query": q}})
            n += 1
    return n


def attach_part(path):
    """A file named with @ in the prompt: an image or PDF goes as data, any other file as its text."""
    real = os.path.realpath(path)
    why = secret_path(real)
    if why:
        raise ValueError(f"{path} {why}")
    size = os.path.getsize(real)
    if size > ATTACH_CAP:
        raise ValueError(f"{path} is {size // 2**20} MB, over the 20 MB the API takes inline")
    mime = mimetypes.guess_type(real)[0] or ""
    if mime.startswith("image/") or mime == "application/pdf":
        with open(real, "rb") as f:
            return {"inlineData": {"mimeType": mime, "data": base64.b64encode(f.read()).decode()}}
    with open(real, "rb") as f:
        raw = f.read()
    if b"\0" in raw[:4096]:
        raise ValueError(f"{path} is a binary file that is not an image or PDF")
    return {"text": f"=== {path} ===\n{raw.decode('utf-8', 'replace')}"}


def load_history(path):
    """The session's turns so far. A file that does not parse is moved aside, and the call stops saying so."""
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return []
    try:
        with open(path) as f:
            turns = json.load(f)
        if isinstance(turns, list) and all(isinstance(t, dict) and "role" in t for t in turns):
            return turns
    except (OSError, ValueError):
        pass
    bad = path + ".bad"
    os.replace(path, bad)
    raise ValueError(f"the session file did not parse and was moved to {bad}; the session starts empty on the next call")


def save_history(path, turns):
    """Write the session's turns atomically, so a killed call never leaves half a file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)), prefix=".history-")
    with os.fdopen(fd, "w") as f:
        json.dump(turns, f, ensure_ascii=False)
    os.replace(tmp, path)


def parse_args(argv):
    o = {"effort": "", "system": "", "roots": [], "web": False, "history": "", "images": [], "max_steps": 30}
    args = list(argv)
    while args[:1] and args[0].startswith("--"):
        flag = args.pop(0)
        if flag == "--web":
            o["web"] = True
            continue
        if not args:
            sys.exit(f"gemini-direct.py: {flag} needs a value")
        val = args.pop(0)
        if flag == "--effort":
            o["effort"] = val
        elif flag == "--system-file":
            with open(val) as f:
                o["system"] = f.read()
        elif flag == "--root":
            o["roots"].append(val)
        elif flag == "--history":
            o["history"] = val
        elif flag == "--image":
            o["images"].append(val)
        elif flag == "--max-steps":
            o["max_steps"] = int(val)
        else:
            sys.exit(f"gemini-direct.py: unknown flag {flag}")
    if len(args) < 2:
        sys.exit("usage: gemini-direct.py [flags] <model> <prompt>  (context on stdin)")
    o["model"], o["prompt"] = args[0], args[1]
    return o


def fail(msg, code):
    emit({"type": "error", "message": msg})
    emit({"type": "result", "status": "error", "stats": {}})
    return code


def main():
    if sys.argv[1:2] == ["--list"]:
        return list_models()
    o = parse_args(sys.argv[1:])
    if not api_ok():
        return fail(f"LM_GEMINI_API must be https, or an address on this machine; got {API}", 2)
    context = "" if sys.stdin.isatty() else sys.stdin.read()
    key = api_key()
    if not key:
        return fail("auth: no GEMINI_API_KEY in the environment or ~/.gemini/.env", 11)
    files = Files(o["roots"]) if o["roots"] else None
    if files and files.dropped:
        emit({"type": "error", "message": f"not read: {', '.join(files.dropped)} is or holds the home folder"})
    if files and not files.roots:
        files = None
    text = f"{context}\n\n{o['prompt']}" if context else o["prompt"]
    user = {"role": "user", "parts": [{"text": text}]}
    try:
        user["parts"] += [attach_part(p) for p in o["images"]]
    except (OSError, ValueError) as e:
        return fail(f"attachment: {e}", 10)
    lock = None
    if o["history"]:
        # One call at a time per session, or two calls would each save over the other's turn.
        os.makedirs(os.path.dirname(os.path.abspath(o["history"])), exist_ok=True)
        lock = open(o["history"] + ".lock", "w")
        fcntl.flock(lock, fcntl.LOCK_EX)
    try:
        history = load_history(o["history"]) if o["history"] else []
    except ValueError as e:
        return fail(f"session: {e}", 10)
    contents = history + [user]
    thinking = {"includeThoughts": True}
    if o["effort"]:
        thinking["thinkingLevel"] = o["effort"]
    # Thinking counts against this cap, so at high effort on a large pack 32K was spent on
    # thinking alone and no answer came back. 65K is the ceiling the current models list.
    base = {"generationConfig": {"thinkingConfig": thinking, "maxOutputTokens": 65536}}
    if o["system"]:
        base["systemInstruction"] = {"parts": [{"text": o["system"]}]}
    tools = []
    if o["web"]:
        tools.append({"googleSearch": {}})
    if files:
        tools.append({"functionDeclarations": Files.DECLS})
    if tools:
        base["tools"] = tools
    if o["web"] and files:
        # Search runs on Google's side; the API takes it beside our own tools only with this set.
        base["toolConfig"] = {"includeServerSideToolInvocations": True}
    emit({"type": "init", "model": o["model"], "session_id": os.path.basename(o["history"]) if o["history"] else "",
          "transport": "direct", "tools": [t for t, on in (("files", files), ("web", o["web"])) if on]})
    t0 = time.time()
    deadline = t0 + 1800
    totals = {"in": 0, "out": 0, "thought": 0}
    served, finish, calls, final, searched = "", "", 0, [], set()
    for step in range(o["max_steps"] + 1):
        body = dict(base, contents=contents)
        if step == o["max_steps"] and files:
            # The step budget is spent: one last turn with the tools switched off, so an answer comes back.
            body["contents"] = contents + [{"role": "user", "parts": [{"text": "Stop using tools now and answer from what you have read."}]}]
            body["toolConfig"] = {"functionCallingConfig": {"mode": "NONE"}, **({"includeServerSideToolInvocations": True} if o["web"] else {})}
        try:
            parts, usage, s, finish, grounding = stream_turn(key, o["model"], body, deadline)
        except ApiError as e:
            return fail(f"{'auth: ' if e.auth else ''}{e}", 11 if e.auth else 10)
        served = s or served
        totals["in"] += usage.get("promptTokenCount") or 0
        totals["out"] += usage.get("candidatesTokenCount") or 0
        totals["thought"] += usage.get("thoughtsTokenCount") or 0
        calls += server_tool_events(parts, grounding, searched)
        fcalls = [p["functionCall"] for p in parts if p.get("functionCall")]
        contents.append({"role": "model", "parts": parts})
        final = [p.get("text", "") for p in parts if p.get("text") and not p.get("thought")]
        if not fcalls or not files:
            break
        responses = []
        for fc in fcalls:
            calls += 1
            name, args = fc.get("name", ""), fc.get("args") or {}
            emit({"type": "tool_use", "tool_name": name, "parameters": args})
            try:
                result = files.call(name, args)
                emit({"type": "tool_result", "status": "success"})
            except Exception as e:   # a bad argument from the model is its mistake to see, never a crash
                result = {"error": str(e)}
                emit({"type": "tool_result", "status": "error", "error": str(e)})
            resp = {"name": name, "response": result}
            if fc.get("id"):
                resp["id"] = fc["id"]
            responses.append({"functionResponse": resp})
        contents.append({"role": "user", "parts": responses})
    # Only a STOP is a whole answer; a stream that ended with no finish reason was cut off.
    status = "success" if finish == "STOP" else f"finish:{finish or 'none'}"
    if o["history"] and final and finish in ("STOP", "MAX_TOKENS"):
        saved_user = {"role": "user", "parts": [p for p in user["parts"] if "text" in p]}
        save_history(o["history"], history + [saved_user, {"role": "model", "parts": [{"text": "".join(final)}]}])
    emit({"type": "result", "status": status,
          # the API's modelVersion names the serving model; without it, say so
          "stats": {"models": {served or f"{o['model']} (unreported)": {}}, "tool_calls": calls,
                    "input_tokens": totals["in"] or None, "output_tokens": totals["out"] or None,
                    "thought_tokens": totals["thought"] or None,
                    "duration_ms": int((time.time() - t0) * 1000), "transport": "direct"}})
    return 0


if __name__ == "__main__":
    sys.exit(main())
