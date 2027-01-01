"""Several scorebugs of the page in one game folder: their pictures."""
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QGuiApplication, QImage

from app import clockart as CA, clockset
from nhl27core.gamefiles import clockskin as C, clockswitch as W, scorebug as SB

GAME = os.environ.get("NHL27FM_TEST_GAME")


@unittest.skipUnless(GAME, "needs a game folder")
class Set(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        cls.own, cls.kit = SB.original(GAME), CA.Kit(GAME).ready()

    def bug(self, **kw):
        return CA.tidy({**CA.NEW, **kw}), QImage()

    def test_pictures(self):
        swf, pictures, place = clockset.build(self.own, [self.bug(), self.bug(layout="line", left="TWO")], {"BOS": 1}, self.kit)
        SB.check(swf, self.own)
        self.assertIsNone(place)
        self.assertFalse(any(pictures[C.LOGO]))             # no logo of the game beside ours
        self.assertEqual(len(pictures[C.LOGO]), 4 * 64 * 64)

    def test_same_picture_once(self):
        one = clockset.build(self.own, [self.bug()], {}, self.kit)[1]
        self.assertEqual(one, clockset.build(self.own, [self.bug()] * 3, {"BOS": 1, "MTL": 2}, self.kit)[1])

    def test_beside_the_games_own(self):
        swf, pictures, place = clockset.build(self.own, [self.own, self.bug(place="bottom")], {"LAK": 1}, self.kit)
        self.assertEqual(place, (clockset.HERE, CA.OFF))    # two places: no fading
        for kept in (C.LOGO, C.HEX, C.GLOW, C.SHADE):       # what the game's own clock draws itself with
            self.assertNotIn(kept, pictures)
        body = SB.unpack(swf)[1]
        self.assertIn(b"customLog0", body)
        for short in (b"\3LAK", b"\2LA"):                   # every name the game has for the club
            self.assertIn(short, body)

    def test_short_names(self):
        names = [x for c in W.CLUBS for x in c[1:]]
        self.assertEqual((len(W.CLUBS), len(names)), (32, len(set(names))))

    def test_new_name(self):
        """A renamed club is known by its old names and the new one."""
        with mock.patch.object(clockset.W, "join", side_effect=lambda own, clocks, clubs, *_: clubs) as _:
            got = clockset.build(b"own", [b"own", b"own"], {"LAK": 1}, None, {"LAK": "TST", "BOS": "XXX"})[0]
        self.assertEqual(got, {"LAK": 1, "LA": 1, "TST": 1})

    def test_too_many(self):                                  # 8 pictures in front and the one behind them, which they share
        self.assertRaises(SB.ScorebugError, clockset.build, self.own, [self.bug(layout="line", strip=f"#{i}{i}0000") for i in range(8)], {}, self.kit)


if __name__ == "__main__":
    unittest.main()
