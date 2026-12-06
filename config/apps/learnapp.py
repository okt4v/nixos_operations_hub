#!/usr/bin/env python3
"""learn-app: the study window (GTK 4), over the `learn` command (config/learn).

A sidebar of pages (Ctrl+1…0):
- Today: tiles (streak, cards, level, today, memory, Matura), the plan, the focus ring, tests, weak spots,
  half a year of activity, the week ahead.
- Review: the card, how sure you are (j k l), the grade buttons with the pause each would give.
- Write: blurt, Feynman, essay (marked by Claude).
- Tutor: a chat (Socratic, explain, or quiz).
- Images: boxes over a diagram become cards.
- Topics: mastery per subject and topic, the tools a click away.
- Cards: search, filter, suspend.
- Grades: school marks, averages, what the next one needs.
- Library: sheets, exams, essays, notes.
- Stats: charts, calibration, drills, achievements, the error log.

It only runs `learn ...` and shows what comes back (`learn json ...`); what needs a terminal (an editor, a
drill) opens in kitty. Colours and fonts come from the palette (hubgtk). Escape closes (not while you write).
"""

import json
import math
import os
import shutil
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
PAGE = sys.argv[1] if len(sys.argv) > 1 else "today"  # learn app <page>
OCC_NEXT = os.path.expanduser("~/.cache/learn/occlude-next.json")  # learn occlude <image> hands it over
ROOT = os.path.expanduser(os.environ.get("LEARN_DIR", "~/doc/learn"))
PAGES = [("today", "⌂", "Today"), ("review", "◆", "Review"), ("write", "✎", "Write"), ("tutor", "◐", "Tutor"),
         ("images", "▦", "Images"), ("topics", "☰", "Topics"), ("cards", "⌕", "Cards"), ("grades", "✓", "Grades"),
         ("library", "▤", "Library"), ("stats", "▲", "Stats"), ("books", "▣", "Books")]
KINDS = {"review": "acc", "test": "down", "recheck": "warn", "weak": "warn", "unclear": "warn", "matura": "acc",
         "new": "", "mixed": "acc", "code": "", "quant": "", "class": "up", "cram": "down"}
LANGS = ("latein", "franzoesisch", "englisch")  # translate and vocab
CLS_NEXT = {"": ("now", "·", "not taught yet: click when class starts it"), "now": ("done", "now", "in class now: click when class moves on"),
            "done": ("off", "✓", "taught in class: click to unmark")}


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


def edit_file(path, line=1):
    subprocess.Popen(["kitty", "--class", "hub.learn.term", os.environ.get("EDITOR", "nvim"), f"+{line}", path],
                     start_new_session=True)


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


