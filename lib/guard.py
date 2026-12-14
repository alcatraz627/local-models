#!/usr/bin/env python3
"""Watches what the open models on this Mac do, and keeps them off a list of places they may not reach.

Every lm command that runs an open model starts it through here. The model's process can reach the
internet only through a small proxy in this file, which checks the blocklist and writes down every
connection. macOS itself reports the files it writes and the programs it starts. Cloud models
(gemini, gpt) are not covered. Design and limits: docs/guard.md

Usage: lm guard [--days N] [--json]        what open models did, and what needs a look
       lm guard log [N] [--run ID] [--json] · show RUN · scan [--json]
       lm guard check HOST · block HOST [WHY] · allow HOST · forget HOST · list · update
Internal: guard.py run --tool T [--model M] [--desktop] -- COMMAND...
"""
import glob
import ipaddress
import json
import os
import re
import secrets
import select
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILTIN = os.path.join(ROOT, "share", "guard", "blocklist.txt")
# Public lists `lm guard update` downloads: name -> one host per line.
FEEDS = {"hagezi-threats": "https://cdn.jsdelivr.net/gh/hagezi/dns-blocklists@latest/wildcard/tif.mini-onlydomains.txt"}
FEED_MIN = 1000             # a feed shorter than this is a broken download and is not installed
OLLAMA_JOB = "com.alcatraz.local-models-ollama"      # the same label as LM_LAUNCHD_LABEL in bin/_lib.sh
ROTATE_BYTES = 20_000_000
MAX_ROWS = 3000             # file and program rows kept for one run
INPUT_MAX = 2000            # characters of a tool call's input kept in the log
BIG_UPLOAD = 1_000_000      # bytes sent to one host in one connection that are worth a look
GPT_MAX = 32 << 20          # the longest question a guarded run may hand to lm gpt
LINGER = 1.5                # seconds the file watcher waits for late reports after the run ends

# Who makes an open model, by the start of its name, for telling it from a cloud model.
CLOUD_NAMES = ("gemini", "gpt-", "claude", "o1", "o3", "o4")


def log_path():
    return os.environ.get("LM_GUARD_LOG") or os.path.join(ROOT, "logs", "guard-history.jsonl")


def guard_home():
    return os.environ.get("LM_GUARD_HOME") or os.path.expanduser("~/.config/lm/guard")


def stamp():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def append(row):
    """Add one row to the log in a single write, readable by the owner alone."""
    path = log_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        if os.path.getsize(path) > ROTATE_BYTES:
            os.replace(path, path.replace(".jsonl", time.strftime(".%Y%m%d-%H%M%S.jsonl")))
    except OSError:
        pass
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        os.write(fd, (json.dumps({"ts": stamp(), **row}) + "\n").encode())
    finally:
        os.close(fd)


# The blocklist.

def norm(host):
    return host.strip().strip("[]").rstrip(".").lower()


def as_ip(host):
    """The address a host spells, also in the odd forms (decimal, hex) that C libraries accept."""
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        pass
    if re.fullmatch(r"[0-9a-fx.]+", host) and host[0].isdigit():
        try:
            return ipaddress.ip_address(socket.inet_aton(host))
        except OSError:
            pass
    return None


def read_list(path):
    """{host: (why, source)} from a blocklist file; a missing file is an empty list."""
    out = {}
    try:
        with open(path) as f:
            for line in f:
                parts = [p.strip() for p in line.split("#")[0].split("|")]
                if parts[0]:
                    out[norm(parts[0])] = (parts[1] if len(parts) > 1 else "", parts[2] if len(parts) > 2 else "")
    except OSError:
        pass
    return out


class Blocklist:
    """Decides whether a model may reach a host. The owner's own entries win over every other list."""

    def __init__(self):
        home = guard_home()
        self.allowed = read_list(os.path.join(home, "allow.txt"))
        self.mine = read_list(os.path.join(home, "block.txt"))
        self.builtin = read_list(BUILTIN)
        self.feeds = {}
        for p in glob.glob(os.path.join(home, "feeds", "*.txt")):
            with open(p) as f:
                self.feeds[os.path.basename(p)[:-4]] = {norm(x) for x in f if x.strip() and x[0] != "#"}

    @staticmethod
    def match(host, table):
        """The entry that covers a host: itself, or any parent domain."""
        labels = host.split(".")
        for i in range(len(labels)):
            name = ".".join(labels[i:])
            if name in table:
                return name
        return None

    def check(self, host):
        """(may it be reached, why not)."""
        host = norm(host)
        ip = as_ip(host)
        if ip:
            host = str(getattr(ip, "ipv4_mapped", None) or ip)
            ip = as_ip(host)
        if self.match(host, self.allowed):
            return True, "on your allow list"
        for label, table in (("your block list", self.mine), ("lm's list", self.builtin)):
            hit = self.match(host, table)
            if hit:
                return False, f"{table[hit][0] or 'blocked'} ({label}, {hit})"
        if ip:
            if ip.is_link_local:
                return False, "a link-local address, where cloud machines hand out credentials"
            if ip.is_global:
                return False, "a bare internet address, which no name list can judge"
            return True, ""
        for label, table in self.feeds.items():
            hit = self.match(host, table)
            if hit:
                return False, f"on the public list {label} ({hit})"
        return True, ""


