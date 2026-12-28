#!/usr/bin/env python3
"""Kopendraw command line for Fedora and ONLYOFFICE."""

import argparse
import os
import shutil
import subprocess
import sys
from pc import install, usb
from pc.strokes import Decoder, DEMO_HEADER, sample_events, Pointer

# Accept commands saved by users of the original TintaKobo release.
ALIASES = {
    "actualizar": "update",
    "sin-arranque": "disable-autostart",
    "estado": "status",
    "diagnostico": "diagnose",
    "prueba": "check",
    "complemento": "plugin",
    "quitar-complemento": "uninstall-plugin",
    "ensayo": "demo",
    "puntero": "pointer",
    "demo-puntero": "pointer-demo",
    "instalar": "install",
    "iniciar": "onlyoffice",
    "retirar": "uninstall",
    "quitar-nickelmenu": "uninstall-nickelmenu",
    "--sin-nickelmenu": "--skip-nickelmenu",
    "--zona": "--area",
    "--ranura": "--slot",
    "--sin-presion": "--ignore-pressure",
}
COMMANDS = {
    "diagnose": "Check local dependencies and device status (default)",
    "check": "Test the pen decoder with simulated data",
    "install": "Pair the reader and install the NickelMenu entries",
    "update": "Install the plugin and start the desktop service at login",
    "status": "Show service status and run diagnostics",
    "disable-autostart": "Stop and remove the user service",
    "plugin": "Install the plugin for manual use or refresh the running service",
    "onlyoffice": "Run a foreground receiver for the plugin",
    "demo": "Send two test strokes to the plugin",
    "pointer": "Control the GNOME pointer with the pen (experimental)",
    "pointer-demo": "Test the GNOME pointer mode",
    "uninstall-plugin": "Remove the desktop service and plugin",
    "uninstall": "Remove Kopendraw files from the reader",
    "uninstall-nickelmenu": "Remove NickelMenu itself after separate confirmation",
}


def check():
    events = []
    pointer = Pointer(
        (110, 90, 600, 800),
        lambda x, y: events.append(("move", x, y)),
        lambda value: events.append(("button", value)),
    )
    reader = Decoder(DEMO_HEADER, pointer)
    for data in sample_events():
        for i in range(0, len(data), 7):
            reader.feed(data[i : i + 7])
    actions = [e[1] for e in events if e[0] == "button"]
    points = [e[1:] for e in events if e[0] == "move"]
    if (
        actions != [True, False, True, False]
        or len(points) != 222
        or not all(110 <= x < 710 and 90 <= y < 890 for x, y in points)
    ):
        raise RuntimeError("Unexpected pen event sequence.")
    print("Local test passed · 2 strokes, 222 points, 2 simulated presses and releases.")


def diagnose():
    from pc import office

    print("Kopendraw 2.1 / Read-only diagnostics")
    print(
        "Desktop:",
        os.environ.get("XDG_CURRENT_DESKTOP", "unknown"),
        os.environ.get("XDG_SESSION_TYPE", ""),
    )
    print("ONLYOFFICE:", shutil.which("desktopeditors") or "not detected")
    try:
        available = (office.path() / "config.json").is_file()
        print("Plugin:", "installed" if available else "missing · run python3 tinta.py plugin")
    except RuntimeError as exc:
        print("Plugin:", exc)
    print("NetworkManager:", shutil.which("nmcli") or "not detected")
    try:
        from pc.pointer_ui import Gtk

        print(
            "Optional GTK pointer mode installed. Display available:",
            "yes" if Gtk.init_check()[0] else "no",
        )
    except (ImportError, ValueError) as exc:
        print("Optional pointer dependencies missing:", exc)
    agent = install.KOBO / "tinta-arm"
    print("ARM agent:", "available" if agent.is_file() else "run sh tools/build.sh")
    try:
        root = install.find()
        print("Reader in file transfer mode · firmware", install.validate(root))
        print("Writable:", "yes" if os.access(root, os.W_OK) else "no")
        directory, menu, _ = install.paths(root)
        complete = (
            menu.is_file()
            and menu.read_bytes() == (install.KOBO / "menu").read_bytes()
            and all(
                (directory / n).is_file()
                and (directory / n).read_bytes() == (install.KOBO / n).read_bytes()
                for n in ("inicio.sh", "tinta-arm")
            )
            and (directory / "clave").is_file()
        )
        print("Reader installation:", "verified" if complete else "absent or different version")
    except (RuntimeError, OSError) as exc:
        print("Reader file transfer unavailable.", exc)
    print("Drawing interface:", usb.identify() or "inactive")
    print("Local pairing key:", "present" if usb.KEY_FILE.is_file() else "missing")
    check()


