"""hubgtk: what the hub's GTK 4 apps (settings, themes, widgets, learn, bkmarker, day) share.

Colours, fonts and the radius come from the palette (~/.config/pal/current/eww.scss, written by
`theme`, `font` and `look`). An app calls start_css(<its own rules>) once; from then on an open
window follows every change of the palette. Here too: the sidebar, tiles and pills, Escape
(close_on_escape), sizes that fit the screen (fit), the keys of pages (page_keys), free values (slider), work off the
main loop (run_async, in_thread). Commands run as the command line would run them.
"""

import os
import re
import string
import subprocess
import threading
import time

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

import hubicons  # noqa: E402

HUB = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
BIN = os.path.join(HUB, "bin")
STYLES = os.path.join(HUB, "config", "styles")


def tool(name):
    return os.path.join(BIN, name)


def run(*args):
    """A hub command, waited for: (ok, its complaint or output)."""
    p = subprocess.run(list(args), capture_output=True, text=True)
    return p.returncode == 0, (p.stderr or p.stdout).strip()


def run_async(args, done=None):
    """A hub command off the main loop; done(ok, stdout) when it ends."""
    proc = Gio.Subprocess.new(list(args), Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE)

    def finish(p, res):
        _ok, out, err = p.communicate_utf8_finish(res)
        if done:
            done(p.get_successful(), out or "", err or "")

    proc.communicate_utf8_async(None, None, finish)


def in_thread(work, done):
    """work() off the main loop, then done(result, what went wrong or None) on it."""
    def go():
        try:
            res, err = work(), None
        except Exception as e:  # whatever it is, the window has to say so
            res, err = None, str(e) or repr(e)
        GLib.idle_add(lambda: (done(res, err), False)[1])

    threading.Thread(target=go, daemon=True).start()


# ------------------------------------------------------------------- style --
def mix(a, b, t):
    """Between two #rrggbb colours."""
    x, y = [[int(c.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)] for c in (a, b)]
    return "#" + "".join(f"{round(m + (n - m) * t):02x}" for m, n in zip(x, y))


def palette():
    """$name: value pairs of the palette's eww.scss (colours, $font, $mono)."""
    pal = {"bg": "#000000", "fg": "#e6e6e6", "sel": "#2a2a2a", "mute": "#808080", "acc": "#ff9900",
           "ok": "#00d26a", "warn": "#ffd400", "crit": "#ff3b30", "font": "sans", "mono": "monospace", "radius": "0px"}
    try:
        with open(os.path.expanduser("~/.config/pal/current/eww.scss")) as f:
            for m in re.finditer(r"^\$(\w+):\s*(.+?);", f.read(), re.M):
                pal[m.group(1)] = m.group(2).strip().strip('"')
    except OSError:
        pass
    pal["mute"] = pal.get("sub", pal["mute"])  # a style with layered grounds: secondary text that reads on them
    return pal


def grounds(p):
    """(tile, line, side): the soft grounds between background and text (from the style, or mixed here)."""
    if "tile" in p:
        return p["tile"], p["line"], p["side"]
    return mix(p["bg"], p["fg"], 0.06), mix(p["bg"], p["fg"], 0.14), mix(p["bg"], p["fg"], 0.035)


def rounding(p, most):
    """The palette's radius (`look corners`), at most this much."""
    return f"{min(int(re.sub(r'[^0-9]', '', p['radius']) or 0), most)}px"


def style_name(p):
    """The design in use (`look style`): a folder of config/styles."""
    return p.get("style") if os.path.isfile(os.path.join(STYLES, p.get("style", ""), "gtk.css")) else "classic"


def css(p):
    """The look of the style: its gtk.css, with ${name} filled in."""
    tile, line, side = grounds(p)
    names = {**p, "tile": tile, "line": line, "side": side, "small": rounding(p, 9), "big": rounding(p, 12),
             "onsel": mix(p["sel"], p["fg"], 0.8), "tiny": rounding(p, 4), "full": "0" if p["radius"] in ("0", "0px") else "999px",
             # the accent as a ground, as an edge, and under the pointer; the edge of a switch or a check that is off
             "accsoft": mix(p["bg"], p["acc"], 0.18), "accline": mix(p["bg"], p["acc"], 0.55),
             "acchover": mix(p["acc"], p["fg"], 0.18), "edge": mix(p["bg"], p["fg"], 0.34)}
    with open(os.path.join(STYLES, style_name(p), "gtk.css")) as f:
        return string.Template(f.read()).safe_substitute(names)


_providers, _own = [], []


def reload_css():
    """(Re)apply the palette. start_css does it, and everything after that follows by itself."""
    disp = Gdk.Display.get_default()
    while _providers:
        Gtk.StyleContext.remove_provider_for_display(disp, _providers.pop())
    p = palette()
    hubicons.ACCENT = p["acc"]
    for n, rules in enumerate([css, *_own]):
        prov = Gtk.CssProvider()
        prov.load_from_string(rules(p))
        Gtk.StyleContext.add_provider_for_display(disp, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + n)
        _providers.append(prov)


