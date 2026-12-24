"""Guided accessibility edits on a separate copy of the current arrangement."""

from copy import deepcopy
from html import escape
from pathlib import Path

import pymupdf as pdf
from PySide6.QtCore import QLocale, Qt, QRectF
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from pdfolio import accessibility as acc, studio
from pdfolio.panels import button, busy, preview


class RepairDialog(QDialog):
    def __init__(self, health):
        super().__init__(health)
        self.doc = health.doc
        self.plan = (
            deepcopy(health.tag_plan)
            if health.tag_plan
            else busy(lambda: acc.inspect(self.doc))
        )
        self.saved = None
        self.setWindowTitle("PDFolio · Fix accessibility")
        self.resize(860, 620 if self.plan.tags else 330)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        top = QHBoxLayout()
        root.addLayout(top)
        heading = QLabel("Fix accessibility")
        heading.setObjectName("sectionTitle")
        top.addWidget(heading)
        top.addStretch()
        self.auto = button(top, "Suggest fixes", self.suggest)
        self.tip = QLabel(
            "Suggest fixes fills missing properties from the first line and system language. Check both before saving."
            if self.plan.existing or not self.plan.tags
            else "Suggest fixes uses the first line, system language and font sizes to propose a title, language and headings."
        )
        self.tip.setWordWrap(True)
        root.addWidget(self.tip)
        fields = QFormLayout()
        self.title = QLineEdit(self.doc.metadata.get("title") or "")
        self.title.setPlaceholderText("A short, descriptive title")
        fields.addRow("Document &title", self.title)
        self.lang = QLineEdit(studio.language(self.doc))
        self.lang.setPlaceholderText("For example, en-GB or fr-CA")
        fields.addRow("Document &language", self.lang)
        self.password = QLineEdit(self)
        self.password.setEchoMode(QLineEdit.Password)
        self.protected = self.doc.needs_pass or any(
            k in health.desk.sensitive for k, _ in health.desk.pages
        )
        if self.protected:
            self.password.setPlaceholderText(
                "Required · new copy allows printing and editing"
            )
            fields.addRow("New copy &password", self.password)
        root.addLayout(fields)

        self.structure = QCheckBox(
            "Apply edits to existing tags"
            if self.plan.existing
            else "Add structure tags in the reading order below"
        )
        self.structure.setChecked(bool(self.plan.tags))
        self.structure.setVisible(bool(self.plan.tags))
        root.addWidget(self.structure)
        if self.plan.warnings or not self.plan.tags:
            info = QLabel(
                "\n".join(self.plan.warnings[:3])
                or "No text or images to tag. You can still edit document properties."
            )
            info.setTextFormat(Qt.PlainText)
            info.setWordWrap(True)
            root.addWidget(info)
        if self.plan.tags:
            editor = QWidget()
            root.addWidget(editor, 1)
            self.structure.toggled.connect(editor.setEnabled)
            body = QHBoxLayout(editor)
            body.setContentsMargins(0, 0, 0, 0)
            left = QVBoxLayout()
            body.addLayout(left, 5)
            self.status = QLabel()
            left.addWidget(self.status)
            self.items = QListWidget()
            self.items.setAccessibleName("Reading order and tags")
            left.addWidget(self.items, 1)
            moves = QHBoxLayout()
            left.addLayout(moves)
            self.up = button(moves, "Move up", lambda: self.move_tag(-1))
            self.down = button(moves, "Move down", lambda: self.move_tag(1))
            if self.plan.existing:
                self.up.hide()
                self.down.hide()
                moves.addWidget(QLabel("Existing tag hierarchy is preserved."))
            self.next_alt = button(moves, "Next missing description", self.missing)
            right = QVBoxLayout()
            body.addLayout(right, 4)
            self.image = QLabel()
            self.image.setAlignment(Qt.AlignCenter)
            right.addWidget(self.image, 1)
            self.role = QComboBox()
            self.role.setAccessibleName("Tag type")
            right.addWidget(self.role)
            self.alt = QPlainTextEdit()
            self.alt.setAccessibleName("Alternative text")
            self.alt.setPlaceholderText("Describe what this image conveys in context.")
            self.alt.setMaximumHeight(80)
            right.addWidget(self.alt)
            self.items.currentRowChanged.connect(self.select)
            self.role.currentIndexChanged.connect(self.change_role)
            self.alt.textChanged.connect(self.change_alt)
            self.refresh()
            self.missing()
        note = QLabel(
            "A new PDF will be checked after saving. Your workspace stays unchanged. Editing can invalidate signatures."
        )
        note.setWordWrap(True)
        note.setObjectName("hint")
        root.addWidget(note)
        row = QHBoxLayout()
        root.addLayout(row)
        row.addStretch()
        button(row, "Cancel", self.reject)
        button(row, "Save copy && recheck…", self.save).setObjectName("primary")
        if not self.protected:
            self.password.hide()

    def suggest(self):
        if not self.title.text().strip():
            first = next(
                (
                    line.strip()
                    for line in self.doc[0].get_text().splitlines()
                    if line.strip()
                ),
                "",
            )
            self.title.setText(first[:120])
        if not self.lang.text().strip():
            self.lang.setText(QLocale.system().bcp47Name())
        if self.structure.isChecked() and not self.plan.existing:
            acc.suggest(self.plan)
            self.refresh(self.items.currentRow())
        self.tip.setText(
            "Check the title and language. Review any heading levels and reading order. Write descriptions for meaningful images."
        )
        self.auto.setEnabled(False)

    def refresh(self, index=0):
        self.items.clear()
        for i, t in enumerate(self.plan.tags):
            self.items.addItem("")
            self.update_item(i)
        self.items.setCurrentRow(index)
        self.count_missing()

    def update_item(self, i):
        t = self.plan.tags[i]
        page = f"Page {t.page + 1}" if t.page is not None else "Document"
        role = {"P": "Paragraph", "Artifact": "Decorative"}.get(t.role, t.role)
        if t.role == "Figure" and not t.alt.strip():
            role = "Needs description"
        item = self.items.item(i)
        item.setText(
            f"{page}  ·  {role}  ·  {(t.alt.strip() if t.role == 'Figure' else '') or t.label}".replace(
                "\n", " "
            )[:150]
        )
        item.setToolTip("<p>" + escape(t.label) + "</p>")

    def count_missing(self):
        count = sum(t.role == "Figure" and not t.alt.strip() for t in self.plan.tags)
        gaps = sum(1 for _ in acc.heading_gaps(self.plan))
        message = f"{count} missing description" + ("" if count == 1 else "s")
        if gaps:
            message += "   ·   Check heading levels"
        self.status.setText(f"{len(self.plan.tags)} items   ·   {message}")
        self.next_alt.setEnabled(bool(count))
        return count

    def missing(self):
        tags = self.plan.tags
        for offset in range(1, len(tags) + 1):
            i = (self.items.currentRow() + offset) % len(tags)
            if tags[i].role == "Figure" and not tags[i].alt.strip():
                self.items.setCurrentRow(i)
                break

    def select(self, i):
        if i < 0:
            return
        t = self.plan.tags[i]
        self.role.blockSignals(True)
        self.role.clear()
        if t.role in ("Figure", "Artifact"):
            self.role.addItem("Figure · describe below", "Figure")
            if not self.plan.existing:
                self.role.addItem("Decorative · skip in reading order", "Artifact")
        else:
            self.role.addItem("Paragraph", "P")
            if t.original == "H":
                self.role.addItem("Heading", "H")
            for n in range(1, 7):
                self.role.addItem(f"Heading {n}", f"H{n}")
        self.role.setCurrentIndex(self.role.findData(t.role))
        self.role.blockSignals(False)
        self.alt.blockSignals(True)
        self.alt.setPlainText(t.alt)
        self.alt.blockSignals(False)
        self.alt.setVisible(t.role == "Figure")
        self.up.setEnabled(i > 0 and self.plan.tags[i - 1].page == t.page)
        self.down.setEnabled(
            i + 1 < len(self.plan.tags) and self.plan.tags[i + 1].page == t.page
        )
        self.image.setAccessibleName(t.label)
        if t.page is None:
            self.image.setText("No linked page for this tag")
            return
        pix = preview(self.doc, t.page, 300, 212)
        if t.box:
            page = self.doc[t.page]
            rect = pdf.Rect(t.box) * page.rect.torect(
                pdf.Rect(0, 0, pix.width(), pix.height())
            )
            painter = QPainter(pix)
            painter.setPen(QPen(QColor("#0078ce"), 2))
            painter.setBrush(QColor(0, 146, 255, 48))
            painter.drawRect(QRectF(rect.x0, rect.y0, rect.width, rect.height))
            painter.end()
        self.image.setPixmap(pix)

    def change_role(self):
        i = self.items.currentRow()
        tag = self.plan.tags[i]
        tag.manual_role = True
        tag.role = self.role.currentData()
        self.alt.setVisible(tag.role == "Figure")
        self.update_item(i)
        self.count_missing()

    def change_alt(self):
        i = self.items.currentRow()
        self.plan.tags[i].alt = self.alt.toPlainText()
        self.update_item(i)
        self.count_missing()

    def move_tag(self, delta):
        i = self.items.currentRow()
        j = i + delta
        tags = self.plan.tags
        if self.plan.existing or not 0 <= j < len(tags) or tags[i].page != tags[j].page:
            return
        tags[i], tags[j] = tags[j], tags[i]
        self.refresh(j)

    def save(self):
        password = self.password.text()
        if self.protected and not password:
            QMessageBox.warning(
                self,
                "Password required",
                "Enter a new password to keep the copy protected.",
            )
            return
        structure = self.structure.isChecked()
        if structure and self.count_missing():
            if (
                QMessageBox.question(
                    self,
                    "Missing descriptions",
                    "Some figures still need descriptions. Save a partial repair?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                != QMessageBox.Yes
            ):
                self.missing()
                return
        name = QFileDialog.getSaveFileName(
            self, "Save a new PDF", "Accessible.pdf", "PDF (*.pdf)"
        )[0]
        if not name:
            return
        path = Path(name)
        if path.suffix.lower() != ".pdf":
            path = Path(name + ".pdf")
        try:

            def write():
                with acc.repaired(
                    self.doc, self.plan, self.title.text(), self.lang.text(), structure
                ) as out:
                    data = studio.encode(out, studio.Options(password=password))
                with path.open("xb") as stream:
                    stream.write(data)

            busy(write)
        except FileExistsError:
            QMessageBox.warning(
                self,
                "Choose a new file",
                "Choose a different name to keep the existing file intact.",
            )
            return
        except Exception as err:
            QMessageBox.warning(self, "Could not save copy", str(err))
            return
        self.saved = (path, password)
        self.accept()
