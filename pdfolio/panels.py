import shutil
from collections import Counter
from pathlib import Path

import pymupdf as pdf
from PySide6.QtCore import QRect, QSettings, Qt, QTimer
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
    QListWidgetItem,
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
        QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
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


def page_navigation(layout, count, current=1):
    field = spin(1, count, current)
    field.setAccessibleName("Preview page")
    field.setObjectName("pageNumber")
    field.setButtonSymbols(QSpinBox.NoButtons)
    field.setAlignment(Qt.AlignCenter)
    field.setPrefix("Page ")
    field.setSuffix(f" of {count}")
    if count == 1:
        field.setReadOnly(True)
        field.setFocusPolicy(Qt.NoFocus)
        layout.addWidget(field)
        return field

    nav = QHBoxLayout()
    layout.addLayout(nav)
    previous = button(nav, "Previous", field.stepDown)
    nav.addWidget(field, 1)
    following = button(nav, "Next", field.stepUp)
    for control in (previous, following):
        control.setAutoDefault(False)
        control.setAccessibleName(control.text() + " page")

    def update(number):
        previous.setEnabled(number > 1)
        following.setEnabled(number < count)

    field.valueChanged.connect(update)
    update(field.value())
    return field


def busy(fn):
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        return fn()
    finally:
        QApplication.restoreOverrideCursor()


# Label, dpi, JPEG quality and adaptive mode. A dpi of None means the panel's own fields.
PRESETS = {
    "original": ("Original quality", 0, 85, ""),
    "balanced": ("Balanced · 150 dpi", 150, 80, ""),
    "compact": ("Small · 96 dpi", 96, 60, ""),
    "custom": ("Custom", None, None, ""),
    "size": ("Fit to file size", 0, 85, ""),
    "small": ("Adaptive · smallest", 0, 85, "small"),
    "quality": ("Adaptive · balanced", 0, 85, "balance"),
    "high": ("Adaptive · highest fidelity", 0, 85, "high"),
}
# In the order of the cleanup checkboxes, which is also the order of studio.Options.
CLEANUP = ("metadata", "annotations", "attachments", "scripts")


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

        self.pages = {}

        def tab(name):
            panel = self.pages[name] = QWidget()
            tabs.addTab(panel, name)
            form = QFormLayout(panel)
            form.setVerticalSpacing(12)
            return form

        quality = tab("Quality")
        self.preset = QComboBox()
        self.preset.addItems([label for label, *_ in PRESETS.values()])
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
        quality.addRow(QLabel("Compression can soften images. Fit tries down to 72 dpi."))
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
            QLabel("Cleanup is not redaction. Inspect forms and visible content separately.")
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
            warnings.append("Protected input. Set a new password to protect your export.")
            self.show_tab("Password")
        note = QLabel(" ".join(warnings))
        note.setWordWrap(True)
        root.addWidget(note)
        row = QHBoxLayout()
        root.addLayout(row)
        button(row, "Preview & size", self.inspect)
        row.addStretch()
        button(row, "Cancel", self.reject)
        button(row, "Continue…", self.finish).setObjectName("primary")

    def show_tab(self, name):
        self.tabs.setCurrentWidget(self.pages[name])

    def choose(self, preset):
        self.preset.setCurrentIndex(list(PRESETS).index(preset))

    def chosen(self):
        return list(PRESETS)[self.preset.currentIndex()]

    def request(self, settings=(), title=None, target=None):
        """Pre-fill the panel for a named request; the user still reviews and confirms it."""
        if title:
            self.title.setText(title)
            self.title.setModified(True)
        if target:
            self.choose("size")
            self.limit.setValue(target)
        for name in settings:
            if name == "password":
                self.show_tab("Password")
            elif name in CLEANUP:
                self.show_tab("Document")
                self.clean[CLEANUP.index(name)].setChecked(True)
            elif name == "numbers":
                self.numbers.setChecked(True)
            elif name == "document":
                self.show_tab("Document")
            elif name == "size":
                QTimer.singleShot(0, self.inspect)
            elif name in PRESETS:
                self.choose(name)

    def update_fields(self):
        preset = self.chosen()
        for field, show in [
            (self.dpi, preset == "custom"),
            (self.q, preset == "custom"),
            (self.limit, preset == "size"),
        ]:
            field.parentWidget().layout().setRowVisible(field, show)

    def options(self):
        if self.password.text() != self.confirm.text():
            raise ValueError("Passwords do not match.")
        if len(self.password.text().encode()) > 40:
            raise ValueError("Maximum password length is 40 UTF-8 bytes.")
        preset = self.chosen()
        _, dpi, q, adaptive = PRESETS[preset]
        if dpi is None:
            dpi, q = self.dpi.value(), self.q.value()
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
            self.limit.value() * 1000000 if preset == "size" else 0,
            adaptive,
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
                i, ok = QInputDialog.getInt(self, "Preview", "Part", 1, 1, len(self.groups))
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
                baseline = len(busy(lambda: studio.render(self.desk.docs, group, studio.Options())))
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
            rect = QRect(self.start, e.position().toPoint()).normalized().intersected(self.rect())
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
            painter.fillRect(QRect(self.start, self.current).normalized(), QColor(0, 0, 0, 160))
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


