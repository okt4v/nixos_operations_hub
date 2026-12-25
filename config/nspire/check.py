"""`nspire test`: every command against the fake calculator (a folder). Never touches a real one."""

import contextlib
import ctypes
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import zlib

import cli
import link


def run(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        cli.main([*args, "--json"])
    return json.loads(out.getvalue())


def refused(words, *args):
    try:
        run(*args)
    except SystemExit as e:
        assert words in str(e), (args, str(e))
    else:
        raise AssertionError(f"{args} was not refused")


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return path


def got(path):
    with open(path, "rb") as f:
        return f.read()


def check_files(t, calc):
    a = put(f"{t}/a.tns", os.urandom(5000))
    assert run("put", a)["sent"] == ["/a.tns"]
    assert run("get", "/a.tns", "--to", f"{t}/back")["saved"] == [f"{t}/back/a.tns"] and got(f"{t}/back/a.tns") == got(a)
    refused("exists already", "get", "/a.tns", "--to", f"{t}/back")
    old = got(a)
    put(a, b"new")
    refused("already on the calculator", "put", a)
    assert got(f"{calc}/a.tns") == old
    run("put", a, "--replace")
    assert got(f"{calc}/a.tns") == b"new" and not os.path.exists(f"{calc}/{cli.UPLOAD}")
    refused("nspire make", "put", put(f"{t}/x.py", b"print(1)"))
    refused("is empty", "put", put(f"{t}/e.tns", b""))
    refused("not on the calculator", "put", a, "--to", "/nowhere")
    run("mkdir", "/F")
    refused("already on", "mkdir", "/F")
    assert run("cp", "/a.tns", "/F")["to"] == "/F/a.tns" and run("mv", "/F/a.tns", "/F/b.tns")["to"] == "/F/b.tns"
    refused("already on", "mv", "/a.tns", "/F/b.tns")
    refused("into itself", "mv", "/F", "/F/G")
    refused("files in it", "rm", "/F", "--yes")
    refused("files in it", "rm", "/", "--yes")
    refused("confirmation", "rm", "/a.tns")
    assert [i["name"] for i in run("ls")["items"]] == ["F", "a.tns"]
    b = run("backup")
    assert b["saved"] == 2 and not b["failed"] and got(b["to"] + "/F/b.tns") == b"new"
    run("rm", "/F/b.tns", "/a.tns", "--yes")
    run("rm", "/F", "--yes")
    assert not os.listdir(calc)
    for bad in ("../x", "/a/../b", "/a\nb", "/�"):
        refused("not a name", "get", bad)
    refused("too long", "get", "/" + "x" * 230)


def check_broken(t):
    """A calculator that lies: short transfers, names that lead elsewhere."""
    class Short(link.FakeCalculator):
        def read(self, path, size):
            return super().read(path, size)[0][:-1], size - 1

        def write(self, path, data):
            super().write(path, data[:-1])

    class Hostile(link.FakeCalculator):
        def ls(self, path):
            return [{"name": "../../evil", "size": 1, "dir": False}, *super().ls(path)]

    root = f"{t}/broken"
    put(f"{root}/a.tns", b"12345")
    was = cli.connect
    try:
        cli.connect = lambda: Short(root)
        refused("bytes arrived", "get", "/a.tns", "--to", f"{t}/short")
        assert not os.path.exists(f"{t}/short/a.tns")
        refused("removed again", "put", put(f"{t}/b.tns", b"123"))
        refused("removed again", "put", put(f"{t}/a.tns", b"123"), "--replace")
        assert got(f"{root}/a.tns") == b"12345" and os.listdir(root) == ["a.tns"]
        cli.connect, cli.DATA = lambda: Hostile(root), f"{t}/data2"  # two backups in one second
        b = run("backup")
        assert b["saved"] == 1 and len(b["failed"]) == 1 and not os.path.exists(f"{cli.DATA}/evil")
    finally:
        cli.connect, cli.DATA = was, f"{t}/data"


def check_shot(t):
    f = run("shot", f"{t}/s.png")["file"]
    d = got(f)
    assert d[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">2I", d[16:24]) == (320, 240)
    d = cli.png(2, 1, 16, struct.pack("<2H", 0x07E0, 0x001F))  # green, blue
    i = d.index(b"IDAT")
    assert zlib.decompress(d[i + 4:i + 4 + struct.unpack(">I", d[i - 4:i])[0]]) == b"\0\0\xff\0\0\0\xff"


def check_make(t, calc):
    refused(".py files", "make", f"{t}/a.lua", f"{t}/b.py")
    if not shutil.which("luna"):
        print("skipped: converting scripts (luna is not here)")
        return
    r = run("make", put(f"{t}/hello.py", b"print('hi')\n"), "--send")
    assert r["sent"] == ["/hello.tns"] and got(r["file"]) == got(f"{calc}/hello.tns") and got(r["file"])[:2] in (b"*T", b"PK")
    refused("already on", "make", f"{t}/hello.py", "--send")
    os.mkdir(f"{calc}/Press-to-Test")
    refused("confirmation", "exit-test")
    assert run("exit-test", "--yes")["sent"] == "/Press-to-Test/Exit Test Mode.tns"


def check_os(t, calc):
    f = put(f"{cli.DATA}/os/new.tct2", b"# TI-Nspire.tct2 \r\n6.40.74\r\n" + b"x" * 600)
    r = run("os")
    assert r["installed"] == "6.3.0.119" and [x["version"] for x in r["files"]] == ["6.4.0.74"]
    refused("not for this calculator", "os", put(f"{t}/cas.tcc2", b"TI-Nspire.tcc2 6.40.74"), "--charged", "--confirm", "6.4.0.74")
    refused("not for this calculator", "os", put(f"{t}/renamed.tct2", b"TI-Nspire.tcc2 6.40.74"), "--charged", "--confirm", "6.4.0.74")
    refused("confirmation", "os", f)
    refused("not confirmed", "os", f, "--charged", "--confirm", "yes")
    refused("not confirmed", "os", f, "--confirm", "6.4.0.74")
    assert not os.path.exists(f"{calc}/os-installed")
    run("os", f, "--charged", "--confirm", "6.4.0.74")
    assert os.path.exists(f"{calc}/os-installed")
    assert cli.number("6.10.0.1") > cli.number("6.4.0.74")

    # the real class, with a library that only notes the call: under Claude it is never reached
    calls = []

    class Lib:
        def nspire_os_send(self, *a):
            calls.append(a)
            return 0

    real = link.Calculator.__new__(link.Calculator)
    real.lib, real.h = Lib(), None
    was = os.environ.pop("CLAUDECODE", None)
    try:
        os.environ["CLAUDECODE"] = "1"
        try:
            real.os_send(b"x")
        except link.Problem:
            pass
        assert not calls, "Claude reached nspire_os_send"
        del os.environ["CLAUDECODE"]
        real.os_send(b"x")
        assert len(calls) == 1
    finally:
        os.environ.pop("CLAUDECODE", None)
        if was is not None:
            os.environ["CLAUDECODE"] = was


def main():
    assert (ctypes.sizeof(link.DevInfo), ctypes.sizeof(link.DirItem), link.Image.bpp.offset) == (136, 264, 4)
    assert link.version(6, 30, 119) == "6.3.0.119" and link.version(5, 20, 771) == "5.2.0.771"
    with tempfile.TemporaryDirectory() as t:
        calc = os.environ["NSPIRE_FAKE"] = f"{t}/calc"
        cli.DATA = f"{t}/data"
        os.mkdir(calc)
        with open(os.devnull) as null:  # no question may wait for an answer
            stdin, sys.stdin = sys.stdin, null
            try:
                check_files(t, calc)
                check_broken(t)
                check_shot(t)
                check_make(t, calc)
                check_os(t, calc)
            finally:
                sys.stdin = stdin
    print("nspire: all checks passed")
