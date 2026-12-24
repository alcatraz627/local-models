#!/usr/bin/env python3
"""lm net: let other devices on your network use this machine's models, and use theirs.

One machine offers its models (it "serves"); other devices ask it to do work.
The person who owns the serving machine approves each device once, and that one
approval covers every service the machine offers until they switch the device off.
Loading and unloading models from another device needs a second mark on top,
"may manage", which the owner gives one device at a time.
Every request, allowed or refused, is written to a log.

It needs only the Python standard library, so it runs the same on macOS, Linux
and Windows. Run `lm net help` for the commands.
"""
import base64
import contextlib
import hashlib
import http.client
import ipaddress
import json
import os
import pathlib
import platform
import queue
import re
import secrets
import select
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import hear_stream
import models
import net_models
import phone_dictations

try:
    import fcntl
except ImportError:             # Windows has no fcntl; it locks files through msvcrt
    fcntl = None
    import msvcrt

REPO = pathlib.Path(__file__).resolve().parent.parent
SERVICES = ("see", "imagine", "ask", "hear")   # what this machine can do for an approved device
MAX_WAITING, MIN_FREE_GB, JOB_TIMEOUT_S, MAX_BODY = 3, 2, 180, 60 * 1024 * 1024
RENDER_TIMEOUT_S = 900          # the largest image model takes minutes, not seconds
# A chat answer: how long it may be silent and how long it may take in all, how much of a conversation is
# read, how much may be sent, how many pictures and tools it may hold, and how long a woken model stays.
ASK_SILENT_S, ASK_LONGEST_S = 120, 1800
TOLD_MAX = 512 * 1024                   # a phone's account of one dictation, its sound apart
ASK_MAX_CHARS, ASK_MAX_BODY, ASK_MAX_PICTURES, ASK_MAX_TOOLS, ASK_LEASE_MIN = 60_000, 24 * 1024 * 1024, 4, 64, 30

# Managing models from another device. A wake is always a timed lease of up to 4 hours, the longest the
# Mac's own Models tab offers. "Forever" is set only at the machine itself.
LEASE_CAP_MIN = 240
LOAD_GRACE_S = 15               # how long past warm's own load deadline before lm net stops waiting
SPEECH = "hear"                 # the speech model's name in a wake or a release; lm warm takes the same word
# The only settings another device may see and change, each to one of the values offered for it. Never agent.*,
# opencode.* or q.web: those decide what an agent on this machine is allowed to do.
SHARED_SETTINGS = re.compile(r"(models|see|review|hear)\..+|warm\.lease(_named)?|(gemini|gpt)\.model")
LEASES = ["15m", "30m", "1h", "2h", "4h"]
PINNED_AFTER_S = 365 * 86400    # a model pinned forever reports an unload time centuries away
MODEL_NAME = re.compile(r"[A-Za-z][A-Za-z0-9._:/-]{0,127}")
WARM_EXITS = {1: "load_failed", 2: "bad_lease", 10: "server_down", 11: "model_missing", 13: "load_timeout",
              14: "low_memory"}


class Settings:
    """Everything lm net reads from the environment, in one place."""

    env = os.environ
    home = pathlib.Path(env.get("LM_NET_HOME") or pathlib.Path.home() / ".config" / "lm" / "net")
    port = int(env.get("LM_NET_PORT") or 5119)
    log = pathlib.Path(env.get("LM_NET_LOG") or REPO / "logs" / "net-history.jsonl")
    see = env.get("LM_NET_SEE") or str(REPO / "bin" / "see")
    imagine = env.get("LM_NET_IMAGINE") or str(REPO / "imagine-kit" / "imagine")
    q = env.get("LM_NET_Q") or str(REPO / "bin" / "q")
    gemini = env.get("LM_NET_GEMINI") or str(REPO / "lib" / "gemini")
    warm = env.get("LM_NET_WARM") or str(REPO / "bin" / "warm")
    mem_room = env.get("LM_NET_MEM_ROOM") or str(REPO / "lib" / "mem-room")
    load_timeout = int(env.get("LM_NET_LOAD_TIMEOUT") or 120)
    pgrep = env.get("LM_NET_PGREP") or "pgrep"
    name = env.get("LM_NET_NAME") or ""
    tiers = {tier: os.environ.get(key) or models.written(key) for tier, key in models.TIER_KEYS.items()}


class NetError(Exception):
    """A refusal or failure with a stable `code`, an HTTP status and words for a person."""

    def __init__(self, code, plain, status=400):
        super().__init__(plain)
        self.code, self.plain, self.status = code, plain, status


def read_json(path, default):
    try:
        return json.loads(pathlib.Path(path).read_text())
    except (OSError, ValueError):
        return default


def write_json(path, data):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(path)


def this_name():
    return Settings.name or socket.gethostname().split(".")[0]


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def free_gb():
    """Memory this machine can hand out now, in GB. A large number when it cannot be read."""
    try:
        if platform.system() == "Darwin":
            vm = subprocess.run(["vm_stat"], capture_output=True, text=True).stdout
            page = int(vm.split("page size of ")[1].split()[0])
            count = lambda key: int(vm.split(key + ":")[1].split(".")[0])
            pages = sum(count(k) for k in ("Pages free", "Pages inactive", "Pages purgeable", "Pages speculative"))
            return pages * page / 2**30
        for line in pathlib.Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) / 2**20
    except (OSError, ValueError, IndexError):
        pass
    return 999.0


TAILNET = ipaddress.ip_network("100.64.0.0/10")     # the addresses Tailscale hands out, one device each


def tailnet_name(ip):
    """The name Tailscale vouches for at this address, or "" when it cannot vouch for one."""
    if not shutil.which("tailscale"):
        return ""
    try:
        out = subprocess.run(["tailscale", "whois", "--json", ip], capture_output=True, text=True, timeout=5)
        node = json.loads(out.stdout).get("Node", {})
        return (node.get("ComputedName") or node.get("Hostinfo", {}).get("Hostname") or "").lower()
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""


# What command line each coding server runs as. A process check, never a model call. Claude's is
# `claude remote-control`; Codex's daemon is `codex app-server` listening on a socket or port
# (a plain `codex app-server` over stdio is a plugin helper, not the server, and does not count).
CODING_SERVERS = {"claude_rc": r"claude.* remote-control", "codex": r"codex.* (remote-control|app-server .*--listen)"}


def coding_servers():
    """Whether the Claude Code and Codex remote servers are running on this machine: True, False,
    or None when the process list could not be read (unknown is never reported as stopped)."""
    found = {}
    for key, pattern in CODING_SERVERS.items():
        try:
            code = subprocess.run([Settings.pgrep, "-f", pattern], capture_output=True, timeout=5).returncode
        except (OSError, subprocess.SubprocessError):
            code = None
        found[key] = {0: True, 1: False}.get(code)
    return found


# The device list: who has asked to use this machine, and what the owner said.

class Devices:
    """The serving machine's list of devices and the owner's answer for each.

    A device is `approved`, `pending` (it asked and the owner has not answered),
    `off` (approved once, switched off for now) or `expected` (the owner named it
    before it ever connected). One answer covers every service. A separate `manage`
    mark lets a device load and unload models; approval never sets it.
    """

    def __init__(self, home):
        self.path = pathlib.Path(home) / "devices.json"
        self.lock = threading.Lock()

    def all(self):
        return read_json(self.path, [])

    def find(self, name):
        return next((d for d in self.all() if d["name"].lower() == name.lower()), None)

    def _save(self, rows):
        write_json(self.path, rows)

    @contextlib.contextmanager
    def held(self):
        """Hold the device list for one read-and-change, against this server and every other process.

        The owner's `lm net off` runs in its own process while a request may be updating the same
        file, so a lock inside one process is not enough: without this, a request that read the
        list before the owner's change would write its old copy back over it.
        """
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path.with_name("devices.lock"), "a+") as f:
                if fcntl:
                    fcntl.flock(f, fcntl.LOCK_EX)       # released when the file closes
                    yield
                    return
                msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
                try:
                    yield
                finally:
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)

    @staticmethod
    def _pick(rows, name):
        """The row a name means. A row with a key is a real device and wins over a name given ahead of time."""
        same = [d for d in rows if d["name"].lower() == name.lower()]
        return next((d for d in same if d.get("key")), same[0] if same else None)

    def meet(self, name, secret, ip, vouched=""):
        """Record a request from a device and return its row. Decides nothing the owner has not decided."""
        key = hashlib.sha256(secret.encode()).hexdigest()
        with self.held():
            rows = self.all()
            row = next((d for d in rows if d.get("key") == key), None)
            if row is None:
                expected = next((d for d in rows if d["state"] == "expected" and d["name"].lower() == name.lower()), None)
                if expected and vouched == name.lower():
                    # The owner named this device ahead of time and the network confirms who it is.
                    row = expected
                    row.update(key=key, state="approved", note="approved ahead of time, confirmed by Tailscale")
                else:
                    names = {d["name"].lower() for d in rows if d.get("key")}
                    taken = name.lower() in names
                    free = next(n for n in (name, *(f"{name}-{i}" for i in range(2, len(rows) + 3))) if n.lower() not in names)
                    row = {"name": free, "key": key, "state": "pending", "first_seen": now(),
                           "note": "uses a name another device already has" if taken else
                                   ("named ahead of time, but the network could not confirm it" if expected else "")}
                    rows.append(row)
            row.update(last_seen=now(), ip=ip, calls_itself=name)
            self._save(rows)
            return dict(row)

    def installs(self, row, here=""):
        """The names this device has gone by: its own, and those of the same app installed on it before.

        An app installed again comes with a new secret, so it is a new row here. What ties the two together is the
        Tailscale address, which belongs to one device, and the name the app gives itself. HERE is this machine's own
        address: everything that runs on this machine shares it, so it ties nothing together.
        """
        names, ip = {row["name"]}, row.get("ip", "")
        with contextlib.suppress(ValueError):
            if ip != here and ipaddress.ip_address(ip) in TAILNET:
                called = lambda d: d.get("calls_itself", d["name"]).lower()
                names |= {d["name"] for d in self.all() if d.get("key") and d.get("ip") == ip and called(d) == called(row)}
        return names

    def decide(self, name, state):
        """The owner's answer for a device: approved or off. Naming an unknown device expects it.

        A device named ahead of time that then connected without Tailscale vouching for it has two
        rows, the name and the waiting device. Approving it approves the waiting device and drops the
        placeholder. A manage mark given to the placeholder is not carried over: nothing vouched for
        the device that connected, so the owner gives that mark again with `lm net manage`.
        """
        with self.held():
            rows = self.all()
            row = self._pick(rows, name)
            if row is None:
                if state != "approved":
                    raise NetError("no_such_device", f"There is no device called {name}.")
                row = {"name": name, "key": "", "state": "expected", "first_seen": now(), "note": "named ahead of time"}
                rows.append(row)
            elif not row.get("key"):
                row["state"] = "expected" if state == "approved" else "off"     # it has not connected yet
            else:
                row["state"] = state
                if state == "off":      # the name given ahead of time must not let the device back in under a new key
                    for d in rows:
                        if not d.get("key") and d["name"].lower() == name.lower():
                            d["state"] = "off"
                if state == "approved":
                    spare = [d for d in rows if d is not row and not d.get("key")
                             and d["name"].lower() == name.lower()]
                    row["manage"] = bool(row.get("manage"))
                    rows = [d for d in rows if not any(d is s for s in spare)]
            row["decided"] = now()
            self._save(rows)
            return dict(row)

    def mark(self, name, manage):
        """Give or take back a device's leave to load and unload models here. Approval is separate."""
        with self.held():
            rows = self.all()
            row = self._pick(rows, name)
            if row is None:
                raise NetError("no_such_device", f"There is no device called {name}.")
            row["manage"] = bool(manage)
            row["decided"] = now()
            self._save(rows)
            return dict(row)

    def forget(self, name):
        with self.held():
            rows = self.all()
            kept = [d for d in rows if d["name"].lower() != name.lower()]
            if len(kept) == len(rows):
                raise NetError("no_such_device", f"There is no device called {name}.")
            self._save(kept)


