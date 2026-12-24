import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QSpinBox

from pdfolio import commands, intelligence
from pdfolio.assist import Assistant
from pdfolio.desktop import Desk
from pdfolio.panels import Health
from tests.test_studio import sample


class RequestParsing(unittest.TestCase):
    def test_catalogue(self):
        for group in commands.GROUPS.values():
            for key, phrases in group.items():
                for term in phrases.split("|"):
                    with self.subTest(phrase=term):
                        self.assertEqual(commands.command(term)[0][0], key)

    def test_variations(self):
        for question in [
            "Check for accessibility issues",
            "Please check this PDF for accessibility issues.",
            "Could you run an accessibility audit?",
            "Is my document accessible?",
            "Check accessiblity",
            "Can you tell me whether this PDF is accessible?",
            "Find WCAG problems",
        ]:
            with self.subTest(question=question):
                self.assertEqual(commands.command(question), [("access", None)])
        for request in [
            "make this document accessible",
            "fix my accessibility issues",
            "automatically fix accessibility",
            "edit alt text",
        ]:
            self.assertEqual(commands.command(request), [("repair", None)])
        self.assertEqual(
            commands.command("rotate pages 2–4 left and remove page 5"),
            [("left", "pages 2-4"), ("remove", "page 5")],
        )
        self.assertEqual(commands.rows("pages 1, 3 and 5", 6, 0, set()), {0, 2, 4})
        self.assertEqual(
            commands.command("move page 2 before page 1"), [("move", (2, "before", 1))]
        )
        self.assertEqual(
            commands.command("compress this file to 3 MB and remove comments"),
            [("compress", 3), ("annotations", None)],
        )
        self.assertEqual(commands.command("split every 3 pages"), [("every", 3)])

    def test_invalid(self):
        for text in [
            "don't delete page 2",
            "remove page 3 and send it to someone",
            "delete 100",
            "rotate pages 2-3 unless blank",
            "",
        ]:
            with self.assertRaises(ValueError):
                commands.command(text)
        for scope in ["pages 5-1", "page 0", "page 9", "selection"]:
            with self.assertRaises(ValueError):
                commands.rows(scope, 6, 0, set())


class AssistantTools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.desk = Desk()
        self.doc = sample()
        self.doc.new_page()
        self.doc.fullcopy_page(0)
        path = Path("fixture.pdf")
        self.desk.docs[path] = self.doc
        self.desk.change([(path, i) for i in range(3)])
        self.dialog = Assistant(self.desk, self.doc, intelligence.analyse(self.doc))

    def tearDown(self):
        self.dialog.close()
        self.desk.close()
        self.app.processEvents()

    def request(self, text):
        self.dialog.input.setText(text)
        self.dialog.plan()

    def test_actual_accessibility_request(self):
        self.dialog.show()
        self.dialog.input.setText("check for accessibility issues")
        observed = []

        def inspect():
            panel = QApplication.activeModalWidget()
            if isinstance(panel, Health):
                observed.append(
                    (
                        panel.filter.currentText(),
                        panel.results.item(0).text(),
                        panel.detail.text(),
                    )
                )
            if panel:
                panel.reject()

        QTimer.singleShot(0, inspect)
        QTest.keyClick(self.dialog.input, Qt.Key_Return)
        self.assertEqual(observed[0][0], "Accessibility")
        self.assertIn("tag tree", observed[0][1])
        self.assertIn("semantic tags", observed[0][2])
        self.assertTrue(self.dialog.isVisible())

    def test_cancel_and_apply(self):
        orig = self.desk.pages.copy()
        with patch("pdfolio.assist.confirm", return_value=False):
            self.request("remove page 2")
        self.assertEqual(self.desk.pages, orig)
        with patch("pdfolio.assist.confirm", return_value=True):
            self.request("rotate page 1 left and delete page 2")
        self.assertEqual(len(self.desk.pages), 2)
        self.assertEqual(self.desk.docs[self.desk.pages[0][0]][0].rotation, 270)
        self.desk.undo()
        self.assertEqual(self.desk.pages, orig)

    def test_split_ranges(self):
        with patch.object(self.desk, "save") as save:
            self.request("Split before pages 2 and 3")
            save.assert_called_once_with("split")
            self.assertEqual(self.desk.rows(), {1, 2})

    def test_no_partial_edits(self):
        original = self.desk.pages.copy()
        self.request("Remove page 1 and rotate page 55")
        self.assertEqual(self.desk.pages, original)
        self.assertIn("between", self.dialog.feedback.text())
        self.request("Remove page 1 and send files")
        self.assertEqual(self.desk.pages, original)

    def test_combined_export(self):
        with patch.object(self.desk, "save") as save:
            self.request("Compress under 2 MB and remove metadata and add page numbers")
            save.assert_called_once_with(
                "all", settings=["compress", "metadata", "numbers"], target=2
            )

    def test_preview_navigation(self):
        health = Health(self.desk, self.doc)
        for dialog, field in [(health, health.page), (self.dialog, self.dialog.index)]:
            controls = {b.accessibleName(): b for b in dialog.findChildren(QPushButton)}
            back = controls["Previous page"]
            forward = controls["Next page"]
            self.assertEqual(field.buttonSymbols(), QSpinBox.NoButtons)
            self.assertEqual(field.text(), "Page 1 of 3")
            self.assertFalse(back.isEnabled())
            forward.click()
            self.assertEqual(field.value(), 2)
            QTest.keyClick(field, Qt.Key_Up)
            self.assertEqual(field.value(), 3)
            self.assertFalse(forward.isEnabled())
            back.click()
            self.assertEqual(field.value(), 2)
            field.selectAll()
            QTest.keyClicks(field, "1")
            self.assertEqual(field.value(), 1)
        with sample() as single:
            one = Health(self.desk, single)
            self.assertTrue(one.page.isReadOnly())
            self.assertEqual(one.page.text(), "Page 1 of 1")

    def test_health_filter(self):
        panel = Health(self.desk, self.doc)
        panel.filter.setCurrentText("Pages")
        panel.results.setCurrentRow(0)
        panel.review()
        self.assertEqual(self.desk.rows(), {2})
