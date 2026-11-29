#!/usr/bin/env python3
"""Behaviour checks for lib/text-check.py: which quoted phrases count as lettering, and how
a reading is matched. Model-free: the matching half runs on stand-in OCR text, so it needs
no image and no mac-ocr. Run: python3 probe/fixtures/text-check.py
"""
import importlib.util
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("tc", HERE / "lib" / "text-check.py")
tc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tc)

cases = [
    ("a shop sign that reads \"OPEN\"", ["OPEN"]),
    ("a poster with the headline “LOCAL MODELS” and \"RUN IT YOURSELF\"", ["LOCAL MODELS", "RUN IT YOURSELF"]),
    ("a \"vintage\" car on a road", []),                         # scare quotes, no ask for text
    ("a 24\" monitor and a 5\" phone on a desk", []),             # inch marks
    ("a sign reading \"!!!\"", []),                               # nothing a reader could check
    ("a sign reading \"日本語\"", []),
    ("a label that says \"$24.99\"", ["$24.99"]),
]
bad = 0
for prompt, want in cases:
    got = tc.phrases(prompt)
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL") + f" phrases: {prompt!r} -> {got}")

reads = [
    (["NO", "EXIT"], "NO PARKING\nEMERGENCY EXIT", False),        # words present but not together
    (["FRESH", "BREAD", "DAILY"], "FRESH\nBREAD\nDAILY", True),   # one word per line still together
    (["RUN", "IT", "YOURSELF"], "run it yourset", False),
]
for want, read, expect in reads:
    ok = tc.together(want, tc.tokens(read)) == expect
    bad += not ok
    print(("ok  " if ok else "FAIL") + f" together: {' '.join(want)} in {read!r} -> {expect}")

print(f"text-check: {len(cases) + len(reads) - bad}/{len(cases) + len(reads)} passed")
sys.exit(1 if bad else 0)
