"""Two things to look at that are too big for widgets, each a drawing area that draws only what is seen, with its own scrollbars: the pages of a
PDF (select text, highlights) and a table (sort, select). What they show comes from config/learn/pdfs.py and tables.py, fetched in threads."""

import bisect
import collections
import json
import os
import threading

import cairo
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango, PangoCairo

from learncharts import P, mix, rgb

import pdfs  # learnkit has put config/learn on the path
import tables


SIDES = os.path.expanduser("~/.cache/learn/panels.json")


def side_open(page):
    """Is the list beside the page wanted while something is open on it (reader, tables, books)? No, unless you said so."""
    try:
        with open(SIDES) as f:
            return bool(json.load(f).get(page))
    except (OSError, ValueError, AttributeError):
        return False


def keep_side(page, on):
    try:
        with open(SIDES) as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    d[page] = on
    try:
        with open(SIDES, "w") as f:
            json.dump(d, f)
    except OSError:
        pass


def work(fn, done):
    """fn() in a thread; then done(result, None) or done(None, what went wrong) in the window's own."""
    def go():
        try:
            res, err = fn(), None
        except Exception as e:  # noqa: BLE001  a broken file must not take the page with it
            res, err = None, str(e) or type(e).__name__
        GLib.idle_add(lambda: (done(res, err), False)[1])

    threading.Thread(target=go, daemon=True).start()


class Canvas(Gtk.Grid):
    """A drawing area of the size of its place over something bigger, (w, h) = self.size(), moved by its adjustments."""

    def __init__(self):
        super().__init__(hexpand=True, vexpand=True)
        self.area = Gtk.DrawingArea(hexpand=True, vexpand=True, focusable=True)
        self.area.set_draw_func(self._paint)
        self.area.connect("resize", lambda *_: self.refit())
        self.h, self.v = Gtk.Adjustment(), Gtk.Adjustment()
        for a in (self.h, self.v):
            a.connect("value-changed", lambda *_: self.moved())
        self.hbar = Gtk.Scrollbar(orientation=Gtk.Orientation.HORIZONTAL, adjustment=self.h)
        self.vbar = Gtk.Scrollbar(orientation=Gtk.Orientation.VERTICAL, adjustment=self.v)
        self.attach(self.area, 0, 0, 1, 1)
        self.attach(self.vbar, 1, 0, 1, 1)
        self.attach(self.hbar, 0, 1, 1, 1)
        self.add_css_class("canvas")
        wheel = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.BOTH_AXES)
        wheel.connect("scroll", self._wheel)
        self.area.add_controller(wheel)
        self.drag = Gtk.GestureDrag()
        self.drag.connect("drag-begin", lambda g, x, y: (self.area.grab_focus(), self.press(x, y)))
        self.drag.connect("drag-update", lambda g, dx, dy: self.pull(*self._from(g, dx, dy)))
        self.drag.connect("drag-end", lambda g, dx, dy: self.release(*self._from(g, dx, dy), abs(dx) + abs(dy) < 4))
        self.area.add_controller(self.drag)
        move = Gtk.EventControllerMotion()
        move.connect("motion", lambda _c, x, y: self.hover(x, y))
        self.area.add_controller(move)

    def _from(self, g, dx, dy):
        _ok, x, y = g.get_start_point()
        return x + dx, y + dy

    def _paint(self, _a, cr, w, h):
        self.paint(cr, w, h)

    def _wheel(self, c, dx, dy):
        st = c.get_current_event_state()
        if st & Gdk.ModifierType.CONTROL_MASK:
            self.zoom_by(1 / 1.12 if dy > 0 else 1.12)
            return True
        if st & Gdk.ModifierType.SHIFT_MASK:
            dx, dy = dy, 0
        k = 1 if c.get_unit() == Gdk.ScrollUnit.SURFACE else 70
        self.h.set_value(self.h.get_value() + dx * k)
        self.v.set_value(self.v.get_value() + dy * k)
        return True

    def refit(self):
        w, h = self.size()
        for a, bar, full, page in ((self.h, self.hbar, w, self.area.get_width()), (self.v, self.vbar, h, self.area.get_height())):
            a.configure(min(a.get_value(), max(full - page, 0)), 0, max(full, page), 40, page * 0.9, page)
            if bar.get_visible() != (full > page + 1):  # not while the sizes are being given out
                GLib.idle_add(lambda bar=bar, on=full > page + 1: (bar.set_visible(on), False)[1])
        self.area.queue_draw()

    def moved(self):
        self.area.queue_draw()

    def size(self):
        return (0, 0)

    def paint(self, cr, w, h):
        pass

    def zoom_by(self, k):
        pass

    def press(self, x, y):
        pass

    def pull(self, x, y):
        pass

    def release(self, x, y, click):
        pass

    def hover(self, x, y):
        pass


