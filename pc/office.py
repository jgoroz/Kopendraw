"""Install the plugin in the current user profile."""

from pathlib import Path
import json, secrets, re
import zipfile
from .install import ROOT, write_file

BASE = Path.home() / ".local/share/onlyoffice/desktopeditors"
PLUGIN = ROOT / "Kopendraw.plugin"
GUID = "{392FC78E-DAA9-45AB-B93D-94506F8B1CA3}"
FILES = {"config.json", "index.html", "icon.png", "icon2.png", "panel.js", "dibujo.js", "motor.js"}


def path(base=None):
    base = BASE if base is None else base
    for p in (base / "data/sdkjs-plugins", base / "sdkjs-plugins"):
        if (p / "v1/plugins.js").is_file():
            return p / GUID
    raise RuntimeError("Open ONLYOFFICE once or use Plugins → Install manually → Kopendraw.plugin.")


PLACEHOLDER = b'const claveLocal="";'


def credential(base=None):
    try:
        file_path = path(base) / "panel.js"
        if file_path.is_symlink() or file_path.stat().st_mode & 0o077:
            return None
        m = re.search(rb'const claveLocal="([0-9a-f]{64})";', file_path.read_bytes())
        return m[1].decode() if m else None
    except (OSError, RuntimeError):
        return None


def install(remove_existing=False, base=None, as_service=False):
    d = path(base)
    if d.is_symlink():
        raise RuntimeError("Unexpected plugin path.")
    if d.exists():
        if not (d / "config.json").is_file():
            raise RuntimeError("Another installation owns the plugin folder.")
        current = json.loads((d / "config.json").read_text())
        if current.get("guid") != "asc." + GUID or current.get("name") not in (
            "Kopendraw",
            "TintaKobo",
        ):
            raise RuntimeError("A different plugin uses this identifier.")
    if remove_existing:
        for name in FILES:
            (d / name).unlink(missing_ok=True)
        if d.is_dir() and not any(d.iterdir()):
            d.rmdir()
        print("Plugin removed. Restart ONLYOFFICE.")
        return
    if not PLUGIN.exists():
        raise RuntimeError("Build the plugin with python3 tools/package.py --plugin first.")
    with zipfile.ZipFile(PLUGIN) as f:
        if set(f.namelist()) != FILES or f.testzip() is not None:
            raise RuntimeError("Invalid plugin package.")
        contents = {n: f.read(n) for n in FILES}
    if json.loads(contents["config.json"])["guid"] != "asc." + GUID:
        raise RuntimeError("Invalid plugin identifier.")
    if contents["panel.js"].count(PLACEHOLDER) != 1:
        raise RuntimeError("Missing panel credential placeholder.")
    # The panel credential is separate from the Kobo pairing key and lives only in the installed copy.
    contents["panel.js"] = contents["panel.js"].replace(
        PLACEHOLDER, b'const claveLocal="' + secrets.token_hex(32).encode() + b'";'
    )
    for name in sorted(FILES, key=lambda n: n == "config.json"):
        write_file(d / name, contents[name])
    print("Kopendraw installed in your profile. Save your documents and restart ONLYOFFICE.")
    if not as_service:
        print(
            "Run python3 tinta.py onlyoffice and click Connect in Plugins → Kopendraw. No code required."
        )
