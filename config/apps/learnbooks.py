"""The learn window's Books page: your school books (digi4school) with your marks and Claude's.

A mixin of learnapp.Window. Like the rest of the window it only runs `learn book ...`: the page as a PNG with its
marks (`learn book page <book> #<n> --json`), a changed kind of mark (`learn book mark <book> <n> <kind>` < JSON),
then `learn book sync` in the background; contents, covers and page thumbnails come from `learn book toc|covers|thumbs`.
Marks are digi4school's own (page units: the SVG's pixels), so what you draw here shows in the browser and the
other way round. Claude's marks are a layer of their own.

Layout: the page in the middle gets the room. Beside it two panels that fold away (Ctrl+B: books, contents and
page thumbnails; C: Claude), a floating palette of tools on the page, and F for focus (the page alone).

Two modes (Ctrl+E): reading, where nothing you do changes a page, and editing, with the pen and the other tools. Every
change goes through save_kind, which refuses while reading. Claude marks a page only when you ask it to, in both.
Claude sees all pages on screen (`slots`); the conversation belongs to the book and is kept by `learn book ask --chat`."""

import json
import math
import os
import re
import signal
import subprocess
import threading
import time
import urllib.parse

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango, PangoCairo  # noqa: E402

from hubgtk import button, clear, hbox, in_thread, label, tool, vbox  # noqa: E402
from hubicons import ibutton, icon, imenu, itoggle, set_icon, set_text  # noqa: E402
from learnkit import learn_json, set_rich  # noqa: E402

LEARN = tool("learn")
OPEN_NEXT = os.path.expanduser("~/.cache/learn/book-open.json")
UI_STATE = os.path.expanduser("~/.cache/learn/books-ui.json")
LAST = os.path.expanduser("~/.cache/learn/book-last.json")
NOTE_COLORS = ["#ffffaf", "#ffff00", "#ffba9f", "#ff8faa", "#fdafff", "#dcaaff", "#c1c1ff", "#d7fc9a", "#d9d9d9"]  # digi4school's
COLORS = [("blue", "#0000ff"), ("red", "#e32c00"), ("green", "#058a1b"), ("black", "#000000"), ("orange", "#f39500"),
          ("violet", "#9642fc"), ("yellow", "#ffff00"), ("pink", "#ff8faa")]
WIDTHS = [("fine", 1.5), ("normal", 2.5), ("bold", 5)]
CLAUDE_COLORS = {"red": (0.89, 0.17, 0.0), "blue": (0.2, 0.2, 1.0), "green": (0.02, 0.54, 0.1), "orange": (0.95, 0.58, 0.0)}
GAP = 16  # page units between the two pages of a spread
TOOLS = [("view", "pointer", "Look: drag moves the page; a click opens a note (editing: drag moves notes and texts, a click edits them)", "V"),
         ("ask", "askarea", "Ask Claude about a part of the page: drag a box around it", "A"), ("pen", "pen", "Pen", "P"),
         ("marker", "marker", "Highlighter", "H"), ("box", "box", "Box", "B"), ("text", "text", "Text on the page (a click on one edits it)", "T"),
         ("note", "note", "Sticky note (a click on one edits it)", "N"), ("eraser", "eraser", "Eraser: yours and Claude's", "E")]
READ_TOOLS = ("view", "ask")  # the ones that change nothing
STAMPS = {"check": "✓", "times": "✗", "close": "✗", "question": "?", "exclamation": "!", "star": "★", "heart": "♥",
          "thumbs-up": "👍", "thumbs-o-up": "👍", "smile-o": "☺", "frown-o": "☹", "lightbulb-o": "💡", "flag": "⚑"}
# button, question ({on}/{the}: one page or the two of the spread), marks on the page? (None: you write the rest)
CHIPS = {"de": [("Erklär {the}", "Erklär mir das Wichtigste {on}, kurz.", False),
                ("Hinweis zu …", "Gib mir nur einen Hinweis zu Aufgabe ", None),
                ("Prüf meine Lösung", "Prüf meine Lösung zu Aufgabe : ", None),
                ("Markier das Wichtige", "Markier, was {on} für den Test wichtig ist.", True),
                ("Fasse zusammen", "Fasse {the} in 5 Punkten zusammen.", False),
                ("Frag mich ab", "Frag mich {on} ab: eine Frage nach der anderen, warte auf meine Antwort und sag, was fehlt.", False)],
         "en": [("Explain {the}", "Explain the most important things {on}, briefly.", False),
                ("Hint for …", "Just give me a hint for exercise ", None),
                ("Check my answer", "Check my answer to exercise : ", None),
                ("Mark what matters", "Mark what {on} matters for the test.", True),
                ("Summarise", "Summarise {the} in 5 points.", False),
                ("Quiz me", "Quiz me {on}: one question at a time, wait for my answer and say what is missing.", False)]}
CHIP_WORDS = {("de", False): {"on": "auf dieser Seite", "the": "die Seite"}, ("de", True): {"on": "auf diesen beiden Seiten", "the": "beide Seiten"},
              ("en", False): {"on": "on this page", "the": "the page"}, ("en", True): {"on": "on these two pages", "the": "both pages"}}
EN_SUBJECTS = ("englisch", "coding", "quant")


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


def near_line(x, y, pts, r):
    """Is (x, y) within r of a line through these points? Its sides too, not only its corners (a box has four)."""
    if len(pts) == 1:
        return math.hypot(pts[0][0] - x, pts[0][1] - y) < r
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        dx, dy = bx - ax, by - ay
        t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy))) if dx or dy else 0.0
        if math.hypot(ax + t * dx - x, ay + t * dy - y) < r:
            return True
    return False


def page_links(markup):
    """The pages Claude names (S. 72, p. 72) as links, outside the markup's own tags."""
    return "".join(x if x.startswith("<") else re.sub(r"\b(S\.|Seite|[Pp]\.|[Pp]age)([ \u00a0]?)(\d{1,3})\b", r'<a href="page:\3">\1\2\3</a>', x)
                   for x in re.split(r"(<[^>]+>)", markup))


def fixed(w, width):
    """A panel that stays as wide as it is told (its lists would ask for more and take the page's room)."""
    sc = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.EXTERNAL, vscrollbar_policy=Gtk.PolicyType.NEVER, min_content_width=width, hexpand=False)
    sc.set_child(w)
    return sc


def flat(b):
    b.add_css_class("flat")
    return b


def margins(w, m):
    for s_ in ("top", "bottom", "start", "end"):
        getattr(w, f"set_margin_{s_}")(m)
    return w


def swatch(hx, size=16):
    da = Gtk.DrawingArea(content_width=size, content_height=size)
    da.hx = hx

    def draw(a, cr, w, h):
        cr.set_source_rgb(*css_rgb(a.hx))
        cr.arc(w / 2, h / 2, min(w, h) / 2 - 1, 0, 2 * math.pi)
        cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.5)
        cr.set_line_width(1)
        cr.stroke()

    da.set_draw_func(draw)
    return da


