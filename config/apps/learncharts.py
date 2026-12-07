"""The learn window's charts: cairo in the palette's colours. A chart notes where its marks are (`hits`), so that the
pointer over one shows its numbers. One measure per plot, thin bars, few labels; school and quant keep their colour."""

import colorsys
import math
import time

from gi.repository import Gtk

from hubgtk import hbox, label, palette

P = palette()


def hexrgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except ValueError:
        return (0.5, 0.5, 0.5)


def mix(a, b, t):
    ra, rb = hexrgb(a), hexrgb(b)
    return "#" + "".join(f"{round((x + (y - x) * t) * 255):02x}" for x, y in zip(ra, rb))


def rgb(cr, name, a=1.0):
    r, g, b = hexrgb(P.get(name, name) if not str(name).startswith("#") else name)
    cr.set_source_rgba(r, g, b, a)


def text_at(cr, x, y, s, size=11, color="mute", bold=False, align="left"):
    cr.select_font_face(P.get("mono", "monospace"), 0, 1 if bold else 0)
    cr.set_font_size(size)
    ext = cr.text_extents(s)
    if align == "center":
        x -= ext.width / 2 + ext.x_bearing
    elif align == "right":
        x -= ext.width + ext.x_bearing
    rgb(cr, color)
    cr.move_to(x, y)
    cr.show_text(s)


