#!/usr/bin/env python3
"""Opens a web page the way people will meet it, and says which text and controls are drawn wrong.

    see page <address|file.html> [--width 390,1280] [--theme light,dark] [--json]

It loads the page in a separate headless Chrome at each width and theme, measures it with
lib/page-check.js, and keeps a screenshot of every view with each fault boxed. No model runs. Needs
uv, which fetches Playwright, and an installed Chrome.

Exit 0 no fault, 1 faults found, 2 bad usage, 10 the page did not load, 12 no such file.
"""
import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lib"))
import verbs  # noqa: E402
CHECK = (ROOT / "lib" / "page-check.js").read_text()
HEIGHT = 900
QUIET_MS, PATIENCE_MS = 700, 12000
EXAMPLES = 3

# True once the page has stopped changing. A fixed wait measured slow pages before their data came,
# and an empty page has no faults.
SETTLED = """(quiet) => {
  const now = document.body.innerText.length + ':' + document.body.querySelectorAll('*').length + ':' + document.documentElement.scrollHeight;
  if (window.__seen !== now) { window.__seen = now; window.__since = performance.now(); return false; }
  return document.readyState === 'complete' && performance.now() - window.__since > quiet;
}"""

# Numbered boxes over the faults, drawn above everything and removed with the page.
BOXES = """(faults) => faults.forEach((f, i) => {
  const [x, y, w, h] = f.box, d = document.createElement('div');
  d.style.cssText = `position:absolute;left:${x - 3}px;top:${y - 3}px;width:${w + 6}px;height:${Math.max(h, 4) + 6}px;` +
    'border:2px solid #f0f;box-sizing:border-box;z-index:2147483647;pointer-events:none';
  const n = document.createElement('b');
  n.textContent = i + 1;
  n.style.cssText = 'position:absolute;right:0;bottom:100%;background:#f0f;color:#fff;font:bold 11px/14px Arial;padding:0 4px';
  d.append(n);
  document.documentElement.append(d);
})"""


class Refusal(Exception):
    def __init__(self, code, message, exit_code):
        super().__init__(message)
        self.code, self.exit_code = code, exit_code


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Refusal("invalid_args", message, 2)


def address(target):
    if re.match(r"^(https?|file)://", target):
        return target
    if re.match(r"^(localhost|127\.0\.0\.1|\d+\.\d+\.\d+\.\d+)(:\d+)?(/|$)", target):
        return "http://" + target
    path = Path(target).expanduser()
    if not path.exists():
        raise Refusal("item_missing", f"no such file: {target}", 12)
    return path.resolve().as_uri()


def look(url, widths, themes, folder):
    """One row per view: its width, theme, screenshot and faults."""
    from playwright.sync_api import Error, TimeoutError, sync_playwright
    views = []
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="chrome", headless=True)
        except Error as exc:
            raise Refusal("page_failed", f"cannot start Chrome: {str(exc).splitlines()[0]}", 10)
        for width in widths:
            for theme in themes:
                page = browser.new_page(viewport={"width": width, "height": HEIGHT}, color_scheme=theme)
                try:
                    reply = page.goto(url, timeout=20000)
                    if reply and reply.status >= 400:
                        raise Refusal("page_failed", f"{url} answered {reply.status}", 10)
                    settled = True
                    try:                      # "Loading" sits still too, so the network has to go quiet first
                        page.wait_for_load_state("networkidle", timeout=PATIENCE_MS)
                    except TimeoutError:      # a page that keeps a stream open; the next wait decides
                        pass
                    try:
                        page.wait_for_function(SETTLED, arg=QUIET_MS, timeout=PATIENCE_MS, polling=100)
                    except TimeoutError:      # a clock or a live feed never stops; measure it as it is and say so
                        settled = False
                    found = page.evaluate(CHECK)
                    page.evaluate(BOXES, found["faults"])
                    shot = folder / f"page-{theme}-{width}.png"
                    page.screenshot(path=str(shot), full_page=True)
                except Error as exc:
                    raise Refusal("page_failed", f"{url} did not load: {str(exc).splitlines()[0]}", 10)
                finally:
                    page.close()
                views.append({"width": width, "theme": theme, "settled": settled, "screenshot": str(shot), **{k: found[k] for k in ("texts", "faults")}})
        browser.close()
    return views


