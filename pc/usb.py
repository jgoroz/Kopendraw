"""Configure the Kopendraw gadget interface without adding a default route."""

import contextlib
import os
from pathlib import Path
import re
import socket
import subprocess
import time
import uuid
from .strokes import HEADER

PC = "192.168.241.1"
KOBO = "192.168.241.2"
PORT = 38470
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "tintakobo"
KEY_FILE = CONFIG / "clave"


def identify(base=Path("/sys/class/net")):
    options = []
    for dev in base.iterdir():
        try:
            if not re.fullmatch(r"[A-Za-z0-9._-]{1,15}", dev.name):
                continue
            usb = (dev / "device").resolve(strict=True).parent
            if (
                (usb / "product").read_text().strip() == "TintaKobo USB"
                and (usb / "serial").read_text().strip() == "TK389USB01"
                and (usb / "idVendor").read_text().strip() == "1d6b"
                and (usb / "idProduct").read_text().strip() == "0104"
            ):
                options.append(dev.name)
        except OSError:
            continue
    if len(options) > 1:
        raise RuntimeError("Multiple Kopendraw interfaces found. Connect only one reader.")
    return options[0] if options else None


def nm(*args):
    p = subprocess.run(["nmcli", "--wait", "12", *args], text=True, capture_output=True, timeout=18)
    if p.returncode:
        raise RuntimeError(p.stderr.strip() or "NetworkManager could not configure USB")
    return p.stdout


def profile(name, uid):
    return [
        "connection",
        "add",
        "save",
        "no",
        "type",
        "ethernet",
        "ifname",
        name,
        "con-name",
        "Kopendraw-" + uid[:8],
        "connection.uuid",
        uid,
        "autoconnect",
        "no",
        "802-3-ethernet.cloned-mac-address",
        "preserve",
        "ipv4.method",
        "manual",
        "ipv4.addresses",
        PC + "/30",
        "ipv4.never-default",
        "yes",
        "ipv4.ignore-auto-dns",
        "yes",
        "ipv6.method",
        "disabled",
    ]


@contextlib.contextmanager
def temporary_network(name):
    if identify() != name:
        raise RuntimeError("The USB device changed. Reconnect your Kobo.")
    uid = str(uuid.uuid4())
    nm(*profile(name, uid))
    try:
        nm("connection", "up", "uuid", uid, "ifname", name)
        if identify() != name:
            raise RuntimeError("The Kopendraw interface disconnected.")
        yield
    finally:
        try:
            nm("connection", "delete", "uuid", uid)
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
            print("Could not remove temporary network profile", uid, exc)


def feed(s, n):
    b = bytearray()
    while len(b) < n:
        chunk = s.recv(n - len(b))
        if not chunk:
            raise ConnectionError("The Kobo closed the connection. Check pairing.")
        b.extend(chunk)
    return bytes(b)


def read_key():
    if not KEY_FILE.exists():
        raise RuntimeError("No pairing key found. Run python3 tinta.py install first.")
    key = KEY_FILE.read_bytes()
    if not re.fullmatch(b"[0-9a-f]{32}", key):
        raise RuntimeError("Invalid local key. Reinstall Kopendraw.")
    return key


@contextlib.contextmanager
def connect(status=print, timeout=180):
    key = read_key()
    status("Waiting for the Kobo. Connect the cable, tap Cancel and open NickelMenu → Start USB.")
    end = time.monotonic() + timeout if timeout is not None else None
    while not (name := identify()):
        if end is not None and time.monotonic() > end:
            raise RuntimeError(
                "USB interface missing. On the reader, open NickelMenu → Kopendraw · Status."
            )
        time.sleep(1.5 if end is None else 0.4)
    status("USB interface found · " + name)
    time.sleep(0.6)  # Allow NetworkManager to register the interface.
    with temporary_network(name):
        for i in range(10):
            try:
                s = socket.create_connection((KOBO, PORT), timeout=2, source_address=(PC, 0))
                break
            except OSError:
                if i == 9:
                    raise
                time.sleep(0.4)
        with s:
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            s.settimeout(4)
            s.sendall(key)
            header = feed(s, HEADER.size)
            s.setblocking(False)
            status("Kobo paired. Open an empty basic notebook.")
            yield s, header
