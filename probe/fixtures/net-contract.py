#!/usr/bin/env python3
"""Checks that lm net lets in only the devices its owner approved, and logs every request.

It starts a real lm net server on a spare port with a scratch settings folder
and stand-ins for the vision tool, the warm tool, the memory sizer and the
model server, then talks to it as several devices. No model is loaded and
nothing outside the scratch folder is touched.

What it does not cover: a real Tailscale lookup (a stand-in vouches for names),
a real vision read, a real model load, and two machines on a real network.

Run: python3 probe/fixtures/net-contract.py
"""
import base64
import contextlib
import datetime
import http.client
import json
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
import urllib.error
import urllib.request
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TMP = pathlib.Path(tempfile.mkdtemp(prefix="lm-net-test-"))
REPO = pathlib.Path(__file__).resolve().parents[2]


def stand_in(name, text):
    path = TMP / name
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return path


STAND_IN = stand_in("see", '#!/bin/sh\necho \'{"read": "a flat red square"}\'\n')
ASKED = TMP / "asked.json"
# q as lm net's /v1/ask sees it: keeps what it was called with, streams two pieces, and then, when the
# question holds "wait", keeps thinking until it is stopped.
FAKE_Q = stand_in("q", f"""#!{sys.executable}
import json, os, pathlib, sys, time
args, words = sys.argv[1:], sys.argv[-1]
at = args.index("--system") if "--system" in args else None
pathlib.Path({str(ASKED)!r}).write_text(json.dumps({{"args": args, "pid": os.getpid(),
    "system": pathlib.Path(args[at + 1]).read_text() if at else None,
    "talk": json.loads(pathlib.Path(args[args.index("--messages") + 1]).read_text())}}))
if "tool" in words:
    print(json.dumps({{"t": "thinking", "text": "hm"}}), flush=True)
    print(json.dumps({{"t": "tool_call", "id": "c1", "name": "look", "arguments": {{"at": "sky"}}}}), flush=True)
if "fail" in words:
    print(json.dumps({{"t": "error", "code": "server_down"}}), flush=True); sys.exit(10)
for piece in ("It is", " raining."):
    print(json.dumps({{"t": "chunk", "text": piece}}), flush=True)
if "wait" in words:
    time.sleep(60)
print(json.dumps({{"t": "done", "model": "stand-in", "ms": 5, "tokens_in": 7, "tokens_out": 3}}), flush=True)
""")
FAKE_GEMINI = stand_in("gemini", f"""#!{sys.executable}
import json, pathlib, sys
pathlib.Path({str(ASKED)!r}).write_text(json.dumps({{"args": sys.argv[1:], "words": sys.stdin.read()}}))
print(json.dumps({{"ok": True, "text": "Yes.", "model": "gemini-stand-in", "ms": 9}}))
""")
FAKE_STATE, FAKE_CALLS = TMP / "fake-state.json", TMP / "fake-calls.jsonl"
# The warm tool as lm net sees it: status --json, on MODEL TIME --json, off MODEL, against a state file.
FAKE_WARM = stand_in("warm", f"""#!{sys.executable}
import datetime, json, os, pathlib, sys, time
state_file, calls = pathlib.Path({str(FAKE_STATE)!r}), pathlib.Path({str(FAKE_CALLS)!r})
st, args = json.loads(state_file.read_text()), sys.argv[1:]
with open(calls, "a") as f:
    f.write(json.dumps({{"args": args, "load_timeout": os.environ.get("WARM_LOAD_TIMEOUT")}}) + "\\n")
up = st["server"] == "up"
if args == ["status", "--json"]:
    print(json.dumps({{"server": st["server"], "resident": st["resident"] if up else [],
                      "installed": st["installed"] if up else None, "hear": st.get("hear")}}))
    sys.exit(0)
if args[1:2] == ["hear"]:                       # the speech model, which is not one of the model server's
    st["hear"] = {{"model": "speech", "until": time.time() + 60 * int(args[2][:-1])}} if args[0] == "on" else None
    state_file.write_text(json.dumps(st))
    sys.exit(0)
if args[0] == "on":
    time.sleep(st["sleep"])
    if st["exit"]:
        print(json.dumps({{"ok": False, "code": "stand-in"}}))
        sys.exit(st["exit"])
    model, until = args[1], datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=int(args[2][:-1]))
    name = model if ":" in model else model + ":latest"
    st["resident"] = [r for r in st["resident"] if r["name"] != name] + [
        {{"name": name, "size": 4 * 2**30, "expires_at": until.isoformat()}}]
elif args[0] == "off":
    st["resident"] = [r for r in st["resident"] if r["name"] != args[1]]
state_file.write_text(json.dumps(st))
print(json.dumps({{"ok": True}}))
""")
FAKE_ROOM = stand_in("mem-room", f"""#!{sys.executable}
import json, pathlib, sys
print(json.loads(pathlib.Path({str(FAKE_STATE)!r}).read_text())["need"].get(sys.argv[2], 0))
""")
os.environ.update(LM_OC_SERVE_HOME=str(TMP / "oc-serve"), LM_NET_HOME=str(TMP / "host"), LM_NET_LOG=str(TMP / "net.jsonl"), LM_HEAR_PHONE_HOME=str(TMP / "phone"), LM_NET_SEE=str(STAND_IN), LM_NET_Q=str(FAKE_Q), LM_NET_GEMINI=str(FAKE_GEMINI),
                  LM_NET_WARM=str(FAKE_WARM), LM_NET_MEM_ROOM=str(FAKE_ROOM), LM_NET_LOAD_TIMEOUT="7",
                  LM_SETTINGS_FILE=str(TMP / "settings.toml"), LM_NET_NAME="testhost", IMAGINE_KIT_FAKE="1", IMAGINE_KIT_FAKE_STEP_S="0",
                  IMAGINE_KIT_FAKE_RAM_GB="64", IMAGINE_KIT_NO_EXAMPLES="1", IMAGINE_KIT_DATA=str(TMP / "kit-data"))
os.environ["LM_TEST"] = "1"
for tier_var in ("WARM_MODEL", "BIG_MODEL", "CODE_MODEL", "SWEEP_MODEL"):
    os.environ.pop(tier_var, None)
sys.path.insert(0, str(REPO / "lib"))
sys.path.insert(0, str(REPO / "imagine-kit"))
sys.path.insert(0, str(REPO / "probe" / "hear"))
import hear_stream  # noqa: E402
import kit    # noqa: E402
import lmnet  # noqa: E402
import net_models  # noqa: E402
import phone_dictations  # noqa: E402
import stream  # noqa: E402  (the phone's end of a dictation)

PICTURE = base64.b64encode(b"\x89PNG" + b"0" * 200).decode()
VOUCHED = {}                    # address -> the name the stand-in network vouches for
SMALL, SWEEP = "gemma4-e4b-warm:latest", "granite4:tiny-h"
PINNED = "2318-03-20T10:00:00.000000000+00:00"      # what the server reports for a model kept forever


CAN = {"gemma4-e4b-warm": ["completion", "vision", "tools", "thinking"], SWEEP: ["completion"]}
net_models.server = lambda path, body=None, timeout=3: {"models": [{"name": n, "size": 4 * 2**30} for n in (SMALL, SWEEP)]} if path == "/api/tags" else (
    {"capabilities": CAN[body["model"]], "model_info": {"x.context_length": 8192}} if body["model"] in CAN else {})
net_models.picture_models = lambda: [{"name": "klein", "title": "FLUX", "says": "", "kind": "image", "use": "picture", "leaves_mac": False, "installed": True}]


def unloads_in(minutes):
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=minutes)).isoformat()


def fake(**state):
    """Set what the stand-in model server holds, and forget the calls made to it so far."""
    FAKE_STATE.write_text(json.dumps(dict({"server": "up", "resident": [], "installed": [SMALL, SWEEP],
                                           "need": {"gemma4-e4b-warm": 6, SWEEP: 4}, "exit": 0, "sleep": 0}, **state)))
    FAKE_CALLS.write_text("")


def warm_calls(verb):
    return [c["args"] for c in map(json.loads, FAKE_CALLS.read_text().splitlines()) if c["args"][0] == verb]


def run_cli(*args):
    """Run lm net's command line as the owner would, in its own process."""
    return subprocess.run([sys.executable, str(REPO / "lib" / "lmnet.py"), *args], capture_output=True, text=True,
                          env=dict(os.environ, LM_NET_HOME=str(TMP / "host")), timeout=30)