def set_strings(dd, items):
    """A dropdown's choices, replaced only when they changed (the selection stays otherwise)."""
    if getattr(dd, "_items", None) != list(items):
        dd._items = list(items)
        dd.set_model(Gtk.StringList.new(list(items)))
        return True
    return False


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
    d = time.time() - t
    return "today" if d < 86400 else f"{int(d // 86400)}d ago" if d < 30 * 86400 else time.strftime("%d.%m.%y", time.localtime(t))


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
    .side row:selected label {{ color: {p['acc']}; }}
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
    progressbar trough {{ background: {line}; min-height: 6px; border-radius: 3px; }}
    progressbar progress {{ background: {p['acc']}; min-height: 6px; border-radius: 3px; }}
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
    for row, name in ((0, "Mo"), (2, "Mi"), (4, "Fr"), (6, "So")):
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
            text_at(cr, 5 + i * bw + bw / 2, h - 3, labels[i], 9, "mute", False, "center")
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
    def __init__(self, app):
        super().__init__(application=app, title="Learn", default_width=1240, default_height=820)
        self.topics = {}
        self.card = None
        self.conf = None
        self.suggested = None
        self.t0 = time.time()
        self.where = ""
        self.cram = False
        self.session = {"done": 0, "good": 0, "t0": time.time()}
        self.chat_sid = None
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
        side.append(label("school · code · quant", "brandsub"))
        self.nav = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        for i, (pid, glyph, name) in enumerate(PAGES):
            row = Gtk.ListBoxRow()
            row.pid = pid
            b = hbox(10)
            b.append(label(glyph, "glyph"))
            b.append(label(name, hexpand=True))
            b.append(label(f"^{(i + 1) % 10}" if i < 10 else "", "navkey"))
            row.set_child(b)
            self.nav.append(row)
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
        for pid, _g, _n in PAGES:
            self.stack.add_named(builders[pid](), pid)

        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_key)
        self.add_controller(keys)
        self.go(PAGE if PAGE in [p[0] for p in PAGES] else "today")
        GLib.timeout_add_seconds(15, self.tick)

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
        for i, (p_, _g, _n) in enumerate(PAGES):
            if p_ == pid:
                self.nav.select_row(self.nav.get_row_at_index(i))

    def on_nav(self, _lb, row):
        if not row:
            return
        pid = row.pid
        self.stack.set_visible_child_name(pid)
        self.head_box.set_visible(pid != "books")  # the Books page has its own bar: the page gets the room
        self.title.set_text(dict((p, n) for p, _g, n in PAGES)[pid])
        self.subtitle.set_text({"today": time.strftime("%A, %d %B"), "review": "Space shows the answer · j k l first: how sure",
                                "write": "write from memory, Claude checks", "tutor": "ask, be asked",
                                "images": "boxes over labels become cards", "topics": "how well you know each topic",
                                "cards": "every card, searchable", "grades": "your marks and what the next one needs",
                                "library": "everything you made", "stats": "how it is going",
                                "books": "your school books: draw, ask Claude, synced with digi4school"}[pid])
        {"today": self.load_today, "review": self.next_card, "write": self.load_pickers, "tutor": self.load_pickers,
         "images": self.load_images, "topics": self.load_topics, "cards": self.load_cards, "grades": self.load_grades,
         "library": self.load_library, "stats": self.load_stats, "books": self.load_books}[pid]()

    def tick(self):
        if self.stack.get_visible_child_name() == "today":
            json_async(["dashboard"], self.fill_today)
        return True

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
            self.close()
            return True
        page = self.stack.get_visible_child_name()
        if page == "review":
            return self.review_key(kv, state)
        if page == "tutor" and kv == Gdk.KEY_Return and ctrl:
            self.send_chat()
            return True
        return False

    def run_then(self, args, then=None):
        p = subprocess.run([LEARN, *args], capture_output=True, text=True)
        if p.returncode != 0:
            self.say((p.stderr or p.stdout).strip()[:200])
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
        t = learn_json("topics") or {}
        self.topics = t
        if set_strings(self.w_subject, list(t)):
            self.fill_topics(self.w_subject, self.w_topic)
        if set_strings(self.c_subject, list(t)):
            self.fill_topics(self.c_subject, self.c_topic, True)

    def fill_topics(self, sub, top, allow_none=False):
        s_ = picked(sub)
        if s_ and s_ in self.topics:
            names = [r["slug"] for r in self.topics[s_]]
            set_strings(top, (["(whole subject)"] if allow_none else []) + (names or ["(no topics)"]))

    def where_of(self, sub, top):
        s_, t_ = picked(sub), picked(top)
        if not s_:
            return None
        return s_ if not t_ or t_.startswith("(") else f"{s_}/{t_}"

    # --------------------------------------------------------------- today --
    def page_today(self):
        outer = vbox(12)
        self.t_tiles = Gtk.Box(spacing=10, homogeneous=True)
        outer.append(self.t_tiles)
        cols = Gtk.Box(spacing=14, vexpand=True)
        left = vbox(8, hexpand=True)
        left.append(section("today's plan"))
        self.t_plan = vbox(6)
        left.append(self.t_plan)
        bar = hbox(6)
        bar.append(button("▶  start next block", lambda: self.start(None), "a focus block with its activity: cards here, the rest in a terminal", "go big"))
        bar.append(button("plan again", lambda: self.run_then(["plan", "redo"], self.load_today), "make today's plan anew (done blocks stay)"))
        bar.append(self.lesson_button())
        menu = Gtk.MenuButton(label="practice", tooltip_text="drills: mental maths, market making, interview questions, forms, today's market move")
        pop = Gtk.Popover()
        pv = vbox(3)
        for text, args, tip in (("mental maths · 120 s", ("drill", "math"), "like zetamac"),
                                ("decimals", ("drill", "math", "decimals"), None), ("fractions", ("drill", "math", "fractions"), "answer as 7/12"),
                                ("percent", ("drill", "math", "percent"), None),
                                ("80 in 8", ("drill", "math", "80in8"), "80 mixed questions in 8 minutes, like trading firms' tests"),
                                ("market making", ("drill", "mm"), "quote on the sum of hidden cards; an informed trader hits bad quotes"),
                                ("probability", ("drill", "prob"), "quant interview style, marked by Claude"),
                                ("expected value", ("drill", "ev"), None), ("brainteaser", ("drill", "brain"), None),
                                ("Fermi estimate", ("drill", "fermi"), None),
                                ("French forms", ("drill", "conj", "fr"), "conjugations to type"), ("Latin forms", ("drill", "conj", "la"), None),
                                ("translate Latin", ("translate", "latein"), "a Matura-style passage into German, marked per sense unit"),
                                ("translate into French", ("translate", "franzoesisch"), "six sentences, each a grammar trap"),
                                ("translate into English", ("translate", "englisch"), None),
                                ("today's market move", ("move",), "explain the biggest move on your watchlist; Claude checks the news"),
                                ("Blind 75", ("dsa",), "coding problems: solved and next")):
            pv.append(button(text, lambda a=args: (pop.popdown(), term(*a)), tip))
        pop.set_child(pv)
        menu.set_popover(pop)
        bar.append(menu)
        bar.append(button("coach", lambda: term("coach"), "two weeks of logs: patterns, next week's changes, new settings (Claude)"))
        bar.append(button("settings", lambda: term("conf"), "learn.conf: daily goal, block length, new cards a day, Matura date, server"))
        left.append(bar)
        cols.append(left)

        right = vbox(10)
        right.set_size_request(290, -1)
        ring_box = vbox(4)
        ring_box.add_css_class("panel2")
        ring_box.append(section("focus"))
        self.t_ring = chart(200, 160, self.draw_focus)
        ring_box.append(self.t_ring)
        rb = Gtk.Box(spacing=6, homogeneous=True)
        rb.append(button("25 min", lambda: self.focus(25), "a focus block: notifications held, sites blocked, time logged"))
        rb.append(button("50 min", lambda: self.focus(50), None))
        rb.append(button("stop", lambda: (subprocess.run(["focus", "stop"], capture_output=True), self.load_today()), None))
        ring_box.append(rb)
        right.append(ring_box)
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
        wb = vbox(4)
        wb.add_css_class("panel2")
        wb.append(section("weakest"))
        self.t_weak = vbox(4)
        wb.append(self.t_weak)
        right.append(wb)
        cols.append(right)
        outer.append(cols)

        bottom = Gtk.Box(spacing=14)
        hb = vbox(4, hexpand=True)
        hb.add_css_class("panel2")
        hb.append(section("half a year"))
        self.t_heat = chart(520, 110, lambda cr, w, h: draw_heat(cr, w, h, self.dash.get("heat") or [0] * 182))
        hb.append(self.t_heat)
        bottom.append(hb)
        fb = vbox(4)
        fb.add_css_class("panel2")
        fb.set_size_request(290, -1)
        fb.append(section("reviews ahead"))
        days = ["now"] + [time.strftime("%a", time.localtime(time.time() + i * 86400)) for i in range(1, 7)]
        self.t_fc = chart(300, 110, lambda cr, w, h: draw_bars(cr, w, h, self.dash.get("forecast") or [0] * 7, days))
        fb.append(self.t_fc)
        bottom.append(fb)
        outer.append(bottom)
        return scrolled(outer)

    def draw_focus(self, cr, w, h):
        left = self.dash.get("focus") or 0
        block = self.dash.get("block") or 25
        if left > 0:
            draw_ring(cr, w, h, left / max(block, left), f"{int(left)}:{int((left % 1) * 60):02d}", "focus left")
        else:
            draw_ring(cr, w, h, 0, "–", "no focus block", "mute")

    def focus(self, mins):
        subprocess.Popen(["focus", str(mins), "study"], start_new_session=True)
        GLib.timeout_add(800, lambda: (self.load_today(), False)[1])

    def load_today(self):
        json_async(["dashboard"], self.fill_today)

    def fill_today(self, d):
        if not d:
            return self.say("learn did not answer (learn json dashboard)")
        self.dash = d
        clear(self.t_tiles)
        self.t_tiles.append(tile("streak", f"{d['streak']}", f"best {d['best']}" + (" · today ✓" if d["done"] else " · not yet today"),
                                 "up" if d["done"] else "warn"))
        cards = tile("cards", f"{d['due']}", f"due · {d['new']} new", "acc" if d["due"] else "up")
        self.t_tiles.append(cards)
        lv = tile("level", f"{d['level']}", f"{d['xp']} xp · {d['next'] - d['xp']} to {d['level'] + 1}")
        lv.append(Gtk.ProgressBar(fraction=(d["xp"] - d["this"]) / max(d["next"] - d["this"], 1)))
        self.t_tiles.append(lv)
        self.t_tiles.append(tile("today", f"{d['today_reviews']}", f"reviews · {d['today_min']} min on cards"))
        self.t_tiles.append(tile("memory", "–" if d["retention"] is None else f"{d['retention']}%",
                                 f"remembered · {d['mature']} of {d['learned']} long-term"))
        md = d.get("matura")
        self.t_tiles.append(tile("matura", "–" if md is None else f"{md}", "days left", "warn" if md is not None and md < 150 else ""))
        got = sum(a["got"] for a in d["achievements"])
        self.side_info.set_text(f"streak {d['streak']} · {d['due']} due\nlevel {d['level']} · {got}/{len(d['achievements'])} badges")

        clear(self.t_plan)
        for b in d["plan"]:
            row = hbox(8)
            row.add_css_class("planrow")
            st = b["state"]
            if st != "todo":
                row.add_css_class("done")
            row.append(pill("✓" if st == "done" else "–" if st == "skipped" else str(b["n"]), "up" if st == "done" else ""))
            row.append(pill(b["kind"], KINDS.get(b["kind"], "")))
            info = vbox(0, hexpand=True)
            where = f"{b['subject']}/{b['topic']}" if b["topic"] else (b["subject"] or "all subjects")
            info.append(label(where, "b", wrap=True))
            info.append(label(f"{b['min']} min · {b['why']}", "dim", wrap=True))
            row.append(info)
            if st == "todo":
                n = str(b["n"])
                row.append(button("▶", lambda n=n: self.start(n), "start this block"))
                row.append(button("skip", lambda n=n: self.run_then(["plan", "skip", n], self.load_today), "not today"))
                row.append(button("✓", lambda n=n: self.run_then(["plan", "done", n], self.load_today), "mark it done"))
                row.append(button("↑", lambda n=n: self.run_then(["plan", "up", n], self.load_today), "earlier"))
            self.t_plan.append(row)
        if not d["plan"]:
            self.t_plan.append(label("no plan: learn init, then topics and cards", "dim"))

        clear(self.t_tests)
        for t in d.get("tests") or []:
            r = hbox(8)
            r.append(pill(f"{t['days']}d", "down" if t["days"] <= 3 else "warn" if t["days"] <= 7 else ""))
            r.append(label(t["title"], hexpand=True))
            r.append(label(t["date"][8:10] + "." + t["date"][5:7] + ".", "dim"))
            self.t_tests.append(r)
        if not d.get("tests"):
            self.t_tests.append(label("no tests in the next 3 weeks", "dim"))
        clear(self.t_weak)
        for w, m in d.get("weak") or []:
            r = hbox(8)
            r.append(pill(f"{m}%", "down" if m < 50 else "warn" if m < 80 else "up"))
            r.append(label(w, hexpand=True))
            r.append(button("blurt", lambda w=w: self.goto_write(w), "write what you remember"))
            self.t_weak.append(r)
        if not d.get("weak"):
            self.t_weak.append(label("nothing measured yet", "dim"))
        for da in (self.t_ring, self.t_heat, self.t_fc):
            da.queue_draw()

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
            return self.say("all done for today: practice ▾ or plan again")
        if b["kind"] in ("review", "cram"):
            subprocess.Popen(["focus", str(b["min"]), "cards"], start_new_session=True)
            subprocess.run([LEARN, "plan", "done", str(b["n"])], capture_output=True)
            self.start_review(f"{b['subject']}/{b['topic']}" if b["topic"] else b["subject"], b["kind"] == "cram")
        else:
            term("go", str(b["n"]))
            GLib.timeout_add_seconds(3, lambda: (self.load_today(), False)[1])

    def start_review(self, where, cram=False):
        self.where, self.cram = where, cram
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
            tv.get_buffer().set_text("")
            self.lesson_files = []
            files_lb.set_text("")
            self.bg(args, f"Claude is sorting the {s_} lesson into its topic…", self.load_today)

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
        top.append(button("say", self.say_card, "read it aloud (a): languages"))
        top.append(button("edit", self.edit_card, "the card's line in its file (e)"))
        top.append(button("suspend", self.suspend_card, "set this card aside (the Cards page brings it back)"))
        box.append(top)

        face = vbox(14, vexpand=True)
        face.add_css_class("face")
        self.rv_crumb = label("", "crumb")
        face.append(self.rv_crumb)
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
        it = picked(dd)
        if it != self.where:
            self.cram = False
        self.where = "" if not it or it == "all subjects" else it
        self.session = {"done": 0, "good": 0, "t0": time.time()}
        self.next_card()

    def next_card(self):
        t = learn_json("topics") or {}
        self.topics = t
        set_strings(self.rv_where, ["all subjects"] + list(t))
        d = learn_json("next", self.where, *(["cram"] if self.cram and self.where else [])) or {}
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
        if not self.card:
            took = (time.time() - self.session["t0"]) / 60
            self.rv_crumb.set_text("")
            msg = "Nothing due right now ✓"
            if done:
                msg += f"\n\n{done} reviews, {round(100 * self.session['good'] / done)}% good, {took:.0f} min"
            self.rv_front.set_text(msg)
            for w in (self.rv_img, self.rv_typed, self.rv_say_box):
                w.set_visible(False)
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
        if not self.card or self.card["kind"] != "typed":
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
        if not self.card:
            return
        subprocess.run([LEARN, "rate", self.card["id"], str(g), str(round(time.time() - self.t0)), str(self.conf or "")])
        self.session["done"] += 1
        self.session["good"] += g >= 3
        self.next_card()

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

    def review_key(self, kv, state):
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
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, position=640, vexpand=True)
        left = vbox(8)
        top = hbox(8)
        self.w_mode = Gtk.DropDown.new_from_strings(["blurt · everything I remember", "Feynman · explain it simply",
                                                     "essay · marked like the Matura"])
        top.append(self.w_mode)
        self.w_subject = Gtk.DropDown.new_from_strings(["…"])
        self.w_subject.connect("notify::selected", lambda *_: self.fill_topics(self.w_subject, self.w_topic))
        top.append(self.w_subject)
        self.w_topic = Gtk.DropDown.new_from_strings(["…"])
        self.w_topic.set_hexpand(True)
        top.append(self.w_topic)
        self.w_time = pill("0:00")
        top.append(self.w_time)
        top.append(self.model_picker())
        left.append(top)
        self.w_task = Gtk.Entry(placeholder_text="essay only: the task (text type, topic, word count)")
        left.append(self.w_task)
        self.w_text = text_view()
        self.w_text.get_buffer().connect("changed", self.write_tick)
        left.append(scrolled(self.w_text))
        bar = hbox(8)
        bar.append(button("check it", self.check_write, "send it to Claude: gaps become cards, mistakes go into the error log", "go big"))
        bar.append(button("clear", lambda: self.w_text.get_buffer().set_text("")))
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
        s_, _, t_ = where.partition("/")
        self.go("write")
        if s_ in self.topics:
            self.w_subject.set_selected(list(self.topics).index(s_))
            self.fill_topics(self.w_subject, self.w_topic)
            slugs = [r["slug"] for r in self.topics[s_]]
            if t_ in slugs:
                self.w_topic.set_selected(slugs.index(t_))

    def check_write(self):
        where = self.where_of(self.w_subject, self.w_topic)
        text = tv_text(self.w_text).strip()
        kind = ["blurt", "feynman", "essay"][self.w_mode.get_selected()]
        if not where:
            return self.say("pick a subject and topic")
        if kind == "essay":
            where = where.split("/")[0]
            if where not in ("deutsch", "englisch", "franzoesisch"):
                return self.say("essays: deutsch, englisch or franzoesisch")
        elif "/" not in where:
            return self.say("pick a topic")
        if len(text) < 20:
            return self.say("write a bit more first")
        f = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8")
        f.write(text)
        f.close()
        self.say("Claude is reading it…")
        self.w_started = None
        clear(self.w_result)
        self.w_result.append(label("Claude is reading it…", "dim"))

        def done(ok, out, err):
            os.unlink(f.name)
            clear(self.w_result)
            try:
                r = json.loads(out)
            except ValueError:
                return self.say("the check failed: " + (err or out).strip()[:300])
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
        self.c_topic = Gtk.DropDown.new_from_strings(["…"])
        self.c_topic.set_hexpand(True)
        top.append(self.c_topic)
        self.c_mode = Gtk.DropDown.new_from_strings(["Socratic: leads me there", "explain, then check", "quiz me"])
        top.append(self.c_mode)
        top.append(self.model_picker())
        top.append(button("new chat", self.new_chat, "forget this conversation"))
        top.append(button("cards from it", self.chat_cards, "Claude turns the conversation into cards for the topic"))
        box.append(top)
        self.c_list = vbox(8)
        self.c_scroll = scrolled(self.c_list)
        box.append(self.c_scroll)
        row = hbox(8)
        self.c_entry = text_view()
        self.c_entry.set_size_request(-1, 70)
        self.c_entry.set_vexpand(False)
        self.c_entry.set_hexpand(True)
        row.append(self.c_entry)
        row.append(button("send\nCtrl+⏎", self.send_chat, None, "go big"))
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
        self.chat_sid = None
        self.chat_log = []
        clear(self.c_list)
        self.bubble("ai", "New conversation. What shall we look at?")

    def send_chat(self):
        msg = tv_text(self.c_entry).strip()
        where = self.where_of(self.c_subject, self.c_topic)
        if not msg:
            return
        if not where:
            return self.say("pick a subject first")
        self.c_entry.get_buffer().set_text("")
        self.bubble("me", msg)
        self.chat_log.append(("me", msg))
        waiting = self.bubble("ai", "…")
        mode = ["socratic", "explain", "quiz"][self.c_mode.get_selected()]
        args = ["chat", where, f"--mode={mode}"] + ([f"--session={self.chat_sid}"] if self.chat_sid else [])

        def done(ok, out, err):
            try:
                r = json.loads(out)
            except ValueError:
                waiting.set_text("(no answer: " + (err or out).strip()[:200] + ")")
                return
            self.chat_sid = r.get("session") or self.chat_sid
            waiting.set_text(r.get("text") or r.get("reply", ""))
            self.chat_log.append(("ai", r.get("reply", "")))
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
        top.append(button("open an image…", self.pick_image, "a diagram, a map, a labelled figure (copied into the subject's images/)"))
        self.im_subject = Gtk.DropDown.new_from_strings(["…"])
        self.im_subject.connect("notify::selected", lambda *_: self.fill_topics(self.im_subject, self.im_topic))
        top.append(self.im_subject)
        self.im_topic = Gtk.DropDown.new_from_strings(["…"])
        self.im_topic.set_hexpand(True)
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
        subs = list(self.topics)
        if set_strings(self.im_subject, subs):
            self.fill_topics(self.im_subject, self.im_topic)
        try:
            with open(OCC_NEXT) as f:
                nxt = json.load(f)
            os.unlink(OCC_NEXT)
            self.open_image(nxt["img"])
            s_, t_ = nxt["where"].split("/", 1)
            if s_ in subs:
                self.im_subject.set_selected(subs.index(s_))
                self.fill_topics(self.im_subject, self.im_topic)
                slugs = [r["slug"] for r in self.topics[s_]]
                if t_ in slugs:
                    self.im_topic.set_selected(slugs.index(t_))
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
        img = self.im_path
        if not os.path.realpath(img).startswith(os.path.realpath(os.path.join(ROOT, s_)) + os.sep):
            dest_dir = os.path.join(ROOT, s_, "images")
            os.makedirs(dest_dir, exist_ok=True)
            dest = os.path.join(dest_dir, os.path.basename(img))
            shutil.copy2(img, dest)
            img = dest
        p = subprocess.run([LEARN, "occlusions", img, f"{s_}/{t_}"], input=json.dumps(self.im_boxes), capture_output=True, text=True)
        if p.returncode == 0:
            self.say(f"{p.stdout.strip()} image cards -> {s_}/{t_}")
            self.im_boxes = []
            self.im_area.queue_draw()
        else:
            self.say(p.stderr.strip()[:200])

    # -------------------------------------------------------------- topics --
    def page_topics(self):
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, position=250, vexpand=True)
        left = vbox(6)
        left.append(section("subjects"))
        self.tp_subjects = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.tp_subjects.connect("row-selected", lambda _lb, row: row and self.fill_topic_list(row.sid))
        left.append(scrolled(self.tp_subjects))
        left.append(label("cards from a PDF or a photo: ⋯ on a topic", "dim", wrap=True))
        paned.set_start_child(left)
        right = vbox(8)
        head = hbox(8)
        self.tp_title = label("", "title", hexpand=True)
        head.append(self.tp_title)
        head.append(button("topic list", lambda: self.tp_sel and term("edit", self.tp_sel), "edit topics.md ([matura] marks the pool, - [>] in class now, - [x] taught)"))
        head.append(button("seed taught", lambda: self.tp_sel and self.bg(["seed", self.tp_sel, "--yes"], "Claude is writing starter cards for every taught topic without cards…", self.load_topics),
                           "starter cards from the curriculum for each topic class has reached that has no cards yet"))
        self.tp_vocab = button("vocab from…", lambda: self.tp_sel and self.vocab_from_file(self.tp_sel), "vocabulary cards from a text, a photo or a PDF (none you have already)")
        head.append(self.tp_vocab)
        head.append(button("mixed sheet", lambda: self.tp_sel and self.bg(["sheet", "mixed", self.tp_sel], "Claude is writing a mixed sheet (it opens as a PDF)…"),
                           "tasks over your recent topics, without headings"))
        head.append(button("mock Matura", lambda: self.tp_sel and term("exam", self.tp_sel), "a full mock exam as PDF; then learn exam check with photos"))
        right.append(head)
        self.tp_filter = Gtk.SearchEntry(placeholder_text="filter topics")
        self.tp_filter.connect("search-changed", lambda *_: self.tp_sel and self.fill_topic_list(self.tp_sel))
        right.append(self.tp_filter)
        self.tp_list = vbox(4)
        right.append(scrolled(self.tp_list))
        paned.set_end_child(right)
        self.tp_sel = None
        return paned

    def load_topics(self):
        self.topics = learn_json("topics") or {}
        clear(self.tp_subjects)
        pick = None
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
            if pick is None or s_ == self.tp_sel:
                pick = row
        if pick:
            self.tp_subjects.select_row(pick)

    def fill_topic_list(self, s_):
        self.tp_sel = s_
        rows = self.topics.get(s_, [])
        ms = [r["m"] for r in rows if r["m"] is not None]
        taught = sum(1 for r in rows if r.get("cls"))
        self.tp_title.set_text(f"{s_}  " + (f"· {round(sum(ms) / len(ms))}% · {len(ms)}/{len(rows)} started" if ms else f"· {len(rows)} topics")
                               + (f" · {taught} taught" if taught else ""))
        self.tp_vocab.set_visible(s_ in LANGS)
        q = fold(self.tp_filter.get_text())
        clear(self.tp_list)
        for r in rows:
            if q and q not in fold(r["slug"]):
                continue
            row = hbox(8)
            row.add_css_class("planrow")
            row.append(pill("M", "acc") if r["matura"] else pill(" "))
            nxt, glyph, tip = CLS_NEXT[r.get("cls") or ""]
            cb = button(glyph, lambda w=f"{s_}/{r['slug']}", nxt=nxt: self.run_then(["class", w, nxt], self.load_topics), tip,
                        "up" if r.get("cls") == "now" else "")
            row.append(cb)
            lb = Gtk.LevelBar(min_value=0, max_value=100, value=r["m"] or 0, valign=Gtk.Align.CENTER)
            lb.set_size_request(70, 8)
            row.append(lb)
            row.append(label("–" if r["m"] is None else f"{r['m']}%", "dim" if r["m"] is None else "down" if r["m"] < 50 else "warn" if r["m"] < 80 else "up"))
            info = vbox(0, hexpand=True)
            info.append(ell(label(r["slug"], "b"), 30))
            sub = f"{r['cards'] or 0} cards" + (f" · {r['due']} due" if r["due"] else "")
            if r.get("again"):
                sub += " · blurt again now" if r["again"] <= time.time() else " · again " + time.strftime("%d.%m", time.localtime(r["again"]))
            info.append(ell(label(sub, "dim"), 30))
            row.append(info)
            w = f"{s_}/{r['slug']}"
            first = (("cards", lambda w=w: self.start_review(w), "review its cards") if r["cards"] else
                     ("seed", lambda w=w: self.bg(["seed", w], f"Claude is writing starter cards for {w}…", self.load_topics),
                      "no cards yet: starter cards from the curriculum (check them against class)"))
            for text, cb, tip in (first,
                                  ("blurt", lambda w=w: self.goto_write(w), "write what you remember"),
                                  ("tutor", lambda w=w: self.goto_tutor(w), "chat about it")):
                row.append(button(text, cb, tip))
            more = Gtk.MenuButton(label="⋯", tooltip_text="pretest, practice sheet, resources, the topic file")
            pop = Gtk.Popover()
            pv = vbox(3)
            for text, cb in (("starter cards (curriculum)", lambda w=w: self.bg(["seed", w], f"Claude is writing starter cards for {w}…", self.load_topics)),
                             ("cram: every card, due or not", lambda w=w: self.start_review(w, True)),
                             ("pretest: guess before reading", lambda w=w: term("pretest", w)),
                             ("practice sheet (PDF)", lambda w=w: self.bg(["sheet", w], "Claude is writing the sheet (it opens as a PDF)…")),
                             ("find resources", lambda w=w: self.bg(["find", w], "Claude is searching…")),
                             ("cards from a file…", lambda w=w: self.cards_from_file(w)),
                             ("edit the topic file", lambda w=w: term("edit", w))):
                pv.append(button(text, lambda cb=cb, pop=pop: (pop.popdown(), cb())))
            pop.set_child(pv)
            more.set_popover(pop)
            row.append(more)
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
        s_, _, t_ = where.partition("/")
        self.go("tutor")
        subs = list(self.topics)
        if s_ in subs:
            self.c_subject.set_selected(subs.index(s_))
            self.fill_topics(self.c_subject, self.c_topic, True)
            items = getattr(self.c_topic, "_items", [])
            if t_ in items:
                self.c_topic.set_selected(items.index(t_))
        self.new_chat()

    def cards_from_file(self, where):
        dlg = Gtk.FileDialog(title=f"cards for {where} from… (PDF, notes, a photo)")

        def done(d, res):
            try:
                f = d.open_finish(res)
            except GLib.Error:
                return
            self.bg(["cards", f.get_path(), where], f"Claude is making cards for {where}…")

        dlg.open(self, None, done)

    # --------------------------------------------------------------- cards --
    def page_cards(self):
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, position=620, vexpand=True)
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
        self.cb_count = label("", "dim")
        left.append(self.cb_count)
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

    def load_cards(self):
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

    def show_card(self, c):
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
        bar.append(button("review its topic", lambda: (setattr(self, "where", f"{c['subject']}/{c['topic']}"), self.go("review")), None))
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
                es.append(button(t, lambda s_=s_, i=i: self.run_then(["marks", "rm", s_, str(i)], self.load_grades), "click to remove"))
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
        self.gr_need.set_text(f"a {n:.1f} or better" if 1 <= n <= 5 else "safe, even with a 5" if n > 5 else "not with one mark")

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
        top.append(button("open the folder", lambda: subprocess.Popen(["xdg-open", ROOT], start_new_session=True), ROOT))
        box.append(top)
        self.lb_list = vbox(4)
        box.append(scrolled(self.lb_list))
        self.lb_all = []
        return box

    def load_library(self):
        def done(d):
            self.lb_all = d or []
            self.fill_library()

        json_async(["library"], done)

    def fill_library(self):
        q = fold(self.lb_q.get_text())
        k = ["everything", "sheets", "exams", "essays", "blurts", "notes", "resources", "coach"][self.lb_kind.get_selected()]
        clear(self.lb_list)
        n = 0
        for e in self.lb_all:
            if k != "everything" and e["kind"] != k:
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
            info.append(label(e["name"]))
            info.append(label(f"{e['subject']}  ·  {ago(e['t'])}", "dim"))
            row.append(info)
            path = e["path"]
            if path.endswith(".pdf"):
                row.append(button("open", lambda p=path: subprocess.Popen(["xdg-open", p], start_new_session=True), "the PDF"))
            else:
                row.append(button("open", lambda p=path: edit_file(p), "in the editor"))
            self.lb_list.append(row)
        if not n:
            self.lb_list.append(label("nothing yet: sheets, mock exams, essays and blurts land here", "dim"))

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
        self.st_subj = chart(300, 80, lambda cr, w, h: draw_hbars(cr, w, h, self.st_data.get("mastery") or []))
        panel("mastery per subject", self.st_subj, 0, 1)
        self.st_time = chart(300, 80, lambda cr, w, h: draw_hbars(cr, w, h, self.st_data.get("time") or [],
                                                                    max([v for _k, v in self.st_data.get("time") or []] or [1]), "m", False))
        panel("minutes per subject, this week", self.st_time, 1, 1)
        self.st_cal = chart(300, 110, lambda cr, w, h: draw_bars(cr, w, h, self.st_data["cal"], ["unsure", "fairly", "sure"], "acc", lambda v: f"{v}%")
                            if any(self.st_data.get("cal") or []) else text_at(cr, 4, 16, "say how sure you are before the answer (j k l): it shows here", 11))
        panel("how sure → how often right", self.st_cal, 0, 2)
        self.st_drills = vbox(3)
        panel("drills · best", self.st_drills, 1, 2)
        self.st_hours = chart(300, 110, self.draw_hours)
        panel("when you remember best (60 days)", self.st_hours, 0, 3)
        lint_box = vbox(3)
        lh = hbox(6)
        lh.append(label("cards written so they are hard to learn", "dim", hexpand=True))
        lh.append(button("fix with Claude", lambda: term("lint", "fix"), "Claude rewrites each (you confirm)"))
        lint_box.append(lh)
        self.st_lint = vbox(3)
        lint_box.append(self.st_lint)
        panel("card check", lint_box, 1, 3)
        outer.append(grid)
        outer.append(section("achievements"))
        self.st_ach = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=6, min_children_per_line=3,
                                  homogeneous=True, column_spacing=8, row_spacing=8)
        outer.append(self.st_ach)
        outer.append(section("error log"))
        add = hbox(6)
        self.err_entry = Gtk.Entry(placeholder_text="what went wrong (e.g. forgot the minus in the quotient rule)", hexpand=True)
        add.append(self.err_entry)
        self.err_why = Gtk.DropDown.new_from_strings(["concept", "memory", "careless", "method", "time"])
        add.append(self.err_why)
        add.append(button("log it", self.add_error, "into the error log; the weekly review and the sheets use it"))
        add.append(button("fit scheduler", lambda: term("optimize"), "fit the spacing to how you forget (after about 1000 reviews)"))
        add.append(button("Anki export", lambda: self.bg(["export"], "exporting…"), "~/doc/learn/anki-export.txt"))
        outer.append(add)
        self.err_list = vbox(3)
        outer.append(self.err_list)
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
                            "cal": [(cal.get(k) or {}).get("ok") or 0 for k in ("1", "2", "3")], "hours": d.get("hours") or []}
            self.st_subj.set_content_height(max(50, 26 * len(subj)))
            self.st_time.set_content_height(max(50, 26 * len(self.st_data["time"])))
            for da in (self.st_hist, self.st_subj, self.st_time, self.st_cal, self.st_hours):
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
        clear(self.err_list)
        for e in learn_json("errors", "30") or []:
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
            subprocess.run([LEARN, "err", what, why], capture_output=True)
            self.err_entry.set_text("")
            self.load_stats()


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="hub.learn", flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_activate(self):
        win = self.get_active_window()
        if win is None:
            reload_css()
            load_app_css()
            win = Window(self)
        win.present()


if __name__ == "__main__":
    sys.exit(App().run(sys.argv[:1]))
