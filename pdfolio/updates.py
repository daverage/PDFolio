"""Opt-out release check and user-requested self-update. Nothing else here uses the network.

The check asks GitHub for the latest release and sends nothing about the user or their files.
Installing needs confirmation. The download must match the release's SHA256SUMS.txt.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path

from PySide6.QtCore import QEventLoop, QSettings, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog

from pdfolio import __version__

REPO = "daverage/PDFolio"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
PAGE = f"https://github.com/{REPO}/releases/latest"
DOWNLOADS = f"https://github.com/{REPO}/releases/download/"
ASSETS = {
    "darwin": "PDFolio-macOS-arm64.dmg",
    "win32": "PDFolio-Windows-x64.zip",
    "linux": "PDFolio-Linux-x64.tar.gz",
}
STAGE = "pdfolio-update-"
DAY = 24 * 60 * 60


def parse(version):
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", version.strip())
    return tuple(map(int, match.groups())) if match else None


def newer(candidate, current=__version__):
    found = parse(candidate)
    return bool(found and found > parse(current))


def release_info(data, asset):
    """Pick out what an update needs, accepting only this project's download addresses."""
    info = json.loads(data)
    files = {
        item["name"]: item["browser_download_url"]
        for item in info.get("assets", [])
        if item.get("browser_download_url", "").startswith(DOWNLOADS)
    }
    return {
        "version": info["tag_name"].removeprefix("v"),
        "url": files.get(asset),
        "sums": files.get("SHA256SUMS.txt"),
    }


def verify(path, name, sums):
    expected = {
        parts[1].lstrip("*"): parts[0].lower()
        for parts in (line.split() for line in sums.splitlines())
        if len(parts) == 2
    }.get(name)
    with open(path, "rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != expected:
        raise ValueError("The download did not match its checksum. Nothing was changed.")


def installation():
    """The files an update may replace, or None when this copy cannot update itself."""
    if not getattr(sys, "frozen", False):
        return None
    executable = Path(sys.executable).resolve()
    if sys.platform == "darwin":
        root = executable.parents[2]
        # macOS runs quarantined apps from a read-only random location until they are moved.
        if root.suffix != ".app" or "AppTranslocation" in str(root):
            return None
        folder = root.parent
    else:
        root = folder = executable.parent
    return root if os.access(folder, os.W_OK) else None


def unpack(archive, stage):
    """Extract a verified download and return the folder holding the new files."""
    content = stage / "new"
    content.mkdir()
    if archive.suffix == ".dmg":
        mount = stage / "mount"
        mount.mkdir()
        subprocess.run(
            ["hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", mount, archive],
            check=True,
            capture_output=True,
        )
        try:
            subprocess.run(["ditto", mount / "PDFolio.app", content / "PDFolio.app"], check=True)
        finally:
            subprocess.run(["hdiutil", "detach", mount], capture_output=True)
        subprocess.run(
            ["codesign", "--verify", "--deep", "--strict", content / "PDFolio.app"], check=True
        )
        return content
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as package:
            package.extractall(content)
    else:
        with tarfile.open(archive) as package:
            package.extractall(content, filter="data")
    return content / "PDFolio"


def plan(content, root):
    """Pairs of (new, installed). Only PDFolio's own items, never the folder around them."""
    if root.suffix == ".app":
        pairs = [(content / "PDFolio.app", root)]
    else:
        pairs = [(item, root / item.name) for item in sorted(content.iterdir())]
        program = "PDFolio.exe" if sys.platform == "win32" else "PDFolio"
        if not (content / program).is_file():
            raise ValueError("The download does not contain PDFolio.")
    if not all(new.exists() for new, _ in pairs):
        raise ValueError("The download does not contain PDFolio.")
    return pairs


def replace(pairs):
    """Swap in every new item, or put all the old ones back."""
    backup = Path(tempfile.mkdtemp(prefix=".pdfolio-old-", dir=pairs[0][1].parent))
    moved, added = [], []
    try:
        for new, installed in pairs:
            if installed.exists():
                old = backup / installed.name
                os.rename(installed, old)
                moved.append((old, installed))
            added.append(installed)
            if new.is_dir():
                shutil.copytree(new, installed, symlinks=True)
            else:
                shutil.copy2(new, installed)
    except BaseException:
        for installed in added:
            if installed.is_dir():
                shutil.rmtree(installed, ignore_errors=True)
            else:
                installed.unlink(missing_ok=True)
        for old, installed in moved:
            os.rename(old, installed)
        raise
    finally:
        if not any(backup.iterdir()) or all(installed.exists() for _, installed in moved):
            shutil.rmtree(backup, ignore_errors=True)


def wait_for(pid, seconds=60):
    if sys.platform == "win32":
        import ctypes

        kernel = ctypes.windll.kernel32
        handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if handle:
            kernel.WaitForSingleObject(handle, seconds * 1000)
            kernel.CloseHandle(handle)
        return
    for _ in range(seconds * 10):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.1)


def environment():
    """A clean environment, so a new process does not load this one's bundled libraries."""
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    if "LD_LIBRARY_PATH_ORIG" in env:
        env["LD_LIBRARY_PATH"] = env["LD_LIBRARY_PATH_ORIG"]
    else:
        env.pop("LD_LIBRARY_PATH", None)
    return env


def start(command):
    flags = 0x00000008 | 0x00000200 if sys.platform == "win32" else 0  # detached, new group
    subprocess.Popen(
        [str(part) for part in command],
        env=environment(),
        cwd=tempfile.gettempdir(),
        creationflags=flags,
        start_new_session=sys.platform != "win32",
    )


