"""The slider of the TUNING page: every place on it is a value the game takes, and a value finds its place again."""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import tuning_page as T  # noqa: E402
from nhl27core import gamepatch as GP  # noqa: E402

GAME = os.environ.get("NHL27FM_TEST_GAME", "")


def setting(default, least, most, kind="float"):
    return GP.Setting("gTest", kind, default, least, most, 1, 1, 1)


class Slider(unittest.TestCase):
    def check(self, s):
        m, last = T.middle(s), None
        self.assertEqual(T.at(s, m), s.default)
        for i in range(101):
            v = T.at(s, i / 100)
            if not GP.same(s, v):
                GP.takes(s, v)
            inside = s.least <= s.default <= s.most
            if inside and last is not None:
                self.assertGreaterEqual(v, last - 1e-5 * abs(last), (s, i))
            last = v
            if inside and s.type == "float" and abs(i / 100 - m) > .02:
                self.assertAlmostEqual(T.spot(s, v), i / 100, delta=.02, msg=str((s, i, v)))
        self.assertTrue(0 <= T.spot(s, s.default) <= 1)

    def test_made_up(self):
        for d, a, b in ((.35, 0, 1), (.1, 0, 100), (1, 0, 10000), (.008, 0, 1), (0, 0, 1), (1, 0, 1), (-10, -50, 5), (1.3, 0, 2)):
            self.check(setting(d, a, b))
        for d, a, b in ((1, 0, 50), (4, 0, 4), (0, 0, 3)):
            self.check(setting(d, a, b, "int"))

    def test_twice_is_halfway(self):
        self.assertAlmostEqual(T.at(setting(.1, 0, 100), .75), .2, delta=.06)
        self.assertEqual((T.at(setting(.35, 0, 1), 0), T.at(setting(.35, 0, 1), 1)), (0, 1))

    def test_outside_its_range(self):
        s = setting(3.0, 0.0, 2.0)
        self.assertTrue(all(T.at(s, t / 10) == 3.0 or 0 <= T.at(s, t / 10) <= 2 for t in range(11)))

    @unittest.skipUnless(GAME, "no game")
    def test_every_setting_of_the_game(self):
        n = 0
        for s, *_ in GP.Game(GAME).all_settings():
            if s.type != "bool" and s.least is not None and s.most is not None and s.most > s.least and s.where is not None:
                self.check(s)
                n += 1
        self.assertGreater(n, 10000)


class Groups(unittest.TestCase):
    def test_only_where_the_game_says_nothing(self):
        from nhl27core import tuningtext as TT
        name, mine = next(iter(TT._groups().items()))
        self.assertEqual((TT.group(name, ""), TT.group(name, "AI/Own"), TT.group("gNobody", "")), (mine, "AI/Own", ""))

    @unittest.skipUnless(GAME, "no game")
    def test_in_the_game(self):
        from nhl27core import tuningtext as TT
        rows = {s.name: g for s, g, _ in GP.Game(GAME).all_settings()}
        self.assertEqual([n for n in TT._groups() if rows.get(n, "x")], [])
        other = lambda f: sum(TT.area(f(n, g)) == "Other" for n, g in rows.items())
        print("Other before", other(lambda n, g: g), "now", other(TT.group), "| areas", len({TT.area(TT.group(n, g)) for n, g in rows.items()}), "before", len({TT.area(g) for g in rows.values()}))


if __name__ == "__main__":
    unittest.main()
