#!/usr/bin/env python3
"""Opens a web page the way people will meet it, and says which text and controls are drawn wrong.

    see page <address|file.html> [--width 390,1280] [--theme light,dark] [--json]

It loads the page in a separate headless Chrome at each width and theme, measures it with
lib/page-check.js, and keeps a screenshot of every view with each fault boxed. lib/page-looks.js adds
"look at": wasted space, needless boxes and near misses, which a person settles. No model runs. Needs
uv, which fetches Playwright, and an installed Chrome.

Exit 0 no fault, 1 faults found, 2 bad usage, 10 the page did not load, 12 no such file.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lib"))
import verbs  # noqa: E402
CHECK = (ROOT / "lib" / "page-check.js").read_text()
LOOKS = (ROOT / "lib" / "page-looks.js").read_text()
HEIGHT = 900
TALLEST = 16000
QUIET_MS, PATIENCE_MS, LATE_MS, FRAME_MS = 700, 12000, 5000, 2000
VIEW_S = 45             # what one view may take, with one more for starting: a page that locks up is reported, not waited for
EXAMPLES = 3

# True once the page has stopped changing. A fixed wait measured slow pages before their data came,
# and an empty page has no faults.
SETTLED = """(quiet) => {
  const now = document.body.innerText.length + ':' + document.body.querySelectorAll('*').length + ':' + document.documentElement.scrollHeight;
  if (window.__seen !== now) { window.__seen = now; window.__since = performance.now(); return false; }
  return performance.now() - window.__since > quiet;
}"""

# Moves the page, or its largest scrolling part, about half a screen down, so what slides under a bar shows.
SCROLL = """() => {
  const area = (e) => e.clientWidth * e.clientHeight;
  const root = document.scrollingElement;
  const parts = [...document.querySelectorAll('*')].filter((e) => e !== root && e.scrollHeight > e.clientHeight + 200 && /auto|scroll/.test(getComputedStyle(e).overflowY));
  const part = root.scrollHeight > innerHeight + 200 ? root : parts.sort((a, b) => area(b) - area(a))[0];
  if (!part) return false;
  part.scrollTop = Math.min(innerHeight * 0.55, part.scrollHeight - part.clientHeight);
  return part.scrollTop > 0;
}"""

# The widths at which the page itself changes its layout, from its own style sheets.
TURNS = """() => {
  const out = new Set();
  const walk = (rules) => { for (const r of rules) { if (r.media) for (const m of r.media.mediaText.matchAll(/([\\d.]+)(px|em|rem)/g)) out.add(Math.round(m[1] * (m[2] === 'px' ? 1 : 16))); if (r.cssRules) walk(r.cssRules); } };
  for (const s of document.styleSheets) { try { walk(s.cssRules); } catch { /* a sheet from another site cannot be read */ } }
  return [...out];
}"""

# Every word and icon a person should see, with the part of it no box cuts away.
THINGS = """(limit) => {
  const out = [], seen = new Set();
  const add = (e, kind) => {
    if (seen.has(e) || !e.checkVisibility({ checkVisibilityCSS: true }) || e.closest('[disabled], [aria-disabled=true], [aria-busy=true], [inert], dialog:not([open])')) return;
    let shade = 1;
    for (let p = e; p; p = p.parentElement) shade *= +getComputedStyle(p).opacity;
    const color = getComputedStyle(e).color;
    if (shade < 0.02 || kind === 'words' && (color === 'transparent' || /(, |\\/ )0\\)$/.test(color))) return;      // waiting for a pointer
    let { left, top, right, bottom } = e.getBoundingClientRect();
    const full = (right - left) * (bottom - top);
    for (let p = e.parentElement; p; p = p.parentElement) {
      const cs = getComputedStyle(p), b = p.getBoundingClientRect();
      if (cs.overflowX !== 'visible') { left = Math.max(left, b.left); right = Math.min(right, b.right); }
      if (cs.overflowY !== 'visible') { top = Math.max(top, b.top); bottom = Math.min(bottom, b.bottom); }
    }
    if (right - left < 5 || bottom - top < 5 || (right - left) * (bottom - top) < full * 0.5 || right + scrollX > innerWidth + 1) return;
    const lid = document.elementFromPoint((left + right) / 2, (top + bottom) / 2);
    if (lid && !lid.contains(e) && !e.contains(lid)) for (let p = lid; p; p = p.parentElement) if (/fixed|sticky/.test(getComputedStyle(p).position) && !p.contains(e)) return;   // scrolled under a bar
    seen.add(e); e.dataset.seeKind = kind;
    const host = e.closest('button, a, [role=button]') || e;
    const lines = [];                   // each line of words that no box and no bar cuts, for the look at its two halves
    if (kind === 'words') for (const n of e.childNodes) if (n.nodeType === 3 && /[a-z0-9]{3}/i.test(n.data)) {
      const range = document.createRange(); range.selectNodeContents(n);
      for (const r of range.getClientRects()) if (lines.length < 12 && r.width > 24 && r.height > 9 && r.top >= top - 1 && r.bottom <= bottom + 1 && r.left >= left - 1 && r.right <= right + 1) {
        const barred = [r.top + 2, r.bottom - 2].some((y) => { const on = document.elementFromPoint(r.left + r.width / 2, y); if (!on || e.contains(on)) return false;
          for (let p = on; p; p = p.parentElement) if (/fixed|sticky/.test(getComputedStyle(p).position) && !p.contains(e)) return true; return false; });
        if (!barred) lines.push([r.left + scrollX, r.top + scrollY, r.width, r.height].map(Math.round));
      }
    }
    out.push({ kind, lines, text: (e.textContent || host.getAttribute('aria-label') || host.title || e.alt || '').replace(/\\s+/g, ' ').trim().slice(0, 60),
      where: (host.tagName + [...host.classList].slice(0, 2).map((c) => '.' + c).join('')).toLowerCase(), box: [left + scrollX, top + scrollY, right - left, bottom - top].map(Math.round) });
  };
  document.querySelectorAll('svg, img').forEach((e) => !e.parentElement.closest('svg') && add(e, 'icon'));
  document.querySelectorAll('body *').forEach((e) => { if (!/^(SCRIPT|STYLE|OPTION|NOSCRIPT|TEXTAREA)$/.test(e.tagName) && !e.closest('svg') && [...e.childNodes].some((n) => n.nodeType === 3 && n.data.trim())) add(e, 'words'); });
  return out.slice(0, limit);
}"""
# How much of the page is out of sight inside a panel that fills most of the window, when the window itself does not scroll.
INNER = """() => document.documentElement.scrollHeight > innerHeight + 4 ? 0 : Math.max(0, ...[...document.querySelectorAll('body *')].filter((e) =>
  e.scrollHeight > e.clientHeight + 40 && /auto|scroll/.test(getComputedStyle(e).overflowY) && e.clientHeight > innerHeight * 0.6 && e.clientWidth > innerWidth * 0.4).map((e) => e.scrollHeight - e.clientHeight))"""
# Whether the pointer at this spot brings up all the words of what it is on: a browser tip, or a box that now shows them.
WHOLE_TITLE = """([x, y]) => {
  const flat = (s) => (s || '').replace(/\\s+/g, ' ').trim(), on = document.elementFromPoint(x, y);
  const near = [on, on?.parentElement, on?.parentElement?.parentElement].filter(Boolean);
  const e = near.find((p) => (p.scrollWidth > p.clientWidth + 2 || p.scrollHeight > p.clientHeight + 4) && getComputedStyle(p).overflow !== 'visible');
  if (!e) return true;       // it opened out when pointed at
  const all = flat(e.textContent);
  for (let p = on; p; p = p.parentElement) if (flat(p.title).includes(all)) return true;
  return [...document.querySelectorAll('[role=tooltip], [popover], body > *, [class*=tip]')].some((t) => !t.contains(e) && t.checkVisibility({ checkVisibilityCSS: true, checkOpacity: true }) && flat(t.textContent).includes(all));
}"""
HIDE = """(kind) => { document.getElementById('see-hide')?.remove(); if (!kind) return; const s = document.createElement('style'); s.id = 'see-hide';
  s.textContent = kind === 'still' ? '*,*::before,*::after{transition:none!important;caret-color:transparent!important}' : `*,*::before,*::after{transition:none!important}[data-see-kind="${kind}"]{visibility:hidden!important;opacity:0!important}`; document.head.append(s); }"""
SCREENS = 6
HALF_GONE = 0.35     # a row of pixels through the letters this much fainter than the strongest has lost them
UNSEEN = 45          # the largest change, of 255 in any channel, that a person would not notice

# Numbered boxes over the faults, drawn above everything and removed with the page.
BOXES = """(faults) => faults.forEach((f, i) => {
  const [x, y, w, h] = f.box, d = document.createElement('div');
  d.dataset.seeBox = i + 1;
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
                    reply = page.goto(url, timeout=20000, wait_until="domcontentloaded")   # one slow picture must not stop the look
                    if reply and reply.status >= 400:
                        raise Refusal("page_failed", f"{url} answered {reply.status}", 10)
                    settled, landed = True, ""
                    try:                      # "Loading" sits still too, so the network has to go quiet first
                        page.wait_for_load_state("networkidle", timeout=PATIENCE_MS)
                    except TimeoutError:      # a page that keeps a stream open; the next wait decides
                        pass
                    try:
                        page.wait_for_function(SETTLED, arg=QUIET_MS, timeout=PATIENCE_MS, polling=100)
                    except TimeoutError:      # a clock or a live feed never stops; measure it as it is and say so
                        settled = False
                    if elsewhere(url, page.url):
                        landed = page.url
                    found = {**page.evaluate(CHECK), **page.evaluate(LOOKS)}
                    found["faults"] += unseen(page)
                    if width >= 700:          # a phone has no pointer
                        pointed_at(page, found["looks"])
                    for frame in page.frames[1:]:
                        if not frame.url:     # not loaded yet, and asking it anything would wait for ever
                            continue
                        try:
                            frame.wait_for_function("document.readyState !== 'loading'", timeout=FRAME_MS)
                            at = frame.frame_element().bounding_box() or {"x": 0, "y": 0}
                            for f in frame.evaluate(CHECK)["faults"]:
                                found["faults"].append({**f, "where": "frame " + f["where"], "box": [round(f["box"][0] + at["x"]), round(f["box"][1] + at["y"]), *f["box"][2:]]})
                        except Error:         # an empty frame, or one that left
                            pass
                    first = not views
                    if first:                 # once: what a late script lays over the page
                        page.wait_for_timeout(LATE_MS)
                        late = page.evaluate(CHECK)["faults"]
                        found["faults"] += [f for f in late if (f["kind"], f["text"]) not in {(g["kind"], g["text"]) for g in found["faults"]}]
                        turns = page.evaluate(TURNS)
                    page.evaluate(BOXES, found["faults"])
                    shot = folder / f"page-{theme}-{width}.png"
                    tall_picture(page, shot)
                    moved, scrolled = "", {"faults": [], "looks": []}
                    if page.evaluate(SCROLL):
                        page.evaluate("document.querySelectorAll('[data-see-box]').forEach((e) => e.remove())")
                        page.wait_for_timeout(400)
                        scrolled = {**page.evaluate(CHECK), **page.evaluate(LOOKS)}
                        moved = str(folder / f"page-{theme}-{width}-scrolled.png")
                        page.screenshot(path=moved)
                except Error as exc:
                    raise Refusal("page_failed", f"{url} did not load: {str(exc).splitlines()[0]}", 10)
                finally:
                    page.close()
                views.append({"width": width, "theme": theme, "settled": settled, "landed": landed, "screenshot": str(shot), "scrolled": moved, "texts": found["texts"],
                              "faults": found["faults"] + [f for f in scrolled["faults"] if f["kind"] == "text over text"],
                              "looks": found["looks"] + [f for f in scrolled["looks"] if f["kind"] == "shows through"], "controls": found["controls"], "unread": found["unread"]})
        # Layouts that exist only between the widths asked for: measured, not pictured, unless something is wrong.
        for width in between(turns, widths) if len(widths) > 1 else []:
            page = browser.new_page(viewport={"width": width, "height": HEIGHT}, color_scheme=themes[0])
            try:
                page.goto(url, timeout=20000, wait_until="domcontentloaded")
                page.wait_for_timeout(1500)
                got = page.evaluate(CHECK)
                if got["faults"]:
                    page.evaluate(BOXES, got["faults"])
                    shot = folder / f"page-{themes[0]}-{width}.png"
                    tall_picture(page, shot)
                    views.append({"width": width, "theme": themes[0], "settled": True, "screenshot": str(shot), "scrolled": "", "texts": got["texts"], "faults": got["faults"], "looks": [], "controls": []})
            finally:
                page.close()
        browser.close()
    for v in views:                           # words nobody can read are a fault, not a question
        v["faults"] += [f for f in v["looks"] if f["kind"] == "unreadable"]
        v["looks"] = [f for f in v["looks"] if f["kind"] != "unreadable"]
    return one_theme(views)


def elsewhere(asked, landed):
    """Whether the page that opened is not the one asked for, as when a sign-in page sends you on."""
    a, b = urlsplit(asked), urlsplit(landed)
    return (a.netloc, a.path.rstrip("/")) != (b.netloc, b.path.rstrip("/"))


def one_theme(views):
    """Counts a page once when it looks the same in light and dark, and marks those views."""
    kept = []
    for v in views:
        twin = next((k for k in kept if k["width"] == v["width"] and same_picture(k["screenshot"], v["screenshot"])), None)
        if twin:
            twin["same_as"] = v["theme"]
        else:
            kept.append(v)
    return kept


def between(page_turns, widths):
    """One width inside each layout the page has between the widths already looked at, three at most."""
    edges = [min(widths), *sorted(t for t in page_turns if min(widths) + 40 < t < max(widths) - 40), max(widths)]
    gaps = sorted(((b - a, (a + b) // 2) for a, b in zip(edges, edges[1:])), reverse=True) if len(edges) > 2 else []
    return sorted(w for _, w in gaps[:3])


def tall_picture(page, path):
    """The whole page as one picture, taken in pieces: past 16,384 px Chrome draws the top again."""
    from io import BytesIO
    from PIL import Image
    window = dict(page.viewport_size)
    more = page.evaluate(INNER)
    if more:                                  # the page scrolls inside a panel, so a taller window is what shows it whole
        page.set_viewport_size({**window, "height": min(window["height"] + more, TALLEST - 1)})
        page.wait_for_timeout(300)
        page.screenshot(path=str(path), full_page=True)
        page.set_viewport_size(window)
        return
    height, width = page.evaluate("document.documentElement.scrollHeight"), window["width"]
    if height < TALLEST:
        page.screenshot(path=str(path), full_page=True)
        return
    whole = Image.new("RGB", (width, height))
    for y in range(0, height, TALLEST // 2):
        clip = {"x": 0, "y": y, "width": width, "height": min(TALLEST // 2, height - y)}
        whole.paste(Image.open(BytesIO(page.screenshot(full_page=True, clip=clip))), (0, y))
    whole.save(path)


def unseen(page):
    """Hides all the words, then all the icons, and names each one whose place on the screen did not change,
    and each line of words of which only the upper or the lower part did.

    It goes one screen at a time, six at most: a tall picture moves what sticks to the window.
    """
    from io import BytesIO
    from PIL import Image, ImageChops
    width, height = page.viewport_size["width"], page.viewport_size["height"]

    def picture(kind):
        page.evaluate(HIDE, kind)
        return Image.open(BytesIO(page.screenshot(animations="disabled"))).convert("RGB")

    def reading(down):
        """Every word and icon in this window: {who it is: (the thing, how much of it shows, a line cut through)}."""
        plain, out = picture("still"), {}
        things = [t for t in page.evaluate(THINGS, 1500) if t["box"][0] >= 0 and t["box"][1] >= down and t["box"][1] + t["box"][3] <= down + height]
        for kind in ("words", "icon"):
            mine = [t for t in things if t["kind"] == kind]
            diff = ImageChops.difference(plain, picture(kind)) if mine else None
            for t in mine:
                x, y, w, h = t["box"]
                gone = next((line for line in t["lines"] if line[1] >= down and line[1] + line[3] <= down + height and cut_through(diff, [line[0], line[1] - down, *line[2:]])), None)
                most = max(high for _, high in diff.crop((x, y - down, min(x + w, width), y - down + h)).getextrema())
                out[kind, t["text"], t["where"], x, y] = (t, most, gone)
        page.evaluate(HIDE, "")
        return out
    found, sliced, shows = {}, {}, set()
    for step in range(min(SCREENS, -(-page.evaluate("document.documentElement.scrollHeight") // height))):
        page.evaluate("(y) => scrollTo({ top: y, behavior: 'instant' })", step * height)
        down = page.evaluate("scrollY")
        first = reading(down)
        shows |= {who[:4] for who, (_, most, _) in first.items() if most >= UNSEEN}      # not how far down: a live page grows meanwhile
        if all(most >= UNSEEN and not gone for _, most, gone in first.values()):
            continue
        page.evaluate("(y) => scrollTo({ top: y, behavior: 'instant' })", down)      # a live page may have moved
        page.wait_for_timeout(250)
        again = reading(down)                 # or drawn a thing anew between two pictures, so look twice
        weak = sum(1 for who, (_, most, gone) in first.items() if who in again and (max(most, again[who][1]) < UNSEEN or gone and again[who][2]))
        if weak > max(3, len(first) * 0.3):   # a dialog that covers the window on purpose, or a page that never holds still
            continue
        for who, (t, most, gone) in first.items():
            _, most2, gone2 = again.get(who, (t, UNSEEN, None))
            if gone and gone2:
                sliced.setdefault((t["text"], t["where"]), {"kind": "cut through", "text": t["text"], "where": t["where"], "box": gone, "detail": "part of the letters' height is gone: a fade or a cover ends halfway through the line"})
            most = max(most, most2)
            if most < UNSEEN:
                found.setdefault(who, {"kind": "not seen", "text": t["text"] or t["kind"], "where": t["where"], "box": t["box"], "detail": "nothing of it shows: covered, or the colour of what is behind it" if most < 12 else f"all but invisible, {most} of 255 from its ground"})
    lost = {who: f for who, f in found.items() if who[:4] not in shows}        # else it only passes under a bar
    for _ in range(4):                        # put what is left in the middle of the window, clear of every bar, and look again
        asked = next((f for f in lost.values() if not f.get("met")), None)
        if not asked:
            break
        page.evaluate("(y) => scrollTo({ top: y, behavior: 'instant' })", max(0, asked["box"][1] - height // 2))
        page.wait_for_timeout(250)
        shows |= {who[:4] for who, (_, most, _) in reading(page.evaluate("scrollY")).items() if most >= UNSEEN}
        asked["met"] = True
        lost = {who: f for who, f in lost.items() if who[:4] not in shows}
    lost = [{k: v for k, v in f.items() if k != "met"} for f in lost.values()]
    page.evaluate("scrollTo({ top: 0, behavior: 'instant' })")
    return list(sliced.values()) + lost


def pointed_at(page, looks):
    """Points at each cut title, five at most, and adds to its row whether the whole of it can be read that way."""
    for f in [f for f in looks if f["kind"] == "title cut"][:5]:
        x, y, w, h = f["box"]
        page.evaluate("(y) => scrollTo({ top: y, behavior: 'instant' })", max(0, y - 300))
        at = [x + min(w / 2, 60), y + h / 2 - page.evaluate("scrollY")]
        page.mouse.move(1, 1)
        page.mouse.move(*at)
        page.wait_for_timeout(700)
        if not page.evaluate(WHOLE_TITLE, at):
            f["detail"] += ", and pointing at it does not show the rest"
    page.mouse.move(1, 1)
    page.evaluate("scrollTo({ top: 0, behavior: 'instant' })")


def cut_through(diff, line):
    """Whether part of a line's letters is gone while the rest is plain, as when a fade ends halfway down them.

    DIFF is what changed when the words were hidden. Every row of pixels between the top of an "x" and the
    line the letters stand on crosses some letter, so on whole words each of those rows is strong."""
    x, y, w, h = line
    rows = [max(high for _, high in diff.crop((x, y + i, x + w, y + i + 1)).getextrema()) for i in range(round(h * 0.46), round(h * 0.74))]
    full = max((max(high for _, high in diff.crop((x, y + i, x + w, y + i + 1)).getextrema()) for i in range(h)), default=0)
    lost = sum(r < full * HALF_GONE for r in rows)
    return full > 90 and lost >= max(2, len(rows) * 0.3)


def same_picture(a, b):
    from PIL import Image, ImageChops
    with Image.open(a) as x, Image.open(b) as y:
        return x.size == y.size and not ImageChops.difference(x.convert("RGB"), y.convert("RGB")).getbbox()


def grouped(views, part="faults"):
    """One row for each cause: the same kind of fault on the same sort of element, however often it repeats."""
    out = {}
    for v in views:
        for f in v[part]:
            row = out.setdefault((f["kind"], f["where"]), {"kind": f["kind"], "where": f["where"], "count": {}, "examples": []})
            view = f"{v['width']} {v['theme']}"
            row["count"][view] = row["count"].get(view, 0) + 1
            if len(row["examples"]) < EXAMPLES and f["text"] not in [e["text"] for e in row["examples"]]:
                row["examples"].append({"text": f["text"], "detail": f["detail"], "box": f["box"], "view": view})
    return list(out.values())


def report(url, views, faults, looks):
    lines = [f"{len(faults)} fault{'' if len(faults) == 1 else 's'}, {len(looks)} to look at · {url}"]
    landed = next((v["landed"] for v in views if v.get("landed")), "")
    if landed:
        lines.append(f"  not the page asked for: it sent the browser on to {landed}")
    for title, rows in (("", faults), ("look at", looks)):
        if rows and title:
            lines.append(title)
        for f in rows:
            lines.append(f'  {f["kind"]} · {f["where"]} · ' + ", ".join(f"{n} at {view}" for view, n in f["count"].items()))
            lines += [f'      "{e["text"]}" · {e["detail"]}' for e in f["examples"][:EXAMPLES if not title else 1]]
    if not all(v["texts"] for v in views):
        lines.append("  no text found in: " + ", ".join(f"{v['width']} {v['theme']}" for v in views if not v["texts"]))
    if not all(v["settled"] for v in views):
        lines.append("  still changing when measured: " + ", ".join(f"{v['width']} {v['theme']}" for v in views if not v["settled"]))
    same = [v for v in views if v.get("same_as")]
    if same:
        lines.append("  light and dark are the same picture at: " + ", ".join(str(v["width"]) for v in same) + ". The other theme was not seen")
    skipped = not_checked(views)
    if skipped:
        lines.append("  not checked: " + ", ".join(skipped))
    lines.append("screenshots · " + str(Path(views[0]["screenshot"]).parent))
    return "\n".join(lines)


def not_checked(views):
    """What the page shows that nothing here can read, in words."""
    most = {k: max((v.get("unread") or {}).get(k, 0) for v in views) for k in ("canvas", "video", "sideways")}
    many = lambda n, thing: f"{n} {thing}" + ("" if n == 1 else "s")
    return [many(most[k], words) for k, words in (("canvas", "drawing on a canvas"), ("video", "video"), ("sideways", "box that scrolls sideways (its hidden part)")) if most[k]] if any(most.values()) else []


def across(pages):
    """Buttons that people will read as one and the same, drawn or spelled differently on two of the pages.

    PAGES is [(address, its controls)]. On each page a button counts as it is drawn most often there."""
    seen, spelled = {}, {}
    for url, controls in pages:
        for c in controls:
            label = (c["text"] or c["name"]).strip()
            if not c["where"].startswith("button") or len(label) < 3 or c["on"]:
                continue
            seen.setdefault(label.casefold(), {}).setdefault(url, []).append(c)
            spelled.setdefault(re.sub(r"[^a-z0-9]", "", label.casefold()), {}).setdefault(label, url)
    rows = []
    for label, by_page in seen.items():
        usual = [(url, max(cs, key=lambda c: sum(like(c, d) for d in cs))) for url, cs in by_page.items()]
        for url, c in usual[1:]:
            a_url, a = usual[0]
            if not like(a, c):
                rows.append({"kind": "drawn two ways", "text": a["text"] or a["name"], "one": f"{drawing(a)} on {a_url}", "other": f"{drawing(c)} on {url}",
                             "icon_differs": a["icon"] and c["icon"] and a["mark"] != c["mark"]})
                break
    for ways in spelled.values():
        if len(ways) > 1:
            (one, a), (other, b) = list(ways.items())[:2]
            rows.append({"kind": "spelled two ways", "text": one, "one": f'"{one}" on {a}', "other": f'"{other}" on {b}', "icon_differs": False})
    return rows


def like(a, b):
    return abs(a["height"] - b["height"]) <= 2 and (a["fill"], a["edge"], a["icon"]) == (b["fill"], b["edge"], b["icon"]) and abs(a["radius"] - b["radius"]) <= 2 and a["mark"] == b["mark"]


def drawing(c):
    return f"{c['height']} px, " + ("filled" if c["fill"] else "outlined" if c["edge"] else "bare") + f", corners {c['radius']:g}" + (", with an icon" if c["icon"] else "")


def several(a, as_json):
    """Looks at each page in a process of its own, three at a time, then compares their buttons."""
    from concurrent.futures import ThreadPoolExecutor

    def one(target):
        out = subprocess.run([sys.executable, __file__, target, "--width", a.width, "--theme", a.theme, "--json"], capture_output=True, text=True)
        try:
            return json.loads(out.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return {"ok": False, "code": "page_failed", "message": (out.stderr.strip().splitlines() or ["no answer"])[-1]}
    with ThreadPoolExecutor(3) as pool:
        got = list(pool.map(one, a.target))
    kept = [json.loads((Path(g["artifact"]) / "page.json").read_text()) for g in got if g["ok"]]
    rows = across([(k["url"], max(zip(k["views"], k["controls"]), key=lambda v: v[0]["width"])[1]) for k in kept])
    if as_json:
        print(json.dumps({"ok": all(g["ok"] for g in got), "pages": got, "across": rows}, ensure_ascii=False))
    else:
        for target, g in zip(a.target, got):
            print(g["report"] if g["ok"] else f"see page: {target}: {g['message']}")
        print(f"across {len(kept)} pages, {len(rows)} to look at")
        shared = os.path.commonprefix([k["url"] for k in kept]).rpartition("/")[0] + "/"       # say only how the addresses differ
        for r in rows:
            r = {**r, **{k: r[k].replace(shared, "", 1) for k in ("one", "other")}}
            print(f'  {r["kind"]} · "{r["text"]}"\n      {r["one"]}\n      {r["other"]}' + (" (another icon)" if r["icon_differs"] else ""))
    return next((10 for g in got if not g["ok"]), 1 if any(g["faults"] for g in got) else 0)


def give_up_after(seconds, url, as_json):
    """Ends the run when a page has locked up. Chrome never answers then, so nothing gentler works."""
    def end():
        message = f"{url} stopped answering; gave up after {seconds:g} s"
        print(json.dumps({"ok": False, "code": "page_failed", "message": message, **verbs.remedy_for(verbs.load(), "page_failed")}) if as_json else f"see page: {message}",
              file=sys.stdout if as_json else sys.stderr, flush=True)
        os._exit(10)
    timer = threading.Timer(seconds, end)
    timer.daemon = True
    timer.start()
    return timer


def log(row):
    with open(ROOT / "logs" / "see-history.jsonl", "a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def main():
    as_json = "--json" in sys.argv
    started, stamp = time.time(), datetime.now(timezone.utc)
    try:
        p = Parser(prog="see page", add_help=False)
        p.add_argument("target", nargs="+")
        p.add_argument("--width", default="390,1280")
        p.add_argument("--theme", default="light,dark")
        p.add_argument("--json", action="store_true")
        a = p.parse_args()
        if not re.fullmatch(r"\d{2,4}(,\d{2,4})*", a.width):
            raise Refusal("invalid_args", f"--width takes pixels such as 390,1280, got '{a.width}'", 2)
        themes = a.theme.split(",")
        if not set(themes) <= {"light", "dark"}:
            raise Refusal("invalid_args", f"--theme takes light, dark or light,dark, got '{a.theme}'", 2)
        if len(a.target) > 1:
            return several(a, as_json)
        url = address(a.target[0])
        name = re.sub(r"[^a-z0-9]+", "-", re.sub(r"^\w+://", "", url).lower()).strip("-")[-40:]
        folder = ROOT / "outputs" / "see" / f"{stamp:%Y%m%dT%H%M%SZ}-page-{name}"
        folder.mkdir(parents=True, exist_ok=True)
        widths = [int(w) for w in a.width.split(",")]
        limit = give_up_after(float(os.environ.get("LM_SEE_PAGE_LIMIT_S") or VIEW_S * (1 + len(widths) * len(themes))), url, as_json)
        views = look(url, widths, themes, folder)
        limit.cancel()
    except Refusal as exc:
        if as_json:
            print(json.dumps({"ok": False, "code": exc.code, "message": str(exc), **verbs.remedy_for(verbs.load(), exc.code)}))
        else:
            print(f"see page: {exc}", file=sys.stderr)
        return exc.exit_code
    faults, looks, ms = grouped(views), grouped(views, "looks"), int((time.time() - started) * 1000)
    text = report(url, views, faults, looks)
    result = {"ok": True, "url": url, "faults": faults, "looks": looks, "not_checked": not_checked(views), "report": text,
              "views": [{k: v[k] for k in ("width", "theme", "texts", "settled", "screenshot", "scrolled")} | {"landed": v.get("landed", "")} for v in views],
              "ms": ms, "artifact": str(folder)}
    (folder / "page.json").write_text(json.dumps({**result, "every_fault": [v["faults"] for v in views], "every_look": [v["looks"] for v in views],
                                                 "controls": [v["controls"] for v in views]}, indent=1, ensure_ascii=False))
    log({"ts": f"{stamp:%Y-%m-%dT%H:%M:%SZ}", "img": url, "img2": None, "mode": "page", "model": "measure", "crop": None, "prompt": "",
         "response": text, "ms": ms, "artifact": str(folder), "caller": os.getcwd(),
         "tty": os.environ.get("LM_TTY") or None, "session": os.environ.get("LM_SESSION") or None})
    print(json.dumps(result, ensure_ascii=False) if as_json else text)
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
