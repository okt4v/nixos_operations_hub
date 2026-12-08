"""A window to try `computer` on (bin/test-computer): writes what happens in it to a file."""

import sys

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402


def main(out):
    Gtk.init()

    def say(text):
        with open(out, "a") as f:
            f.write(text + "\n")

    window = Gtk.Window(title="form")
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    name, secret = Gtk.Entry(placeholder_text="Name"), Gtk.PasswordEntry(placeholder_text="Secret")
    note = Gtk.Label(label="Nothing saved yet")
    save, twin, other = Gtk.Button(label="Save"), Gtk.Button(label="Twin"), Gtk.Button(label="Twin")
    big = Gtk.Button(label="Big", vexpand=True)

    def saved(_):
        say(f"saved:{name.get_text()}")
        GLib.timeout_add(700, lambda: note.set_label("Stored safely"))

    save.connect("clicked", saved)
    big.connect("clicked", lambda _: say("big"))
    for widget in (name, secret, note, save, twin, other, big):
        box.append(widget)
    window.set_child(box)
    window.present()
    GLib.MainLoop().run()


main(sys.argv[1])