class BooksPage:
    """Mixed into the window: page_books builds it, load_books fills it."""
    bk_first = None  # the first book the filter leaves

    # ----------------------------------------------------------------- build --
    def page_books(self):
        try:
            with open(UI_STATE) as f:
                ui = json.load(f)
        except (OSError, ValueError):
            ui = {}
        self.bk = {"key": None, "n": 1, "data": None, "pix": None, "zoom": 1.0, "fit": "width", "tool": "view",
                   "color": "#0000ff", "width": 2.5, "drag": None, "undo": [], "show_mine": True, "show_claude": True,
                   "books": [], "synced": set(), "sync_timer": 0, "toc": [], "marked": {}, "chat": [], "asking": None, "area": None,
                   "focus": False, "edit": False, "offset_asked": set(),
                   "ui": {"left": ui.get("left", True), "right": ui.get("right", False), "tab": ui.get("tab", "books"),
                          "spread": ui.get("spread", False), "book_left": ui.get("book_left", False)},
                   "thumbs": {}, "thumb_key": None, "last_w": 0, "busy": False}
        root = vbox(0)
        root.add_css_class("bk")
        root.append(self.bk_header())
        body = Gtk.Box(vexpand=True)
        self.bk_left = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_RIGHT, transition_duration=160,
                                    reveal_child=self.bk["ui"]["left"], hexpand=False)
        self.bk_left.set_child(fixed(self.bk_library(), 350))
        body.append(self.bk_left)
        body.append(self.bk_center())
        self.bk_right = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_LEFT, transition_duration=160,
                                     reveal_child=self.bk["ui"]["right"], hexpand=False)
        self.bk_right.set_child(fixed(self.bk_claude_panel(), 360))
        body.append(self.bk_right)
        root.append(body)
        self.book_unfind()
        GLib.timeout_add(250, self.bk_refit)
        return root

    def bk_header(self):
        bar = hbox(8)
        bar.add_css_class("bkbar")
        self.bk_tl = itoggle("sidebar", "Books, contents and pages (Ctrl+B)", active=self.bk["ui"]["left"])
        self.bk_tl.connect("toggled", lambda b: self.bk_panel("left", b.get_active()))
        bar.append(flat(self.bk_tl))
        where = vbox(0, hexpand=True)
        self.bk_title = label("Books", "bktitle")
        self.bk_title.set_ellipsize(Pango.EllipsizeMode.END)
        where.append(self.bk_title)
        self.bk_where = label("pick a book", "bkwhere")
        self.bk_where.set_ellipsize(Pango.EllipsizeMode.END)
        where.append(self.bk_where)
        bar.append(where)

        nav = Gtk.Box(css_classes=["linked"], sensitive=False)
        self.bk_nav = nav
        nav.append(ibutton("left", lambda: self.turn(-1), "Previous page (← or PgUp)"))
        self.bk_entry = Gtk.Entry(width_chars=7, max_width_chars=7, xalign=0.5,
                                  tooltip_text="Go to a page as printed in the book (#12: the file's 12th page)")
        self.bk_entry.connect("activate", lambda e: (self.goto_label(e.get_text()), self.bk_canvas.grab_focus()))
        nav.append(self.bk_entry)
        self.bk_of = Gtk.Button(label="/ –", tooltip_text="All pages as thumbnails", sensitive=False)
        self.bk_of.connect("clicked", lambda *_: self.bk_show_tab("pages"))
        nav.append(self.bk_of)
        nav.append(ibutton("right", lambda: self.turn(1), "Next page (→ or PgDn)"))
        bar.append(nav)

        zoom = Gtk.Box(css_classes=["linked"], sensitive=False)
        self.bk_zoombox = zoom
        zoom.append(ibutton("minus", lambda: self.book_zoom(1 / 1.15), "Smaller (Ctrl −, Ctrl+scroll)"))
        self.bk_zoom_btn = Gtk.MenuButton(label="100%", tooltip_text="Zoom")
        pop = Gtk.Popover()
        zb = margins(vbox(2), 6)
        for text, fit in (("Fit width", "width"), ("Fit page", "page"), ("100 %", 1.0), ("150 %", 1.5), ("200 %", 2.0)):
            zb.append(flat(button(text, lambda f=fit: (pop.popdown(), self.book_fit(f)))))
        pop.set_child(zb)
        self.bk_zoom_btn.set_popover(pop)
        zoom.append(self.bk_zoom_btn)
        zoom.append(ibutton("plus", lambda: self.book_zoom(1.15), "Bigger (Ctrl +, Ctrl+scroll)"))
        bar.append(zoom)
        self.bk_spread = itoggle("spread", "Two pages side by side, as in the book (D)", active=bool(self.bk["ui"].get("spread")))
        self.bk_spread.connect("toggled", lambda b: b.get_active() != bool(self.bk["ui"].get("spread")) and self.toggle_spread(b.get_active()))
        bar.append(self.bk_spread)

        modes = Gtk.Box(css_classes=["linked"], sensitive=False)
        self.bk_modes = modes
        self.bk_read = itoggle("eye", "Reading: nothing you do changes the page (Ctrl+E)", text="Read", active=True, size=16)
        self.bk_edit = itoggle("pen", "Editing: pen, highlighter, texts and notes (Ctrl+E)", text="Edit", size=16)
        self.bk_edit.set_group(self.bk_read)
        self.bk_edit.connect("toggled", lambda b: self.set_edit(b.get_active()))
        modes.append(self.bk_read)
        modes.append(self.bk_edit)
        bar.append(modes)

        self.bk_sync = flat(ibutton("check", lambda: self.book_sync(True), "Swap marks with digi4school now (happens by itself after a change)",
                                    text="synced", size=14))
        self.bk_sync.set_visible(False)
        self.bk_sync.add_css_class("bksync")
        bar.append(self.bk_sync)
        self.bk_release = ibutton("eject", self.toggle_release, None, text="Release")
        self.bk_release.set_visible(False)
        bar.append(self.bk_release)
        self.bk_audio = imenu("music", "The book's audio tracks", cls="flat")
        self.bk_audio.set_visible(False)
        bar.append(self.bk_audio)
        self.bk_tr = itoggle("sparkle", "Ask Claude about what you see (C)", text="Claude", active=self.bk["ui"]["right"])
        self.bk_tr.connect("toggled", lambda b: self.bk_panel("right", b.get_active()))
        bar.append(self.bk_tr)
        bar.append(flat(ibutton("focus", self.toggle_focus, "Focus: only the page (F; Esc comes back)")))
        return bar

    # -------------------------------------------------------- left: library --
    def bk_library(self):
        panel = vbox(8, hexpand=False)
        panel.add_css_class("bkpanel")
        self.bk_tabs = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=100, vexpand=True)
        sw = Gtk.StackSwitcher(stack=self.bk_tabs, halign=Gtk.Align.CENTER)
        panel.append(sw)

        books = vbox(6)
        self.bk_filter = Gtk.SearchEntry(placeholder_text="Find a book")
        self.bk_filter.connect("search-changed", lambda *_: self.fill_book_list())
        self.bk_filter.connect("activate", lambda *_: self.bk_first and self.open_book(self.bk_first))
        books.append(self.bk_filter)
        self.bk_list = vbox(2)
        sc = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        sc.set_child(self.bk_list)
        books.append(sc)
        foot = hbox(6)
        foot.append(flat(button("Sign in", lambda: self.bk_run(["book", "login"], "sign in in the terminal window…", self.load_books),
                                "Your digi4school login (kept encrypted)")))
        foot.append(flat(button("Refresh", lambda: self.bk_run(["book", "list", "--refresh"], "fetching your shelf…", self.load_books),
                                "New books from digi4school")))
        books.append(foot)
        self.bk_tabs.add_titled(books, "books", "Books")

        contents = vbox(6)
        self.bk_marked = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=8, row_spacing=4, column_spacing=4)
        self.bk_marked_box = vbox(4)
        self.bk_marked_box.append(label("PAGES WITH MARKS", "section"))
        self.bk_marked_box.append(self.bk_marked)
        contents.append(self.bk_marked_box)
        self.bk_toc = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.bk_toc.add_css_class("bktoc")
        self.bk_toc.connect("row-activated", lambda _l, row: self.book_page(row.n))
        sc = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        sc.set_child(self.bk_toc)
        contents.append(sc)
        self.bk_tabs.add_titled(contents, "contents", "Contents")

        self.bk_grid = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, min_children_per_line=2, max_children_per_line=3,
                                   row_spacing=8, column_spacing=8, homogeneous=True, valign=Gtk.Align.START)
        sc = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        sc.set_child(self.bk_grid)
        self.bk_grid_sc = sc
        self.bk_tabs.add_titled(sc, "pages", "Pages")

        found = vbox(6)
        self.bk_find = Gtk.SearchEntry(placeholder_text="Find in this book (Enter)")
        self.bk_find.connect("activate", lambda *_: self.book_find())
        self.bk_find.connect("search-changed", lambda e: None if e.get_text().strip() else self.book_unfind())
        found.append(self.bk_find)
        self.bk_found = vbox(4)
        sc = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        sc.set_child(self.bk_found)
        found.append(sc)
        self.bk_tabs.add_titled(found, "find", "Find")
        self.bk_tabs.set_visible_child_name(self.bk["ui"]["tab"])
        self.bk_tabs.connect("notify::visible-child-name", self.bk_tab_changed)
        panel.append(self.bk_tabs)
        return panel

    # ---------------------------------------------------------- the page --
    def bk_center(self):
        ov = Gtk.Overlay(hexpand=True, vexpand=True)
        self.bk_scroll = Gtk.ScrolledWindow(hexpand=True, vexpand=True)
        self.bk_scroll.add_css_class("bkdesk")
        self.bk_canvas = Gtk.DrawingArea(focusable=True, halign=Gtk.Align.CENTER, margin_top=16, margin_bottom=16)
        self.bk_canvas.set_draw_func(self.draw_book)
        drag = Gtk.GestureDrag(button=1)
        drag.connect("drag-begin", self.book_drag_begin)
        drag.connect("drag-update", self.book_drag_update)
        drag.connect("drag-end", self.book_drag_end)
        self.bk_canvas.add_controller(drag)
        hover = Gtk.EventControllerMotion()
        hover.connect("motion", self.book_hover)
        self.bk_canvas.add_controller(hover)
        scroll = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL)
        scroll.connect("scroll", self.book_scroll)
        self.bk_scroll.add_controller(scroll)
        motion = Gtk.EventControllerMotion()  # where the pointer is: Ctrl+wheel zooms around it
        motion.connect("motion", lambda _c, x, y: self.bk.update(ptr=(x, y)))
        motion.connect("leave", lambda _c: self.bk.update(ptr=None))
        self.bk_scroll.add_controller(motion)
        pan = Gtk.GestureDrag(button=0)  # middle button anywhere, left button with the hand tool: move the page
        pan.connect("drag-begin", self.pan_begin)
        pan.connect("drag-update", self.pan_update)
        pan.connect("drag-end", self.pan_end)
        self.bk_scroll.add_controller(pan)
        for adj in (self.bk_scroll.get_hadjustment(), self.bk_scroll.get_vadjustment()):
            adj.connect("changed", lambda *_: self.apply_pending_scroll())
        self.bk_scroll.set_child(self.bk_canvas)
        # the page takes the keyboard focus when you click it (out of the page box); GTK would then scroll its top
        # left corner into view, so the page jumped while drawing
        self.bk_scroll.get_child().set_scroll_to_focus(False)
        ov.set_child(self.bk_scroll)

        self.bk_empty = vbox(8, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        big = icon("book", 64)
        big.add_css_class("bkbig")
        self.bk_empty.append(big)
        self.bk_empty.append(label("Pick a book", "title", xalign=0.5))
        self.bk_empty.append(label("Your digi4school shelf is on the left (☰).\nSign in once with “Sign in”.", "dim", xalign=0.5))
        ov.add_overlay(self.bk_empty)

        pal = vbox(2, halign=Gtk.Align.START, valign=Gtk.Align.CENTER)
        pal.add_css_class("bkpalette")
        margins(pal, 14)
        self.bk_tool_buttons = {}
        group = None
        for tid, glyph, tip, keyname in TOOLS:
            tb = itoggle(glyph, f"{tip} ({keyname})", size=20)
            if group:
                tb.set_group(group)
            group = group or tb
            tb.connect("toggled", lambda b, t=tid: b.get_active() and self.set_tool(t))
            self.bk_tool_buttons[tid] = tb
            pal.append(tb)
        self.bk_tool_buttons["view"].set_active(True)
        sep = Gtk.Separator()
        pal.append(sep)
        self.bk_color_btn = Gtk.MenuButton(tooltip_text="Colour and line")
        self.bk_color_sw = swatch(self.bk["color"], 18)
        self.bk_color_btn.set_child(self.bk_color_sw)
        self.bk_color_btn.set_popover(self.bk_color_popover())
        pal.append(self.bk_color_btn)
        undo = ibutton("undo", self.book_undo, "Undo (Ctrl+Z)", size=20)
        pal.append(undo)
        self.bk_edit_only = [self.bk_color_btn, undo, sep] + [w for t, w in self.bk_tool_buttons.items() if t not in READ_TOOLS]
        for w in self.bk_edit_only:
            w.set_visible(False)
        layers = imenu("eye", "What to show", size=20)
        lp = Gtk.Popover()
        lb = margins(vbox(4), 8)
        self.bk_mine = Gtk.CheckButton(label="My marks", active=True)
        self.bk_mine.connect("toggled", lambda b: (self.bk.update(show_mine=b.get_active()), self.bk_canvas.queue_draw()))
        lb.append(self.bk_mine)
        self.bk_claude = Gtk.CheckButton(label="Claude's marks", active=True)
        self.bk_claude.connect("toggled", lambda b: (self.bk.update(show_claude=b.get_active()), self.bk_canvas.queue_draw()))
        lb.append(self.bk_claude)
        lb.append(Gtk.Separator())
        lb.append(flat(button("Remove Claude's marks here", lambda: (lp.popdown(), self.clear_claude()))))
        lp.set_child(lb)
        layers.set_popover(lp)
        pal.append(layers)
        self.bk_palette = pal
        pal.set_visible(False)  # only with a page to draw on
        ov.add_overlay(pal)

        self.bk_toast = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.CROSSFADE, halign=Gtk.Align.CENTER,
                                     valign=Gtk.Align.END, margin_bottom=22)
        self.bk_toast_lb = label("", "bktoast")
        self.bk_toast.set_child(self.bk_toast_lb)
        ov.add_overlay(self.bk_toast)
        self.bk_toast_id = 0
        return ov

    def bk_color_popover(self):
        pop = Gtk.Popover()
        b = margins(vbox(8), 10)
        grid = Gtk.Grid(row_spacing=6, column_spacing=6)
        for i, (name, hx) in enumerate(COLORS):
            cb = flat(Gtk.Button(tooltip_text=name))
            cb.set_child(swatch(hx, 22))
            cb.connect("clicked", lambda _b, hx=hx: (self.set_color(hx), pop.popdown()))
            grid.attach(cb, i % 4, i // 4, 1, 1)
        b.append(grid)
        wb = Gtk.Box(css_classes=["linked"], homogeneous=True)
        g = None
        for name, w in WIDTHS:
            tb = Gtk.ToggleButton(label=name, active=w == self.bk["width"])
            if g:
                tb.set_group(g)
            g = g or tb
            tb.connect("toggled", lambda t, w=w: t.get_active() and self.bk.update(width=w))
            wb.append(tb)
        b.append(wb)
        pop.set_child(b)
        return pop

    # ------------------------------------------------------- right: Claude --
    def bk_claude_panel(self):
        panel = vbox(8, hexpand=False)
        panel.add_css_class("bkpanel")
        head = hbox(6)
        self.bk_chat_title = label("Claude", "b", hexpand=True)
        head.append(self.bk_chat_title)
        self.bk_chat_title.set_ellipsize(Pango.EllipsizeMode.END)
        more = imenu("more", "More", cls="flat")
        mp = Gtk.Popover()
        mb = margins(vbox(2), 6)
        mb.append(self.model_picker())
        mb.append(flat(button("Cards from this page or chapter…", lambda: (mp.popdown(), self.book_cards_dialog()))))
        mb.append(flat(button("Remove Claude's marks here", lambda: (mp.popdown(), self.clear_claude()))))
        mb.append(flat(button("New conversation", lambda: (mp.popdown(), self.clear_chat()), "Claude forgets what you talked about in this book")))
        mp.set_child(mb)
        more.set_popover(mp)
        head.append(more)
        panel.append(head)
        self.bk_chips = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=3, row_spacing=4, column_spacing=4)
        panel.append(self.bk_chips)
        self.bk_chat = vbox(10)
        self.bk_chat_sc = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.bk_chat_sc.set_child(margins(self.bk_chat, 2))
        panel.append(self.bk_chat_sc)
        self.bk_area_row = hbox(6, visible=False)
        self.bk_area_row.add_css_class("bkarea")
        self.bk_area_row.append(icon("askarea", 16))
        self.bk_area_lb = label("", hexpand=True)
        self.bk_area_row.append(self.bk_area_lb)
        self.bk_area_row.append(flat(ibutton("close", lambda: self.set_area(None), "Ask about the whole page again", size=14)))
        panel.append(self.bk_area_row)
        self.bk_q = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, accepts_tab=False)
        self.bk_q.set_size_request(-1, 70)
        for s_ in ("top", "bottom", "left", "right"):
            getattr(self.bk_q, f"set_{s_}_margin")(8)
        self.bk_q.add_css_class("editor")
        panel.append(self.bk_q)
        row = hbox(6)
        self.bk_drawq = Gtk.CheckButton(label="mark it on the page", tooltip_text="Claude also highlights, boxes, circles and labels things on the pages you see")
        row.append(self.bk_drawq)
        row.append(Gtk.Box(hexpand=True))
        self.bk_send = ibutton("send", lambda: self.stop_ask() if self.bk["asking"] else self.book_ask(), "Send (Ctrl+Enter)", text="Ask", cls="go")
        row.append(self.bk_send)
        panel.append(row)
        self.fill_chips()
        self.fill_chat()
        return panel

    def fill_chips(self):
        clear(self.bk_chips)
        subj = ((self.bk["data"] or {}).get("subject") or "")
        lang = "en" if subj in EN_SUBJECTS else "de"
        words = CHIP_WORDS[(lang, len(self.slots()) > 1)]
        for text, prompt, draw in CHIPS[lang]:
            text, prompt = text.format(**words), prompt.format(**words)
            b = button(text, lambda p=prompt, d=draw: self.chip(p, d), prompt)
            b.add_css_class("chip")
            self.bk_chips.append(b)

    def chip(self, prompt, draw):
        if draw is None:  # needs a number from you: into the box, cursor where it goes
            buf = self.bk_q.get_buffer()
            buf.set_text(prompt)
            it = buf.get_iter_at_offset(len(prompt.split(":")[0]) if ":" in prompt else len(prompt))
            buf.place_cursor(it)
            self.bk_q.grab_focus()
            return
        self.bk_drawq.set_active(bool(draw))
        self.book_ask(prompt)

    def pages_label(self):
        """What is on screen, as printed: "72", or "72–73" for a spread."""
        labs = [x["data"]["label"] for x in self.slots()]
        return "–".join(dict.fromkeys((labs[0], labs[-1]))) if labs else ""

    def chat_head(self):
        two = len(self.slots()) > 1
        self.bk_chat_title.set_text(f"Claude · {'pages' if two else 'page'} {self.pages_label()}" if self.bk["data"] else "Claude")

    def load_chat(self):
        """The conversation about this book, from before (also from before the window was closed)."""
        key = self.bk["key"]
        self.bk["chat"] = []
        self.fill_chat()

        def got(log):
            if key == self.bk["key"] :
                self.bk["chat"] = log or []
                self.fill_chat()

        self.bk_json(["book", "chat", key], got)

    def book_bubble(self, m):
        """One message; returns (its widget, the label with the text)."""
        me = m["who"] == "me"
        bub = vbox(2)
        bub.add_css_class("bubble")
        bub.add_css_class("me" if me else "ai")
        bub.set_halign(Gtk.Align.END if me else Gtk.Align.FILL)
        if me and m.get("label"):
            what = f"{'part of p.' if m.get('area') else 'p.'} {m['label']}"
            go = flat(button(what, lambda: self.book_page(m["n"]), "Go there"))
            go.add_css_class("bkref")
            go.set_halign(Gtk.Align.END)
            bub.append(go)
        lb = label("", wrap=True)
        lb.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        lb.set_max_width_chars(42)
        lb.set_selectable(True)
        lb.set_focusable(False)
        if me:
            lb.set_text(m["text"])
        else:
            lb.connect("activate-link", self.chat_link)
            self.set_answer(lb, m["text"])
        bub.append(lb)
        if m.get("looked"):
            bub.append(label("also read: p. " + ", ".join(m["looked"]), "dim", wrap=True))
        return bub, lb

    def chat_link(self, _lb, uri):
        if uri.startswith("page:"):
            self.goto_label(uri[5:])
        return True  # nothing else in an answer opens

    def set_answer(self, lb, text):
        set_rich(lb, text)
        m = page_links(lb.get_label()) if lb.get_use_markup() else ""
        try:
            if "<a " in m:
                Pango.parse_markup(re.sub(r"</?a\b[^>]*>", "", m), -1, "\0")
                lb.set_markup(m)
        except GLib.Error:
            pass

    def fill_chat(self):
        clear(self.bk_chat)
        self.chat_head()
        a = self.bk["asking"] if (self.bk["asking"] or {}).get("key") == self.bk["key"] else None
        if not self.bk["chat"] and not a:
            self.bk_chat.append(label("Ask about what you see: a task, a word, a diagram. Claude sees the open page or both pages with your "
                                      "marks, remembers the conversation and looks up other pages of the book itself. With the box tool (A) "
                                      "you ask about one part of a page.", "dim", wrap=True))
        for m in self.bk["chat"]:
            self.bk_chat.append(self.book_bubble(m)[0])
        if a:
            self.bk_chat.append(self.book_bubble({"who": "me", "text": a["q"], "label": a["label"], "n": a["n"], "area": a["area"]})[0])
            bub, a["lb"] = self.book_bubble({"who": "ai", "text": a["text"]})
            a["row"] = hbox(8)
            a["row"].append(Gtk.Spinner(spinning=True))
            a["st"] = label(a["status"], "dim")
            a["row"].append(a["st"])
            bub.append(a["row"])
            a["lb"].set_visible(bool(a["text"]))
            self.bk_chat.append(bub)
        self.chat_end()

    def chat_end(self):
        adj = self.bk_chat_sc.get_vadjustment()
        GLib.timeout_add(60, lambda: (adj.set_value(adj.get_upper()), False)[1])  # once the new text has its height

    def clear_chat(self):
        if not self.bk["key"]:
            return
        self.stop_ask()
        self.bk["chat"] = []
        self.fill_chat()
        self.bk_json(["book", "chat", self.bk["key"], "clear"], lambda _d: None)

    # ----------------------------------------------------------- panels --
    def bk_panel(self, side, show):
        (self.bk_left if side == "left" else self.bk_right).set_reveal_child(show)
        if show:
            self.bk["last_side"] = side
        btn = self.bk_tl if side == "left" else self.bk_tr
        if btn.get_active() != show:
            btn.set_active(show)
        if self.bk.get("folding"):  # the page did it, not you
            return
        self.bk["ui"]["book_left" if side == "left" and self.bk["data"] else side] = show  # with a book open it is another wish
        self.save_ui()
        if side == "right" and show:
            self.bk_q.grab_focus()
        if show:
            self.bk_make_room(side)

    def bk_make_room(self, keep):
        """In a window too narrow for both panels the page counts: the other one folds away (what you like is kept)."""
        w = self.bk_scroll.get_root() and self.bk_scroll.get_parent().get_parent().get_width()  # the row of panel, page, panel
        if not w or not self.bk["data"] or w - 350 - 360 >= 480 or not (self.bk_left.get_reveal_child() and self.bk_right.get_reveal_child()):
            return
        self.bk["folding"] = True
        self.bk_panel("left" if keep == "right" else "right", False)
        self.bk["folding"] = False

    def bk_show_tab(self, tab):
        self.bk_tabs.set_visible_child_name(tab)
        self.bk["folding"] = True  # to look at the pages once is no wish to keep the panel
        self.bk_panel("left", True)
        self.bk["folding"] = False
        self.bk_make_room("left")

    def bk_tab_changed(self, *_):
        self.bk["ui"]["tab"] = self.bk_tabs.get_visible_child_name()
        self.save_ui()
        if self.bk["ui"]["tab"] == "pages":
            self.load_thumbs()

    def save_ui(self):
        try:
            with open(UI_STATE, "w") as f:
                json.dump(self.bk["ui"], f)
        except OSError:
            pass

    def toggle_focus(self):
        f = not self.bk["focus"]
        self.bk["focus"] = f
        if getattr(self, "side_box", None):
            self.side_box.set_visible(not f)
        self.bk_left.set_reveal_child(False if f else self.bk["ui"]["book_left" if self.bk["data"] else "left"])
        self.bk_right.set_reveal_child(False if f else self.bk["ui"]["right"])
        self.toast("Focus · Esc to come back" if f else "")

    def book_escape(self):
        """Escape on the Books page: drop the tool, the selected part, editing, then leave focus; only then the window closes."""
        if self.bk["tool"] != "view":
            self.bk_tool_buttons["view"].set_active(True)
            return True
        if self.bk["area"]:
            self.set_area(None)
            return True
        if self.bk["edit"]:
            self.bk_read.set_active(True)
            return True
        if self.bk["focus"]:
            self.toggle_focus()
            return True
        return False

    def toast(self, text, secs=1.4):
        self.bk_toast_lb.set_text(text)
        self.bk_toast.set_reveal_child(bool(text))
        self.bk_toast_id += 1
        tid = self.bk_toast_id
        if text:
            GLib.timeout_add(int(secs * 1000), lambda: (tid == self.bk_toast_id and self.bk_toast.set_reveal_child(False), False)[1])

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
                msg = (err or out or "").strip()
                self.say(msg.splitlines()[-1][:220] if msg else "learn did not answer")
                done(None)

        proc.communicate_utf8_async(None, None, fin)

    def load_books(self):
        def got(books):
            self.bk["books"] = books or []
            self.fill_book_list()
            if any(not b.get("cover") for b in self.bk["books"] if b.get("kind") == "d4s") and not self.bk.get("covers_asked"):
                self.bk["covers_asked"] = True
                self.bk_json(["book", "covers"], lambda _d: self.bk_json(["book", "list"], lambda bs: (self.bk.update(books=bs or self.bk["books"]), self.fill_book_list())))
            try:
                with open(OPEN_NEXT) as f:
                    nxt = json.load(f)
                os.unlink(OPEN_NEXT)
                self.open_book(nxt["key"], nxt.get("n") or None)
            except (OSError, ValueError, KeyError):
                if self.bk["key"] is None and self.bk["books"]:
                    try:
                        with open(LAST) as f:
                            last = json.load(f)
                        self.open_book(last["key"], last["n"])
                    except (OSError, ValueError, KeyError):
                        pass

        self.bk_json(["book", "list"], got)

    def book_row(self, b):
        row = Gtk.Button()
        row.add_css_class("bkbook")
        if b["key"] == self.bk["key"]:
            row.add_css_class("cur")
        box = hbox(10)
        if b.get("cover"):
            pic = Gtk.Picture.new_for_filename(b["cover"])
            pic.set_content_fit(Gtk.ContentFit.COVER)
            pic.set_size_request(38, 52)
            pic.add_css_class("cover")
        else:
            pic = label("▣" if b.get("kind") != "web" else "🌐", "coverph", xalign=0.5)
            pic.set_size_request(38, 52)
        box.append(pic)
        info = vbox(1, hexpand=True, valign=Gtk.Align.CENTER)
        t = label(re.sub(r"\s*(\+|und|mit)\s*E-Book.*|\s*\(.*?\)", "", b["title"]), "b", wrap=True)
        t.set_lines(2)
        t.set_ellipsize(Pango.EllipsizeMode.END)
        t.set_max_width_chars(26)
        info.append(t)
        info.append(label(" · ".join(x for x in (b.get("subject"), "website" if b.get("kind") == "web" else "",
                                                f"{b['pages']} pages" if b.get("pages") else "") if x), "dim"))
        box.append(info)
        row.set_child(box)
        row.connect("clicked", lambda *_: self.open_book(b["key"]))
        return row

    def fill_book_list(self):
        clear(self.bk_list)
        q = self.bk_filter.get_text().lower()
        books = [b for b in self.bk["books"] if not q or q in (b["title"] + b["key"] + (b.get("subject") or "")).lower()]
        years = sorted({b.get("year") or "" for b in books}, reverse=True)
        self.bk_first = next((b["key"] for y in years for b in books if (b.get("year") or "") == y), None) if q else None  # Enter opens it
        if not books:
            self.bk_list.append(label("no book has that in its name or subject" if q else "No books yet: “Sign in” with your digi4school login, then “Refresh”.", "dim", wrap=True))
        for i, y in enumerate(years):
            items = [b for b in books if (b.get("year") or "") == y]
            name = f"School year {y}/{int(y) + 1 - 2000}" if y else "Websites and others"
            if i == 0 or q:
                self.bk_list.append(label(name.upper(), "section"))
                for b in items:
                    self.bk_list.append(self.book_row(b))
            else:
                ex = Gtk.Expander(label=f"{name} · {len(items)}")
                ex.add_css_class("bkyear")
                inner = vbox(2)
                for b in items:
                    inner.append(self.book_row(b))
                ex.set_child(inner)
                ex.set_expanded(any(b["key"] == self.bk["key"] for b in items))
                self.bk_list.append(ex)

    def open_book(self, key, n=None):
        b = next((x for x in self.bk["books"] if x["key"] == key), None)
        if b and b.get("kind") == "web":
            subprocess.Popen(["xdg-open", b["url"]], start_new_session=True)
            return self.say(f"{b['title']} opens in the browser")
        same = key == self.bk["key"]
        self.bk.update(key=key, **({} if key == self.bk["key"] else {"undo": []}))
        if not same:
            self.set_area(None)
        if not same:
            self.bk.update(found={}, toc=[], marked={}, data=None, pix=None, slots=None, active=0, parity=None)
            self.bk_grid_reset()
        self.fill_book_list()
        self.book_page(n or 1, first=True)
        if not same:
            self.load_chat()
            self.load_toc()
            if self.bk["ui"]["tab"] == "books":
                self.bk_tabs.set_visible_child_name("contents")
            if not self.bk["focus"]:  # a book open: the pages get the room, unless you keep the panel (Ctrl+B)
                self.bk["folding"] = True
                self.bk_panel("left", self.bk["ui"]["book_left"])
                self.bk["folding"] = False
        if key not in self.bk["synced"]:
            self.bk["synced"].add(key)
            self.book_sync(False)

    def book_find(self):
        """`learn book find`: the pages kept here that have the words (the first time each page is read, a moment)."""
        q, key = self.bk_find.get_text().strip(), self.bk["key"]
        if not q or not key:
            return
        clear(self.bk_found)
        self.bk_found.append(label("reading the pages kept here… (the first time a few seconds)", "dim", wrap=True))

        def got(d):
            if key != self.bk["key"] or self.bk_find.get_text().strip() != q:
                return
            clear(self.bk_found)
            if not d:
                return self.bk_found.append(label("could not search (the status line says why)", "warn", wrap=True))
            hits = d["hits"]
            self.bk["found"] = {h["n"]: h["boxes"] for h in hits}
            self.bk_found.append(label(f"{len(hits)} page{'s' if len(hits) != 1 else ''}, of the {d['pages']} kept here (the book has {d['of']}). "
                                       "Pages you have not opened yet are not searched.", "dim", wrap=True))
            for h in hits:
                b = Gtk.Button(css_classes=["bkbook"])
                v = vbox(1)
                v.append(label(f"S. {h['label']}", "acc"))
                t = label(h["around"], "dim", wrap=True)
                t.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
                t.set_lines(3)
                t.set_ellipsize(Pango.EllipsizeMode.END)
                t.set_max_width_chars(34)
                v.append(t)
                b.set_child(v)
                b.connect("clicked", lambda _b, n=h["n"]: self.book_page(n))
                self.bk_found.append(b)
            self.bk_canvas.queue_draw()
            return None

        self.bk_json(["book", "find", key, *q.split()], got)

    def book_unfind(self):
        self.bk["found"] = {}
        clear(self.bk_found)
        self.bk_found.append(label("Several words: pages that have all of them. The pages you have opened are searched, and those kept by Release.", "dim", wrap=True))
        self.bk_canvas.queue_draw()

    def load_toc(self):
        key = self.bk["key"]

        def got(d):
            if not d or key != self.bk["key"]:
                return
            self.bk["toc"] = d.get("toc") or []
            self.bk["marked"] = {int(k): v["kind"] for k, v in (d.get("marked") or {}).items()}
            self.bk["labels"] = {int(k): v["label"] for k, v in (d.get("marked") or {}).items()}
            clear(self.bk_toc)
            for x in self.bk["toc"]:
                row = Gtk.ListBoxRow()
                row.n = x["n"]
                r = hbox(8)
                r.set_margin_start(8 + 14 * x["depth"])
                t = label(x["title"], "b" if x["depth"] == 0 else "", hexpand=True, wrap=True)
                t.set_lines(2)
                t.set_ellipsize(Pango.EllipsizeMode.END)
                t.set_max_width_chars(28)
                t.set_width_chars(10)
                r.append(t)
                r.append(label(x["label"], "dim"))
                row.set_child(r)
                self.bk_toc.append(row)
            if not self.bk["toc"]:
                self.bk_toc.append(label("no contents in this book", "dim"))
            self.fill_marked()
            self.show_where()

        self.bk_json(["book", "toc", key], got)

    def fill_marked(self):
        clear(self.bk_marked)
        d = self.bk["data"]
        for n in sorted(self.bk["marked"]):
            lab = self.label_of(n)
            b = button(lab, lambda n=n: self.book_page(n), "Claude's marks" if self.bk["marked"][n] == "claude" else "your marks")
            b.add_css_class("chip")
            if self.bk["marked"][n] != "mine":
                b.add_css_class("claude")
            self.bk_marked.append(b)
        self.bk_marked_box.set_visible(bool(self.bk["marked"]) and d is not None)

    def label_of(self, n):
        if n in (self.bk.get("labels") or {}):
            return self.bk["labels"][n]
        if self.bk["data"] and n == self.bk["data"]["n"]:
            return self.bk["data"]["label"]
        for x in self.bk["toc"]:
            if x["n"] == n and x.get("label"):
                return x["label"]
        t = self.bk["thumbs"].get(n)
        return t["label"] if t else f"#{n}"

    def chapter_of(self, n):
        cur = [x for x in self.bk["toc"] if 0 < x["n"] <= n]
        return cur[-1] if cur else None

    def show_where(self):
        d = self.bk["data"]
        if not d:
            return
        ch = self.chapter_of(d["n"])
        sl = self.slots()
        where = f"{'pages' if len(sl) > 1 else 'page'} {self.pages_label()}"
        self.bk_where.set_text(" · ".join(x for x in (where, ch["title"] if ch else "") if x))
        if ch:
            for i, x in enumerate(self.bk["toc"]):
                if x is ch:
                    row = self.bk_toc.get_row_at_index(i)
                    if row and self.bk_toc.get_selected_row() is not row:
                        self.bk_toc.select_row(row)
                    break

    def book_page(self, n, first=False):
        if not self.bk["key"]:
            return
        pages = (self.bk["data"] or {}).get("pages") if not first else None
        if pages and not 1 <= n <= pages:
            return self.toast("first page" if n < 1 else "last page")
        key = self.bk["key"]
        self.bk_where.set_text("loading…")
        seq = self.bk["seq"] = self.bk.get("seq", 0) + 1  # a later turn wins over an answer still on its way

        def show(d, ds):
            if key != self.bk["key"] or seq != self.bk["seq"]:
                return
            ds = sorted((x for x in ds if x), key=lambda x: x["n"])
            # the pictures (15 MB each) are read in a thread: the window does not stop while they are
            in_thread(lambda: [GdkPixbuf.Pixbuf.new_from_file(x["png"]) for x in ds],
                      lambda pix, err: seq == self.bk["seq"] and (self.say(err) if err else self.show_pages(d, ds, pix)))

        def lost():
            """It did not come (the status line says why): the page that is still there is the one you see."""
            if key != self.bk["key"] or seq != self.bk["seq"]:
                return
            if self.bk["data"]:
                self.show_where()
            else:
                self.bk_where.set_text("the page could not be loaded: see below")

        both = self.bk["ui"].get("spread") and pages and self.bk.get("parity_key") == key and self.bk.get("parity") is not None
        if both:  # where the other page of the spread is, is known: both at once
            ns = self.pair({"n": n, "pages": pages, "label": ""})
            got = {}

            def one(m, d):
                got[m] = d
                if len(got) == len(ns):
                    show(got[n], list(got.values())) if got[n] else lost()

            for m in ns:
                self.bk_json(["book", "page", key, f"#{m}"], lambda d, m=m: one(m, d))
            return None

        def got(d):
            if key != self.bk["key"] or not d:
                return lost()
            if not self.bk["ui"].get("spread"):
                return show(d, [d])
            others = [x for x in self.pair(d) if x != d["n"]]
            if not others:
                return show(d, [d])
            self.bk_json(["book", "page", key, f"#{others[0]}"], lambda d2: show(d, [d, d2]))

        self.bk_json(["book", "page", key, f"#{n}"], got)
        return None

    def show_pages(self, d, pages, pix):
        """Put the page (or the two of a spread) on screen; d is the one asked for and becomes the active one."""
        key = self.bk["key"]
        back = self.bk["data"] and d["n"] < self.bk["data"]["n"]
        slots = [{"data": x, "pix": p} for x, p in zip(pages, pix)]
        self.bk["slots"] = slots if len(slots) > 1 else None
        k = next(i for i, x in enumerate(pages) if x["n"] == d["n"])
        self.bk["active"] = k
        self.bk["data"], self.bk["pix"] = slots[k]["data"], slots[k]["pix"]
        self.bk["n"] = d["n"]  # the undo list stays: what you erased a page ago comes back with Ctrl+Z
        if self.bk["area"] and self.bk["area"]["n"] not in [x["n"] for x in pages]:
            self.set_area(None)
        self.bk_title.set_text(re.sub(r"\s*(\+|und|mit)\s*E-Book.*", "", d["title"]))
        self.bk_entry.set_text(self.pages_label())
        for setw in (self.bk_entry.set_width_chars, self.bk_entry.set_max_width_chars):
            setw(max(4, len(self.pages_label()) + 1))
        self.bk_of.set_label(f"/ {d['pages']}")
        self.bk_of.set_sensitive(True)
        self.bk_empty.set_visible(False)
        for w in (self.bk_palette, self.bk_sync, self.bk_release):
            w.set_visible(True)
        self.show_released()
        for w in (self.bk_nav, self.bk_zoombox, self.bk_modes):
            w.set_sensitive(True)
        self.set_audio(d)
        self.book_zoom(None)
        self.show_where()
        self.fill_chips()
        self.chat_head()
        self.fill_marked()
        self.learn_offset(d)
        adj = self.bk_scroll.get_vadjustment()
        GLib.idle_add(lambda: (adj.set_value(adj.get_upper() if back and self.bk.get("turned_by_key") else 0), False)[1])
        self.bk["turned_by_key"] = False
        with open(LAST, "w") as f:
            json.dump({"key": key, "n": d["n"]}, f)
        last = max(x["n"] for x in pages)
        ahead = self.bk.setdefault("ahead", set())  # pages being fetched ahead: each once, however fast you turn
        for nxt in range(last + 1, min(last + len(pages), d["pages"]) + 1):  # the next page(s) ready before you turn
            if (key, nxt) in ahead:
                continue
            ahead.add((key, nxt))
            p = Gio.Subprocess.new([LEARN, "book", "page", key, f"#{nxt}"],
                                   Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE)
            p.wait_async(None, lambda p_, res, k=(key, nxt): (p_.wait_finish(res), ahead.discard(k)))
        if self.bk["ui"]["tab"] == "pages" and self.bk_left.get_reveal_child():
            self.load_thumbs()
        self.mark_thumb_current()

    def goto_label(self, text):
        """A page as printed; "72–73" (what the box shows for a spread) goes to the first."""
        text = re.sub(r"^\s*([^\s–-]+)\s*[–-]\s*\S+\s*$", r"\1", text).strip()
        if self.bk["key"] and text:
            self.bk_json(["book", "page", self.bk["key"], text], lambda d: d and self.book_page(d["n"]))

    def learn_offset(self, d):
        """A book whose file has no printed page numbers: Claude reads one off a page, once, so the numbers here are the book's."""
        key = self.bk["key"]
        if not d.get("guessed") or d.get("released") or key in self.bk["offset_asked"]:
            return
        self.bk["offset_asked"].add(key)

        def done(p, res):
            _ok, _out, _err = p.communicate_utf8_finish(res)
            if p.get_successful() and key == self.bk["key"]:
                self.bk["parity"] = None
                self.bk_grid_reset()
                self.book_page(self.bk["n"])
                self.load_toc()

        Gio.Subprocess.new([LEARN, "book", "offset", key], Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE).communicate_utf8_async(None, None, done)

    def reload_marks(self):
        if not (self.bk["key"] and self.bk["data"]):
            return
        key = self.bk["key"]
        for slot in self.slots():
            d0 = slot["data"]

            def got(d, d0=d0):
                if d and key == self.bk["key"]:
                    d0["marks"] = d["marks"]
                    self.bk_canvas.queue_draw()

            self.bk_json(["book", "page", key, f"#{d0['n']}"], got)

    def set_audio(self, d):
        b = next((x for x in self.bk["books"] if x["key"] == self.bk["key"]), {})
        self.bk_audio.set_visible(bool(b.get("audio")))
        if not b.get("audio"):
            return

        def build(*_):
            p = subprocess.run([LEARN, "book", "audio", self.bk["key"]], capture_output=True, text=True)
            box = margins(vbox(0), 4)
            for ln in p.stdout.splitlines()[:300]:
                m = re.match(r"\s*(\d+)\s+(.*?)(?:\s{2}\(.*\))?$", re.sub(r"\x1b\[[0-9;]*m", "", ln))
                if m:
                    box.append(flat(button(m.group(2)[:60], lambda i=m.group(1): (pop.popdown(), self.bk_run(["book", "audio", self.bk["key"], i], "loading the track…")))))
            sc = Gtk.ScrolledWindow(min_content_height=300, max_content_height=500, propagate_natural_height=True, min_content_width=260)
            sc.set_child(box)
            pop.set_child(sc)

        pop = Gtk.Popover()
        pop.connect("show", build)
        self.bk_audio.set_popover(pop)

    def book_sync(self, loud):
        if not self.bk["key"]:
            return
        self.sync_label("↻ syncing")
        key = self.bk["key"]

        if (self.bk["data"] or {}).get("released"):
            return self.show_released()

        def done(d):
            self.sync_label("✓ synced" if d else "⚠ not synced")
            self.bk_sync.set_tooltip_text(("Synced with digi4school at " + time.strftime("%H:%M")) if d else "Could not reach digi4school; click to try again")
            if key == self.bk["key"]:
                self.reload_marks()
                self.load_toc()
            if loud and d:
                self.toast("marks swapped with digi4school")

        self.bk_json(["book", "sync", key], done)

    def sync_soon(self):
        if self.bk["sync_timer"]:
            GLib.source_remove(self.bk["sync_timer"])

        def fire():
            if self.bk_writing():  # first what is drawn, then the sync
                return True
            self.bk["sync_timer"] = 0
            self.book_sync(False)
            return False

        if (self.bk["data"] or {}).get("released"):
            self.bk["data"]["waiting"] = (self.bk["data"].get("waiting") or 0) + 1
            return self.show_released()
        self.bk["sync_timer"] = GLib.timeout_add_seconds(3, fire)
        self.sync_label("• changed")

    def sync_label(self, text):
        """The sync button: an icon for the state (✓ ↻ ⚠ • ⏸ ↓ in the text pick it) and the words."""
        icons = {"✓": "check", "↻": "sync", "⚠": "close", "•": "pen", "⏸": "pause", "↓": "sync"}
        set_icon(self.bk_sync, icons.get(text[:1], "check"))
        words = text[1:].strip() if text[:1] in icons else text
        set_text(self.bk_sync, words if text[:1] == "⚠" else "")  # the icon says it; words only when something is wrong
        self.bk_sync.set_tooltip_text(words + " · click: swap marks with digi4school now")

    # ---------------------------------------------------- release, resume --
    def show_released(self):
        d = self.bk["data"] or {}
        rel = bool(d.get("released"))
        set_text(self.bk_release, "Resume" if rel and self.get_width() >= 1150 else "")
        set_icon(self.bk_release, "play" if rel else "eject")
        self.bk_release.set_tooltip_text(
            "Take the book back from the browser: learn opens it again (close it there first: only one place can have it) "
            "and syncs the marks you made meanwhile" if rel else
            "Let the browser or the digi4school app have this book (only one place can have it open): learn keeps this "
            "chapter's pages, then stops reaching digi4school. Your marks keep working and wait until you Resume")
        (self.bk_release.add_css_class if rel else self.bk_release.remove_css_class)("suggested-action")
        if rel:
            w = d.get("waiting") or 0
            self.sync_label("⏸ released" + (f" · {w} waiting" if w else ""))
            self.bk_sync.set_tooltip_text("Released to the browser: nothing goes to digi4school until you Resume" + (f" ({w} changes waiting)" if w else ""))

    def toggle_release(self):
        d = self.bk["data"]
        if not d:
            return
        key = self.bk["key"]
        if d.get("released"):
            self.bk_release.set_sensitive(False)

            def back(r):
                self.bk_release.set_sensitive(True)
                if r is not None:
                    self.toast(f"back here · {r.get('pushed', 0)} sent, {r.get('pulled', 0)} from the browser")
                    self.book_page(self.bk["n"])
                    self.load_toc()

            self.sync_label("↻ taking it back")
            self.bk_json(["book", "resume", key], back)
        else:
            self.bk_release.set_sensitive(False)
            self.sync_label("↓ keeping this chapter")

            def gone(r):
                self.bk_release.set_sensitive(True)
                if r is not None:
                    k = r.get("kept") or []
                    self.toast(f"released: open it in the browser · {len(k)} pages kept here", 3)
                    self.book_page(self.bk["n"])

            self.bk_json(["book", "release", key, f"#{self.bk['n']}"], gone)

    # ------------------------------------------------------------ thumbs --
    def bk_grid_reset(self):
        clear_flow(self.bk_grid)
        self.bk["thumbs"] = {}
        self.bk["thumb_key"] = None

    def load_thumbs(self):
        d = self.bk["data"]
        if not d or self.bk["thumb_key"] == self.bk["key"]:
            return self.mark_thumb_current()
        key = self.bk["key"]
        self.bk["thumb_key"] = key
        clear_flow(self.bk_grid)
        self.bk["thumb_widgets"] = {}
        for n in range(1, d["pages"] + 1):
            b = Gtk.Button()
            b.add_css_class("bkthumb")
            v = vbox(3)
            pic = Gtk.Picture(content_fit=Gtk.ContentFit.CONTAIN, can_shrink=True, halign=Gtk.Align.CENTER)
            pic.set_size_request(76, 100)
            v.append(pic)
            lb = label(f"#{n}", "dim", xalign=0.5)
            v.append(lb)
            b.set_child(v)
            b.connect("clicked", lambda *_, n=n: self.book_page(n))
            self.bk_grid.append(b)
            self.bk["thumb_widgets"][n] = (b, pic, lb)
        # around the current page first, then the rest, 40 at a time
        order = sorted(range(1, d["pages"] + 1, 40), key=lambda a: abs(a + 20 - d["n"]))

        def chunk(i=0):
            if i >= len(order) or key != self.bk["key"]:
                return
            a = order[i]

            def got(items):
                for t in items or []:
                    self.bk["thumbs"][t["n"]] = t
                    w = self.bk["thumb_widgets"].get(t["n"])
                    if w:
                        if t.get("path"):
                            try:  # scaled now: a thumbnail never changes size once loaded, so the grid stays put
                                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(t["path"], 76, 100, True)
                                w[1].set_paintable(Gdk.Texture.new_for_pixbuf(pb))
                            except GLib.Error:
                                pass
                        mk = self.bk["marked"].get(t["n"])
                        w[2].set_text(t["label"] + (" ●" if mk else ""))
                if i == 0:
                    GLib.timeout_add(150, self.scroll_thumb_current)
                chunk(i + 1)

            self.bk_json(["book", "thumbs", key, str(a), str(a + 39)], got)

        chunk()
        self.mark_thumb_current()

    def mark_thumb_current(self):
        on = [x["data"]["n"] for x in self.slots()]
        for n, (b, _p, _l) in (self.bk.get("thumb_widgets") or {}).items():
            (b.add_css_class if n in on else b.remove_css_class)("cur")
        GLib.timeout_add(120, self.scroll_thumb_current)

    def scroll_thumb_current(self):
        """The current page's thumbnail in view (in the middle), unless it is already visible."""
        w = (self.bk.get("thumb_widgets") or {}).get(self.bk["n"])
        if not w:
            return False
        ok, r = w[0].compute_bounds(self.bk_grid)
        if ok:
            adj = self.bk_grid_sc.get_vadjustment()
            top, h = r.get_y(), r.get_height()
            if not adj.get_value() <= top <= adj.get_value() + adj.get_page_size() - h:
                adj.set_value(max(0, top - adj.get_page_size() / 2 + h / 2))
        return False

    # ---------------------------------------------------------------- marks --
    def marks_of(self, kind):
        return ((self.bk["data"] or {}).get("marks") or {}).setdefault(kind, [])

    def bk_page_data(self, n):
        """Page n if it is on screen."""
        return next((x["data"] for x in self.slots() if x["data"]["n"] == n), None)

    def keep_undo(self, kind, items=None):
        """One step back: the marks of a kind as they are now on the active page (or as they were: items)."""
        self.bk["undo"].append([(self.bk["n"], kind, json.loads(json.dumps(self.marks_of(kind) if items is None else items)))])

    def save_kind(self, kind, items, undo=True):
        if not self.bk["edit"]:
            return self.toast("reading: Ctrl+E to edit")
        if undo:
            self.keep_undo(kind)
        self.bk_put_marks(self.bk["n"], kind, items)
        if kind != "claude":
            self.sync_soon()
        return None

    def bk_put_marks(self, n, kind, items):
        """A kind of mark on page n: on screen at once, written in the background (one process after the other)."""
        d = self.bk_page_data(n)
        if d is not None:
            d.setdefault("marks", {})[kind] = items
        clean = [{k: v for k, v in x.items() if not k.startswith("_") and k != "plain"} for x in items]
        self.bk_write(self.bk["key"], n, kind, clean)
        self.bk_canvas.queue_draw()
        if d is not None:
            m = d["marks"]
            has = any(m.get(k) for k in ("sketch", "text", "notes", "stamps"))
            if has or m.get("claude"):
                self.bk["marked"][n] = "mine" if has else "claude"
            else:
                self.bk["marked"].pop(n, None)
            self.fill_marked()

    def bk_write(self, key, n, kind, items):
        """`learn book mark` off the main loop: 0.15 s a stroke froze the pen. Of several changes to the same page and kind
        waiting, only the last is written; the thread is no daemon, so closing the window still writes what waits."""
        w = self.bk.setdefault("writes", {"todo": {}, "lock": threading.Lock(), "on": False})
        with w["lock"]:
            w["todo"][(key, n, kind)] = items
            if w["on"]:
                return
            w["on"] = True

        def go():
            while True:
                with w["lock"]:
                    if not w["todo"]:
                        w["on"] = False
                        return
                    (k, n_, kind_), items_ = w["todo"].popitem()
                p = subprocess.run([LEARN, "book", "mark", k, str(n_), kind_], input=json.dumps(items_, ensure_ascii=False), capture_output=True, text=True)
                if p.returncode != 0:
                    GLib.idle_add(lambda e=p.stderr.strip()[:200]: (self.say(f"a mark was not saved: {e}"), False)[1])

        threading.Thread(target=go).start()

    def bk_writing(self):
        w = self.bk.get("writes")
        return bool(w and (w["on"] or w["todo"]))

    def book_undo(self):
        if not self.bk["edit"]:
            return self.toast("reading: Ctrl+E to edit")
        if not self.bk["undo"]:
            return self.toast("nothing to undo")
        step = self.bk["undo"].pop()
        for n, kind, items in step:
            k = next((i for i, x in enumerate(self.slots()) if x["data"]["n"] == n), None)
            if k is not None:
                self.activate(k)
            self.bk_put_marks(n, kind, items)
        self.sync_soon()
        on = {x["data"]["n"] for x in self.slots()}
        self.toast("undone" if step[0][0] in on else f"undone on p. {self.label_of(step[0][0])}")
        return None

    def clear_claude(self):
        """Claude's strokes and labels off the pages you see (here and in digi4school)."""
        gone = 0
        for slot in self.slots():
            d = slot["data"]
            m = d["marks"]
            if not any(x.get("by") == "claude" for k in ("sketch", "text") for x in m.get(k) or []):
                continue
            gone += 1
            self.bk["undo"].append([(d["n"], k, json.loads(json.dumps(m.get(k) or []))) for k in ("sketch", "text")])
            for k in ("sketch", "text"):
                m[k] = [x for x in m.get(k) or [] if x.get("by") != "claude"]
            self.bk_write(self.bk["key"], d["n"], "claude", [])
            if any(m.get(k) for k in ("sketch", "text", "notes", "stamps")):
                self.bk["marked"][d["n"]] = "mine"
            else:
                self.bk["marked"].pop(d["n"], None)
        if not gone:
            return self.toast("no marks of Claude's here")
        self.fill_marked()
        self.bk_canvas.queue_draw()
        self.sync_soon()
        self.toast("Claude's marks removed")

    # ---------------------------------------------------------------- zoom --
    def book_fit(self, fit):
        if isinstance(fit, float):
            self.bk["fit"] = None
            self.bk["zoom"] = fit
            self.apply_zoom()
        else:
            self.bk["fit"] = fit
            self.book_zoom(None)

    def page_offset(self, z):
        """Where the page starts inside the scrolled area at zoom z: centred while narrower than the view, 16 from the top."""
        vw = self.bk_scroll.get_width() or 900
        return max(0.0, (vw - self.content_size()[0] * z) / 2), 16.0

    def book_zoom(self, factor, anchor=None):
        """factor: zoom by it, keeping the page point under `anchor` (the pointer, in the view's coordinates; else the
        middle of the view) where it is. None: re-apply the fit."""
        d = self.bk["data"]
        if not d:
            return
        if factor:
            self.bk["fit"] = None
            z0 = self.bk["zoom"]
            z1 = min(4.0, max(0.25, z0 * factor))
            h, v = self.bk_scroll.get_hadjustment(), self.bk_scroll.get_vadjustment()
            ax, ay = anchor or (h.get_page_size() / 2, v.get_page_size() / 2)
            ox0, oy0 = self.page_offset(z0)
            pend = self.bk.get("pending_scroll")  # quick wheel turns: start from where the last zoom is going
            hv, vv = (pend[0], pend[1]) if pend and time.time() - pend[2] < 0.4 else (h.get_value(), v.get_value())
            px_, py_ = (hv + ax - ox0) / z0, (vv + ay - oy0) / z0  # the page point under the anchor
            self.bk["zoom"] = z1
            ox1, oy1 = self.page_offset(z1)
            self.bk["pending_scroll"] = (ox1 + px_ * z1 - ax, oy1 + py_ * z1 - ay, time.time())
            self.apply_zoom()
            self.apply_pending_scroll()
            return
        elif self.bk["fit"]:
            # the palette's gutter on both sides, so the page stays centred; in a narrow place it lies below
            aw = (self.bk_scroll.get_width() or 900) - 2 * (14 if self.bk.get("narrow") else 72)
            ah = (self.bk_scroll.get_height() or 700) - 34
            cw, ch = self.content_size()
            self.bk["zoom"] = max(0.15, aw / cw if self.bk["fit"] == "width" else min(aw / cw, ah / ch))
        self.apply_zoom()

    def apply_pending_scroll(self):
        """After a zoom the scrolled area grows only once GTK lays it out: set the position again when it has
        (the adjustments' "changed"), for a moment, so the point under the pointer stays put."""
        p = self.bk.get("pending_scroll")
        if not p:
            return
        if time.time() - p[2] > 0.4:
            self.bk["pending_scroll"] = None
            return
        self.bk_scroll.get_hadjustment().set_value(p[0])
        self.bk_scroll.get_vadjustment().set_value(p[1])

    def apply_zoom(self):
        d = self.bk["data"]
        if not d:
            return
        z = self.bk["zoom"]
        cw, ch = self.content_size()
        self.bk_canvas.set_content_width(int(cw * z))
        self.bk_canvas.set_content_height(int(ch * z))
        self.bk_zoom_btn.set_label({"width": "Fit width", "page": "Fit page"}.get(self.bk["fit"], f"{round(z * 100)}%"))
        self.bk_canvas.queue_draw()

    def bk_refit(self):
        """While a fit is on, follow the room the page has (panels sliding, the window resized)."""
        if self.bk["fit"] and self.bk["data"]:
            w = (self.bk_scroll.get_width(), self.bk_scroll.get_height())
            if w != self.bk["last_w"]:
                self.bk["last_w"] = w
                self.bk_narrow(w[0] < 620)
                self.bk_make_room(self.bk.get("last_side", "right"))
                self.book_zoom(None)
        return True

    def bk_width(self, w):
        """A narrow window: the buttons above the page without their words (their tooltips say them)."""
        for b in (self.bk_read, self.bk_edit, self.bk_tr):
            b.get_child().text_label.set_visible(w >= 1150)
        self.show_released()

    def bk_narrow(self, on):
        """Little room: the tools lie in a row under the page instead of beside it."""
        if on == bool(self.bk.get("narrow")):
            return
        self.bk["narrow"] = on
        flat_, up = Gtk.Orientation.HORIZONTAL, Gtk.Orientation.VERTICAL
        self.bk_palette.set_orientation(flat_ if on else up)
        self.bk_edit_only[2].set_orientation(up if on else flat_)  # the line between tools and colour
        self.bk_palette.set_halign(Gtk.Align.CENTER if on else Gtk.Align.START)
        self.bk_palette.set_valign(Gtk.Align.END if on else Gtk.Align.CENTER)
        self.bk_canvas.set_margin_bottom(76 if on else 16)  # the end of the page can be scrolled clear of them

    def book_scroll(self, c, dx, dy):
        if c.get_current_event_state() & Gdk.ModifierType.CONTROL_MASK:
            self.book_zoom(1.1 if dy < 0 else 1 / 1.1, self.bk.get("ptr"))
            return True
        return False

    # ----------------------------------------------------------------- pan --
    def pan_begin(self, g, x, y):
        btn = g.get_current_button()
        if self.bk.get("moving"):  # the press was on a note or a text: that moves, not the page
            self.bk["pan"] = None
            return
        if btn == 2 or (btn == 1 and self.bk["tool"] == "view"):
            h, v = self.bk_scroll.get_hadjustment(), self.bk_scroll.get_vadjustment()
            self.bk["pan"] = (h.get_value(), v.get_value())
            self.bk_scroll.set_cursor(Gdk.Cursor.new_from_name("grabbing"))
        else:
            self.bk["pan"] = None

    def pan_update(self, g, dx, dy):
        if self.bk.get("pan"):
            h0, v0 = self.bk["pan"]
            self.bk_scroll.get_hadjustment().set_value(h0 - dx)
            self.bk_scroll.get_vadjustment().set_value(v0 - dy)

    def pan_end(self, g, dx, dy):
        if self.bk.get("pan"):
            self.bk["pan"] = None
            self.bk_scroll.set_cursor(None)

    def to_page(self, x, y, pick=False):
        """Canvas pixels -> a point on the active page (pick: the page under the pointer becomes the active one)."""
        z = self.bk["zoom"] or 1
        if pick:
            self.activate(self.slot_at(x))
        return x / z - self.slot_x(self.bk.get("active", 0)), y / z

    # ------------------------------------------------------------ spread --
    def slots(self):
        """The pages on screen: one, or two side by side (a spread). Each {data, pix}."""
        if self.bk.get("slots"):
            return self.bk["slots"]
        return [{"data": self.bk["data"], "pix": self.bk["pix"]}] if self.bk["data"] and self.bk["pix"] else []

    def slot_x(self, k):
        """Where page k of the spread starts, in page units (the pages sit GAP apart)."""
        return sum(s["data"]["w"] + GAP for s in self.slots()[:k])

    def slot_at(self, x):
        z = self.bk["zoom"] or 1
        sl = self.slots()
        for k in range(len(sl) - 1, 0, -1):
            if x / z >= self.slot_x(k) - GAP / 2:
                return k
        return 0

    def content_size(self):
        sl = self.slots()
        if not sl:
            return 844, 1125
        return sum(s["data"]["w"] for s in sl) + GAP * (len(sl) - 1), max(s["data"]["h"] for s in sl)

    def activate(self, k):
        """The page your tools work on (in a spread: the one you clicked). Claude and the page number have both."""
        sl = self.slots()
        if k >= len(sl) or (k == self.bk.get("active", 0) and self.bk["data"] is sl[k]["data"]):
            return
        self.bk["active"] = k
        self.bk["data"], self.bk["pix"] = sl[k]["data"], sl[k]["pix"]
        self.bk["n"] = self.bk["data"]["n"]
        self.show_where()
        self.bk_canvas.queue_draw()

    def pair(self, d):
        """The two pages of the spread page d belongs to: the even printed page on the left, as in the book."""
        if self.bk.get("parity") is None or self.bk.get("parity_key") != self.bk["key"]:
            lab = d.get("label", "")
            if lab.isdigit():
                self.bk["parity"] = d["n"] % 2 if int(lab) % 2 == 0 else 1 - d["n"] % 2
                self.bk["parity_key"] = self.bk["key"]
        par = self.bk.get("parity") if self.bk.get("parity_key") == self.bk["key"] else 0
        n = d["n"]
        left = n if n % 2 == (par or 0) else n - 1
        return [x for x in (left, left + 1) if 1 <= x <= d["pages"]]

    def turn(self, step):
        """The next or previous page; in a spread the next or previous two."""
        sl = self.slots()
        if self.bk["ui"].get("spread") and sl:
            ns = [x["data"]["n"] for x in sl]
            self.book_page(max(ns) + 1 if step > 0 else min(ns) - 1)
        else:
            self.book_page(self.bk["n"] + step)

    def toggle_spread(self, on=None):
        on = (not self.bk["ui"].get("spread")) if on is None else on
        self.bk["ui"]["spread"] = on
        self.save_ui()
        if self.bk_spread.get_active() != on:
            self.bk_spread.set_active(on)
        if self.bk["data"]:
            self.book_page(self.bk["n"])
        self.toast("two pages" if on else "one page")

    # ----------------------------------------------------------------- draw --
    def draw_book(self, _a, cr, w, h):
        sl = self.slots()
        if not sl:
            return
        z = self.bk["zoom"]
        self.bk["hits"] = []
        act = self.bk.get("active", 0)
        area = self.bk["area"]
        for k, slot in enumerate(sl):
            cr.save()
            cr.translate(self.slot_x(k) * z, 0)
            self.bk["hit_slot"] = k
            self.draw_page(cr, slot["data"], slot["pix"], k == act)
            dr = self.bk["drag"]
            if k == act and dr and dr.get("end") and self.bk["tool"] == "ask":
                self.draw_area(cr, *self.area_of(dr["start"], dr["end"], slot["data"]))
            elif area and area["n"] == slot["data"]["n"]:
                self.draw_area(cr, *area["rect"])
            cr.restore()

    def draw_area(self, cr, x, y, w, h):
        """The part of the page you ask Claude about."""
        z = self.bk["zoom"]
        cr.rectangle(x * z, y * z, w * z, h * z)
        cr.set_source_rgba(0.2, 0.4, 1, 0.10)
        cr.fill_preserve()
        cr.set_source_rgba(0.2, 0.4, 1, 0.9)
        cr.set_line_width(2)
        cr.set_dash([7, 4])
        cr.stroke()
        cr.set_dash([])

    def area_of(self, a, b, d):
        """The box between two points, kept on the page: (x, y, w, h)."""
        x0, x1 = sorted(min(max(p[0], 0), d["w"]) for p in (a, b))
        y0, y1 = sorted(min(max(p[1], 0), d["h"]) for p in (a, b))
        return x0, y0, x1 - x0, y1 - y0

    def set_area(self, area):
        self.bk["area"] = area
        self.bk_area_row.set_visible(bool(area))
        if area:
            self.bk_area_lb.set_text(f"about the part you selected on p. {area['label']}")
            self.bk_panel("right", True)
            self.bk_q.grab_focus()
        self.bk_canvas.queue_draw()

    def draw_page(self, cr, d, pix, active):
        z = self.bk["zoom"]
        self.bk["page_w"] = d["w"]  # texts and notes wrap at the page's right edge
        cr.save()
        cr.scale(d["w"] * z / pix.get_width(), d["h"] * z / pix.get_height())
        Gdk.cairo_set_source_pixbuf(cr, pix, 0, 0)
        cr.paint()
        cr.restore()
        cr.save()
        cr.scale(z, z)
        m = d.get("marks") or {}
        for x, y, w, h in (self.bk.get("found") or {}).get(d["n"], []):  # what Find found
            cr.set_source_rgba(1, 0.6, 0, 0.35)
            cr.rectangle(x - 2, y - 2, w + 4, h + 4)
            cr.fill()

        def shown(x):  # Claude's marks are digi4school marks too, tagged "by": "claude"
            return self.bk["show_claude"] if isinstance(x, dict) and x.get("by") == "claude" else self.bk["show_mine"]

        for s in m.get("sketch") or []:
            if shown(s):
                self.draw_stroke(cr, s)
        for i, t in enumerate(m.get("text") or []):
            if shown(t):
                self.draw_text(cr, t, i)
        if self.bk["show_mine"]:
            for st in m.get("stamps") or []:
                cr.set_source_rgb(*css_rgb(st.get("color")))
                self.pango_at(cr, STAMPS.get(st.get("stamp", ""), "●"), px(st.get("left")), px(st.get("top")), px(st.get("size")) or 20)
            for i, nt in enumerate(m.get("notes") or []):
                self.draw_note(cr, nt, i)
        if self.bk["show_claude"]:
            for c in m.get("claude") or []:
                self.draw_claude(cr, c)
        dr = self.bk["drag"]
        if active and dr and dr.get("pts") and self.bk["tool"] in ("pen", "marker"):
            self.draw_stroke(cr, self.stroke_of(dr["pts"]))
        elif active and dr and self.bk["tool"] == "box" and dr.get("end"):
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

    def draw_text(self, cr, t, i=None):
        """A text box in its font (Klee One, installed by modules/desktop.nix): its line height is the browser's."""
        cr.set_source_rgb(*css_rgb(t.get("color")))
        x, y = px(t.get("left")), px(t.get("top"))
        room = max(40.0, (self.bk.get("page_w") or 844) - x - 6)  # as in the browser: no wider than the page leaves
        ext = self.pango_at(cr, t.get("plain") or "", x, y, px(t.get("size")) or 15, t.get("font-family") or "Klee One", room)
        if i is not None:
            self.bk["hits"].append((self.bk.get("hit_slot", 0), "text", i, x - 3, y - 3, x + max(ext.width, 12) + 3, y + max(ext.height, 12) + 3))

    def draw_note(self, cr, nt, i=None):
        """A sticky note: a small folded note on the page; open (pinned, or while you read it) a paper card beside it."""
        x, y = px(nt.get("left")), px(nt.get("top"))
        col = css_rgb(nt.get("color"), (1, 1, 0))
        dark = tuple(c * 0.72 for c in col)
        # the note: shadow, paper, the folded corner, two lines
        cr.set_source_rgba(0, 0, 0, 0.22)
        self.rr(cr, x + 1.5, y + 2, 24, 24, 3)
        cr.fill()
        cr.set_source_rgb(*col)
        cr.move_to(x + 3, y)
        cr.line_to(x + 24, y)
        cr.line_to(x + 24, y + 17)
        cr.line_to(x + 17, y + 24)
        cr.line_to(x + 3, y + 24)
        cr.arc_negative(x + 3, y + 21, 3, math.pi / 2, math.pi)
        cr.line_to(x, y + 3)
        cr.arc(x + 3, y + 3, 3, math.pi, 3 * math.pi / 2)
        cr.fill()
        cr.set_source_rgb(*dark)
        cr.move_to(x + 24, y + 17)
        cr.line_to(x + 17, y + 17)
        cr.line_to(x + 17, y + 24)
        cr.close_path()
        cr.fill()
        cr.set_source_rgba(0, 0, 0, 0.45)
        cr.set_line_width(1.2)
        for ly, lw in ((8, 12), (12.5, 8)):
            cr.move_to(x + 6, y + ly)
            cr.line_to(x + 6 + lw, y + ly)
            cr.stroke()
        hit = [x - 2, y - 2, x + 26, y + 26]
        if nt.get("open") == "true" or nt.get("_show"):
            tw = max(px(nt.get("tWidth")) or 200, 120)
            cx, cy = x + 30, y
            pw = self.bk.get("page_w") or 844
            if cx + tw > pw - 6:  # no room on the right: narrower, or open to the left of the note
                if pw - 6 - cx >= 140:
                    tw = pw - 6 - cx
                else:
                    tw = min(tw, max(120.0, x - 10))
                    cx = x - 6 - tw
            lay = PangoCairo.create_layout(cr)
            fd = Pango.FontDescription.from_string("sans")
            fd.set_absolute_size(12.5 * Pango.SCALE)
            lay.set_font_description(fd)
            lay.set_width(int((tw - 20) * Pango.SCALE))
            lay.set_wrap(Pango.WrapMode.WORD_CHAR)
            lay.set_text(nt.get("plain") or "", -1)
            th = max(px(nt.get("tHeight")) or 60, lay.get_pixel_extents()[1].height + 22, 44)
            cr.set_source_rgba(0, 0, 0, 0.25)
            self.rr(cr, cx + 2, cy + 3, tw, th, 4)
            cr.fill()
            cr.set_source_rgb(*col)
            self.rr(cr, cx, cy, tw, th, 4)
            cr.fill()
            cr.set_source_rgba(*dark, 1)
            self.rr(cr, cx, cy, tw, 5, 2)
            cr.fill()
            cr.set_source_rgb(0.12, 0.12, 0.12)
            cr.move_to(cx + 10, cy + 11)
            PangoCairo.show_layout(cr, lay)
            if nt.get("open") == "true":  # pinned: a small pin on the card
                cr.set_source_rgba(0, 0, 0, 0.5)
                cr.arc(cx + tw - 9, cy + 12, 2.5, 0, 2 * math.pi)
                cr.fill()
            hit = [min(x - 2, cx), y - 2, max(x + 26, cx + tw), max(y + 26, cy + th)]
        if i is not None:
            self.bk["hits"].append((self.bk.get("hit_slot", 0), "notes", i, *hit))

    def rr(self, cr, x, y, w, h, r):
        cr.new_sub_path()
        cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
        cr.close_path()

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
    def set_edit(self, on):
        """Reading or editing. Reading: the palette has only what changes nothing."""
        if on == self.bk["edit"]:
            return
        self.bk["edit"] = on
        self.bk["drag"] = self.bk["moving"] = None
        if not on and self.bk["tool"] not in READ_TOOLS:
            self.bk_tool_buttons["view"].set_active(True)
        for w in self.bk_edit_only:
            w.set_visible(on)
        self.toast("editing: your tools are on the left" if on else "reading")

    def set_tool(self, t):
        self.bk["tool"] = t
        if t == "marker" and self.bk["color"] in ("#0000ff", "#000000"):
            self.set_color("#ffff00")
        elif t == "pen" and self.bk["color"] in ("#ffff00", "#ff8faa"):
            self.set_color("#0000ff")
        if hasattr(self, "bk_canvas"):
            self.bk["cursor_now"] = None
            self.bk_canvas.set_cursor(Gdk.Cursor.new_from_name(self.tool_cursor()))
            if t != "view":
                self.toast(dict((x[0], x[2]) for x in TOOLS)[t].split(":")[0].split(" ·")[0])

    def set_color(self, hx):
        self.bk["color"] = hx
        if hasattr(self, "bk_color_sw"):
            self.bk_color_sw.hx = hx
            self.bk_color_sw.queue_draw()

    def stroke_of(self, pts):
        marker = self.bk["tool"] == "marker"
        path = "M" + "L".join(f"{x:.2f},{y:.2f}" for x, y in pts)
        return {"type": "path", "fill": "none", "stroke": self.bk["color"], "path": path,
                "stroke-opacity": 0.4 if marker else 1, "stroke-width": 15 if marker else self.bk["width"],
                "stroke-linecap": "round", "stroke-linejoin": "round", "transform": []}

    def box_of(self, a, b):
        (x0, y0), (x1, y1) = a, b
        return {"type": "path", "fill": "none", "stroke": self.bk["color"],
                "path": f"M{x0:.2f},{y0:.2f}L{x1:.2f},{y0:.2f}L{x1:.2f},{y1:.2f}L{x0:.2f},{y1:.2f}L{x0:.2f},{y0:.2f}",
                "stroke-opacity": 1, "stroke-width": self.bk["width"], "stroke-linecap": "round", "stroke-linejoin": "round",
                "transform": []}

    def hit_at(self, p, kinds=("notes", "text"), slot=None):
        """The topmost note or text box at page point p (on the active page, or `slot`): (kind, index) or None."""
        slot = self.bk.get("active", 0) if slot is None else slot
        for k, kind, i, x0, y0, x1, y1 in reversed(self.bk.get("hits") or []):
            if k == slot and kind in kinds and x0 <= p[0] <= x1 and y0 <= p[1] <= y1:
                return kind, i
        return None

    def book_drag_begin(self, g, x, y):
        if not self.bk["data"]:
            return
        self.bk_canvas.grab_focus()
        p = self.to_page(x, y, pick=True)
        self.bk["drag"] = {"start": p, "pts": [p], "end": None}
        self.bk["moving"] = None
        t = self.bk["tool"]
        if self.bk["edit"] and t in ("view", "text", "note"):
            hit = self.hit_at(p)
            if hit:  # a note or a text: drag moves it, a click edits it
                kind, i = hit
                item = self.marks_of(kind)[i]
                self.bk["moving"] = {"kind": kind, "i": i, "p0": p, "lt": (px(item.get("left")), px(item.get("top"))),
                                     "moved": False, "before": json.loads(json.dumps(self.marks_of(kind)))}
                self.bk_canvas.set_cursor(Gdk.Cursor.new_from_name("grabbing"))
                return
        if t == "eraser":
            if not self.bk["edit"]:
                return self.toast("reading: Ctrl+E to edit")
            self.bk["drag"]["before"] = {k: json.loads(json.dumps(self.marks_of(k))) for k in ("sketch", "text", "notes", "stamps")}
            self.bk["drag"]["erased"] = set()
            self.erase_at(p)

    def book_drag_update(self, g, dx, dy):
        dr = self.bk["drag"]
        if not dr:
            return
        _ok, sx, sy = g.get_start_point()
        p = self.to_page(sx + dx, sy + dy)
        mv = self.bk.get("moving")
        if mv:
            ddx, ddy = p[0] - mv["p0"][0], p[1] - mv["p0"][1]
            if abs(ddx) + abs(ddy) > 2:
                mv["moved"] = True
            item = self.marks_of(mv["kind"])[mv["i"]]
            item["left"] = f"{mv['lt'][0] + ddx:.3f}px"
            item["top"] = f"{mv['lt'][1] + ddy:.3f}px"
            self.bk_canvas.queue_draw()
            return
        dr["end"] = p
        if self.bk["tool"] in ("pen", "marker"):
            lx, ly = dr["pts"][-1]
            if abs(p[0] - lx) + abs(p[1] - ly) > 1.2:
                dr["pts"].append(p)
        elif self.bk["tool"] == "eraser" and "erased" in dr:
            self.erase_at(p)
        self.bk_canvas.queue_draw()

    def book_drag_end(self, g, dx, dy):
        dr, self.bk["drag"] = self.bk["drag"], None
        mv, self.bk["moving"] = self.bk.get("moving"), None
        if not dr or not self.bk["data"]:
            return
        if mv:
            self.bk_canvas.set_cursor(Gdk.Cursor.new_from_name(self.tool_cursor()))
            if mv["moved"]:
                self.keep_undo(mv["kind"], mv["before"])
                self.save_kind(mv["kind"], self.marks_of(mv["kind"]), undo=False)
                self.toast("moved")
            else:
                self.item_editor(mv["kind"], mv["i"], dr["start"])
            return
        t = self.bk["tool"]
        moved = abs(dx) + abs(dy) > 3
        if t == "eraser" and dr.get("erased"):  # the whole drag is one step back
            self.bk["undo"].append([(self.bk["n"], k, dr["before"][k]) for k in sorted(dr["erased"])])
            for k in sorted(dr["erased"]):
                self.bk_put_marks(self.bk["n"], k, self.marks_of(k))
            self.sync_soon()
            return
        if t == "ask":
            rect = self.area_of(dr["start"], dr.get("end") or dr["start"], self.bk["data"])
            if min(rect[2:]) >= 8:
                self.bk_tool_buttons["view"].set_active(True)
                self.set_area({"n": self.bk["n"], "label": self.bk["data"]["label"], "rect": rect})
            else:
                self.toast("drag a box around the part you mean")
                self.bk_canvas.queue_draw()
            return
        if not self.bk["edit"]:
            hit = None if moved else self.hit_at(dr["start"], ("notes",))
            if hit:  # reading: a click opens a sticky note, another one closes it
                nt = self.marks_of("notes")[hit[1]]
                nt["_show"] = not nt.get("_show")
                self.bk_canvas.queue_draw()
            return
        if t in ("pen", "marker") and len(dr["pts"]) > 1:
            self.save_kind("sketch", self.marks_of("sketch") + [self.stroke_of(dr["pts"])])
        elif t == "box" and moved and dr.get("end"):
            self.save_kind("sketch", self.marks_of("sketch") + [self.box_of(dr["start"], dr["end"])])
        elif t in ("text", "note") and not moved:
            self.item_editor(t if t == "text" else "notes", None, dr["start"])
        self.bk_canvas.queue_draw()

    def book_hover(self, _c, x, y):
        """The pointer says what a click does: a hand over notes and texts you can move or edit."""
        if not self.bk["data"] or self.bk.get("moving"):
            return
        k = self.slot_at(x)
        z = self.bk["zoom"] or 1
        edit = self.bk["edit"]
        over = self.bk["tool"] in ("view", "text", "note") and self.hit_at((x / z - self.slot_x(k), y / z), ("notes", "text") if edit else ("notes",), slot=k)
        name = ("grab" if edit else "pointer") if over else self.tool_cursor()
        if name != self.bk.get("cursor_now"):
            self.bk["cursor_now"] = name
            self.bk_canvas.set_cursor(Gdk.Cursor.new_from_name(name))

    def tool_cursor(self):
        return {"view": "default", "text": "text", "note": "copy", "eraser": "cell"}.get(self.bk["tool"], "crosshair")

    def erase_at(self, p):
        """What the eraser touches goes, on screen; book_drag_end writes it."""
        x, y = p
        gone = self.bk["drag"]["erased"]
        sk = self.marks_of("sketch")
        keep = [s for s in sk if not any(near_line(x, y, sub, 8) for sub in parse_path(s.get("path", "")))]
        if len(keep) != len(sk):
            sk[:] = keep
            gone.add("sketch")
        hit = self.hit_at(p)
        if hit:
            kind, i = hit
            del self.marks_of(kind)[i]
            self.bk["hits"] = []  # the boxes of what is left are drawn anew
            gone.add(kind)
        st = self.marks_of("stamps")
        keep = [t for t in st if not (px(t.get("left")) - 4 <= x <= px(t.get("left")) + 24 and px(t.get("top")) - 4 <= y <= px(t.get("top")) + 24)]
        if len(keep) != len(st):
            st[:] = keep
            gone.add("stamps")
        self.bk_canvas.queue_draw()

    def item_editor(self, kind, i, p):
        """Write or change a sticky note or a text on the page: its text, colour, size, (notes) pinned open; or delete it."""
        items = self.marks_of(kind)
        item = dict(items[i]) if i is not None else {}
        note = kind == "notes"
        if note and i is not None:  # show it while it is edited
            items[i]["_show"] = True
            self.bk_canvas.queue_draw()
        pop = Gtk.Popover()
        pop.set_parent(self.bk_canvas)
        z = self.bk["zoom"]
        rect = Gdk.Rectangle()
        ax, ay = (px(item.get("left")), px(item.get("top"))) if item else p
        ax += self.slot_x(self.bk.get("active", 0))
        rect.x, rect.y, rect.width, rect.height = int(ax * z), int(ay * z), int(26 * z) if note else 1, int(26 * z) if note else 1
        pop.set_pointing_to(rect)
        b = margins(vbox(8), 10)
        b.add_css_class("noteedit")
        head = hbox(8)
        head.append(icon("note" if note else "text", 18))
        head.append(label(("Sticky note" if note else "Text on the page") + (" · new" if i is None else ""), "b", hexpand=True))
        state = {"color": item.get("color") or ("rgb(255, 255, 175)" if note else hex_to_css(self.bk["color"] if self.bk["color"] not in ("#ffff00", "#ff8faa") else "#0000ff")),
                 "open": item.get("open", "false"), "size": item.get("size", "15px"), "font": item.get("font-family", "Klee One"),
                 "w": item.get("tWidth", "220px"), "h": item.get("tHeight", "120px")}

        def delete():
            pop.popdown()
            cur = list(self.marks_of(kind))
            del cur[i]
            self.save_kind(kind, cur)
            self.toast("deleted · Ctrl+Z brings it back")

        if i is not None:
            head.append(ibutton("trash", delete, "Delete it (Ctrl+Z brings it back)", cls="flat destructive"))
        b.append(head)
        tv = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, accepts_tab=False)
        tv.set_size_request(300, 110)
        tv.add_css_class("editor")
        for s_ in ("top", "bottom", "left", "right"):
            getattr(tv, f"set_{s_}_margin")(8)
        tv.get_buffer().set_text(item.get("plain") or "")
        b.append(tv)

        sw = Gtk.Box(spacing=4)
        swatches = NOTE_COLORS if note else [hx for _n, hx in COLORS if hx not in ("#ffff00", "#ff8faa")]
        group = None
        for hx in swatches:
            cb = Gtk.ToggleButton(tooltip_text=hx, active=hex_to_css(hx) == state["color"].replace("  ", " "))
            cb.add_css_class("swatch")
            cb.set_child(swatch(hx, 18))
            if group:
                cb.set_group(group)
            group = group or cb
            cb.connect("toggled", lambda t, hx=hx: t.get_active() and state.update(color=hex_to_css(hx)))
            sw.append(cb)
        b.append(sw)

        opts = hbox(8)
        sizes = (("S", "160px", "90px", "11px"), ("M", "220px", "120px", "15px"), ("L", "300px", "180px", "22px"))
        sz = Gtk.Box(css_classes=["linked"])
        g2 = None
        for name, w_, h_, fs in sizes:
            cur = (state["w"] == w_) if note else (state["size"] == fs)
            tb = Gtk.ToggleButton(label=name, active=cur, tooltip_text="size")
            if g2:
                tb.set_group(g2)
            g2 = g2 or tb
            tb.connect("toggled", lambda t, w_=w_, h_=h_, fs=fs: t.get_active() and state.update(w=w_, h=h_, size=fs))
            sz.append(tb)
        opts.append(sz)
        if note:
            pin = itoggle("pin", "Keep it open on the page (also in digi4school)", text="open on the page", active=state["open"] == "true")
            pin.connect("toggled", lambda t: state.update(open="true" if t.get_active() else "false"))
            opts.append(pin)
        else:
            font = Gtk.Box(css_classes=["linked"])
            g3 = None
            for name, fam in (("handwriting", "Klee One"), ("print", "Arial")):
                tb = Gtk.ToggleButton(label=name, active=state["font"] == fam)
                if g3:
                    tb.set_group(g3)
                g3 = g3 or tb
                tb.connect("toggled", lambda t, fam=fam: t.get_active() and state.update(font=fam))
                font.append(tb)
            opts.append(font)
        b.append(opts)

        def save():
            buf = tv.get_buffer()
            text = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False).strip()
            pop.popdown()
            if not text:
                if i is not None:
                    return delete()
                return
            html = "<br>".join(GLib.markup_escape_text(ln) for ln in text.split("\n"))
            new = dict(item)
            new.pop("_show", None)
            if i is None:
                new.update(left=f"{p[0]:.3f}px", top=f"{p[1]:.3f}px")
            new.update(text=enc(html), plain=text, color=state["color"])
            if note:
                new.update(open=state["open"], tWidth=state["w"], tHeight=state["h"])
            else:
                new["size"] = state["size"]
                new["font-family"] = state["font"]
            cur = list(self.marks_of(kind))
            if i is None:
                cur.append(new)
            else:
                cur[i] = new
            self.save_kind(kind, cur)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", lambda _c, kv, _k, st: (save(), True)[1] if kv == Gdk.KEY_Return and st & Gdk.ModifierType.CONTROL_MASK else False)
        tv.add_controller(keys)
        row = hbox(6)
        row.append(label("Ctrl+Enter saves · Esc cancels" + (" · empty deletes" if i is not None else ""), "dim", hexpand=True))
        row.append(ibutton("check", save, "Save (Ctrl+Enter)", text="Save", cls="go"))
        b.append(row)
        pop.set_child(b)

        def closed(*_):
            if note and i is not None and i < len(self.marks_of(kind)):
                self.marks_of(kind)[i].pop("_show", None)
                self.bk_canvas.queue_draw()
            GLib.idle_add(pop.unparent)

        pop.connect("closed", closed)
        pop.popup()
        tv.grab_focus()
        buf = tv.get_buffer()
        buf.place_cursor(buf.get_end_iter())

    # ------------------------------------------------------------ cards --
    def chapter_pages(self):
        """The pages of the chapter you are in, as printed: "43-58" (24 at most, from the page you are on if it is longer)."""
        n = self.bk["data"]["n"]
        ch = self.chapter_of(n)
        if not ch:
            return None
        nxt = next((x["n"] for x in self.bk["toc"] if x["n"] > ch["n"] and x.get("depth", 0) <= ch.get("depth", 0)), self.bk["data"]["pages"] + 1)
        a = ch["n"] if nxt - ch["n"] <= 24 else n
        z = min(nxt - 1, a + 23)
        return f"#{a}-#{z}", ch["title"], z - a + 1

    def book_cards_dialog(self):
        d = self.bk["data"]
        if not d:
            return
        pop = Gtk.Popover()
        pop.set_parent(self.bk_chat_title)
        b = margins(vbox(6), 10)
        b.append(label("Cards from the book", "b"))
        b.append(label("Claude drafts them and finds the topic; you look at them before they are kept.", "dim", wrap=True))
        subs = [x for x in (learn_json("topics") or {}) if x not in ("quant", "coding")] or ["…"]
        sub = Gtk.DropDown.new_from_strings(subs)
        if d.get("subject") in subs:
            sub.set_selected(subs.index(d["subject"]))
        b.append(sub)

        def go(pages):
            pop.popdown()
            self.draft(["book", "cards", self.bk["key"], *pages.split(), subs[sub.get_selected()]], "Claude is reading the pages and drafting cards…")

        ns = [x["data"]["n"] for x in self.slots()]
        b.append(button(f"{'these pages' if len(ns) > 1 else 'this page'} ({self.pages_label()})",
                        lambda: go(f"#{ns[0]}-#{ns[-1]}" if len(ns) > 1 else f"#{ns[0]}"), None, "go"))
        ch = self.chapter_pages()
        if ch and ch[2] > 1:
            b.append(button(f"this chapter: {ch[1][:34]} ({ch[2]} pages)", lambda: go(ch[0]), "takes a few minutes; you can go on reading"))
        row = hbox(6)
        pages = Gtk.Entry(placeholder_text="or pages: 43-47", hexpand=True)
        pages.connect("activate", lambda *_: pages.get_text().strip() and go(pages.get_text().strip()))
        row.append(pages)
        row.append(button("draft", lambda: pages.get_text().strip() and go(pages.get_text().strip())))
        b.append(row)
        pop.set_child(b)
        pop.connect("closed", lambda *_: GLib.idle_add(pop.unparent))
        pop.popup()

    # ------------------------------------------------------------------ ask --
    def book_ask(self, question=None):
        if not self.bk["data"]:
            return self.say("open a page first")
        buf = self.bk_q.get_buffer()
        q = question or buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False).strip()
        if not q:
            return self.bk_q.grab_focus()
        if not self.bk_right.get_reveal_child():
            self.bk_panel("right", True)
        if self.bk["asking"]:
            return self.toast("Claude is still answering")
        if not question:
            buf.set_text("")
        key, ns, area = self.bk["key"], [x["data"]["n"] for x in self.slots()], self.bk["area"]
        args = [LEARN, "book", "ask", key, f"#{ns[0]}-#{ns[-1]}" if len(ns) > 1 else f"#{ns[0]}", q, "--json", "--chat", "--live"]
        if self.bk_drawq.get_active():
            args.append("--draw")
        if area:
            args.append(f"--area={area['n']}," + ",".join(f"{v:.1f}" for v in area["rect"]))
        proc = Gio.Subprocess.new(args, Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE)
        a = {"key": key, "q": q, "label": area["label"] if area else self.pages_label(), "n": area["n"] if area else ns[0], "area": bool(area),
             "text": "", "status": "reading the page…", "proc": proc, "res": None, "typed": not question}
        self.bk["asking"] = a
        self.bk_drawq.set_active(False)
        self.set_area(None)
        set_text(self.bk_send, "Stop")
        set_icon(self.bk_send, "close")
        self.fill_chat()
        out = Gio.DataInputStream.new(proc.get_stdout_pipe())

        def line(st, res):
            try:
                raw, _n = st.read_line_finish_utf8(res)
            except GLib.Error:
                raw = None
            if raw is None:
                return proc.get_stderr_pipe().read_bytes_async(4096, GLib.PRIORITY_DEFAULT, None, ended)
            try:
                self.ask_line(a, json.loads(raw))
            except ValueError:
                pass
            st.read_line_async(GLib.PRIORITY_DEFAULT, None, line)

        def ended(st, res):
            try:
                err = st.read_bytes_finish(res).get_data() or b""
            except GLib.Error:
                err = b""
            self.ask_done(a, err.decode("utf-8", "replace").strip())

        out.read_line_async(GLib.PRIORITY_DEFAULT, None, line)

    def ask_line(self, a, d):
        """One line of `learn book ask --live`: what Claude is doing, the answer so far, or the end."""
        if "answer" in d:
            a["res"] = d
            return
        a["text"], a["status"] = d.get("text", a["text"]), d.get("status", "writing…")
        if a is self.bk["asking"] and a["key"] == self.bk["key"] and a.get("lb"):
            adj = self.bk_chat_sc.get_vadjustment()
            low = adj.get_value() + adj.get_page_size() > adj.get_upper() - 60  # follow it, unless you scrolled up to read
            a["st"].set_text(a["status"])
            self.set_answer(a["lb"], a["text"])
            a["lb"].set_visible(bool(a["text"]))
            if low:
                self.chat_end()

    def ask_done(self, a, err):
        if a is not self.bk["asking"]:
            return  # stopped
        self.bk["asking"] = None
        set_text(self.bk_send, "Ask")
        set_icon(self.bk_send, "send")
        d, here = a["res"], a["key"] == self.bk["key"]
        if not here:
            return  # kept in that book's conversation
        self.bk["chat"] += [{"who": "me", "text": a["q"], "label": a["label"], "n": a["n"], "area": a["area"]},
                            {"who": "ai", "text": d["answer"] if d else "No answer: " + ((err.splitlines() or ["learn stopped"])[-1])[:300],
                             "looked": (d or {}).get("looked")}]
        self.fill_chat()
        if d and d.get("marks"):
            self.bk_claude.set_active(True)
            self.reload_marks()
            for n in d["pages"]:
                self.bk["marked"][n] = "both" if self.bk["marked"].get(n) in ("mine", "both") else "claude"
            self.fill_marked()
            self.sync_soon()
            self.toast(f"Claude marked {d['marks']} thing{'s' if d['marks'] != 1 else ''}")

    def stop_ask(self):
        """Stop Claude's answer; your question goes back into the box."""
        a = self.bk["asking"]
        if not a:
            return
        self.bk["asking"] = None
        a["proc"].send_signal(signal.SIGINT)  # learn then stops claude too
        set_text(self.bk_send, "Ask")
        set_icon(self.bk_send, "send")
        buf = self.bk_q.get_buffer()
        if a["typed"] and not buf.get_char_count():
            buf.set_text(a["q"])
        self.fill_chat()

    # ----------------------------------------------------------------- keys --
    def book_key(self, kv, state):
        """The window's key handler hands keys here while the Books page shows (before scrolling eats the arrows)."""
        ctrl = state & Gdk.ModifierType.CONTROL_MASK
        if ctrl and kv == Gdk.KEY_b:
            self.bk_panel("left", not self.bk_left.get_reveal_child())
            return True
        if ctrl and kv == Gdk.KEY_f and self.bk["data"]:
            self.bk_show_tab("find")
            self.bk_find.grab_focus()
            return True
        if isinstance(self.get_focus(), (Gtk.Text, Gtk.TextView, Gtk.Entry)):
            if ctrl and kv == Gdk.KEY_Return and self.get_focus() is self.bk_q:
                self.book_ask()
                return True
            return False
        if kv in (Gdk.KEY_Right, Gdk.KEY_Page_Down, Gdk.KEY_space):
            self.turn(1)
        elif kv in (Gdk.KEY_Left, Gdk.KEY_Page_Up, Gdk.KEY_BackSpace):
            self.bk["turned_by_key"] = kv == Gdk.KEY_Page_Up
            self.turn(-1)
        elif ctrl and kv == Gdk.KEY_e:
            if self.bk["data"] and not self.bk["drag"]:
                (self.bk_read if self.bk["edit"] else self.bk_edit).set_active(True)
        elif not ctrl and kv == Gdk.KEY_c:
            self.bk_panel("right", not self.bk_right.get_reveal_child())
        elif not ctrl and kv == Gdk.KEY_d:
            self.toggle_spread()
        elif kv == Gdk.KEY_Home and self.bk["data"]:
            self.book_page(1)
        elif kv == Gdk.KEY_End and self.bk["data"]:
            self.book_page(self.bk["data"]["pages"])
        elif ctrl and kv == Gdk.KEY_z:
            self.book_undo()
        elif ctrl and kv in (Gdk.KEY_plus, Gdk.KEY_equal):
            self.book_zoom(1.15)
        elif ctrl and kv == Gdk.KEY_minus:
            self.book_zoom(1 / 1.15)
        elif ctrl and kv == Gdk.KEY_g:
            self.bk_entry.grab_focus()
        elif not ctrl and kv in (Gdk.KEY_f, Gdk.KEY_F11):
            self.toggle_focus()
        elif not ctrl and kv in (Gdk.KEY_p, Gdk.KEY_h, Gdk.KEY_b, Gdk.KEY_t, Gdk.KEY_n, Gdk.KEY_e, Gdk.KEY_v, Gdk.KEY_a):
            t = {Gdk.KEY_a: "ask", Gdk.KEY_p: "pen", Gdk.KEY_h: "marker", Gdk.KEY_b: "box", Gdk.KEY_t: "text", Gdk.KEY_n: "note",
                 Gdk.KEY_e: "eraser", Gdk.KEY_v: "view"}[kv]
            if t in READ_TOOLS or self.bk["edit"]:
                self.bk_tool_buttons[t].set_active(True)
            else:
                self.toast("reading: Ctrl+E to edit")
        else:
            return False
        return True


def clear_flow(fb):
    while (c := fb.get_first_child()) is not None:
        fb.remove(c)
