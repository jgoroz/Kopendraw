"""Run without hardware or persistent user services."""

import base64
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from types import SimpleNamespace
import cairo
from pc import service, office, bridge, output, usb
from pc.strokes import (
    Decoder,
    DEMO_HEADER,
    EV,
    ABS,
    SYN,
    KEY,
    TOOL,
    TRACK,
    SLOT,
    MX,
    MY,
    MP,
    BUTTON2,
)


def sample():
    # The wire format remains compatible with TintaKobo 2.0.
    return {
        "modo": "auto",
        "horizontal": False,
        "trazos": [[500, 500, 7000, 8000], [300, 2500, 9500, 2500], [3000, 3500, 3500, 3000]],
        "estilos": [
            {"rgb": [16, 68, 122], "ancho": 21600},
            {"marca": True, "rgb": [255, 201, 14], "ancho": 145000},
            {
                "rgb": [195, 45, 43],
                "ancho": 36000,
                "contorno": [3000, 3500, 3150, 3500, 3500, 3000],
            },
        ],
    }


class ServiceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "Directory with spaces"
        self.base = self.root / "onlyoffice"
        api = self.base / "data/sdkjs-plugins/v1/plugins.js"
        api.parent.mkdir(parents=True)
        api.touch()
        keys = self.root / "clave"
        keys.write_bytes(b"1" * 32)
        self.commands = []
        for m in (
            patch.dict(
                os.environ,
                {
                    "XDG_CONFIG_HOME": str(self.root / "usuario"),
                    "XDG_DATA_HOME": str(self.root / "datos"),
                },
            ),
            patch.object(office, "BASE", self.base),
            patch.object(usb, "KEY_FILE", keys),
            patch.object(
                service, "ctl", side_effect=lambda *a, **kw: self.commands.append(a) or True
            ),
            patch.object(service.time, "sleep"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            m.__enter__()
            self.addCleanup(m.__exit__, None, None, None)

    def test_install_update_uninstall(self):
        unit, app = service.locations()
        service.install()
        self.assertIn(("enable", "--now", service.UNIT_NAME), self.commands)
        self.assertTrue(unit.read_bytes().startswith(service.MARKER))
        self.assertIn("KillSignal=SIGINT", unit.read_text())
        self.assertNotIn(str(service.ROOT), unit.read_text())
        self.assertNotIn(office.credential(), unit.read_text())
        subprocess.run(
            [sys.executable, "-sBu", str(app / "tinta.py"), "prueba"],
            capture_output=True,
            check=True,
        )
        subprocess.run(
            [sys.executable, "-sBu", "-c", "from pc import bridge, output"],
            cwd=app,
            capture_output=True,
            check=True,
        )
        service.install()
        self.assertIn(("stop", service.UNIT_NAME), self.commands)
        self.assertEqual(service.status(), "active")
        service.remove()
        self.assertFalse(unit.exists())
        self.assertFalse(app.exists())
        self.assertTrue((office.path() / "panel.js").exists())

    def test_preserve_other_units(self):
        unit, _ = service.locations()
        unit.parent.mkdir(parents=True)
        unit.write_text("[Service]")
        with self.assertRaises(RuntimeError):
            service.install()
        self.assertEqual(unit.read_text(), "[Service]")

    def test_rate_limit_expires(self):
        channel = bridge.Channel()
        with patch.object(bridge.time, "monotonic", return_value=100):
            for _ in range(20):
                self.assertEqual(channel.join_panel("x")[0], 403)
            self.assertEqual(channel.join_panel(channel.pin)[0], 429)
        with patch.object(bridge.time, "monotonic", return_value=161):
            self.assertEqual(channel.join_panel(channel.pin)[0], 200)

    def test_protect_directory(self):
        _, app = service.locations()
        app.mkdir(parents=True)
        with self.assertRaises(RuntimeError):
            service.install()
        self.assertFalse(self.commands)


class OutputTests(unittest.TestCase):
    def test_svg(self):
        svg = ET.fromstring(output.svg(*output.prepare(sample())))
        self.assertEqual(len(svg), 3)
        self.assertEqual(svg[0].get("stroke"), "#10447a")
        self.assertEqual(svg[1].get("opacity"), "0.45")
        self.assertEqual(svg[2].get("fill"), "#c32d2b")
        self.assertTrue(svg[2].get("d").endswith(" Z"))

    def test_transparent_png(self):
        data = sample()
        data.update({"modo": "pagina", "horizontal": True})
        png = output.png(*output.prepare(data))
        bitmap = cairo.ImageSurface.create_from_png(io.BytesIO(png))
        self.assertEqual((bitmap.get_width(), bitmap.get_height()), (2400, 1800))
        self.assertEqual(bytes(bitmap.get_data()[:4]), bytes(4))
        self.assertGreater(sum(bitmap.get_data().cast("B")[3::4]), 0)

    def test_distinct_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = (Path(output.export_file("svg", sample(), Path(tmp))) for _ in range(2))
            self.assertNotEqual(a, b)
            self.assertEqual(a.read_bytes(), b.read_bytes())
            self.assertEqual(os.stat(a).st_mode & 0o077, 0)

    def test_invalid_input(self):
        for value in ("</svg>", "file:x", 5000000, float("nan"), True):
            obj = sample()
            obj["trazos"][0][0] = value
            with self.assertRaises(ValueError):
                output.prepare(obj)
        with self.assertRaises(ValueError):
            output.export_file("../outside", sample())

    def test_missing_model_prevents_image_transfer(self):
        with patch.object(output, "ollama", return_value={"models": []}) as m:
            with self.assertRaises(RuntimeError):
                output.recognize("texto", sample())
            m.assert_called_once_with("/api/tags")

    def test_mock_ollama(self):
        for kind, result in [("texto", "Subnets and addresses"), ("formula", "x^2 + 1")]:
            with patch.object(
                output,
                "ollama",
                side_effect=[
                    {"models": [{"name": output.MODEL}]},
                    {"message": {"content": result}},
                ],
            ) as m:
                self.assertEqual(output.recognize(kind, sample()), result)
                path, data = m.call_args.args
                self.assertEqual(path, "/api/chat")
                self.assertEqual(data["model"], output.MODEL)
                self.assertTrue(
                    base64.b64decode(data["messages"][0]["images"][0]).startswith(b"\x89PNG")
                )

    def request_test(self, key, host="127.0.0.1:38471", path="/svg"):
        body = json.dumps(sample()).encode()
        header = (
            "POST "
            + path
            + " HTTP/1.1\r\nHost: "
            + host
            + "\r\nOrigin: null\r\nX-TintaKobo: "
            + key
            + "\r\nContent-Type: application/json\r\nContent-Length: "
            + str(len(body))
            + "\r\n\r\n"
        )
        output = io.BytesIO()

        class Local(bridge.EventHandler):
            def setup(ev):
                ev.connection = SimpleNamespace()
                ev.rfile = io.BytesIO(header.encode() + body)
                ev.wfile = output

            def finish(ev):
                pass

        Local(None, ("127.0.0.1", 50902), SimpleNamespace(channel=bridge.Channel("a" * 64)))
        return output.getvalue()

    def test_restricted_post(self):
        with patch.object(output, "export_file", return_value="/tmp/demo.svg") as m:
            self.assertIn(b"403", self.request_test("a" * 63))
            self.assertIn(b"403", self.request_test("a" * 64, "example.com"))
            self.assertIn(b"403", self.request_test("a" * 64, path="/fichero"))
            m.assert_not_called()
            self.assertIn(b"/tmp/demo.svg", self.request_test("a" * 64))
            m.assert_called_once_with("svg", sample())

    def test_highlighter_and_pressure(self):
        for tool, key_press in [(3, None), (1, BUTTON2), (1, None)]:
            channel = bridge.Channel()
            _, pending = channel.join_panel(channel.pin)
            pending.get_nowait()
            decoder = Decoder(DEMO_HEADER, channel.point)
            events = [
                (ABS, SLOT, 0),
                (ABS, TRACK, 1),
                (ABS, TOOL, tool),
                (ABS, MX, 936),
                (ABS, MY, 702),
                (ABS, MP, 1024),
            ]
            if key_press:
                events.append((KEY, key_press, 1))
            events.extend(
                [(SYN, 0, 0), (ABS, MP, 3072), (SYN, 0, 0), (ABS, TRACK, -1), (SYN, 0, 0)]
            )
            decoder.feed(b"".join(EV.pack(*ev) for ev in events))
            first, second = pending.get_nowait(), pending.get_nowait()
            self.assertEqual(first["marcar"], tool == 3 or key_press == BUTTON2)
            self.assertAlmostEqual(first["presion"], 0.25, places=3)
            self.assertAlmostEqual(second["presion"], 0.75, places=3)
            self.assertEqual(pending.get_nowait(), {"up": 1})
