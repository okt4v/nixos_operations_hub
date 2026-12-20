#!/usr/bin/env python3
"""themes-app: hub Themes, Super+Shift+T. A theme is a palette with its wallpaper, fonts and
effects (terminal see-through, blur, corners, ...), chosen with one click.

It shows `theme json` and every click runs `theme use|save|drop ...` or `look term <percent>`, the same
as the command line; then it reads the state again. Themes: config/themes/<name>/theme (in the repo),
your own in ~/.config/pal/themes/. Each card shows the wallpaper with a small terminal in the theme's
colours, as see-through as the theme makes it. Escape closes the window.
"""

import json
import math
import sys

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

from hubgtk import (  # noqa: E402
    button, clear, close_on_escape, ell, fit, hbox, label, pill, run_async, scrolled, section, start_css, tool, vbox)

THEME = tool("theme")
LOOK = tool("look")

# a few lines of code, as (indent, [(ansi colour index or None for fg, length in characters)])
CODE = [
    (0, [(5, 3), (4, 8), (None, 6), (5, 4)]),
    (1, [(5, 6), (None, 5), (None, 2), (2, 12)]),
    (1, [(8, 18)]),
    (1, [(5, 3), (None, 4), (5, 2), (6, 7), (None, 2)]),
    (2, [(4, 6), (None, 1), (3, 3), (None, 1), (1, 5)]),
    (1, [(5, 6), (None, 9)]),
    (0, []),
    (0, [(2, 1), (None, 1), (4, 5), (None, 2), (3, 2)]),
]


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def own_css(p):
    return f"""
    .card {{ padding: 6px; }}
    .name {{ font-weight: 800; font-size: 15px; color: {p['fg']}; }}
    .shot {{ border-radius: 8px; }}
    scale trough {{ background: {p['sel']}; border: none; min-height: 6px; }}
    scale highlight {{ background: {p['acc']}; border: none; }}
    scale slider {{ background: {p['fg']}; border: none; min-width: 16px; min-height: 16px; }}
    scale value {{ color: {p['mute']}; }}
    """


