import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import pymupdf as pdf
from pypdf import PdfReader
from PySide6.QtWidgets import QApplication

from pdfolio import accessibility as acc, studio, intelligence
from pdfolio.desktop import Desk
from pdfolio.panels import Health
from pdfolio.repair_ui import RepairDialog


def example():
    doc = pdf.open()
    page = doc.new_page(width=360, height=440)
    page.insert_text((20, 40), "Coastal study", fontsize=28)
    page.insert_text((20, 78), "Spring results", fontsize=12)
    image = pdf.Pixmap(pdf.csRGB, pdf.IRect(0, 0, 30, 25), False)
    image.clear_with(60)
    page.insert_image(pdf.Rect(25, 100, 150, 180), pixmap=image)
    return doc


class Repairs(unittest.TestCase):
    def setUp(self):
        self.doc = example()
        self.addCleanup(self.doc.close)
        self.plan = acc.inspect(self.doc)
        acc.suggest(self.plan)

    def test_structure_and_reading_order(self):
        self.assertEqual([t.role for t in self.plan.tags], ["H1", "P", "Figure"])
        alt = "Côte (north) — 海"
        self.plan.tags[-1].alt = alt
        self.plan.tags[1:] = reversed(self.plan.tags[1:])
        with acc.repaired(self.doc, self.plan, "Coast", "en-GB") as out:
            data = studio.encode(out, studio.Options())
        reader = PdfReader(BytesIO(data), strict=True)
        root = reader.root_object
        self.assertEqual(root["/Lang"], "en-GB")
        self.assertEqual(reader.metadata.title, "Coast")
        self.assertTrue(root["/ViewerPreferences"]["/DisplayDocTitle"])
        tree = root["/StructTreeRoot"]
        children = tree["/K"][0].get_object()["/K"]
        self.assertEqual(
            [r.get_object()["/S"] for r in children], ["/H1", "/Figure", "/P"]
        )
        self.assertEqual(children[1].get_object()["/Alt"], alt)
        self.assertEqual(tree["/ParentTree"]["/Nums"][1], children)
        marked = [
            args[1]["/MCID"]
            for args, op in reader.pages[0].get_contents().operations
            if op == b"BDC"
        ]
        self.assertEqual(marked, [0, 2, 1])
        self.assertEqual(reader.pages[0]["/StructParents"], 0)
        with pdf.open(stream=data) as copy:
            self.assertEqual(copy[0].get_text(), self.doc[0].get_text())
            self.assertEqual(
                copy[0].get_pixmap().digest, self.doc[0].get_pixmap().digest
            )
            again = acc.inspect(copy)
            self.assertEqual(again.tags[1].alt, alt)
            self.assertEqual(again.tags[2].label, "Spring results")
            self.assertTrue(again.tags[1].box)
        self.assertFalse(acc.inspect(self.doc).existing)
        self.assertFalse(self.doc.metadata["title"])

    def test_repair_existing(self):
        with acc.repaired(self.doc, self.plan, "Example", "en") as tagged:
            existing = acc.inspect(tagged)
            self.assertTrue(existing.existing)
            self.assertTrue(
                any("without direct" in label for label, _ in studio.findings(tagged))
            )
            existing.tags[1].role = "H2"
            existing.tags[2].alt = "Location of the survey"
            with acc.repaired(tagged, existing, "Example", "fr") as out:
                tags = acc.inspect(out).tags
                self.assertEqual(tags[1].role, "H2")
                self.assertEqual(tags[2].alt, "Location of the survey")
                self.assertFalse(intelligence.tag_checks(out))
                self.assertFalse(
                    any("without direct" in label for label, _ in studio.findings(out))
                )
                out.xref_set_key(tags[2].ref, "Alt", "(  )")
                self.assertTrue(intelligence.tag_checks(out))

    def test_heading_gap_and_pages(self):
        self.doc.new_page().insert_text((10, 40), "Later", fontsize=16)
        plan = acc.inspect(self.doc)
        acc.suggest(plan)
        self.assertEqual(plan.tags[-1].role, "H2")
        plan.tags[-1].role = "H4"
        with acc.repaired(self.doc, plan, "Example", "en") as out:
            again = acc.inspect(out)
            self.assertEqual([t.page for t in acc.heading_gaps(again)], [1])
            self.assertEqual(again.tags[-1].label, "Later")

    def test_decorative(self):
        self.plan.tags[-1].role = "Artifact"
        with acc.repaired(self.doc, self.plan, "Example", "en") as out:
            self.assertEqual(len(acc.inspect(out).tags), 2)
            self.assertEqual(len(acc.inspect(out).decorative), 1)
            self.assertIn(b"/Artifact BMC", out[0].read_contents())
            self.assertTrue(out[0].get_image_info())

    def test_unsupported_preserves_content(self):
        self.doc[0].add_text_annot((90, 40), "Example note")
        plan = acc.inspect(self.doc)
        self.assertEqual(plan.unsupported, [0])
        self.assertFalse(plan.tags)
        with self.assertRaises(ValueError):
            acc.repaired(self.doc, plan, "Example", "en")
        with acc.repaired(self.doc, plan, "Example", "en", False) as out:
            self.assertFalse(acc.inspect(out).existing)
            self.assertEqual(studio.language(out), "en")
            self.assertEqual(out[0].first_annot.info["content"], "Example note")
        with self.assertRaises(ValueError):
            acc.repaired(self.doc, plan, "Test", "not a language", False)


class RepairUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_save_recheck_protected_copy(self):
        desk = Desk()
        self.addCleanup(desk.close)
        source = Path("example.pdf")
        doc = example()
        desk.docs[source] = doc
        desk.sensitive.add(source)
        desk.change([(source, 0)])
        panel = Health(desk, doc, "Accessibility")
        seen = []

        def edit(editor):
            editor.suggest()
            self.assertEqual(editor.title.text(), "Coastal study")
            self.assertEqual(editor.role.currentData(), "Figure")
            editor.alt.setPlainText("Rocky shoreline")
            editor.move_tag(-1)
            editor.password.setText("sample")
            editor.save()
            return editor.result()

        def check(health):
            seen.append(health.note.text())
            self.assertTrue(health.review_btn.isHidden())
            self.assertTrue(health.ocr_btn.isHidden())
            self.assertEqual(health.results.count(), 0)
            return 1

        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "result.pdf"
            with (
                patch.object(RepairDialog, "exec", edit),
                patch.object(Health, "exec", check),
                patch(
                    "pdfolio.repair_ui.QFileDialog.getSaveFileName",
                    return_value=(str(dest), ""),
                ),
                patch("pdfolio.repair_ui.QMessageBox.warning") as warning,
            ):
                panel.repair()
                warning.assert_not_called()
            self.assertIn(str(dest), seen[0])
            with pdf.open(dest) as copy:
                self.assertTrue(copy.needs_pass)
                self.assertTrue(copy.authenticate("sample"))
                self.assertEqual(acc.inspect(copy).tags[1].alt, "Rocky shoreline")
        self.assertFalse(acc.inspect(doc).existing)

    def test_never_overwrite(self):
        desk = Desk()
        self.addCleanup(desk.close)
        with example() as doc, tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "already.pdf"
            dest.write_bytes(b"keep")
            health = Health(desk, doc)
            editor = RepairDialog(health)
            editor.structure.setChecked(False)
            with (
                patch(
                    "pdfolio.repair_ui.QFileDialog.getSaveFileName",
                    return_value=(str(dest), ""),
                ),
                patch("pdfolio.repair_ui.QMessageBox.warning") as warning,
            ):
                editor.save()
                warning.assert_called_once()
            self.assertIsNone(editor.saved)
            self.assertEqual(dest.read_bytes(), b"keep")
