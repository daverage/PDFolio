import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pdfolio import updates


class Updates(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def write(self, path, text):
        path = self.root / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def test_versions(self):
        self.assertTrue(updates.newer("v0.10.0", "0.9.9"))
        self.assertFalse(updates.newer("0.8.0", "0.8.0"))
        self.assertFalse(updates.newer("v1.0.0-beta", "0.8.0"))

    def test_only_project_downloads_are_accepted(self):
        data = json.dumps(
            {
                "tag_name": "v9.0.0",
                "assets": [
                    {"name": "a.zip", "browser_download_url": updates.DOWNLOADS + "v9/a.zip"},
                    {"name": "SHA256SUMS.txt", "browser_download_url": "https://example.com/s"},
                ],
            }
        )
        info = updates.release_info(data, "a.zip")
        self.assertEqual(info["version"], "9.0.0")
        self.assertTrue(info["url"].endswith("a.zip"))
        self.assertIsNone(info["sums"])

    def test_checksum(self):
        path = self.write("a.zip", "data")
        updates.verify(path, "a.zip", hashlib.sha256(b"data").hexdigest() + "  a.zip\n")
        with self.assertRaises(ValueError):
            updates.verify(path, "a.zip", "0" * 64 + "  a.zip\n")
        with self.assertRaises(ValueError):
            updates.verify(path, "a.zip", "")

    def test_replace_keeps_unrelated_files(self):
        program = "PDFolio.exe" if sys.platform == "win32" else "PDFolio"
        self.write(f"new/{program}", "new")
        self.write("new/_internal/lib", "new")
        self.write(f"app/{program}", "old")
        self.write("app/_internal/stale", "old")
        self.write("app/holiday.pdf", "mine")
        updates.replace(updates.plan(self.root / "new", self.root / "app"))
        self.assertEqual((self.root / "app" / program).read_text(), "new")
        self.assertFalse((self.root / "app/_internal/stale").exists())
        self.assertEqual((self.root / "app/holiday.pdf").read_text(), "mine")
        self.assertEqual(list((self.root / "app").glob(".pdfolio-old-*")), [])

    def test_failed_replace_restores_everything(self):
        self.write("new/one", "new")
        self.write("new/two", "new")
        self.write("app/one", "old")
        self.write("app/two", "old")
        pairs = [(self.root / "new" / n, self.root / "app" / n) for n in ("one", "two")]
        real = updates.shutil.copy2

        def fail_second(source, target):
            if source.name == "two":
                raise OSError("disk full")
            return real(source, target)

        with patch.object(updates.shutil, "copy2", fail_second), self.assertRaises(OSError):
            updates.replace(pairs)
        self.assertEqual([(self.root / "app" / n).read_text() for n in ("one", "two")], ["old"] * 2)

    def test_incomplete_download_is_refused(self):
        self.write("new/README.md", "new")
        with self.assertRaises(ValueError):
            updates.plan(self.root / "new", self.root / "app")

    def test_source_checkout_never_replaces_itself(self):
        self.assertIsNone(updates.installation())


if __name__ == "__main__":
    unittest.main()
