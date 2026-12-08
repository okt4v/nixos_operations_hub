"""computer's keyboard: `keys.py type TEXT` and `keys.py key ctrl+s`.

The virtual US keyboard of modules/phone-input.py, which X11 programs read
right too (wtype's own key numbers they do not).
"""

import importlib.util
import os
import sys
import time

here = os.path.dirname(os.path.realpath(__file__))
spec = importlib.util.spec_from_file_location("phone_input", os.path.join(here, "../../modules/phone-input.py"))
phone = importlib.util.module_from_spec(spec)
spec.loader.exec_module(phone)

MODS = {"ctrl": 29, "shift": 42, "alt": 56, "altgr": 100, "super": 125}
NAMED = {"return": 28, "enter": 28, "tab": 15, "escape": 1, "esc": 1, "backspace": 14, "delete": 111, "space": 57,
         "up": 103, "down": 108, "left": 105, "right": 106, "home": 102, "end": 107, "page_up": 104, "page_down": 109,
         "insert": 110} | {f"f{n}": c for n, c in enumerate([*range(59, 69), 87, 88], 1)}  # fmt: skip


def keysym(char):
    if char in "\n\t":
        return 0xFF0D if char == "\n" else 0xFF09
    return ord(char) if ord(char) < 256 or char == "€" else 0x01000000 + ord(char)


def code(name):
    if name.lower() in NAMED:
        return NAMED[name.lower()]
    if len(name) == 1 and ord(name.lower()) in phone.ASCII:
        return phone.ASCII[ord(name.lower())][0]
    sys.exit(f"computer: unknown key: {name}")


def used_since(since):
    """Has the user touched anything since then? (modules/computer-input.py)"""
    try:
        return bool(since) and os.stat(os.environ.get("HUB_INPUT", "/run/hub-input/last")).st_mtime > float(since)
    except OSError:
        return False


def main(what, arg):
    if what == "key":
        *mods, last = arg.split("+")
        if bad := [m for m in mods if m.lower() not in MODS]:
            sys.exit(f"computer: unknown modifier: {bad[0]}")
        codes = [MODS[m.lower()] for m in mods] + [code(last)]
    keyboard = phone.Input()
    time.sleep(0.05)  # the window has to learn of the new keyboard
    if what == "type":
        for char in arg:
            if used_since(os.environ.get("HUB_SINCE")):
                sys.exit("computer: stopped, the user is using mouse or keyboard")
            keyboard.sym(keysym(char))
            time.sleep(0.005)
    else:
        for c in codes:
            keyboard.code(c, 1)
        for c in reversed(codes):
            keyboard.code(c, 0)
    time.sleep(0.1)  # let it arrive before the connection closes


main(*sys.argv[1:3])
