"""When did the user last touch a key, button, mouse or touchpad?

`computer` stops Claude when you do. This reads /dev/input so that your user
does not have to: all it gives out is the time of a file's last change.
"""

import glob
import os
import select
import struct
import time

OUT = os.path.join(os.environ.get("RUNTIME_DIRECTORY", "/run/hub-input"), "last")
EVENT = struct.Struct("llHHi")
KEY, REL = 1, 2  # a touchpad's touch is a key too; sensors only send other kinds

devices = {}
scanned = touched = 0.0
while True:
    if time.monotonic() - scanned > 2:  # plugged in and out
        scanned = time.monotonic()
        for path in glob.glob("/dev/input/event*"):
            if path not in devices.values():
                try:
                    devices[os.open(path, os.O_RDONLY | os.O_NONBLOCK)] = path
                except OSError:
                    pass
    for fd in select.select(list(devices), [], [], 2)[0]:
        try:
            data = os.read(fd, EVENT.size * 64)
        except OSError:
            os.close(fd)
            del devices[fd]
            continue
        used = any(e[2] in (KEY, REL) for e in EVENT.iter_unpack(data[: len(data) // EVENT.size * EVENT.size]))
        # not more often: the time of each key press is nobody's business
        if used and time.monotonic() - touched > 0.5:
            touched = time.monotonic()
            with open(OUT, "w"):
                pass