def redraw(w):
    """What is drawn with cairo does not see a new palette by itself."""
    if isinstance(w, Gtk.DrawingArea):
        w.queue_draw()
    c = w.get_first_child()
    while c is not None:
        redraw(c)
        c = c.get_next_sibling()


_watch = {"mon": [], "later": 0}


def start_css(*own):
    """The palette's look and the app's own rules (functions: palette -> css; they may also keep the colours they
    draw with), now and after every `theme`, `font` and `look`."""
    _own[:] = own
    reload_css()
    pal = os.path.expanduser("~/.config/pal")

    def again():
        _watch["later"] = 0
        reload_css()
        for win in Gtk.Window.get_toplevels():
            redraw(win)
        watch()
        return False

    def changed(*_):
        if _watch["later"]:
            GLib.source_remove(_watch["later"])
        _watch["later"] = GLib.timeout_add(300, again)

    def watch():
        for m in _watch["mon"]:
            m.cancel()
        # `current` is a link in pal/; the fonts are written into the file behind it
        _watch["mon"] = [Gio.File.new_for_path(pal).monitor_directory(Gio.FileMonitorFlags.NONE, None),
                         Gio.File.new_for_path(os.path.realpath(f"{pal}/current/eww.scss")).monitor_file(Gio.FileMonitorFlags.NONE, None)]
        for m in _watch["mon"]:
            m.connect("changed", changed)

    if os.path.isdir(pal):
        watch()


# ------------------------------------------------------------------ windows --
def fit(win, width, height):
    """The window's size, smaller where a screen is (it may open on any of them)."""
    for m in Gdk.Display.get_default().get_monitors():
        g = m.get_geometry()
        width, height = min(width, int(g.width * 0.94)), min(height, int(g.height * 0.9))
    win.set_default_size(width, height)


def on_width(win, tell):
    """tell(width) at the start and whenever the window gets another width."""
    last = [0]

    def layout(_s, w, _h):
        if w != last[0]:
            last[0] = w
            GLib.idle_add(lambda: (tell(w), False)[1])

    win.connect("realize", lambda *_: win.get_surface().connect("layout", layout))


def written(w):
    """The text in a field, or None where this is no field."""
    if isinstance(w, Gtk.TextView):
        b = w.get_buffer()
        return b.get_text(b.get_start_iter(), b.get_end_iter(), False)
    return w.get_text() if isinstance(w, Gtk.Editable) else None


def escape(win, back=None, unsaved=None, say=None):
    """What Escape does, one step each time: out of a field with text in it (the text stays), back() (closes a form or a
    page behind another one, true if it did), and only then it closes the window. unsaved(): what would be lost by
    that (a few words, or nothing); then say() tells it, and a second Escape within four seconds closes."""
    if (written(win.get_focus()) or "").strip():
        win.set_focus(None)
        return True
    if back and back():
        return True
    lost = unsaved() if unsaved else None
    if lost and time.monotonic() - getattr(win, "_warned", -9) > 4:
        win._warned = time.monotonic()
        if say:
            say(f"not saved: {lost}. Escape again closes the window")
        return True
    win.close()
    return True


def close_on_escape(win, back=None, unsaved=None, say=None):
    """escape() for a window without a key handler of its own."""
    keys = Gtk.EventControllerKey()
    keys.connect("key-pressed", lambda _c, kv, _code, _st: kv == Gdk.KEY_Escape and escape(win, back, unsaved, say))
    win.add_controller(keys)


def page_keys(win, pages, go, find=None):
    """Ctrl+1… the pages, Ctrl+Page Up/Down the one beside it (pages(): (ids, the one shown)), Ctrl+F the search field."""
    sc = Gtk.ShortcutController(scope=Gtk.ShortcutScope.GLOBAL, propagation_phase=Gtk.PropagationPhase.CAPTURE)

    def add(key, do):
        sc.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string(key), Gtk.CallbackAction.new(lambda *_: (do(), True)[1])))

    def nth(n):
        ids, _now = pages()
        if n < len(ids):
            go(ids[n])

    def beside(d):
        ids, now = pages()
        go(ids[(ids.index(now) + d) % len(ids)])

    for n in range(9):
        add(f"<Control>{n + 1}", lambda n=n: nth(n))
    add("<Control>Page_Down", lambda: beside(1))
    add("<Control>Page_Up", lambda: beside(-1))
    if find:
        add("<Control>f", lambda: find().grab_focus())
    win.add_controller(sc)


