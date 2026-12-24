"""CI: the frozen app must be able to replace a copy of itself. Run after build.py."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

name = "PDFolio.app" if sys.platform == "darwin" else "PDFolio"
program = {"darwin": "Contents/MacOS/PDFolio", "win32": "PDFolio.exe"}.get(sys.platform, "PDFolio")
with tempfile.TemporaryDirectory() as folder:
    new, installed, helper = (Path(folder) / part / name for part in ("new", "installed", "helper"))
    for target in (new, installed, helper):
        shutil.copytree(Path("dist") / name, target, symlinks=True)
    (installed / "stale.txt").write_text("old")
    marker = new / "marker.txt"
    marker.write_text("new")
    if sys.platform == "darwin":
        pairs = [(new, installed)]
    else:
        pairs = [(item, installed / item.name) for item in new.iterdir()]
    subprocess.run(
        [helper / program, "--apply-update", "999999", "0", *(p for pair in pairs for p in pair)],
        check=True,
        timeout=180,
    )
    assert (installed / "marker.txt").read_text() == "new", "New files were not installed"
    assert (installed / program).is_file()
    # On macOS the whole bundle is swapped; elsewhere unrelated files must survive.
    assert (installed / "stale.txt").exists() == (sys.platform != "darwin")
print("Frozen self-update passed")