# The proxy: the one way out for a model's process.

def tls_name(data):
    """The site name inside a TLS hello, or None. It shows the real target behind a proxy request."""
    try:
        if data[0] != 0x16 or data[5] != 1:
            return None
        i = 43
        i += 1 + data[i]
        i += 2 + int.from_bytes(data[i:i + 2], "big")
        i += 1 + data[i]
        end = i + 2 + int.from_bytes(data[i:i + 2], "big")
        i += 2
        while i + 4 <= end:
            kind, size = int.from_bytes(data[i:i + 2], "big"), int.from_bytes(data[i + 2:i + 4], "big")
            if kind == 0:
                n = int.from_bytes(data[i + 7:i + 9], "big")
                return data[i + 9:i + 9 + n].decode("ascii")
            i += 4 + size
    except (IndexError, UnicodeDecodeError):
        pass
    return None


def program_on(port):
    """Which program holds a local port, for the log; empty when it cannot be told."""
    try:
        out = subprocess.run(["/usr/sbin/lsof", "-nP", f"-iTCP:{port}", "-Fcp"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    pid = ""
    for line in out.splitlines():
        if line[0] == "p":
            pid = line[1:]
        elif line[0] == "c" and pid != str(os.getpid()):
            return line[1:]
    return ""


class Proxy:
    def __init__(self, run):
        self.run, self.list = run, Blocklist()
        self.blocked = self.sent = self.received = self.hosts = 0
        self.lock = threading.Lock()
        self.open = {}              # every connection being served -> the far side, once there is one
        self.server = socket.create_server(("127.0.0.1", 0), backlog=128)
        self.port = self.server.getsockname()[1]
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while True:
            try:
                conn, peer = self.server.accept()
            except OSError:
                return
            threading.Thread(target=self.safe, args=(conn, peer), daemon=True).start()

    def safe(self, conn, peer):
        with self.lock:
            self.open[conn] = None
        try:
            self.handle(conn, peer)
        except (OSError, ValueError):
            pass
        finally:
            conn.close()
            with self.lock:
                self.open.pop(conn, None)

    def finish(self, grace=2.0):
        """End every connection and wait until each has its row, so a quick request is never left out."""
        self.server.close()
        deadline = time.time() + grace
        while self.open and time.time() < deadline + 8:
            if time.time() > deadline:
                with self.lock:
                    for pair in self.open.items():
                        for s in filter(None, pair):
                            try:
                                s.shutdown(socket.SHUT_RDWR)
                            except OSError:
                                pass
            time.sleep(0.01)

    def handle(self, conn, peer):
        conn.settimeout(60)
        head = b""
        while b"\r\n\r\n" not in head:
            part = conn.recv(65536)
            if not part or len(head) > 1 << 20:
                return
            head += part
        head, _, rest = head.partition(b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        method, target, _ = lines[0].split(" ", 2)
        if target == "/guard/tool" and method == "POST":
            return self.tool(conn, lines, rest)
        if target == "/guard/gpt" and method == "POST":
            return self.gpt(conn, lines, rest)
        if target == "/guard/ollama" and method == "POST":
            # The only job a guarded run may ask launchd for: starting lm's own model server.
            done = subprocess.run(["/bin/launchctl", "kickstart", f"gui/{os.getuid()}/{OLLAMA_JOB}"], capture_output=True)
            return conn.sendall(b"HTTP/1.1 %s\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
                                % (b"503 Unavailable" if done.returncode else b"200 OK"))
        if method == "CONNECT":
            host, _, port = target.rpartition(":")
            path = None
        else:
            u = urllib.parse.urlsplit(target)
            host, port, path = u.hostname or "", u.port or 80, u.path or "/"
            lines[0] = f"{method} {urllib.parse.urlunsplit(('', '', path, u.query, ''))} HTTP/1.1"
            # One request per connection, so a second one cannot slip past the check.
            lines = [x for x in lines if not x.lower().startswith(("proxy-", "connection:", "keep-alive:"))] + ["Connection: close"]
        host, port = norm(host), int(port)
        row = {"kind": "net", "run": self.run, "host": host, "port": port, "method": method}
        if path is not None:
            row["path"] = path[:300]
        found = {}
        looker = threading.Thread(target=lambda: found.update(program=program_on(peer[1])), daemon=True)
        looker.start()

        def finish(status, why="", up=0, down=0):
            looker.join(5)
            with self.lock:
                self.blocked += status == "blocked"
                self.sent += up
                self.received += down
                self.hosts += 1
            append({**row, "program": found.get("program", ""), "status": status, "why": why, "sent": up, "received": down})

        def refuse(code, status, why):
            # Said in the body too, so the model reads the reason instead of guessing at a network fault.
            text = f"lm guard: {host} {'is blocked' if status == 'blocked' else 'could not be reached'}: {why}\n"
            finish(status, why)
            conn.sendall(f"HTTP/1.1 {code}\r\nContent-Type: text/plain\r\nX-Lm-Guard: {status}\r\n"
                         f"Content-Length: {len(text.encode())}\r\nConnection: close\r\n\r\n{text}".encode())

        ok, why = self.list.check(host)
        if not ok:
            return refuse("403 Forbidden", "blocked", why)
        try:
            addresses = list(dict.fromkeys(a[4][0] for a in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)))
        except OSError:
            return refuse("502 Bad Gateway", "failed", "no such host")
        # A harmless name can point at a machine's credentials address, so the address counts too.
        for a in addresses:
            ip = ipaddress.ip_address(a.split("%")[0])
            if not self.list.match(host, self.list.allowed) and (ip.is_link_local or self.list.match(str(ip), {**self.list.mine, **self.list.builtin})):
                return refuse("403 Forbidden", "blocked", f"it points at {a}, which is on the list")
        out = None
        for a in addresses:
            try:
                out = socket.create_connection((a, port), timeout=15)
                break
            except OSError:
                continue
        if out is None:
            return refuse("502 Bad Gateway", "failed", "no answer")
        looker.join(1)          # named before any data moves, since a quick program is gone right after
        with self.lock:
            self.open[conn] = out
        with out:
            if method == "CONNECT":
                conn.sendall(b"HTTP/1.0 200 OK\r\n\r\n")    # 1.0: the nc that git over ssh uses takes nothing newer
            else:
                rest = "\r\n".join(lines).encode("latin-1") + b"\r\n\r\n" + rest
            up, down, hidden = self.pump(conn, out, rest, method == "CONNECT", host)
        if hidden:
            return finish("blocked", f"the connection was really for {hidden[0]}: {hidden[1]}", 0, 0)
        finish("allowed", "", up, down)

    def pump(self, conn, out, first, tunnel, host):
        """Copy both ways until both sides are done: (bytes sent, bytes received, blocked site or None)."""
        up = down = 0
        conn.settimeout(None)
        out.settimeout(None)
        held = first
        waiting = tunnel            # hold the first bytes of a tunnel until the site name in them is known
        if not waiting and held:
            out.sendall(held)
            up += len(held)
        sides = [conn, out]
        while sides:
            for s in select.select(sides, [], [])[0]:
                try:
                    data = s.recv(262144)
                except OSError:
                    data = b""
                if not data and not (s is conn and waiting and held):
                    sides.remove(s)
                    try:
                        (out if s is conn else conn).shutdown(socket.SHUT_WR)
                    except OSError:
                        pass
                    continue
                if s is out:
                    down += len(data)
                    try:
                        conn.sendall(data)
                    except OSError:         # the program left early; what it sent still gets its row
                        return up, down, None
                    continue
                if waiting:
                    held += data
                    if data and held[0] == 0x16 and (len(held) < 5 or len(held) < 5 + int.from_bytes(held[3:5], "big")):
                        continue
                    waiting = False
                    name = tls_name(held)
                    if name and norm(name) != host:
                        ok, why = self.list.check(name)
                        if not ok:
                            return 0, 0, (name, why)
                    data, held = held, b""
                try:
                    out.sendall(data)
                except OSError:
                    return up, down, None
                up += len(data)
        return up, down, None

    @staticmethod
    def body(conn, lines, rest, most):
        size = next((int(x.split(":")[1]) for x in lines if x.lower().startswith("content-length:")), 0)
        while len(rest) < min(size, most):
            part = conn.recv(65536)
            if not part:
                break
            rest += part
        return json.loads(rest)

    def gpt(self, conn, lines, rest):
        """Ask GPT for a guarded run. Codex needs a sandbox of its own and macOS refuses one inside another,
        so lm gpt asks from out here. It stays read-only, and the question is logged like any other call."""
        ask = self.body(conn, lines, rest, GPT_MAX)
        append({"kind": "tool", "run": self.run, "tool": "lm gpt", "model": str(ask.get("model"))[:100], "session": "", "status": "outside",
                "input": json.dumps({"prompt": ask.get("prompt"), "context_chars": len(ask.get("context") or "")})[:INPUT_MAX]})
        with tempfile.TemporaryDirectory(prefix="lm-guard-") as folder:
            cmd = [os.path.join(ROOT, "lib", "gpt"), "--json", "-m", str(ask["model"]), "--timeout", str(int(ask["timeout"]))]
            if ask.get("effort"):
                cmd += ["--effort", str(ask["effort"])]
            if ask.get("system"):
                note = os.path.join(folder, "system.txt")
                with open(note, "w") as f:
                    f.write(ask["system"])
                cmd += ["--system", note]
            done = subprocess.run([*cmd, "--", str(ask["prompt"])], input=ask.get("context") or "", capture_output=True, text=True,
                                  cwd=ask["cwd"])
        try:
            reply = json.loads(done.stdout)
        except ValueError:
            reply = {"ok": False, "code": "gpt_error", "message": done.stderr.strip()[-300:] or "lm gpt gave no answer"}
        out = json.dumps({"rc": done.returncode, "reply": reply}).encode()
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(out) + out)

    def tool(self, conn, lines, rest):
        """A tool call an agent session reports. It arrives here because a guarded process cannot write the log."""
        call = self.body(conn, lines, rest, 1 << 20)
        append({"kind": "tool", "run": self.run, "tool": str(call.get("tool"))[:60], "model": str(call.get("model") or "")[:100],
                "session": str(call.get("session") or "")[:60], "status": str(call.get("status") or "")[:20],
                "input": json.dumps(call.get("input"))[:INPUT_MAX]})
        conn.sendall(b"HTTP/1.1 204 No Content\r\nConnection: close\r\n\r\n")


# The sandbox, and the watcher that reads macOS's reports about it.

def quote(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def profile(tag, port, desktop):
    """The sandbox rules for one run. A later rule wins over an earlier one."""
    h = os.path.expanduser("~")
    say = f'(with message "{tag}")'
    own = [os.path.realpath(p) for p in (guard_home(), os.path.join(ROOT, "share", "guard"), os.path.join(ROOT, "share", "opencode", "lm-gate"))]
    log = re.escape(os.path.realpath(log_path())[:-len(".jsonl")])
    secret_files = " ".join(f'(subpath {quote(os.path.join(h, d))})' for d in
                            (".ssh", ".aws", ".gnupg", ".config/gcloud", ".kube", ".docker", "Library/Keychains"))
    rules = [
        "(version 1)", "(allow default)",
        f"(allow file-write* (with report) {say})",
        f"(allow process-exec* (with report) {say})",
        f"(allow file-read-data {secret_files} (literal {quote(h + '/.netrc')}) (literal {quote(h + '/.npmrc')})"
        f' (regex #"/auth\\.json$") (regex #"/\\.env(\\.[^/]*)?$") (regex #"\\.(pem|p12|secrets)$") (with report) {say})',
        # Straight to the internet, and straight to the name server, are both closed.
        f"(deny network-outbound {say})",
        '(allow network-outbound (remote ip "localhost:*"))',
        "(allow network-outbound (remote unix-socket))",
        f'(deny network-outbound (literal "/private/var/run/mDNSResponder") (regex #"docker\\.sock$") {say})',
        # A job handed to launchd or cron would run outside these rules.
        f'(deny process-exec* (literal "/bin/launchctl") (literal "/usr/bin/crontab") (literal "/usr/bin/at") {say})',
        f"(deny file-write* (subpath {quote(h + '/Library/LaunchAgents')}) (literal {quote(os.path.abspath(__file__))})"
        + "".join(f" (subpath {quote(p)})" for p in own) + f' (regex #"^{log}[^/]*\\.jsonl$") {say})',
    ]
    if not desktop:
        # Opening a link or driving another app would send data through a program that is not watched.
        rules += [f"(deny lsopen {say})", f"(deny appleevent-send {say})"]
    return "\n".join(rules) + "\n"


REPORT = re.compile(r"Sandbox: (.+?)\(\d+\) (allow|deny)(?:\(\d+\))? (\S+) ?(.*)", re.S)
NOISE = re.compile(r"^/dev/|/com\.apple\.metal/|/__pycache__/|\.pyc(\.\d+)?$|^/private/etc/ssl/|/(certifi/cacert|ca-certificates/cert)\.pem$")


def watch(run, tag):
    """Turn macOS's sandbox reports for one run into log rows, until stdin closes."""
    # Asking for the sandbox's own reports only: reading every debug message for the tag cost half a core.
    stream = subprocess.Popen(["/usr/bin/log", "stream", "--style", "ndjson", "--level", "default", "--predicate",
                               f'process == "kernel" AND sender == "Sandbox" AND eventMessage CONTAINS "{tag}"'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    stream.stdout.readline()            # its first line says it is listening
    print("ready", flush=True)

    def end():
        sys.stdin.read()
        time.sleep(LINGER)
        stream.terminate()
    threading.Thread(target=end, daemon=True).start()
    seen = set()
    for line in stream.stdout:
        try:
            m = REPORT.search(json.loads(line).get("eventMessage", ""))
        except ValueError:
            continue
        if not m:
            continue
        program, verdict, op, target = m.group(1), m.group(2), m.group(3), m.group(4).split("\n")[0] or "(macOS gave no address)"
        if op == "file-write-xattr" or NOISE.search(target):
            continue
        kind = "denied" if verdict == "deny" else "exec" if op.startswith("process-exec") else "read" if op.startswith("file-read") else "write"
        key = (kind, program, target)
        if key in seen:
            continue
        seen.add(key)
        if len(seen) == MAX_ROWS:
            append({"kind": "note", "run": run, "text": f"more than {MAX_ROWS} files and programs; the rest are not listed"})
        if len(seen) >= MAX_ROWS and kind != "denied":
            continue
        append({"kind": kind, "run": run, "program": program, "target": target, **({"op": op} if kind == "denied" else {})})
    stream.wait()


def run(tool, model, desktop, cmd):
    """Run a command as an open model's process: contained, watched, its exit code passed on."""
    env = dict(os.environ)
    if env.get("LM_GUARD_RUN") or env.get("LM_GUARD", "").lower() in ("off", "0", "false"):
        # Already inside a guarded run, whose rules hold for everything started in it; or switched off.
        if not env.get("LM_GUARD_RUN"):
            append({"kind": "run", "run": "off", "tool": tool, "model": model, "cwd": os.getcwd(), "contained": False, "why": "LM_GUARD=off"})
        os.execvp(cmd[0], cmd)
    rid = time.strftime("%m%d-%H%M%S-") + secrets.token_hex(2)
    tag = f"lmguard-{rid}"
    proxy = Proxy(rid)
    url = f"http://127.0.0.1:{proxy.port}"
    env.update({"LM_GUARD_RUN": rid, "LM_GUARD_URL": url, "NODE_USE_ENV_PROXY": "1"})
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        env[k] = env[k.lower()] = url
    env["NO_PROXY"] = env["no_proxy"] = "localhost,127.0.0.1,::1"
    env.setdefault("GIT_SSH_COMMAND", f"ssh -o ProxyCommand='/usr/bin/nc -X connect -x 127.0.0.1:{proxy.port} %h %p'")
    box = ["/usr/bin/sandbox-exec", "-p", profile(tag, proxy.port, desktop)]
    try:        # tried with the real rules first: macOS refuses them inside some other sandboxes
        contained = subprocess.run([*box, "/usr/bin/true"], capture_output=True).returncode == 0
    except OSError:
        contained = False
    watcher, full = None, cmd
    if contained:
        full = [*box, *cmd]
        watcher = subprocess.Popen([sys.executable, os.path.abspath(__file__), "_watch", rid, tag], stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
        select.select([watcher.stdout], [], [], 5)
    else:
        print("lm guard: macOS would not contain this run (it is already inside another sandbox); its web requests are "
              "still checked and logged", file=sys.stderr)
    append({"kind": "run", "run": rid, "tool": tool, "model": model, "cwd": os.getcwd(), "cmd": " ".join(cmd)[:400],
            "contained": contained, "tty": env.get("LM_TTY") or None, "session": env.get("LM_SESSION") or None})
    t0 = time.time()
    held = []
    # A stop that lands while the child is starting is passed on as soon as there is a child.
    for s in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, lambda n, _: child.send_signal(n) if held else sys.exit(128 + n))
    try:
        child = subprocess.Popen(full, env=env)
        held.append(child)
    except OSError as e:
        print(f"lm guard: could not start {cmd[0]}: {e}", file=sys.stderr)
        return 127
    # Ctrl-C reaches the child by itself, from the terminal; this process stays to finish the log.
    signal.signal(signal.SIGINT, lambda *_: None)
    rc = child.wait()
    proxy.finish()
    if watcher:
        watcher.stdin.close()
    append({"kind": "end", "run": rid, "rc": rc, "secs": round(time.time() - t0, 1), "connections": proxy.hosts,
            "blocked": proxy.blocked, "sent": proxy.sent, "received": proxy.received})
    return 128 - rc if rc < 0 else rc


# Reading the log back.

def rows(days=None):
    cut = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - days * 86400)) if days else ""
    base = log_path()[:-len(".jsonl")]
    out = []
    for p in sorted(glob.glob(glob.escape(base) + ".*.jsonl")) + [log_path()]:
        try:
            with open(p) as f:
                for line in f:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    if r.get("ts", "") >= cut:
                        out.append(r)
        except OSError:
            continue
    return out


def odd(r):
    """Why a row deserves the owner's eye, or an empty string."""
    k = r["kind"]
    if k == "net" and r["status"] == "blocked":
        return f"blocked {r['host']}: {r['why']}"
    if k == "net" and r["sent"] > BIG_UPLOAD:
        return f"sent {size(r['sent'])} to {r['host']}"
    if k == "read":
        return f"read {short(r['target'])}"
    if k == "denied" and r["op"] == "network-outbound" and not re.search(r"mDNSResponder|^\(|^$", r["target"]):
        return f"tried to go round the guard to {r['target']}"
    if k == "denied" and not r["op"].startswith("network"):
        return f"refused {r['op']} {short(r['target'])}"
    if k == "run" and not r["contained"]:
        return f"not contained: {r.get('why') or 'already inside another sandbox'}"
    return ""


def short(p):
    return p.replace(os.path.expanduser("~"), "~", 1)


def size(n):
    for unit in ("B", "KB", "MB"):
        if n < 1000:
            return f"{n:.0f} {unit}"
        n /= 1000
    return f"{n:.1f} GB"


def local(ts):
    import calendar
    return time.strftime("%d %b %H:%M", time.localtime(calendar.timegm(time.strptime(ts, "%Y-%m-%dT%H:%M:%SZ"))))


def says(r):
    k = r["kind"]
    if k == "run":
        return f"{r['tool']} {r.get('model') or ''}".strip() + ("" if r["contained"] else "  not contained")
    if k == "net":
        return f"{r['status']} {r['host']}:{r['port']}  {r.get('program') or '?'}  sent {size(r['sent'])}, got {size(r['received'])}" + (f"  {r['why']}" if r["why"] else "")
    if k == "tool":
        return f"{r['tool']}  {r['input'][:160]}" + (f"  {r['status']}" if r.get("status") == "refused" else "")
    if k == "end":
        return f"exit {r['rc']}, {r['secs']} s, {r['connections']} connections, {r['blocked']} blocked"
    if k == "note":
        return r["text"]
    return f"{short(r['target'])}  {r['program']}" + (f"  {r['op']}" if k == "denied" else "")


def summary(days, as_json):
    from helpfmt import BOLD, CYAN, DIM, GREEN, RESET, YELLOW, color_on
    c = (lambda code, t: f"{code}{t}{RESET}") if color_on() else (lambda code, t: t)
    data = rows(days)
    runs = {r["run"]: r for r in data if r["kind"] == "run"}
    hosts = {}
    for r in data:
        if r["kind"] == "net":
            h = hosts.setdefault(r["host"], {"host": r["host"], "connections": 0, "blocked": 0, "sent": 0, "received": 0})
            h["connections"] += 1
            h["blocked"] += r["status"] == "blocked"
            h["sent"] += r["sent"]
            h["received"] += r["received"]
    look, acting = {}, set()
    for r in data:
        if r["kind"] == "tool":
            acting.add(r["run"])
        # opencode looks for cloud logins as it starts, before the model has done anything.
        starting = r["kind"] == "read" and r["program"] == "opencode" and r["run"] not in acting
        why = "" if starting else odd(r)
        if why:
            who = runs.get(r["run"], {})
            x = look.setdefault((r["run"], why), {"run": r["run"], "ts": r["ts"], "tool": who.get("tool", ""), "model": who.get("model", ""), "what": why, "times": 0})
            x["times"] += 1
    look = sorted(look.values(), key=lambda x: x["ts"], reverse=True)
    bl = Blocklist()
    counts = {"builtin": len(bl.builtin), "yours": len(bl.mine), "allowed": len(bl.allowed), "feeds": {k: len(v) for k, v in bl.feeds.items()}}
    if as_json:
        print(json.dumps({"ok": True, "days": days, "runs": len(runs), "hosts": list(hosts.values()), "look": look, "blocklist": counts, "log": log_path()}))
        return 0
    print(c(BOLD + CYAN, "lm guard") + " " + c(DIM, f"· open models, last {days} days"))
    print(f"\n  {len(runs)} runs, {len(hosts)} hosts, {sum(h['blocked'] for h in hosts.values())} connections blocked")
    n = counts["builtin"] + counts["yours"] + sum(counts["feeds"].values())
    print(f"  {n:,} hosts on the blocklist" + ("" if counts["feeds"] else c(YELLOW, "  public list not downloaded: lm guard update")))
    if look:
        print("\n" + c(YELLOW, "WORTH A LOOK") + " " + c(DIM, f"· {len(look)}"))
        for x in look[:15]:
            print(f"  {local(x['ts'])}  {x['run']}  {x['tool']}  {x['what']}" + (f"  ({x['times']} times)" if x["times"] > 1 else ""))
        if len(look) > 15:
            print(c(DIM, f"  {len(look) - 15} more: lm guard --json"))
    else:
        print("\n  " + c(GREEN, "nothing odd"))
    if hosts:
        print("\n" + c(YELLOW, "HOSTS"))
        for h in sorted(hosts.values(), key=lambda h: -h["sent"])[:15]:
            print(f"  {h['host']}  {h['connections']}x  sent {size(h['sent'])}, got {size(h['received'])}" + (c(YELLOW, "  blocked") if h["blocked"] else ""))
    print("\n  " + c(DIM, f"every row: lm guard log · {short(log_path())}"))
    return 0


def show_rows(data, as_json):
    for r in data:
        print(json.dumps(r) if as_json else f"{local(r['ts'])}  {r['run']}  {r['kind']:<6}  {says(r)}")
    if not data and not as_json:
        print("nothing logged")
    return 0


def is_open(model):
    return bool(model) and not model.split("/")[-1].startswith(CLOUD_NAMES)


def scan(as_json):
    """Search opencode's saved sessions for open models calling a blocked host or the network.

    It covers sessions from before the guard, and any started without lm.
    """
    db = os.environ.get("LM_GUARD_OPENCODE_DB") or os.path.expanduser("~/.local/share/opencode/opencode.db")
    if not os.path.exists(db):
        print(json.dumps({"ok": True, "sessions": 0, "calls": 0, "found": []}) if as_json else "no opencode sessions on this Mac")
        return 0
    bl = Blocklist()
    con = sqlite3.connect(f"file:{urllib.parse.quote(db)}?mode=ro", uri=True)
    have = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
    queries = [f"select m.session_id, m.time_created, m.data, s.model from {t} m join session_v2 s on s.id = m.session_id"
               for t in ("session_message", "session_part") if {t, "session_v2"} <= have]
    if {"part", "message"} <= have:
        queries.append("select p.session_id, p.time_created, p.data, m.data from part p join message m on m.id = p.message_id")
    if not queries:
        print("lm guard: this opencode keeps its sessions in a form lm does not know", file=sys.stderr)
        return 1

    def calls(o):
        if isinstance(o, dict):
            if o.get("type") == "tool" and isinstance(o.get("state"), dict):
                yield o
            for v in o.values():
                yield from calls(v)
        elif isinstance(o, list):
            for v in o:
                yield from calls(v)

    def model_of(*docs):
        for d in docs:
            if isinstance(d, dict):
                m = d.get("model") if isinstance(d.get("model"), dict) else d
                name = m.get("modelID") or (m.get("id") if "providerID" in m or "provider" in m or d is not m else None)
                if name:
                    return str(name)
        return ""
    sessions, n, found = set(), 0, []
    for q in queries:
        for sid, ts, data, extra in con.execute(q):
            try:
                doc, more = json.loads(data), json.loads(extra) if extra else None
            except ValueError:
                continue
            model = model_of(doc, more) or (str(more.get("id") or "") if isinstance(more, dict) else "")
            if not is_open(model):
                continue
            for call in calls(doc):
                sessions.add(sid)
                n += 1
                text = json.dumps(call["state"].get("input"))
                hosts = {urllib.parse.urlsplit(u).hostname or "" for u in re.findall(r"(?:https?|ftp|wss?)://[^\s\"'\\<>)]+", text)}
                why = next((f"{h}: {bl.check(h)[1]}" for h in hosts if h and not bl.check(h)[0]), "")
                name = call.get("name") or call.get("tool")
                if not why and (name in ("webfetch", "websearch") or (name in ("shell", "bash") and
                                re.search(r"\b(curl|wget|nc|ncat|scp|sftp|rsync|ssh|telnet|unshare)\b|https?://", text))):
                    why = "uses the network"
                if why:
                    found.append({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts / 1000)), "session": sid, "model": model, "tool": name, "why": why, "input": text[:INPUT_MAX]})
    if as_json:
        print(json.dumps({"ok": True, "sessions": len(sessions), "calls": n, "found": found}))
        return 0
    print(f"{n} tool calls by open models in {len(sessions)} opencode sessions, {len(found)} worth a look")
    for f in sorted(found, key=lambda f: f["ts"]):
        print(f"  {local(f['ts'])}  {f['model']}  {f['tool']}  {f['why']}\n      {f['input'][:200]}")
    return 0


