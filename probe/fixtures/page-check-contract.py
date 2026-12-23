#!/usr/bin/env python3
"""lib/page-check.js finds each planted layout fault, and says nothing about a page without one.
lib/see-page.py waits for a slow page, and gives one row for each cause.

    uv run --with playwright python3 probe/fixtures/page-check-contract.py

The two pages differ only in the planted faults, so a rule that always fires fails on the clean one.
The clean page holds the look-alikes that are fine: an ellipsis, a fade, a one-line limit, text for
screen readers, a badge on a corner, a hidden menu, a scrolling strip.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

LIB = Path(__file__).resolve().parents[2] / "lib"
CHECK = (LIB / "page-check.js").read_text()
LOOKS = (LIB / "page-looks.js").read_text()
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
        if self.path == "/login":
            self.send_response(302)
            self.send_header("Location", "/home")
            self.end_headers()
            return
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
<div>Field name <span style="display:%(loading)s;width:90px;height:20px;background:#ccc"></span></div>
<div style="width:200px;height:6px;background:#ddd"><span style="display:block;width:0%%;height:6px;background:#25f"></span></div>
<button style="%(off)s">Save</button>%(wide)s"""

CLEAN = {"clip": "Fits", "flex": "Fits", "left": 200, "outside": "Fits", "line": "", "off": "", "wide": "", "loading": "block"}
PLANTED = [
    ("cut off", {"clip": "Archive project and send it to the finance team"}),
    ("cut off", {"flex": "Dots asked for on a flex box, where the browser never draws them"}),
    ("text over text", {"left": 60}),
    ("outside its box", {"outside": "Download invoice for the whole of last year"}),
    ("out of line", {"line": "position:relative;left:40px"}),
    ("off the page", {"off": "position:absolute;left:-400px"}),
    ("scrolls sideways", {"wide": '<div style="width:3000px;height:4px"></div>'}),
    ("no size", {"loading": "inline"}),
]


# The page page-looks.js reads: three cards, a toolbar and a list, with nothing to question until one value changes.
LOOK_PAGE = """<!doctype html><html lang=%(lang)s><meta charset=utf-8><title>t</title><style>
*{box-sizing:border-box} body{font:14px/20px Arial;margin:0;color:#111;background:#fff} main{padding:70px 20px;width:900px;margin-top:%(push)s} .plate{width:300px;height:30px;margin:0 0 10px;background:#dde;border-radius:6px}
.top{position:sticky;top:0;height:50px;background:%(bar)s;padding:15px 20px;z-index:2}
.card{width:400px;padding:12px 16px;background:#eef;border:1px solid #99b;border-radius:8px;margin-bottom:10px}
.card p{margin:0 0 4px} .card p:last-child{margin:0} .chip{display:inline-block;background:#dde;border:1px solid #aab;border-radius:6px;padding:0 8px;margin-left:0}
.form{background:#f6f6fa;border:1px solid #ccd;border-radius:8px;width:400px;margin-top:12px;%(form)s} .form textarea{height:22px;line-height:20px;border:0;background:none;width:300px;font:14px/20px Arial;display:block}
.band{width:700px;height:60px;background:%(band)s;border-radius:8px} .pair{display:flex;gap:%(air)s} .pair div{height:30px;width:90px;background:#dde;border-radius:6px}
.sheet{background:%(sheet)s;padding:10px;width:760px;margin-top:20px} .grid{margin:4px 0;border:1px solid #99b;border-radius:%(corner)s;width:300px}
table{border-collapse:collapse;table-layout:fixed;width:500px} td{border:0;height:24px;padding:0} td div{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.state{display:flex;align-items:center;flex-wrap:wrap;gap:8px;margin-top:12px} .foot{display:grid;width:300px;gap:8px;grid-auto-flow:%(foot)s;justify-content:start;margin-top:12px}
.quote{background:#dff;border:1px solid #9bb;padding:4px 10px;margin:4px 0;width:300px}
.tools{display:flex;flex-wrap:wrap;gap:8px;width:%(tools)s;align-items:center;margin:20px 0}
button{height:32px;border:0;background:none;font:14px Arial;padding:0 10px} li{height:24px;margin:0 0 6px} ul{padding:0;list-style:none}
h2{font-size:20px;line-height:26px;margin:0 0 4px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
</style><div class=top>Desk</div><main>
<div class=card><h2>%(title)s</h2><p>%(state)s</p><p>Send the first report</p><p style="%(edge)s">FD number 17</p></div>
<div class=card><h2>Second card</h2><p>%(state2)s</p><p>Check the backup</p><p style="%(hole)s">FD number 18</p></div>
<div class=card><h2>Third card</h2><p>%(state3)s</p><div class=quote>A quote set in on purpose</div><p>Book the room</p><p><span class=chip>FD number 19</span></p></div>
<div class=tools><button title=Reply>Reply now</button><button style="%(height)s">Keep it</button><button style="%(level)s">Save it</button><button style="%(outline)s">Remove</button></div>
<ul><li>One</li><li>Two</li><li style="%(gap)s">Three</li><li>Four</li><li>Five</li></ul>
<p style="color:%(ink)s">A line of ordinary words</p><div class=side><button style="%(twin)s">Reply now</button></div>
<div class=form><textarea placeholder="Write a reply"></textarea></div>
<div class=sheet><div class=band>Heading</div></div><div class=pair><div>Mon</div><div>Tue</div></div>
<div class=card><p>Fourth card</p><p>With a table</p><div class=grid>Cell one<br>Cell two<br>Cell three</div></div><button style="background:#ddd">Done %(key)s</button>
<p style="width:%(star)s">Amount<span> *</span></p><table><tr><td>State<td>Card<td>Place</tr>%(rows)s</table>
<div class=state style="width:%(state_w)s"><span>Task</span><span>Working now</span><span><button>More</button></span></div><div class=foot><button>Pass it on</button><button>Take back</button></div>
<section><div style="overflow:%(lid)s;padding:4px;width:200px"><b style="display:block;width:20px;height:20px;box-shadow:0 0 0 8px rgba(80,120,255,.5)"></b></div><div style="width:300px;%(dots)s">Words on a ground</div><p>From Dec 1 to Dec 9</p><p>%(date)s</p></section>
<section><div class=plate>Plate one</div><div class=plate>Plate two</div><div class=plate style="width:%(wide)s">Plate three</div></section><input value="manager@example.test" style="width:%(field)s;font:14px Arial"><p>%(foreign)s</p>
<div style="height:1500px"></div></main>"""
LOOK_CLEAN = {"lang": "en", "push": "0", "wide": "300px", "field": "240px", "foreign": "Short words", "lid": "visible", "dots": "", "date": "Until Nov 3", "bar": "#fff", "title": "First card", "state": "Waiting", "state2": "Answered", "state3": "Sent", "edge": "", "hole": "", "tools": "600px",
              "height": "", "level": "", "outline": "", "gap": "", "ink": "#333", "twin": "", "form": "", "band": "#e8e8f4", "air": "8px", "sheet": "#f4f4fd", "corner": "6px", "key": "<kbd>e</kbd>", "foot": "column", "star": "200px", "state_w": "300px", "rows": "<tr><td>Sent<td><div>Short words</div><td>Desk</tr>" * 3}
