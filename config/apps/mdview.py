"""hub Markdown (`mdview <file> [line]`): a Markdown file the way zathura shows a PDF. Only the page and a status line,
zathura's keys, drawn again whenever the file is saved. A line number scrolls to what is written there (nvim's \\lv).
learnmd.py makes the widgets, pandoc reads the text.
ponytail: every save builds the whole page anew; nothing to notice in a note, about 5 s for 140 kB (docs/GUIDE.md).
If that hurts, keep the widgets of the blocks that did not change."""

import os
import re
import subprocess
import sys
from urllib.parse import unquote

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Graphene", "1.0")
from gi.repository import Gdk, Gio, GLib, Graphene, Gtk, Pango  # noqa: E402

from hubgtk import clear, ell, fit, hbox, in_thread, label, on_width, reload_css, scrolled, start_css, vbox  # noqa: E402
from learncharts import P  # noqa: E402
from learnmd import Doc, md_css, parse  # noqa: E402

COLUMN = 820  # the text's width at zoom 1
ZOOM = [1.0]  # of every window: the rules are the program's


def app_css(p):
    P.update(p)
    return md_css(p, ZOOM[0]) + f"""
    .md {{ font-size: {round(15 * ZOOM[0])}px; }}
    .status {{ background: {p['sel']}; padding: 2px 8px; font-size: 12px; }}
    .index row {{ padding: 4px 16px; }}
    """


def tilde(path):
    home = os.path.expanduser("~/")
    return "~/" + path[len(home):] if path.startswith(home) else path


