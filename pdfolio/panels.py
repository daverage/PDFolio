import shutil
from pathlib import Path

import pymupdf as pdf
from PySide6.QtCore import QRect, QSettings, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QProgressDialog,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from pdfolio import studio


def preview(doc, number, width, height):
    page = doc[number]
    scale = min(width / page.rect.width, height / page.rect.height)
    pix = page.get_pixmap(matrix=pdf.Matrix(scale, scale), alpha=False)
    return QPixmap.fromImage(
        QImage(
            pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888
        ).copy()
    )


def button(row, label, action):
    b = QPushButton(label)
    b.clicked.connect(action)
    row.addWidget(b)
    return b


def spin(low, high, value):
    field = QSpinBox()
    field.setRange(low, high)
    field.setValue(value)
    return field


def busy(fn):
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        return fn()
    finally:
        QApplication.restoreOverrideCursor()


class ExportPanel(QDialog):
    def __init__(self, desk, groups):
        super().__init__(desk)
        self.desk, self.groups = desk, groups
        self.setWindowTitle("Export options")
        self.setMinimumWidth(550)
        root = QVBoxLayout(self)
        root.addWidget(
            QLabel(
                f"{sum(map(len, groups))} pages   ·   {len(groups)} PDF(s)   ·   Original files stay unchanged"
            )
        )
        self.tabs = tabs = QTabWidget()
        root.addWidget(tabs)

        def tab(name):
            panel = QWidget()
            tabs.addTab(panel, name)
            form = QFormLayout(panel)
            form.setVerticalSpacing(12)
            return form

        quality = tab("Quality")
        self.preset = QComboBox()
        self.preset.addItems(
            [
                "Original quality",
                "Balanced · 150 dpi",
                "Small · 96 dpi",
                "Custom",
                "Fit to file size",
                "Adaptive · smallest",
                "Adaptive · balanced",
                "Adaptive · highest fidelity",
            ]
        )
        quality.addRow("Compression", self.preset)
        self.dpi = spin(72, 600, 150)
        self.q = spin(10, 100, 80)
        self.limit = spin(1, 10000, 5)
        self.limit.setSuffix(" MB per PDF")
        self.dpi.setSuffix(" dpi")
        self.q.setSuffix("%")
        quality.addRow("Resolution", self.dpi)
        quality.addRow("JPEG quality", self.q)
        quality.addRow("Size limit", self.limit)
        self.preset.currentIndexChanged.connect(self.update_fields)
        self.update_fields()
        quality.addRow(
            QLabel("Compression can soften images. Fit tries down to 72 dpi.")
        )
        self.numbers = QCheckBox("Number pages at the bottom of each PDF")
        quality.addRow(self.numbers)
        form = tab("Document")
        source = desk.docs[groups[0][0][0]]
        self.title = QLineEdit(source.metadata.get("title") or "")
        self.lang = QLineEdit(studio.language(source))
        self.lang.setPlaceholderText("e.g. en-GB")
        form.addRow("Title", self.title)
        form.addRow("Language", self.lang)
        form.addRow(QLabel("Changing the title clears existing XMP metadata."))
        self.clean = []
        for text in [
            "Clear document info and XMP (including title)",
            "Remove annotations, including highlights and attachment icons",
            "Remove embedded files and attachment icons",
            "Scrub JavaScript actions",
        ]:
            box = QCheckBox(text)
            form.addRow(box)
            self.clean.append(box)
        self.clean[0].toggled.connect(self.title.setDisabled)
        form.addRow(
            QLabel(
                "Cleanup is not redaction. Inspect forms and visible content separately."
            )
        )
        security = tab("Password")
        self.password = QLineEdit()
        self.confirm = QLineEdit()
        for label, field in [
            ("Open password", self.password),
            ("Confirm", self.confirm),
        ]:
            field.setEchoMode(QLineEdit.Password)
            security.addRow(label, field)
        self.printing = QCheckBox("Allow printing")
        self.editing = QCheckBox("Allow editing")
        for box in (self.printing, self.editing):
            box.setChecked(True)
            box.setEnabled(False)
            security.addRow(box)
        self.password.textChanged.connect(
            lambda t: [b.setEnabled(bool(t)) for b in (self.printing, self.editing)]
        )
        security.addRow(
            QLabel(
                "AES-256 with a password. Blank exports an unencrypted file.\nSome readers ignore print and edit permissions."
            )
        )
        warnings = ["Rewriting invalidates digital signatures."]
        if any(not studio.complete(desk.docs, g) for g in groups):
            warnings.append(
                "Reassembly uses the first source’s document info. Tags, attachments, forms and links may be lost."
            )
        if any(k in desk.sensitive for g in groups for k in {p[0] for p in g}):
            warnings.append(
                "Protected input. Set a new password to protect your export."
            )
            tabs.setCurrentIndex(2)
        note = QLabel(" ".join(warnings))
        note.setWordWrap(True)
        root.addWidget(note)
        row = QHBoxLayout()
        root.addLayout(row)
        button(row, "Preview & size", self.inspect)
        row.addStretch()
        button(row, "Cancel", self.reject)
        button(row, "Continue…", self.finish).setObjectName("primary")

    def update_fields(self):
        index = self.preset.currentIndex()
        for field, show in [
            (self.dpi, index == 3),
            (self.q, index == 3),
            (self.limit, index == 4),
        ]:
            field.parentWidget().layout().setRowVisible(field, show)

    def options(self):
        if self.password.text() != self.confirm.text():
            raise ValueError("Passwords do not match.")
        if len(self.password.text().encode()) > 40:
            raise ValueError("Maximum password length is 40 UTF-8 bytes.")
        idx = self.preset.currentIndex()
        dpi, q = [
            (0, 85),
            (150, 80),
            (96, 60),
            (self.dpi.value(), self.q.value()),
            (0, 85),
        ][min(idx, 4)]
        return studio.Options(
            self.title.text() if self.title.isModified() else None,
            self.lang.text().strip() if self.lang.isModified() else None,
            self.password.text(),
            self.printing.isChecked(),
            self.editing.isChecked(),
            *(box.isChecked() for box in self.clean),
            self.numbers.isChecked(),
            dpi,
            q,
            self.limit.value() * 1000000 if idx == 4 else 0,
            ["small", "balance", "high"][idx - 5] if idx >= 5 else "",
        )

    def finish(self):
        try:
            self.result_options = self.options()
        except Exception as error:
            QMessageBox.warning(self, "Check options", str(error))
            return
        self.accept()

    def inspect(self):
        try:
            opt = self.options()
            group = self.groups[0]
            if len(self.groups) > 1:
                i, ok = QInputDialog.getInt(
                    self, "Preview", "Part", 1, 1, len(self.groups)
                )
                if not ok:
                    return
                group = self.groups[i - 1]
            data = busy(lambda: studio.render(self.desk.docs, group, opt))
            with pdf.open(stream=data) as doc:
                if opt.password:
                    doc.authenticate(opt.password)
                dlg = QDialog(self)
                dlg.setWindowTitle("Export preview")
                layout = QVBoxLayout(dlg)
                row = QHBoxLayout()
                layout.addLayout(row)
                baseline = len(
                    busy(lambda: studio.render(self.desk.docs, group, studio.Options()))
                )
                row.addWidget(
                    QLabel(
                        f"{len(data):,} bytes   ·   {1 - len(data) / baseline:.1%} saved vs original quality   ·   Page"
                    )
                )
                index = spin(1, len(doc), 1)
                row.addWidget(index)
                row.addWidget(QLabel(f"of {len(doc)}"))
                zoom = QCheckBox("Zoom")
                row.addWidget(zoom)
                original = QCheckBox("Original")
                row.addWidget(original)
                image = QLabel()
                area = QScrollArea()
                area.setAlignment(Qt.AlignCenter)
                area.setWidget(image)
                layout.addWidget(area)

                def refresh():
                    size = 1800 if zoom.isChecked() else 520
                    src, n = group[index.value() - 1]
                    image.setPixmap(
                        preview(self.desk.docs[src], n, size, size)
                        if original.isChecked()
                        else preview(doc, index.value() - 1, size, size)
                    )
                    image.adjustSize()

                original.toggled.connect(refresh)
                zoom.toggled.connect(refresh)
                index.valueChanged.connect(refresh)
                refresh()
                dlg.resize(610, 620)
                dlg.exec()
        except Exception as error:
            QMessageBox.warning(self, "Preview failed", str(error))


