// Points at the places on the open page where a careful eye should stop: things that nearly line up,
// a hole inside a card, a button wearing a box, one control drawn two ways. page-check.js reports what
// is broken; this reports what may only look wrong, so every row is a question for a person to settle.
// It changes nothing and returns {looks, controls}: `looks` has the same row shape as page-check's
// faults, and `controls` lists every button and field with how it is drawn at rest.
() => {
  const looks = [], seen = new Set();
  const words = (s) => (s || "").replace(/\s+/g, " ").trim().slice(0, 60);
  const nameOf = (el) => el.tagName.toLowerCase() + [...el.classList].slice(0, 2).map((c) => "." + c).join("");
  const box = (r) => [Math.round(r.left + scrollX), Math.round(r.top + scrollY), Math.round(r.right - r.left), Math.round(r.bottom - r.top)];
  const add = (kind, text, el, r, detail) => {
    const key = kind + "|" + box(r);
    if (!seen.has(key)) { seen.add(key); looks.push({ kind, text: words(text), where: nameOf(el), box: box(r), detail }); }
  };
  const shown = (el) => el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true });
  const parents = (el) => { const out = []; for (let e = el.parentElement; e; e = e.parentElement) out.push(e); return out; };
  // The size that four in five of them fit in, so one long value does not speak for a column.
  const usually = (a) => [...a].sort((x, y) => x - y)[Math.floor((a.length - 1) * 0.8)] || 0;
  const median = (a) => [...a].sort((x, y) => x - y)[a.length >> 1];
  // The value most of them share, within 1 px, and how many share it.
  const common = (a) => a.map((v) => [v, a.filter((w) => Math.abs(w - v) <= 1).length]).sort((x, y) => y[1] - x[1])[0] || [0, 0];

  // Colours are read by drawing them, because a page may write them as oklch or color-mix.
  const pen = Object.assign(document.createElement("canvas"), { width: 1, height: 1 }).getContext("2d", { willReadFrequently: true });
  const known = new Map();
  const rgba = (c) => {
    if (!known.has(c)) { pen.clearRect(0, 0, 1, 1); pen.fillStyle = c; pen.fillRect(0, 0, 1, 1); const [r, g, b, a] = pen.getImageData(0, 0, 1, 1).data; known.set(c, [r, g, b, a / 255]); }
    return known.get(c);
  };
  const over = (top, under) => top.slice(0, 3).map((v, i) => v * top[3] + under[i] * (1 - top[3]));
  // The colour behind an element, or null when a picture or a gradient decides it.
  const ground = (el) => {
    const layers = [];
    for (let e = el; e; e = e.parentElement) {
      const cs = getComputedStyle(e);
      const c = rgba(cs.backgroundColor);
      if ((cs.backgroundImage !== "none" || cs.backdropFilter && cs.backdropFilter !== "none") && c[3] < 0.99) return null;   // a glow over a solid colour changes little
      if (c[3] > 0) layers.push(c);
      if (c[3] >= 0.99) return layers.reverse().reduce((under, c) => over(c, under), [0, 0, 0]);
    }
    return null;
  };
  const light = (c) => { const [r, g, b] = c.map((v) => (v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const contrast = (a, b) => { const [x, y] = [light(a), light(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };

  // How colourful a colour is, 0 for a grey, and its hue as a direction, on the OKLab scale.
  const lab = (c) => {
    const [r, g, b] = c.map((v) => (v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
    const [l, m, s] = [0.4122 * r + 0.5363 * g + 0.0514 * b, 0.2119 * r + 0.6807 * g + 0.1074 * b, 0.0883 * r + 0.2817 * g + 0.63 * b].map(Math.cbrt);
    return [0.2105 * l + 0.7936 * m - 0.0041 * s, 1.978 * l - 2.4286 * m + 0.4506 * s, 0.0259 * l + 0.7828 * m - 0.8087 * s];
  };
  const tint = (c) => Math.hypot(lab(c)[1], lab(c)[2]);

  // A line can be a border, or a hard shadow drawn all the way round.
  const ring = (cs) => /(^|, )(rgba?\([^)]*\)|oklch\([^)]*\)|color\([^)]*\)) 0px 0px 0px [1-9][\d.]*px/.test(cs.boxShadow);
  const edged = (cs) => ring(cs) || parseFloat(cs.borderTopWidth) > 0 && cs.borderTopStyle !== "none" && rgba(cs.borderTopColor)[3] > 0.05;
  const filled = (cs) => rgba(cs.backgroundColor)[3] > 0.05 || cs.backgroundImage !== "none";
  const drawn = (cs) => edged(cs) || filled(cs) || cs.boxShadow !== "none";

  // A box a person can see: it has an edge, a picture, or a colour that differs from what is behind it.
  const seenBox = (el) => {
    const cs = getComputedStyle(el), c = rgba(cs.backgroundColor);
    if (edged(cs) || cs.backgroundImage !== "none" || el.tagName === "TABLE" && el.querySelector("td, th") && edged(getComputedStyle(el.querySelector("td, th")))) return true;
    const under = c[3] > 0.02 && el.parentElement && ground(el.parentElement);
    return under ? Math.hypot(...lab(over(c, under)).map((v, i) => v - lab(under)[i])) > 0.015 : c[3] > 0.15;
  };
  // An icon tile or a chip starts where its box starts, not where the letters inside it do.
  const tile = (el, r) => {
    for (let e = el; e && e !== document.body; e = e.parentElement) {
      const b = e.getBoundingClientRect();
      if (b.height > 34 || b.width > 160) return r;
      if (seenBox(e)) return b;
    }
    return r;
  };

  // Every visible word, icon and dot, as the box it is drawn in.
  const ink = [];
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const node = walk.currentNode, el = node.parentElement;
    if (!node.data.trim() || !el || /^(SCRIPT|STYLE|NOSCRIPT|TEXTAREA|OPTION|TITLE)$/.test(el.tagName) || !shown(el)) continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    for (const r of range.getClientRects()) if (r.width > 1 && r.height > 1) ink.push({ el, r: tile(el, r), text: node.data });
  }
  for (const el of document.querySelectorAll("svg, img")) {
    const r = el.getBoundingClientRect();
    if (shown(el) && r.width > 4 && r.height > 4) ink.push({ el, r: tile(el, r), text: "" });
  }
  for (const el of document.querySelectorAll("i, b, span, div")) {
    const r = el.getBoundingClientRect();
    if (!el.firstChild && r.width >= 4 && r.width <= 40 && r.height >= 4 && r.height <= 40 && shown(el) && seenBox(el)) ink.push({ el, r, text: "" });
  }
  // The words and icons inside an element, in rows from the top.
  const rowsOf = (el) => {
    const rows = [];
    for (const k of ink.filter((k) => el.contains(k.el)).sort((a, b) => a.r.top - b.r.top)) {
      const mid = (k.r.top + k.r.bottom) / 2, row = rows.find((w) => mid > w.top && mid < w.bottom);
      if (row) { row.items.push(k); row.left = Math.min(row.left, k.r.left); row.right = Math.max(row.right, k.r.right); row.top = Math.min(row.top, k.r.top); row.bottom = Math.max(row.bottom, k.r.bottom); }
      else rows.push({ items: [k], left: k.r.left, right: k.r.right, top: k.r.top, bottom: k.r.bottom });
    }
    return rows.sort((a, b) => a.top - b.top);
  };
  const say = (row) => row.items.map((k) => k.text).join(" ");

  // Cards: drawn boxes that hold a few rows and are not the whole page.
  const cards = [...document.body.querySelectorAll("*")].filter((el) => {
    const r = el.getBoundingClientRect();
    return shown(el) && r.width > 120 && r.height > 50 && r.height < innerHeight * 0.7 && r.width < innerWidth * 0.8 && !/^(BUTTON|TABLE|TR|TD|TH|SVG)$/i.test(el.tagName) && drawn(getComputedStyle(el));
  });
  for (const card of cards) {
    const rows = rowsOf(card), b = card.getBoundingClientRect();
    if (rows.length < 3 || rows.length > 14) continue;
    // Nearly in line: most rows start at one edge and this one starts a few pixels away.
    const [edge, sharing] = common(rows.map((w) => w.left));
    if (sharing >= 2) for (const w of rows) {
      // Words inside a box of their own, such as a quote, are set in on purpose; a box nobody can see is not one.
      const first = w.items.reduce((a, k) => (k.r.left < a.r.left ? k : a)).el;
      const between = [];
      for (let e = first; e && e !== card; e = e.parentElement) between.push(e);
      if (between.some((e) => e.getBoundingClientRect().height > 20 && e.getBoundingClientRect().width > 160 && seenBox(e))) continue;
      const off = w.left - edge;
      if (Math.abs(off) > 2 && Math.abs(off) <= 14) add("nearly in line", say(w), card, w, `starts ${Math.round(Math.abs(off))} px ${off > 0 ? "right" : "left"} of the ${sharing} rows with it`);
    }
    // A hole: one gap inside the card is far wider than the rest, or the foot is far deeper than the head.
    const gaps = rows.slice(1).map((w, i) => w.top - rows[i].bottom), usual = Math.max(median(gaps), 4);
    gaps.forEach((g, i) => { if (g > 18 && g > usual * 2.5) add("hole", say(rows[i + 1]), card, { left: b.left, right: b.right, top: rows[i].bottom, bottom: rows[i + 1].top }, `${Math.round(g)} px empty above it, against ${Math.round(usual)} elsewhere in the card`); });
    const head = rows[0].top - b.top, foot = b.bottom - rows.at(-1).bottom;
    if (Math.abs(foot - head) > 14 && Math.min(head, foot) >= 0) add("hole", say(foot > head ? rows.at(-1) : rows[0]), card, b, `${Math.round(head)} px above the first row, ${Math.round(foot)} below the last`);
    // Said twice inside one card.
    const said = new Map();
    for (const k of ink) if (k.text && card.contains(k.el)) { const t = words(k.text).toLowerCase(); if (t.length > 3 && /[a-z]/.test(t)) said.set(t, [...(said.get(t) || []), k]); }
    for (const [, ks] of said) if (ks.length > 1 && new Set(ks.map((k) => k.el)).size > 1 && !ks[1].el.closest("table, pre, code")) add("said twice", ks[1].text, card, ks[1].r, "the same words are already in this card");
  }

  // Boxes: what each one spends. A box, a strong colour and an empty stretch all have to be earned.
  const boxes = [...document.body.querySelectorAll("*")].filter((el) => { const r = el.getBoundingClientRect(); return shown(el) && r.width > 60 && r.height > 16 && seenBox(el); });
  for (const el of boxes) {
    const r = el.getBoundingClientRect(), cs = getComputedStyle(el), whole = r.width > innerWidth * 0.8;
    const round = parseFloat(cs.borderTopLeftRadius) || 0;
    // Square inside round: a table or a panel with sharp corners sits in a box with soft ones.
    const outer = parents(el).find((p) => boxes.includes(p));
    if (outer && round < 2 && r.height > 40 && !/^(TR|TD|TH|THEAD|TBODY)$/.test(el.tagName) && (el.tagName === "TABLE" || parseFloat(cs.borderLeftWidth) > 0 || ring(cs))) {
      const o = outer.getBoundingClientRect(), soft = parseFloat(getComputedStyle(outer).borderTopLeftRadius) || 0;
      const apart = r.left - o.left > 3 && o.right - r.right > 3;
      if (soft >= 6 && apart) add("square in round", el.innerText, el, r, `sharp corners inside a box with ${Math.round(soft)} px corners`);
    }
    // Strong colour over a large area.
    const c = rgba(cs.backgroundColor), under = c[3] > 0.02 && el.parentElement && ground(el.parentElement);
    if (under && !whole && r.width * r.height > innerWidth * innerHeight * 0.03) {
      const mine = tint(over(c, under)), theirs = tint(under);
      const share = r.width * r.height / (innerWidth * innerHeight);
      if ((mine > 0.035 || mine > 0.018 && share > 0.08) && mine > theirs * 2) add("strong fill", el.innerText, el, r, `a coloured block ${Math.round(100 * r.width * r.height / (innerWidth * innerHeight))}% of the window, ${(mine / Math.max(theirs, 0.005)).toFixed(1)} times as colourful as what is behind it`);
    }
    // A plain grey among tinted surfaces.
    if (under && !whole && r.width > 300 && r.height > 20 && tint(under) > 0.012 && tint(over(c, under)) < tint(under) * 0.4) add("grey off the theme", el.innerText, el, r, "a plain grey on a tinted page");
  }
  // Squeezed column: one column cuts its words while another stands half empty.
  for (const t of document.querySelectorAll("table")) {
    const body = [...t.rows].filter((w) => w.cells.length > 1 && shown(w)).slice(0, 40), n = Math.max(0, ...body.map((w) => w.cells.length));
    if (body.length < 3 || n < 3) continue;
    const cols = [...Array(n).keys()].map((i) => {
      const cells = body.map((w) => w.cells[i]).filter((c) => c && c.colSpan === 1), width = median(cells.map((c) => c.getBoundingClientRect().width));
      const need = usually(cells.map((c) => { const own = ink.filter((k) => c.contains(k.el)); return own.length ? Math.max(...own.map((k) => k.r.right)) - Math.min(...own.map((k) => k.r.left)) : 0; }));
      const cut = cells.filter((c) => [c, ...c.querySelectorAll("*")].some((e) => e.clientHeight && e.scrollHeight > e.clientHeight + 4 && getComputedStyle(e).overflowY !== "visible" || e.clientWidth && e.scrollWidth > e.clientWidth + 2 && getComputedStyle(e).overflowX !== "visible")).length;
      return { name: words(body[0].cells[i]?.innerText), width, spare: width - need, cut: cut / Math.max(cells.length, 1) };
    });
    const tight = cols.filter((c) => c.cut > 0.4), loose = cols.filter((c) => c.cut < 0.1 && c.spare > 40);
    if (tight.length && loose.length) add("squeezed column", tight.map((c) => c.name).join(", "), t, t.getBoundingClientRect(), `cut in most rows at ${tight.map((c) => Math.round(c.width)).join(" and ")} px, while ${loose.map((c) => `${c.name} has ${Math.round(c.spare)} px spare`).join(", ")}`);
  }

  // Room: a box for one line of typing, or a gap above it, that costs far more than the line.
  for (const f of document.querySelectorAll("textarea, [contenteditable=true], [role=textbox], input:not([type=hidden]):not([type=checkbox]):not([type=radio])")) {
    if (!shown(f)) continue;
    const box_ = parents(f).find((p) => boxes.includes(p));
    if (!box_ || box_.matches("header, nav, [role=banner], [role=navigation]") || f.value || f.isContentEditable && f.textContent.trim()) continue;
    const b = box_.getBoundingClientRect(), line = parseFloat(getComputedStyle(f).lineHeight) || 20;
    if (b.height > 70 && b.height > line * 3.6) add("roomy field", f.placeholder || f.dataset.placeholder, box_, b, `${Math.round(b.height)} px high while empty, ${(b.height / line).toFixed(1)} lines for one line of typing`);
  }
  // Value cut: a field or a menu too narrow for what it holds. The value is no text of the page, so nothing else sees it.
  for (const f of document.querySelectorAll("input, select")) {
    if (!shown(f) || f === document.activeElement || !/^(text|email|tel|url|number|select-one|)$/.test(f.type)) continue;
    const cs = getComputedStyle(f), b = f.getBoundingClientRect(), value = f.tagName === "SELECT" ? f.selectedOptions[0]?.text || "" : f.value;
    if (value.trim().length < 3 || b.width < 30) continue;
    pen.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
    const need = pen.measureText(value).width, room = f.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight) - (f.tagName === "SELECT" && cs.appearance !== "none" ? 18 : 0);
    if (need > room + 4) add("value cut", value, f, b, `shows about ${Math.round(100 * room / need)}% of it`);
  }
  // Cut glow: a ring drawn round a thing, sliced flat by the edge of the box that holds it.
  for (const e of document.querySelectorAll("body *")) {
    const cs = getComputedStyle(e);
    if (cs.boxShadow === "none" || !shown(e)) continue;
    const reach = Math.max(0, ...cs.boxShadow.split(/,(?![^(]*\))/).filter((part) => !/inset/.test(part)).map((part) => {
      const [, , blur, spread] = part.replace(/\w+\([^)]*\)/, "").match(/-?[\d.]+px/g)?.map(parseFloat) || [];
      return spread >= 2 && rgba(part.match(/\w+\([^)]*\)/)?.[0] || "#000")[3] > 0.15 ? spread + blur * 0.3 : 0;
    }));
    const lid = reach && parents(e).find((q) => getComputedStyle(q).overflowX !== "visible" || getComputedStyle(q).overflowY !== "visible");
    if (!lid || lid === document.body || lid === document.documentElement) continue;
    const b = e.getBoundingClientRect(), l = lid.getBoundingClientRect(), w = getComputedStyle(lid);
    const gaps = { top: b.top - l.top - parseFloat(w.borderTopWidth), bottom: l.bottom - parseFloat(w.borderBottomWidth) - b.bottom, left: b.left - l.left - parseFloat(w.borderLeftWidth), right: l.right - parseFloat(w.borderRightWidth) - b.right };
    const cut = Object.keys(gaps).filter((side) => gaps[side] > -0.5 && gaps[side] < reach - 1.5);
    if (cut.length) add("cut glow", e.innerText, e, b, `the ring round it reaches ${Math.round(reach)} px and is cut flat at the ${cut.join(" and ")}`);
  }
  // Pattern behind words: a small repeating pattern with no plain ground between it and the letters.
  const tiled = (cs) => /gradient|url/.test(cs.backgroundImage) && /repeat(?!-)/.test(cs.backgroundRepeat.replace(/no-repeat/g, "")) && (cs.backgroundSize.match(/[\d.]+px/g) || []).length && cs.backgroundSize.match(/[\d.]+px/g).every((v) => parseFloat(v) <= 64);
  const over_ = new Map();
  for (const k of ink) if (k.text && k.text.trim().length > 2) for (let e = k.el; e; e = e.parentElement) {
    const cs = getComputedStyle(e), front = getComputedStyle(e, "::before");
    if (tiled(cs) || front.content !== "none" && tiled(front)) { over_.set(e, [...(over_.get(e) || []), k]); break; }
    if (rgba(cs.backgroundColor)[3] > 0.9) break;
  }
  for (const [e, on] of over_) add("pattern behind words", on[0].text, e, on[0].r, `a repeating pattern runs through ${on.length} piece${on.length === 1 ? "" : "s"} of text`);
  // Two date orders on one page: "Dec 1" in one place and "3 Nov" in another.
  const month = "(?:Jan|Feb|Mar|Apr|May|June?|July?|Aug|Sept?|Oct|Nov|Dec)[a-z]*";
  const [first, second] = [`\\b${month} \\d{1,2}\\b(?! ${month})`, `\\b\\d{1,2} ${month}\\b(?! \\d{1,2}\\b)`].map((form) => ink.find((k) => k.text && new RegExp(form).test(k.text)));
  if (first && second && first !== second) add("two date orders", second.text, second.el, second.r, `written the other way round in "${words(first.text)}"`);
  // Another language: a whole sentence in Latin letters on a page that says it is written in another script.
  const script = { zh: /\p{Script=Han}/u, ja: /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]/u, ko: /\p{Script=Hangul}/u, hi: /\p{Script=Devanagari}/u, ar: /\p{Script=Arabic}/u, ru: /\p{Script=Cyrillic}/u, he: /\p{Script=Hebrew}/u, th: /\p{Script=Thai}/u }[(document.documentElement.lang || "").slice(0, 2)];
  if (script && script.test(document.body.innerText)) for (const k of ink) {
    if (k.text && !script.test(k.text) && (k.text.match(/[A-Za-z]{2,}/g) || []).length >= 5 && !k.el.closest("code, pre, [lang]:not(html), [translate=no]")) add("another language", k.text, k.el, k.r, `the page says it is in "${document.documentElement.lang}"`);
  }
  // Empty screen: most of the first window holds nothing, while what belongs there starts further down.
  if (innerWidth >= 900 && scrollY < 5) {
    const W = 24, H = 16, cw = innerWidth / W, ch = innerHeight / H, full = Array.from({ length: H }, () => Array(W).fill(false));
    const parts = [...ink.map((k) => k.r), ...[...document.querySelectorAll("canvas, video, img, iframe, input, textarea")].filter(shown).map((e) => e.getBoundingClientRect())];
    for (const r of parts) for (let y = Math.max(0, Math.floor(r.top / ch)); y < Math.min(H, r.bottom / ch); y++) for (let x = Math.max(0, Math.floor(r.left / cw)); x < Math.min(W, r.right / cw); x++) full[y][x] = true;
    let best = [0];
    const high = Array(W).fill(0);
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      high[x] = full[y][x] ? 0 : high[x] + 1;
      if (x === W - 1) for (let i = 0; i < W; i++) for (let j = i, h = high[i]; j < W && (h = Math.min(h, high[j])); j++) if (h * (j - i + 1) > best[0]) best = [h * (j - i + 1), i, y - h + 1, j + 1, y + 1];
    }
    const [area, x0, y0, x1, y1] = best, rect = { left: x0 * cw, top: y0 * ch, right: x1 * cw, bottom: y1 * ch };
    const below = parts.filter((r) => r.top >= innerHeight && (r.left + r.right) / 2 > rect.left && (r.left + r.right) / 2 < rect.right).length;
    if (area >= W * H * 0.4 && below > 5) add("empty screen", document.title, document.body, rect, `${Math.round(100 * area / (W * H))}% of the first window is one empty block, and ${below} things start below it`);
  }
  // Sticks out: one card of a column that ends a little further right than all the others.
  for (const parent of document.body.querySelectorAll("*")) {
    const own = [...parent.children].filter((e) => boxes.includes(e) && !/absolute|fixed/.test(getComputedStyle(e).position)).map((e) => [e, e.getBoundingClientRect()]).filter(([, r]) => r.width > 200 && r.height > 24);
    if (own.length < 3) continue;
    const [left, same] = common(own.map(([, r]) => r.left)), [right, ends] = common(own.map(([, r]) => r.right));
    if (same < own.length || ends < own.length - 1) continue;
    for (const [e, r] of own) if (r.right - right > 5 && r.right - right < 60) add("sticks out", e.innerText, e, r, `ends ${Math.round(r.right - right)} px right of the ${ends} others in its column`);
  }
  // Touching: filled neighbours of one kind with no air between them.
  for (const el of boxes) {
    const next = el.nextElementSibling;
    if (!next || !boxes.includes(next) || next.classList[0] !== el.classList[0] || /^(TR|TD|TH|LI|OPTION)$/.test(el.tagName)) continue;
    const a = el.getBoundingClientRect(), b = next.getBoundingClientRect(), down = b.top - a.bottom, side = b.left - a.right;
    const air = b.top >= a.bottom - 1 ? down : side;
    const soft = parseFloat(getComputedStyle(el).borderTopLeftRadius) >= 4;   // square rows with a line between them are meant to meet
    if (soft && air >= 0 && air < 4 && (edged(getComputedStyle(el)) || rgba(getComputedStyle(el).backgroundColor)[3] > 0.05) && a.height > 24) add("touching", el.innerText, el, { left: a.left, right: b.right, top: a.top, bottom: b.bottom }, `${Math.round(air)} px between it and the next one`);
  }

  // Equals: items with one tag and class under one parent, stacked or in a row.
  for (const parent of document.body.querySelectorAll("*")) {
    const kinds = new Map();
    for (const e of parent.children) if (shown(e) && !/absolute|fixed/.test(getComputedStyle(e).position)) { const k = e.tagName + "." + (e.classList[0] || ""); kinds.set(k, [...(kinds.get(k) || []), e]); }
    for (const es of kinds.values()) {
      if (es.length < 4 || es.length > 80) continue;
      const rs = es.map((e) => e.getBoundingClientRect()).filter((r) => r.height > 4);
      if (rs.length < 4 || !rs.every((r, i) => !i || r.top >= rs[i - 1].bottom - 2)) continue;
      if (es.some((e, i) => i && e.previousElementSibling !== es[i - 1])) continue;   // something else stands between them
      const gaps = rs.slice(1).map((r, i) => r.top - rs[i].bottom), [gap, same] = common(gaps);
      if (same >= gaps.length * 0.7) gaps.forEach((g, i) => { if (Math.abs(g - gap) > 3) add("uneven gap", es[i + 1].textContent, es[i + 1], { left: rs[i].left, right: rs[i].right, top: rs[i].bottom, bottom: rs[i + 1].top }, `${Math.round(g)} px, the others ${Math.round(gap)}`); });
    }
    // One line that nearly all of its equals repeat could be said once, above them.
    const main = [...kinds.values()].sort((a, b) => b.length - a.length)[0] || [];
    if (main.length >= 3 && main.length <= 80) {
      const lines = main.map((e) => new Set(ink.filter((k) => k.text && e.contains(k.el)).map((k) => words(k.text))));
      for (const t of new Set(lines.flatMap((s) => [...s]))) {
        const holders = main.filter((e, i) => lines[i].has(t));
        if (t.length > 11 && holders.length >= 3 && holders.length >= main.length * 0.75) add("said in every one", t, holders[0], ink.find((k) => words(k.text) === t && holders[0].contains(k.el)).r, `${holders.length} of ${main.length} say it`);
      }
    }
  }

  // Controls: how each is drawn at rest, then the ones that disagree with their neighbours or their twin.
  // Some buttons draw their box on the one part inside them that fills them.
  const shell = (el, r, test) => [...el.querySelectorAll("*")].some((e) => { const b = e.getBoundingClientRect(); return b.width > r.width * 0.75 && b.height > r.height * 0.75 && test(getComputedStyle(e)); });
  const controls = [];
  for (const el of document.querySelectorAll("button, [role=button], [role=tab], [role=switch], a[href], input:not([type=hidden]), select, textarea, summary")) {
    const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
    if (!shown(el) || r.width < 4 || r.height < 4) continue;
    const text = words(el.innerText || el.value || el.placeholder), name = words(el.getAttribute("aria-label") || el.title || el.dataset.tip);
    const lines = [...el.querySelectorAll("svg *")].map((e) => ["d", "points", "x1", "cx", "x", "href"].map((a) => e.getAttribute(a) || "").join()).join("|");
    controls.push({
      mark: [...lines].reduce((h, c) => (h * 31 + c.charCodeAt(0)) | 0, 7),
      el, r, text, name, where: nameOf(el), box: box(r), height: Math.round(r.height), size: parseFloat(cs.fontSize), color: cs.color, radius: cs.borderTopLeftRadius,
      icon: !!el.querySelector("svg, img"), edge: edged(cs) || shell(el, r, edged), fill: filled(cs) || shell(el, r, filled), on: el.matches("[aria-pressed=true], [aria-selected=true], [aria-checked=true], [aria-current]:not([aria-current=false]), .on, .active, .selected"),
    });
  }
  for (const c of controls) {
    if (c.el.matches("input, textarea, select")) continue;
    const inner = [...c.el.querySelectorAll("kbd, span, b, i, small")].find((e) => e.innerText?.trim() && shown(e) && edged(getComputedStyle(e)) && e.getBoundingClientRect().width < c.r.width * 0.75);
    if (inner && (c.fill || c.edge)) add("box in a button", c.text, c.el, c.r, `"${words(inner.innerText)}" has an outline of its own inside it`);
    if (!c.text && !c.name) add("no name", "", c.el, c.r, "an icon with no words and no tooltip");
  }
  // Chosen, but drawn like the ones beside it.
  const dress = (e) => { const c = getComputedStyle(e); return [c.backgroundColor, c.backgroundImage, c.color, c.fontWeight, c.borderColor, c.borderWidth, c.boxShadow, c.outlineStyle, c.textDecorationLine, c.opacity].join("|"); };
  const all = (e) => [dress(e), ...["::before", "::after"].map((p) => { const c = getComputedStyle(e, p); return c.content + c.backgroundColor + c.width + c.height; }), ...[...e.querySelectorAll("*")].map(dress)].join("/");
  for (const e of document.querySelectorAll("[aria-selected=true], [aria-pressed=true], [aria-current]:not([aria-current=false]), .on, .active, .selected")) {
    const like = [...(e.parentElement?.children || [])].filter((t) => t !== e && t.tagName === e.tagName && t.classList[0] === e.classList[0] && shown(t));
    if (shown(e) && like.length && like.every((t) => all(t) === all(e))) add("choice not shown", e.innerText, e, e.getBoundingClientRect(), `looks the same as the ${like.length} beside it`);
  }
  const twins = new Map();
  for (const c of controls) if (c.text.length > 2 && !c.on) { const k = c.text.toLowerCase().replace(/\s+\S$/, ""); twins.set(k, [...(twins.get(k) || []), c]); }
  for (const [, cs] of twins) for (const c of cs.slice(1)) {
    const a = cs[0];
    if (c.el.classList[0] !== a.el.classList[0] || c.r.width > a.r.width * 1.7 || a.r.width > c.r.width * 1.7) continue;   // a menu and a list row may share a word
    const ways = [["height", Math.abs(a.height - c.height) > 2], ["text size", a.size !== c.size], ["box", a.edge !== c.edge || a.fill !== c.fill], ["icon", a.icon !== c.icon]].filter((w) => w[1]).map((w) => w[0]);
    if (ways.length) add("drawn two ways", c.text, c.el, c.r, `differs in ${ways.join(", ")} from the same button at ${a.box.slice(0, 2)}`);
  }
  // Alone on a line: a star or a single mark that wrapped away from the words it belongs to.
  for (const k of ink) {
    if (!k.text || k.text.trim().length > 2 || /[A-Za-z0-9]/.test(k.text)) continue;
    let block = k.el;
    while (block.parentElement && (block.innerText || "").trim().length <= 2) block = block.parentElement;
    const others = ink.filter((o) => o !== k && o.text && block.contains(o.el));
    if (!others.length || others.length > 6 || block.getBoundingClientRect().height > 80) continue;
    const above = others.filter((o) => o.r.bottom <= k.r.top + 4), level = others.filter((o) => o.r.bottom > k.r.top + 4 && o.r.top < k.r.bottom - 4);
    if (above.length && !level.length) add("alone on a line", `${above.at(-1).text} ${k.text}`, k.el, k.r, `"${k.text.trim()}" wrapped away from its words`);
  }
  // Off the line: words beside each other in one row whose letters stand at different heights.
  const letters = [];
  for (const k of ink) if (k.text && /[A-Za-z0-9]/.test(k.text)) {
    const fs = parseFloat(getComputedStyle(k.el).fontSize), range = document.createRange();
    range.selectNodeContents(k.el);
    const own = [...range.getClientRects()].filter((r) => r.height > 4);
    if (own.length && own.every((r) => Math.abs(r.top - own[0].top) < 4)) letters.push({ k, r: own[0], fs, base: own[0].top + own[0].height / 2 + fs * 0.35, middle: own[0].top + own[0].height / 2 });
  }
  for (const b of letters) {
    const a = letters.filter((a) => a !== b && a.k.el !== b.k.el && b.r.left - a.r.right >= 0 && b.r.left - a.r.right < 60 && Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top) > 6).sort((p, q) => (p.fs !== b.fs) - (q.fs !== b.fs) || q.r.right - p.r.right)[0];
    const inBox = (el) => parents(el).find((p) => p.getBoundingClientRect().height > 60 && boxes.includes(p));
    if (!a || b.k.el.closest("table") !== a.k.el.closest("table") || inBox(a.k.el) !== inBox(b.k.el)) continue;
    const off = Math.min(Math.abs(b.base - a.base), Math.abs(b.middle - a.middle));
    if (off > 1.2 && off < 8) add("off the line", b.k.text, b.k.el, b.r, `${off.toFixed(1)} px ${b.middle > a.middle ? "below" : "above"} "${words(a.k.text).slice(0, 24)}" beside it`);
  }
  // Could be one row: parts stacked or wrapped although they would all fit side by side.
  for (const el of document.body.querySelectorAll("div, footer, header, form, section, nav, p")) {
    const kids = [...el.children].filter((e) => shown(e) && e.getBoundingClientRect().height > 8 && !/absolute|fixed/.test(getComputedStyle(e).position)), cs = getComputedStyle(el);
    if (kids.length < 2 || kids.length > 8 || !/flex|grid/.test(cs.display)) continue;
    const rs = kids.map((e) => e.getBoundingClientRect()), top = Math.min(...rs.map((r) => r.top)), low = rs.filter((r) => r.top >= top + 12), room = el.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    // What each part needs, from the words and icons in it, since a stretched part fills any width.
    const need = kids.map((e, i) => { const own = ink.filter((k) => e.contains(k.el)); return own.length ? Math.max(...own.map((k) => k.r.right)) - Math.min(...own.map((k) => k.r.left)) + (e.matches("button, a") ? 24 : 0) : rs[i].width; });
    const small = kids.every((e, i) => rs[i].height <= 44 && (e.matches("button, a, span, b, i") || e.querySelector("button, a") || need[i] < room * 0.5)), acts = kids.filter((e) => e.matches("button, a") || e.querySelector("button, a, [role=button]"));
    if (!low.length || !small || !acts.length) continue;
    const total = need.reduce((a, b) => a + b, 0) + 8 * (kids.length - 1);
    if (total <= room) { if (acts.length === kids.length) add("could be one row", kids.map((e) => e.innerText).join(" "), el, el.getBoundingClientRect(), `on ${new Set(rs.map((r) => Math.round(r.top / 12))).size} rows, needs ${Math.round(total)} of ${Math.round(room)} px`); }
    else if (cs.flexWrap === "wrap" && low.length === 1 && total < room * 1.5 && need[rs.indexOf(low[0])] < room * 0.4) add("wraps", kids[rs.indexOf(low[0])].innerText, kids[rs.indexOf(low[0])], low[0], `alone on a second row, ${Math.round(total - room)} px too wide`);
  }
  // Neighbours: controls in one row whose heights or middles are a few pixels apart.
  const lines = new Map();
  for (const c of controls) if (!c.el.parentElement.closest("button, a[href]")) lines.set(c.el.parentElement, [...(lines.get(c.el.parentElement) || []), c]);
  for (const cs of lines.values()) {
    if (cs.length < 3) continue;
    const low = Math.max(...cs.map((c) => c.r.top)), last = cs.filter((c) => c.r.top >= low - 6), first = cs.filter((c) => c.r.top < low - 6);
    if (first.length >= 2 && last.length <= Math.ceil(cs.length / 3) && Math.max(...first.map((c) => c.r.top)) - Math.min(...first.map((c) => c.r.top)) < 12) add("wraps", last[0].text || last[0].name, last[0].el, last[0].r, `${last.length} of ${cs.length} buttons on a line of their own`);
    const [h, same] = common(cs.map((c) => c.r.height)), [mid, level] = common(cs.map((c) => (c.r.top + c.r.bottom) / 2));
    for (const c of cs) {
      if (same >= 2 && Math.abs(c.r.height - h) > 1.5 && Math.abs(c.r.height - h) <= 12) add("odd height", c.text || c.name, c.el, c.r, `${Math.round(c.r.height)} px high, its neighbours ${Math.round(h)}`);
      const m = (c.r.top + c.r.bottom) / 2 - mid;
      if (level >= 2 && Math.abs(m) > 1.5 && Math.abs(m) <= 10) add("off the line", c.text || c.name, c.el, c.r, `${Math.round(Math.abs(m))} px ${m > 0 ? "below" : "above"} its neighbours`);
    }
  }

  // What a cut title gives up to the things on its own row.
  const beside = (el) => {
    const card = parents(el).find((p) => boxes.includes(p)), r = el.getBoundingClientRect();
    if (!card) return "";
    const pad = getComputedStyle(card), room = card.clientWidth - parseFloat(pad.paddingLeft) - parseFloat(pad.paddingRight);
    return r.width < room * 0.8 ? `, on ${Math.round(r.width)} of the ${Math.round(room)} px a row of its own would have` : "";
  };

  // Words: too faint to read, or hidden behind a fade or dots on purpose where they matter most.
  const faint = new Map(), body = median(ink.filter((k) => k.text).map((k) => parseFloat(getComputedStyle(k.el).fontSize)));
  for (const k of ink) {
    if (!k.text || !/[A-Za-z0-9]{2}/.test(k.text)) continue;
    const cs = getComputedStyle(k.el), under = ground(k.el);
    if (under) {
      const ratio = contrast(over(rgba(cs.color), under), under), need = parseFloat(cs.fontSize) >= 24 ? 3 : 4.5;
      if (ratio < need && !k.el.closest("[disabled], [aria-disabled=true]")) { const key = nameOf(k.el); if (!faint.has(key)) { faint.set(key, 1); add(ratio < 1.6 ? "unreadable" : "faint", k.text, k.el, k.r, `contrast ${ratio.toFixed(1)}, needs ${need}`); } }
    }
    const holder = [k.el, k.el.parentElement].find((e) => e && (getComputedStyle(e).textOverflow === "ellipsis" || getComputedStyle(e).maskImage !== "none" || getComputedStyle(e).webkitLineClamp !== "none"));
    if (holder && (/^H[1-4]$/.test(holder.tagName) || holder.getAttribute("role") === "heading" || parseFloat(cs.fontSize) > body * 1.15) && (holder.scrollWidth > holder.clientWidth + 2 || holder.scrollHeight > holder.clientHeight + 4)) {
      add("title cut", holder.textContent, holder, holder.getBoundingClientRect(), `shows ${Math.round(100 * Math.min(holder.clientWidth / holder.scrollWidth, holder.clientHeight / holder.scrollHeight))}% of it${beside(holder)}`);
    }
  }
  // Shows through: a bar lies over words that scrolled under it, and it is thin enough to read them.
  for (const k of ink) {
    if (!k.text || !/[A-Za-z]{2}/.test(k.text)) continue;
    const x = Math.min(k.r.left + 12, (k.r.left + k.r.right) / 2), y = (k.r.top + k.r.bottom) / 2;
    if (x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) continue;
    const stack = document.elementsFromPoint(x, y), at = stack.indexOf(k.el);
    const lid = stack.slice(0, Math.max(at, 0)).filter((e) => !k.el.contains(e) && !e.contains(k.el));
    if (!lid.length || !lid.some((e) => [e, ...parents(e)].some((q) => /fixed|sticky/.test(getComputedStyle(q).position)))) continue;
    let clear = 1;
    for (const e of lid) { const cs = getComputedStyle(e); clear *= cs.backgroundImage !== "none" ? 0 : 1 - rgba(cs.backgroundColor)[3]; }
    if (clear > 0.12) add("shows through", k.text, lid[0], k.r, clear > 0.95 ? "slides under a bar that hides nothing" : `slides under a bar that hides only ${Math.round((1 - clear) * 100)}% of it`);
  }
  // What nothing here can read, so that silence about it is not taken for a pass.
  const big = (e) => { const b = e.getBoundingClientRect(); return shown(e) && b.width * b.height > 2500; };
  const unread = { canvas: [...document.querySelectorAll("canvas")].filter(big).length, video: [...document.querySelectorAll("video")].filter(big).length,
    sideways: [...document.querySelectorAll("body *")].filter((e) => e.scrollWidth > e.clientWidth + 40 && /auto|scroll/.test(getComputedStyle(e).overflowX) && big(e)).length };
  return { looks, unread, controls: controls.map(({ el, r, color, radius, ...c }) => ({ ...c, radius: Math.min(parseFloat(radius) || 0, Math.round(r.height / 2)) })) };
}