def rounded(cr, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def draw_ring(cr, w, h, frac, big, small, color="acc"):
    cx, cy, r = w / 2, h / 2, min(w, h) / 2 - 10
    cr.set_line_width(10)
    rgb(cr, mix(P["bg"], P["fg"], 0.12))
    cr.arc(cx, cy, r, 0, 2 * math.pi)
    cr.stroke()
    if frac > 0:
        rgb(cr, color)
        cr.set_line_cap(1)
        cr.arc(cx, cy, r, -math.pi / 2, -math.pi / 2 + 2 * math.pi * min(frac, 1))
        cr.stroke()
    text_at(cr, cx, cy + 6, big, 26, "fg", True, "center")
    text_at(cr, cx, cy + 26, small, 11, "mute", False, "center")


def draw_heat(cr, w, h, days):
    """GitHub-like: columns are weeks, rows weekdays; the last value is today."""
    n = len(days)
    weeks = math.ceil(n / 7) + 1
    cell = min((w - 30) / weeks, (h - 4) / 7)
    gap = max(1.5, cell * 0.15)
    today_wd = time.localtime().tm_wday
    hi = max(max(days), 30)
    for i, v in enumerate(days):
        back = n - 1 - i
        col = weeks - 1 - (back + (6 - today_wd)) // 7
        row = (today_wd - back) % 7
        x, y = 26 + col * cell, row * cell
        if v:
            rgb(cr, "acc", 0.25 + 0.75 * min(v / hi, 1))
        else:
            rgb(cr, mix(P["bg"], P["fg"], 0.08))
        rounded(cr, x, y, cell - gap, cell - gap, 2)
        cr.fill()
    for row, name in ((0, "Mo"), (2, "We"), (4, "Fr"), (6, "Su")):
        text_at(cr, 0, row * cell + cell * 0.7, name, 9)


def draw_bars(cr, w, h, values, labels, color="acc", fmt=str, line=None):
    """Bars with labels under them; line: an optional second series 0-100 drawn over them (retention)."""
    n = len(values)
    if not n:
        return
    top = max(max(values), 1)
    base = h - 16
    bw = (w - 10) / n
    for i, v in enumerate(values):
        bh = (base - 14) * v / top
        rgb(cr, color, 0.9 if i == n - 1 else 0.6)
        rounded(cr, 5 + i * bw + bw * 0.12, base - bh, bw * 0.76, max(bh, 1), 3)
        cr.fill()
        if n <= 14 and v:
            text_at(cr, 5 + i * bw + bw / 2, base - bh - 3, fmt(v), 10, "fg", False, "center")
        if labels and (n <= 14 or i % max(1, n // 8) == 0):
            text_at(cr, max(5 + i * bw + bw / 2, 16), h - 3, labels[i], 9, "mute", False, "center")
    if line:
        rgb(cr, "ok")
        cr.set_line_width(2)
        started = False
        for i, v in enumerate(line):
            if v is None:
                continue
            x, y = 5 + i * bw + bw / 2, base - (base - 14) * v / 100
            if started:
                cr.line_to(x, y)
            else:
                cr.move_to(x, y)
                started = True
        cr.stroke()


def quant_colour():
    """School is the palette's accent; quant a blue, or an orange where the accent is blue itself."""
    hue = colorsys.rgb_to_hsv(*hexrgb(P["acc"]))[0]
    return "#eb6834" if 0.45 < hue < 0.75 else "#3987e5"


def chart(width, height, draw):
    """draw(cr, w, h) or draw(cr, w, h, hits): hits.append((x0, y0, x1, y1, text)) is what the pointer shows there."""
    da = Gtk.DrawingArea(content_width=width, content_height=height, hexpand=True, has_tooltip=True)
    wants = draw.__code__.co_argcount - (1 if hasattr(draw, "__self__") else 0) > 3

    def paint(_a, cr, w, h):
        da.hits = []
        draw(cr, w, h, *([da.hits] if wants else []))

    def tip(_a, x, y, _kb, tt):
        t = next((t for x0, y0, x1, y1, t in getattr(da, "hits", []) if x0 <= x <= x1 and y0 <= y <= y1), None)
        if t:
            tt.set_text(t)
        return bool(t)

    da.set_draw_func(paint)
    da.connect("query-tooltip", tip)
    return da


def empty(cr, w, h, msg):
    text_at(cr, 2, 18, msg, 11)


def ticks(top, hours=False):
    """Two or three round numbers up to top (hours: minutes, at round hours)."""
    if top <= 0:
        return [1]
    if hours:
        step = next((m for m in (10, 15, 30, 60, 120, 180, 300, 600, 1200, 3000) if top / m <= 3), 6000)
        return [step * i for i in range(1, math.ceil(top / step) + 1)]
    raw = top / 2.2
    mag = 10 ** math.floor(math.log10(raw)) if raw >= 1 else 1
    step = next((m * mag for m in (1, 2, 5, 10) if m * mag >= raw), raw)
    return [step * i for i in range(1, int(top / step) + 2) if step * (i - 1) < top]


def grid(cr, w, h, lo, hi, marks, fmt):
    """Hairlines with their values on the left; returns the plot (x0, y0, x1, y1) and y(value)."""
    x0, y0, x1, y1 = 38, 10, w - 6, h - 18
    y = lambda v: y1 - (y1 - y0) * (v - lo) / max(hi - lo, 1e-9)  # noqa: E731
    cr.set_line_width(1)
    for v in marks:
        rgb(cr, mix(P["bg"], P["fg"], 0.16))
        cr.move_to(x0, round(y(v)) + 0.5)
        cr.line_to(x1, round(y(v)) + 0.5)
        cr.stroke()
        text_at(cr, x0 - 6, y(v) + 3, fmt(v), 9, "mute", False, "right")
    return (x0, y0, x1, y1), y


def names(cr, plot, labels):
    """Some of the labels under the plot: as many as fit."""
    x0, _y0, x1, y1 = plot
    n = len(labels)
    cell = (x1 - x0) / max(n, 1)
    every = max(1, math.ceil(44 / cell))
    for i in range(n - 1, -1, -every):
        text_at(cr, min(x0 + (i + 0.5) * cell, x1 - 14), y1 + 14, labels[i], 9, "mute", False, "center")


def columns(cr, w, h, hits, rows, colours, fmt=str, goal=None, hours=False):
    """Columns, stacked when a row has several values: rows = [(label, [values], tooltip)]."""
    top = max([sum(v) for _l, v, _t in rows] + [goal or 0, 1])
    marks = ticks(top, hours)
    plot, y = grid(cr, w, h, 0, marks[-1], [0] + marks, fmt)
    x0, y0, x1, y1 = plot
    cell = (x1 - x0) / len(rows)
    bw = min(24, cell * 0.7)
    for i, (_l, vals, tip) in enumerate(rows):
        x, at = x0 + (i + 0.5) * cell - bw / 2, y1
        live = [k for k, v in enumerate(vals) if v > 0]
        for k in live:
            bh = y1 - y(vals[k])
            rgb(cr, colours[k])
            if k == live[-1]:  # the end of the data is round, the base is not
                r = min(4, bw / 2, bh)
                cr.new_sub_path()
                cr.arc(x + r, at - bh + r, r, math.pi, 1.5 * math.pi)
                cr.arc(x + bw - r, at - bh + r, r, 1.5 * math.pi, 2 * math.pi)
                cr.line_to(x + bw, at)
                cr.line_to(x, at)
                cr.close_path()
            else:
                cr.rectangle(x, at - bh + min(2, bh / 2), bw, bh - min(2, bh / 2))
            cr.fill()
            at -= bh
        hits.append((x0 + i * cell, y0, x0 + (i + 1) * cell, h, tip))
    if goal:
        rgb(cr, "fg", 0.6)
        cr.set_line_width(1)
        cr.move_to(x0, round(y(goal)) + 0.5)
        cr.line_to(x1, round(y(goal)) + 0.5)
        cr.stroke()
        text_at(cr, x1, y(goal) - 4, f"goal {fmt(goal)}", 9, "fg", False, "right")
    names(cr, plot, [r[0] for r in rows])


def line(cr, w, h, hits, rows, colour="acc", fmt=str, lo=0, hi=None, zero=False):
    """A line with its last value written: rows = [(label, value or None, tooltip)]; zero: a line at 0 (profit and loss)."""
    vals = [v for _l, v, _t in rows if v is not None]
    if not vals:
        return
    if zero:
        lo = min(0, min(vals))
    if hi is None:
        hi = max(ticks(max(max(vals), 1))[-1], 1)
    marks = [0, 50, 100] if (lo, hi) == (0, 100) else sorted({lo, 0, hi}) if zero else [lo] + [t for t in ticks(hi) if lo < t <= hi]
    plot, y = grid(cr, w - 30, h, lo, hi, marks, fmt)  # room on the right for the last value
    x0, y0, x1, y1 = plot
    cell = (x1 - x0) / len(rows)
    pts = [(x0 + (i + 0.5) * cell, y(v), i) for i, (_l, v, _t) in enumerate(rows) if v is not None]
    rgb(cr, colour)
    cr.set_line_width(2)
    cr.set_line_join(1)
    cr.set_line_cap(1)
    for k, (x, yy, _i) in enumerate(pts):
        (cr.line_to if k else cr.move_to)(x, yy)
    cr.stroke()
    for k, (x, yy, i) in enumerate(pts):
        if len(pts) <= 31 or k == len(pts) - 1:
            rgb(cr, mix(P["bg"], P["fg"], 0.06))
            cr.arc(x, yy, 6, 0, 2 * math.pi)
            cr.fill()
            rgb(cr, colour)
            cr.arc(x, yy, 4, 0, 2 * math.pi)
            cr.fill()
        hits.append((x - max(cell / 2, 6), y0, x + max(cell / 2, 6), h, rows[i][2]))
    x, yy, i = pts[-1]
    text_at(cr, x + 9, yy + 4, fmt(rows[i][1]), 11, "fg", True)
    names(cr, plot, [r[0] for r in rows])


def bars(cr, w, h, hits, rows, top=None, colour="acc"):
    """Horizontal bars with the value at the end: rows = [(name, value, written value, tooltip)]."""
    top = top or max([r[1] for r in rows] + [1])
    row = min(26, h / max(len(rows), 1))
    lw = min(150, w * 0.36)
    room = w - lw - 74
    for i, (name, v, said, tip) in enumerate(rows):
        y = i * row
        text_at(cr, 0, y + row * 0.65, name if len(name) * 6.7 < lw else name[:int(lw / 6.7) - 2] + "…", 11, "fg")
        rgb(cr, mix(P["bg"], P["fg"], 0.1))
        rounded(cr, lw, y + row * 0.32, room, row * 0.36, 4)
        cr.fill()
        if v > 0:
            rgb(cr, colour)
            rounded(cr, lw, y + row * 0.32, max(room * min(v / top, 1), 4), row * 0.36, 4)
            cr.fill()
        text_at(cr, w - 4, y + row * 0.65, said, 11, "fg", False, "right")
        hits.append((0, y, w, y + row, tip or f"{name}: {said}"))


def round_marks(lo, hi, n=4):
    """A few round numbers between two values, also below 1 and below 0."""
    if hi <= lo:
        return [lo]
    raw = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw * 0.999)
    return [round(step * i, 12) for i in range(math.ceil(lo / step - 1e-9), math.floor(hi / step + 1e-9) + 1)]


def points(cr, w, h, hits, rows, names_, fmt, fit=None):
    """Two measures of the same things: rows = [(x, y, tooltip)], names_ = (x, y); fit: (slope, intercept), a line through them."""
    xs, ys = [r[0] for r in rows], [r[1] for r in rows]
    pad = lambda a, b: ((b - a) or abs(a) or 1) * 0.04  # noqa: E731
    xa, xb, ya, yb = min(xs) - pad(min(xs), max(xs)), max(xs) + pad(min(xs), max(xs)), min(ys) - pad(min(ys), max(ys)), max(ys) + pad(min(ys), max(ys))
    x0, y0, x1, y1 = 52, 20, w - 10, h - 34
    px, py = lambda v: x0 + (x1 - x0) * (v - xa) / (xb - xa), lambda v: y1 - (y1 - y0) * (v - ya) / (yb - ya)
    cr.set_line_width(1)
    for v in round_marks(ya, yb):
        rgb(cr, mix(P["bg"], P["fg"], 0.16))
        cr.move_to(x0, round(py(v)) + 0.5)
        cr.line_to(x1, round(py(v)) + 0.5)
        cr.stroke()
        text_at(cr, x0 - 6, py(v) + 3, fmt(v), 9, "mute", False, "right")
    for v in round_marks(xa, xb):
        text_at(cr, px(v), y1 + 14, fmt(v), 9, "mute", False, "center")
    text_at(cr, 0, 10, names_[1][:60], 10, "fg")
    text_at(cr, x1, h - 4, names_[0][:60], 10, "fg", False, "right")
    if fit:
        cr.save()
        cr.rectangle(x0, y0, x1 - x0, y1 - y0)
        cr.clip()
        rgb(cr, "fg", 0.6)
        cr.set_line_width(1.5)
        cr.move_to(px(xa), py(fit[0] * xa + fit[1]))
        cr.line_to(px(xb), py(fit[0] * xb + fit[1]))
        cr.stroke()
        cr.restore()
    r = 4 if len(rows) < 400 else 2.5
    for x, y, tip in rows:
        rgb(cr, mix(P["bg"], P["fg"], 0.06))
        cr.arc(px(x), py(y), r + 1.5, 0, 2 * math.pi)
        cr.fill()
        rgb(cr, "acc", 0.85)
        cr.arc(px(x), py(y), r, 0, 2 * math.pi)
        cr.fill()
        hits.append((px(x) - 7, py(y) - 7, px(x) + 7, py(y) + 7, tip))


def curve(cr, w, h, hits, rows, fmt):
    """One measure over years, also below 0: rows = [(year, value)]."""
    ys = [v for _x, v in rows]
    lo, hi = min(min(ys), 0) if min(ys) < 0.3 * max(ys) else min(ys), max(ys)
    if hi == lo:
        hi = lo + (abs(lo) or 1)
    x0, y0, x1, y1 = 52, 10, w - 10, h - 18
    px, py = lambda v: x0 + (x1 - x0) * (v - rows[0][0]) / max(rows[-1][0] - rows[0][0], 1), lambda v: y1 - (y1 - y0) * (v - lo) / (hi - lo)
    cr.set_line_width(1)
    for v in round_marks(lo, hi, 3):
        rgb(cr, mix(P["bg"], P["fg"], 0.16))
        cr.move_to(x0, round(py(v)) + 0.5)
        cr.line_to(x1, round(py(v)) + 0.5)
        cr.stroke()
        text_at(cr, x0 - 6, py(v) + 3, fmt(v), 9, "mute", False, "right")
    for v in (rows[0][0], rows[len(rows) // 2][0], rows[-1][0]):
        text_at(cr, min(max(px(v), x0 + 12), x1 - 12), h - 3, str(v), 9, "mute", False, "center")
    rgb(cr, "acc")
    cr.set_line_width(2)
    cr.set_line_join(1)
    for i, (x, v) in enumerate(rows):
        (cr.move_to if not i or rows[i - 1][0] < x - 1 else cr.line_to)(px(x), py(v))  # a missing year is a gap
    cr.stroke()
    half = (x1 - x0) / max(rows[-1][0] - rows[0][0], 1) / 2
    for x, v in rows:
        if len(rows) < 25 or x == rows[-1][0]:
            cr.arc(px(x), py(v), 3, 0, 2 * math.pi)
            cr.fill()
        hits.append((px(x) - half, 0, px(x) + half, h, f"{x}: {fmt(v)}"))


def legend(*items):
    """[(name, colour)]: a swatch beside each name."""
    b = hbox(14)
    for name, col in items:
        one = hbox(6)
        sw = Gtk.DrawingArea(content_width=10, content_height=10, valign=Gtk.Align.CENTER)

        def paint(_a, cr, w, h, col=col):
            rgb(cr, col() if callable(col) else col)
            rounded(cr, 0, 0, w, h, 3)
            cr.fill()

        sw.set_draw_func(paint)
        one.append(sw)
        one.append(label(name, "dim"))
        b.append(one)
    return b
