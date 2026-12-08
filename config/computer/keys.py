"""computer's keyboard and mouse buttons: the virtual ones of modules/phone-input.py,
which X11 programs read right too (wtype's own key numbers they do not)."""

import importlib.util
import os
import time

from gi.repository import GLib
from say import Stop

here = os.path.dirname(os.path.realpath(__file__))
spec = importlib.util.spec_from_file_location("phone_input", os.path.join(here, "../../modules/phone-input.py"))
phone = importlib.util.module_from_spec(spec)
spec.loader.exec_module(phone)

MODS = {"ctrl": 29, "shift": 42, "alt": 56, "altgr": 100, "super": 125}
NAMED = {"return": 28, "enter": 28, "tab": 15, "escape": 1, "esc": 1, "backspace": 14, "delete": 111, "space": 57,
         "up": 103, "down": 108, "left": 105, "right": 106, "home": 102, "end": 107, "page_up": 104, "page_down": 109,
         "pageup": 104, "pagedown": 109, "insert": 110}  # fmt: skip
NAMED |= {f"f{n}": c for n, c in enumerate([*range(59, 69), 87, 88], 1)}
BUTTONS = {"left": 0x110, "right": 0x111, "middle": 0x112}


def keysym(char):
    if char in "\n\t":
        return 0xFF0D if char == "\n" else 0xFF09
    return ord(char) if ord(char) < 256 or char == "€" else 0x01000000 + ord(char)


def codes(combo):
    """`ctrl+shift+t` as key codes, modifiers first."""
    *mods, last = combo.lower().split("+") if not combo.endswith("+") else [*combo.lower()[:-1].split("+")[:-1], "="]
    for mod in mods:
        if mod not in MODS:
            raise Stop(f"unknown modifier: {mod}")
    if last in NAMED:
        code = NAMED[last]
    elif len(last) == 1 and ord(last) in phone.ASCII:
        code = phone.ASCII[ord(last)][0]
    else:
        raise Stop(f"unknown key: {last}")
    return [MODS[m] for m in mods] + [code]


class Keys:
    def __init__(self):
        self.input = phone.Input()

    def pump(self):
        """Read what the compositor sent; if it is gone, so are we."""
        while GLib.MainContext.default().iteration(False):
            pass

    def press(self, combo):
        self.pump()
        pressed = codes(combo)
        for code in pressed:
            self.input.code(code, 1)
        for code in reversed(pressed):
            self.input.code(code, 0)

    def type(self, text, check):
        self.pump()
        for i, char in enumerate(text):
            if i % 10 == 0:
                check()
            self.input.sym(keysym(char))
            time.sleep(0.003)

    def button(self, name, down):
        self.input.button(BUTTONS[name], down)

    def scroll(self, dx, dy):
        self.input.axis(dx, dy)
