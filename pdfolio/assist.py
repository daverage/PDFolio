"""Native, offline Assist workspace and project tools."""

import multiprocessing as mp
import re
from pathlib import Path

import pymupdf as pdf
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QProgressDialog,
    QSlider,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from pdfolio import commands, intelligence, recipes, studio, vision
from pdfolio.panels import Health, busy, button, preview, sign_pdf, spin


def guard(parent, fn):
    try:
        return fn()
    except InterruptedError:
        return
    except Exception as e:
        QMessageBox.warning(parent, "PDFolio", str(e))


def project(desk, save):
    if save:
        path = QFileDialog.getSaveFileName(
            desk,
            "Save project · keep original files",
            "Project.folio",
            "PDFolio project (*.folio)",
        )[0]
        if path:
            guard(
                desk,
                lambda: recipes.save(
                    desk, path if path.lower().endswith(".folio") else path + ".folio"
                ),
            )
    else:
        path = QFileDialog.getOpenFileName(
            desk,
            "Open project after adding its originals",
            "",
            "PDFolio project (*.folio)",
        )[0]
        if path:
            guard(desk, lambda: busy(lambda: recipes.load(desk, path)))


def one(desk):
    if len(desk.rows()) != 1:
        raise ValueError("Select one page first.")
    return next(iter(desk.rows()))


def steps(desk):
    def edit():
        i = one(desk)
        base, ops = recipes.recipe(desk, desk.pages[i])
        if not ops:
            raise ValueError("No recorded steps on this page.")
        if any(kind == "Redacted" for kind, value in ops):
            raise ValueError(
                "Steps on redacted pages are locked to protect box positions. Use Undo to revisit a recent redaction."
            )
        dlg = QDialog(desk)
        dlg.setWindowTitle("Edit steps")
        layout = QVBoxLayout(dlg)
        layout.addWidget(
            QLabel(
                "Drag to reorder. Uncheck to remove. Check crops and OCR after changes."
            )
        )
        items = QListWidget()
        items.setDragDropMode(QAbstractItemView.InternalMove)
        layout.addWidget(items)
        for j, (kind, value) in enumerate(ops):
            item = QListWidgetItem(f"{kind}   ·   {value}")
            item.setData(Qt.UserRole, j)
            item.setCheckState(Qt.Checked)
            items.addItem(item)
        button(layout, "Reapply from original", dlg.accept)
        if dlg.exec():
            chosen = [
                ops[items.item(j).data(Qt.UserRole)]
                for j in range(items.count())
                if items.item(j).checkState() == Qt.Checked
            ]
            pages = desk.pages.copy()
            pages[i] = busy(lambda: recipes.replay(desk, base, chosen))
            desk.change(pages, {i})

    guard(desk, edit)


def pixmap(rgb):
    h, w = rgb.shape[:2]
    return QPixmap.fromImage(
        QImage(rgb.tobytes(), w, h, 3 * w, QImage.Format_RGB888).copy()
    )


def split_spreads(desk, rows, fraction):
    pages = []
    for i, key in enumerate(desk.pages):
        if i not in rows:
            pages.append(key)
        else:
            for rect in [[0, 0, fraction, 1], [fraction, 0, 1, 1]]:
                pages.append(recipes.step(desk, key, ("Crop", rect)))
    desk.change(pages)


