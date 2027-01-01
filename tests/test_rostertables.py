"""Team values and jersey menus of a custom roster: a small made-up database, and with NHL27FM_TEST_GAME set also the game's own
default roster. python -m unittest"""
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nhl27core import gamedata, rostertables as RT, tdb          # noqa: E402

NAMES = {"ttOk": {"qEfv": ["index", 0], "city": ["cityname", 0], "colr": ["feprimarycolor", 0], "sign": ["rivalteam", 0]},
         "wgjx": {k: [k2, 0] for k, k2 in (("team", "teamid"), ("styl", "style"), ("arti", "teamartid"), ("vari", "variant"), ("orde", "orderid"),
                                          ("defa", "isdefault"), ("locs", "locstring"), ("ligh", "islightcolor"))}}


def table(fields, rows):
    bit, defs, at = 0, b"", {}
    for code, kind, bits in fields:
        defs += struct.pack("<II4sI", kind, bit, code[::-1].encode(), bits)
        at[code], bit = (bit, bits), bit + bits
    size, recs = (bit + 7) // 8, b""
    for r in rows:
        v = 0
        for code, x in r.items():
            b, n = at[code]
            v |= (int.from_bytes(x.encode(), "little") if isinstance(x, str) else x & (1 << n) - 1) << b
        recs += v.to_bytes(size, "little")
    return struct.pack("<IIIIHHIBBHII", 2, size, bit - 1, 0, len(rows) + 2, len(rows), 0, len(fields), 0, 0, 0, 0) + defs + recs + bytes(2 * size + 4)


def database():
    teams = table([("city", 0, 80), ("qEfv", 3, 10), ("colr", 3, 24), ("sign", 2, 6)],
                  [{"qEfv": 5, "city": "Alba", "colr": 0x112233, "sign": -1}, {"qEfv": 4, "city": "Bree", "colr": 7, "sign": 3}])
    line = lambda team, v, o, d, loc, li: {"team": team, "styl": 2, "arti": 1, "vari": v, "orde": o, "defa": d, "locs": loc, "ligh": li}      # noqa: E731
    menus = table([("team", 3, 10), ("styl", 3, 2), ("arti", 3, 10), ("vari", 3, 5), ("orde", 3, 8), ("defa", 3, 1), ("locs", 3, 4), ("ligh", 3, 1)],
                  [line(5, 0, 1, 1, 1, 1), line(5, 1, 0, 1, 0, 0), line(5, 2, 2, 0, 6, 0), line(4, 0, 0, 1, 0, 0), line(4, 1, 1, 0, 2, 1)])
    parts, index, body = [("ttOk", teams), ("wgjx", menus)], b"", b""
    for name, b in parts:
        index += name[::-1].encode() + struct.pack("<I", len(body))
        body += b
    out = bytearray(struct.pack("<2sHIIIII", b"DB", 0x800, 0, 28 + len(index) + len(body), 0, 2, 0) + index + bytes(4) + body)
    tdb.fix_crcs(out)
    return bytes(out)


