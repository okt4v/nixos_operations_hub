"""The learn window's Books page: your school books (digi4school) with your marks and Claude's.

A mixin of learnapp.Window. Like the rest of the window it only runs `learn book ...`: the page as a PNG with its
marks (`learn book page <book> #<n> --json`), a changed kind of mark (`learn book mark <book> <n> <kind>` < JSON),
then `learn book sync` in the background. Marks are digi4school's own (page units: the SVG's pixels), so what you
draw here shows in the browser and the other way round. Claude's marks are a layer of their own."""

import json
import math
import os
import re
import subprocess
import time
import urllib.parse

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango, PangoCairo  # noqa: E402

from hubgtk import button, clear, hbox, label, tool, vbox  # noqa: E402

LEARN = tool("learn")
OPEN_NEXT = os.path.expanduser("~/.cache/learn/book-open.json")
COLORS = [("blue", "#0000ff"), ("red", "#e32c00"), ("green", "#058a1b"), ("black", "#000000"), ("yellow", "#ffff00")]
CLAUDE_COLORS = {"red": (0.89, 0.17, 0.0), "blue": (0.2, 0.2, 1.0), "green": (0.02, 0.54, 0.1), "orange": (0.95, 0.58, 0.0)}
TOOLS = [("view", "✋", "look and scroll; a click opens a note (Esc)"), ("pen", "✎", "pen (P)"),
         ("marker", "▌", "highlighter (H)"), ("box", "▭", "a box (B)"), ("text", "T", "text on the page (T)"),
         ("note", "🗒", "a sticky note (N)"), ("eraser", "⌫", "erase what you touch, yours or Claude's (E)")]
STAMPS = {"check": "✓", "times": "✗", "close": "✗", "question": "?", "exclamation": "!", "star": "★", "heart": "♥",
          "thumbs-up": "👍", "thumbs-o-up": "👍", "smile-o": "☺", "frown-o": "☹", "lightbulb-o": "💡", "flag": "⚑"}


def enc(s):  # encodeURIComponent, as digi4school's viewer writes text
    return urllib.parse.quote(s, safe="-_.!~*'()")


def px(v):
    try:
        return float(str(v).replace("px", ""))
    except ValueError:
        return 0.0