def health_group(label):
    if any(
        word in label.lower()
        for word in (
            "author",
            "embedded",
            "javascript",
            "annotation",
            "attached",
            "signature",
            "privacy",
            "hidden",
            "invisible",
            "crop",
            "layers",
            "external",
            "revision",
        )
    ):
        return "Privacy"
    if label.startswith(
        (
            "Possibly blank",
            "Visual match",
            "High-resolution",
            "Possible skew",
            "Possible two-page",
        )
    ):
        return "Pages"
    return "Accessibility"


def health_advice(label):
    for phrase, tip in [
        (
            "title",
            "Choose Fix accessibility and enter a meaningful title. Screen readers can use it to identify the file.",
        ),
        (
            "language",
            "Choose Fix accessibility and set a language such as en-GB so speech software can choose the right pronunciation.",
        ),
        (
            "tag tree",
            "The PDF has no detected structure tree. Choose Fix accessibility to add semantic tags to supported layouts. For complex pages, tag the source document.",
        ),
        (
            "heading",
            "Use Fix accessibility to assign heading levels. Start with Heading 1 and avoid skipping levels. Some short documents need no headings.",
        ),
        (
            "image",
            "Check that informative images have a useful text alternative and decorative images are marked as artifacts.",
        ),
        (
            "figure",
            "Choose Fix accessibility and add a description for each meaningful figure.",
        ),
        (
            "extractable",
            "Run OCR on these pages to add searchable text. Proofread the result, then check the reading order.",
        ),
        (
            "contrast",
            "Check the real background and text colour. The estimate assumes a light background.",
        ),
        (
            "small type",
            "Enlarge small text in the source document and review at normal zoom.",
        ),
        (
            "table",
            "Check column and row headers and their associations in a tag editor.",
        ),
        (
            "list",
            "Confirm that list items are tagged as a list in the source document.",
        ),
        (
            "order",
            "Inspect the visual reading sequence in Assist → Accessibility and compare it with the tagged content.",
        ),
        (
            "signature",
            "Saving an edited PDF can invalidate existing signatures. Keep the signed original.",
        ),
    ]:
        if phrase in label.lower():
            return tip
    return {
        "Privacy": "Inspect the content before sharing. Review cleanup options under Export → Document and verify the saved copy.",
        "Pages": "Check the page preview before removing or changing any content.",
        "Accessibility": "Review this item in the original document and verify the exported PDF with assistive technology.",
    }[health_group(label)]


