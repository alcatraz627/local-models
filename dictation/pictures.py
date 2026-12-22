#!/usr/bin/env python3
"""Draws the README's pictures again, from the app itself with made-up dictations, in dark and light.

Run it after a change to how the panel looks: .venv/bin/python dictation/pictures.py
"""
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import dictate  # noqa: E402

SHEETS = {"talking": [["worded", "wordedwriting", "typed"]],
          "after": [["playing", "drafted"], ["fixing", "learned"], ["flagged", "dropped"]],
          "changes": [["edited", "editedundone"]],
          "history": [["list-picked", "list-playing"]],
          "settings": [["settings-general", "settings-names"]]}
GAP = 40


def sheet(rows, shots, back):
    """The pictures in rows, on one background."""
    wide = max(sum(shots[s].width + GAP for s in row) for row in rows) + GAP
    tall = [max(shots[s].height for s in row) for row in rows]
    out = Image.new("RGBA", (wide, sum(tall) + GAP * (len(rows) + 1)), back)
    y = GAP
    for row, high in zip(rows, tall):
        x = GAP
        for s in row:
            out.alpha_composite(shots[s], (x, y))
            x += shots[s].width + GAP
        y += high + GAP
    return out.convert("RGB")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        program = Path(tmp) / "dictation"
        subprocess.run(dictate.compile_line(program), check=True)
        for theme, back in (("dark", (13, 17, 23, 255)), ("light", (246, 248, 250, 255))):
            names = {s for rows in SHEETS.values() for row in rows for s in row}
            for s in names:
                subprocess.run([str(program), "--picture", f"{tmp}/{s}.png", s, *(["--light"] if theme == "light" else [])], check=True)
            shots = {s: Image.open(f"{tmp}/{s}.png").convert("RGBA") for s in names}
            for name, rows in SHEETS.items():
                file = HERE / "pictures" / f"{name}-{theme}.png"
                file.parent.mkdir(exist_ok=True)
                sheet(rows, shots, back).save(file, optimize=True)
                print(file)


if __name__ == "__main__":
    main()