def css_rgb(c, default=(0, 0, 1)):
    c = (c or "").strip()
    m = re.match(r"rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)", c)
    if m:
        return tuple(float(m.group(i)) / 255 for i in (1, 2, 3))
    if re.match(r"#[0-9a-fA-F]{6}$", c):
        return tuple(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return default


def hex_to_css(h):
    r, g, b = (int(h[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgb({r}, {g}, {b})"


def parse_path(d):
    """An SVG path (M L H V C Q Z, absolute or relative, as Raphael writes them) -> [subpaths of points]."""
    toks = re.findall(r"[MmLlHhVvCcQqZzSsTt]|-?\d*\.?\d+(?:e-?\d+)?", d or "")
    subs, cur, x, y, i, cmd = [], [], 0.0, 0.0, 0, "M"
    while i < len(toks):
        t = toks[i]
        if t.isalpha():
            cmd = t
            i += 1
            if cmd in "Zz":
                if cur:
                    cur.append(cur[0])
                continue
        try:
            if cmd in "Mm":
                nx, ny = float(toks[i]), float(toks[i + 1])
                x, y = (x + nx, y + ny) if cmd == "m" else (nx, ny)
                if cur:
                    subs.append(cur)
                cur = [(x, y)]
                i += 2
                cmd = "l" if cmd == "m" else "L"
            elif cmd in "Ll":
                nx, ny = float(toks[i]), float(toks[i + 1])
                x, y = (x + nx, y + ny) if cmd == "l" else (nx, ny)
                cur.append((x, y))
                i += 2
            elif cmd in "Hh":
                x = x + float(toks[i]) if cmd == "h" else float(toks[i])
                cur.append((x, y))
                i += 1
            elif cmd in "Vv":
                y = y + float(toks[i]) if cmd == "v" else float(toks[i])
                cur.append((x, y))
                i += 1
            elif cmd in "CcSsQqTt":
                k = {"C": 6, "S": 4, "Q": 4, "T": 2}[cmd.upper()]
                vals = [float(v) for v in toks[i:i + k]]
                nx, ny = vals[-2], vals[-1]
                x, y = (x + nx, y + ny) if cmd.islower() else (nx, ny)
                cur.append((x, y))
                i += k
            else:
                i += 1
        except (IndexError, ValueError):
            break
    if cur:
        subs.append(cur)
    return subs


class BooksPage:
    """Mixed into the window: page_books builds it, load_books fills it."""

    # ----------------------------------------------------------------- build --
    def page_books(self):
        self.bk = {"key": None, "n": 1, "data": None, "pix": None, "zoom": 0, "tool": "view", "color": "#0000ff",
                   "drag": None, "undo": [], "show_mine": True, "show_claude": True, "books": [], "synced": set(),
                   "sync_timer": 0}
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, position=230, vexpand=True)
        left = vbox(6)
        self.bk_filter = Gtk.SearchEntry(placeholder_text="filter books")
        self.bk_filter.connect("search-changed", lambda *_: self.fill_book_list())
        left.append(self.bk_filter)
        self.bk_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.bk_list.connect("row-activated", lambda _lb, row: self.open_book(row.key))
        sc = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        sc.set_child(self.bk_list)
        left.append(sc)
        lb = hbox(6)
        lb.append(button("sign in", lambda: self.bk_run(["book", "login"], "sign in in the terminal window…", self.load_books),
                         "your digi4school login (kept encrypted)"))
        lb.append(button("refresh", lambda: self.bk_run(["book", "list", "--refresh"], "fetching your shelf…", self.load_books),
                         "new books from digi4school"))
        left.append(lb)
        paned.set_start_child(left)

        right = vbox(6)
        bar = hbox(6)
        self.bk_title = label("pick a book", "b", hexpand=True)
        self.bk_title.set_ellipsize(Pango.EllipsizeMode.END)
        bar.append(self.bk_title)
        bar.append(button("◀", lambda: self.book_page(self.bk["n"] - 1), "previous page (←, PgUp)"))
        self.bk_entry = Gtk.Entry(width_chars=5, max_width_chars=5, tooltip_text="the page as printed in the book (#12: the file's 12th page)")
        self.bk_entry.connect("activate", lambda e: self.goto_label(e.get_text()))
        bar.append(self.bk_entry)
        self.bk_of = label("", "dim")
        bar.append(self.bk_of)
        bar.append(button("▶", lambda: self.book_page(self.bk["n"] + 1), "next page (→, PgDn)"))
        bar.append(button("−", lambda: self.book_zoom(1 / 1.2), "smaller (Ctrl −)"))
        bar.append(button("⤢", lambda: self.book_zoom(0), "fit the width"))
        bar.append(button("+", lambda: self.book_zoom(1.2), "bigger (Ctrl +)"))
        self.bk_audio = Gtk.MenuButton(label="♪", tooltip_text="the book's audio tracks", visible=False)
        bar.append(self.bk_audio)
        right.append(bar)

        tools = hbox(4)
        self.bk_tool_buttons = {}
        group = None
        for tid, glyph, tip in TOOLS:
            tb = Gtk.ToggleButton(label=glyph, tooltip_text=tip)
            if group:
                tb.set_group(group)
            group = group or tb
            tb.connect("toggled", lambda b, t=tid: b.get_active() and self.set_tool(t))
            self.bk_tool_buttons[tid] = tb
            tools.append(tb)
        self.bk_tool_buttons["view"].set_active(True)
        tools.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        cgroup = None
        for name, hx in COLORS:
            cb = Gtk.ToggleButton(tooltip_text=name)
            da = Gtk.DrawingArea(content_width=14, content_height=14)
            da.set_draw_func(lambda _a, cr, w, h, hx=hx: (cr.set_source_rgb(*css_rgb(hx)), cr.arc(w / 2, h / 2, 6, 0, 2 * math.pi), cr.fill()))
            cb.set_child(da)
            if cgroup:
                cb.set_group(cgroup)
            cgroup = cgroup or cb
            cb.connect("toggled", lambda b, hx=hx: b.get_active() and self.bk.update(color=hx))
            tools.append(cb)
        tools.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        self.bk_mine = Gtk.CheckButton(label="mine", active=True, tooltip_text="your marks (also in digi4school)")
        self.bk_mine.connect("toggled", lambda b: (self.bk.update(show_mine=b.get_active()), self.bk_canvas.queue_draw()))
        tools.append(self.bk_mine)
        self.bk_claude = Gtk.CheckButton(label="Claude", active=True, tooltip_text="Claude's marks (only here)")
        self.bk_claude.connect("toggled", lambda b: (self.bk.update(show_claude=b.get_active()), self.bk_canvas.queue_draw()))
        tools.append(self.bk_claude)
        tools.append(button("undo", self.book_undo, "undo the last change on this page (Ctrl+Z)"))
        tools.append(button("✕ Claude", self.clear_claude, "take Claude's marks off this page"))
        tools.append(Gtk.Box(hexpand=True))
        self.bk_sync = button("sync", lambda: self.book_sync(True), "swap marks with digi4school now (it also happens by itself)")
        tools.append(self.bk_sync)
        right.append(tools)

        body = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, vexpand=True, resize_end_child=False, shrink_end_child=False)
        self.bk_scroll = Gtk.ScrolledWindow(hexpand=True, vexpand=True)
        self.bk_canvas = Gtk.DrawingArea()
        self.bk_canvas.set_draw_func(self.draw_book)
        drag = Gtk.GestureDrag(button=1)
        drag.connect("drag-begin", self.book_drag_begin)
        drag.connect("drag-update", self.book_drag_update)
        drag.connect("drag-end", self.book_drag_end)
        self.bk_canvas.add_controller(drag)
        self.bk_scroll.set_child(self.bk_canvas)
        body.set_start_child(self.bk_scroll)

        side = vbox(6)
        side.set_size_request(270, -1)
        side.append(label("ask Claude about this page", "b"))
        self.bk_q = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR)
        self.bk_q.set_size_request(-1, 80)
        for s_ in ("top", "bottom", "left", "right"):
            getattr(self.bk_q, f"set_{s_}_margin")(8)
        self.bk_q.add_css_class("editor")
        side.append(self.bk_q)
        qb = hbox(6)
        qb.append(button("ask", lambda: self.book_ask(False), "Claude reads the page and your marks (Ctrl+Enter)", "go"))
        qb.append(button("+ mark", lambda: self.book_ask(True), "Claude also marks the page: boxes, circles, arrows, notes"))
        qb.append(self.book_cards_button())
        side.append(qb)
        self.bk_answer = label("", wrap=True)
        self.bk_answer.set_selectable(True)
        self.bk_answer.set_valign(Gtk.Align.START)
        asc = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        asc.set_child(self.bk_answer)
        side.append(asc)
        body.set_end_child(side)
        right.append(body)
        paned.set_end_child(right)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self.book_key)
        paned.add_controller(keys)
        return paned

    def book_cards_button(self):
        mb = Gtk.MenuButton(label="cards…", tooltip_text="flashcards from this page (or several) into a topic")
        pop = Gtk.Popover()
        b = vbox(6)
        for s_ in ("top", "bottom", "start", "end"):
            getattr(b, f"set_margin_{s_}")(8)
        pages = Gtk.Entry(placeholder_text="pages: 43 or 43-45")
        where = Gtk.Entry(placeholder_text="subject/topic, e.g. mathe/ableitungsregeln")
        b.append(label("cards from the book", "b"))
        b.append(pages)
        b.append(where)

        def show(*_):
            d = self.bk["data"] or {}
            pages.set_text(d.get("label", ""))
            if not where.get_text():
                where.set_text((d.get("subject") or "") + "/")

        def go():
            if not self.bk["key"] or "/" not in where.get_text().strip("/"):
                return self.say("pages and a subject/topic")
            pop.popdown()
            self.bk_run(["book", "cards", self.bk["key"], *pages.get_text().split(), where.get_text().strip()],
                        "Claude is making cards from the page…")

        b.append(button("make cards", go, None, "go"))
        pop.set_child(b)
        pop.connect("show", show)
        mb.set_popover(pop)
        return mb

    # ------------------------------------------------------------------ data --
    def bk_run(self, args, msg, then=None):
        self.say(msg)
        proc = Gio.Subprocess.new([LEARN, *args], Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE)

        def fin(p, res):
            _ok, out, err = p.communicate_utf8_finish(res)
            text = ((out if p.get_successful() else err) or "").strip()
            self.say(text.splitlines()[-1][:220] if text else "done")
            if then:
                then()

        proc.communicate_utf8_async(None, None, fin)

    def bk_json(self, args, done):
        proc = Gio.Subprocess.new([LEARN, *args, "--json"], Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE)

        def fin(p, res):
            _ok, out, err = p.communicate_utf8_finish(res)
            try:
                done(json.loads(out))
            except ValueError:
                self.say((err or out or "learn did not answer").strip().splitlines()[-1][:220] if (err or out) else "learn did not answer")
                done(None)

        proc.communicate_utf8_async(None, None, fin)

    def load_books(self):
        def got(books):
            self.bk["books"] = books or []
            self.fill_book_list()
            try:
                with open(OPEN_NEXT) as f:
                    nxt = json.load(f)
                os.unlink(OPEN_NEXT)
                self.open_book(nxt["key"], nxt.get("n") or None)
            except (OSError, ValueError, KeyError):
                if self.bk["key"] is None and self.bk["books"]:
                    last = self.bk_last()
                    if last:
                        self.open_book(last[0], last[1])

        self.bk_json(["book", "list"], got)

    def bk_last(self):
        try:
            with open(os.path.expanduser("~/.cache/learn/book-last.json")) as f:
                d = json.load(f)
            return d["key"], d["n"]
        except (OSError, ValueError, KeyError):
            return None

    def fill_book_list(self):
        clear(self.bk_list)
        q = self.bk_filter.get_text().lower()
        year = None
        for b in self.bk["books"]:
            if q and q not in (b["title"] + b["key"] + (b.get("subject") or "")).lower():
                continue
            if b.get("year") != year and not q:
                year = b.get("year")
                hdr = Gtk.ListBoxRow(selectable=False, activatable=False)
                hdr.set_child(label(f"school year {year}/{int(year) + 1 - 2000}" if year else "other", "section"))
                self.bk_list.append(hdr)
            row = Gtk.ListBoxRow()
            row.key = b["key"]
            box = vbox(0)
            t = label(b["title"], "b" if b["key"] == self.bk["key"] else "")
            t.set_ellipsize(Pango.EllipsizeMode.END)
            box.append(t)
            box.append(label(" · ".join(x for x in (b.get("subject"), "web" if b.get("kind") == "web" else "",
                                                   f"{b['pages']} pages" if b.get("pages") else "") if x), "dim"))
            row.set_child(box)
            self.bk_list.append(row)

    def open_book(self, key, n=None):
        b = next((x for x in self.bk["books"] if x["key"] == key), None)
        if b and b.get("kind") == "web":
            subprocess.Popen(["xdg-open", b["url"]], start_new_session=True)
            return self.say(f"{b['title']} opens in the browser")
        self.bk.update(key=key, undo=[])
        self.fill_book_list()
        self.book_page(n or 1, first=True)
        if key not in self.bk["synced"]:
            self.bk["synced"].add(key)
            self.book_sync(False)

    def book_page(self, n, first=False):
        if not self.bk["key"]:
            return
        pages = (self.bk["data"] or {}).get("pages") if not first else None
        if pages and not 1 <= n <= pages:
            return
        self.say("loading the page…")
        key = self.bk["key"]

        def got(d):
            if not d or key != self.bk["key"]:
                return
            self.bk["data"] = d
            self.bk["n"] = d["n"]
            self.bk["undo"] = []
            self.bk["pix"] = GdkPixbuf.Pixbuf.new_from_file(d["png"])
            self.bk_title.set_text(d["title"])
            self.bk_entry.set_text(d["label"])
            self.bk_of.set_text(f"#{d['n']} of {d['pages']}")
            self.set_audio(d)
            self.book_zoom(None)
            self.say("")
            with open(os.path.expanduser("~/.cache/learn/book-last.json"), "w") as f:
                json.dump({"key": key, "n": d["n"]}, f)
            if d["n"] + 1 <= d["pages"]:  # the next page ready before you turn to it
                Gio.Subprocess.new([LEARN, "book", "page", key, f"#{d['n'] + 1}"],
                                   Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE)

        self.bk_json(["book", "page", key, f"#{n}"], got)

    def goto_label(self, text):
        if not self.bk["key"] or not text.strip():
            return
        self.bk_json(["book", "page", self.bk["key"], text.strip()], lambda d: d and self.book_page(d["n"]))

    def reload_marks(self):
        if self.bk["key"] and self.bk["data"]:
            key, n = self.bk["key"], self.bk["n"]

            def got(d):
                if d and key == self.bk["key"] and n == self.bk["n"]:
                    self.bk["data"]["marks"] = d["marks"]
                    self.bk_canvas.queue_draw()

            self.bk_json(["book", "page", key, f"#{n}"], got)

    def set_audio(self, d):
        b = next((x for x in self.bk["books"] if x["key"] == self.bk["key"]), {})
        self.bk_audio.set_visible(bool(b.get("audio")))
        if not b.get("audio"):
            return

        def build(*_):
            p = subprocess.run([LEARN, "book", "audio", self.bk["key"]], capture_output=True, text=True)
            box = vbox(2)
            for ln in p.stdout.splitlines()[:200]:
                m = re.match(r"\s*(\d+)\s+(.*)", ln)
                if m:
                    box.append(button(m.group(2)[:60], lambda i=m.group(1): (pop.popdown(), self.bk_run(["book", "audio", self.bk["key"], i], "loading the track…")), None))
            sc = Gtk.ScrolledWindow(min_content_height=300, max_content_height=500, propagate_natural_height=True)
            sc.set_child(box)
            pop.set_child(sc)

        pop = Gtk.Popover()
        pop.connect("show", build)
        self.bk_audio.set_popover(pop)

    def book_sync(self, loud):
        if not self.bk["key"]:
            return
        self.bk_sync.set_label("syncing…")
        key = self.bk["key"]

        def done(_d):
            self.bk_sync.set_label("synced " + time.strftime("%H:%M"))
            if key == self.bk["key"]:
                self.reload_marks()
            if loud:
                self.say("marks swapped with digi4school")

        self.bk_json(["book", "sync", key], done)

    def sync_soon(self):
        if self.bk["sync_timer"]:
            GLib.source_remove(self.bk["sync_timer"])

        def fire():
            self.bk["sync_timer"] = 0
            self.book_sync(False)
            return False

        self.bk["sync_timer"] = GLib.timeout_add_seconds(3, fire)
        self.bk_sync.set_label("sync ·")

    # ---------------------------------------------------------------- marks --
    def marks_of(self, kind):
        return ((self.bk["data"] or {}).get("marks") or {}).setdefault(kind, [])

    def save_kind(self, kind, items, undo=True):
        if undo:
            self.bk["undo"].append((kind, json.loads(json.dumps(self.marks_of(kind)))))
        self.bk["data"]["marks"][kind] = items
        clean = [{k: v for k, v in x.items() if k != "plain"} for x in items]
        p = subprocess.run([LEARN, "book", "mark", self.bk["key"], str(self.bk["n"]), kind],
                           input=json.dumps(clean, ensure_ascii=False), capture_output=True, text=True)
        if p.returncode != 0:
            self.say(p.stderr.strip()[:200])
        self.bk_canvas.queue_draw()
        if kind != "claude":
            self.sync_soon()

    def book_undo(self):
        if self.bk["undo"]:
            kind, items = self.bk["undo"].pop()
            self.save_kind(kind, items, undo=False)

    def clear_claude(self):
        if self.marks_of("claude"):
            self.save_kind("claude", [])

    # ---------------------------------------------------------------- zoom --
    def book_zoom(self, factor):
        d = self.bk["data"]
        if not d:
            return
        if factor == 0 or (factor is None and not self.bk["zoom"]):
            avail = self.bk_scroll.get_width() or 900
            self.bk["zoom"] = max(0.3, (avail - 24) / d["w"])
        elif factor:
            self.bk["zoom"] = min(4.0, max(0.25, self.bk["zoom"] * factor))
        z = self.bk["zoom"]
        self.bk_canvas.set_content_width(int(d["w"] * z))
        self.bk_canvas.set_content_height(int(d["h"] * z))
        self.bk_canvas.queue_draw()

    def to_page(self, x, y):
        z = self.bk["zoom"] or 1
        return x / z, y / z

    # ----------------------------------------------------------------- draw --
    def draw_book(self, _a, cr, w, h):
        d, pix = self.bk["data"], self.bk["pix"]
        if not d or not pix:
            cr.set_source_rgb(0.5, 0.5, 0.5)
            cr.move_to(20, 30)
            cr.show_text("pick a book on the left (learn book login first, once)")
            return
        z = self.bk["zoom"]
        cr.save()
        cr.scale(d["w"] * z / pix.get_width(), d["h"] * z / pix.get_height())
        Gdk.cairo_set_source_pixbuf(cr, pix, 0, 0)
        cr.paint()
        cr.restore()
        cr.save()
        cr.scale(z, z)
        m = d.get("marks") or {}
        if self.bk["show_mine"]:
            for s in m.get("sketch") or []:
                self.draw_stroke(cr, s)
            for t in m.get("text") or []:
                self.draw_text(cr, t)
            for st in m.get("stamps") or []:
                cr.set_source_rgb(*css_rgb(st.get("color")))
                self.pango_at(cr, STAMPS.get(st.get("stamp", ""), "●"), px(st.get("left")), px(st.get("top")), px(st.get("size")) or 20)
            for nt in m.get("notes") or []:
                self.draw_note(cr, nt)
        if self.bk["show_claude"]:
            for c in m.get("claude") or []:
                self.draw_claude(cr, c)
        dr = self.bk["drag"]
        if dr and dr.get("pts") and self.bk["tool"] in ("pen", "marker"):
            self.draw_stroke(cr, self.stroke_of(dr["pts"]))
        elif dr and self.bk["tool"] == "box" and dr.get("end"):
            self.draw_stroke(cr, self.box_of(dr["start"], dr["end"]))
        cr.restore()

    def draw_stroke(self, cr, s):
        cr.set_source_rgba(*css_rgb(s.get("stroke")), float(s.get("stroke-opacity", 1) or 1))
        cr.set_line_width(float(s.get("stroke-width", 2) or 2))
        cr.set_line_cap(1)
        cr.set_line_join(1)
        for sub in parse_path(s.get("path", "")):
            cr.move_to(*sub[0])
            for p in sub[1:]:
                cr.line_to(*p)
            if len(sub) == 1:
                cr.line_to(sub[0][0] + 0.1, sub[0][1])
        cr.stroke()

    def pango_at(self, cr, text, x, y, size, family="Klee One", width=None):
        lay = PangoCairo.create_layout(cr)
        fd = Pango.FontDescription.from_string(family)
        fd.set_absolute_size(size * Pango.SCALE)
        lay.set_font_description(fd)
        if width:
            lay.set_width(int(width * Pango.SCALE))
            lay.set_wrap(Pango.WrapMode.WORD_CHAR)
        lay.set_text(text, -1)
        cr.move_to(x, y)
        PangoCairo.show_layout(cr, lay)
        return lay.get_pixel_extents()[1]

    def draw_text(self, cr, t):
        """A text box in its font (Klee One, installed by modules/desktop.nix): its line height is the browser's."""
        cr.set_source_rgb(*css_rgb(t.get("color")))
        self.pango_at(cr, t.get("plain") or "", px(t.get("left")), px(t.get("top")), px(t.get("size")) or 15, t.get("font-family") or "Klee One")

    def draw_note(self, cr, nt):
        x, y = px(nt.get("left")), px(nt.get("top"))
        cr.set_source_rgb(*css_rgb(nt.get("color"), (1, 1, 0)))
        cr.rectangle(x, y, 22, 22)
        cr.fill_preserve()
        cr.set_source_rgba(0, 0, 0, 0.5)
        cr.set_line_width(1)
        cr.stroke()
        cr.set_source_rgb(0.2, 0.2, 0.2)
        self.pango_at(cr, "✎", x + 4, y + 2, 15, "sans")
        if nt.get("open") == "true" or nt.get("_show"):
            tw = px(nt.get("tWidth")) or 200
            cr.set_source_rgba(*css_rgb(nt.get("color"), (1, 1, 0.6)), 0.96)
            lay_h = max(px(nt.get("tHeight")) or 60, 40)
            cr.rectangle(x + 26, y, tw, lay_h)
            cr.fill()
            cr.set_source_rgb(0.1, 0.1, 0.1)
            self.pango_at(cr, nt.get("plain") or "", x + 32, y + 4, 13, "sans", tw - 12)

    def draw_claude(self, cr, c):
        col = CLAUDE_COLORS.get(c.get("color"), CLAUDE_COLORS["red"])
        x, y, w, h = (float(c.get(k) or 0) for k in ("x", "y", "w", "h"))
        kind = c.get("kind", "box")
        cr.set_source_rgba(*col, 0.9)
        cr.set_line_width(2.5)
        cr.set_dash([6, 3] if kind == "box" else [])
        if kind == "box":
            cr.rectangle(x - 2, y - 2, w + 4, h + 4)
            cr.stroke()
        elif kind == "circle":
            cr.save()
            cr.translate(x + w / 2, y + h / 2)
            cr.scale(max(w / 2 + 4, 1), max(h / 2 + 4, 1))
            cr.arc(0, 0, 1, 0, 2 * math.pi)
            cr.restore()
            cr.stroke()
        elif kind == "underline":
            cr.move_to(x, y + h + 2)
            cr.line_to(x + w, y + h + 2)
            cr.stroke()
        elif kind == "highlight":
            cr.set_source_rgba(*col, 0.25)
            cr.rectangle(x, y, w, h)
            cr.fill()
        elif kind == "arrow":
            x2, y2 = x + w, y + h
            cr.move_to(x, y)
            cr.line_to(x2, y2)
            cr.stroke()
            a = math.atan2(y2 - y, x2 - x)
            for da in (2.6, -2.6):
                cr.move_to(x2, y2)
                cr.line_to(x2 + 12 * math.cos(a + da), y2 + 12 * math.sin(a + da))
            cr.stroke()
        cr.set_dash([])
        if c.get("text") and kind in ("note", "arrow", "box", "circle", "highlight", "underline"):
            tx, ty = (x, y) if kind == "note" else (x + w + 6, y) if kind != "arrow" else (x - 4, y - 18)
            lay = PangoCairo.create_layout(cr)
            fd = Pango.FontDescription.from_string("sans")
            fd.set_absolute_size(13 * Pango.SCALE)
            lay.set_font_description(fd)
            lay.set_width(int(220 * Pango.SCALE))
            lay.set_wrap(Pango.WrapMode.WORD_CHAR)
            lay.set_text(c["text"], -1)
            ext = lay.get_pixel_extents()[1]
            cr.set_source_rgba(1, 1, 1, 0.92)
            cr.rectangle(tx - 3, ty - 2, ext.width + 6, ext.height + 4)
            cr.fill()
            cr.set_source_rgba(*col, 1)
            cr.rectangle(tx - 3, ty - 2, ext.width + 6, ext.height + 4)
            cr.set_line_width(1)
            cr.stroke()
            cr.move_to(tx, ty)
            PangoCairo.show_layout(cr, lay)

    # ---------------------------------------------------------------- tools --
    def set_tool(self, t):
        self.bk["tool"] = t
        if t == "marker" and self.bk["color"] in ("#0000ff", "#000000"):
            self.bk["color"] = "#ffff00"
        if hasattr(self, "bk_canvas"):
            self.bk_canvas.set_cursor(Gdk.Cursor.new_from_name("default" if t == "view" else "crosshair"))

    def stroke_of(self, pts):
        marker = self.bk["tool"] == "marker"
        path = "M" + "L".join(f"{x:.2f},{y:.2f}" for x, y in pts)
        return {"type": "path", "fill": "none", "stroke": self.bk["color"], "path": path,
                "stroke-opacity": 0.4 if marker else 1, "stroke-width": 15 if marker else 2,
                "stroke-linecap": "round", "stroke-linejoin": "round", "transform": []}

    def box_of(self, a, b):
        (x0, y0), (x1, y1) = a, b
        return {"type": "path", "fill": "none", "stroke": self.bk["color"],
                "path": f"M{x0:.2f},{y0:.2f}L{x1:.2f},{y0:.2f}L{x1:.2f},{y1:.2f}L{x0:.2f},{y1:.2f}L{x0:.2f},{y0:.2f}",
                "stroke-opacity": 1, "stroke-width": 2, "stroke-linecap": "round", "stroke-linejoin": "round", "transform": []}

    def book_drag_begin(self, g, x, y):
        if not self.bk["data"]:
            return
        p = self.to_page(x, y)
        self.bk["drag"] = {"start": p, "pts": [p], "end": None}
        if self.bk["tool"] == "eraser":
            self.erase_at(p)

    def book_drag_update(self, g, dx, dy):
        dr = self.bk["drag"]
        if not dr:
            return
        ok, sx, sy = g.get_start_point()
        p = self.to_page(sx + dx, sy + dy)
        dr["end"] = p
        if self.bk["tool"] in ("pen", "marker"):
            lx, ly = dr["pts"][-1]
            if abs(p[0] - lx) + abs(p[1] - ly) > 1.2:
                dr["pts"].append(p)
        elif self.bk["tool"] == "eraser":
            self.erase_at(p)
        self.bk_canvas.queue_draw()

    def book_drag_end(self, g, dx, dy):
        dr, self.bk["drag"] = self.bk["drag"], None
        if not dr or not self.bk["data"]:
            return
        t = self.bk["tool"]
        moved = abs(dx) + abs(dy) > 3
        if t in ("pen", "marker") and len(dr["pts"]) > 1:
            self.save_kind("sketch", self.marks_of("sketch") + [self.stroke_of(dr["pts"])])
        elif t == "box" and moved and dr.get("end"):
            self.save_kind("sketch", self.marks_of("sketch") + [self.box_of(dr["start"], dr["end"])])
        elif t in ("text", "note") and not moved:
            self.ask_text(t, dr["start"])
        elif t == "view" and not moved:
            self.toggle_note(dr["start"])
        self.bk_canvas.queue_draw()

    def toggle_note(self, p):
        for nt in self.marks_of("notes"):
            x, y = px(nt.get("left")), px(nt.get("top"))
            if x <= p[0] <= x + 22 and y <= p[1] <= y + 22:
                nt["_show"] = not nt.get("_show") and nt.get("open") != "true"
                self.bk_canvas.queue_draw()
                return

    def erase_at(self, p):
        x, y = p
        r = 8
        hit = False
        sk = self.marks_of("sketch")
        keep = [s for s in sk if not any(abs(px_ - x) < r and abs(py_ - y) < r for sub in parse_path(s.get("path", "")) for px_, py_ in sub)]
        if len(keep) != len(sk):
            self.save_kind("sketch", keep)
            hit = True
        for kind, wbox, hbox_ in (("text", 140, 24), ("notes", 22, 22), ("stamps", 24, 24)):
            items = self.marks_of(kind)
            keep = [t for t in items if not (px(t.get("left")) - 4 <= x <= px(t.get("left")) + wbox and px(t.get("top")) - 4 <= y <= px(t.get("top")) + hbox_)]
            if len(keep) != len(items):
                self.save_kind(kind, keep)
                hit = True
        cl = self.marks_of("claude")
        keep = [c for c in cl if not (float(c.get("x") or 0) - r <= x <= float(c.get("x") or 0) + abs(float(c.get("w") or 0)) + r
                                      and float(c.get("y") or 0) - r <= y <= float(c.get("y") or 0) + abs(float(c.get("h") or 0)) + r)]
        if len(keep) != len(cl):
            self.save_kind("claude", keep)
            hit = True
        return hit

    def ask_text(self, kind, p):
        pop = Gtk.Popover()
        pop.set_parent(self.bk_canvas)
        z = self.bk["zoom"]
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(p[0] * z), int(p[1] * z), 1, 1
        pop.set_pointing_to(rect)
        b = vbox(6)
        for s_ in ("top", "bottom", "start", "end"):
            getattr(b, f"set_margin_{s_}")(8)
        tv = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR)
        tv.set_size_request(260, 80)
        b.append(label("a note (only you see it, here and in digi4school)" if kind == "note" else "text on the page", "dim"))
        b.append(tv)

        def add():
            buf = tv.get_buffer()
            text = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False).strip()
            pop.popdown()
            if not text:
                return
            html = "<br>".join(GLib.markup_escape_text(ln) for ln in text.split("\n"))
            item = {"left": f"{p[0]:.3f}px", "top": f"{p[1]:.3f}px", "text": enc(html), "plain": text}
            if kind == "text":
                item.update(size="15px", color=hex_to_css(self.bk["color"] if self.bk["color"] != "#ffff00" else "#0000ff"))
                item["font-family"] = "Klee One"
                self.save_kind("text", self.marks_of("text") + [item])
            else:
                item.update(open="false", color="rgb(255, 255, 0)", tWidth="220px", tHeight="120px")
                self.save_kind("notes", self.marks_of("notes") + [item])

        b.append(button("add", add, None, "go"))
        pop.set_child(b)
        pop.connect("closed", lambda *_: GLib.idle_add(pop.unparent))
        pop.popup()
        tv.grab_focus()

    # ------------------------------------------------------------------ ask --
    def book_ask(self, draw):
        if not self.bk["data"]:
            return self.say("open a page first")
        buf = self.bk_q.get_buffer()
        q = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False).strip()
        if not q:
            return self.say("write a question (e.g. 'Erklär mir 2.91' or 'mark what matters for the test')")
        key, n = self.bk["key"], self.bk["n"]
        self.bk_answer.set_text("Claude is reading the page…")

        def got(d):
            if not d:
                return self.bk_answer.set_text("no answer (see the status line)")
            self.bk_answer.set_text(d.get("answer", ""))
            if d.get("marks") and key == self.bk["key"] and n == self.bk["n"]:
                self.bk_claude.set_active(True)
                self.reload_marks()

        self.bk_json(["book", "ask", key, f"#{n}", q] + (["--draw"] if draw else []), got)

    # ----------------------------------------------------------------- keys --
    def book_key(self, _c, kv, _code, state):
        ctrl = state & Gdk.ModifierType.CONTROL_MASK
        if isinstance(self.get_focus(), (Gtk.Text, Gtk.TextView, Gtk.Entry)):
            if ctrl and kv == Gdk.KEY_Return and self.get_focus() is self.bk_q:
                self.book_ask(False)
                return True
            return False
        if kv in (Gdk.KEY_Right, Gdk.KEY_Page_Down):
            self.book_page(self.bk["n"] + 1)
        elif kv in (Gdk.KEY_Left, Gdk.KEY_Page_Up):
            self.book_page(self.bk["n"] - 1)
        elif ctrl and kv == Gdk.KEY_z:
            self.book_undo()
        elif ctrl and kv in (Gdk.KEY_plus, Gdk.KEY_equal):
            self.book_zoom(1.2)
        elif ctrl and kv == Gdk.KEY_minus:
            self.book_zoom(1 / 1.2)
        elif not ctrl and kv in (Gdk.KEY_p, Gdk.KEY_h, Gdk.KEY_b, Gdk.KEY_t, Gdk.KEY_n, Gdk.KEY_e, Gdk.KEY_v):
            t = {Gdk.KEY_p: "pen", Gdk.KEY_h: "marker", Gdk.KEY_b: "box", Gdk.KEY_t: "text", Gdk.KEY_n: "note",
                 Gdk.KEY_e: "eraser", Gdk.KEY_v: "view"}[kv]
            self.bk_tool_buttons[t].set_active(True)
        else:
            return False
        return True
