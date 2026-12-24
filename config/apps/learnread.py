"""Reading for the ABA (a mixin of the learn window's Window, its methods start with rd_): the papers and documents of its folder page by page, its notes rendered (learnmd.py), with
highlights and notes, a search over all of them, the citation for a passage with the page number that is printed on it, and Claude on what you
selected. Highlights and places are in the folder's aba.json (config/learn/aba.py); the pages come from config/learn/pdfs.py."""

import json
import os
import subprocess

from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango

from hubgtk import button, clear, hbox, label, vbox
from learnbooks import fixed
from learncharts import P
from learnhomework import open_url
from learnkit import LEARN, edit_file, ell, padded, scrolled, section, set_rich, set_strings, step_async, text_view, tv_text
from learnmatura import tabbar
from learnmd import Doc
from learnview import PdfView, keep_side, side_open, work

import pdfs  # learnkit has put config/learn on the path

COLOURS = {"quote": "#ffd400", "idea": "#2ecc71", "method": "#3987e5", "ask": "#ff6b60"}
EACH = 20  # hits listed of one document; the others are counted
STATES = [("", "to read"), ("reading", "reading"), ("read", "read ✓")]


class ReadPage:
    rd = None  # the document that is open: a row of `files`
    rd_tab = "marks"
    rd_sel = None  # (text, page, rects)
    rd_every = False  # the highlights of all documents
    rd_later = None
    rd_place = None  # where you are in a document, not kept yet
    rd_off = 0
    rd_folding = False  # the list is folded by the page, not by you

    def rd_box(self):
        box = vbox(8, visible=False, vexpand=True)
        bar = hbox(6)
        self.rd_side = Gtk.ToggleButton(label="☰", active=True, tooltip_text="the documents")
        self.rd_side.connect("toggled", lambda b: self.rd and not self.rd_folding and keep_side("read", b.get_active()))
        bar.append(self.rd_side)
        self.rd_title = ell(label("", "b"), 60)
        bar.append(self.rd_title)
        self.rd_toc = Gtk.MenuButton(label="contents", visible=False)
        bar.append(self.rd_toc)
        pages = hbox(6, visible=False)  # a note has none, and before a document is open nothing has
        self.rd_pages = pages
        pages.append(button("‹", lambda: self.rd_view.goto(self.rd_view.now - 1), "the page before (Page up)"))
        self.rd_page = Gtk.Entry(width_chars=5, max_width_chars=5, xalign=0.5, tooltip_text="the page as it is printed; Enter goes there")
        self.rd_page.connect("activate", lambda e: self.rd_to(e.get_text()))
        pages.append(self.rd_page)
        self.rd_of = label("", "dim")
        pages.append(self.rd_of)
        pages.append(button("›", lambda: self.rd_view.goto(self.rd_view.now + 1), "the next page (Page down)"))
        pages.append(button("−", lambda: self.rd_view.zoom_by(1 / 1.15), "smaller (Ctrl+wheel)"))
        pages.append(button("fit", lambda: self.rd_view.fit(), "as wide as the place; again: only the text, without the page's margins (0)"))
        pages.append(button("+", lambda: self.rd_view.zoom_by(1.15), "bigger"))
        night = Gtk.ToggleButton(label="☾", tooltip_text="dark pages")
        night.connect("toggled", lambda b: (setattr(self.rd_view, "night", b.get_active()), self.rd_view.area.queue_draw()))
        pages.append(night)
        bar.append(pages)
        self.rd_out = button("open", lambda: self.rd and (edit_file(self.rd["path"]) if self.rd["kind"] == "text" else self.ab_show(self.rd["path"])))
        self.rd_out.set_visible(False)
        bar.append(self.rd_out)
        self.rd_more = Gtk.ToggleButton(label="▤", active=True, tooltip_text="highlights, Claude, the source")
        bar.append(self.rd_more)
        box.append(bar)

        row = Gtk.Box(spacing=10, vexpand=True)
        left = vbox(6)
        self.rd_find = Gtk.SearchEntry(placeholder_text="search all documents")
        self.rd_find.connect("activate", lambda *_: self.rd_search())
        self.rd_find.connect("search-changed", lambda e: None if e.get_text().strip() else self.rd_unfind())
        left.append(self.rd_find)
        self.rd_list = vbox(4)
        left.append(scrolled(self.rd_list))
        lw = fixed(left, 250)
        self.rd_side.bind_property("active", lw, "visible", 0)
        row.append(lw)
        self.rd_view = PdfView()
        self.rd_view.colours = COLOURS
        self.rd_view.on_page, self.rd_view.on_select, self.rd_view.on_mark = self.rd_at, self.rd_selected, self.rd_marked
        self.rd_text = vbox(0, valign=Gtk.Align.START)
        self.rd_words = {}  # notes half written: (what, document, highlight) -> text
        self.rd_notes = scrolled(padded(self.rd_text, 22))
        self.rd_notes.get_hadjustment().connect("changed", lambda *_: self.rd_measure())
        self.rd_notes.add_css_class("panel2")
        self.rd_stack = Gtk.Stack(hexpand=True, vexpand=True)
        self.rd_stack.add_named(self.rd_view, "pages")
        self.rd_stack.add_named(self.rd_notes, "text")
        self.rd_none = vbox(10, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.rd_stack.add_named(self.rd_none, "none")
        self.rd_stack.set_visible_child_name("none")
        row.append(self.rd_stack)
        right = vbox(8)
        self.rd_picked = vbox(6, visible=False)
        self.rd_picked.add_css_class("panel2")
        right.append(self.rd_picked)
        tabs, self.rd_tabs = tabbar([("marks", "Highlights"), ("claude", "Claude"), ("source", "Source")], self.rd_tab, lambda t: (setattr(self, "rd_tab", t), self.rd_panel()))
        right.append(tabs)
        self.rd_right = vbox(8)
        self.rd_rscroll = scrolled(self.rd_right)
        right.append(self.rd_rscroll)
        self.rd_askrow = hbox(6, visible=False)
        self.rd_entry = text_view()
        self.rd_entry.set_vexpand(False)
        self.rd_entry.set_size_request(-1, 70)
        self.rd_entry.set_hexpand(True)
        self.rd_askrow.append(self.rd_entry)
        self.rd_askrow.append(button("ask", self.rd_ask, "Ctrl+Enter", "go"))
        right.append(self.rd_askrow)
        rw = fixed(right, 320)
        self.rd_more.bind_property("active", rw, "visible", 0)
        row.append(rw)
        box.append(row)
        self.rd_bubbles = vbox(8)
        self.rd_chat = None
        return box

    # ------------------------------------------------------------ the list --
    def rd_docs(self):
        first = {"literature": 0, "paper": 1, "expose": 2}
        return sorted((f for f in self.ab["files"] if f["kind"] in ("pdf", "image", "text")), key=lambda f: (first.get(f["group"], 3), f["kind"] == "text", f["group"], f["name"]))

    def rd_measure(self):
        """A note's lines no longer than reading is comfortable: the rest of a wide window is margin."""
        side = max((self.rd_notes.get_width() - 44 - 780) // 2, 0)
        if side != self.rd_text.get_margin_start():
            GLib.idle_add(lambda: (self.rd_text.set_margin_start(side), self.rd_text.set_margin_end(side), False)[2])

    def rd_empty(self):
        """Before a document is open: go on with what you began."""
        clear(self.rd_none)
        docs = {f["id"]: f for f in self.ab["files"]}
        begun = [(docs[i], r) for i, r in self.ab["reading"].items() if i in docs and r.get("state") != "read" and (r.get("page") or 1) > 1]
        self.rd_none.append(label("Go on reading" if begun else "Choose a document on the left", "title", xalign=0.5))
        for f, r in begun[:4]:
            b = Gtk.Button(css_classes=["tile"], tooltip_text=f["id"])
            v = vbox(4)
            v.append(ell(label(f["name"], "b"), 44))
            v.append(Gtk.ProgressBar(fraction=min(r["page"] / max(r.get("pages") or 1, 1), 1)))
            v.append(label(f"page {r['page']} of {r.get('pages') or '?'}", "dim"))
            b.set_child(v)
            b.connect("clicked", lambda _b, i=f["id"]: self.rd_open(i))
            self.rd_none.append(b)
        hint = label("Drag over text to highlight it, to copy it with its citation, or to ask about it.", "dim", xalign=0.5, wrap=True)
        hint.set_max_width_chars(44)
        self.rd_none.append(hint)

    def rd_fill(self):
        """What is there, unless a search is shown."""
        if not self.rd:
            self.rd_empty()
        if not self.rd_find.get_text().strip():
            self.rd_files()
        if self.rd:
            now = next((f for f in self.ab["files"] if f["id"] == self.rd["id"]), None)
            self.rd = now or self.rd
            if self.rd["kind"] == "text" and os.path.exists(self.rd["path"]) and os.path.getmtime(self.rd["path"]) != self.rd_time:
                self.rd_note(self.rd, True)  # it was edited
            self.rd_view.marks = self.ab["marks"].get(self.rd["id"]) or []
            self.rd_view.area.queue_draw()
        self.rd_panel()

    def rd_files(self):
        clear(self.rd_list)
        last = None
        for f in self.rd_docs():
            group = "notes" if f["kind"] == "text" else f["group"]
            if group != last:
                last = group
                self.rd_list.append(section(group))
            b = Gtk.Button(css_classes=["bkbook"] + (["cur"] if self.rd and self.rd["id"] == f["id"] else []), tooltip_text=f["id"])
            v = vbox(1)
            nm = label(f["name"] if f["group"] in ("literature", ".") or f["kind"] != "text" else f["id"], wrap=True)
            nm.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
            nm.set_lines(2)
            nm.set_ellipsize(Pango.EllipsizeMode.END)
            nm.set_max_width_chars(28)
            v.append(nm)
            r, n = self.ab["reading"].get(f["id"]) or {}, len(self.ab["marks"].get(f["id"]) or [])
            bits = [dict(STATES)[r["state"]]] if r.get("state") else []
            if r.get("page") and r.get("pages"):
                bits.append(f"{round(100 * r['page'] / r['pages'])} %")
            bits += [f"{n} highlight{'s' if n != 1 else ''}"] if n else []
            bits += ["private"] if f["private"] else []
            if bits:
                v.append(ell(label("  ·  ".join(bits), "dim"), 32))
            b.set_child(v)
            b.connect("clicked", lambda _b, f=f: self.rd_open(f["id"]))
            self.rd_list.append(b)

    def rd_search(self):
        find = self.rd_find.get_text().strip()
        if len(find) < 2:
            return
        docs = [f for f in self.rd_docs() if f["kind"] in ("pdf", "text")]
        clear(self.rd_list)
        self.rd_list.append(label("searching…", "acc"))

        def done(got, err):
            if self.rd_find.get_text().strip() != find:
                return
            clear(self.rd_list)
            hits, count = got or ([], {})
            pages, cut = sum(count.values()), any(n > EACH for n in count.values())
            say = f"{pages} page{'s' if pages != 1 else ''} in {len(count)} document{'s' if len(count) != 1 else ''}" + (f" (the first {EACH} of each)" if cut else "")
            self.rd_list.append(label(err or (say if hits else "on no page (several words: a page that has them all)"), "dim", wrap=True))
            ids, last = {f["path"]: f for f in docs}, None
            for path, n, around, (a, z) in hits:
                f = ids[path]
                if path != last:
                    last = path
                    head = button("", lambda f=f, n=n: self.rd_open(f["id"], n, find), "open it at the first page found", "flat")
                    head.set_child(ell(label(f"{f['name']}  ·  {count[path]}", "b"), 30))
                    self.rd_list.append(head)
                b = Gtk.Button(css_classes=["bkbook"])
                v = vbox(0)
                if f["kind"] == "pdf":
                    v.append(label(f"page {self.rd_printed(n, f['id'])}", "acc"))
                esc = GLib.markup_escape_text
                lb = Gtk.Label(use_markup=True, xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, lines=3, ellipsize=Pango.EllipsizeMode.END, max_width_chars=30,
                               label=f'{esc(around[:a])}<span weight="bold" foreground="{P["acc"]}">{esc(around[a:z])}</span>{esc(around[z:])}')
                lb.add_css_class("dim")
                v.append(lb)
                b.set_child(v)
                b.connect("clicked", lambda _b, i=f["id"], n=n: self.rd_open(i, n, find))
                self.rd_list.append(b)

        work(lambda: pdfs.search([f["path"] for f in docs], find, EACH), done)

    def rd_unfind(self):
        self.rd_view.find = []
        self.rd_view.area.queue_draw()
        if self.ab:
            self.rd_files()

    # ------------------------------------------------------------ a document --
    def rd_open(self, i, page=None, find="", y=None):
        """A document of the folder by its id, at a page of the file (else where you were)."""
        f = next((x for x in self.ab["files"] if x["id"] == i), None)
        if not f or not os.path.exists(f["path"]):
            return self.say("that file is gone")
        self.rd_flush()
        new = not self.rd or self.rd["id"] != i
        if not self.rd and not find:  # the first document: the page gets the room, unless you keep the list open
            self.rd_folding = True
            self.rd_side.set_active(side_open("read"))
            self.rd_folding = False
            if self.rd_stack.get_width() < 640 and not self.ab["marks"].get(i):  # nothing in it yet: it comes back when you select something
                self.rd_more.set_active(False)
        self.rd = f
        words = [w.casefold() for w in find.replace('"', " ").split() if len(w) > 1]
        if not new and f["kind"] == "pdf" and self.rd_view.path == f["path"] and os.path.getmtime(f["path"]) == self.rd_time:
            self.rd_view.find = words
            if page:
                self.rd_view.goto(page, y)
            return None
        self.rd_time = os.path.getmtime(f["path"])
        self.rd_sel = None
        self.rd_show_sel()
        self.rd_title.set_text(f["name"])
        self.rd_title.set_tooltip_text(f["id"])
        self.rd_toc.set_visible(False)
        if new:
            self.rd_chat = {"session": "", "file": "", "busy": False}
            clear(self.rd_bubbles)
        if not find:
            self.rd_files()
        self.rd_pages.set_visible(f["kind"] != "text")
        self.rd_out.set_visible(True)
        self.rd_out.set_label("edit" if f["kind"] == "text" else "open")
        self.rd_out.set_tooltip_text("in the editor; it is read again when you come back" if f["kind"] == "text" else "in another program")
        if f["kind"] == "text":
            self.rd_note(f)
            return self.rd_panel()
        if f["kind"] == "image":
            try:
                pix = GdkPixbuf.Pixbuf.new_from_file(f["path"])
            except GLib.Error as e:
                return self.say(str(e))
            self.rd_off = 0
            self.rd_stack.set_visible_child_name("pages")
            self.rd_view.open(f["path"], [(pix.get_width(), pix.get_height())], pix)
            self.rd_view.goto(1)
            self.rd_view.marks = []
            return self.rd_panel()
        said = self.ab["reading"].get(i) or {}

        def done(got, err):
            if self.rd is None or self.rd["id"] != i:
                return
            if err or not got[0]:
                return self.say(err or "that PDF cannot be read")
            sizes, off, toc = got
            at = page or said.get("page") or 1  # before anything is shown: `said` is what rd_at changes
            self.rd_off = said["off"] if said.get("off") is not None else off or 0
            self.rd_stack.set_visible_child_name("pages")
            self.rd_view.open(f["path"], sizes)
            self.rd_view.marks = self.ab["marks"].get(i) or []
            self.rd_view.find = words
            self.rd_view.goto(at, y)
            self.rd_view.area.grab_focus()
            self.rd_contents(toc)
            self.rd_panel()

        work(lambda: (pdfs.sizes(f["path"]), pdfs.offset(f["path"]), pdfs.contents(f["path"])), done)
        return None

    def rd_note(self, f, stay=False):
        """A note, rendered; stay: where it was scrolled to."""
        self.rd_time = os.path.getmtime(f["path"])
        with open(f["path"], encoding="utf-8", errors="replace") as fh:
            text = fh.read()[:400000]
        clear(self.rd_text)
        heads = []
        if f["path"].lower().endswith(".md"):
            here = os.path.dirname(f["id"])
            d = Doc(lambda to: self.rd_link(to, here), lambda n: bool(self.rd_file(n, here)), os.path.dirname(f["path"]))
            self.rd_text.append(d.render(text))
            heads = d.heads
        else:
            lb = label(text, "mono", wrap=True)
            lb.set_selectable(True)
            self.rd_text.append(lb)
        self.rd_heads = heads
        self.rd_stack.set_visible_child_name("text")
        adj = self.rd_notes.get_vadjustment()
        at = adj.get_value() if stay else 0
        GLib.timeout_add(60, lambda: (adj.set_value(at), False)[1])
        self.rd_contents([(lv - 1, title, w) for lv, title, w, _i in heads] if len(heads) > 2 else [])

    def rd_file(self, name, here):
        """The file of the folder a note means by a name: beside the note, from the folder's top, or the only one with that name."""
        name = name.split("#")[0].strip()
        if not name or len(name) > 200 or "\n" in name:
            return None
        ids = {f["id"]: f for f in self.ab["files"]}
        for x in (os.path.normpath(os.path.join(here, name)), os.path.normpath(name)):
            if x in ids:
                return ids[x]
        same = [f for i, f in ids.items() if "." in name and ("/" + i).endswith("/" + name.removeprefix("./"))]
        return same[0] if len(same) == 1 else None

    def rd_link(self, to, here):
        """A link in a note: a page of the web, a heading, or a file of the folder."""
        if to.startswith(("http://", "https://", "mailto:")):
            return open_url(to)
        if to.startswith("#"):
            w = next((w for _l, _t, w, i in self.rd_heads if i == to[1:]), None)
            return self.rd_jump(w) if w else None
        f = self.rd_file(GLib.uri_unescape_string(to) or to, here)
        if not f:
            return self.say(f"not in the folder: {to}")
        if f["kind"] == "table":
            self.ab_tabs["data"].set_active(True)
            return self.tb_open(f)
        return self.rd_open(f["id"])

    def rd_jump(self, w):
        ok, r = w.compute_bounds(self.rd_text)
        if ok:
            self.rd_notes.get_vadjustment().set_value(r.get_y() + 8)

    def rd_contents(self, toc):
        self.rd_toc.set_visible(bool(toc))
        pop, v = Gtk.Popover(), vbox(0)
        for depth, title, n in toc:
            b = button(title, lambda n=n: (pop.popdown(), self.rd_view.goto(n) if isinstance(n, int) else self.rd_jump(n)), f"page {self.rd_printed(n)}" if isinstance(n, int) else None, "tcell")
            ell(b.get_child(), 60).set_xalign(0)
            b.set_margin_start(14 * max(depth, 0))
            v.append(b)
        sc = scrolled(v)
        sc.set_size_request(440, min(460, 34 * len(toc) + 10))
        pop.set_child(sc)
        self.rd_toc.set_popover(pop)

    def rd_printed(self, n, i=None):
        """The number printed on page n of the file; before page 1 it is the file's own."""
        off = self.rd_off
        if i and (not self.rd or i != self.rd["id"]):
            off = (self.ab["reading"].get(i) or {}).get("off")
            f = next((x for x in self.ab["files"] if x["id"] == i), None)
            off = off if off is not None else (pdfs.offset(f["path"]) if f and f["kind"] == "pdf" else 0) or 0
        return n - off if n - off > 0 else n

    def rd_to(self, text):
        if text.strip().isdigit():
            self.rd_view.goto(int(text) + self.rd_off)
            self.rd_view.area.grab_focus()

    def rd_at(self, n):
        """Another page is seen: its number, and it is kept a moment later."""
        self.rd_page.set_text(str(self.rd_printed(n)))
        pages = len(self.rd_view.pages)
        self.rd_of.set_text(f"{n} of {pages}" if self.rd_off else f"of {pages}")
        if self.rd and self.rd["kind"] == "pdf" and self.rd["path"] == self.rd_view.path:  # not the one before, while the next is read
            i = self.rd["id"]
            r = self.ab["reading"].setdefault(i, {})
            if r.get("page") == n:
                return
            r.update(page=n, pages=pages)
            if self.rd_later:
                GLib.source_remove(self.rd_later)
            self.rd_place = {"do": "reading", "id": i, "page": n, "pages": pages}
            self.rd_later = GLib.timeout_add(1500, lambda: (setattr(self, "rd_later", None), self.rd_flush(notes=False), False)[2])

    def rd_flush(self, wait=False, notes=True):
        """Keep what is not kept yet: the place in the document, and notes you left without Enter."""
        if self.rd_later:
            GLib.source_remove(self.rd_later)
            self.rd_later = None
        out, self.rd_place = [self.rd_place] if self.rd_place else [], None
        if notes:
            for (what, i, mid), new in self.rd_words.items():
                has = self.ab["reading"].setdefault(i, {}) if what == "note" else next((m for m in self.ab["marks"].get(i) or [] if m["id"] == mid), None)
                if has is not None and (has.get("note") or "") != new:
                    has["note"] = new
                    out.append({"do": "reading", "id": i, "note": new} if what == "note" else {"do": "marknote", "doc": i, "id": mid, "note": new})
            self.rd_words.clear()
        for given in out:
            if wait:  # the window closes
                subprocess.run([LEARN, "practice", "aba"], input=json.dumps(given), text=True, capture_output=True, timeout=10)
            else:
                step_async(["aba"], given, lambda _r: None, lambda e: self.say(f"not saved: {e}"))

    def rd_leave(self, w, key, get):
        """A field for a note: what is in it is saved when you leave it, too."""
        (w.get_buffer() if isinstance(w, Gtk.TextView) else w).connect("changed", lambda *_: self.rd_words.update({key: get().strip()}))
        out = Gtk.EventControllerFocus()
        out.connect("leave", lambda *_: GLib.idle_add(lambda: (self.rd_flush(), False)[1]))
        w.add_controller(out)

    # ------------------------------------------------------- what is selected --
    def rd_selected(self, text, page, rects):
        self.rd_sel = (text, page, rects) if text else None
        self.rd_show_sel()

    def rd_show_sel(self):
        clear(self.rd_picked)
        self.rd_picked.set_visible(bool(self.rd_sel))
        if not self.rd_sel:
            return
        text, page, rects = self.rd_sel
        self.rd_more.set_active(True)
        top = label(f"“{text if len(text) < 260 else text[:250] + '…'}”", wrap=True)
        self.rd_picked.append(top)
        row = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=2, min_children_per_line=2, column_spacing=4, row_spacing=4)
        for k, name in self.ab["mark_kinds"].items():
            row.append(self.rd_kind(k, name, lambda k=k: self.rd_mark(k)))
        self.rd_picked.append(row)
        r2 = hbox(6)
        r2.append(button("copy", lambda: self.rd_copy(text), "Ctrl+C"))
        r2.append(button("quote for LaTeX", lambda: self.rd_copy(self.rd_cite(text, page)), "the passage in quotation marks with its footnote"))
        r2.append(button("ask", lambda: (self.rd_tabs["claude"].set_active(True), self.rd_entry.grab_focus()), "ask Claude about it"))
        self.rd_picked.append(r2)

    def rd_kind(self, k, name, cb, cls=""):
        b = button(name, cb, f"highlight: {name}", f"chip {cls}")
        m = Gtk.Label(use_markup=True, label=f'<span foreground="{COLOURS[k]}">■</span> {GLib.markup_escape_text(name)}')
        b.set_child(m)
        return b

    def rd_copy(self, text):
        self.get_clipboard().set_content(Gdk.ContentProvider.new_for_value(text))
        self.say("copied" + ("" if "\\" not in text or "KEY" not in text else ": put in the key of the source (Source)"))

    def rd_cite(self, text, page, i=None, own=False):
        """LaTeX for a passage: the words themselves, or own: what you say in your own words with cf."""
        key = (self.ab["reading"].get(i or self.rd["id"]) or {}).get("key") or "KEY"
        eng = (self.ab["form"].get("language") or "").lower().startswith("engl")
        p = f"{'p.' if eng else 'S.'}~{self.rd_printed(page, i)}"
        if own:
            return f"\\footcite[{'cf.' if eng else 'vgl.'}][{p}]{{{key}}}"
        text = text.translate({ord(a): b for a, b in {"\\": "\\textbackslash{}", "~": "\\textasciitilde{}", "^": "\\textasciicircum{}", **{c: "\\" + c for c in "%&$#_{}"}}.items()})
        return f"\\enquote{{{text}}}\\footcite[{p}]{{{key}}}"

    def rd_mark(self, kind):
        text, page, rects = self.rd_sel
        self.rd_view.unselect()
        self.rd_selected(None, 0, [])
        self.rd_every = False
        if self.rd_tab != "marks":
            self.rd_tabs["marks"].set_active(True)
        self.ab_do("mark", doc=self.rd["id"], page=page, text=text, rects=rects, kind=kind)

    def rd_marked(self, m):
        """A click on a highlight on the page: its row."""
        self.rd_every = False
        self.rd_tabs["marks"].set_active(True)
        self.rd_panel(m["id"])

    # ------------------------------------------------------------- the panel --
    def rd_panel(self, show=None):
        self.rd_askrow.set_visible(self.rd_tab == "claude" and bool(self.rd))
        if self.rd_tab in ("source", "marks") and self.typing() and not show and self.get_focus().is_ancestor(self.rd_right):
            return
        clear(self.rd_right)
        {"marks": self.rd_marks, "claude": self.rd_talk, "source": self.rd_source}[self.rd_tab](*([show] if self.rd_tab == "marks" else []))

    def rd_marks(self, show=None):
        here = self.ab["marks"].get(self.rd["id"]) or [] if self.rd else []
        total = sum(len(v) for v in self.ab["marks"].values())
        row = hbox(6)
        every = Gtk.CheckButton(label=f"of all documents ({total})", active=self.rd_every)
        every.connect("toggled", lambda c: (setattr(self, "rd_every", c.get_active()), self.rd_panel()))
        row.append(every)
        self.rd_right.append(row)
        if total if self.rd_every else here:
            row.append(Gtk.Box(hexpand=True))
            row.append(button("copy", lambda: self.rd_copy(self.rd_excerpt()), "all highlights you see here with their pages and notes, as Markdown: your excerpt of the source", "chip"))
        docs = {i: ms for i, ms in self.ab["marks"].items() if ms} if self.rd_every else {self.rd["id"]: here} if here else {}
        names = {f["id"]: f["name"] for f in self.ab["files"]}
        for i, ms in docs.items():
            if self.rd_every:
                self.rd_right.append(ell(label(names.get(i, i), "b"), 34))
            for m in sorted(ms, key=lambda m: (m["page"], m["rects"][0][1] if m["rects"] else 0)):
                w = self.rd_row(i, m)
                self.rd_right.append(w)
                if m["id"] == show:
                    w.add_css_class("next")
                    GLib.timeout_add(80, lambda w=w: (self.rd_scroll_to(w), False)[1])
        if not docs:
            self.rd_right.append(label("Highlights are for PDFs. A note you change with edit." if self.rd and self.rd["kind"] != "pdf" else "Nothing yet. Drag over text on the page: a highlight is a quote, something for your argument, a method, or unclear. Each can have a note.", "dim", wrap=True))

    def rd_excerpt(self):
        """The highlights that are listed, as Markdown: by document and page, each with what it is for."""
        docs = {i: ms for i, ms in self.ab["marks"].items() if ms and (self.rd_every or (self.rd and i == self.rd["id"]))}
        names, bib = {f["id"]: f["name"] for f in self.ab["files"]}, {e["key"]: e for e in self.ab["bib"]}
        out = []
        for i, ms in docs.items():
            r = self.ab["reading"].get(i) or {}
            e = bib.get(r.get("key"))
            out += [f"## {names.get(i, i)}", ""] + ([f"{e['author']} ({e['year']}): {e['title']} [{e['key']}]", ""] if e else []) + ([r["note"], ""] if r.get("note") else [])
            for m in sorted(ms, key=lambda m: (m["page"], m["rects"][0][1] if m["rects"] else 0)):
                out += [f"- **p. {self.rd_printed(m['page'], i)}, {self.ab['mark_kinds'][m['kind']]}**: “{' '.join(m['text'].split())}”"] + ([f"  - {m['note']}"] if m["note"] else [])
            out.append("")
        return "\n".join(out).strip() + "\n"

    def rd_scroll_to(self, w):
        ok, r = w.compute_bounds(self.rd_right)
        if ok:
            self.rd_rscroll.get_vadjustment().set_value(r.get_y() - 20)

    def rd_row(self, i, m):
        v = vbox(4)
        v.add_css_class("planrow")
        top = hbox(6)
        go = button(f"p. {self.rd_printed(m['page'], i)}", lambda: self.rd_open(i, m["page"], "", m["rects"][0][1] if m["rects"] else None), "show it", "chip")
        top.append(go)
        kinds = list(self.ab["mark_kinds"])
        k = Gtk.Label(use_markup=True, label=f'<span foreground="{COLOURS[m["kind"]]}">■</span> {self.ab["mark_kinds"][m["kind"]]}', hexpand=True, xalign=0)
        top.append(k)
        mb = Gtk.MenuButton(label="⋯", css_classes=["chip"])
        pop, pv = Gtk.Popover(), vbox(3)
        for text, cb in (("copy the quote for LaTeX", lambda: self.rd_copy(self.rd_cite(m["text"], m["page"], i))),
                         ("copy a footnote for your own words", lambda: self.rd_copy(self.rd_cite(m["text"], m["page"], i, True))), ("copy the text", lambda: self.rd_copy(m["text"])),
                         *((f"it is: {self.ab['mark_kinds'][x]}", lambda x=x: self.ab_do("marknote", doc=i, id=m["id"], kind=x)) for x in kinds if x != m["kind"]),
                         ("remove", lambda: self.ab_do("unmark", doc=i, id=m["id"]))):
            pv.append(button(text, lambda cb=cb: (pop.popdown(), cb())))
        pop.set_child(pv)
        mb.set_popover(pop)
        top.append(mb)
        v.append(top)
        t = label(m["text"] if len(m["text"]) < 320 else m["text"][:300] + "…", "dim", wrap=True)
        t.set_tooltip_text(m["text"][:1500])
        v.append(t)
        key = ("mark", i, m["id"])
        note = Gtk.Entry(text=self.rd_words.get(key, m["note"]), placeholder_text="a note")
        note.connect("activate", lambda _e: self.set_focus(None))  # leaving it saves it
        self.rd_leave(note, key, note.get_text)
        v.append(note)
        return v

    def rd_source(self):
        if not self.rd:
            return self.rd_right.append(label("Choose a document first.", "dim"))
        i, r = self.rd["id"], self.ab["reading"].get(self.rd["id"]) or {}
        st = Gtk.DropDown.new_from_strings([n for _s, n in STATES])
        st.set_selected([s_ for s_, _n in STATES].index(r.get("state") or ""))
        st.connect("notify::selected", lambda dd, _p: GLib.idle_add(lambda: (self.ab_do("reading", id=i, state=STATES[dd.get_selected()][0]), False)[1]))
        self.rd_right.append(self.panel("how far you are", st))
        note = text_view()
        note.set_vexpand(False)
        note.set_size_request(-1, 110)
        note.get_buffer().set_text(self.rd_words.get(("note", i, ""), r.get("note") or ""))
        self.rd_leave(note, ("note", i, ""), lambda: tv_text(note))
        self.rd_right.append(self.panel("what you take from it", note, label("Saved when you leave the field.", "dim")))
        keys = Gtk.DropDown.new_from_strings(["…"])
        set_strings(keys, [""] + [e["key"] for e in self.ab["bib"]], ["not in the .bib yet"] + [f"{e['key']}: {e['author'].split(',')[0]} {e['year']}" for e in self.ab["bib"]])
        if r.get("key") in keys._items:
            keys.set_selected(keys._items.index(r["key"]))
        keys.connect("notify::selected", lambda dd, _p: GLib.idle_add(lambda: (self.ab_do("reading", id=i, key=dd._items[dd.get_selected()]), False)[1]))
        kids = [label("Which entry of your .bib is it? Citations you copy here then have its key.", "dim", wrap=True), keys]
        if not r.get("key"):
            ent = text_view(monospace=True)
            ent.set_vexpand(False)
            ent.set_size_request(-1, 170)
            ent.get_buffer().set_text(self.rd_entry_text if getattr(self, "rd_entry_for", "") == i else "")
            row = hbox(6)
            d = button("draft one", lambda: self.rd_bib(i), "Claude reads the first pages; check every field against them")
            d.set_sensitive(self.rd["kind"] == "pdf" and not self.rd["private"])
            row.append(d)
            row.append(button("add to the .bib", lambda: (self.set_focus(None), self.ab_do("bibadd", lambda x: self.say(f"{x['key']} is in the .bib"), id=i, entry=tv_text(ent).strip())), None, "go"))
            kids += [ent, row]
        self.rd_right.append(self.panel("citation", *kids))
        if self.rd["kind"] == "pdf":
            off = Gtk.SpinButton.new_with_range(-3000, 3000, 1)
            off.set_value(self.rd_printed(self.rd_view.now or 1))
            row = hbox(6)
            row.append(off)
            row.append(button("save", lambda: self.rd_offset(int(off.get_value()))))
            self.rd_right.append(self.panel("page number", label("The number printed on the page you see. It is read from the pages; put it right if it is wrong, because citations use it.", "dim", wrap=True), row))

    def rd_offset(self, printed):
        self.rd_off = self.rd_view.now - printed
        self.ab["reading"].setdefault(self.rd["id"], {})["off"] = self.rd_off
        self.rd_at(self.rd_view.now)
        self.ab_do("reading", id=self.rd["id"], off=self.rd_off)

    def rd_bib(self, i):
        self.say("Claude is reading the first pages…")

        def done(r):
            self.rd_entry_for, self.rd_entry_text = i, r["entry"]
            self.say("check every field against the first page, then add it")
            self.set_focus(None)
            self.rd_panel()

        step_async(["aba"], {"do": "bibdraft", "id": i}, done, self.say)

    # -------------------------------------------------------------- Claude --
    def rd_talk(self):
        if not self.rd:
            return self.rd_right.append(label("Choose a document first.", "dim"))
        if self.rd["private"]:
            self.rd_askrow.set_visible(False)
            return self.rd_right.append(label("This file is private (interviews, or git ignores it): Claude does not get it.", "warn", wrap=True))
        fb = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=2, column_spacing=4, row_spacing=4)
        for text, q in (("explain it", "Explain this to me simply."), ("the numbers", "Work through the numbers or the formula here step by step."), ("the main claim", "What is the claim here, and what is it based on?"),
                        ("quiz me", "Ask me one question that shows whether I understood this, then wait.")):
            fb.append(button(text, lambda q=q: self.rd_ask(q), q, "chip"))
        self.rd_right.append(fb)
        if not self.rd_bubbles.get_first_child():
            self.rd_right.append(label("About what you selected, or the page you see. It is kept in ai-logs/ and gets a line in your AI log.", "dim", wrap=True))
        if self.rd_bubbles.get_parent():
            self.rd_bubbles.get_parent().remove(self.rd_bubbles)
        self.rd_right.append(self.rd_bubbles)
        return None

    def rd_ask(self, q=None):
        c, q = self.rd_chat, q or tv_text(self.rd_entry).strip()
        if not q or not self.rd or c["busy"] or self.rd["private"]:
            return
        if q == tv_text(self.rd_entry).strip():
            self.rd_entry.get_buffer().set_text("")
        page = max(self.rd_sel[1] if self.rd_sel else self.rd_view.now if self.rd["kind"] == "pdf" else 1, 1)
        box = self.rd_bubbles
        about = f"“{self.rd_sel[0][:70]}…”" if self.rd_sel else f"page {self.rd_printed(page)}" if self.rd["kind"] == "pdf" else "this file"
        for who, text in (("me", f"{q}\n({about})"), ("ai", "…")):
            b = vbox(0, css_classes=["bubble", who], halign=Gtk.Align.END if who == "me" else Gtk.Align.START)
            lb = label(text, wrap=True)
            lb.set_selectable(True)
            b.append(lb)
            box.append(b)
        c["busy"] = True
        self.rd_panel()
        down = lambda: GLib.timeout_add(80, lambda: (self.rd_rscroll.get_vadjustment().set_value(1e9), False)[1])  # noqa: E731
        down()

        def end(r, err=""):
            c["busy"] = False
            if r:
                c.update(session=r["session"], file=r["file"])
            set_rich(lb, r["reply"] if r else f"(no answer: {err})")
            if c is self.rd_chat:
                down()

        step_async(["aba"], {"do": "talk", "mode": "read", "msg": q, "doc": self.rd["id"], "page": page, "printed": self.rd_printed(page), "passage": self.rd_sel[0] if self.rd_sel else "",
                             "session": c["session"], "file": c["file"]}, end, lambda e: end(None, e))

    def rd_key(self, kv, ctrl):
        """Keys of the reader; not while you write."""
        v = self.rd_view
        if ctrl and kv == Gdk.KEY_f:
            self.rd_folding = True  # the search is in the list
            self.rd_side.set_active(True)
            self.rd_folding = False
            self.rd_find.grab_focus()
        elif ctrl and kv == Gdk.KEY_Return:
            self.rd_ask()
        elif self.get_focus() not in (None, v.area):
            return False
        elif ctrl and kv == Gdk.KEY_c and self.rd_sel:
            self.rd_copy(self.rd_sel[0])
        elif self.rd and self.rd["kind"] == "text":
            a = self.rd_notes.get_vadjustment()
            by = {Gdk.KEY_space: 0.85, Gdk.KEY_Page_Down: 0.85, Gdk.KEY_Page_Up: -0.85, Gdk.KEY_Down: 0.1, Gdk.KEY_j: 0.1, Gdk.KEY_Up: -0.1, Gdk.KEY_k: -0.1}.get(kv)
            if by is None or ctrl:
                return False
            a.set_value(a.get_value() + by * a.get_page_size())
        elif kv in (Gdk.KEY_Page_Down, Gdk.KEY_n):
            v.goto(v.now + 1)
        elif kv in (Gdk.KEY_Page_Up, Gdk.KEY_p):
            v.goto(v.now - 1)
        elif kv in (Gdk.KEY_Home, Gdk.KEY_End):
            v.goto(1 if kv == Gdk.KEY_Home else len(v.pages))
        elif kv in (Gdk.KEY_space, Gdk.KEY_Down, Gdk.KEY_Up, Gdk.KEY_j, Gdk.KEY_k) and not ctrl:
            v.v.set_value(v.v.get_value() + {Gdk.KEY_space: v.area.get_height() * 0.85, Gdk.KEY_Down: 70, Gdk.KEY_j: 70}.get(kv, -70))
        elif kv in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_minus, Gdk.KEY_0):
            v.fit() if kv == Gdk.KEY_0 else v.zoom_by(1 / 1.15 if kv == Gdk.KEY_minus else 1.15)
        elif kv in (Gdk.KEY_1, Gdk.KEY_2, Gdk.KEY_3, Gdk.KEY_4) and not ctrl and self.rd_sel:
            self.rd_mark(list(self.ab["mark_kinds"])[kv - Gdk.KEY_1])
        else:
            return False
        return True
