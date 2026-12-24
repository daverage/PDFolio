"""One page scope and preview for the four offline conversion tools."""

from html import escape
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QPixmap, QTextDocument
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressDialog,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QAbstractItemView,
)

from pdfolio import conversion, interface, studio
from pdfolio.panels import button, busy

TOOLS = {
    "word": (
        "PDF to Word",
        "docx",
        "Edit flowing paragraphs, headings and tables. Page breaks and spacing will change.",
    ),
    "excel": (
        "PDF to Excel",
        "xlsx",
        "Each detected table becomes a worksheet. Check the rows and columns before saving.",
    ),
    "text": (
        "Extract text",
        "txt",
        "Save plain UTF-8 text in reading order. A form feed separates pages.",
    ),
    "images": (
        "Extract images",
        "",
        "Save embedded pictures as JPEG or PNG files in a new folder. Vector drawings are excluded.",
    ),
}


class Convert(QDialog):
    def __init__(self, desk, kind="word", rows=None):
        super().__init__(desk)
        self.desk = desk
        self.setWindowTitle("PDFolio · Convert & extract")
        self.resize(820, 600)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(10)
        title = QLabel("Convert & extract")
        title.setObjectName("sectionTitle")
        root.addWidget(title)
        tools = QHBoxLayout()
        root.addLayout(tools)
        self.group = QButtonGroup(self)
        for key, (name, ext, _) in TOOLS.items():
            btn = button(tools, name, lambda checked=False, k=key: self.choose(k))
            btn.setAutoDefault(False)
            btn.setCheckable(True)
            btn.setIcon(interface.glyph(name))
            btn.setChecked(key == kind)
            btn.setAccessibleName(name + " " + ext.upper())
            self.group.addButton(btn)
        self.description = QLabel()
        self.description.setWordWrap(True)
        root.addWidget(self.description)
        options = QHBoxLayout()
        root.addLayout(options)
        self.scope = QComboBox()
        self.scope.setAccessibleName("Pages to export")
        self.scope.addItem(
            f"All pages ({len(desk.pages)})", list(range(len(desk.pages)))
        )
        selected = desk.rows() if rows is None else rows
        if selected and len(selected) < len(desk.pages):
            label = "Selected pages" if rows is None else "Requested pages"
            self.scope.addItem(f"{label} ({len(selected)})", sorted(selected))
            self.scope.setCurrentIndex(1)
        options.addWidget(self.scope)
        self.mode = QComboBox()
        self.mode.setAccessibleName("Table detection")
        for label, value in [
            ("Auto detect", "auto"),
            ("Ruled tables", "grid"),
            ("Aligned columns", "columns"),
        ]:
            self.mode.addItem(label, value)
        options.addWidget(self.mode)
        self.pictures = QCheckBox("Include inline pictures")
        self.numbers = QCheckBox("Recognise numbers")
        self.numbers.setChecked(True)
        self.numbers.setToolTip("Turn off to keep every value as text, including IDs.")
        self.source_lines = QCheckBox("Keep PDF line breaks")
        self.unique = QCheckBox("Skip duplicate images")
        self.unique.setChecked(True)
        self.ocr = QCheckBox("OCR textless pages")
        self.ocr.setToolTip("Recognise English on scans without changing the PDF.")
        data = studio.tessdir()
        self.ocr.setEnabled(bool(data and (data / "eng.traineddata").is_file()))
        if not self.ocr.isEnabled():
            self.ocr.setToolTip("English OCR data is unavailable.")
        for option in [
            self.pictures,
            self.numbers,
            self.unique,
            self.source_lines,
            self.ocr,
        ]:
            options.addWidget(option)
            option.toggled.connect(self.refresh)
        options.addStretch()
        nav = QHBoxLayout()
        root.addLayout(nav)
        self.page = QComboBox()
        self.page.setAccessibleName("Preview page")
        nav.addWidget(self.page)
        self.item = QComboBox()
        self.item.setAccessibleName("Preview table or image")
        nav.addWidget(self.item)
        self.message = QLabel()
        self.message.setTextFormat(Qt.PlainText)
        self.message.setWordWrap(True)
        nav.addWidget(self.message, 1)
        self.preview = QStackedWidget()
        self.text = QTextBrowser()
        self.text.setAccessibleName("Extracted content")
        self.grid = QTableWidget()
        self.grid.setAlternatingRowColors(True)
        self.grid.setAccessibleName("Worksheet preview")
        self.grid.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.picture = QLabel()
        self.picture.setAlignment(Qt.AlignCenter)
        for w in [self.text, self.grid, self.picture]:
            self.preview.addWidget(w)
        root.addWidget(self.preview, 1)
        self.notice = QLabel()
        self.notice.setWordWrap(True)
        self.notice.setObjectName("hint")
        root.addWidget(self.notice)
        bottom = QHBoxLayout()
        root.addLayout(bottom)
        bottom.addStretch()
        button(bottom, "Cancel", self.reject)
        self.save_btn = button(bottom, "Save…", self.save)
        self.save_btn.setObjectName("primary")
        self.scope.currentIndexChanged.connect(self.change_pages)
        self.page.currentIndexChanged.connect(self.refresh)
        self.item.currentIndexChanged.connect(self.show_item)
        self.mode.currentIndexChanged.connect(self.refresh)
        self.kind = kind
        self.change_pages()

    def choose(self, kind):
        self.kind = kind
        self.refresh()

    def change_pages(self):
        self.page.blockSignals(True)
        self.page.clear()
        for i in self.scope.currentData():
            self.page.addItem(f"Preview page {i + 1}", i)
        self.page.blockSignals(False)
        self.refresh()

    def analyse(self, i):
        path, n = self.desk.pages[i]
        return conversion.analyse(
            self.desk.docs[path][n],
            i + 1,
            self.kind,
            pictures=self.pictures.isChecked(),
            mode=self.mode.currentData() if self.kind == "excel" else "auto",
            ocr=self.ocr.isChecked(),
            source_lines=self.source_lines.isChecked(),
        )

    def refresh(self):
        kind = self.kind
        self.pictures.setVisible(kind == "word")
        self.mode.setVisible(kind == "excel")
        self.numbers.setVisible(kind == "excel")
        self.source_lines.setVisible(kind == "text")
        self.unique.setVisible(kind == "images")
        self.ocr.setVisible(kind != "images")
        name, ext, description = TOOLS[kind]
        self.description.setText(description)
        self.save_btn.setText("Save " + ext.upper() + "…" if ext else "Save images…")
        self.notice.setText(
            "Outputs are unencrypted. Embedded pictures can include cropped or obscured content."
            if kind == "images" or kind == "word" and self.pictures.isChecked()
            else "Outputs are unencrypted. Check reading order, OCR and any hidden text before sharing."
        )
        self.item.hide()
        self.text.clear()
        self.preview.setCurrentWidget(self.text)
        self.save_btn.setEnabled(False)
        try:
            page = busy(lambda: self.analyse(self.page.currentData()))
        except Exception as error:
            self.message.setText(str(error))
            return
        self.current = page
        self.save_btn.setEnabled(bool(page.blocks) or len(self.scope.currentData()) > 1)
        if not page.blocks:
            self.message.setText(
                {
                    "excel": "No table here. Try Aligned columns or OCR.",
                    "images": "No embedded images on this page.",
                }.get(kind, "No text here. Try OCR for a scan.")
            )
            return
        if kind in ("excel", "images"):
            self.item.blockSignals(True)
            self.item.clear()
            for i in range(len(page.blocks)):
                self.item.addItem(
                    ("Table" if kind == "excel" else "Image")
                    + f" {i + 1} of {len(page.blocks)}"
                )
            self.item.blockSignals(False)
            self.item.show()
            self.show_item()
        else:
            self.message.setText(
                ("OCR   ·   " if page.ocr else "")
                + ("Content preview" if kind == "word" else "Plain text")
            )
            if kind == "text":
                self.text.setPlainText(page.plain())
            else:
                parts = []
                for b in page.blocks:
                    if b.rows:
                        parts.append(
                            '<table border="1" cellpadding="4">'
                            + "".join(
                                "<tr>"
                                + "".join(
                                    "<td>" + escape(cell) + "</td>" for cell in row
                                )
                                + "</tr>"
                                for row in b.rows
                            )
                            + "</table>"
                        )
                    elif b.image:
                        pix = QPixmap()
                        if pix.loadFromData(b.image):
                            key = f"inline-{len(parts)}"
                            self.text.document().addResource(
                                QTextDocument.ImageResource,
                                QUrl(key),
                                pix.scaled(
                                    300,
                                    150,
                                    Qt.KeepAspectRatio,
                                    Qt.SmoothTransformation,
                                ),
                            )
                            parts.append(
                                f'<p><img src="{key}" alt="Inline picture"></p>'
                            )
                        else:
                            parts.append("<p><i>Inline picture</i></p>")
                    else:
                        tag = b.kind if b.kind in ("h1", "h2") else "p"
                        parts.append(f"<{tag}>{escape(b.text)}</{tag}>")
                self.text.setHtml("".join(parts))

    def show_item(self):
        block = self.current.blocks[self.item.currentIndex()]
        if self.kind == "images":
            pix = QPixmap()
            pix.loadFromData(block.image)
            self.message.setText(
                f"{pix.width()} × {pix.height()}   ·   {block.extension.upper()}"
            )
            self.picture.setPixmap(
                pix.scaled(490, 270, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
            self.preview.setCurrentWidget(self.picture)
        else:
            rows = block.rows
            label = f"{len(rows)} rows × {len(rows[0])} columns"
            if len(rows) > 100:
                label += "   ·   First 100 rows shown"
            self.message.setText(("OCR   ·   " if self.current.ocr else "") + label)
            self.grid.clear()
            self.grid.setRowCount(min(100, len(rows)))
            self.grid.setColumnCount(len(rows[0]))
            for r, row in enumerate(rows[:100]):
                for c, cell in enumerate(row):
                    self.grid.setItem(r, c, QTableWidgetItem(cell))
            self.grid.resizeColumnsToContents()
            self.grid.horizontalHeader().setMinimumSectionSize(110)
            self.grid.horizontalHeader().setStretchLastSection(True)
            self.grid.resizeRowsToContents()
            self.preview.setCurrentWidget(self.grid)

    def save(self):
        rows = self.scope.currentData()
        if any(self.desk.pages[i][0] in self.desk.sensitive for i in rows):
            if (
                QMessageBox.question(
                    self,
                    "Protected input",
                    "The new files will have no password. Continue?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                != QMessageBox.Yes
            ):
                return
        pages = []
        progress = QProgressDialog("Reading pages…", "Cancel", 0, len(rows), self)
        progress.setWindowModality(Qt.WindowModal)
        try:
            try:
                for n, i in enumerate(rows):
                    progress.setValue(n)
                    if progress.wasCanceled():
                        return
                    pages.append(
                        self.current
                        if i == self.page.currentData()
                        else self.analyse(i)
                    )
            finally:
                progress.close()
            empty = [str(p.number) for p in pages if not p.blocks]
            if len(empty) == len(pages):
                QMessageBox.information(
                    self,
                    "Nothing to save",
                    "No matching content on these pages. Check the preview and options.",
                )
                return
            if empty:
                missing = ", ".join(empty[:15]) + ("…" if len(empty) > 15 else "")
                if (
                    QMessageBox.question(
                        self,
                        "Missing content",
                        f"No matching content on pages {missing}. Save the rest?",
                    )
                    != QMessageBox.Yes
                ):
                    return
            ext = TOOLS[self.kind][1]
            base = self.desk.pages[rows[0]][0].stem
            if ext:
                file = QFileDialog.getSaveFileName(
                    self,
                    "Save a new file",
                    base + "." + ext,
                    f"{ext.upper()} (*.{ext})",
                )[0]
                if not file:
                    return
                dest = Path(
                    file if file.lower().endswith("." + ext) else file + "." + ext
                )
            else:
                folder = QFileDialog.getExistingDirectory(
                    self, "Choose where to create the images folder"
                )
                if not folder:
                    return
                dest = Path(folder) / (base + " images")
                index = 2
                while dest.exists():
                    dest = Path(folder) / f"{base} images {index}"
                    index += 1
            busy(
                lambda: conversion.save(
                    dest,
                    pages,
                    self.kind,
                    numbers=self.numbers.isChecked(),
                    unique=self.unique.isChecked(),
                )
            )
            self.accept()
            self.desk.status.setText(f"Saved {dest.name}")
            self.desk.status.setToolTip(str(dest))
        except FileExistsError:
            QMessageBox.warning(
                self,
                "File exists",
                "Choose a new filename to keep your existing files intact.",
            )
        except Exception as error:
            QMessageBox.warning(self, "Conversion failed", str(error))
