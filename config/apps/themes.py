#!/usr/bin/env python3
"""themes-app: hub Themes, Super+Shift+T. A theme is a style (the shape of bar, popups and
apps), a palette, wallpaper, fonts, effects (terminal see-through, blur, corners, ...) and desktop parts
(the wallpaper widgets, the bar's look), chosen with one click; "back" undoes the last choice.

It shows `theme json edit` and every click runs `theme use|back|set|save|copy|drop ...` or `look term
<percent>`, the same as the command line; then it reads the state again. Themes: config/themes/<name>/theme
(in the repo), your own in ~/.config/pal/themes/ (editing one of the repo's makes it yours; deleting
yours brings the original back). Each card draws a small desktop over the wallpaper: the
style's bar, a terminal as see-through as the theme makes it, an app, with the theme's corners and colours. The editor is a second page: Escape goes back, then closes.
"""

import json
import math
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk  # noqa: E402

from hubgtk import (  # noqa: E402
    button, clear, close_on_escape, ell, fit, hbox, label, on_width, pill, rounding, run_async, scrolled, section, slider, start_css, tool, vbox)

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

KEEP = "keep"  # a theme that does not name a setting leaves it as it is
# the editor's switches: key, text, tooltip
EFFECTS = [
    ("blur", "blur behind the bar, popups and terminal", "what shows through is soft"),
    ("shadows", "shadows under windows and popups", None),
    ("dim", "dim the windows without focus", None),
    ("anim", "animations: windows glide and fade", "moving, resizing, opening, closing, changing workspace"),
    ("lock", "themed lock screen", "blurred wallpaper and a clock; off: plain black"),
]
DESKTOP = [
    ("compact", "tidy bar: one status button", "network, sound, battery in one button; cpu and the tray in drawers"),
    ("wsicons", "app icons on the bar's workspaces", None),
    ("logo", "the ophub logo at the bar's left end", None),
    ("media", "what plays, in the bar and the panel", None),
    ("onebar", "the full bar on one screen, a small one on the others", None),
    ("toolkit", "GTK and Qt apps in the palette's colours", None),
]


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def own_css(p):
    return f"""
    .name {{ font-weight: 800; font-size: 15px; color: {p['fg']}; }}
    .shot {{ border-radius: {rounding(p, 8)}; }}
    .facts {{ font-size: 12px; }}
    button.card {{ padding: 6px; }}
    button.style {{ padding: 8px 12px; }}
    """


def ground(c, t):
    return tuple(a + (b - a) * t for a, b in zip(rgb(c["bg"]), rgb(c["fg"])))


