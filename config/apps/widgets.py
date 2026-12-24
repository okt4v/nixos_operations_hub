#!/usr/bin/env python3
"""widgets-app: the wallpaper widgets, arranged in a normal window (GTK 4).

Left: the screen as a map of its nine places, each with its widgets in their rows, as
they stand on the wallpaper; drag a widget to where it should be (onto another: just
before it; onto a row's free end: the end of that row; onto the place: a row below), or
down to "switched off"; the + of a place lists the ones switched off, to add without the
mouse. Right: the chosen widget: on/off and the same moves as buttons
(for the keyboard), what it shows, its options and a preview. Every change runs the
`widgets` command, which edits config/eww/widgets.conf and config/eww/fields.conf
and updates the dashboard; this window only shows what those files say (and
follows them when they are edited elsewhere). Colours and fonts come from the
palette (hubgtk), as everywhere else. Escape closes it.
"""

import json
import os
import sys

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, GLib, GObject, Gtk  # noqa: E402

from hubgtk import (  # noqa: E402
    HUB, button, clear, close_on_escape, ell, fit, grounds, label, mix, page_keys, run_async, section, start_css, tool)

WIDGETS = tool("widgets")
FILES = [os.path.join(HUB, "config", "eww", f) for f in ("widgets.conf", "fields.conf")]
# each widget's sign (Nerd Font), beside its name on the map
SIGN = {"agenda": "󰃭", "tasks": "󰄲", "system": "󰍛", "markets": "󰄪", "focus": "󰓾", "weather": "󰖐", "projects": "󰉋", "net": "󰛳",
        "music": "󰝚", "inbox": "󰚇", "month": "󰸗", "services": "󰒋", "welcome": "󰙨", "hosts": "󰌢", "study": "󰑴", "quote": "󰝗",
        "ai": "󰚩", "time": "󰥔"}
PLACES = ["top-left", "top", "top-right", "left", "center", "right", "bottom-left", "bottom", "bottom-right"]