class Canvas(QLabel):
    def __init__(self, pixmap):
        super().__init__()
        self.setPixmap(pixmap)
        self.setFixedSize(pixmap.size())
        self.setCursor(Qt.CrossCursor)
        self.boxes = []
        self.start = None

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.start = e.position().toPoint()
            self.current = self.start

    def mouseMoveEvent(self, e):
        self.current = e.position().toPoint()
        self.update()

    def mouseReleaseEvent(self, e):
        if self.start is not None:
            rect = (
                QRect(self.start, e.position().toPoint())
                .normalized()
                .intersected(self.rect())
            )
            if rect.width() > 2 and rect.height() > 2:
                self.boxes.append(rect)
            self.start = None
            self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        painter = QPainter(self)
        for box in self.boxes:
            painter.fillRect(box, Qt.black)
        if self.start is not None:
            painter.fillRect(
                QRect(self.start, self.current).normalized(), QColor(0, 0, 0, 160)
            )
        painter.end()


def redact(desk, doc, n):
    dlg = QDialog(desk)
    dlg.setWindowTitle("Redact page")
    layout = QVBoxLayout(dlg)
    layout.addWidget(
        QLabel(
            "Draw over sensitive content. Leave a margin.\nExport flattens this page to an image. Check other pages and metadata separately."
        )
    )
    canvas = Canvas(preview(doc, n, 1200, 1550))
    area = QScrollArea()
    area.setWidget(canvas)
    layout.addWidget(area)
    row = QHBoxLayout()
    layout.addLayout(row)

    def undo():
        if canvas.boxes:
            canvas.boxes.pop()
        canvas.update()

    button(row, "Undo box", undo)
    button(row, "Cancel", dlg.reject)
    button(row, "Apply redactions", dlg.accept)
    dlg.resize(950, 760)
    if dlg.exec() and canvas.boxes:
        page = doc[n]
        sx, sy = page.rect.width / canvas.width(), page.rect.height / canvas.height()
        return [
            (b.x() * sx, b.y() * sy, (b.right() + 1) * sx, (b.bottom() + 1) * sy)
            for b in canvas.boxes
        ]


