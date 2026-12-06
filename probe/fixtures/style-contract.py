#!/usr/bin/env python3
"""Checks that lm's terminal look holds: glyphs, family colours, the ASCII fallback, and the doc table.

Model-free and instant. Run: python3 probe/fixtures/style-contract.py
"""
import os
import re
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "lib"))
import style  # noqa: E402

UTF = {"LANG": "en_US.UTF-8", "LC_ALL": "", "LC_CTYPE": "", "LM_ASCII": "", "NO_COLOR": "", "TERM": "xterm-256color"}


def env(**kw):
    return mock.patch.dict(os.environ, {**UTF, **kw})


class Style(unittest.TestCase):
    def test_family_split(self):
        cases = {"google/gemini-4-hydrogen": ("gemini", "gemini", "-4-hydrogen"),
                 "gpt-6.2-sol": ("gpt", "gpt", "-6.2-sol"),
                 "qwen3-coder:30b": ("qwen", "qwen", "3-coder:30b"),
                 "gemma4-e4b-warm": ("gemma", "gemma", "4-e4b-warm"),
                 "Llama3.2": ("llama", "Llama", "3.2"),
                 "phi4": ("other", "phi4", "")}
        for mid, want in cases.items():
            self.assertEqual(style.split_model(mid), want, mid)

    def test_family_and_variant_share_a_hue_in_two_shades(self):
        with env():
            out = style.model("gemini-4-hydrogen", "external", color=True)
        base, light = style.FAMILIES["gemini"]
        self.assertIn(f"\033[38;5;{base}m☁", out)
        self.assertIn(f"\033[38;5;{base}mgemini", out)
        self.assertIn(f"\033[38;5;{light}m-4-hydrogen", out)
        self.assertNotEqual(base, light)

    def test_local_glyph_is_green_warm_and_yellow_cold(self):
        with env():
            warm = style.model("gemma4", "warm", color=True)
            cold = style.model("gemma4", "cold", color=True)
            ext = style.model("gemma4", "external", color=False)
        self.assertTrue(warm.startswith(f"\033[38;5;{style.STATE['warm']}m●"), warm)
        self.assertTrue(cold.startswith(f"\033[38;5;{style.STATE['cold']}m○"), cold)
        self.assertNotEqual(style.STATE["warm"], style.STATE["cold"])
        self.assertIn(f"\033[38;5;{style.FAMILIES['gemma'][0]}mgemma", warm)
        self.assertTrue(ext.startswith("☁ "))

    def test_glyph_is_dimmer_than_text(self):
        with env():
            self.assertEqual(style.glyph("time", color=True), f"{style.DIM}⏱{style.RESET}")

    def test_no_colour_off_a_terminal_or_with_no_color(self):
        with env(NO_COLOR="1"):
            self.assertNotIn("\033", style.model("gpt-6.2-sol", "external"))
        with env(), open(os.devnull, "w") as sink:
            self.assertFalse(style.use_color(sink))
        with env(LM_FORCE_COLOR="1"), open(os.devnull, "w") as sink:
            self.assertTrue(style.use_color(sink))

    def test_no_color_wins_even_when_colour_is_forced(self):
        with env(NO_COLOR="1", LM_FORCE_COLOR="1"):
            self.assertNotIn("\033", style.model("gpt-6.2-sol", "external"))
            self.assertNotIn("\033", style.glyph("time"))
        with env(TERM="dumb", LM_FORCE_COLOR="1"):
            self.assertNotIn("\033", style.glyph("time"))

    def test_locale_chain_and_ascii_switch(self):
        for kw, want in (({"LANG": "", "LC_CTYPE": "en_US.UTF-8"}, False), ({"LC_ALL": "en_US.UTF-8", "LANG": "C"}, False),
                         ({"LANG": "", "LC_CTYPE": "C"}, True), ({"LM_ASCII": "0"}, False)):
            with env(**kw):
                self.assertEqual(style.ascii_only(), want, kw)

    def test_durations_and_odd_ids(self):
        self.assertEqual([style.duration(s) for s in (0.095, 5.7, 59.96, 600, 5400, None)],
                         ["95ms", "5.7s", "1m", "10m", "1h30m", "0ms"])
        self.assertEqual(style.split_model("gptq-7b")[0], "other")
        self.assertEqual(style.split_model("google/gemini-4-neon")[0], "gemini")

    def test_ascii_fallback(self):
        for kw in ({"LM_ASCII": "1"}, {"LC_ALL": "C"}, {"LANG": "C", "LC_ALL": ""}):
            with env(**kw):
                text = style.model("gemini-4-hydrogen", "external", color=False) + " ".join(
                    style.glyph(g, color=False) for g in style.GLYPHS)
                self.assertTrue(text.isascii(), f"{kw}: {text!r}")
        with env():
            self.assertFalse(style.ascii_only())

    def test_doc_table_matches_the_code(self):
        with open(os.path.join(ROOT, "docs", "terminal-style.md"), encoding="utf-8") as f:
            doc = f.read()
        glyph_rows = {m[0]: (m[1], m[2]) for m in re.findall(r"^\| ([a-z-]+) \| (\S+) \| (\S+) \| [^|]+\|$", doc, re.M)}
        self.assertEqual(glyph_rows, style.GLYPHS)
        colour_rows = {m[0]: (int(m[1]), int(m[2])) for m in re.findall(r"^\| ([a-z]+) \| [a-z-]+ \| (\d+), (\d+) \|$", doc, re.M)}
        self.assertEqual(colour_rows, style.FAMILIES)


if __name__ == "__main__":
    unittest.main(verbosity=1)