class Contract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.host = lmnet.Host(TMP / "host", vouch=lambda ip: VOUCHED.get(ip, ""))
        cls.server = lmnet.ThreadingHTTPServer(("127.0.0.1", 0), lmnet.make_handler(cls.host))
        cls.url = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def as_device(self, name):
        """Become a device with its own key, as a second machine would be."""
        home = TMP / ("client-" + name)
        lmnet.Settings.home, lmnet.Settings.name = home, name
        self.addCleanup(setattr, lmnet.Settings, "home", TMP / "host")
        self.addCleanup(setattr, lmnet.Settings, "name", "testhost")

    def read(self):
        return lmnet.call(self.url, "/v1/see/read", {"image": PICTURE, "name": "a.png"})

    def refusal(self):
        with self.assertRaises(lmnet.NetError) as err:
            self.read()
        return err.exception

    def log_rows(self):
        return [json.loads(line) for line in (TMP / "net.jsonl").read_text().splitlines()]

    def test_a_new_device_is_refused_and_told_how_it_gets_approved(self):
        self.as_device("stranger")
        err = self.refusal()
        self.assertEqual((err.code, err.status), ("waiting", 403))
        self.assertIn("lm net approve stranger", err.plain)
        self.assertEqual(self.host.devices.find("stranger")["state"], "pending")

    def test_one_approval_covers_every_service_and_can_be_switched_off_and_on(self):
        self.as_device("laptop")
        self.assertEqual(self.refusal().code, "waiting")
        self.host.devices.decide("laptop", "approved")
        self.assertEqual(self.read()["answer"], "a flat red square")
        got = lmnet.call(self.url, "/v1/see/diff", {"a": PICTURE, "a_name": "a.png", "b": PICTURE, "b_name": "b.png"})
        self.assertTrue(got["ok"])
        self.host.devices.decide("laptop", "off")
        self.assertEqual(self.refusal().code, "switched_off")
        self.host.devices.decide("laptop", "approved")
        self.assertTrue(self.read()["ok"])

    def test_a_device_named_ahead_of_time_is_let_in_only_when_the_network_confirms_it(self):
        self.host.devices.decide("m5air", "approved")
        self.assertEqual(self.host.devices.find("m5air")["state"], "expected")
        self.as_device("m5air")
        self.assertEqual(self.refusal().code, "waiting")           # nobody vouches for this address yet
        self.host.devices.forget("m5air")
        self.host.devices.decide("m5air", "approved")
        VOUCHED["127.0.0.1"] = "m5air"
        self.addCleanup(VOUCHED.clear)
        self.assertTrue(self.read()["ok"])
        self.assertEqual(self.host.devices.find("m5air")["state"], "approved")

    def test_a_device_named_ahead_of_time_and_then_switched_off_is_not_let_in(self):
        self.host.devices.decide("slate", "approved")
        self.host.devices.mark("slate", True)
        self.host.devices.decide("slate", "off")
        VOUCHED["127.0.0.1"] = "slate"
        self.addCleanup(VOUCHED.clear)
        self.as_device("slate")
        self.assertEqual(self.refusal().code, "waiting")
        self.host.devices.forget("slate")
        for answer in ("approved", "off", "approved"):          # the owner may change their mind before it connects
            self.host.devices.decide("slate", answer)
        self.assertTrue(self.read()["ok"])

    def test_words_from_another_device_are_never_read_as_an_option(self):
        self.as_device("asker")
        self.refusal()
        self.host.devices.decide("asker", "approved")
        seen = []
        self.host.see = lambda args: seen.append(args) or {"read": "x"}
        self.addCleanup(self.host.__dict__.pop, "see")
        self.ask("/v1/see/read", {"image": PICTURE, "name": "a.png", "question": "--menubar"})
        self.ask("/v1/see/diff", {"a": PICTURE, "a_name": "a.png", "b": PICTURE, "b_name": "b.png", "focus": "--ui"})
        self.assertEqual([a[-2:] for a in seen], [["--", "--menubar"], ["--", "--ui"]])
        real, drawn = lmnet.subprocess.run, []
        lmnet.subprocess.run = lambda args, **k: drawn.append(args) or real(args, **k)
        self.addCleanup(setattr, lmnet.subprocess, "run", real)
        self.ask("/v1/imagine/render", {"request": {"prompt": "--from=/etc/hosts"}})
        self.assertEqual([a for a in drawn if "gen" in a][0][-2:], ["--", "--from=/etc/hosts"])

    def test_a_question_that_waited_is_refused_when_the_owner_changed_their_mind_meanwhile(self):
        fake()
        self.as_manager("spender")
        real, change = self.host.run, []
        self.host.run = lambda job: (change[0](), real(job))[1]      # the owner's answer comes while it waits its turn
        self.addCleanup(self.host.__dict__.pop, "run")
        question = {"model": lmnet.models.config()["GEMINI_MODEL"], "messages": [{"role": "user", "text": "hello"}]}
        change.append(lambda: self.host.devices.mark("spender", False))
        self.assertEqual(self.refused("/v1/ask", question).code, "not_manager")
        change[0] = lambda: self.host.devices.decide("spender", "off")
        self.assertEqual(self.refused("/v1/ask", question).code, "switched_off")

    def test_a_refusal_reaches_a_device_that_was_sending_a_large_picture(self):
        self.as_device("uploader")
        big = base64.b64encode(b"\x89PNG" + os.urandom(3 * 1024 * 1024)).decode()
        with self.assertRaises(lmnet.NetError) as err:
            lmnet.call(self.url, "/v1/see/read", {"image": big, "name": "big.png"})
        self.assertEqual(err.exception.code, "waiting")

    def test_a_second_device_cannot_borrow_an_approved_name(self):
        self.as_device("tablet")
        self.refusal()
        self.host.devices.decide("tablet", "approved")
        self.assertTrue(self.read()["ok"])
        lmnet.Settings.home = TMP / "client-impostor"                 # same name, a different key
        self.assertEqual(self.refusal().code, "waiting")
        self.assertEqual(self.host.devices.find("tablet-2")["state"], "pending")

    def test_an_app_installed_again_keeps_its_name_and_its_history_and_shares_neither(self):
        devices = lmnet.Devices(TMP / "installs")
        meet = lambda name, secret, ip: devices.meet(name, secret * 16, ip)
        first, again, third = (meet("pixel", s, "100.80.0.1") for s in "abc")
        self.assertEqual([r["name"] for r in (first, again, third)], ["pixel", "pixel-2", "pixel-3"], "each can be approved by its own name")
        self.assertEqual(devices.installs(third), {"pixel", "pixel-2", "pixel-3"})
        self.assertEqual(devices.installs(meet("pixel", "d", "100.80.0.2")), {"pixel-4"}, "another device that uses the name")
        self.assertEqual(devices.installs(meet("other app", "e", "100.80.0.1")), {"other app"})
        for ip in ("127.0.0.1", "192.168.1.5"):      # shared by everything on this machine, and handed out again by a router
            meet("lan", "f", ip)
            self.assertEqual(devices.installs(meet("lan", "g", ip)), {"lan-2"}, ip)
        self.assertEqual(devices.installs(third, here="100.80.0.1"), {"pixel-3"}, "emulators here all share this machine's address")
        phone_dictations.keep("pixel", {"id": "before", "began": time.time(), "result": "ok", "words": "before", "seconds": 1}, b"")
        self.assertEqual([d["id"] for d in phone_dictations.page(devices.installs(third))["dictations"]], ["before"])

    def test_a_request_with_no_identity_is_refused(self):
        with self.assertRaises(lmnet.NetError) as err:
            self.host.admit("", "", "127.0.0.1", "see")
        self.assertEqual(err.exception.status, 401)

    def test_every_request_is_logged_allowed_or_refused(self):
        self.as_device("logged")
        self.refusal()
        self.host.devices.decide("logged", "approved")
        self.read()
        mine = [r for r in self.log_rows() if r["device"] == "logged"]
        self.assertEqual([r["verdict"] for r in mine], ["refused: waiting for approval", "ok"])
        self.assertTrue(all(r["ts"] and r["service"] for r in mine))

    def test_hello_tells_a_device_where_it_stands_without_doing_any_work(self):
        self.as_device("greeter")
        hello = lmnet.call(self.url, "/v1/hello")
        self.assertEqual((hello["host"], hello["device"]["state"], hello["services"]), ("testhost", "pending", ["see", "imagine", "ask", "hear"]))

    def test_a_file_that_is_not_a_picture_is_refused(self):
        self.as_device("sender")
        self.refusal()
        self.host.devices.decide("sender", "approved")
        with self.assertRaises(lmnet.NetError) as err:
            lmnet.call(self.url, "/v1/see/read", {"image": PICTURE, "name": "notes.txt"})
        self.assertEqual(err.exception.code, "not_a_picture")

    def test_the_image_kit_draws_on_this_server_and_gets_the_picture_back(self):
        """The kit, as another device, sends a rework with a source image and saves what comes back."""
        self.as_device("studio-user")
        kit.Settings.net = TMP / "client-studio-user"
        self.assertEqual(kit.add_server("big", self.url)["device"]["state"], "pending")
        source = TMP / "src.png"
        kit.fake_png(source, 3, 320, 200)
        request = {"prompt": "make it blue", "sources": [str(source)], "server": "big", "seed": 12}
        with self.assertRaises(kit.KitError) as err:
            kit.render(kit.plan(request))
        self.assertEqual(err.exception.code, "waiting")
        me = kit.net_identity()["name"]                 # the kit names itself after the computer it is on
        self.host.devices.decide(me, "approved")
        entry = kit.render(kit.plan(request))
        self.assertEqual((entry["server"], entry["mode"], entry["seed"]), ("big", "edit", 12))
        self.assertTrue(pathlib.Path(entry["output"]).read_bytes().startswith(b"\x89PNG"))
        served = [r for r in self.log_rows() if r["device"] == me]
        self.assertEqual(served[-1]["service"], "/v1/imagine/render")
        self.assertEqual(served[-1]["verdict"], "ok")

    def test_the_kit_and_lm_net_read_the_same_identity_file(self):
        self.as_device("shared")
        kit.Settings.net = TMP / "client-shared"
        self.assertEqual(kit.net_identity(), lmnet.identity())

    def test_too_many_waiting_jobs_are_turned_away(self):
        self.host.waiting = lmnet.MAX_WAITING
        self.addCleanup(setattr, self.host, "waiting", 0)
        with self.assertRaises(lmnet.NetError) as err:
            self.host.run(lambda: 1)
        self.assertEqual(err.exception.code, "busy")

    def test_the_key_file_is_private_to_its_owner(self):
        self.as_device("keyed")
        lmnet.identity()
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE((TMP / "client-keyed" / "identity.json").stat().st_mode), 0o600)

    # Waking and releasing models from another device.

    def as_manager(self, name):
        """An approved device the owner has also marked as allowed to load and release models."""
        self.as_device(name)
        lmnet.call(self.url, "/v1/hello")
        self.host.devices.decide(name, "approved")
        self.host.devices.mark(name, True)

    def ask(self, path, body=None):
        return lmnet.call(self.url, path, body, timeout=30)

    def refused(self, path, body=None):
        with self.assertRaises(lmnet.NetError) as err:
            self.ask(path, body)
        return err.exception

    def test_status_is_for_approved_devices_and_tells_down_from_empty(self):
        fake(resident=[{"name": SWEEP, "size": 4 * 2**30, "expires_at": unloads_in(30)},
                       {"name": SMALL, "size": 6 * 2**30, "expires_at": PINNED}])
        self.as_device("viewer")
        self.assertEqual(self.refused("/v1/status").code, "waiting")
        self.host.devices.decide("viewer", "approved")
        got = self.ask("/v1/status")
        self.assertEqual((got["server"], got["may_manage"]), ("up", False))
        rows = {r["name"]: r for r in got["resident"]}
        self.assertEqual((rows[SMALL]["pinned"], rows[SWEEP]["pinned"]), (True, False))
        self.assertIn(rows[SWEEP]["unloads_in_min"], (29, 30))
        tiers = {t["tier"]: t for t in got["tiers"]}
        self.assertEqual((tiers["small"]["max_minutes"], tiers["sweep"]["max_minutes"], got["loading"]), (240, 240, None))
        self.assertEqual((tiers["sweep"]["loaded"], tiers["sweep"]["installed"], tiers["big"]["installed"]),
                         (True, True, False))
        self.assertIsInstance(got["free_gb"], float)
        fake(server="down")
        got = self.ask("/v1/status")
        self.assertEqual((got["server"], got["resident"]), ("down", []))

    def test_models_lists_every_chat_model_for_approved_devices_only(self):
        fake(resident=[{"name": SWEEP, "size": 4 * 2**30, "expires_at": unloads_in(30)}])
        self.as_device("picker")
        self.assertEqual(self.refused("/v1/models").code, "waiting")
        self.host.devices.decide("picker", "approved")
        got = self.ask("/v1/models")
        rows = {r["name"]: r for r in got["models"]}
        self.assertIn(SWEEP, rows)
        self.assertEqual((rows[SWEEP]["kind"], rows[SWEEP]["leaves_mac"], rows[SWEEP]["loaded"]), ("local", False, True))
        self.assertIn(rows[SWEEP]["unloads_in_min"], (29, 30))
        self.assertEqual({r["tier"]: r["max_minutes"] for r in got["models"] if r["tier"] in ("small", "sweep")},
                         {"small": 240, "sweep": 240})
        small = next(r for r in got["models"] if r["tier"] == "small")
        self.assertEqual([small[k] for k in ("use", "answers", "tools", "thinking", "vision", "context", "needs_gb", "size_gb")],
                         ["chat", True, True, ["off", "on"], True, 8192, 6, 4.0])
        self.assertEqual((rows[SWEEP]["tools"], rows[SWEEP]["thinking"]), (False, []))
        self.assertEqual({r["use"] for r in got["models"]}, {"chat", "picture", "see"} | {r["use"] for r in got["models"] if r["kind"] == "embed"})
        self.assertFalse(any(r["answers"] for r in got["models"] if r["use"] != "chat" or r["kind"] in ("gpt", "gemini")),
                         "a cloud model spends the owner's money, so it answers no device that may not manage")
        self.assertIsInstance(got["free_gb"], float)
        self.assertFalse(got["may_manage"])
        self.host.devices.mark("picker", True)
        self.assertTrue(self.ask("/v1/models")["may_manage"])
        cloud = [r for r in got["models"] if r["leaves_mac"]]
        self.assertTrue(cloud and all(r["kind"] in ("gemini", "gpt", "cloud") and r["loaded"] is None for r in cloud), cloud)
        self.assertTrue(any(r["kind"] == "gemini" for r in cloud) and any(r["kind"] == "gpt" for r in cloud))

    def converse(self, body):
        """POST /v1/ask as the current device: (status, the JSON lines that came back)."""
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=20)
        self.addCleanup(c.close)
        c.request("POST", "/v1/ask", json.dumps(body), {"Authorization": "Bearer " + lmnet.Settings.name * 8,
                                                          "X-LM-Device": lmnet.Settings.name})
        return c

    def lines(self, body):
        r = self.converse(body).getresponse()
        return r.status, [json.loads(ln) for ln in r.read().splitlines()]

    def asker(self, name, manage=False):
        self.as_device(name)
        self.lines({"messages": []})                      # its first call is how it asks to be let in
        self.host.devices.decide(name, "approved")
        self.host.devices.mark(name, manage)

    def test_a_question_is_answered_in_pieces_only_for_an_approved_device(self):
        fake()
        self.as_device("chatphone")
        talk = {"system": "/etc/hosts", "messages": [{"role": "user", "text": "hi"}, {"role": "model", "text": "hello"},
                                                       {"role": "user", "text": "rain?"}]}
        ASKED.unlink(missing_ok=True)
        status, got = self.lines(talk)
        self.assertEqual((status, got[0]["code"], ASKED.exists()), (403, "waiting", False))
        self.asker("chatphone")
        status, got = self.lines(talk)
        self.assertEqual((status, [g.get("delta") for g in got[:2]], got[-1].get("done")), (200, ["It is", " raining."], True), got)
        asked = json.loads(ASKED.read_text())
        self.assertEqual([(m["role"], m["content"]) for m in asked["talk"]["messages"]], [("user", "hi"), ("assistant", "hello"), ("user", "rain?")])
        self.assertEqual((got[-1]["tokens_in"], got[-1]["tokens_out"]), (7, 3))
        self.assertIn("--no-settings", asked["args"])
        # A system note that names a file on this Mac is passed on as words, never opened.
        self.assertEqual(asked["system"], "/etc/hosts")
        self.assertEqual(warm_calls("on"), [], "a device that may not manage models wakes none")

    def test_a_managing_device_wakes_the_model_for_the_chat_and_is_told_so(self):
        fake()
        self.asker("chatmanager", manage=True)
        _, got = self.lines({"messages": [{"role": "user", "text": "rain?"}]})
        self.assertEqual((got[0].get("state"), got[-1].get("done")), ("waking", True), got)
        self.assertEqual([c[2] for c in warm_calls("on")], ["30m"])
        _, got = self.lines({"messages": [{"role": "user", "text": "rain?"}]})
        self.assertNotIn("state", got[0], "a loaded model is not woken again")

    def test_only_a_manager_can_ask_a_model_other_than_the_small_one_awake(self):
        fake()
        self.asker("chatsmall")
        status, got = self.lines({"model": "sweep", "messages": [{"role": "user", "text": "rain?"}]})
        self.assertEqual((status, got[0]["code"]), (403, "not_manager"))

    def test_a_model_calls_the_askers_tools_and_reads_what_they_said(self):
        fake()
        self.asker("chattools", manage=True)
        talk = [{"role": "user", "text": "look"}, {"role": "model", "tool_call": {"id": "a", "name": "look", "args": {"at": "sea"}}},
                {"role": "model", "tool_call": {"id": "b", "name": "look", "args": {}}}, {"role": "tool", "tool_result": {"id": "a", "name": "look", "text": "calm"}},
                {"role": "user", "text": "now use a tool", "images": [PICTURE]}]
        _, got = self.lines({"messages": talk, "effort": "on", "tools": [{"name": "look", "description": "Looks", "parameters": {"type": "object"}}]})
        self.assertIn({"thinking": "hm"}, got)
        self.assertIn({"tool_call": {"id": "c1", "name": "look", "args": {"at": "sky"}}}, got)
        asked = json.loads(ASKED.read_text())
        self.assertEqual(asked["args"][asked["args"].index("--effort") + 1], "high")
        self.assertEqual([m["role"] for m in asked["talk"]["messages"]], ["user", "assistant", "tool", "user"])
        self.assertEqual([c["function"]["arguments"] for c in asked["talk"]["messages"][1]["tool_calls"]], [{"at": "sea"}, {}])
        self.assertEqual((asked["talk"]["messages"][3]["images"], asked["talk"]["tools"][0]["function"]["name"]), ([PICTURE], "look"))
        for more, code in (({"model": SWEEP, "tools": [{"name": "look"}]}, "cannot_do"), ({"model": SWEEP, "messages": talk[-1:]}, "cannot_do"),
                           ({"messages": [{"role": "user", "text": "a", "images": ["bm8="]}]}, "not_a_picture"),
                           ({"messages": [{"role": "user", "text": "a", "images": [PICTURE] * 5}]}, "too_big"), ({"effort": "huge"}, "bad_request")):
            status, got = self.lines({"messages": [{"role": "user", "text": "a"}], **more})
            self.assertEqual((status >= 400, got[0]["code"]), (True, code), more)

    def test_a_cloud_model_answers_only_a_device_that_may_manage_and_never_gpt(self):
        fake()
        gemini = lmnet.models.config()["GEMINI_MODEL"]
        self.asker("chatcloud")
        self.assertEqual(self.lines({"model": gemini, "messages": [{"role": "user", "text": "hi"}]})[1][0]["code"], "not_manager")
        self.host.devices.mark("chatcloud", True)
        _, got = self.lines({"model": gemini, "messages": [{"role": "user", "text": "hi"}]})
        self.assertEqual((got[0]["delta"], got[1]["done"]), ("Yes.", True))
        asked = json.loads(ASKED.read_text())
        self.assertIn("--direct", asked["args"])
        self.assertEqual(asked["words"], "User: hi")
        gpt = lmnet.models.config()["GPT_MODEL"]
        self.assertEqual(self.lines({"model": gpt, "messages": [{"role": "user", "text": "hi"}]})[1][0]["code"], "cannot_answer")

    def test_a_question_kept_to_this_mac_reaches_no_cloud_model_by_any_name(self):
        fake()
        self.asker("chatprivate", manage=True)
        rows = [r for r in self.host.chat_rows() if r["kind"] in ("gemini", "gpt")]
        say = {"messages": [{"role": "user", "text": "hi"}], "local": True}
        ASKED.unlink(missing_ok=True)
        for name in [n for r in rows for n in (r["name"], *r["aliases"])]:
            status, got = self.lines({**say, "model": name})
            self.assertEqual((status, got[0]["code"], len(got)), (403, "leaves_mac", 1), name)
        for name, code in (("Neon", "model_missing"), ("no-such-model", "model_missing")):
            self.assertEqual(self.lines({**say, "model": name})[1][0]["code"], code)
        self.assertEqual(self.lines({**say, "local": "yes"})[1][0]["code"], "bad_request")
        self.assertEqual((ASKED.exists(), warm_calls("on")), (False, []), "nothing was asked and nothing woken")
        for model in ({}, {"model": "small"}, {"model": SMALL}):
            self.assertTrue(self.lines({**say, **model})[1][-1].get("done"), model)

    def test_a_cloud_model_in_the_model_servers_own_list_is_not_called_local(self):
        fake()
        store = TMP / "store"
        for name, settings in (("mine", {"remote_host": "https://example.com"}), ("here", {"model_format": "gguf"})):
            made = store / "manifests/registry.ollama.ai/library" / name / "latest"
            made.parent.mkdir(parents=True)
            made.write_text(json.dumps({"config": {"digest": "sha256:" + name}, "layers": []}))
            (store / "blobs").mkdir(exist_ok=True)
            (store / "blobs" / ("sha256-" + name)).write_text(json.dumps(settings))
        self.asker("chatcopy", manage=True)
        with unittest.mock.patch.dict(os.environ, OLLAMA_MODELS=str(store)):
            rows = {r["name"]: r for r in self.host.models({"manage": True})["models"]}
            self.assertEqual([(rows[n]["leaves_mac"], rows[n]["answers"]) for n in ("mine", "here")], [(True, False), (False, True)])
            for name in ("mine", "mine:latest"):
                self.assertEqual(self.lines({"model": name, "local": True, "messages": [{"role": "user", "text": "hi"}]})[1][0]["code"], "leaves_mac")

    def test_a_silent_model_is_stopped_and_a_slow_one_that_talks_is_not(self):
        fake()
        self.asker("chatslow", manage=True)
        self.addCleanup(setattr, lmnet, "ASK_SILENT_S", lmnet.ASK_SILENT_S)
        lmnet.ASK_SILENT_S = 1
        _, got = self.lines({"messages": [{"role": "user", "text": "wait"}]})
        self.assertEqual((got[-3]["delta"], got[-1]["code"]), ("It is", "too_slow"))

    def test_hanging_up_stops_the_model(self):
        fake()
        self.asker("chatstopper")
        c = self.converse({"messages": [{"role": "user", "text": "wait"}]})
        r = c.getresponse()
        self.assertEqual(json.loads(r.readline())["delta"], "It is")
        pid = json.loads(ASKED.read_text())["pid"]
        r.close()
        c.close()
        for _ in range(40):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.1)
        else:
            self.fail("the model was still running 4 s after the asker hung up")
        time.sleep(0.3)
        self.assertEqual(self.log_rows()[-1]["verdict"], "stopped: hung up")

    def test_a_failed_answer_ends_the_stream_or_the_request_with_its_code(self):
        fake()
        self.asker("chatfails", manage=True)
        _, got = self.lines({"messages": [{"role": "user", "text": "fail"}]})
        self.assertEqual((got[0].get("state"), got[-1].get("code")), ("waking", "ask_failed"))
        status, got = self.lines({"messages": [{"role": "user", "text": "fail"}]})
        self.assertEqual((status, got[0]["code"]), (502, "ask_failed"))
        for bad in ({}, {"messages": "hi"}, {"messages": [{"role": "user"}]}):
            self.assertEqual(self.lines(bad)[0], 400, bad)

    def test_approval_alone_does_not_let_a_device_wake_or_release_models(self):
        fake(resident=[{"name": SWEEP, "size": 4 * 2**30, "expires_at": unloads_in(5)}])
        self.as_device("borrower")
        lmnet.call(self.url, "/v1/hello")
        self.host.devices.decide("borrower", "approved")
        self.assertEqual(self.refused("/v1/warm", {"model": "sweep", "minutes": 1}).code, "not_manager")
        err = self.refused("/v1/release", {"model": SWEEP})
        self.assertEqual((err.code, err.status), ("not_manager", 403))
        self.assertEqual((warm_calls("on"), warm_calls("off")), ([], []))
        self.assertEqual(run_cli("manage", "borrower").returncode, 0)
        got = self.ask("/v1/warm", {"model": "sweep", "minutes": 30})
        self.assertEqual((got["model"], got["changed"]), (SWEEP, True))
        self.assertEqual(warm_calls("on"), [["on", SWEEP, "30m", "--json"]])
        sent = [c for c in map(json.loads, FAKE_CALLS.read_text().splitlines()) if c["args"][0] == "on"]
        self.assertEqual(sent[0]["load_timeout"], "7")              # lm net's own deadline reaches warm
        self.assertEqual(run_cli("unmanage", "borrower").returncode, 0)
        self.assertEqual(self.refused("/v1/release", {"model": SWEEP}).code, "not_manager")
        mine = [(r["service"], r["verdict"]) for r in self.log_rows() if r["device"] == "borrower"]
        self.assertEqual(mine, [("/v1/warm", "failed: not_manager"), ("/v1/release", "failed: not_manager"),
                                ("/v1/warm", "ok"), ("/v1/release", "failed: not_manager")])
        self.assertEqual(self.log_rows()[-2]["detail"], "sweep 30")

    def test_a_wake_takes_only_a_bounded_time(self):
        fake()
        self.as_manager("timer")
        for model, minutes in (("sweep", 0), ("sweep", -5), ("sweep", 241), ("small", 241), ("small", "forever"),
                               ("small", "30m"), ("small", 30.5), ("small", True), ("small", None)):
            self.assertEqual(self.refused("/v1/warm", {"model": model, "minutes": minutes}).code, "bad_lease",
                             (model, minutes))
        self.assertEqual(warm_calls("on"), [])
        self.ask("/v1/warm", {"model": "small", "minutes": 120})
        self.ask("/v1/warm", {"tier": "sweep", "minutes": 240})
        self.assertEqual([c[1:3] for c in warm_calls("on")], [["gemma4-e4b-warm", "120m"], [SWEEP, "240m"]])

    def test_a_wake_never_cuts_a_pin_or_a_longer_lease_short(self):
        fake(resident=[{"name": SMALL, "size": 1, "expires_at": PINNED},
                       {"name": SWEEP, "size": 1, "expires_at": unloads_in(50)}])
        self.as_manager("extender")
        got = self.ask("/v1/warm", {"model": "small", "minutes": 30})
        self.assertEqual((got["changed"], got["why"], got["expires_at"]), (False, "pinned", PINNED))
        got = self.ask("/v1/warm", {"model": "sweep", "minutes": 30})
        self.assertEqual((got["changed"], got["why"]), (False, "longer_lease"))
        self.assertEqual(warm_calls("on"), [])
        self.assertEqual(json.loads(FAKE_STATE.read_text())["resident"][0]["expires_at"], PINNED)
        self.assertTrue(self.ask("/v1/warm", {"model": "sweep", "minutes": 60})["changed"])
        self.assertEqual(warm_calls("on"), [["on", SWEEP, "60m", "--json"]])

    def test_a_wake_that_cannot_fit_in_free_memory_is_refused_before_anything_loads(self):
        fake(need={SWEEP: 12})
        self.as_manager("squeezer")
        real = lmnet.free_gb
        self.addCleanup(setattr, lmnet, "free_gb", real)
        lmnet.free_gb = lambda: 4.0
        err = self.refused("/v1/warm", {"model": "sweep", "minutes": 10})
        self.assertEqual((err.code, err.status), ("low_memory", 503))
        self.assertEqual(warm_calls("on"), [])
        fake(need={SWEEP: 12}, resident=[{"name": SWEEP, "size": 1, "expires_at": unloads_in(2)}])
        self.assertTrue(self.ask("/v1/warm", {"model": "sweep", "minutes": 10})["changed"])   # already loaded: no new memory

    def test_each_way_a_load_fails_reaches_the_device_as_its_own_code(self):
        self.as_manager("unlucky")
        for code, expected in ((1, "load_failed"), (10, "server_down"), (11, "model_missing"), (13, "load_timeout"),
                               (14, "low_memory"), (99, "load_failed")):
            fake(exit=code)
            self.assertEqual(self.refused("/v1/warm", {"model": "sweep", "minutes": 5}).code, expected, code)
        self.addCleanup(setattr, lmnet.Settings, "load_timeout", lmnet.Settings.load_timeout)
        self.addCleanup(setattr, lmnet, "LOAD_GRACE_S", lmnet.LOAD_GRACE_S)
        lmnet.Settings.load_timeout, lmnet.LOAD_GRACE_S = 1, 0
        fake(sleep=4)                                   # warm itself never gives up: lm net's own deadline answers
        started = time.time()
        err = self.refused("/v1/warm", {"model": "sweep", "minutes": 5})
        self.assertEqual((err.code, err.status), ("load_timeout", 504))
        self.assertLess(time.time() - started, 4)

    def test_a_release_unloads_exactly_the_one_model_named(self):
        fake(resident=[{"name": SWEEP, "size": 1, "expires_at": unloads_in(30)},
                       {"name": SMALL, "size": 1, "expires_at": unloads_in(30)}])
        self.as_manager("releaser")
        for bad in ("all", "forever", 'gemma4","keep_alive":-1', "../x", ""):
            self.assertEqual(self.refused("/v1/release", {"model": bad}).code, "bad_model", bad)
        self.assertEqual(self.refused("/v1/warm", {"model": "all", "minutes": 5}).code, "bad_model")
        self.assertEqual(warm_calls("off"), [])
        got = self.ask("/v1/release", {"model": SWEEP})
        self.assertEqual((got["released"], got["model"], got["resident"]), (True, SWEEP, [SMALL]))
        self.assertEqual(warm_calls("off"), [["off", SWEEP]])
        self.assertEqual([r["name"] for r in json.loads(FAKE_STATE.read_text())["resident"]], [SMALL])
        got = self.ask("/v1/release", {"model": SWEEP})
        self.assertEqual((got["released"], got["resident"]), (False, [SMALL]))
        self.assertEqual(self.ask("/v1/release", {"tier": "small"})["model"], SMALL)
        self.assertEqual(warm_calls("off"), [["off", SWEEP], ["off", SMALL]])
        fake(resident=[{"name": SMALL, "size": 1, "expires_at": PINNED}])
        err = self.refused("/v1/release", {"model": "small"})
        self.assertEqual((err.code, err.status), ("pinned", 409))
        self.assertEqual(warm_calls("off"), [])
        fake(server="down")
        self.assertEqual(self.ask("/v1/release", {"model": "small"})["server"], "down")

    def test_the_speech_model_is_started_and_stopped_from_another_device(self):
        fake()
        self.as_device("wrist")
        lmnet.call(self.url, "/v1/hello")
        self.host.devices.decide("wrist", "approved")
        self.assertFalse(self.ask("/v1/status")["speech"]["loaded"], "any approved device can see it")
        self.assertEqual(self.refused("/v1/warm", {"model": "hear"}).code, "not_manager")
        self.assertEqual(self.refused("/v1/settings").code, "not_manager")
        self.host.devices.mark("wrist", True)
        got = self.ask("/v1/warm", {"model": "hear"})
        self.assertEqual((got["changed"], got["loaded"], warm_calls("on")), (True, True, [["on", "hear", "30m", "--json"]]))
        self.assertIn(self.ask("/v1/models")["speech"]["unloads_in_min"], (29, 30))
        self.assertEqual(self.ask("/v1/warm", {"model": "hear", "minutes": 5})["why"], "longer_lease")
        for bad in (0, 241, "30", True):
            self.assertEqual(self.refused("/v1/warm", {"model": "hear", "minutes": bad}).code, "bad_lease", bad)
        self.assertTrue(self.ask("/v1/release", {"model": "hear"})["released"])
        self.assertFalse(self.ask("/v1/release", {"model": "hear"})["released"], "nothing left to stop")
        fake(hear={"model": "speech", "until": 0})
        self.assertEqual(self.refused("/v1/release", {"model": "hear"}).code, "pinned")
        self.assertEqual(self.ask("/v1/warm", {"model": "hear"})["why"], "pinned")
        self.assertTrue(self.ask("/v1/release", {"model": "hear", "kept": True})["released"])

    def test_a_managing_device_changes_only_the_shared_settings_and_only_to_offered_values(self):
        fake()
        self.as_manager("tuner")
        rows = {r["key"]: r for r in self.ask("/v1/settings")["settings"]}
        self.assertFalse([k for k in rows if k.startswith(("agent.", "opencode.", "q."))], "what an agent may do is set at the Mac alone")
        self.assertTrue({"hear.keep_warm", "hear.key", "models.big", "see.model", "review.full", "warm.lease", "gemini.model", "gpt.model"} <= set(rows))
        self.assertFalse({"models.keep", "hear.names"} & set(rows), "a list of names has no values to offer")
        self.assertTrue(all(r["value"] in r["choices"] for r in rows.values()), rows)
        self.assertEqual((rows["hear.keep_warm"]["value"], rows["hear.key"]["choices"][0]), ("30m", "off"))
        self.assertEqual(self.ask("/v1/settings", {"key": "hear.keep_warm", "value": "1h"})["value"], "1h")
        self.assertEqual(self.ask("/v1/warm", {"model": "hear"})["minutes"], 60, "a start uses the new time")
        for key in ("q.effort", "q.web", "agent.web", "opencode.model", "models.keep"):
            self.assertEqual(self.refused("/v1/settings", {"key": key, "value": "true"}).code, "bad_setting", key)
        self.assertEqual(self.refused("/v1/settings", {"key": "hear.keep_warm", "value": "forever"}).code, "bad_value")
        self.assertEqual(self.refused("/v1/settings", {"key": "hear.keep_warm", "value": ["1h"]}).code, "bad_value")
        self.ask("/v1/settings", {"key": "hear.keep_warm", "value": "30m"})

    def test_recent_runs_say_what_ran_and_never_what_was_asked(self):
        logs = TMP / "recent" / "logs"
        logs.mkdir(parents=True)
        utc = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
        (logs / "q-history.jsonl").write_text("".join(json.dumps(r) + "\n" for r in (
            {"ts": utc(time.time() - 60), "model": SWEEP, "ms": 40, "prompt": "a private thing", "response": "secret"},
            {"ts": utc(time.time()), "model": SMALL, "ms": 50, "prompt": "a private thing", "error": "server_down"},
            {"ts": utc(time.time()), "model": SMALL, "ms": 60, "session": "test"})))
        (logs / "gpt-history.jsonl").write_text(json.dumps({"ts": utc(time.time() - 90), "model": "gpt", "ms": 30, "kind": "error", "response": "timeout: no reply"}) + "\n")
        (logs / "see-history.jsonl").write_text("".join(json.dumps({"ts": utc(time.time() - 200), "model": m, "ms": 20, "rc": rc}) + "\n" for m, rc in (("none (--no-read)", 0), ("none (read failed)", 1))))
        net = TMP / "recent" / "net.jsonl"
        net.write_text(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "device": "phone", "service": "/v1/ask", "verdict": "ok", "secs": 1}) + "\n")
        got = net_models.recent("mac", net, TMP / "recent")
        self.assertEqual([(r["device"], r["model"], r["ms"], r["ok"]) for r in got], [("phone", SMALL, 50, False), ("mac", SWEEP, 40, True), ("mac", "gpt", 30, False), ("mac", None, 20, False)])
        self.assertFalse("private" in json.dumps(got) or "secret" in json.dumps(got))
        self.as_device("looker")
        lmnet.call(self.url, "/v1/hello")
        self.host.devices.decide("looker", "approved")
        self.assertEqual(self.refused("/v1/recent").code, "not_manager")

    def test_a_load_begun_by_anyone_is_seen_until_the_server_lists_it(self):
        self.addCleanup(setattr, net_models, "weights", net_models.weights)
        net_models.weights = lambda: {"abc123def": ["twin:1b", SWEEP]}
        table = "01:05 /x/llama-server --model /m/blobs/sha256-abc123def --port 1\n   00:02 /bin/zsh\n"
        self.assertEqual(net_models.loading([], [SWEEP], table)["model"], SWEEP)
        self.assertIsNone(net_models.loading([SWEEP], [], table), "loaded under either of its names, it is not loading")
        self.assertEqual(net_models.loading([], [], "00:03 ollama runner --model mlx-one:4b --port 2")["model"], "mlx-one:4b")
        self.assertEqual(net_models.seconds("1-02:03:04"), 93784)

    def test_a_download_can_be_paused_and_resumed_but_never_started_from_another_device(self):
        asked = []
        self.addCleanup(setattr, net_models, "downloads", net_models.downloads)
        net_models.downloads = lambda *a: asked.append(a) or (True, {"downloads": [{"name": "big:1b", "status": "paused", "done": 5e8, "total": 1e9}]})
        self.as_manager("fetcher")
        self.assertEqual(self.ask("/v1/downloads")["downloads"], [{"name": "big:1b", "state": "paused", "done_gb": 0.5, "total_gb": 1.0, "bytes_a_second": None}])
        self.ask("/v1/downloads", {"name": "big:1b", "do": "resume"})
        self.assertIn(("resume", "big:1b"), asked)
        self.assertEqual(self.refused("/v1/downloads", {"name": "new:1b", "do": "resume"}).code, "no_such_download")
        self.assertEqual(self.refused("/v1/downloads", {"name": "big:1b", "do": "start"}).code, "bad_request")

    def test_switching_a_device_off_wins_over_a_request_already_in_flight(self):
        self.as_device("racer")
        self.refusal()
        self.host.devices.decide("racer", "approved")
        real_now, owner = lmnet.now, []

        def slow_now():
            # The first clock read happens while the request holds the device list it read.
            # The owner switches the device off from a terminal at that moment.
            if not owner:
                owner.append(subprocess.Popen([sys.executable, str(REPO / "lib" / "lmnet.py"), "off", "racer"],
                                              stdout=subprocess.DEVNULL, env=dict(os.environ, LM_NET_HOME=str(TMP / "host"))))
                time.sleep(1.5)
            return real_now()
        lmnet.now = slow_now
        self.addCleanup(setattr, lmnet, "now", real_now)
        with contextlib.suppress(lmnet.NetError):       # answered or refused, as the owner's change lands before or after its turn
            self.read()
        self.assertEqual(owner[0].wait(timeout=20), 0)
        self.assertEqual(self.host.devices.find("racer")["state"], "off")
        self.assertEqual(self.refusal().code, "switched_off")

    def test_approving_a_device_named_ahead_of_time_leaves_one_row_and_asks_for_the_mark_again(self):
        self.host.devices.decide("pi", "approved")
        self.host.devices.mark("pi", True)
        self.as_device("pi")
        self.assertEqual(self.refusal().code, "waiting")         # Tailscale could not vouch for it
        self.assertEqual(run_cli("approve", "pi").returncode, 0)
        rows = [d for d in self.host.devices.all() if d["name"] == "pi"]
        # Nothing vouched for the device that connected, so the placeholder's manage mark does not pass to it.
        self.assertEqual([(d["state"], d["manage"], bool(d["key"])) for d in rows], [("approved", False, True)])
        self.assertTrue(self.read()["ok"])

    def test_a_queued_wake_stops_when_its_device_loses_the_mark_and_a_third_is_told_busy(self):
        self.queued_wake("first", "second", "unmanage")

    def test_a_queued_wake_stops_when_its_device_is_switched_off(self):
        self.queued_wake("early", "late", "off")

    def queued_wake(self, front, behind, verb):
        """One device loads a model, another waits behind it, and the owner runs VERB on the one that waits."""
        fake(sleep=2)
        self.as_manager(front)
        first_key = lmnet.identity()
        self.as_manager(behind)
        second_key = lmnet.identity()
        answers = {}

        def wake(who, key):
            lmnet.identity = lambda: key
            try:
                answers[who] = lmnet.call(self.url, "/v1/warm", {"model": "sweep", "minutes": 5}, timeout=30)
            except lmnet.NetError as err:
                answers[who] = err.code
        real_identity = lmnet.identity
        self.addCleanup(setattr, lmnet, "identity", real_identity)
        one = threading.Thread(target=wake, args=("first", first_key)); one.start(); time.sleep(0.5)
        two = threading.Thread(target=wake, args=("second", second_key)); two.start(); time.sleep(0.5)
        lmnet.identity = lambda: second_key
        self.assertEqual(self.refused("/v1/warm", {"model": "sweep", "minutes": 5}).code, "busy")
        self.assertEqual(run_cli(verb, behind).returncode, 0)
        one.join(20); two.join(20)
        self.assertTrue(answers["first"]["changed"])
        self.assertEqual(answers["second"], "not_manager")
        self.assertEqual(len(warm_calls("on")), 1)

    def test_a_model_of_unknown_size_is_not_loaded(self):
        fake(need={})
        self.as_manager("sizer")
        err = self.refused("/v1/warm", {"model": "sweep", "minutes": 5})
        self.assertEqual((err.code, err.status), ("low_memory", 503))
        self.assertEqual(warm_calls("on"), [])

    def test_an_unload_time_that_cannot_be_read_counts_as_a_pin(self):
        fake(resident=[{"name": SWEEP, "size": 1, "expires_at": "garbage"}])
        self.as_manager("reader")
        self.assertEqual(self.refused("/v1/release", {"model": SWEEP}).code, "pinned")
        self.assertEqual(self.ask("/v1/warm", {"model": "sweep", "minutes": 5})["why"], "pinned")
        self.assertEqual((warm_calls("off"), warm_calls("on")), ([], []))

    def test_a_negative_request_length_is_refused_at_once(self):
        import http.client
        conn = http.client.HTTPConnection(self.url.split("//")[1], timeout=5)
        conn.putrequest("POST", "/v1/warm")
        conn.putheader("Content-Length", "-1")
        conn.endheaders()
        self.assertEqual(conn.getresponse().status, 400)

    def test_status_says_whether_the_claude_and_codex_servers_run(self):
        self.as_device("coder")
        lmnet.call(self.url, "/v1/hello")
        self.host.devices.decide("coder", "approved")
        fake()
        processes = TMP / "processes.txt"
        lmnet.Settings.pgrep = str(stand_in("pgrep", f'#!/bin/sh\ngrep -Eq "$2" {processes}\n'))
        for listing, want in (("/usr/bin/vim notes\n", (False, False)),
                              ("/Users/x/.local/bin/claude remote-control --name x\n", (True, False)),
                              ("/Users/x/.local/bin/codex app-server --listen unix://\n", (False, True)),
                              ("/Users/x/.local/bin/codex app-server --stdio\n", (False, False))):
            processes.write_text(listing)
            got = self.ask("/v1/status")["coding"]
            self.assertEqual((got["claude_rc"], got["codex"]), want, listing)
        lmnet.Settings.pgrep = str(TMP / "no-such-pgrep")
        got = self.ask("/v1/status")["coding"]
        self.assertEqual((got["claude_rc"], got["codex"]), (None, None))       # unknown is not "stopped"
        lmnet.Settings.pgrep = "pgrep"

    def test_serving_listens_on_this_machine_and_tailscale_never_on_every_address(self):
        got = lambda out: lmnet.listen_addresses(None, tailscale=str(stand_in("ts", f"#!/bin/sh\n{out}\n")))
        addrs, note = got("echo 100.64.0.7; echo fd7a::1")
        self.assertEqual(addrs, ["127.0.0.1", "100.64.0.7"])
        self.assertNotIn("0.0.0.0", addrs)
        addrs, note = got("exit 1")
        self.assertEqual(addrs, ["127.0.0.1"])
        self.assertIn("Tailscale", note)
        self.assertEqual(lmnet.listen_addresses("192.168.1.5", tailscale="/nonexistent")[0], ["192.168.1.5"])

    def test_a_tailscale_address_this_machine_does_not_hold_leaves_localhost_only(self):
        servers, note = lmnet.open_servers(self.host, 0, None, tailscale=str(stand_in("ts2", "#!/bin/sh\necho 192.0.2.1\n")))
        self.addCleanup(lambda: [s.server_close() for s in servers])
        self.assertEqual([s.server_address[0] for s in servers], ["127.0.0.1"])
        self.assertIn("192.0.2.1", note)

    def test_serve_started_before_tailscale_joins_it_once_it_is_up(self):
        # The stand-in names 127.0.0.1 because the address must be one this machine really holds.
        up = TMP / "tailscale-is-up"
        fake = stand_in("ts3", f"#!/bin/sh\n[ -e '{up}' ] || exit 1\necho 127.0.0.1\n")
        got = []
        waiting = threading.Thread(target=lambda: got.append(lmnet.join_tailscale(self.host, 0, str(fake), every=0.05)), daemon=True)
        waiting.start()
        time.sleep(0.3)
        self.assertEqual(got, [])                      # still down: nothing opened, still looking
        up.write_text("")
        waiting.join(10)
        self.assertEqual(len(got), 1)
        self.addCleanup(got[0].server_close)
        self.addCleanup(got[0].shutdown)
        conn = http.client.HTTPConnection("127.0.0.1", got[0].server_address[1], timeout=10)
        self.addCleanup(conn.close)
        conn.request("GET", "/v1/hello")
        self.assertEqual(conn.getresponse().status, 200)

    def test_serve_with_a_bad_port_says_so_and_exits_2(self):
        for args in (("serve", "--port"), ("serve", "--port", "abc"), ("serve", "--port", "99999")):
            out = run_cli(*args)
            self.assertEqual(out.returncode, 2, args)
            self.assertNotIn("Traceback", out.stderr)
            self.assertIn("--port", out.stderr)

    def test_the_log_shows_the_model_and_lease_a_wake_was_asked_for(self):
        lmnet.log_request("phone", "/v1/warm", "ok", 3, "small 30")
        shown = run_cli("log", "1")
        self.assertIn("small 30", shown.stdout)

    def test_the_tier_names_match_config_sh(self):
        out = subprocess.run(["bash", "-c", 'source ./config.sh; echo "$WARM_MODEL $BIG_MODEL $CODE_MODEL $SWEEP_MODEL"'],
                             cwd=REPO, capture_output=True, text=True, env=os.environ)
        self.assertEqual(out.stdout.split(), [lmnet.Settings.tiers[t] for t in ("small", "big", "code", "sweep")])


    # The coding server: lm net passes a manager device through to lm opencode serve, nobody else.

    def lease(self, up=True, pid=None):
        home = TMP / "oc-serve"
        home.mkdir(exist_ok=True)
        if not up:
            (home / "state.json").unlink(missing_ok=True)
            return
        srv = ThreadingHTTPServer(("127.0.0.1", 0), StandInOpencode)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        # A stand-in keeper: a live process whose command line is the real keeper's.
        keeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)", "ocserve.py", "_keep"])
        self.addCleanup(keeper.kill)
        (home / "state.json").write_text(json.dumps({
            "pid": pid or keeper.pid, "url": f"http://127.0.0.1:{srv.server_address[1]}", "password": "oc-pw",
            "until": time.time() + 600, "dir": str(TMP), "model": "", "gcc": "full"}))
        StandInOpencode.seen = []

    def raw(self, method, path, body=None):
        me = lmnet.identity()
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=30)
        conn.request(method, path, body=None if body is None else json.dumps(body),
                     headers={"Authorization": "Bearer " + me["secret"], "X-LM-Device": me["name"],
                              "Content-Type": "application/json"})
        return conn, conn.getresponse()

    def test_only_a_manager_device_reaches_the_coding_server(self):
        self.lease()
        self.as_device("oc-stranger")
        self.assertEqual(self.refused("/v1/oc/api/session", {}).code, "waiting")
        self.host.devices.decide("oc-stranger", "approved")
        self.assertEqual(self.refused("/v1/oc/api/session", {}).code, "not_manager")
        self.assertEqual(StandInOpencode.seen, [], "a refused device's request must never reach opencode")

    def test_a_manager_gets_through_and_its_own_key_never_does(self):
        self.lease()
        self.as_manager("oc-laptop")
        got = self.ask("/v1/oc/api/session", {"title": "from the phone"})
        self.assertEqual(got, {"got": {"title": "from the phone"}, "path": "/api/session"})
        sent = {k.lower(): v for k, v in StandInOpencode.seen[-1]["headers"].items()}
        self.assertTrue(sent["authorization"].startswith("Basic "))
        self.assertNotIn("x-lm-device", sent)
        self.assertNotIn(lmnet.identity()["secret"], json.dumps(sent))
        self.assertTrue(any(r["service"].startswith("/v1/oc/api/session") for r in self.log_rows() if "service" in r)
                        or any("/v1/oc" in json.dumps(r) for r in self.log_rows()))

    def test_events_stream_through_as_they_happen(self):
        self.lease()
        self.as_manager("oc-watcher")
        conn, resp = self.raw("GET", "/v1/oc/api/event")
        t0 = time.time()
        first = resp.fp.readline()
        self.assertIn(b'"n": 1', first)
        self.assertLess(time.time() - t0, 1.0, "the first event waited for the second: the stream is buffered")
        conn.close()

    def test_the_servers_own_shell_and_files_stay_closed(self):
        self.lease()
        self.as_manager("oc-prober")
        for path in ("/v1/oc/api/shell", "/v1/oc/api/session/s1/shell", "/v1/oc/api/pty",
                     "/v1/oc/api/experimental/fs/write", "/v1/oc/api/session/s1/permission/p1/reply",
                     "/v1/oc/api/session/../shell"):
            self.assertEqual(self.refused(path, {"command": "id"}).code, "oc_route_closed", path)
        self.assertEqual(StandInOpencode.seen, [], "a closed route reached opencode")

    def test_a_server_that_dies_mid_stream_is_reported(self):
        self.lease()
        self.as_manager("oc-mourner")
        conn, resp = self.raw("GET", "/v1/oc/api/event/die")
        body = resp.read()
        conn.close()
        self.assertIn(b"oc_upstream_died", body)

    def test_a_reused_pid_is_not_a_lease(self):
        self.lease(pid=os.getpid())
        self.as_manager("oc-late")
        self.assertEqual(self.refused("/v1/oc/api/session", {}).code, "oc_not_serving")
        self.assertEqual(StandInOpencode.seen, [], "the password went to a server that is not the lease's")

    def test_a_second_start_while_one_is_under_way_is_refused(self):
        import ocserve
        (TMP / "oc-serve").mkdir(exist_ok=True)
        lock = TMP / "oc-serve" / "start.lock"
        lock.write_text("")
        self.addCleanup(lock.unlink, missing_ok=True)
        self.assertEqual(ocserve.start(["--dir", str(TMP)]), 1)

    def test_no_lease_says_how_to_start_one(self):
        self.lease(up=False)
        self.as_manager("oc-early")
        err = self.refused("/v1/oc/api/session", {})
        self.assertEqual((err.code, err.status), ("oc_not_serving", 503))
        self.assertIn("lm opencode serve", err.plain)



