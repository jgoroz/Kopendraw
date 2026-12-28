import os
import hashlib
import io
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch, Mock
from pc import install as inst, usb
from pc.strokes import (
    Decoder,
    Pointer,
    Point,
    DEMO_HEADER,
    EV,
    HEADER,
    sample_events,
    ABS,
    SYN,
    KEY,
    MX,
    MY,
    MP,
    MD,
    TOOL,
    TRACK,
    SLOT,
    X,
    Y,
    TOUCH,
    PEN,
)
from pc.pointer_ui import map_monitor, bounds, draw_canvas, CSS, Gtk, cairo, PointerWindow


def encode_events(*events):
    return b"".join(EV.pack(*t) for t in events)


def frame(*events):
    return encode_events(*[(ABS, c, v) for c, v in events], (SYN, 0, 0))


def evdev(data):
    return b"".join(struct.pack("<iiHHi", 123, 456, t, c, v) for t, c, v in EV.iter_unpack(data))


class DecoderTests(unittest.TestCase):
    def setUp(self):
        self.p = []
        self.r = Decoder(DEMO_HEADER, self.p.append)

    def feed(self, *args):
        self.r.feed(frame(*args))

    def pen(self):
        self.feed((SLOT, 4), (TRACK, 130), (MX, 1600), (MY, 700), (TOOL, 1), (MP, 250))

    def test_fragmented_input_and_gestures(self):
        data = b"".join(sample_events())
        for b in data:
            self.r.feed(bytes([b]))
        self.assertEqual(len(self.p), 224)
        self.assertEqual(self.p.count(None), 2)
        self.assertIsNone(self.p[-1])

    def test_palm_rejection(self):
        self.feed((SLOT, 0), (TRACK, 1), (MX, 1800), (MY, 200), (MP, 30), (TOOL, 0))
        self.assertFalse(self.p)
        self.pen()
        self.feed((SLOT, 0), (MY, 1300))
        self.assertEqual(len(self.p), 1)
        self.feed((SLOT, 4), (TRACK, -1))
        self.assertEqual(self.p[-1], None)
        self.feed((SLOT, 0), (MY, 1350))
        self.assertEqual(len(self.p), 2)

    def test_absolute_rotation_and_mirror(self):
        self.feed((SLOT, 4), (TRACK, 1), (TOOL, 1), (MX, 1872), (MY, 0), (MP, 4095))
        self.assertEqual(self.p[-1], Point(0, 0, 1))
        self.r.rotation = 1
        self.feed((MP, 4094))
        self.assertEqual((self.p[-1].x, self.p[-1].y), (1.0, 0.0))
        self.r.mirror = True
        self.feed((MX, 1872))
        self.assertEqual(self.p[-1].x, 0.0)

    def test_new_contact_same_position(self):
        self.pen()
        self.feed((TRACK, -1))
        self.feed((TRACK, 131), (MX, 1550))
        self.assertEqual(len(self.p), 3)
        self.assertEqual(self.p[0].x, self.p[2].x)

    def test_missing_tool_type(self):
        self.r = Decoder(HEADER.pack(b"TTK1", 0, 1872, 0, 1404, 512, 3), self.p.append)
        self.feed((SLOT, 4), (TRACK, 1), (MX, 0), (MY, 1404), (MP, 512))
        self.assertEqual(self.p, [Point(1, 1, 1)])

    def test_contact_switch_without_lift(self):
        self.pen()
        self.feed((TRACK, 131), (MX, 1300))
        self.assertIsNone(self.p[-2])

    def test_distance_and_pressure(self):
        self.feed((SLOT, 4), (TRACK, 1), (TOOL, 1), (MX, 0), (MY, 0), (MP, 0))
        self.assertFalse(self.p)
        self.feed((MD, 4), (MP, 100))
        self.assertFalse(self.p)
        self.feed((MD, 0))
        self.assertEqual(len(self.p), 1)
        self.feed((MP, 0))
        self.assertIsNone(self.p[-1])
        self.r.ignore_pressure = True
        self.feed((MY, 52))
        self.assertEqual(len(self.p), 3)

    def test_lost_sync(self):
        self.pen()
        self.r.feed(EV.pack(SYN, 3, 0))
        self.pen()
        self.feed((MY, 8))
        self.assertEqual(len(self.p), 2)
        self.assertIsNone(self.p[-1])

    def test_release_for_eraser(self):
        events = []
        p = Pointer((5, 11, 101, 201), lambda x, y: events.append((x, y)), events.append)
        p(Point(1, 1, 0.6))
        p(Point(0.5, 0.4, 0.5, 2))
        p.release()
        self.assertEqual(events, [(105, 211), True, False])

    def test_unknown_slot(self):
        self.feed((SLOT, 500), (MX, 42), (MY, 6), (TRACK, 2), (TOOL, 1))
        self.assertFalse(self.p)

    def test_calibrate(self):
        self.r.learn()
        self.feed((SLOT, 1), (TRACK, 1), (TOOL, 0), (MX, 1800), (MY, 701), (MP, 1))
        self.assertEqual(self.r.learned_slot, 1)
        self.assertEqual(len(self.p), 1)

    def test_separate_pen_node(self):
        self.r = Decoder(HEADER.pack(b"TTK1", 0, 1872, 0, 1404, 4095, 2), self.p.append)
        self.r.feed(
            encode_events(
                (KEY, PEN, 1),
                (ABS, X, 1872),
                (ABS, Y, 0),
                (ABS, 24, 7),
                (KEY, TOUCH, 1),
                (SYN, 0, 0),
                (KEY, TOUCH, 0),
                (SYN, 0, 0),
            )
        )
        self.assertEqual(len(self.p), 2)
        self.assertIsNone(self.p[-1])

    def test_invalid_header(self):
        for header in [b"\0" * 28, HEADER.pack(b"TTK1", 2, 2, 0, 1, 0, 1)]:
            with self.assertRaises(ValueError):
                Decoder(header, print)


