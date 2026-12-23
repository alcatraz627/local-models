"""Turns speech into words while the person is still talking, for a phone on the owner's network.

The phone holds one WebSocket open to lm net and sends sound as it is spoken. The open sentence is
read again from its start every time more of it has arrived, by the quick English model, so its words
show up as they are said. At each pause both models read it, and then it never changes again. No
sound and no words are kept.

The messages both ways are in docs/11-speech-lane.md, "A phone talking to this Mac". Like the rest of
lm net this needs only the standard library; the speech model runs in its own process (hear_serve.py).
"""
import array
import base64
import hashlib
import json
import math
import os
import re
import socket
import struct
import sys
import tempfile
import threading
import time
import wave

import hear_serve

RATE = 16000
FRAME = RATE * 30 // 1000               # samples judged at a time for loudness
MAX_MESSAGE = 64 * 1024
MAX_OPEN = 2                            # dictations heard at once; the model reads one piece at a time
MAX_SECONDS = 600
MORE = 6                                # frames of new sound worth another read of the open sentence
FIRST = 10                              # frames of voice before the first read; on less the model invents a "Yeah"
HUSH = 5                                # frames of quiet that may be the end of it, so it is read with care
WAIT_S = 0.8                            # how long a finished sentence waits for the careful read before the quick one stands
SURE = 50                               # frames that are enough to tell which language it is
PING_S, IDLE_S = 15, 300
WAKE_AGAIN_S = 300                      # how often talking renews the model's time in memory
GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"   # fixed by the WebSocket standard
TEXT, BINARY, CLOSE, PING, PONG = 1, 2, 8, 9, 10


class Gone(Exception):
    """The phone closed the line or stopped answering."""


class Refused(Exception):
    """One dictation cannot go on. `code` is for the phone, the words are for a person."""

    def __init__(self, code, plain, retry=False):
        super().__init__(plain)
        self.code, self.plain, self.retry = code, plain, retry


