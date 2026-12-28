#!/usr/bin/env python3
"""Build a distributable plugin and a reproducible ZIP from reviewed paths."""

import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
import stat
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PANEL = ("config.json", "index.html", "icon.png", "icon2.png", "motor.js", "panel.js", "dibujo.js")
# Never collect the installed plugin, pairing keys, notebook data or user profiles.
FILES = (
    "README.md",
    "LICENSE",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md",
    "SECURITY.md",
    "NOTICE.md",
    "docs/guide.md",
    "docs/development.md",
    "examples/wave.docx",
    "examples/styles.docx",
    "tinta.py",
    "kobo/menu",
    "kobo/inicio.sh",
    "kobo/tinta-arm",
    "kobo/tinta.c",
    "pc/__init__.py",
    "pc/capture.py",
    "pc/service.py",
    "pc/install.py",
    "pc/office.py",
    "pc/bridge.py",
    "pc/output.py",
    "pc/strokes.py",
    "pc/usb.py",
    "pc/pointer_ui.py",
    "tools/build.sh",
    "tools/llvm_arm.py",
    "tools/package.py",
    "tools/check.sh",
    "tests/test_core.py",
    "tests/test_receiver.py",
    "tests/test_examples.py",
    "tests/test_pointer.py",
    "tests/test_gadget.py",
    "tests/test_integration.py",
    "tests/test_panel.js",
    "tests/test_motor.js",
    "tests/test_release.py",
)
EXECUTABLES = {"tinta.py", "tools/build.sh", "tools/check.sh", "kobo/inicio.sh", "kobo/tinta-arm"}


def read(path):
    source = ROOT / path
    if source.resolve() != source or not source.is_file():
        raise ValueError(f"Expected a regular project file at {path}")
    return source.read_bytes()


def archive(files, prefix=""):
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as package:
        for name, data in sorted(files.items()):
            item = zipfile.ZipInfo(prefix + name)
            item.create_system = 3
            mode = 0o755 if name in EXECUTABLES else 0o644
            item.external_attr = (stat.S_IFREG | mode) << 16
            package.writestr(item, data, compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(buf) as package:
        if package.testzip() is not None:
            raise ValueError("ZIP validation failed")
    return buf.getvalue()


def checksum(data, name):
    return f"{hashlib.sha256(data).hexdigest()}  {name}\n"


def build_plugin():
    files = {name: read("plugin/" + name) for name in PANEL}
    if files["panel.js"].count(b'const claveLocal="";') != 1:
        raise ValueError("Refusing to package a personalized panel")
    return archive(files)


def write(path, data):
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError("Refusing a symbolic link as output")
    path.write_bytes(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plugin", action="store_true", help="Only build the ONLYOFFICE plugin")
    args = parser.parse_args()
    plugin = build_plugin()
    write(ROOT / "Kopendraw.plugin", plugin)
    if args.plugin:
        print("Built Kopendraw.plugin")
        return
    version = json.loads(read("plugin/config.json"))["version"]
    if not version or not all(n.isdigit() for n in version.split(".")):
        raise ValueError("Invalid version")
    files = {name: read(name) for name in FILES}
    files.update({"plugin/" + name: read("plugin/" + name) for name in PANEL})
    files["Kopendraw.plugin"] = plugin
    files["SHA256SUMS"] = "".join(
        checksum(data, name) for name, data in sorted(files.items())
    ).encode()
    package = archive(files, "Kopendraw/")
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    name = f"Kopendraw-{version}.zip"
    write(dist / name, package)
    write(dist / (name + ".sha256"), checksum(package, name).encode())
    print(checksum(package, name), end="")


if __name__ == "__main__":
    main()