class Sidebar(Gtk.Box):
    """The pages down the left side. pages: (id, glyph, name, the group it starts, what for); keys: id -> "^1".
    pick(id) is called for a click. .badge[id] a pill beside a name (hidden while empty, see count);
    .top and .foot boxes for what an app has above and below; thin(True): only the glyphs."""

    def __init__(self, brand, pages, pick, keys=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.add_css_class("side")
        self.set_hexpand(False)  # the centred logo of thin() would ask for half the window
        self.mark = hubicons.logo(20)  # the ophub logo; alone while thin
        self.brand = label(brand, "brand")
        head = hbox(0)
        head.append(self.mark)
        head.append(self.brand)
        self.append(head)
        self.top, self.foot = vbox(2), vbox(2)
        self.append(self.top)
        self.nav = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, tab_behavior=Gtk.ListTabBehavior.ITEM)
        self.rows, self.badge, self._wide, self._quiet = {}, {}, [], False
        for pid, glyph, name, group, what in pages:
            row = Gtk.ListBoxRow(tooltip_text=f"{name}: {what}" if what else name)
            row.pid, row.group = pid, group
            b = hbox(10)
            b.append(label(glyph, "glyph"))
            text, key = label(name, hexpand=True), label((keys or {}).get(pid, ""), "navkey")
            self.badge[pid] = pill("")
            self.badge[pid].set_visible(False)
            for w in (text, self.badge[pid], key):
                b.append(w)
            self._wide += [text, key]
            row.set_child(b)
            self.nav.append(row)
            self.rows[pid] = row
        self._groups = True
        self.nav.set_header_func(lambda row, _before: row.set_header(label(row.group.upper(), "navgroup") if row.group and self._groups else None))
        self.nav.connect("row-selected", lambda _lb, row: row and not self._quiet and pick(row.pid))
        sc = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True, child=self.nav)
        self.append(sc)
        self.append(self.foot)
        self.thin(False)

    def select(self, pid):
        """Mark a page without picking it."""
        self._quiet = True
        self.nav.select_row(self.rows.get(pid))
        self._quiet = False

    def count(self, pid, n, cls=""):
        b = self.badge[pid]
        b.set_text(str(n or ""))
        b.set_visible(bool(n))
        for c in ("acc", "warn", "down", "up"):
            (b.add_css_class if c == cls else b.remove_css_class)(c)

    def thin(self, on):
        self._groups = not on
        self.nav.invalidate_headers()
        for w in [*self._wide, self.top, self.foot]:
            w.set_visible(not on)
        self.brand.set_visible(not on)
        self.mark.set_hexpand(on)
        self.mark.set_margin_start(0 if on else 12)
        (self.add_css_class if on else self.remove_css_class)("thin")
        self.set_size_request(56 if on else 170, -1)


# ------------------------------------------------------------ small widgets --
def clear(box):
    while (c := box.get_first_child()) is not None:
        box.remove(c)


def button(text, cb, tip=None, cls=None):
    b = Gtk.Button(label=text)
    b.connect("clicked", lambda *_: cb())
    if tip:
        b.set_tooltip_text(tip)
    for c in (cls or "").split():
        b.add_css_class(c)
    return b


def slider(lo, hi, value, done, fmt=None, marks=(), tip=None, moved=None, delay=400):
    """A free value from lo to hi (whole numbers). moved(v) at once while it moves (a preview), done(v) once it
    rests for `delay` ms: the command runs once, not for every step of a drag."""
    sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, 1)
    for c in list(sc.observe_controllers()):  # the wheel scrolls the page, it does not move the slider under the pointer
        if isinstance(c, Gtk.EventControllerScroll):
            sc.remove_controller(c)
    sc.set_hexpand(True)
    sc.set_value(value)
    sc.set_draw_value(True)
    sc.set_value_pos(Gtk.PositionType.RIGHT)
    if fmt:
        sc.set_format_value_func(lambda _s, v: fmt(int(round(v))))
    for m in marks:
        sc.add_mark(m, Gtk.PositionType.BOTTOM, None)
    if tip:
        sc.set_tooltip_text(tip)
    later = [0]

    def changed(w):
        v = int(round(w.get_value()))
        if moved:
            moved(v)
        if later[0]:
            GLib.source_remove(later[0])

        def fire():
            later[0] = 0
            done(v)
            return False

        later[0] = GLib.timeout_add(delay, fire)

    sc.connect("value-changed", changed)
    return sc


def label(text, *classes, xalign=0.0, hexpand=False, wrap=False):
    lb = Gtk.Label(label=text, xalign=xalign, hexpand=hexpand, wrap=wrap)
    for c in classes:
        if c:
            lb.add_css_class(c)
    return lb


def vbox(spacing=6, **kw):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing, **kw)


def hbox(spacing=6, **kw):
    return Gtk.Box(spacing=spacing, **kw)


def scrolled(child, **kw):
    sc = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER, **kw)
    sc.set_child(child)
    return sc


def padded(b, px=8):
    for s_ in ("top", "bottom", "start", "end"):
        getattr(b, f"set_margin_{s_}")(px)
    return b


def pill(text, cls=""):
    lb = label(text, "pill", cls)
    lb.set_valign(Gtk.Align.CENTER)
    return lb


def tile(key, value, sub="", cls=""):
    b = vbox(2)
    b.add_css_class("tile")
    b.append(label(key.upper(), "k"))
    b.append(label(value, "v", cls))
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