# ------------------------------------------------------------------------ PDF --
class PdfView(Canvas):
    """The pages under each other. on_page(n), on_select(text, page, rects) or (None, …), on_mark(mark), on_zoom()."""
    GAP = 14

    def __init__(self):
        super().__init__()
        self.path, self.pages, self.zoom, self.night = None, [], 1.0, False
        self.marks, self.colours, self.find = [], {}, []
        self.pics, self.words, self.asked = collections.OrderedDict(), {}, set()
        self.sel = self.start = None  # (page, first word, last word)
        self.last = (-9, -9)  # where the pointer was looked at last
        self.now, self.image, self.todo, self.wake = 0, None, [], threading.Condition()
        self.still = False  # it is being laid out: what is at the top now is not where somebody went
        self.on_page = self.on_select = self.on_mark = self.on_zoom = lambda *_: None
        threading.Thread(target=self.fetch, daemon=True).start()

    def open(self, path, pages, image=None):
        """pages: their sizes in points. image: a picture instead of a PDF, as one page."""
        self.path, self.pages, self.image = path, pages, image
        self.pics.clear()
        self.words.clear()
        self.asked.clear()
        self.sel, self.now, self.find = None, 0, []
        self.still = True
        self.place()
        self.v.set_value(0)
        super().refit()
        self.still = False

    def place(self):
        """Where each page is: tops, and the scale (pixels a point)."""
        self.wide = max([w for w, _h in self.pages] or [1])
        self.s = self.zoom * max(self.area.get_width() - 36, 200) / self.wide
        self.tops, y = [], self.GAP
        for _w, h in self.pages:
            self.tops.append(y)
            y += h * self.s + self.GAP
        self.tall = y

    def size(self):
        return (self.wide * self.s + 24, self.tall) if self.pages else (0, 0)

    def refit(self):
        if self.pages:
            at, side, self.still = self.here(), (self.h.get_value() - 12) / getattr(self, "s", 1), True
            self.place()
            super().refit()
            self.there(at)
            if self.wide * self.s + 24 > self.area.get_width():  # the same edge on the left, whatever the width is now
                self.h.set_value(side * self.s + 12)
            self.still = False
            if self.now:
                self.moved()
        else:
            super().refit()

    def here(self):
        """What is at the top: (page, part of it), to come back to after a change of size."""
        y = self.v.get_value()
        i = max(bisect.bisect_right(self.tops, y) - 1, 0)
        return i, (y - self.tops[i]) / max(self.pages[i][1] * self.s, 1)

    def there(self, at):
        self.v.set_value(self.tops[at[0]] + at[1] * self.pages[at[0]][1] * self.s)

    def zoom_by(self, k):
        self.zoom = min(max(self.zoom * k, 0.3), 5) if k else 1.0
        self.refit()
        if self.h.get_upper() > self.h.get_page_size():
            self.h.set_value((self.h.get_upper() - self.h.get_page_size()) / 2)
        self.on_zoom()

    def fit(self):
        """As wide as the place; when it is that already, only the text of the page, without its margins."""
        full = [w for w in self.words.values() if len(w) > 100]  # a title page has other margins than the rest
        ws = [x for w in full for x in w] or self.words.get(self.now - 1) or []
        if self.zoom != 1.0 or len(ws) < 20:
            return self.zoom_by(0)
        xs, ends = sorted(w[0] for w in ws), sorted(w[2] for w in ws)
        k = len(ws) // 200  # a stray word in the margin (a stamp, a line number) does not count
        x0, x1 = xs[k], ends[-1 - k]
        self.zoom_by(min(self.wide / max(x1 - x0 + 16, 1), 2.5))
        i = self.now - 1
        self.h.set_value(self.left(i) + self.h.get_value() + (x0 - 8) * self.s)
        return None

    def goto(self, n, y=None):
        """Page n from 1; y: a height on it in points that should be seen."""
        if self.pages:
            i = min(max(n, 1), len(self.pages)) - 1
            self.v.set_value(self.tops[i] - self.GAP / 2 if y is None else self.tops[i] + y * self.s - self.area.get_height() / 3)
            self.moved()

    def moved(self):
        if self.pages and not self.still:
            y = self.v.get_value()
            n = max(bisect.bisect_right(self.tops, y + self.GAP), 1)
            if abs(self.tops[n - 1] - y) > self.GAP:  # no page begins here (goto): the one in the middle
                n = max(bisect.bisect_right(self.tops, y + self.area.get_height() * 0.4), 1)
            if n != self.now:
                self.now = n
                self.on_page(n)
        super().moved()

    def left(self, i):
        return max((max(self.area.get_width(), self.wide * self.s + 24) - self.pages[i][0] * self.s) / 2, 0) - self.h.get_value()

    # the pictures come from a thread: what is wanted last first, what nobody sees any more not at all
    def want(self, i, w):
        k = (i, w)
        if k in self.pics or self.image is not None:
            return
        with self.wake:
            if (self.path, k) not in self.asked:
                self.asked.add((self.path, k))
                self.todo.append((self.path, k))
                del self.todo[:-6]
                self.asked &= set(self.todo) | {(self.path, k)}
                self.wake.notify()

    def fetch(self):
        while True:
            with self.wake:
                while not self.todo:
                    self.wake.wait()
                path, (i, w) = self.todo.pop()
            pix, ws = None, []
            try:
                load = GdkPixbuf.PixbufLoader()
                load.write(pdfs.picture(path, i + 1, w))
                load.close()
                pix, ws = load.get_pixbuf(), pdfs.words(path, i + 1, pdfs.key(path))
            except Exception:  # noqa: BLE001  a page poppler cannot draw stays white
                pass
            GLib.idle_add(self.got, path, (i, w), pix, ws)

    def got(self, path, k, pix, ws):
        with self.wake:
            self.asked.discard((path, k))
        if path == self.path:
            for old in [x for x in self.pics if x[0] == k[0]]:
                del self.pics[old]
            self.pics[k] = pix
            self.words[k[0]] = ws
            while len(self.pics) > 14:
                self.pics.popitem(last=False)
            self.area.queue_draw()
        return False

    def paint(self, cr, w, h):
        rgb(cr, mix(P["bg"], "#000000", 0.35))
        cr.paint()
        if not self.pages:
            return
        top, k = self.v.get_value(), self.area.get_scale_factor()
        first = max(bisect.bisect_right(self.tops, top) - 1, 0)
        seen = [i for i in range(first, len(self.pages)) if self.tops[i] < top + h]
        for i in [x for x in (seen[-1] + 1, seen[0] - 1) if 0 <= x < len(self.pages)] + seen[::-1]:  # the next ones too, but first what is seen
            self.want(i, round(self.pages[i][0] * self.s * k))
        for i in seen:
            pw, ph = self.pages[i][0] * self.s, self.pages[i][1] * self.s
            cr.save()
            cr.translate(round(self.left(i)), round(self.tops[i] - top))
            cr.rectangle(0, 0, pw, ph)
            cr.clip()
            cr.set_source_rgb(1, 1, 1)
            cr.paint()
            pix = self.image if self.image is not None else self.pics.get((i, round(pw * k))) or next((p for x, p in self.pics.items() if x[0] == i), None)
            if pix is not None:
                cr.save()
                cr.scale(pw / pix.get_width(), ph / pix.get_height())
                Gdk.cairo_set_source_pixbuf(cr, pix, 0, 0)
                cr.paint()
                cr.restore()
            if self.night:
                cr.set_operator(cairo.OPERATOR_DIFFERENCE)
                cr.set_source_rgb(0.93, 0.93, 0.93)
                cr.paint()
                cr.set_operator(cairo.OPERATOR_OVER)
            cr.scale(self.s, self.s)
            cr.set_operator(cairo.OPERATOR_SCREEN if self.night else cairo.OPERATOR_MULTIPLY)
            for m in self.marks:
                if m["page"] == i + 1:
                    self.strips(cr, m["rects"], self.colours.get(m["kind"], P["acc"]), 0.35)
            ws = self.words.get(i) or []
            for q in self.find:
                self.strips(cr, [x[:4] for x in ws if q in x[4].casefold()], P["acc"], 0.5)
            if self.sel and self.sel[0] == i:
                self.strips(cr, pdfs.lines(self.picked()), "#3987e5", 0.4)
            cr.set_operator(cairo.OPERATOR_OVER)
            for m in self.marks:
                if m["page"] == i + 1 and m.get("note") and m["rects"]:
                    x, y = m["rects"][0][0] - 9, m["rects"][0][1] + 5
                    rgb(cr, self.colours.get(m["kind"], P["acc"]))
                    cr.arc(x, y, 3.5, 0, 6.3)
                    cr.fill()
            cr.restore()

    def strips(self, cr, rects, colour, a):
        rgb(cr, colour, a)
        for x0, y0, x1, y1 in rects:
            cr.rectangle(x0 - 1, y0, x1 - x0 + 2, y1 - y0)
        cr.fill()

    def at(self, x, y):
        """(page index, x, y) in points, of a place in the window."""
        y += self.v.get_value()
        i = min(max(bisect.bisect_right(self.tops, y) - 1, 0), len(self.pages) - 1)
        return i, (x - self.left(i)) / self.s, (y - self.tops[i]) / self.s

    def word(self, i, x, y, near=True):
        """The word at a place, or the one a selection would take."""
        best, dist = None, 1e9
        for k, (x0, y0, x1, y1, _t, _l) in enumerate(self.words.get(i) or []):
            d = max(x0 - x, 0, x - x1) + 4 * max(y0 - y, 0, y - y1)
            if d < dist:
                best, dist = k, d
        return best if near or dist < 1 else None

    def picked(self):
        i, a, b = self.sel
        return (self.words.get(i) or [])[min(a, b):max(a, b) + 1]

    def mark_at(self, i, x, y):
        return next((m for m in reversed(self.marks) if m["page"] == i + 1 and any(a - 1 <= x <= c + 1 and b <= y <= d for a, b, c, d in m["rects"])), None)

    def press(self, x, y):
        if not self.pages:
            return
        i, px, py = self.at(x, y)
        k = self.word(i, px, py)
        self.start = (i, k) if k is not None else None
        if self.sel:
            self.sel = None
            self.area.queue_draw()

    def pull(self, x, y):
        if self.start:
            i, px, py = self.at(x, y)
            i0, a = self.start
            b = self.word(i0, px, py) if i == i0 else (len(self.words.get(i0) or [0]) - 1 if i > i0 else 0)
            self.sel = (i0, a, b)
            self.area.queue_draw()

    def release(self, x, y, click):
        if not self.pages:
            return
        if click:
            self.sel = None
            self.area.queue_draw()
            m = self.mark_at(*self.at(x, y))
            self.on_select(None, 0, [])
            if m:
                self.on_mark(m)
        elif self.sel:
            ws = self.picked()
            self.on_select(pdfs.joined(ws), self.sel[0] + 1, pdfs.lines(ws))

    def unselect(self):
        self.sel = None
        self.area.queue_draw()

    def hover(self, x, y):
        if not self.pages or abs(x - self.last[0]) + abs(y - self.last[1]) < 3:  # a dense page has thousands of words
            return
        self.last = (x, y)
        i, px, py = self.at(x, y)
        m = self.mark_at(i, px, py)
        self.area.set_tooltip_text((m.get("note") or None) if m else None)
        self.area.set_cursor_from_name("pointer" if m else "text" if self.word(i, px, py, False) is not None else None)