def scans(desk, choice="restore"):
    def show():
        rows = desk.rows()
        key = desk.pages[min(rows)]
        page = desk.docs[key[0]][key[1]]
        rgb = vision.pixels(page, 750)
        dlg = QDialog(desk)
        dlg.setWindowTitle("Restore scans")
        root = QVBoxLayout(dlg)
        root.addWidget(
            QLabel(
                f"Preview of page {min(rows) + 1}   ·   Changes affect {len(rows)} selected page(s)"
            )
        )
        row = QHBoxLayout()
        root.addLayout(row)
        controls = QVBoxLayout()
        row.addLayout(controls)
        mode = QComboBox()
        mode.addItems(["Restore scans", "Crop margins", "Split book spread"])
        controls.addWidget(mode)
        boxes = {}
        for name, label in [
            ("deskew", "Straighten"),
            ("borders", "Clear dark borders"),
            ("shadows", "Even out paper and shadows"),
            ("contrast", "Increase contrast"),
            ("noise", "Remove speckles"),
            ("mono", "Black and white"),
            ("a4", "Fit A4 paper"),
        ]:
            boxes[name] = QCheckBox(label)
            controls.addWidget(boxes[name])
        boxes.get(choice, boxes["deskew"]).setChecked(True)
        mode.setCurrentIndex({"crop": 1, "spread": 2}.get(choice, 0))
        margins = []
        for title in ["Left", "Top", "Right", "Bottom"]:
            field = spin(0, 45, 4)
            field.setPrefix(title + "   ")
            field.setSuffix("%")
            controls.addWidget(field)
            margins.append(field)
        split = spin(20, 80, round(100 * (vision.gutter(rgb) or 0.5)))
        split.setPrefix("Spine   ")
        split.setSuffix("%")
        controls.addWidget(split)
        controls.addStretch()
        image = QLabel()
        image.setFixedSize(520, 510)
        image.setAlignment(Qt.AlignCenter)
        row.addWidget(image)
        slider = QSlider(Qt.Horizontal)
        slider.setRange(0, 100)
        slider.setValue(50)
        root.addWidget(slider)
        helptext = QLabel()
        root.addWidget(helptext)

        def choices():
            return [k for k, v in boxes.items() if v.isChecked()]

        def crop():
            a, b, c, d = [f.value() / 100 for f in margins]
            return [a, b, 1 - c, 1 - d]

        def update():
            index = mode.currentIndex()
            for field in boxes.values():
                field.setVisible(index == 0)
            for field in margins:
                field.setVisible(index == 1)
            split.setVisible(index == 2)
            slider.setVisible(index == 0)
            pix = pixmap(rgb).scaled(
                image.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            w, h = pix.width(), pix.height()
            painter = QPainter(pix)
            painter.setPen(QPen(QColor("#009e8f"), 3))
            if index == 0:
                processed = pixmap(vision.restore(rgb, choices()))
                x = int(slider.value() * w / 100)
                painter.save()
                painter.setClipRect(x, 0, w - x, h)
                painter.drawPixmap(0, 0, w, h, processed)
                painter.restore()
                painter.drawLine(x, 0, x, h)
                helptext.setText(
                    "Before  ←   Drag to compare   →  After. Approximate preview. Restoration flattens to 200 dpi. Run OCR afterwards."
                )
            else:
                if index == 1:
                    a, b, c, d = crop()
                    painter.drawRect(QRectF(a * w, b * h, (c - a) * w, (d - b) * h))
                else:
                    x = int(split.value() * w / 100)
                    painter.drawLine(x, 0, x, h)
                helptext.setText(
                    "Crops and book splits only hide content outside the box. Never use them for redaction."
                )
            painter.end()
            image.setPixmap(pix)

        mode.currentIndexChanged.connect(update)
        for field in boxes.values():
            field.toggled.connect(update)
        for field in margins + [slider, split]:
            field.valueChanged.connect(update)
        update()
        button(root, "Apply to selection", dlg.accept)
        if dlg.exec():
            if mode.currentIndex() == 0 and choices():
                desk.transform("Restored", choices())
            elif mode.currentIndex() == 1:
                desk.transform("Crop", crop())
            elif mode.currentIndex() == 2:
                split_spreads(desk, rows, split.value() / 100)

    guard(desk, show)


def worker(pipe, data, mode):
    try:
        with pdf.open(stream=data) as doc:

            def tick(i):
                pipe.send(("tick", i))

            if mode == "analyse":
                result = intelligence.analyse(doc, tick)
            else:
                result = {}
                for i, page in enumerate(doc):
                    tick(i)
                    rotation = vision.orientation(vision.pixels(page, 1000))
                    if rotation:
                        result[i] = rotation
            pipe.send(("done", result))
    except Exception as error:
        pipe.send(("error", str(error)))
    finally:
        pipe.close()


def background(parent, doc, mode="analyse"):
    # MuPDF must not be shared between concurrent threads.
    ctx = mp.get_context("spawn")
    receive, send = ctx.Pipe(duplex=False)
    proc = ctx.Process(
        target=worker,
        args=(send, doc.tobytes(encryption=pdf.PDF_ENCRYPT_NONE), mode),
        daemon=True,
    )
    progress = QProgressDialog(
        "Analysing locally…"
        if mode == "analyse"
        else "Checking orientation with English OCR…",
        "Cancel",
        0,
        len(doc),
        parent,
    )
    progress.setMinimumDuration(0)
    progress.setAutoClose(False)
    progress.canceled.connect(progress.reject)
    result = []
    timer = QTimer(progress)

    def check():
        if result:
            return
        while receive.poll():
            try:
                kind, value = receive.recv()
            except EOFError:
                result.append(("error", "Local worker stopped unexpectedly."))
                progress.accept()
                return
            if kind == "tick":
                progress.setValue(value)
            else:
                result.append((kind, value))
                progress.accept()
                return

    proc.start()
    send.close()
    timer.timeout.connect(check)
    timer.start(45)
    try:
        progress.exec()
        if not result:
            raise InterruptedError
        kind, value = result[0]
        if kind == "error":
            raise ValueError(value)
        return value
    finally:
        timer.stop()
        if proc.is_alive():
            proc.terminate()
        proc.join()
        receive.close()


def launch(desk):
    def show():
        with busy(lambda: studio.compose(desk.docs, desk.pages)) as doc:
            report = background(desk, doc)
            for source in dict.fromkeys(k for k, n in desk.pages):
                if desk.docs[source].version_count > 1:
                    report["privacy"].append("Earlier revisions in " + source.name)
            dlg = Assistant(desk, doc, report)
            dlg.exec()

    guard(desk, show)


def clean_name(text):
    return re.sub(r"[^\w .-]", "", text).strip(" .")[:75] or "Document"


def confirm(parent, text):
    return (
        QMessageBox.question(
            parent,
            "Review proposed changes",
            text + "\n\nApply to the workspace?",
            QMessageBox.Yes | QMessageBox.Cancel,
            QMessageBox.Cancel,
        )
        == QMessageBox.Yes
    )


class Assistant(QDialog):
    def __init__(self, desk, doc, report):
        super().__init__(desk)
        self.desk, self.doc, self.report = desk, doc, report
        self.pages = report["pages"]
        self.setWindowTitle("PDFolio Assist   ·   Local engine")
        self.resize(1030, 715)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(10)
        heading = QLabel("Assist")
        heading.setObjectName("sectionTitle")
        root.addWidget(heading)
        command = QHBoxLayout()
        root.addLayout(command)
        self.input = QLineEdit()
        self.input.setObjectName("request")
        self.input.setAccessibleName("Request a PDF tool")
        self.input.setClearButtonEnabled(True)
        self.input.setMaxLength(500)
        self.input.returnPressed.connect(lambda: self.safe(self.plan))
        self.input.setPlaceholderText(
            "Try “check for accessibility issues” or “rotate pages 2–4 left”"
        )
        command.addWidget(self.input)
        button(command, "Run request", lambda: self.safe(self.plan)).setObjectName(
            "primary"
        )
        button(command, "Browse tools…", lambda: self.tools(self.input.text()))
        self.feedback = QLabel()
        self.feedback.setObjectName("detail")
        self.feedback.setWordWrap(True)
        self.feedback.setTextFormat(Qt.PlainText)
        root.addWidget(self.feedback)
        self.feedback.hide()
        self.input.textChanged.connect(self.feedback.hide)
        if self.desk.rows():
            root.addWidget(
                QLabel(
                    f"{len(self.desk.rows())} selected   ·   Name specific pages to override the selection. Edits are reviewed before applying."
                )
            )
        else:
            root.addWidget(
                QLabel(
                    "Local processing   ·   Give page numbers or use the displayed page. Review edits before applying."
                )
            )
        body = QHBoxLayout()
        root.addLayout(body, 1)
        left = QVBoxLayout()
        body.addLayout(left)
        nav = QHBoxLayout()
        left.addLayout(nav)
        button(nav, "Previous", lambda: self.index.stepDown())
        self.index = spin(1, len(doc), min(desk.rows() or {0}) + 1)
        self.index.setPrefix("Page ")
        self.index.setSuffix(f" / {len(doc)}")
        nav.addWidget(self.index)
        button(nav, "Next", lambda: self.index.stepUp())
        self.image = QLabel()
        self.image.setMinimumSize(280, 310)
        self.image.setAccessibleName("Current page preview")
        self.image.setAlignment(Qt.AlignCenter)
        self.image.setAlignment(Qt.AlignCenter)
        left.addWidget(self.image, 1)
        self.overlay = QCheckBox("Highlight findings on page")
        self.overlay.setChecked(True)
        left.addWidget(self.overlay)
        self.tabs = QTabWidget()
        body.addWidget(self.tabs, 1)

        def tab(name):
            widget = QWidget()
            self.tabs.addTab(widget, name)
            return QVBoxLayout(widget)

        def note(layout, text):
            label = QLabel(text)
            label.setTextFormat(Qt.PlainText)
            label.setWordWrap(True)
            layout.addWidget(label)

        def action(layout, title, fn):
            b = button(layout, title, lambda: self.safe(fn))
            b.setAutoDefault(False)

        review = tab("Review")
        note(
            review,
            "Check suggested changes before applying. Similar pages can contain different amounts or signatures.",
        )
        self.actions = QListWidget()
        self.actions.setWordWrap(True)
        review.addWidget(self.actions)
        for n, p in enumerate(self.pages):
            for issue in p["issues"]:
                op = None
                if issue.startswith(("Possibly blank", "Visual match")):
                    op = ("remove", None)
                if issue.startswith("Possible skew"):
                    op = ("Restored", ["deskew"])
                self.add_issue(n, issue, op)
        if not self.actions.count():
            self.actions.addItem("No page issues detected")
        self.actions.currentItemChanged.connect(lambda item: self.goto(item))
        action(review, "Check page orientation…", self.orient)
        action(review, "Apply checked fixes", self.fix)
        action(review, "Restore or split displayed scan…", self.restore)
        action(review, "Compare with another PDF…", self.compare)
        action(review, "Optimise document…", self.optimise)
        access = tab("Accessibility")
        action(access, "Check for accessibility issues…", self.show_health)
        action(access, "Fix accessibility…", lambda: self.show_health(action="repair"))
        self.access_note = QLabel()
        self.access_note.setObjectName("detail")
        self.access_note.setWordWrap(True)
        access.addWidget(self.access_note)
        note(
            access,
            "Estimated visual order, not screen-reader output. Select a block to locate it. Confirm tags, contrast and descriptions manually.",
        )
        self.order = QListWidget()
        self.order.setWordWrap(True)
        self.order.setAccessibleName("Suggested reading sequence")
        access.addWidget(self.order)
        self.order.currentRowChanged.connect(self.draw)
        note(
            access,
            "\n".join(report["tags"][:6])
            or "No further structural hints. See Document Health for tag checks.",
        )
        action(access, "Read extracted sequence", self.read)
        private = tab("Privacy")
        note(
            private, "\n".join(report["privacy"]) or "No document-level flags detected."
        )
        note(
            private,
            "Text patterns only. OCR scans first. Check each suggested box. Redaction flattens affected pages. Review other copies, layers and metadata separately.",
        )
        self.hits = QListWidget()
        private.addWidget(self.hits)
        for i, p in enumerate(self.pages):
            for label, box in p["hits"]:
                item = QListWidgetItem(f"{i + 1}   ·   {label}")
                item.setData(Qt.UserRole, (i, box))
                item.setCheckState(Qt.Unchecked)
                self.hits.addItem(item)
        self.hits.currentItemChanged.connect(lambda item: self.goto(item))
        if not self.hits.count():
            self.hits.addItem("No matching text patterns")
        action(private, "Redact checked regions…", self.redact)
        action(private, "Clean a copy on export…", self.clean)
        action(private, "Verify a saved PDF…", self.verify)
        sections = tab("Sections")
        note(
            sections,
            "Check section starts. Double-click a title to rename it. Names are suggested from headings and keywords.",
        )
        self.sections = QListWidget()
        self.sections.setAlternatingRowColors(True)
        sections.addWidget(self.sections)
        for i, p in enumerate(self.pages):
            title = p["title"] or p["category"]
            item = QListWidgetItem(title[:90])
            item.setToolTip(f"Page {i + 1} · {p['category']}")
            item.setData(Qt.UserRole, 1)
            item.setFlags(item.flags() | Qt.ItemIsEditable)
            item.setCheckState(Qt.Checked if p["boundary"] else Qt.Unchecked)
            self.sections.addItem(item)
        self.sections.currentRowChanged.connect(
            lambda row: self.index.setValue(row + 1)
        )
        action(sections, "Use heading suggestions", self.headings)
        action(sections, "Create bookmarks…", self.bookmarks)
        action(sections, "Split and name PDFs…", self.split)
        summary = tab("Summary")
        text = QPlainTextEdit()
        text.setReadOnly(True)
        parts = [
            "Suggested title",
            self.pages[0]["title"] or "Untitled",
            "Keywords",
            ", ".join(report["keywords"]) or "No readable text. Try OCR.",
            "Extracted sentences",
        ]
        parts.extend(f"Page {n + 1}   ·   {s}" for n, s in report["summary"])
        parts += ["Repeated headers or footers", *report["repeating"][:20]]
        text.setPlainText("\n\n".join(parts))
        summary.addWidget(text)
        action(summary, "Use suggested title on export…", self.title_export)
        action(summary, "Save local analysis…", self.report_file)
        self.section_notice = QLabel()
        sections.insertWidget(1, self.section_notice)
        self.index.valueChanged.connect(self.refresh)
        self.tabs.currentChanged.connect(self.draw)
        self.tabs.currentChanged.connect(lambda i: self.overlay.setVisible(i in (1, 2)))
        self.overlay.hide()
        self.input.setFocus()
        self.overlay.toggled.connect(self.draw)
        from PySide6.QtWidgets import QPushButton

        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
        self.refresh()

    def safe(self, fn):
        guard(self, fn)

    def goto(self, item):
        if item and item.data(Qt.UserRole):
            self.index.setValue(item.data(Qt.UserRole)[0] + 1)
            self.draw()

    def add_issue(self, n, issue, op):
        item = QListWidgetItem(
            f"{n + 1}   ·   {issue}"
            + (
                "   → Remove"
                if op and op[0] == "remove"
                else "   → Flatten and straighten"
                if op and op[0] == "Restored"
                else ""
            )
        )
        item.setData(Qt.UserRole, (n, op))
        if op:
            item.setCheckState(Qt.Unchecked)
        self.actions.addItem(item)

    def refresh(self):
        self.section_notice.setText(
            f"Page {self.index.value()}   ·   {self.pages[self.index.value() - 1]['category']}"
        )
        page = self.pages[self.index.value() - 1]
        flags = sum(bool(b["issues"]) for b in page["blocks"])
        self.access_note.setText(
            f"Page {self.index.value()}   ·   {len(page['blocks'])} blocks   ·   {flags} to review"
            if page["blocks"]
            else "No readable blocks found. Try OCR on scans."
        )
        self.order.clear()
        for j, b in enumerate(self.pages[self.index.value() - 1]["blocks"], 1):
            level = f"H{b['level']}  " if b["level"] else ""
            self.order.addItem(
                f"{j}   {level}{b['text'][:140]}"
                + ("   ·   " + " · ".join(b["issues"]) if b["issues"] else "")
            )
        self.draw()

    def draw(self):
        n = self.index.value() - 1
        page = self.doc[n]
        pix = preview(
            self.doc,
            n,
            min(415, max(280, self.width() - 615)),
            min(490, max(280, self.height() - 255)),
        )
        if self.overlay.isChecked() and self.tabs.currentIndex() in (1, 2):
            painter = QPainter(pix)
            sx, sy = pix.width() / page.rect.width, pix.height() / page.rect.height
            private = self.tabs.currentIndex() == 2
            blocks = (
                self.pages[n]["hits"]
                if private
                else [(b["issues"], b["box"]) for b in self.pages[n]["blocks"]]
            )
            for j, (issues, box) in enumerate(blocks):
                x, y, r, b = box
                rect = QRectF(x * sx, y * sy, (r - x) * sx, (b - y) * sy)
                active = (
                    (j == self.order.currentRow())
                    if not private
                    else bool(
                        self.hits.currentItem()
                        and self.hits.currentItem().data(Qt.UserRole)
                        and tuple(self.hits.currentItem().data(Qt.UserRole)[1])
                        == tuple(box)
                    )
                )
                color = QColor(
                    "#075cd6" if active else "#b34318" if issues else "#08786e"
                )
                painter.setPen(QPen(color, 3 if active else 1))
                painter.drawRect(rect)
                if active:
                    painter.fillRect(rect, QColor(60, 120, 255, 65))
                painter.fillRect(QRectF(max(0, x * sx - 20), y * sy, 20, 15), color)
                painter.setPen(Qt.white)
                painter.drawText(int(max(0, x * sx - 19)), int(y * sy + 12), str(j + 1))
            painter.end()
        self.image.setPixmap(pix)

    def read(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Extracted text in PDF content order")
        text = QPlainTextEdit(self.pages[self.index.value() - 1]["text"])
        text.setReadOnly(True)
        QVBoxLayout(dlg).addWidget(text)
        dlg.resize(540, 560)
        dlg.exec()

    def checked(self, widget):
        for i in range(widget.count()):
            item = widget.item(i)
            if item.checkState() == Qt.Checked:
                yield item.data(Qt.UserRole)

    def orient(self):
        rotations = background(self, self.doc, "orientation")
        for i, angle in rotations.items():
            self.add_issue(i, f"Rotate {angle}° clockwise", ("Rotated", angle))
        if not rotations:
            QMessageBox.information(
                self,
                "Orientation",
                "No confident rotation suggestions. Check manually.",
            )
        self.actions.scrollToBottom()

    def fix(self):
        edits = {}
        remove = set()
        for n, op in self.checked(self.actions):
            if op[0] == "remove":
                remove.add(n)
            elif op not in edits.setdefault(n, []):
                edits[n].append(op)
        self.apply(edits, remove)

    def apply(self, edits, remove=(), reverse=False, target=None, settings=()):
        if len(remove) == len(self.pages):
            raise ValueError("Keep at least one page.")
        lines = []
        if remove:
            lines.append(
                "Remove pages " + ", ".join(str(i + 1) for i in sorted(remove))
            )
        for i, ops in edits.items():
            if i in remove:
                continue
            lines.append(
                f"Page {i + 1}: "
                + ", ".join(
                    k + (" (flatten)" if k in ("Restored", "Redacted") else f" {v}")
                    for k, v in ops
                )
            )
        if reverse:
            lines.append("Reverse the resulting order")
        if target:
            lines.append(f"Open export with a {target} MB target")
        if settings:
            lines.append(
                "Review export settings · "
                + ", ".join(commands.EXAMPLES[k] for k in settings)
            )
        if not lines:
            raise ValueError("No changes selected or suggested.")
        if not confirm(self, "\n".join(lines)):
            return

        def run():
            pages = [
                recipes.replay(self.desk, key, edits.get(i, []))
                for i, key in enumerate(self.desk.pages)
                if i not in remove
            ]
            if reverse:
                pages.reverse()
            if pages != self.desk.pages:
                self.desk.change(pages)

        busy(run)
        self.accept()
        if target or settings:
            self.desk.save("all", target=target, settings=settings)

    def restore(self):
        self.desk.select_rows([self.index.value() - 1])
        self.accept()
        scans(self.desk)

    def optimise(self):
        self.accept()
        self.desk.save("all", adaptive=True)

    def clean(self):
        self.accept()
        self.desk.save("all", document_tab=True)

    def title_export(self):
        self.accept()
        self.desk.save("all", document_tab=True, title=self.pages[0]["title"])

    def redact(self):
        regions = {}
        for n, box in self.checked(self.hits):
            rect = (pdf.Rect(box) + (-2, -2, 2, 2)) & self.doc[n].rect
            if not rect.is_empty:
                regions.setdefault(n, []).append(tuple(rect))
        self.apply({n: [("Redacted", boxes)] for n, boxes in regions.items()})

    def headings(self):
        for i, page in enumerate(self.pages):
            headings = [b["text"] for b in page["blocks"] if b["level"]]
            item = self.sections.item(i)
            if headings:
                item.setText(headings[0])
                item.setData(
                    Qt.UserRole, next(b["level"] for b in page["blocks"] if b["level"])
                )
            item.setCheckState(Qt.Checked if headings else Qt.Unchecked)

    def selected_sections(self):
        return {
            i: self.sections.item(i).text().strip()
            for i in range(len(self.pages))
            if self.sections.item(i).checkState() == Qt.Checked
        }

    def bookmarks(self):
        self.apply(
            {
                i: [("Bookmark", [title, self.sections.item(i).data(Qt.UserRole)])]
                for i, title in self.selected_sections().items()
                if title
            }
        )

    def split(self):
        sections = self.selected_sections()
        sections.setdefault(0, self.sections.item(0).text())
        if len(sections) < 2:
            raise ValueError("Check at least one start after the first page.")
        names = [clean_name(sections[i]) for i in sorted(sections)]
        self.accept()
        self.desk.save("split", set(sections) - {0}, names=names)

    def tools(self, query=""):
        picker = QDialog(self)
        picker.setWindowTitle("Browse tools")
        picker.resize(550, 520)
        layout = QVBoxLayout(picker)
        heading = QLabel("Choose a tool")
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)
        search = QLineEdit(query)
        search.setPlaceholderText("Search tools, e.g. accessibility, rotate, privacy…")
        layout.addWidget(search)
        categories = QComboBox()
        categories.addItems(["All tools", *commands.GROUPS])
        layout.addWidget(categories)
        options = QListWidget()
        layout.addWidget(options)

        def fill():
            options.clear()
            for key in commands.suggestions(search.text()):
                group = next(
                    name for name, items in commands.GROUPS.items() if key in items
                )
                if categories.currentText() not in ("All tools", group):
                    continue
                item = QListWidgetItem(f"{commands.EXAMPLES[key]}      ·      {group}")
                item.setData(Qt.UserRole, commands.EXAMPLES[key])
                options.addItem(item)
            options.setCurrentRow(0)

        search.textChanged.connect(fill)
        categories.currentIndexChanged.connect(fill)
        options.itemDoubleClicked.connect(picker.accept)
        fill()
        button(layout, "Use this request", picker.accept)
        if picker.exec() and options.currentItem():
            self.input.setText(options.currentItem().data(Qt.UserRole))
            self.input.setFocus()
            self.input.selectAll()

    def show_health(self, category="Accessibility", action=None):
        panel = Health(self.desk, self.doc, category, self.report)
        if action:
            QTimer.singleShot(0, getattr(panel, action))
        panel.exec()
        if panel.export_requested:
            self.clean()
        elif panel.selected_pages:
            self.accept()

    def plan(self):
        self.feedback.hide()
        try:
            self.dispatch(commands.command(self.input.text()))
        except ValueError as error:
            best = commands.suggestions(self.input.text())[:3]
            self.feedback.setText(
                str(error)
                + "   Try "
                + ", ".join(commands.EXAMPLES[k] for k in best)
                + "."
            )
            self.feedback.show()

    def dispatch(self, plan):
        desk = self.desk
        count = len(self.pages)
        current = self.index.value() - 1

        def leave(fn):
            self.accept()
            fn()

        name, value = plan[0]
        if len(plan) == 1 and name == "tools":
            return self.tools()
        if len(plan) == 1 and name in commands.GROUPS["Convert and extract"]:
            rows = commands.rows(value, count, current, desk.rows()) if value else None
            return leave(lambda: desk.convert(name, rows))
        export_tools = {
            "numbers",
            "export",
            "password",
            "metadata",
            "annotations",
            "attachments",
            "scripts",
            "document",
            "quality",
            "high",
            "small",
            "custom",
            "size",
            "compress",
        }
        if all(k in export_tools for k, v in plan):
            settings = [k for k, v in plan]
            targets = [v for k, v in plan if k == "compress"]
            if (
                len(targets) > 1
                or len(
                    set(settings) & {"high", "small", "custom", "quality", "compress"}
                )
                > 1
            ):
                raise ValueError("Choose one compression setting.")
            return leave(
                lambda: desk.save(
                    "all", settings=settings, target=targets[0] if targets else None
                )
            )
        batch = {
            "blank",
            "reverse",
            "orientation",
            "deskew",
            "bookmarks",
            "compress",
            "left",
            "right",
            "half",
            "straighten",
            "remove",
        }
        if all(k in batch | export_tools for k, v in plan):
            settings = [k for k, v in plan if k in export_tools and k != "compress"]
            if (
                sum(
                    k in ("compress", "high", "small", "custom", "quality")
                    for k, v in plan
                )
                > 1
            ):
                raise ValueError("Choose one compression setting.")
            return self.batch(plan, settings)
        if len(plan) > 1:
            raise ValueError("These tools need separate reviews. Run one at a time.")
        if name in ("access", "health", "ua", "healthreport", "repair"):
            return self.show_health(
                "All" if name in ("health", "healthreport") else "Accessibility",
                {"healthreport": "report", "ua": "validate", "repair": "repair"}.get(
                    name
                ),
            )
        if name in (
            "order",
            "privacy",
            "review",
            "sections",
            "summary",
            "findblank",
            "duplicates",
        ):
            self.tabs.setCurrentIndex(
                {"order": 1, "privacy": 2, "sections": 3, "summary": 4}.get(name, 0)
            )
            if name in ("findblank", "duplicates"):
                needle = "Possibly blank" if name == "findblank" else "Visual match"
                matches = [
                    i
                    for i in range(self.actions.count())
                    if needle in self.actions.item(i).text()
                ]
                if matches:
                    self.actions.setCurrentRow(matches[0])
                self.feedback.setText(
                    f"{len(matches)} candidates. Check any pages to remove and review before applying."
                )
                self.feedback.show()
            return
        direct = {
            "read": self.read,
            "orient": self.orient,
            "compare": self.compare,
            "report": self.report_file,
            "verify": self.verify,
            "suggest": self.title_export,
        }
        if name in direct:
            return direct[name]()
        if name == "goto":
            if not 1 <= value <= count:
                raise ValueError(f"Choose a page from 1 to {count}.")
            self.index.setValue(value)
            return
        if name == "move":
            src, position, dest = value
            if not (1 <= src <= count and 1 <= dest <= count):
                raise ValueError("Choose two valid page numbers.")
            target = (
                dest - 1 + int(position == "after" or (position == "to" and src < dest))
            )
            if confirm(self, f"Move page {src} {position} page {dest}"):
                desk.select_rows({src - 1})
                leave(lambda: desk.move_pages(target))
            return
        if name == "every" and value is not None:
            if not 1 <= value < count:
                raise ValueError("Choose a part size smaller than the document.")
            return leave(lambda: desk.save("split", set(range(value, count, value))))
        workspace = {
            "add": desk.choose,
            "project": lambda: project(desk, False),
            "saveproject": lambda: project(desk, True),
            "undo": desk.undo,
            "redo": desk.redo,
            "interleave": desk.interleave,
            "every": desk.split_every,
            "splitbook": desk.split_bookmarks,
            "sign": lambda: sign_pdf(desk),
            "zoom": self.resize_grid,
        }
        if name in workspace:
            if name in ("undo", "redo") and not confirm(self, commands.EXAMPLES[name]):
                return
            if (
                name == "undo"
                and not desk.history
                or name == "redo"
                and not desk.future
            ):
                raise ValueError("No steps available.")
            return leave(workspace[name])
        rows = desk.rows() or {current}
        if value:
            rows = commands.rows(value, count, current, desk.rows())
        elif name in ("odd", "even", "select"):
            rows = commands.rows(
                {"odd": "odd pages", "even": "even pages", "select": "all pages"}[name],
                count,
                current,
                desk.rows(),
            )
        elif name in ("preview", "steps", "bookmark", "redact"):
            rows = {current}
        if not rows:
            raise ValueError("No matching pages.")
        if name == "split" and not rows - {0}:
            if value or count < 2:
                raise ValueError(
                    "Choose a page after page one, e.g. split before page 3."
                )
            cut, ok = QInputDialog.getInt(
                self, "Split PDF", "Start second PDF at page", 2, 2, count
            )
            if not ok:
                return
            rows = {cut - 1}
        if name in ("preview", "steps", "bookmark", "redact") and len(rows) != 1:
            raise ValueError("Choose just one page for this tool.")
        if (
            name == "earlier"
            and min(rows) == 0
            or name == "later"
            and max(rows) == count - 1
        ):
            raise ValueError("Already at the edge of the document.")
        if name in ("insert", "earlier", "later", "duplicate"):
            if not confirm(
                self,
                commands.EXAMPLES[name]
                + " · "
                + ", ".join(str(i + 1) for i in sorted(rows)),
            ):
                return
        by_page = {
            "steps": lambda: steps(desk),
            "preview": lambda: desk.zoom(desk.grid.item(min(rows))),
            "insert": desk.blank,
            "duplicate": desk.duplicate,
            "earlier": lambda: desk.move_pages(min(rows) - 1),
            "later": lambda: desk.move_pages(max(rows) + 2),
            "bookmark": desk.bookmark,
            "split": lambda: desk.save("split"),
            "extract": lambda: desk.save("selected"),
            "redact": desk.redaction,
            "ocr": desk.ocr,
        }
        if name in (
            "crop",
            "spread",
            "restore",
            "shadows",
            "borders",
            "contrast",
            "noise",
            "mono",
            "a4",
        ):
            by_page[name] = lambda: scans(desk, name)
        if name not in by_page and name not in ("select", "odd", "even"):
            raise ValueError("Choose a matching tool.")
        desk.select_rows(rows)
        leave(by_page.get(name, lambda: None))

    def resize_grid(self):
        size, ok = QInputDialog.getInt(
            self.desk, "Thumbnail size", "Size (%)", self.desk.scale.value(), 70, 145, 5
        )
        if ok:
            self.desk.scale.setValue(size)

    def batch(self, plan, settings=()):
        edits = {}
        remove = set()
        reverse = False
        target = None
        for name, value in plan:
            if name == "compress":
                target = value
            if name == "reverse" and value:
                if len(plan) > 1:
                    raise ValueError("Reverse a range separately.")
                rows = commands.rows(
                    value, len(self.pages), self.index.value() - 1, self.desk.rows()
                )
                if confirm(
                    self, "Reverse pages " + ", ".join(str(n + 1) for n in sorted(rows))
                ):
                    self.desk.select_rows(rows)
                    self.desk.reverse()
                    self.accept()
                return
            if name == "reverse":
                reverse = True
            if name == "orientation":
                for i, angle in background(self, self.doc, "orientation").items():
                    if angle == 180:
                        edits.setdefault(i, []).append(("Rotated", 180))
            if name in ("left", "right", "half", "remove", "straighten"):
                selected = self.desk.rows()
                if name == "remove" and not value and not selected:
                    raise ValueError("Select pages to remove or specify a page number.")
                rows = (
                    commands.rows(
                        value, len(self.pages), self.index.value() - 1, selected
                    )
                    if value
                    else selected or {self.index.value() - 1}
                )
                for i in sorted(rows):
                    if name == "remove":
                        remove.add(i)
                    elif name == "straighten":
                        edits.setdefault(i, []).append(("Restored", ["deskew"]))
                    else:
                        edits.setdefault(i, []).append(
                            ("Rotated", {"left": -90, "right": 90, "half": 180}[name])
                        )
            for i, p in enumerate(self.pages):
                if name == "blank" and "Possibly blank" in p["issues"]:
                    remove.add(i)
                if name == "deskew" and any(
                    v.startswith("Possible skew") for v in p["issues"]
                ):
                    edits.setdefault(i, []).append(("Restored", ["deskew"]))
                if (
                    name == "bookmarks"
                    and p["title"]
                    and any(b["level"] for b in p["blocks"])
                ):
                    edits.setdefault(i, []).append(
                        (
                            "Bookmark",
                            [
                                p["title"],
                                next(b["level"] for b in p["blocks"] if b["level"]),
                            ],
                        )
                    )
        if not edits and not remove and not target and not reverse and not settings:
            self.feedback.setText("Checked all pages. No matching changes were found.")
            self.feedback.show()
            return
        self.apply(edits, remove, reverse, target, settings)

    def report_file(self):
        path = QFileDialog.getSaveFileName(
            self,
            "Save analysis · contains document excerpts",
            "Analysis.txt",
            "Text (*.txt)",
        )[0]
        if not path:
            return
        if Path(path).resolve() in self.desk.docs or not path.lower().endswith(".txt"):
            raise ValueError("Choose a new .txt file.")
        lines = [
            "PDFolio local analysis · suggestions for manual review",
            *self.report["privacy"],
            *self.report["tags"],
            "Keywords: " + ", ".join(self.report["keywords"]),
        ]
        for n, s in self.report["summary"]:
            lines.append(f"Page {n + 1} · {s}")
        for i, p in enumerate(self.pages, 1):
            lines.extend(
                ["", f"Page {i} · {p['category']} · {p['title']}", *p["issues"]]
            )
            lines.extend(label + " candidate" for label, box in p["hits"])
            lines.extend(issue for b in p["blocks"] for issue in b["issues"])
        Path(path).write_text("\n".join(lines), encoding="utf8")

    def compare(self):
        path = QFileDialog.getOpenFileName(
            self, "Compare current arrangement with…", "", "PDF (*.pdf *.PDF)"
        )[0]
        if not path:
            return
        with pdf.open(path) as other:
            if other.needs_pass:
                raise ValueError("Choose an unlocked comparison copy.")
            dlg = QDialog(self)
            dlg.setWindowTitle("Visual comparison · same page numbers")
            layout = QVBoxLayout(dlg)
            row = QHBoxLayout()
            layout.addLayout(row)
            count = max(len(self.doc), len(other))
            index = spin(1, count, self.index.value())
            row.addWidget(index)
            status = QLabel()
            row.addWidget(status)
            view = QHBoxLayout()
            layout.addLayout(view)
            images = [QLabel(), QLabel()]
            for label in images:
                label.setFixedSize(440, 530)
                label.setAlignment(Qt.AlignCenter)
                view.addWidget(label)

            def update():
                i = index.value() - 1
                thumbs = []
                for doc, label in zip([self.doc, other], images):
                    if i >= len(doc):
                        label.setText("Missing page")
                    else:
                        label.setPixmap(preview(doc, i, 440, 530))
                        thumbs.append(vision.fingerprint(vision.pixels(doc[i]))[1])
                status.setText(
                    "Current  /  Comparison   ·   "
                    + (
                        f"Preview similarity {vision.similarity(*thumbs):.1%}"
                        if len(thumbs) == 2
                        else "Different page counts"
                    )
                )

            index.valueChanged.connect(update)
            update()
            dlg.exec()

    def verify(self):
        path = QFileDialog.getOpenFileName(
            self, "Inspect exported PDF for remaining text", "", "PDF (*.pdf *.PDF)"
        )[0]
        if not path:
            return
        with pdf.open(path) as doc:
            if doc.needs_pass:
                password, ok = QInputDialog.getText(
                    self, "Protected export", "PDF password", QLineEdit.Password
                )
                if not ok:
                    return
                if not doc.authenticate(password):
                    raise ValueError("Incorrect password")
            term, ok = QInputDialog.getText(
                self,
                "Check saved copy",
                "Exact phrase to check in text, metadata, objects and English page OCR",
                QLineEdit.Password,
            )
            if not ok or not term.strip():
                return
            results = intelligence.verify(doc, term)
            QMessageBox.information(
                self,
                "Redaction review",
                "\n".join(results or ["No match in these checks."])
                + "\n\nCheck visually too. OCR can miss text. Attachments and nonstandard encodings can hide additional copies. This check cannot certify removal.",
            )
