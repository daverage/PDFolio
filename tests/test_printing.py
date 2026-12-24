import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pymupdf as pdf

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pdfolio import printing  # noqa: E402


class PrintingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        patch = mock.patch.object(printing, "folder", lambda: self.root)
        patch.start()
        self.addCleanup(patch.stop)

    def test_finished_job_is_moved_and_unfinished_one_is_left(self):
        job = printing.spool()
        self.assertIsNone(printing.collect(job))
        job.write_bytes(b"")
        self.assertIsNone(printing.collect(job))
        job.write_bytes(b"%PDF-1.7 half written")
        self.assertIsNone(printing.collect(job))
        with pdf.open() as doc:
            doc.new_page()
            doc.save(job)
        first = printing.collect(job)
        self.assertFalse(job.exists())
        self.assertTrue(first.is_file())
        first.replace(job)
        first.write_bytes(job.read_bytes())
        self.assertNotEqual(printing.collect(job), first)

    def test_temporary_files_are_copied(self):
        source = self.root / "Report.pdf"
        source.write_bytes(b"x")
        with mock.patch.object(printing, "TEMPORARY", (str(self.root.resolve()),)):
            copy = printing.keep(source)
        self.assertEqual(copy.name, "Report.pdf")
        self.assertNotEqual(copy, source.resolve())
        with mock.patch.object(printing, "TEMPORARY", ("/nowhere/",)):
            self.assertEqual(printing.keep(source), source.resolve())

    def test_windows_script_quotes_the_path(self):
        script = printing.windows_script(r"C:\Users\O'Brien\print.pdf", True)
        self.assertIn(r"'C:\Users\O''Brien\print.pdf'", script)
        self.assertIn("Microsoft Print To PDF", script)
        self.assertIn("Remove-Printer", printing.windows_script("p", False))
