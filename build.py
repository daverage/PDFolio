"""Build in a fresh virtual environment. Bundle English data when available."""

import os
import sys

from PyInstaller.__main__ import run

from studio import tessdir

args = ["--windowed", "--onedir", "--name=PDFolio", "--clean"]
args.extend(["--add-data", "assets/pdfolio.png" + os.pathsep + "assets"])
if sys.platform == "darwin":
    args.extend(
        [
            "--icon",
            "assets/pdfolio.icns",
            "--osx-bundle-identifier",
            "com.daverage.pdfolio",
        ]
    )
elif sys.platform == "win32":
    args.extend(["--icon", "assets/pdfolio.ico"])
data = tessdir()
if data and (data / "eng.traineddata").is_file():
    args.extend(["--add-data", str(data / "eng.traineddata") + os.pathsep + "tessdata"])
if os.environ.get("FOLIO_DIST"):
    args.extend(["--distpath", os.environ["FOLIO_DIST"]])
run([*args, "app.py"])