# Changing the lists.

def edit_list(name, host, why=None, remove=False):
    path = os.path.join(guard_home(), name + ".txt")
    table = read_list(path)
    had = table.pop(host, None) is not None
    if not remove:
        table[host] = (why or "", "you")
    os.makedirs(guard_home(), exist_ok=True)
    tmp = f"{path}.{os.getpid()}"
    with open(tmp, "w") as f:
        f.writelines(" | ".join((h, w.replace("|", "/"), s)).rstrip(" |") + "\n" for h, (w, s) in sorted(table.items()))
    os.replace(tmp, path)
    return had


def update(as_json):
    """Download the public lists. A bad download leaves the copy already here in place."""
    folder = os.path.join(guard_home(), "feeds")
    os.makedirs(folder, exist_ok=True)
    out, failed = {}, {}
    for name, url in FEEDS.items():
        try:
            with urllib.request.urlopen(os.environ.get("LM_GUARD_FEED") or url, timeout=60) as r:
                hosts = [norm(x) for x in r.read(60_000_000).decode().splitlines() if x.strip() and x[0] != "#"]
            bad = [h for h in hosts if not re.fullmatch(r"[a-z0-9_.-]+\.[a-z0-9-]+", h)]
            if len(hosts) < FEED_MIN or len(bad) > len(hosts) / 100:
                raise ValueError("the download does not look like a host list")
            tmp = os.path.join(folder, f".{name}.{os.getpid()}")
            with open(tmp, "w") as f:
                f.write("\n".join(sorted(set(hosts) - set(bad))) + "\n")
            os.replace(tmp, os.path.join(folder, name + ".txt"))
            out[name] = len(hosts)
        except (OSError, ValueError) as e:
            failed[name] = str(e)
    if as_json:
        print(json.dumps({"ok": not failed, "updated": out, "failed": failed}))
    else:
        for k, v in out.items():
            print(f"{k}: {v:,} hosts")
        for k, v in failed.items():
            print(f"lm guard: {k} not updated, the old copy stays: {v}", file=sys.stderr)
    return 1 if failed else 0


