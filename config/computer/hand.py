"""computer's process while the access is on: does the chains of actions client.py sends.

One process, so that an action costs no start: it keeps the connections to sway, the
virtual keyboard and the accessibility bus, and what Claude saw last. It ends when the
access does (the file hub-computer is gone, changed, or its time is over).
"""

import base64
import json
import os
import re
import select
import socket
import subprocess
import sys
import time

import eyes
import ui
from keys import Keys, codes
from say import Stop
from sway import Sway, content

RUN = os.environ["XDG_RUNTIME_DIR"]
STATE = os.path.join(RUN, "hub-computer")
SOCKET = os.path.join(RUN, "hub-computer.sock")
INPUT = os.environ.get("HUB_INPUT", "/run/hub-input/last")  # changes when the user touches mouse or keyboard
LOG = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "hub/computer.log")
OFF = "off. Ask the user to press Super+Shift+Escape; do not switch it on yourself."
USER = "the user is using mouse or keyboard"

# action: how many arguments, how many more it may have, does it touch anything
ACTIONS = {
    "windows": (0, 0, False), "focus": (1, 0, True), "open": (1, 0, True),
    "ui": (0, 1, False), "read": (0, 1, False), "until": (1, 0, False), "tap": (1, 0, True), "set": (2, 0, True),
    "see": (0, 1, False), "zoom": (4, 0, False),
    "click": (2, 0, True), "right": (2, 0, True), "middle": (2, 0, True), "double": (2, 0, True), "move": (2, 0, True),
    "drag": (4, 0, True), "scroll": (1, 1, True), "fill": (3, 0, True), "type": (1, 0, True), "key": (1, 0, True),
    "settle": (0, 0, False), "wait": (1, 0, False),
}  # fmt: skip
NUMBERS = {"zoom": 4, "click": 2, "right": 2, "middle": 2, "double": 2, "move": 2, "drag": 4, "fill": 2}


def plan(args):
    """The chain, checked before any of it is done."""
    steps = []
    args = list(args)
    while args:
        name = args.pop(0)
        if name not in ACTIONS:
            raise Stop(f"unknown action: {name} (nothing was done; `computer help`)")
        need, more, _ = ACTIONS[name]
        if len(args) < need:
            raise Stop(f"{name} needs {need} arguments (nothing was done; `computer help`)")
        given = [args.pop(0) for _ in range(need)]
        while more and args and args[0] not in ACTIONS:
            given.append(args.pop(0))
            more -= 1
        if not all(a.isdecimal() for a in given[: NUMBERS.get(name, 0)]):
            raise Stop(f"{name} needs numbers: {' '.join(given)[:40]} (nothing was done)")
        if name == "key":
            for combo in given[0].split():
                codes(combo)
        if name == "scroll" and (given[0] not in ("up", "down", "left", "right") or not "".join(given[1:] or "1").isdecimal()):
            raise Stop("scroll up|down|left|right [n] (nothing was done)")
        if name == "wait" and not re.fullmatch(r"\d+(\.\d+)?", given[0]):
            raise Stop("wait SECONDS (nothing was done)")
        steps.append((name, given))
    return steps


def plain(text):
    return " ".join(re.sub(r"[^\w]+", " ", text.casefold()).split())


def best(words, things, name):
    """The things whose name fits the words best: the same, starting with them, with them in it."""
    want = plain(words)
    if not want:
        want, names = words.strip(), [(t, name(t).strip()) for t in things]
    else:
        names = [(t, plain(name(t))) for t in things]
    for fits in (lambda n: n == want, lambda n: n.startswith(want + " "), lambda n: f" {want} " in f" {n} ", lambda n: want in n):
        if found := [t for t, n in names if fits(n)]:
            return found
    return []


class Words:
    """Text found by reading the screen: can only be clicked."""

    role, editable = "text", False

    def __init__(self, words):
        self.words, self.name = words, " ".join(w[0] for w in words)

    def key(self):
        return self.role, self.name

    def line(self):
        return f"text {self.name[:80]}"

    def box(self, _content=None):
        left, top = min(w[1] for w in self.words), min(w[2] for w in self.words)
        right, bottom = max(w[1] + w[3] for w in self.words), max(w[2] + w[4] for w in self.words)
        return left, top, right - left, bottom - top

    def part(self, wanted):
        """Only the words asked for, of a line that has more."""
        want = plain(wanted).split()
        have = [plain(w[0]) for w in self.words]
        for i in range(len(have) - len(want) + 1):
            if want and have[i : i + len(want)] == want:
                return Words(self.words[i : i + len(want)])
        return self