def css(p):
    """The map: a place is a dashed box, a spot you can drop on lights up while a widget is over it."""
    tile, line, _side = grounds(p)
    return f"""
    .screen {{ background: {p['bg']}; border: 2px solid {line}; border-radius: 14px; padding: 10px; }}
    .place {{ background: {mix(p['bg'], p['fg'], 0.025)}; border: 1px solid transparent; border-radius: 10px; padding: 8px; }}
    .place .where {{ color: {p['mute']}; font-size: 11px; font-weight: 700; }}
    .place button.add {{ min-width: 20px; min-height: 20px; padding: 0; color: {p['mute']}; background: transparent; border-color: transparent; }}
    .place button.add:hover {{ color: {p['acc']}; border-color: {line}; }}
    .sign {{ font-family: "Symbols Nerd Font", "{p['mono']}"; font-size: 14px; color: {p['mute']}; }}
    button.chip.w.on .sign {{ color: {p['acc']}; }}
    .shown {{ background: {tile}; border-radius: 8px; padding: 2px 4px 2px 10px; }}
    .shown button {{ padding: 2px 8px; min-height: 0; }}
    .slot {{ border: 1px dashed transparent; border-radius: 8px; padding: 2px; min-height: 26px; }}
    .newrow {{ border: 1px dashed transparent; border-radius: 8px; color: {p['mute']}; font-size: 11px; padding: 2px 6px; }}
    .slot:drop(active), .newrow:drop(active), .place:drop(active), .tray:drop(active), button.chip:drop(active) {{
        border: 1px solid {p['acc']}; background: {tile}; }}
    button.chip.w {{ font-size: 13px; padding: 5px 12px; background: {tile}; border: 1px solid {line}; border-radius: 9px; }}
    button.chip.w.on {{ border-color: {p['acc']}; color: {p['acc']}; }}
    button.chip.w.off {{ color: {p['mute']}; }}
    .tray {{ border: 1px dashed {line}; border-radius: 10px; padding: 6px; min-height: 34px; }}
    """


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Widgets")
        fit(self, 1240, 800)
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

        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, vexpand=True, position=720)
        outer.append(paned)

        # left: the screen, its nine places, the widgets in them; below, the ones switched off
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, css_classes=["panel2"])
        left.append(label("Your screen: drag a widget to where it should be, or down to switched off. "
                          "Onto another puts it before that one. A click opens it on the right.", "dim", wrap=True))
        self.screen = Gtk.Grid(column_homogeneous=True, row_homogeneous=False, column_spacing=8, row_spacing=8, vexpand=True, css_classes=["screen"])
        left.append(self.screen)
        left.append(section("switched off"))
        self.tray = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, row_spacing=4, column_spacing=4, css_classes=["tray"])
        self.drop_on(self.tray, lambda n: self.act("off", n, sel=n))
        left.append(self.tray)
        sc = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        sc.set_child(left)
        paned.set_start_child(sc)
        paned.set_shrink_start_child(False)

        # right: the chosen widget
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_start=12, css_classes=["panel2"])
        self.title = label("", "title")
        self.about = label("", "dim")
        name = Gtk.Box(spacing=10)
        name.append(self.title)
        self.on_off = Gtk.Box(halign=Gtk.Align.END, hexpand=True)
        name.append(self.on_off)
        right.append(name)
        right.append(self.about)
        # the same moves as on the map, for the keyboard
        self.where = Gtk.Box(spacing=6)
        right.append(self.where)
        # what it looks like now, before the choices that change it
        self.preview = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, halign=Gtk.Align.START)
        right.append(self.preview)
        right.append(self.head("shown", "in this order (left to right, top to bottom)"))
        self.shown = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        right.append(self.shown)
        right.append(self.head("more", "a click adds it"))
        self.more = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=4, row_spacing=4, column_spacing=4)
        right.append(self.more)
        self.opts_head = section("options")
        right.append(self.opts_head)
        self.opts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        right.append(self.opts)
        rs = Gtk.ScrolledWindow(hexpand=True)
        rs.set_child(right)
        paned.set_end_child(rs)

        self.status = ell(label("", "status"), 90)  # shortened: a long complaint must not widen the window
        self.status.set_visible(False)
        outer.append(self.status)
        # Ctrl+1… the first widgets, Ctrl+Page Up/Down the one before or after
        page_keys(self, lambda: ([w["name"] for w in self.state.get("widgets", [])], self.sel), self.load)
        self.working = 0
        self.queue = []  # clicks made while a command runs: one after the other, none lost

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
        """A `widgets` command in the background; one at a time (they write the same file), its complaint (if any) in the status line."""
        if self.busy:
            return
        if self.working:
            self.queue.append((args, sel))
            return
        self.working = 1
        self.say("working…")

        def done(ok, out, err):
            self.working = 0
            self.say("" if ok else (err or out).strip())
            if self.queue:
                nxt, to = self.queue.pop(0)
                self.act(*nxt, sel=to)
                return
            if args[0] != "edit":
                self.load(sel)

        run_async([WIDGETS, *args], done)

    def say(self, msg):
        self.status.set_text(msg)
        self.status.set_visible(bool(msg))
        self.status.set_tooltip_text(msg or None)

    def on_file(self, *_):
        # several events per save: reload once, a moment later
        self.pending += 1
        n = self.pending
        GLib.timeout_add(250, lambda: (n == self.pending and self.load(), False)[1])

    # ---- left: the map ----
    def drop_on(self, w, then):
        """then(name) when a widget is dropped on w."""
        t = Gtk.DropTarget.new(GObject.TYPE_STRING, Gdk.DragAction.MOVE)
        t.connect("drop", lambda _t, value, _x, _y: (self.busy or then(value), True)[1])
        w.add_controller(t)

    def chip(self, w):
        """A widget on the map or in the tray: a click picks it, a drag moves it."""
        b = button("", lambda n=w["name"]: self.load(n), "drag it somewhere else; a click opens it on the right",
                   "chip w " + ("on" if w["name"] == self.sel else "") + ("" if w["on"] else " off"))
        inner = Gtk.Box(spacing=8)
        inner.append(label(SIGN.get(w["name"], "󰕰"), "sign"))
        inner.append(label(w["name"]))
        b.set_child(inner)
        b.update_property([Gtk.AccessibleProperty.LABEL], [w["name"]])
        src = Gtk.DragSource(actions=Gdk.DragAction.MOVE)
        src.connect("prepare", lambda _s, _x, _y, n=w["name"]: Gdk.ContentProvider.new_for_value(n))
        src.connect("drag-begin", lambda s, _d, b=b: s.set_icon(Gtk.WidgetPaintable.new(b), 10, 10))
        b.add_controller(src)
        return b

    def adder(self, place, off):
        """The + of a place: the switched-off widgets, a click puts one there."""
        pop = Gtk.Popover()
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=3, min_children_per_line=2, row_spacing=4, column_spacing=4)
        for w in off:
            flow.append(button(f"{w['name']}", lambda n=w["name"]: (pop.popdown(), self.act("put", n, place, "new", sel=n)), f"show it {place.replace('-', ' ')}"))
        pop.set_child(flow if off else label("every widget is on already; drag one here", "dim"))
        b = Gtk.MenuButton(child=label("+", "dim"), popover=pop, tooltip_text="add a widget that is switched off", valign=Gtk.Align.CENTER)
        b.get_first_child().add_css_class("add")
        return b

    def fill_widgets(self):
        clear(self.screen)
        ws = self.state["widgets"]
        off = [w for w in ws if not w["on"]]
        for i, place in enumerate(PLACES):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, css_classes=["place"], vexpand=True)
            align = Gtk.Align.START if place.endswith("left") else Gtk.Align.END if place.endswith("right") else Gtk.Align.CENTER
            head = Gtk.Box(spacing=4)
            head.append(label(place.replace("-", " "), "where", hexpand=True))
            head.append(self.adder(place, off))
            box.append(head)
            rows = {}
            for w in ws:
                if w["on"] and w["place"] == place:
                    rows.setdefault(w["row"], []).append(w)
            for r, row in sorted(rows.items()):
                line = Gtk.Box(spacing=4, halign=Gtk.Align.FILL, css_classes=["slot"])
                inner = Gtk.Box(spacing=4, halign=align, hexpand=True)
                for w in row:
                    c = self.chip(w)
                    self.drop_on(c, lambda n, o=w["name"], p=place: self.act("put", n, p, "before", o, sel=n))
                    inner.append(c)
                line.append(inner)
                line.set_tooltip_text("drop here: the end of this row")
                self.drop_on(line, lambda n, p=place, r=r: self.act("put", n, p, str(r), sel=n))
                box.append(line)
            new = label("" if rows else "empty", "newrow", xalign=0.5)
            new.set_vexpand(True)
            self.drop_on(new, lambda n, p=place: self.act("put", n, p, "new", sel=n))
            box.append(new)
            self.drop_on(box, lambda n, p=place: self.act("put", n, p, "new", sel=n))
            self.screen.attach(box, i % 3, i // 3, 1, 1)
        clear(self.tray)
        for w in off:
            self.tray.append(self.chip(w))
        if not off:
            self.tray.append(label("none: drop one here to switch it off", "dim"))

    def on_dash(self, sw, _p):
        if not self.busy:
            self.act("show" if sw.get_active() else "hide")

    # ---- right ----
    def fill_widget(self):
        s, n = self.state, self.sel
        self.title.set_text(n)
        self.about.set_text(s["about"])
        clear(self.where)
        clear(self.on_off)
        w = next((x for x in s["widgets"] if x["name"] == n), None)
        if w:
            sw = Gtk.Switch(active=w["on"], valign=Gtk.Align.CENTER, tooltip_text="on the dashboard, or switched off")
            sw.connect("notify::active", lambda x, _p: self.act("on" if x.get_active() else "off", n, sel=n))
            self.on_off.append(sw)
            dd = Gtk.DropDown.new_from_strings(PLACES)
            dd.set_selected(PLACES.index(w["place"]) if w["place"] in PLACES else 0)
            dd.set_tooltip_text("where on the screen (a new row at the end of that place)")
            dd.connect("notify::selected", lambda d, _p: self.act("put", n, PLACES[d.get_selected()], "new", sel=n))
            self.where.append(dd)
            self.where.append(button("◀", lambda: self.act("move", n, "up", sel=n), "earlier in its place: more to the left, or a row up"))
            self.where.append(button("▶", lambda: self.act("move", n, "down", sel=n), "later in its place: more to the right, or a row down"))
            self.where.append(button("new row", lambda: self.act("row", n, sel=n),
                                     "a row starts here: a click joins it to the row before" if w["brk"] else "start a new row with it",
                                     "on" if w["brk"] else None))
        shown = [f for f in s["fields"] if f["on"]]
        other = [f for f in s["fields"] if not f["on"]]
        clear(self.shown)
        if not s["fields"]:
            self.shown.append(label("nothing to choose here", "dim"))
        for i, f in enumerate(shown):
            box = Gtk.Box(spacing=4, css_classes=["shown"])
            box.append(label(f["k"], "mono", "b"))
            box.append(ell(label(f["label"], "dim"), 30))
            box.append(button("↑", lambda k=f["k"]: self.act("fields", n, "up", k), "earlier: more to the left (a column) or higher (a line)"))
            box.append(button("↓", lambda k=f["k"]: self.act("fields", n, "down", k), "later: more to the right (a column) or lower (a line)"))
            if other:
                # swap: another field in exactly this place
                dd = Gtk.DropDown.new_from_strings(["swap…"] + [o["k"] for o in other])
                dd.set_tooltip_text("put another field in its place")
                dd.connect("notify::selected", lambda d, _p, k=f["k"], o=other:
                           d.get_selected() and self.act("fields", n, "swap", k, o[d.get_selected() - 1]["k"]))
                box.append(dd)
            box.append(button("✕", lambda k=f["k"]: self.act("fields", n, "off", k), "stop showing it (it moves to MORE below)"))
            self.shown.append(box)
        clear(self.more)
        for f in other:
            b = button(f"+ {f['k']}", lambda k=f["k"]: self.act("fields", n, "on", k), f"{f['label']}: show it too (at the end)", "chip")
            self.more.append(b)
        clear(self.opts)
        self.opts_head.set_visible(bool(s["opts"]))
        for o in s["opts"]:
            box = Gtk.Box(spacing=8)
            box.append(label(o["label"], hexpand=True))
            sp = Gtk.SpinButton.new_with_range(o["min"], o["max"], 1)
            sp.set_tooltip_text(f"{o['label']}: from {o['min']} to {o['max']}")
            sp.set_value(o["v"])
            sp.connect("value-changed", self.on_spin, n, o["k"])
            box.append(sp)
            self.opts.append(box)

    def on_spin(self, w, n, k):
        """The number once it rests: a held + sent one command per step, and those that came while one ran were lost."""
        if self.busy:
            return
        w.gen = getattr(w, "gen", 0) + 1
        gen = w.gen
        GLib.timeout_add(450, lambda: (gen == w.gen and self.act("opt", n, k, str(int(w.get_value())), sel=self.sel), False)[1])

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
            start_css(css)
            win = Window(self)
            close_on_escape(win)
        win.present()


if __name__ == "__main__":
    sys.exit(App().run(sys.argv[:1]))
