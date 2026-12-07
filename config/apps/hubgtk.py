"""hubgtk: what the hub's GTK 4 apps (settings, widgets) share.

Colours and fonts come from the palette (~/.config/pal/current/eww.scss, written by
`theme` and `font`), so the apps look like the rest of the desktop and follow a
theme change (reload_css). Commands run as the command line would run them.
"""

import os
import re
import subprocess

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, Gtk  # noqa: E402

HUB = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
BIN = os.path.join(HUB, "bin")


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
    return pal


def css(p):
    return f"""
    window, .main {{ background-color: {p['bg']}; color: {p['fg']}; font-family: "{p['font']}"; }}
    label {{ color: {p['fg']}; }}
    .head {{ color: {p['acc']}; font-weight: bold; margin-top: 6px; }}
    .dim, .dim label {{ color: {p['mute']}; }}
    .up {{ color: {p['ok']}; }} .down {{ color: {p['crit']}; }} .warn {{ color: {p['warn']}; }} .acc {{ color: {p['acc']}; }}
    .b {{ font-weight: bold; }}
    .mono, .mono label {{ font-family: "{p['mono']}"; }}
    button, dropdown > button, spinbutton, entry {{ background: {p['bg']}; color: {p['fg']}; border: 1px solid {p['sel']};
      box-shadow: none; border-radius: {p['radius']}; }}
    button:hover {{ border-color: {p['acc']}; }}
    button.on, button:checked {{ background: {p['sel']}; border-color: {p['acc']}; }}
    button.go {{ background: {p['acc']}; color: {p['bg']}; border-color: {p['acc']}; }}
    button.go label {{ color: {p['bg']}; }}
    button.small {{ min-height: 18px; min-width: 18px; padding: 0 6px; }}
    entry:focus-within {{ border-color: {p['acc']}; }}
    row {{ padding: 2px 4px; }}
    row:selected {{ background: {p['sel']}; }}
    list {{ background: transparent; }}
    switch:checked {{ background: {p['acc']}; }}
    levelbar trough {{ background: {p['sel']}; border: none; min-height: 6px; }}
    levelbar block.filled {{ background: {p['acc']}; border: none; }}
    levelbar block.empty {{ background: transparent; border: none; }}
    stackswitcher button {{ padding: 2px 12px; }}
    .panel {{ border: 1px solid {p['sel']}; padding-bottom: 8px; }}
    .panel .title {{ background: {p['acc']}; color: {p['bg']}; font-weight: bold; padding: 2px 8px; }}
    .panel .rows {{ padding: 4px 8px 0 8px; }}
    .status {{ color: {p['mute']}; padding: 4px 8px; }}
    .thumb {{ padding: 2px; border: 2px solid transparent; }}
    .thumb.on {{ border-color: {p['acc']}; }}
    """


_provider = None


def reload_css():
    """(Re)apply the palette: at start, and after a theme or font change."""
    global _provider
    disp = Gdk.Display.get_default()
    if _provider is not None:
        Gtk.StyleContext.remove_provider_for_display(disp, _provider)
    _provider = Gtk.CssProvider()
    text = css(palette())
    if hasattr(_provider, "load_from_string"):
        _provider.load_from_string(text)
    else:
        _provider.load_from_data(text, -1)
    Gtk.StyleContext.add_provider_for_display(disp, _provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def close_on_escape(win):
    keys = Gtk.EventControllerKey()
    keys.connect("key-pressed", lambda _c, kv, _code, _st: (kv == Gdk.KEY_Escape and (win.close() or True)) or False)
    win.add_controller(keys)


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
