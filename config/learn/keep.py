"""Logins kept encrypted with your age key (~/.config/sops/age/keys.txt), so nothing asks for them again."""

import os
import shutil
import subprocess

from ui import die

AGE_KEY = os.path.expanduser("~/.config/sops/age/keys.txt")


def need_age(what):
    if not shutil.which("age"):
        die(f"the {what} login is kept encrypted with age, which comes with the dev feature (hub feature on dev)")


def seal(path, text, what):
    need_age(what)
    rcpt = subprocess.run(["age-keygen", "-y", AGE_KEY], capture_output=True, text=True)
    if rcpt.returncode != 0:
        die(f"no age key at {AGE_KEY} (hub sec makes one)")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    p = subprocess.run(["age", "-e", "-r", rcpt.stdout.strip(), "-o", path], input=text, text=True)
    if p.returncode != 0:
        die("could not encrypt the login")
    os.chmod(path, 0o600)


def unseal(path, what, again):
    """The text, or it ends with what to do; again: the command that signs in."""
    if not os.path.exists(path):
        die(f"not signed in to {what}: {again}")
    need_age(what)
    p = subprocess.run(["age", "-d", "-i", AGE_KEY, path], capture_output=True, text=True)
    if p.returncode != 0:
        die(f"could not decrypt the {what} login ({again} sets it again)")
    return p.stdout
