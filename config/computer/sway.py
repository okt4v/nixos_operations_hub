"""sway over its socket, without starting swaymsg for every question."""

import json
import os
import socket
import struct


class Sway:
    RUN, OUTPUTS, TREE = 0, 3, 4

    def __init__(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect(os.environ["SWAYSOCK"])

    def read(self, size):
        data = b""
        while len(data) < size:
            part = self.sock.recv(size - len(data))
            if not part:
                raise OSError("sway is gone")
            data += part
        return data

    def ask(self, kind, text=""):
        body = text.encode()
        self.sock.sendall(b"i3-ipc" + struct.pack("=II", len(body), kind) + body)
        size, _ = struct.unpack("=II", self.read(14)[6:])
        return json.loads(self.read(size))

    def run(self, command):
        return all(r.get("success") for r in self.ask(self.RUN, command))

    def outputs(self):
        return [o for o in self.ask(self.OUTPUTS) if o.get("active")]

    def windows(self):
        """Every window, with its screen and workspace."""
        found = []

        def walk(node, screen, space):
            if node["type"] == "output":
                screen = node["name"]
            elif node["type"] == "workspace":
                space = node["name"]
            if node.get("pid"):
                app = node.get("app_id") or (node.get("window_properties") or {}).get("class") or "?"
                found.append(node | {"screen": screen, "space": space, "app": app, "title": node.get("name") or ""})
            for child in node.get("nodes", []) + node.get("floating_nodes", []):
                walk(child, screen, space)

        walk(self.ask(self.TREE), "", "")
        return found

    def focused(self):
        return next((w for w in self.windows() if w["focused"]), None)


def content(window):
    """The window without its border: left, top, width, height on the screen."""
    rect, inner = window["rect"], window["window_rect"]
    if not inner["width"]:
        return rect["x"], rect["y"], rect["width"], rect["height"]
    return rect["x"] + inner["x"], rect["y"] + inner["y"], inner["width"], inner["height"]
