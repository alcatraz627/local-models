#!/usr/bin/env python3
"""Gets the sound out of a recording macOS cannot open, such as the webm files a browser records.

    uv run --with av python3 any-audio.py IN OUT.wav

Writes 16 kHz mono. Exit 0 written, 1 no sound could be read.
"""
import sys
import wave

import av


def main(src, dst):
    try:
        with av.open(src) as box, wave.open(dst, "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(16000)
            to = av.AudioResampler(format="s16", layout="mono", rate=16000)
            for frame in box.decode(audio=0):
                for f in to.resample(frame):
                    out.writeframes(bytes(f.planes[0])[: f.samples * 2])
            for f in to.resample(None):
                out.writeframes(bytes(f.planes[0])[: f.samples * 2])
    except (av.FFmpegError, IndexError, OSError) as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