LOOK_PLANTED = [
    ("nearly in line", {"edge": "padding-left:6px"}),
    ("hole", {"hole": "margin-top:40px"}),
    ("said twice", {"state": "Send the first report"}),
    ("said in every one", {"state": "No agent took it", "state2": "No agent took it", "state3": "No agent took it"}),
    ("uneven gap", {"gap": "margin-bottom:18px"}),
    ("odd height", {"height": "height:38px"}),
    ("off the line", {"level": "position:relative;top:4px"}),
    ("wraps", {"tools": "270px"}),
    ("drawn two ways", {"twin": "height:24px;font-size:11px"}),
    ("faint", {"ink": "#aaa"}),
    ("title cut", {"title": "A first card whose title goes on for much longer than the card is wide"}),
    ("roomy field", {"form": "padding-bottom:70px"}),
    ("strong fill", {"band": "#7fb0ff"}),
    ("grey off the theme", {"band": "#e4e4e4", "sheet": "#ebebfa"}),
    ("touching", {"air": "1px"}),
    ("square in round", {"corner": "0"}),
    ("box in a button", {"key": '<kbd style="border:1px solid #333">e</kbd>'}),
    ("squeezed column", {"rows": "".join(f"<tr><td>Sent<td><div>{w} words that run on for longer than their column is wide</div><td>Desk</tr>" for w in ("Some", "More", "Other"))}),
    ("could be one row", {"foot": "row"}),
    ("alone on a line", {"star": "54px"}),
    ("wraps", {"state_w": "150px"}),
    ("shows through", {"bar": "rgba(255,255,255,.4)"}),
    ("value cut", {"field": "70px"}),
    ("sticks out", {"wide": "318px"}),
    ("another language", {"lang": "zh", "foreign": "\u8d26\u6237</p><p>Your account is not linked to this page yet"}),
    ("empty screen", {"push": "900px"}),
    ("cut glow", {"lid": "hidden"}),
    ("pattern behind words", {"dots": "background:radial-gradient(#99a 1px,transparent 1px) 0 0/16px 16px"}),
    ("two date orders", {"date": "Until 3 Nov"}),
]


