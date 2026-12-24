import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2 as cv
import numpy as np
import pymupdf as pdf
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from pdfolio import assist, recipes, studio, vision
from pdfolio import intelligence as intel
from pdfolio.desktop import Desk
from tests.test_studio import sample


class LocalEngine(unittest.TestCase):
    def test_commands(self):
        self.assertEqual(
            intel.command(
                "Remove blank pages, rotate upside-down pages and compress this below 5 MB."
            ),
            [("blank", None), ("orientation", None), ("compress", 5)],
        )
        for command in [
            "open a file",
            "delete everything",
            "reverse and send my files",
            "compress below 0 MB",
        ]:
            with self.assertRaises(ValueError):
                intel.command(command)

    def test_document_analysis(self):
        doc = sample()
        doc[0].insert_text(
            (10, 145), "Invoice total and payment information. Email hello@example.com"
        )
        doc.new_page()
        doc.fullcopy_page(0)
        result = intel.analyse(doc)
        self.assertEqual(result["pages"][0]["category"], "Invoice")
        self.assertTrue(result["pages"][0]["hits"])
        self.assertIn("Possibly blank", result["pages"][1]["issues"])
        self.assertTrue(result["pages"][2]["boundary"])
        self.assertIn("Visual match with page 1", result["pages"][2]["issues"])
        self.assertIn("invoice", result["keywords"])
        self.assertIn("Invoice", result["summary"][0][1])

    def test_compression(self):
        doc = sample()
        rgb = cv.resize(
            np.random.default_rng(2).integers(0, 256, (42, 60, 3), np.uint8), (960, 820)
        )
        doc[0].insert_image(doc[0].rect, stream=cv.imencode(".png", rgb)[1].tobytes())
        opts = studio.Options(adaptive="balance")
        data = studio.render({"x": doc}, [("x", 0)], opts)
        self.assertLess(len(data), len(doc.tobytes()) / 2)
        out = pdf.open(stream=data)
        self.assertIn("Folio", out[0].get_text())
        self.assertGreater(
            vision.similarity(
                vision.gray(vision.pixels(doc[0])), vision.gray(vision.pixels(out[0]))
            ),
            0.95,
        )

    def test_scans(self):
        rgb = np.full((360, 720, 3), 240, dtype=np.uint8)
        for y in range(45, 310, 20):
            for x in [25, 400]:
                cv.line(rgb, (x, y), (x + 252, y + 12), (20, 20, 20), 3)
        self.assertAlmostEqual(vision.gutter(rgb), 0.5, delta=0.03)
        self.assertGreater(vision.skew(vision.gray(rgb)), 1)
        restored = vision.restore(
            rgb, ["noise", "deskew", "shadows", "contrast", "mono", "borders"]
        )
        self.assertGreaterEqual(restored.shape[0], rgb.shape[0])
        self.assertLess(abs(vision.skew(vision.gray(restored))), 1)
        doc = sample()
        cropped = recipes.apply(doc, 0, ("Crop", [0, 0, 0.5, 1]))
        self.assertEqual(cropped[0].rect.width, 180)
        a4 = recipes.apply(doc, 0, ("Restored", ["a4", "deskew"]))
        self.assertEqual(a4[0].rect.width, 842)

    def test_sensitive_patterns(self):
        doc = pdf.open()
        text = "user@example.org\nAB 12 34 56 C\nSW1A 1AA\n10.0.0.1\n4111 1111 1111 1111\n+44 7700 900123"
        doc.new_page().insert_text((35, 40), text)
        hits = intel.secret_hits(doc[0], doc[0].get_text())
        self.assertEqual(set(intel.PATTERNS), {label for label, _ in hits})
        self.assertTrue(
            any("Match" in hint for hint in intel.verify(doc, "user@example.org"))
        )
        redacted = recipes.apply(doc, 0, ("Redacted", [hits[0][1]]))
        self.assertFalse(
            any("Match" in hint for hint in intel.verify(redacted, "user@example.org"))
        )

    def test_projects(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "doc.pdf"
            project = Path(tmp) / "sample.folio"
            sample().save(path)
            desk = Desk()
            desk.add([path])
            desk.select_rows([0])
            desk.rotate(90)
            desk.transform("Crop", [0, 0, 0.5, 1])
            desk.duplicate()
            desk.blank()
            recipes.save(desk, project)
            self.assertNotIn(str(path.parent), project.read_text())
            new = Desk()
            with self.assertRaises(ValueError):
                recipes.load(new, project)
            new.add([path])
            recipes.load(new, project)
            self.assertEqual(len(new.pages), 3)
            self.assertEqual(new.docs[new.pages[0][0]][0].rect.width, 115)
            self.assertEqual(len(recipes.recipe(new, new.pages[1])[1]), 2)
            new.undo()
            self.assertEqual(len(new.pages), 1)
            app.processEvents()

    def test_review(self):
        app = QApplication.instance() or QApplication([])
        desk = Desk()
        doc = sample()
        doc[0].insert_text((20, 130), "hello@example.org")
        doc.new_page()
        desk.change([(Path("demo.pdf"), 0), (Path("demo.pdf"), 1)])
        desk.docs[Path("demo.pdf")] = doc
        dlg = assist.Assistant(desk, doc, intel.analyse(doc))
        for index in range(5):
            dlg.tabs.setCurrentIndex(index)
        dlg.hits.item(0).setCheckState(Qt.Checked)
        with patch.object(assist, "confirm", return_value=False):
            dlg.redact()
        self.assertEqual(desk.pages[0][0], Path("demo.pdf"))
        with patch.object(assist, "confirm", return_value=True):
            dlg.redact()
        self.assertFalse(desk.docs[desk.pages[0][0]][0].get_text())
        desk.undo()
        self.assertIn("hello", desk.docs[desk.pages[0][0]][0].get_text())
        app.processEvents()

    def test_heading_depth_and_rotated_duplicate(self):
        doc = sample()
        h1 = recipes.apply(doc, 0, ("Bookmark", ["Chapter", 1]))
        h2 = recipes.apply(doc, 0, ("Bookmark", ["Detail", 2]))
        merged = studio.compose({"a": h1, "b": h2}, [("a", 0), ("b", 0)])
        self.assertEqual(merged.get_toc(), [[1, "Chapter", 1], [2, "Detail", 2]])
        a = vision.pixels(doc[0], 600)
        b = cv.warpAffine(
            a,
            cv.getRotationMatrix2D((300, 190), 2, 1),
            (a.shape[1], a.shape[0]),
            borderValue=(255, 255, 255),
        )
        self.assertTrue(
            vision.close_match(vision.fingerprint(a)[1], vision.fingerprint(b)[1])
        )

    @unittest.skipUnless(
        studio.tessdir() and (studio.tessdir() / "eng.traineddata").exists(),
        "OCR not installed",
    )
    def test_orientation(self):
        doc = sample()
        doc[0].insert_text(
            (12, 118), "This is the first page of the report for the new year."
        )
        doc[0].insert_text(
            (12, 147), "The invoice for this month and the next month is due."
        )
        rgb = vision.pixels(doc[0], 1000)
        self.assertEqual(vision.orientation(np.rot90(rgb, 2)), 180)
