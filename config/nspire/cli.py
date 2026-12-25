"""nspire: files, screenshots, scripts and the OS of a TI-Nspire CX II (bin/nspire says what each command does).

One command is one connection: connecting resets the calculator's USB port. --json prints the result for the window."""

import argparse
import datetime
import fcntl
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

from link import Calculator, FakeCalculator, Problem, version

DATA = os.environ.get("NSPIRE_DIR") or os.path.expanduser("~/doc/nspire")
UPLOAD = "hub-upload.tns"  # a file that replaces another one is sent under this name first
EXIT_NAME = "Exit Test Mode.tns"  # TI's own way out of Press-to-Test: an empty document with exactly this name
LOGS = "/NspireLogs.zip"  # the calculator writes it anew for every read, so its size never fits; nothing of yours
_lock = []


def connect():
    if fake := os.environ.get("NSPIRE_FAKE"):
        return FakeCalculator(fake)
    f = open(os.path.join(os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir(), "hub-nspire.lock"), "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise Problem("another nspire command is using the calculator: wait until it is done") from None
    _lock.append(f)  # held until this process ends
    return Calculator()


# ------------------------------------------------------------------ names --
def name_ok(name):
    """A name from the calculator or for it: one part of a path, nothing that leads elsewhere."""
    return bool(name) and name not in (".", "..") and "/" not in name and "�" not in name and all(ord(c) >= 32 and ord(c) != 127 for c in name)


def remote(path):
    """The path as the calculator writes it."""
    parts = [p for p in path.split("/") if p]
    if not all(name_ok(p) for p in parts):
        raise Problem(f"{path!r} is not a name the calculator can have")
    out = "/" + "/".join(parts)
    if len(out.encode()) > 220:  # libnspire's requests have 254 bytes
        raise Problem(f"the path is too long for the calculator: {out}")
    return out


def join(folder, name):
    return remote(f"{folder}/{name}")


def two(a, b):
    """Moving and copying put both paths into one request."""
    if len(a.encode()) + len(b.encode()) > 230:
        raise Problem("the two paths together are too long for the calculator: use shorter names")


def need(calc, path):
    s = {"size": 0, "dir": True} if path == "/" else calc.stat(path)
    if s is None:
        raise Problem(f"{path}: not on the calculator")
    return s


def need_folder(calc, path):
    if not need(calc, path)["dir"]:
        raise Problem(f"{path} is not a folder")


def ask(question, want=None):
    """A yes (or the word `want`) from the terminal; the window asks by itself and passes --yes."""
    if not sys.stdin.isatty():
        raise Problem("this needs your confirmation: run it in a terminal")
    got = input(f"{question} ").strip()
    if (got != want) if want else (got.lower() not in ("y", "yes")):
        raise Problem("nothing was changed")


def stamp():
    return datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")


# --------------------------------------------------------------- transfers --
def save(path, data, replace=False):
    """Write a file here, whole or not at all."""
    if os.path.lexists(path) and not replace:
        raise Problem(f"{path} exists already (--replace overwrites it)")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".", prefix=".nspire-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def fetch(calc, path, size):
    data, sent = calc.read(path, size)
    if sent != size or len(data) != size:
        raise Problem(f"{path}: {sent} bytes arrived, the calculator lists {size}. Nothing was saved")
    return data


def send(calc, files, folder, replace):
    """files: (name, bytes). Everything is checked before the first one is sent."""
    need_folder(calc, folder)
    to = [(join(folder, name), data) for name, data in files]
    if len({p for p, _d in to}) < len(to):
        raise Problem("two of the files have the same name")
    there = {}
    for path, _data in to:
        s = calc.stat(path)
        if s and s["dir"]:
            raise Problem(f"{path} is a folder")
        there[path] = s is not None
    if any(there.values()) and not replace:
        raise Problem(", ".join(p for p, t in there.items() if t) + " is already on the calculator (--replace overwrites it)")
    for n, (path, data) in enumerate(to):
        # the old file goes only after the new one has arrived
        first = join(folder, UPLOAD) if there[path] else path
        try:
            calc.write(first, data)
            size = (calc.stat(first) or {"size": 0})["size"]
            if size != len(data):
                calc.delete(first)
                raise Problem(f"{path}: only {size} of {len(data)} bytes arrived, so it was removed again")
            if first != path:
                two(first, path)
                calc.delete(path)
                calc.move(first, path)
        except Problem as e:
            raise Problem(f"{e} ({n} of {len(to)} files were sent)") from None
    return [p for p, _d in to]


def walk(calc, folder="/", depth=0):
    """Every file: (path, size), and the names no file here can have."""
    for i in calc.ls(folder):
        if not name_ok(i["name"]):
            yield f"{folder}: {i['name']!r}", None
        elif i["dir"]:
            if depth < 10:
                yield from walk(calc, join(folder, i["name"]), depth + 1)
        else:
            yield join(folder, i["name"]), i["size"]


# ---------------------------------------------------------------- commands --
def do_info(_args):
    return connect().info()


def do_ls(args):
    folder = remote(args.folder)
    items = connect().ls(folder)
    return {"folder": folder, "items": sorted(items, key=lambda i: (not i["dir"], i["name"].lower()))}


def do_get(args):
    calc, done = connect(), []
    for p in map(remote, args.paths):
        s = need(calc, p)
        if s["dir"]:
            raise Problem(f"{p} is a folder (nspire backup saves everything)")
        to = os.path.join(os.path.abspath(args.to), os.path.basename(p))
        if os.path.lexists(to) and not args.replace:  # before the transfer, not after it
            raise Problem(f"{to} exists already (--replace overwrites it)")
        save(to, fetch(calc, p, s["size"]), args.replace)
        done.append(to)
    return {"saved": done}


def do_put(args):
    files = []
    for f in args.files:
        if not f.endswith(".tns"):
            hint = ": nspire make converts it" if f.endswith((".py", ".lua")) else ""
            raise Problem(f"{f} is not a .tns document{hint}")
        with open(f, "rb") as h:
            files.append((os.path.basename(f), h.read()))
        if not files[-1][1]:
            raise Problem(f"{f} is empty")
    return {"sent": send(connect(), files, remote(args.to), args.replace)}


def do_mv(args):
    calc, a, b = connect(), remote(args.src), remote(args.dst)
    s = need(calc, a)
    if s["dir"] and args.cmd == "cp":
        raise Problem(f"{a} is a folder: only files can be copied")
    t = {"dir": True} if b == "/" else calc.stat(b)
    if t and t["dir"]:
        b = join(b, os.path.basename(a))
        t = calc.stat(b)
    if a == "/" or (b + "/").startswith(a + "/"):
        raise Problem("a folder cannot go into itself" if s["dir"] else f"{a} is there already")
    if t:
        raise Problem(f"{b} is already on the calculator")
    two(a, b)
    (calc.copy if args.cmd == "cp" else calc.move)(a, b)
    return {"to": b}


def do_rm(args):
    calc, paths = connect(), [remote(p) for p in args.paths]
    kinds = {}
    for p in paths:
        kinds[p] = need(calc, p)["dir"]
        if p == "/" or (kinds[p] and calc.ls(p)):
            raise Problem(f"{p} is a folder with files in it: delete those first")
    if not args.yes:
        ask("Delete " + ", ".join(paths) + " from the calculator? [y/N]")
    for p, folder in kinds.items():
        (calc.rmdir if folder else calc.delete)(p)
    return {"deleted": paths}


def do_mkdir(args):
    calc, p = connect(), remote(args.folder)
    if p == "/" or calc.stat(p):
        raise Problem(f"{p} is already on the calculator")
    calc.mkdir(p)
    return {"folder": p}


def do_backup(_args):
    calc = connect()
    to, saved, failed = os.path.join(DATA, "backup", stamp()), 0, []
    for path, size in walk(calc):
        if path == LOGS:
            continue
        try:
            if size is None:
                raise Problem(f"{path}: this name cannot be a file here")
            save(to + path, fetch(calc, path, size))
            saved += 1
        except Problem as e:  # the others are worth having
            failed.append(str(e))
    if not saved:
        raise Problem("nothing was saved. " + "; ".join(failed))
    return {"to": to, "saved": saved, "failed": failed}


def png(width, height, bpp, data):
    """RGB565, as the CX II sends it, to a PNG."""
    if bpp != 16 or len(data) != width * height * 2:
        raise Problem(f"a screenshot of {width}x{height} with {bpp} bits per pixel: only the CX's 16 bits can be read")
    px = struct.unpack(f"<{width * height}H", data)
    rgb = [bytes(((v >> 11) * 255 // 31, (v >> 5 & 63) * 255 // 63, (v & 31) * 255 // 31)) for v in px]
    raw = b"".join(b"\0" + b"".join(rgb[y * width:(y + 1) * width]) for y in range(height))

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">2I5B", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def do_shot(args):
    to = os.path.abspath(args.file or os.path.join(DATA, "screenshots", stamp() + ".png"))
    if os.path.lexists(to):
        raise Problem(f"{to} exists already")
    save(to, png(*connect().shot()))
    return {"file": to}


def convert(files, out):
    """Scripts to one document at `out`, with luna."""
    kinds = {os.path.splitext(f)[1] for f in files}
    if kinds != {".py"} and not (kinds == {".lua"} and len(files) == 1):
        raise Problem("give one or more .py files (the first is the one that opens), or one .lua file")
    for f in files:
        if not os.path.isfile(f):
            raise Problem(f"{f}: no such file")
    if not shutil.which("luna"):
        raise Problem("luna is missing (hub feature on nspire, then hub switch)")
    with tempfile.TemporaryDirectory() as d:
        tmp = os.path.join(d, "out.tns")
        p = subprocess.run(["luna", *map(os.path.abspath, files), tmp], capture_output=True, text=True, errors="replace")
        if p.returncode or not os.path.isfile(tmp) or not os.path.getsize(tmp):
            raise Problem("luna could not convert it: " + ((p.stdout + p.stderr).strip() or "no reason given"))
        with open(tmp, "rb") as f:
            data = f.read()
    if out:
        save(out[0], data, out[1])
    return data


def do_make(args):
    stem = os.path.splitext(os.path.basename(args.files[0]))[0]
    if args.out and not args.out.endswith(".tns"):
        raise Problem("the document's name has to end in .tns")
    out = os.path.abspath(args.out or os.path.join(DATA, "scripts", stem + ".tns"))
    # in our own folder it is only the last result of the same script
    data = convert(args.files, (out, args.replace or not args.out))
    done = {"file": out}
    if args.send:
        done["sent"] = send(connect(), [(os.path.basename(out), data)], remote(args.to), args.replace)
    return done


def do_exit_test(args):
    if not args.yes:
        ask("Leaving Press-to-Test restarts the calculator and deletes everything made in it. Continue? [y/N]")
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "empty.lua")
        with open(f, "w") as h:
            h.write("-- empty\n")
        data = convert([f], None)
    calc = connect()
    folder = next(("/" + i["name"] for i in calc.ls("/") if i["dir"] and re.fullmatch(r"press.to.test", i["name"], re.I)), "/")
    calc.write(join(folder, EXIT_NAME), data)
    return {"sent": join(folder, EXIT_NAME)}


# ---------------------------------------------------------------------- OS --
def os_file(path):
    """An OS file's kind and version, from its first lines ("TI-Nspire.tct2 ... 6.40.74"); version "" if it has none."""
    with open(path, "rb") as f:
        head = f.read(512)
    m = re.search(rb"TI-Nspire(\.\w+)\s+(\d+)\.(\d+)\.(\d+)", head)
    return {"file": path, "name": os.path.basename(path), "ext": os.path.splitext(path)[1].lower(),
            "inside": m[1].decode().lower() if m else "", "version": version(*map(int, m.groups()[1:])) if m else ""}


def number(v):
    return tuple(map(int, v.split(".")))


def do_os(args):
    folder = os.path.join(DATA, "os")
    calc = connect()
    now = calc.info()
    if not args.file:
        os.makedirs(folder, exist_ok=True)
        files = [os_file(e.path) for e in sorted(os.scandir(folder), key=lambda e: e.name) if e.is_file()]
        return {"installed": now["os"], "ext": now["ext_os"], "folder": folder, "files": files}
    f = os_file(args.file)
    if f["ext"] != now["ext_os"].lower() or (f["inside"] and f["inside"] != f["ext"]):
        raise Problem(f"{f['name']} is not for this calculator: it takes {now['ext_os']} files")
    want = f["version"] or f["name"]
    older = f["version"] and number(f["version"]) < number(now["os"])
    if args.confirm is None:
        print(f"installed: {now['os']}   file: {want}" + ("   OLDER: the calculator will probably refuse it" if older else ""))
        print("A failure can leave the calculator needing recovery, and going back to an older version is usually impossible.")
        if not args.charged:
            ask("Does the calculator itself show a well charged battery? [y/N]")
        ask(f"Type {want} to install it:", want)
    elif args.confirm != want or not args.charged:
        raise Problem(f"not confirmed: nothing was installed (--charged --confirm {want})")
    with open(args.file, "rb") as h:
        data = h.read()
    hold = None
    if isinstance(calc, Calculator):  # no suspend halfway: held until its stdin closes
        hold = subprocess.Popen(["systemd-inhibit", "--what=sleep:idle:shutdown:handle-lid-switch", "--who=hub Nspire",
                                 "--why=installing the calculator's OS", "cat"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)
    try:
        calc.os_send(data)
    finally:
        if hold:
            hold.communicate()
    return {"installed": want}


# --------------------------------------------------------------------- main --
def size(n):
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{n / 1024:.0f} KB" if n >= 1024 else f"{n} B"


def show(cmd, r):
    """The result for a person."""
    if cmd == "info":
        return f"{r['name']}\nOS       {r['os']}\nstorage  {size(r['free'])} free of {size(r['total'])}\nbattery  {r['battery']}"
    if cmd == "ls":
        return "\n".join(f"{'' if i['dir'] else size(i['size']):>9}  {i['name']}{'/' * i['dir']}" for i in r["items"]) or "empty"
    if cmd == "backup":
        return "\n".join([f"{r['saved']} files saved in {r['to']}", *(f"not saved: {f}" for f in r["failed"])])
    if cmd == "exit-test":
        return "sent. The calculator should restart now; if it does not, it is still in Press-to-Test"
    if cmd == "os" and "files" in r:
        return "\n".join([f"installed: {r['installed']}", f"files in {r['folder']}:", *(f"  {f['version'] or '?':12} {f['name']}" for f in r["files"])])
    return "\n".join(f"{k}: {', '.join(v) if isinstance(v, list) else v}" for k, v in r.items())


def main(argv):
    if argv[:1] == ["app"]:
        try:
            os.execvp("nspire-app", ["nspire-app", *argv[1:]])
        except FileNotFoundError:
            sys.exit("nspire: the window is missing (hub feature on nspire, then hub switch)")
    if argv[:1] == ["test"]:
        import check
        return check.main()
    every = argparse.ArgumentParser(add_help=False)
    every.add_argument("--json", action="store_true")
    ap = argparse.ArgumentParser(prog="nspire", description="your TI-Nspire CX II; also: nspire app [page], nspire test")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def cmd(name, do, what):
        p = sub.add_parser(name, parents=[every], help=what)
        p.set_defaults(do=do)
        return p

    cmd("info", do_info, "OS version, storage, battery")
    cmd("ls", do_ls, "what is in a folder").add_argument("folder", nargs="?", default="/")
    p = cmd("get", do_get, "download files")
    p.add_argument("paths", nargs="+")
    p.add_argument("--to", default=".")
    p.add_argument("--replace", action="store_true")
    p = cmd("put", do_put, "upload .tns files")
    p.add_argument("files", nargs="+")
    p.add_argument("--to", default="/")
    p.add_argument("--replace", action="store_true")
    for name, what in (("mv", "move or rename"), ("cp", "copy a file")):
        p = cmd(name, do_mv, what)
        p.add_argument("src")
        p.add_argument("dst")
    p = cmd("rm", do_rm, "delete files and empty folders")
    p.add_argument("paths", nargs="+")
    p.add_argument("--yes", action="store_true")
    cmd("mkdir", do_mkdir, "make a folder").add_argument("folder")
    cmd("shot", do_shot, "a screenshot, as PNG").add_argument("file", nargs="?")
    cmd("backup", do_backup, "save every file here")
    p = cmd("make", do_make, "Python or Lua to a .tns document")
    p.add_argument("files", nargs="+")
    p.add_argument("-o", dest="out")
    p.add_argument("--send", action="store_true")
    p.add_argument("--to", default="/")
    p.add_argument("--replace", action="store_true")
    cmd("exit-test", do_exit_test, "leave Press-to-Test").add_argument("--yes", action="store_true")
    p = cmd("os", do_os, "the OS files you have; with a file: install it")
    p.add_argument("file", nargs="?")
    p.add_argument("--charged", action="store_true")
    p.add_argument("--confirm")
    args = ap.parse_args(argv)
    try:
        r = args.do(args)
    except (Problem, OSError) as e:
        sys.exit(f"nspire: {e}")
    print(json.dumps(r) if args.json else show(args.cmd, r))


if __name__ == "__main__":
    main(sys.argv[1:])
