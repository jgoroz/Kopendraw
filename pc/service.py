"""Install a Fedora user service that runs independently of the download folder."""

from pathlib import Path
import os
import subprocess
import time
from . import office, usb
from .install import ROOT, write_file

UNIT_NAME = "tintakobo.service"
MARKER = b"# Kopendraw - user USB receiver\n"
UNIT_MARKERS = (MARKER, b"# TintaKobo - receptor USB del usuario\n")
MODULES = ("__init__", "install", "office", "bridge", "output", "strokes", "usb")
FILES = ["tinta.py"] + ["pc/" + n + ".py" for n in MODULES]


def locations():
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return config / "systemd/user" / UNIT_NAME, data / "tintakobo/receptor"


def unit(directory):
    path = str(directory / "tinta.py")
    if not directory.is_absolute() or any(ord(c) < 32 for c in path):
        raise RuntimeError("Invalid installation path.")
    path = path.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$")
    return (
        MARKER
        + f'''[Unit]
Description=Kopendraw · Local USB pen receiver
PartOf=graphical-session.target

[Service]
Type=simple
Environment=KOPENDRAW_USER_SERVICE=1
ExecStart=/usr/bin/python3 -sBu "{path}" onlyoffice
Restart=on-failure
RestartSec=8
KillSignal=SIGINT
KillMode=mixed
TimeoutStopSec=24
UMask=0077
NoNewPrivileges=yes

[Install]
WantedBy=default.target
'''.encode()
    )


def ctl(*args, verify=True):
    p = subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, timeout=40)
    if verify and p.returncode:
        raise RuntimeError(p.stderr.strip() or "Could not manage the user service.")
    return p.returncode == 0


def owned(unit):
    if unit.is_symlink() or (unit.exists() and not unit.read_bytes().startswith(UNIT_MARKERS)):
        raise RuntimeError(
            "The systemd unit belongs to another installation. Leaving it unchanged."
        )
    return unit.is_file()


def check_directory(directory):
    marker = directory / "origen"
    if (
        directory.is_symlink()
        or (directory / "pc").is_symlink()
        or (directory.exists() and not (marker.is_file() and marker.read_bytes() in UNIT_MARKERS))
    ):
        raise RuntimeError("Another installation already uses the receiver directory.")


def install():
    usb.read_key()
    file_path, directory = locations()
    contents = unit(directory)
    exists = owned(file_path)
    check_directory(directory)
    office.path()
    ctl("list-units", "--no-pager", UNIT_NAME)
    if exists:
        ctl("stop", UNIT_NAME)
    try:
        write_file(directory / "origen", MARKER)
        for name in FILES:
            write_file(directory / name, (ROOT / name).read_bytes())
        office.install(as_service=True)
        write_file(file_path, contents)
        ctl("daemon-reload")
        ctl("enable", "--now", UNIT_NAME)
        time.sleep(0.65)
        if not ctl("is-active", "--quiet", UNIT_NAME, verify=False):
            raise RuntimeError(
                "Receiver startup failed. Stop the previous session with Ctrl+C and run journalctl --user -u tintakobo -n 12."
            )
    except Exception:
        if exists:
            ctl("start", UNIT_NAME, verify=False)
        raise
    print(
        "Receiver running. It will start at login. In ONLYOFFICE, open Kopendraw and click Connect."
    )


def remove():
    file_path, directory = locations()
    if not owned(file_path):
        print("No Kopendraw service is installed.")
        return
    check_directory(directory)
    ctl("disable", "--now", UNIT_NAME)
    file_path.unlink()
    ctl("daemon-reload")
    for n in FILES + ["origen"]:
        (directory / n).unlink(missing_ok=True)
    for p in (directory / "pc", directory):
        if p.is_dir() and not any(p.iterdir()):
            p.rmdir()
    print("Automatic startup disabled. The plugin and pairing are still available.")


def status():
    file_path, _ = locations()
    if not owned(file_path):
        return "manual"
    return (
        "active" if ctl("is-active", "--quiet", UNIT_NAME, verify=False) else "installed, inactive"
    )
