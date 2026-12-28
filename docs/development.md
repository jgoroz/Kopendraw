# Building Kopendraw

## Build the reader agent and editor plugin

Use a Linux checkout and a recent Clang with ARM support, LLD and Python 3.10+. For the test suite use Node.js 18+, qemu-arm, Python Cairo, PyGObject, GTK 3, libportal, GStreamer with the base and good plugins, and their introspection bindings. The optional desktop selector uses PipeWire. The [CI definition](https://github.com/jgoroz/Kopendraw/blob/main/.github/workflows/checks.yml) lists Ubuntu packages.

```sh
sh tools/build.sh
python3 tools/package.py --plugin
python3 tinta.py check
```

This creates `kobo/tinta-arm` and an unpersonalized `Kopendraw.plugin`. The ARM agent uses Linux system calls and needs no cross sysroot. The build script has a fallback for Fedora systems with a ROCm frontend and a suitable LLVM library.

## Test and package

```sh
sh tools/check.sh
```

Set `NODE` or `PYTHON` to select executables. The script builds the agent, runs Python and Node tests, checks the decoder, packages the distribution and verifies the archive checksum. It needs no mounted reader, running editor, model download or root privileges. Install `qemu-arm` for the emulated reader tests and review any skips. To run individual suites after building:

```sh
python3 -m unittest discover -s tests -v
node tests/test_panel.js
node tests/test_motor.js
```

`python3 tools/package.py` builds `dist/Kopendraw-<version>.zip` with a separate SHA-256 file. Only reviewed paths are packaged. The archive uses sorted entries and fixed timestamps. Toolchain changes can affect binary output. Never package files from an installed profile.

## Data flow

1. `kobo/inicio.sh` checks the device and USB state, prepares a temporary configfs RNDIS gadget and runs the ARM agent from temporary storage. `kobo/tinta.c` reads evdev without an exclusive grab.
2. `pc/usb.py` identifies the gadget and requests a temporary NetworkManager profile without a default route or DNS. The PC uses `192.168.241.1/30` and the reader uses `192.168.241.2:38470`. `pc/strokes.py` decodes contacts and tools.
3. `pc/bridge.py` serves the local panel with server-sent events on `127.0.0.1:38471`. `pc/service.py` manages a user unit and `pc/office.py` installs a separate local panel credential.
4. `plugin/panel.js` batches changes while writing, typically scheduling an update after 115 ms and flushing at pen-up. This interval is not a measured latency. `plugin/motor.js` handles geometry and recovery. `plugin/dibujo.js` calls the editor's shape API.
5. `pc/output.py` handles exports and optional local recognition. The experimental GNOME path uses `pc/pointer_ui.py` and `pc/capture.py` independently.

The TintaKobo plugin ID, device identifiers, legacy command aliases, internal event fields, profile locations and draft keys are compatibility interfaces. Test upgrades before changing them.

## Release checklist

- Keep the version in the plugin, panel, CLI, documentation, website and release notes consistent. Check third-party notices when dependencies change.
- Run the full suite in a clean checkout. Inspect staged changes, generated archives, example XML and commit author metadata for private material.
- Test the wave and line in a disposable DOCX, save, reopen and inspect both strokes. Check crop, full page, undo, recovery, export and a second drawing.
- For hardware changes test pairing, disconnection, stopping and return to normal file transfer on a backed-up reference device. Record the firmware and distinguish physical results from simulation.
- Publish the reviewed commit, release ZIP and checksum. GitHub Pages serves `/docs` on `main`. Keep the site independent from the local receiver.
