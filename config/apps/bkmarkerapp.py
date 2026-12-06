#!/usr/bin/env python3
"""bkmarker-app: the link library's window (GTK 4), in the look of the learn window.

A sidebar of pages (Ctrl+1…9) in three groups.
Library: Home (what is new, for later, forgotten), Links, Videos, Read later (bkmarkerlist.py).
Find: Ask (Claude answers from your links), Discover (pages you do not have yet).
Keep: Add, Sort, Upkeep (bkmarkertidy.py).

Unlike the other windows it uses the engine (config/bkmarker) directly, not through the command: a search as you type
has no time to start one. Reading pages from the web is always `bkmarker work`, a process of its own, which goes on
when the window closes; the window sees what it writes (Store.version). Escape closes (not while you write)."""

import os
import queue
import random
import sys
import threading
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from bkmarkerkit import ago, load_css, mini  # noqa: E402
from bkmarkerlist import SECTIONS, ListPage  # noqa: E402
from bkmarkertidy import TidyPages  # noqa: E402
from bkmarker import work  # noqa: E402
from bkmarker.store import Store  # noqa: E402
from bkmarker.urls import extract  # noqa: E402
from hubgtk import button, clear, hbox, label, reload_css, vbox  # noqa: E402
from learnkit import pill, scrolled, section, tile  # noqa: E402

# id, glyph, name, the group it starts, what it is for
PAGES = [("home", "⌂", "Home", "library", ""), ("links", "☰", "Links", "", "Enter opens · s star · l later · c category · t tags · n notes · Ctrl+click: several"),
         ("videos", "▶", "Videos", "", "found by what is said in them, too"), ("later", "◷", "Read later", "", "l takes a link off again"),
         ("ask", "◐", "Ask", "find", "Claude answers from what you saved"), ("discover", "✦", "Discover", "", "pages you do not have yet"),
         ("add", "+", "Add", "keep", "save, import, take with you"), ("sort", "▤", "Sort", "", "categories and tags"),
         ("upkeep", "✓", "Upkeep", "", "what is gone, unreadable, double")]
IDS = [p[0] for p in PAGES]
MODELS = [("Claude's default", ""), ("Fable", "fable"), ("Opus", "opus"), ("Sonnet", "sonnet"), ("Haiku", "haiku")]
MODEL_FILE = os.path.expanduser("~/.cache/bkmarker/model")


