#!/usr/bin/env python3
"""themes-app: hub Themes, Super+Shift+T. A theme is a palette with its wallpaper, fonts, effects
(terminal see-through, blur, corners, ...) and desktop parts (the wallpaper widgets, the bar's look),
chosen with one click.

It shows `theme json edit` and every click runs `theme use|set|save|copy|drop ...` or `look term
<percent>`, the same as the command line; then it reads the state again. Themes: config/themes/<name>/theme
(in the repo), your own in ~/.config/pal/themes/ (editing one of the repo's makes it yours; deleting
yours brings the original back). Each card shows the wallpaper with a small terminal in the theme's
colours, as see-through as the theme makes it. The editor is a second page: Escape goes back, then closes.
"""

import json
import math
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk  # noqa: E402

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

KEEP = "keep"  # a theme that does not name a setting leaves it as it is
# the editor's switches: key, text, tooltip
EFFECTS = [
    ("blur", "blur behind the bar, popups and terminal", "what shows through is soft"),
    ("shadows", "shadows under windows and popups", None),
    ("dim", "dim the windows without focus", None),
    ("lock", "themed lock screen", "blurred wallpaper and a clock; off: plain black"),
]
DESKTOP = [
    ("compact", "tidy bar: one status button", "network, sound, battery in one button; cpu and the tray in drawers"),
    ("wsicons", "app icons on the bar's workspaces", None),
    ("logo", "the ophub logo at the bar's left end", None),
    ("media", "what plays, in the bar and the panel", None),
]
TERMS = [100, 95, 90, 88, 85, 80, 70]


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


def preview(t, width=None):
    """The wallpaper, and over it a small terminal in the theme's colours at its opacity."""
    ov = Gtk.Overlay()
    pic = Gtk.Picture.new_for_filename(t["thumb"]) if t.get("thumb") else Gtk.Picture()
    pic.set_content_fit(Gtk.ContentFit.COVER)
    pic.set_size_request(width or 288, int((width or 288) * 9 / 16))
    pic.add_css_class("shot")
    ov.set_child(pic)
    c = t["colours"]
    ansi = t["ansi"] or [c["sel"], c["crit"], c["ok"], c["warn"], c["acc"], c["acc"], c["acc"], c["fg"], c["mute"]]
    term = t["look"].get("term", "90")
    alpha = int(term) / 100 if term.isdigit() else .9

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
        cr.set_source_rgb(*rgb(c["acc"]))
        cr.rectangle(x + 10, y + step * (len(CODE) + 1.2), ch, step * .6)
        cr.fill()

    da = Gtk.DrawingArea()
    da.set_draw_func(draw)
    ov.add_overlay(da)
    frame = Gtk.AspectFrame(ratio=16 / 9, obey_child=False)
    frame.set_child(ov)
    return frame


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
        fit(self, 780, 860)
        self.s = {}
        self.busy = 0
        self.term_later = 0
        self.draft = None   # the theme being edited: {how: edit|new|copy, from, name, desc, palette, wall, ui, mono, widgets, look}

        outer = vbox(10)
        outer.add_css_class("main")
        for side in ("top", "bottom", "start", "end"):
            getattr(outer, f"set_margin_{side}")(14)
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
        self.sub.set_text("a palette with its wallpaper, fonts, effects and desktop; a click sets all of it")
        self.stack.set_visible_child_name("list")

    # ---- the list ----
    def build(self):
        b = self.body
        clear(b)
        top = hbox(8)
        top.append(section("themes"))
        top.append(Gtk.Box(hexpand=True))
        top.append(button("+ new theme from what you see", self.new_theme,
                          "a theme of your own, starting from the current palette, wallpaper, fonts and effects", "chip"))
        b.append(top)
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=2, min_children_per_line=2,
                           column_spacing=10, row_spacing=10, homogeneous=True)
        for t in self.s.get("themes", []):
            flow.append(self.card(t))
        b.append(flow)
        b.append(self.now())
        if self.draft:
            self.build_editor()

    def card(self, t):
        box = vbox(6)
        btn = Gtk.Button(tooltip_text=f"use {t['name']}: palette {t['palette']}, its wallpaper, fonts and effects (theme use {t['name']})")
        btn.add_css_class("tile")
        btn.add_css_class("card")
        if t["current"]:
            btn.add_css_class("on")
        btn.set_child(preview(t))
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
        box.append(label(" · ".join(self.facts(t)), "dim", "mono", wrap=True))
        return box

    def facts(self, t):
        lk = t["look"]
        facts = [f"palette {t['palette']}"]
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
        sc.set_tooltip_text("how solid the terminal is now: 100 = not see-through (look term); a theme's edit decides it for the theme")
        sc.connect("value-changed", self.on_term)
        trow.append(sc)
        box.append(trow)
        if not n.get("blur"):
            box.append(label("blur is off: what shows through the terminal is sharp", "dim", wrap=True))
        more = hbox(6)
        more.append(button("palette, wallpaper, fonts one by one", lambda: run_async([tool("settings"), "page", "look"], lambda *_: run_async([tool("settings")])),
                           "the look tab of the settings window; then + new theme saves it"))
        box.append(more)
        box.append(label("same as: theme use, theme set, theme save, theme copy, theme drop, look term", "dim"))
        return box

    def on_term(self, sc):
        if self.term_later:
            GLib.source_remove(self.term_later)

        def go():
            self.term_later = 0
            self.act([LOOK, "term", str(int(sc.get_value()))], what="terminal…")
            return False

        self.term_later = GLib.timeout_add(350, go)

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
            "widgets": (t.get("widgets") or KEEP) if t else KEEP, "look": dict(t["look"]) if t else {},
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
        top.append(preview(self.draft_preview(), 300))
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
        row.append(label("corners", hexpand=True))
        cur = d["look"].get("corners", KEEP)
        for v in ("0", "4", "8", "12", KEEP):
            row.append(button("square" if v == "0" else ("as is" if v == KEEP else f"{v}px"),
                              lambda v=v: self.set_draft("corners", v, look=True), None, ("on " if v == cur else "") + "chip"))
        p.append(row)
        row = hbox(4)
        row.append(label("terminal", hexpand=True))
        cur = d["look"].get("term", KEEP)
        for v in [*map(str, TERMS), KEEP]:
            row.append(button("solid" if v == "100" else ("as is" if v == KEEP else f"{v}%"),
                              lambda v=v: self.set_draft("term", v, look=True),
                              "how solid the terminal is; below 100 the wallpaper shows through", ("on " if v == cur else "") + "chip"))
        p.append(row)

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
                 "widgets", d["widgets"]]
        if d["wall"] is not None:
            pairs += ["wall", d["wall"]]
        for key in [k for k, _t, _x in EFFECTS + DESKTOP] + ["corners", "term"]:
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
