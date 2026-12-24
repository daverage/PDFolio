"""Build in a fresh virtual environment. Bundle English data when available."""

import os
import sys
from pathlib import Path

import docx
from PyInstaller.__main__ import run

from pdfolio.studio import tessdir

args = ["--windowed", "--onedir", "--name=PDFolio", "--clean"]

args.extend(
    [
        "--add-data",
        str(Path(docx.__file__).parent / "templates" / "default.docx")
        + os.pathsep
        + "docx/templates",
    ]
)
args.extend(["--add-data", "VERSION" + os.pathsep + "."])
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
    from pdfolio import __version__

    version = tuple(map(int, __version__.split("."))) + (0,)
    version_file = Path("build/pdfolio-version.txt")
    version_file.parent.mkdir(exist_ok=True)
    version_file.write_text(
        f"""VSVersionInfo(
    ffi=FixedFileInfo(filevers={version},prodvers={version},mask=0x3f,flags=0,OS=0x40004,fileType=1,subtype=0,date=(0,0)),
    kids=[StringFileInfo([StringTable('040904B0',[
        StringStruct('FileDescription','PDFolio'),
        StringStruct('ProductName','PDFolio'),
        StringStruct('ProductVersion','{__version__}'),
        StringStruct('FileVersion','{__version__}')])]),
        VarFileInfo([VarStruct('Translation',[1033,1200])])])""",
        encoding="utf-8",
    )
    args.extend(["--icon", "assets/pdfolio.ico", "--version-file", str(version_file)])
data = tessdir()
if data and (data / "eng.traineddata").is_file():
    args.extend(["--add-data", str(data / "eng.traineddata") + os.pathsep + "tessdata"])
if os.environ.get("FOLIO_DIST"):
    args.extend(["--distpath", os.environ["FOLIO_DIST"]])
run([*args, "app.py"])

# Finder and the desktop title use the same version as the release workflow.
if sys.platform == "darwin":
    import plistlib
    import subprocess

    from pdfolio import __version__

    bundle = Path(os.environ.get("FOLIO_DIST", "dist")) / "PDFolio.app"
    info = bundle / "Contents" / "Info.plist"
    fields = plistlib.loads(info.read_bytes())
    fields.update(CFBundleShortVersionString=__version__, CFBundleVersion=__version__)
    # Lets the print menu and "Open With" hand PDFs over, without becoming the default.
    fields["CFBundleDocumentTypes"] = [
        {
            "CFBundleTypeName": "PDF document",
            "CFBundleTypeRole": "Viewer",
            "LSHandlerRank": "Alternate",
            "LSItemContentTypes": ["com.adobe.pdf"],
        }
    ]
    info.write_bytes(plistlib.dumps(fields))
    subprocess.run(["codesign", "--force", "--sign", "-", str(bundle)], check=True)
