#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p release build
stage=$(mktemp -d "$PWD/build/folio.XXXXXX")
export FOLIO_DIST="$stage/dist"
zip -q -r "$stage/PDFolio-source.zip" app.py build.py ruff.toml CLAUDE.md android package-mac.sh requirements.txt README.md docs VERSION .github LICENSE licenses assets pdfolio tests -x '*/__pycache__/*' '*.pyc' 'android/.gradle/*' 'android/*/build/*' 'android/local.properties'
export PYINSTALLER_CONFIG_DIR="$PWD/build/local"
.venv/bin/python -m unittest
.venv/bin/python build.py
mkdir "$stage/install"
ditto "$FOLIO_DIST/PDFolio.app" "$stage/install/PDFolio.app"
ln -s /Applications "$stage/install/Applications"
cp "$stage/PDFolio-source.zip" "$stage/install/"
codesign --verify --deep --strict "$stage/install/PDFolio.app"
QT_QPA_PLATFORM=offscreen "$stage/install/PDFolio.app/Contents/MacOS/PDFolio" --self-test
hdiutil makehybrid -hfs -hfs-volume-name PDFolio -o "$stage/volume.dmg" "$stage/install"
hdiutil convert "$stage/volume.dmg" -format UDZO -o "$stage/PDFolio.dmg"
hdiutil verify "$stage/PDFolio.dmg"
mv "$stage/PDFolio.dmg" release/PDFolio-macOS-arm64.dmg
cp "$stage/PDFolio-source.zip" release/PDFolio-source.zip