OLLAMA = {}                     # how the stand-in model server answers: installed names, and what a load does

LOUD, QUIET = b"\x00\x20" * 1600, b"\x01\x00" * 1600        # a tenth of a second each


class Dictation(unittest.TestCase):
    """A phone talking to this machine, with a stand-in for the speech model that says how much sound it was given."""

    def setUp(self):
        fake(hear={"model": "speech", "until": time.time() + 3600})
        self.host = lmnet.Host(TMP / "host", vouch=lambda ip: "")
        self.server = lmnet.ThreadingHTTPServer(("127.0.0.1", 0), lmnet.make_handler(self.host))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.up, self.slow, self.broken, self.names, self.asked, self.tongue = True, 0, 0, [], [], "English"

        def ask(message, timeout=0):
            if message["op"] == "ping":
                return {"ok": True} if self.up else None
            time.sleep(0 if message["quick"] else self.slow)
            if self.broken:
                self.broken -= 1
                return None
            self.names.append(message["context"])
            self.asked.append(message["quick"])
            tenths = (os.path.getsize(message["wav"]) - 44) // 3200
            return {"ok": True, "segments": [{"text": " ".join(f"w{i}" for i in range(tenths)) + "?", "language": self.tongue}]}
        real = hear_stream.hear_serve.ask
        hear_stream.hear_serve.ask = ask
        self.addCleanup(setattr, hear_stream.hear_serve, "ask", real)
        # The names and languages set on this Mac are its owner's, and no part of a test.
        for module, name, stand_in in ((hear_stream.known, "known", lambda: "local-models"), (hear_stream.known, "saved", lambda: []),
                                       (hear_stream.edits, "setting", lambda key: "English, Hindi" if key == "hear.languages" else True)):
            self.addCleanup(setattr, module, name, getattr(module, name))
            setattr(module, name, stand_in)
        # A line renews the model on a thread of its own. Let it end here, or its load is counted by the next test.
        self.addCleanup(lambda: [t.join(10) for t in threading.enumerate() if "quietly" in t.name])
        self.host.devices.meet("talker", "k" * 32, "127.0.0.1", "")
        self.host.devices.decide("talker", "approved")

    def phone(self, name="talker", secret="k" * 32):
        got = stream.Phone(f"http://127.0.0.1:{self.server.server_address[1]}", name, secret)
        self.addCleanup(got.close)
        return got

    def begin(self, **more):
        phone = self.phone()
        self.assertEqual(phone.next(), {"type": "ready", "warm": self.up})
        phone.say({"type": "start", "id": "one", **more})
        return phone

    def test_words_come_while_talking_and_a_pause_finishes_a_sentence(self):
        phone = self.begin(context=["Redmi", "csync"])
        for _ in range(12):
            phone.sound(LOUD)
            time.sleep(0.02)
        first = phone.next()
        self.assertEqual((first["type"], first["n"]), ("partial", 0))
        self.assertNotIn("?", first["text"], "the model's guess at the end of a cut is not shown")
        for _ in range(10):
            phone.sound(QUIET)
        rest = phone.until("final")
        final = rest[-1]
        for a, b in zip([first, *rest], rest):
            self.assertTrue(b["text"].startswith(a["text"][:a["settled"]]), "settled words never change")
        self.assertEqual((final["n"], final["from_ms"], final["text"][-1]), (0, 0, "?"))
        self.assertGreaterEqual(final["to_ms"], 1200)
        phone.sound(LOUD * 5)
        phone.say({"type": "stop"})
        got = phone.until("done")
        self.assertEqual([(m["n"]) for m in got if m["type"] == "final"], [1])
        self.assertEqual({k: got[-1][k] for k in ("finals", "cancelled", "id", "to_ms")}, {"finals": 2, "cancelled": False, "id": "one", "to_ms": 2700})
        self.assertEqual(set(self.names), {"Redmi,csync", "Redmi,csync,local-models"}, "a piece of a word or two is read with every name")

    def test_the_phone_hears_that_the_mac_keeps_up_when_there_are_no_new_words(self):
        for sound, said in ((QUIET, "silence"), (LOUD, "the same words again")):
            real, hear_stream.hear_serve.ask = hear_stream.hear_serve.ask, lambda m, timeout=0: (
                {"ok": True} if m["op"] == "ping" else {"ok": True, "segments": [{"text": "um", "language": "English"}]})
            phone = self.begin()
            for _ in range(30):
                phone.sound(sound)
                time.sleep(0.02)
            phone.say({"type": "stop"})
            phone.until("done")
            hear_stream.hear_serve.ask = real
            gaps = [b - a for a, b in zip([0, *phone.reads], [*phone.reads, 3000])]
            self.assertLess(max(gaps), 1200, f"{said}: a phone that hears nothing for 1.2 s of sound takes the Mac for slow")
            self.assertGreaterEqual(min(gaps), 0, "it never goes back")

    def test_a_phone_that_asks_gets_the_whole_text_laid_out_for_its_app(self):
        said = "Send it to Sam. Scratch that. Bullet, the tabs. Bullet, the icons."
        real = hear_stream.hear_serve.ask
        hear_stream.hear_serve.ask = lambda m, timeout=0: {"ok": True} if m["op"] == "ping" else {"ok": True, "segments": [{"text": said, "language": "English"}]}
        try:
            for more, want in (({}, None), ({"tidy": True}, "- The tabs\n- The icons"), ({"tidy": True, "app": "com.whatsapp"}, "- The tabs\n- The icons"),
                               ({"tidy": True, "one_line": True}, "Bullet, the tabs. Bullet, the icons.")):
                phone = self.begin(**more)
                phone.sound(LOUD * 6)
                phone.say({"type": "stop"})
                got = phone.until("done")
                self.assertEqual(got[-1].get("text"), want, more)
                self.assertEqual([m["text"] for m in got if m["type"] == "final"], [said], "the sentences come first, as they were said")
                phone.close()
            hear_stream.pipeline.run, run = None, hear_stream.pipeline.run      # whatever breaks, the phone still gets its done
            try:
                phone = self.begin(tidy=True)
                phone.sound(LOUD * 6)
                phone.say({"type": "stop"})
                self.assertNotIn("text", phone.until("done")[-1])
            finally:
                hear_stream.pipeline.run = run
        finally:
            hear_stream.hear_serve.ask = real

    def test_a_voice_is_heard_however_quiet_the_phone_is(self):
        def found(*levels):
            pauses, out = hear_stream.Pauses(), []
            for level in levels:
                out.append(pauses.add([level, -level] * 240))
            return [o for o in out if o], pauses.said
        talk = [30, 90, 60, 100, 8, 70, 110, 40] * 12
        for loud in (0.5, 1, 30):                       # one phone sends a voice at 30 to 100, another at 3,000
            sentences, said = found(*[int(x * loud) for x in [4] * 5 + talk + [4] * 40])
            self.assertEqual((len(sentences), sentences[0][0] <= 6, abs(said - 101) < 4), (1, True, True), loud)
        for room in (0, 3, 30, 130, 600):
            self.assertEqual(found(*[room, room + 2, room + 1] * 200)[0][1:], [], "a steady room is no voice, once it has been heard")
        for talk in (range(600, 1301, 100), range(60, 161, 20)):
            self.assertEqual(found(*[*talk] * 60)[1], len(talk) * 60, "nobody has to stop for breath to be heard to the end")
        for start in ([5] * 34, [5] * 34 + [12, 19, 26, 32, 39, 46, 53]):
            talk = [60 + 100 * (i * 6 // 10 % 8) // 7 for i in range(480)]
            self.assertEqual(found(*start, *talk)[1], len(start) + len(talk), "a soft voice after a quiet moment, sudden or rising, is not taken for the room")
        room, word = [39, 57, 86, 48, 61, 44], [240, 400, 350, 300] * 8
        self.assertEqual(len(found(25, 2, 0, 0, 0, 2, 31, *(room * 32 + word) * 3, *room * 12)[0][1:]), 2, "the silence of a microphone switching on is not the room")
        self.assertEqual(found(*([55] * 3 + [5] * 30) * 20)[0], [], "a clock that ticks says nothing")

    def test_a_tap_and_a_language_nobody_speaks_here_give_no_stray_words(self):
        said = {}
        hear_stream.hear_serve.ask = lambda m, timeout=0: {"ok": True} if m["op"] == "ping" else {"ok": True, "segments": [
            {"text": t, "language": tongue} for t, tongue in [said[m["quick"]]] if t]}
        for careful, want in ((("", None), []), (("não", "Portuguese"), ["Yeah."]), (("हाँ", "Hindi"), ["हाँ"])):
            said.update({True: ("Yeah.", "English"), False: careful})
            phone = self.begin()
            phone.sound(LOUD * 2)
            phone.say({"type": "stop"})
            self.assertEqual([m["text"] for m in phone.until("done") if m["type"] == "final"], want)

    def test_a_number_said_figure_by_figure_is_typed_as_one(self):
        words = "nine eight seven six five four three two one zero".split()
        hear_stream.hear_serve.ask = lambda m, timeout=0: {"ok": True} if m["op"] == "ping" else {"ok": True, "segments": [
            {"text": " ".join(words[:max(1, (os.path.getsize(m["wav"]) - 44) // 6400)]).capitalize() + ".", "language": "English"}]}
        phone = self.begin()                            # as csync 5.13 does, without asking for tidy
        for _ in range(20):
            phone.sound(LOUD)
            time.sleep(0.02)
        phone.say({"type": "stop"})
        got = phone.until("done")
        self.assertEqual([m["text"] for m in got if m["type"] == "final"], ["9876543210"])
        self.assertEqual({m["settled"] for m in got if m["type"] == "partial"}, {0}, "no figure is settled while more may come")

    def test_sentences_are_read_again_in_stretches_that_end_at_a_pause(self):
        self.assertEqual(hear_stream.stretches([(0, 10), (12, 20), (22, 31), (40, 90), (91, 95)], 30), [[0, 1], [2], [3], [4]])

    def test_a_long_read_never_costs_a_sentence(self):
        spans, said = [(0, 10), (10, 20), (20, 30)], ["Please move the meeting.", "Kal subah doodh lana.", "The printer is upstairs."]
        def again(whole, alone=lambda a: said[a // 10]):
            return hear_stream.read_again(spans, said, 100, lambda a, b: whole if b - a > 10 else alone(a))
        self.assertEqual(again("Please move that meeting. Kal subah doodh lana. The printer's upstairs."), "Please move that meeting. Kal subah doodh lana. The printer's upstairs.")
        for lost in ("Please move the meeting. The printer is upstairs.", "", "Please move the meeting. " * 50):
            self.assertEqual(again(lost), " ".join(said), "read one by one, the sentence in the other language with its own words")
        self.assertEqual(again("", lambda a: "" if a == 10 else "and then " * 90), " ".join(said), "a sentence that comes out badly stays as it was")

    def test_the_line_is_heard_while_the_text_is_laid_out(self):
        real, held = hear_stream.tidied, threading.Event()
        hear_stream.tidied = lambda *a: held.wait(20) and "late"
        self.addCleanup(setattr, hear_stream, "tidied", real)
        self.addCleanup(held.set)
        phone = self.begin(tidy=True)
        phone.sound(LOUD * 6)
        phone.say({"type": "stop"})
        phone.until("tidying")
        began = time.time()
        phone.say({"type": "cancel"})
        phone.say({"type": "start", "id": "two"})
        phone.sound(LOUD * 6)
        phone.say({"type": "stop"})
        first = phone.until("done")[-1]
        self.assertEqual((first["id"], first["cancelled"], "text" in first), ("one", True, False))
        second = phone.until("done")[-1]
        phone.say({"type": "cancel"})                   # too late to matter, and no fault for the next one to trip over
        phone.say({"type": "start", "id": "three"})
        phone.say({"type": "stop"})
        self.assertEqual((second["id"], phone.next()["id"]), ("two", "three"))
        self.assertLess(time.time() - began, 5)

    def test_a_slow_careful_read_does_not_hold_up_the_end(self):
        phone = self.begin(context=["csync"])
        phone.sound(LOUD * 20)
        phone.until("partial")
        time.sleep(0.3)
        self.slow = 3
        began = time.time()
        phone.sound(LOUD * 5)
        phone.say({"type": "stop"})
        self.assertIn("w24", phone.until("final")[-1]["text"], "the quick words stand, to the last one")
        self.assertLess(time.time() - began, 2)

    def test_the_quick_model_shows_words_and_the_careful_pair_finishes_them(self):
        for self.tongue, names, quick, last in (("English", [], True, True), ("English", ["csync"], True, False), ("Hindi", [], False, False)):
            self.asked.clear()
            phone = self.begin(context=names)
            for _ in range(30):
                phone.sound(LOUD)
                time.sleep(0.02)
            self.assertEqual(self.asked[0], True, "the first words are the quick model's")
            self.assertEqual(self.asked[-1], quick, "the quick model knows English only")
            phone.sound(QUIET * 10)
            phone.until("final")
            self.assertEqual(self.asked[-1], last, "the pair is needed for names and other languages")
            phone.close()

    def test_a_short_or_soft_word_before_stop_is_still_read(self):
        for sound in (LOUD, b"\x50\x00" * 4800):
            phone = self.begin()
            phone.sound(sound)
            phone.say({"type": "stop"})
            self.assertEqual([m["type"] for m in phone.until("done") if m["type"] != "partial"], ["final", "done"])

    def test_silence_gives_no_words_and_no_error(self):
        phone = self.begin()
        phone.sound(b"\0\0" * 16000)
        phone.say({"type": "stop"})
        self.assertEqual((phone.next()["finals"], self.names), (0, []))

    def test_a_model_that_is_not_loaded_is_loaded_and_the_sound_sent_meanwhile_is_kept(self):
        self.up = False
        fake()
        load = self.host.dictations.model.load
        def slow_load():
            time.sleep(0.4)
            load()
            self.up = True
        self.host.dictations.model.load = slow_load
        phone = self.phone()
        self.assertEqual(phone.next(), {"type": "ready", "warm": False})
        phone.say({"type": "start", "id": "one"})
        phone.sound(LOUD * 6)
        phone.say({"type": "stop"})
        self.assertIn("w5", phone.until("final")[-1]["text"])
        self.assertEqual(warm_calls("on"), [["on", "hear", "30m", "--json"]], "loaded once, though this device may not manage models")

    def test_a_cut_line_is_picked_up_where_the_last_sentence_ended(self):
        phone = self.begin(from_ms=4000)
        phone.sound(LOUD * 6)
        phone.say({"type": "stop"})
        got = phone.until("done")
        self.assertEqual((got[-2]["from_ms"], got[-1]["to_ms"]), (4000, 4600))

    def test_cancel_and_a_dropped_line_free_the_place_and_are_logged(self):
        phone = self.begin()
        phone.sound(LOUD * 3)
        phone.say({"type": "cancel"})
        self.assertTrue(phone.until("done")[-1]["cancelled"])
        phone.say({"type": "start", "id": "two"})
        phone.sound(LOUD * 3)
        phone.next()
        phone.close()
        for _ in range(100):
            if not self.host.dictations.open:
                break
            time.sleep(0.02)
        self.assertEqual(self.host.dictations.open, 0)
        time.sleep(0.05)
        rows = [json.loads(r) for r in (TMP / "net.jsonl").read_text().splitlines()][-2:]
        self.assertEqual([(r["service"], r["verdict"]) for r in rows], [("/v1/hear", "cancelled"), ("/v1/hear", "stopped: hung up")])

    def kept(self, dictation):
        """The history's entry for one dictation, once it is written."""
        for _ in range(100):
            for folder, row in phone_dictations.rows():
                if row["id"] == dictation:
                    return folder, row
            time.sleep(0.02)
        self.fail(f"{dictation} was not kept")

    def tell(self, body, secret="k" * 32):
        req = urllib.request.Request(f"http://127.0.0.1:{self.server.server_address[1]}/v1/hear/told", json.dumps(body).encode(),
                                     {"Authorization": "Bearer " + secret, "X-LM-Device": "talker"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_every_dictation_is_kept_with_its_words_its_sound_and_how_it_ended(self):
        phone = self.phone()
        phone.next()
        phone.say({"type": "start", "id": "kept-1", "context": ["csync"]})
        phone.sound(LOUD * 12 + QUIET * 10)
        phone.until("final")
        phone.say({"type": "stop"})
        phone.until("done")
        folder, row = self.kept("kept-1")
        self.assertEqual((row["device"], row["result"], row["seconds"], row["warm"]), ("talker", "ok", 2.2, True))
        self.assertIn("w11", row["words"])
        self.assertEqual([m["type"] for m in row["messages"] if m["type"] != "read"][-2:], ["final", "done"])
        with wave.open(str(folder / "sound.wav")) as w:
            self.assertEqual((w.getframerate(), w.getnframes()), (16000, 35200))
        self.assertEqual(stat.S_IMODE(folder.stat().st_mode), 0o700, "a voice is for its owner only")
        phone.say({"type": "start", "id": "kept-2"})
        phone.sound(LOUD * 12)
        phone.until("partial")
        phone.close()
        row = self.kept("kept-2")[1]
        self.assertEqual((row["result"], row["words"]), ("hung_up", ""))
        self.assertIn("w", row["open"], "what was on the screen when the line went")
        self.assertTrue(row["line"])

    def test_the_phones_own_account_joins_the_macs_and_stands_alone_without_one(self):
        phone = self.phone()
        phone.next()
        phone.say({"type": "start", "id": "both"})
        phone.sound(LOUD * 6)
        phone.say({"type": "stop"})
        phone.until("done")
        self.kept("both")
        self.assertEqual(self.tell({"id": "both", "typed": "w0 w1", "app": "com.whatsapp", "ended": "stop"})[0], 200)
        row = self.kept("both")[1]
        self.assertEqual((row["result"], row["phone"]["typed"], row["phone"]["app"]), ("ok", "w0 w1", "com.whatsapp"))
        alone = {"id": "../alone", "typed": "hello", "ended": "mac away", "sound": base64.b64encode(LOUD).decode()}
        self.assertEqual(self.tell(alone)[0], 200)
        folder, row = self.kept("../alone")
        self.assertEqual((row["result"], row["phone"]["typed"], folder.parent), ("not_heard_here", "hello", phone_dictations.home()))
        self.assertNotIn("sound", row["phone"], "the sound is its own file")
        self.assertTrue((folder / "phone-sound.wav").exists())
        self.assertEqual(self.tell({"typed": "no id"})[0], 400)
        self.assertEqual(self.tell({"id": "x", "typed": ["a", "b"]})[0], 400, "the list of dictations could not show it")
        self.assertEqual(self.tell({"id": "older", "typed": "hi", "began": (time.time() - 172800) * 1000, "seconds": 8.4})[0], 200)
        row = self.kept("older")[1]
        self.assertEqual((round((time.time() - row["began"]) / 86400), row["seconds"]), (2, 8.4), "dated when it was said")
        phone_dictations.new_folder("talker", "full disk", time.time())      # nothing could be written into it
        self.assertEqual(self.tell({"id": "full disk", "typed": "hi"})[0], 200)
        phone_dictations.keep("talker", {"id": "older", "began": time.time(), "result": "hung_up", "words": "hi", "seconds": 8.4}, b"")
        self.assertEqual([(r["result"], r["phone"]["typed"]) for _, r in phone_dictations.rows() if r["id"] == "older"], [("hung_up", "hi")], "one dictation, one entry")
        self.assertEqual(self.tell({"id": "x"}, secret="z" * 32)[0], 403)

    def test_a_phone_reads_back_its_own_dictations_and_nobody_elses(self):
        def get(path, device="talker", secret="k" * 32):
            req = urllib.request.Request(f"http://127.0.0.1:{self.server.server_address[1]}/v1/hear/history{path}", headers={"Authorization": "Bearer " + secret, "X-LM-Device": device})
            try:
                with urllib.request.urlopen(req, timeout=10) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as e:
                return e.code, e.read()
        read = lambda path, **who: json.loads(get(path, **who)[1])
        phone = self.phone()
        phone.next()
        phone.say({"type": "start", "id": "mine"})
        phone.sound(QUIET * 10 + LOUD * 12)
        phone.say({"type": "stop"})
        phone.until("done")
        folder = self.kept("mine")[0]
        others = phone_dictations.keep("somebody", {"id": "theirs", "began": time.time(), "result": "ok", "words": "a secret", "seconds": 1}, LOUD)
        first = read("?many=1")
        self.assertEqual([(d["key"], d["id"], d["sound"]) for d in first["dictations"]], [(folder.name, "mine", True)])
        self.assertNotIn("a secret", str(read("")))
        if first["more"]:
            self.assertLess(read(f"?before={first['more']}")["dictations"][0]["key"], folder.name, "the next page goes on where this one ended")
        whole = read("/" + folder.name)
        self.assertEqual((len(whole["levels"]), max(whole["levels"]), max(whole["levels"][:80])), (200, 100, 0), "the wave: quiet first, then a voice")
        self.assertEqual(" ".join(x["text"] for x in whole["sentences"]), whole["words"])
        self.assertTrue(0 <= whole["sentences"][0]["from_ms"] < whole["sentences"][-1]["to_ms"] <= 2200)
        self.assertEqual(get(f"/{folder.name}/sound"), (200, (folder / "sound.wav").read_bytes()))
        for path in (f"/{others.name}", f"/{others.name}/sound", "/none", f"/../{folder.name}", "/..%2f..%2fdevices.json", f"/{folder.name}/dictation.json"):
            self.assertEqual(get(path)[0], 404, path)
        self.assertEqual(get("", secret="z" * 32)[0], 403)

    def test_a_history_that_cannot_be_written_never_costs_a_dictation(self):
        real, phone_dictations.home = phone_dictations.home, lambda: pathlib.Path("/dev/null/nowhere")
        self.addCleanup(setattr, phone_dictations, "home", real)
        phone = self.begin()
        for n in ("one", "two"):
            phone.sound(LOUD * 6)
            phone.say({"type": "stop"})
            self.assertEqual(phone.until("done")[-1]["finals"], 1)
            phone.say({"type": "start", "id": "two"})

    def test_each_fault_names_its_code_and_leaves_the_line_open(self):
        phone = self.begin()
        phone.sound(LOUD + b"\x01")
        bad = phone.until("error")[-1]
        self.assertEqual((bad["id"], bad["code"], bad["retry"]), ("one", "bad_sound", False))
        phone.sound(LOUD)                               # already on its way: dropped without a second fault
        phone.say({"type": "stop"})
        phone.say({"type": "start", "id": "two"})
        self.broken = 2
        phone.sound(LOUD * 6)
        bad = phone.until("error")[-1]
        self.assertEqual((bad["id"], bad["code"], bad["retry"]), ("two", "model_failed", True))
        phone.say({"type": "start", "id": "three"})
        self.broken = 1                                 # one failed read is tried again before anybody is told
        phone.sound(LOUD * 6)
        phone.say({"type": "stop"})
        self.assertEqual([m["type"] for m in phone.until("done") if m["type"] != "partial"], ["final", "done"])
        phone.say({"type": "start", "from_ms": -1, "id": "four"})
        self.assertEqual(phone.next()["code"], "bad_order")

    def test_a_third_dictation_is_told_the_mac_is_busy(self):
        first, second = self.begin(), self.begin()
        third = self.begin()
        self.assertEqual((third.next()["code"], first is second), ("busy", False))
        first.say({"type": "stop"})
        first.until("done")
        for _ in range(100):                            # its place is free a moment after its done is sent
            if self.host.dictations.open < 2:
                break
            time.sleep(0.02)
        third.say({"type": "start", "id": "again"})
        third.say({"type": "stop"})
        self.assertEqual(third.next()["type"], "done")

    def test_a_phone_that_is_not_approved_gets_the_usual_refusal(self):
        with self.assertRaises(stream.Refused) as err:
            self.phone("unknown-phone", "u" * 32)
        self.assertEqual((err.exception.status, err.exception.body["code"]), (403, "waiting"))


class StandInOllama(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def answer(self, status, body):
        data = json.dumps(body).encode()
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except OSError:
            pass                # the caller gave up first, as a deadline is meant to

    def do_GET(self):
        self.answer(200, {"version": "stand-in"} if self.path == "/api/version" else
                    {"models": [{"name": n, "size": 1} for n in OLLAMA["installed"]]} if self.path == "/api/tags" else
                    {"models": OLLAMA["ps"]})

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if self.path == "/api/chat":                     # an answer that stops halfway, as when the model is killed
            self.send_response(200)
            self.end_headers()
            return self.wfile.write(json.dumps({"message": {"content": "The answer is "}, "done": False}).encode() + b"\n" + OLLAMA["ending"])
        if self.path != "/api/generate":
            return self.answer(200, {})                  # /api/show: nothing, so no memory grant is asked for
        OLLAMA["loads"] += 1
        load = OLLAMA["load"]
        if load == "hang":
            time.sleep(4)
        if load == "killed":                             # the memory guard kills the load while it runs
            with open(TMP / "guard.jsonl", "a") as f:
                f.write(json.dumps({"action": "kill", "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}) + "\n")
        if load == "vanish":                             # the model was removed after warm checked for it
            OLLAMA["installed"] = []
        if load in ("error", "killed", "vanish"):
            return self.answer(500, {"error": "llama runner process has terminated"})
        OLLAMA["ps"] = [{"name": SWEEP, "size": 1, "expires_at": unloads_in(1)}]
        self.answer(200, {"done": True})


class WarmCodes(unittest.TestCase):
    """bin/warm itself, against a stand-in model server: each failed load exits with its own code."""

    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), StandInOllama)
        cls.url = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def warm(self, load, installed=(SWEEP,), args=("sweep", "1m", "--json")):
        OLLAMA.update(installed=list(installed), load=load, loads=0, ps=[])
        out = subprocess.run([str(REPO / "bin" / "warm"), "on", *args], capture_output=True, text=True, timeout=30,
                             env=dict(os.environ, OLLAMA_HOST=self.url, WARM_LOAD_TIMEOUT="1", NO_COLOR="1",
                                      WARM_GUARD_LOG=str(TMP / "guard.jsonl")))
        lines = out.stdout.strip().splitlines()
        return out.returncode, json.loads(lines[-1]) if lines and lines[-1].startswith("{") else {}

    def test_each_failed_load_names_its_cause_with_a_fixed_exit_code(self):
        for load, installed, exit_code, code, loads in (
                ("ok", (), 11, "model_missing", 0), ("error", (SWEEP,), 1, "load_failed", 1),
                ("killed", (SWEEP,), 14, "low_memory", 1), ("hang", (SWEEP,), 13, "load_timeout", 1),
                ("vanish", (SWEEP,), 11, "model_missing", 1)):
            got_exit, got = self.warm(load, installed)
            self.assertEqual((got_exit, got.get("ok"), got.get("code"), OLLAMA["loads"]),
                             (exit_code, False, code, loads), load)
        got_exit, got = self.warm("ok", args=("sweep", "0x", "--json"))
        self.assertEqual((got_exit, got["code"], OLLAMA["loads"]), (2, "bad_lease", 0))

    def test_an_answer_cut_off_halfway_is_a_failure_and_not_a_short_answer(self):
        for ending, whole in ((b"", False), (b'{"error": "model runner has unexpectedly stopped"}\n', False),
                              (b'{"message": {"content": "42"}, "done": true}\n', True)):
            OLLAMA.update(installed=[SWEEP], load="ok", loads=0, ps=[], ending=ending)
            out = subprocess.run([str(REPO / "bin" / "q"), "--no-settings", "--no-route", "--json", "-m", SWEEP, "what is it"], capture_output=True, text=True,
                                 timeout=60, stdin=subprocess.DEVNULL, env=dict(os.environ, OLLAMA_HOST=self.url, NO_COLOR="1"))
            got = json.loads(out.stdout.strip().splitlines()[-1])
            self.assertEqual((got["ok"], out.returncode == 0), (whole, whole), (ending, got, out.stderr))
            self.assertIn("test", [r.get("session") for r in net_models.last_rows(REPO / "logs" / "q-history.jsonl")[-3:]], "a test's own run is marked as one")

    def test_a_finished_load_answers_with_the_model_and_its_unload_time(self):
        got_exit, got = self.warm("ok")
        self.assertEqual((got_exit, got["ok"], got["model"], got["keep_alive"]), (0, True, SWEEP, "1m"))
        self.assertTrue(got["expires_at"])

    def test_a_loaded_model_is_never_said_to_be_smaller_than_its_file(self):
        OLLAMA.update(installed=[SWEEP, SMALL], load="ok", loads=0, ps=[{"name": SWEEP, "size": 0, "expires_at": PINNED}, {"name": SMALL, "size": 9 * 2**40, "expires_at": PINNED}])
        out = subprocess.run([str(REPO / "bin" / "warm"), "status", "--json"], capture_output=True, text=True, timeout=30, env=dict(os.environ, OLLAMA_HOST=self.url))
        got = json.loads(out.stdout)
        self.assertEqual(([r["size"] for r in got["resident"]], got["installed"]), ([1, 9 * 2**40], [SWEEP, SMALL]))

    def test_several_models_load_in_one_call_and_a_set_too_big_loads_none(self):
        small = "gemma4-e4b-warm"
        OLLAMA.update(installed=[SWEEP, small], load="ok", loads=0, ps=[])
        env = dict(os.environ, OLLAMA_HOST=self.url, WARM_LOAD_TIMEOUT="1", NO_COLOR="1",
                   WARM_GUARD_LOG=str(TMP / "guard.jsonl"), WARM_FREE_GB="1")
        cmd = [str(REPO / "bin" / "warm"), "on", "sweep", small, "1m", "--json"]
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=30, env=env)
        self.assertEqual((out.returncode, OLLAMA["loads"]), (14, 0), out.stdout + out.stderr)
        OLLAMA.update(loads=0)
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=30, env=dict(env, WARM_FREE_GB="500"))
        rows = [json.loads(l) for l in out.stdout.splitlines() if l.startswith("{")]
        self.assertEqual((out.returncode, OLLAMA["loads"], sorted(r["model"] for r in rows)), (0, 2, sorted([SWEEP, small])))

    def test_a_piece_naming_several_models_loads_none_without_all_matches(self):
        OLLAMA.update(installed=["gemma4-e4b-warm", "gemma4:26b"], load="ok", loads=0, ps=[])
        out = subprocess.run([str(REPO / "bin" / "warm"), "on", "gemma4", "1m"], capture_output=True, text=True,
                             timeout=30, env=dict(os.environ, OLLAMA_HOST=self.url, NO_COLOR="1"))
        self.assertEqual((out.returncode, OLLAMA["loads"]), (11, 0), out.stderr)
        self.assertIn("--all-matches", out.stderr)

    def test_without_json_a_failure_is_a_sentence_and_the_same_exit_code(self):
        got_exit, got = self.warm("ok", installed=(), args=("sweep", "1m"))
        self.assertEqual((got_exit, got), (11, {}))


class StandInOpencode(BaseHTTPRequestHandler):
    """An opencode server that wants its password, records what reached it, and streams two events."""
    seen = []

    def log_message(self, *a):
        pass

    def answer(self):
        StandInOpencode.seen.append({"method": self.command, "path": self.path, "headers": dict(self.headers)})
        if self.headers.get("Authorization") != "Basic " + base64.b64encode(b"opencode:oc-pw").decode():
            self.send_response(401)
            self.end_headers()
            return
        if self.path == "/api/event/die":
            # A server that dies mid-stream: one chunk, then the connection drops with no end mark.
            self.protocol_version = "HTTP/1.1"
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            msg = b'data: {"n": 1}\n\n'
            self.wfile.write(b"%x\r\n%s\r\n" % (len(msg), msg))
            self.wfile.flush()
            self.connection.shutdown(2)
            return
        if self.path == "/api/event":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for n in (1, 2):
                self.wfile.write(f"data: {{\"n\": {n}}}\n\n".encode())
                self.wfile.flush()
                time.sleep(1.5)
            return
        size = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(size) if size else b""
        data = json.dumps({"got": json.loads(body or b"{}"), "path": self.path}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = do_DELETE = answer


if __name__ == "__main__":
    unittest.main(verbosity=1)
