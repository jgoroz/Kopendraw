"""Simulate configfs and the mount in a temporary folder without accessing USB."""

from pathlib import Path
import tempfile
import unittest
import subprocess
from pc.install import KOBO, MODEL


class ConfigUSB(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        root = self.root = Path(t.name)
        for name in [
            "config/usb_gadget",
            "tmp",
            "sys/class/net/usb0",
            "sys/class/input/event2/device",
            "sys/class/udc/virtual",
            "mnt/onboard/.adds/tintakobo",
            "mnt/onboard/.kobo",
            "dev/input",
            "proc",
            "bin",
        ]:
            (root / name).mkdir(parents=True)
        self.base = root / "mnt/onboard/.adds/tintakobo"
        (root / "mnt/onboard/.kobo/version").write_text("model," + MODEL)
        (root / "sys/class/input/event2/device/name").write_text("Elan Touchscreen")
        (root / "sys/class/net/usb0/address").write_text("02:7a:4b:38:90:02")
        (root / "dev/input/event2").touch()
        (self.base / "clave").write_text("a" * 32)
        (root / "proc/mounts").write_text(
            f"sim {root}/mnt/onboard vfat rw 0 0\nnone {root}/config configfs rw 0 0\n"
        )
        self.original = root / "config/usb_gadget/g1"
        (self.original / "functions/mass_storage.0/lun.0").mkdir(parents=True)
        self.lun = self.original / "functions/mass_storage.0/lun.0/file"
        self.lun.touch()
        (self.original / "UDC").write_text("virtual\n")
        self.script = root / "test.sh"
        content = (KOBO / "inicio.sh").read_text()
        for name in ["/mnt/onboard", "/dev/input", "/sys/class", "/proc/mounts", "/tmp/tintakobo"]:
            content = content.replace(name, str(root) + name)
        content = content.replace(
            "PATH=/sbin:/bin:/usr/sbin:/usr/bin", f"PATH={root}/bin:/usr/bin:/bin"
        )
        content = content.replace('[ -c "$event" ]', '[ -f "$event" ]')
        self.script.write_text(content)

        def stub(f, s):
            f.write_text("#!/bin/sh\nset -e\nROOT=" + str(root) + "\n" + s)
            f.chmod(0o700)

        stub(root / "bin/ifconfig", 'echo "$@" >> "$ROOT/llamadas"\n')
        stub(root / "bin/mount", "exit 35\n")
        stub(root / "bin/umount", "exit 35\n")
        stub(
            root / "bin/mkdir",
            """
/usr/bin/mkdir "$@"
case "$1" in
  */usb_gadget/tintakobo)
    /usr/bin/mkdir "$1/strings" "$1/configs" "$1/functions" ;;
  */configs/c.1) /usr/bin/mkdir "$1/strings" ;;
esac
""",
        )
        stub(
            root / "bin/rmdir",
            """
case "$1" in
 "$ROOT"/config/usb_gadget/tintakobo*)
    find "$1" -maxdepth 1 -type f -delete
    for part in strings functions configs; do
      if [ -d "$1/$part" ]; then /usr/bin/rmdir "$1/$part"; fi
    done ;;
esac
/usr/bin/rmdir "$@"
""",
        )
        stub(
            self.base / "tinta-arm",
            """
[ "$1" != "--probe" ] || exit 0
test "$1" = "$ROOT/dev/input/event2"
test "$2" = "usb0"
test -z "$(cat "$ROOT/config/usb_gadget/g1/UDC")"
G="$ROOT/config/usb_gadget/tintakobo"
test "$(cat "$G/UDC")" = virtual
test "$(cat "$G/strings/0x409/product")" = "TintaKobo USB"
test -L "$G/configs/c.1/rndis.usb0"
test "$(cat)" = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
echo comprobado
if [ -f "$ROOT/fallar" ]; then exit 7; fi
""",
        )

    def launch(self):
        r = subprocess.run(["sh", str(self.script)], timeout=6, capture_output=True)
        self.assertEqual((self.original / "UDC").read_text().strip(), "virtual")
        self.assertFalse((self.root / "tmp/tintakobo").exists())
        self.assertFalse((self.root / "config/usb_gadget/tintakobo").exists())
        return r.returncode, (self.base / "estado.log").read_text()

    def test_session(self):
        rc, log = self.launch()
        self.assertEqual(rc, 0, log)
        self.assertIn("comprobado", log)
        self.assertEqual(
            (self.root / "llamadas").read_text().strip().splitlines(),
            ["usb0 192.168.241.2 netmask 255.255.255.252 up", "usb0 down"],
        )

    def test_restore_after_agent_error(self):
        (self.root / "fallar").touch()
        rc, log = self.launch()
        self.assertEqual(rc, 7, log)
        self.assertIn("comprobado", log)

    def test_exported_storage(self):
        self.lun.write_text("/simulado")
        rc, log = self.launch()
        self.assertNotEqual(rc, 0)
        self.assertIn("Storage active", log)
        self.assertFalse((self.root / "llamadas").exists())

    def test_missing_digitizer(self):
        (self.root / "sys/class/input/event2/device/name").write_text("Buttons")
        rc, log = self.launch()
        self.assertNotEqual(rc, 0)
        self.assertIn("Digitizer not found", log)