def log_request(device, service, verdict, secs=0, detail=""):
    """One line per request, allowed or refused, so the owner can see who used what."""
    Settings.log.parent.mkdir(parents=True, exist_ok=True)
    row = {"ts": now(), "device": device, "service": service, "verdict": verdict, "secs": secs}
    if detail:
        row["detail"] = detail[:200]
    with open(Settings.log, "a") as f:
        f.write(json.dumps(row) + "\n")


# The serving side.

class Host:
    """This machine as a server: the device list, one job at a time, and the work it offers."""

    def __init__(self, home=None, vouch=tailnet_name):
        self.devices = Devices(home or Settings.home)
        self.name = this_name()
        self.vouch = vouch
        self.busy = threading.Lock()
        self.waiting = 0
        self.count = threading.Lock()
        self.managing = threading.Lock()   # one wake or release at a time; status never waits on it
        self.manage_queue = threading.Lock()   # at most one more call queued behind it (see take_turn)
        self.dictations = hear_stream.Room(self.load_speech)
        self.traits = net_models.Traits(self.devices.path.with_name("models.json"), self.need_gb)

    def admit(self, name, secret, ip, service):
        """Return the device's row when it may use this machine; raise a refusal a person can act on otherwise."""
        if not name or len(secret) < 16:
            raise NetError("no_identity", "This request did not say which device it is from.", 401)
        known = self.devices.find(name)
        vouched = self.vouch(ip) if (known and known["state"] == "expected") else ""
        row = self.devices.meet(name, secret, ip, vouched)
        if row["state"] == "approved":
            return row
        host = self.name
        if row["state"] == "off":
            log_request(row["name"], service, "refused: switched off")
            raise NetError("switched_off", f"{host} has switched this device off for now.", 403)
        log_request(row["name"], service, "refused: waiting for approval")
        raise NetError("waiting", f"This device is waiting for approval on {host}. "
                       f"Its owner approves it once with: lm net approve {row['name']}", 403)

    def still_welcome(self, row, service):
        """The device's row as it is now, after a wait: the owner may have switched it off or taken its mark back."""
        fresh = next((d for d in self.devices.all() if d.get("key") == row["key"]), None)
        if not fresh or fresh["state"] != "approved":
            log_request(row["name"], service, "refused: switched off while it waited")
            raise NetError("switched_off", f"{self.name} has switched this device off for now.", 403)
        return fresh

    def run(self, job):
        """Run one piece of work now, or wait behind a few others; refuse when too many wait or memory is short."""
        with self.count:
            if self.waiting >= MAX_WAITING:
                raise NetError("busy", f"{self.name} is busy with other work. Try again in a minute.", 503)
            self.waiting += 1
        try:
            with self.busy:
                if free_gb() < MIN_FREE_GB:
                    raise NetError("low_memory", f"{self.name} is short on memory right now, so it did not start.", 503)
                return job()
        finally:
            with self.count:
                self.waiting -= 1

    def see(self, args):
        try:
            out = subprocess.run([Settings.see, *args], capture_output=True, text=True, timeout=JOB_TIMEOUT_S,
                                 env=dict(os.environ, NO_COLOR="1"))
        except subprocess.TimeoutExpired:
            raise NetError("timeout", "The vision model took too long on this picture and was stopped.", 502)
        except OSError:
            raise NetError("not_installed", f"{self.name} has no vision tool to run.", 502)
        if out.returncode != 0:
            raise NetError("see_failed", "The vision model could not read this picture.", 502)
        try:
            return json.loads(out.stdout)
        except ValueError:
            return {"text": out.stdout.strip()}

    def see_read(self, body, folder):
        picture = save_picture(body.get("image"), body.get("name"), folder)
        if body.get("text"):
            return {"text": self.see([picture, "--ocr"]).get("text", "")}
        # The words go in after --, so a question is never taken for an option such as --menubar, which pictures this Mac.
        got = self.see([picture, "--json", "--", str(body.get("question") or "Describe this picture.")])
        return {"answer": got.get("read") or got.get("answer") or got.get("text") or got}

    def see_diff(self, body, folder):
        a = save_picture(body.get("a"), body.get("a_name"), folder)
        b = save_picture(body.get("b"), body.get("b_name"), folder)
        got = self.see(["diff", a, b, "--json", "--", str(body.get("focus") or "What changed between the first and the second picture?")])
        return {"answer": got.get("read") or got.get("judged") or got.get("prose") or got.get("text") or got,
                "evidence_summary": got.get("summary")}

    def imagine_render(self, body, folder):
        """Draw one image for another device with this machine's image kit, and send the picture back."""
        req = body.get("request") or {}
        prompt = " ".join(str(req.get("prompt", "")).split())
        if not prompt:
            raise NetError("empty_prompt", "The request had no prompt.")
        args = ["gen", "--json"]
        for src in (body.get("sources") or [])[:4]:
            args += ["--from", save_picture(src.get("image"), src.get("name"), folder)]
        if req.get("use") == "start":
            args += ["--loose", str(float(req.get("strength") or 0.5))]
        for flag, key in (("--model", "model"), ("--style", "style"), ("--steps", "steps"), ("--seed", "seed")):
            if req.get(key) not in (None, ""):
                args += [flag, str(req[key])]
        if req.get("width") and req.get("height"):
            args += ["--size", f"{int(req['width'])}x{int(req['height'])}"]
        args += ["--", prompt]      # never read as an option, such as --from with a picture file of this Mac
        try:
            out = subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name("guard.py")), "run", "--tool", "net imagine", "--", Settings.imagine, *args], capture_output=True, text=True, timeout=RENDER_TIMEOUT_S,
                                 env=dict(os.environ, IMAGINE_KIT_NO_EXAMPLES="1", IMAGINE_KIT_DATA=str(self.devices.path.parent / "imagine")))
        except subprocess.TimeoutExpired:
            raise NetError("timeout", f"{self.name} took too long on this image and stopped.", 502)
        except OSError:
            raise NetError("not_installed", f"{self.name} has no image kit to run.", 502)
        if out.returncode != 0:
            words = out.stderr.strip().splitlines()
            raise NetError("render_failed", (words[0].replace("imagine: ", "", 1) if words else "The render failed.")
                           + (" " + words[1].strip() if len(words) > 1 else ""), 502)
        record = json.loads(out.stdout.strip().splitlines()[-1])
        picture = pathlib.Path(record["output"])
        keep = ("model", "mode", "steps", "guidance", "width", "height", "quant", "seed", "secs", "full_prompt")
        return {"image": base64.b64encode(picture.read_bytes()).decode(), "record": {k: record.get(k) for k in keep}}

    def ask(self, body, row, gone):
        """Answer a conversation, yielding {"delta"} as the model writes, {"thinking"} as it thinks,
        {"tool_call"} for a tool the asker should run, and {"done"} at the end.

        A local model that is not loaded is woken for a chat's length when the device may manage models;
        otherwise only the small one answers, and it unloads again afterwards. A Gemini model spends the
        owner's credit, so only a managing device may ask one. `gone()` says the asker has hung up,
        which stops the model. With `local` true the words stay here: any name that is not one of this
        Mac's own models is refused.
        """
        talk = conversation(body)
        model, only_here = body.get("model") or "small", body.get("local", False)
        if not isinstance(only_here, bool):
            raise NetError("bad_request", "local is true or false.")
        kind, name = next(((r["kind"], r["name"]) for r in self.chat_rows() if model in (r["name"], r["name"] + ":latest", *r["aliases"])), ("local", None))
        if only_here and kind != "local":
            raise NetError("leaves_mac", f"{name} runs in a cloud, and this question was to stay on {self.name}.", 403)
        if only_here and name is None:
            raise refusal("model_missing", self.name)
        with tempfile.TemporaryDirectory(prefix="lm-net-") as folder:
            if kind == "local":
                model = pick_model({"model": model})
                self.can_it(model, talk, body)
                if resident(self.loaded(), model) is None:
                    if row.get("manage"):
                        yield {"state": "waking", "model": model}
                        self.wake({"model": model, "minutes": ASK_LEASE_MIN}, row["name"])
                    elif not same_model(model, Settings.tiers["small"]):
                        raise refusal("not_manager", self.name)
                args, feed = self.local_call(model, talk, body, folder), None
            else:
                if kind != "gemini":
                    raise NetError("cannot_answer", f"{name} does not answer other devices. Ask it at {self.name}.", 400)
                if not row.get("manage"):
                    raise refusal("not_manager", self.name)
                args, feed = self.gemini_call(name, talk, body, folder)
            yield from self.answer(args, feed, gone)

    def chat_rows(self):
        """The models a question can name, as lib/models.py lists them."""
        cfg, rows, away = models.config(), {}, net_models.run_elsewhere()
        for tool in ("q", "gemini", "gpt"):
            for r in models.catalog(cfg, tool)[0]:
                if r["name"] in away:
                    r["kind"] = "cloud"
                    rows.setdefault(r["name"], r)
                if models.takes(tool, r) and r["kind"] in ("local", "gemini", "gpt", "cloud"):
                    rows.setdefault(r["name"], r)
        return list(rows.values())

    def can_it(self, model, talk, body):
        """Refuse what this model cannot do before it is loaded, rather than fail after a minute of loading."""
        can = self.traits.of([models.bare(model)], {})[models.bare(model)]
        for want, trait, words in ((any(m.get("images") for m in talk["messages"]), "vision", "read pictures"),
                                   (talk["tools"], "tools", "use tools")):
            if want and can.get(trait) is False:
                raise NetError("cannot_do", f"{model} cannot {words}.", 400)

    def local_call(self, model, talk, body, folder):
        """The command that asks a local model. The words go in through files: arguments show in ps, and q
        reads --system as a file when it names one, so another device's words must never be that name."""
        said, note = pathlib.Path(folder) / "talk.json", pathlib.Path(folder) / "system.txt"
        said.write_text(json.dumps(talk))
        args = [Settings.q, "--no-settings", "--no-route", "--stream-json", "-m", model, "--messages", str(said)]
        if effort_of(body):
            args += ["--effort", {"off": "low", "on": "high"}.get(effort_of(body), effort_of(body))]
        if str(body.get("system") or "").strip():
            note.write_text(str(body["system"]))
            args += ["--system", str(note)]
        last = next((m["content"] for m in reversed(talk["messages"]) if m["role"] == "user" and m["content"]), "(a picture)")
        return [*args, "--", last]

    def gemini_call(self, model, talk, body, folder):
        """The command that asks a Gemini model, with no tools and no reach into this Mac's files."""
        if talk["tools"] or any(m.get("images") or m["role"] == "tool" for m in talk["messages"]):
            raise NetError("cannot_do", f"{model} takes only words from another device.", 400)
        note = pathlib.Path(folder) / "system.txt"
        note.write_text(str(body.get("system") or "").strip() or "Answer plainly.")
        args = [Settings.gemini, "--direct", "--json", "--no-fallthrough", "--no-fallback-local", "-m", model, "--system", str(note)]
        if effort_of(body) in ("low", "medium", "high"):
            args += ["--effort", effort_of(body)]
        words = "\n".join(("User: " if m["role"] == "user" else "Assistant: ") + m["content"] for m in talk["messages"])
        return [*args, "--", "Give the assistant's next reply in the conversation above, and nothing else."], words

    def answer(self, args, feed, gone):
        """Run the command that asks a model and pass on what it writes, until it ends, the asker leaves or it falls silent."""
        try:
            job = subprocess.Popen(args, stdin=subprocess.PIPE if feed else subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, text=True, start_new_session=True)
        except OSError:
            raise NetError("not_installed", f"{self.name} has no text tool to run.", 502)
        pieces = queue.Queue()

        def read():
            if feed:
                with contextlib.suppress(OSError):
                    job.stdin.write(feed)
                    job.stdin.close()
            for line in job.stdout:
                pieces.put(line)
            pieces.put(None)
        threading.Thread(target=read, daemon=True).start()
        began = heard = time.time()
        try:
            while True:
                try:
                    line = pieces.get(timeout=0.25)
                except queue.Empty:
                    if gone():
                        raise NetError("hung_up", "The asker went away, so the answer was stopped.", 499)
                    if time.time() - heard > (ASK_SILENT_S if not feed else JOB_TIMEOUT_S) or time.time() - began > ASK_LONGEST_S:
                        raise NetError("too_slow", f"The model on {self.name} stopped answering.", 504)
                    continue
                heard = time.time()
                try:
                    got = json.loads(line) if line else {"t": "ended"}
                except ValueError:
                    continue
                if got.get("t") == "chunk":
                    yield {"delta": got.get("text", "")}
                elif got.get("t") == "thinking":
                    yield {"thinking": got.get("text", "")}
                elif got.get("t") == "tool_call":
                    yield {"tool_call": {"id": got.get("id") or secrets.token_hex(4), "name": got.get("name"), "args": got.get("arguments") or {}}}
                elif got.get("t") == "done" or got.get("ok"):
                    if got.get("text"):             # a cloud answer comes whole
                        yield {"delta": got["text"]}
                    yield {"done": True, "model": got.get("model"), "ms": got.get("ms"),
                           "tokens_in": got.get("tokens_in"), "tokens_out": got.get("tokens_out")}
                    return
                elif not line or got.get("t") == "error" or got.get("ok") is False:
                    raise NetError("ask_failed", f"The model on {self.name} did not answer.", 502)
        finally:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(job.pid, signal.SIGTERM)
            job.wait()
            job.stdout.close()

    ROUTES = {"/v1/see/read": ("see", "see_read"), "/v1/see/diff": ("see", "see_diff"),
              "/v1/imagine/render": ("imagine", "imagine_render")}
    MANAGE_ROUTES = {"/v1/warm": "wake", "/v1/release": "release", "/v1/settings": "change_setting", "/v1/downloads": "steer_download"}
    READ_ROUTES = {"/v1/status": "status", "/v1/models": "models", "/v1/settings": "settings",
                   "/v1/recent": "recent", "/v1/downloads": "downloads"}

    # Managing the models on this machine, for a device the owner marked with `lm net manage`.

    def warm(self, *args, timeout=30):
        """Run the warm tool, the same one the owner types. Returns its exit code (None when it ran
        past `timeout`) and its JSON answer."""
        try:
            out = subprocess.run([Settings.warm, *args], capture_output=True, text=True, timeout=timeout,
                                 env=dict(os.environ, NO_COLOR="1", WARM_LOAD_TIMEOUT=str(Settings.load_timeout)))
        except subprocess.TimeoutExpired:
            return None, {}
        except OSError:
            raise NetError("not_installed", f"{self.name} has no warm tool to run.", 502)
        try:
            return out.returncode, json.loads(out.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return out.returncode, {}

    def loaded(self):
        """What the model server holds right now, read from the server itself as `warm status --json` does."""
        code, got = self.warm("status", "--json", timeout=15)
        if code != 0 or "server" not in got:
            raise NetError("server_down", f"{self.name} could not read its model server.", 503)
        for row in got["resident"]:
            left = seconds_left(row.get("expires_at"))
            # An unload time that cannot be read counts as a pin, so a phone never unloads or
            # shortens something it cannot see the end of.
            row.update(size_gb=round((row.get("size") or 0) / 2**30, 1), pinned=left is None or left > PINNED_AFTER_S,
                       unloads_in_min=None if left is None or left > PINNED_AFTER_S else max(0, round(left / 60)))
        return got

    def status(self, row):
        """What a managing phone shows: what is loaded and until when, what could be woken, and free memory."""
        state = self.loaded()
        installed = state.get("installed")
        tiers = [{"tier": tier, "model": model, "max_minutes": LEASE_CAP_MIN,
                  "installed": None if installed is None else any(same_model(i, model) for i in installed),
                  "loaded": resident(state, model) is not None} for tier, model in Settings.tiers.items()]
        return {"host": self.name, "server": state["server"], "free_gb": round(free_gb(), 1),
                "resident": state["resident"], "loading": net_models.loading([r["name"] for r in state["resident"]], Settings.tiers.values()), "tiers": tiers, "may_manage": bool(row.get("manage")),
                "coding": coding_servers(), "speech": self.speech(state)}

    def speech(self, state):
        """The speech model behind lm hear: loaded or not, until when, and how long a start keeps it."""
        held = state.get("hear")
        until = held and held.get("until")
        hours = next((r["value"] for r in self.shared_settings() if r["key"] == "hear.keep_warm"), "30m")
        return {"name": SPEECH, "loaded": bool(held), "pinned": bool(held) and not until,
                "unloads_in_min": max(0, round((until - time.time()) / 60)) if until else None,
                "minutes": int(hours[:-1]) * (60 if hours[-1] == "h" else 1), "max_minutes": LEASE_CAP_MIN}

    def lm_settings(self, *args):
        """Run `lm settings`, the same one the owner types, so both follow one set of rules."""
        return subprocess.run([sys.executable, str(REPO / "lib" / "settings.py"), *args], capture_output=True, text=True, timeout=60)

    def shared_settings(self):
        try:
            rows = json.loads(self.lm_settings("list", "--json").stdout)
        except (ValueError, OSError, subprocess.SubprocessError):
            raise NetError("settings_unread", f"{self.name} could not read its settings.", 502)
        return [r for r in (self.shown(r) for r in rows if SHARED_SETTINGS.fullmatch(r["key"])) if r["choices"]]

    @staticmethod
    def shown(row):
        """One setting as another device gets it: enough to draw a control, and nothing about this Mac's files.
        One whose values cannot be listed, such as a list of names, has no choices and is not shared."""
        if row["type"] == "bool":
            choices = ["true", "false"]
        elif row["type"] == "lease":
            choices = LEASES
        elif row["type"] == "model" or row["key"] in ("models.vision", "models.image", *("models." + t for t in Settings.tiers)):
            choices = models.setting_values(row["key"], row["tools"][0])
        else:
            choices = row.get("choices") or (["off", *row["presets"]] if row.get("presets") else [])
        if choices and row["value"] not in choices:
            choices = [row["value"], *choices]
        return {**{k: row[k] for k in ("key", "title", "value", "default", "says")}, "choices": choices}

    def settings(self, row):
        """The settings another device may change, each with the values it can offer."""
        if not row.get("manage"):
            raise refusal("not_manager", self.name)
        return {"host": self.name, "settings": self.shared_settings()}

    def change_setting(self, body, device):
        """Change one shared setting to one of the values offered for it."""
        key, value = body.get("key"), body.get("value")
        self.take_turn(device)
        try:
            row = next((r for r in self.shared_settings() if r["key"] == key), None)
            if row is None:
                raise NetError("bad_setting", "That setting cannot be changed from another device.")
            if value not in row["choices"]:
                raise NetError("bad_value", f"{key} takes one of: {', '.join(row['choices'])}.")
            try:
                saved = json.loads(self.lm_settings("set", key, value, "--json").stdout.strip().splitlines()[-1])
            except (ValueError, IndexError, OSError, subprocess.SubprocessError):
                raise NetError("not_saved", f"{self.name} could not save that setting.", 502)
            return dict(self.shown(saved), to_do=saved["to_do"])
        finally:
            self.managing.release()

    def models(self, row):
        """Every model this Mac can answer a chat with, for a phone's model list and picker.

        The names are the ones every lm tool's -m takes (lib/models.py): the local models with
        their tier word, and the Gemini and GPT names, which answer from the cloud. A local row says
        its size, whether it is loaded now and the longest it may be woken for, which is all a phone
        needs to offer wake and release on it.
        """
        rows, manage = {r["name"]: r for r in self.chat_rows()}, bool(row.get("manage"))
        state = self.loaded()
        sizes = {models.bare(m["name"]): m.get("size", 0) for m in net_models.server("/api/tags").get("models") or []}
        traits = self.traits.of([n for n, r in rows.items() if r["kind"] == "local"], sizes)
        out = []
        for name, r in rows.items():
            local = r["kind"] == "local"
            res = resident(state, name) if local else None
            can = traits.get(name) or {}
            size = sizes.get(name) or can.get("size") if local else None
            out.append({"name": name, "kind": r["kind"], "use": "chat", "installed": True,
                        "answers": local or r["kind"] == "gemini" and manage and has_gemini_key(),
                        "tools": bool(can.get("tools")), "thinking": can.get("thinking") or (["low", "medium", "high"] if r["kind"] == "gemini" else []),
                        "context": can.get("context"), "needs_gb": can.get("needs_gb"), "tier": r.get("tier"), "aliases": r.get("aliases") or [],
                        "leaves_mac": not local, "vision": bool(can.get("vision", r.get("vision"))),
                        "size_gb": None if size is None else round(size / 2**30, 1),
                        "loaded": res is not None if local else None,
                        "max_minutes": LEASE_CAP_MIN if local else None,
                        "unloads_in_min": res.get("unloads_in_min") if res else None,
                        "pinned": bool(res.get("pinned")) if res else False})
        out += net_models.other_models(models.config())
        return {"host": self.name, "server": state["server"], "free_gb": round(free_gb(), 1),
                "may_manage": manage, "models": out, "speech": self.speech(state)}

    def recent(self, row):
        """What ran lately on this machine, for a device that may manage it."""
        if not row.get("manage"):
            raise refusal("not_manager", self.name)
        return {"host": self.name, "runs": net_models.recent(self.name, Settings.log)}

    def downloads(self, row):
        """Every model download on this machine, running or not."""
        worked, got = net_models.downloads("list")
        if not worked:
            raise NetError("downloads_unread", f"{self.name} could not read its downloads.", 502)
        return {"host": self.name, "downloads": net_models.download_rows(got)}

    def steer_download(self, body, device):
        """Pause or resume one download that is already on the list. It never starts a new one."""
        name, verb = body.get("name"), body.get("do")
        if verb not in ("pause", "resume"):
            raise NetError("bad_request", "A download can be paused or resumed.")
        if name not in [r["name"] for r in self.downloads({})["downloads"]]:
            raise NetError("no_such_download", "There is no such download.", 404)
        worked, got = net_models.downloads(verb, name)
        if not worked:
            raise NetError(got.get("code") or "download_failed", f"{self.name} could not {verb} that download.", 409)
        return self.downloads({})

    def need_gb(self, model):
        """Memory this model needs to load, from the same figure the memory guard's grants use; 0 when unknown."""
        try:
            out = subprocess.run([Settings.mem_room, "--need-gb", model], capture_output=True, text=True, timeout=15)
            return int(out.stdout.strip() or 0)
        except (OSError, ValueError, subprocess.SubprocessError):
            return 0

    def take_turn(self, device):
        """Wait for the one wake-or-release slot, then check the device may still manage.

        Only one call waits: a second gets `busy` at once, so a burst of requests cannot pile up
        threads. The device row is read again after the wait, so `lm net off` or `unmanage` given
        while a request waited still stops it.
        """
        if not self.manage_queue.acquire(blocking=False):
            raise NetError("busy", f"{self.name} is already loading or releasing a model. Try again in a minute.", 409)
        try:
            self.managing.acquire()
        finally:
            self.manage_queue.release()
        fresh = self.devices.find(device)
        if not fresh or fresh.get("state") != "approved" or not fresh.get("manage"):
            self.managing.release()
            raise refusal("not_manager", self.name)

    def wake(self, body, device):
        """Load one model for a set time. Never shortens a lease already running and never touches a pin."""
        if body.get("model") == SPEECH:
            return self.wake_speech(body.get("minutes"), device)
        model = pick_model(body)
        minutes = body.get("minutes")
        if type(minutes) is not int or not 0 < minutes <= LEASE_CAP_MIN:
            raise NetError("bad_lease", f"A wake needs a whole number of minutes from 1 to {LEASE_CAP_MIN}. "
                           "Keeping a model loaded forever is set only at the machine itself.")
        self.take_turn(device)
        try:
            return self._wake(model, minutes)
        finally:
            self.managing.release()

    def wake_speech(self, minutes, device):
        """Load the speech model. With no time given it stays as long as the hear.keep_warm setting says."""
        if minutes is not None and (type(minutes) is not int or not 0 < minutes <= LEASE_CAP_MIN):
            raise NetError("bad_lease", f"The speech model takes a whole number of minutes from 1 to {LEASE_CAP_MIN}.")
        self.take_turn(device)
        try:
            before = self.speech(self.loaded())
            minutes = minutes or before["minutes"]
            if before["pinned"] or (before["loaded"] and before["unloads_in_min"] > minutes):
                return dict(before, model=SPEECH, changed=False, why="pinned" if before["pinned"] else "longer_lease")
            code, _ = self.warm("on", SPEECH, f"{minutes}m", "--json", timeout=Settings.load_timeout + LOAD_GRACE_S)
            if code != 0:
                raise refusal("load_timeout" if code is None else "load_failed", self.name)
            after = self.speech(self.loaded())
            if not after["loaded"]:
                raise refusal("load_failed", self.name)
            return dict(after, model=SPEECH, changed=True)
        finally:
            self.managing.release()

    def load_speech(self):
        """Load the speech model for a dictation, or give it its full time again. Any approved device may talk,
        so this needs no "may manage" mark; it only ever adds time, by the hear.keep_warm setting."""
        try:
            with self.managing:
                before = self.speech(self.loaded())
                if before["pinned"] or (before["loaded"] and before["unloads_in_min"] >= before["minutes"]):
                    return
                if not before["loaded"] and free_gb() < MIN_FREE_GB:
                    raise refusal("low_memory", self.name)
                code, _ = self.warm("on", SPEECH, f"{before['minutes']}m", "--json", timeout=Settings.load_timeout + LOAD_GRACE_S)
                if code != 0:
                    raise refusal("load_timeout" if code is None else "load_failed", self.name)
        except NetError as err:
            raise hear_stream.Refused("low_memory" if err.code == "low_memory" else "model_failed", err.plain, retry=True)

    def release_speech(self, device, kept):
        """Unload the speech model now. One loaded for good at this machine goes only when KEPT says so."""
        self.take_turn(device)
        try:
            before = self.speech(self.loaded())
            if before["pinned"] and not kept:
                raise refusal("pinned", self.name)
            if before["loaded"]:
                self.warm("off", SPEECH, timeout=60)
                if self.speech(self.loaded())["loaded"]:
                    raise refusal("release_failed", self.name)
            return {"model": SPEECH, "released": before["loaded"]}
        finally:
            self.managing.release()

    def _wake(self, model, minutes):
        now_loaded = resident(self.loaded(), model)
        if now_loaded and now_loaded["pinned"]:
            return dict(model=now_loaded["name"], changed=False, why="pinned", expires_at=now_loaded["expires_at"])
        left = seconds_left(now_loaded["expires_at"]) if now_loaded else None
        if left is not None and left >= minutes * 60:
            return dict(model=now_loaded["name"], changed=False, why="longer_lease", expires_at=now_loaded["expires_at"])
        if now_loaded is None:
            need = self.need_gb(model)
            if not need:
                raise NetError("low_memory", f"{self.name} could not tell how much memory {model} needs, "
                               "so it did not risk loading it.", 503)
            if free_gb() < need:
                raise refusal("low_memory", self.name)
        code, _ = self.warm("on", model, f"{minutes}m", "--json", timeout=Settings.load_timeout + LOAD_GRACE_S)
        if code is None:
            raise refusal("load_timeout", self.name)
        if code != 0:
            raise refusal(WARM_EXITS.get(code, "load_failed"), self.name)
        after = resident(self.loaded(), model)
        if after is None:
            raise refusal("load_failed", self.name)
        return dict(model=after["name"], changed=True, minutes=minutes, expires_at=after["expires_at"])

    def release(self, body, device):
        """Unload exactly the one model named, now. One kept loaded at this machine goes only with "kept": true."""
        kept = body.get("kept") is True
        if body.get("model") == SPEECH:
            return self.release_speech(device, kept)
        model = pick_model(body)
        self.take_turn(device)
        try:
            state = self.loaded()
            row = resident(state, model)
            if row is None:
                return {"model": model, "released": False, "server": state["server"],
                        "resident": [r["name"] for r in state["resident"]]}
            if row["pinned"] and not kept:
                raise refusal("pinned", self.name)
            self.warm("off", row["name"], timeout=60)
            after = self.loaded()
            if resident(after, row["name"]) is not None:
                raise refusal("release_failed", self.name)
            return {"model": row["name"], "released": True, "server": after["server"],
                    "resident": [r["name"] for r in after["resident"]]}
        finally:
            self.managing.release()


def same_model(a, b):
    """Two names for one model: Ollama adds ":latest" to a name given without a tag."""
    return a == b or a == b + ":latest" or b == a + ":latest"


def resident(state, model):
    return next((r for r in state.get("resident", []) if same_model(r["name"], model)), None)


def seconds_left(expires_at):
    try:
        return datetime.fromisoformat(expires_at).timestamp() - time.time()
    except (TypeError, ValueError):
        return None


def pick_model(body):
    """The one model a wake or release is about: a tier word or one exact model name, never `all`."""
    asked = body.get("model") or body.get("tier")
    if not isinstance(asked, str) or not MODEL_NAME.fullmatch(asked) or asked in ("all", "forever") or ".." in asked:
        raise NetError("bad_model", "Name one model, or one of the tiers " + ", ".join(Settings.tiers) + ".")
    return Settings.tiers.get(asked, asked)


def has_gemini_key():
    return bool(os.environ.get("GEMINI_API_KEY")) or (pathlib.Path.home() / ".gemini" / ".env").is_file()


def effort_of(body):
    """How hard to think: off, on, low, medium or high; "" when the asker did not say."""
    asked = body.get("effort") or ""
    if asked not in ("", "off", "on", "low", "medium", "high"):
        raise NetError("bad_request", "The effort is one of off, on, low, medium and high.")
    return asked


def conversation(body):
    """Another device's conversation in the model server's own form: {messages, tools}. Its shape is checked
    here, and the oldest words go first when it is too long."""
    asked, out, pictures = body.get("messages"), [], 0
    if not isinstance(asked, list) or not all(isinstance(m, dict) for m in asked):
        raise NetError("bad_request", "A question needs a list of messages, each with a role and text.")
    for m in asked:
        call, result, text = m.get("tool_call"), m.get("tool_result"), m.get("text")
        if isinstance(result, dict):
            out.append({"role": "tool", "tool_name": str(result.get("name") or ""), "content": as_words(result.get("text", result.get("result")))})
            continue
        if text is None and isinstance(call, dict):
            text = ""
        if not isinstance(text, str):
            raise NetError("bad_request", "A question needs a list of messages, each with a role and text.")
        row = {"role": "user" if m.get("role") == "user" else "assistant", "content": text}
        if isinstance(call, dict):
            made = {"function": {"name": str(call.get("name") or ""), "arguments": call.get("args") if isinstance(call.get("args"), dict) else {}}}
            if out and out[-1].get("tool_calls") and not text:      # several calls made in one turn
                out[-1]["tool_calls"].append(made)
                continue
            row["tool_calls"] = [made]
        if m.get("images"):
            row["images"] = [picture_bytes(p) for p in m["images"]]
            pictures += len(row["images"])
        if text.strip() or len(row) > 2:
            out.append(row)
    if not out:
        raise NetError("empty_prompt", "There was no question to answer.")
    if pictures > ASK_MAX_PICTURES:
        raise NetError("too_big", f"A question takes at most {ASK_MAX_PICTURES} pictures.", 413)
    while len(out) > 1 and (sum(len(m["content"]) for m in out) > ASK_MAX_CHARS or out[0]["role"] == "tool"):
        out.pop(0)
    out[0]["content"] = out[0]["content"][-ASK_MAX_CHARS:]
    tools = body.get("tools") or []
    if not isinstance(tools, list) or len(tools) > ASK_MAX_TOOLS:
        raise NetError("bad_request", f"Tools come as a list of at most {ASK_MAX_TOOLS}.")
    made = []
    for t in tools:
        t = t.get("function", t) if isinstance(t, dict) else {}
        if not isinstance(t.get("name"), str) or not t["name"]:
            raise NetError("bad_request", "Each tool needs a name, a description and its parameters as a JSON schema.")
        made.append({"type": "function", "function": {"name": t["name"], "description": str(t.get("description") or ""),
                                                        "parameters": t.get("parameters") or {"type": "object", "properties": {}}}})
    return {"messages": out, "tools": made}


def as_words(result):
    return result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)