class Health(QDialog):
    def __init__(self, desk, doc, category="All", report=None, saved_copy=None):
        super().__init__(desk)
        self.selected_pages = False
        self.export_requested = False
        self.doc = doc
        self.desk = desk
        self.setWindowTitle("PDFolio · Document health")
        self.resize(890, 590)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        heading = QLabel("Rechecked saved copy" if saved_copy else "Document health")
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)
        self.note = QLabel(
            "Review the current arrangement before export. These checks cannot certify accessibility or privacy."
        )
        if saved_copy:
            self.note.setTextFormat(Qt.PlainText)
            self.note.setText(
                f"{saved_copy}\nReview the remaining findings and confirm reading order and descriptions manually."
            )
        self.note.setWordWrap(True)
        self.note.setObjectName("hint")
        layout.addWidget(self.note)
        progress = QProgressDialog("Checking pages…", "Cancel", 0, len(doc), self)
        progress.setWindowModality(Qt.WindowModal)

        def tick(i):
            progress.setValue(i)
            if progress.wasCanceled():
                raise InterruptedError

        try:
            self.issues = studio.findings(doc, tick)
            from pdfolio import intelligence

            if report is None:
                report = {
                    "tags": intelligence.tag_checks(doc),
                    "pages": [{"blocks": intelligence.layout(page)} for page in doc],
                }
            self.tag_plan = None
            described = Counter()
            if doc.xref_get_key(doc.pdf_catalog(), "StructTreeRoot")[0] != "null":
                from pdfolio import accessibility

                self.tag_plan = accessibility.inspect(doc)
                described.update(
                    (t.page, t.box)
                    for t in self.tag_plan.tags + self.tag_plan.decorative
                    if t.role == "Figure" and t.box
                )
                gaps = list(accessibility.heading_gaps(self.tag_plan))
                if gaps:
                    self.issues.append(
                        (
                            "Skipped heading level in structure",
                            sorted({t.page for t in gaps if t.page is not None}),
                        )
                    )
            extra = {}
            for i, page in enumerate(report["pages"]):
                for block in page["blocks"]:
                    for message in block["issues"]:
                        if message == "Review image description":
                            key = (i, tuple(block["box"]))
                            if described[key]:
                                described[key] -= 1
                                continue
                        if (
                            message == "Check heading level jump"
                            and self.tag_plan
                            and self.tag_plan.tags
                        ):
                            continue
                        extra.setdefault(message, set()).add(i)
            self.issues.extend((label, sorted(rows)) for label, rows in extra.items())
            self.issues.extend(
                (label, [])
                for label in report["tags"]
                if not label.startswith("Figure without direct")
            )
        finally:
            progress.close()
        toolbar = QHBoxLayout()
        self.filter = QComboBox()
        self.filter.setAccessibleName("Filter findings")
        self.filter.addItems(["All", "Accessibility", "Privacy", "Pages"])
        self.filter.setCurrentText(category)
        toolbar.addWidget(self.filter)
        self.count = QLabel()
        toolbar.addWidget(self.count)
        toolbar.addStretch()
        button(toolbar, "Save report…", self.report)
        button(toolbar, "Validate PDF/UA…", self.validate)
        layout.addLayout(toolbar)
        body = QHBoxLayout()
        layout.addLayout(body, 1)
        self.results = QListWidget()
        self.results.setAccessibleName("Findings")
        self.results.setWordWrap(True)
        body.addWidget(self.results, 5)
        details = QVBoxLayout()
        body.addLayout(details, 4)
        self.detail = QLabel()
        self.detail.setWordWrap(True)
        self.detail.setObjectName("detail")
        self.detail.setTextFormat(Qt.PlainText)
        details.addWidget(self.detail)
        self.location = QLabel()
        self.location.setWordWrap(True)
        details.addWidget(self.location)
        self.image = QLabel()
        self.image.setAlignment(Qt.AlignCenter)
        details.addWidget(self.image, 1)
        self.page = page_navigation(details, len(doc))
        self.page.valueChanged.connect(self.show_page)
        self.review_btn = button(details, "Select affected pages", self.review)
        self.ocr_btn = button(details, "Run OCR on affected scans…", self.ocr)
        self.ocr_btn.setVisible(any(label.startswith("No extractable") for label, _ in self.issues))
        self.validation = ""
        self.extra = QPlainTextEdit()
        self.extra.setReadOnly(True)
        self.extra.hide()
        layout.addWidget(self.extra)
        row = QHBoxLayout()
        layout.addLayout(row)
        button(row, "Read page text", self.order)
        row.addStretch()
        button(row, "Close", self.accept)
        if saved_copy:
            self.review_btn.hide()
            self.ocr_btn.hide()
        else:
            button(row, "Edit export properties…", self.fix)
            self.results.itemDoubleClicked.connect(self.review)
        button(row, "Fix accessibility…", self.repair).setObjectName("primary")
        self.results.currentRowChanged.connect(self.focus_issue)
        self.filter.currentTextChanged.connect(self.populate)
        self.populate()

    def repair(self):
        from pdfolio.repair_ui import RepairDialog

        saved = None
        try:
            editor = RepairDialog(self)
            if editor.exec() and editor.saved:
                saved, password = editor.saved
                with pdf.open(saved) as copy:
                    if copy.needs_pass and not copy.authenticate(password):
                        raise ValueError("Unable to reopen the protected copy.")
                    report = Health(self.desk, copy, "Accessibility", saved_copy=saved)
                    self.hide()
                    report.exec()
                    report.deleteLater()
                self.accept()
            editor.deleteLater()
        except InterruptedError:
            if saved:
                QMessageBox.information(self, "Recheck cancelled", f"Saved {saved}")
        except Exception as error:
            QMessageBox.warning(
                self,
                "Could not recheck saved copy" if saved else "Accessibility editor",
                str(error),
            )

    def populate(self):
        self.results.clear()
        for i, (label, rows) in enumerate(self.issues):
            category = health_group(label)
            if self.filter.currentText() not in ("All", category):
                continue
            item = QListWidgetItem(
                label
                + "\n"
                + category
                + "    ·    "
                + (
                    f"{len(rows)} affected pages"
                    if len(rows) > 1
                    else f"Page {rows[0] + 1}"
                    if rows
                    else "Document-wide"
                )
            )
            item.setData(Qt.UserRole, i)
            self.results.addItem(item)
        count = self.results.count()
        self.count.setText(f"{count} findings" if count != 1 else "1 finding")
        if count:
            self.results.setCurrentRow(0)
        else:
            self.focus_issue()

    def current_issue(self):
        item = self.results.currentItem()
        return self.issues[item.data(Qt.UserRole)] if item else ("", [])

    def focus_issue(self):
        label, rows = self.current_issue()
        self.detail.setText(
            health_advice(label)
            if label
            else "No findings in this category. Check reading order and image descriptions manually."
        )
        self.location.setText(
            "Pages " + ", ".join(str(n + 1) for n in rows[:12]) + ("…" if len(rows) > 12 else "")
            if rows
            else ""
        )
        self.review_btn.setEnabled(bool(rows))
        self.page.setValue(rows[0] + 1 if rows else 1)
        self.show_page()

    def show_page(self):
        self.image.setPixmap(preview(self.doc, self.page.value() - 1, 260, 170))

    def fix(self):
        self.export_requested = True
        self.accept()

    def order(self):
        self.extra.setPlainText(
            "Extracted sequence, which may differ from screen reader order.\n"
            + self.doc[self.page.value() - 1].get_text()
        )
        self.extra.show()

    def review(self):
        _, rows = self.current_issue()
        if rows:
            self.selected_pages = True
            self.desk.select_rows(rows)
            self.accept()

    def ocr(self):
        for label, rows in self.issues:
            if label.startswith("No extractable"):
                self.selected_pages = True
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
        path = QFileDialog.getSaveFileName(self, "Save report", "Health.txt", "Text (*.txt)")[0]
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
                            f"{health_group(label)} · {label}  "
                            + (", ".join(str(n + 1) for n in rows) if rows else "Document")
                            + "\n"
                            + health_advice(label)
                            for label, rows in self.issues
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
        QMessageBox.warning(desk, "File exists", "Choose a new name for the signed copy.")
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
