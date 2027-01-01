"""Scorebugs as files for others: what goes in comes out, and nothing else does."""
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from PySide6.QtGui import QColor, QGuiApplication, QImage

from app import bugfile as BF, clockart as CA

APP = QGuiApplication.instance() or QGuiApplication([])


def picture(w=90, h=40):
    im = QImage(w, h, QImage.Format.Format_RGBA8888)
    im.fill(QColor(200, 30, 40, 120))
    return im


class BugFile(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.path = Path(t.name) / "x.nhlmbug"

    def made(self, *bugs, png=None, **about):
        with zipfile.ZipFile(self.path, "w") as z:
            z.writestr(BF.LIST, json.dumps({"kind": BF.KIND, "format": 1, "scorebugs": list(bugs), **about}))
            z.writestr("1.png", BF._png(picture()) if png is None else png)
        return self.path

    def test_there_and_back(self):
        one, two = {**CA.NEW, "name": "ONE", "layout": "line", "shots": True, "strip": "#123456"}, {**CA.NEW, "name": "TWO", "corner": 14}
        BF.write(self.path, [(one, picture()), (two, QImage())])
        (a, png), (b, none) = BF.read(self.path)
        self.assertEqual((a, b, none), (one, two, b""))
        self.assertEqual(QImage.fromData(png).convertToFormat(QImage.Format.Format_RGBA8888), picture())
        long = {**CA.NEW, "whole": True, "place": "full", "layout": "line"}
        BF.write(self.path, [(long, picture(1920, 96))])
        self.assertEqual(BF.read(self.path)[0][0], long)

    def test_bottom_left_is_free_of_the_line_panel(self):
        for layout in CA.CHOICES["layout"]:
            d = {**CA.NEW, "place": "bottom", "layout": layout}
            self.assertGreater(CA.place(d)[0][0] + CA.at(d)[0], 249)

    def test_odd_settings(self):
        """Only what the page could have made."""
        d = BF.read(self.made({"design": {"name": "  a\x00\n b ", "strip": "red", "box": "#FFFFFF", "corner": True, "place": "full", "layout": "rows", "team": ["x"], "clubs": 1, "left": 5, "more": "x"}, "picture": "1.png"}))[0][0]
        self.assertEqual(set(d), set(CA.NEW))
        self.assertEqual([d[k] for k in ("name", "strip", "corner", "layout", "team", "clubs", "left")], ["A B", CA.NEW["strip"], CA.NEW["corner"], "line", "full", True, CA.NEW["left"]])
        self.assertEqual(d["box"], CA.dark("#FFFFFF"))

    def test_refused(self):
        good = {"design": {}, "picture": "1.png"}
        files = [lambda: self.made(good, kind="other"), lambda: self.made(good, format=2), lambda: self.made(), lambda: self.made(*[good] * (BF.MOST + 1)), lambda: self.made(good, scorebugs=5),
                 lambda: self.made({"design": {}, "picture": "../1.png"}), lambda: self.made({"design": [], "picture": ""}), lambda: self.made(good, png=b"no picture"),
                 lambda: self.made(good, png=b"<svg xmlns='http://www.w3.org/2000/svg' width='9' height='9'/>"), lambda: self.made({"design": {"whole": True}, "picture": "1.png"}), lambda: self.made({"design": {"whole": True}, "picture": ""}),
                 lambda: self.made(good, png=BF._png(picture(BF.SIDE + 1, 2)))]
        for n, f in enumerate(files):
            with self.subTest(n):
                self.assertRaises(BF.BugFileError, BF.read, f())
        self.path.write_bytes(b"PK no zip")
        self.assertRaises(BF.BugFileError, BF.read, self.path)
        self.made(good)
        self.path.write_bytes(self.path.read_bytes()[:-60])
        self.assertRaises(BF.BugFileError, BF.read, self.path)


if __name__ == "__main__":
    unittest.main()
