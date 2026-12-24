"""Turn a file that is added into PDF pages, entirely on this device."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pymupdf as pdf

A4 = {"width": 595, "height": 842, "fontsize": 11}
IMAGES = (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tif", ".tiff")
TEXT = (".txt", ".md", ".csv", ".log")
DOCUMENTS = (".svg", ".epub", ".xps", ".cbz")
# Only LibreOffice can lay these out, so they need it installed.
OFFICE = (".doc", ".docx", ".odt", ".rtf", ".xls", ".xlsx", ".ods", ".ppt", ".pptx", ".odp")
TYPES = (".pdf", *IMAGES, *TEXT, *DOCUMENTS, *OFFICE)

NO_OFFICE = (
    "PDFolio needs LibreOffice to convert Office files. Install it, or open the file "
    "in its own app and print to PDFolio."
)


def file_filter():
    """For the Add files dialog. Upper-case names are common from cameras and scanners."""
    patterns = " ".join(f"*{ext} *{ext.upper()}" for ext in TYPES)
    return f"Documents and images ({patterns})"


def office():
    """LibreOffice's command, or None."""
    found = shutil.which("soffice") or shutil.which("libreoffice")
    if found:
        return found
    if sys.platform == "darwin":
        places = [Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")]
    elif sys.platform == "win32":
        places = [
            Path(os.environ[key]) / "LibreOffice" / "program" / "soffice.exe"
            for key in ("ProgramFiles", "ProgramFiles(x86)")
            if key in os.environ
        ]
    else:
        places = []
    return next((str(path) for path in places if path.is_file()), None)


def office_pdf(path):
    """Convert with LibreOffice, in a throwaway profile so an open copy doesn't interfere."""
    program = office()
    if not program:
        raise ValueError(NO_OFFICE)
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        subprocess.run(
            [
                program,
                f"-env:UserInstallation={(temp / 'profile').as_uri()}",
                "--headless",
                "--convert-to",
                "pdf",
                "--outdir",
                str(temp),
                str(path),
            ],
            capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=180,
        )
        out = temp / f"{path.stem}.pdf"
        if not out.is_file():
            raise ValueError("LibreOffice could not convert this file.")
        return out.read_bytes()


def load(path, raw):
    """The PDF for a file. Office files are read from disk by LibreOffice instead of `raw`."""
    ext = path.suffix.lower()
    if ext not in TYPES:
        raise ValueError("PDFolio can't convert this type of file.")
    if ext == ".pdf":
        return pdf.open(stream=raw, filetype="pdf")
    if ext in OFFICE:
        return pdf.open(stream=office_pdf(path), filetype="pdf")
    doc = pdf.open(stream=raw, filetype="txt" if ext in TEXT else ext[1:])
    if doc.is_reflowable:
        doc.layout(**A4)
    return pdf.open(stream=doc.convert_to_pdf(), filetype="pdf")
