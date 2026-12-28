# Credits and third-party software

## Contributors

Kopendraw was vibe-coded through conversations, working prototypes and feedback from a real reader.

- **[@jgoroz](https://github.com/jgoroz)** created the project, chose the features and tested the writing workflow on a physical Kobo Elipsa 2E with ONLYOFFICE on Fedora.
- **ChatGPT and [OpenAI Codex](https://github.com/codex)** contributed as AI assistants. They generated and revised much of the reader software, Linux receiver and ONLYOFFICE plugin, helped debug the pen input, and wrote tests, documentation and the project website.

The [release notes](CHANGELOG.md) distinguish tests with simulated pen input from hands-on use. The project is independently maintained by @jgoroz.

## Project history

Kopendraw continues the TintaKobo project. The following original notice is retained under the [MIT license](LICENSE).

Copyright (c) 2026 TintaKobo contributors

## Third-party software

The project uses the following software through documented interfaces or separate installations. The MIT license for Kopendraw does not relicense these projects.

- [NickelMenu](https://github.com/pgaskin/NickelMenu) by pgaskin provides the reader menu. The installer can fetch the [v0.6.0 release](https://github.com/pgaskin/NickelMenu/releases/tag/v0.6.0) from upstream after confirmation. The distribution contains no NickelMenu package or Kobo firmware.
- [ONLYOFFICE Desktop Editors](https://github.com/ONLYOFFICE/DesktopEditors) provides the editor and its [plugin API](https://api.onlyoffice.com/docs/plugins/interacting-with-editors/overview/how-to-call-commands/). The plugin loads the editor's own runtime.
- The [KOReader device profiles](https://github.com/koreader/koreader/blob/master/frontend/device/kobo/device.lua) and [input handling](https://github.com/koreader/koreader/blob/master/frontend/device/input.lua) informed the device and orientation work. KOReader is not required.
- [Linux USB gadget documentation](https://docs.kernel.org/usb/gadget_configfs.html), [libportal](https://libportal.org/), GTK, Cairo and GStreamer informed or support the Linux integration.
- [Ollama](https://ollama.com/) and [Qwen2.5-VL](https://ollama.com/library/qwen2.5vl:3b) are optional and installed separately. Review their terms before using them.

Kobo, Elipsa and ONLYOFFICE are names used to identify compatible products. Their owners have not sponsored or endorsed this project.
