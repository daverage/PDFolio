import hashlib
import itertools
import sys
import tempfile
from pathlib import Path

import pymupdf as pdf
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from pdfolio import ROOT, __version__, assist, interface, recipes, studio
from pdfolio.panels import ExportPanel, Health, busy, preview, redact, sign_pdf


def reorder(pages, rows, target):
    rest = [page for i, page in enumerate(pages) if i not in rows]
    start = target - sum(i < target for i in rows)
    return rest[:start] + [pages[i] for i in sorted(rows)] + rest[start:], start


def split_pages(pages, cuts):
    boundaries = [0, *sorted(set(cuts) - {0}), len(pages)]
    return [pages[a:b] for a, b in zip(boundaries, boundaries[1:])]


def export(docs, groups, paths, options=None):
    # Prepare all outputs before publishing. Never overwrite existing split files.
    temps = []
    try:
        for group, path in zip(groups, paths, strict=True):
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
                temps.append(Path(tmp.name))
                tmp.write(studio.render(docs, group, options or studio.Options()))
        for tmp, path in zip(temps, paths):
            if len(paths) == 1:
                tmp.replace(path)
            else:
                with path.open("xb") as dest, tmp.open("rb") as src:
                    import shutil

                    shutil.copyfileobj(src, dest)
    finally:
        for tmp in temps:
            tmp.unlink(missing_ok=True)


class Grid(QListWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("pages")
        self.setViewMode(self.ViewMode.IconMode)
        self.setResizeMode(self.ResizeMode.Adjust)
        self.setMovement(self.Movement.Static)
        self.setSelectionMode(self.SelectionMode.ExtendedSelection)
        self.origin = None
        self.marker = QFrame(self.viewport())
        self.marker.setStyleSheet("background: #08786e; border-radius: 2px")
        self.marker.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.marker.hide()
        self.scroll_timer = QTimer(self)
        self.scroll_timer.setInterval(35)
        self.scroll_timer.timeout.connect(self.scroll_drag)
        self.setIconSize(QSize(152, 188))
        self.setGridSize(QSize(190, 254))
        self.setWordWrap(False)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)

    def mousePressEvent(self, event):
        self.cancel_drag()
        pos = event.position().toPoint()
        if event.button() == Qt.LeftButton and self.itemAt(pos):
            self.origin = pos
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.origin is None or not event.buttons() & Qt.LeftButton:
            return super().mouseMoveEvent(event)
        self.pointer = event.position().toPoint()
        if self.marker.isHidden():
            if (
                self.pointer - self.origin
            ).manhattanLength() < QApplication.startDragDistance():
                return
            self.viewport().setCursor(Qt.ClosedHandCursor)
            self.scroll_timer.start()
        self.show_target()

    def show_target(self):
        # Use the closest row, then choose a gap by thumbnail midpoints.
        pos = self.pointer
        for i in range(self.count()):
            rect = self.visualItemRect(self.item(i))
            if pos.y() >= rect.center().y() + self.gridSize().height() // 2:
                continue
            if pos.x() < rect.center().x():
                self.target = i
                x = rect.left() - 4
                break
            self.target = i + 1
            x = rect.right() + 1
            if (
                self.target == self.count()
                or self.visualItemRect(self.item(i + 1)).top() != rect.top()
            ):
                break
        else:
            self.target = self.count()
            x = rect.right() + 1
        self.marker.setGeometry(max(0, x), rect.top(), 4, rect.height())
        self.marker.show()

    def scroll_drag(self):
        bar = self.verticalScrollBar()
        if self.pointer.y() < 25:
            bar.setValue(bar.value() - 16)
        elif self.pointer.y() > self.viewport().height() - 25:
            bar.setValue(bar.value() + 16)
        self.show_target()

    def cancel_drag(self):
        self.origin = None
        self.marker.hide()
        self.scroll_timer.stop()
        self.viewport().unsetCursor()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and self.origin is not None:
            self.cancel_drag()
            return
        super().keyPressEvent(event)

    def mouseReleaseEvent(self, event):
        dragging = not self.marker.isHidden()
        self.cancel_drag()
        if dragging:
            if self.viewport().rect().contains(event.position().toPoint()):
                self.window().move_pages(self.target)
            return
        super().mouseReleaseEvent(event)


