"""The folders of custom items, and the cut-out of a headshot."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from PySide6.QtGui import QColor, QImage, QPainter

from app import customs, headart as HA


class Customs(unittest.TestCase):
    def test_every_item_has_its_own_folder(self):
        with tempfile.TemporaryDirectory() as t:
            top = customs.place(SimpleNamespace(root=Path(t)), "scorebugs")
            a, b = customs.make(top, "MY SCOREBUG"), customs.make(top, "MY SCOREBUG")
            self.assertNotEqual(a, b)
            self.assertEqual({a.parent, b.parent}, {top})
            customs.remove(a)
            self.assertEqual([p.name for p in top.iterdir()], [b.name])

    def test_names_stay_inside(self):
        with tempfile.TemporaryDirectory() as t:
            top = customs.place(SimpleNamespace(root=Path(t)), "headshots")
            for name in ("../../x", "a/b", "..", "CON", "", "a:b*?"):
                self.assertEqual(customs.make(top, name).resolve().parent, top.resolve(), name)


class Cut(unittest.TestCase):
    def photo(self, back):
        im = QImage(600, 600, QImage.Format.Format_RGB32)
        im.fill(QColor(back))
        q = QPainter(im)
        q.setBrush(QColor("#7A4A30"))
        q.drawEllipse(200, 100, 200, 260)
        q.drawRect(100, 400, 400, 200)
        q.drawRect(260, 340, 80, 80)
        q.end()
        return im

    def test_plain_backdrop_goes_and_the_head_stays(self):
        im = HA.cut(self.photo("#DDE6EE"))
        self.assertFalse(im.isNull())
        self.assertEqual((im.pixelColor(5, 5).alpha(), im.pixelColor(300, 220).alpha()), (0, 255))

    def test_drawn_as_a_portrait(self):
        im = HA.cut(self.photo("#DDE6EE"))
        self.assertEqual((HA.draw(im, *HA.auto(im)).width(), HA.draw(im, *HA.auto(im)).height()), HA.SIZE)


if __name__ == "__main__":
    unittest.main()