# Faults that only the whole look finds: each page is broken in one way and has a sound twin beside it.
TWIN = """<!doctype html><meta charset=utf-8><title>t</title><style>body{{font:16px/1.5 Arial;margin:0;padding:20px;background:#fff;color:#222;overflow-x:{over}}}
.pane{{position:sticky;top:20px;float:right;width:120px}} .tip{{position:relative;margin-top:{lid}px;height:44px;width:200px;background:#345;color:#fff}} button{{width:160px;height:40px}}
.bar{{overflow:hidden;width:{bar}px}} @media(min-width:700px) and (max-width:1000px){{.mid{{width:{mid}px}}}}</style>
<div class=pane>Side pane</div><h1>Runs</h1><p>Last run {value}</p><p style="opacity:{pale}">A line people need</p><p style="mask-image:linear-gradient(90deg,#000 60%,transparent)">A long line that fades out sideways on purpose, as many do</p><p style="mask-image:linear-gradient(#000 {fade}%,transparent {gone}%)">Words with g, y and p below the line</p><a style="opacity:0">#</a>
<div class=bar><button aria-label=Close><svg width=20 height=20><rect width=20 height=20 /></svg></button></div><button>Delete draft</button><div class=tip>A tip about drafts</div><div class=mid>Wide</div><p id=late>12 waiting</p><div style="height:1000px"></div><p id=end>End</p><div style="height:600px"></div><script>
// A live page: it draws a number again just as the words are hidden, and hides a line once it has scrolled up.
new MutationObserver((_, watch) => {{ if (document.getElementById("see-hide")?.textContent.includes('"words"')) {{ watch.disconnect(); const n = document.createElement("p"); n.textContent = "12 waiting"; late.replaceWith(n); }} }}).observe(document.head, {{ childList: true }});
addEventListener("scroll", () => {{ end.style.clipPath = scrollY > 1000 ? "inset(100% 0 0 0)" : ""; }});</script>"""
SOUND = {"lid": 10, "bar": 200, "mid": 100, "value": "12 min", "pale": 1, "over": "visible", "fade": 100, "gone": 101}
WHOLE = [("covered", {"lid": -42}), ("control cut", {"bar": 80}), ("scrolls sideways", {"mid": 1400}), ("not for people", {"value": "NaN min"}), ("not for people", {"value": "20789926 days ago"}), ("not seen", {"pale": 0.1}), ("cut through", {"fade": 40, "gone": 58}), ("past the window", {"over": "hidden", "value": "ago<span style='position:absolute;left:1300px'>Comments</span>"})]


def whole_look():
    fails = []
    with tempfile.TemporaryDirectory() as d:
        page = Path(d) / "t.html"
        for kind, values in [(None, {}), *WHOLE]:
            page.write_text(TWIN.format(**{**SOUND, **values}))
            views = see_page.look(page.as_uri(), [390, 1280], ["light", "dark"], Path(d))
            got = {r["kind"] for r in see_page.grouped(views)}
            if got != ({kind} if kind else set()):
                fails.append(f"whole look: planted {kind}, got {got}")
        if any(not v.get("same_as") for v in views if v["width"] in (390, 1280)):
            fails.append("a page with one theme was counted as two")
    return fails


def cut_titles():
    """A title that is cut: pointing at it shows nothing, a browser tip, a tip of the page's own, or opens it out."""
    fails = []
    text = "A first card whose title goes on for much longer than the card is wide"
    for name, want, tag, more in [("nothing", True, "<h2>", ""), ("a browser tip", False, f'<h2 title="{text}">', ""), ("its own tip", False, "<h2>", f"<div role=tooltip>{text}</div>"), ("opens", False, '<h2 class=grow>', "")]:
        html = f"""<!doctype html><meta charset=utf-8><title>t</title><style>body{{font:14px Arial}} h2{{width:200px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}} .grow:hover{{white-space:normal}}
[role=tooltip]{{display:none;position:absolute;top:120px}} h2:hover ~ [role=tooltip]{{display:block}}</style>{tag}{text}</h2>{more}<p>Some ordinary words</p>"""
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "t.html").write_text(html)
            looks = see_page.look((Path(d) / "t.html").as_uri(), [1280], ["light"], Path(d))[0]["looks"]
        said = [f["detail"] for f in looks if f["kind"] == "title cut"]
        if len(said) != 1 or ("does not show the rest" in said[0]) != want:
            fails.append(f"a cut title with {name}: got {said}")
    return fails