def preview(t):
    """The wallpaper, and over it a small terminal in the theme's colours at its opacity."""
    ov = Gtk.Overlay()
    pic = Gtk.Picture.new_for_filename(t["thumb"]) if t.get("thumb") else Gtk.Picture()
    pic.set_content_fit(Gtk.ContentFit.COVER)
    pic.set_size_request(288, 162)
    pic.add_css_class("shot")
    ov.set_child(pic)
    c = t["colours"]
    ansi = t["ansi"] or [c["sel"], c["crit"], c["ok"], c["warn"], c["acc"], c["acc"], c["acc"], c["fg"], c["mute"]]
    alpha = int(t["look"].get("term", "90")) / 100

    def draw(_a, cr, w, h):
        x, y, ww, hh, r = w * .09, h * .2, w * .62, h * .66, 7
        cr.new_sub_path()
        cr.arc(x + ww - r, y + r, r, -math.pi / 2, 0)
        cr.arc(x + ww - r, y + hh - r, r, 0, math.pi / 2)
        cr.arc(x + r, y + hh - r, r, math.pi / 2, math.pi)
        cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
        cr.close_path()
        cr.set_source_rgba(*rgb(c["bg"]), alpha)
        cr.fill_preserve()
        cr.set_source_rgba(*rgb(c["acc"]), .9)
        cr.set_line_width(1.5)
        cr.stroke()
        step, ch = hh / (len(CODE) + 2), ww / 46
        for i, (ind, parts) in enumerate(CODE):
            px = x + 10 + ind * 2 * ch
            py = y + step * (i + 1.2)
            for col, n in parts:
                hexc = c["fg"] if col is None else (ansi[col] if col < len(ansi) else c["mute"])
                cr.set_source_rgb(*rgb(hexc))
                cr.rectangle(px, py, n * ch, step * .45)
                cr.fill()
                px += (n + 1) * ch
        # the cursor
        cr.set_source_rgb(*rgb(c["acc"]))
        cr.rectangle(x + 10, y + step * (len(CODE) + 1.2), ch, step * .6)
        cr.fill()

    da = Gtk.DrawingArea()
    da.set_draw_func(draw)
    ov.add_overlay(da)
    frame = Gtk.AspectFrame(ratio=16 / 9, obey_child=False)
    frame.set_child(ov)
    return frame


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Themes")
        fit(self, 760, 820)
        self.s = {}
        self.busy = 0
        self.term_later = 0

        outer = vbox(10)
        outer.add_css_class("main")
        for side in ("top", "bottom", "start", "end"):
            getattr(outer, f"set_margin_{side}")(14)
        self.set_child(outer)
        top = hbox(10)
        head = vbox(2)
        head.append(label("Themes", "title"))
        head.append(label("a palette with its wallpaper, fonts and effects; a click sets all of it", "subtitle"))
        top.append(head)
        outer.append(top)

        self.body = vbox(10)
        outer.append(scrolled(self.body))
        self.status = ell(label("", "status"), 80)
        outer.append(self.status)
        self.say("reading the themes…")
        self.load()

    # ---- state and actions ----
    def load(self):
        run_async([THEME, "json"], self.loaded)

    def loaded(self, ok, out, err):
        try:
            self.s = json.loads(out)
        except json.JSONDecodeError:
            self.say(f"theme json: {err.strip() or 'nothing readable'}")
            return
        if not self.busy:
            self.say("")
        self.build()

    def act(self, *args, what="working…"):
        self.busy += 1
        self.say(what)

        def done(ok, out, err):
            self.busy -= 1
            self.say("" if ok else (err.strip() or out.strip() or "that did not work")[:200])
            self.load()

        run_async(list(args), done)

    def say(self, msg):
        self.status.set_text(msg)
        self.status.set_tooltip_text(msg or None)

    # ---- the page ----
    def build(self):
        b = self.body
        clear(b)
        b.append(section("themes"))
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=2, min_children_per_line=2,
                           column_spacing=10, row_spacing=10, homogeneous=True)
        for t in self.s.get("themes", []):
            flow.append(self.card(t))
        b.append(flow)
        b.append(self.now())
        b.append(self.saver())

    def card(self, t):
        box = vbox(6)
        btn = Gtk.Button(tooltip_text=f"use {t['name']}: palette {t['palette']}, its wallpaper, fonts and effects (theme use {t['name']})")
        btn.add_css_class("tile")
        btn.add_css_class("card")
        if t["current"]:
            btn.add_css_class("on")
        btn.set_child(preview(t))
        btn.connect("clicked", lambda *_: self.act(THEME, "use", t["name"], what=f"switching to {t['name']}…"))
        box.append(btn)
        row = hbox(6)
        row.append(label(t["name"], "name"))
        if t["current"]:
            row.append(pill("in use", "acc"))
        if t["own"]:
            row.append(pill("yours"))
        row.append(Gtk.Box(hexpand=True))
        if t["own"]:
            row.append(button("delete", lambda: self.act(THEME, "drop", t["name"]), f"delete your theme {t['name']} (theme drop)", "small flat"))
        box.append(row)
        if t["desc"]:
            box.append(label(t["desc"], "dim", wrap=True))
        lk = t["look"]
        facts = [f"palette {t['palette']}"]
        if t["ui"] or t["mono"]:
            facts.append(" / ".join(dict.fromkeys(f for f in (t["ui"], t["mono"]) if f)))
        if "term" in lk:
            facts.append("terminal " + ("solid" if lk["term"] == "100" else f"{lk['term']}%"))
        if lk.get("blur") == "on":
            facts.append("blur")
        box.append(label(" · ".join(facts), "dim", "mono", wrap=True))
        return box

    def now(self):
        n = self.s.get("now", {})
        box = vbox(8)
        box.add_css_class("panel2")
        box.append(section("now"))
        row = hbox(12)
        if n.get("thumb"):
            pic = Gtk.Picture.new_for_filename(n["thumb"])
            pic.set_content_fit(Gtk.ContentFit.COVER)
            pic.set_size_request(160, 90)
            pic.add_css_class("shot")
            row.append(pic)
        info = vbox(3, hexpand=True)
        name = self.s.get("theme") or ""
        info.append(label(f"theme {name}" if name and any(t["current"] for t in self.s.get("themes", [])) else "no theme (changed by hand)", "b"))
        info.append(label(f"palette {n.get('palette')} · wallpaper {n.get('wall') or 'none'}", "dim", wrap=True))
        info.append(label(f"fonts {n.get('ui')} / {n.get('mono')}", "dim", wrap=True))
        row.append(info)
        box.append(row)

        trow = hbox(10)
        trow.append(label("terminal"))
        sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 50, 100, 1)
        sc.set_hexpand(True)
        sc.set_value(n.get("term", 90))
        sc.set_draw_value(True)
        sc.set_format_value_func(lambda _s, v: "solid" if v >= 100 else f"{int(v)}%")
        for mark in (80, 90, 100):
            sc.add_mark(mark, Gtk.PositionType.BOTTOM, None)
        sc.set_tooltip_text("how solid the terminal is: 100 = not see-through (look term)")
        sc.connect("value-changed", self.on_term)
        trow.append(sc)
        box.append(trow)
        if not n.get("blur"):
            box.append(label("blur is off: what shows through the terminal is sharp (settings, look)", "dim", wrap=True))
        more = hbox(6)
        more.append(button("palette, wallpaper, fonts one by one", lambda: run_async([tool("settings"), "page", "look"], lambda *_: run_async([tool("settings")])),
                           "the look tab of the settings window"))
        box.append(more)
        return box

    def on_term(self, sc):
        if self.term_later:
            GLib.source_remove(self.term_later)

        def go():
            self.term_later = 0
            self.act(LOOK, "term", str(int(sc.get_value())), what="terminal…")
            return False

        self.term_later = GLib.timeout_add(350, go)

    def saver(self):
        box = vbox(8)
        box.add_css_class("panel2")
        box.append(section("save what you see as a theme"))
        row = hbox(6)
        name = Gtk.Entry(placeholder_text="name: lower case, e.g. focus", width_chars=18)
        desc = Gtk.Entry(placeholder_text="what it is for (optional)", hexpand=True)
        row.append(name)
        row.append(desc)

        def save():
            n = name.get_text().strip().lower().replace(" ", "-")
            if not n:
                self.say("a theme needs a name")
                name.grab_focus()
                return
            self.act(THEME, "save", n, *([desc.get_text().strip()] if desc.get_text().strip() else []), what=f"saving {n}…")

        name.connect("activate", lambda *_: save())
        desc.connect("activate", lambda *_: save())
        row.append(button("save", save, "the current palette, wallpaper, fonts and effects, as a theme of your own (theme save)", "go"))
        box.append(row)
        box.append(label("same as: theme use, theme save, theme drop, look term", "dim"))
        return box


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="hub.themes")

    def do_activate(self):
        win = self.get_active_window()
        if win is None:
            start_css(own_css)
            win = Window(self)
            close_on_escape(win)
            win.present()
        elif win.is_active():
            win.close()
        else:
            win.present()


if __name__ == "__main__":
    sys.exit(App().run(sys.argv[:1]))