class Window(Gtk.ApplicationWindow):
    def __init__(self, app, path, line):
        super().__init__(application=app)
        self.path, self.text, self.doc, self.mon, self.later = path, None, None, None, 0
        self.trail, self.turn, self.g = [], 0, False
        self.query, self.hits, self.at = "", [], -1
        fit(self, 1000, 1100)
        self.page = vbox(0)
        self.sc = scrolled(self.page)
        self.index = Gtk.ListBox(css_classes=["index"])
        self.index.connect("row-activated", lambda _l, row: self.pick(row))
        self.stack = Gtk.Stack(vexpand=True)
        self.stack.add_named(self.sc, "page")
        self.stack.add_named(scrolled(self.index), "index")
        self.left, self.right = ell(label(""), 200), label("")
        self.left.set_ellipsize(Pango.EllipsizeMode.START)
        self.bar = hbox(12, css_classes=["status"])
        self.bar.append(self.left)
        self.bar.append(self.right)
        self.find = Gtk.Entry(visible=False, placeholder_text="search")
        self.find.connect("activate", lambda e: self.search(e.get_text()))
        box = vbox(0)
        for w in (self.stack, self.find, self.bar):
            box.append(w)
        self.set_child(box)
        self.adj = self.sc.get_vadjustment()
        for sig in ("value-changed", "changed"):
            # not at once: "changed" comes in the middle of a layout, where a label must not change
            self.adj.connect(sig, lambda *_: GLib.idle_add(self.where))
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.key)
        self.add_controller(keys)
        on_width(self, self.margins)
        self.open(path, lambda: self.to_line(line))

    # ---------------------------------------------------------------- file --
    def open(self, path, then=None):
        """Show a file; then() once it is on the screen."""
        self.path, self.text = path, None
        self.set_title(tilde(path))
        self.say("")
        if self.mon:
            self.mon.cancel()
        self.mon = Gio.File.new_for_path(path).monitor_file(Gio.FileMonitorFlags.NONE, None)
        self.mon.connect("changed", self.changed)
        self.load(then)

    def changed(self, *_):
        """An editor's save is several events."""
        if self.later:
            GLib.source_remove(self.later)

        def fire():
            self.later = 0
            self.load()
            return False

        self.later = GLib.timeout_add(80, fire)

    def load(self, then=None):
        try:
            with open(self.path, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError as e:  # also for a moment while an editor replaces it: what is shown stays
            return self.say(f"{tilde(self.path)}: {e.strerror}")
        if text == self.text:
            return self.after(then) if then else None
        self.text = text
        self.turn += 1
        turn = self.turn

        def done(got, err):
            if turn != self.turn:  # saved again meanwhile
                return
            self.doc = Doc(self.link, folder=os.path.dirname(self.path))
            new = self.doc.render(text, got)
            new.set_size_request(-1, 1)  # an empty file has a height too: after() waits for one
            clear(self.page)  # the scrolled box stays, so the place in it does too
            self.page.append(new)
            self.margins(self.get_width())
            self.hits, self.at = self.matches(), -1
            self.fill_index()
            self.say(err or "")
            if then:
                self.after(then)

        in_thread(lambda: parse(text, pos=True), done)

    def after(self, do):
        """do() once the page has its size."""
        def tick(*_):
            shown = self.page.get_first_child()
            if shown is None or not shown.get_height():
                return True
            do()
            return False

        self.add_tick_callback(tick)

    # --------------------------------------------------------------- place --
    def margins(self, width):
        side = max(24, int((width - COLUMN * ZOOM[0]) / 2))
        if (w := self.page.get_first_child()) is not None:
            w.set_margin_start(side)
            w.set_margin_end(side)
            w.set_margin_top(24)
            w.set_margin_bottom(48)

    def y(self, w):
        ok, p = w.compute_point(self.page, Graphene.Point().init(0, 0))
        return p.y if ok else 0

    def to(self, y):
        self.adj.set_value(y)

    def to_line(self, line):
        """The block written at this line (or the last one before it) a quarter down the window."""
        before = [p for p in self.doc.places if p[0] <= line]
        if line <= 1 or not before:
            return self.to(0) if line else None
        first, end, w = max(before, key=lambda p: (p[0], -p[1]))
        part = min(1, (line - first) / max(1, end - first))
        self.to(self.y(w) + part * w.get_height() - self.adj.get_page_size() / 4)

    def where(self):
        room = self.adj.get_upper() - self.adj.get_page_size()
        self.right.set_text(f"{round(100 * self.adj.get_value() / room) if room > 0 else 100}%")

    def say(self, text):
        self.left.set_text(text or tilde(self.path))

    # --------------------------------------------------------------- links --
    def link(self, uri):
        if re.match(r"(https?|mailto):", uri):
            subprocess.Popen(["xdg-open", uri], start_new_session=True)
            return
        name, _, part = unquote(uri).partition("#")
        path = os.path.realpath(os.path.join(os.path.dirname(self.path), name)) if name else self.path
        if re.match(r"[a-zA-Z][\w+.-]*:", uri) or not os.path.exists(path):
            self.say(f"cannot open {uri}")
        elif path == self.path or path.lower().endswith((".md", ".markdown")):
            self.trail.append((self.path, self.adj.get_value()))
            if path == self.path:
                self.to_part(part)
            else:
                self.open(path, lambda: self.to_part(part))
        else:
            subprocess.Popen(["xdg-open", path], start_new_session=True)

    def to_part(self, part):
        self.to(next((self.y(h[2]) for h in self.doc.heads if h[3] == part), 0))

    def back(self):
        if self.trail:
            path, y = self.trail.pop()
            if path == self.path:
                self.to(y)
            else:
                self.open(path, lambda: self.to(y))

    # --------------------------------------------------------------- index --
    def fill_index(self):
        clear(self.index)
        for level, title, w, _id in self.doc.heads:
            lb = label(title)
            lb.set_margin_start(20 * (level - 1))
            row = Gtk.ListBoxRow(child=lb)
            row.head = w
            self.index.append(row)

    def show_index(self, on):
        if on and not self.doc.heads:
            return self.say("no headings")
        self.stack.set_visible_child_name("index" if on else "page")
        if on:
            here = self.adj.get_value() + 40
            n = max([i for i, h in enumerate(self.doc.heads) if self.y(h[2]) <= here] or [0])
            self.index_to(n)
            row = self.index.get_row_at_index(n)

            def settled(*_):  # scrolled to only once the list has its size
                if not row.get_height():
                    return row.get_mapped()
                if row.is_selected():
                    self.set_focus(None)
                    row.grab_focus()
                return False

            row.add_tick_callback(settled)

    def index_to(self, n):
        row = self.index.get_row_at_index(max(0, min(n, len(self.doc.heads) - 1)))
        self.index.select_row(row)
        row.grab_focus()

    def pick(self, row):
        self.show_index(False)
        self.trail.append((self.path, self.adj.get_value()))
        self.to(self.y(row.head))

    # -------------------------------------------------------------- search --
    def matches(self):
        """(label, from, to) of every match, in the page's order."""
        if not self.query or not self.doc:
            return []
        look = re.compile(re.escape(self.query), re.I)
        return [(w, *m.span()) for w in self.doc.under(self.page) if isinstance(w, Gtk.Label) for m in look.finditer(w.get_text())]

    def match_y(self, hit):
        w, a, _b = hit
        return self.y(w) + w.get_layout().index_to_pos(len(w.get_text()[:a].encode())).y / Pango.SCALE

    def search(self, words):
        self.close_find()
        self.unmark()
        self.query = words
        self.hits, self.at = self.matches(), -1
        self.next(1)

    def unmark(self):
        if 0 <= self.at < len(self.hits):
            self.hits[self.at][0].select_region(0, 0)

    def next(self, d):
        if not self.hits:
            return self.say(f"not found: {self.query}" if self.query else "")
        self.unmark()
        if self.at < 0:  # the first one from here on
            here = self.adj.get_value()
            self.at = next((i for i, h in enumerate(self.hits) if self.match_y(h) >= here), 0)
        else:
            self.at = (self.at + d) % len(self.hits)
        hit = self.hits[self.at]
        hit[0].select_region(*hit[1:])
        y, size = self.match_y(hit), self.adj.get_page_size()
        if not self.adj.get_value() <= y <= self.adj.get_value() + size - 40:
            self.to(y - size / 3)
        self.say(f"/{self.query}  {self.at + 1} of {len(self.hits)}")

    def close_find(self):
        self.find.set_visible(False)
        self.set_focus(None)

    # ---------------------------------------------------------------- keys --
    def zoom(self, z):
        part = self.adj.get_value() / max(1, self.adj.get_upper())
        ZOOM[0] = max(0.5, min(3.0, z))
        reload_css()
        for w in self.get_application().get_windows():
            w.margins(w.get_width())
        # the new sizes are there one frame later
        GLib.timeout_add(60, lambda: (self.to(part * self.adj.get_upper()), False)[1])

    def key(self, _c, kv, _code, st):
        ctrl, key = bool(st & Gdk.ModifierType.CONTROL_MASK), Gdk.keyval_name(kv)
        if st & (Gdk.ModifierType.ALT_MASK | Gdk.ModifierType.SUPER_MASK):
            return False
        if self.find.get_visible():
            if key == "Escape":
                self.close_find()
            return key == "Escape"
        if self.doc is None:
            if key == "q":
                self.close()
            return key == "q"
        if self.stack.get_visible_child_name() == "index":
            n = row.get_index() if (row := self.index.get_selected_row()) else 0
            do = {"j": lambda: self.index_to(n + 1), "Down": lambda: self.index_to(n + 1), "k": lambda: self.index_to(n - 1), "Up": lambda: self.index_to(n - 1),
                  "g": lambda: self.index_to(0), "G": lambda: self.index_to(len(self.doc.heads)), "Return": lambda: row and self.pick(row),
                  "l": lambda: row and self.pick(row), "Tab": lambda: self.show_index(False), "Escape": lambda: self.show_index(False), "q": self.close}.get(key)
            if do and not ctrl:
                do()
            return bool(do and not ctrl)
        page, now, g = self.adj.get_page_size(), self.adj.get_value(), self.g
        self.g = False

        def by(d):
            return lambda: self.to(now + d)

        def ask():
            self.find.set_text("")
            self.find.set_visible(True)
            self.find.grab_focus()

        def top():
            self.g = not g
            if g:
                self.to(0)

        def clean():
            self.unmark()
            self.query, self.hits, self.at = "", [], -1
            self.say("")

        def again():
            self.text = None
            self.load()

        if ctrl:
            do = {"d": by(page / 2), "u": by(-page / 2), "f": by(page * 0.9), "b": by(-page * 0.9), "o": self.back,
                  "plus": lambda: self.zoom(ZOOM[0] + 0.1), "minus": lambda: self.zoom(ZOOM[0] - 0.1), "0": lambda: self.zoom(1.0)}.get(key)
        else:
            do = {"j": by(60), "Down": by(60), "k": by(-60), "Up": by(-60), "d": by(page / 2), "u": by(-page / 2),
                  "space": by(page * (-0.9 if st & Gdk.ModifierType.SHIFT_MASK else 0.9)), "J": by(page * 0.9), "K": by(-page * 0.9),
                  "Page_Down": by(page * 0.9), "Page_Up": by(-page * 0.9), "g": top, "Home": lambda: self.to(0), "G": lambda: self.to(self.adj.get_upper()),
                  "End": lambda: self.to(self.adj.get_upper()), "slash": ask, "n": lambda: self.next(1), "N": lambda: self.next(-1), "Escape": clean,
                  "Tab": lambda: self.show_index(True), "BackSpace": self.back, "r": again, "q": self.close,
                  "plus": lambda: self.zoom(ZOOM[0] + 0.1), "minus": lambda: self.zoom(ZOOM[0] - 0.1), "equal": lambda: self.zoom(1.0)}.get(key)
        if do:
            do()
        return bool(do)


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="hub.mdview", flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)

    def do_command_line(self, cl):
        """A window per file; for one that is open already: to the line, and to the front."""
        args = cl.get_arguments()[1:]
        if not args:
            cl.printerr_literal("usage: mdview <file> [line]\n")
            return 1
        path = os.path.realpath(cl.create_file_for_arg(args[0]).get_path() or "")
        line = int(args[1]) if args[1:] and args[1].isdecimal() else 0
        if not os.path.isfile(path):
            cl.printerr_literal(f"mdview: no file {args[0]}\n")
            return 1
        if not self.get_windows():
            start_css(app_css)
        win = next((w for w in self.get_windows() if w.path == path), None)
        if win is None:
            Window(self, path, line).present()
            return 0
        win.show_index(False)
        win.load(lambda: win.to_line(line))
        # sway only marks a window that asks for the focus; anything odd in the name is a dot of the pattern
        if os.environ.get("SWAYSOCK"):
            subprocess.Popen(["swaymsg", "-q", f'[app_id="^hub.mdview$" title="^{re.sub(r"[^\w/]", ".", win.get_title())}$"] focus'])
        else:
            win.present()
        return 0


def check():
    """mdview-app --check (hub selftest): the lines of the blocks, on which "go to this line" stands."""
    got = parse("---\nt: x\n---\n# A *b*\n\ntext\nmore\n\n- [ ] do it\n\n```\nc\n```\n", pos=True)
    assert [(b["t"], b["pos"][0]) for b in got] == [("Header", 4), ("Para", 6), ("BulletList", 9), ("CodeBlock", 11)], got
    assert [x["t"] for x in got[0]["c"][2]] == ["Str", "Space", "Emph"], got[0]
    assert [x.get("c") for x in got[2]["c"][0][0]["c"]] == ["☐", None, "do", None, "it"], got[2]
    print("ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        sys.exit(check())
    sys.exit(App().run(sys.argv))
