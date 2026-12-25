"""The calculator: libnspire through ctypes (Calculator), and a folder that behaves like one (FakeCalculator).

Both have the same methods, with paths as the calculator writes them ("/Folder/file.tns")."""

import ctypes as C
import os
import shutil
import sys
import threading

ERR_EXISTS, ERR_NONEXIST = -9, -10
FILE, DIR = 0, 1


class Problem(Exception):
    """Something to tell the user, as it is."""


def version(major, minor, build):
    """TI packs its numbers: 6, 30, 119 is OS 6.3.0.119."""
    return f"{major}.{minor // 10}.{minor % 10}.{build}"


class Storage(C.Structure):
    _fields_ = [("free", C.c_uint64), ("total", C.c_uint64)]


class Version(C.Structure):
    _fields_ = [("major", C.c_uint8), ("minor", C.c_uint8), ("build", C.c_uint16)]


class Battery(C.Structure):
    _fields_ = [("status", C.c_int), ("charging", C.c_uint8)]


class Lcd(C.Structure):
    _fields_ = [("width", C.c_uint16), ("height", C.c_uint16), ("bpp", C.c_uint8), ("mode", C.c_uint8)]


class DevInfo(C.Structure):  # struct nspire_devinfo; the CX II sends values that are not in its enums, so plain integers
    _fields_ = [("storage", Storage), ("ram", Storage), ("versions", Version * 3), ("hw_type", C.c_int), ("batt", Battery),
                ("clock", C.c_uint8), ("lcd", Lcd), ("ext_file", C.c_char * 8), ("ext_os", C.c_char * 8),
                ("name", C.c_char * 20), ("eid", C.c_char * 28), ("runlevel", C.c_int)]


class DirItem(C.Structure):  # struct nspire_dir_item
    _fields_ = [("name", C.c_char * 240), ("size", C.c_ulong), ("date", C.c_ulong), ("type", C.c_int)]


class Image(C.Structure):  # struct nspire_image; the pixels follow at byte 5
    _fields_ = [("width", C.c_uint16), ("height", C.c_uint16), ("bpp", C.c_uint8)]


def plugged():
    """Is a CX II on the USB bus? Read from the kernel: the calculator notices nothing."""
    if os.environ.get("NSPIRE_FAKE"):
        return True
    bus = "/sys/bus/usb/devices"
    for d in os.listdir(bus) if os.path.isdir(bus) else ():
        try:
            with open(f"{bus}/{d}/idVendor") as v, open(f"{bus}/{d}/idProduct") as p:
                if (v.read().strip(), p.read().strip()) == ("0451", "e022"):
                    return True
        except OSError:
            pass
    return False


