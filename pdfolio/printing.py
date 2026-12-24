"""Print to PDFolio. The other app lays the page out; PDFolio receives the finished PDF."""

import base64
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pymupdf as pdf
from PySide6.QtCore import QEvent, QObject, QStandardPaths, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

NAME = "PDFolio"
KEEP = 7 * 24 * 60 * 60
# Where macOS leaves a print job. It is removed behind our back, so take a copy.
TEMPORARY = ("/private/var/", "/private/tmp/", "/var/folders/", "/tmp/")


def folder():
    return Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))


def spool():
    """The one file the Windows printer writes to."""
    return folder() / "print.pdf"


def received():
    """A new name in the folder of printed documents, dropping week-old ones."""
    out = folder() / "Printed"
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.pdf"):
        if time.time() - old.stat().st_mtime > KEEP:
            old.unlink(missing_ok=True)
    stem = time.strftime("Printed %Y-%m-%d %H.%M.%S")
    path, n = out / f"{stem}.pdf", 1
    while path.exists():
        n += 1
        path = out / f"{stem} {n}.pdf"
    return path


def collect(source):
    """Move a finished print job out of the printer's way, or return None."""
    try:
        if not source.stat().st_size:
            return None
        with pdf.open(source) as doc:
            if not doc.needs_pass and not len(doc):
                return None
        target = received()
        source.replace(target)  # fails while Windows is still writing
        return target
    except (OSError, RuntimeError, ValueError):
        return None


def keep(name):
    """An opened file's path, copied first if the system will delete it."""
    path = Path(name).resolve()
    if not str(path).startswith(TEMPORARY):
        return path
    target = received().parent / path.name
    shutil.copyfile(path, target)
    return target


def service():
    """The entry in the PDF menu of the macOS print dialog."""
    return Path.home() / "Library" / "PDF Services" / "Send to PDFolio"


def bundle():
    """The .app this is running from, or None when run from source."""
    path = Path(sys.executable).resolve().parents[2]
    return path if getattr(sys, "frozen", False) and path.suffix == ".app" else None


def quote(text):
    return "'" + str(text).replace("'", "''") + "'"


def windows_script(port, install):
    """PowerShell for a second 'Microsoft Print to PDF' printer that writes to one file."""
    name, port = quote(NAME), quote(port)
    if install:
        body = (
            f"if (-not (Get-PrinterPort -Name {port} -ErrorAction SilentlyContinue)) "
            f"{{ Add-PrinterPort -Name {port} }}\n"
            f"if (Get-Printer -Name {name} -ErrorAction SilentlyContinue) "
            f"{{ Set-Printer -Name {name} -PortName {port} }} "
            f"else {{ Add-Printer -Name {name} -DriverName 'Microsoft Print To PDF' "
            f"-PortName {port} }}\n"
        )
    else:
        body = f"Remove-Printer -Name {name}\nRemove-PrinterPort -Name {port}\n"
    return "$ErrorActionPreference = 'Stop'\n" + body


def powershell(command):
    return subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
        capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        timeout=180,
    )


def has_printer():
    return powershell(f"Get-Printer -Name {quote(NAME)} -ErrorAction Stop").returncode == 0


def set_printer(install):
    """Ask Windows for administrator rights, add or remove the printer, and check it."""
    folder().mkdir(parents=True, exist_ok=True)
    encoded = base64.b64encode(windows_script(spool(), install).encode("utf-16-le")).decode()
    powershell(
        "Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden "
        f"-ArgumentList '-NoProfile','-EncodedCommand','{encoded}'"
    )
    return has_printer() == install


class Receiver(QObject):
    """Adds printed documents to the window and the setup items to its menu."""

    def __init__(self, desk):
        super().__init__(desk)
        self.desk = desk
        QApplication.instance().installEventFilter(self)
        if sys.platform == "darwin" and bundle():
            self.items("Add “Send to PDFolio” to print menus", "Remove it from print menus")
        elif sys.platform == "win32":
            self.items("Add a PDFolio printer…", "Remove the PDFolio printer…")
            self.timer = QTimer(self)
            self.timer.timeout.connect(self.check)
            self.timer.start(1500)

    def items(self, add, remove):
        self.desk.menu.addSection("Print to PDFolio")
        for label, install in ((add, True), (remove, False)):
            item = self.desk.menu.addAction(label)
            item.triggered.connect(lambda _=False, on=install: self.setup(on))

    def eventFilter(self, watched, event):
        if event.type() == QEvent.FileOpen and event.file():
            try:
                self.show(keep(event.file()))
            except OSError as error:
                QMessageBox.warning(self.desk, "Cannot open file", str(error))
            return True
        return False

    def check(self):
        path = collect(spool())
        if path:
            self.show(path)

    def show(self, path):
        self.desk.add([path])
        window = self.desk.window()
        window.showNormal()
        window.raise_()
        window.activateWindow()

    def setup(self, install):
        try:
            if sys.platform == "darwin":
                link = service()
                link.unlink(missing_ok=True)
                if install:
                    link.parent.mkdir(parents=True, exist_ok=True)
                    link.symlink_to(bundle())
                done, how = True, "In any print window, open the PDF menu and choose it."
            else:
                done = set_printer(install)
                how = "Print to “PDFolio” from any app. Keep PDFolio open to see it arrive."
        except (OSError, subprocess.SubprocessError) as error:
            QMessageBox.warning(self.desk, "Print to PDFolio", str(error))
            return
        if not done:
            QMessageBox.warning(self.desk, "Print to PDFolio", "Windows did not make the change.")
        else:
            QMessageBox.information(self.desk, "Print to PDFolio", how if install else "Removed.")