class PortalTests(unittest.TestCase):
    def test_dual_monitor(self):
        m = [(0, 0, 1920, 1080), (1920, 0, 1920, 1080)]
        self.assertEqual(
            (9, 1, 1920, 1080), map_monitor([(9, {"size": (1920, 1080), "position": (1920, 0)})], m)
        )
        with self.assertRaises(ValueError):
            map_monitor([(9, {"size": (1920, 1080)})], m)
        with self.assertRaises(ValueError):
            map_monitor([(9, {"source_type": 2})], m)

    def test_clamp_area(self):
        self.assertEqual((0, 35, 800, 565), bounds((843, 35), (-5, 620), 800, 600))

    def test_css_and_canvas(self):
        Gtk.CssProvider().load_from_data(CSS)
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 400, 480)
        pts = []
        r = Decoder(DEMO_HEADER, pts.append)
        for e in sample_events():
            r.feed(e)
        draw_canvas(
            cairo.Context(surface), 400, 480, [(a, b) for a, b in zip(pts, pts[1:]) if a and b], 0
        )
        self.assertGreater(len(set(bytes(surface.get_data()))), 5)

    def test_pause_releases_portal(self):
        app = object.__new__(PointerWindow)
        app.revision = 1
        app.session = s = Mock()
        app.node = 75
        app.finished = False
        app.selector = None
        app.start_button = Mock()
        app.settings = Mock()
        app.mouse = Pointer((20, 40, 300, 120), app.move, app.button)
        app.mouse(Point(0, 1, 0.5))
        app.pause("pausa", False)
        s.pointer_position.assert_called_once_with(75, 20, 159)
        self.assertEqual([x.args[1] for x in s.pointer_button.call_args_list], [1, 0])
        s.close.assert_called_once()

    def test_preview_never_injects_input(self):
        app = object.__new__(PointerWindow)
        app.points = 0
        app.prev = None
        app.lines = []
        app.area = Mock()
        app.mouse = None
        app.stroke(Point(0.1, 0.2, 0.3))
        app.stroke(None)
        self.assertEqual(app.points, 1)
        self.assertEqual(len(app.lines), 1)


class InstallTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        base = Path(t.name)
        self.root = base / "KOBOeReader"
        (self.root / ".kobo").mkdir(parents=True)
        self.version = self.root / ".kobo/version"
        self.version.write_text("Sample,0,4.38.23852,0,0," + inst.MODEL)
        self.original = self.root / "Dummy notes.pdf"
        self.original.write_bytes(b"sample")
        self.patcher = patch.object(usb, "KEY_FILE", base / "pc" / "clave")
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.d, self.m, self.u = inst.paths(self.root)

    def test_install_update_and_remove(self):
        inst.copy_files(self.root)
        self.assertEqual(self.m.read_bytes(), (inst.KOBO / "menu").read_bytes())
        self.assertEqual(usb.read_key(), (self.d / "clave").read_bytes())
        self.assertEqual(len(usb.read_key()), 32)
        (self.d / "otro").write_text("ejemplo")
        inst.copy_files(self.root)
        inst.remove(self.root)
        self.assertTrue((self.d / "otro").exists())
        self.assertFalse((self.d / "clave").exists())
        self.assertFalse(self.m.exists())
        self.assertEqual(self.original.read_bytes(), b"sample")

    def test_pending_update(self):
        self.u.write_bytes(b"otro")
        with self.assertRaises(RuntimeError):
            inst.copy_files(self.root)
        self.assertEqual(self.u.read_bytes(), b"otro")
        self.assertFalse(self.d.exists())

    def test_wrong_model(self):
        self.version.write_text("ABC,d,4.38.23852,e,f,Wrong_model")
        with self.assertRaises(RuntimeError):
            inst.copy_files(self.root)
        self.assertFalse(self.d.exists())

    def test_rollback_after_copy_error(self):
        write_file = inst.write_file

        def interrupt(path, data):
            if path == self.m:
                raise IOError("Out of space")
            write_file(path, data)

        with patch.object(inst, "write_file", interrupt):
            with self.assertRaises(IOError):
                inst.copy_files(self.root, b"ejemplo")
        self.assertFalse(self.u.exists())
        self.assertFalse(self.d.exists())
        self.assertEqual(self.original.read_bytes(), b"sample")

    def test_repair_empty_menu(self):
        self.m.parent.mkdir(parents=True)
        self.m.touch()
        (self.m.parent / "doc").write_text("NickelMenu")
        inst.copy_files(self.root)
        self.assertEqual(self.m.read_bytes(), (inst.KOBO / "menu").read_bytes())
        for n in ("inicio.sh", "tinta-arm"):
            self.assertEqual((self.d / n).read_bytes(), (inst.KOBO / n).read_bytes())
        self.assertFalse(self.u.exists())

    def test_reject_foreign_menu(self):
        self.m.parent.mkdir(parents=True)
        self.m.write_text("personalizado")
        with self.assertRaises(RuntimeError):
            inst.copy_files(self.root)
        self.assertEqual(self.m.read_text(), "personalizado")

    def test_validate_archive(self):
        tmp = io.BytesIO()
        with tarfile.open(fileobj=tmp, mode="w:gz") as arc:
            info = tarfile.TarInfo("./usr/local/lib/libnm.so")
            info.size = 5
            arc.addfile(info, io.BytesIO(b"XXXXX"))
        b = tmp.getvalue()
        self.assertEqual(inst.verify_nm(b, "sha256:" + hashlib.sha256(b).hexdigest()), b)
        with self.assertRaises(RuntimeError):
            inst.verify_nm(b, "sha256:" + "1" * 64)

    def test_identify_interface(self):
        net = self.root / "net"
        dev = net / "enx123"
        dev.mkdir(parents=True)
        parent = self.root / "gadget"
        (parent / "3:1.0").mkdir(parents=True)
        (dev / "device").symlink_to(parent / "3:1.0")
        for name, contents in [
            ("serial", "TK389USB01"),
            ("product", "TintaKobo USB"),
            ("idVendor", "1d6b"),
            ("idProduct", "0104"),
        ]:
            (parent / name).write_text(contents + "\n")
        self.assertEqual(usb.identify(net), "enx123")
        (parent / "product").write_text("Other device")
        self.assertIsNone(usb.identify(net))

    def test_temporary_network(self):
        with patch.object(usb, "nm") as nm, patch.object(usb, "identify", return_value="usbTinta"):
            with self.assertRaises(ValueError):
                with usb.temporary_network("usbTinta"):
                    raise ValueError("corte")
            self.assertEqual(nm.call_count, 3)
            args = nm.call_args_list[0].args
            self.assertEqual(args[2:4], ("save", "no"))
            self.assertEqual(args[args.index("ipv4.never-default") + 1], "yes")
            self.assertEqual(
                args[args.index("connection.uuid") + 1], nm.call_args_list[-1].args[-1]
            )


@unittest.skipUnless(shutil.which("qemu-arm"), "Running the agent requires qemu-arm")
class ArmTests(unittest.TestCase):
    cmd = ["qemu-arm", str(inst.KOBO / "tinta-arm")]

    def test_arm_to_pointer(self):
        raw = b"".join(sample_events())
        native = evdev(encode_events((KEY, 28, 1), (KEY, 116, 1), (ABS, 64, 1000)) + raw)
        proc = subprocess.run(
            self.cmd + ["--test"], input=native, capture_output=True, timeout=8, check=True
        )
        self.assertEqual(proc.stdout, DEMO_HEADER + raw)
        p = []
        buttons = []
        destination = Pointer((10, 20, 601, 801), lambda x, y: p.append((x, y)), buttons.append)
        decoder = Decoder(proc.stdout[: HEADER.size], destination)
        for i in range(HEADER.size, len(proc.stdout), 13):
            decoder.feed(proc.stdout[i : i + 13])
        self.assertEqual(buttons, [True, False, True, False])
        self.assertEqual(len(p), 222)
        self.assertTrue(all(10 <= x <= 610 and 20 <= y <= 820 for x, y in p))

    def test_local_pairing(self):
        for token, rc in [(b"0" * 32, 0), (b"a" * 32, 6)]:
            with socket_pair() as (a, b):
                os.write(a.fileno(), token)
                p = subprocess.run(
                    self.cmd + ["--test-pair"],
                    input=b"",
                    stdout=b,
                    stderr=subprocess.PIPE,
                    timeout=3,
                )
                self.assertEqual(p.returncode, rc)
                b.close()
                self.assertEqual(os.read(a.fileno(), 28), DEMO_HEADER if rc == 0 else b"")

    def test_reject_input_without_axes(self):
        p = subprocess.run(self.cmd + ["--probe", "/dev/null"], capture_output=True, timeout=4)
        self.assertEqual(p.returncode, 2)


from contextlib import contextmanager


@contextmanager
def socket_pair():
    a, b = socket.socketpair()
    with a, b:
        yield a, b


if __name__ == "__main__":
    unittest.main()