class Health(QDialog):
    def __init__(self, desk, doc):
        super().__init__(desk)
        self.export_requested = False
        self.doc = doc
        self.desk = desk
        self.setWindowTitle("Document Health")
        self.resize(690, 520)
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                "Current arrangement before export options   ·   Select a finding to review pages"
            )
        )
        self.results = QListWidget()
        layout.addWidget(self.results)
        progress = QProgressDialog("Checking pages…", "Cancel", 0, len(doc), self)
        progress.setWindowModality(Qt.WindowModal)

        def tick(i):
            progress.setValue(i)
            if progress.wasCanceled():
                raise InterruptedError

        try:
            self.issues = studio.findings(doc, tick)
        finally:
            progress.close()
        for label, rows in self.issues:
            self.results.addItem(
                label
                + ("   ·   " + ", ".join(str(n + 1) for n in rows) if rows else "")
            )
        if not self.issues:
            self.results.addItem("No issues found by these basic checks")
        self.note = QLabel(
            "Review reading order, headings, image descriptions and contrast manually. Blank, duplicate and contrast checks are estimates. This is not certification. Edit title and language or remove private data under Export → Document."
        )
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.validation = ""
        self.extra = QPlainTextEdit()
        self.extra.setReadOnly(True)
        self.extra.hide()
        layout.addWidget(self.extra)
        row = QHBoxLayout()
        layout.addLayout(row)
        button(row, "Review pages", self.review)
        button(row, "Text order", self.order)
        button(row, "OCR scans", self.ocr)
        button(row, "PDF/UA…", self.validate)
        button(row, "Save report", self.report)
        button(row, "Fix on export…", self.fix)
        button(row, "Close", self.accept)
        self.results.itemDoubleClicked.connect(self.review)

    def fix(self):
        self.export_requested = True
        self.accept()

    def order(self):
        n, ok = QInputDialog.getInt(
            self, "Text order", "Page number", 1, 1, len(self.doc)
        )
        if ok:
            self.extra.setPlainText(
                "Extracted text sequence, which may differ from screen reader order.\n\n"
                + self.doc[n - 1].get_text()
            )
            self.extra.show()

    def review(self):
        i = self.results.currentRow()
        if 0 <= i < len(self.issues) and self.issues[i][1]:
            self.desk.select_rows(self.issues[i][1])
            self.accept()
        else:
            QMessageBox.information(
                self, "Review", "Select a finding with page numbers first."
            )

    def ocr(self):
        for label, rows in self.issues:
            if label.startswith("No extractable"):
                self.desk.select_rows(rows)
                self.accept()
                self.desk.ocr()
                return
        QMessageBox.information(self, "OCR", "No scan candidates detected.")

    def validate(self):
        settings = QSettings("PDFolio", "PDFolio")
        path = shutil.which("verapdf") or settings.value("validator", "")
        if not path or not Path(path).is_file():
            path = QFileDialog.getOpenFileName(
                self, "Choose installed veraPDF command-line launcher"
            )[0]
            if not path:
                return
            settings.setValue("validator", path)
        profile, ok = QInputDialog.getItem(
            self,
            "veraPDF",
            "Machine checks on a temporary unencrypted copy",
            ["ua1", "ua2"],
            0,
            False,
        )
        if not ok:
            return
        try:
            self.validation = busy(lambda: studio.validate(self.doc, path, profile))
            self.extra.setPlainText(self.validation)
            self.extra.show()
        except Exception as error:
            QMessageBox.warning(self, "Validation failed", str(error))

    def report(self):
        path = QFileDialog.getSaveFileName(
            self, "Save report", "Health.txt", "Text (*.txt)"
        )[0]
        if not path:
            return
        try:
            if Path(path).resolve() in self.desk.docs:
                raise ValueError("Choose a new file.")
            Path(path).write_text(
                "\n".join(
                    [
                        "PDFolio · Document Health",
                        self.note.text(),
                        *(
                            self.results.item(i).text()
                            for i in range(self.results.count())
                        ),
                        self.validation,
                    ]
                ),
                encoding="utf8",
            )
        except Exception as error:
            QMessageBox.warning(self, "Report failed", str(error))