class Line:
    """The Mac's end of one WebSocket: whole messages in, whole messages out."""

    def __init__(self, conn):
        self.conn, self.buf, self.lock = conn, bytearray(), threading.Lock()
        self.unanswered, self.idle_since = 0, time.time()
        conn.settimeout(PING_S)

    def _take(self, n):
        while len(self.buf) < n:
            try:
                got = self.conn.recv(65536)
            except socket.timeout:
                if self.unanswered >= 2 or time.time() - self.idle_since > IDLE_S:
                    self.close(1000)
                    raise Gone("no answer")
                self.unanswered += 1
                self.send(b"", PING)
                continue
            except OSError as e:
                raise Gone(str(e))
            if not got:
                raise Gone("closed")
            self.unanswered = 0
            self.buf += got
        out = bytes(self.buf[:n])
        del self.buf[:n]
        return out

    def receive(self):
        """The next (kind, body), TEXT or BINARY. Pings are answered here."""
        kind, body = 0, b""
        while True:
            a, b = self._take(2)
            size = b & 127
            if size > 125:
                size = struct.unpack(">H", self._take(2))[0] if size == 126 else struct.unpack(">Q", self._take(8))[0]
            if not b & 128 or size + len(body) > MAX_MESSAGE:
                self.close(1002 if not b & 128 else 1009)
                raise Gone("bad frame")
            mask, data = self._take(4), self._take(size)
            if size:
                whole = (mask * (size // 4 + 1))[:size]
                data = (int.from_bytes(data, "big") ^ int.from_bytes(whole, "big")).to_bytes(size, "big")
            op = a & 15
            if op == CLOSE:
                self.close(1000)
                raise Gone("closed")
            if op == PING:
                self.send(data, PONG)
            elif op in (0, TEXT, BINARY):
                kind, body = op or kind, body + data
                if a & 128:
                    return kind, body

    def send(self, data, op=TEXT):
        if isinstance(data, dict):
            data = json.dumps(data, ensure_ascii=False).encode()
        n = len(data)
        head = bytes([128 | op]) + (bytes([n]) if n < 126 else b"\x7e" + struct.pack(">H", n) if n < 65536 else b"\x7f" + struct.pack(">Q", n))
        with self.lock:
            try:
                self.conn.sendall(head + data)
            except OSError as e:
                raise Gone(str(e))

    def close(self, code):
        try:
            self.send(struct.pack(">H", code), CLOSE)
        except Gone:
            pass


class Pauses:
    """Finds sentences in sound as it arrives, by the pauses between them.

    The numbers are those of hear_live.Cutter, which needs numpy; lm net runs without it. One differs:
    a sentence needs only a tenth of a second of voice, because "no" is a whole answer on a phone.
    """

    END, SHORT_END, SETTLED, MIN, LEAD, MAX = 27, 11, 200, 3, 10, 930      # in frames of 30 ms

    def __init__(self):
        self.level, self.at, self.quiet = [], 0, 131.0
        self.start, self.last_loud, self.loud, self.ended = None, 0, 0, 0

    def add(self, samples):
        """Judge one more frame. Returns (first frame, one past the last) of a sentence that just ended."""
        level = math.sqrt(sum(s * s for s in samples) / len(samples))
        self.level.append(level)
        now, self.at = self.at, self.at + 1
        loud = level > max(131.0, self.quiet * 3)
        if self.start is None:
            if not loud:
                self.quiet = 0.95 * self.quiet + 0.05 * level
                return None
            self.start, self.loud = max(self.ended, now - self.LEAD), 0
        if loud:
            self.last_loud, self.loud = now, self.loud + 1
        long = now - self.start
        if now - self.last_loud >= (self.END if long < self.SETTLED else self.SHORT_END):
            return self.end(now + 1)
        if long >= self.MAX:                    # nobody pauses for half a minute: cut at the quietest late moment
            late = self.level[now - self.MAX // 3:now + 1]
            cut = now - self.MAX // 3 + late.index(min(late))
            done = self.end(cut)
            self.start, self.last_loud, self.loud = cut, now, self.MIN
            return done
        return None

    def end(self, at):
        start, loud, self.start, self.ended = self.start, self.loud, None, at
        return (start, at) if start is not None and loud >= self.MIN else None


class Dictation:
    """One press of the microphone: its sound, its sentences, and the thread that reads them."""

    def __init__(self, line, read, start):
        self.line, self.read = line, read
        self.id, self.base = start["id"], start["from_ms"]
        self.names = ",".join(start["context"])
        self.sound, self.judged, self.pauses = bytearray(), 0, Pauses()
        self.ended, self.stopped, self.cancelled, self.over = [], False, False, False
        self.n, self.known, self.before, self.shown = 0, None, [], None      # known: the open sentence's first and last frame read, its words, read with care
        self.language = None
        self.took, self.code, self.fault = 0.0, "ok", None
        self.change = threading.Condition()
        self.thread = threading.Thread(target=self.work, daemon=True)
        self.thread.start()

    # What the phone's messages do.

    def hear(self, data):
        if len(data) % 2:
            raise Refused("bad_sound", "The sound arrived cut in the middle of a sample.")
        with self.change:
            self.sound += data
            if len(self.sound) > MAX_SECONDS * RATE * 2:
                raise Refused("too_long", "One dictation can be ten minutes long.")
            while len(self.sound) - self.judged >= FRAME * 2:
                frame = array.array("h", bytes(self.sound[self.judged:self.judged + FRAME * 2]))
                if sys.byteorder == "big":
                    frame.byteswap()
                self.judged += FRAME * 2
                done = self.pauses.add(frame)
                if done:
                    self.ended.append(done)
            self.change.notify()

    def stop(self):
        with self.change:
            p = self.pauses
            # The person pressed stop, so whatever is open counts, however short or soft it was.
            if p.start is not None:
                self.ended.append((p.start, p.at + 1))
            elif not self.ended and not self.n and p.at and max(p.level) > 40:
                self.ended.append((0, p.at + 1))
            p.start, self.stopped = None, True
            self.change.notify()

    def cancel(self, told=None):
        """Throw it away. With `told`, the phone gets that fault in place of `done`."""
        with self.change:
            self.cancelled, self.fault = True, told
            self.change.notify()

    # The reading side.

    def work(self):
        try:
            self.work_until_over()
        except Refused as e:
            self.fail(e)
        except Gone:
            self.code = "hung_up"
        except Exception as e:          # a full disk, say: the phone must hear of it, or it waits for ever
            print(f"lm net: a dictation failed: {type(e).__name__}: {e}", file=sys.stderr)
            self.fail(Refused("model_failed", "The Mac could not read that.", retry=True))
        finally:
            self.over = True

    def fail(self, e):
        self.code, self.over = e.code, True
        try:
            self.line.send({"type": "error", "id": self.id, "code": e.code, "plain": e.plain, "retry": e.retry})
        except Gone:
            pass

    def next_piece(self):
        """Wait for something worth reading: a finished sentence first, else the open one once it has grown."""
        with self.change:
            while True:
                if self.cancelled:
                    return None
                p = self.pauses
                if self.ended:
                    return (*self.ended.pop(0), "final")
                if self.stopped:
                    return None
                if p.start is not None and p.loud >= p.MIN:
                    _, seen, _, careful = self.known if self.known and self.known[0] == p.start else (0, p.start, "", False)
                    hush, new = p.at - p.last_loud > HUSH, p.last_loud >= seen
                    # Read with care as soon as it goes quiet, so the finished sentence is ready when the pause is over.
                    if hush and (new or not careful):
                        return p.start, p.at, "careful"
                    if new and p.at - seen >= MORE and p.loud >= FIRST:
                        unsure = not self.language and p.at - p.start >= SURE
                        return p.start, p.at, "careful" if unsure or self.language not in (None, "English") else "quick"
                self.change.wait()

    def work_until_over(self):
        while True:
            piece = self.next_piece()
            if piece is None:
                break
            first, last, kind = piece
            loud_to = max((i for i in range(first, min(last, self.pauses.at)) if self.pauses.level[i] > 131.0), default=first)
            if kind == "final" and self.known and self.known[0] == first and self.known[1] > loud_to and self.known[3]:
                text = self.known[2]            # nothing was said since the last read, so its words stand
            elif kind == "quick" or self.plain():
                text = self.words(first, last, True)
            elif kind == "final" and self.language == "English":
                text = self.words_in_time(first, last)
            else:
                text = self.words(first, last, False)
            if self.cancelled:
                break
            if kind == "final":
                self.finish(first, last, text)
            else:
                self.known = (first, last, text, kind == "careful")
                self.show(text)
        if self.fault:
            raise self.fault
        self.line.send({"type": "done", "id": self.id, "to_ms": self.ms(len(self.sound) // 2), "finals": self.n, "cancelled": self.cancelled})
        if self.cancelled and self.code == "ok":
            self.code = "cancelled"

    def ms(self, samples):
        return self.base + samples * 1000 // RATE

    def plain(self):
        """Whether the quick model's words are the final ones: the other model only tells the language and puts names right."""
        return self.language == "English" and not self.names

    def words_in_time(self, first, last):
        """The careful read, or the quick one when a busy Mac makes the careful one late."""
        quick, careful = self.words(first, last, True), []
        def read():
            try:
                careful.append(self.words(first, last, False))
            except Refused:
                pass                # the quick words stand
        reading = threading.Thread(target=read, daemon=True)
        reading.start()
        reading.join(WAIT_S)
        return careful[0] if careful else quick

    def words(self, first, last, quick):
        with self.change:
            sound = bytes(self.sound[first * FRAME * 2:last * FRAME * 2])
        t = time.time()
        text, language = self.read(sound, self.names, quick)
        if not quick and last - first >= SURE:
            self.language = language or self.language
        self.took += time.time() - t
        return text

    def finish(self, first, last, text):
        self.known, self.before = None, []
        if text:
            last = min(last * FRAME, len(self.sound) // 2)
            self.line.send({"type": "final", "id": self.id, "n": self.n, "text": text, "from_ms": self.ms(first * FRAME), "to_ms": self.ms(last)})
            self.n += 1

    def show(self, text):
        # The model closes every cut with a stop or a question mark, which would flicker.
        text = re.sub(r"[\s.,?!…]+$", "", text)
        words, settled = text.split(" "), 0
        for old, new in zip(self.before, words[:-1]):
            if old != new:
                break
            settled += len(new) + 1
        self.before = words
        if text and (self.n, text, settled) != self.shown:
            self.shown = (self.n, text, settled)
            shown = text[:settled].rstrip()
            self.line.send({"type": "partial", "id": self.id, "n": self.n, "text": text, "settled": len(shown.encode("utf-16-le")) // 2})


def read(sound, names, quick):
    """The words in raw sound and the language they are in, from the loaded speech model."""
    with tempfile.NamedTemporaryFile(suffix=".wav", prefix="lm-phone-") as f:
        with wave.open(f, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(sound)
        f.flush()
        got = hear_serve.ask({"op": "words", "wav": f.name, "context": names, "quick": quick}, timeout=60)
    if not got or not got.get("ok"):
        raise Refused("model_failed", "The speech model did not answer.", retry=True)
    segs = got["segments"]
    return " ".join(s["text"].strip() for s in segs).strip(), segs[0].get("language") if segs else None


class Model:
    """Whether the speech model is up, and one load at a time when it is not."""

    def __init__(self, load):
        self.load, self.lock, self.woken = load, threading.Lock(), 0.0      # when its time was last renewed

    def up(self):
        return bool(hear_serve.ask({"op": "ping"}, timeout=2))

    def wake(self):
        """Load it, or give it its full time again. Raises Refused when it will not load."""
        with self.lock:
            if time.time() - self.woken < WAKE_AGAIN_S and self.up():
                return
            self.load()
            self.woken = time.time()


def parse_start(msg):
    context, at = msg.get("context") or [], msg.get("from_ms", 0)
    if not isinstance(msg.get("id"), str) or not 0 < len(msg["id"]) <= 64 or type(at) is not int or at < 0 \
            or not isinstance(context, list) or len(context) > 50 or not all(isinstance(c, str) and len(c) <= 80 for c in context):
        raise Refused("bad_order", "The first message of the dictation could not be read.")
    return {"id": msg["id"], "from_ms": at, "context": [c.replace(",", " ") for c in context]}


def accept_key(key):
    return base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()


class Room:
    """The dictations going on now, across every phone."""

    def __init__(self, load):
        self.model, self.open, self.lock = Model(load), 0, threading.Lock()

    def enter(self):
        with self.lock:
            if self.open >= MAX_OPEN:
                raise Refused("busy", "Two other dictations are being heard now.", retry=True)
            self.open += 1

    def leave(self):
        with self.lock:
            self.open -= 1

    def talk(self, conn, log):
        """Carry one phone's line until it closes. `log(result, seconds of sound, milliseconds of reading)` once a dictation."""
        line, now = Line(conn), None
        skipping = False        # a dictation ended in a fault, and its last sound may still be on the way
        line.send({"type": "ready", "warm": self.model.up()})
        self.renew()

        def close():
            nonlocal now
            now.thread.join()
            self.leave()
            log(now.code, round(len(now.sound) / 2 / RATE, 1), round(now.took * 1000))
            now = None

        def take(kind, body):
            nonlocal now, skipping
            if kind == BINARY:
                if now:
                    now.hear(body)
                elif not skipping:
                    raise Refused("bad_order", "Sound came before the start of a dictation.")
                return
            try:
                msg = json.loads(body)
                what = msg["type"]
            except (ValueError, TypeError, KeyError):
                raise Refused("bad_order", "That message could not be read.")
            if what == "start" and not now:
                start = parse_start(msg)
                self.enter()
                now, skipping = Dictation(line, self.read, start), False
                self.renew()
            elif what in ("stop", "cancel") and now:
                now.stop() if what == "stop" else now.cancel()
                close()
            elif not (what in ("stop", "cancel") and skipping):
                raise Refused("bad_order", "That message does not fit here.")

        try:
            while True:
                kind, body = line.receive()
                line.idle_since = time.time()
                if now and now.over:            # it ended in a fault, which the phone has been told
                    close()
                    skipping = True
                try:
                    take(kind, body)
                except Refused as e:
                    skipping = True
                    if now:
                        now.cancel(told=e)
                        close()
                    else:
                        line.send({"type": "error", "id": None, "code": e.code, "plain": e.plain, "retry": e.retry})
        except Gone:
            if now:
                now.cancel()
                now.code = "hung_up"
                close()

    def renew(self):
        """Load the model, or give it its full time again, without holding anybody up."""
        def quietly():
            try:
                self.model.wake()
            except Refused:
                pass            # the dictation that needs it asks again, and tells the phone
        threading.Thread(target=quietly, daemon=True).start()

    def read(self, sound, names, quick):
        """The words in SOUND. A model that has just been unloaded is loaded again, once."""
        for last in (False, True):
            if not self.model.up():
                self.model.wake()
            try:
                return read(sound, names, quick)
            except Refused:
                if last:
                    raise