def apply_update(arguments):
    """Runs in a temporary copy of the app: PID RELAUNCH [NEW INSTALLED]..."""
    pid, relaunch, *paths = arguments
    pairs = [(Path(new), Path(old)) for new, old in zip(paths[::2], paths[1::2])]
    wait_for(int(pid))
    failure = None
    for _ in range(20):  # Windows can hold files briefly after a process ends.
        try:
            replace(pairs)
            failure = None
            break
        except OSError as error:
            failure = error
            time.sleep(0.5)
    if relaunch == "1":
        if failure:
            QMessageBox.warning(
                None, "Update failed", f"Your existing PDFolio was kept.\n\n{failure}"
            )
        target = next(old for _, old in pairs if old.suffix == ".app" or "PDFolio" in old.stem)
        if target.suffix == ".app":
            start(["open", "-n", target])
        else:
            start([target])
    return 1 if failure else 0


def clean_up():
    """Remove staging folders left by earlier updates."""
    for stage in Path(tempfile.gettempdir()).glob(STAGE + "*"):
        if time.time() - stage.stat().st_mtime > 600:
            shutil.rmtree(stage, ignore_errors=True)


def request(manager, url):
    message = QNetworkRequest(QUrl(url))
    message.setRawHeader(b"User-Agent", b"PDFolio-update-check")
    message.setAttribute(
        QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.NoLessSafeRedirectPolicy
    )
    message.setTransferTimeout(30000)
    return manager.get(message)


def fetch(manager, url, sink=None, progress=None):
    """Download while keeping the window responsive."""
    reply = request(manager, url)
    loop = QEventLoop()
    reply.finished.connect(loop.quit)
    if sink:
        reply.readyRead.connect(lambda: sink.write(reply.readAll().data()))
    if progress:
        progress.canceled.connect(reply.abort)
        reply.downloadProgress.connect(
            lambda done, total: total > 0 and progress.setValue(int(done * 99 / total))
        )
    if not reply.isFinished():
        loop.exec()
    if reply.error() != QNetworkReply.NoError:
        raise OSError(reply.errorString())
    data = reply.readAll().data()
    if sink:
        sink.write(data)
    return data


class Updater:
    """The window's update menu items and dialogs."""

    def __init__(self, desk):
        self.desk = desk
        self.settings = QSettings("PDFolio", "PDFolio")
        self.manager = QNetworkAccessManager(desk)
        desk.menu.addSection("Updates")
        desk.menu.addAction("Check for updates…").triggered.connect(lambda _=False: self.check())
        automatic = desk.menu.addAction("Check for updates automatically")
        automatic.setCheckable(True)
        automatic.setChecked(self.automatic())
        automatic.toggled.connect(lambda on: self.settings.setValue("updates/automatic", on))

    def automatic(self):
        return self.settings.value("updates/automatic", True, type=bool)

    def startup(self):
        """A quiet daily check. Silent when offline or up to date."""
        clean_up()
        last = self.settings.value("updates/checked", 0, type=int)
        if not self.automatic() or time.time() - last < DAY:
            return
        reply = request(self.manager, API)

        def done():
            reply.deleteLater()
            if reply.error() != QNetworkReply.NoError:
                return
            try:
                info = release_info(reply.readAll().data(), ASSETS.get(sys.platform))
            except (ValueError, KeyError):
                return
            self.settings.setValue("updates/checked", int(time.time()))
            if newer(info["version"]):
                self.offer(info)

        reply.finished.connect(done)

    def check(self):
        try:
            info = release_info(fetch(self.manager, API), ASSETS.get(sys.platform))
        except (OSError, ValueError, KeyError) as error:
            QMessageBox.warning(self.desk, "Couldn’t check for updates", str(error))
            return
        if newer(info["version"]):
            self.offer(info)
        else:
            QMessageBox.information(
                self.desk, "PDFolio is up to date", f"You have version {__version__}."
            )

    def offer(self, info):
        root = installation()
        automatic = root and info["url"] and info["sums"]
        question = (
            "Download it and restart? Save your project first. Unsaved changes will be lost."
            if automatic
            else "This copy can’t replace itself. Open the download page?"
        )
        answer = QMessageBox.question(
            self.desk,
            "Update available",
            f"PDFolio {info['version']} is available. You have {__version__}.\n\n{question}",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        if not automatic:
            QDesktopServices.openUrl(QUrl(PAGE))
            return
        try:
            self.install(info, root)
        except (OSError, ValueError, subprocess.SubprocessError, tarfile.TarError) as error:
            QMessageBox.critical(self.desk, "Update failed", f"Nothing was changed.\n\n{error}")

    def install(self, info, root):
        stage = Path(tempfile.mkdtemp(prefix=STAGE))
        progress = QProgressDialog("Downloading the update…", "Cancel", 0, 100, self.desk)
        progress.setWindowModality(Qt.WindowModal)
        progress.setMinimumDuration(0)
        progress.setValue(0)
        try:
            name = ASSETS[sys.platform]
            archive = stage / name
            with open(archive, "wb") as sink:
                fetch(self.manager, info["url"], sink, progress)
            verify(archive, name, fetch(self.manager, info["sums"]).decode())
            progress.setLabelText("Installing…")
            progress.setCancelButton(None)
            QApplication.processEvents()
            pairs = plan(unpack(archive, stage), root)
            # A running program can't overwrite itself on Windows, so a temporary copy does it.
            helper = stage / "helper" / root.name
            shutil.copytree(root, helper, symlinks=True)
            program = Path(sys.executable).resolve().relative_to(root)
            start(
                [helper / program, "--apply-update", os.getpid(), "1"]
                + [path for pair in pairs for path in pair]
            )
        except BaseException:
            shutil.rmtree(stage, ignore_errors=True)
            raise
        finally:
            progress.close()
        QApplication.quit()