def sign_pdf(desk):
    executable = shutil.which("pyhanko")
    if not executable:
        executable = QFileDialog.getOpenFileName(
            desk, "Choose the installed pyHanko CLI executable"
        )[0]
        if not executable:
            return
    path = QFileDialog.getOpenFileName(
        desk,
        "Choose a finished PDF to sign (export edits first)",
        "",
        "PDF (*.pdf *.PDF)",
    )[0]
    if not path:
        return
    cert = QFileDialog.getOpenFileName(
        desk,
        "Signing certificate and private key",
        "",
        "PKCS#12 (*.p12 *.pfx *.P12 *.PFX)",
    )[0]
    if not cert:
        return
    source = Path(path)
    target = QFileDialog.getSaveFileName(
        desk,
        "Save a new signed copy",
        str(source.with_name(source.stem + "-signed.pdf")),
        "PDF (*.pdf)",
    )[0]
    if not target:
        return
    if Path(target).exists():
        QMessageBox.warning(
            desk, "File exists", "Choose a new name for the signed copy."
        )
        return
    password, ok = QInputDialog.getText(
        desk,
        "Sign PDF",
        f"Sign {source.name} with {Path(cert).name} using\n{executable}\nCertificate passphrase",
        QLineEdit.Password,
    )
    if not ok:
        return
    try:
        busy(lambda: studio.sign_copy(executable, source, Path(target), cert, password))
        QMessageBox.information(
            desk,
            "Signed copy created",
            "Check the signature and certificate trust in your PDF reader.",
        )
    except Exception as error:
        QMessageBox.warning(desk, "Cannot sign", str(error))