class Glow:
    """The ring (glow.py); without it everything else still works."""

    def __init__(self):
        try:
            self.child = subprocess.Popen(["computer-helper", "glow"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        except OSError:
            self.child = None

    def tell(self, line):
        try:
            if self.child:
                self.child.stdin.write(line.encode() + b"\n")
                self.child.stdin.flush()
                return True
        except OSError:
            self.child = None
        return False

    def hide(self):
        if self.tell("hide") and select.select([self.child.stdout], [], [], 1)[0]:
            os.read(self.child.stdout.fileno(), 4096)
            time.sleep(0.03)  # until the screen is drawn without it


class Hand:
    def __init__(self):
        with open(STATE) as f:
            self.access = f.read()
        self.sway, self.keys, self.glow = Sway(), Keys(), Glow()
        ui.start()
        self.pointer = None  # where we put it, and when
        self.view = None  # the last picture: left, top, scale, width, height
        self.frame = None  # the last one that was whole
        self.found, self.found_in = {}, None  # what `ui` numbered, and in which window
        self.client = None

    # ── may we? ──────────────────────────────────────────────────────────────

    def active(self):
        try:
            with open(STATE) as f:
                return f.read() == self.access and time.time() < int(self.access)
        except (OSError, ValueError):
            return False

    def locked(self):
        found = subprocess.run(["pgrep", "swaylock"], capture_output=True, text=True).stdout.split()
        for pid in found:
            try:
                with open(f"/proc/{pid}/environ", "rb") as f:
                    sway = [v for v in f.read().split(b"\0") if v.startswith(b"SWAYSOCK=")]
            except OSError:
                return True
            if not sway or sway[0][9:].decode() == os.environ["SWAYSOCK"]:  # not that of another session
                return True
        return False

    def used(self):
        try:
            return os.stat(INPUT).st_mtime
        except OSError:
            return 0

    def check(self):
        """All through a chain: the stop key, the user's hands, a caller that is gone."""
        if not self.active():
            raise Stop(OFF)
        if self.since and self.used() > self.since:
            raise Stop(f"stopped, {USER}")
        if select.select([self.client], [], [], 0)[0]:
            raise Stop("the caller is gone")

    def quiet(self):
        """Before the first touch: the user just pressed Enter to allow it, so wait until the hands are gone."""
        end = time.monotonic() + 10
        while self.used() > time.time() - 1:
            if time.monotonic() > end:
                raise Stop(f"{USER}; try again when they say so")
            time.sleep(0.1)
            self.check()
        self.since = time.time()

    # ── looking ──────────────────────────────────────────────────────────────

    def window(self):
        window = self.sway.focused()
        if not window:
            raise Stop("no window is focused (`windows`, then `focus`)")
        return window

    def region(self, what=None):
        """The focused window, or a screen."""
        window = self.sway.focused()
        if window and not what:
            return content(window)
        outputs = self.sway.outputs()
        for o in outputs:
            if o["name"] == what or (what in (None, "screen") and o["focused"]):
                r = o["rect"]
                return r["x"], r["y"], r["width"], r["height"]
        raise Stop(f"no such screen: {what} (there are {', '.join(o['name'] for o in outputs)})")

    def still(self):
        """Before a look: let the window finish what the last action started."""
        if self.acted:
            time.sleep(0.1)
            region = self.region()
            eyes.settle(region, self.detail(region), self.check, 3)
            self.acted = False

    def detail(self, region):
        """The density of the screen it is on."""
        x, y = region[0] + region[2] // 2, region[1] + region[3] // 2
        for o in self.sway.outputs():
            r = o["rect"]
            if r["x"] <= x < r["x"] + r["width"] and r["y"] <= y < r["y"] + r["height"]:
                return o["scale"]
        return 1.0

    def shoot(self, region):
        self.glow.hide()
        try:
            return eyes.Frame(region, self.detail(region))
        finally:
            self.glow.tell("show")

    def show(self, frame, box=None, most=1.0):
        left, top, width, height = box or (0, 0, frame.width, frame.height)
        d = frame.density
        scale = eyes.fit(width / d, height / d, most)
        pixels = frame.scaled(scale, box)
        self.view = frame.region[0] + left / d, frame.region[1] + top / d, scale, pixels.get_width(), pixels.get_height()
        self.picture = eyes.jpeg(pixels)

    def see(self, what=None):
        self.still()
        region = self.region(None if what == "new" else what)
        frame = self.shoot(region)
        before, self.frame = self.frame, frame
        if what != "new" or not before or before.region != region or before.density != frame.density:
            return self.show(frame)
        box = frame.changed(before)
        if not box:
            self.out.append("nothing changed since the last picture")
        else:
            self.show(frame, box if box[2] * box[3] < 0.6 * frame.width * frame.height else None)

    def zoom(self, x, y, w, h):
        left, top = self.point(x, y)
        region = left, top, max(8, round(int(w) / self.view[2])), max(8, round(int(h) / self.view[2]))
        frame = self.shoot(region)
        self.show(frame, most=max(frame.density, 2.0))

    def point(self, x, y):
        if not self.view:
            raise Stop("take a picture first (see)")
        left, top, scale, width, height = self.view
        x, y = int(x), int(y)
        if x >= width or y >= height:
            raise Stop(f"{x} {y} is outside the last picture ({width}x{height})")
        return round(left + x / scale), round(top + y / scale)

    def texts(self, window):
        self.glow.hide()
        try:
            return [Words(line) for line in eyes.ocr(content(window), self.detail(content(window)))]
        finally:
            self.glow.tell("show")

    def number(self, thing):
        n = len(self.found) + 1
        self.found[n] = thing
        return f"{n} {thing.line()}"

    def ui(self, words=None):
        self.still()
        window = self.window()
        things = ui.parts(window) or self.texts(window)
        if words == "new" and self.found_in == window["id"]:
            known = {t.key() for t in self.found.values()} | self.known
            things = [t for t in things if t.key() not in known]
            if not things:
                self.out.append("nothing new")
                return
        else:
            self.found, self.found_in, self.known = {}, window["id"], {t.key() for t in things}
            if words and words != "new":
                things = [t for t in things if plain(words) in plain(t.line())]
        self.known |= {t.key() for t in things}
        self.out += [self.number(t) for t in things[:60]]
        if len(things) > 60:
            self.out.append(f"... {len(things) - 60} more: `ui WORDS`")
        if not things:
            self.out.append("nothing found")

    def read(self, words=None):
        self.still()
        window = self.window()
        lines = ui.lines(window) or [t.name for t in self.texts(window)]
        if words:
            lines = [line for line in lines if plain(words) in plain(line)]
        text = "\n".join(line[:500] for line in lines) or "nothing found"
        self.out.append(text if len(text) <= 4000 else text[:4000] + "\n... more: `read WORDS`, or scroll")

    def until(self, words):
        """Wait for a text to show: in a title, by name, or read from the screen."""
        end, before = time.monotonic() + 20, None
        while time.monotonic() < end:
            self.check()
            window = self.sway.focused()
            if window:
                if plain(words) in plain(window["title"]):
                    return
                region = content(window)
                frame = eyes.Frame(region, self.detail(region))
                if not before or not frame.same(before):
                    before = frame
                    lines = ui.lines(window) or [t.name for t in self.texts(window)]
                    if any(plain(words) in plain(line) for line in lines):
                        return
            time.sleep(0.25)
        raise Stop(f"{words!r} did not show within 20 s")

    # ── touching ─────────────────────────────────────────────────────────────

    def glide(self, x, y, pointer=True):
        """Move there so that the eye can follow, faster the further it is."""
        if self.pointer and self.used() < self.pointer[2]:
            from_x, from_y, _ = self.pointer
        else:  # the user moved it, and nobody can ask where it is
            left, top, width, height = self.region()
            from_x, from_y = left + width // 2, top + height // 2
        distance = ((x - from_x) ** 2 + (y - from_y) ** 2) ** 0.5
        length = min(0.35, 0.12 + distance / 5000) if distance > 3 else 0
        begin = time.monotonic()
        while True:
            t = min(1, (time.monotonic() - begin) / length) if length else 1
            eased = t * t * (3 - 2 * t)
            at = (x, y) if t == 1 else (round(from_x + (x - from_x) * eased), round(from_y + (y - from_y) * eased))
            if pointer:
                self.sway.run(f"seat - cursor set {at[0]} {at[1]}")
            self.glow.tell(f"at {at[0]} {at[1]}")
            if t == 1:
                break
            self.check()
            time.sleep(0.012)
        self.pointer = x, y, time.time()

    def press(self, button="left", times=1):
        self.glow.tell("press")
        time.sleep(0.03)  # the window has to see the pointer first
        for i in range(times):
            if i:
                time.sleep(0.06)
            self.keys.button(button, 1)
            time.sleep(0.02)
            self.keys.button(button, 0)

    def click(self, x, y, button="left", times=1):
        self.glide(*self.point(x, y))
        self.press(button, times)

    def pick(self, which, editable=False):
        """What `tap` and `set` mean: a number from `ui`, or words."""
        window = self.window()
        if which.isdecimal() and int(which) in self.found:
            if self.found_in != window["id"]:
                raise Stop("another window is focused now (run `ui` again)")
            thing = self.found[int(which)]
            if isinstance(thing, ui.Part) and not thing.there():
                raise Stop("the window changed (run `ui` again)")
            return window, thing
        self.still()
        things = [p for p in ui.parts(window) if p.editable or not editable]
        found = best(which, things, lambda t: t.name)
        if not found and not editable:
            found = [t.part(which) for t in best(which, self.texts(window), lambda t: t.name)]
        if not found:
            raise Stop(f"no {'field' if editable else 'button or text'} {which!r} in {window['app']} (`ui`, `see`)")
        if len(found) > 1:
            self.found, self.found_in, self.known = {}, window["id"], set()
            raise Stop(f"{which!r} is there {len(found)} times, use a number:\n" + "\n".join(self.number(t) for t in found[:12]))
        return window, found[0]

    def middle(self, window, thing):
        box = thing.box(content(window))
        return box and (box[0] + box[2] // 2, box[1] + box[3] // 2)

    def tap(self, which):
        window, thing = self.pick(which)
        at = self.middle(window, thing)
        if isinstance(thing, Words):
            self.glide(*at)
            return self.press()
        if at:
            self.glide(*at, pointer=False)
            self.glow.tell("press")
        self.check()
        if thing.focus() if thing.editable else thing.act():
            return
        if not at:
            raise Stop("it cannot be pressed by name (use `see` and `click`)")
        self.glide(*at)
        self.press()

    def set(self, which, text):
        window, thing = self.pick(which, editable=True)
        if thing.role == "password":
            raise Stop("passwords are the user's to type")
        if not thing.editable:
            raise Stop("that is no field (use `see` and `fill X Y TEXT`)")
        at = self.middle(window, thing)
        if at:
            self.glide(*at, pointer=False)
        self.check()
        if thing.put(text):
            return
        if not thing.focus() or not thing.focused():
            if not at:
                raise Stop("it takes no text by name (use `see` and `fill X Y TEXT`)")
            self.glide(*at)
            self.press()
        self.replace(text)

    def replace(self, text):
        time.sleep(0.08)
        self.keys.press("ctrl+a")
        if text:
            self.keys.type(text, self.check)
        else:
            self.keys.press("delete")

    def scroll(self, way, count="5"):
        dx, dy = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}[way]
        left, top, width, height = self.region()
        x, y = self.pointer[:2] if self.pointer else (-1, -1)
        if not (left <= x < left + width and top <= y < top + height):
            self.glide(left + width // 2, top + height // 2)
        for _ in range(min(int(count), 100)):
            self.check()
            self.keys.scroll(dx * 15, dy * 15)
            time.sleep(0.012)

    def do(self, name, args):
        if name in ("click", "right", "middle", "double"):
            self.click(*args, {"right": "right", "middle": "middle"}.get(name, "left"), 2 if name == "double" else 1)
        elif name == "move":
            self.glide(*self.point(*args))
        elif name == "drag":
            end = self.point(*args[2:])
            self.glide(*self.point(*args[:2]))
            self.keys.button("left", 1)
            try:
                time.sleep(0.08)
                self.glide(*end)
                time.sleep(0.08)
            finally:
                self.keys.button("left", 0)  # whatever happened, not left held down
        elif name == "fill":
            self.click(*args[:2])
            self.replace(args[2])
        elif name == "type":
            self.keys.type(args[0], self.check)
        elif name == "key":
            for combo in args[0].split():
                self.check()
                self.keys.press(combo)
                time.sleep(0.02)
        elif name == "windows":
            for w in self.sway.windows():
                mark = " *" if w["focused"] else ""
                self.out.append(f"{w['id']} {w['screen']} ws{w['space']}{mark} {w['app']}: {w['title'][:60]}")
        elif name == "settle":
            self.acted = False
            region = self.region()
            if not eyes.settle(region, self.detail(region), self.check, 15):
                self.out.append("still changing after 15 s")
        elif name == "wait":
            end = time.monotonic() + min(float(args[0]), 60)
            while (left := end - time.monotonic()) > 0:
                time.sleep(min(0.1, left))
                self.check()
        else:
            getattr(self, name)(*args)

    def focus(self, which):
        windows = self.sway.windows()
        if which.isdecimal():
            found = [w for w in windows if w["id"] == int(which)]
        else:
            found = best(which, windows, lambda w: w["app"]) or best(which, windows, lambda w: w["title"])
        if len(found) != 1:
            many = "".join(f"\n{w['id']} {w['app']}: {w['title'][:60]}" for w in found)
            raise Stop(f"{len(found)} windows fit {which!r}{many}" if found else f"no window {which!r} (`windows`)")
        self.sway.run(f"[con_id={found[0]['id']}] focus")

    def open(self, command):
        """Start a program as sway does (a shell of Claude's has an environment some do not start in)."""
        before = {w["id"] for w in self.sway.windows()}
        titles = {w["id"]: w["title"] for w in self.sway.windows()}
        self.sway.run(f"exec {command}")
        end = time.monotonic() + 20
        while time.monotonic() < end:
            time.sleep(0.1)
            self.check()
            for w in self.sway.windows():
                # a new window, or one that is there already and took it (a browser's new tab)
                if w["id"] not in before or (w["focused"] and w["title"] != titles[w["id"]]):
                    self.sway.run(f"[con_id={w['id']}] focus")
                    self.acted = True
                    self.still()
                    return
        raise Stop("no window opened within 20 s (`windows`)")

    # ── a chain ──────────────────────────────────────────────────────────────

    def note(self, name, args):
        """When, in which program, what. Never the text typed."""
        if name in ("type", "set", "fill"):
            said = f"({len(args[-1])} characters)"
            if name == "fill":
                said = f"{args[0]} {args[1]} {said}"
        elif name == "key":
            # lone letters could spell out what was typed
            said = " ".join(k if re.search(r"(ctrl|alt|super)\+|^\w{2,}$", k.lower()) else "(one)" for k in args[0].split())
        elif name in ("ui", "read", "until"):
            said = ""
        elif name == "open":
            said = args[0].split(" ")[0]
        else:
            said = " ".join(args)[:60]
        window = self.sway.focused()
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(os.open(LOG, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), "a") as f:
            f.write(f"{time.strftime('%F %T')} {window['app'] if window else '-'} {name} {said}".replace("\n", " ").rstrip() + "\n")

    def chain(self, args):
        self.out, self.picture, self.since, self.acted = [], None, None, False
        error, touched, looked = "", False, False
        steps, done = [], 0
        try:
            steps = plan(args)
            for name, given in steps:
                self.check()
                if self.locked():
                    raise Stop("the screen is locked")
                touches = ACTIONS[name][2]
                if touches and not self.since:
                    self.quiet()
                self.note(name, given)
                self.do(name, given)
                if touches:
                    self.acted = touched = True
                looked = not touches and name not in ("wait", "settle", "until")
                done += 1
            if touched and not looked:  # a cheap answer to "did it work?"
                time.sleep(0.15)
                window = self.sway.focused()
                self.out.append(f"now: {window['app']}: {window['title'][:80]}" if window else "now: no window focused")
        except Stop as stop:
            error = str(stop)
            if len(steps) > 1 and done < len(steps):
                before = "the ones before it are done" if done else "nothing was done"
                error = f"at action {done + 1} of {len(steps)} ({steps[done][0]}; {before}): {error}"
        finally:
            self.glow.tell("rest")
        picture = base64.b64encode(self.picture).decode() if self.picture else None
        return {"text": self.out, "picture": picture, "error": error}

    def serve(self):
        try:
            os.unlink(SOCKET)
        except FileNotFoundError:
            pass
        server = socket.socket(socket.AF_UNIX)
        server.bind(SOCKET)
        os.chmod(SOCKET, 0o600)
        server.listen()
        while self.active():
            if not select.select([server], [], [], 1)[0]:
                self.keys.pump()
                continue
            self.client, _ = server.accept()
            with self.client:
                self.client.settimeout(5)
                try:
                    data = b""
                    while not data.endswith(b"\n"):
                        part = self.client.recv(65536)
                        if not part:
                            break
                        data += part
                    if data.endswith(b"\n"):
                        self.client.sendall(json.dumps(self.chain(json.loads(data))).encode() + b"\n")
                except (TimeoutError, BrokenPipeError, ConnectionResetError):
                    pass  # the caller is gone


if __name__ == "__main__":
    if not os.path.exists(STATE):
        sys.exit(OFF)
    hand = Hand()
    try:
        hand.serve()
    finally:
        if hand.glow.child:
            hand.glow.child.kill()
