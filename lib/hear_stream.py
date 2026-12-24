"""Turns speech into words while the person is still talking, for a phone on the owner's network.

The phone holds one WebSocket open to lm net and sends sound as it is spoken. The open sentence is
read again from its start every time more of it has arrived, by the quick English model, so its words
show up as they are said. At each pause both models read it, and then it never changes again. The
sound, the words and how it went are handed on when a dictation ends (phone_dictations.py keeps them).

The messages both ways are in docs/11-speech-lane.md, "A phone talking to this Mac". Like the rest of
lm net this needs only the standard library; the speech model runs in its own process (hear_serve.py).
"""
import array
import base64
import collections
import difflib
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
from pathlib import Path

import hear_serve

sys.path.append(str(Path(__file__).resolve().parent.parent / "dictation"))
import edits  # noqa: E402
import hear_pair  # noqa: E402
import names as known  # noqa: E402
import pipeline  # noqa: E402
import presets  # noqa: E402
import spoken  # noqa: E402

RATE = 16000
FRAME = RATE * 30 // 1000               # samples judged at a time for loudness
MAX_MESSAGE = 64 * 1024
MAX_OPEN = 2                            # dictations heard at once; the model reads one piece at a time
MAX_SECONDS = 600
MORE = 6                                # frames of new sound worth another read of the open sentence
FIRST = 10                              # frames of voice before the first read; on less the model invents a "Yeah"
HUSH = 5                                # frames of quiet that may be the end of it, so it is read with care
WAIT_S = 0.8                            # how long a finished sentence waits for the careful read before the quick one stands
SAY = 15                                # frames without a word after which the phone is told the Mac is keeping up
BRIEF = 45                              # frames of a piece so short that it may be a tap on the screen
SURE = 50                               # frames that are enough to tell which language it is
STRETCH_S = 28                          # sentences read together at the end; the model cuts longer sound mid-phrase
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
                raise Gone("dropped without a goodbye")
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
                raise Gone("closed by the phone" + (f", code {struct.unpack('>H', data[:2])[0]} {data[2:].decode('utf-8', 'replace')}".rstrip() if size >= 2 else ""))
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


class Background:
    """Tells a voice from the room it is in, by how much louder it is than the quietest moment of the last five seconds.

    A phone can be thirty times quieter than a Mac's microphone, so no fixed level will do. Levels are those of 16-bit sound.
    Someone may talk for five seconds without a gap, so the room is not taken to be more than twice as loud as it is known to
    be. A sound that stays the same, such as a fan, is the room at any level.
    """

    LEAST = 20.0                # below this nobody is talking, however quiet the room
    USUAL, UNHEARD = 44.0, 30.0 # the room until it has been heard, and what it is known to be: a first room up to twice that is believed
    STEADY, ALIKE = 100, 1.35   # frames of one sound that make it the room, and how far its loudest may be from its quietest
    HELD = 8                    # frames a quiet lasts before it is known: a microphone switching on is silent for less
    APART = 30                  # frames between two such quiet moments, before the room is known to be louder than it was

    def __init__(self):
        self.last, self.lately = collections.deque(maxlen=self.HELD), collections.deque(maxlen=170)
        self.room, self.known = self.USUAL, self.UNHEARD

    def above(self):
        """The level a voice is above."""
        return max(self.LEAST, self.room * 3)

    def voice(self, level):
        self.last.append(level)
        if len(self.last) < 3:
            return level > self.above()
        self.lately.append(sum(list(self.last)[-3:]) / 3)
        full, quiet, late = len(self.lately) == self.lately.maxlen, min(self.lately), list(self.lately)[-self.STEADY:]
        if len(late) == self.STEADY and max(late) <= min(late) * self.ALIKE:
            self.room = self.known = min(late)
        elif quiet <= self.known or not full and quiet <= self.known * 2:
            self.room = min(quiet, self.USUAL) if not full else quiet
        elif quiet <= self.known * 2 and self.returns_to(quiet):
            self.room = self.known = quiet
        if len(self.last) == self.HELD:
            self.known = min(self.known, max(self.last))
        self.known = max(self.known, self.LEAST)
        return level > self.above()

    def returns_to(self, quiet):
        """Whether the sound was this quiet more than once. The start of a voice passes each level on its way up only once."""
        near = [i for i, x in enumerate(self.lately) if x <= quiet * self.ALIKE]
        return near[-1] - near[0] >= self.APART