# ---------------------------------------------------------------------- table --
class TableView(Canvas):
    """A tables.Table. A click on a name sorts, its edge can be pulled. on_cell(row, column), on_column(c)."""
    ROW, HEAD, CHUNK, KEEP = 25, 32, 200, 12  # KEEP chunks of rows at most: a big table scrolled through took 150 MB

    def __init__(self):
        super().__init__()
        self.t, self.n, self.widths, self.chunks, self.asked, self.numeric = None, 0, [], collections.OrderedDict(), set(), set()
        self.cell = None  # (line in the file, column)
        self.cell_i = None  # the chosen cell's row in what is found
        self.edge = None
        self.fixed = 0  # columns that stay on the left
        self.on_cell = self.on_column = self.on_sort = lambda *_: None
        self.seen = 0  # what is asked for an older question is not shown

    def open(self, t, n, sample, numeric):
        self.t, self.n, self.numeric, self.cell = t, n, set(numeric), None
        lay = self.area.create_pango_layout("0")
        lay.set_font_description(self.font())
        self.char = lay.get_pixel_size()[0] or 8
        self.widths = []
        for i, name in enumerate(t.names):
            longest = max([len(tables.show(r[i + 1]).split("\n")[0]) for r in sample[:80]] or [0])
            self.widths.append(min(max(longest, min(len(name), 18), 4), 34) * self.char + 18)
        self.fixed = next((i + 1 for i, name in enumerate(t.names) if len(name) > 1 and i < 3), 1) if len(t.names) > 8 else 0
        if sum(self.widths[:self.fixed]) > 320:
            self.fixed = 0
        self.fresh(n)
        self.h.set_value(0)

    def fresh(self, n):
        """Another search or order: the rows anew."""
        self.n, self.chunks, self.asked, self.cell_i = n, collections.OrderedDict(), set(), None
        self.seen += 1
        self.refit()
        self.v.set_value(0)

    def font(self, bold=False):
        return Pango.FontDescription(f"{P.get('mono', 'monospace')} {'Bold ' if bold else ''}9.5")

    def size(self):
        return (sum(self.widths), self.HEAD + self.n * self.ROW) if self.t else (0, 0)

    def row(self, i):
        """Row i of what is found, or None while it is fetched."""
        c = i // self.CHUNK
        if c in self.chunks:
            self.chunks.move_to_end(c)
            got = self.chunks[c]
            return got[i % self.CHUNK] if i % self.CHUNK < len(got) else None
        if c not in self.asked:
            self.asked.add(c)
            t, seen = self.t, self.seen
            work(lambda: t.rows(c * self.CHUNK, self.CHUNK), lambda r, _e: seen == self.seen and self.keep(c, r or []))
        return None

    def keep(self, c, rows):
        self.chunks[c] = rows
        self.asked.discard(c)
        if self.cell and self.cell_i is None:  # sorted or searched anew: where the chosen row is now
            self.cell_i = next((c * self.CHUNK + k for k, r in enumerate(rows) if r[0] == self.cell[0]), None)
        while len(self.chunks) > self.KEEP:
            self.chunks.popitem(last=False)
        self.area.queue_draw()

    def columns(self, w):
        """What is seen: [(column, x, width)], the ones that stay last, so that they are drawn over the others."""
        off, x, out, keep, left = self.h.get_value(), 0, [], [], sum(self.widths[:self.fixed])
        for c, cw in enumerate(self.widths):
            if c < self.fixed:
                keep.append((c, x, cw))
            elif x - off + cw > left and x - off < w:
                out.append((c, x - off, cw))
            x += cw
        return out + keep

    def paint(self, cr, w, h):
        rgb(cr, "bg")
        cr.paint()
        if not self.t:
            return
        line, stripe, head = mix(P["bg"], P["fg"], 0.14), mix(P["bg"], P["fg"], 0.035), mix(P["bg"], P["fg"], 0.09)
        lay, top = PangoCairo.create_layout(cr), self.v.get_value()
        lay.set_ellipsize(Pango.EllipsizeMode.END)
        lay.set_single_paragraph_mode(True)
        cols = self.columns(w)
        first = int(top // self.ROW)
        rows = [(i, self.HEAD + i * self.ROW - top, self.row(i)) for i in range(first, min(self.n, int(first + h / self.ROW + 2)))]

        def put(s, x, y, cw, colour, right=False):
            lay.set_width(int((cw - 16) * Pango.SCALE))
            lay.set_alignment(Pango.Alignment.RIGHT if right else Pango.Alignment.LEFT)
            lay.set_text(s[:200], -1)
            rgb(cr, colour)
            cr.move_to(x + 8, y)
            PangoCairo.show_layout(cr, lay)

        for part in ([c for c in cols if c[0] >= self.fixed], [c for c in cols if c[0] < self.fixed]):
            if not part:
                continue
            x0, x1 = part[0][1], part[-1][1] + part[-1][2]
            cr.save()
            if part[0][0] >= self.fixed:
                cr.rectangle(sum(self.widths[:self.fixed]), 0, w, h)
            else:
                cr.rectangle(0, 0, x1 + 1, h)
            cr.clip()
            lay.set_font_description(self.font())
            for i, y, r in rows:
                chosen = r is not None and self.cell and r[0] == self.cell[0]
                rgb(cr, mix(P["bg"], P["acc"], 0.22) if chosen else stripe if i % 2 else "bg")
                cr.rectangle(x0, y, x1 - x0, self.ROW)
                cr.fill()
                for c, x, cw in part:
                    if chosen and c == self.cell[1]:
                        rgb(cr, "acc")
                        cr.set_line_width(1.5)
                        cr.rectangle(x + 1, y + 1, cw - 2, self.ROW - 2)
                        cr.stroke()
                    v = r[c + 1] if r is not None else None
                    if v is not None:
                        s = tables.show(v)
                        put(s, x, y + 4, cw, "warn" if isinstance(v, str) and "VERIFY" in v else "fg", c in self.numeric and not isinstance(v, str))
                    elif r is None:
                        put("…", x, y + 4, cw, "mute")
            rgb(cr, head)
            cr.rectangle(x0, 0, x1 - x0, self.HEAD)
            cr.fill()
            lay.set_font_description(self.font(True))
            for c, x, cw in part:
                put(self.t.names[c] + ("" if self.t.sort != c else "  ▼" if self.t.down else "  ▲"), x, 7, cw, "acc" if self.t.sort == c else "fg")
                rgb(cr, line)
                cr.set_line_width(1)
                cr.move_to(round(x + cw) - 0.5, 0)
                cr.line_to(round(x + cw) - 0.5, min(h, self.HEAD + self.n * self.ROW - top))
                cr.stroke()
            cr.restore()
        if not self.n:
            lay.set_font_description(self.font())
            put("nothing is like that", 8, self.HEAD + 12, 400, "mute")

    def col_at(self, x):
        return next(((c, cx, cw) for c, cx, cw in reversed(self.columns(self.area.get_width())) if cx <= x < cx + cw), None)

    def edge_at(self, x, y):
        if not self.t or y > self.HEAD:
            return None
        return next((c for c, cx, cw in reversed(self.columns(self.area.get_width())) if abs(cx + cw - x) < 5), None)

    def press(self, x, y):
        c = self.edge_at(x, y)
        self.edge = (c, x, self.widths[c]) if c is not None else None

    def pull(self, x, y):
        if self.edge:
            c, x0, w0 = self.edge
            self.widths[c] = max(30, w0 + x - x0)
            self.refit()

    def release(self, x, y, click):
        if self.edge or not click or not self.t:
            self.edge = None
            return
        got = self.col_at(x)
        if not got:
            return
        if y <= self.HEAD:
            t = self.t
            t.sort, t.down = (got[0], False) if t.sort != got[0] else (got[0], True) if not t.down else (None, False)
            self.fresh(self.n)
            self.on_column(got[0])
            return
        i = int((y - self.HEAD + self.v.get_value()) // self.ROW)
        r = self.row(i) if i < self.n else None
        if r:
            self.cell, self.cell_i = (r[0], got[0]), i
            self.area.queue_draw()
            self.on_cell(r, got[0])

    def hover(self, x, y):
        self.area.set_cursor_from_name("col-resize" if self.edge_at(x, y) is not None else "pointer" if y <= self.HEAD else None)
        got = self.col_at(x) if self.t else None
        tip = None
        if got and y <= self.HEAD:
            tip = f"{self.t.names[got[0]]}\nclick: sort"
        elif got:
            i = int((y - self.HEAD + self.v.get_value()) // self.ROW)
            r = self.row(i) if i < self.n else None
            s = tables.show(r[got[0] + 1]) if r else ""
            tip = s[:800] if len(s) * self.char > got[2] - 16 else None
        self.area.set_tooltip_text(tip)

    def step(self, rows, cols=0):
        """The arrow keys: the cell beside the chosen one."""
        if not self.t or not self.cell:
            return
        i = self.cell_i
        if i is None:
            return
        i, c = min(max(i + rows, 0), self.n - 1), min(max(self.cell[1] + cols, 0), len(self.widths) - 1)
        r = self.row(i)
        if r:
            self.cell, self.cell_i = (r[0], c), i
            y, x = i * self.ROW, sum(self.widths[:c])
            self.v.clamp_page(y, y + self.ROW + self.HEAD)
            if c >= self.fixed:
                self.h.clamp_page(x - sum(self.widths[:self.fixed]), x + self.widths[c])
            self.area.queue_draw()
            self.on_cell(r, c)
