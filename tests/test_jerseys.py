"""The jersey lists: made-up clubs without a game, and with NHL27FM_TEST_GAME set to a game folder also that game's. python -m unittest"""
import os
import struct
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nhl27core import jerseys, media                                # noqa: E402
from nhl27core.gamefiles import jerseys as GJ, pictures             # noqa: E402
from nhl27core.gamefiles.archive import GameFiles, GameFilesError   # noqa: E402

GAME = os.environ.get("NHL27FM_TEST_GAME")


def mapping(names):
    """An asset like team_name_mapping: 0x58 bytes, the count, then pairs (distance to the name, number) and the names."""
    head, texts, pairs = bytes(0x5C) + struct.pack("<I", len(names)), b"", b""
    for i, n in enumerate(names):
        pairs += struct.pack("<QQ", 16 * (len(names) - i) + len(texts), i)
        texts += n.encode() + b"\0"
    return head + pairs + texts + bytes(64)


class Table:
    def __init__(self, rows):
        self.rows, self.cur_records = rows, len(rows)

    def get(self, i, f):
        return self.rows[i][f]

    text = get


class Game:
    """Two clubs: Owls (number 0, one jersey in no menu) and Foxes (number 1, also known as 3)."""
    def ebx(self, superbundle, ending):
        return mapping(["owls", "foxes", "nobody", "foxes"])

    def names_of(self, superbundle, start):
        for club, cut, variant in (("owls", "adidas", "home"), ("owls", "adidas", "five"), ("owls", "rbk", "special"), ("foxes", "rbk", "away")):
            for part in ("jersey_{}_{}_{}_player_team_brt", "pant_{}_{}_{}_player_team_brt"):
                yield f"{start}cup/{club}/{cut}/{variant}/" + part.format(cut, club, variant)
        yield f"{start}cup/larks/adidas/home/jersey_adidas_larks_home_player_team_brt"   # a club without a number
        yield f"{start}shared/owls/adidas/home/jersey_adidas_owls_home_player_team_brt"  # pieces, no club's jersey
        yield f"{start}cup/owls/adidas/six/pant_adidas_owls_six_player_team_brt"         # no jersey in it


META = [("wgjx", n, "stockteamjerseys", n, 0) for n in GJ.FIELDS]


def tables(rows):
    teams = [{"qEfv": 7, "nHXc": "Alba Owls", "rnOl": 0}, {"qEfv": 8, "nHXc": "Bree Foxes", "rnOl": 1}]
    both = {"ttOk": Table(teams), "wgjx": Table([dict(zip(GJ.FIELDS, r)) for r in rows])}
    return mock.Mock(table=both.__getitem__)


