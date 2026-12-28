"""Public build boundaries and updates from a pre-release profile."""

import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from pc import bridge, install, office, service, usb
from tools import package


class ReleaseTests(unittest.TestCase):
    def test_examples_are_only_local_vector_drawings(self):
        for name in ("wave", "styles"):
            with ZipFile(install.ROOT / "examples" / (name + ".docx")) as archive:
                self.assertEqual(
                    sorted(archive.namelist()),
                    ["[Content_Types].xml", "_rels/.rels", "word/document.xml"],
                )
                self.assertNotIn(b"External", archive.read("_rels/.rels"))
                xml = archive.read("word/document.xml")
                self.assertNotIn(b"<w:instrText", xml)
                self.assertNotIn(b"<w:hyperlink", xml)
                self.assertIn(b"<w:drawing>", xml)

    def test_installed_credentials_cannot_enter_the_build(self):
        read = package.read

        def private_copy(name):
            data = read(name)
            return data.replace(office.PLACEHOLDER, b'const claveLocal="' + b"a" * 64 + b'";')

        with patch.object(package, "read", private_copy):
            with self.assertRaisesRegex(ValueError, "personalized"):
                package.build_plugin()

    def test_background_receiver_never_prints_a_pairing_code(self):
        with (
            patch.dict(bridge.os.environ, {"KOPENDRAW_USER_SERVICE": "1"}),
            patch.object(office, "credential", return_value=None),
            patch.object(bridge, "serve") as serve,
        ):
            with self.assertRaisesRegex(RuntimeError, "credential"):
                bridge.run_receiver()
            serve.assert_not_called()

    def test_plugin_upgrade_and_service_marker(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            root = Path(tmp)
            api = root / "data/sdkjs-plugins/v1/plugins.js"
            api.parent.mkdir(parents=True)
            api.touch()
            folder = office.path(root)
            folder.mkdir()
            (folder / "config.json").write_text(
                json.dumps({"guid": "asc." + office.GUID, "name": "TintaKobo"})
            )
            office.install(base=root)
            self.assertEqual(json.loads((folder / "config.json").read_text())["name"], "Kopendraw")
            self.assertEqual(len(office.credential(root)), 64)
            unit = root / service.UNIT_NAME
            unit.write_bytes(service.UNIT_MARKERS[1] + b"[Unit]\n")
            self.assertTrue(service.owned(unit))

    def test_reader_update_preserves_pairing_and_rejects_an_edited_menu(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            root = Path(tmp) / "KOBOeReader"
            (root / ".kobo").mkdir(parents=True)
            (root / ".kobo/version").write_text("reader,0,4.38.23852,0,0," + install.MODEL)
            folder, menu, _ = install.paths(root)
            folder.mkdir(parents=True)
            menu.parent.mkdir(parents=True)
            (folder / "marca").write_bytes(install.MARKER)
            key = Path(tmp) / "pairing"
            key.write_bytes(b"f" * 32)
            (folder / "clave").write_bytes(key.read_bytes())
            old = b"previous stock menu"
            menu.write_bytes(old)
            with (
                patch.object(install, "LEGACY_MENU", hashlib.sha256(old).hexdigest()),
                patch.object(usb, "KEY_FILE", key),
            ):
                install.copy_files(root)
                self.assertEqual((folder / "clave").read_bytes(), key.read_bytes())
                self.assertEqual(menu.read_bytes(), (install.KOBO / "menu").read_bytes())
                menu.write_bytes(old + b"\ncustom entry")
                with self.assertRaisesRegex(RuntimeError, "different menu"):
                    install.copy_files(root)
                self.assertEqual(menu.read_bytes(), old + b"\ncustom entry")

    def test_refuse_unreviewed_nickelmenu_release(self):
        fake = json.dumps(
            {
                "assets": [
                    {
                        "name": "KoboRoot.tgz",
                        "browser_download_url": install.NM_URL,
                        "digest": "sha256:" + "0" * 64,
                    }
                ]
            }
        ).encode()
        with (
            patch.object(install, "download", return_value=fake) as download,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            with self.assertRaisesRegex(RuntimeError, "checksum"):
                install.get_nickelmenu()
            self.assertEqual(download.call_count, 1)
