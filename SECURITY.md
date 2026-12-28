# Security and privacy

## Report a security concern

Use **Security → Report a vulnerability** on [GitHub](https://github.com/jgoroz/Kopendraw/security) if the option is available. If it is unavailable, open an issue titled **Private contact requested** with no technical or personal details. Wait for a private channel before sharing anything sensitive.

Focus reports on the latest release. Include the version and component, the impact and minimal steps using synthetic data. There is no guaranteed response time. Never post credentials, session URLs, installed plugin folders, real notebooks, crash dumps, serial numbers or unedited logs.

## What the software can access

- **Reader.** NickelMenu runs third-party code with system privileges. The agent reads digitizer events while active. Other touches can be present in that stream. Stop it before using the reader for private tasks. A notebook may still be saved or synchronized by the reader according to its settings.
- **Cable.** A temporary RNDIS network carries a pairing key and input events without encryption. Pairing is not protection against someone who can inspect the link or read the mounted volume. Use a direct trusted connection. Keep the reader and computer under your control.
- **Computer.** The receiver listens on `127.0.0.1:38471`. The installed panel has a separate random credential. A process with access to your account can read private files. Do not forward this port, disable the firewall, share your installed panel or use the receiver on an untrusted machine.
- **Storage.** The key is normally at `~/.config/tintakobo/clave` and on the reader at `.adds/tintakobo/clave`. The editor profile stores preferences and recovery strokes. The document and exports may contain private ink. Treat backups accordingly.
- **Optional processing.** Read text and Read equation send a cropped rendering to the local Ollama endpoint at `127.0.0.1:11434` only on request. Check that you trust this service and its configuration. Pointer mode requests remote desktop access and can capture a local display frame for area selection. The document plugin needs neither permission.
- **Downloads.** The installer may contact GitHub for NickelMenu. Model downloads are separate. Normal drawing requires no cloud account. The application includes no telemetry.

## If a secret is exposed

Stop the receiver and the reader session. Close the editor. Reinstall the desktop plugin with `python3 tinta.py update` to rotate its credential. For an exposed reader key, remove the reader installation using the original trusted computer, retire the old local key after verifying no other pairing depends on it and pair again. See [removal](docs/guide.md#remove-kopendraw). Deleting a public post alone cannot revoke a copied secret.
