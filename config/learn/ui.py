"""ui: what learn's terminal commands share: colours, the "Claude is …" line, keys, the editor, topic names."""

import atexit
import contextlib
import os
import shutil
import subprocess
import sys
import termios
import time
import tty

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import learn as L  # noqa: E402

TTY = sys.stdout.isatty()
_claude = L.claude


def _claude_clear(*a, **k):  # the "Claude is …" line goes once the answer is there
    out = _claude(*a, **k)
    if TTY:
        print("\r\033[K", end="", flush=True)
    return out


L.claude = _claude_clear


def c(code, s):
    return f"\033[{code}m{s}\033[0m" if TTY else s


def dim(s):
    return c("2", s)


def bold(s):
    return c("1", s)


def acc(s):
    return c("1;33", s)


def ok(s):
    return c("32", s)


def bad(s):
    return c("31", s)


def busy(msg):
    if TTY:
        print(dim(msg), end="\r", flush=True)


def die(msg):
    print("learn: " + msg, file=sys.stderr)
    sys.exit(1)


def need_root():
    if not os.path.isdir(L.ROOT) or not L.subjects():
        made = L.init()
        if made:
            print(dim(f"made {L.ROOT}: " + ", ".join(made)), file=sys.stderr)  # stdout may be JSON


def known(s):
    """A subject as its folder is called, however it was typed (franzoesisch, Französisch)."""
    return s if s.startswith("@") else next((x for x in L.subjects(every=True) if L.plain(x) == L.plain(s)), s)  # @quant is a space


def where_arg(a, need_topic=True):
    if not a:
        die("which topic? <subject>/<topic>, e.g. mathe/integralrechnung (learn topics lists them)")
    s, _, t = a.partition("/")
    s = known(s)
    if s not in L.subjects(every=True):
        close = [x for x in L.subjects() if x.startswith(s[:3])]
        die(f"no subject '{s}'" + (f" (did you mean {close[0]}?)" if close else f" ({' '.join(L.subjects())})"))
    if need_topic and not t:
        die(f"which topic of {s}? learn topics {s}")
    if t:
        names = {r["slug"]: r for r in L.topic_table(s)}
        t = next((k for k in names if L.plain(k) == L.plain(t)), t)  # saeuren-und-basen is säuren-und-basen
        if L.slug(t) not in names:
            hits = [k for k in names if L.plain(t) in L.plain(k)]
            if len(hits) == 1:
                t = hits[0]
            elif hits:
                die(f"'{t}' fits several: {' '.join(hits)}")
            else:
                t = L.slug(t)  # a new topic: its file is made when something is written to it
        else:
            t = L.slug(t)
    return s, t


def key():
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        ch = sys.stdin.read(1)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
    if ch == "\x03":
        raise KeyboardInterrupt
    return ch


UNSENT = os.path.expanduser("~/.cache/learn/unsent")  # what you wrote, until what Claude made of it is stored
_unsent = []


def _still_unsent():
    for path, again in _unsent:
        if os.path.exists(path):
            print(f"learn: what you wrote is kept in {path}" + (f"; again: {again.format(path=path)}" if again else ""), file=sys.stderr)


atexit.register(_still_unsent)


def written(text):
    """What was typed into an editor's file: without the %% lines."""
    return "\n".join(ln for ln in text.splitlines() if not ln.startswith("%%")).strip()


def editor_cmd():
    """The editor: $EDITOR, but never nano (or pico): nvim then."""
    e = os.environ.get("EDITOR", "").strip()
    return "nvim" if not e or os.path.basename(e.split()[0]) in ("nano", "pico", "rnano") else e


def editor(text="", suffix=".md", again="", raw=False):
    """Your text from $EDITOR: (text, seconds), with raw also the file as it was. The file stays in UNSENT until sent() is called:
    when Claude fails or the program stops, nothing typed is lost (again: the command that takes it, with {path})."""
    os.makedirs(UNSENT, exist_ok=True)
    path = os.path.join(UNSENT, f"{time.strftime('%Y-%m-%d-%H%M%S')}-{os.getpid()}{suffix}")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    t0 = time.time()
    subprocess.run([editor_cmd(), path])
    with open(path, encoding="utf-8") as f:
        out = f.read()
    if written(out) == written(text):  # nothing typed: nothing to keep
        os.unlink(path)
    else:
        _unsent.append((path, again))
    return (written(out), time.time() - t0) + ((out,) if raw else ())


def sent(*paths):
    """What was written is stored with its result: the kept copies go (also a file of UNSENT given again)."""
    for p in [p for p, _a in _unsent] + [p for p in paths if p and os.path.dirname(os.path.abspath(p)) == UNSENT]:
        with contextlib.suppress(OSError):
            os.unlink(p)


def wrap(s, width=None):
    width = width or min(100, shutil.get_terminal_size((100, 20)).columns - 2)
    out = []
    for para in s.split("\n"):
        while len(para) > width:
            cut = para.rfind(" ", 0, width)
            cut = cut if cut > 20 else width
            out.append(para[:cut])
            para = para[cut:].lstrip()
        out.append(para)
    return "\n".join(out)
