#!/bin/sh
# Build the add-on packages into dist/:
#   omni-overlay.ankiaddon   double-click / Tools → Add-ons → Install from File…
#   omni-overlay-ankiweb.zip upload to https://ankiweb.net/shared/addons/ (no manifest.json)
set -e
cd "$(dirname "$0")"
mkdir -p dist
rm -f dist/omni-overlay.ankiaddon dist/omni-overlay-ankiweb.zip
files="__init__.py config.py controller.py hotkeys.py render.py settings_dialog.py window.py
       config.json config.md vendor"
(cd omni_overlay && zip -q -r ../dist/omni-overlay.ankiaddon $files manifest.json \
    -x '*/__pycache__/*' '*.pyc' '*.DS_Store')
(cd omni_overlay && zip -q -r ../dist/omni-overlay-ankiweb.zip $files \
    -x '*/__pycache__/*' '*.pyc' '*.DS_Store')
ls -l dist
