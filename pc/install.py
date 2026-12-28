"""Reversible installation for the Kobo Elipsa 2E (N605)."""

import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import subprocess
import tarfile
import tempfile
import urllib.request
from . import usb

ROOT = Path(__file__).resolve().parents[1]
KOBO = ROOT / "kobo"
VER = "v0.6.0"
# Pin the exact upstream release. A changed binary needs a reviewed update.
NM_DIGEST = "sha256:322ff9aa863860e8f5f7e0b55cae561c54bf95983b9bce1d19819d1225d064af"
# Recognize the unmodified 2.0 menu only when the reader has our installation marker.
LEGACY_MENU = "963d68ec3f07c5c5e7422531524d71e30eff4a17dc1c5bf62c6fe8c77fa7ed89"
API = "https://api.github.com/repos/pgaskin/NickelMenu/releases/tags/" + VER
NM_URL = "https://github.com/pgaskin/NickelMenu/releases/download/" + VER + "/KoboRoot.tgz"
MODEL = "00000000-0000-0000-0000-000000000389"
MARKER = b"TintaKobo 1\n"


def find():
    output = subprocess.run(
        ["lsblk", "-J", "-o", "LABEL,MOUNTPOINT,TRAN"], check=True, capture_output=True, text=True
    ).stdout
    matches = []

    def find_devices(ready, transport=None):
        for rec in ready:
            mode = rec.get("tran") or transport
            if rec.get("label") == "KOBOeReader" and rec.get("mountpoint") and mode == "usb":
                matches.append(Path(rec["mountpoint"]))
            find_devices(rec.get("children", []), mode)

    find_devices(json.loads(output)["blockdevices"])
    if len(matches) != 1:
        raise RuntimeError("Connect one Kobo over USB and tap Connect to transfer files.")
    path = matches[0]
    if not path.is_mount():
        raise RuntimeError("The Kobo mount point is no longer available.")
    return path


def validate(path):
    fields = (path / ".kobo/version").read_text().strip().split(",")
    if len(fields) < 6 or fields[5].lower() != MODEL:
        raise RuntimeError("Expected an Elipsa 2E (N605 / 389). No files were written.")
    if not fields[2].startswith("4."):
        raise RuntimeError("Kopendraw requires firmware 4.x with NickelMenu.")
    for d in [".kobo", ".adds", ".adds/nm", ".adds/tintakobo"]:
        if (path / d).is_symlink():
            raise RuntimeError("Unexpected directory on the Kobo.")
    return fields[2]


def download(url, limit):
    req = urllib.request.Request(url, headers={"User-Agent": "Kopendraw-Fedora/2.1"})
    with urllib.request.urlopen(req, timeout=25) as f:
        if not f.url.startswith("https://"):
            raise RuntimeError("HTTPS required.")
        data = f.read(limit + 1)
        if len(data) > limit:
            raise RuntimeError("Download exceeds the size limit.")
        return data


def verify_nm(data, digest):
    if (
        not re.fullmatch("sha256:[a-f0-9]{64}", digest)
        or "sha256:" + hashlib.sha256(data).hexdigest() != digest
    ):
        raise RuntimeError("NickelMenu SHA-256 mismatch. Installation canceled.")
    # Inspect the update archive without extracting it.
    lib = False
    total = 0
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as arc:
        for x in arc:
            path = PurePosixPath(x.name)
            total += x.size
            if (
                total > 16 * 1024 * 1024
                or path.is_absolute()
                or ".." in path.parts
                or not (x.isdir() or x.isfile())
            ):
                raise RuntimeError("Unexpected NickelMenu package structure.")
            if x.isfile() and path.name == "libnm.so":
                lib = True
    if not lib:
        raise RuntimeError("The package does not contain libnm.so.")
    return data


def get_nickelmenu():
    print(
        "Downloading NickelMenu "
        + VER
        + " from the pgaskin repository and checking its SHA-256 digest…"
    )
    try:
        meta = json.loads(download(API, 1024 * 1024))
        asset = next((x for x in meta["assets"] if x["name"] == "KoboRoot.tgz"), None)
        if not asset or asset["browser_download_url"] != NM_URL or asset.get("digest") != NM_DIGEST:
            raise RuntimeError("GitHub did not provide the expected asset and checksum.")
        return verify_nm(download(NM_URL, 4 * 1024 * 1024), NM_DIGEST)
    except (OSError, KeyError, ValueError, RuntimeError, tarfile.TarError) as e:
        raise RuntimeError(
            f"{e}\nInstall NickelMenu from https://pgaskin.net/NickelMenu/ and run python3 tinta.py install --skip-nickelmenu."
        ) from e


def write_file(path, contents):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix=".tinta-", dir=path.parent, delete=False) as t:
        temp = Path(t.name)
        try:
            t.write(contents)
            t.flush()
            os.fsync(t.fileno())
            t.close()
            if temp.read_bytes() != contents:
                raise OSError("Verification failed for " + path.name)
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def paths(path):
    return path / ".adds/tintakobo", path / ".adds/nm/tintakobo", path / ".kobo/KoboRoot.tgz"


