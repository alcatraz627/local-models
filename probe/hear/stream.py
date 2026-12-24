#!/usr/bin/env python3
"""The phone's end of a dictation: says a recording to lm net at speaking speed and times the words coming back.

    python3 probe/hear/stream.py CLIP.wav [--words "THE EXACT WORDS"] [--names "Redmi,csync"] [--url URL]

CLIP is 16 kHz, mono, 16-bit. With no --url it starts a server of its own on a spare port, with a
scratch device list, and uses the speech model that is loaded now. It prints when the first word
came, how long after the end of the sound the last word came, and with --words how many were wrong.
"""
import argparse
import base64
import json
import os
import re
import socket
import struct
import sys
import tempfile
import threading
import time
import urllib.parse
import wave
from pathlib import Path


class Refused(Exception):
    def __init__(self, status, body):
        super().__init__(f"{status} {body}")
        self.status, self.body = status, body


class Phone:
    """One open line to lm net."""

    def __init__(self, url, name, secret, timeout=30):
        at = urllib.parse.urlparse(url)
        self.conn = socket.create_connection((at.hostname, at.port), timeout=timeout)
        self.conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.conn.sendall((f"GET /v1/hear/stream HTTP/1.1\r\nHost: {at.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           f"Sec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\nSec-WebSocket-Version: 13\r\n"
                           f"Authorization: Bearer {secret}\r\nX-LM-Device: {name}\r\n\r\n").encode())
        self.file = self.conn.makefile("rb")
        self.reads = []                 # how far the Mac said it had kept up, in ms of sound
        status = int(self.file.readline().split()[1])
        heads = dict(line.decode().strip().lower().split(": ", 1) for line in iter(self.file.readline, b"\r\n"))
        if status != 101:
            body = json.loads(self.file.read(int(heads["content-length"])))
            self.close()
            raise Refused(status, body)

    def frame(self, op, data):
        mask, n = os.urandom(4), len(data)
        head = bytes([128 | op]) + (bytes([128 | n]) if n < 126 else b"\xfe" + struct.pack(">H", n) if n < 65536 else b"\xff" + struct.pack(">Q", n))
        self.conn.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def say(self, message):
        self.frame(1, json.dumps(message).encode())

    def sound(self, data):
        for i in range(0, len(data), 32000):
            self.frame(2, data[i:i + 32000])

    def next(self):
        """The next message, or None when the Mac has closed the line. A `read` only goes on the list of reads."""
        while True:
            head = self.file.read(2)
            if len(head) < 2 or head[0] & 15 == 8:
                return None
            n = head[1] & 127
            if n > 125:
                n = struct.unpack(">H", self.file.read(2))[0] if n == 126 else struct.unpack(">Q", self.file.read(8))[0]
            data = self.file.read(n)
            if head[0] & 15 == 9:
                self.frame(10, data)
            elif head[0] & 15 == 1:
                message = json.loads(data)
                if message["type"] != "read":
                    return message
                self.reads.append(message["to_ms"])

    def until(self, kind):
        """Every message up to and including the first of this kind."""
        got = []
        while not got or got[-1]["type"] != kind:
            message = self.next()
            if message is None or (message["type"] == "error" and kind != "error"):
                raise AssertionError(f"waited for {kind}, got {message} after {got}")
            got.append(message)
        return got

    def close(self):
        try:
            self.conn.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.file.close()
        self.conn.close()


def plain(text):
    return re.sub(r"[^\w' ]", " ", text.lower().replace("\u2019", "'").replace("-", " ")).split()


def wrong(said, heard):
    """How many words must be changed, added or taken out to turn what was heard into what was said."""
    row = list(range(len(heard) + 1))
    for i, a in enumerate(said, 1):
        last, row[0] = row[0], i
        for j, b in enumerate(heard, 1):
            last, row[j] = row[j], min(last + (a != b), row[j] + 1, row[j - 1] + 1)
    return row[-1]


def dictate(phone, sound, names=(), step_ms=100, show=False, **more):
    """Say SOUND at speaking speed. Returns the words and the times, in seconds, that a person would feel."""
    step, got, done = 16000 * step_ms // 1000 * 2, [], threading.Event()

    def listen():
        while not done.is_set():
            m = phone.next()
            if m is None:
                break
            got.append((time.time(), m))
            if show and m["type"] in ("partial", "final"):
                print(f"{time.time() - began:6.2f}  {m['type']:<8}{m['text'][:m.get('settled', 999)]}|{m['text'][m.get('settled', 999):]}")
            if m["type"] in ("done", "error"):
                break
        done.set()
    phone.say({"type": "start", "id": f"clip-{time.time()}", "context": list(names), **more})
    began = time.time()
    threading.Thread(target=listen, daemon=True).start()
    for i in range(0, len(sound), step):
        time.sleep(max(0, began + (i + step) / 32000 - time.time()))
        phone.sound(sound[i:i + step])
    ended = time.time()
    phone.say({"type": "stop"})
    done.wait(60)
    words = [(t, m) for t, m in got if m["type"] in ("partial", "final") and m["text"]]
    finals = [m["text"] for _, m in got if m["type"] == "final"]
    return {"text": " ".join(finals), "first_word_s": round(words[0][0] - began, 2) if words else None,
            "after_stop_s": round(max([t for t, m in got if m["type"] == "final"], default=ended) - ended, 2),
            **({"tidied": got[-1][1]["text"], "tidied_after_stop_s": round(got[-1][0] - ended, 2)} if got and got[-1][1].get("text") else {}),
            "partials": sum(m["type"] == "partial" for _, m in got), "end": got[-1][1]["type"] if got else "nothing"}


def own_server():
    """A server on a spare port with a device list of its own, so the owner's list, log and history stay clean."""
    home = Path(tempfile.mkdtemp(prefix="lm-hear-stream-"))
    os.environ.update(LM_NET_HOME=str(home), LM_NET_LOG=str(home / "net.jsonl"), LM_HEAR_PHONE_HOME=str(home / "phone"))
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))
    import lmnet
    host = lmnet.Host(home, vouch=lambda ip: "")
    host.devices.meet("probe", "p" * 32, "127.0.0.1", "")
    host.devices.decide("probe", "approved")
    server = lmnet.ThreadingHTTPServer(("127.0.0.1", 0), lmnet.make_handler(host))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_address[1]}"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("clip")
    p.add_argument("--words", default="")
    p.add_argument("--names", default="")
    p.add_argument("--tidy", action="store_true", help="ask for the whole text laid out, as csync does")
    p.add_argument("--app", default="", help="the Android app it goes into, such as com.whatsapp")
    p.add_argument("--url", default="")
    p.add_argument("--device", default="probe")
    p.add_argument("--secret", default="p" * 32)
    a = p.parse_args()
    with wave.open(a.clip, "rb") as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (16000, 1, 2):
            sys.exit("the clip must be 16 kHz, mono, 16-bit")
        sound = w.readframes(w.getnframes())
    phone = Phone(a.url or own_server(), a.device, a.secret, timeout=150)
    print("ready:", phone.next())
    got = dictate(phone, sound, [n for n in a.names.split(",") if n], show=True, tidy=a.tidy, app=a.app)
    phone.close()
    if a.words:
        said = plain(a.words)
        got["wrong"], got["of"] = wrong(said, plain(got["text"])), len(said)
    print(json.dumps(got, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
