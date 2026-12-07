"""The portal sway lacks: org.freedesktop.impl.portal.RemoteDesktop, so that a
phone paired with KDE Connect works as touchpad and keyboard (modules/phone.nix).

The pointer is a wlroots virtual pointer, spoken to over the Wayland socket
directly (five requests, not worth a library); keys go through wtype, which
types any character whatever the keyboard layout. D-Bus starts this on first use.

Nobody is asked: the phone was paired by hand, and a program outside a sandbox
could use the same Wayland protocols without us. Everything else is refused.
"""

import os
import queue
import socket
import struct
import subprocess
import sys
import threading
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


class Pointer:
    """A zwlr_virtual_pointer_v1 on a Wayland connection of its own."""

    DISPLAY, REGISTRY, SYNCED, MANAGER, POINTER = 1, 2, 3, 4, 5

    def __init__(self):
        name = os.environ.get("WAYLAND_DISPLAY", "wayland-0")
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect(os.path.join(os.environ["XDG_RUNTIME_DIR"], name))
        self.send(self.DISPLAY, 1, struct.pack("=I", self.REGISTRY))
        self.send(self.DISPLAY, 0, struct.pack("=I", self.SYNCED))
        self.bind(self.find(b"zwlr_virtual_pointer_manager_v1"))
        GLib.io_add_watch(
            self.sock.fileno(), GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN | GLib.IOCondition.HUP, self.drain
        )

    def send(self, obj, opcode, args=b""):
        self.sock.sendall(struct.pack("=II", obj, (8 + len(args)) << 16 | opcode) + args)

    def find(self, interface):
        """The global's number, from the registry's list (which ends with the sync's answer)."""
        with self.sock.makefile("rb") as events:
            found = None
            while True:
                obj, head = struct.unpack("=II", events.read(8))
                body = events.read((head >> 16) - 8)
                if obj == self.REGISTRY and head & 0xFFFF == 0:
                    number, length = struct.unpack_from("=II", body)
                    if body[8 : 8 + length - 1] == interface:
                        found = number
                elif obj == self.SYNCED:
                    break
        if found is None:
            sys.exit("the compositor has no virtual pointer")
        return found

    def bind(self, number):
        name = b"zwlr_virtual_pointer_manager_v1\0"  # 32 bytes: needs no padding
        args = struct.pack("=II", number, len(name)) + name + struct.pack("=II", 1, self.MANAGER)
        self.send(self.REGISTRY, 0, args)
        self.send(self.MANAGER, 0, struct.pack("=II", 0, self.POINTER))  # 0: the default seat

    def drain(self, *_):
        data = self.sock.recv(65536)
        if not data or struct.unpack_from("=I", data)[0] == self.DISPLAY and data[4] == 0:
            os._exit(1)  # sway is gone, or an error: D-Bus starts a new one when needed
        return True

    def event(self, opcode, fmt, *args):
        now = time.monotonic_ns() // 1_000_000 & 0xFFFFFFFF
        self.send(self.POINTER, opcode, struct.pack("=I" + fmt, now, *args))

    def motion(self, dx, dy):
        self.event(0, "ii", round(dx * 256), round(dy * 256))
        self.send(self.POINTER, 4)

    def button(self, button, down):
        self.event(2, "II", button, down)
        self.send(self.POINTER, 4)

    def axis(self, dx, dy):
        self.send(self.POINTER, 5, struct.pack("=I", 2))  # source: continuous
        for axis, value in ((0, dy), (1, dx)):
            if value:
                self.event(3, "Ii", axis, round(value * 256))
        self.send(self.POINTER, 4)


class Keys:
    """Keys in the order they came, as few wtype runs as possible."""

    # evdev codes: the ones KDE Connect sends
    MODS = {29: "ctrl", 97: "ctrl", 42: "shift", 54: "shift", 56: "alt", 100: "altgr", 125: "logo", 126: "logo"}
    NAMES = {
        1: "Escape", 14: "BackSpace", 15: "Tab", 28: "Return", 70: "Scroll_Lock", 87: "F11", 88: "F12", 99: "Print",
        101: "Linefeed", 102: "Home", 103: "Up", 104: "Prior", 105: "Left", 106: "Right", 107: "End", 108: "Down",
        109: "Next", 111: "Delete", **{58 + n: f"F{n}" for n in range(1, 11)},
    }  # fmt: skip

    def __init__(self):
        self.held = []
        self.todo = queue.Queue()
        threading.Thread(target=self.work, daemon=True).start()

    def code(self, code, down):
        if mod := self.MODS.get(code):
            if down and mod not in self.held:
                self.held.append(mod)
            elif not down and mod in self.held:
                self.held.remove(mod)
        elif down and code in self.NAMES:
            self.tap(self.NAMES[code])

    def tap(self, key):
        args = []
        for mod in self.held:
            args += ["-M", mod]
        args += ["-k", key]
        for mod in reversed(self.held):
            args += ["-m", mod]
        self.todo.put(args)

    def work(self):
        while True:
            args = self.todo.get()
            while not self.todo.empty() and len(args) < 400:
                args = args + self.todo.get()
            subprocess.run(["wtype", *args], check=False)


class Portal:
    def __init__(self, bus):
        self.bus = bus
        self.node = Gio.DBusNodeInfo.new_for_xml(XML)
        self.keys = Keys()
        self.pointer = None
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
        self.keys.held.clear()
        invocation.return_value(None)

    def notify(self, method, a, b):
        if method == "NotifyKeyboardKeycode":
            self.keys.code(a, b)
        elif method == "NotifyKeyboardKeysym":
            if b:
                self.keys.tap(hex(a))
        else:
            self.pointer = self.pointer or Pointer()
            if method == "NotifyPointerMotion":
                self.pointer.motion(a, b)
            elif method == "NotifyPointerButton":
                self.pointer.button(a, b)
            else:
                self.pointer.axis(a, b)


loop = GLib.MainLoop()
Gio.bus_own_name(
    Gio.BusType.SESSION, NAME, Gio.BusNameOwnerFlags.NONE, lambda bus, _: Portal(bus), None, lambda *_: loop.quit()
)
loop.run()