def picture_bytes(b64):
    """A picture as the model server takes it, once it is known to be one."""
    try:
        raw = base64.b64decode(b64 or "", validate=True)
    except (ValueError, TypeError):
        raw = b""
    if not (raw.startswith((b"\x89PNG", b"\xff\xd8\xff")) or raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"):
        raise NetError("not_a_picture", "A picture must be a PNG, JPEG or WebP file, sent as base64.")
    return b64


def refusal(code, host):
    """The fixed answer for each way managing a model can fail: a code for the caller, words for a person."""
    status, plain = {
        "not_manager": (403, f"This device may use {host}'s models but not load or release them. "
                             f"Its owner allows that with: lm net manage NAME"),
        "server_down": (503, f"{host}'s model server did not start."),
        "model_missing": (404, f"That model is not installed on {host}."),
        "low_memory": (503, f"{host} does not have enough free memory to load that model now."),
        "bad_lease": (400, "That time is not one this model allows."),
        "pinned": (409, f"That model is pinned at {host}. Release it there with: warm off"),
        "load_timeout": (504, f"{host} accepted the wake, but the model is still not loaded."),
        "load_failed": (502, f"{host} could not load that model."),
        "release_failed": (502, f"{host} tried to release that model, but it is still loaded."),
    }[code]
    return NetError(code, plain, status)


def save_picture(b64, name, folder):
    ext = (pathlib.Path(name or "").suffix or ".png").lower()
    if ext not in (".png", ".jpg", ".jpeg", ".heic", ".webp", ".tiff", ".gif"):
        raise NetError("not_a_picture", "That file is not a picture.")
    path = pathlib.Path(folder) / (secrets.token_hex(4) + ext)
    try:
        path.write_bytes(base64.b64decode(b64 or ""))
    except (ValueError, TypeError):
        raise NetError("not_a_picture", "The picture could not be read.")
    if path.stat().st_size < 100:
        raise NetError("empty_picture", "The picture arrived empty.")
    return str(path)


OC_ROUTES = re.compile(r"^/api/(session|event|agent|model|provider|command)(/|$)")
OC_BLOCKED = re.compile(r"/(shell|pty|permission|config|fs|file)(/|$)|\.\.")


def make_handler(host):
    class Handler(BaseHTTPRequestHandler):
        server_version = "lm-net/1"

        def log_message(self, *args):
            pass

        def reply(self, status, body):
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass   # the caller gave up waiting; the work it asked for is done and logged

        def who(self):
            secret = self.headers.get("Authorization", "").replace("Bearer ", "", 1).strip()
            # A device name is a short label; anything longer is cut so it cannot flood the log.
            return self.headers.get("X-LM-Device", "").strip()[:64], secret, self.client_address[0]

        def oc_proxy(self):
            """Pass a manager device's request to the leased opencode server (lm opencode serve), streamed.

            The device proves itself to lm net; lm net proves itself to opencode with the lease's
            password, which never leaves this machine. Only the content headers cross."""
            name, secret, ip = self.who()
            path = self.path[len("/v1/oc"):] or "/"
            route = path.split("?")[0]
            row = None
            try:
                size = int(self.headers.get("Content-Length") or 0)
                if size < 0 or size > MAX_BODY:
                    raise NetError("bad_request", "The request length is not valid.", 400)
                raw = self.rfile.read(size) if size else None
                row = host.admit(name, secret, ip, "/v1/oc")
                if not row.get("manage"):
                    raise NetError("not_manager", f"This device may use {host.name}'s models but not drive a coding "
                                                  "session. Its owner allows that with: lm net manage NAME", 403)
                # Sessions, their messages and events only. The server's own shell, terminal, file,
                # config and permission routes skip the hook gate, so they never cross.
                if not OC_ROUTES.match(route) or OC_BLOCKED.search(route):
                    raise NetError("oc_route_closed", "That part of the coding server is not open to other devices.", 403)
                sys.path.insert(0, str(REPO / "lib"))
                import ocserve
                lease = ocserve.read_lease()
                if not lease:
                    raise NetError("oc_not_serving", f"No coding server runs on {host.name}. "
                                                     "Start one there with: lm opencode serve", 503)
                u = urllib.parse.urlparse(lease["url"])
                conn = http.client.HTTPConnection(u.hostname, u.port, timeout=None)
                headers = {k: v for k, v in self.headers.items()
                           if k.lower() in ("content-type", "accept", "last-event-id")}
                headers["Authorization"] = lease["auth"]
                conn.request(self.command, path, body=raw, headers=headers)
                resp = conn.getresponse()
            except NetError as err:
                if err.code not in ("waiting", "switched_off"):
                    log_request(name or "unknown", "/v1/oc", "failed: " + err.code)
                return self.reply(err.status, {"ok": False, "code": err.code, "plain": err.plain})
            except OSError:
                log_request(row["name"], "/v1/oc", "failed: oc_unreachable")
                return self.reply(502, {"ok": False, "code": "oc_unreachable",
                                        "plain": f"The coding server on {host.name} did not answer."})
            log_request(row["name"], "/v1/oc" + path.split("?")[0], f"{self.command} {resp.status}")
            self.send_response(resp.status)
            for k in ("Content-Type", "Cache-Control"):
                if resp.getheader(k):
                    self.send_header(k, resp.getheader(k))
            self.end_headers()
            try:
                while True:
                    chunk = resp.read1(65536)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass   # the device went away; its stream ends here
            except (http.client.HTTPException, OSError):
                # The server died mid-answer. Say so on an event stream, and log it, so a device
                # never reads a dead server as a finished stream.
                log_request(row["name"], "/v1/oc" + route, "failed: oc_upstream_died")
                if "event-stream" in (resp.getheader("Content-Type") or ""):
                    with contextlib.suppress(OSError):
                        self.wfile.write(b'event: error\ndata: {"code": "oc_upstream_died"}\n\n')
                self.close_connection = True
            finally:
                conn.close()

        def ask(self):
            """Stream a local model's answer, one JSON object a line. A refusal before the first line is an
            ordinary JSON refusal; after it, a last line carries the code."""
            name, secret, ip = self.who()
            started, opened, verdict = time.time(), False, "ok"

            def gone():
                ready, _, _ = select.select([self.connection], [], [], 0)
                try:
                    return bool(ready) and self.connection.recv(1, socket.MSG_PEEK) == b""
                except OSError:
                    return True

            def send(line):
                nonlocal opened
                if not opened:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/x-ndjson")
                    self.end_headers()
                    opened = True
                self.wfile.write(json.dumps(line).encode() + b"\n")
                self.wfile.flush()

            def answer(body, row):
                # Closed here, not whenever Python gets to it, so a failed send stops the model at once.
                with contextlib.closing(host.ask(body, row, gone)) as lines:
                    for line in lines:
                        send(line)
            try:
                size = int(self.headers.get("Content-Length") or 0)
                if not 0 <= size <= ASK_MAX_BODY:
                    raise NetError("too_big", "That conversation is too long to send.", 413)
                raw = self.rfile.read(size)
                row = host.admit(name, secret, ip, "/v1/ask")
                body = json.loads(raw or b"{}")
                if not isinstance(body, dict):
                    raise ValueError("the body is not a JSON object")
                host.run(lambda: answer(body, host.still_welcome(row, "/v1/ask")))
            except NetError as err:
                verdict = None if err.code in ("waiting", "switched_off") else "stopped: hung up" if err.code == "hung_up" else "failed: " + err.code
                problem = {"ok": False, "code": err.code, "plain": err.plain, "error": err.plain}
                with contextlib.suppress(OSError):
                    send(problem) if opened else self.reply(err.status, problem)
            except (BrokenPipeError, ConnectionResetError):
                verdict = "stopped: hung up"
            except (ValueError, KeyError, TypeError):
                verdict = "failed: bad_request"
                self.reply(400, {"ok": False, "code": "bad_request", "plain": "The request could not be read."})
            if verdict:
                log_request(name or "unknown", "/v1/ask", verdict, round(time.time() - started))

        def hear(self):
            """Keep a line open for dictation. A refusal is an ordinary JSON one; after the line opens it is
            the speech stream's own (hear_stream.py)."""
            name, secret, ip = self.who()
            try:
                row = host.admit(name, secret, ip, "/v1/hear")
                key = self.headers.get("Sec-WebSocket-Key", "")
                if self.headers.get("Upgrade", "").lower() != "websocket" or not key:
                    raise NetError("bad_request", "This call opens a WebSocket.", 400)
            except NetError as err:
                if err.code not in ("waiting", "switched_off"):
                    log_request(name or "unknown", "/v1/hear", "failed: " + err.code)
                return self.reply(err.status, {"ok": False, "code": err.code, "plain": err.plain})
            self.protocol_version, self.close_connection = "HTTP/1.1", True
            self.send_response(101)
            self.send_header("Upgrade", "websocket")
            self.send_header("Connection", "Upgrade")
            self.send_header("Sec-WebSocket-Accept", hear_stream.accept_key(key))
            self.end_headers()
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

            def log(result, spoken, reading):
                verdict = result if result in ("ok", "cancelled") else "stopped: hung up" if result == "hung_up" else "failed: " + result
                log_request(row["name"], "/v1/hear", verdict, round(spoken), f"{spoken} s spoken, {reading} ms reading")

            def keep(record, sound):
                try:
                    phone_dictations.keep(row["name"], record, sound)
                except OSError as err:          # a full disk costs the history, never the dictation
                    print(f"lm net: a dictation was not kept: {err}", file=sys.stderr)
            with contextlib.suppress(hear_stream.Gone):
                host.dictations.talk(self.connection, log, keep)

        def hear_told(self):
            """Take a phone's own account of a dictation: what it typed, where, how it ended, and any sound it heard alone."""
            name, secret, ip = self.who()
            path = "/v1/hear/told"
            try:
                size = int(self.headers.get("Content-Length") or 0)
                if not 0 <= size <= MAX_BODY:
                    raise NetError("too_big", "That is too much for one dictation.", 413)
                raw = self.rfile.read(size)
                row = host.admit(name, secret, ip, path)
                account = json.loads(raw)
                sound = base64.b64decode(account.pop("sound", ""), validate=True)
                if not isinstance(account["id"], str) or not 0 < len(account["id"]) <= 64 or len(json.dumps(account)) > TOLD_MAX \
                        or not all(isinstance(account.get(k) or "", str) for k in ("typed", "app", "ended")):
                    raise ValueError
                phone_dictations.told(row["name"], account, sound)
            except NetError as err:
                if err.code not in ("waiting", "switched_off"):
                    log_request(name or "unknown", path, "failed: " + err.code)
                return self.reply(err.status, {"ok": False, "code": err.code, "plain": err.plain})
            except (ValueError, KeyError, TypeError, AttributeError):
                log_request(name or "unknown", path, "failed: bad_request")
                return self.reply(400, {"ok": False, "code": "bad_request", "plain": "The request could not be read."})
            except OSError:
                log_request(name or "unknown", path, "failed: not_kept")
                return self.reply(507, {"ok": False, "code": "not_kept", "plain": "The Mac could not save it."})
            log_request(row["name"], path, "ok")
            self.reply(200, {"ok": True})

        def hear_history(self, path):
            """What this phone dictated here: a page of it, one dictation in full, or its sound. Only ever the asking device's own."""
            name, secret, ip = self.who()
            try:
                row = host.admit(name, secret, ip, "/v1/hear/history")
                asked = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                key, _, part = path[len("/v1/hear/history"):].strip("/").partition("/")
                mine = host.devices.installs(row, self.connection.getsockname()[0])
                if not key:
                    many = asked.get("many", ["50"])[0]
                    out = phone_dictations.page(mine, asked.get("before", [""])[0], int(many) if many.isdigit() else 50)
                elif part == "sound":
                    found = phone_dictations.own(mine, key)
                    out = found and phone_dictations.sound_of(found[0][0])
                else:
                    out = None if part else phone_dictations.one(mine, key)
                if not out:
                    raise NetError("no_such_dictation", "This Mac has no such dictation of yours.", 404)
                if part == "sound":
                    log_request(row["name"], "/v1/hear/history", "ok", detail="sound")
                    return self.reply_file(out, "audio/wav")
            except NetError as err:
                if err.code not in ("waiting", "switched_off"):
                    log_request(name or "unknown", "/v1/hear/history", "failed: " + err.code)
                return self.reply(err.status, {"ok": False, "code": err.code, "plain": err.plain})
            log_request(row["name"], "/v1/hear/history", "ok")
            self.reply(200, dict(out, ok=True))

        def reply_file(self, path, kind):
            with open(path, "rb") as f:
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(os.fstat(f.fileno()).st_size))
                self.end_headers()
                with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                    shutil.copyfileobj(f, self.wfile)

        def oc_only(self):
            if self.path.startswith("/v1/oc/"):
                return self.oc_proxy()
            return self.reply(404, {"ok": False, "code": "not_found", "plain": "No such call."})

        do_PUT = do_PATCH = do_DELETE = oc_only

        def do_GET(self):
            path = self.path.split("?")[0]
            if path.startswith("/v1/oc/"):
                return self.oc_proxy()
            if path in host.READ_ROUTES:
                return self.read_out(path)
            if path == "/v1/hear/stream":
                return self.hear()
            if path.rstrip("/") == "/v1/hear/history" or path.startswith("/v1/hear/history/"):
                return self.hear_history(path)
            if path != "/v1/hello":
                return self.reply(404, {"ok": False, "code": "not_found", "plain": "No such call."})
            name, secret, ip = self.who()
            try:
                # Saying hello is how a new device asks for approval, so it is answered either way.
                known = host.devices.find(name) if name else None
                vouched = host.vouch(ip) if (known and known["state"] == "expected") else ""
                row = host.devices.meet(name, secret, ip, vouched) if name and len(secret) >= 16 else None
            except NetError as err:
                return self.reply(err.status, {"ok": False, "code": err.code, "plain": err.plain})
            self.reply(200, {"ok": True, "host": host.name, "services": list(SERVICES),
                             "device": {"name": row["name"], "state": row["state"]} if row else None,
                             "busy": host.busy.locked(), "free_gb": round(free_gb(), 1)})

        def read_out(self, path):
            """Answer a question about this machine, for any approved device. It never waits behind a job."""
            name, secret, ip = self.who()
            try:
                row = host.admit(name, secret, ip, path)
                out = getattr(host, host.READ_ROUTES[path])(row)
                log_request(row["name"], path, "ok")
                self.reply(200, dict(out, ok=True))
            except NetError as err:
                if err.code not in ("waiting", "switched_off"):
                    log_request(name or "unknown", path, "failed: " + err.code)
                self.reply(err.status, {"ok": False, "code": err.code, "plain": err.plain})

        def do_POST(self):
            path = self.path.split("?")[0]
            if path.startswith("/v1/oc/"):
                return self.oc_proxy()
            if path == "/v1/ask":
                return self.ask()
            if path == "/v1/hear/told":
                return self.hear_told()
            name, secret, ip = self.who()
            started = time.time()
            route = host.ROUTES.get(path)
            manage = host.MANAGE_ROUTES.get(path)
            detail = ""
            try:
                if route is None and manage is None:
                    raise NetError("not_found", "No such call.", 404)
                size = int(self.headers.get("Content-Length") or 0)
                if size < 0:
                    raise NetError("bad_request", "The request length is not valid.", 400)
                if size > MAX_BODY:
                    raise NetError("too_big", "That picture is too big to send.", 413)
                # Take the whole request before answering: refusing mid-upload reaches the
                # sender as a dropped connection, and they never see why they were refused.
                raw = self.rfile.read(size)
                row = host.admit(name, secret, ip, path)
                body = json.loads(raw or b"{}")
                if not isinstance(body, dict):
                    raise ValueError("the body is not a JSON object")
                if manage:
                    detail = " ".join(str(body[k]) for k in ("model", "tier", "minutes", "kept", "key", "value", "name", "do") if k in body)
                    if not row.get("manage"):
                        raise refusal("not_manager", host.name)
                    out = getattr(host, manage)(body, row["name"])
                    if out.get("changed") is False:
                        detail += ", left as is: " + out["why"]
                else:
                    with tempfile.TemporaryDirectory(prefix="lm-net-") as folder:
                        def work():
                            host.still_welcome(row, path)
                            return getattr(host, route[1])(body, folder)
                        out = host.run(work)
                secs = round(time.time() - started)
                log_request(row["name"], path, "ok", secs, detail)
                self.reply(200, dict(out, ok=True, seconds=secs))
            except NetError as err:
                if err.code not in ("waiting", "switched_off"):          # those two are logged where they are decided
                    log_request(name or "unknown", path, "failed: " + err.code, round(time.time() - started), detail)
                self.reply(err.status, {"ok": False, "code": err.code, "plain": err.plain})
            except (ValueError, KeyError, TypeError) as err:
                log_request(name or "unknown", path, "failed: bad_request", detail=str(err))
                self.reply(400, {"ok": False, "code": "bad_request", "plain": "The request could not be read."})

    return Handler


