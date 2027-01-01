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


KEEP = """
import csv, sys
from pathlib import Path
sys.path.insert(0, sys.argv[2])
from nhl27core import emulator, gamedata, jerseyunlock as JU, rostercsv as RC, rostermoves as RM, rosters as RS, store
d = Path(sys.argv[1])
home, saves = store.Home(d / "home"), d / "saves"
saves.mkdir()
folder = store.SaveFolder(home, saves, lock=lambda: emulator.LockState(False, None, [], []))
def save(r, name, *a, **kw):
    return RS.Roster(saves / RS.save_new(r, folder, home, name, *a, **kw)["slot"])
def table(r):
    t = r.db.table(JU.TABLE)
    return r.sd.dec[t.start:t.start + 40 + t.cur_records * t.rec_bytes]
first = RS.Roster(gamedata.default_roster())
add = [(15, "2_15_3"), (15, "0_3_3"), (7, "1_31_2")]
with_them = save(first, "unlocked", {}, jerseys=(add, ()))
assert set(JU.lines(with_them.sd.dec)) - set(JU.lines(first.sd.dec)) == set(add)
# ROSTERS mode: a rating, a trade and a new player
p = next(p for p in with_them.players if p.kind == "skater" and p.league == "NHL")
q = next(q for q in with_them.players if q.kind == "skater" and q.league == "NHL" and q.team != p.team and q.group == p.group)
club = RM.club(with_them.memberships(q))
edited = save(with_them, "edited", {p.pid: {"bEdA": 71}}, [{"op": "move", "pid": p.pid, "dst": club, "swap": q.pid},
              {"op": "create", "first": "Test", "last": "Skater", "template": q.pid, "team": None, "clearXf": False}])
assert table(edited) == table(with_them), "ROSTERS"
# the spreadsheet: out, one number changed, in again
sheet = RC.export(edited, d / "sheet")[0][0]
rows = list(csv.DictReader(open(sheet, encoding="utf-8-sig", newline="")))
for number in range(40, 99):                           # one that nobody of the club wears
    rows[0]["Number"] = str(number)
    with open(sheet, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, rows[0].keys())
        w.writeheader()
        w.writerows(rows[:1])
    got = RC.read(edited, [sheet])
    if got["edits"]:
        break
assert got["edits"], got
again = save(edited, "sheet", got["edits"], got["ops"])
assert table(again) == table(with_them), "CSV"
# out again: the game's own table, byte for byte
back = save(again, "back", {}, jerseys=((), add))
assert table(back) == table(first), "TAKE OUT"
print("ok")
"""


@unittest.skipUnless(GAME, "set NHL27FM_TEST_GAME to the game folder")
class KeepTests(unittest.TestCase):
    def test_other_saves_keep_the_jerseys(self):
        import subprocess
        import tempfile
        from nhl27core.gamefiles import build
        with tempfile.TemporaryDirectory() as t:
            build.build(GAME, Path(t) / "gd")
            out = subprocess.run([sys.executable, "-c", KEEP, t, str(Path(__file__).resolve().parents[1])], capture_output=True, text=True, encoding="utf-8",
                                 env={**os.environ, "NHL27FM_GAMEDATA": str(Path(t) / "gd"), "PYTHONIOENCODING": "utf-8"})
        self.assertEqual(out.stdout.strip(), "ok", out.stderr[-1500:])


