"""The portal sway lacks: org.freedesktop.impl.portal.RemoteDesktop, so that a
phone paired with KDE Connect works as touchpad and keyboard (modules/phone.nix).

A virtual pointer and keyboard, spoken to over the Wayland socket directly (a
dozen requests, not worth a library). D-Bus starts this on first use.

Nobody is asked: the phone was paired by hand, and a program outside a sandbox
could use the same Wayland protocols without us. Everything else is refused.
"""

import os
import socket
import struct
import sys
import time

from gi.repository import Gio, GLib

NAME = "org.freedesktop.impl.portal.desktop.hub"
PATH = "/org/freedesktop/portal/desktop"
KEYBOARD, POINTER = 1, 2
# KDE Connect listens for an answer only after its call returned: one that
# comes at once is missed, and it then waits for ever
ANSWER_MS = 100

XML = """<node>
<interface name="org.freedesktop.impl.portal.RemoteDesktop">
  <method name="CreateSession">
    <arg type="o" direction="in"/><arg type="o" direction="in"/><arg type="s" direction="in"/>
    <arg type="a{sv}" direction="in"/><arg type="u" direction="out"/><arg type="a{sv}" direction="out"/>
  </method>
  <method name="SelectDevices">
    <arg type="o" direction="in"/><arg type="o" direction="in"/><arg type="s" direction="in"/>
    <arg type="a{sv}" direction="in"/><arg type="u" direction="out"/><arg type="a{sv}" direction="out"/>
  </method>
  <method name="Start">
    <arg type="o" direction="in"/><arg type="o" direction="in"/><arg type="s" direction="in"/>
    <arg type="s" direction="in"/><arg type="a{sv}" direction="in"/>
    <arg type="u" direction="out"/><arg type="a{sv}" direction="out"/>
  </method>
  <method name="NotifyPointerMotion">
    <arg type="o" direction="in"/><arg type="a{sv}" direction="in"/>
    <arg type="d" direction="in"/><arg type="d" direction="in"/>
  </method>
  <method name="NotifyPointerButton">
    <arg type="o" direction="in"/><arg type="a{sv}" direction="in"/>
    <arg type="i" direction="in"/><arg type="u" direction="in"/>
  </method>
  <method name="NotifyPointerAxis">
    <arg type="o" direction="in"/><arg type="a{sv}" direction="in"/>
    <arg type="d" direction="in"/><arg type="d" direction="in"/>
  </method>
  <method name="NotifyKeyboardKeycode">
    <arg type="o" direction="in"/><arg type="a{sv}" direction="in"/>
    <arg type="i" direction="in"/><arg type="u" direction="in"/>
  </method>
  <method name="NotifyKeyboardKeysym">
    <arg type="o" direction="in"/><arg type="a{sv}" direction="in"/>
    <arg type="i" direction="in"/><arg type="u" direction="in"/>
  </method>
  <property name="AvailableDeviceTypes" type="u" access="read"/>
  <property name="version" type="u" access="read"/>
</interface>
<interface name="org.freedesktop.impl.portal.Session">
  <method name="Close"/>
  <signal name="Closed"/>
  <property name="version" type="u" access="read"/>
</interface>
</node>"""


# what a US keyboard has on its keys, by evdev code: plain and with shift
ROWS = {2: ("1234567890-=", "!@#$%^&*()_+"), 16: ("qwertyuiop[]", "QWERTYUIOP{}"), 30: ("asdfghjkl;'`", 'ASDFGHJKL:"~'),
        43: ("\\zxcvbnm,./", "|ZXCVBNM<>?"), 57: (" ", "")}  # fmt: skip
ASCII = {ord(c): (first + i, bool(level)) for first, row in ROWS.items() for level in (0, 1) for i, c in enumerate(row[level])}
# control characters in a text: Return (also for a line feed), Tab, BackSpace, Escape, Delete
ASCII |= {sym: (code, False) for sym, code in ((0xFF0A, 28), (0xFF0D, 28), (0xFF09, 15), (0xFF08, 14), (0xFF1B, 1), (0xFFFF, 111))}
# every other character gets one of the keys F13 to F24
SPARE = 183
MODS = {29: 4, 97: 4, 42: 1, 54: 1, 56: 8, 100: 128, 125: 64, 126: 64}  # ctrl, shift, alt, altgr, super