def tailscale_ip(tailscale=None):
    """This machine's Tailscale IPv4 address, or "" when Tailscale is absent or not connected."""
    try:
        out = subprocess.run([tailscale or shutil.which("tailscale") or "tailscale", "ip", "-4"],
                             capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return ""
    for line in out.stdout.split():
        if out.returncode == 0 and re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", line):
            return line
    return ""


def listen_addresses(bind=None, tailscale=None):
    """Where to listen, and a sentence saying so. This machine itself always; the Tailscale address
    when there is one; never every address, so the home network cannot reach it. `bind` overrides."""
    if bind:
        return [bind], f"Listening on {bind} only, as asked."
    ip = tailscale_ip(tailscale)
    if ip:
        return ["127.0.0.1", ip], f"Listening on this machine and on Tailscale ({ip}), not on the home network."
    return ["127.0.0.1"], ("Tailscale is not running here, so this listens on this machine only. Other devices "
                           "can reach it soon after Tailscale comes up.")


def open_servers(host, port, bind=None, tailscale=None):
    """Open one listening server per address. Returns the servers and the sentence to print."""
    addrs, note = listen_addresses(bind, tailscale)
    servers = []
    for addr in addrs:
        try:
            servers.append(ThreadingHTTPServer((addr, port if not servers else servers[0].server_address[1]),
                                               make_handler(host)))
        except OSError:
            if not servers:
                raise NetError("port_busy", f"Port {port} on {addr} could not be opened (in use, or not an address "
                                            "of this machine). Pass another: lm net serve --port N")
            note = f"Tailscale reported {addr}, which this machine could not listen on, so this listens on this machine only."
    return servers, note


def join_tailscale(host, port, tailscale=None, every=30):
    """Wait for Tailscale to come up, then listen there too. Returns the running server.

    At login this service starts before Tailscale does, and without this it would stay
    unreachable from every other device until someone restarted it."""
    while True:
        ip = tailscale_ip(tailscale)
        if ip:
            try:
                server = ThreadingHTTPServer((ip, port), make_handler(host))
            except OSError:
                pass  # the address is named before the machine holds it; the next look gets it
            else:
                threading.Thread(target=server.serve_forever, daemon=True).start()
                print(f"Tailscale is up. Listening there too ({ip}).", flush=True)
                return server
        time.sleep(every)


def serve(port, bind=None):
    host = Host()
    servers, note = open_servers(host, port, bind)
    if not bind and len(servers) == 1:
        threading.Thread(target=join_tailscale, args=(host, servers[0].server_address[1]), daemon=True).start()
    print(f"{this_name()} is offering its models to approved devices on port {servers[0].server_address[1]}.\n"
          f"{note}\n"
          "Leave this window open. Press Ctrl-C to stop. See who is asking: lm net devices", flush=True)
    for extra in servers[1:]:
        threading.Thread(target=extra.serve_forever, daemon=True).start()
    try:
        servers[0].serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


# The asking side: this device's identity, and the servers it knows.

def identity():
    """This device's name and its private key, made the first time it is needed."""
    path = Settings.home / "identity.json"
    me = read_json(path, None)
    if not me or not me.get("secret"):
        me = {"name": this_name(), "secret": secrets.token_hex(24)}
        write_json(path, me)
    return me


def servers():
    return read_json(Settings.home / "servers.json", [])


def call(url, path, body=None, timeout=RENDER_TIMEOUT_S + 30):
    """Ask a server to do something as this device. Returns its answer, or raises with its words."""
    me = identity()
    req = urllib.request.Request(url.rstrip("/") + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + me["secret"], "X-LM-Device": me["name"],
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as err:
        got = read_body(err)
        raise NetError(got.get("code", "refused"), got.get("plain", f"The server refused ({err.code})."), err.code)
    except (OSError, ValueError):
        raise NetError("unreachable", f"{url} did not answer. It may be asleep, off, or not serving.", 502)


def read_body(err):
    try:
        return json.loads(err.read())
    except (ValueError, OSError):
        return {}


def add_server(name, url):
    if "://" not in url:
        url = "http://" + url
    if url.count(":") < 2:
        url = f"{url}:{Settings.port}"
    hello = call(url, "/v1/hello", timeout=8)
    rows = [s for s in servers() if s["name"].lower() != name.lower()]
    rows.append({"name": name, "url": url, "host": hello.get("host", ""), "services": hello.get("services", []),
                 "added": now()})
    write_json(Settings.home / "servers.json", rows)
    return hello


# The command line.

def help_text():
    """The help screen, in the shape every lm tool uses (lib/helpfmt.py). `lm net -h` and `lm net help` print this one screen."""
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    from helpfmt import Screen, color_on
    sc = Screen(color=color_on(), show_all="--all" in sys.argv, cmd_all="lm net -h --all")
    sc.title("lm net", "let other devices use this machine's models, and use theirs")
    sc.section("USAGE")
    sc.row("usage", "lm net", "this device, the servers it knows, the devices that asked")
    sc.row("usage", "lm net serve", "offer this machine's models to approved devices")
    sc.row("usage", "lm net approve NAME", "yes for this device, for every service; works before it first asks")
    sc.row("usage", "lm net off NAME", "switch a device off; lm net on NAME brings it back")
    sc.row("usage", "lm net add NAME ADDRESS", "remember another machine as a server, and say hello to it")
    sc.row("usage", "lm net log [N]", "who used what, the last N requests (default 20)")
    sc.row("usage", "lm net status", "the default: identity, servers and devices", hidden=True)
    sc.row("usage", "lm net devices", "devices that asked to use this machine, and your answer for each", hidden=True)
    sc.row("usage", "lm net on NAME", "switch an approved device back on", hidden=True)
    sc.row("usage", "lm net manage NAME", "let an approved device load and release models", hidden=True)
    sc.row("usage", "lm net unmanage NAME", "take that back; the device keeps everything approval gives it", hidden=True)
    sc.row("usage", "lm net forget NAME", "remove a device from the list", hidden=True)
    sc.row("usage", "lm net servers", "the machines this device can ask", hidden=True)
    sc.row("usage", "lm net remove NAME", "forget a server", hidden=True)
    sc.row("usage", "lm net ping [NAME]", "is each server (or one) up, and are you approved", hidden=True)
    sc.row("usage", 'lm net read SERVER IMAGE ["q"]', "have a server's vision model read a picture", hidden=True)
    sc.row("usage", 'lm net diff SERVER A B ["q"]', "have a server say what changed between two pictures", hidden=True)
    sc.section("EXAMPLES")
    sc.row("example", "lm net serve", "offer this machine on itself and on Tailscale")
    sc.row("example", "lm net approve m5air", "approve a device once, for everything")
    sc.row("example", "lm net manage pi", "also let pi load and release models here, for a set time", hidden=True)
    sc.row("example", "lm net add studio 100.64.0.7", "remember another machine as a server", hidden=True)
    sc.row("example", "lm net ping", "is every server up, and are you approved", hidden=True)
    sc.section("OPTIONS")
    sc.row("option", "--json", "status, devices, servers, ping and log: print JSON")
    sc.row("option", "--port N", "serve: the port to offer on (default 5119)", hidden=True)
    sc.row("option", "--bind ADDR", "serve: listen on this one address instead of itself and Tailscale", hidden=True)
    sc.section("NOTES")
    sc.note("serve never listens on the home network. A device needs approval to use a service and a second mark, "
            "lm net manage, to load or release models.")
    sc.note("The calls a server answers and their refusal codes: docs/CAPABILITIES.md, section 8.", hidden=True)
    return "\n".join(sc.render())


def print_devices(rows):
    if not rows:
        return print("No device has asked to use this machine yet.")
    for d in rows:
        note = f"  ({d['note']})" if d.get("note") else ""
        manages = "  may manage models" if d.get("manage") else ""
        print(f"  {d['state']:<9} {d['name']:<20} last seen {d.get('last_seen', 'never')}{manages}{note}")
    if any(d["state"] == "pending" for d in rows):
        print("Approve one with: lm net approve NAME")


def cli(argv):
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    cmd, rest = (argv[0], argv[1:]) if argv else ("status", [])
    devices = Devices(Settings.home)
    if cmd in ("-h", "--help", "help") or "-h" in rest or "--help" in rest:
        return print(help_text())
    if cmd == "status":
        me, known, asked = identity(), servers(), devices.all()
        if as_json:
            return print(json.dumps({"name": me["name"], "servers": known, "devices": asked}))
        print(f"This device is {me['name']}.")
        print("Servers it can ask:" if known else "It knows no servers yet. Add one: lm net add NAME ADDRESS")
        for s in known:
            print(f"  {s['name']:<20} {s['url']}  offers {', '.join(s.get('services', [])) or 'nothing yet'}")
        print("Devices that asked to use this machine:")
        return print_devices(asked)
    if cmd == "serve":
        def option(flag):
            if flag not in rest:
                return None
            at = rest.index(flag) + 1
            if at >= len(rest) or rest[at].startswith("--"):
                raise NetError("bad_usage", f"Usage: lm net serve [--port N] [--bind ADDRESS] ({flag} needs a value)")
            return rest[at]
        port = option("--port")
        if port is not None and not (port.isdigit() and 0 < int(port) < 65536):
            raise NetError("bad_usage", f"--port needs a number from 1 to 65535, not {port!r}. Usage: lm net serve [--port N]")
        return serve(int(port) if port else Settings.port, option("--bind"))
    if cmd == "devices":
        return print(json.dumps(devices.all())) if as_json else print_devices(devices.all())
    if cmd in ("approve", "on", "off"):
        if not rest:
            raise NetError("bad_usage", f"Usage: lm net {cmd} NAME")
        row = devices.decide(rest[0], "off" if cmd == "off" else "approved")
        words = {"approved": "is approved for everything this machine offers",
                 "off": "is switched off; bring it back with: lm net on " + row["name"],
                 "expected": "will be approved the first time it connects over Tailscale"}[row["state"]]
        return print(f"{row['name']} {words}.")
    if cmd in ("manage", "unmanage"):
        if not rest:
            raise NetError("bad_usage", f"Usage: lm net {cmd} NAME")
        row = devices.mark(rest[0], cmd == "manage")
        if cmd == "unmanage":
            return print(f"{row['name']} may no longer load or release models here. It keeps what approval gives it.")
        print(f"{row['name']} may load models here for a set time and release them. It can never pin one forever.")
        if row["state"] != "approved":
            print(f"It is {row['state']} now, so this starts once it is approved: lm net approve {row['name']}")
        return None
    if cmd == "forget":
        if not rest:
            raise NetError("bad_usage", "Usage: lm net forget NAME")
        devices.forget(rest[0])
        return print(f"{rest[0]} is forgotten.")
    if cmd == "servers":
        known = servers()
        if as_json:
            return print(json.dumps(known))
        if not known:
            return print("No servers yet. Add one: lm net add NAME ADDRESS")
        for s in known:
            print(f"  {s['name']:<20} {s['url']}  offers {', '.join(s.get('services', [])) or 'nothing yet'}")
        return None
    if cmd == "add":
        if len(rest) < 2:
            raise NetError("bad_usage", "Usage: lm net add NAME ADDRESS")
        hello = add_server(rest[0], rest[1])
        state = (hello.get("device") or {}).get("state", "pending")
        print(f"{rest[0]} is remembered ({hello.get('host')}, offers {', '.join(hello.get('services', []))}).")
        if state != "approved":
            print(f"This device is waiting for approval there. Its owner runs: lm net approve {identity()['name']}")
        return None
    if cmd == "remove":
        if not rest:
            raise NetError("bad_usage", "Usage: lm net remove NAME")
        write_json(Settings.home / "servers.json", [s for s in servers() if s["name"].lower() != rest[0].lower()])
        return print(f"{rest[0]} is removed.")
    if cmd == "ping":
        out = []
        for s in servers():
            if rest and s["name"].lower() != rest[0].lower():
                continue
            try:
                hello = call(s["url"], "/v1/hello", timeout=8)
                out.append({"name": s["name"], "up": True, "state": (hello.get("device") or {}).get("state"),
                            "busy": hello.get("busy"), "free_gb": hello.get("free_gb")})
            except NetError as err:
                out.append({"name": s["name"], "up": False, "why": err.plain})
        if as_json:
            return print(json.dumps(out))
        for o in out:
            print(f"  {o['name']:<20} " + (f"up, this device is {o['state']}" + (", busy" if o["busy"] else "")
                                           if o["up"] else "no answer: " + o["why"]))
        return None
    if cmd in ("read", "diff"):
        need = 2 if cmd == "read" else 3
        if len(rest) < need:
            raise NetError("bad_usage", "Usage: lm net read SERVER IMAGE [\"question\"]" if cmd == "read"
                           else "Usage: lm net diff SERVER IMAGE_A IMAGE_B [\"what to look at\"]")
        server = next((s for s in servers() if s["name"].lower() == rest[0].lower()), None)
        if server is None:
            raise NetError("no_such_server", f"There is no server called {rest[0]}. See them with: lm net servers")
        pack = lambda p: base64.b64encode(pathlib.Path(p).expanduser().read_bytes()).decode()
        try:
            if cmd == "read":
                body = {"image": pack(rest[1]), "name": rest[1], "question": " ".join(rest[2:])}
            else:
                body = {"a": pack(rest[1]), "a_name": rest[1], "b": pack(rest[2]), "b_name": rest[2],
                        "focus": " ".join(rest[3:])}
        except OSError as err:
            raise NetError("no_such_file", f"That picture could not be opened: {err.filename}")
        got = call(server["url"], f"/v1/see/{cmd}", body)
        if as_json:
            return print(json.dumps(got))
        answer = got.get("answer")
        return print(answer if isinstance(answer, str) else json.dumps(answer, indent=2))
    if cmd == "log":
        rows = Settings.log.read_text().splitlines() if Settings.log.is_file() else []
        rows = rows[-(int(rest[0]) if rest and rest[0].isdigit() else 20):]
        if as_json:
            return print("[" + ",".join(rows) + "]")
        if not rows:
            return print("No requests yet.")
        for r in map(json.loads, rows):
            print(f"  {r['ts']}  {r['device']:<16} {r['service']:<16} {r['verdict']}" + (f"  {r['secs']} s" if r.get("secs") else "")
                  + (f"  [{r['detail']}]" if r.get("detail") else ""))
        return None
    raise NetError("bad_usage", f"There is no command called {cmd}. Run: lm net help")


def main():
    try:
        cli(sys.argv[1:])
    except NetError as err:
        print(f"lm net: {err.plain}", file=sys.stderr)
        sys.exit(2 if err.code == "bad_usage" else 1)
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