def area_arg(value):
    try:
        x, y, w, h = map(float, value.split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Use x,y,width,height as percentages.") from exc
    if not (x >= 0 and y >= 0 and w >= 5 and h >= 5 and x + w <= 100 and y + h <= 100):
        raise argparse.ArgumentTypeError("The area must fit the screen.")
    return x, y, w, h


def main():
    parser = argparse.ArgumentParser(
        description="Use a Kobo Elipsa 2E as a pen tablet in ONLYOFFICE.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Commands\n" + "\n".join(f"  {k:25s}{v}" for k, v in COMMANDS.items()),
    )
    parser.add_argument(
        "command", nargs="?", default="diagnose", choices=COMMANDS, metavar="COMMAND"
    )
    parser.add_argument(
        "--skip-nickelmenu", action="store_true", help="Use an existing NickelMenu installation"
    )
    parser.add_argument(
        "--area",
        type=area_arg,
        metavar="X,Y,W,H",
        help="Fixed pointer area in percent, e.g. 8,30,30,55",
    )
    parser.add_argument(
        "--slot", type=int, choices=range(32), metavar="N", help="Select a pen contact slot (0–31)"
    )
    parser.add_argument(
        "--ignore-pressure", action="store_true", help="Accept zero pressure from the digitizer"
    )
    parser.add_argument("--version", action="version", version="Kopendraw 2.1.0")
    args = parser.parse_args([ALIASES.get(item, item) for item in sys.argv[1:]])
    cmd = args.command
    if cmd == "diagnose":
        return diagnose()
    if cmd == "check":
        return check()
    if os.geteuid() == 0:
        raise RuntimeError("Run this as your regular desktop user, without sudo.")
    if cmd in ("update", "disable-autostart", "status", "plugin", "uninstall-plugin"):
        from pc import service, office

        if cmd == "update":
            return service.install()
        if cmd == "disable-autostart":
            return service.remove()
        if cmd == "status":
            print("Receiver:", service.status())
            return diagnose()
        if service.owned(service.locations()[0]):
            if cmd == "uninstall-plugin":
                service.remove()
            else:
                return service.install()
        return office.install(cmd == "uninstall-plugin")
    if cmd in ("onlyoffice", "demo"):
        if args.area:
            parser.error("--area requires pointer or pointer-demo.")
        print("Open Plugins → Kopendraw in ONLYOFFICE.")
        from pc import bridge

        if cmd == "demo":
            return bridge.demo()
        return bridge.run_receiver(args.slot, args.ignore_pressure)
    if cmd == "uninstall":
        return install.remove(install.find())
    if cmd == "uninstall-nickelmenu":
        return install.remove_nickelmenu(install.find())
    if cmd == "install":
        if not (install.KOBO / "tinta-arm").is_file():
            raise RuntimeError("Build the ARM agent with sh tools/build.sh first.")
        return install.install(args.skip_nickelmenu)
    try:
        from pc.pointer_ui import show, check_display
    except (ImportError, ValueError) as exc:
        raise RuntimeError("Missing desktop components. See docs/guide.md. " + str(exc)) from exc
    check_display()
    if cmd == "pointer-demo":
        return show(fixed_area=args.area)
    print("Select Draw → Pen in ONLYOFFICE. Cancel file transfer on the reader.")
    with usb.connect() as (sock, header):
        show(sock, header, fixed_area=args.area)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
        sys.exit(130)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, EOFError) as exc:
        print("Kopendraw ·", exc, file=sys.stderr)
        sys.exit(1)
