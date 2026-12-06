"""What the pages of the bkmarker window share: its look, icons, rows, the category picker, work off the main loop."""

import os
import sys
import threading
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, GObject, Gtk, Pango  # noqa: E402

from hubgtk import button, clear, hbox, label, palette, vbox  # noqa: E402
from learncharts import mix  # noqa: E402
from learnkit import ell, pill, scrolled  # noqa: E402

sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
from bkmarker import fetch  # noqa: E402
from bkmarker.store import DATA  # noqa: E402
from bkmarker.urls import duration, youtube_id  # noqa: E402


def css():
    # ponytail: the rules shared with learnapp.py's app_css are copied; one file for both when either changes its look
    p = palette()
    tile, line, side = mix(p["bg"], p["fg"], 0.06), mix(p["bg"], p["fg"], 0.14), mix(p["bg"], p["fg"], 0.035)
    return f"""
    .side {{ background: {side}; border-right: 1px solid {line}; padding: 10px 6px; }}
    .side list, .cats list, listview, gridview {{ background: transparent; }}
    .side row {{ padding: 7px 12px; border-radius: 9px; margin: 1px 2px; }}
    .side row:selected {{ background: {tile}; }}
    .side row:selected label {{ color: {p['acc']}; }}
    .side row:selected label.pill.acc {{ color: {p['bg']}; }}
    .side .glyph {{ font-family: "{p['mono']}"; min-width: 22px; color: {p['mute']}; }}
    .navgroup {{ color: {p['mute']}; font-size: 10px; font-weight: 700; letter-spacing: 2px; padding: 12px 14px 4px 14px; }}
    .navkey {{ color: {p['mute']}; font-size: 10px; font-family: "{p['mono']}"; }}
    .brand {{ font-weight: 900; color: {p['acc']}; font-size: 17px; letter-spacing: 3px; padding: 4px 12px 2px 12px; }}
    .brandsub {{ color: {p['mute']}; font-size: 11px; padding: 0 12px 8px 12px; }}
    .title {{ font-size: 22px; font-weight: 800; }}
    .subtitle {{ color: {p['mute']}; }}
    .section {{ color: {p['mute']}; font-size: 11px; font-weight: 700; letter-spacing: 2px; margin-top: 4px; }}
    .tile {{ background: {tile}; border: 1px solid {line}; border-radius: 12px; padding: 8px 12px; }}
    .tile .k {{ color: {p['mute']}; font-size: 10px; font-weight: 700; letter-spacing: 1.5px; }}
    .tile .v {{ font-size: 22px; font-weight: 800; font-family: "{p['mono']}"; }}
    .tile .s {{ color: {p['mute']}; font-size: 11px; }}
    button.tile:hover, button.tile.on {{ border-color: {p['acc']}; }}
    .panel2 {{ background: {tile}; border: 1px solid {line}; border-radius: 12px; padding: 12px; }}
    .pill {{ border-radius: 999px; padding: 1px 9px; background: {line}; font-size: 11px; font-weight: 700; }}
    .pill.acc {{ background: {p['acc']}; color: {p['bg']}; }}
    .pill.down {{ background: {p['crit']}; color: {p['bg']}; }}
    .pill.warn {{ background: {p['warn']}; color: {p['bg']}; }}
    .planrow {{ background: {tile}; border: 1px solid {line}; border-radius: 10px; padding: 6px 10px; }}
    .planrow button {{ padding: 2px 8px; min-height: 0; }}
    button.chip, menubutton.chip > button {{ border-radius: 999px; padding: 2px 10px; min-height: 0; font-size: 12px; }}
    button.chip.hint {{ border: 1px dashed {p['acc']}; }}
    button.go {{ font-weight: 800; }}
    paned > separator {{ background: transparent; min-width: 12px; border: none; }}
    popover {{ font-family: "{p['font']}"; }}
    listview > row, gridview > child, .cats row, .side row {{ outline-color: {p['acc']}; }}
    popover > contents {{ background: {p['bg']}; color: {p['fg']}; border: 1px solid {line}; border-radius: 12px; }}
    popover > arrow {{ background: {p['bg']}; border: 1px solid {line}; }}
    popover button.flat {{ padding: 3px 8px; min-height: 0; }}
    button.flat {{ background: transparent; border-color: transparent; font-weight: normal; }}
    .editor, .editor text {{ background: {p['bg']}; color: {p['fg']}; caret-color: {p['acc']}; }}
    .editor {{ border-radius: 10px; border: 1px solid {line}; font-family: "{p['font']}"; font-size: 14px; }}
    entry text {{ color: {p['fg']}; caret-color: {p['acc']}; }}
    entry.find {{ font-size: 16px; min-height: 40px; border-radius: 12px; background: {tile}; }}
    selection {{ background: {p['acc']}; color: {p['bg']}; }}
    .bubble {{ border-radius: 14px; padding: 9px 13px; }}
    .bubble.me {{ background: {p['acc']}; }} .bubble.me label {{ color: {p['bg']}; }}
    .bubble.ai {{ background: {tile}; border: 1px solid {line}; }}
    link, label link {{ color: {p['acc']}; }}
    listview > row {{ padding: 6px 8px; border-radius: 10px; margin: 1px 4px 1px 0; }}
    listview > row:hover {{ background: {side}; }}
    listview > row:selected {{ background: {tile}; box-shadow: inset 3px 0 0 {p['acc']}; }}
    gridview > child {{ padding: 7px; border-radius: 12px; }}
    gridview > child:hover {{ background: {side}; }}
    gridview > child:selected {{ background: {tile}; box-shadow: inset 0 0 0 1px {p['acc']}; }}
    .meta {{ color: {p['mute']}; font-size: 12px; }}
    .hit {{ color: {mix(p['bg'], p['fg'], 0.7)}; font-size: 12px; }}
    .gone {{ color: {p['mute']}; text-decoration: line-through; }}
    .star {{ color: {p['warn']}; }}
    .avatar {{ background: {line}; color: {p['mute']}; border-radius: 6px; font-weight: 800; font-size: 12px; }}
    image.lit {{ background: {mix(p['bg'], p['fg'], 0.85)}; border-radius: 6px; }}
    entry.find:focus-within {{ outline: none; border-color: {p['acc']}; }}
    button:disabled {{ opacity: 0.4; }}
    check {{ background: {p['bg']}; border: 1px solid {line}; }}
    check:checked {{ background: {p['acc']}; border-color: {p['acc']}; color: {p['bg']}; }}
    menubutton arrow {{ color: {p['mute']}; }}
    .cats {{ background: {side}; border: 1px solid {line}; border-radius: 12px; padding: 6px; }}
    .cats row {{ padding: 4px 8px; border-radius: 8px; }}
    .cats row:selected {{ background: {tile}; }}
    .cats row:selected label {{ color: {p['acc']}; }}
    .cats row:drop(active) {{ background: {line}; box-shadow: inset 0 0 0 1px {p['acc']}; }}
    .cats .meta {{ font-size: 11px; font-family: "{p['mono']}"; }}
    .detail {{ background: {side}; border: 1px solid {line}; border-radius: 14px; }}
    .name {{ font-size: 18px; font-weight: 800; }}
    .shot {{ border-radius: 10px; background: {line}; }}
    .length {{ background: rgba(0,0,0,0.8); color: #ffffff; border-radius: 5px; padding: 0 5px; font-size: 11px; font-weight: 700; margin: 5px; }}
    button.mini {{ background: transparent; border-color: transparent; padding: 4px 6px; font-weight: normal; border-radius: 9px; }}
    button.mini:hover {{ background: {tile}; border-color: {line}; }}
    .big {{ font-size: 40px; color: {p['mute']}; }}
    /* GTK's own file dialog, where no portal shows one: its light grounds under our light text */
    headerbar, filechooser, filechooser .view, filechooser columnview, filechooser listview, filechooser stack, placessidebar, placessidebar list,
    filechooser actionbar > revealer > box, filechooser #pathbarbox {{ background: {p['bg']}; color: {p['fg']}; box-shadow: none; }}
    filechooser header > button {{ border-radius: 0; border: none; }}
    window.dropping {{ box-shadow: inset 0 0 0 3px {p['acc']}; }}
    """


