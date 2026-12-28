# Changelog

## 2.1.0

First English release under the Kopendraw name.

- Translated the ONLYOFFICE panel, command line, reader menu, diagnostics, optional GNOME controls, examples and documentation.
- Kept the original plugin ID, pairing files, saved settings, draft format and user service name for upgrades from TintaKobo. Existing command aliases still work.
- Preserved both page layouts, vector ink, per-stroke styles, undo, erasing, shape correction, export and experimental local recognition. The text prompt now asks for the original language of the writing.
- Added a pinned NickelMenu download check and a package builder that rejects a personalized panel. Background startup requires a local credential.
- Added synthetic DOCX samples, an automated build and regression tests for upgrades and release contents.

Validation used simulated pen input, an ARM emulator and the ONLYOFFICE 10 document engine. A previous version was used with a physical Elipsa 2E. Pressure calibration, recognition accuracy and other firmware versions need field testing.

## 2.0.0

The earlier TintaKobo build introduced a login service, continuous drawings, draft recovery, per-stroke controls, shape recognition, export and previews of pressure and local recognition.
