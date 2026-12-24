import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf as pdf
from PySide6.QtWidgets import QApplication, QInputDialog

from pdfolio import studio as s
from pdfolio.desktop import Desk, export
from pdfolio.panels import ExportPanel, Health


def sample():
    doc = pdf.open()
    page = doc.new_page(width=360, height=230)
    page.insert_text((20, 80), "Testing Folio", fontsize=32)
    doc.set_metadata({"title": "Sample", "author": "Author"})
    doc.xref_set_key(doc.pdf_catalog(), "Lang", "(en-GB)")
    return doc


class Processing(unittest.TestCase):
    def setUp(self):
        self.d = sample()
        self.docs = {"d": self.d}
        self.group = [("d", 0)]

    def output(self, **opts):
        return pdf.open(stream=s.render(self.docs, self.group, s.Options(**opts)))

    def test_protection(self):
        d = self.output(password="protected", editing=False, printing=False)
        self.assertTrue(d.needs_pass)
        self.assertTrue(d.authenticate("protected"))
        self.assertIn("AES", d.metadata["encryption"])
        self.assertFalse(d.permissions & pdf.PDF_PERM_PRINT)
        self.assertFalse(d.permissions & pdf.PDF_PERM_MODIFY)
        plain = pdf.open(stream=s.render({"d": d}, self.group, s.Options()))
        self.assertFalse(plain.needs_pass)
        self.assertIn("Testing", plain[0].get_text())

    def test_preservation(self):
        self.d.set_toc([[1, "Section", 1]])
        self.d.xref_set_key(self.d.pdf_catalog(), "StructTreeRoot", "<</Type/StructTreeRoot/K[]>>")
        out = self.output()
        self.assertEqual(out.metadata["title"], "Sample")
        self.assertEqual(s.language(out), "en-GB")
        self.assertEqual(out.get_toc(), [[1, "Section", 1]])
        self.assertNotEqual(out.xref_get_key(out.pdf_catalog(), "StructTreeRoot")[0], "null")
        edited = self.output(title="Different", language="fr", numbers=True)
        self.assertEqual(s.language(edited), "fr")
        self.assertEqual(edited.metadata["title"], "Different")
        self.assertIn("1", edited[0].get_text())
        self.assertEqual(self.d.metadata["title"], "Sample")

    def test_cleanup(self):
        self.d[0].add_text_annot((12, 12), "note")
        self.d.embfile_add("test", b"private")
        action = self.d.get_new_xref()
        self.d.update_object(action, "<</S/JavaScript/JS()>>")
        self.d.xref_set_key(self.d.pdf_catalog(), "OpenAction", f"{action} 0 R")
        self.assertIn("JavaScript", str(s.findings(self.d)))
        out = self.output(metadata=True, attachments=True, annotations=True, javascript=True)
        self.assertFalse(out.metadata["author"])
        self.assertEqual(out.embfile_count(), 0)
        self.assertFalse(list(out[0].annots()))
        self.assertNotIn("JavaScript", str(s.findings(out)))
        self.assertEqual(self.d.embfile_count(), 1)

    def test_redaction(self):
        doc = s.flatten(self.d[0], [(0, 0, 320, 100)])
        out = pdf.open(stream=s.render({"d": doc}, self.group, s.Options()))
        self.assertFalse(out[0].get_text())
        self.assertEqual(out[0].get_pixmap().pixel(40, 65), (0, 0, 0))
        self.assertEqual(out[0].get_pixmap().pixel(40, 140), (255, 255, 255))
        self.assertIn("Testing", self.d[0].get_text())

    @unittest.skipUnless(
        s.tessdir() and (s.tessdir() / "eng.traineddata").exists(),
        "English data unavailable",
    )
    def test_ocr(self):
        scan = s.flatten(self.d[0])
        self.assertIn("OCR candidates", str(s.findings(scan)))
        out = s.flatten(scan[0], lang="eng")
        self.assertIn("Folio", out[0].get_text())

    def test_compression_and_target_failure(self):
        scan = s.flatten(self.d[0])
        raw = s.render({"d": scan}, self.group, s.Options())
        small = s.render({"d": scan}, self.group, s.Options(dpi=96, quality=60))
        self.assertLessEqual(len(small), len(raw))
        self.assertTrue(pdf.open(stream=small).is_pdf)
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "original.pdf"
            target.write_bytes(raw)
            with self.assertRaises(ValueError):
                export(self.docs, [self.group], [target], s.Options(limit=1))
            self.assertEqual(target.read_bytes(), raw)

    def test_health(self):
        d = self.d
        d.new_page(width=360, height=230)
        d.fullcopy_page(0)
        issues = dict(s.findings(d))
        self.assertEqual(issues["Possibly blank"], [1])
        self.assertEqual(issues["Visual match with page 1"], [2])


class Actions(unittest.TestCase):
    def test_actions(self):
        app = QApplication.instance() or QApplication([])
        w = Desk()
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            img = folder / "sample.png"
            doc = sample()
            doc[0].get_pixmap().save(str(img))
            doc.new_page()
            path = folder / "doc.pdf"
            doc.save(str(path))
            w.add([img, path])
            self.assertEqual(len(w.pages), 3)
            with patch.object(QInputDialog, "getItem", return_value=("Reverse back pages", True)):
                w.interleave()
            self.assertEqual(w.pages[1], (path, 1))
            w.select_rows([0])
            w.rotate(90)
            self.assertEqual(w.docs[w.pages[0][0]][0].rotation, 90)
            w.undo()
            self.assertEqual(w.pages[0][0], img)
            w.redo()
            w.duplicate()
            w.timer.stop()
            for _ in range(5):
                w.thumbnail()
            self.assertFalse(w.grid.item(1).icon().isNull())
            w.blank()
            self.assertEqual(len(w.pages), 5)
            w.select_rows([2])
            with patch.object(QInputDialog, "getText", return_value=("Section", True)):
                w.bookmark()
            self.assertIn([1, "Section", 3], s.outline(w.docs, w.pages))
            options = ExportPanel(w, [w.pages])
            options.choose("size")
            self.assertEqual(options.options().limit, 5000000)
            options.request(("high", "annotations", "numbers"), title="Named", target=2)
            named = options.options()
            self.assertEqual((named.adaptive, named.limit, named.title), ("high", 0, "Named"))
            self.assertEqual(
                (named.metadata, named.annotations, named.attachments, named.numbers),
                (False, True, False, True),
            )
            options.request(target=2)
            self.assertEqual(options.options().limit, 2000000)
            with s.compose(w.docs, w.pages) as doc:
                health = Health(w, doc)
                self.assertTrue(health.issues)
                self.assertEqual(len(doc), 5)
            app.processEvents()
            w.close()