class Input:
    """A virtual pointer and a virtual keyboard on a Wayland connection of their own.

    The keyboard is a US one, whatever the real layout: X11 programs (Chromium ones
    such as ONLYOFFICE) go by the keycode, so Page Down has to be the key Page Down.
    wtype numbers its keys from 1, which is Escape.
    """

    # in the order they are made: the compositor takes no gaps
    DISPLAY, REGISTRY, SYNCED, POINTERS, SEAT, KEYBOARDS, POINTER, KEYBOARD = range(1, 9)

    def __init__(self):
        name = os.environ.get("WAYLAND_DISPLAY", "wayland-0")
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect(os.path.join(os.environ["XDG_RUNTIME_DIR"], name))
        self.send(self.DISPLAY, 1, struct.pack("=I", self.REGISTRY))
        self.send(self.DISPLAY, 0, struct.pack("=I", self.SYNCED))
        found = self.globals()
        self.bind(found, b"zwlr_virtual_pointer_manager_v1", self.POINTERS)
        self.bind(found, b"wl_seat", self.SEAT)
        self.bind(found, b"zwp_virtual_keyboard_manager_v1", self.KEYBOARDS)
        self.send(self.POINTERS, 0, struct.pack("=II", self.SEAT, self.POINTER))
        self.send(self.KEYBOARDS, 0, struct.pack("=II", self.SEAT, self.KEYBOARD))
        self.mods = 0
        self.spare = [0xE4, 0xF6, 0xFC, 0xDF, 0xC4, 0xD6, 0xDC, 0x20AC, 0, 0, 0, 0]  # äöüßÄÖÜ€, four free ones
        self.next = 8
        self.keymap()
        GLib.io_add_watch(
            self.sock.fileno(), GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN | GLib.IOCondition.HUP, self.drain
        )

    def send(self, obj, opcode, args=b"", fds=()):
        data = struct.pack("=II", obj, (8 + len(args)) << 16 | opcode) + args
        if fds:
            socket.send_fds(self.sock, [data], fds)
        else:
            self.sock.sendall(data)

    def globals(self):
        """The registry's list, interface to number (it ends with the sync's answer)."""
        found = {}
        with self.sock.makefile("rb") as events:
            while True:
                obj, head = struct.unpack("=II", events.read(8))
                body = events.read((head >> 16) - 8)
                if obj == self.REGISTRY and head & 0xFFFF == 0:
                    number, length = struct.unpack_from("=II", body)
                    found[body[8 : 8 + length - 1]] = number
                elif obj == self.SYNCED:
                    return found

    def bind(self, found, interface, obj):
        if interface not in found:
            sys.exit(f"the compositor has no {interface.decode()}")
        length = len(interface) + 1
        name = interface.ljust(length + -length % 4, b"\0")
        self.send(self.REGISTRY, 0, struct.pack("=II", found[interface], length) + name + struct.pack("=II", 1, obj))

    def drain(self, *_):
        data = self.sock.recv(65536)
        if not data or struct.unpack_from("=I", data)[0] == self.DISPLAY and data[4] == 0:
            print("the Wayland connection ended", data, file=sys.stderr, flush=True)
            os._exit(1)  # sway is gone, or an error: D-Bus starts a new one when needed
        return True

    def event(self, obj, opcode, fmt, *args):
        now = time.monotonic_ns() // 1_000_000 & 0xFFFFFFFF
        self.send(obj, opcode, struct.pack("=I" + fmt, now, *args))

    def motion(self, dx, dy):
        self.event(self.POINTER, 0, "ii", round(dx * 256), round(dy * 256))
        self.send(self.POINTER, 4)

    def button(self, button, down):
        self.event(self.POINTER, 2, "II", button, down)
        self.send(self.POINTER, 4)

    def axis(self, dx, dy):
        self.send(self.POINTER, 5, struct.pack("=I", 2))  # source: continuous
        for axis, value in ((0, dy), (1, dx)):
            if value:
                self.event(self.POINTER, 3, "Ii", axis, round(value * 256))
        self.send(self.POINTER, 4)

    def keymap(self):
        spare = "".join(f"replace key <FK{13 + i}> {{ [ {sym:#x} ] }};\n" for i, sym in enumerate(self.spare) if sym)
        text = f"""xkb_keymap {{
            xkb_keycodes {{ include "evdev+aliases(qwerty)" }};
            xkb_types {{ include "complete" }};
            xkb_compat {{ include "complete" }};
            xkb_symbols {{ include "pc+us+inet(evdev)"
            {spare} }};
        }};""".encode() + b"\0"
        fd = os.memfd_create("keymap")
        os.write(fd, text)
        self.send(self.KEYBOARD, 0, struct.pack("=II", 1, len(text)), [fd])
        os.close(fd)

    def modifiers(self, mods):
        self.send(self.KEYBOARD, 2, struct.pack("=IIII", mods, 0, 0, 0))

    def code(self, code, down):
        """A key of the keyboard, by its evdev code."""
        if mod := MODS.get(code):
            self.mods = self.mods | mod if down else self.mods & ~mod
            self.modifiers(self.mods)
        elif code:
            self.event(self.KEYBOARD, 1, "II", code, down)

    def sym(self, sym):
        """A character, pressed and let go."""
        if sym in ASCII:
            code, shift = ASCII[sym]
        else:
            if sym not in self.spare:
                self.spare[self.next] = sym
                self.next = 8 + (self.next - 7) % 4
                self.keymap()
            code, shift = SPARE + self.spare.index(sym), False
        if shift:
            self.modifiers(self.mods | 1)
        self.code(code, 1)
        self.code(code, 0)
        if shift:
            self.modifiers(self.mods)


