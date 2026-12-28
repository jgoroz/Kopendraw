# Kopendraw

**Write on a Kobo Elipsa 2E and watch the ink appear in an ONLYOFFICE document.** A USB cable connects your pen to a DOCX on Linux. Kopendraw adds vector shapes as you write, so you can move and resize the finished drawing.

> **Vibe-coded with ChatGPT and OpenAI Codex.** [@jgoroz](https://github.com/jgoroz) designed the workflow and tested prototypes on a real Kobo. The AI assistants wrote and revised much of the code based on that feedback. [Who did what](NOTICE.md#contributors)

[Project page](https://jgoroz.github.io/Kopendraw/) · [Download](https://github.com/jgoroz/Kopendraw/releases/latest) · [User guide](docs/guide.md) · [Build from source](docs/development.md) · [What's new](CHANGELOG.md)

## Try it without a reader

1. Download **Kopendraw-2.1.0.zip** from [Releases](https://github.com/jgoroz/Kopendraw/releases). The source archives GitHub generates require a [build](docs/development.md).
2. Open the native Linux version of ONLYOFFICE Desktop Editors once, then close every window. Unzip the release and open a terminal in the folder containing `tinta.py`.
3. Run `python3 tinta.py check`, then `python3 tinta.py plugin` as your regular user.
4. Open an empty DOCX. Place the cursor in a blank paragraph and select **Plugins → Kopendraw → Test wave and line**. You should see two separate strokes. You can also draw in the panel with a mouse.

Open the sample documents to inspect a [wave and line](examples/wave.docx) or [a group with several pen styles](examples/styles.docx). Both contain synthetic strokes.

## Connect a pen

> [!WARNING]
> This independent project uses NickelMenu, an unofficial extension with system privileges on the reader. Back up your notebooks first. The pen link uses an unencrypted USB network. Use a trusted computer and a direct cable. Read the [installation and removal guide](docs/guide.md) before changing your reader.

The reference setup is a **Kobo Elipsa 2E** (N605, device 389, firmware 4.38.23852), Fedora Workstation with NetworkManager, Python 3.10+ and native ONLYOFFICE Desktop Editors 10. Other models, firmware versions and sandboxed editor builds have not been validated. Windows, macOS and the web editor are outside the current scope.

1. Connect the reader and tap **Connect** for initial file transfer. Run `python3 tinta.py install`. If NickelMenu is already installed, use `python3 tinta.py install --skip-nickelmenu`. Verify the prompt, follow the instructions and eject safely.
2. With the editor closed, run `python3 tinta.py update` once. This installs the panel and enables a receiver in your user session.
3. For drawing, reconnect and tap **Cancel**. Choose **NickelMenu → Kopendraw · Start USB** and open a basic notebook.
4. In a blank paragraph, choose **Plugins → Kopendraw → Connect**. Write on the reader. Select **Finish and continue** for the next drawing. Save the document as usual.

Already using TintaKobo? Follow the [upgrade instructions](docs/guide.md#upgrade-from-tintakobo). You can keep your pairing and use the existing reader installation.

## What you can do

| Task | Panel control |
| --- | --- |
| Insert a small sketch without empty borders | **Auto crop** keeps a tight frame as you write, erase and undo. |
| Map the whole 1404 × 1872 surface to a page | **Full page** fits the page without stretching the ink. |
| Annotate a diagram | Mix colors and widths, highlight, erase with the back of the pen or straighten a shape by holding the tip still. |
| Resume after a crash | **Recover a copy** inserts a saved draft in a new paragraph. |
| Use the drawing elsewhere | Export SVG or transparent PNG before finishing. |

Pressure is experimental. Optional handwriting and equation recognition requires a separate local model and human review. The DOCX stays on the computer. The Kobo shows its own notebook.

## Project

Read [Security and privacy](SECURITY.md) before reporting a problem. [Contributions](CONTRIBUTING.md) and sanitized device reports are welcome. See the [code of conduct](CODE_OF_CONDUCT.md).

[MIT license](LICENSE) · [Credits and third-party software](NOTICE.md). Independent software, unaffiliated with Kobo and ONLYOFFICE.