class Window(ListPage, TidyPages, Gtk.ApplicationWindow):
    def __init__(self, app, page="home", search=""):
        super().__init__(application=app, title="bkmarker", default_width=1320, default_height=840)
        self.store = Store()
        self.undo, self.seen, self.said = [], self.store.version(), 0
        self.wanted = queue.Queue()
        threading.Thread(target=self.embed_loop, args=(self.store.data,), daemon=True).start()
        try:
            with open(MODEL_FILE) as f:
                os.environ["BKMARKER_MODEL"] = f.read().strip()
        except OSError:
            pass

        root = Gtk.Box()
        root.add_css_class("main")
        self.set_child(root)
        side = vbox(2)
        side.add_css_class("side")
        side.set_size_request(170, -1)
        side.append(label("BKMARKER", "brand"))
        self.side_info = label("", "brandsub")
        side.append(self.side_info)
        self.nav, self.badge = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, tab_behavior=Gtk.ListTabBehavior.ITEM), {}
        for n, (pid, glyph, name, group, _what) in enumerate(PAGES, 1):
            row = Gtk.ListBoxRow()
            row.pid, row.group = pid, group
            b = hbox(10)
            b.append(label(glyph, "glyph"))
            b.append(label(name, hexpand=True))
            if pid in ("later", "sort", "upkeep"):
                self.badge[pid] = pill("", "acc" if pid == "later" else "")
                b.append(self.badge[pid])
            b.append(label(f"^{n}", "navkey"))
            row.set_child(b)
            self.nav.append(row)
        self.nav.set_header_func(lambda row, _before: row.set_header(label(row.group.upper(), "navgroup") if row.group else None))
        self.nav.connect("row-selected", lambda _lb, row: row and self.show_page(row.pid))
        side.append(self.nav)
        side.append(Gtk.Box(vexpand=True))
        side.append(label("CLAUDE MODEL", "section"))
        dd = Gtk.DropDown.new_from_strings([n for n, _m in MODELS])
        dd.set_tooltip_text("Which Claude answers here. Haiku is the quickest, Fable and Opus think deepest")
        ids = [m for _n, m in MODELS]
        dd.set_selected(ids.index(os.environ.get("BKMARKER_MODEL", "")) if os.environ.get("BKMARKER_MODEL", "") in ids else 0)
        dd.connect("notify::selected", self.on_model)
        side.append(dd)
        root.append(side)

        main = vbox(10, hexpand=True)
        for s_ in ("top", "bottom", "start", "end"):
            getattr(main, f"set_margin_{s_}")(16)
        head = hbox(10)
        self.title = label("", "title")
        head.append(self.title)
        self.subtitle = label("", "subtitle", hexpand=True)
        self.subtitle.set_valign(Gtk.Align.END)
        self.subtitle.set_ellipsize(3)
        head.append(self.subtitle)
        main.append(head)
        self.stack = Gtk.Stack(vexpand=True, transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=120,
                               hhomogeneous=False)
        for pid, build in (("home", self.page_home), ("browse", self.page_browse), ("ask", self.page_ask), ("discover", self.page_discover), ("add", self.page_add),
                           ("sort", self.page_sort), ("upkeep", self.page_upkeep)):
            self.stack.add_named(build(), pid)
        main.append(self.stack)
        foot = hbox(8)
        self.status = label("", "status", hexpand=True)
        self.status.set_ellipsize(3)
        self.working = label("", "status")
        foot.append(self.status)
        foot.append(self.working)
        main.append(foot)
        root.append(main)

        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_key)
        self.add_controller(keys)
        drop = Gtk.DropTarget(actions=Gdk.DragAction.COPY)
        drop.set_gtypes([Gdk.FileList, str])
        drop.connect("drop", self.on_drop)
        self.add_controller(drop)
        self.connect("close-request", lambda *_: (self.flush(), self.em.down(), False)[-1])
        self.page = ""
        if search:
            self.q.set_text(search)
        self.go(page)
        self.start_work()
        GLib.timeout_add(1000, self.tick)
        GLib.timeout_add_seconds(5, self.keep_working)

    def do_size_allocate(self, width, height, baseline):
        Gtk.ApplicationWindow.do_size_allocate(self, width, height, baseline)
        if hasattr(self, "page"):
            GLib.idle_add(lambda: (self.narrow(width < 1130), False)[1])

    # -------------------------------------------------------------- vectors --
    def embed_loop(self, data):
        """Turns searches into vectors. One thread for as long as the window lives: the model's server ends with it."""
        em = self.em = work.Embedder(data)
        while True:
            text, done, typing = self.wanted.get()
            while typing and not self.wanted.empty():  # more was typed since: only the last one counts
                text, done, typing = self.wanted.get()
            try:
                v = em.query(text)
            except Exception:  # no model (yet), or it died: words still find everything
                v = None
            GLib.idle_add(lambda done=done, v=v: (done(v), False)[1])

    def want_vector(self, text, done, typing=False):
        """done(vector or None) on the main loop. typing: not needed any more when another one is asked for."""
        self.wanted.put((text, done, typing))

    # ----------------------------------------------------------- navigation --
    def go(self, pid):
        pid = pid if pid in IDS else "home"
        row = self.nav.get_row_at_index(IDS.index(pid))
        if self.nav.get_selected_row() is row:
            self.show_page(pid)
        else:
            self.nav.select_row(row)

    def show_page(self, pid):
        self.flush()
        if time.time() - self.said > 6:
            self.say("")
        self.page = pid
        _id, _g, name, _gr, what = PAGES[IDS.index(pid)]
        self.title.set_text(name)
        self.subtitle.set_text(time.strftime("%A, %d %B") if pid == "home" else what)
        if pid in SECTIONS:
            self.section = pid
            self.stack.set_visible_child_name("browse")
            self.load_browse()
            self.q.grab_focus()
        else:
            self.stack.set_visible_child_name(pid)
            self.load()
            entry = {"ask": self.ask_q, "discover": self.di_q, "home": self.hm_q}.get(pid)
            if entry:
                entry.grab_focus()
        self.numbers()

    def on_browse(self):
        return self.page in SECTIONS

    def load(self):
        if self.on_browse():
            self.fill_cats()
            self.search()
        else:
            {"home": self.load_home, "add": self.load_add, "sort": self.load_sort, "upkeep": self.load_upkeep}.get(self.page, lambda: None)()

    def changed(self, msg=""):
        """Something in the library is different: show it."""
        if msg:
            self.say(msg)
        if self.page != "add":
            self.load()
        self.numbers()

    def tick(self):
        v = self.store.version()
        if v != self.seen:  # `bkmarker work` or a command wrote
            self.seen = v
            f = self.get_focus()
            if self.on_browse() or self.page == "upkeep" or (self.page in ("home", "sort") and not self.typing() and not (f and f.get_ancestor(Gtk.Popover))):
                self.load()
            self.numbers()
        return True

    def start_work(self):
        c = self.store.counts()
        if c["fetching"] or c["indexing"] or c["limited"] or work.pictures_wanted(self.store):
            work.start()

    def keep_working(self):
        """An edited link wants a new vector, GitHub's pause is over. A minute's rest after something that went wrong (state)."""
        c = self.store.counts()
        if time.time() - self.started > (60 if self.store.meta("state") else 5) and (
                c["fetching"] or c["indexing"] or (c["limited"] and int(self.store.meta("github_until", "0")) < time.time())):
            self.started = time.time()
            work.start()
        return True

    started = 0

    def numbers(self):
        c = self.store.counts()
        self.side_info.set_text(f"{c['total']} links")
        for pid, n in (("later", c["later"]), ("sort", c["unsorted"]), ("upkeep", c["dead"])):
            self.badge[pid].set_text(str(n))
            self.badge[pid].set_visible(n > 0)
        check = self.store.meta("check") if work.busy(self.store, "check") else ""
        self.working.set_text("  ·  ".join(x for x in (f"reading {c['fetching']}" if c["fetching"] else "", f"indexing {c['indexing']}" if c["indexing"] else "",
                                                       f"{c['limited']} wait for GitHub" if c["limited"] else "",
                                                       f"{c['archive_waits']} wait for archive.org" if c["archive_waits"] else "", check, self.store.meta("state")) if x))

    def say(self, msg):
        self.said = time.time()
        self.status.set_text(msg or "")

    def on_model(self, dd, _p):
        os.environ["BKMARKER_MODEL"] = MODELS[dd.get_selected()][1]
        os.makedirs(os.path.dirname(MODEL_FILE), exist_ok=True)
        with open(MODEL_FILE, "w") as f:
            f.write(os.environ["BKMARKER_MODEL"])
        self.say(f"Claude: {MODELS[dd.get_selected()][0]} from now on")

    # -------------------------------------------------------------- keyboard --
    def typing(self):
        return isinstance(self.get_focus(), (Gtk.Text, Gtk.TextView, Gtk.Entry))

    def on_key(self, _c, kv, _code, state):
        ctrl, shift = state & Gdk.ModifierType.CONTROL_MASK, state & Gdk.ModifierType.SHIFT_MASK
        f = self.get_focus()
        if f and f.get_ancestor(Gtk.Popover):
            return False
        if ctrl and Gdk.KEY_1 <= kv <= Gdk.KEY_9:
            self.go(IDS[kv - Gdk.KEY_1])
            return True
        if ctrl and kv in (Gdk.KEY_v, Gdk.KEY_V) and (shift or not self.typing()):
            self.paste()
            return True
        if ctrl and kv == Gdk.KEY_f:
            if not self.on_browse():
                self.go("links")
            self.q.grab_focus()
            return True
        if ctrl and kv == Gdk.KEY_z and not self.typing():
            self.undo_last()
            return True
        if kv == Gdk.KEY_Escape:
            find = self.on_browse() and self.q.get_focus_child()
            if self.on_browse() and self.typing() and not find:  # out of the field, back to the list
                (self.gv if self.section == "videos" else self.lv).grab_focus()
            elif self.on_browse() and self.q.get_text():
                self.q.set_text("")
            elif self.typing() and not find and (isinstance(f, Gtk.TextView) or f.get_text()):
                self.set_focus(None)
            else:
                self.close()
            return True
        if self.on_browse() and (not self.typing() or self.q.get_focus_child()):
            return self.browse_key(kv, ctrl, shift)
        if kv == Gdk.KEY_slash and not self.typing():
            self.go("links")
            return True
        if ctrl and kv == Gdk.KEY_Return and self.page == "add":
            self.save_text()
            return True
        return False

    # --------------------------------------------------------------- saving --
    def add_text(self, text, more=None):
        """Save every link in a text; true if there was one."""
        urls = extract(text)
        if not urls:
            self.say("no link in there")
            return False
        new, known = self.store.add([{"url": u} | (more or {}) for u in urls])
        if new:
            self.start_work()
        self.changed("already saved" if not new and len(known) == 1 else f"{len(new)} saved" + (f", {len(known)} already there" if known else ""))
        if self.on_browse():
            self.show_link((new + known)[0])
        return True

    def paste(self):
        def got(clip, res):
            try:
                self.add_text(clip.read_text_finish(res) or "")
            except GLib.Error:
                self.say("no text in the clipboard")

        self.get_clipboard().read_text_async(None, got)

    def on_drop(self, _d, v, _x, _y):
        if isinstance(v, str):
            return not v.startswith("bk:") and self.add_text(v)
        for f in v.get_files():
            if f.get_path():
                self.import_path(f.get_path())
            else:
                self.add_text(f.get_uri())
        return True

    # ----------------------------------------------------------------- home --
    def page_home(self):
        box = vbox(12)
        self.hm_q = Gtk.Entry(placeholder_text="search your links, or paste one to save it")
        self.hm_q.add_css_class("find")
        self.hm_q.connect("activate", self.home_enter)
        box.append(self.hm_q)
        self.hm_tiles = hbox(10, homogeneous=True)
        box.append(self.hm_tiles)
        cols = hbox(14, homogeneous=True, vexpand=True)
        self.hm = {}
        for key in ("new", "later", "old"):
            p = vbox(4)
            p.add_css_class("panel2")
            h = hbox(6)
            h.append(section({"new": "just saved", "later": "for later", "old": "saved and forgotten"}[key]))
            if key == "old":
                h.append(Gtk.Box(hexpand=True))
                h.append(button("others", lambda: (setattr(self, "dice", random.random()), self.load_home()), "another handful you never opened", "chip"))
            p.append(h)
            self.hm[key] = vbox(1)
            p.append(scrolled(self.hm[key]))
            cols.append(p)
        self.dice = time.strftime("%F")  # the same ones all day
        box.append(cols)
        box.append(section("categories"))
        self.hm_cats = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=14, column_spacing=4, row_spacing=4)
        box.append(self.hm_cats)
        return box

    def home_enter(self, e):
        t = e.get_text().strip()
        if not t:
            return
        e.set_text("")
        if extract(t) and " " not in t:
            self.add_text(t)
        else:
            self.open_search(t)

    def load_home(self):
        c = self.store.counts()
        clear(self.hm_tiles)
        week = self.store.one("SELECT COUNT(*) FROM links WHERE deleted_at=0 AND added_at>?", time.time() - 7 * 86400)
        opened = c["total"] - c["unread"]
        for k, v, sub, do in (("links", c["total"] - c["videos"], f"{week} new this week", lambda: self.go("links")), ("videos", c["videos"], "with what is said in them", lambda: self.go("videos")),
                              ("for later", c["later"], "waiting", lambda: self.go("later")), ("favourites", c["starred"], "s on a link", lambda: self.open_search("is:star")),
                              ("opened", opened, f"of {c['total']}", lambda: self.open_search("is:unread")), ("to sort", c["unsorted"], "without a category", lambda: self.go("sort"))):
            b = Gtk.Button(child=tile(k, str(v), sub))
            b.get_child().remove_css_class("tile")
            b.add_css_class("tile")
            b.connect("clicked", lambda _b, do=do: do())
            self.hm_tiles.append(b)
        old = self.store.rows("WHERE deleted_at=0 AND opened=0 AND dead=0 AND later=0 ORDER BY id")
        rows = {"new": self.store.rows("WHERE deleted_at=0 ORDER BY added_at DESC, id DESC LIMIT 12"), "later": self.store.rows("WHERE deleted_at=0 AND later=1 ORDER BY added_at LIMIT 12"),
                "old": random.Random(self.dice).sample(old, min(8, len(old)))}
        for key, got in rows.items():
            clear(self.hm[key])
            for r in got:
                self.hm[key].append(mini(r, self.show_link, f"{ago(r['added_at'])}  ·  {r['category'] or r['host']}" if key == "new" else None))
            if not got:
                self.hm[key].append(label({"new": "Nothing yet: Add brings your bookmarks in.", "later": "Press l on a link to keep it here.", "old": "You opened everything."}[key], "dim", wrap=True))
        self.hm_cats.remove_all()
        for name, n in self.store.categories():
            self.hm_cats.append(button(f"{name}  {n}", lambda name=name: self.open_cat(name), None, "chip"))


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="hub.bkmarker", flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)

    def do_command_line(self, cl):
        """bkmarker app [page] [words to search]: also in a window that is open already."""
        page, *words = cl.get_arguments()[1:] or [""]
        win = self.get_active_window()
        if win is None:
            reload_css()
            load_css()
            win = Window(self, page or "home", " ".join(words))
        elif words:
            win.q.set_text(" ".join(words))
            win.go(page)
        elif page:
            win.go(page)
        win.present()
        return 0


if __name__ == "__main__":
    sys.exit(App().run(sys.argv))
