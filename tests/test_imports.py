import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pymupdf as pdf

from pdfolio import imports


class ImportTests(unittest.TestCase):
    def test_text_becomes_a4_pages(self):
        raw = ("Café – €\n" + "line\n" * 200).encode()
        for name in ("notes.TXT", "readme.md", "table.csv"):
            doc = imports.load(Path(name), raw)
            self.assertGreater(len(doc), 1)
            self.assertEqual(tuple(doc[0].rect)[2:], (595, 842))
            self.assertIn("Café", doc[0].get_text())

    def test_svg_and_unknown_types(self):
        svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100"/>'
        self.assertEqual(len(imports.load(Path("a.svg"), svg)), 1)
        with self.assertRaises(ValueError):
            imports.load(Path("a.zip"), b"x")

    def test_office_needs_libreoffice(self):
        missing = mock.patch.object(imports, "office", lambda: None)
        with missing, self.assertRaisesRegex(ValueError, "LibreOffice"):
            imports.load(Path("a.docx"), b"x")

    def test_office_output_is_read(self):
        def convert(args, **kwargs):
            out = Path(args[args.index("--outdir") + 1])
            with pdf.open() as doc:
                doc.new_page()
                doc.save(out / "My report.pdf")

        found = mock.patch.object(imports, "office", lambda: "soffice")
        with found, mock.patch.object(imports.subprocess, "run", convert):
            self.assertEqual(len(imports.load(Path("My report.docx"), b"x")), 1)

    @unittest.skipUnless(imports.office(), "LibreOffice is not installed")
    def test_real_libreoffice(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "letter.rtf"
            path.write_bytes(rb"{\rtf1\ansi Hello from LibreOffice}")
            self.assertIn("Hello", imports.load(path, path.read_bytes())[0].get_text())