def usage():
    from helpfmt import Screen, color_on
    sc = Screen(color=color_on(), show_all="--all" in sys.argv, cmd_all="lm guard -h --all")
    sc.title("lm guard", "what the open models on this Mac do, and the places they may not reach")
    sc.section("USAGE")
    sc.row("usage", "lm guard", "runs, hosts, and what is worth a look")
    sc.row("usage", "lm guard log [N]", "the last N rows: connections, files, programs, tool calls")
    sc.row("usage", "lm guard show RUN", "everything one run did")
    sc.row("usage", "lm guard scan", "search saved opencode sessions, older ones included")
    sc.row("usage", "lm guard check HOST", "whether a host is blocked, and why")
    sc.row("usage", "lm guard block HOST [WHY]", "add a host and its subdomains to your list")
    sc.row("usage", "lm guard allow HOST", "let a host through, whatever the lists say")
    sc.row("usage", "lm guard forget HOST", "take a host off your two lists")
    sc.row("usage", "lm guard list", "lm's list and yours")
    sc.row("usage", "lm guard update", "download the public threat list again")
    sc.section("EXAMPLES")
    sc.row("example", "lm guard --days 30", "the last month")
    sc.row("example", "lm guard check oss-cn-beijing.aliyuncs.com", "is it blocked")
    sc.row("example", 'lm guard block example.com "not needed"', "block it from the next run on")
    sc.section("OPTIONS")
    sc.row("option", "--days N", "how far back the summary looks (7)")
    sc.row("option", "--run ID", "log: one run only")
    sc.row("option", "--json", "JSON on stdout")
    sc.section("NOTES")
    sc.note("Covers open models started by lm. Cloud models, and opencode started without lm, are not covered.")
    return "\n".join(sc.render())


