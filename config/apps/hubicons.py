"""hubicons: small line icons drawn with cairo, in the widget's own text colour.

They follow the palette by themselves (a checked tool turns the accent colour), stay sharp at any size and need
no icon theme. icon(name) gives the widget; ibutton / itoggle / imenu put one into a button, with a label if given;
logo() is the ophub logo. The drawing is on a 24×24 grid, lines 1.8 wide with round ends."""

import math

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gtk  # noqa: E402

ACCENT = None  # the logo's centre: the palette's accent, set by hubgtk with every palette


def _rrect(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def _lines(cr, *pts):
    cr.move_to(*pts[0])
    for p in pts[1:]:
        cr.line_to(*p)


def _paint(name, cr):
    s = cr.stroke
    if name == "pointer":  # the look tool: an arrow
        _lines(cr, (6, 4), (6, 19), (10, 15), (13, 21), (15.5, 20), (12.5, 14), (18, 14))
        cr.close_path()
        s()
    elif name == "pen":
        _lines(cr, (5, 19), (6, 15), (16, 5), (19, 8), (9, 18))
        cr.close_path()
        s()
        _lines(cr, (14, 7), (17, 10))
        s()
    elif name == "marker":
        _lines(cr, (7, 14), (14, 7), (18, 11), (11, 18))
        cr.close_path()
        s()
        _lines(cr, (7, 14), (5, 17), (8, 19), (11, 18))
        s()
        _lines(cr, (4, 21.5), (20, 21.5))
        s()
    elif name == "box":
        _rrect(cr, 4, 6, 16, 12, 2)
        s()
    elif name == "askarea":  # a dashed box with a question mark: ask about this part
        cr.save()
        cr.set_dash([3, 2.6])
        _rrect(cr, 3, 4, 18, 16, 2)
        s()
        cr.restore()
        cr.arc(12, 10, 2.4, math.pi, 2.5 * math.pi)
        cr.line_to(12, 13.6)
        s()
        _lines(cr, (12, 16.3), (12, 16.4))
        s()
    elif name == "text":
        _lines(cr, (5, 7), (5, 5), (19, 5), (19, 7))
        s()
        _lines(cr, (12, 5), (12, 19))
        s()
        _lines(cr, (9, 19), (15, 19))
        s()
    elif name == "note":
        _lines(cr, (5, 4), (19, 4), (19, 14), (14, 20), (5, 20))
        cr.close_path()
        s()
        _lines(cr, (14, 20), (14, 14), (19, 14))
        s()
        _lines(cr, (8, 9), (16, 9))
        s()
        _lines(cr, (8, 12.5), (13, 12.5))
        s()
    elif name == "eraser":
        _lines(cr, (9, 20), (4.5, 15.5), (14, 6), (20, 12), (12, 20))
        cr.close_path()
        s()
        _lines(cr, (9.5, 10.5), (15.5, 16.5))
        s()
        _lines(cr, (12, 20), (20, 20))
        s()
    elif name == "undo":
        cr.arc(12.5, 13, 6.5, -math.pi * 0.85, math.pi * 0.75)
        s()
        _lines(cr, (4, 5), (6.6, 10.2), (11.5, 8))
        s()
    elif name == "eye":
        cr.move_to(3, 12)
        cr.curve_to(7, 5, 17, 5, 21, 12)
        cr.curve_to(17, 19, 7, 19, 3, 12)
        s()
        cr.arc(12, 12, 3, 0, 2 * math.pi)
        s()
    elif name == "left":
        _lines(cr, (14.5, 6), (8.5, 12), (14.5, 18))
        s()
    elif name == "right":
        _lines(cr, (9.5, 6), (15.5, 12), (9.5, 18))
        s()
    elif name == "minus":
        _lines(cr, (6, 12), (18, 12))
        s()
    elif name == "plus":
        _lines(cr, (6, 12), (18, 12))
        s()
        _lines(cr, (12, 6), (12, 18))
        s()
    elif name == "sidebar":
        _rrect(cr, 3.5, 5, 17, 14, 2)
        s()
        _lines(cr, (9.5, 5), (9.5, 19))
        s()
    elif name == "sidebar-right":
        _rrect(cr, 3.5, 5, 17, 14, 2)
        s()
        _lines(cr, (14.5, 5), (14.5, 19))
        s()
    elif name == "focus":
        for (x, y, dx, dy) in ((4, 9, 0, -5), (20, 9, 0, -5), (4, 15, 0, 5), (20, 15, 0, 5)):
            _lines(cr, (x, y), (x, y + dy), (x + (5 if x < 12 else -5), y + dy))
            s()
    elif name == "eject":
        _lines(cr, (5, 14), (12, 6), (19, 14))
        cr.close_path()
        s()
        _lines(cr, (5, 18.5), (19, 18.5))
        s()
    elif name == "play":
        _lines(cr, (8, 5), (19, 12), (8, 19))
        cr.close_path()
        s()
    elif name == "sparkle":  # Claude
        cr.move_to(12, 3)
        cr.curve_to(12.8, 9, 15, 11.2, 21, 12)
        cr.curve_to(15, 12.8, 12.8, 15, 12, 21)
        cr.curve_to(11.2, 15, 9, 12.8, 3, 12)
        cr.curve_to(9, 11.2, 11.2, 9, 12, 3)
        cr.close_path()
        s()
    elif name == "sync":
        cr.arc(12, 12, 7, -math.pi * 0.9, -math.pi * 0.15)
        s()
        _lines(cr, (18.6, 4.8), (18.8, 9.8), (14, 9.2))
        s()
        cr.arc(12, 12, 7, math.pi * 0.1, math.pi * 0.85)
        s()
        _lines(cr, (5.4, 19.2), (5.2, 14.2), (10, 14.8))
        s()
    elif name == "check":
        _lines(cr, (5, 12.5), (10, 17.5), (19, 7))
        s()
    elif name == "pause":
        _lines(cr, (9, 6), (9, 18))
        s()
        _lines(cr, (15, 6), (15, 18))
        s()
    elif name == "trash":
        _lines(cr, (4.5, 7), (19.5, 7))
        s()
        _lines(cr, (9.5, 7), (10, 4), (14, 4), (14.5, 7))
        s()
        _lines(cr, (6.5, 7), (7.5, 20), (16.5, 20), (17.5, 7))
        s()
        _lines(cr, (10.5, 11), (10.5, 16))
        s()
        _lines(cr, (13.5, 11), (13.5, 16))
        s()
    elif name == "pin":
        _lines(cr, (9, 4), (15, 4))
        s()
        _lines(cr, (10, 4), (10, 9), (7, 13), (17, 13), (14, 9), (14, 4))
        s()
        _lines(cr, (12, 13), (12, 20))
        s()
    elif name == "close":
        _lines(cr, (7, 7), (17, 17))
        s()
        _lines(cr, (17, 7), (7, 17))
        s()
    elif name == "send":
        _lines(cr, (4, 11.5), (20, 4), (13, 20), (11, 13))
        cr.close_path()
        s()
        _lines(cr, (11, 13), (20, 4))
        s()
    elif name == "more":
        for x in (6, 12, 18):
            cr.arc(x, 12, 1.3, 0, 2 * math.pi)
            cr.fill()
    elif name == "music":
        _lines(cr, (9, 17), (9, 5), (19, 3), (19, 15))
        s()
        cr.arc(7, 17, 2.2, 0, 2 * math.pi)
        s()
        cr.arc(17, 15, 2.2, 0, 2 * math.pi)
        s()
    elif name == "book":
        _lines(cr, (12, 6), (12, 20))
        s()
        cr.move_to(12, 6)
        cr.curve_to(9, 4, 6, 4, 3.5, 5)
        cr.line_to(3.5, 19)
        cr.curve_to(6, 18, 9, 18, 12, 20)
        cr.curve_to(15, 18, 18, 18, 20.5, 19)
        cr.line_to(20.5, 5)
        cr.curve_to(18, 4, 15, 4, 12, 6)
        s()
    elif name == "cards":
        _rrect(cr, 4, 7, 12, 13, 1.5)
        s()
        _lines(cr, (8, 7), (8, 4), (20, 4), (20, 16), (16, 16))
        s()
    elif name == "spread":  # two pages side by side
        _rrect(cr, 3, 5, 8.5, 14, 1.5)
        s()
        _rrect(cr, 12.5, 5, 8.5, 14, 1.5)
        s()
    elif name == "page":
        _rrect(cr, 7, 4, 10, 16, 1.5)
        s()
    elif name == "zoom":
        cr.arc(10.5, 10.5, 6, 0, 2 * math.pi)
        s()
        _lines(cr, (15, 15), (20, 20))
        s()
    else:
        cr.arc(12, 12, 3, 0, 2 * math.pi)
        cr.fill()


def icon(name, size=18):
    da = Gtk.DrawingArea(content_width=size, content_height=size, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
    da.icon_name = name

    def draw(a, cr, w, h):
        c = a.get_color()
        cr.set_source_rgba(c.red, c.green, c.blue, c.alpha)
        k = min(w, h) / 24
        cr.translate((w - 24 * k) / 2, (h - 24 * k) / 2)
        cr.scale(k, k)
        cr.set_line_width(1.8)
        cr.set_line_cap(1)
        cr.set_line_join(1)
        _paint(a.icon_name, cr)

    da.set_draw_func(draw)
    return da


# logo/ophub.svg on its 64×64 grid: six nodes 22 from the centre, each wired to it
_NODES = [(32, 10), (51.05, 21), (51.05, 43), (32, 54), (12.95, 43), (12.95, 21)]


def logo(size=20):
    """The ophub logo: nodes and spokes in the widget's text colour, the centre in the accent."""
    da = Gtk.DrawingArea(content_width=size, content_height=size, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)

    def draw(a, cr, w, h):
        c = a.get_color()
        cr.set_source_rgba(c.red, c.green, c.blue, c.alpha)
        k = min(w, h) / 64
        cr.translate((w - 64 * k) / 2, (h - 64 * k) / 2)
        cr.scale(k, k)
        cr.set_line_width(4)
        cr.set_line_cap(1)
        for x, y in _NODES:
            dx, dy = (x - 32) / 22, (y - 32) / 22
            cr.move_to(32 + dx * 12.5, 32 + dy * 12.5)
            cr.line_to(x, y)
            cr.stroke()
            cr.arc(x, y, 5.5, 0, 2 * math.pi)
            cr.fill()
        acc = Gdk.RGBA()
        if ACCENT and acc.parse(ACCENT):
            c = acc
        cr.set_source_rgba(c.red, c.green, c.blue, c.alpha)
        cr.arc(32, 32, 9, 0, 2 * math.pi)
        cr.fill()

    da.set_draw_func(draw)
    return da


def set_icon(w, name):
    """Change the icon of a widget made by icon(), or of a button holding one."""
    da = w if isinstance(w, Gtk.DrawingArea) else _find(w)
    if da is not None:
        da.icon_name = name
        da.queue_draw()


def _find(w):
    c = w.get_first_child()
    while c is not None:
        if isinstance(c, Gtk.DrawingArea) and hasattr(c, "icon_name"):
            return c
        f = _find(c)
        if f is not None:
            return f
        c = c.get_next_sibling()
    return None


def _content(name, text, size):
    if not text:
        return icon(name, size)
    b = Gtk.Box(spacing=6)
    b.append(icon(name, size))
    lb = Gtk.Label(label=text)
    b.append(lb)
    b.text_label = lb
    return b


def ibutton(name, cb=None, tip=None, text=None, cls="", size=18):
    b = Gtk.Button(tooltip_text=tip)
    b.set_child(_content(name, text, size))
    if cb:
        b.connect("clicked", lambda *_: cb())
    for c in cls.split():
        b.add_css_class(c)
    return b


def itoggle(name, tip=None, text=None, active=False, cls="", size=18):
    b = Gtk.ToggleButton(tooltip_text=tip, active=active)
    b.set_child(_content(name, text, size))
    for c in cls.split():
        b.add_css_class(c)
    return b


def imenu(name, tip=None, text=None, cls="", size=18):
    b = Gtk.MenuButton(tooltip_text=tip)
    b.set_child(_content(name, text, size))
    for c in cls.split():
        b.add_css_class(c)
    return b


def set_text(b, text):
    """The label next to the icon in a button made with text."""
    c = b.get_child()
    if hasattr(c, "text_label"):
        c.text_label.set_text(text)
        c.text_label.set_visible(bool(text))
