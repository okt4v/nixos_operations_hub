#!/usr/bin/env python3
"""widgets-app: the wallpaper widgets, arranged in a normal window (GTK 4).

Left: every widget (on/off, its place, its order, where a row starts). Right: what
the chosen widget shows, its options and a preview. Every change runs the
`widgets` command, which edits config/eww/widgets.conf and config/eww/fields.conf
and updates the dashboard; this window only shows what those files say (and
follows them when they are edited elsewhere). Colours and fonts come from the
palette (hubgtk), as everywhere else. Escape closes it.
"""

import json
import os
import sys

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

from hubgtk import (  # noqa: E402
    HUB, button, clear, close_on_escape, ell, fit, label, page_keys, run_async, section, start_css, tool)

WIDGETS = tool("widgets")
FILES = [os.path.join(HUB, "config", "eww", f) for f in ("widgets.conf", "fields.conf")]


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Widgets")
        fit(self, 1150, 760)
        self.sel = None
        self.state = {}
        self.busy = False  # while the lists are rebuilt, their signals do nothing
        self.preview_gen = 0

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.add_css_class("main")
        for side in ("top", "bottom", "start", "end"):
            getattr(outer, f"set_margin_{side}")(12)
        self.set_child(outer)

        top = Gtk.Box(spacing=8)
        top.append(label("Widgets", "title"))
        top.append(label("on the wallpaper of empty workspaces", "dim", hexpand=True))
        top.append(label("dashboard", "dim"))
        self.dash = Gtk.Switch(valign=Gtk.Align.CENTER, tooltip_text="show or hide all widgets; they show only on workspaces with no windows")
        self.dash.connect("notify::active", self.on_dash)
        top.append(self.dash)
        top.append(button("layout file", lambda: self.act("edit"), "config/eww/widgets.conf: places, rows, order"))
        top.append(button("fields file", lambda: self.act("edit", "fields"), "config/eww/fields.conf: what each shows"))
        outer.append(top)

        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, vexpand=True, position=470)
        outer.append(paned)

        # left: the widgets, grouped by place
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, css_classes=["panel2"])
        left.append(label("a name opens it on the right", "dim"))
        self.wlist = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.wlist.connect("row-selected", self.on_pick)
        sc = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        sc.set_child(self.wlist)
        left.append(sc)
        paned.set_start_child(left)
        paned.set_shrink_start_child(False)

        # right: the chosen widget
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_start=12, css_classes=["panel2"])
        self.title = label("", "title")
        self.about = label("", "dim")
        right.append(self.title)
        right.append(self.about)
        right.append(self.head("shown", "in this order (left to right, top to bottom)"))
        self.shown = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        right.append(self.shown)
        right.append(self.head("more", "a click adds it"))
        self.more = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=4, row_spacing=4, column_spacing=4)
        right.append(self.more)
        self.opts_head = section("options")
        right.append(self.opts_head)
        self.opts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        right.append(self.opts)
        right.append(section("preview"))
        self.preview = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, halign=Gtk.Align.START)
        right.append(self.preview)
        rs = Gtk.ScrolledWindow(hexpand=True)
        rs.set_child(right)
        paned.set_end_child(rs)

        self.status = ell(label("", "status"), 90)  # shortened: a long complaint must not widen the window
        outer.append(self.status)
        # Ctrl+1… the first widgets, Ctrl+Page Up/Down the one before or after
        page_keys(self, lambda: ([w["name"] for w in self.state.get("widgets", [])], self.sel), self.load)
        self.working = 0

        # follow the two files, whoever edits them
        self.monitors = []
        for path in FILES:
            mon = Gio.File.new_for_path(path).monitor_file(Gio.FileMonitorFlags.NONE, None)
            mon.connect("changed", self.on_file)
            self.monitors.append(mon)
        self.pending = 0
        self.load()

    # ---- state ----
    def head(self, title, sub):
        b = Gtk.Box(spacing=10)
        b.append(section(title))
        b.append(label(sub, "dim"))
        return b

    def load(self, sel=None):
        """`widgets app json` off the main loop: the window never waits for eww or the scripts."""
        if sel:
            self.sel = sel
        self.load_gen = getattr(self, "load_gen", 0) + 1
        gen = self.load_gen
        run_async([WIDGETS, "app", "json", self.sel or ""], lambda ok, out, err: gen == self.load_gen and self.loaded(out))

    def loaded(self, out):
        try:
            self.state = json.loads(out)
        except json.JSONDecodeError:
            self.say("widgets app json gave nothing readable")
            return
        self.sel = self.state["sel"]
        # does it still fit? (an estimate; widgets check)
        run_async([WIDGETS, "check"], lambda ok, out, err: out.strip() and not self.working and self.say(out.strip().replace("\n", "; ")))
        self.busy = True
        self.dash.set_active(not self.state["hidden"])
        self.fill_widgets()
        self.fill_widget()
        self.busy = False
        self.load_preview()

    def act(self, *args, sel=None):
        """A `widgets` command in the background; one at a time, its complaint (if any) in the status line."""
        if self.busy or self.working:
            return
        self.working = 1
        self.say("working…")

        def done(ok, out, err):
            self.working = 0
            self.say("" if ok else (err or out).strip())
            if args[0] != "edit":
                self.load(sel)

        run_async([WIDGETS, *args], done)

    def say(self, msg):
        self.status.set_text(msg)
        self.status.set_tooltip_text(msg or None)

    def on_file(self, *_):
        # several events per save: reload once, a moment later
        self.pending += 1
        n = self.pending
        GLib.timeout_add(250, lambda: (n == self.pending and self.load(), False)[1])

    # ---- left ----
    def fill_widgets(self):
        clear(self.wlist)
        places = self.state["places"]
        last = None
        pick = None
        for w in self.state["widgets"]:
            if w["place"] != last:
                head = Gtk.ListBoxRow(selectable=False, activatable=False)
                head.set_child(section(w["place"]))
                self.wlist.append(head)
                last = w["place"]
            row = Gtk.ListBoxRow()
            row.name = w["name"]
            box = Gtk.Box(spacing=6)
            sw = Gtk.Switch(active=w["on"], valign=Gtk.Align.CENTER, tooltip_text="on / off")
            sw.connect("notify::active", lambda s, _p, n=w["name"]: self.act("on" if s.get_active() else "off", n))
            box.append(sw)
            box.append(label(w["name"], None if w["on"] else "dim", hexpand=True))
            dd = Gtk.DropDown.new_from_strings(places)
            dd.set_selected(places.index(w["place"]) if w["place"] in places else 0)
            dd.set_tooltip_text("where on the screen")
            dd.set_size_request(150, -1)
            dd.connect("notify::selected", lambda d, _p, n=w["name"]: self.act("move", n, places[d.get_selected()]))
            box.append(dd)
            box.append(button("↑", lambda n=w["name"]: self.act("move", n, "up"), "earlier in its place: more to the left, or a row up"))
            box.append(button("↓", lambda n=w["name"]: self.act("move", n, "down"), "later in its place: more to the right, or a row down"))
            box.append(button("↵", lambda n=w["name"]: self.act("row", n),
                              "a new row starts here" if not w["brk"] else "a row starts here: a click joins it to the row before",
                              "on" if w["brk"] else None))
            row.set_child(box)
            self.wlist.append(row)
            if w["name"] == self.sel:
                pick = row
        if pick:
            self.wlist.select_row(pick)

    def on_pick(self, _lb, row):
        if self.busy or row is None or not hasattr(row, "name") or row.name == self.sel:
            return
        self.load(row.name)

    def on_dash(self, sw, _p):
        if not self.busy:
            self.act("show" if sw.get_active() else "hide")

    # ---- right ----
    def fill_widget(self):
        s, n = self.state, self.sel
        self.title.set_text(n)
        self.about.set_text(s["about"])
        shown = [f for f in s["fields"] if f["on"]]
        other = [f for f in s["fields"] if not f["on"]]
        clear(self.shown)
        if not s["fields"]:
            self.shown.append(label("nothing to choose here", "dim"))
        for i, f in enumerate(shown):
            box = Gtk.Box(spacing=6)
            box.append(label(f["k"], "mono", "b"))
            box.append(label(f["label"], "dim", hexpand=True))
            box.append(button("↑", lambda k=f["k"]: self.act("fields", n, "up", k), "earlier: more to the left (a column) or higher (a line)"))
            box.append(button("↓", lambda k=f["k"]: self.act("fields", n, "down", k), "later: more to the right (a column) or lower (a line)"))
            if other:
                # swap: another field in exactly this place
                dd = Gtk.DropDown.new_from_strings(["⇄ swap for…"] + [o["k"] for o in other])
                dd.set_tooltip_text("put another field in its place")
                dd.connect("notify::selected", lambda d, _p, k=f["k"], o=other:
                           d.get_selected() and self.act("fields", n, "swap", k, o[d.get_selected() - 1]["k"]))
                box.append(dd)
            box.append(button("✕", lambda k=f["k"]: self.act("fields", n, "off", k), "stop showing it (it moves to MORE below)"))
            self.shown.append(box)
        clear(self.more)
        for f in other:
            b = button(f"+ {f['k']}", lambda k=f["k"]: self.act("fields", n, "on", k), f"{f['label']}: show it too (at the end)")
            self.more.append(b)
        clear(self.opts)
        self.opts_head.set_visible(bool(s["opts"]))
        for o in s["opts"]:
            box = Gtk.Box(spacing=8)
            box.append(label(o["label"], hexpand=True))
            sp = Gtk.SpinButton.new_with_range(o["min"], o["max"], 1)
            sp.set_tooltip_text(f"{o['label']}: from {o['min']} to {o['max']}")
            sp.set_value(o["v"])
            sp.connect("value-changed", lambda w, k=o["k"]: self.act("opt", n, k, str(int(w.get_value()))))
            box.append(sp)
            self.opts.append(box)

    def load_preview(self):
        """`widgets data <name>` off the main loop (markets may go to the network)."""
        self.preview_gen += 1
        gen, n = self.preview_gen, self.sel
        clear(self.preview)
        if n == "welcome":
            self.preview.append(label("the open setup steps (hub doctor)", "dim"))
            return
        self.preview.append(label("…", "dim"))
        proc = Gio.Subprocess.new([WIDGETS, "data", n], Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)

        def done(p, res):
            _ok, out, _err = p.communicate_utf8_finish(res)
            if gen == self.preview_gen:
                self.draw_preview(n, out)

        proc.communicate_utf8_async(None, None, done)

    def draw_preview(self, n, out):
        clear(self.preview)
        try:
            d = json.loads(out)
        except (json.JSONDecodeError, TypeError):
            self.preview.append(label("no data", "dim"))
            return
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        panel.add_css_class("panel")
        panel.append(label(n.upper(), "title"))
        rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        rows.add_css_class("rows")
        if not d.get("rows"):
            rows.append(label(d.get("empty", "–"), "dim"))
        for r in d.get("rows", []):
            line = Gtk.Box(spacing=10)
            for c in r["c"]:
                if c["t"]:
                    line.append(label(c["t"], "mono", *c.get("c", "").split()))
            rows.append(line)
        if d.get("controls"):
            ctl = Gtk.Box(spacing=6)
            for t in ("⏮", "⏯", "⏭"):
                ctl.append(Gtk.Button(label=t, sensitive=False))
            rows.append(ctl)
        panel.append(rows)
        self.preview.append(panel)


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="hub.widgets", flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_activate(self):
        win = self.get_active_window()
        if win is None:
            start_css()
            win = Window(self)
            close_on_escape(win)
        win.present()


if __name__ == "__main__":
    sys.exit(App().run(sys.argv[:1]))