def main(argv):
    if argv[:1] == ["run"]:
        opts, desktop, i = {"--tool": "", "--model": ""}, False, 1
        while i < len(argv) and argv[i] != "--":
            if argv[i] == "--desktop":
                desktop, i = True, i + 1
            else:
                opts[argv[i]], i = argv[i + 1], i + 2
        return run(opts["--tool"], opts["--model"], desktop, argv[i + 1:])
    if argv[:1] == ["_watch"]:
        watch(argv[1], argv[2])
        return 0
    if any(a in ("-h", "--help") for a in argv):
        print(usage())
        return 0
    as_json = "--json" in argv

    def fail(message):
        print(json.dumps({"ok": False, "code": "invalid_args", "message": message}) if as_json else f"lm guard: {message} (lm guard -h)",
              file=sys.stdout if as_json else sys.stderr)
        return 2
    opts, words, rest = {}, [], [a for a in argv if a != "--json"]
    while rest:
        a = rest.pop(0)
        if a in ("--days", "--run"):
            if not rest:
                return fail(f"{a} needs a value")
            opts[a] = rest.pop(0)
        elif a.startswith("-"):
            return fail(f"unexpected '{a}'")
        else:
            words.append(a)
    verb, args = (words[0], words[1:]) if words else ("", [])
    takes = {"": (0, 0), "log": (0, 1), "show": (1, 1), "scan": (0, 0), "check": (1, 1), "block": (1, 99), "allow": (1, 1),
             "forget": (1, 1), "list": (0, 0), "update": (0, 0)}
    if verb not in takes:
        return fail(f"unexpected '{verb}'")
    if not takes[verb][0] <= len(args) <= takes[verb][1]:
        return fail(f"{verb or 'that'} takes {'a host' if verb in ('check', 'block', 'allow', 'forget') else 'other arguments'}")
    if ("--days" in opts and verb) or ("--run" in opts and verb != "log"):
        return fail(f"{'--days' if '--days' in opts else '--run'} does not go with {verb or 'the summary'}")
    if verb == "":
        days = opts.get("--days", "7")
        return summary(int(days), as_json) if days.isdigit() and int(days) else fail("--days takes a number of days")
    if verb == "log":
        n = args[0] if args else "40"
        if not n.isdigit():
            return fail("log takes a number of rows")
        return show_rows([r for r in rows() if opts.get("--run") in (None, r["run"])][-int(n):] if int(n) else [], as_json)
    if verb == "show":
        data = [r for r in rows() if r["run"] == args[0]]
        return show_rows(data, as_json) if data else fail(f"no run {args[0]}")
    if verb == "scan":
        return scan(as_json)
    if verb == "update":
        return update(as_json)
    if verb == "list":
        bl = Blocklist()
        if as_json:
            print(json.dumps({"ok": True, "blocked": {h: v[0] for h, v in {**bl.builtin, **bl.mine}.items()}, "allowed": list(bl.allowed), "feeds": {k: len(v) for k, v in bl.feeds.items()}}))
            return 0
        for title, table in (("YOURS", bl.mine), ("ALLOWED BY YOU", bl.allowed), ("LM'S LIST", bl.builtin)):
            if table:
                print(title)
                for h, (why, source) in table.items():
                    print(f"  {h}" + (f"  {why}" if why else "") + (f"  [{source}]" if source not in ("", "you") else ""))
        for k, v in bl.feeds.items():
            print(f"PUBLIC LIST {k}: {len(v):,} hosts")
        return 0
    # A whole link works as well as a bare host.
    host = norm(urllib.parse.urlsplit(args[0]).hostname or "" if "://" in args[0] else args[0].split("/")[0])
    if not host or not re.fullmatch(r"[a-z0-9_.:-]+", host):
        return fail(f"'{args[0]}' is not a host")
    if verb == "check":
        ok, why = Blocklist().check(host)
        print(json.dumps({"ok": True, "host": host, "allowed": ok, "why": why}) if as_json else f"{host}: {'allowed' if ok else 'blocked'}" + (f", {why}" if why else ""))
        return 0
    if verb == "forget":
        had = [edit_list(n, host, remove=True) for n in ("block", "allow")]
        word = "removed" if any(had) else "was on neither of your lists"
    else:
        edit_list("allow" if verb == "block" else "block", host, remove=True)
        edit_list(verb, host, " ".join(args[1:]))
        word = "blocked" if verb == "block" else "allowed"
    print(json.dumps({"ok": True, "host": host, "result": word}) if as_json else f"{host} {word}")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    sys.exit(main(sys.argv[1:]))
