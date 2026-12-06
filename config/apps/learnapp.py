#!/usr/bin/env python3
"""learn-app: the study window (GTK 4), over the `learn` command (config/learn).

A sidebar of ten pages (Ctrl+1…0) in three groups.
Study
- Today: tiles (cards, today, streak, Matura, memory, level), the plan, tests, focus, weak spots, the week ahead.
- Review: the card, how sure you are (j k l), the grade buttons with the pause each would give, u takes one back.
- Write: blurt, Feynman, essay (marked by Claude).
- Tutor: a chat (Socratic, explain, or quiz).
- Books: the school books (learnbooks.py).
Material
- Topics: mastery per subject and topic, the tools a click away.
- Cards: add, search, filter, suspend; image cards (boxes over a diagram) are a page behind it.
- Library: sheets, exams, essays, notes.
Progress
- Grades: school marks, averages, what the next one needs.
- Stats: charts, calibration, drills, the error log, achievements.

It only runs `learn ...` and shows what comes back (`learn json ...`); what needs a terminal (an editor, a
drill) opens in kitty. Colours and fonts come from the palette (hubgtk). Escape closes (not while you write).
"""

import datetime
import json
import math
import os
import subprocess
import sys
import tempfile
import time
import unicodedata
import warnings

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango  # noqa: E402

from hubgtk import button, clear, hbox, label, palette, reload_css, tool, vbox  # noqa: E402
from learnbooks import BooksPage  # noqa: E402

LEARN = tool("learn")
warnings.filterwarnings("ignore", category=DeprecationWarning)  # Gdk.cairo_set_source_pixbuf: still the way to paint a pixbuf
OCC_NEXT = os.path.expanduser("~/.cache/learn/occlude-next.json")  # learn occlude <image> hands it over
ROOT = os.path.expanduser(os.environ.get("LEARN_DIR", "~/doc/learn"))
ESSAYS = ["deutsch", "englisch", "franzoesisch"]  # subjects whose essays Claude marks
# id, glyph, name, the group it starts, what it is for. Ctrl+1…0 follow this order: keep it at ten
PAGES = [("today", "⌂", "Today", "study", ""), ("review", "◆", "Review", "", "Space shows the answer · j k l first: how sure · u takes a grade back"),
         ("write", "✎", "Write", "", "write from memory, Claude checks"), ("tutor", "◐", "Tutor", "", "ask, be asked"),
         ("books", "▣", "Books", "", "your school books: draw, ask Claude, synced with digi4school"),
         ("topics", "☰", "Topics", "material", "how well you know each topic, and what to do about it"),
         ("cards", "⌕", "Cards", "", "every card, searchable"), ("library", "▤", "Library", "", "everything you made"),
         ("grades", "✓", "Grades", "progress", "your marks and what the next one needs"), ("stats", "▲", "Stats", "", "how it is going")]
SUB = {"images": ("Image cards", "cards", "boxes over labels become cards")}  # pages behind another one: title, its parent, what for
ALIAS = {"blurt": "write", "chat": "tutor", "home": "today"}
KINDS = {"review": "acc", "test": "down", "recheck": "warn", "weak": "warn", "unclear": "warn", "matura": "acc",
         "new": "", "mixed": "acc", "code": "", "quant": "", "class": "up", "cram": "down"}
LANGS = ("latein", "franzoesisch", "englisch")  # translate and vocab
CLS_NEXT = {"": ("now", "not yet", "not taught yet: click when class starts it"), "now": ("done", "in class", "in class now: click when class moves on"),
            "done": ("off", "taught ✓", "taught in class: click to unmark")}


MODELS = [("Claude's default", ""), ("Fable", "fable"), ("Opus", "opus"), ("Sonnet", "sonnet"), ("Haiku", "haiku")]
MODEL_FILE = os.path.expanduser("~/.cache/learn/model")
try:  # the model picked last time; every `learn` the window runs gets it as LEARN_MODEL
    with open(MODEL_FILE) as _f:
        os.environ["LEARN_MODEL"] = _f.read().strip()
except OSError:
    pass


# ------------------------------------------------------------------ helpers --
def learn_json(*args):
    p = subprocess.run([LEARN, "json", *args], capture_output=True, text=True)
    try:
        return json.loads(p.stdout)
    except ValueError:
        return None


def learn_async(args, done, stdin=None):
    """`learn ...` off the main loop; done(ok, stdout, stderr)."""
    flags = Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE
    if stdin is not None:
        flags |= Gio.SubprocessFlags.STDIN_PIPE
    proc = Gio.Subprocess.new([LEARN, *args], flags)

    def fin(p, res):
        _ok, out, err = p.communicate_utf8_finish(res)
        done(p.get_successful(), out or "", err or "")

    proc.communicate_utf8_async(stdin, None, fin)


def json_async(args, done):
    def fin(_ok, out, _err):
        try:
            done(json.loads(out))
        except ValueError:
            done(None)

    learn_async(["json", *args], fin)


def term(*args):
    subprocess.Popen(["kitty", "--class", "hub.learn.term", LEARN, *args], start_new_session=True)


edited = False  # a file was opened in the editor: the page reads its data again when the window is back


def edit_file(path, line=1):
    global edited
    edited = True
    subprocess.Popen(["kitty", "--class", "hub.learn.term", os.environ.get("EDITOR", "nvim"), f"+{line}", path],
                     start_new_session=True)


def edit_term(*args):
    """`learn edit …`: what it changes shows when the window is back."""
    global edited
    edited = True
    term(*args)


def scrolled(child, **kw):
    sc = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER, **kw)
    sc.set_child(child)
    return sc


def text_view(**kw):
    tv = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, vexpand=True, **kw)
    for side in ("top", "bottom", "left", "right"):
        getattr(tv, f"set_{side}_margin")(10)
    tv.add_css_class("editor")
    return tv


def tv_text(tv):
    b = tv.get_buffer()
    return b.get_text(b.get_start_iter(), b.get_end_iter(), False)


def set_strings(dd, items, shown=None):
    """A dropdown's choices, replaced only when they changed; what was picked stays picked if it is still there.
    shown: the text per item, where it is not the item itself (a topic's name for its slug)."""
    items, shown = list(items), list(shown or items)
    if getattr(dd, "_items", None) == items and getattr(dd, "_shown", None) == shown:
        return False
    old = picked(dd)
    dd._items, dd._shown = items, shown
    dd.set_model(Gtk.StringList.new(shown))
    if old in items:
        dd.set_selected(items.index(old))
    return True


def pick(dd, item):
    if item in getattr(dd, "_items", []):
        dd.set_selected(dd._items.index(item))


def topic_dropdown():
    """A dropdown whose button shortens long names (the list shows them whole), so it never widens the window."""
    dd = Gtk.DropDown.new_from_strings(["…"])
    fac = Gtk.SignalListItemFactory()
    fac.connect("setup", lambda _f, it: it.set_child(Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, width_chars=8)))
    fac.connect("bind", lambda _f, it: it.get_child().set_text(it.get_item().get_string()))
    whole = Gtk.SignalListItemFactory()
    whole.connect("setup", lambda _f, it: it.set_child(Gtk.Label(xalign=0)))
    whole.connect("bind", lambda _f, it: it.get_child().set_text(it.get_item().get_string()))
    dd.set_factory(fac)
    dd.set_list_factory(whole)
    dd.set_hexpand(True)
    return dd


def menu_button(text, tip, items):
    """A button with a list of actions under it: [(text, callback, tooltip)]."""
    mb = Gtk.MenuButton(label=text, tooltip_text=tip)
    pop = Gtk.Popover()
    pv = vbox(3)
    for t, cb, tp in items:
        pv.append(button(t, lambda cb=cb: (pop.popdown(), cb()), tp))
    pop.set_child(pv)
    mb.set_popover(pop)
    return mb


def padded(b, px=8):
    for s_ in ("top", "bottom", "start", "end"):
        getattr(b, f"set_margin_{s_}")(px)
    return b


def picked(dd):
    items = getattr(dd, "_items", [])
    i = dd.get_selected()
    return items[i] if 0 <= i < len(items) else None


def pill(text, cls=""):
    lb = label(text, "pill")
    if cls:
        lb.add_css_class(cls)
    lb.set_valign(Gtk.Align.CENTER)
    return lb


def tile(key, value, sub="", cls=""):
    b = vbox(2)
    b.add_css_class("tile")
    b.append(label(key.upper(), "k"))
    v = label(value, "v")
    if cls:
        v.add_css_class(cls)
    b.append(v)
    if sub:
        b.append(label(sub, "s", wrap=True))
    return b


def ell(lb, chars=40):
    """A label that shortens with … instead of widening its column."""
    lb.set_ellipsize(Pango.EllipsizeMode.END)
    lb.set_max_width_chars(chars)
    lb.set_hexpand(True)
    return lb


def section(text):
    return label(text.upper(), "section")


def fold(x):
    return "".join(ch for ch in unicodedata.normalize("NFD", x) if unicodedata.category(ch) != "Mn").casefold().replace(" ", "")


def hexrgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except ValueError:
        return (0.5, 0.5, 0.5)


def mix(a, b, t):
    ra, rb = hexrgb(a), hexrgb(b)
    return "#" + "".join(f"{round((x + (y - x) * t) * 255):02x}" for x, y in zip(ra, rb))


def ago(t):
    d = (datetime.date.today() - datetime.date.fromtimestamp(t)).days
    return "today" if d < 1 else "yesterday" if d == 1 else f"{d} days ago" if d < 30 else time.strftime("%d.%m.%y", time.localtime(t))


# ------------------------------------------------------------------- style --
P = palette()


def app_css(p):
    tile_bg = mix(p["bg"], p["fg"], 0.06)
    line = mix(p["bg"], p["fg"], 0.14)
    side = mix(p["bg"], p["fg"], 0.035)
    return f"""
    .side {{ background: {side}; border-right: 1px solid {line}; padding: 10px 6px; }}
    .side list {{ background: transparent; }}
    .side row {{ padding: 7px 12px; border-radius: 9px; margin: 1px 2px; }}
    .side row:selected {{ background: {tile_bg}; }}
    .navgroup {{ color: {p['mute']}; font-size: 10px; font-weight: 700; letter-spacing: 2px; padding: 12px 14px 4px 14px; }}
    .side row:selected label {{ color: {p['acc']}; }}
    .side row:selected label.pill {{ color: {p['bg']}; }}
    .side .glyph {{ font-family: "{p['mono']}"; min-width: 22px; color: {p['mute']}; }}
    .brand {{ font-weight: 900; color: {p['acc']}; font-size: 17px; letter-spacing: 3px; padding: 4px 12px 2px 12px; }}
    .brandsub {{ color: {p['mute']}; font-size: 11px; padding: 0 12px 12px 12px; }}
    .title {{ font-size: 22px; font-weight: 800; }}
    .subtitle {{ color: {p['mute']}; }}
    .section {{ color: {p['mute']}; font-size: 11px; font-weight: 700; letter-spacing: 2px; margin-top: 4px; }}
    .tile {{ background: {tile_bg}; border: 1px solid {line}; border-radius: 12px; padding: 8px 12px; }}
    .tile .k {{ color: {p['mute']}; font-size: 10px; font-weight: 700; letter-spacing: 1.5px; }}
    .tile .v {{ font-size: 22px; font-weight: 800; font-family: "{p['mono']}"; }}
    .tile .s {{ color: {p['mute']}; font-size: 11px; }}
    .panel2 {{ background: {tile_bg}; border: 1px solid {line}; border-radius: 12px; padding: 12px; }}
    .pill {{ border-radius: 999px; padding: 1px 9px; background: {line}; font-size: 11px; font-weight: 700; }}
    .pill.acc {{ background: {p['acc']}; color: {p['bg']}; }}
    .pill.down {{ background: {p['crit']}; color: {p['bg']}; }}
    .pill.warn {{ background: {p['warn']}; color: {p['bg']}; }}
    .pill.up {{ background: {p['ok']}; color: {p['bg']}; }}
    .planrow {{ background: {tile_bg}; border: 1px solid {line}; border-radius: 10px; padding: 6px 10px; }}
    .planrow.done {{ opacity: 0.5; }}
    .planrow.next {{ border-color: {p['acc']}; }}
    button.tile:hover {{ border-color: {p['acc']}; }}
    paned > separator {{ background: transparent; min-width: 12px; border: none; }}
    .face {{ background: {tile_bg}; border: 1px solid {line}; border-radius: 18px; padding: 28px 32px; }}
    .front {{ font-size: 24px; font-weight: 700; }}
    .answer {{ font-size: 18px; color: {p['ok']}; }}
    .crumb {{ color: {p['mute']}; font-size: 12px; letter-spacing: 1px; }}
    button.grade {{ padding: 10px 4px; border-radius: 10px; }}
    button.g1 {{ border-color: {p['crit']}; }} button.g1 label {{ color: {p['crit']}; }}
    button.g2 {{ border-color: {p['warn']}; }} button.g2 label {{ color: {p['warn']}; }}
    button.g3 {{ border-color: {p['ok']}; }} button.g3 label {{ color: {p['ok']}; }}
    button.g4 {{ border-color: {p['acc']}; }} button.g4 label {{ color: {p['acc']}; }}
    button.grade label.ivl {{ color: {p['mute']}; font-size: 11px; }}
    button.big {{ padding: 12px 18px; font-weight: 800; }}
    .planrow button {{ padding: 2px 8px; min-height: 0; }}
    .bubble {{ border-radius: 14px; padding: 9px 13px; }}
    .bubble.me {{ background: {p['acc']}; }} .bubble.me label {{ color: {p['bg']}; }}
    .bubble.ai {{ background: {tile_bg}; border: 1px solid {line}; }}
    .ach {{ background: {tile_bg}; border: 1px solid {line}; border-radius: 10px; padding: 8px 10px; }}
    .ach.got {{ border-color: {p['acc']}; }}
    .ach.locked {{ opacity: 0.4; }}
    .editor {{ background: {tile_bg}; border-radius: 10px; font-family: "{p['font']}"; font-size: 15px; }}
    progressbar trough, progressbar progress {{ border: none; box-shadow: none; margin: 0; }}
    .tile progressbar trough {{ min-width: 40px; }}
    progressbar trough {{ background: {line}; min-height: 6px; border-radius: 3px; }}
    progressbar progress {{ background: {p['acc']}; min-height: 6px; border-radius: 3px; }}
    popover > contents {{ background: {p['bg']}; color: {p['fg']}; border: 1px solid {line}; border-radius: 12px; }}
    popover > arrow {{ background: {p['bg']}; border: 1px solid {line}; }}
    .navkey {{ color: {p['mute']}; font-size: 10px; font-family: "{p['mono']}"; }}
    .bkbar {{ padding: 0 0 10px 0; }}
    .bkbar button.toggle {{ background: transparent; border-color: {line}; box-shadow: none; }}
    .bkbar button.toggle:checked {{ background: {tile_bg}; border-color: {p['acc']}; }}
    .bkbar button.toggle:checked label {{ color: {p['acc']}; }}
    .bktitle {{ font-weight: 800; font-size: 15px; }}
    .bkwhere {{ color: {p['mute']}; font-size: 12px; }}
    .bkpanel {{ background: {side}; border: 1px solid {line}; border-radius: 14px; padding: 10px; margin: 0 10px 0 0; }}
    revealer:last-child .bkpanel {{ margin: 0 0 0 10px; }}
    .bkdesk {{ background: {mix(p['bg'], '#000000', 0.35)}; border-radius: 14px; }}
    .bkpalette {{ background: {tile_bg}; border: 1px solid {line}; border-radius: 14px; padding: 5px;
                  box-shadow: 0 4px 16px rgba(0,0,0,0.35); }}
    .bkpalette button {{ min-width: 34px; min-height: 34px; padding: 0; border-radius: 9px;
                  background: transparent; border: none; box-shadow: none; }}
    .bkpalette button.toggle:checked {{ background: {p['acc']}; color: {p['bg']}; }}
    .bkpalette button.toggle:checked label, .bkpalette button.toggle:checked {{ color: {p['bg']}; }}
    .noteedit {{ min-width: 320px; }}
    button.swatch {{ min-width: 26px; min-height: 26px; padding: 2px; border-radius: 999px; background: transparent;
                     border: 2px solid transparent; box-shadow: none; }}
    button.swatch:checked {{ border-color: {p['fg']}; }}
    button.destructive {{ color: {p['crit']}; }}
    button.go {{ font-weight: 800; }}
    .bkpalette separator {{ margin: 4px 6px; }}
    .bktoast {{ background: {tile_bg}; border: 1px solid {line}; border-radius: 999px; padding: 6px 16px;
                box-shadow: 0 4px 16px rgba(0,0,0,0.35); }}
    .bkbig {{ font-size: 48px; color: {p['mute']}; }}
    button.bkbook {{ background: transparent; border: none; box-shadow: none; padding: 6px; border-radius: 10px; }}
    button.bkbook:hover {{ background: {tile_bg}; }}
    button.bkbook.cur {{ background: {tile_bg}; box-shadow: inset 3px 0 0 {p['acc']}; }}
    .cover {{ border-radius: 4px; }}
    .coverph {{ background: {line}; border-radius: 4px; color: {p['mute']}; }}
    expander.bkyear title label {{ color: {p['mute']}; font-size: 11px; font-weight: 700; letter-spacing: 1px; }}
    .bktoc {{ background: transparent; }}
    .bktoc row {{ padding: 5px 4px; border-radius: 8px; }}
    .bktoc row:selected {{ background: {tile_bg}; box-shadow: inset 3px 0 0 {p['acc']}; }}
    .bktoc row:selected label {{ color: {p['acc']}; }}
    button.chip {{ border-radius: 999px; padding: 2px 10px; min-height: 0; font-size: 12px; }}
    button.chip.claude {{ border-color: {p['warn']}; }}
    button.bkthumb {{ background: transparent; border: 2px solid transparent; box-shadow: none; padding: 4px; border-radius: 8px; }}
    button.bkthumb.cur {{ border-color: {p['acc']}; }}
    button.bksync label {{ color: {p['mute']}; font-size: 12px; }}
    """


