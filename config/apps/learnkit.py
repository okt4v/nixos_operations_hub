"""What the pages of the learn window share: running `learn`, dropdowns, small widgets, text with formulas."""

import json
import os
import subprocess
import sys
import unicodedata

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk, Pango  # noqa: E402

from hubgtk import button, ell, label, padded, pill, scrolled, section, tile, tool, vbox  # noqa: E402, F401  (the pages take them from here)

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "learn"))
from formulas import answers, markup, typed  # noqa: E402, F401  (the one module of config/learn the window uses itself: text only)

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


def learn_lines(args, stdin, line, done):
    """`learn ...` that answers in JSON lines as it goes (--live): line(dict) for each, done(what it said on stderr) at the end.
    Returns the process, to stop it (SIGINT: learn stops claude too)."""
    proc = Gio.Subprocess.new([LEARN, *args], Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE)
    pipe = proc.get_stdin_pipe()
    pipe.write_all(stdin.encode(), None)  # a message: far less than a pipe holds
    pipe.close(None)
    out = Gio.DataInputStream.new(proc.get_stdout_pipe())

    def got(st, res):
        try:
            raw, _n = st.read_line_finish_utf8(res)
        except GLib.Error:
            raw = None
        if raw is None:
            return proc.get_stderr_pipe().read_bytes_async(8192, GLib.PRIORITY_DEFAULT, None, ended)
        try:
            d = json.loads(raw)
        except ValueError:
            d = None
        if isinstance(d, dict):
            line(d)
        st.read_line_async(GLib.PRIORITY_DEFAULT, None, got)

    def ended(st, res):
        try:
            err = st.read_bytes_finish(res).get_data() or b""
        except GLib.Error:
            err = b""
        done(err.decode("utf-8", "replace").strip())

    out.read_line_async(GLib.PRIORITY_DEFAULT, None, got)
    return proc


def complaint(out, err):
    """What a failed `learn` said, as one line: its last (a traceback ends in the error)."""
    lines = [x for x in (err or out or "").strip().splitlines() if x.strip()]
    return lines[-1].replace("learn: ", "").strip()[:300] if lines else "learn gave no answer"


def json_async(args, done, fail=None):
    """done(JSON); when learn fails, fail(what it said), or done(None) where there is no fail. An answer for a space
    that is no longer shown is dropped."""
    space = SPACE[0]

    def fin(ok, out, err):
        if space != SPACE[0]:
            return
        try:
            d = json.loads(out) if ok else None
        except ValueError:
            d = None
        if d is None and fail:
            fail(complaint(out, err))
        else:
            done(d)

    learn_async(["json", *args, *space_flag()], fin)


class Tiles(Gtk.FlowBox):
    """A row of tiles as wide as each other: one row in a wide window, two even ones in a narrow one (a Box would make
    the window as wide as all of them). The window says which with Tiles.wide(...)."""

    WIDE = [True]
    shown = []  # the rows that exist, to be told

    def __init__(self, spacing=10):
        super().__init__(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, column_spacing=spacing, row_spacing=spacing)
        Tiles.shown = [t for t in Tiles.shown if t.get_root() is not None] + [self]

    def append(self, w):
        super().append(w)
        w.get_parent().set_focusable(False)  # the tile's own button takes the focus, not its place in the row
        inner = w.get_child() if isinstance(w, Gtk.Button) else w
        c = inner.get_first_child() if inner else None
        while c is not None:
            if isinstance(c, Gtk.Label) and c.has_css_class("s"):
                c.set_max_width_chars(16)  # the small line wraps: six tiles fit beside each other
            c = c.get_next_sibling()
        self.fit()

    def fit(self):
        n, c = 0, self.get_first_child()
        while c is not None:
            n, c = n + 1, c.get_next_sibling()
        # one row when there is room, else two; never so few a row that the window cannot be narrow
        self.set_min_children_per_line(max((n + 1) // 2, 1))
        self.set_max_children_per_line(max(n if Tiles.WIDE[0] else (n + 1) // 2, 1))

    @staticmethod
    def wide(on):
        if Tiles.WIDE[0] != on:
            Tiles.WIDE[0] = on
            for t in Tiles.shown:
                t.fit()


def term(*args):
    subprocess.Popen(["kitty", "--class", "hub.learn.term", LEARN, *args], start_new_session=True)


edited = [False]  # a file was opened in the editor: the page reads its data again when the window is back


def editor_cmd():
    """$EDITOR, but never nano: nvim then (as ui.editor_cmd, which the window does not import: it loads learn)."""
    e = os.environ.get("EDITOR", "").strip()
    return "nvim" if not e or os.path.basename(e.split()[0]) in ("nano", "pico", "rnano") else e


def edit_file(path, line=1):
    edited[0] = True
    subprocess.Popen(["kitty", "--class", "hub.learn.term", editor_cmd(), f"+{line}", path],
                     start_new_session=True)


def edit_term(*args):
    """`learn edit …`: what it changes shows when the window is back."""
    edited[0] = True
    term(*args)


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


def picked(dd):
    items = getattr(dd, "_items", [])
    i = dd.get_selected()
    return items[i] if 0 <= i < len(items) else None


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
            fail(complaint(out, err))
        else:
            done(res)

    learn_async(["practice", *args], fin, stdin=None if given is None else json.dumps(given))
