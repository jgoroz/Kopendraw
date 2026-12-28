#!/bin/sh
# Run in a local checkout. No reader, privileged mount or running desktop required.
set -eu
cd "$(dirname "$0")/.."
node_bin=${NODE:-node}
python_bin=${PYTHON:-python3}
sh -n kobo/inicio.sh
sh tools/build.sh
"$python_bin" tools/package.py --plugin
"$python_bin" -m unittest discover -s tests -v
"$node_bin" tests/test_panel.js
"$node_bin" tests/test_motor.js
if [ -f docs/index.html ]; then "$node_bin" tests/test_site.js; fi
"$python_bin" tinta.py check
"$python_bin" tools/package.py
(cd dist && sha256sum --check Kopendraw-*.zip.sha256)
