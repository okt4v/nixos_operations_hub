"""computer's way by name: a window's buttons, fields and text over the accessibility bus (AT-SPI)."""

import time

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, GLib  # noqa: E402

State = Atspi.StateType
SHORT = {"push button": "button", "toggle button": "button", "check box": "check", "radio button": "radio",
         "page tab": "tab", "combo box": "choice", "menu item": "item", "check menu item": "item",
         "radio menu item": "item", "list item": "item", "tree item": "item", "table cell": "cell",
         "password text": "password", "spin button": "number", "button": "button", "link": "link", "entry": "field",
         "menu": "menu", "slider": "slider", "switch": "switch"}  # fmt: skip
SECONDS = 4  # for one look through a window; a web page can have thousands of parts


def start():
    Atspi.init()
    Atspi.set_timeout(1000, 3000)  # a stuck program must not hang us


def children(node, most=1000):
    for i in range(min(node.get_child_count(), most)):
        try:
            child = node.get_child_at_index(i)
        except GLib.Error:
            continue
        if child:
            yield child


def window_of(window):
    """The accessible window of a sway window; None if the program offers none."""
    for app in children(Atspi.get_desktop(0)):
        try:
            if app.get_process_id() != window["pid"]:
                continue
            found = list(children(app))
            for test in (
                lambda w: w.get_name() == window["title"],
                lambda w: w.get_state_set().contains(State.ACTIVE),
                lambda w: True,
            ):
                for w in found:
                    if test(w):
                        w.clear_cache()  # nothing here listens for changes
                        return w
        except GLib.Error:
            continue
    return None


def walk(root):
    """Everything in a window that shows, in order, with its states."""
    end = time.monotonic() + SECONDS
    stack = [root]
    while stack and time.monotonic() < end:
        node = stack.pop()
        try:
            states = node.get_state_set()
            if node is not root and not states.contains(State.SHOWING):
                continue
            if node is not root:
                yield node, states
            stack += reversed(list(children(node)))
        except GLib.Error:  # gone while we looked
            continue


def text_of(node, most=2000):
    iface = node.get_text_iface()
    if not iface:
        return ""
    return Atspi.Text.get_text(iface, 0, min(Atspi.Text.get_character_count(iface), most)).replace("￼", "")


def label(node, editable):
    name = node.get_name() or node.get_description()
    if name or not editable:
        return name or ""
    for relation in node.get_relation_set() or []:
        if relation.get_relation_type() == Atspi.RelationType.LABELLED_BY and relation.get_n_targets():
            target = relation.get_target(0)
            return target.get_name() or text_of(target, 80)
    return (node.get_attributes() or {}).get("placeholder-text", "")


def soon(test):
    """A browser's page is another process: what was asked for is there a moment later."""
    end = time.monotonic() + 0.5
    while not (done := test()) and time.monotonic() < end:
        time.sleep(0.02)
    return done


def extents(node):
    iface = node.get_component_iface()
    at = iface and Atspi.Component.get_extents(iface, Atspi.CoordType.WINDOW)
    return at if at and at.width > 0 and at.height > 0 else None


class Part:
    """A button or field found by name."""

    def __init__(self, node, states, root):
        self.node, self.root = node, root
        role = node.get_role_name()
        usable = states.contains(State.SENSITIVE) or states.contains(State.ENABLED)  # programs set one or both
        self.editable = states.contains(State.EDITABLE) and usable
        self.role = SHORT.get(role) or ("field" if self.editable else None)
        if not self.role:
            return
        self.name = " ".join(label(node, self.editable).split())
        self.value = text_of(node, 40) if self.editable and self.role != "password" else ""
        self.marks = [w for s, w in ((State.CHECKED, "on"), (State.SELECTED, "selected")) if states.contains(s)]
        if not usable:
            self.marks.append("greyed out")

    def key(self):
        return self.role, self.name, self.value, tuple(self.marks)

    def line(self):
        return (
            f"{self.role} {self.name[:60]}"
            + (f" = {self.value!r}" if self.value else "")
            + (f" ({', '.join(self.marks)})" if self.marks else "")
        )

    def there(self):
        """Still the same thing, and still to be seen?"""
        try:
            self.node.clear_cache()
            states = self.node.get_state_set()
            now = Part(self.node, states, self.root)
            return states.contains(State.SHOWING) and (now.role, now.role and now.name) == (self.role, self.name)
        except GLib.Error:
            return False

    def box(self, content):
        """Left, top, width, height on the screen; None if the program does not say."""
        try:
            # Firefox works positions out only when first asked
            at = soon(lambda: extents(self.node))
            window = extents(self.root)  # it counts from the shadow's corner, not the window's
        except GLib.Error:
            return None
        if not at:
            return None
        x, y = (at.x - window.x, at.y - window.y) if window else (at.x, at.y)
        if not (0 <= x + at.width // 2 < content[2] and 0 <= y + at.height // 2 < content[3]):
            return None
        return content[0] + x, content[1] + y, at.width, at.height

    def act(self):
        """Let the program press it; False if it has no way to."""
        try:
            iface = self.node.get_action_iface()
            return bool(iface and Atspi.Action.get_n_actions(iface) and Atspi.Action.do_action(iface, 0))
        except GLib.Error:
            return False

    def focus(self):
        try:
            iface = self.node.get_component_iface()
            return bool(iface and Atspi.Component.grab_focus(iface))
        except GLib.Error:
            return False

    def focused(self):
        def now():
            self.node.clear_cache()
            return self.node.get_state_set().contains(State.FOCUSED)

        return soon(now)

    def put(self, text):
        """Replace the text; False if the program did not take it."""
        try:
            iface = self.node.get_editable_text_iface()
            return bool(
                iface
                and Atspi.EditableText.set_text_contents(iface, text)
                and soon(lambda: text_of(self.node, len(text) + 10).strip() == text.strip())
            )
        except GLib.Error:
            return False


def parts(window):
    """The buttons and fields of a window."""
    root = window_of(window)
    found = []
    for node, states in walk(root) if root else ():
        try:
            part = Part(node, states, root)
        except GLib.Error:
            continue
        if not part.role or not (part.name or part.editable):
            continue
        # a list item around a link of the same name: one is enough
        if found and part.name and found[-1].name == part.name and found[-1].role in ("item", "cell"):
            found.pop()
        found.append(part)
    return found


def lines(window):
    """The text of a window, as far as it shows."""
    root = window_of(window)
    found = []
    for node, _ in walk(root) if root else ():
        try:
            if node.get_role_name() == "password text":
                continue
            text = text_of(node).strip() or (node.get_name() or "").strip()
        except GLib.Error:
            continue
        for line in text.splitlines():
            if line.strip() and line.strip() not in found[-3:]:
                found.append(line.strip())
    return found
