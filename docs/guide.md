# Using Kopendraw

[Overview](../README.md) · [Setup](#first-installation) · [Upgrade](#upgrade-from-tintakobo) · [Drawing](#draw-in-a-docx) · [Troubleshooting](#troubleshooting) · [Removal](#remove-kopendraw)

## Before you start

Use a Kobo Elipsa 2E (N605, code 389), its pen and a USB data cable. The reference setup uses firmware 4.38.23852, Fedora Workstation 45 with GNOME, Python 3.10 or later, NetworkManager (`nmcli`), a systemd user session and native ONLYOFFICE Desktop Editors 10. The plugin targets the 9.3+ API. Other editor builds and firmware have limited or no testing. The reader needs USB RNDIS support.

Back up important notes and documents, charge the reader and finish any pending update. [NickelMenu](https://pgaskin.net/NickelMenu/) is an unofficial extension which runs with system privileges on the reader. A failed modification could require recovery. Read [Security and privacy](../SECURITY.md) before installing. Use your regular desktop account without `sudo`.

Download **Kopendraw-2.1.0.zip** and its `.sha256` file from the [release](https://github.com/jgoroz/Kopendraw/releases/tag/v2.1.0). Run the following in the download folder. A checksum mismatch means you should stop and check the download. A checksum from the same source can detect corruption but does not authenticate the publisher.

```sh
sha256sum --check Kopendraw-2.1.0.zip.sha256
unzip Kopendraw-2.1.0.zip
cd Kopendraw
sha256sum --check SHA256SUMS
python3 tinta.py check
```

If you downloaded source code, [build the two components](development.md) first. Run the remaining commands from the directory containing `tinta.py`. Open the editor once to create a profile, then close it completely.

## First installation

1. **Pair in file transfer mode.** Plug in the cable, tap **Connect** and wait for **KOBOeReader** to appear in Files. Run `python3 tinta.py install`. If you already have NickelMenu, use `python3 tinta.py install --skip-nickelmenu` instead.
2. **Read the prompt.** The installer checks the model, mount and pending updates. If needed, it will download NickelMenu v0.6.0 from GitHub after confirmation, compare the pinned SHA-256 digest and inspect the archive. Keep the cable connected until the files have been verified.
3. **Eject safely.** Eject KOBOeReader in Files, disconnect and allow the reader to restart. If NickelMenu was already present and the new entries are missing, restart the reader. Check the home screen menu.
4. **Install the desktop integration.** With ONLYOFFICE closed, run `python3 tinta.py update`. It installs the panel in your profile, starts the receiver and enables it at login. You can close the terminal. Only one receiver should run.

If the download fails, follow the [upstream NickelMenu instructions](https://github.com/pgaskin/NickelMenu/releases/tag/v0.6.0). Verify its menu after the restart, return to file transfer mode and use `install --skip-nickelmenu`. Never replace a pending `KoboRoot.tgz`.

### Upgrade from TintaKobo

For a previously paired reader, save your work and close all editor windows. Stop any foreground receiver with Ctrl+C. Run `python3 tinta.py update` from the new release. The service and pairing paths still use the name `tintakobo`. The plugin keeps the previous identifier, settings and draft format.

You can continue to use the original reader menu. To switch its labels to English as well, use file transfer mode and run `python3 tinta.py install --skip-nickelmenu`. Eject safely. The installer will leave a customized menu alone and report a conflict. Save any customizations before resolving it.

### Manual startup

If you prefer manual startup, use `python3 tinta.py disable-autostart` to remove the user service, then `python3 tinta.py plugin` with ONLYOFFICE closed. Run `python3 tinta.py onlyoffice` once per session and stop with Ctrl+C. The profile installer supplies the credential. Loading the generic `Kopendraw.plugin` through the plugin manager instead requires a temporary eight-digit code from the manual receiver. Use the profile installer for automatic connection credentials, export and recognition.

## Draw in a DOCX

1. Reconnect the cable. This time tap **Cancel** when the computer is detected so the notebook stays available. Choose **NickelMenu → Kopendraw · Start USB**, then open a **basic notebook**. The reader waits about three minutes for a receiver.
2. In an editable DOCX, put the cursor in an empty paragraph. Open **Plugins → Kopendraw**. Choose a rotation before the first stroke, then click **Connect**. You can open the panel before starting the reader.
3. Write when the panel shows that USB is ready. **Pause** keeps the drawing open. Use **Connect** to resume. Pause before switching documents. The plugin manages the active drawing, so wait until you finish before moving, renaming or deleting it in the editor.
4. **Finish and continue** keeps the connection and moves to the next paragraph. Full page starts a new page. Turn the page separately in the reader notebook if you want a clean surface. **Finish and pause** closes the drawing and stops input to that panel. Save the document with Ctrl+S.
5. To return to file transfer, use **NickelMenu → Kopendraw · Stop** and wait for the connection to close. The agent also exits after about twenty minutes without position events.

The notebook and DOCX have independent histories. The reader displays the notebook, not a live copy of your document. The plugin does not need the editor's Draw tool or screen sharing. For a test with no reader, stay disconnected and use **Test wave and line** or draw with a mouse in the panel. **Compact** hides the preview and **Show canvas** brings it back.

### Layout and ink

- **Auto crop** keeps a fixed scale and follows the outermost ink as you draw, erase or undo. It adds about 1 mm around the thickest stroke. Use a single column without paragraph indents for predictable placement.
- **Full page** centers the 1404 × 1872 surface without stretching it. On portrait A4 the canvas is 210 × 280 mm, leaving 8.5 mm above and below. The drawing floats over text and follows its anchor paragraph. Switch modes while the drawing is active.
- **Next stroke** changes color and width for subsequent strokes. Choose blue, black, red or green at 0.35, 0.6 or 1 mm. **Pen and shapes** offers four smoothing levels.
- **Highlighter** applies yellow at 45% opacity. Hold the side button while drawing if your device reports it, or toggle the panel button. Choose a pen color to leave highlighter mode.
- The **rear eraser** removes whole strokes it touches in the active drawing. **Undo** restores a pass of the eraser.
- With **Shapes** enabled, draw a line, arrow, rectangle, circle or oval in a single stroke. Hold the tip still for about 0.55 seconds before lifting. For an arrow, draw its shaft, one wing, return to the tip, then draw the other wing. If you move again before lifting, the freehand path returns.
- **Pressure · beta** varies the width of freehand strokes when the device supplies usable pressure. Highlighter and corrected shapes keep fixed widths. Calibration varies by device.

A drawing can hold up to 250 strokes or 10,000 points. **Finish and continue** starts a fresh drawing before the limit.

### Recovery and export

The panel remembers pen settings, rotation, layout and compact view. It saves strokes in the local editor profile periodically and when you lift the pen. If the editor closes unexpectedly, open the correct document, select an empty paragraph, check the draft timestamp and click **Recover a copy**. This inserts a new drawing and leaves any existing copy in the document. **Discard** deletes the indicated draft. Finishing a drawing clears its draft. Save the DOCX regularly, especially after any storage warning.

Before finishing, choose **Export drawing → Vector SVG** or **Transparent PNG**. Both use the local receiver even if the reader is unplugged. PNG requires Python Cairo. The panel shows the resulting path under the Pictures directory in `Kopendraw`, falling back to `~/Kopendraw`.

### Text and equations

This experimental feature needs a trusted local Ollama server and the `qwen2.5vl:3b` model. The optional command `ollama pull qwen2.5vl:3b` downloads the model from the internet. Kopendraw does not install it. Recognition accuracy has not been validated.

Write one line or expression. Under **Text and equations · local preview**, choose **Read text** or **Read equation**. This sends a cropped black-on-white rendering, excluding highlighter strokes, to `127.0.0.1:11434`. Review spelling, signs, numbers and exponents before choosing **Insert text** or **Insert equation**. You can enter the result manually without a model. Try `x^2+2x+1` without delimiters for an equation. LaTeX support depends on the editor. The original drawing remains.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Missing or outdated panel | Close every editor window, run `python3 tinta.py update` and reopen a DOCX. For the unpaired demo use `plugin`. |
| Panel cannot connect | Run `python3 tinta.py status`. Check for a second receiver or panel. Restart the editor after installing. Leave the firewall enabled. |
| Ink only appears in the preview | Test a normal, empty paragraph in a new editable DOCX. Read the panel message. |
| Reader shows no new menu | Check NickelMenu on the home screen after a full restart. If file transfer was read-only, eject and reconnect. Avoid forcing a writable mount. |
| No USB network | Choose **Kopendraw · Status**. Check for an available RNDIS controller and confirm NetworkManager manages the adapter. Check for routes overlapping `192.168.241.0/30`. Stop if the firmware rejects RNDIS. |
| Pen contacts but no ink | Test without resting your hand. Stop the service with `systemctl --user stop tintakobo`. Try `python3 tinta.py onlyoffice --slot 0` with the observed slot number. Forcing a slot can admit finger input. Try `--ignore-pressure` only if the device reports zero pressure. Stop with Ctrl+C and restart with `systemctl --user start tintakobo`. |
| Cable disconnected | Choose **Stop** and wait. Restart the reader if necessary, then choose **Start USB** again. |
| Screen sharing prompt | Close experimental pointer mode. Use the plugin for DOCX drawing. |

Run `python3 tinta.py diagnose` in file transfer mode for reader checks. For local troubleshooting use `journalctl --user -u tintakobo -n 15`. Keep raw logs and identifiers private.

### Experimental GNOME pointer

`python3 tinta.py pointer-demo` tests pointer input. For `python3 tinta.py pointer`, stop the other receiver first, enable **Draw → Pen** and select a monitor and the page area. This mode asks for remote desktop access each session. The selector uses a temporary local frame. With `--area 8,30,30,55` you supply x, y, width and height in percentages and skip the frame. Keep the target app in front. The first stroke may be missed in this mode.

## Remove Kopendraw

1. Save documents, close the editor and stop any manual receiver. Run `python3 tinta.py uninstall-plugin` to remove the profile installation and user service. If installed through the plugin manager, remove the plugin there. Exported files remain.
2. Stop the USB session. In file transfer mode run `python3 tinta.py uninstall`. It removes the project's reader files while keeping NickelMenu and other extensions. Eject safely.
3. If you separately decide to remove NickelMenu and have no other extensions depending on it, use `python3 tinta.py uninstall-nickelmenu` in file transfer mode. Read its separate confirmation and eject safely.
4. The PC key remains in `$XDG_CONFIG_HOME/tintakobo/clave` or `~/.config/tintakobo/clave`. Remove it only when no remaining installation needs it. Treat drafts, notebooks and exports separately.
