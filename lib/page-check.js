// Finds layout faults on the open page by measuring it, so nobody has to spot them in a screenshot.
// Evaluate it in any browser driver; it changes nothing and returns {viewport, texts, faults}.
// Each fault is {kind, text, where, box: [x, y, w, h], detail}: `where` is the element at fault, as
// tag.class, and the box is in page pixels.
//
// It reports only what geometry can settle: cut-off text, text over text, text outside its box, one
// item out of line with its equals, a control off the page, a page that scrolls sideways.
() => {
  const SLACK = 2;            // rounding, borders and font hinting stay under this
  const faults = [], seen = new Set();
  const round = (r) => [Math.round(r.left + scrollX), Math.round(r.top + scrollY), Math.round(r.width), Math.round(r.height)];
  const words = (s) => s.replace(/\s+/g, " ").trim().slice(0, 60);
  const nameOf = (el) => el.tagName.toLowerCase() + (el.id ? "#" + el.id : [...el.classList].slice(0, 2).map((c) => "." + c).join(""));
  const add = (kind, text, el, rect, detail) => {
    const box = round(rect), key = kind + "|" + text + "|" + box;
    if (!seen.has(key)) { seen.add(key); faults.push({ kind, text: words(text), where: nameOf(el), box, detail }); }
  };

  const shown = (el) => el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true });
  const chain = (el) => { const out = []; for (let e = el; e; e = e.parentElement) out.push(e); return out; };
  const clips = (cs, axis) => ["hidden", "clip"].includes(axis === "x" ? cs.overflowX : cs.overflowY);
  const scrolls = (cs) => /auto|scroll/.test(cs.overflowX + cs.overflowY);
  // A 1 px box or a clip-path is how pages hide text that only screen readers should get.
  const forReaders = (el) => chain(el).some((e) => {
    const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
    return (r.width <= 1 || r.height <= 1) && clips(cs, "x") || (cs.clipPath !== "none" && r.width <= 1);
  });

  // Every visible run of text, with the lines it is drawn on.
  const texts = [];
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const node = walk.currentNode, el = node.parentElement;
    if (!node.data.trim() || !el || /^(SCRIPT|STYLE|NOSCRIPT|TEXTAREA|OPTION|TITLE)$/.test(el.tagName)) continue;
    if (!shown(el) || forReaders(el)) continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    const lines = [...range.getClientRects()].filter((r) => r.width > 1 && r.height > 1);
    if (lines.length) texts.push({ node, el, lines, text: node.data });
  }

  // The part of a line a person can see, once every box that hides or scrolls its overflow has cut it.
  const visible = (el, r) => {
    let { left, top, right, bottom } = r;
    for (const e of chain(el)) {
      const cs = getComputedStyle(e), b = e.getBoundingClientRect();
      if (cs.overflowX !== "visible") { left = Math.max(left, b.left); right = Math.min(right, b.right); }
      if (cs.overflowY !== "visible") { top = Math.max(top, b.top); bottom = Math.min(bottom, b.bottom); }
    }
    return { left, top, right, bottom, width: right - left, height: bottom - top };
  };

  // Cut off: the nearest box that hides its overflow is smaller than the text. Dots or a fade are a choice.
  for (const t of texts) {
    for (const box of chain(t.el)) {
      const cs = getComputedStyle(box);
      if (scrolls(cs)) break;
      if (!clips(cs, "x") && !clips(cs, "y")) continue;
      const b = box.getBoundingClientRect();
      const fades = [cs.maskImage, cs.webkitMaskImage].some((m) => m && m !== "none");
      // Dots show only in the box that lays out the text itself; asked for on a flex or grid box, nothing appears.
      const holder = chain(t.el).find((e) => !/^(inline|contents)$/.test(getComputedStyle(e).display));
      const dots = cs.textOverflow === "ellipsis" && holder === box && !/flex|grid/.test(cs.display);
      const chosen = fades || dots || (cs.webkitLineClamp && cs.webkitLineClamp !== "none");
      const line = t.lines.find((r) => r.left < b.right && r.right > b.left && r.top < b.bottom && r.bottom > b.top &&
        (clips(cs, "x") && (r.right > b.right + SLACK || r.left < b.left - SLACK) ||
         clips(cs, "y") && (r.bottom - b.bottom > r.height / 3 || b.top - r.top > r.height / 3)));
      if (line && !chosen) {
        const over = Math.round(Math.max(line.right - b.right, b.left - line.left, line.bottom - b.bottom, b.top - line.top));
        add("cut off", t.text, box, b, `${over} px of it is hidden`);
      }
      break;
    }
  }

  // Drawn over each other: two runs of text share ground, and nothing solid covers either of them there.
  const solid = (e) => {
    const cs = getComputedStyle(e), alpha = /^rgba\(.*, ([\d.]+)\)$/.exec(cs.backgroundColor);
    return cs.backgroundImage !== "none" || (alpha ? +alpha[1] > 0.5 : cs.backgroundColor !== "transparent") || /^(IMG|VIDEO|CANVAS)$/.test(e.tagName);
  };
  const bare = (t, x, y) => {
    const stack = document.elementsFromPoint(x, y), at = stack.indexOf(t.el);
    return at >= 0 && !stack.slice(0, at).some((e) => solid(e));
  };
  const lines = texts.flatMap((t) => t.lines.map((r) => ({ t, r: visible(t.el, r) })))
    .filter((l) => l.r.width > SLACK && l.r.height > SLACK).sort((a, b) => a.r.top - b.r.top);
  for (let i = 0; i < lines.length; i++) {
    for (let j = i + 1; j < lines.length && lines[j].r.top < lines[i].r.bottom - SLACK; j++) {
      const a = lines[i], b = lines[j];
      if (a.t === b.t) continue;
      const w = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left);
      const h = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top);
      // Line boxes are taller than letters, so a third of a line may touch with nothing wrong.
      if (w <= SLACK + 1 || h <= Math.min(a.r.height, b.r.height) * 0.4) continue;
      const x = Math.max(a.r.left, b.r.left) + w / 2, y = Math.max(a.r.top, b.r.top) + h / 2;
      const inView = x >= 0 && y >= 0 && x < innerWidth && y < innerHeight;
      if (inView && !(bare(a.t, x, y) && bare(b.t, x, y))) continue;
      // A sheet parked below the window is not over the words that happen to be down there.
      const pinned = (t) => chain(t.el).some((e) => /fixed|sticky/.test(getComputedStyle(e).position));
      if (!inView && pinned(a.t) !== pinned(b.t)) continue;
      add("text over text", a.t.text, a.t.el, a.r, `shares ${Math.round(w)} by ${Math.round(h)} px with "${words(b.t.text)}"`);
    }
  }

  // Outside its box: text runs past the side of the button, chip or cell that is drawn around it.
  const drawn = (cs) => (parseFloat(cs.borderLeftWidth) > 0 && cs.borderLeftStyle !== "none") ||
    !/^rgba\(\d+, \d+, \d+, 0\)$|^transparent$/.test(cs.backgroundColor);
  for (const t of texts) {
    const box = chain(t.el).find((e) => e !== document.body && e !== document.documentElement && drawn(getComputedStyle(e)));
    if (!box || getComputedStyle(box).display === "inline") continue;
    if (chain(t.el).slice(0, chain(t.el).indexOf(box) + 1).some((e) => /absolute|fixed/.test(getComputedStyle(e).position) && e !== box || scrolls(getComputedStyle(e)) || clips(getComputedStyle(e), "x"))) continue;
    const b = box.getBoundingClientRect();
    const line = t.lines.find((r) => r.right > b.right + SLACK || r.left < b.left - SLACK);
    if (line) add("outside its box", t.text, box, line, `runs ${Math.round(Math.max(line.right - b.right, b.left - line.left))} px past the edge`);
  }

  // Out of line: three or more stacked equals, and exactly one starts somewhere else.
  for (const parent of document.body.querySelectorAll("*")) {
    const kids = [...parent.children].filter((e) => shown(e) && !/absolute|fixed/.test(getComputedStyle(e).position));
    if (kids.length < 3 || kids.length > 60) continue;
    const rows = kids.map((e) => ({ e, r: e.getBoundingClientRect() })).filter((k) => k.r.width > 4 && k.r.height > 4);
    const stacked = rows.length >= 3 && rows.every((k, i) => !i || k.r.top >= rows[i - 1].r.bottom - SLACK);
    const equal = rows.length >= 3 && rows.every((k) => k.e.tagName === rows[0].e.tagName && Math.abs(k.r.width - rows[0].r.width) <= SLACK);
    if (!stacked || !equal) continue;
    const mid = rows.map((k) => k.r.left).sort((a, b) => a - b)[rows.length >> 1];
    const odd = rows.filter((k) => Math.abs(k.r.left - mid) > SLACK);
    if (odd.length === 1) add("out of line", odd[0].e.textContent, odd[0].e, odd[0].r, `${Math.round(Math.abs(odd[0].r.left - mid))} px ${odd[0].r.left > mid ? "right" : "left"} of the others`);
  }

  // Off the page: a control nobody can scroll to.
  for (const el of document.querySelectorAll("a[href], button, input:not([type=hidden]), select, textarea, [role=button]")) {
    if (!shown(el) || forReaders(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.width > 1 && r.height > 1 && (r.right + scrollX <= 0 || r.bottom + scrollY <= 0)) add("off the page", el.textContent || el.getAttribute("aria-label") || el.name || el.tagName, el, r, "cannot be scrolled to");
  }

  // A control cut by the box around it, icons included, where nothing scrolls to the rest.
  for (const el of document.querySelectorAll("button, a[href], [role=button], [role=switch], select")) {
    if (!shown(el) || forReaders(el)) continue;
    const r = el.getBoundingClientRect(), box = chain(el).slice(1).find((e) => { const cs = getComputedStyle(e); return clips(cs, "x") || clips(cs, "y") || scrolls(cs); });
    if (!box || r.width < 5 || r.height < 5 || scrolls(getComputedStyle(box))) continue;
    const v = visible(el.parentElement, r), kept = Math.max(0, v.width) * Math.max(0, v.height) / (r.width * r.height);
    if (kept > 0.02 && kept < 0.85) add("control cut", el.textContent.trim() || el.getAttribute("aria-label") || el.title, el, r, `${Math.round(kept * 100)}% of it shows`);
  }
  // A control under something else. A dialog or a menu may lie over the page, so what floats does not count.
  for (const el of document.querySelectorAll("button, a[href], [role=button], [role=switch], select, input:not([type=hidden])")) {
    if (!shown(el) || forReaders(el) || el.closest("[inert]")) continue;
    const r = visible(el, el.getBoundingClientRect()), y = (r.top + r.bottom) / 2;
    if (r.width < 8 || r.height < 8 || r.left < 0 || y < 0 || y >= innerHeight || r.right > innerWidth) continue;
    const over = [0.2, 0.5, 0.8].map((f) => document.elementFromPoint(r.left + r.width * f, y));
    const lid = over[1];
    if (over.every((e) => e && !el.contains(e) && !e.contains(el) && !e.closest("label")?.contains(el)) && !chain(lid).some((e) => /fixed|sticky/.test(getComputedStyle(e).position) || e.matches("dialog, [role=dialog], [role=menu], [role=listbox], [popover]")) && chain(lid).some((e) => !e.contains(el) && solid(e))) {
      add("covered", el.textContent.trim() || el.getAttribute("aria-label") || el.name, el, el.getBoundingClientRect(), `under ${nameOf(lid)}`);
    }
  }
  // Not for people: a value the program failed to fill in, or markup shown as it was typed.
  const raw = /\bNaN\b|\[object \w+\]|(^|[\s:(])undefined([\s,.)]|$)|\{\{\s*[\w.]+\s*\}\}|\bInvalid Date\b|\b\d{5,} (hours?|days?|weeks?|months?|years?) ago\b|(^|\s)-\d+ ?(s|sec|min|h|d|seconds?|minutes?|hours?|days?) ago\b|\*\*[^*\n]{2,60}\*\*|\[[^\]\n]{2,60}\]\(https?:/;
  for (const t of texts) {
    const hit = raw.exec(t.text);
    if (hit && !t.el.closest("code, pre, kbd, samp, [contenteditable], .monaco-editor")) add("not for people", t.text, t.el, t.lines[0], `shows "${words(hit[0])}"`);
  }
  // A picture that never arrived.
  for (const el of document.images) {
    const r = el.getBoundingClientRect();
    if (el.complete && !el.naturalWidth && el.getAttribute("src") && shown(el) && r.width > 4 && r.height > 4) add("picture missing", el.alt || el.getAttribute("src"), el, r, "it did not load");
  }

  // A painted box with a size set that the browser ignores, because it is laid out as a word: its place on the page stays empty.
  for (const el of document.body.querySelectorAll("span, i, b, em, a, label")) {
    if (el.childElementCount || el.textContent.trim() || !shown(el)) continue;
    const cs = getComputedStyle(el), r = el.getBoundingClientRect();
    const painted = cs.backgroundImage !== "none" || !/^(rgba\(0, 0, 0, 0\)|transparent)$/.test(cs.backgroundColor);
    if (cs.display === "inline" && painted && !r.width && (cs.height !== "auto" || cs.width !== "auto")) {
      const near = el.parentElement.closest("label, li, p, section, div");
      add("no size", (near && near.innerText) || nameOf(el), el, { left: r.left, top: r.top, width: 40, height: 16 }, `drawn at 0 by 0, though its style asks for ${cs.width} by ${cs.height}`);
    }
  }

  const wide = document.documentElement.scrollWidth - document.documentElement.clientWidth;
  if (wide > SLACK && !/hidden|clip/.test(getComputedStyle(document.documentElement).overflowX + getComputedStyle(document.body).overflowX)) {
    add("scrolls sideways", document.title || "page", document.documentElement, { left: 0, top: 0, width: document.documentElement.scrollWidth, height: 0 }, `${wide} px wider than the window`);
  }
  // Past the window: the page hides its sideways overflow, or was laid out wider than asked, and words are lost with it.
  const room = Math.min(innerWidth, screen.width || innerWidth);
  const lost = texts.filter((t) => !chain(t.el).some((e) => e !== document.body && e !== document.documentElement && (scrolls(getComputedStyle(e)) || /hidden|clip/.test(getComputedStyle(e).overflowX)) && e.getBoundingClientRect().right <= room + SLACK) && t.lines.some((r) => r.right > room + 8 && r.bottom > 0) && !chain(t.el).some((e) => getComputedStyle(e).position === "fixed"));
  if (lost.length && !faults.some((f) => f.kind === "scrolls sideways")) {
    const far = Math.max(...lost.flatMap((t) => t.lines.map((r) => r.right)));
    add("past the window", lost[0].text, lost[0].el, lost[0].lines[0], `${lost.length} piece${lost.length === 1 ? "" : "s"} of text out of sight on the right, up to ${Math.round(far - room)} px`);
  }
  return { viewport: [innerWidth, innerHeight], texts: texts.length, faults };
}
