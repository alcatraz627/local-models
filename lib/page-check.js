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

  const wide = document.documentElement.scrollWidth - document.documentElement.clientWidth;
  if (wide > SLACK && !/hidden|clip/.test(getComputedStyle(document.documentElement).overflowX + getComputedStyle(document.body).overflowX)) {
    add("scrolls sideways", document.title || "page", document.documentElement, { left: 0, top: 0, width: document.documentElement.scrollWidth, height: 0 }, `${wide} px wider than the window`);
  }
  return { viewport: [innerWidth, innerHeight], texts: texts.length, faults };
}
