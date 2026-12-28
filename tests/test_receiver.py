"""Check installer, receiver and panel behavior in a temporary profile."""

import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import tinta
from pc import office, bridge
from pc.strokes import Decoder, sample_events, DEMO_HEADER


class PluginTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        p = self.base / "data/sdkjs-plugins/v1"
        p.mkdir(parents=True)
        (p / "plugins.js").touch()
        self.dest = office.path(self.base)

    def test_installed_files_match_sources(self):
        with contextlib.redirect_stdout(io.StringIO()):
            office.install(base=self.base)
            office.install(base=self.base)
            self.assertEqual({p.name for p in self.dest.iterdir()}, office.FILES)
            for name in office.FILES:
                data = (self.dest / name).read_bytes()
                if name == "panel.js":
                    key = office.credential(self.base)
                    self.assertEqual(len(key), 64)
                    data = data.replace(key.encode(), b"")
                self.assertEqual(data, (office.ROOT / "plugin" / name).read_bytes())
            office.install(True, self.base)
        self.assertFalse(self.dest.exists())

    def test_rotates_panel_credential(self):
        with contextlib.redirect_stdout(io.StringIO()):
            office.install(base=self.base)
            previous = office.credential(self.base)
            office.install(base=self.base)
            current = office.credential(self.base)
        self.assertNotEqual(previous, current)
        c = bridge.Channel(current)
        self.assertEqual(c.join_panel(previous)[0], 403)
        self.assertEqual(c.join_panel("12345678")[0], 403)
        self.assertEqual(c.join_panel(current)[0], 200)

    def test_retries_usb_without_closing_panel(self):
        with (
            patch.object(bridge.usb, "read_key"),
            patch.object(bridge, "serve") as pub,
            patch.object(
                bridge, "usb_session", side_effect=[ConnectionError("cable"), KeyboardInterrupt]
            ) as ses,
            patch.object(bridge.time, "sleep"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            with self.assertRaises(KeyboardInterrupt):
                bridge.run_receiver()
            self.assertEqual(ses.call_count, 2)
            pub.assert_called_once()
            self.assertIs(pub.call_args.args[0], ses.call_args.args[0])

    def test_preserves_unrelated_plugin(self):
        self.dest.mkdir()
        (self.dest / "config.json").write_text("{}")
        for erase in [False, True]:
            with self.assertRaises(RuntimeError):
                office.install(erase, self.base)
        self.assertEqual((self.dest / "config.json").read_text(), "{}")

    def test_standard_commands_avoid_portal(self):
        for cmd in ["iniciar", "onlyoffice", "demo", "ensayo"]:
            with (
                patch.object(sys, "argv", ["tinta.py", cmd]),
                patch("os.geteuid", return_value=1000),
                patch.object(bridge, "demo") as demo,
                patch.object(bridge, "run_receiver") as real,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                tinta.main()
                self.assertEqual(demo.call_count, int(cmd in ["demo", "ensayo"]))
                self.assertEqual(real.call_count, int(cmd in ["iniciar", "onlyoffice"]))


class ReceiverTests(unittest.TestCase):
    def test_eraser_requires_contact_and_pressure(self):
        from pc.strokes import EV, ABS, SYN, KEY, TOOL, TRACK, SLOT, MX, MY, MP, BUTTON1, RUBBER

        for tool, key_press in [(2, None), (1, BUTTON1), (1, RUBBER)]:
            channel = bridge.Channel()
            _, pending = channel.join_panel(channel.pin)
            pending.get_nowait()
            decoder = Decoder(DEMO_HEADER, channel.point)
            data = [
                (ABS, SLOT, 0),
                (ABS, TRACK, 1),
                (ABS, TOOL, tool),
                (ABS, MX, 936),
                (ABS, MY, 702),
                (ABS, MP, 0),
            ]
            if key_press:
                data.append((KEY, key_press, 1))
            data.extend([(SYN, 0, 0), (ABS, MP, 500), (SYN, 0, 0), (ABS, TRACK, -1), (SYN, 0, 0)])
            decoder.feed(b"".join(EV.pack(*ev) for ev in data))
            self.assertEqual(pending.get_nowait(), {"goma": [0.5, 0.5]})
            self.assertEqual(pending.get_nowait(), {"up": 1})
            self.assertTrue(pending.empty())

    def setUp(self):
        self.c = bridge.Channel()

    def test_authenticates_one_panel(self):
        self.assertEqual(self.c.join_panel("abc")[0], 403)
        self.assertEqual(self.c.join_panel("ü" * 8)[0], 403)
        code, pending = self.c.join_panel(self.c.pin)
        self.assertEqual(code, 200)
        self.assertEqual(self.c.join_panel(self.c.pin)[0], 409)
        self.c.leave_panel(pending)
        self.assertFalse(self.c.connected.is_set())
        self.assertEqual(self.c.join_panel(self.c.pin)[0], 200)

    def test_limits_failed_attempts(self):
        for _ in range(20):
            self.assertEqual(self.c.join_panel("x")[0], 403)
        self.assertEqual(self.c.join_panel(self.c.pin)[0], 429)

    def test_join_during_stroke(self):
        self.c.send({"p": [0, 0]})
        _, pending = self.c.join_panel(self.c.pin)
        pending.get_nowait()
        self.c.send({"p": [0.2, 0.9]})
        self.assertTrue(pending.empty())
        self.c.send({"up": 1})
        self.c.send({"p": [0.1, 0.2]})
        self.assertEqual(pending.get_nowait(), {"up": 1})
        self.assertEqual(pending.get_nowait(), {"p": [0.1, 0.2]})

    def test_queue_overflow(self):
        _, pending = self.c.join_panel(self.c.pin)
        for _ in range(1300):
            self.c.send({"p": [0, 0]})
        self.assertIn("fin", pending.get_nowait())
        self.assertTrue(pending.empty())
        self.assertFalse(self.c.connected.is_set())

    def test_rejects_web_origins_and_unknown_hosts(self):
        req = object.__new__(bridge.EventHandler)
        req.headers = {"Host": "127.0.0.1:38471", "Origin": "https://example.com"}
        self.assertFalse(req.allowed())
        req.headers["Origin"] = "null"
        self.assertTrue(req.allowed())
        req.headers["Host"] = "example.com:38471"
        self.assertFalse(req.allowed())

    def test_two_strokes_over_http(self):
        # Exercise the complete HTTP exchange in memory without a network interface.
        request_bytes = (
            "GET /lapiz/"
            + self.c.pin
            + " HTTP/1.1\r\nHost: 127.0.0.1:38471\r\nOrigin: null\r\n\r\n"
        ).encode()
        output = io.BytesIO()

        class LocalHandler(bridge.EventHandler):
            def setup(ev):
                ev.connection = SimpleNamespace(settimeout=lambda n: None)
                ev.rfile = io.BytesIO(request_bytes)
                ev.wfile = output

            def finish(ev):
                pass

        with contextlib.redirect_stdout(io.StringIO()):
            t = threading.Thread(
                target=LocalHandler,
                args=(None, ("127.0.0.1", 50902), SimpleNamespace(channel=self.c)),
                daemon=True,
            )
            t.start()
            self.assertTrue(self.c.connected.wait(2))
            decoder = Decoder(DEMO_HEADER, self.c.point)
            for e in sample_events():
                decoder.feed(e)
            decoder.release()
            self.c.send({"fin": "ok"})
            t.join(1)
            data = output.getvalue()
        self.assertFalse(t.is_alive())
        header, data = data.split(b"\r\n\r\n")
        self.assertIn(b"HTTP/1.1 200 OK", header)
        self.assertIn(b"Access-Control-Allow-Origin: null", header)
        self.assertNotIn(self.c.pin.encode(), header)
        events = [json.loads(line[6:]) for line in data.splitlines() if line.startswith(b"data: ")]
        self.assertEqual(sum("p" in x for x in events), 222)
        self.assertEqual(sum("up" in x for x in events), 2)
        self.assertEqual(events[-1], {"fin": "ok"})
        self.assertFalse(self.c.connected.is_set())
