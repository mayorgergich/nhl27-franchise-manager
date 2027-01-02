"""The folders of custom items, and the cut-out of a headshot."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter

from app import clockart as CA, customs, headart as HA, headshots as HS

APP = QGuiApplication.instance() or QGuiApplication([])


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


class Numbers(unittest.TestCase):
    def test_numbers_of_portrait_packs_are_left_alone(self):
        self.assertEqual(HS.free_number([1082, 30421, 30422, 40000, 44109, 49999], {30422}), 30421)
        self.assertEqual(HS.free_number([30421, 40000], {30421}), 0)


class Album(unittest.TestCase):
    def test_a_photo_finds_its_player_by_name_or_id(self):
        p = lambda pid, name: SimpleNamespace(pid=pid, name=name)                                                     # noqa: E731
        who = [p(1, "Théo Example"), p(2, "Jean-Luc O'Test"), p(3, "Sam Twin"), p(4, "Sam Twin"), p(5, "Al Third")]
        files = [Path(f) for f in ("theo example.png", "Jean Luc O Test.jpg", "Sam Twin.png", "Sam Twin 4.png", "5.webp", "Al Nobody.png", "Théo Example 77.png", "Al Nobody 5.png")]
        found, none, several = HS.match(files, who)
        self.assertEqual({x.pid: f.name for f, x in found}, {1: "theo example.png", 2: "Jean Luc O Test.jpg", 4: "Sam Twin 4.png", 5: "5.webp"})
        self.assertEqual((none, several), (["Al Nobody", "Al Nobody 5"], ["Sam Twin"]))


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



class NoLogo(unittest.TestCase):
    def front(self, art, **kw):
        im = QImage(600, 136, QImage.Format.Format_ARGB32_Premultiplied)
        im.fill(0)
        q = QPainter(im)
        q.translate(-CA.at({**CA.NEW, **kw})[0], -CA.at({**CA.NEW, **kw})[1])
        CA._front(q, {**CA.NEW, "left": "", "right": "", **kw}, art, SimpleNamespace(font=lambda *a: QFont()))
        q.end()
        return [x for x in range(600) if any(im.pixelColor(x, y).alpha() > 40 for y in (8, 60))]

    def test_no_empty_box_without_a_logo(self):
        art = QImage(40, 40, QImage.Format.Format_RGBA8888)
        art.fill(QColor("#FFC21A"))
        for corner in (0, 5, 14):
            self.assertLess(self.front(art, corner=corner)[0], 20)
            self.assertGreaterEqual(self.front(QImage(), corner=corner)[0], 100 - corner)
        self.assertGreater(max(self.front(art, layout="line")), 580)
        self.assertLess(max(self.front(QImage(), layout="line")), 545)


if __name__ == "__main__":
    unittest.main()