class Pauses:
    """Finds sentences in sound as it arrives, by the pauses between them.

    The numbers are those of hear_live.Cutter, which needs numpy; lm net runs without it. One differs:
    a sentence needs only an eighth of a second of voice, because "no" is a whole answer on a phone.
    """

    END, SHORT_END, SETTLED, MIN, LEAD, MAX = 27, 11, 200, 4, 10, 930      # in frames of 30 ms

    def __init__(self):
        self.level, self.at, self.room, self.said = [], 0, Background(), 0       # said: one past the last frame with a voice in it
        self.start, self.last_loud, self.loud, self.ended = None, 0, 0, 0

    def add(self, samples):
        """Judge one more frame. Returns (first frame, one past the last) of a sentence that just ended."""
        level = math.sqrt(sum(s * s for s in samples) / len(samples))
        self.level.append(level)
        now, self.at = self.at, self.at + 1
        loud = self.room.voice(level)
        if loud:
            self.said = now + 1
        if self.start is None:
            if not loud:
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


def stretches(spans, most):
    """Which neighbouring (start, end) spans are read together: lists of their numbers, each no longer than MOST from end to end."""
    out = []
    for n, (_, end) in enumerate(spans):
        if out and end - spans[out[-1][0]][0] <= most:
            out[-1].append(n)
        else:
            out.append([n])
    return out


def holds(text, sentences):
    """Whether a long read still has every one of these sentences, and not much besides. A model that takes a stretch for one
    language drops or rewrites what was said in another, and one that loops says the same thing for ever."""
    now, before = [hear_pair.bare(w) for w in text.split()], [[hear_pair.bare(w) for w in s.split()] for s in sentences]
    flat = [w for s in before for w in s]
    if len(now) > 1.5 * len(flat) + 5:
        return False
    kept = {i for b in difflib.SequenceMatcher(None, flat, now, False).get_matching_blocks() for i in range(b.a, b.a + b.size)}
    at = 0
    for s in before:
        if sum(i in kept for i in range(at, at + len(s))) * 2 < len(s):
            return False
        at += len(s)
    return True


def read_again(spans, sentences, most, read, after=lambda: None):
    """All that was said, read in long stretches, which gets about three in ten fewer words wrong than sentence by sentence. A stretch that
    lost a sentence is read one sentence at a time, and a sentence that comes out badly stays as it was. `read(start, end)`
    gives the words there; `after()` is called once a read, for whoever is waiting."""
    def words(start, end):
        try:
            return read(start, end)
        except (Refused, OSError):
            return ""
        finally:
            after()
    out = []
    for group in stretches(spans, most):
        whole = words(spans[group[0]][0], spans[group[-1]][1])
        if holds(whole, [sentences[n] for n in group]):
            out.append(whole)
            continue
        for n in group:
            alone, had = words(*spans[n]) if len(group) > 1 else whole, len(sentences[n].split())
            # A word or two by itself is too little to tell a language by.
            out.append(alone if had > 2 and 0.5 * had <= len(alone.split()) <= 1.5 * had + 5 else sentences[n])
    return " ".join(out)