class Calculator:
    def __init__(self):
        path = os.environ.get("NSPIRE_LIB")
        if not path:
            raise Problem("libnspire is missing (hub feature on nspire, then hub switch)")
        if not plugged():
            raise Problem("no calculator found: plug it in with a USB data cable and switch it on")
        # the library prints to stdout, where our JSON goes
        sys.stdout.flush()
        out = os.dup(1)
        null = os.open(os.devnull, os.O_WRONLY)
        os.dup2(null, 1)
        os.close(null)
        sys.stdout = os.fdopen(out, "w")
        self.lib = C.CDLL(path)
        self.lib.nspire_strerror.restype = C.c_char_p
        self.lib.nspire_free.restype = self.lib.nspire_dirlist_free.restype = None
        self.h = C.c_void_p()
        self._ok(self._call("init", C.byref(self.h), handle=False), "connecting")

    def close(self):
        self.lib.nspire_free(self.h)

    def _call(self, name, *args, seconds=60, handle=True):
        """One call. The library can wait for ten minutes for a calculator that says nothing: give up before."""
        def give_up():
            print("nspire: the calculator does not answer. Unplug it, plug it in again and retry", file=sys.stderr, flush=True)
            os._exit(1)

        timer = threading.Timer(seconds, give_up) if seconds else None
        if timer:
            timer.daemon = True
            timer.start()
        try:
            return getattr(self.lib, f"nspire_{name}")(*((self.h,) if handle else ()), *args)
        finally:
            if timer:
                timer.cancel()

    def _ok(self, code, what):
        if code:
            text = {ERR_EXISTS: "refused (it exists already, or is in use)", ERR_NONEXIST: "not on the calculator"}.get(code)
            raise Problem(f"{what}: {text or (self.lib.nspire_strerror(code) or b'it failed').decode().lower()}")

    def info(self):
        i = DevInfo()
        self._ok(self._call("device_info", C.byref(i)), "device info")
        v = i.versions[0]
        return {"name": i.name.decode("utf-8", "replace"), "os": version(v.major, v.minor, v.build),
                "free": i.storage.free, "total": i.storage.total,
                "battery": {0: "powered", 0xF1: "low", 0x7F: "ok"}.get(i.batt.status, "unknown"),
                "ext_os": i.ext_os.decode("ascii", "replace")}

    def ls(self, path):
        got = C.c_void_p()
        self._ok(self._call("dirlist", path.encode(), C.byref(got)), path)
        try:
            n = C.c_ulong.from_address(got.value).value
            # the name stays bytes-safe: one that is not UTF-8 can be shown, but is refused as a path
            return [{"name": i.name.decode("utf-8", "replace"), "size": i.size, "dir": i.type == DIR}
                    for i in (DirItem * n).from_address(got.value + C.sizeof(C.c_ulong))]
        finally:
            self.lib.nspire_dirlist_free(got)

    def stat(self, path):
        """What is there, or None."""
        i = DirItem()
        code = self._call("attr", path.encode(), C.byref(i))
        if code == ERR_NONEXIST:
            return None
        self._ok(code, path)
        return {"size": i.size, "dir": i.type == DIR}

    def read(self, path, size):
        """(the first `size` bytes, how many the calculator sent)."""
        buf, got = C.create_string_buffer(size or 1), C.c_size_t()
        self._ok(self._call("file_read", path.encode(), buf, C.c_size_t(size), C.byref(got), seconds=60 + size // 20000), path)
        return buf.raw[:min(size, got.value)], got.value

    def write(self, path, data):
        self._ok(self._call("file_write", path.encode(), data, C.c_size_t(len(data)), seconds=60 + len(data) // 20000), path)

    def move(self, a, b):
        self._ok(self._call("file_move", a.encode(), b.encode()), f"{a} to {b}")

    def copy(self, a, b):
        self._ok(self._call("file_copy", a.encode(), b.encode()), f"{a} to {b}")

    def delete(self, path):
        self._ok(self._call("file_delete", path.encode()), path)

    def mkdir(self, path):
        self._ok(self._call("dir_create", path.encode()), path)

    def rmdir(self, path):
        self._ok(self._call("dir_delete", path.encode()), path)

    def shot(self):
        """(width, height, bits per pixel, pixels)"""
        got = C.c_void_p()
        self._ok(self._call("screenshot", C.byref(got)), "screenshot")
        i = Image.from_address(got.value)
        size = (i.width, i.height, i.bpp)
        data = C.string_at(got.value + 5, i.width * i.height * i.bpp // 8)
        C.CDLL(None).free(got)
        return *size, data

    def os_send(self, data):
        # The user's rule: Claude never changes this calculator's OS. Here, so that no way leads round it.
        if os.environ.get("CLAUDECODE"):
            raise Problem("refused: Claude never installs an OS on the calculator, only you do, in your own terminal or the window")
        # no limit: stopping halfway is worse than waiting
        code = self._call("os_send", data, C.c_size_t(len(data)), seconds=None)
        if code:
            raise Problem("the calculator stopped answering or refused the file. It may still be installing: look at its "
                          "screen, leave it plugged in, and do not send the file again before it has finished")


class FakeCalculator:
    """A folder as a calculator (NSPIRE_FAKE=<folder>), for tests and for work without the device."""

    def __init__(self, root):
        self.root = root
        os.makedirs(root, exist_ok=True)

    def close(self):
        pass

    def _at(self, path):
        return os.path.join(self.root, path.strip("/"))

    def info(self):
        return {"name": "Fake", "os": "6.3.0.119", "free": 80 << 20, "total": 100 << 20, "battery": "unknown", "ext_os": ".tct2"}

    def ls(self, path):
        if not os.path.isdir(self._at(path)):
            raise Problem(f"{path}: not on the calculator")
        return [{"name": e.name, "size": 0 if e.is_dir() else e.stat().st_size, "dir": e.is_dir()} for e in os.scandir(self._at(path))]

    def stat(self, path):
        p = self._at(path)
        return {"size": 0 if os.path.isdir(p) else os.path.getsize(p), "dir": os.path.isdir(p)} if os.path.exists(p) else None

    def read(self, path, size):
        with open(self._at(path), "rb") as f:
            data = f.read()
        return data[:size], len(data)

    def write(self, path, data):
        with open(self._at(path), "wb") as f:
            f.write(data)

    def move(self, a, b):
        os.rename(self._at(a), self._at(b))

    def copy(self, a, b):
        shutil.copyfile(self._at(a), self._at(b))

    def delete(self, path):
        os.remove(self._at(path))

    def mkdir(self, path):
        os.mkdir(self._at(path))

    def rmdir(self, path):
        os.rmdir(self._at(path))

    def shot(self):
        return 320, 240, 16, b"\x00\xf8" * (320 * 240)  # all red

    def os_send(self, data):
        self.write("/os-installed", data)
