#!/usr/bin/env python3
"""Prints the one table of models that `lm models` and `lm status` both show.

Every model you can use is a row with the same labelled columns, whether it runs on this Mac or at
Google or OpenAI, so a reader learns one format. A local model's glyph says whether it is loaded
now; a cloud row has no size, because nothing is stored here.

    model-table.py [--color] [--local-only] [--no-heading]   JSON on stdin:
      {"tiers": [{"alias": "small", "model": "gemma4-e4b-warm"}, ...], "vision": "...", "embed": "...",
       "resident": ["name", ...], "tags": [{"name": "...", "size": bytes}, ...], "down": false,
       "cloud": [{"lane": "gemini", "default": "gemini-4-hydrogen", "models": ["..."]}, ...],
       "image": [rows from `lm studio models --json`]}
Standard library only.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import style  # noqa: E402
try:
    import models  # noqa: E402  (what each tool's -m defaults to)
except Exception:  # the table still prints without the per-tool defaults
    models = None
from helpfmt import dwidth  # noqa: E402

YELLOW, DIM, RESET = "\033[1;33m", "\033[2m", "\033[0m"


def size_text(b):
    """A size the way `ollama list` writes it, in decimal units."""
    if not b:
        return "-"
    if b < 1_000_000_000:
        return f"{b // 1_000_000} MB"
    if b < 10_000_000_000:
        return f"{round(b / 100_000_000) / 10:g} GB"
    return f"{b // 1_000_000_000} GB"


def same_model(name, want):
    return bool(want) and (name == want or name.startswith(want + ":"))


def rows_for(data, local_only):
    resident = data.get("resident", [])
    roles = {}
    for t in data.get("tiers", []):
        roles.setdefault(t["model"], []).append(f"tier {t['alias']}")
    if data.get("vision"):
        roles.setdefault(data["vision"], []).append("vision")
    if data.get("embed"):
        roles.setdefault(data["embed"], []).append("embeddings")

    def role_of(name):
        out = []
        for want, rs in roles.items():
            if same_model(name, want):
                out += rs
        return ", ".join(out)

    rows = []
    tags = data.get("tags", [])
    if tags:
        for t in sorted(tags, key=lambda x: x["name"]):
            rows.append((t["name"], "warm" if t["name"] in resident else "cold", "this Mac", size_text(t.get("size")), role_of(t["name"])))
    elif not local_only:
        seen = set()
        for t in data.get("tiers", []):
            if t["model"] not in seen:
                seen.add(t["model"])
                rows.append((t["model"], "cold", "this Mac", "-", role_of(t["model"])))
    if local_only:
        return rows
    defaults = {}
    if models is not None:
        try:
            cfg = models.config()
            for tool in ("gemini", "research", "agent", "gpt"):
                defaults[tool] = models.default_for(cfg, tool)
        except Exception:
            defaults = {}
    for lane in data.get("cloud", []):
        tools = {"gemini": ("gemini", "research", "agent"), "gpt": ("gpt",)}.get(lane["lane"], (lane["lane"],))
        for m in lane.get("models", []):
            mine = [t for t in tools if defaults.get(t) and (defaults[t] == m or m.endswith("-" + defaults[t]))]
            if not mine and m == lane.get("default"):
                mine = [lane["lane"]]
            role = f"lm {lane['lane']}" + (f", default for {', '.join(mine)}" if mine else "")
            rows.append((m, "external", "cloud", "-", role))
    for im in data.get("image", []):
        cloud = bool(im.get("cloud"))
        if cloud:
            state = "" if im.get("ready") else ", needs a key"
            rows.append((im["id"], "external", "cloud", "-", f"image, {im['name']}{state}"))
        else:
            state = "" if im.get("ready") else ", not downloaded"
            rows.append((im["id"], "cold", "this Mac", f"{im.get('disk_gb', 0)} GB", f"image, {im['name']}{state}"))
    return rows


def render(data, color, local_only=False, heading=True):
    rows = rows_for(data, local_only)
    use = color
    cols = ("MODEL", "RUNS ON", "SIZE", "ROLE")
    plain = [style.model(n, w, color=False) for n, w, *_ in rows]
    widths = [max([dwidth(cols[0])] + [dwidth(p) for p in plain]),
              max([dwidth(cols[1])] + [dwidth(r[2]) for r in rows]),
              max([dwidth(cols[2])] + [dwidth(r[3]) for r in rows])]
    out = []
    if heading:
        out.append(f"{YELLOW}MODELS{RESET}" if use else "MODELS")

    def line(a, b, c, d, a_w):
        return "  " + a + " " * (widths[0] - a_w) + "  " + b.ljust(widths[1]) + "  " + c.ljust(widths[2]) + "  " + d

    head = line(*cols, a_w=dwidth(cols[0])).rstrip()
    out.append(f"{DIM}{head}{RESET}" if use else head)
    for (n, w, runs, size, role), p in zip(rows, plain):
        shown = style.model(n, w, color=use)
        text = line(shown, runs, size, role, a_w=dwidth(p)).rstrip()
        out.append(text)
    if heading:
        legend = f"{style.GLYPHS['warm'][0]} loaded now   {style.GLYPHS['cold'][0]} loads when asked   {style.GLYPHS['external'][0]} runs at Google or OpenAI"
        out += ["", f"  {DIM}{legend}{RESET}" if use else f"  {legend}"]
    if data.get("down"):
        note = "The server is down, so nothing is loaded; it starts on demand and stops after idle."
        out.append(f"  {DIM}{note}{RESET}" if use else f"  {note}")
    return out


def main(argv):
    data = json.load(sys.stdin)
    out = render(data, "--color" in argv, "--local-only" in argv, "--no-heading" not in argv)
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