class Dictation:
    """One press of the microphone: its sound, its sentences, and the thread that reads them."""

    def __init__(self, line, read, start, up):
        self.line, self.read, self.up, self.warm = line, read, up, None
        self.began, self.heard_at, self.gap, self.messages, self.why = time.time(), None, 0.0, [], None
        self.id, self.base = start["id"], start["from_ms"]
        self.names = ",".join(start["context"])
        self.languages = {n.strip() for n in edits.setting("hear.languages").split(",") if n.strip()}
        self.tidy, self.app, self.one_line, self.loading = start["tidy"] and edits.wanted(), start["app"], start["one_line"], False
        self.sound, self.judged, self.pauses = bytearray(), 0, Pauses()
        self.ended, self.stopped, self.cancelled, self.over = [], False, False, False
        self.n, self.known, self.before, self.shown = 0, None, [], None      # known: the open sentence's first and last frame read, its words, read with care
        self.spans, self.heard = [], []         # each finished sentence: its frames, and its words before numbers became figures
        self.language, self.told = None, 0      # told: the frame the phone knows the Mac has got to
        self.took, self.code, self.fault = 0.0, "ok", None
        self.change, self.closing = threading.Condition(), None        # closing: the thread that puts it away, once it was told to end
        self.thread = threading.Thread(target=self.work, daemon=True)
        self.thread.start()

    # What the phone's messages do.

    def hear(self, data):
        if len(data) % 2:
            raise Refused("bad_sound", "The sound arrived cut in the middle of a sample.")
        with self.change:
            before, self.heard_at = self.heard_at or self.began, time.time()
            self.gap = max(self.gap, self.heard_at - before)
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

    def gone(self, why):
        """The phone hung up. What it already has to the end stays a whole dictation."""
        with self.change:
            if not self.over:
                self.code, self.why, self.cancelled = "hung_up", why, True
                self.change.notify()

    # The reading side.

    def work(self):
        try:
            self.warm = self.up()
            self.work_until_over()
        except Refused as e:
            self.fail(e)
        except Gone as e:
            self.code, self.why = "hung_up", self.why or str(e)
        except Exception as e:          # a full disk, say: the phone must hear of it, or it waits for ever
            print(f"lm net: a dictation failed: {type(e).__name__}: {e}", file=sys.stderr)
            self.fail(Refused("model_failed", "The Mac could not read that.", retry=True))
        finally:
            self.over = True

    def send(self, message):
        self.messages.append({"at_ms": round((time.time() - self.began) * 1000), **{k: v for k, v in message.items() if k != "id"}})
        self.line.send(message)

    def record(self):
        """Everything the history keeps of this dictation but its sound."""
        finals = [m for m in self.messages if m["type"] == "final"]
        shown = [m for m in self.messages if m["type"] == "partial" and m["n"] == self.n]
        first = next((m["at_ms"] for m in self.messages if m["type"] in ("partial", "final")), None)
        tidy = next((m["text"] for m in self.messages if m["type"] == "done" and "text" in m), None)
        return {"id": self.id, **({"tidied": tidy} if tidy is not None else {}), "began": self.began, "from_ms": self.base, "result": self.code, "seconds": round(len(self.sound) / 2 / RATE, 1),
                "words": " ".join(m["text"] for m in finals), "open": shown[-1]["text"] if shown else "", "language": self.language,
                "names": self.names, "app": self.app, "one_line": self.one_line, "warm": self.warm, "first_words_ms": first, "longest_gap_ms": round(self.gap * 1000),
                "reading_ms": round(self.took * 1000), "load": round(os.getloadavg()[0], 1), "line": self.why, "messages": self.messages}

    def fail(self, e):
        self.code, self.over = e.code, True
        try:
            self.send({"type": "error", "id": self.id, "code": e.code, "plain": e.plain, "retry": e.retry})
        except Gone:
            pass

    def next_piece(self):
        """Wait for something worth reading: a finished sentence first, else the open one once it has grown.
        Sound with nothing to read in it comes back as "nothing", so the phone can be told."""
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
                if p.at - self.told >= SAY:
                    return self.told, p.at, "nothing"
                self.change.wait()

    def work_until_over(self):
        while True:
            piece = self.next_piece()
            if piece is None:
                break
            first, last, kind = piece
            if kind == "nothing":
                self.keeping_up(last)
                continue
            if kind == "final" and last - first <= BRIEF:
                text = self.brief(first, last)
            elif kind == "final" and self.known and self.known[0] == first and self.known[1] >= min(self.pauses.said, last) and self.known[3]:
                text = self.known[2]            # nothing was said since the last read, so its words stand
            elif kind == "quick" or self.plain():
                text = self.words(first, last, True)
            elif kind == "final" and self.language == "English":
                text = self.words_in_time(first, last)
            else:
                text = self.words(first, last, False)
            if self.cancelled:
                break
            self.expect(text)
            if kind == "final":
                self.finish(first, last, text)
            else:
                self.known = (first, last, text, kind == "careful")
                self.show(text)
            self.keeping_up(last)
        if self.fault:
            raise self.fault
        text = self.whole() if self.tidy and self.n and not self.cancelled else None
        self.send({"type": "done", "id": self.id, "to_ms": self.ms(len(self.sound) // 2), "finals": self.n, "cancelled": self.cancelled, **({"text": text} if text is not None and not self.cancelled else {})})
        if self.cancelled and self.code == "ok":
            self.code = "cancelled"

    def whole(self):
        """The dictation as it should be typed: read again in long stretches, then laid out the way the Mac's own dictation
        does. None when that fails or is no longer wanted; the sentences sent stand."""
        def still():
            """The phone hears after each read that the Mac is at it. Raises when nobody waits any more."""
            if self.cancelled:
                raise Gone(self.why or "cancelled")
            self.send({"type": "tidying", "id": self.id})
        spelled, made = self.every_name(), []

        def lay_out(text):
            try:
                made.append(tidied(text, self.app, self.one_line))
            except Exception as e:          # whatever went wrong, the words are already on the phone
                print(f"lm net: a dictation was not tidied: {type(e).__name__}: {e}", file=sys.stderr)
                made.append(None)
            with self.change:
                self.change.notify()
        try:
            still()
            text = read_again(self.spans, self.heard, STRETCH_S * RATE // FRAME,
                              lambda a, b: self.read(bytes(self.sound[a * FRAME * 2:b * FRAME * 2]), spelled, False)[0], still)
        except Gone:
            if self.cancelled:
                return None
            raise
        # On a thread of its own, so that a cancel does not wait for the model.
        threading.Thread(target=lay_out, args=(text,), daemon=True).start()
        with self.change:
            self.change.wait_for(lambda: made or self.cancelled)
        return made[0] if made else None

    def expect(self, text):
        """Load the small model while the person still talks, once they say something it will be asked about."""
        if self.tidy and not self.loading and edits.needed(" ".join([*(m["text"] for m in self.messages if m["type"] == "final"), text])):
            self.loading = True
            threading.Thread(target=edits.ready, daemon=True).start()

    def keeping_up(self, last):
        """Tell the phone how far the Mac has got, new words or not. Without it a quiet Mac looks like a slow one."""
        self.told = max(self.told, min(last, self.judged // 2 // FRAME))
        self.send({"type": "read", "id": self.id, "to_ms": self.ms(self.told * FRAME)})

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
        if not quick and self.foreign(language):
            text, language = self.read(sound, self.names, True)[0], None
        if not quick and last - first >= SURE:
            self.language = language or self.language
        self.took += time.time() - t
        return text

    def every_name(self):
        """The names this Mac spells right, after the ones the phone sent."""
        return ",".join(dict.fromkeys(n.strip() for n in [*self.names.split(","), *known.saved(), *known.known().split(",")] if n.strip()))

    def brief(self, first, last):
        """A word or two, or nothing: the English model hears "Yeah" in a tap on the screen, and the other one does not."""
        sound = bytes(self.sound[first * FRAME * 2:last * FRAME * 2])
        text, language = self.read(sound, self.every_name(), False)
        return self.read(sound, self.names, True)[0] if text and self.foreign(language) else text

    def foreign(self, language):
        """Whether this is a language the owner does not speak, so it was misheard."""
        return bool(language and self.languages and language not in self.languages)

    def finish(self, first, last, text):
        self.known, self.before = None, []
        if text:
            self.spans.append((first, last))
            self.heard.append(text)
            last = min(last * FRAME, len(self.sound) // 2)
            self.send({"type": "final", "id": self.id, "n": self.n, "text": spoken.exact(text), "from_ms": self.ms(first * FRAME), "to_ms": self.ms(last)})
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
            # Words that may yet turn into a number are not settled: "seven two five" is 725 only once the rest has come.
            sure = re.sub(rf"(?:^|(?<=\s))(?:plus|{spoken.FIGURE})(?:[ ,-]+{spoken.FIGURE})*$", "", text[:settled].rstrip(), flags=re.I)
            now, sure = spoken.exact(text), spoken.exact(sure).rstrip()
            same = next((i for i, (a, b) in enumerate(zip(now, sure)) if a != b), min(len(now), len(sure)))
            shown = now[:same].rstrip()
            self.send({"type": "partial", "id": self.id, "n": self.n, "text": now, "settled": len(shown.encode("utf-16-le")) // 2})


def tidied(text, app, one_line):
    """The words with lists laid out and changes of mind carried out, for this app on a phone. Slash commands, paths and
    "this screenshot" are the Mac's own, so they stay words."""
    app = presets.ON_A_PHONE.get(app, app)
    return pipeline.run({"text": text}, {"app": app, **({"role": "AXTextField"} if one_line else {})}, when=1, preset={**presets.pick(app), "commands": False})["text"].strip()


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
            or not isinstance(context, list) or len(context) > 50 or not all(isinstance(c, str) and len(c) <= 80 for c in context) \
            or not isinstance(msg.get("app") or "", str) or len(msg.get("app") or "") > 200:
        raise Refused("bad_order", "The first message of the dictation could not be read.")
    try:
        json.dumps(msg, ensure_ascii=False).encode()
    except UnicodeEncodeError:              # half an emoji: it could be neither answered nor kept
        raise Refused("bad_order", "The first message of the dictation could not be read.")
    return {"id": msg["id"], "from_ms": at, "context": [c.replace(",", " ") for c in context],
            "tidy": msg.get("tidy") is True, "app": msg.get("app") or "", "one_line": msg.get("one_line") is True}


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

    def talk(self, conn, log, keep):
        """Carry one phone's line until it closes. `log(result, seconds of sound, milliseconds of reading)` and
        `keep(record, sound)` once a dictation."""
        line, now = Line(conn), None
        skipping = False        # a dictation ended in a fault, and its last sound may still be on the way
        line.send({"type": "ready", "warm": self.model.up()})
        self.renew()

        def put_away(over):
            over.thread.join()
            self.leave()
            log(over.code, round(len(over.sound) / 2 / RATE, 1), round(over.took * 1000))
            keep(over.record(), bytes(over.sound))

        def close():
            """Put it away on a thread of its own once it has ended, so that the line is still heard while it is being read."""
            if not now.closing:
                now.closing = threading.Thread(target=put_away, args=(now,))
                now.closing.start()

        def done_with():
            nonlocal now
            close()
            now.closing.join()
            now = None

        def take(kind, body):
            nonlocal now, skipping
            if now and now.closing and not (kind == TEXT and b'"cancel"' in body):
                done_with()             # whatever comes next is for the next dictation, and waits its turn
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
                now, skipping = Dictation(line, self.read, start, self.model.up), False
                self.renew()
            elif what in ("stop", "cancel"):
                if now:                     # else it came just after the end, and there is nothing left to end
                    now.stop() if what == "stop" else now.cancel()
                    close()
            else:
                raise Refused("bad_order", "That message does not fit here.")

        try:
            while True:
                kind, body = line.receive()
                line.idle_since = time.time()
                if now and now.over:
                    skipping = not now.closing      # nobody told it to end, so it was a fault, which the phone has been told
                    done_with()
                try:
                    take(kind, body)
                except Refused as e:
                    skipping = True
                    if now:
                        now.cancel(told=e)
                        done_with()
                    else:
                        line.send({"type": "error", "id": None, "code": e.code, "plain": e.plain, "retry": e.retry})
        except Gone as e:
            if now:
                now.gone(str(e))
                done_with()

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