ICON = ROOT / "assets" / "pdfolio.png"


class Desk(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"PDFolio {__version__} — PDF Tools")
        self.resize(1130, 740)
        self.future = []
        self.hashes = {}
        self.recipes = {}
        self.counter = itertools.count(1)
        self.sensitive = set()
        self.setAcceptDrops(True)
        self.docs, self.pages, self.history, self.icons = {}, [], [], {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 14)
        layout.setSpacing(13)
        header = QFrame()
        header.setObjectName("header")
        top = QHBoxLayout(header)
        top.setContentsMargins(22, 14, 22, 14)
        layout.addWidget(header)
        self.logo = QLabel()
        self.logo.setPixmap(QIcon(str(ICON)).pixmap(38, 38))
        top.addWidget(self.logo)
        brand = QLabel("PDFolio")
        brand.setObjectName("brand")
        top.addWidget(brand)

        top.addStretch()

        def button(row, label, action, primary=False):
            b = QPushButton(label)
            if label in interface.GLYPHS:
                b.setIcon(interface.glyph(label, row is top))
            b.clicked.connect(action)
            if primary:
                b.setObjectName("primary")
            row.addWidget(b)
            return b

        button(top, "Add files", self.choose)
        self.assist_btn = button(top, "Assist", lambda: assist.launch(self))
        self.check = button(top, "Document health", self.health)
        self.convert_btn = button(top, "Convert && extract", lambda: self.convert())
        self.save_all = button(top, "Export PDF", lambda: self.save("all"), True)
        self.toolbar = QFrame()
        bar = QHBoxLayout(self.toolbar)
        bar.setContentsMargins(20, 0, 20, 0)
        layout.addWidget(self.toolbar)
        self.undo_btn = button(bar, "Undo", self.undo)
        self.redo_btn = button(bar, "Redo", self.redo)
        self.rotate_btn = button(bar, "Rotate", lambda: self.rotate(90))
        self.left = button(
            bar, "Earlier", lambda: self.move_pages(min(self.rows()) - 1)
        )
        self.right = button(bar, "Later", lambda: self.move_pages(max(self.rows()) + 2))
        self.remove_btn = button(bar, "Remove", self.remove)
        self.more = QPushButton("More    ")
        bar.addWidget(self.more)
        self.menu = QMenu(self)
        self.more.setMenu(self.menu)
        self.selected_actions = []

        def action(label, fn, selected=False):
            item = self.menu.addAction(label)
            item.triggered.connect(lambda checked=False: fn())
            if selected:
                self.selected_actions.append(item)

        self.menu.addSection("Project and scans")
        action("Save project…", lambda: assist.project(self, True))
        action("Open project…", lambda: assist.project(self, False))
        action("Edit steps…", lambda: assist.steps(self), True)
        action("Restore scans or crop…", lambda: assist.scans(self), True)
        self.menu.addSection("Arrange pages")
        action("Rotate left", lambda: self.rotate(-90), True)
        action("Duplicate selection", self.duplicate, True)
        action("Insert blank page", self.blank)
        action("Reverse selection or all pages", self.reverse)
        action(
            "Select odd pages", lambda: self.select_rows(range(0, len(self.pages), 2))
        )
        action(
            "Select even pages", lambda: self.select_rows(range(1, len(self.pages), 2))
        )
        self.menu.addSection("Combine and split")
        action("Interleave two documents…", self.interleave)
        action("Split every N pages…", self.split_every)
        action("Split at bookmarks…", self.split_bookmarks)
        action("Edit bookmark on page…", self.bookmark, True)
        self.menu.addSection("Text and privacy")
        action("Make selected scans searchable…", self.ocr, True)
        action("Redact one page…", self.redaction, True)
        action("Sign a finished PDF…", lambda: sign_pdf(self))
        bar.addStretch()
        self.scale = QSlider(Qt.Horizontal)
        self.scale.setRange(70, 145)
        self.scale.setValue(100)
        self.scale.setAccessibleName("Thumbnail size")
        self.scale.setToolTip("Adjust thumbnail size")
        self.scale.setMaximumWidth(130)
        self.scale.valueChanged.connect(self.scale_pages)
        bar.addWidget(QLabel("Size"))
        bar.addWidget(self.scale)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        self.stack.setContentsMargins(20, 0, 20, 0)
        empty = QFrame()
        empty.setObjectName("empty")
        center = QVBoxLayout(empty)
        center.setAlignment(Qt.AlignCenter)
        self.welcome = QLabel()
        self.welcome.setPixmap(QIcon(str(ICON)).pixmap(104, 104))
        center.addWidget(self.welcome, alignment=Qt.AlignCenter)
        center.addSpacing(12)
        title = QLabel("Drop PDFs or images here")
        title.setObjectName("title")
        center.addWidget(title, alignment=Qt.AlignCenter)
        center.addWidget(
            QLabel("Combine PDFs, rearrange pages or split a document."),
            alignment=Qt.AlignCenter,
        )
        center.addSpacing(12)
        pick = button(center, "Choose files…", self.choose, True)
        center.setAlignment(pick, Qt.AlignCenter)
        center.addSpacing(10)
        formats = QLabel("PDF, JPG and PNG   ·   Processed on this device")
        formats.setObjectName("hint")
        center.addWidget(formats, alignment=Qt.AlignCenter)
        center.addSpacing(24)
        tools = QHBoxLayout()
        tools.setSpacing(10)
        from pdfolio.convert_ui import TOOLS

        for key, (label, ext, description) in TOOLS.items():
            shortcut = button(
                tools, label, lambda checked=False, k=key: self.convert(k)
            )
            shortcut.setToolTip(description)
            shortcut.setObjectName("shortcut")
        center.addLayout(tools)
        self.stack.addWidget(empty)
        self.grid = Grid()
        self.stack.addWidget(self.grid)
        self.grid.setAccessibleName("Document pages")
        self.grid.setContextMenuPolicy(Qt.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(
            lambda point: self.menu.exec(self.grid.viewport().mapToGlobal(point))
        )
        self.grid.itemSelectionChanged.connect(self.refresh)
        self.grid.itemDoubleClicked.connect(self.zoom)
        foot = QHBoxLayout()
        foot.setContentsMargins(22, 0, 22, 0)
        layout.addLayout(foot)
        self.status = QLabel()
        self.status.setTextFormat(Qt.PlainText)
        foot.addWidget(self.status)
        foot.addStretch()
        self.hint = QLabel("Drag to reorder   ·   Double-click to preview")
        self.hint.setObjectName("hint")
        foot.addWidget(self.hint)
        foot.addStretch()
        self.extract = button(foot, "Extract pages", lambda: self.save("selected"))
        self.split = button(foot, "Split before", lambda: self.save("split"))
        for widget, tip in [
            (self.extract, "Save the selected pages as a new PDF"),
            (self.split, "Start a new PDF at each selected page after page 1"),
            (
                self.assist_btn,
                "Review scans, privacy, reading order, sections and summary",
            ),
            (self.check, "Check document structure and accessibility"),
            (self.more, "Projects, scans, bookmarks, OCR and redaction"),
            (self.rotate_btn, "Rotate selected pages clockwise"),
            (
                self.save_all,
                "Save all pages with compression, cleanup and password options",
            ),
        ]:
            widget.setToolTip(tip)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.thumbnail)
        for key, fn in [
            ("Delete", self.remove),
            ("Backspace", self.remove),
            (QKeySequence.StandardKey.Undo, self.undo),
            (QKeySequence.StandardKey.Redo, self.redo),
            (QKeySequence.StandardKey.Open, self.choose),
        ]:
            QShortcut(QKeySequence(key), self, activated=fn)
        self.refresh()

    def scale_pages(self, value):
        self.grid.setIconSize(QSize(152, 188) * (value / 100))
        self.grid.setGridSize(
            QSize(round(190 * value / 100), round(206 * value / 100) + 48)
        )
        for i in range(self.grid.count()):
            self.grid.item(i).setSizeHint(self.grid.gridSize() - QSize(10, 10))

    def rows(self):
        return {idx.row() for idx in self.grid.selectedIndexes()}

    def refresh(self):
        rows = self.rows()
        self.stack.setCurrentIndex(int(bool(self.pages)))
        self.toolbar.setVisible(bool(self.pages or self.history or self.future))
        for w in (
            self.extract,
            self.split,
            self.hint,
            self.assist_btn,
            self.convert_btn,
            self.check,
            self.save_all,
        ):
            w.setVisible(bool(self.pages))
        self.status.setToolTip("")
        self.status.setText(
            f"{len(self.pages)} pages   ·   {len(rows)} selected"
            if self.pages
            else "Ready to add files"
        )
        self.save_all.setEnabled(bool(self.pages))
        self.assist_btn.setEnabled(bool(self.pages))
        self.check.setEnabled(bool(self.pages))
        self.redo_btn.setEnabled(bool(self.future))
        self.rotate_btn.setEnabled(bool(rows))
        for action in self.selected_actions:
            action.setEnabled(bool(rows))
        self.undo_btn.setEnabled(bool(self.history))
        self.left.setEnabled(bool(rows) and min(rows) > 0)
        self.right.setEnabled(bool(rows) and max(rows) < len(self.pages) - 1)
        self.remove_btn.setEnabled(bool(rows))
        self.extract.setEnabled(bool(rows))
        self.split.setEnabled(bool(rows - {0}))

    def change(self, pages, selected=(), record=True):
        if record:
            self.future.clear()
            self.history.append((self.pages, self.rows()))
        self.pages = pages
        self.grid.blockSignals(True)
        self.grid.cancel_drag()
        self.grid.clear()
        for i, key in enumerate(pages):
            path, n = key
            name = path.stem
            if len(name) > 16:
                name = name[:13] + "…"
            item = QListWidgetItem(
                self.icons.get(key, QIcon()), f"{i + 1}\n{name} · {n + 1}"
            )
            item.setSizeHint(self.grid.gridSize() - QSize(10, 10))
            item.setToolTip(f"{path} — page {n + 1}")
            self.grid.addItem(item)
            item.setSelected(i in selected)
        self.grid.blockSignals(False)
        self.pending = iter(enumerate(pages))
        self.timer.start(10)
        self.refresh()

    def thumbnail(self):
        for i, key in self.pending:
            if key in self.icons:
                if self.grid.item(i).icon().isNull():
                    self.grid.item(i).setIcon(self.icons[key])
                continue
            try:
                self.icons[key] = QIcon(preview(self.docs[key[0]], key[1], 304, 376))
            except Exception as error:
                self.grid.item(i).setToolTip(str(error))
                return
            self.grid.item(i).setIcon(self.icons[key])
            return
        self.timer.stop()

    def zoom(self, item):
        path, n = self.pages[self.grid.row(item)]
        dialog = QDialog(self)
        dialog.setWindowTitle(f"{path.name} — Page {n + 1}")
        label = QLabel()
        size = self.screen().availableGeometry().size() * 0.85
        label.setPixmap(preview(self.docs[path], n, size.width(), size.height()))
        QVBoxLayout(dialog).addWidget(label)
        dialog.exec()

    def convert(self, kind="word", rows=None):
        from pdfolio.convert_ui import Convert

        if not self.pages:
            self.choose()
        if self.pages:
            dialog = Convert(self, kind, rows)
            dialog.exec()
            dialog.deleteLater()

    def choose(self):
        self.add(
            QFileDialog.getOpenFileNames(
                self,
                "Add files",
                "",
                "PDF and images (*.pdf *.PDF *.jpg *.JPG *.jpeg *.JPEG *.png *.PNG)",
            )[0]
        )

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            self.add(
                [
                    url.toLocalFile()
                    for url in event.mimeData().urls()
                    if url.isLocalFile()
                ]
            )
            event.acceptProposedAction()

    def add(self, names):
        pages = self.pages.copy()
        for name in names:
            path = Path(name).resolve()
            try:
                if path not in self.docs:
                    ext = path.suffix.lower()
                    if ext not in (".jpg", ".jpeg", ".png", ".pdf"):
                        raise ValueError("Choose a PDF, JPEG or PNG.")
                    raw = path.read_bytes()
                    doc = pdf.open(stream=raw, filetype=ext[1:])
                    if ext != ".pdf":
                        doc = pdf.open(stream=doc.convert_to_pdf())
                    if doc.needs_pass:
                        password, ok = QInputDialog.getText(
                            self, "Protected PDF", path.name, QLineEdit.Password
                        )
                        if not ok:
                            continue
                        if not doc.authenticate(password):
                            raise ValueError("Incorrect password.")
                    if not doc.is_pdf or not len(doc):
                        raise ValueError("Choose a non-empty PDF.")
                    if doc.metadata.get("encryption") or doc.needs_pass:
                        self.sensitive.add(path)
                    if doc.get_sigflags() > 0:
                        QMessageBox.warning(
                            self,
                            "Signature fields",
                            "Exporting a new PDF can invalidate digital signatures.",
                        )
                    self.hashes[path] = hashlib.sha256(raw).hexdigest()
                    self.docs[path] = doc
                pages.extend((path, n) for n in range(len(self.docs[path])))
            except Exception as error:
                QMessageBox.warning(self, "Cannot add PDF", f"{path.name}\n{error}")
        if pages != self.pages:
            self.change(pages)

    def move_pages(self, target):
        rows = self.rows()
        pages, start = reorder(self.pages, rows, target)
        if pages != self.pages:
            self.change(pages, range(start, start + len(rows)))
            self.grid.scrollToItem(self.grid.item(start))

    def remove(self):
        rows = self.rows()
        if rows:
            self.change([p for i, p in enumerate(self.pages) if i not in rows])

    def undo(self):
        if self.history:
            self.future.append((self.pages, self.rows()))
            self.change(*self.history.pop(), record=False)

    def redo(self):
        if self.future:
            self.history.append((self.pages, self.rows()))
            self.change(*self.future.pop(), record=False)

    def select_rows(self, rows):
        self.grid.blockSignals(True)
        self.grid.clearSelection()
        for i in rows:
            self.grid.item(i).setSelected(True)
        if rows:
            self.grid.scrollToItem(self.grid.item(min(rows)))
        self.grid.blockSignals(False)
        self.refresh()

    def derived(self, doc, label, original=None):
        key = Path(f"{label} {next(self.counter)}.pdf")
        if original in self.sensitive:
            self.sensitive.add(key)
        self.docs[key] = doc
        return key, 0

    def transform(self, label, value):
        rows = self.rows()
        progress = QProgressDialog(label, "Cancel", 0, len(rows), self)
        progress.setWindowModality(Qt.WindowModal)
        pages = self.pages.copy()
        try:
            for step, i in enumerate(sorted(rows)):
                progress.setValue(step)
                if progress.wasCanceled():
                    return
                path, n = pages[i]
                if label == "OCR" and self.docs[path][n].get_text().strip():
                    continue
                pages[i] = recipes.step(self, pages[i], (label, value))
            if pages != self.pages:
                self.change(pages, rows)
        except Exception as error:
            QMessageBox.warning(self, label, str(error))
        finally:
            progress.close()

    def rotate(self, angle):
        self.transform("Rotated", angle)

    def duplicate(self):
        rows = self.rows()
        pos = max(rows) + 1
        self.change(
            self.pages[:pos] + [self.pages[i] for i in sorted(rows)] + self.pages[pos:],
            range(pos, pos + len(rows)),
        )

    def blank(self):
        pos = max(self.rows(), default=len(self.pages) - 1) + 1
        doc = pdf.open()
        if self.pages:
            path, n = self.pages[max(0, pos - 1)]
            rect = self.docs[path][n].rect
            doc.new_page(width=rect.width, height=rect.height)
        else:
            doc.new_page()
        self.change(
            self.pages[:pos] + [self.derived(doc, "Blank")] + self.pages[pos:], {pos}
        )

    def reverse(self):
        rows = sorted(self.rows() or range(len(self.pages)))
        pages = self.pages.copy()
        for i, j in zip(rows, reversed(rows)):
            pages[i] = self.pages[j]
        if pages != self.pages:
            self.change(pages, self.rows())

    def interleave(self):
        sources = list(dict.fromkeys(k for k, n in self.pages))
        if len(sources) != 2:
            QMessageBox.information(
                self, "Interleave", "Add exactly two documents before applying edits."
            )
            return
        direction, ok = QInputDialog.getItem(
            self,
            "Interleave",
            "Second document",
            ["Use current order", "Reverse back pages"],
            0,
            False,
        )
        if ok:
            front, back = (
                [p for p in self.pages if p[0] == source] for source in sources
            )
            if direction.startswith("Reverse"):
                back.reverse()
            self.change(
                [p for pair in itertools.zip_longest(front, back) for p in pair if p]
            )

    def split_every(self):
        if len(self.pages) < 2:
            return
        count, ok = QInputDialog.getInt(
            self, "Split", "Pages per file", 1, 1, len(self.pages) - 1
        )
        if ok:
            self.save("split", set(range(count, len(self.pages), count)))

    def split_bookmarks(self):
        toc = studio.outline(self.docs, self.pages)
        level, ok = QInputDialog.getInt(
            self, "Split", "Bookmark level", 1, 1, max((r[0] for r in toc), default=1)
        )
        if not ok:
            return
        cuts = {p - 1 for depth, title, p in toc if depth == level and p > 1}
        if cuts:
            self.save("split", cuts)
        else:
            QMessageBox.information(self, "Bookmarks", "No split points at this level.")

    def bookmark(self):
        if len(self.rows()) != 1:
            QMessageBox.information(self, "Bookmark", "Select one page.")
            return
        key = self.pages[min(self.rows())]
        toc = studio.outline(self.docs, [key])
        name, ok = QInputDialog.getText(
            self,
            "Bookmark",
            "Replace bookmarks on this page (blank removes them)",
            text=toc[0][1] if toc else "",
        )
        if ok:
            self.transform("Bookmark", name.strip())

    def ocr(self):
        folder = studio.tessdir()
        langs = (
            sorted(p.stem for p in folder.glob("*.traineddata") if p.stem != "osd")
            if folder
            else []
        )
        if not langs:
            QMessageBox.information(
                self,
                "OCR",
                "Install Tesseract language data and set TESSDATA_PREFIX to its folder.",
            )
            return
        lang, ok = QInputDialog.getItem(
            self,
            "OCR",
            "Render textless pages at 200 dpi with searchable text. Forms and links on these pages are flattened.",
            langs,
            0,
            False,
        )
        if ok:
            if all(
                self.docs[self.pages[i][0]][self.pages[i][1]].get_text().strip()
                for i in self.rows()
            ):
                QMessageBox.information(
                    self, "OCR", "All selected pages already contain text."
                )
                return
            self.transform("OCR", lang)

    def redaction(self):
        if len(self.rows()) != 1:
            QMessageBox.information(self, "Redact", "Select one page.")
            return
        key = self.pages[min(self.rows())]
        try:
            result = redact(self, self.docs[key[0]], key[1])
        except Exception as error:
            QMessageBox.warning(self, "Redaction failed", str(error))
            return
        if result is not None:
            self.transform("Redacted", result)

    def health(self):
        try:
            with busy(lambda: studio.compose(self.docs, self.pages)) as doc:
                panel = Health(self, doc)
                panel.exec()
            if panel.export_requested:
                self.save("all", document_tab=True)
        except InterruptedError:
            pass
        except Exception as error:
            QMessageBox.warning(self, "Check failed", str(error))

    def save(
        self,
        mode,
        cuts=None,
        document_tab=False,
        target=None,
        names=None,
        adaptive=False,
        title=None,
        settings=(),
    ):
        rows = self.rows()
        if mode == "split":
            groups = split_pages(self.pages, cuts or rows)
        else:
            groups = [
                self.pages if mode == "all" else [self.pages[i] for i in sorted(rows)]
            ]
        options = ExportPanel(self, groups)
        if adaptive:
            options.preset.setCurrentIndex(6)
        if title:
            options.title.setText(title)
            options.title.setModified(True)
        if target:
            options.preset.setCurrentIndex(4)
            options.limit.setValue(target)
        if document_tab:
            options.tabs.setCurrentIndex(1)
        for name in settings:
            if name == "password":
                options.tabs.setCurrentIndex(2)
            elif name in ("metadata", "annotations", "attachments", "scripts"):
                options.tabs.setCurrentIndex(1)
                options.clean[
                    ["metadata", "annotations", "attachments", "scripts"].index(name)
                ].setChecked(True)
            elif name == "numbers":
                options.numbers.setChecked(True)
            elif name == "document":
                options.tabs.setCurrentIndex(1)
            elif name in ("quality", "small", "high", "custom"):
                options.preset.setCurrentIndex(
                    {"quality": 6, "small": 5, "high": 7, "custom": 3}[name]
                )
            elif name == "size":
                QTimer.singleShot(0, options.inspect)
        if not options.exec():
            return
        if mode == "split":
            folder = QFileDialog.getExistingDirectory(
                self, f"Save {len(groups)} PDFs in folder"
            )
            if not folder:
                return
            paths = [
                Path(folder)
                / (f"{i + 1:03} - {names[i]}.pdf" if names else f"Part-{i + 1:03}.pdf")
                for i in range(len(groups))
            ]
            if any(path.exists() for path in paths):
                QMessageBox.warning(
                    self,
                    "File already exists",
                    "Choose another folder to avoid overwriting parts.",
                )
                return
        else:
            dialog = QFileDialog(self, "Export PDF")
            dialog.setAcceptMode(QFileDialog.AcceptSave)
            dialog.setDefaultSuffix("pdf")
            dialog.setNameFilter("PDF files (*.pdf)")
            dialog.selectFile("PDFolio.pdf")
            if not dialog.exec():
                return
            paths = [Path(dialog.selectedFiles()[0])]
            if paths[0].resolve() in self.docs:
                QMessageBox.warning(
                    self, "Source file", "Choose a new name to preserve your original."
                )
                return
        try:
            busy(lambda: export(self.docs, groups, paths, options.result_options))
            self.status.setText(f"Saved {len(paths)} PDF(s) · {paths[0].name}")
        except Exception as error:
            QMessageBox.critical(self, "Export failed", str(error))


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("PDFolio")
    app.setApplicationVersion(__version__)
    app.setWindowIcon(QIcon(str(ICON)))
    interface.apply_style(app)
    if sys.argv[1:] == ["--self-test"]:
        # Run without opening user files, including from the packaged executable.
        doc = pdf.open()
        doc.new_page(width=360, height=220).insert_text(
            (20, 80), "Testing Folio", fontsize=32
        )
        scan = studio.flatten(doc[0])
        text = studio.flatten(scan[0], lang="eng")
        data = studio.render(
            {"scan": text}, [("scan", 0)], studio.Options(password="test")
        )
        with pdf.open(stream=data) as check:
            if (
                not check.needs_pass
                or not check.authenticate("test")
                or "Folio" not in check[0].get_text()
            ):
                raise RuntimeError("OCR or PDF round trip failed")
        window = Desk()
        window.blank()
        window.rotate(90)
        window.undo()
        window.redo()
        window.thumbnail()
        if not window.icons:
            raise RuntimeError("Thumbnail failed")
        report = assist.background(window, doc)
        if "Folio" not in report["pages"][0]["text"]:
            raise RuntimeError("Assist worker failed")
        dlg = assist.Assistant(window, doc, report)
        dlg.draw()
        from pdfolio import accessibility
        from pdfolio.repair_ui import RepairDialog

        editor = RepairDialog(Health(window, doc, "Accessibility", report))
        editor.suggest()
        with accessibility.repaired(doc, editor.plan, "Testing Folio", "en") as tagged:
            if accessibility.inspect(tagged).tags[0].role != "H1":
                raise RuntimeError("Accessibility tag round trip failed")
        from pdfolio import conversion
        from io import BytesIO
        from zipfile import ZipFile

        flow = conversion.analyse(doc[0], 1, "word")
        table = conversion.Block(
            "table", pdf.Rect(), rows=[["Name", "Value"], ["Test", "20"]]
        )
        sheet = conversion.Page(1, [table])
        for data, entry in [
            (conversion.word([flow]), "word/document.xml"),
            (conversion.excel([sheet]), "xl/worksheets/sheet1.xml"),
        ]:
            with ZipFile(BytesIO(data)) as package:
                if not package.read(entry):
                    raise RuntimeError("Office export failed")
        print(f"PDFolio {__version__} self-test passed")
        return
    desk = Desk()
    desk.show()
    desk.add(sys.argv[1:])
    sys.exit(app.exec())