class JerseyTests(unittest.TestCase):
    ROWS = [(7, 2, 0, 1, 6, 1, 1), (7, 2, 0, 0, 0, 0, 1), (7, 2, 0, 9, 2, 2, 0), (8, 1, 3, 1, 1, 0, 1)]
    LOC = {"VINTAGE_2_0_1": "1999-00 Away", "VINTAGE_2_0_5": "Winter Game", "VINTAGE_9_9_9": "Not shown"}

    def catalog(self, rows=None):
        return GJ.catalog(Game(), META, self.LOC, tables(self.ROWS if rows is None else rows), media.norm)

    def test_catalog(self):
        got = self.catalog()
        self.assertEqual(got["clubs"]["alba owls"], {"menu": [["2_0_0", 0], ["2_0_1", 6]], "hidden": ["2_0_5", "1_0_special"]})
        self.assertEqual(got["clubs"]["bree foxes"], {"menu": [["1_3_1", 1]], "hidden": []})     # offered under the club's other number
        self.assertEqual(got["leagues"], {"cup": {
            "foxes": {"name": "Bree Foxes", "jerseys": [["1_3_1", 1, "rbk", "away"]]},
            "larks": {"name": "", "jerseys": [["", None, "adidas", "home"]]},
            "owls": {"name": "Alba Owls", "jerseys": [["2_0_0", 0, "adidas", "home"], ["2_0_5", None, "adidas", "five"], ["", None, "rbk", "special"]]}}})
        self.assertEqual(got["names"], {"2_0_1": "1999-00 Away", "2_0_5": "Winter Game"})

    def test_unknown_layouts(self):
        with self.assertRaises(GameFilesError):
            self.catalog(rows=[])
        with self.assertRaises(GameFilesError):
            GJ.folder_names(bytes(400))

    def test_page_list(self):
        with mock.patch.object(jerseys, "_data", self.catalog):
            self.assertEqual([(j["name"], j["cut"], j["hidden"]) for j in jerseys.club("Alba Owls")],
                             [("HOME", "NEWEST CUT", False), ("1999-00 AWAY", "NEWEST CUT", False), ("WINTER GAME", "NEWEST CUT", True),
                              ("SPECIAL", "REEBOK CUT", True)])
            self.assertEqual(jerseys.club("Unknown"), [])

    def test_every_league(self):
        jerseys.every.cache_clear()
        self.addCleanup(jerseys.every.cache_clear)
        with mock.patch.object(jerseys, "_data", self.catalog):
            cup, = jerseys.every()
        self.assertEqual((cup["name"], [c["name"] for c in cup["clubs"]]), ("CUP", ["ALBA OWLS", "BREE FOXES", "LARKS"]))
        every = [j for c in cup["clubs"] for j in c["jerseys"]]
        self.assertEqual(len({j["id"] for j in every}), 5)
        self.assertEqual([j["id"] for j in every if j["hidden"]], ["cup/owls/adidas/five", "cup/owls/rbk/special", "cup/larks/adidas/home"])
        self.assertEqual([jerseys._plain(f) for f in ("special_polarbear", "spengler_2", "wc_usa", "hc_kosice")], ["POLAR BEAR", "TEAM 2", "USA", "HC KOSICE"])

    def test_plain_names(self):
        self.assertEqual(media.plain("MALM\u04e6 Redhawks"), "malmo redhawks")           # the game's spelling, with a Cyrillic letter
        self.assertEqual(media.plain("Växjö, Ærø, Łódź"), "vaxjo, aero, lodz")

    def test_picture_numbers(self):
        for kind, rest, want in (("jersey", "2_27_0_5_ui_textures_common_brt", "2_27_5"), ("jersey", "2_27_1_5_ui_textures_common_brt", ""),
                                 ("jersey", "2_27_0_5_arena_graphics_textures_brt", ""), ("face", "123_x", "123"), ("logo", "x_1", "")):
            self.assertEqual(pictures._number(kind, rest), want)


@unittest.skipUnless(GAME, "set NHL27FM_TEST_GAME to the game folder")
class GameTests(unittest.TestCase):
    def test_game(self):
        from nhl27core.gamefiles.build import BUILDERS, Game as Opened
        g = Opened(GAME)
        self.addCleanup(g.files.close)
        got = BUILDERS["jerseys.json"](g)
        toronto = got["clubs"]["toronto maple leafs"]
        self.assertIn("2_27_5", toronto["hidden"])
        self.assertNotIn("2_27_5", [k for k, _ in toronto["menu"]])
        self.assertEqual(toronto["menu"][0], ["2_27_10", 0])
        every = [(lg, *j) for lg, clubs in got["leagues"].items() for c in clubs.values() for j in c["jerseys"]]
        self.assertEqual((len(every), sum(kind is None for _lg, _key, kind, _cut, _v in every)), (1972, 531))       # as in the jersey study
        self.assertEqual(sum(lg == "nhl" and kind is None for lg, _key, kind, _cut, _v in every), 39)
        cat = pictures.catalog(g.files)
        for kind, size in (("jersey", (320, 380)), ("jerseyxl", (512, 512))):
            w, h, px = pictures.read(GAME, cat, kind, "2_27_5")
            self.assertEqual((w, h), size)
            self.assertTrue(any(px[3::4]))


if __name__ == "__main__":
    unittest.main()