_app_provider = None


def load_app_css():
    global _app_provider, P
    P = palette()
    disp = Gdk.Display.get_default()
    if _app_provider is not None:
        Gtk.StyleContext.remove_provider_for_display(disp, _app_provider)
    _app_provider = Gtk.CssProvider()
    text = app_css(P)
    if hasattr(_app_provider, "load_from_string"):
        _app_provider.load_from_string(text)
    else:
        _app_provider.load_from_data(text, -1)
    Gtk.StyleContext.add_provider_for_display(disp, _app_provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)


# ------------------------------------------------------------------ charts --
def rgb(cr, name, a=1.0):
    r, g, b = hexrgb(P.get(name, name) if not str(name).startswith("#") else name)
    cr.set_source_rgba(r, g, b, a)


def text_at(cr, x, y, s, size=11, color="mute", bold=False, align="left"):
    cr.select_font_face(P.get("mono", "monospace"), 0, 1 if bold else 0)
    cr.set_font_size(size)
    ext = cr.text_extents(s)
    if align == "center":
        x -= ext.width / 2 + ext.x_bearing
    elif align == "right":
        x -= ext.width + ext.x_bearing
    rgb(cr, color)
    cr.move_to(x, y)
    cr.show_text(s)


def rounded(cr, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def chart(width, height, draw):
    da = Gtk.DrawingArea(content_width=width, content_height=height, hexpand=True)
    da.set_draw_func(lambda _a, cr, w, h: draw(cr, w, h))
    return da


def draw_ring(cr, w, h, frac, big, small, color="acc"):
    cx, cy, r = w / 2, h / 2, min(w, h) / 2 - 10
    cr.set_line_width(10)
    rgb(cr, mix(P["bg"], P["fg"], 0.12))
    cr.arc(cx, cy, r, 0, 2 * math.pi)
    cr.stroke()
    if frac > 0:
        rgb(cr, color)
        cr.set_line_cap(1)
        cr.arc(cx, cy, r, -math.pi / 2, -math.pi / 2 + 2 * math.pi * min(frac, 1))
        cr.stroke()
    text_at(cr, cx, cy + 6, big, 26, "fg", True, "center")
    text_at(cr, cx, cy + 26, small, 11, "mute", False, "center")


def draw_heat(cr, w, h, days):
    """GitHub-like: columns are weeks, rows weekdays; the last value is today."""
    n = len(days)
    weeks = math.ceil(n / 7) + 1
    cell = min((w - 30) / weeks, (h - 4) / 7)
    gap = max(1.5, cell * 0.15)
    today_wd = time.localtime().tm_wday
    hi = max(max(days), 30)
    for i, v in enumerate(days):
        back = n - 1 - i
        col = weeks - 1 - (back + (6 - today_wd)) // 7
        row = (today_wd - back) % 7
        x, y = 26 + col * cell, row * cell
        if v:
            rgb(cr, "acc", 0.25 + 0.75 * min(v / hi, 1))
        else:
            rgb(cr, mix(P["bg"], P["fg"], 0.08))
        rounded(cr, x, y, cell - gap, cell - gap, 2)
        cr.fill()
    for row, name in ((0, "Mo"), (2, "We"), (4, "Fr"), (6, "Su")):
        text_at(cr, 0, row * cell + cell * 0.7, name, 9)


def draw_bars(cr, w, h, values, labels, color="acc", fmt=str, line=None):
    """Bars with labels under them; line: an optional second series 0-100 drawn over them (retention)."""
    n = len(values)
    if not n:
        return
    top = max(max(values), 1)
    base = h - 16
    bw = (w - 10) / n
    for i, v in enumerate(values):
        bh = (base - 14) * v / top
        rgb(cr, color, 0.9 if i == n - 1 else 0.6)
        rounded(cr, 5 + i * bw + bw * 0.12, base - bh, bw * 0.76, max(bh, 1), 3)
        cr.fill()
        if n <= 14 and v:
            text_at(cr, 5 + i * bw + bw / 2, base - bh - 3, fmt(v), 10, "fg", False, "center")
        if labels and (n <= 14 or i % max(1, n // 8) == 0):
            text_at(cr, max(5 + i * bw + bw / 2, 16), h - 3, labels[i], 9, "mute", False, "center")
    if line:
        rgb(cr, "ok")
        cr.set_line_width(2)
        started = False
        for i, v in enumerate(line):
            if v is None:
                continue
            x, y = 5 + i * bw + bw / 2, base - (base - 14) * v / 100
            if started:
                cr.line_to(x, y)
            else:
                cr.move_to(x, y)
                started = True
        cr.stroke()


def draw_hbars(cr, w, h, items, maxv=100, suffix="%", by_level=True):
    """Horizontal bars: [(label, value)], coloured by level (red < 50 < amber < 80 < green)."""
    if not items:
        text_at(cr, 4, 16, "nothing yet", 11)
        return
    row = min(26, h / len(items))
    lw = min(130, w * 0.35)
    for i, (name, v) in enumerate(items):
        y = i * row
        text_at(cr, 0, y + row * 0.65, name[:18], 11, "fg")
        rgb(cr, mix(P["bg"], P["fg"], 0.08))
        rounded(cr, lw, y + row * 0.25, w - lw - 50, row * 0.5, 4)
        cr.fill()
        col = ("crit" if v < 50 else "warn" if v < 80 else "ok") if by_level else "acc"
        rgb(cr, col)
        rounded(cr, lw, y + row * 0.25, max((w - lw - 50) * min(v / maxv, 1), 3), row * 0.5, 4)
        cr.fill()
        text_at(cr, w - 4, y + row * 0.65, f"{v:g}{suffix}", 11, "fg", False, "right")


# ------------------------------------------------------------------ window --
class Window(BooksPage, Gtk.ApplicationWindow):
    def __init__(self, app, page="today"):
        super().__init__(application=app, title="Learn", default_width=1240, default_height=820)
        self.topics = {}
        self.card = None
        self.conf = None
        self.suggested = None
        self.t0 = time.time()
        self.where = ""
        self.cram = False
        self.block = None  # the plan block being reviewed: done when its cards are
        self.last_rated = None
        self.session = {"done": 0, "good": 0, "t0": time.time()}
        self.chat_sid = None
        self.chat_about = None  # (where, mode) of the conversation
        self.chat_busy = False
        self.chat_log = []
        self.dash = {}
        self.marks = {}

        root = Gtk.Box()
        root.add_css_class("main")
        self.set_child(root)

        side = vbox(2)
        self.side_box = side  # the Books page's focus mode hides it
        side.add_css_class("side")
        side.set_size_request(170, -1)
        side.append(label("LEARN", "brand"))
        self.nav = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        for i, (pid, glyph, name, group, _what) in enumerate(PAGES):
            row = Gtk.ListBoxRow()
            row.pid, row.group = pid, group
            b = hbox(10)
            b.append(label(glyph, "glyph"))
            b.append(label(name, hexpand=True))
            if pid == "review":
                self.nav_due = pill("", "acc")
                self.nav_due.set_visible(False)
                b.append(self.nav_due)
            b.append(label(f"^{(i + 1) % 10}", "navkey"))
            row.set_child(b)
            self.nav.append(row)
        self.nav.set_header_func(lambda row, _before: row.set_header(label(row.group.upper(), "navgroup") if row.group else None))
        self.nav.connect("row-selected", self.on_nav)
        side.append(self.nav)
        side.append(Gtk.Box(vexpand=True))
        self.side_info = label("", "brandsub", wrap=True)
        side.append(self.side_info)
        side.append(label("CLAUDE MODEL", "section"))
        side.append(self.model_picker())
        root.append(side)

        main = vbox(10, hexpand=True)
        for s_ in ("top", "bottom", "start", "end"):
            getattr(main, f"set_margin_{s_}")(16)
        head = hbox(10)
        self.head_box = head
        self.title = label("", "title")
        head.append(self.title)
        self.subtitle = label("", "subtitle", hexpand=True)
        self.subtitle.set_valign(Gtk.Align.END)
        head.append(self.subtitle)
        main.append(head)
        self.stack = Gtk.Stack(vexpand=True, transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=120)
        main.append(self.stack)
        self.status = label("", "status")
        main.append(self.status)
        root.append(main)

        builders = {"today": self.page_today, "review": self.page_review, "write": self.page_write, "tutor": self.page_tutor,
                    "images": self.page_images, "topics": self.page_topics, "cards": self.page_cards,
                    "grades": self.page_grades, "library": self.page_library, "stats": self.page_stats,
                    "books": self.page_books}
        for pid, build in builders.items():
            self.stack.add_named(build(), pid)

        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_key)
        self.add_controller(keys)
        self.connect("notify::is-active", self.on_active)
        self.go(page)
        if self.stack.get_visible_child_name() != "today":
            self.load_today()  # the sidebar's numbers
        GLib.timeout_add_seconds(15, self.tick)
        GLib.timeout_add_seconds(1, self.tick_focus)

    # --------------------------------------------------------------- model --
    def model_picker(self):
        """A dropdown of Claude models. Every picker in the window shows the same choice: it is one setting
        (LEARN_MODEL for every `learn` run from here, kept in ~/.cache/learn/model)."""
        if not hasattr(self, "model_pickers"):
            self.model_pickers = []
        dd = Gtk.DropDown.new_from_strings([n for n, _m in MODELS])
        dd.set_tooltip_text("Which Claude answers here (every AI tool in the window). "
                            "Fable and Opus think deepest; Sonnet is quicker; Haiku the quickest")
        cur = os.environ.get("LEARN_MODEL", "")
        ids = [m for _n, m in MODELS]
        dd.set_selected(ids.index(cur) if cur in ids else 0)
        dd.connect("notify::selected", self.on_model)
        self.model_pickers.append(dd)
        return dd

    def on_model(self, dd, _p):
        m = MODELS[dd.get_selected()][1]
        if os.environ.get("LEARN_MODEL", "") == m:
            return
        os.environ["LEARN_MODEL"] = m
        os.makedirs(os.path.dirname(MODEL_FILE), exist_ok=True)
        with open(MODEL_FILE, "w") as f:
            f.write(m)
        for other in self.model_pickers:
            if other is not dd and other.get_selected() != dd.get_selected():
                other.set_selected(dd.get_selected())
        self.say(f"Claude: {MODELS[dd.get_selected()][0]} from now on")

    # ---------------------------------------------------------- navigation --
    def go(self, pid):
        """Show a page; one that is showing already reads its data again."""
        pid = ALIAS.get(pid, pid)
        ids = [p[0] for p in PAGES]
        if pid not in ids and pid not in SUB:
            pid = "today"
        row = self.nav.get_row_at_index(ids.index(SUB[pid][1] if pid in SUB else pid))
        self.going = pid
        self.nav.select_row(row)  # on_nav shows it, unless the row was selected already
        if self.going:
            self.show_page(self.going)
        self.going = None

    going = None

    def on_nav(self, _lb, row):
        if row:
            pid, self.going = self.going or row.pid, None
            self.show_page(pid)

    def show_page(self, pid):
        self.stack.set_visible_child_name(pid)
        self.head_box.set_visible(pid != "books")  # the Books page has its own bar: the page gets the room
        name, what = next(((n, w) for p, _g, n, _gr, w in PAGES if p == pid), None) or (SUB[pid][0], SUB[pid][2])
        self.title.set_text(name)
        self.subtitle.set_text(time.strftime("%A, %d %B") if pid == "today" else what)
        {"today": self.load_today, "review": self.open_review, "write": self.load_pickers, "tutor": self.load_pickers,
         "images": self.load_images, "topics": self.load_topics, "cards": self.load_cards, "grades": self.load_grades,
         "library": self.load_library, "stats": self.load_stats, "books": self.load_books}[pid]()

    def on_active(self, *_):
        """Back from the editor: read the page's data again."""
        global edited
        if self.is_active() and edited:
            edited = False
            page = self.stack.get_visible_child_name()
            if page in ("today", "topics", "cards", "library", "stats") or (page == "review" and not self.rv_back.get_text()):
                self.show_page(page)

    def tick(self):
        if self.stack.get_visible_child_name() == "today":
            json_async(["dashboard"], self.fill_today)
        return True

    def tick_focus(self):
        if self.focus_end and self.stack.get_visible_child_name() == "today":
            self.t_ring.queue_draw()
            if self.focus_end < time.time():
                self.load_today()
                self.focus_end = 0
        return True

    focus_end = 0

    def say(self, msg):
        self.status.set_text(msg)

    def typing(self):
        return isinstance(self.get_focus(), (Gtk.Text, Gtk.TextView, Gtk.Entry))

    def on_key(self, _c, kv, _code, state):
        ctrl = state & Gdk.ModifierType.CONTROL_MASK
        if ctrl and Gdk.KEY_0 <= kv <= Gdk.KEY_9:
            self.go(PAGES[(kv - Gdk.KEY_0 - 1) % 10][0])
            return True
        if kv == Gdk.KEY_Escape and self.stack.get_visible_child_name() == "books" and not self.typing() and self.book_escape():
            return True
        if self.stack.get_visible_child_name() == "books" and kv != Gdk.KEY_Escape and not (ctrl and Gdk.KEY_0 <= kv <= Gdk.KEY_9):
            if self.book_key(kv, state):
                return True
        if kv == Gdk.KEY_Escape:
            f = self.get_focus()
            if isinstance(f, Gtk.TextView) and tv_text(f).strip():
                self.set_focus(None)
                self.say("Escape again closes the window (what you wrote stays until then)")
                return True
            if self.typing():
                self.set_focus(None)
                return True
            if self.stack.get_visible_child_name() in SUB:
                self.go(SUB[self.stack.get_visible_child_name()][1])
                return True
            self.close()
            return True
        page = self.stack.get_visible_child_name()
        if page == "review":
            return self.review_key(kv, state)
        if kv == Gdk.KEY_Return and ctrl and page in ("tutor", "write"):
            (self.send_chat if page == "tutor" else self.check_write)()
            return True
        return False

    def run_then(self, args, then=None):
        p = subprocess.run([LEARN, *args], capture_output=True, text=True)
        if p.returncode != 0:
            self.say((p.stderr or p.stdout).strip()[:200])
        elif args[0] == "plan":
            self.say("")  # it prints the plan for a terminal; the page shows it
        elif p.stdout.strip():
            self.say(p.stdout.strip().splitlines()[-1][:200])
        if then:
            then()

    def bg(self, args, msg, then=None):
        self.say(msg)

        def done(ok, out, err):
            text = (out if ok else err).strip()
            self.say(text.splitlines()[-1][:220] if text else "done")
            if then:
                then()

        learn_async(args, done)

    def load_pickers(self):
        self.topics = learn_json("topics") or {}
        self.fill_write()
        set_strings(self.c_subject, list(self.topics))
        self.fill_topics(self.c_subject, self.c_topic, True)

    def fill_topics(self, sub, top, allow_none=False):
        rows = self.topics.get(picked(sub) or "")
        if rows is not None:
            none = ["(whole subject)"] if allow_none else [] if rows else ["(no topics)"]
            set_strings(top, none + [r["slug"] for r in rows], none + [r["name"] for r in rows])

    def set_where(self, where, sub, top, allow_none=False):
        s_, _, t_ = where.partition("/")
        pick(sub, s_)
        self.fill_topics(sub, top, allow_none)
        pick(top, t_ or "(whole subject)")

    def where_of(self, sub, top):
        s_, t_ = picked(sub), picked(top)
        if not s_:
            return None
        return s_ if not t_ or t_.startswith("(") else f"{s_}/{t_}"

    def name_of(self, where):
        """'mathe › Terme, Gleichungen und Ungleichungen' for mathe/terme-gleichungen-…"""
        s_, _, t_ = where.partition("/")
        return f"{s_} › {(self.dash.get('names') or {}).get(where, t_)}" if t_ else s_

    # --------------------------------------------------------------- today --
    def page_today(self):
        outer = vbox(12)
        self.t_tiles = Gtk.Box(spacing=10, homogeneous=True)
        outer.append(self.t_tiles)
        cols = Gtk.Box(spacing=14, vexpand=True)
        left = vbox(8, hexpand=True)
        bar = hbox(6)
        self.t_start = button("▶  start", lambda: self.start(None),
                              "the plan's next block, with a focus timer: cards here, the rest in a terminal", "go big")
        bar.append(self.t_start)
        bar.append(self.lesson_button())
        bar.append(menu_button("practice", "drills: mental maths, market making, interview questions, forms, today's market move",
                               [(t, lambda a=a: term(*a), tip) for t, a, tip in (
                                   ("French forms", ("drill", "conj", "fr"), "conjugations to type"), ("Latin forms", ("drill", "conj", "la"), None),
                                   ("translate Latin", ("translate", "latein"), "a Matura-style passage into German, marked per sense unit"),
                                   ("translate into French", ("translate", "franzoesisch"), "six sentences, each a grammar trap"),
                                   ("translate into English", ("translate", "englisch"), None),
                                   ("mental maths · 120 s", ("drill", "math"), "like zetamac"),
                                   ("decimals", ("drill", "math", "decimals"), None), ("fractions", ("drill", "math", "fractions"), "answer as 7/12"),
                                   ("percent", ("drill", "math", "percent"), None),
                                   ("80 in 8", ("drill", "math", "80in8"), "80 mixed questions in 8 minutes, like trading firms' tests"),
                                   ("probability", ("drill", "prob"), "quant interview style, marked by Claude"),
                                   ("expected value", ("drill", "ev"), None), ("brainteaser", ("drill", "brain"), None),
                                   ("Fermi estimate", ("drill", "fermi"), None),
                                   ("market making", ("drill", "mm"), "quote on the sum of hidden cards; an informed trader hits bad quotes"),
                                   ("today's market move", ("move",), "explain the biggest move on your watchlist; Claude checks the news"),
                                   ("Blind 75", ("dsa",), "coding problems: solved and next"))]))
        bar.append(menu_button("⋯", "plan again, coach, settings",
                               [("plan again", lambda: self.run_then(["plan", "redo"], self.load_today), "make today's plan anew (done blocks stay)"),
                                ("coach", lambda: term("coach"), "two weeks of logs: patterns, next week's changes, new settings (Claude)"),
                                ("settings", lambda: term("conf"), "learn.conf: daily goal, block length, new cards a day, Matura date, server")]))
        left.append(bar)
        self.t_hint = vbox(6, visible=False)
        self.t_hint.add_css_class("panel2")
        self.t_hint.append(label("No cards yet", "b"))
        self.t_hint.append(label("Cards are what brings things back before you forget them. Three ways to get the first ones: "
                                 "+ lesson after school (keywords or photos of the board), starter cards for a topic, "
                                 "or write one yourself.", "dim", wrap=True))
        hr = hbox(6)
        hr.append(button("starter cards: pick a topic", lambda: self.go("topics"), "Topics › seed"))
        hr.append(button("write a card", lambda: (self.go("cards"), self.new_card()), None))
        self.t_hint.append(hr)
        left.append(self.t_hint)
        self.t_head = section("today's plan")
        left.append(self.t_head)
        self.t_plan = vbox(6)
        left.append(self.t_plan)
        cols.append(left)

        right = vbox(10)
        right.set_size_request(310, -1)
        right.set_hexpand(False)
        tb = vbox(4)
        tb.add_css_class("panel2")
        th = hbox(6)
        th.append(section("coming up"))
        th.append(Gtk.Box(hexpand=True))
        th.append(self.add_test_button())
        tb.append(th)
        self.t_tests = vbox(4)
        tb.append(self.t_tests)
        right.append(tb)
        ring_box = vbox(6)
        ring_box.add_css_class("panel2")
        ring_box.append(section("focus"))
        self.t_ring = chart(180, 150, self.draw_focus)
        self.t_ring.set_visible(False)
        ring_box.append(self.t_ring)
        self.t_focus_go = Gtk.Box(spacing=6, homogeneous=True)
        self.t_focus_go.append(button("25 min", lambda: self.focus(25), "a focus block: notifications held, sites blocked, time logged"))
        self.t_focus_go.append(button("50 min", lambda: self.focus(50), "a long one"))
        ring_box.append(self.t_focus_go)
        self.t_focus_stop = button("stop", lambda: (subprocess.run(["focus", "stop"], capture_output=True), self.load_today()), "end the block now")
        ring_box.append(self.t_focus_stop)
        right.append(ring_box)
        self.t_weak_box = vbox(4)
        self.t_weak_box.add_css_class("panel2")
        self.t_weak_box.append(section("weakest"))
        self.t_weak = vbox(4)
        self.t_weak_box.append(self.t_weak)
        right.append(self.t_weak_box)
        self.t_fc_box = vbox(4)
        self.t_fc_box.add_css_class("panel2")
        self.t_fc_box.append(section("reviews ahead"))
        self.t_fc = chart(200, 100, lambda cr, w, h: draw_bars(
            cr, w, h, self.dash.get("forecast") or [0] * 7,
            ["now"] + [time.strftime("%a", time.localtime(time.time() + i * 86400)) for i in range(1, 7)]))
        self.t_fc_box.append(self.t_fc)
        right.append(self.t_fc_box)
        cols.append(right)
        outer.append(cols)
        return scrolled(outer)

    def draw_focus(self, cr, w, h):
        left = max(0, round(self.focus_end - time.time()))
        block = (self.dash.get("block") or 25) * 60
        draw_ring(cr, w, h, left / max(block, left, 1), f"{left // 60}:{left % 60:02d}", "focus left")

    def focus(self, mins):
        subprocess.Popen(["focus", str(mins), "study"], start_new_session=True)
        GLib.timeout_add(800, lambda: (self.load_today(), False)[1])

    def load_today(self):
        json_async(["dashboard"], self.fill_today)

    def fill_today(self, d):
        if not d:
            return self.say("learn did not answer (learn json dashboard)")
        left = d.pop("focus") or 0
        self.focus_end = time.time() + left * 60 if left > 0 else 0
        for w, on in ((self.t_ring, left > 0), (self.t_focus_stop, left > 0), (self.t_focus_go, left <= 0)):
            w.set_visible(on)
        if d == self.dash:
            return  # nothing new: the rows stay (and what has the focus)
        self.dash = d
        clear(self.t_tiles)
        n = d["due"] + d["new"]
        cards = Gtk.Button(tooltip_text="review them")
        cards.add_css_class("tile")
        inner = tile("cards", f"{n}", f"{d['due']} due · {d['new']} new", "acc" if n else "up")
        inner.remove_css_class("tile")
        cards.set_child(inner)
        cards.connect("clicked", lambda *_: self.start_review(""))
        self.t_tiles.append(cards)
        self.t_tiles.append(tile("today", f"{d['today_reviews']}", f"reviews · {d['today_min']} min"))
        self.t_tiles.append(tile("streak", f"{d['streak']}", f"best {d['best']}" + (" · today ✓" if d["done"] else " · not yet today"),
                                 "up" if d["done"] else "warn"))
        md = d.get("matura")
        self.t_tiles.append(tile("matura", "–" if md is None else f"{md}", "days left", "warn" if md is not None and md < 150 else ""))
        self.t_tiles.append(tile("memory", "–" if d["retention"] is None else f"{d['retention']}%",
                                 f"{d['mature']} of {d['learned']} long-term"))
        lv = tile("level", f"{d['level']}", f"{d['next'] - d['xp']} xp to {d['level'] + 1}")
        lv.append(Gtk.ProgressBar(fraction=(d["xp"] - d["this"]) / max(d["next"] - d["this"], 1)))
        self.t_tiles.append(lv)
        self.nav_due.set_text(str(n))
        self.nav_due.set_visible(n > 0)
        self.side_info.set_text(f"streak {d['streak']}" + (" ✓" if d["done"] else " · not yet today") + f"\nlevel {d['level']}")

        self.t_hint.set_visible(not d["cards"])
        todo = [b for b in d["plan"] if b["state"] == "todo"]
        done = [b for b in d["plan"] if b["state"] == "done"]
        self.t_head.set_text("TODAY'S PLAN" + (f"  ·  {len(done)} OF {len(d['plan'])} DONE" if d["plan"] else "")
                             + (f"  ·  {sum(b['min'] for b in todo)} MIN LEFT" if todo else ""))
        self.t_start.set_sensitive(bool(todo))
        self.t_start.set_label(f"▶  start  ·  {todo[0]['kind']}, {todo[0]['min']} min" if todo else "✓  done for today" if d["plan"] else "▶  start")
        clear(self.t_plan)
        for b in todo + [b for b in d["plan"] if b["state"] != "todo"]:  # what is left first
            row = hbox(8)
            row.add_css_class("planrow")
            st = b["state"]
            if st != "todo":
                row.add_css_class("done")
            elif b is todo[0]:
                row.add_css_class("next")
            row.append(pill("✓" if st == "done" else "–" if st == "skipped" else str(todo.index(b) + 1), "up" if st == "done" else ""))
            kind = pill(b["kind"], KINDS.get(b["kind"], ""))
            kind.set_size_request(64, -1)
            kind.set_xalign(0.5)
            row.append(kind)
            info = vbox(0, hexpand=True)
            where = f"{b['subject']}/{b['topic']}" if b["topic"] else b["subject"]
            info.append(label(self.name_of(where) if where else "all subjects", "b", wrap=True))
            info.append(label(f"{b['min']} min · {b['why']}", "dim", wrap=True))
            row.append(info)
            n = str(b["n"])
            acts = []
            if st == "todo":
                acts = [("▶", lambda n=n: self.start(n), "start this block")]
                if b is not todo[0]:
                    acts.append(("↑", lambda n=n: self.run_then(["plan", "up", n], self.load_today), "earlier"))
                acts += [("✓", lambda n=n: self.run_then(["plan", "done", n], self.load_today), "mark it done"),
                         ("skip", lambda n=n: self.run_then(["plan", "skip", n], self.load_today), "not today")]
            elif st == "skipped":
                acts = [("bring back", lambda n=n: self.run_then(["plan", "todo", n], self.load_today), "do it today after all")]
            for text, cb, tip in acts:
                bt = button(text, cb, tip)
                bt.set_valign(Gtk.Align.CENTER)
                row.append(bt)
            self.t_plan.append(row)
        if not d["plan"]:
            self.t_plan.append(label("no plan: learn init, then topics and cards", "dim"))

        clear(self.t_tests)
        for t in d.get("tests") or []:
            r = hbox(8)
            r.append(pill(f"{t['days']}d", "down" if t["days"] <= 3 else "warn" if t["days"] <= 7 else ""))
            r.append(ell(label(t["title"]), 22))
            r.append(label(t["date"][8:10] + "." + t["date"][5:7] + ".", "dim"))
            self.t_tests.append(r)
        if not d.get("tests"):
            self.t_tests.append(label("no tests in the next 3 weeks", "dim"))
        clear(self.t_weak)
        for w, m in d.get("weak") or []:
            r = hbox(8)
            r.append(pill(f"{m}%", "down" if m < 50 else "warn" if m < 80 else "up"))
            lb = ell(label(self.name_of(w)), 20)
            lb.set_tooltip_text(self.name_of(w))
            r.append(lb)
            r.append(button("blurt", lambda w=w: self.goto_write(w), "write what you remember"))
            self.t_weak.append(r)
        self.t_weak_box.set_visible(bool(d.get("weak")))
        self.t_fc_box.set_visible(any(d.get("forecast") or []))
        self.t_fc.queue_draw()

    def add_test_button(self):
        mb = Gtk.MenuButton(label="+ test", tooltip_text="put a Schularbeit or test into the calendar: the plan prepares for it")
        pop = Gtk.Popover()
        b = vbox(6)
        for s_ in ("top", "bottom", "start", "end"):
            getattr(b, f"set_margin_{s_}")(8)
        b.append(label("a test in the calendar", "b"))
        date = Gtk.Entry(placeholder_text="date: 2027-01-14 or 14.01.2027")
        subj = Gtk.DropDown.new_from_strings(["…"])
        kind = Gtk.DropDown.new_from_strings(["SA", "Test", "PÜ", "Matura"])
        tops = Gtk.Entry(placeholder_text="topics, comma-separated (the plan revises these)")
        for w in (date, subj, kind, tops):
            b.append(w)

        def refresh(*_):
            set_strings(subj, list((learn_json("topics") or {}).keys()))

        def add():
            s_ = picked(subj)
            if not s_ or not date.get_text().strip():
                return self.say("a date and a subject")
            pop.popdown()
            self.run_then(["test", "add", date.get_text().strip(), s_, tops.get_text().strip(),
                           ["SA", "Test", "PÜ", "Matura"][kind.get_selected()]], self.load_today)

        b.append(button("add", add, None, "go"))
        pop.set_child(b)
        pop.connect("show", refresh)
        mb.set_popover(pop)
        return mb

    def start(self, n):
        d = learn_json("today") or {"plan": []}
        b = next((x for x in d["plan"] if (str(x["n"]) == n if n else x["state"] == "todo")), None)
        if not b:
            return self.say("all done for today: practice, or ⋯ › plan again")
        if b["kind"] in ("review", "cram"):
            subprocess.Popen(["focus", str(b["min"]), "cards"], start_new_session=True)
            self.start_review(f"{b['subject']}/{b['topic']}" if b["topic"] else b["subject"], b["kind"] == "cram",
                              (b["kind"], b["subject"], b["topic"]))
        else:
            term("go", str(b["n"]))
            GLib.timeout_add_seconds(3, lambda: (self.load_today(), False)[1])

    def finish_block(self):
        """The cards of the plan's review block are through: now it is done (not when it started)."""
        want, self.block = self.block, None
        d = learn_json("today") or {"plan": []}
        b = next((x for x in d["plan"] if x["state"] == "todo" and (x["kind"], x["subject"], x["topic"]) == want), None)
        if b:
            self.run_then(["plan", "done", str(b["n"])], lambda: self.say("that block of the plan is done ✓"))

    def start_review(self, where, cram=False, block=None):
        self.where, self.cram, self.block = where, cram, block
        self.last_rated = None
        self.session = {"done": 0, "good": 0, "t0": time.time()}
        self.go("review")

    def lesson_button(self):
        """After school: today's lesson (typed keywords, or photos of the board) into the right topic, with cards."""
        mb = Gtk.MenuButton(label="+ lesson", tooltip_text="today's lesson: notes into the right topic, cards, and the plan reviews it today")
        pop = Gtk.Popover()
        b = vbox(6)
        for s_ in ("top", "bottom", "start", "end"):
            getattr(b, f"set_margin_{s_}")(8)
        b.append(label("today's lesson", "b"))
        subj = Gtk.DropDown.new_from_strings(["…"])
        b.append(subj)
        tv = text_view()
        tv.set_size_request(320, 120)
        b.append(label("what you did (keywords are enough), or photos:", "dim"))
        b.append(tv)
        self.lesson_files = []
        files_lb = label("", "dim", wrap=True)

        def refresh(*_):
            set_strings(subj, [s_ for s_ in (learn_json("topics") or {}) if s_ not in ("coding", "quant")])

        def pick_files():
            dlg = Gtk.FileDialog(title="photos of the board, the book, a worksheet (or a PDF)")

            def done(d, res):
                try:
                    fl = d.open_multiple_finish(res)
                except GLib.Error:
                    return
                self.lesson_files = [fl.get_item(i).get_path() for i in range(fl.get_n_items())]
                files_lb.set_text(", ".join(os.path.basename(p) for p in self.lesson_files))

            dlg.open_multiple(self, None, done)

        self.lesson_tmp = None

        def after():
            if self.lesson_tmp and os.path.exists(self.lesson_tmp):
                os.unlink(self.lesson_tmp)
            self.load_today()

        def add():
            s_ = picked(subj)
            text = tv_text(tv).strip()
            if not s_ or not (text or self.lesson_files):
                return self.say("a subject, and what you did or a photo")
            pop.popdown()
            args = ["lesson", s_]
            if self.lesson_files:
                args += self.lesson_files
            else:
                f = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8")
                f.write(text)
                f.close()
                args.append(f"--text-file={f.name}")
                self.lesson_tmp = f.name
            tv.get_buffer().set_text("")
            self.lesson_files = []
            files_lb.set_text("")
            self.bg(args, f"Claude is sorting the {s_} lesson into its topic…", after)

        row = hbox(6)
        row.append(button("photos…", pick_files, "photos of the board or the book; they replace the text"))
        row.append(Gtk.Box(hexpand=True))
        row.append(button("add", add, None, "go"))
        b.append(files_lb)
        b.append(row)
        pop.set_child(b)
        pop.connect("show", refresh)
        mb.set_popover(pop)
        return mb

    # -------------------------------------------------------------- review --
    def page_review(self):
        box = vbox(12)
        top = hbox(8)
        self.rv_where = Gtk.DropDown.new_from_strings(["all subjects"])
        self.rv_where._items = ["all subjects"]
        self.rv_where.connect("notify::selected", self.on_where)
        top.append(self.rv_where)
        self.rv_prog = Gtk.ProgressBar(hexpand=True, valign=Gtk.Align.CENTER)
        top.append(self.rv_prog)
        self.rv_count = label("", "dim")
        top.append(self.rv_count)
        self.rv_undo = button("undo", self.undo_rate, "take the last grade back (u)")
        top.append(self.rv_undo)
        self.rv_tools = [button("say", self.say_card, "read it aloud (a): languages"),
                         button("edit", self.edit_card, "the card's line in its file (e)"),
                         button("suspend", self.suspend_card, "set this card aside (the Cards page brings it back)")]
        for b in self.rv_tools:
            top.append(b)
        box.append(top)

        face = vbox(14, vexpand=True)
        face.add_css_class("face")
        self.rv_crumb = label("", "crumb")
        face.append(self.rv_crumb)
        self.rv_space = Gtk.Box(vexpand=True)  # text cards sit in the middle; a picture gets the room
        face.append(self.rv_space)
        self.rv_front = label("", "front", wrap=True)
        self.rv_front.set_selectable(True)
        face.append(self.rv_front)
        self.rv_img = Gtk.Picture(can_shrink=True, content_fit=Gtk.ContentFit.CONTAIN, vexpand=True, visible=False)
        face.append(self.rv_img)
        self.rv_typed = Gtk.Entry(placeholder_text="type the answer, Enter", visible=False)
        self.rv_typed.connect("activate", lambda *_: self.check_typed())
        face.append(self.rv_typed)
        self.rv_say = text_view()
        self.rv_say.set_size_request(-1, 110)
        self.rv_say_box = vbox(4)
        self.rv_say_box.append(label("explain it in your words, then let Claude mark it (Ctrl+Enter)", "dim"))
        self.rv_say_box.append(self.rv_say)
        self.rv_say_box.append(button("mark it", self.mark_answer, "Claude compares it with the model answer and suggests a grade"))
        face.append(self.rv_say_box)
        self.rv_feedback = label("", "acc", wrap=True)
        face.append(self.rv_feedback)
        self.rv_sep = Gtk.Separator(visible=False)
        face.append(self.rv_sep)
        self.rv_back = label("", "answer", wrap=True)
        self.rv_back.set_selectable(True)
        face.append(self.rv_back)
        face.append(Gtk.Box(vexpand=True))
        box.append(face)
        self.rv_buttons = Gtk.Box(spacing=8, homogeneous=True)
        box.append(self.rv_buttons)
        return box

    def on_where(self, dd, _p):
        if self.rv_filling:
            return
        it = picked(dd)
        where = "" if not it or it == "all subjects" else it
        GLib.idle_add(lambda: (self.start_review(where), False)[1])  # later: a new list inside the list's own signal crashes GTK

    rv_filling = False
    rv_busy = False

    def open_review(self):
        """The subject list (with the topic being reviewed, if it is one), then the first card."""
        self.topics = learn_json("topics") or {}
        self.rv_filling = True
        items = ["all subjects"] + list(self.topics) + ([self.where] if "/" in self.where else [])
        set_strings(self.rv_where, items, [self.name_of(x) if "/" in x else x for x in items])
        pick(self.rv_where, self.where or "all subjects")
        self.rv_filling = False
        self.next_card()

    def next_card(self):
        self.card, self.rv_busy = None, True
        asked = (self.where, self.cram)

        def got(d):
            if asked == (self.where, self.cram):  # not if another subject was picked meanwhile
                self.rv_busy = False
                self.show_next(d or {})

        json_async(["next", self.where, *(["cram"] if self.cram and self.where else [])], got)

    def show_next(self, d):
        self.card = d.get("card")
        self.conf = None
        self.suggested = None
        self.rv_feedback.set_text("")
        self.rv_back.set_text("")
        self.rv_sep.set_visible(False)
        self.rv_say.get_buffer().set_text("")
        clear(self.rv_buttons)
        left = d.get("left", 0)
        done = self.session["done"]
        self.rv_prog.set_fraction(done / (done + left) if done + left else 1)
        self.rv_count.set_text(("cram · " if self.cram else "") + f"{done} done · {left} left")
        if not self.where and not self.cram:
            self.nav_due.set_text(str(left))
            self.nav_due.set_visible(left > 0)
        self.rv_undo.set_sensitive(bool(self.last_rated))
        for b in self.rv_tools:
            b.set_sensitive(bool(self.card))
        self.rv_space.set_visible(not self.card or self.card["kind"] != "image")
        if not self.card:
            took = (time.time() - self.session["t0"]) / 60
            self.rv_crumb.set_text("")
            msg = "Nothing due right now ✓"
            if done:
                msg += f"\n\n{done} reviews, {round(100 * self.session['good'] / done)}% good, {took:.0f} min"
            self.rv_front.set_text(msg)
            for w in (self.rv_img, self.rv_typed, self.rv_say_box):
                w.set_visible(False)
            if self.where:
                self.rv_buttons.append(button("all subjects", lambda: self.start_review(""), "what is due elsewhere"))
                if not self.cram:
                    self.rv_buttons.append(button("cram it anyway", lambda: self.start_review(self.where, True), "every card of it, due or not"))
            self.rv_buttons.append(button("add cards", lambda: self.go("topics"), "Topics: seed, or ⋯ › cards from a file"))
            self.rv_buttons.append(button("today's plan", lambda: self.go("today"), None, "go big"))
            if self.block:
                self.finish_block()
            return
        c = self.card
        self.rv_crumb.set_text(f"{c['subject'].upper()} › {c['topic']}" + (f" › {c['section']}" if c["section"] else ""))
        self.rv_front.set_text("What is under the orange box?" if c["kind"] == "image" else (c.get("pfront") or c["front"]))
        self.rv_say_box.set_visible(c["kind"] == "explain")
        self.rv_img.set_visible(c["kind"] == "image")
        if c["kind"] == "image":
            m = learn_json("masked", c["id"]) or {}
            if m.get("png"):
                self.rv_img.set_filename(m["png"])
        self.rv_typed.set_visible(c["kind"] == "typed")
        self.rv_typed.set_text("")
        if c["kind"] == "typed":
            self.rv_buttons.append(button("check  ⏎", self.check_typed, None, "go big"))
            self.rv_typed.grab_focus()
        else:
            for n, name in ((1, "unsure  j"), (2, "fairly  k"), (3, "sure  l")):
                self.rv_buttons.append(button(name, lambda n=n: self.reveal(n), "say how sure you are first: Stats shows your calibration"))
            self.rv_buttons.append(button("show answer  ␣", self.reveal, None, "go big"))
        self.t0 = time.time()

    def check_typed(self):
        if not self.card or self.card["kind"] != "typed" or self.rv_back.get_text():
            return
        ans = " ".join(self.rv_typed.get_text().split())
        right = self.card["back"]
        opts = [o.strip() for o in right.replace(";", "/").split("/") if o.strip()] or [right]
        self.suggested = 3 if ans in opts else 2 if any(fold(ans) == fold(o) for o in opts) else 1
        self.rv_feedback.set_text({3: "✓ right", 2: "≈ almost: accents or case", 1: f"✗ not quite (you: {ans or '–'})"}[self.suggested])
        self.reveal()

    def reveal(self, conf=None):
        if not self.card or self.rv_back.get_text():
            return
        if conf:
            self.conf = conf
        if self.card["kind"] == "image":
            self.rv_img.set_filename(self.card["img"])
        self.set_focus(None)  # out of the answer field: 1-4 and Enter grade
        self.rv_sep.set_visible(True)
        self.rv_back.set_text(self.card.get("pback") or self.card["back"])
        clear(self.rv_buttons)
        ivl = self.card.get("ivl") or {}
        for g, name in ((1, "again"), (2, "hard"), (3, "good"), (4, "easy")):
            b = Gtk.Button()
            b.add_css_class("grade")
            b.add_css_class(f"g{g}")
            if self.suggested == g:
                b.add_css_class("on")
            inner = vbox(0)
            inner.append(label(f"{name}  {g}", "b", xalign=0.5))
            inner.append(label(ivl.get(str(g), ""), "ivl", xalign=0.5))
            b.set_child(inner)
            b.connect("clicked", lambda _b, g=g: self.rate(g))
            self.rv_buttons.append(b)

    def rate(self, g):
        if not self.card or self.rv_busy:
            return
        c, self.card, self.rv_busy = self.card, None, True  # a second key press must not grade it twice

        def done(ok, _out, err):
            if not ok:
                self.card, self.rv_busy = c, False
                return self.say("the grade was not saved: " + err.strip()[:200])
            self.last_rated = (c["id"], g)
            self.session["done"] += 1
            self.session["good"] += g >= 3
            self.next_card()

        learn_async(["rate", c["id"], str(g), str(round(time.time() - self.t0)), str(self.conf or "")], done)

    def undo_rate(self):
        if not self.last_rated or self.rv_busy:
            return
        (cid, g), self.last_rated = self.last_rated, None
        self.session["done"] -= 1
        self.session["good"] -= g >= 3
        self.run_then(["unrate", cid], self.next_card)

    def mark_answer(self):
        ans = tv_text(self.rv_say).strip()
        if not ans or not self.card:
            return self.reveal()
        self.say("Claude is marking…")
        cid = self.card["id"]

        def done(ok, out, err):
            if not self.card or self.card["id"] != cid:
                return
            try:
                r = json.loads(out)
            except ValueError:
                return self.say("marking failed: " + err.strip()[:200])
            self.suggested = r.get("rating")
            self.rv_feedback.set_text(f"{r.get('score', '?')}/100 — {r.get('feedback', '')}")
            self.say("Enter takes Claude's grade, or pick another")
            self.reveal()

        learn_async(["json", "grade", cid], done, stdin=ans)

    def say_card(self):
        if self.card and self.card["kind"] != "image":
            text = self.card["back"] if self.rv_back.get_text() else self.card["front"]
            subprocess.Popen([LEARN, "say", self.card["subject"], text], start_new_session=True)

    def edit_card(self):
        if self.card and self.card.get("file"):
            edit_file(self.card["file"], self.card.get("line", 1))

    def suspend_card(self):
        if self.card:
            self.run_then(["suspend", self.card["id"]], self.next_card)
            self.say("set aside: Cards › suspended brings it back")

    def review_key(self, kv, state):
        if kv == Gdk.KEY_u and not self.typing() and not state & Gdk.ModifierType.CONTROL_MASK:
            self.undo_rate()
            return True
        if not self.card or self.typing():
            if self.rv_say.has_focus() and kv == Gdk.KEY_Return and state & Gdk.ModifierType.CONTROL_MASK:
                self.mark_answer()
                return True
            return False
        revealed = bool(self.rv_back.get_text())
        if kv == Gdk.KEY_space and not revealed:
            self.reveal()
            return True
        if not revealed and kv in (Gdk.KEY_j, Gdk.KEY_k, Gdk.KEY_l):
            self.reveal({Gdk.KEY_j: 1, Gdk.KEY_k: 2, Gdk.KEY_l: 3}[kv])
            return True
        if revealed and Gdk.KEY_1 <= kv <= Gdk.KEY_4:
            self.rate(kv - Gdk.KEY_0)
            return True
        if revealed and kv == Gdk.KEY_Return and self.suggested:
            self.rate(self.suggested)
            return True
        if kv == Gdk.KEY_a:
            self.say_card()
            return True
        if kv == Gdk.KEY_e:
            self.edit_card()
            return True
        return False

    # --------------------------------------------------------------- write --
    def page_write(self):
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, position=600, vexpand=True, shrink_start_child=False, shrink_end_child=False)
        left = vbox(8)
        top = hbox(8)
        self.w_mode = Gtk.DropDown.new_from_strings(["blurt", "Feynman", "essay"])
        self.w_mode.set_tooltip_text("blurt: everything you remember · Feynman: explain it simply · essay: marked like the Matura")
        self.w_mode.connect("notify::selected", lambda *_: self.fill_write())
        top.append(self.w_mode)
        self.w_subject = Gtk.DropDown.new_from_strings(["…"])
        self.w_subject.connect("notify::selected", lambda *_: self.fill_topics(self.w_subject, self.w_topic))
        top.append(self.w_subject)
        self.w_topic = topic_dropdown()
        top.append(self.w_topic)
        self.w_gap = Gtk.Box(hexpand=True, visible=False)
        top.append(self.w_gap)
        self.w_time = pill("0:00")
        top.append(self.w_time)
        left.append(top)
        self.w_task = Gtk.Entry(placeholder_text="the task: text type, topic, word count", visible=False)
        left.append(self.w_task)
        self.w_text = text_view()
        self.w_text.get_buffer().connect("changed", self.write_tick)
        left.append(scrolled(self.w_text))
        bar = hbox(8)
        self.w_check = button("check it  Ctrl+⏎", self.check_write, "send it to Claude: gaps become cards, mistakes go into the error log", "go big")
        bar.append(self.w_check)
        bar.append(button("clear", self.clear_write, "empty page, clock at 0"))
        self.w_words = label("", "dim", hexpand=True, xalign=1)
        bar.append(self.w_words)
        left.append(bar)
        paned.set_start_child(left)
        right = vbox(6)
        right.add_css_class("panel2")
        right.append(section("feedback"))
        self.w_result = vbox(6)
        self.w_result.append(label("Write without looking anything up. Claude compares it with your notes, lists what is missing "
                                   "or wrong, and adds cards for the gaps. Essays get the Matura criteria, every mistake with "
                                   "its rule, and a revised version.", "dim", wrap=True))
        right.append(scrolled(self.w_result))
        paned.set_end_child(right)
        self.w_started = None
        return paned

    def fill_write(self):
        """The choices of the mode: an essay has a task and a language, the others a topic."""
        essay = self.w_mode.get_selected() == 2
        self.w_task.set_visible(essay)
        self.w_topic.set_visible(not essay)
        self.w_gap.set_visible(essay)
        set_strings(self.w_subject, [s_ for s_ in self.topics if not essay or s_ in ESSAYS])
        self.fill_topics(self.w_subject, self.w_topic)

    def clear_write(self):
        self.w_text.get_buffer().set_text("")
        self.w_started = None
        self.w_time.set_text("0:00")

    def write_tick(self, *_):
        text = tv_text(self.w_text)
        self.w_words.set_text(f"{len(text.split())} words")
        if self.w_started is None and text:
            self.w_started = time.time()

            def tick():
                if self.w_started is None:
                    return False
                m, s_ = divmod(int(time.time() - self.w_started), 60)
                self.w_time.set_text(f"{m}:{s_:02d}")
                return True

            GLib.timeout_add_seconds(1, tick)

    def goto_write(self, where):
        self.go("write")
        if self.w_mode.get_selected() == 2:
            self.w_mode.set_selected(0)
        self.set_where(where, self.w_subject, self.w_topic)
        self.w_text.grab_focus()

    def check_write(self):
        where = self.where_of(self.w_subject, self.w_topic)
        text = tv_text(self.w_text).strip()
        kind = ["blurt", "feynman", "essay"][self.w_mode.get_selected()]
        if not where:
            return self.say("pick a subject and topic")
        if not self.w_check.get_sensitive():
            return self.say("Claude is still reading the last one")
        if kind == "essay":
            where = where.split("/")[0]
            if where not in ESSAYS:
                return self.say("essays: deutsch, englisch or franzoesisch")
        elif "/" not in where:
            return self.say("pick a topic")
        if len(text) < 20:
            return self.say("write a bit more first")
        f = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8")
        f.write(text)
        f.close()
        self.say("Claude is reading it…")
        self.w_check.set_sensitive(False)
        self.w_started = None
        clear(self.w_result)
        self.w_result.append(label("Claude is reading it…", "dim"))

        def done(ok, out, err):
            os.unlink(f.name)
            self.w_check.set_sensitive(True)
            clear(self.w_result)
            try:
                r = json.loads(out)
            except ValueError:
                self.w_result.append(label("The check failed (your text is still here): " + (err or out).strip()[:300], "down", wrap=True))
                return self.say("the check failed")
            self.say(f"saved: {r.get('file', '')}")
            if kind == "essay":
                self.w_result.append(label(f"Note {r.get('grade')}  ·  {r.get('score')}/100", "title"))
                for c in r.get("criteria") or []:
                    self.w_result.append(label(c.get("name", ""), "b", wrap=True))
                    self.w_result.append(label(f"{c.get('level')} — {c.get('comment')}", wrap=True))
                if r.get("errors"):
                    self.w_result.append(section("mistakes"))
                for e in (r.get("errors") or [])[:25]:
                    self.w_result.append(label(f"✗ {e.get('wrong')}  →  {e.get('right')}   ({e.get('why')})", "down", wrap=True))
                for t in r.get("tips") or []:
                    self.w_result.append(label("▸ " + t, "warn", wrap=True))
                self.w_result.append(button("open the revised text", lambda: edit_file(r.get("file", "")), None))
                return
            self.w_result.append(label(f"{r.get('score')}/100", "title"))
            self.w_result.append(label(r.get("feedback", ""), wrap=True))
            for x in r.get("right") or []:
                self.w_result.append(label("✓ " + x, "up", wrap=True))
            for x in r.get("missing") or []:
                self.w_result.append(label("+ " + x, "warn", wrap=True))
            for w in r.get("wrong") or []:
                self.w_result.append(label(f"✗ {w.get('said')}  →  {w.get('correct')}", "down", wrap=True))
            if r.get("cards"):
                self.w_result.append(label(f"{len(r['cards'])} cards added for the gaps", "dim"))

        args = [kind, where, f"--text-file={f.name}", "--json", "--yes"]
        if kind == "essay" and self.w_task.get_text().strip():
            args.append(f"--task={self.w_task.get_text().strip()}")
        learn_async(args, done)

    # --------------------------------------------------------------- tutor --
    def page_tutor(self):
        box = vbox(8)
        top = hbox(8)
        self.c_subject = Gtk.DropDown.new_from_strings(["…"])
        self.c_subject.connect("notify::selected", lambda *_: self.fill_topics(self.c_subject, self.c_topic, True))
        top.append(self.c_subject)
        self.c_topic = topic_dropdown()
        top.append(self.c_topic)
        self.c_mode = Gtk.DropDown.new_from_strings(["Socratic: leads me there", "explain, then check", "quiz me"])
        top.append(self.c_mode)
        top.append(button("new chat", self.new_chat, "forget this conversation"))
        top.append(button("cards from it", self.chat_cards, "Claude turns the conversation into cards for the topic"))
        box.append(top)
        self.c_list = vbox(8)
        self.c_scroll = scrolled(self.c_list)
        box.append(self.c_scroll)
        self.c_ideas = hbox(6)
        for text, msg in (("where do I start?", "Where do I start with this topic? Ask me what I know already."),
                          ("give me an exercise", "Give me one exercise at Matura level and check my answer."),
                          ("quiz me", "Quiz me on this, one question at a time.")):
            self.c_ideas.append(button(text, lambda m=msg: self.send_chat(m), msg))
        box.append(self.c_ideas)
        row = hbox(8)
        self.c_entry = text_view()
        self.c_entry.set_size_request(-1, 70)
        self.c_entry.set_vexpand(False)
        self.c_entry.set_hexpand(True)
        row.append(self.c_entry)
        self.c_send = button("send\nCtrl+⏎", self.send_chat, None, "go big")
        row.append(self.c_send)
        box.append(row)
        self.bubble("ai", "Pick a topic and ask anything, or say \"quiz me\". In Socratic mode I answer with questions that lead "
                    "you there; school subjects in German.")
        return box

    def scroll_chat(self):
        adj = self.c_scroll.get_vadjustment()
        GLib.timeout_add(60, lambda: (adj.set_value(adj.get_upper()), False)[1])

    def bubble(self, who, text):
        b = vbox(0)
        b.add_css_class("bubble")
        b.add_css_class(who)
        lb = label(text, wrap=True)
        lb.set_selectable(True)
        lb.set_max_width_chars(80)
        b.append(lb)
        b.set_halign(Gtk.Align.END if who == "me" else Gtk.Align.START)
        self.c_list.append(b)
        self.scroll_chat()
        return lb

    def new_chat(self):
        self.forget_chat()
        clear(self.c_list)
        self.c_ideas.set_visible(True)
        self.bubble("ai", "New conversation. What shall we look at?")

    def forget_chat(self):
        self.chat_sid = None
        self.chat_log = []  # a new list: an answer still on its way belongs to the old one
        self.chat_about = None
        self.chat_busy = False
        self.c_send.set_sensitive(True)

    def send_chat(self, text=None):
        msg = text or tv_text(self.c_entry).strip()
        where = self.where_of(self.c_subject, self.c_topic)
        if not msg or self.chat_busy:
            return
        if not where:
            return self.say("pick a subject first")
        mode = ["socratic", "explain", "quiz"][self.c_mode.get_selected()]
        if self.chat_about and self.chat_about != (where, mode):  # Claude got the topic and the manner with the first message
            self.forget_chat()
            self.c_list.append(label(f"— {self.name_of(where)}, {mode}: a new conversation —", "dim", xalign=0.5))
        self.chat_about = (where, mode)
        if not text:
            self.c_entry.get_buffer().set_text("")
        self.c_ideas.set_visible(False)
        self.bubble("me", msg)
        log = self.chat_log
        log.append(("me", msg))
        waiting = self.bubble("ai", "…")
        self.chat_busy = True
        self.c_send.set_sensitive(False)
        args = ["chat", where, f"--mode={mode}"] + ([f"--session={self.chat_sid}"] if self.chat_sid else [])

        def done(ok, out, err):
            if log is not self.chat_log:
                return  # another conversation has begun
            self.chat_busy = False
            self.c_send.set_sensitive(True)
            try:
                r = json.loads(out)
            except ValueError:
                waiting.set_text("(no answer: " + (err or out).strip()[:200] + ")")
                return
            self.chat_sid = r.get("session") or self.chat_sid
            waiting.set_text(r.get("text") or r.get("reply", ""))
            log.append(("ai", r.get("reply", "")))
            self.scroll_chat()

        learn_async(args, done, stdin=msg)

    def chat_cards(self):
        where = self.where_of(self.c_subject, self.c_topic)
        if not where or "/" not in where or not self.chat_log:
            return self.say("a topic and a conversation first")
        text = "\n\n".join(f"{'Student' if w == 'me' else 'Tutor'}: {t}" for w, t in self.chat_log)
        self.say("Claude is making cards from the chat…")

        def done(ok, out, err):
            self.say((out if ok else err).strip().splitlines()[-1][:200] if (out or err).strip() else "done")

        learn_async(["cards", "-", where, "8"], done, stdin=text)

    # -------------------------------------------------------------- images --
    def page_images(self):
        box = vbox(8)
        top = hbox(8)
        top.append(button("‹ cards", lambda: self.go("cards"), "back to the cards (Esc)"))
        top.append(button("open an image…", self.pick_image, "a diagram, a map, a labelled figure (copied into the subject's images/)", "go"))
        self.im_subject = Gtk.DropDown.new_from_strings(["…"])
        self.im_subject.connect("notify::selected", lambda *_: self.fill_topics(self.im_subject, self.im_topic))
        top.append(self.im_subject)
        self.im_topic = topic_dropdown()
        top.append(self.im_topic)
        box.append(top)
        box.append(label("Drag a box over each label, type what it is, Enter. In review the boxes are covered and you name the orange one.",
                         "dim", wrap=True))
        self.im_area = Gtk.DrawingArea(vexpand=True, hexpand=True)
        self.im_area.add_css_class("panel2")
        self.im_area.set_draw_func(self.draw_image)
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self.drag_begin)
        drag.connect("drag-update", self.drag_update)
        drag.connect("drag-end", self.drag_end)
        self.im_area.add_controller(drag)
        box.append(self.im_area)
        row = hbox(8)
        self.im_label = Gtk.Entry(placeholder_text="what is in the box you just drew (Enter)", hexpand=True)
        self.im_label.connect("activate", lambda *_: self.label_box())
        row.append(self.im_label)
        row.append(button("undo box", self.undo_box))
        row.append(button("save as cards", self.save_boxes, "write the boxes into the topic file", "go"))
        box.append(row)
        self.im_path, self.im_pix, self.im_boxes, self.im_drag, self.im_pending = None, None, [], None, None
        return box

    def load_images(self):
        self.topics = learn_json("topics") or {}
        set_strings(self.im_subject, list(self.topics))
        self.fill_topics(self.im_subject, self.im_topic)
        try:
            with open(OCC_NEXT) as f:
                nxt = json.load(f)
            os.unlink(OCC_NEXT)
            self.open_image(nxt["img"])
            self.set_where(nxt["where"], self.im_subject, self.im_topic)
        except (OSError, ValueError, KeyError):
            pass

    def pick_image(self):
        dlg = Gtk.FileDialog(title="an image for image cards")

        def done(d, res):
            try:
                f = d.open_finish(res)
            except GLib.Error:
                return
            self.open_image(f.get_path())

        dlg.open(self, None, done)

    def open_image(self, path):
        try:
            self.im_pix = GdkPixbuf.Pixbuf.new_from_file(path)
        except GLib.Error as e:
            return self.say(f"cannot open it: {e.message}")
        self.im_path, self.im_boxes, self.im_pending = path, [], None
        self.im_area.queue_draw()
        self.say(os.path.basename(path) + ": drag boxes over the labels")

    def im_geom(self):
        w, h = self.im_area.get_width(), self.im_area.get_height()
        pw, ph = self.im_pix.get_width(), self.im_pix.get_height()
        sc = min(w / pw, h / ph)
        return (w - pw * sc) / 2, (h - ph * sc) / 2, sc

    def draw_image(self, _area, cr, _w, _h):
        if not self.im_pix:
            text_at(cr, 20, 30, "open an image (a diagram, a map) to draw boxes on it", 12)
            return
        x0, y0, sc = self.im_geom()
        cr.save()
        cr.translate(x0, y0)
        cr.scale(sc, sc)
        Gdk.cairo_set_source_pixbuf(cr, self.im_pix, 0, 0)
        cr.paint()
        cr.restore()
        pw, ph = self.im_pix.get_width() * sc, self.im_pix.get_height() * sc
        for b in self.im_boxes + ([self.im_pending] if self.im_pending else []):
            rgb(cr, "acc", 0.55 if b.get("label") else 0.3)
            cr.rectangle(x0 + b["x"] * pw, y0 + b["y"] * ph, b["w"] * pw, b["h"] * ph)
            cr.fill_preserve()
            rgb(cr, "acc")
            cr.set_line_width(2)
            cr.stroke()
            if b.get("label"):
                text_at(cr, x0 + b["x"] * pw + 4, y0 + b["y"] * ph + 15, b["label"], 12, "#000000", True)

    def to_rel(self, x, y):
        x0, y0, sc = self.im_geom()
        return (min(max((x - x0) / (self.im_pix.get_width() * sc), 0), 1), min(max((y - y0) / (self.im_pix.get_height() * sc), 0), 1))

    def drag_begin(self, _g, x, y):
        if self.im_pix:
            self.im_drag = self.to_rel(x, y)

    def drag_update(self, g, dx, dy):
        if not self.im_drag:
            return
        _ok, sx, sy = g.get_start_point()
        a, b = self.im_drag, self.to_rel(sx + dx, sy + dy)
        self.im_pending = {"x": min(a[0], b[0]), "y": min(a[1], b[1]), "w": abs(b[0] - a[0]), "h": abs(b[1] - a[1])}
        self.im_area.queue_draw()

    def drag_end(self, _g, _dx, _dy):
        self.im_drag = None
        if self.im_pending and self.im_pending["w"] > 0.01 and self.im_pending["h"] > 0.01:
            self.im_label.grab_focus()
        else:
            self.im_pending = None
            self.im_area.queue_draw()

    def label_box(self):
        text = self.im_label.get_text().strip()
        if self.im_pending and text:
            self.im_boxes.append(dict(self.im_pending, label=text))
            self.im_pending = None
            self.im_label.set_text("")
            self.im_area.queue_draw()
            self.say(f"{len(self.im_boxes)} box(es); drag the next, or save")

    def undo_box(self):
        if self.im_pending:
            self.im_pending = None
        elif self.im_boxes:
            self.im_boxes.pop()
        self.im_area.queue_draw()

    def save_boxes(self):
        s_, t_ = picked(self.im_subject), picked(self.im_topic)
        if not self.im_path or not self.im_boxes or not s_ or not t_ or t_.startswith("("):
            return self.say("open an image, draw boxes and pick a subject and topic first")
        p = subprocess.run([LEARN, "occlusions", self.im_path, f"{s_}/{t_}"], input=json.dumps(self.im_boxes), capture_output=True, text=True)
        if p.returncode == 0:
            self.say(f"{p.stdout.strip()} image cards -> {s_}/{t_}")
            self.im_boxes = []
            self.im_area.queue_draw()
        else:
            self.say(p.stderr.strip()[:200])

    # -------------------------------------------------------------- topics --
    def page_topics(self):
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, position=230, vexpand=True, shrink_start_child=False, shrink_end_child=False)
        left = vbox(6)
        self.tp_subjects = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.tp_subjects.connect("row-selected", lambda _lb, row: row and self.fill_topic_list(row.sid))
        left.append(scrolled(self.tp_subjects))
        paned.set_start_child(left)
        right = vbox(8)
        self.tp_title = ell(label("", "title"), 60)
        right.append(self.tp_title)
        head = hbox(6)
        self.tp_filter = Gtk.SearchEntry(placeholder_text="filter topics", hexpand=True)
        self.tp_filter.connect("search-changed", lambda *_: self.tp_sel and self.fill_topic_list(self.tp_sel))
        head.append(self.tp_filter)
        self.tp_vocab = button("vocab from…", lambda: self.tp_sel and self.vocab_from_file(self.tp_sel), "vocabulary cards from a text, a photo or a PDF (none you have already)")
        head.append(self.tp_vocab)
        head.append(button("mixed sheet", lambda: self.tp_sel and self.bg(["sheet", "mixed", self.tp_sel], "Claude is writing a mixed sheet (it opens as a PDF)…"),
                           "tasks over your recent topics, without headings"))
        head.append(button("mock Matura", lambda: self.tp_sel and term("exam", self.tp_sel), "a full mock exam as PDF; then learn exam check with photos"))
        head.append(menu_button("⋯", "starter cards for what is taught, the topic list", [
            ("starter cards for every taught topic", lambda: self.tp_sel and self.bg(
                ["seed", self.tp_sel, "--yes"], "Claude is writing starter cards for every taught topic without cards…", self.load_topics),
             "from the curriculum, for each topic class has reached that has no cards yet"),
            ("edit the topic list", lambda: self.tp_sel and edit_term("edit", self.tp_sel), "topics.md ([matura] marks the pool, - [>] in class now, - [x] taught)")]))
        right.append(head)
        self.tp_list = vbox(4)
        self.tp_scroll = scrolled(self.tp_list)
        right.append(self.tp_scroll)
        paned.set_end_child(right)
        self.tp_sel = None
        return paned

    def load_topics(self):
        self.topics = learn_json("topics") or {}
        at = self.tp_scroll.get_vadjustment().get_value()
        clear(self.tp_subjects)
        sel = None
        for s_, rows in self.topics.items():
            ms = [r["m"] for r in rows if r["m"] is not None]
            avg = round(sum(ms) / len(ms)) if ms else None
            row = Gtk.ListBoxRow()
            row.sid = s_
            b = hbox(8)
            b.append(label(s_, hexpand=True))
            due = sum(r["due"] or 0 for r in rows)
            if due:
                b.append(pill(str(due), "acc"))
            b.append(pill("–" if avg is None else f"{avg}%", "" if avg is None else "down" if avg < 50 else "warn" if avg < 80 else "up"))
            row.set_child(b)
            self.tp_subjects.append(row)
            if sel is None or s_ == self.tp_keep:
                sel = row
        if sel:
            self.tp_subjects.select_row(sel)
            GLib.timeout_add(50, lambda: (self.tp_scroll.get_vadjustment().set_value(at), False)[1])  # where you were

    tp_keep = None

    def fill_topic_list(self, s_):
        self.tp_sel = self.tp_keep = s_
        rows = self.topics.get(s_, [])
        ms = [r["m"] for r in rows if r["m"] is not None]
        taught = sum(1 for r in rows if r.get("cls"))
        self.tp_title.set_text(f"{s_}  " + (f"· {round(sum(ms) / len(ms))}% · {len(ms)}/{len(rows)} started" if ms else f"· {len(rows)} topics")
                               + (f" · {taught} taught" if taught else ""))
        self.tp_vocab.set_visible(s_ in LANGS)
        q = fold(self.tp_filter.get_text())
        clear(self.tp_list)
        for r in rows:
            if q and q not in fold(r["name"] + " " + r["slug"]):
                continue
            row = hbox(8)
            row.add_css_class("planrow")
            info = vbox(0, hexpand=True)
            name = ell(label(r["name"], "b"), 60)
            name.set_tooltip_text(r["name"])
            info.append(name)
            sub = ("Matura · " if r["matura"] else "") + f"{r['cards'] or 0} cards" + (f" · {r['due']} due" if r["due"] else "")
            if r.get("again"):
                sub += " · blurt again now" if r["again"] <= time.time() else " · again " + time.strftime("%d.%m", time.localtime(r["again"]))
            info.append(ell(label(sub, "dim"), 60))
            row.append(info)
            lb = Gtk.LevelBar(min_value=0, max_value=100, value=r["m"] or 0, valign=Gtk.Align.CENTER)
            lb.set_size_request(60, 8)
            row.append(lb)
            pc = label("–" if r["m"] is None else f"{r['m']}%", "dim" if r["m"] is None else "down" if r["m"] < 50 else "warn" if r["m"] < 80 else "up", xalign=1)
            pc.set_width_chars(4)
            row.append(pc)
            nxt, text, tip = CLS_NEXT[r.get("cls") or ""]
            cb = button(text, lambda w=f"{s_}/{r['slug']}", nxt=nxt: self.run_then(["class", w, nxt], self.load_topics), tip,
                        "on" if r.get("cls") == "now" else "dim" if not r.get("cls") else "")
            cb.set_size_request(86, -1)
            row.append(cb)
            w = f"{s_}/{r['slug']}"
            first = (("cards", lambda w=w: self.start_review(w), "review its cards") if r["cards"] else
                     ("seed", lambda w=w: self.bg(["seed", w], f"Claude is writing starter cards for {w}…", self.load_topics),
                      "no cards yet: starter cards from the curriculum (check them against class)"))
            for text, cb, tip in (first,
                                  ("blurt", lambda w=w: self.goto_write(w), "write what you remember"),
                                  ("tutor", lambda w=w: self.goto_tutor(w), "chat about it")):
                row.append(button(text, cb, tip))
            row.append(menu_button("⋯", "more cards, cram, pretest, practice sheet, resources, the topic file", [
                ("write a card…", lambda w=w: (self.go("cards"), self.new_card(w)), None),
                ("cards from a file…", lambda w=w: self.cards_from_file(w), "a PDF, notes, a photo"),
                ("image cards…", lambda w=w: (self.go("images"), self.set_where(w, self.im_subject, self.im_topic)), "boxes over a diagram"),
                ("starter cards (curriculum)", lambda w=w: self.bg(["seed", w], f"Claude is writing starter cards for {w}…", self.load_topics), None),
                ("pretest: guess before reading", lambda w=w: term("pretest", w), None),
                ("cram: every card, due or not", lambda w=w: self.start_review(w, True), None),
                ("practice sheet (PDF)", lambda w=w: self.bg(["sheet", w], "Claude is writing the sheet (it opens as a PDF)…"), None),
                ("find resources", lambda w=w: self.bg(["find", w], "Claude is searching…"), None),
                ("edit the topic file", lambda w=w: edit_term("edit", w), None)]))
            self.tp_list.append(row)

    def vocab_from_file(self, subject):
        dlg = Gtk.FileDialog(title=f"vocabulary for {subject} from… (a text, a photo, a PDF)")

        def done(d, res):
            try:
                f = d.open_finish(res)
            except GLib.Error:
                return
            self.bg(["vocab", subject, f.get_path()], "Claude is picking the words…", self.load_topics)

        dlg.open(self, None, done)

    def goto_tutor(self, where):
        self.go("tutor")
        self.set_where(where, self.c_subject, self.c_topic, True)
        if self.chat_about and self.chat_about[0] != where:
            self.new_chat()
        self.c_entry.grab_focus()

    def cards_from_file(self, where):
        dlg = Gtk.FileDialog(title=f"cards for {where} from… (PDF, notes, a photo)")

        def done(d, res):
            try:
                f = d.open_finish(res)
            except GLib.Error:
                return
            self.bg(["cards", f.get_path(), where], f"Claude is making cards for {where}…", self.load_topics)

        dlg.open(self, None, done)

    # --------------------------------------------------------------- cards --
    def page_cards(self):
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, position=600, vexpand=True, shrink_start_child=False, shrink_end_child=False)
        left = vbox(6)
        top = hbox(6)
        self.cb_q = Gtk.SearchEntry(placeholder_text="search front, back, topic", hexpand=True)
        self.cb_q.connect("search-changed", lambda *_: self.fill_cards())
        top.append(self.cb_q)
        self.cb_filter = Gtk.DropDown.new_from_strings(["all", "due", "new", "leeches", "suspended", "explain", "typed", "image"])
        self.cb_filter.connect("notify::selected", lambda *_: self.fill_cards())
        top.append(self.cb_filter)
        self.cb_subject = Gtk.DropDown.new_from_strings(["all subjects"])
        self.cb_subject._items = ["all subjects"]
        self.cb_subject.connect("notify::selected", lambda *_: self.fill_cards())
        top.append(self.cb_subject)
        left.append(top)
        bar = hbox(6)
        self.cb_count = label("", "dim", hexpand=True)
        bar.append(self.cb_count)
        bar.append(self.new_card_button())
        bar.append(button("image cards…", lambda: self.go("images"), "boxes over a diagram's labels become cards"))
        left.append(bar)
        self.cb_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.cb_list.connect("row-selected", lambda _lb, row: row and self.show_card(row.card))
        left.append(scrolled(self.cb_list))
        paned.set_start_child(left)
        self.cb_detail = vbox(10)
        self.cb_detail.add_css_class("panel2")
        self.cb_detail.append(label("pick a card", "dim"))
        paned.set_end_child(scrolled(self.cb_detail))
        self.cb_all = []
        return paned

    def new_card_button(self):
        mb = Gtk.MenuButton(label="+ card", tooltip_text="write a card into a topic file")
        self.nc_button = mb
        pop = Gtk.Popover()
        b = padded(vbox(6))
        self.nc_subject = Gtk.DropDown.new_from_strings(["…"])
        self.nc_subject.connect("notify::selected", lambda *_: self.fill_topics(self.nc_subject, self.nc_topic))
        self.nc_topic = topic_dropdown()
        kinds = [("basic", "::", "question"), ("both ways", ":::", "word"), ("typed answer", "::=", "word"), ("explain", "::?", "question")]
        kind = Gtk.DropDown.new_from_strings([k[0] for k in kinds])
        kind.set_tooltip_text("both ways: also asked from the back · typed: you write it, spelling counts · explain: Claude marks your words")
        self.nc_front = Gtk.Entry(placeholder_text="front: the question", width_chars=44)
        back = Gtk.Entry(placeholder_text="back: the answer ($x^2$ for maths), Enter adds")

        def add(*_):
            where = self.where_of(self.nc_subject, self.nc_topic)
            f, k = self.nc_front.get_text().strip(), back.get_text().strip()
            if not where or "/" not in where or not f or not k:
                return self.say("a topic, a front and a back")
            p = subprocess.run([LEARN, "add", where, f"{f} {kinds[kind.get_selected()][1]} {k}"], capture_output=True, text=True)
            if p.returncode:
                return self.say(p.stderr.strip()[:200])
            self.say(f"added to {self.name_of(where)}: the next one, or Esc")
            self.nc_front.set_text("")
            back.set_text("")
            self.nc_front.grab_focus()
            self.load_cards()

        self.nc_front.connect("activate", lambda *_: back.grab_focus())
        back.connect("activate", add)
        for w in (self.nc_subject, self.nc_topic, kind, self.nc_front, back, button("add", add, None, "go")):
            b.append(w)
        pop.set_child(b)
        pop.connect("show", lambda *_: self.nc_front.grab_focus())
        mb.set_popover(pop)
        return mb

    def new_card(self, where=None):
        """Open the + card form, for a topic."""
        if where:
            self.set_where(where, self.nc_subject, self.nc_topic)
        GLib.timeout_add(250, lambda: (self.nc_button.popup(), False)[1])  # once the page shows

    def load_cards(self):
        self.topics = learn_json("topics") or {}
        set_strings(self.nc_subject, list(self.topics))
        self.fill_topics(self.nc_subject, self.nc_topic)

        def done(d):
            self.cb_all = d or []
            set_strings(self.cb_subject, ["all subjects"] + sorted({c["subject"] for c in self.cb_all}))
            self.fill_cards()

        json_async(["cards"], done)

    def fill_cards(self):
        q = fold(self.cb_q.get_text())
        f = ["all", "due", "new", "leeches", "suspended", "explain", "typed", "image"][self.cb_filter.get_selected()]
        subj = picked(self.cb_subject)
        now = time.time()
        sel = []
        for c in self.cb_all:
            if subj and subj != "all subjects" and c["subject"] != subj:
                continue
            if f == "due" and not (c["due"] and c["due"] <= now and not c["susp"]):
                continue
            if f == "new" and c["reps"]:
                continue
            if f == "leeches" and c["lapses"] < 4:
                continue
            if f == "suspended" and not c["susp"]:
                continue
            if f in ("explain", "typed", "image") and c["kind"] != f:
                continue
            if q and q not in fold(c["front"] + c["back"] + c["topic"]):
                continue
            sel.append(c)
        self.cb_count.set_text(f"{len(sel)} of {len(self.cb_all)} cards" + (" (first 400 shown)" if len(sel) > 400 else ""))
        clear(self.cb_list)
        for c in sel[:400]:
            row = Gtk.ListBoxRow()
            row.card = c
            b = hbox(8)
            if c["susp"]:
                b.append(pill("off"))
            elif not c["reps"]:
                b.append(pill("new", "acc"))
            elif c["due"] <= now:
                b.append(pill("due", "warn"))
            else:
                b.append(pill(time.strftime("%d.%m", time.localtime(c["due"]))))
            if c["lapses"] >= 4:
                b.append(pill("leech", "down"))
            info = vbox(0, hexpand=True)
            info.append(ell(label(c["pfront"] if c["kind"] != "image" else "[image] " + c["back"])))
            info.append(ell(label(f"{c['subject']} › {c['topic']}  ·  {c['kind']}", "dim")))
            b.append(info)
            row.set_child(b)
            self.cb_list.append(row)
            if c["id"] == self.cb_shown:
                self.cb_list.select_row(row)  # its details again, as they are now

    cb_shown = None

    def show_card(self, c):
        self.cb_shown = c["id"]
        clear(self.cb_detail)
        self.cb_detail.append(label(f"{c['subject'].upper()} › {c['topic']}" + (f" › {c['section']}" if c["section"] else ""), "crumb"))
        self.cb_detail.append(label(c["pfront"] if c["kind"] != "image" else "image card", "front", wrap=True))
        self.cb_detail.append(Gtk.Separator())
        self.cb_detail.append(label(c["pback"], "answer", wrap=True))
        facts = [f"kind {c['kind']}", f"reviews {c['reps']}", f"forgotten {c['lapses']}×"]
        if c["stab"]:
            facts.append(f"stability {c['stab']} d")
        if c["due"]:
            facts.append("due " + time.strftime("%d.%m.%Y %H:%M", time.localtime(c["due"])))
        self.cb_detail.append(label("  ·  ".join(facts), "dim", wrap=True))
        bar = hbox(6)
        bar.append(button("edit", lambda: edit_file(c["file"], c["line"]), "its line in the topic file"))
        bar.append(button("unsuspend" if c["susp"] else "suspend", lambda: self.run_then(["unsuspend" if c["susp"] else "suspend", c["id"]], self.load_cards),
                          "set aside: it stays out of reviews"))
        bar.append(button("review its topic", lambda: self.start_review(f"{c['subject']}/{c['topic']}"), None))
        if c["lapses"] >= 4:
            bar.append(button("fix leeches", lambda: term("leeches", "fix"), "Claude rewrites the cards that keep failing"))
        self.cb_detail.append(bar)

    # -------------------------------------------------------------- grades --
    def page_grades(self):
        box = vbox(10)
        self.gr_tiles = Gtk.Box(spacing=10, homogeneous=True)
        box.append(self.gr_tiles)
        cols = Gtk.Box(spacing=14, vexpand=True)
        self.gr_list = vbox(6)
        cols.append(scrolled(self.gr_list, hexpand=True))
        side = vbox(8)
        side.set_size_request(340, -1)
        add = vbox(6)
        add.add_css_class("panel2")
        add.append(section("add a mark"))
        self.gr_subject = Gtk.DropDown.new_from_strings(["…"])
        self.gr_grade = Gtk.DropDown.new_from_strings(["1 Sehr gut", "2 Gut", "3 Befriedigend", "4 Genügend", "5 Nicht genügend"])
        self.gr_what = Gtk.Entry(placeholder_text="what: SA 1, Test, Mitarbeit, Referat…")
        wrow = hbox(6)
        wrow.append(label("counts", "dim"))
        self.gr_weight = Gtk.SpinButton.new_with_range(0.5, 5, 0.5)
        self.gr_weight.set_value(1)
        wrow.append(self.gr_weight)
        wrow.append(label("× (a Schularbeit: 2)", "dim"))
        for w in (self.gr_subject, self.gr_grade, self.gr_what, wrow):
            add.append(w)
        add.append(button("add", self.add_mark, None, "go"))
        side.append(add)
        need = vbox(6)
        need.add_css_class("panel2")
        need.append(section("what does the next one need?"))
        self.gr_nsubject = Gtk.DropDown.new_from_strings(["…"])
        self.gr_target = Gtk.DropDown.new_from_strings(["for a 1 (Ø ≤ 1.5)", "for a 2 (Ø ≤ 2.5)", "for a 3 (Ø ≤ 3.5)", "for a 4 (Ø ≤ 4.5)"])
        self.gr_target.set_selected(1)
        nrow = hbox(6)
        nrow.append(label("it counts", "dim"))
        self.gr_nweight = Gtk.SpinButton.new_with_range(0.5, 5, 0.5)
        self.gr_nweight.set_value(2)
        nrow.append(self.gr_nweight)
        nrow.append(label("×", "dim"))
        self.gr_need = label("", "title", wrap=True)
        self.gr_nsubject.connect("notify::selected", lambda *_: self.calc_need())
        self.gr_target.connect("notify::selected", lambda *_: self.calc_need())
        self.gr_nweight.connect("value-changed", lambda *_: self.calc_need())
        for w in (self.gr_nsubject, self.gr_target, nrow, self.gr_need):
            need.append(w)
        side.append(need)
        cols.append(side)
        box.append(cols)
        return box

    def load_grades(self):
        d = learn_json("marks") or {"marks": {}, "subjects": []}
        self.marks = d["marks"]
        set_strings(self.gr_subject, d["subjects"])
        set_strings(self.gr_nsubject, list(self.marks) or ["(no marks yet)"])
        clear(self.gr_tiles)
        avgs = [m["avg"] for m in self.marks.values() if m["avg"]]
        self.gr_tiles.append(tile("average", f"{sum(avgs) / len(avgs):.2f}" if avgs else "–", f"over {len(avgs)} subjects"))
        ranked = sorted((kv for kv in self.marks.items() if kv[1]["avg"]), key=lambda kv: kv[1]["avg"])
        self.gr_tiles.append(tile("best", ranked[0][0] if ranked else "–", f"Ø {ranked[0][1]['avg']:.2f}" if ranked else "", "up"))
        self.gr_tiles.append(tile("needs work", ranked[-1][0] if ranked else "–", f"Ø {ranked[-1][1]['avg']:.2f}" if ranked else "",
                                  "down" if ranked and ranked[-1][1]["avg"] >= 3.5 else "warn"))
        self.gr_tiles.append(tile("marks", str(sum(len(m["entries"]) for m in self.marks.values())), "entered"))
        clear(self.gr_list)
        if not self.marks:
            self.gr_list.append(label("No marks yet. Add your Schularbeiten and tests on the right: the average per subject, "
                                      "and what the next one needs.", "dim", wrap=True))
        for s_, m in sorted(self.marks.items(), key=lambda kv: -(kv[1]["avg"] or 0)):
            row = vbox(6)
            row.add_css_class("planrow")
            h = hbox(8)
            avg = m["avg"] or 0
            h.append(label(s_, "b", hexpand=True))
            h.append(pill(f"Ø {avg:.2f}", "up" if avg < 2.5 else "warn" if avg < 3.5 else "down"))
            row.append(h)
            es = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=12, column_spacing=6, row_spacing=6)
            for i, e in enumerate(m["entries"], 1):
                t = f"{e['grade']}" + (f" ×{e['weight']:g}" if e.get("weight", 1) != 1 else "") + (f"  {e.get('what')}" if e.get("what") else "")
                es.append(menu_button(t, time.strftime("entered %d.%m.%Y", time.localtime(e["t"])), [
                    ("remove this mark", lambda s_=s_, i=i: self.run_then(["marks", "rm", s_, str(i)], self.load_grades), None)]))
            row.append(es)
            self.gr_list.append(row)
        self.calc_need()

    def add_mark(self):
        s_ = picked(self.gr_subject)
        if not s_:
            return
        self.run_then(["marks", "add", s_, str(self.gr_grade.get_selected() + 1), self.gr_what.get_text().strip(),
                       f"{self.gr_weight.get_value():g}"], self.load_grades)
        self.gr_what.set_text("")

    def calc_need(self):
        s_ = picked(self.gr_nsubject)
        if not s_ or s_ not in self.marks:
            return self.gr_need.set_text("")
        m = self.marks[s_]
        target = [1.5, 2.5, 3.5, 4.5][self.gr_target.get_selected()]
        w = self.gr_nweight.get_value()
        total = sum(e["grade"] * e.get("weight", 1) for e in m["entries"])
        n = (target * (m["weight"] + w) - total) / w
        self.gr_need.set_text(f"a {int(n + 1e-9)} or better" if 1 - 1e-9 <= n < 5 else "safe, even with a 5" if n >= 5 else "not with one mark")

    # ------------------------------------------------------------- library --
    def page_library(self):
        box = vbox(8)
        top = hbox(6)
        self.lb_q = Gtk.SearchEntry(placeholder_text="search", hexpand=True)
        self.lb_q.connect("search-changed", lambda *_: self.fill_library())
        top.append(self.lb_q)
        self.lb_kind = Gtk.DropDown.new_from_strings(["everything", "sheets", "exams", "essays", "blurts", "notes", "resources", "coach"])
        self.lb_kind.connect("notify::selected", lambda *_: self.fill_library())
        top.append(self.lb_kind)
        self.lb_subject = Gtk.DropDown.new_from_strings(["all subjects"])
        self.lb_subject._items = ["all subjects"]
        self.lb_subject.connect("notify::selected", lambda *_: self.fill_library())
        top.append(self.lb_subject)
        top.append(button("open the folder", lambda: subprocess.Popen(["xdg-open", ROOT], start_new_session=True), ROOT))
        box.append(top)
        self.lb_list = vbox(4)
        box.append(scrolled(self.lb_list))
        self.lb_all = []
        return box

    def load_library(self):
        def done(d):
            self.lb_all = d or []
            set_strings(self.lb_subject, ["all subjects"] + sorted({e["subject"] for e in self.lb_all if e["subject"]}))
            self.fill_library()

        json_async(["library"], done)

    def fill_library(self):
        q = fold(self.lb_q.get_text())
        k = ["everything", "sheets", "exams", "essays", "blurts", "notes", "resources", "coach"][self.lb_kind.get_selected()]
        subj = picked(self.lb_subject)
        clear(self.lb_list)
        n = 0
        for e in self.lb_all:
            if k != "everything" and e["kind"] != k:
                continue
            if subj and subj != "all subjects" and e["subject"] != subj:
                continue
            if q and q not in fold(e["name"] + e["subject"]):
                continue
            n += 1
            if n > 300:
                break
            row = hbox(8)
            row.add_css_class("planrow")
            row.append(pill(e["kind"], {"exams": "down", "sheets": "acc", "essays": "warn"}.get(e["kind"], "")))
            info = vbox(0, hexpand=True)
            info.append(ell(label(os.path.splitext(e["name"])[0]), 80))
            info.append(label("  ·  ".join(x for x in (e["subject"], ago(e["t"])) if x), "dim"))
            row.append(info)
            path = e["path"]
            if path.endswith(".pdf"):
                row.append(button("open", lambda p=path: subprocess.Popen(["xdg-open", p], start_new_session=True), "the PDF"))
            else:
                row.append(button("open", lambda p=path: edit_file(p), "in the editor"))
            self.lb_list.append(row)
        if not n:
            self.lb_list.append(label("nothing matches" if self.lb_all else "nothing yet: sheets, mock exams, essays and blurts land here", "dim"))

    # --------------------------------------------------------------- stats --
    def page_stats(self):
        outer = vbox(12)
        self.st_tiles = Gtk.Box(spacing=10, homogeneous=True)
        outer.append(self.st_tiles)
        grid = Gtk.Grid(column_spacing=14, row_spacing=14, column_homogeneous=True)
        self.st_data = {}

        def panel(title, child, col, row, width=1):
            b = vbox(4)
            b.add_css_class("panel2")
            b.append(section(title))
            b.append(child)
            grid.attach(b, col, row, width, 1)

        self.st_hist = chart(600, 150, self.draw_history)
        panel("reviews per day, 90 days  ·  line: remembered %", self.st_hist, 0, 0, 2)
        self.st_heat = chart(300, 110, lambda cr, w, h: draw_heat(cr, w, h, self.st_data.get("heat") or [0] * 182))
        panel("half a year", self.st_heat, 0, 1)
        self.st_subj = chart(300, 80, lambda cr, w, h: draw_hbars(cr, w, h, self.st_data.get("mastery") or []))
        panel("mastery per subject", self.st_subj, 0, 2)
        self.st_time = chart(300, 80, lambda cr, w, h: draw_hbars(cr, w, h, self.st_data.get("time") or [],
                                                                    max([v for _k, v in self.st_data.get("time") or []] or [1]), "m", False))
        panel("minutes per subject, this week", self.st_time, 1, 1)
        self.st_cal = chart(300, 110, lambda cr, w, h: draw_bars(cr, w, h, self.st_data["cal"], ["unsure", "fairly", "sure"], "acc", lambda v: f"{v}%")
                            if any(self.st_data.get("cal") or []) else text_at(cr, 4, 16, "say how sure you are before the answer (j k l): it shows here", 11))
        panel("how sure → how often right", self.st_cal, 1, 2)
        self.st_hours = chart(300, 110, self.draw_hours)
        panel("when you remember best (60 days)", self.st_hours, 0, 3)
        err_box = vbox(6)
        add = hbox(6)
        self.err_entry = Gtk.Entry(placeholder_text="what went wrong (e.g. forgot the minus in the quotient rule)", hexpand=True)
        self.err_entry.connect("activate", lambda *_: self.add_error())
        add.append(self.err_entry)
        self.err_subject = Gtk.DropDown.new_from_strings(["no subject"])
        add.append(self.err_subject)
        self.err_why = Gtk.DropDown.new_from_strings(["concept", "memory", "careless", "method", "time"])
        add.append(self.err_why)
        add.append(button("log it", self.add_error, "into the error log; the weekly review and the sheets use it"))
        err_box.append(add)
        self.err_list = vbox(3)
        err_box.append(self.err_list)
        panel("error log, 30 days", err_box, 0, 4, 2)
        lint_box = vbox(3)
        lint_box.append(label("cards written so they are hard to learn", "dim"))
        self.st_lint = vbox(3)
        lint_box.append(self.st_lint)
        lh = hbox(6)
        self.st_fix = button("fix with Claude", lambda: term("lint", "fix"), "Claude rewrites each (you confirm)")
        lh.append(self.st_fix)
        lh.append(button("fit scheduler", lambda: term("optimize"), "fit the spacing to how you forget (after about 1000 reviews)"))
        lh.append(button("Anki export", lambda: self.bg(["export"], "exporting…"), os.path.join(ROOT, "anki-export.txt")))
        lint_box.append(lh)
        panel("card check", lint_box, 0, 5, 2)
        self.st_drills = vbox(3)
        panel("drills · best", self.st_drills, 1, 3)
        outer.append(grid)
        outer.append(section("achievements"))
        self.st_ach = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=6, min_children_per_line=3,
                                  homogeneous=True, column_spacing=8, row_spacing=8)
        outer.append(self.st_ach)
        return scrolled(outer)

    def draw_hours(self, cr, w, h):
        hours = self.st_data.get("hours") or []
        if sum(x["n"] for x in hours) < 30:
            return text_at(cr, 4, 16, "after about 30 reviews of older cards it shows here", 11)
        draw_bars(cr, w, h, [x["ok"] or 0 for x in hours], [f"{x['h']}h" for x in hours], "acc", lambda v: f"{v}%")

    def draw_history(self, cr, w, h):
        days = self.st_data.get("days") or []
        if not days:
            return text_at(cr, 4, 16, "no reviews yet", 11)
        draw_bars(cr, w, h, [d["n"] for d in days], [d["day"][8:10] + "." + d["day"][5:7] for d in days], "acc", str,
                  [d["ret"] for d in days])

    def load_stats(self):
        def done(d):
            if not d:
                return
            subj = sorted(((s_, round(sum(v) / len(v))) for s_, v in d["subjects"].items() if v), key=lambda x: -x[1])
            cal = d["confidence"]
            self.st_data = {"days": d["days"], "mastery": subj, "time": sorted(d["week"].items(), key=lambda kv: -kv[1])[:8],
                            "cal": [(cal.get(k) or {}).get("ok") or 0 for k in ("1", "2", "3")], "hours": d.get("hours") or [], "heat": d.get("heat")}
            self.st_subj.set_content_height(max(50, 26 * len(subj)))
            self.st_time.set_content_height(max(50, 26 * len(self.st_data["time"])))
            for da in (self.st_hist, self.st_heat, self.st_subj, self.st_time, self.st_cal, self.st_hours):
                da.queue_draw()
            total = sum(x["n"] for x in d["days"])
            rets = [x["ret"] for x in d["days"][-30:] if x["ret"] is not None]
            clear(self.st_tiles)
            self.st_tiles.append(tile("reviews", str(total), "in 90 days"))
            self.st_tiles.append(tile("per day", f"{total / 90:.1f}", "average"))
            self.st_tiles.append(tile("remembered", f"{round(sum(rets) / len(rets))}%" if rets else "–", "last 30 days"))
            self.st_tiles.append(tile("minutes", str(sum(x["min"] for x in d["days"])), "on cards, 90 days"))
            got = sum(a["got"] for a in d["achievements"])
            self.st_tiles.append(tile("badges", f"{got}/{len(d['achievements'])}", "achievements", "acc"))
            clear(self.st_drills)
            for k, v in (d.get("drills") or {}).items():
                r = hbox(8)
                r.append(label({"mental-math": "maths · basic"}.get(k, k.replace("mental-", "maths · ").replace("market-making", "market making (P&L)")), hexpand=True))
                r.append(pill(str(v["best"]), "acc"))
                r.append(label(f"last {v['last']} · {v['runs']}×", "dim"))
                self.st_drills.append(r)
            if not d.get("drills"):
                self.st_drills.append(label("none yet: Today › practice", "dim"))
            while (c := self.st_ach.get_first_child()) is not None:
                self.st_ach.remove(c)
            for a in d["achievements"]:
                b = vbox(2)
                b.add_css_class("ach")
                b.add_css_class("got" if a["got"] else "locked")
                b.append(label(("★ " if a["got"] else "☆ ") + a["name"], "b"))
                b.append(label(a["how"], "dim", wrap=True))
                self.st_ach.append(b)

        json_async(["history", "90"], done)

        def lint_done(items):
            clear(self.st_lint)
            self.st_fix.set_visible(bool(items))
            for it in (items or [])[:8]:
                r = hbox(8)
                info = vbox(0, hexpand=True)
                info.append(ell(label(it["front"], "b"), 40))
                info.append(label(it["why"], "warn", wrap=True))
                r.append(info)
                r.append(button("edit", lambda it=it: edit_file(it["file"], it["line"]), f"{it['subject']}/{it['topic']}"))
                self.st_lint.append(r)
            if items and len(items) > 8:
                self.st_lint.append(label(f"and {len(items) - 8} more (learn lint)", "dim"))
            if not items:
                self.st_lint.append(label("the cards look fine", "dim"))

        json_async(["lint"], lint_done)
        set_strings(self.err_subject, ["no subject"] + list(learn_json("topics") or {}))
        clear(self.err_list)
        errs = learn_json("errors", "30") or []
        if not errs:
            self.err_list.append(label("none logged: blurts, sheets and drills add theirs by themselves", "dim"))
        for e in errs:
            row = hbox(8)
            row.append(label(time.strftime("%a %d.%m", time.localtime(e["t"])), "dim"))
            row.append(pill(e.get("why") or "?", {"concept": "down", "careless": "warn", "memory": "acc"}.get(e.get("why"), "")))
            row.append(label(e["what"], wrap=True, hexpand=True))
            row.append(label(f"{e.get('subject', '')}/{e.get('topic', '')}".strip("/"), "dim"))
            self.err_list.append(row)

    def add_error(self):
        what = self.err_entry.get_text().strip()
        if what:
            why = ["concept", "memory", "careless", "method", "time"][self.err_why.get_selected()]
            subj = picked(self.err_subject)
            subprocess.run([LEARN, "err", what, why] + ([subj] if subj and subj != "no subject" else []), capture_output=True)
            self.err_entry.set_text("")
            self.load_stats()


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="hub.learn", flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)

    def do_command_line(self, cl):
        """learn app [page]: also in a window that is open already (a second start hands its page over)."""
        page = (cl.get_arguments()[1:] or [None])[0]
        win = self.get_active_window()
        if win is None:
            reload_css()
            load_app_css()
            win = Window(self, page or "today")
        elif page:
            win.go(page)
        win.present()
        return 0


if __name__ == "__main__":
    sys.exit(App().run(sys.argv))
