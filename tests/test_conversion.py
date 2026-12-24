import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pymupdf as pdf
from docx import Document
from PySide6.QtWidgets import QApplication

from pdfolio import commands, studio
from pdfolio import conversion as c
from pdfolio.convert_ui import Convert
from pdfolio.desktop import Desk


def sample(grid=False):
    doc = pdf.open()
    page = doc.new_page(width=520, height=640)
    page.insert_text((30, 50), "Coastal survey", fontsize=25)
    page.insert_text((30, 84), "The team visited the coast to monitor changes in the shoreline")
    page.insert_text((30, 98), "and checked the tide levels at four locations.")
    cells = [
        ["Station name", "Code", "Depth"],
        ["North beach", "0012", "14.8"],
        ["Rock pool", "0008", "-2"],
        ["Bay", "=2+2", "0"],
        ["Lower shore", "12345678901234567", "3.20"],
    ]
    if grid:
        for x in (24, 222, 354, 490):
            page.draw_line((x, 140), (x, 260))
        for y in range(140, 261, 24):
            page.draw_line((24, y), (490, y))
    for i, row in enumerate(cells):
        for x, t in zip([30, 230, 364], row):
            page.insert_text((x, 156 + i * 24), t)
    page.insert_text((30, 310), "Further observations", fontsize=17)
    page.insert_text((30, 340), "All measurements are in metres.")
    pic = pdf.Pixmap(pdf.csRGB, pdf.IRect(0, 0, 35, 20), False)
    pic.clear_with(88)
    for x in (30, 230):
        page.insert_image(pdf.Rect(x, 370, x + 175, 470), pixmap=pic)
    return doc