def inspect_installation(path):
    version = validate(path)
    print(f"Elipsa 2E · firmware {version}")
    if not os.access(path, os.W_OK) or os.statvfs(path).f_flag & os.ST_RDONLY:
        raise RuntimeError(
            "The Kobo is read-only. Use your Fedora desktop terminal. Do not force a writable mount."
        )
    d, m, u = paths(path)
    for name in ("marca", "inicio.sh", "tinta-arm", "clave", "estado.log"):
        if (d / name).is_symlink():
            raise RuntimeError("Unexpected symbolic link in the reader installation.")
    if d.exists() and (not (d / "marca").is_file() or (d / "marca").read_bytes() != MARKER):
        raise RuntimeError(
            "The existing .adds/tintakobo directory is not managed by this installer. Leaving it unchanged."
        )
    if m.is_symlink() or (m.exists() and not m.is_file()):
        raise RuntimeError("Unexpected NickelMenu path.")
    if m.exists():
        menu = m.read_bytes()
        legacy = d.exists() and hashlib.sha256(menu).hexdigest() == LEGACY_MENU
        if not legacy and menu not in (b"", (KOBO / "menu").read_bytes()):
            raise RuntimeError(
                "A different menu configuration already uses this name. Leaving it unchanged."
            )
    if u.exists() or u.is_symlink():
        raise RuntimeError("A KoboRoot.tgz update is pending. Finish that update first.")
    return d, m, u


def copy_files(path, nickel=None):
    d, m, u = inspect_installation(path)
    if (m.parent / "uninstall").exists():
        raise RuntimeError("NickelMenu removal is pending.")
    if usb.KEY_FILE.exists():
        key = usb.read_key()
    else:
        key = secrets.token_hex(16).encode()
        write_file(usb.KEY_FILE, key)
    if (d / "clave").exists() and (d / "clave").read_bytes() != key:
        raise RuntimeError(
            "The Kobo is paired with another key. Remove Kopendraw on the original PC before switching computers."
        )
    files = {
        d / "marca": MARKER,
        d / "inicio.sh": (KOBO / "inicio.sh").read_bytes(),
        d / "tinta-arm": (KOBO / "tinta-arm").read_bytes(),
        d / "clave": key,
        m: (KOBO / "menu").read_bytes(),
    }
    if nickel is not None:
        files[u] = nickel
    before = {p: p.read_bytes() if p.exists() else None for p in files}
    written = []
    try:
        for p, data in files.items():
            if p == u and p.exists():
                raise RuntimeError("A new update appeared. Installation canceled.")
            write_file(p, data)
            written.append(p)
        subprocess.run(["sync", "-f", str(path)], check=True)
        for p, data in files.items():
            if p.read_bytes() != data:
                raise OSError("Could not verify " + p.name)
    except BaseException:
        for p in reversed(written):
            if before[p] is None:
                p.unlink(missing_ok=True)
            else:
                write_file(p, before[p])
        if d.is_dir() and not any(d.iterdir()):
            d.rmdir()
        raise


def install(skip_nm=False):
    path = find()
    d, m, u = inspect_installation(path)
    existing = (m.parent / "doc").exists() or m.exists()
    include_nm = not skip_nm and not existing
    if include_nm:
        print(
            "This will install NickelMenu "
            + VER
            + " (an unofficial reader extension) and Kopendraw."
        )
        print(
            "This will copy .kobo/KoboRoot.tgz. The Kobo will apply the package after ejection and restart."
        )
        print("If NickelMenu is installed, cancel and use install --skip-nickelmenu.")
    else:
        print(
            "This will copy Kopendraw into your existing NickelMenu installation. No firmware package will be installed."
        )
    print("Back up your notes before proceeding. Keep the cable connected while copying.")
    if input("Install? [y/N] ").strip().lower() not in ("y", "yes"):
        print("Canceled.")
        return False
    package = get_nickelmenu() if include_nm else None
    if find() != path:
        raise RuntimeError("The connected device changed during setup.")
    copy_files(path, package)
    print("Files verified. Eject KOBOeReader in Files and unplug the cable.")
    print(
        "Wait for the restart. If NickelMenu was already installed and the items are missing, restart the reader."
    )
    print("Reconnect the cable, tap Cancel and choose NickelMenu → Kopendraw · Start USB.")
    print("For automatic startup, close ONLYOFFICE and run python3 tinta.py update once on Fedora.")
    return True


def remove(path):
    d, m, u = inspect_installation(path)
    if not (d / "marca").is_file():
        raise RuntimeError("No Kopendraw installation found.")
    m.unlink(missing_ok=True)
    for name in ["tinta-arm", "inicio.sh", "clave", "estado.log", "marca"]:
        (d / name).unlink(missing_ok=True)
    if not any(d.iterdir()):
        d.rmdir()
    print("Kopendraw removed. NickelMenu and other extensions are unchanged.")


def remove_nickelmenu(path):
    d, m, u = inspect_installation(path)
    if m.exists():
        raise RuntimeError("Remove Kopendraw first.")
    if not m.parent.is_dir():
        raise RuntimeError("NickelMenu folder not found.")
    print("This removes NickelMenu and disables every shortcut in that menu.")
    if input("Type UNINSTALL to continue: ").strip() == "UNINSTALL":
        (m.parent / "uninstall").touch(exist_ok=True)
        print("Eject the Kobo and restart it.")
