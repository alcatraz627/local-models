#!/usr/bin/env python3
"""Puts the rows of a table back together from Apple's reading of a picture.

Apple Vision reads a table one column at a time, so a price ends up far from the thing it is for. Every piece of
text comes with its place, and pieces that stand on one line of a table belong together. Columns of prose, and the
panes of an app, stay in the order Apple gave.

    mac-ocr PICTURE --format jsonl | lib/ocr-rows.py [--json]      the text, table cells parted by tabs
"""
import json
import statistics
import sys

MIN_ROWS = 3            # fewer lines than this that happen to stand level are not a table
LEVEL = 0.085           # how far off its line a cell may stand, as a share of its height: tables measure 0.03 to 0.05, two panes that meet by chance 0.13
PROSE = 6               # cells this many words long, in the middle of the range, are lines of prose in columns


def pieces(page):
    w, h = page["width"], page["height"]
    out = []
    for i, o in enumerate(page["observations"]):
        b = o["boundingBox"]
        out.append({"i": i, "text": o["text"], "l": b["x"] * w, "r": (b["x"] + b["width"]) * w, "y": (b["y"] + b["height"] / 2) * h, "h": b["height"] * h})
    return out


def lines_of(items, slope):
    """The pieces grouped into the lines they stand on, on a page turned by SLOPE."""
    size, rows = statistics.median(p["h"] for p in items), []
    for p in sorted(items, key=lambda p: p["y"] - slope * p["l"]):
        at = p["y"] - slope * p["l"]
        if rows and at - rows[-1][0] < size * 0.45:
            rows[-1][1].append(p)
            rows[-1][0] = statistics.mean(q["y"] - slope * q["l"] for q in rows[-1][1])
        else:
            rows.append([at, [p]])
    return rows


def level(items):
    """The turn of the page: the one that puts the pieces on the fewest lines, and closest to them."""
    def spread(slope):
        rows = lines_of(items, slope)
        return len(rows), sum(abs(p["y"] - slope * p["l"] - at) for at, row in rows for p in row)
    return min((s / 500 for s in range(-20, 21)), key=lambda s: (*spread(s), abs(s)))


def share_edges(rows):
    """Whether the lines stand in columns: most cells start, end or centre where a cell of most other lines does."""
    size, hits, cells = statistics.median(p["h"] for row in rows for p in row), 0, 0
    for row in rows:
        for p in row:
            cells += 1
            met = sum(any(min(abs(p["l"] - q["l"]), abs(p["r"] - q["r"]), abs(p["l"] + p["r"] - q["l"] - q["r"]) / 2) < size * 0.7 for q in other) for other in rows if other is not row)
            hits += met >= (len(rows) - 1) * 0.6
    return hits >= cells * 0.7


def stand_level(rows, slope):
    size = statistics.median(p["h"] for _, row in rows for p in row)
    return statistics.mean(abs(p["y"] - slope * p["l"] - at) for at, row in rows for p in row) < size * LEVEL


def tables(rows, slope):
    """The runs of lines that make a table, as (first, last) places in ROWS."""
    out, start = [], None
    for i in range(len(rows) + 1):
        wide = i < len(rows) and len(rows[i][1]) > 1
        if wide and start is not None:          # a table's lines stand at one distance from each other
            steps = [b[0] - a[0] for a, b in zip(rows[start:i], rows[start + 1:i + 1])]
            wide = steps[-1] < 2.2 * statistics.median(steps)
        if wide and start is None:
            start = i
        elif not wide and start is not None:
            run = [r[1] for r in rows[start:i]]
            if len(run) >= MIN_ROWS and statistics.median(len(p["text"].split()) for row in run for p in row) < PROSE and share_edges(run) and stand_level(rows[start:i], slope):
                out.append((start, i - 1))
            start = i if i < len(rows) and len(rows[i][1]) > 1 else None
    return out


def cells(run):
    """Each line's cells in the table's own columns, with an empty one where the reader saw nothing, so that a
    number it missed does not move the rest of the line under the wrong heading."""
    full = max(run, key=len)
    columns = [[p] for p in sorted(full, key=lambda p: p["l"])]

    def far(p, col):
        q = [statistics.median(c[k] for c in col) for k in ("l", "r")]
        return min(abs(p["l"] - q[0]), abs(p["r"] - q[1]), abs(p["l"] + p["r"] - sum(q)) / 2)
    out = []
    for row in run:
        row = sorted(row, key=lambda p: p["l"])
        at = [min(range(len(columns)), key=lambda c: far(p, columns[c])) for p in row]
        if sorted(set(at)) != at:           # two pieces claim one column: say them as they stand
            out.append([p["text"] for p in row])
            continue
        line = [""] * len(columns)
        for p, c in zip(row, at):
            line[c] = p["text"]
            if p not in columns[c]:
                columns[c].append(p)
        out.append(line)
    return out


def text_of(page):
    """(the text, how many table rows were put together)."""
    items = pieces(page)
    if not items:
        return "", 0
    slope = level(items)
    rows = lines_of(items, slope)
    found, out, done, joined = tables(rows, slope), [], set(), 0
    for first, last in [*found, (len(rows), len(rows))]:
        top = rows[first][0] if first < len(rows) else float("inf")
        above = [p for p in items if p["i"] not in done and p["y"] - slope * p["l"] < top - 0.01 and not any(p in r[1] for r in rows[first:last + 1])]
        out += [p["text"] for p in sorted(above, key=lambda p: p["i"])]
        done |= {p["i"] for p in above}
        run = [row for _, row in rows[first:last + 1]]
        out += ["\t".join(line) for line in cells(run)] if run else []
        done |= {p["i"] for row in run for p in row}
        joined += len(run)
    return "\n".join(out), joined


if __name__ == "__main__":
    pages = [json.loads(line) for line in sys.stdin if line.strip()]
    got = [text_of(p) for p in pages]
    text = "\n\n".join(t for t, _ in got)
    print(json.dumps({"text": text, "table_rows": sum(n for _, n in got)}, ensure_ascii=False) if "--json" in sys.argv else text)
