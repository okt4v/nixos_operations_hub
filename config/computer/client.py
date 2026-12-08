"""computer's caller: hands the actions to hand.py and prints what comes back.

Standard library only and nothing else in it, because it starts on every call.
"""

import json
import os
import socket
import subprocess
import sys
import time

RUN = os.environ["XDG_RUNTIME_DIR"]
SOCKET = os.path.join(RUN, "hub-computer.sock")


def connect():
    for attempt in range(100):
        sock = socket.socket(socket.AF_UNIX)
        try:
            sock.connect(SOCKET)
            return sock
        except OSError:
            sock.close()
        if attempt == 10:  # normally `computer on` started it
            subprocess.Popen(
                ["flock", "-n", os.path.join(RUN, "hub-computer.lock"), "computer-helper", "hand"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
            )  # fmt: skip
        time.sleep(0.05)
    sys.exit("computer: its process does not start (try `computer-helper hand` in a terminal)")


def main():
    sock = connect()
    sock.sendall(json.dumps(sys.argv[1:]).encode() + b"\n")
    with sock.makefile("rb") as answer:  # ending this process ends the chain: hand.py sees the socket close
        line = answer.readline()
    if not line:
        sys.exit("computer: stopped")
    got = json.loads(line)
    picture, text = got["picture"], got["text"]
    # Claude Code shows a picture when it is all a command prints: no second call to read a file
    if picture and not text and not got["error"] and os.environ.get("CLAUDECODE") and not sys.stdout.isatty():
        sys.stdout.write("data:image/jpeg;base64," + picture)
        return
    if picture:
        import base64

        path = os.path.join(RUN, "hub-computer.jpg")
        with open(path, "wb") as f:
            f.write(base64.b64decode(picture))
        text.append(f"picture: {path}")
    if text:
        print("\n".join(text))
    if got["error"]:
        sys.exit("computer: " + got["error"])


main()
