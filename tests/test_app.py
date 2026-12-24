import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import unittest

from pdfolio.desktop import Desk, Path, QApplication, export, pdf, split_pages, tempfile


class TestDesk(unittest.TestCase):
    def test_workflow(self):
        app = QApplication.instance() or QApplication([])
        w = Desk()
        w.show()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("AB", "CD"):
                with pdf.open() as doc:
                    for letter in name:
                        doc.new_page().insert_text((60, 100), letter, fontsize=60)
                    doc.save(str(root / (name + ".pdf")))
                w.add([root / (name + ".pdf")])
            for _ in range(5):
                w.thumbnail()
            app.processEvents()
            self.assertEqual(len(w.icons), 4)
            w.grid.item(1).setSelected(True)
            w.grid.item(3).setSelected(True)
            w.move_pages(0)
            self.assertEqual(w.rows(), {0, 1})
            w.remove()
            self.assertEqual(len(w.pages), 2)
            w.undo()

            def check(groups, expected):
                paths = [root / (name + ".pdf") for name in expected]
                export(w.docs, groups, paths)
                for path, name in zip(paths, expected):
                    with pdf.open(str(path)) as doc:
                        self.assertEqual(
                            "".join(p.get_text().strip() for p in doc), name
                        )

            check([w.pages], ["BDAC"])
            check(split_pages(w.pages, {0, 1, 3}), ["B", "DA", "C"])
            w.undo()
            check([w.pages], ["ABCD"])

    def test_drag_between_pages(self):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest

        app = QApplication.instance() or QApplication([])
        w = Desk()
        w.show()
        pages = [(Path("sample.pdf"), i) for i in range(12)]
        w.change(pages)
        w.timer.stop()
        app.processEvents()
        grid = w.grid

        def rect(i):
            return grid.visualItemRect(grid.item(i))

        def drag(src, point):
            view = grid.viewport()
            QTest.mousePress(view, Qt.LeftButton, pos=rect(src).center())
            QTest.mouseMove(view, point)
            QTest.mouseRelease(view, Qt.LeftButton, pos=point)
            app.processEvents()

        drag(0, (rect(2).center() + rect(3).center()) / 2)
        self.assertEqual(w.pages[:4], [pages[i] for i in (1, 2, 0, 3)])
        w.undo()
        drag(7, rect(1).center() - QPoint(30, 0))
        self.assertEqual(w.pages[1], pages[7])
        w.undo()
        drag(1, rect(6).center() + QPoint(30, 0))
        self.assertEqual(w.pages[6], pages[1])
        w.change(pages, {1, 3})
        w.timer.stop()
        app.processEvents()
        drag(1, rect(6).center() - QPoint(30, 0))
        self.assertEqual(w.pages[4:6], [pages[1], pages[3]])
        w.close()