def grouped(views):
    """One row for each cause: the same kind of fault on the same sort of element, however often it repeats."""
    out = {}
    for v in views:
        for f in v["faults"]:
            row = out.setdefault((f["kind"], f["where"]), {"kind": f["kind"], "where": f["where"], "count": {}, "examples": []})
            view = f"{v['width']} {v['theme']}"
            row["count"][view] = row["count"].get(view, 0) + 1
            if len(row["examples"]) < EXAMPLES and f["text"] not in [e["text"] for e in row["examples"]]:
                row["examples"].append({"text": f["text"], "detail": f["detail"], "box": f["box"], "view": view})
    return list(out.values())


def report(url, views, faults):
    lines = [f"{len(faults)} fault{'' if len(faults) == 1 else 's'} · {url}"]
    for f in faults:
        lines.append(f'  {f["kind"]} · {f["where"]} · ' + ", ".join(f"{n} at {view}" for view, n in f["count"].items()))
        lines += [f'      "{e["text"]}" · {e["detail"]}' for e in f["examples"]]
    if not all(v["texts"] for v in views):
        lines.append("  no text found in: " + ", ".join(f"{v['width']} {v['theme']}" for v in views if not v["texts"]))
    if not all(v["settled"] for v in views):
        lines.append("  still changing when measured: " + ", ".join(f"{v['width']} {v['theme']}" for v in views if not v["settled"]))
    lines.append("screenshots · " + str(Path(views[0]["screenshot"]).parent))
    return "\n".join(lines)


def log(row):
    with open(ROOT / "logs" / "see-history.jsonl", "a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def main():
    as_json = "--json" in sys.argv
    started, stamp = time.time(), datetime.now(timezone.utc)
    try:
        p = Parser(prog="see page", add_help=False)
        p.add_argument("target")
        p.add_argument("--width", default="390,1280")
        p.add_argument("--theme", default="light,dark")
        p.add_argument("--json", action="store_true")
        a = p.parse_args()
        if not re.fullmatch(r"\d{2,4}(,\d{2,4})*", a.width):
            raise Refusal("invalid_args", f"--width takes pixels such as 390,1280, got '{a.width}'", 2)
        themes = a.theme.split(",")
        if not set(themes) <= {"light", "dark"}:
            raise Refusal("invalid_args", f"--theme takes light, dark or light,dark, got '{a.theme}'", 2)
        url = address(a.target)
        name = re.sub(r"[^a-z0-9]+", "-", re.sub(r"^\w+://", "", url).lower()).strip("-")[-40:]
        folder = ROOT / "outputs" / "see" / f"{stamp:%Y%m%dT%H%M%SZ}-page-{name}"
        folder.mkdir(parents=True, exist_ok=True)
        views = look(url, [int(w) for w in a.width.split(",")], themes, folder)
    except Refusal as exc:
        if as_json:
            print(json.dumps({"ok": False, "code": exc.code, "message": str(exc), **verbs.remedy_for(verbs.load(), exc.code)}))
        else:
            print(f"see page: {exc}", file=sys.stderr)
        return exc.exit_code
    faults, ms = grouped(views), int((time.time() - started) * 1000)
    text = report(url, views, faults)
    result = {"ok": True, "url": url, "faults": faults, "views": [{k: v[k] for k in ("width", "theme", "texts", "settled", "screenshot")} for v in views],
              "ms": ms, "artifact": str(folder)}
    (folder / "page.json").write_text(json.dumps({**result, "every_fault": [v["faults"] for v in views]}, indent=1, ensure_ascii=False))
    log({"ts": f"{stamp:%Y-%m-%dT%H:%M:%SZ}", "img": url, "img2": None, "mode": "page", "model": "measure", "crop": None, "prompt": "",
         "response": text, "ms": ms, "artifact": str(folder), "caller": os.getcwd(),
         "tty": os.environ.get("LM_TTY") or None, "session": os.environ.get("LM_SESSION") or None})
    print(json.dumps(result, ensure_ascii=False) if as_json else text)
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