def load_css():
    prov = Gtk.CssProvider()
    prov.load_from_string(css())
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)


def in_thread(work, done):
    """work() off the main loop, then done(result, what went wrong or None) on it."""
    def go():
        try:
            res, err = work(), None
        except Exception as e:  # whatever it is, the window has to say so
            res, err = None, str(e) or repr(e)
        GLib.idle_add(lambda: (done(res, err), False)[1])

    threading.Thread(target=go, daemon=True).start()


def ago(t):
    d = int((time.time() - t) / 86400)
    return "today" if d < 1 else "yesterday" if d == 1 else f"{d} days ago" if d < 31 else time.strftime("%b %Y", time.localtime(t))


# ------------------------------------------------------------------ icons --
_tex = {}


def texture(path):
    """A picture file as a texture, or None; asked again for a file that came later."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = (path, st.st_mtime_ns)
    if key not in _tex:
        try:
            _tex[key] = Gdk.Texture.new_from_filename(path) if st.st_size else None
        except GLib.Error:
            _tex[key] = None
    return _tex[key]


_dark = {}


def is_dark(path):
    """A black icon on a black window is not there (GitHub's): it gets a light ground. None: it has nothing to show at all."""
    if path not in _dark:
        try:
            pb = GdkPixbuf.Pixbuf.new_from_file_at_size(path, 16, 16)
            px, n, row = pb.get_pixels(), pb.get_n_channels(), pb.get_rowstride()
            lum = [max(px[y * row + x * n:y * row + x * n + 3]) for y in range(pb.get_height()) for x in range(pb.get_width()) if n < 4 or px[y * row + x * n + 3] > 100]
            _dark[path] = n == 4 and len(lum) < 250 and sum(lum) / len(lum) < 70 if lum else None
        except GLib.Error:
            _dark[path] = None
    return _dark[path]


class SiteIcon(Gtk.Stack):
    """The site's icon, or its first letter."""

    def __init__(self, px=22):
        super().__init__(valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        self.img = Gtk.Image(pixel_size=px)
        self.letter = label("", "avatar", xalign=0.5)
        self.letter.set_size_request(px, px)
        self.add_named(self.img, "img")
        self.add_named(self.letter, "letter")

    def show_for(self, r):
        path = fetch.icon_path(DATA, r["host"])
        t = texture(path)
        if t and is_dark(path) is None:
            t = None
        if t:
            self.img.set_from_paintable(t)
            (self.img.add_css_class if is_dark(path) else self.img.remove_css_class)("lit")
        self.letter.set_text((r["host"] or "?")[0].upper())
        self.set_visible_child_name("img" if t else "letter")


def name_of(r):
    return r["title"] or r["url"].partition("://")[2]


def meta(r, cat=True):
    """The small line under a link's name."""
    s = [r["category"] if cat else ""]
    if r["video_seconds"] >= 0:
        s += [r["video_channel"] or r["host"], duration(r["video_seconds"]) if r["video_seconds"] else "", r["video_published"]]
    else:
        s += [r["host"], f"★ {r['gh_stars']:,}" if r["gh_stars"] >= 0 else "", r["gh_language"]]
    s.append("  ".join("#" + t for t in r["tags"].split(",") if t and t != "video"))
    s.append({"pending": "reading…", "readme": "reading…", "archive": "reading its copy…", "fetching": "reading…", "failed": "could not be read", "limited": "waiting for GitHub"}.get(r["fetch_status"], ""))
    return "  ·  ".join(x for x in s if x)


def mini(r, cb, sub=None):
    """A link as a small button: icon, name, one dim line."""
    b = hbox(10)
    ic = SiteIcon(20)
    ic.show_for(r)
    b.append(ic)
    v = vbox(0, hexpand=True)
    v.append(ell(label(name_of(r), *(["gone"] if r["dead"] else [])), 30))
    v.append(ell(label(meta(r) if sub is None else sub, "meta"), 30))
    b.append(v)
    bt = Gtk.Button(child=b, tooltip_text=r["url"])
    bt.add_css_class("mini")
    bt.connect("clicked", lambda *_: cb(r["id"]))
    return bt


class Item(GObject.Object):
    """A link in a list model."""

    def __init__(self, r):
        super().__init__()
        self.r = r


def hit_markup(hit):
    """A found place, its words in bold."""
    return GLib.markup_escape_text(hit).replace("\1", "<b>").replace("\2", "</b>").replace("&#x1;", "<b>").replace("&#x2;", "</b>")


def link_factory(drag_ids):
    """The rows of the Links list. drag_ids(link): the links that go along when this one is dragged."""
    f = Gtk.SignalListItemFactory()

    def setup(_f, it):
        b = hbox(11)
        b.icon = SiteIcon()
        b.append(b.icon)
        v = vbox(1, hexpand=True)
        b.name, b.meta = ell(label(""), 30), ell(label("", "meta"), 30)
        v.append(b.name)
        v.append(b.meta)
        b.hit = ell(label("", "hit"), 30)
        v.append(b.hit)
        b.append(v)
        b.star, b.later, b.dead = label("★", "star"), pill("later"), pill("gone", "down")
        for w in (b.star, b.later, b.dead):
            w.set_valign(Gtk.Align.CENTER)
            b.append(w)
        drag = Gtk.DragSource(actions=Gdk.DragAction.COPY)
        drag.connect("prepare", lambda *_: Gdk.ContentProvider.new_for_value("bk:" + ",".join(map(str, drag_ids(it.get_item().r)))) if it.get_item() else None)
        b.add_controller(drag)
        it.set_child(b)

    def bind(_f, it):
        b, r = it.get_child(), it.get_item().r
        b.icon.show_for(r)
        b.name.set_text(name_of(r))
        (b.name.add_css_class if r["dead"] else b.name.remove_css_class)("gone")
        b.meta.set_text(meta(r))
        b.hit.set_visible(bool(r.get("hit")))
        if r.get("hit"):
            b.hit.set_markup(hit_markup(r["hit"]))
        b.star.set_visible(r["starred"])
        b.later.set_visible(r["later"])
        b.dead.set_visible(r["dead"])

    f.connect("setup", setup)
    f.connect("bind", bind)
    return f


def shot():
    """A picture in the shape of a video."""
    pic = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True)
    pic.add_css_class("shot")
    pic.set_overflow(Gtk.Overflow.HIDDEN)
    return Gtk.AspectFrame(ratio=16 / 9, obey_child=False, child=pic), pic


def video_factory():
    f = Gtk.SignalListItemFactory()

    def setup(_f, it):
        v = vbox(5)
        v.set_size_request(200, -1)
        over = Gtk.Overlay()
        frame, v.pic = shot()
        frame.set_size_request(200, 112)
        over.set_child(frame)
        v.len = label("", "length")
        v.len.set_halign(Gtk.Align.END)
        v.len.set_valign(Gtk.Align.END)
        over.add_overlay(v.len)
        v.append(over)
        v.name = label("", wrap=True, hexpand=True)
        v.name.set_lines(2)
        v.name.set_ellipsize(Pango.EllipsizeMode.END)
        v.name.set_max_width_chars(20)
        v.append(v.name)
        v.meta = ell(label("", "meta"), 20)
        v.append(v.meta)
        it.set_child(v)

    def bind(_f, it):
        v, r = it.get_child(), it.get_item().r
        v.pic.set_paintable(texture(fetch.thumb_path(DATA, youtube_id(r["url"]))))
        v.len.set_text(duration(max(0, r["video_seconds"])))
        v.len.set_visible(r["video_seconds"] > 0)
        v.name.set_text(("★ " if r["starred"] else "") + name_of(r))
        v.name.set_tooltip_text(name_of(r))
        (v.name.add_css_class if r["dead"] else v.name.remove_css_class)("gone")
        v.meta.set_text("  ·  ".join(x for x in ("gone" if r["dead"] else "", "later" if r["later"] else "", r["video_channel"], r["video_published"]) if x)
                        or ("could not be read" if r["fetch_status"] == "failed" else "reading…" if r["fetch_status"] != "ok" else r["host"]))

    f.connect("setup", setup)
    f.connect("bind", bind)
    return f


class CategoryButton(Gtk.MenuButton):
    """Shows a category; its popover finds one as you type, or makes a new one. cats() lists them, picked(name) gets the choice."""

    def __init__(self, cats, picked, current="", none="no category"):
        super().__init__(always_show_arrow=True)
        self.cats, self.picked, self.none = cats, picked, none
        self.show_cat(current)
        self.pop = Gtk.Popover()
        v = vbox(6)
        v.set_size_request(230, -1)
        self.find = Gtk.Entry(placeholder_text="find, or a new name")
        self.find.connect("changed", lambda *_: self.fill())
        self.find.connect("activate", lambda *_: self.first and self.choose(self.first[0]))
        v.append(self.find)
        self.list = vbox(0)
        sc = scrolled(self.list, propagate_natural_height=True, max_content_height=320)
        v.append(sc)
        self.pop.set_child(v)
        self.set_popover(self.pop)
        self.first = []
        self.pop.connect("map", lambda *_: (self.find.set_text(""), self.fill(), self.find.grab_focus()))

    def show_cat(self, cat):
        self.cat = cat
        ch = ell(label(cat or self.none, *([] if cat else ["dim"])), 28)
        self.set_child(ch)

    def choose(self, cat):
        self.pop.popdown()
        self.show_cat(cat)
        self.picked(cat)

    def fill(self):
        clear(self.list)
        t = " ".join(self.find.get_text().split())
        have = [c for c, _n in self.cats()]
        rows = [(c, c) for c in have if t.lower() in c.lower()]
        rows.sort(key=lambda x: not x[0].lower().startswith(t.lower()))
        if t and t.lower() not in [c.lower() for c in have]:
            rows.append((f"+ new: {t}", t))
        if not t and self.cat:
            rows.append((f"({self.none})", ""))
        self.first = [rows[0][1]] if rows and t else []
        for text, c in rows:
            b = button("", lambda c=c: self.choose(c), None, "flat" + (" on" if c == self.cat else ""))
            b.set_child(ell(label(text), 30))
            self.list.append(b)