class Portal:
    def __init__(self, bus):
        self.bus = bus
        self.node = Gio.DBusNodeInfo.new_for_xml(XML)
        self.input = None
        self.sessions = {}
        bus.register_object(PATH, self.node.interfaces[0], self.call, self.get, None)

    def get(self, _bus, _sender, _path, _interface, name):
        return GLib.Variant("u", KEYBOARD | POINTER if name == "AvailableDeviceTypes" else 1)

    def call(self, _bus, _sender, _path, _interface, method, params, invocation):
        args = params.unpack()
        if method.startswith("Notify"):
            # no look at the session: xdg-desktop-portal passes on only what belongs to a
            # started one, and this way one lives on when this process had to start again
            self.notify(method, *args[2:])
            invocation.return_value(None)
            return
        session, app = args[1], args[2]
        code, results = 0, {}
        if app and "kdeconnect" not in app.lower():
            print(f"refused: {app}", file=sys.stderr)
            code = 2
        elif method == "CreateSession":
            self.sessions[session] = self.bus.register_object(
                session, self.node.interfaces[1], self.close, self.get, None
            )
        elif method == "Start":
            results = {"devices": GLib.Variant("u", KEYBOARD | POINTER)}
        answer = GLib.Variant("(ua{sv})", (code, results))
        GLib.timeout_add(ANSWER_MS, lambda: invocation.return_value(answer))  # None: once

    def close(self, _bus, _sender, path, _interface, _method, _params, invocation):
        if path in self.sessions:
            self.bus.unregister_object(self.sessions.pop(path))
        if self.input and self.input.mods:
            self.input.mods = 0
            self.input.modifiers(0)
        invocation.return_value(None)

    def notify(self, method, a, b):
        self.input = self.input or Input()
        if method == "NotifyKeyboardKeycode":
            self.input.code(a, b)
        elif method == "NotifyKeyboardKeysym":
            if b:
                self.input.sym(a)
        elif method == "NotifyPointerMotion":
            self.input.motion(a, b)
        elif method == "NotifyPointerButton":
            self.input.button(a, b)
        else:
            self.input.axis(a, b)


if __name__ == "__main__":  # config/computer/keys.py borrows Input
    loop = GLib.MainLoop()
    Gio.bus_own_name(
        Gio.BusType.SESSION, NAME, Gio.BusNameOwnerFlags.NONE, lambda bus, _: Portal(bus), None, lambda *_: loop.quit()
    )
    loop.run()