def many_pages():
    """Two pages with the same buttons, one of them drawn and one spelled another way; and a canvas nobody can read."""
    head = "<!doctype html><meta charset=utf-8><title>t</title><style>body{margin:0;font:14px Arial} button{height:32px;border:1px solid #555;background:#fff}</style>"
    with tempfile.TemporaryDirectory() as d:
        for name, body in (("a", "<button>Save it</button><button>Add files</button><button>Close</button>"),
                           ("b", "<button style='height:44px'>Save it</button><button>Add Files</button><button>Close</button><canvas width=200 height=100 style='background:#ddd'></canvas>")):
            (Path(d) / f"{name}.html").write_text(head + body + "<p>Some ordinary words</p>")
        (Path(d) / "a.html").write_text(head + "<main style='height:100vh;overflow:auto'>" + "<button>Save it</button><button>Add files</button><button>Close</button><div style='height:2000px'></div><p>Some ordinary words</p></main>")
        out = subprocess.run([sys.executable, str(LIB / "see-page.py"), f"{d}/a.html", f"{d}/b.html", "--width", "1280", "--theme", "light", "--json"], capture_output=True, text=True)
        got = json.loads(out.stdout)
        rows = sorted((r["kind"], r["text"]) for r in got["across"])
        skipped = [p["not_checked"] for p in got["pages"]]
        from PIL import Image
        tall = Image.open(got["pages"][0]["views"][0]["screenshot"]).height
        for p in got["pages"]:
            shutil.rmtree(p["artifact"])
    want = [("drawn two ways", "Save it"), ("spelled two ways", "Add files")]
    return ([] if tall > 2000 else [f"a page that scrolls inside a panel was pictured {tall} px high"]) + ([] if rows == want else [f"across pages: got {rows}"]) + ([] if skipped == [[], ["1 drawing on a canvas"]] else [f"not checked: got {skipped}"])


def slow_page():
    server = ThreadingHTTPServer(("127.0.0.1", 0), SlowServer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as d:
        rows = see_page.grouped(see_page.look(f"http://127.0.0.1:{server.server_port}/", [390], ["light"], Path(d)))
        sent_on = see_page.report("", see_page.look(f"http://127.0.0.1:{server.server_port}/login", [390], ["light"], Path(d)), [], [])
    server.shutdown()
    got = [(r["kind"], r["where"], r["count"]) for r in rows]
    want = [("cut off", "p.row", {"390 light": 3})]
    fails = [] if "sent the browser on to" in sent_on and sent_on.count("/home") == 1 else [f"a page that sends you on is named: {sent_on}"]
    return fails if got == want else [*fails, f"slow page: wanted {want}, got {got}"]


def stuck_page():
    """A page that locks up is reported in time, not waited for."""
    with tempfile.TemporaryDirectory() as d:
        page = Path(d) / "stuck.html"
        page.write_text("<!doctype html><title>s</title><p>Words</p><script>setTimeout(() => { for (;;); }, 300)</script>")
        got = subprocess.run([sys.executable, str(LIB / "see-page.py"), page.as_uri(), "--width", "390", "--theme", "light", "--json"],
                             capture_output=True, text=True, timeout=40, env={**os.environ, "LM_SEE_PAGE_LIMIT_S": "6"})
    said = json.loads(got.stdout or "{}")
    return [] if (got.returncode, said.get("code")) == (10, "page_failed") else [f"stuck page: exit {got.returncode}, said {said}"]


def main():
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(5) as pool:        # each opens a Chrome of its own, so they can run at once
        fails = [f for part in [pool.submit(t) for t in (slow_page, whole_look, stuck_page, cut_titles, many_pages)] for f in part.result()]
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

        def look_kinds(values):
            page.set_content(LOOK_PAGE % {**LOOK_CLEAN, **values})
            page.evaluate("scrollTo(0, 0)")
            found = page.evaluate(LOOKS)["looks"]
            page.evaluate("scrollTo(0, 100)")
            found += [f for f in page.evaluate(LOOKS)["looks"] if f["kind"] == "shows through"]
            return [f"{f['kind']}: {f['text']} ({f['detail']})" for f in found]

        clean = look_kinds({})
        if clean:
            fails.append(f"nothing to look at on the clean page, but got {clean}")
        for kind, values in LOOK_PLANTED:
            got = look_kinds(values)
            if {g.split(":")[0] for g in got} != {kind}:
                fails.append(f"planted '{kind}' to look at, got {got}")
        browser.close()
    for f in fails:
        print("FAIL", f)
    print(f"page-check contract: {len(PLANTED) + len(LOOK_PLANTED) + len(WHOLE) + 9 - len(fails)} ok, {len(fails)} failed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
