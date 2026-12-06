"""What the pages of the learn window share: running `learn`, dropdowns, small widgets, text with formulas."""

import json
import os
import subprocess
import sys
import unicodedata

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk, Pango  # noqa: E402

from hubgtk import button, label, tool, vbox  # noqa: E402

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "learn"))
from formulas import markup  # noqa: E402  (the one module of config/learn the window uses itself: text only)

LEARN = tool("learn")
SPACE = [""]  # what the window shows: "" everything, "school", "quant" (with coding); every `learn json` gets it
QUANT = ("quant", "coding")


def in_space(subject):
    return not SPACE[0] or (subject in QUANT) == (SPACE[0] == "quant")


def space_flag():
    return [f"--space={SPACE[0]}"] if SPACE[0] else []


def learn_json(*args):
    p = subprocess.run([LEARN, "json", *args, *space_flag()], capture_output=True, text=True)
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
    """done(JSON or None); an answer for a space that is no longer shown is dropped."""
    space = SPACE[0]

    def fin(_ok, out, _err):
        if space != SPACE[0]:
            return
        try:
            done(json.loads(out))
        except ValueError:
            done(None)

    learn_async(["json", *args, *space_flag()], fin)


def term(*args):
    subprocess.Popen(["kitty", "--class", "hub.learn.term", LEARN, *args], start_new_session=True)


edited = [False]  # a file was opened in the editor: the page reads its data again when the window is back


def edit_file(path, line=1):
    edited[0] = True
    subprocess.Popen(["kitty", "--class", "hub.learn.term", os.environ.get("EDITOR", "nvim"), f"+{line}", path],
                     start_new_session=True)


def edit_term(*args):
    """`learn edit …`: what it changes shows when the window is back."""
    edited[0] = True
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


def set_rich(lb, text):
    """Claude's text and the cards': formulas with real superscripts, bold, lists."""
    m = markup(text)
    try:
        Pango.parse_markup(m, -1, "\0")
        lb.set_markup(m)
    except GLib.Error:
        lb.set_text(str(text))


def rich(text, *classes, **kw):
    lb = label("", *classes, wrap=True, **kw)
    lb.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    lb.set_selectable(True)
    lb.set_focusable(False)
    set_rich(lb, text)
    return lb


def step_async(args, given, done, fail):
    """One step of `learn practice`: JSON in, done(JSON) out, or fail(message)."""
    def fin(ok, out, err):
        try:
            res = json.loads(out) if ok else None
        except ValueError:
            res = None
        if res is None:
            fail((err or out).strip().replace("learn: ", "")[:300] or "no answer")
        else:
            done(res)

    learn_async(["practice", *args], fin, stdin=None if given is None else json.dumps(given))
