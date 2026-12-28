# Contributing to Kopendraw

Try the [user guide](docs/guide.md) first. Search existing [issues](https://github.com/jgoroz/Kopendraw/issues) and describe the smallest case that reproduces your problem. Include software versions, firmware version, expected behavior and actual behavior. Use a blank DOCX and the wave test where possible.

For a security concern follow [SECURITY.md](SECURITY.md). Public posts and Git history can persist. Use a GitHub no-reply address if you want to keep your email private. Do not include real handwriting, serial numbers, credentials or profile files.

## Pull requests

1. Fork the repository and create a topic branch. Keep each change focused.
2. Review [the architecture and build instructions](docs/development.md). Add a regression test with synthetic data. Update English UI text and documentation when behavior changes.
3. Run `sh tools/check.sh`. Explain any untested paths and distinguish hardware tests from simulation. Never test a reader modification on someone else's device without permission.
4. Review the diff, including metadata. Keep generated binaries and local configuration out of Git. Explain compatibility, privacy and rollback implications.

Contribute only material you can share under the [MIT license](LICENSE). Credit upstream work and include required notices. Follow the [code of conduct](CODE_OF_CONDUCT.md).