class Small(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(gamedata, "load", lambda name: NAMES)
        p.start()
        self.addCleanup(p.stop)
        self.dec = database()

    def value(self, dec, row, name):
        return RT.read(tdb.TDB(dec).table("ttOk"), RT.codes("ttOk"), row, name)

    def test_lowest(self):
        """A field whose lowest value is -1 keeps 0 for it."""
        names = {**NAMES, "ttOk": {**NAMES["ttOk"], "colr": ["feprimarycolor", -1]}}
        with mock.patch.object(gamedata, "load", lambda name: names):
            self.assertEqual(self.value(self.dec, 1, "feprimarycolor"), 6)
            got = RT.cells(self.dec, {("ttOk", 1, "feprimarycolor"): -1})
            self.assertEqual((self.value(got, 1, "feprimarycolor"), RT.wrong(got, {("ttOk", 1, "feprimarycolor"): -1})), (-1, []))
        self.assertEqual(self.value(got, 1, "feprimarycolor"), 0)

    def test_cells(self):
        want = {("ttOk", 0, "cityname"): "Québec", ("ttOk", 0, "feprimarycolor"): 0xFF8000, ("ttOk", 1, "rivalteam"): -5}
        got = RT.cells(self.dec, want)
        self.assertTrue(tdb.crcs_ok(got))
        self.assertEqual(RT.wrong(got, want), [])
        self.assertEqual(len(RT.wrong(self.dec, want)), 3)
        self.assertEqual((self.value(got, 1, "cityname"), self.value(got, 1, "feprimarycolor"), self.value(got, 0, "rivalteam")), ("Bree", 7, -1))
        back = {("ttOk", 0, "cityname"): "Alba", ("ttOk", 0, "feprimarycolor"): 0x112233, ("ttOk", 1, "rivalteam"): 3}
        self.assertEqual(RT.cells(got, back), self.dec)                                  # not one other bit was touched

    def test_refused(self):
        for key, value in ((("ttOk", 0, "cityname"), "x" * 10), (("ttOk", 0, "cityname"), " "), (("ttOk", 0, "cityname"), "a\nb"), (("ttOk", 0, "feprimarycolor"), 1 << 24),
                           (("ttOk", 0, "feprimarycolor"), -1), (("ttOk", 0, "rivalteam"), 32), (("ttOk", 0, "feprimarycolor"), True), (("ttOk", 2, "cityname"), "No"),
                           (("ttOk", 0, "index"), 1), (("ttOk", 0, "nothing"), 1), (("wgjx", 0, "teamid"), 1)):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                RT.cells(self.dec, {key: value})
        self.assertEqual(self.value(RT.cells(self.dec, {("ttOk", 0, "cityname"): "x" * 9}), 0, "cityname"), "x" * 9)

    def test_menu(self):
        self.assertEqual([(x["key"], x["home"], x["away"]) for x in RT.menu(self.dec, 5)], [("2_1_1", True, False), ("2_1_0", False, True), ("2_1_2", False, False)])
        got = RT.arrange(self.dec, 5, ["2_1_2", "2_1_0", "2_1_1"])
        self.assertTrue(tdb.crcs_ok(got))
        self.assertEqual([(x["key"], x["home"], x["away"]) for x in RT.menu(got, 5)], [("2_1_2", True, False), ("2_1_0", False, True), ("2_1_1", False, False)])
        t, c = tdb.TDB(got).table("wgjx"), RT.codes("wgjx")
        self.assertEqual([t.get(i, c["locstring"]) for i in range(3)], [RT.AWAY, RT.ALTERNATE, 6])
        self.assertEqual(RT.menu(got, 4), RT.menu(self.dec, 4))
        self.assertEqual(RT.arrange(self.dec, 5, ["2_1_1", "2_1_0", "2_1_2"]), self.dec)      # the order it has: nothing changes

    def test_a_name_stays_in_the_home_spot(self):
        t, c = tdb.TDB(self.dec).table("wgjx"), RT.codes("wgjx")
        named, i = bytearray(self.dec), next(i for i, (row, key) in enumerate(RT.JU._keys(t, c)) if (row, key) == (5, "2_1_2"))
        RT._write(named, t, i, t.f[c["locstring"]], 6, "locstring")
        tdb.fix_crcs(named)
        names = lambda dec: {key: tdb.TDB(dec).table("wgjx").get(n, c["locstring"]) for n, (row, key) in enumerate(RT.JU._keys(t, c)) if row == 5}     # noqa: E731
        got = RT.arrange(bytes(named), 5, ["2_1_2", "2_1_1", "2_1_0"])
        self.assertEqual(names(got), {"2_1_2": 6, "2_1_1": RT.AWAY, "2_1_0": RT.ALTERNATE})
        self.assertEqual([(x["home"], x["away"]) for x in RT.menu(got, 5)], [(True, False), (False, True), (False, False)])
        self.assertEqual(RT.arrange(got, 5, ["2_1_1", "2_1_0", "2_1_2"]), bytes(named))                # and back

    def test_menu_refused(self):
        for team, order in ((5, ["2_1_1", "2_1_0"]), (5, ["2_1_1", "2_1_0", "2_1_0"]), (5, ["2_1_1", "2_1_0", "2_1_9"]), (9, []), (4, ["2_1_0", "2_1_1"])):
            with self.subTest(team=team, order=order), self.assertRaises(ValueError):
                RT.arrange(self.dec, team, order)


@unittest.skipUnless(os.environ.get("NHL27FM_TEST_GAME"), "set NHL27FM_TEST_GAME to the game folder")
class RealGame(unittest.TestCase):
    """The default roster of the game: every field of the page is there, and a change moves nothing else."""
    def test_default_roster(self):
        from nhl27core.container import read_slot
        from nhl27core.gamefiles import build
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(os.environ, {"NHL27FM_GAMEDATA": str(Path(t) / "gd")}):
            build.build(os.environ["NHL27FM_TEST_GAME"], Path(t) / "gd")
            dec = bytes(read_slot(gamedata.default_roster()).dec)
            db = tdb.TDB(dec)
            for table_, name, _, kind in RT.TEAM_FIELDS:
                self.assertEqual(db.table(table_).f[RT.codes(table_)[name]]["type"] == 0, kind == "text", name)
            sorted_, left = 0, []
            for team in RT.rows(db.table("ttOk"), RT.codes("ttOk")):
                order = [x["key"] for x in RT.menu(dec, team)]
                try:
                    same = RT.arrange(dec, team, order)
                except ValueError:
                    left.append(team)
                    continue
                self.assertEqual(same, dec)
                sorted_ += 1
                if team < 32:
                    self.assertEqual([x["key"] for x in RT.menu(RT.arrange(dec, team, order[::-1]), team)], order[::-1])
            self.assertFalse([x for x in left if x < 32])
            gear, jerseys = db.table(RT.GEAR), db.table(RT.JERSEY)
            for club in range(32):                           # the home and away jersey of every NHL club have a helmet and gloves, and are not number 0 and 1
                pieces, spots = RT.gear(gear, club), {k: x["key"].split("_") for x in RT.menu(jerseys, club) for k in ("home", "away") if x[k]}
                self.assertEqual(set(spots), {"home", "away"})
                for era, _, number in spots.values():
                    self.assertGreater(int(number), 1)
                    for kind in (RT.HELMET, RT.GLOVES):
                        self.assertIsNotNone(RT.worn(pieces, kind, int(era), int(number)), (club, kind))
            print("menus that can be sorted:", sorted_, "left alone:", len(left))


if __name__ == "__main__":
    unittest.main()