def rounded(cr, x, y, w, h, r):
    r = max(0, min(r, w / 2, h / 2))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def draw_desktop(cr, w, h, t, style):
    """A small screen of the theme: its style's bar, a terminal at its opacity and an app window, with its corners."""
    c, look = t["colours"], t["look"]
    ansi = t["ansi"] or [c["sel"], c["crit"], c["ok"], c["warn"], c["acc"], c["acc"], c["acc"], c["fg"], c["mute"]]
    term, corners = look.get("term", "90"), look.get("corners", "8")
    alpha = int(term) / 100 if term.isdigit() else .9
    k = w / 288  # drawn for a card 288 wide
    r = (int(corners) if corners.isdigit() else 8) * .55 * k
    glass = .82 if look.get("blur", "on") == "on" else 1
    floats, titles = style.get("bar") == "float", style.get("titles", True)
    gap = (5 if floats else 2) * k
    acc, fg, mute = rgb(c["acc"]), rgb(c["fg"]), rgb(c["mute"])

    def box(x, y, ww, hh, rad, col, a=1.0):
        rounded(cr, x, y, ww, hh, rad)
        cr.set_source_rgba(*col, a)
        cr.fill()

    # the bar
    top, bh = (gap if floats else 0), (11 if floats else 8) * k
    if floats:
        for x, ww in ((gap, 74 * k), (w / 2 - 26 * k, 52 * k), (w - gap - 58 * k, 58 * k)):
            box(x, top, ww, bh, r * 1.3, rgb(c["bg"]), glass)
    else:
        box(0, 0, w, bh, 0, rgb(c["bg"]), glass)
        box(0, bh, w, max(1, .6 * k), 0, rgb(c["sel"]))
    mid, pad = top + bh / 2, gap + (4 * k if floats else 0)
    box(pad, mid - 3 * k, 11 * k, 6 * k, min(r, 3 * k), acc, 1 if floats else .35)
    for i in range(3):
        box(pad + (15 + 9 * i) * k, mid - 1 * k, 5 * k, 2 * k, k, mute)
    box(w / 2 - 17 * k, mid - 1.2 * k, 12 * k, 2.4 * k, k, fg)
    box(w / 2 - 1 * k, mid - 1.2 * k, 18 * k, 2.4 * k, k, mute)
    box(w - pad - 34 * k, mid - 3.5 * k, 32 * k, 7 * k, min(r, 3.5 * k), ground(c, .12))
    box(w - pad - 29 * k, mid - 1 * k, 22 * k, 2 * k, k, fg)

    # two windows: the terminal with the focus, an app beside it
    y0 = top + bh + (gap if floats else 2 * k)
    hh, tw = h - y0 - gap, (w - 3 * gap) * .6
    th = 0 if titles is False else 7 * k
    for x, ww, focus in ((gap, tw, True), (2 * gap + tw, w - 3 * gap - tw, False)):
        rounded(cr, x, y0, ww, hh, r)
        cr.save()
        cr.clip()
        cr.set_source_rgba(*rgb(c["bg"]), alpha if focus else 1)
        cr.paint()
        if th:
            cr.set_source_rgb(*(acc if focus else rgb(c["sel"])))
            cr.rectangle(x, y0, ww, th)
            cr.fill()
        cr.restore()
        rounded(cr, x, y0, ww, hh, r)
        cr.set_source_rgb(*(acc if focus else rgb(c["sel"])))
        cr.set_line_width(1.2 * k)
        cr.stroke()

    x, y = gap, y0 + th
    step, ch = (hh - th) / (len(CODE) + 2.4), tw / 46
    for i, (ind, parts) in enumerate(CODE):
        px, py = x + 8 * k + ind * 2 * ch, y + step * (i + .8)
        for col, n in parts:
            box(px, py, n * ch, step * .4, step * .12, rgb(c["fg"] if col is None else ansi[col] if col < len(ansi) else c["mute"]))
            px += (n + 1) * ch
    box(x + 8 * k, y + step * (len(CODE) + .7), ch, step * .6, 0, acc)

    # the app: a title, a card, a button in the accent
    ax, ay, aw = 2 * gap + tw + 8 * k, y0 + th + 9 * k, w - 3 * gap - tw - 16 * k
    box(ax, ay, aw * .5, 5 * k, k, fg)
    box(ax, ay + 9 * k, aw * .75, 2.5 * k, k, mute)
    card = hh - th - 9 * k - 22 * k - 20 * k
    box(ax, ay + 18 * k, aw, card, r, ground(c, .06))
    if not floats:
        rounded(cr, ax, ay + 18 * k, aw, card, r)
        cr.set_source_rgb(*ground(c, .14))
        cr.set_line_width(.8 * k)
        cr.stroke()
    for i, n in enumerate((.7, .5, .6)):
        if (12 + i * 9) * k < card:
            box(ax + 6 * k, ay + (25 + i * 9) * k, 3 * k, 3 * k, 1.5 * k, rgb(c[("ok", "warn", "crit")[i]]))
            box(ax + 13 * k, ay + (25 + i * 9) * k, (aw - 18 * k) * n, 3 * k, k, mute)
    box(ax, ay + card + 23 * k, 34 * k, 10 * k, r, acc)


def preview(t, style, width=240):
    """The wallpaper, and over it a small desktop in the theme's colours and style."""
    ov = Gtk.Overlay(overflow=Gtk.Overflow.HIDDEN)
    ov.add_css_class("shot")
    pic = Gtk.Picture.new_for_filename(t["thumb"]) if t.get("thumb") else Gtk.Picture()
    pic.set_content_fit(Gtk.ContentFit.COVER)
    pic.set_can_shrink(True)
    pic.set_size_request(120, int(width * 9 / 16))  # as wide as its place, so the window can shrink
    ov.set_child(pic)
    da = Gtk.DrawingArea()
    da.set_draw_func(lambda _a, cr, w, h: draw_desktop(cr, w, h, t, style))
    ov.add_overlay(da)
    return ov


