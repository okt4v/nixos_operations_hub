"""computer's way by name: the focused window's buttons and fields as text.

`ui.py list [words]`, `ui.py tap N`, `ui.py set N TEXT`, over the accessibility
bus (AT-SPI). A tap asks the program itself, so no position is needed.
"""

import json
import os
import subprocess
import sys

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, GLib  # noqa: E402

RUN = os.environ["XDG_RUNTIME_DIR"]
SEEN = os.path.join(RUN, "hub-computer.ui")
LIMIT = 80
ROLES = {"button", "push button", "toggle button", "check box", "radio button", "link", "entry", "text",
         "password text", "menu", "menu item", "check menu item", "radio menu item", "page tab", "combo box",
         "list item", "spin button", "slider", "switch", "tree item", "table cell"}  # fmt: skip


def die(message):
    sys.exit(f"computer: {message}")


def focused():
    tree = json.loads(subprocess.check_output(["swaymsg", "-t", "get_tree"]))
    stack = [tree]
    while stack:
        node = stack.pop()
        if node.get("focused") and node.get("pid"):
            return node
        stack += node.get("nodes", []) + node.get("floating_nodes", [])
    die("no focused window")


def children(node):
    for i in range(min(node.get_child_count(), 500)):
        child = node.get_child_at_index(i)
        if child:
            yield i, child


def window_of(node):
    desktop = Atspi.get_desktop(0)
    for _, app in children(desktop):
        if app.get_process_id() != node["pid"]:
            continue
        windows = [w for _, w in children(app)]
        for test in (
            lambda w: w.get_name() == node.get("name"),
            lambda w: w.get_state_set().contains(Atspi.StateType.ACTIVE),
            lambda w: True,
        ):
            for w in windows:
                if test(w):
                    return w
    die("this program offers no names (use `see`; it may need to be started again)")


def value(node):
    text = node.get_text_iface()
    if not text or node.get_role_name() == "password text":
        return ""
    return Atspi.Text.get_text(text, 0, min(Atspi.Text.get_character_count(text), 40))


def walk(node, path, depth=0):
    for i, child in children(node):
        try:
            states = child.get_state_set()
            if not states.contains(Atspi.StateType.SHOWING):
                continue
            yield [*path, i], child, states
            if depth < 40:
                yield from walk(child, [*path, i], depth + 1)
        except GLib.Error:  # gone while we looked
            continue


def listing(words):
    found = []
    for path, node, states in walk(window_of(focused()), []):
        role, name = node.get_role_name(), node.get_name() or node.get_description() or ""
        editable = states.contains(Atspi.StateType.EDITABLE)
        if role not in ROLES and not editable:
            continue
        held = value(node) if editable else ""
        if words.lower() not in f"{role} {name} {held}".lower() or not (name or editable):
            continue
        found.append({"path": path, "role": role, "name": name})
        extra = f" = {held!r}" if held else ""
        extra += " (checked)" if states.contains(Atspi.StateType.CHECKED) else ""
        print(f"{len(found)} {role} {name[:60]!r}{extra}")
        if len(found) == LIMIT:
            print("... more: narrow it with `ui WORDS`")
            break
    if not found:
        print("nothing found by name (use `see`)")
    with open(SEEN, "w") as f:
        json.dump({"window": focused()["id"], "found": found}, f)


def element(number):
    try:
        with open(SEEN) as f:
            seen = json.load(f)
        want = seen["found"][int(number) - 1] if int(number) > 0 else None
    except (OSError, ValueError, IndexError):
        want = None
    if not want:
        die("no such number (run `ui` first)")
    sway = focused()
    if sway["id"] != seen["window"]:
        die("another window is focused now (run `ui` again)")
    node = window_of(sway)
    for i in want["path"]:
        node = node.get_child_at_index(i)
        if not node:
            die("the window changed (run `ui` again)")
    if node.get_role_name() != want["role"] or (node.get_name() or node.get_description() or "") != want["name"]:
        die("the window changed (run `ui` again)")
    return sway, node


def centre(sway, node):
    """Where it is on the screen, also put where the glow looks; None if unknown."""
    box = node.get_component_iface()
    if not box:
        return None
    at = Atspi.Component.get_extents(box, Atspi.CoordType.WINDOW)
    if at.width <= 0 or at.height <= 0:
        return None
    x = sway["rect"]["x"] + sway["window_rect"]["x"] + at.x + at.width // 2
    y = sway["rect"]["y"] + sway["window_rect"]["y"] + at.y + at.height // 2
    with open(os.path.join(RUN, "hub-computer.pos"), "w") as f:
        f.write(f"{x} {y}")
    return x, y


def tap(number):
    sway, node = element(number)
    at = centre(sway, node)
    action = node.get_action_iface()
    if action and Atspi.Action.get_n_actions(action) and Atspi.Action.do_action(action, 0):
        return
    if not at:
        die("it cannot be pressed by name (use `see` and `click`)")
    for command in (f"set {at[0]} {at[1]}", "press button1", "release button1"):
        subprocess.run(["swaymsg", "-q", f"seat - cursor {command}"], check=True)


def put(number, text):
    sway, node = element(number)
    if node.get_role_name() == "password text":
        die("passwords are the user's to type")
    centre(sway, node)
    edit = node.get_editable_text_iface()
    if edit and Atspi.EditableText.set_text_contents(edit, text) and value(node) == text[:40]:
        return
    box = node.get_component_iface()
    if not box or not Atspi.Component.grab_focus(box):
        die("it takes no text by name (use `fill`)")
    keys = os.path.join(os.path.dirname(os.path.realpath(__file__)), "keys.py")
    subprocess.run([sys.executable, keys, "key", "ctrl+a"], check=True)
    subprocess.run([sys.executable, keys, "type", text], check=True)


def main(what, *args):
    Atspi.init()
    Atspi.set_timeout(1000, 3000)  # a stuck program must not hang us
    if what == "list":
        listing(" ".join(args))
    elif what == "tap":
        tap(args[0])
    else:
        put(args[0], args[1])


main(*sys.argv[1:])
