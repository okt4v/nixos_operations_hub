"""computer's orange glow around the pointer Claude moves.

A click-through overlay at the place `computer` wrote last; it ends when the
access does. A Wayland program cannot ask where the pointer is, so when you
move the mouse yourself the glow stays where Claude left it.
"""

import os
import time

import cairo
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402
from gi.repository import Gtk4LayerShell as Shell  # noqa: E402

RUN = os.environ["XDG_RUNTIME_DIR"]
SIZE = 72
ORANGE = (1.0, 0.55, 0.0)  # asked for as orange, whatever the palette


def read(name):
    try:
        with open(os.path.join(RUN, name)) as f:
            return [int(v) for v in f.read().split()]
    except (OSError, ValueError):
        return []


def draw(_area, cr, width, height):
    glow = cairo.RadialGradient(width / 2, height / 2, 0, width / 2, height / 2, width / 2)
    # clear in the middle, so that a screenshot still shows what is under the pointer
    for at, alpha in ((0, 0), (0.15, 0.05), (0.4, 0.85), (0.65, 0.35), (1, 0)):
        glow.add_color_stop_rgba(at, *ORANGE, alpha)
    cr.set_source(glow)
    cr.paint()


def main():
    Gtk.init()
    loop = GLib.MainLoop()
    window = Gtk.Window()
    area = Gtk.DrawingArea(content_width=SIZE, content_height=SIZE)
    area.set_draw_func(draw)
    window.set_child(area)
    css = Gtk.CssProvider()
    css.load_from_string("window { background: transparent; }")
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    Shell.init_for_window(window)
    Shell.set_namespace(window, "computer-glow")
    Shell.set_layer(window, Shell.Layer.OVERLAY)
    Shell.set_exclusive_zone(window, -1)
    for edge in (Shell.Edge.LEFT, Shell.Edge.TOP):
        Shell.set_anchor(window, edge, True)
    window.connect("map", lambda w: w.get_surface().set_input_region(cairo.Region()))
    shown = None

    def tick():
        nonlocal shown
        until, at = read("hub-computer"), read("hub-computer.pos")
        if not until or time.time() >= until[0]:
            loop.quit()
            return False
        if len(at) == 2 and at != shown:
            for monitor in Gdk.Display.get_default().get_monitors():
                g = monitor.get_geometry()
                if g.x <= at[0] < g.x + g.width and g.y <= at[1] < g.y + g.height:
                    Shell.set_monitor(window, monitor)
                    Shell.set_margin(window, Shell.Edge.LEFT, at[0] - g.x - SIZE // 2)
                    Shell.set_margin(window, Shell.Edge.TOP, at[1] - g.y - SIZE // 2)
                    window.present()
                    shown = at
        return True

    GLib.timeout_add(50, tick)
    loop.run()


main()
