#!/usr/bin/env python3
"""lib/page-check.js finds each planted layout fault, and says nothing about a page without one.
lib/see-page.py waits for a slow page, and gives one row for each cause.

    uv run --with playwright python3 probe/fixtures/page-check-contract.py

The two pages differ only in the planted faults, so a rule that always fires fails on the clean one.
The clean page holds the look-alikes that are fine: an ellipsis, a fade, a one-line limit, text for
screen readers, a badge on a corner, a hidden menu, a scrolling strip.
"""
import importlib.util
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

LIB = Path(__file__).resolve().parents[2] / "lib"
CHECK = (LIB / "page-check.js").read_text()
spec = importlib.util.spec_from_file_location("see_page", LIB / "see-page.py")
see_page = importlib.util.module_from_spec(spec)
spec.loader.exec_module(see_page)

# A page that says "Loading" until its server answers, two seconds later, with three titles that get cut.
SLOW = b"""<!doctype html><title>slow</title><div id=list>Loading</div><script>
fetch('/rows').then((r) => r.text()).then((t) => { list.innerHTML = t })</script>"""
ROWS = b'<p class="row" style="width:60px;overflow:hidden;white-space:nowrap">A title too long to fit</p>' * 3


class SlowServer(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/rows":
            time.sleep(2)
        body = ROWS if self.path == "/rows" else SLOW
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass

PAGE = """<!doctype html><meta charset=utf-8><title>t</title><style>
body{font:16px/1.4 Arial;margin:20px;width:900px}
.btn{width:200px;height:40px;line-height:40px;border:1px solid #888;white-space:nowrap;margin:8px 0;padding:0 8px;box-sizing:border-box}
.clip{overflow:hidden} .dots{overflow:hidden;text-overflow:ellipsis}
.bar{position:relative;height:30px} .bar span{position:absolute;top:0;white-space:nowrap}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%%)}
.col{width:400px} .col div{width:240px;margin:6px auto;background:#25f;color:#fff}
.strip{width:200px;overflow-x:auto;white-space:nowrap}
</style>
<div class="btn clip">%(clip)s</div>
<div class="btn dots" style="display:flex">%(flex)s</div>
<div class="btn dots">A long label that ends in dots because the author chose it</div>
<div class="bar"><span style="left:0">Export report</span><span style="left:%(left)spx">Share with team</span></div>
<div class="btn">%(outside)s</div>
<div class="col"><div>One</div><div style="%(line)s">Two</div><div>Three</div><div>Four</div></div>
<span class="sr">Only for screen readers, and much longer than one pixel</span>
<div style="position:relative;width:120px" class="btn">Inbox<b style="position:absolute;right:-10px;top:-12px;line-height:1;background:#c00;color:#fff">12</b></div>
<div style="display:none"><div class="btn clip">A hidden label that would be cut off if it were ever shown here</div></div>
<div class="btn clip" style="mask-image:linear-gradient(90deg,#000 80%%,transparent)">A long label that fades out because the author chose it</div>
<div style="width:200px;height:22px;overflow:hidden;display:-webkit-box;-webkit-line-clamp:1;-webkit-box-orient:vertical">A note held to one line, whose hidden second line lies under the next text</div>
<div class="strip">A strip that scrolls on purpose, so its long text is not cut off at all</div>
<ul><li>First</li><li>Second</li><li>Third</li></ul>
<button style="%(off)s">Save</button>%(wide)s"""

CLEAN = {"clip": "Fits", "flex": "Fits", "left": 200, "outside": "Fits", "line": "", "off": "", "wide": ""}
PLANTED = [
    ("cut off", {"clip": "Archive project and send it to the finance team"}),
    ("cut off", {"flex": "Dots asked for on a flex box, where the browser never draws them"}),
    ("text over text", {"left": 60}),
    ("outside its box", {"outside": "Download invoice for the whole of last year"}),
    ("out of line", {"line": "position:relative;left:40px"}),
    ("off the page", {"off": "position:absolute;left:-400px"}),
    ("scrolls sideways", {"wide": '<div style="width:3000px;height:4px"></div>'}),
]


def slow_page():
    server = ThreadingHTTPServer(("127.0.0.1", 0), SlowServer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as d:
        rows = see_page.grouped(see_page.look(f"http://127.0.0.1:{server.server_port}/", [390], ["light"], Path(d)))
    server.shutdown()
    got = [(r["kind"], r["where"], r["count"]) for r in rows]
    want = [("cut off", "p.row", {"390 light": 3})]
    return [] if got == want else [f"slow page: wanted {want}, got {got}"]


def main():
    fails = slow_page()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 900})

        def kinds(values):
            page.set_content(PAGE % {**CLEAN, **values})
            return [f"{f['kind']}: {f['text']} ({f['detail']})" for f in page.evaluate(CHECK)["faults"]]

        clean = kinds({})
        if clean:
            fails.append(f"the clean page has no fault, but got {clean}")
        for kind, values in PLANTED:
            got = kinds(values)
            if [g.split(":")[0] for g in got] != [kind]:
                fails.append(f"planted '{kind}', got {got}")
        browser.close()
    for f in fails:
        print("FAIL", f)
    print(f"page-check contract: {len(PLANTED) + 2 - len(fails)} ok, {len(fails)} failed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