class UnlockTests(unittest.TestCase):
    """Lines added to and taken out of the jersey menus of a made-up roster: Owls (picture number 5) and Foxes (6), eight free rows."""
    NAMES = [("teamid", 10), ("style", 2), ("teamartid", 15), ("variant", 9), ("fevariant", 9), ("variantleadingscorer", 9), ("jerseyindex", 3),
             ("orderid", 8), ("isdefault", 2), ("locstring", 4), ("active", 1), ("islockable", 1), ("ischampionsleague", 1), ("yearstart", 11),
             ("yearend", 11), ("variantlegend", 3), ("islightcolor", 1), ("helmetnumbers", 1)]

    def setUp(self):
        from tests import test_rosters as TR
        from nhl27core import jerseyunlock, tdb
        self.JU, self.tdb = jerseyunlock, tdb
        names = [*self.NAMES, ("scoreclockcolor", 16)]
        codes = {n: f"f{i:03}" for i, (n, _) in enumerate(names)}
        teams = {"0": {"name": "Owls", "leagueName": "NHL", "category": "pro"}, "1": {"name": "Foxes", "leagueName": "NHL", "category": "pro"},
                 "40": {"name": "Created", "leagueName": "", "category": "custom"}}
        files = {"field_names.json": {"wgjx": {c: [n, 0] for n, c in codes.items()}}, "roster_world.json": {"teams": teams}}
        schema = {"ttOk": [("row", "qEfv", 10), ("art", "rnOl", 15)], "wgjx": [(n, codes[n], b) for n, b in names]}

        def row(team, style, art, variant, index, **more):
            return {"teamid": team, "style": style, "teamartid": art, "variant": variant, "fevariant": variant, "variantleadingscorer": variant,
                    "jerseyindex": index, "orderid": index, "active": 1, "scoreclockcolor": 100 + team, **more}
        with mock.patch.object(TR, "SCHEMA", schema):
            self.dec = TR.database({"ttOk": [{"row": 0, "art": 5}, {"row": 1, "art": 6}, {"row": 40, "art": 7}],
                                    "wgjx": [row(0, 2, 5, 0, 0, isdefault=1), row(0, 2, 5, 1, 1, helmetnumbers=1, islightcolor=1), row(1, 1, 6, 0, 0), row(40, 0, 7, 0, 0)]})
        self.codes = codes
        p = mock.patch.object(jerseyunlock.gamedata, "load", files.__getitem__)
        p.start()
        self.addCleanup(p.stop)

    def get(self, dec, line, name):
        t = self.tdb.TDB(dec).table("wgjx")
        return t.get(self.JU.lines(dec).index(line), self.codes[name])

    def test_add(self):
        new = self.JU.apply(self.dec, [(0, "2_5_3"), (0, "1_9_2"), (1, "2_5_3")])
        self.assertTrue(self.tdb.crcs_ok(new))
        self.assertEqual(self.JU.lines(new), [(0, "2_5_0"), (0, "2_5_1"), (0, "2_5_3"), (0, "1_9_2"), (1, "1_6_0"), (1, "2_5_3"), (40, "0_7_0")])
        line = (0, "2_5_3")
        self.assertEqual([self.get(new, line, n) for n in ("jerseyindex", "orderid", "fevariant", "isdefault", "locstring", "helmetnumbers", "active")], [2, 2, 3, 0, 2, 1, 1])
        self.assertEqual(self.get(new, (1, "2_5_3"), "scoreclockcolor"), 101)       # the team's own, although the line comes from the Owls
        self.assertEqual(self.JU.room(new), self.JU.room(self.dec) - 3)
        self.assertEqual((self.JU.team_room(self.dec), self.JU.team_room(new)[0]), ({0: 6, 1: 7, 40: 7}, 4))       # jerseyindex has 3 bits here

    def test_take_out(self):
        new = self.JU.apply(self.JU.apply(self.dec, [(0, "2_5_3"), (1, "0_7_1")]), (), [(0, "2_5_3"), (1, "0_7_1")])
        self.assertEqual(new, self.dec)

    def test_refused(self):
        for add, out in (([(0, "2_5_0")], []), ([(0, "")], []), ([(9, "2_5_3")], []), ([], [(0, "2_5_3")]), ([(0, f"2_5_{n}") for n in range(2, 9)], []),
                         ([(t, f"2_5_{n}") for n in range(2, 7) for t in (0, 1)], [])):
            with self.subTest(add=add, out=out), self.assertRaises(ValueError):
                self.JU.apply(self.dec, add, out)

    def test_teams(self):
        self.assertEqual([t["label"] for t in self.JU.teams()], ["FOXES · NHL", "OWLS · NHL"])
        self.assertEqual(self.JU.owners(self.dec), {5: 0, 6: 1})


if __name__ == "__main__":
    unittest.main()
