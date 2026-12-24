"""CI check on Windows: add the printer, print through it, and collect the PDF.

Needs administrator rights, which GitHub's Windows runners have.
"""

import sys
import time
from pathlib import Path

import pymupdf as pdf
from PySide6.QtCore import QCoreApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pdfolio import printing  # noqa: E402


def run(command):
    result = printing.powershell(command)
    if result.returncode:
        raise SystemExit(result.stderr.decode(errors="replace"))


def main():
    app = QCoreApplication(sys.argv)
    app.setApplicationName("PDFolio")
    printing.folder().mkdir(parents=True, exist_ok=True)
    run(printing.windows_script(printing.spool(), True))
    try:
        run(f"'Printed by the PDFolio check' | Out-Printer -Name '{printing.NAME}'")
        for _ in range(60):
            path = printing.collect(printing.spool())
            if path:
                break
            time.sleep(1)
        else:
            raise SystemExit("Nothing arrived from the printer")
        with pdf.open(path) as doc:
            if "PDFolio check" not in doc[0].get_text():
                print("Arrived, without searchable text")
        print("Windows printer check passed")
    finally:
        run(printing.windows_script(printing.spool(), False))


if __name__ == "__main__":
    main()
