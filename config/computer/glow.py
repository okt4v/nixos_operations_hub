"""computer's orange ring around the pointer while Claude moves it.

hand.py tells it what to do, a line at a time: `at X Y`, `press`, `hide` (answers
when it is gone, for a picture), `show`, `rest` (Claude is done for now: fade out).
It ends with hand.py, and goes by itself when it hears nothing for a while, so no
ring can stay behind.
"""

import sys
import time

import cairo
import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402
from gi.repository import Gtk4LayerShell as Shell  # noqa: E402

SIZE = 72
ORANGE = (1.0, 0.55, 0.0)  # asked for as orange, whatever the palette
LINGER, FADE, PRESS, SILENCE = 0.8, 0.35, 0.22, 8.0  # seconds


class Ring:
    def __init__(self):
        self.window = Gtk.Window()
        self.area = Gtk.DrawingArea(content_width=SIZE, content_height=SIZE)
        self.area.set_draw_func(self.draw)
        self.window.set_child(self.area)
        css = Gtk.CssProvider()
        css.load_from_string("window { background: transparent; }")
        self.display = Gdk.Display.get_default()
        Gtk.StyleContext.add_provider_for_display(self.display, css, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        Shell.init_for_window(self.window)
        Shell.set_namespace(self.window, "computer-glow")
        Shell.set_layer(self.window, Shell.Layer.OVERLAY)
        Shell.set_exclusive_zone(self.window, -1)
        for edge in (Shell.Edge.LEFT, Shell.Edge.TOP):
            Shell.set_anchor(self.window, edge, True)
        # on every map, which makes a new surface: clicks go through
        self.window.connect("map", lambda w: w.get_surface().set_input_region(cairo.Region()))
        self.monitor = self.pressed = self.resting = self.heard = None
        self.placed = False
        self.ticking = 0

    def draw(self, _area, cr, width, height):
        since = time.monotonic() - self.pressed if self.pressed else PRESS
        squeeze = 1 - 0.45 * (1 - abs(2 * min(1, since / PRESS) - 1))  # in and out again
        radius = width / 2 * squeeze
        glow = cairo.RadialGradient(width / 2, height / 2, 0, width / 2, height / 2, radius)
        for at, alpha in ((0, 0), (0.15, 0.05), (0.4, 0.9), (0.65, 0.35), (1, 0)):
            glow.add_color_stop_rgba(at, *ORANGE, alpha)
        cr.set_source(glow)
        cr.paint()

    def show(self):
        self.resting = None
        self.area.set_opacity(1)
        if self.placed:
            self.window.set_visible(True)
        if not self.ticking:
            self.ticking = GLib.timeout_add(16, self.tick)

    def hide(self):
        self.window.set_visible(False)

    def at(self, x, y):
        for monitor in self.display.get_monitors():
            g = monitor.get_geometry()
            if g.x <= x < g.x + g.width and g.y <= y < g.y + g.height:
                if monitor is not self.monitor:
                    self.monitor = monitor
                    Shell.set_monitor(self.window, monitor)
                Shell.set_margin(self.window, Shell.Edge.LEFT, x - g.x - SIZE // 2)
                Shell.set_margin(self.window, Shell.Edge.TOP, y - g.y - SIZE // 2)
                self.placed = True
        self.show()

    def tick(self):
        """Runs only while the ring is there."""
        now = time.monotonic()
        if self.pressed:
            self.area.queue_draw()
            if now - self.pressed > PRESS:
                self.pressed = None
        if not self.resting and now - self.heard > SILENCE:
            self.resting = now - LINGER
        if self.resting:
            left = 1 - (now - self.resting - LINGER) / FADE
            if left <= 0:
                self.hide()
                self.placed = False  # the next one starts where Claude then is
                self.ticking = 0
                return False
            self.area.set_opacity(min(1, left))
        return True

    def hear(self, line):
        self.heard = time.monotonic()
        what, *args = line.split()
        if what == "at":
            self.at(int(args[0]), int(args[1]))
        elif what == "press":
            self.pressed = self.heard
        elif what == "show" and self.placed:
            self.show()
        elif what == "rest":
            self.resting = self.resting or self.heard
        elif what == "hide":
            self.hide()
            self.display.sync()
            print("hidden", flush=True)


def main():
    Gtk.init()
    ring, loop = Ring(), GLib.MainLoop()

    def read(_fd, _condition):
        line = sys.stdin.buffer.raw.readline()  # unbuffered: the loop asks again for the next line
        if not line:
            loop.quit()
            return False
        ring.hear(line.decode())
        return True

    GLib.io_add_watch(0, GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN | GLib.IOCondition.HUP, read)
    loop.run()


main()