class Conversion(unittest.TestCase):
    def test_word_reflows_no_layers_or_duplicate_table(self):
        for grid in [False, True]:
            with self.subTest(grid=grid), sample(grid) as doc:
                page = c.analyse(doc[0], 1, "word", pictures=True)
                data = c.word([page])
                with ZipFile(BytesIO(data)) as package:
                    body = package.read("word/document.xml")
                    for element in (
                        b"txbxContent",
                        b"wp:anchor",
                        b"v:shape",
                        b"w:framePr",
                    ):
                        self.assertNotIn(element, body)
                    self.assertEqual(body.count(b"<wp:inline"), 2)
                word = Document(BytesIO(data))
                self.assertEqual(word.paragraphs[0].style.name, "Heading 1")
                self.assertIn("shoreline and checked", word.paragraphs[1].text)
                self.assertEqual(word.paragraphs[2].style.name, "Heading 2")
                self.assertEqual(len(word.tables), 1)
                self.assertEqual(word.tables[0].cell(4, 0).text, "Lower shore")
                self.assertEqual(body.count(b"North beach"), 1)
                self.assertEqual(len(word.inline_shapes), 2)
                self.assertEqual(len(c.analyse(doc[0], 1, "word").blocks), 5)

    def test_spreadsheet_types_and_no_formulas(self):
        with sample() as doc:
            page = c.analyse(doc[0], 4, "excel")
            self.assertEqual(len(page.blocks), 1)
            self.assertEqual(page.blocks[0].rows[0], ["Station name", "Code", "Depth"])
            self.assertFalse(c.analyse(doc[0], 4, "excel", mode="grid").blocks)
            for numbers in [True, False]:
                with ZipFile(BytesIO(c.excel([page], numbers))) as package:
                    self.assertIn(b"Page 4 - Table 1", package.read("xl/workbook.xml"))
                    root = ET.fromstring(package.read("xl/worksheets/sheet1.xml"))
                    self.assertFalse(root.findall(".//{*}f"))
                    strings = ET.fromstring(package.read("xl/sharedStrings.xml"))
                    texts = [n.text for n in strings.findall(".//{*}t")]
                    for literal in ["0012", "=2+2", "12345678901234567"]:
                        self.assertIn(literal, texts)
                    cell = root.find(".//{*}c[@r='C2']")
                    if numbers:
                        self.assertEqual(cell.find("{*}v").text, "14.8")
                    else:
                        self.assertEqual(cell.get("t"), "s")

    def test_no_spurious_excel_table_and_columns(self):
        with pdf.open() as doc:
            page = doc.new_page()
            for x, side in [(40, "Left"), (350, "Right")]:
                for i, line in enumerate(["first", "second", "third"]):
                    page.insert_text((x, 100 + i * 14), side + " " + line)
            result = c.analyse(page, 1, "text")
            self.assertEqual(
                result.plain(),
                "Left first Left second Left third\n\nRight first Right second Right third",
            )
            with self.assertRaises(ValueError):
                c.excel([c.analyse(page, 1, "excel")])
            self.assertEqual(len(c.analyse(page, 1, "excel", mode="columns").blocks), 1)

    def test_text_images_and_no_overwrite(self):
        with sample() as doc, tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            page = c.analyse(doc[0], 6, "text")
            doc.new_page().insert_text((20, 40), "Café")
            second = c.analyse(doc[1], 7, "text")
            c.save(dest / "out.txt", [second, page], "text")
            data = (dest / "out.txt").read_text(encoding="utf-8")
            self.assertTrue(data.startswith("Café\n\f\nCoastal survey"))
            self.assertIn("North beach\t0012\t14.8", data)
            with self.assertRaises(FileExistsError):
                c.save(dest / "out.txt", [page], "text")
            images = c.analyse(doc[0], 6, "images")
            self.assertEqual(len(list(c.pictures([images], False))), 2)
            c.save(dest / "pictures", [images], "images")
            (only,) = (dest / "pictures").iterdir()
            self.assertTrue(only.name.startswith("page-0006-"))
            self.assertEqual(pdf.Pixmap(str(only)).width, 35)
            with self.assertRaises(FileExistsError):
                c.save(dest / "pictures", [images], "images")

    def test_scan(self):
        if not studio.tessdir() or not (studio.tessdir() / "eng.traineddata").exists():
            self.skipTest("English OCR unavailable")
        with sample(True) as doc, studio.flatten(doc[0]) as scan:
            self.assertFalse(c.analyse(scan[0], 1, "text").blocks)
            result = c.analyse(scan[0], 1, "word", ocr=True, pictures=True)
            self.assertIn("Coastal", result.plain())
            self.assertFalse(any(b.image for b in result.blocks))
            self.assertFalse(scan[0].get_text())
            self.assertTrue(any(b.rows for b in result.blocks))

    def test_plain_lines_and_transparency(self):
        with sample() as doc:
            lines = c.analyse(doc[0], 1, "text", source_lines=True)
            self.assertEqual(lines.plain(), doc[0].get_text().rstrip("\n"))
            pix = pdf.Pixmap(pdf.csRGB, pdf.IRect(0, 0, 25, 34), True)
            pix.set_rect(pix.irect, (100, 0, 0, 128))
            doc[0].insert_image(pdf.Rect(20, 30, 80, 90), pixmap=pix)
            image = c.analyse(doc[0], 1, "images").blocks[-1]
            self.assertEqual(pdf.Pixmap(image.image).alpha, 1)

    def test_assist(self):
        for phrase, action, scope in [
            ("Convert this PDF to Word", "word", None),
            ("Extract images from pages 2-5", "images", "pages 2-5"),
            ("Convert selected pages to Excel", "excel", "selected pages"),
            ("Extract text", "text", None),
            ("Extract pages 2-3", "extract", "pages 2-3"),
        ]:
            self.assertEqual(commands.command(phrase), [(action, scope)])

    def test_preview_and_selection(self):
        app = QApplication.instance() or QApplication([])
        desk = Desk()
        self.addCleanup(desk.close)
        key = Path("sample.pdf")
        doc = sample()
        doc.new_page().insert_text((40, 60), "Page two")
        desk.docs[key] = doc
        desk.change([(key, 0), (key, 1)], {0})
        dialog = Convert(desk, "excel")
        self.assertEqual(dialog.scope.currentData(), [0])
        self.assertEqual(dialog.grid.rowCount(), 5)
        self.assertEqual(dialog.grid.item(1, 0).text(), "North beach")
        dialog.choose("text")
        self.assertTrue("Coastal" in dialog.text.toPlainText())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "extracted.txt"
            with patch(
                "pdfolio.convert_ui.QFileDialog.getSaveFileName",
                return_value=(str(path), ""),
            ):
                dialog.save()
            self.assertNotIn("Page two", path.read_text())
        app.processEvents()