def small(path, w, h):
    """A picture of exactly w x h (a Gtk.Picture of a file asks for the file's own size)."""
    try:
        pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, w, h, False)
        pic = Gtk.Picture.new_for_paintable(Gdk.Texture.new_for_pixbuf(pb))
    except (GLib.Error, TypeError):
        pic = Gtk.Picture()
    pic.set_size_request(w, h)
    pic.set_halign(Gtk.Align.START)
    pic.set_valign(Gtk.Align.CENTER)
    pic.add_css_class("shot")
    return pic


def swatch(colours):
    return "".join(f'<span foreground="#{colours[k]}">■</span>' for k in ("acc", "fg", "ok", "warn", "crit"))


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Themes")
        fit(self, 1060, 860)
        self.show, self.cols, self.wide = "all", 0, 320  # the filter; how many cards beside each other, how wide
        self.s = {}
        self.busy = 0
        self.draft = None   # the theme being edited: {how: edit|new|copy, from, name, desc, palette, wall, ui, mono, widgets, look}

        outer = vbox(10)
        outer.add_css_class("main")
        for side in ("top", "bottom", "start", "end"):
            getattr(outer, f"set_margin_{side}")(16)
        self.set_child(outer)
        head = vbox(2)
        self.title = label("Themes", "title")
        head.append(self.title)
        self.sub = label("", "subtitle")
        head.append(self.sub)
        outer.append(head)

        self.stack = Gtk.Stack(vexpand=True, transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.body = vbox(10)
        self.editor = vbox(10)
        self.stack.add_named(scrolled(self.body), "list")
        self.stack.add_named(scrolled(self.editor), "edit")
        outer.append(self.stack)
        self.status = ell(label("", "status"), 80)
        outer.append(self.status)
        self.say("reading the themes…")
        self.show_list()
        self.load()
        on_width(self, self.sized)

    def sized(self, w):
        cols = 3 if w >= 940 else 2 if w >= 560 else 1
        wide = (w - 32 - 16 * (cols - 1)) // cols - 14  # a card's picture: the margins, the gaps and its frame off
        if cols != self.cols or abs(wide - self.wide) > 4:
            self.cols, self.wide = cols, wide
            if self.s:
                self.build()

    def style(self, name):
        return next((x for x in self.s.get("styles", []) if x["name"] == name), {})

    # ---- state and actions ----
    def load(self):
        run_async([THEME, "json", "edit"], self.loaded)

    def loaded(self, ok, out, err):
        try:
            self.s = json.loads(out)
        except json.JSONDecodeError:
            self.say(f"theme json: {err.strip() or 'nothing readable'}")
            return
        if not self.busy:
            self.say("")
        self.build()

    def act(self, *cmds, what="working…", then=None):
        """Commands one after the other (each a list), stopping at the first that fails; then the state again."""
        self.busy += 1
        self.say(what)
        todo = list(cmds)

        def step(ok=True, out="", err=""):
            if not ok:
                self.busy -= 1
                self.say((err.strip() or out.strip() or "that did not work")[:200])
                self.load()
                return
            if todo:
                run_async(todo.pop(0), step)
                return
            self.busy -= 1
            self.say("")
            if then:
                then()
            self.load()

        step()

    def say(self, msg):
        self.status.set_text(msg)
        self.status.set_tooltip_text(msg or None)

    def back(self):
        """Escape: from the editor to the list (without saving)."""
        if self.stack.get_visible_child_name() == "edit":
            self.show_list()
            return True
        return False

    def show_list(self):
        self.draft = None
        self.title.set_text("Themes")
        self.sub.set_text("style, colours, wallpaper, fonts and effects in one: a click sets all of it, back undoes it")
        self.stack.set_visible_child_name("list")

    # ---- the list ----
    def build(self):
        b = self.body
        clear(b)
        themes = self.s.get("themes", [])
        b.append(self.animation())
        kinds = [("all", "all", lambda t: True), ("dark", "dark", lambda t: t["kind"] == "dark"),
                 ("light", "light", lambda t: t["kind"] == "light"), ("yours", "yours", lambda t: t["own"])]
        kinds += [(f"style {x['name']}", x["name"], lambda t, n=x["name"]: t["style"] == n) for x in self.s.get("styles", [])]
        kinds = [(k, text, sum(map(test, themes)), test) for k, text, test in kinds]
        if not any(k == self.show and n for k, _t, n, _f in kinds):
            self.show = "all"
        top = hbox(6)
        for k, text, n, _test in kinds:
            if n:
                tip = "every theme" if k == "all" else f"only the themes of the style {text}" if k.startswith("style ") else f"only {text}"
                top.append(button(f"{text}  {n}", lambda k=k: self.pick(k), tip, ("on " if k == self.show else "") + "chip"))
        top.append(Gtk.Box(hexpand=True))
        back = self.s.get("now", {}).get("back")
        if back:
            top.append(button(f"↶ back to {back}", lambda: self.act([THEME, "back"], what=f"back to {back}…"),
                              "everything as it was before the last theme: style, palette, wallpaper, fonts, effects, widgets; "
                              "once more comes here again (theme back)", "chip"))
        top.append(button("+ new theme", self.new_theme,
                          "a theme of your own, starting from what you see now: style, palette, wallpaper, fonts, effects", "chip"))
        b.append(top)
        test = next(f for k, _t, _n, f in kinds if k == self.show)
        shown = [t for t in themes if test(t)]
        cols = self.cols or 2
        grid = Gtk.Grid(column_spacing=16, row_spacing=20, column_homogeneous=True)
        for i in range(max(len(shown), cols)):  # an empty place keeps the cards of a short row their size
            grid.attach(self.card(shown[i]) if i < len(shown) else Gtk.Box(), i % cols, i // cols, 1, 1)
        b.append(grid)
        b.append(self.now())
        if self.draft:
            self.build_editor()

    def pick(self, k):
        self.show = k
        self.build()

    def card(self, t):
        box = vbox(6, valign=Gtk.Align.START)
        btn = Gtk.Button(tooltip_text=f"use {t['name']}: the style {t['style']}, palette {t['palette']}, its wallpaper, fonts and effects (theme use {t['name']})")
        btn.add_css_class("tile")
        btn.add_css_class("card")
        if t["current"]:
            btn.add_css_class("on")
        btn.set_child(preview(t, self.style(t["style"]), self.wide))
        btn.connect("clicked", lambda *_: self.act([THEME, "use", t["name"]], what=f"switching to {t['name']}…"))
        box.append(btn)
        row = hbox(6)
        row.append(label(t["name"], "name"))
        if t["current"]:
            row.append(pill("in use", "acc"))
        if t["edited"]:
            row.append(pill("edited"))
        elif t["own"]:
            row.append(pill("yours"))
        row.append(Gtk.Box(hexpand=True))
        row.append(button("edit", lambda: self.edit_theme(t), f"change {t['name']}: palette, wallpaper, fonts, effects, widgets", "small"))
        row.append(button("copy", lambda: self.copy_theme(t), f"a new theme of your own from {t['name']}", "small"))
        if t["own"]:
            if t["edited"]:
                row.append(button("original", lambda: self.act([THEME, "drop", t["name"]], what="back to the original…"),
                                  f"forget your changes to {t['name']} (theme drop)", "small flat"))
            else:
                row.append(button("delete", lambda: self.act([THEME, "drop", t["name"]]),
                                  f"delete your theme {t['name']} (theme drop)", "small flat"))
        box.append(row)
        if t["desc"]:
            box.append(label(t["desc"], "dim", wrap=True))
        box.append(label(" · ".join(self.facts(t)), "dim", "facts", wrap=True))
        return box

    def facts(self, t):
        lk = t["look"]
        facts = [t["style"], t["palette"]]
        if t["ui"] or t["mono"]:
            facts.append(" / ".join(dict.fromkeys(f for f in (t["ui"], t["mono"]) if f)))
        if "term" in lk:
            facts.append("terminal " + ("solid" if lk["term"] == "100" else f"{lk['term']}%"))
        if lk.get("blur") == "on":
            facts.append("blur")
        if t.get("widgets") == "off":
            facts.append("no widgets")
        if lk.get("compact") == "on":
            facts.append("tidy bar")
        return facts

    def now(self):
        n = self.s.get("now", {})
        box = vbox(8)
        box.add_css_class("panel2")
        box.append(section("now"))
        row = hbox(12)
        if n.get("thumb"):
            row.append(small(n["thumb"], 160, 90))
        info = vbox(3, hexpand=True)
        name = self.s.get("theme") or ""
        cur = any(t["current"] for t in self.s.get("themes", []))
        info.append(label(f"theme {name}" if name and cur else "no theme (changed by hand)", "b"))
        info.append(label(f"style {n.get('style')} · palette {n.get('palette')} · wallpaper {n.get('wall') or 'none'}", "dim", wrap=True))
        info.append(label(f"fonts {n.get('ui')} / {n.get('mono')}", "dim", wrap=True))
        row.append(info)
        box.append(row)

        trow = hbox(10)
        trow.append(label("terminal"))
        sc = slider(30, 100, n.get("term", 90), lambda v: self.act([LOOK, "term", str(v)], what="terminal…"),
                    lambda v: "solid" if v >= 100 else f"{v}%", (80, 90, 100),
                    "how solid the terminal is now: 100 = not see-through (look term); a theme's edit decides it for the theme")
        trow.append(sc)
        box.append(trow)
        if not n.get("blur"):
            box.append(label("blur is off: what shows through the terminal is sharp", "dim", wrap=True))
        more = hbox(6)
        more.append(button("palette, wallpaper, fonts one by one", lambda: run_async([tool("settings"), "page", "look"], lambda *_: run_async([tool("settings")])),
                           "the look tab of the settings window; then + new theme saves it"))
        box.append(more)
        box.append(label("same as: theme use, back, set, save, copy, drop; look style, look term", "dim"))
        return box

    def animation(self):
        """Animations now: on or off, and how fast (look anim, look speed)."""
        n = self.s.get("now", {})
        on, box = n.get("anim", True), vbox(8)
        box.add_css_class("panel2")
        row = hbox(10)
        text = vbox(1, hexpand=True)
        text.append(section("animation"))
        text.append(label("windows glide and fade, workspaces slide", "dim", wrap=True))
        row.append(text)
        sw = Gtk.Switch(active=on, valign=Gtk.Align.CENTER, tooltip_text="animations on or off (look anim)")
        sw.connect("notify::active", lambda w, _p: self.act([LOOK, "anim", "on" if w.get_active() else "off"], what="animations…"))
        row.append(sw)
        box.append(row)
        speeds = self.s.get("speeds", [])
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=3, max_children_per_line=5, column_spacing=6, row_spacing=6)
        for x in speeds:
            b = button(x["name"], lambda v=x["name"]: self.act([LOOK, "speed", v], what=f"animations: {v}…"),
                       f"{x['what']}: {x['ms']} ms (look speed {x['name']})", "on" if on and x["name"] == n.get("speed") else None)
            b.set_sensitive(on)
            flow.append(b)
        box.append(flow)
        if it := next((x for x in speeds if on and x["name"] == n.get("speed")), None):
            box.append(label(f"{it['what']} · {it['ms']} ms", "dim"))
        return box

    # ---- the editor ----
    def start_editor(self, how, t, name=""):
        n = self.s.get("now", {})
        walls = {w["name"] for w in self.s.get("walls", [])}
        self.draft = {
            "how": how, "from": t["name"] if t else None, "name": name, "desc": (t or {}).get("desc", ""),
            "palette": t["palette"] if t else n.get("palette"), "wall": t["wall"] if t else None,
            # a picture in the theme's own folder (midnight's wall.svg)
            "ownwall": (t["wall"], t["thumb"]) if t and t["wall"] and t["wall"] not in walls else None,
            "ui": t["ui"] if t else n.get("ui"), "mono": t["mono"] if t else n.get("mono"),
            "widgets": (t.get("widgets") or KEEP) if t else KEEP, "look": {**(dict(t["look"]) if t else {}), "style": t["style"] if t else n.get("style", "classic")},
        }
        self.title.set_text({"edit": f"edit {name}", "new": "new theme", "copy": f"new theme from {t['name'] if t else ''}"}[how])
        self.sub.set_text("pick what the theme sets; “as is” leaves that part alone. Escape goes back without saving")
        self.stack.get_child_by_name("edit").get_vadjustment().set_value(0)
        self.build_editor()
        self.stack.set_visible_child_name("edit")

    def edit_theme(self, t):
        self.start_editor("edit", t, t["name"])

    def copy_theme(self, t):
        self.start_editor("copy", t)

    def new_theme(self):
        self.start_editor("new", None)

    def set_draft(self, key, value, look=False):
        if look:
            if value == KEEP:
                self.draft["look"].pop(key, None)
            else:
                self.draft["look"][key] = value
        else:
            self.draft[key] = value
        self.build_editor()

    def draft_preview(self):
        d = self.draft
        pals = {p["name"]: p for p in self.s.get("palettes", [])}
        p = pals.get(d["palette"]) or next(iter(pals.values()))
        thumb = p.get("thumb")
        if d["wall"]:
            if d["ownwall"] and d["wall"] == d["ownwall"][0]:
                thumb = d["ownwall"][1]
            else:
                thumb = next((w["thumb"] for w in self.s.get("walls", []) if w["name"] == d["wall"]), thumb)
        elif d["wall"] is None:
            thumb = self.s.get("now", {}).get("thumb") or thumb
        return {"thumb": thumb, "colours": p["colours"], "ansi": p["ansi"], "look": d["look"]}

    def tri(self, key, text, tip=None):
        """A switch of the theme: on, off, or as is."""
        row = hbox(4)
        lb = label(text, hexpand=True, wrap=True)
        row.append(lb)
        cur = self.draft["look"].get(key, KEEP)
        for v, t in (("on", "on"), ("off", "off"), (KEEP, "as is")):
            row.append(button(t, lambda v=v: self.set_draft(key, v, look=True), tip, ("on " if v == cur else "") + "chip"))
        if tip:
            lb.set_tooltip_text(tip)
        return row

    def free(self, key, text, lo, hi, default, fmt, marks, tip):
        """A value of the theme anywhere from lo to hi, or as is (the slider rests then)."""
        row = hbox(8)
        lb = label(text)
        lb.set_width_chars(9)
        lb.set_xalign(0)
        row.append(lb)
        cur = self.draft["look"].get(key, KEEP)
        sc = slider(lo, hi, int(cur) if cur.isdigit() else default, lambda _v: None, fmt, marks, tip,
                    moved=lambda v: self.slide(key, v))
        sc.set_sensitive(cur != KEEP)
        row.append(sc)
        row.append(button("as is", lambda: self.set_draft(key, KEEP if cur != KEEP else str(int(sc.get_value())), look=True),
                          "on: the theme leaves this alone; off again: it sets the slider's value", ("on " if cur == KEEP else "") + "chip"))
        return row

    def slide(self, key, v):
        """A slider moved: the draft and the preview follow, the rest of the page stays (a rebuild would end the drag)."""
        self.draft["look"][key] = str(v)
        clear(self.pv)
        self.pv.append(preview(self.draft_preview(), self.style(self.draft["look"]["style"]), 340))

    def group(self, page, title, sub=None):
        head = hbox(10)
        head.append(section(title))
        if sub:
            head.append(ell(label(sub, "dim"), 60))
        page.append(head)
        box = vbox(6)
        box.add_css_class("panel2")
        page.append(box)
        return box

    def save_row(self):
        acts = hbox(6)
        acts.append(button("save", lambda: self.save(False), "keep the changes (theme set); the theme in use shows them at once", "go"))
        acts.append(button("save and use", lambda: self.save(True), "keep the changes and switch to the theme"))
        acts.append(button("cancel", self.show_list, "back to the themes, nothing changes (Escape)"))
        return acts

    def build_editor(self):
        d, e = self.draft, self.editor
        # a click rebuilds the page: it stays where it was scrolled to
        adj = self.stack.get_child_by_name("edit").get_vadjustment()
        where = adj.get_value()
        GLib.idle_add(lambda: (adj.set_value(where), False)[1])
        clear(e)
        top = hbox(12)
        self.pv = vbox(0, valign=Gtk.Align.START)
        self.pv.append(preview(self.draft_preview(), self.style(self.draft["look"]["style"]), 340))
        top.append(self.pv)
        self.pv.set_size_request(340, -1)
        names = vbox(6, hexpand=True)
        if d["how"] != "edit":
            names.append(label("name", "dim"))
            ne = Gtk.Entry(text=d["name"], placeholder_text="lower case, e.g. focus")
            ne.connect("changed", lambda w: d.__setitem__("name", w.get_text()))
            names.append(ne)
        names.append(label("what it is for", "dim"))
        de = Gtk.Entry(text=d["desc"], placeholder_text="e.g. calm colours for the evening")
        de.connect("changed", lambda w: d.__setitem__("desc", w.get_text()))
        names.append(de)
        names.append(self.save_row())
        if d["how"] == "edit":
            fb = button("the theme's file in the editor", lambda: self.act([THEME, "edit", d["name"]]),
                        "every line as text (theme edit)", "flat")
            fb.set_halign(Gtk.Align.START)
            names.append(fb)
        top.append(names)
        e.append(top)

        p = self.group(e, "style", "the shape of everything: bar, popups, apps, gaps, borders")
        row = hbox(8, homogeneous=True)
        for x in self.s.get("styles", []):
            b = Gtk.Button(tooltip_text=f"look style {x['name']}")
            b.add_css_class("style")
            what = vbox(2)
            what.append(label(x["name"], "b"))
            what.append(label(x["desc"], "dim", wrap=True))
            b.set_child(what)
            if x["name"] == d["look"]["style"]:
                b.add_css_class("on")
            b.connect("clicked", lambda *_, n=x["name"]: self.set_draft("style", n, look=True))
            row.append(b)
        p.append(row)

        p = self.group(e, "palette", "the colours of every app")
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=3, column_spacing=4, row_spacing=4)
        for pal in self.s.get("palettes", []):
            b = Gtk.Button(tooltip_text=f"the {pal['name']} colours ({pal['kind']})")
            lb = Gtk.Label(xalign=0)
            lb.set_markup(f'<span background="#{pal["colours"]["bg"]}"> {swatch(pal["colours"])} </span>  '
                          f'{GLib.markup_escape_text(pal["name"])}')
            b.set_child(lb)
            if pal["name"] == d["palette"]:
                b.add_css_class("on")
            b.connect("clicked", lambda *_, n=pal["name"]: self.set_draft("palette", n))
            flow.append(b)
        p.append(flow)

        p = self.group(e, "wallpaper", "~/med/img/wall, or the palette's own logo picture")
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=5, min_children_per_line=3,
                           column_spacing=6, row_spacing=6, halign=Gtk.Align.START)
        pal = next((x for x in self.s.get("palettes", []) if x["name"] == d["palette"]), {})
        opts = [("", pal.get("thumb"), "the palette's own: the logo on its colours")]
        if d["ownwall"]:
            opts.append((d["ownwall"][0], d["ownwall"][1], "the theme's own picture"))
        # theme-<name>.png are the rendered own pictures of themes: shown as the theme's own, not twice
        opts += [(w["name"], w["thumb"], w["name"]) for w in self.s.get("walls", []) if not (d["ownwall"] and w["name"] == f"theme-{d['from']}.png")]
        for value, thumb, tip in opts:
            b = Gtk.Button(tooltip_text=tip)
            b.add_css_class("thumb")
            if d["wall"] == value:
                b.add_css_class("on")
            b.set_child(small(thumb, 128, 72) if thumb else Gtk.Picture())
            b.set_halign(Gtk.Align.START)
            b.connect("clicked", lambda *_, v=value: self.set_draft("wall", v))
            flow.append(b)
        p.append(flow)
        if d["wall"] is None:
            p.append(label("now: the wallpaper you see", "dim"))

        p = self.group(e, "fonts")
        for key, text, items in (("ui", "interface", self.s.get("fonts", [])), ("mono", "terminal and code", self.s.get("monos", []))):
            row = hbox(8)
            row.append(label(text, hexpand=True))
            items = list(items)
            if d[key] and d[key] not in items:
                items.append(d[key])
            dd = Gtk.DropDown.new_from_strings(items)
            if d[key] in items:
                dd.set_selected(items.index(d[key]))
            dd.connect("notify::selected", lambda w, _p, k=key, it=items: w.get_selected() < len(it) and d.__setitem__(k, it[w.get_selected()]))
            row.append(dd)
            p.append(row)

        p = self.group(e, "effects")
        for key, text, tip in EFFECTS:
            p.append(self.tri(key, text, tip))
        row = hbox(4)
        row.append(label("animation speed", hexpand=True))
        for v, t, tip in [(x["name"], x["name"], f"{x['what']} ({x['ms']} ms)") for x in self.s.get("speeds", [])] + [(KEEP, "as is", "the theme leaves it alone")]:
            row.append(button(t, lambda v=v: self.set_draft("speed", v, look=True), tip, ("on " if v == d["look"].get("speed", KEEP) else "") + "chip"))
        p.append(row)
        p.append(self.free("corners", "corners", 0, 24, 8, lambda v: "square" if v == 0 else f"{v}px", (0, 8, 12),
                           "how round the corners of windows, popups and widgets are"))
        p.append(self.free("term", "terminal", 30, 100, 90, lambda v: "solid" if v >= 100 else f"{v}%", (80, 90, 100),
                           "how solid the terminal is; below 100 the wallpaper shows through"))

        p = self.group(e, "desktop")
        row = hbox(4)
        row.append(label("widgets on the wallpaper", hexpand=True))
        for v, t in (("on", "on"), ("off", "off"), (KEEP, "as is")):
            row.append(button(t, lambda v=v: self.set_draft("widgets", v), "the dashboard on empty workspaces (widgets show|hide)",
                              ("on " if v == d["widgets"] else "") + "chip"))
        p.append(row)
        for key, text, tip in DESKTOP:
            p.append(self.tri(key, text, tip))
        e.append(self.save_row())
        # nothing focused: a field would take the first key, and its text would show selected
        GLib.idle_add(lambda: (self.set_focus(None), False)[1])

    def save(self, use):
        d = self.draft
        name = d["name"].strip().lower().replace(" ", "-")
        if not name:
            self.say("a theme needs a name")
            return
        pairs = ["desc", d["desc"].strip() or name, "palette", d["palette"], "ui", d["ui"] or "", "mono", d["mono"] or "",
                 "widgets", d["widgets"], "style", d["look"]["style"]]
        if d["wall"] is not None:
            pairs += ["wall", d["wall"]]
        for key in [k for k, _t, _x in EFFECTS + DESKTOP] + ["speed", "corners", "term"]:
            pairs += [key, d["look"].get(key, KEEP)]
        first = {"edit": [], "new": [[THEME, "save", name]], "copy": [[THEME, "copy", d["from"], name]]}[d["how"]]
        cmds = [*first, [THEME, "set", name, *pairs]]
        if use and not (d["how"] == "edit" and self.s.get("theme") == name):  # set applies the theme in use itself
            cmds.append([THEME, "use", name])
        self.act(*cmds, what=f"saving {name}…", then=self.show_list)


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="hub.themes")

    def do_activate(self):
        win = self.get_active_window()
        if win is None:
            start_css(own_css)
            win = Window(self)
            close_on_escape(win, back=win.back, say=win.say)
            win.present()
        elif win.is_active():
            win.close()
        else:
            win.present()


if __name__ == "__main__":
    sys.exit(App().run(sys.argv[:1]))
