"""Own jerseys: their picture, their place in a roster and what the DESIGN page does with them. With NHL27FM_TEST_GAME also with the real
files: the game is only read. python -m unittest"""
import os
import random
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QObject, Signal                                       # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage                        # noqa: E402

from app import jerseyart as A, jerseydesign_page as D                           # noqa: E402
from nhl27core import gamedata, jerseybuild as JB, jerseyunlock as JU, rostertables as RT, tdb  # noqa: E402
from nhl27core.gamefiles import cloth as C, gamefolder as F, jerseykit as K, pictures as P   # noqa: E402
from nhl27core.gamefiles.archive import GameFiles, GameFilesError                # noqa: E402

GAME = os.environ.get("NHL27FM_TEST_GAME")
APP = QGuiApplication.instance() or QGuiApplication([])


def info(w, h, kind):
    d = bytearray(184)
    struct.pack_into("<HH", d, 4, 0, 0)
    d[0x0C] = kind
    return bytes(d)


def picture(w, h):
    """Flat areas, a slope and noise."""
    rng, out = random.Random(3), bytearray()
    for y in range(h):
        for x in range(w):
            out += bytes((200, 20, 40, 255)) if x < w // 2 else bytes((x % 256, y % 256, 90, 255)) if y < h // 2 else bytes((rng.randrange(40, 60), 90, 120, 255))
    return bytes(out)


class Blocks(unittest.TestCase):
    def test_there_and_back(self):
        w, h = 256, 128
        rgba = picture(w, h)
        data = P.encode1(w, h, rgba)
        self.assertEqual(len(data), w * h // 2)
        back = P._decode1(data, w // 4, h // 4, w // 128)
        self.assertEqual(back[3::4], b"\xff" * (w * h))                  # nothing see-through
        wrong = [abs(a - b) for a, b in zip(rgba, back)]
        self.assertLess(sum(wrong) / len(wrong), 4)
        self.assertLess(max(abs(a - b) for a, b in zip(rgba[:40], back[:40])), 9)

    def test_sparse(self):
        w, h = 256, 128
        data = P.encode1(w, h, picture(w, h))
        whole = P._decode1(data, w // 4, h // 4, w // 128)
        with mock.patch.object(P, "size", lambda _: (w, h)):
            sw, sh, got = P.sparse(info(w, h, P.BC1), data, 2)
            cw, ch, cut = P.sparse(info(w, h, P.BC1), data, 1, (8, 4, 20, 9))
        self.assertEqual((sw, sh, cw, ch), (32, 16, 12, 5))
        self.assertTrue(all(got[4 * (y * sw + x):][:4] == whole[4 * (8 * y * w + 8 * x):][:4] for y in range(sh) for x in range(sw)))
        self.assertTrue(all(cut[4 * (y * cw + x):][:4] == whole[4 * (4 * (y + 4) * w + 4 * (x + 8)):][:4] for y in range(ch) for x in range(cw)))

    def test_sizes(self):
        self.assertRaises(ValueError, P.encode1, 100, 64, bytes(25600))
        self.assertRaises(ValueError, K.plan, None, 2, 7, b"short")

    def test_unpacked(self):
        def piece(n, codec=0):
            return struct.pack(">IBBH", n, codec, 0x70 | n >> 16, n & 0xFFFF) + bytes(n)
        new = P.unpacked(piece(40) + piece(24), bytes(range(64)))
        self.assertEqual(new, piece(40)[:8] + bytes(range(40)) + piece(24)[:8] + bytes(range(40, 64)))
        for old in (piece(40), piece(40) + piece(24, 15), piece(40) + piece(30)):
            self.assertRaises(GameFilesError, P.unpacked, old, bytes(64))


class Drawing(unittest.TestCase):
    def test_mix(self):
        mask = b"".join(bytes(c) + b"\xff" for c in ((255, 0, 0), (0, 255, 0), (0, 0, 255), (0, 0, 0)))
        im = A.Part([(4, 1, mask)]).mix([0xC8102E, 0xFFFFFF, 0x041E42], 0x123456)
        self.assertEqual([im.pixelColor(x, 0).name() for x in range(4)], ["#c8102e", "#ffffff", "#041e42", "#123456"])

    def test_logo(self):
        flat, art = A.blank(200, 200), QImage(40, 20, QImage.Format.Format_ARGB32_Premultiplied)
        art.fill(QColor("red"))
        logo = {"x": .5, "y": .25, "size": .2, "turn": 90}
        A.put(flat, art, logo)
        on = [(x, y) for x in range(200) for y in range(200) if flat.pixelColor(x, y).alpha() > 128]
        self.assertEqual((min(on), max(on)), ((90, 30), (109, 69)))           # 40 wide and 20 high, lying on its side
        self.assertTrue(A.hit(logo, .5, .5, .34) and not A.hit(logo, .5, .56, .25))

    def test_trim(self):
        im = A.blank(60, 40)
        for x in range(10, 30):
            im.setPixelColor(x, 7, QColor("blue"))
        self.assertEqual((A.trim(im).width(), A.trim(im).height(), A.trim(A.blank(9, 9)).isNull()), (20, 1, True))

    def test_upright(self):
        self.assertEqual([D.upright(*at) for at in ((.5, .74), (.5, .2), (.1, .5), (.9, .5), (.39, .5), (.61, .5))], [0, 180, 90, -90, 90, -90])
        self.assertTrue(all(D.upright(x, y) == turn for x, y, _, turn in D.SPOTS.values()))


class Cloth(unittest.TestCase):
    """A flat square as a jersey: its front towards us, the picture upright on it."""
    SHAPE = [([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [(0, 1), (1, 1), (1, 0), (0, 0)], (0, 1, 2, 0, 2, 3))]

    def test_relief(self):
        rng = random.Random(5)
        block = bytes((200, 40)) + (0b001_000 | 7 << 45).to_bytes(6, "little")        # the second pixel is the other end, the last the last step
        data = bytearray(rng.randbytes(64 * 64))
        data[0:16] = block + bytes((10, 250)) + (6 << 3 | 7 << 6).to_bytes(6, "little")
        w, h, right, up = C.relief(_relief(64, 64), bytes(data))
        self.assertEqual((w, h, len(right), len(up)), (64, 64, 4096, 4096))
        self.assertEqual((right[0], right[1], right[2], right[64 * 3 + 3]), (200, 40, 200, (200 + 6 * 40) // 7))
        self.assertEqual((up[0], up[1], up[2]), (10, 0, 255))
        self.assertRaises(GameFilesError, C.relief, _relief(64, 64), bytes(100))
        self.assertRaises(GameFilesError, C.relief, b"", b"")

    def test_places(self):
        at = C.View(self.SHAPE, 0, tilt=0, rim=0).places(8, 8)
        self.assertEqual(list(at), list(range(64)))
        self.assertEqual(set(C.View(self.SHAPE, 180, tilt=0, rim=0).places(8, 8)), {64})      # from behind: nothing

    def test_light(self):
        def light(x, y):
            plane = (4, 4, bytes(16 * [x]), bytes(16 * [y]))
            return C.View(self.SHAPE, 0, tilt=0).light(40, plane, (1, 1, b"\x80", b"\x80"))[0][20 * 40 + 20]
        even = light(128, 128)
        self.assertTrue(light(60, 128) > even > light(200, 128))             # leaning left, to the light
        self.assertTrue(light(128, 200) > even > light(128, 60))             # and up

    def test_side(self):
        n = 8
        at = C.View(self.SHAPE, 0, tilt=0, rim=0.2).places(n, n)
        glass = A.blank(4, 4)
        side = A.Side(at, glass, n, n)
        flat = A.blank(n, n)
        flat.fill(QColor("#336699"))
        flat.setPixelColor(4, 4, QColor("red"))
        got = side.show(flat)
        self.assertEqual((got.pixelColor(0, 0).alpha(), got.pixelColor(3, 3).name()), (0, "#336699"))
        self.assertEqual(sum(got.pixelColor(x, y).name() == "#ff0000" for x in range(n) for y in range(n)), sum(i == 36 for i in at))
        self.assertEqual((side.place(0, 0), side.place(0.5, 0.5) is None), (None, False))
        half = side.smaller(2)
        self.assertEqual((half.size, half.show(flat).width()), (4, 4))
        small = side.smaller(2, 4)
        self.assertTrue(all(i <= 16 for i in small.at))
        side.rest()
        self.assertEqual(side.show(flat), got)

    def test_shade(self):
        glass = A.Side.washed(bytes([255, 128, 0, 255]), bytes([0, 0, 0, 255]), 4, 1)
        self.assertEqual([glass.pixelColor(x, 0).alpha() for x in range(4)], [0, 127, 255, 255])
        self.assertGreater(glass.pixelColor(3, 0).lightness(), 200)

    def test_seams(self):
        w = h = 100
        flat = bytes([128]) * (w * h)
        self.assertEqual(A.relief(w, h, flat, flat).pixelColor(50, 70).alpha(), 0)
        right = bytearray(flat)
        for x, y in ((50, 70), (50, 10)):
            right[y * w + x] = 30                                             # leaning left, on the front and on the back
        im = A.relief(w, h, bytes(right), flat)
        front, back = im.pixelColor(50, 70), im.pixelColor(50, 10)
        self.assertTrue(front.alpha() > 0 and front.red() > 250)
        self.assertTrue(back.alpha() > 0 and back.red() == 0)                  # the back lies upside down


def _relief(w, h):
    d = bytearray(184)
    d[0x0C] = C.RELIEF
    struct.pack_into("<HH", d, 0x16, w, h)
    return bytes(d)


class Unlock(QObject):
    """As much of app.jerseyunlock_page as the DESIGN page uses, without a roster."""
    changed = Signal()
    _dec, _owners, _room, _out, _add = b"", {}, 0, [], []
    _teams = staticmethod(lambda: {15: "MONTREAL CANADIENS · NHL", 3: "BUFFALO SABRES · NHL"})
    _order_team = staticmethod(lambda: 15)
    refresh = staticmethod(lambda: None)


class Bug(QObject):
    changed = Signal()
    _busy, _msg, _ok = "", "", True


class Page(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.bug = Bug()
        self.bug.folder = lambda: self.home / "none"
        self.settings = {}
        self.b = SimpleNamespace(home=SimpleNamespace(root=self.home, settings=lambda: self.settings))
        self.m = self.make()

    def make(self):
        m = D.JerseyMaker(self.b, Unlock(), self.bug)
        m._options = {"designs": [{"cut": c, "id": n, "zones": 3, "tie": n == 9} for c in (2, 1) for n in (7, 8, 9)], "fonts": [{"id": 0, "zones": 2}, {"id": 4, "zones": 2}], "socks": [{"id": 1, "zones": 3}], "pants": [{"id": 0, "zones": 1}],
                      "logos": [{"id": 5, "name": "carolina", "zones": 4, "fixed": False}]}
        m._ask = lambda key, make: m._mem.get(key)                              # nothing is read
        return m

    def logo(self, name="crest.png"):
        im = QImage(64, 64, QImage.Format.Format_ARGB32)
        im.fill(QColor("green"))
        im.save(str(self.home / name))
        return str(self.home / name)

    def test_folders(self):
        m = self.m
        m.create()
        m.rename("Winter: Classic?")
        m.addPicture(self.logo())
        m.copy()
        folders = sorted(p.name for p in (self.home / "custom/jerseys").iterdir())
        self.assertEqual(folders, ["Winter Classic", "Winter Classic 2"])
        self.assertTrue(all((self.home / "custom/jerseys" / f / "crest.png").is_file() for f in folders))
        a, b = m._all.values()
        self.assertEqual(((a["variant"], a["slot"]), b["design"], b["was"], b["used"]), ((30, 7), 7, [], False))
        self.assertTrue(b["variant"] == 31 and b["slot"] == 8)                # a free picture of the same kind, not the laced one
        m.flush()
        again = self.make()
        self.assertEqual(again._all, m._all)
        again.remove()
        self.assertEqual(len(again._all), 1)

    def test_no_place_left(self):
        self.m.create()
        for _ in range(4):
            self.m.copy()
        self.assertEqual((len(self.m._all), self.m._ok), (3, False))

    def test_broken_file(self):
        f = self.home / "custom/jerseys/x"
        f.mkdir(parents=True)
        (f / "jersey.json").write_text('{"team": "no", "cut": 2, "colours": {"jersey": [1, 99999999999], "other": [1]}, "logos": [5, {"x": "a", "size": 0.3}], "was": []}')
        (self.home / "custom/jerseys/y").mkdir()
        (self.home / "custom/jerseys/y/jersey.json").write_text("{")
        d = self.make()._all
        self.assertEqual((list(d), d["x"]["team"], len(d["x"]["logos"]), d["x"]["logos"][0]["size"], set(d["x"]["colours"])), (["x"], -1, 1, .3, set(JB.PARTS)))

    def test_logos(self):
        m = self.m
        m.create()
        m.addPicture(self.logo())
        m.toSpot("LEFT SLEEVE")
        m.copyLogo(True)
        a, b = m._j()["logos"]
        self.assertAlmostEqual(a["x"] + b["x"], 1)
        self.assertEqual((a["turn"], b["turn"]), (-90, 90))
        m.setTurn(10)
        self.assertEqual((b["turn"], round(m._logo_info(m._j())["turn"])), (100, 10))
        m.undo()
        self.assertEqual(m._j()["logos"][1]["turn"], 90)
        m.setSize(9)
        self.assertEqual(m._j()["logos"][1]["size"], D.SIZES[1])
        m._view, m._tab = "flat", "logos"
        m.toSpot("CHEST")
        self.assertTrue(m.grab(.5, .742))
        m.drag(.1, .5)                                                        # from the chest onto a sleeve
        self.assertEqual((m._now_logo()["x"], m._now_logo()["turn"]), (.1, 90))
        m.drop()
        self.assertFalse(m.grab(.5, .1))

    def test_state(self):
        m = self.m
        m.create()
        self.assertEqual((m.state(), m._in_game()), ("", True))               # never in a roster: the game needs nothing
        m._j()["used"] = True
        was = m.state()
        self.assertEqual((bool(was), m._in_game()), (True, False))
        m.setColour("socks", 0, "#112233")
        self.assertEqual(m.state(), was)                                      # the socks' colours are in the roster
        m.setColour("jersey", 0, "#112233")
        self.assertNotEqual(m.state(), was)

    def test_start(self):
        """Once it is in the game folder the page says how the game has to be started."""
        m = self.m
        m.create()
        self.assertEqual(m.info["start"], "")                                  # not in a roster
        m._j()["used"] = True
        self.bug._game = lambda: self.home / "game"
        self.settings["jerseys_made"] = m.state()
        with mock.patch.object(D.GF, "state", lambda f: {"old": False}):
            for windows, game, want in ((False, "game", "START IT FROM"), (True, "game", "CHOOSE THIS GAME IN FACEOFF:"), (True, "none", "START IT FROM")):
                self.bug._game = lambda game=game: self.home / game
                with mock.patch.object(D.FO, "WINDOWS", windows):
                    self.assertTrue(m.info["start"].startswith(want), (windows, game))

    def test_online(self):
        """A jersey in the game folder stays out of online play."""
        from app.scorebug_page import ScorebugBoard
        fake = SimpleNamespace(root=lambda: "x", b=SimpleNamespace(home=SimpleNamespace(settings=lambda: {"jerseys_made": "1", "scorebug_made": "2"})))
        with mock.patch("app.scorebug_page.GF.state", lambda f: {"old": False}):
            self.assertEqual(ScorebugBoard.changes(fake), ["SCOREBUG", "JERSEYS"])


@unittest.skipUnless(GAME, "NHL27FM_TEST_GAME is not set")
class WithGame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from nhl27core import rosters as RS
        with GameFiles(GAME) as g:
            cls.o = K.options(g)
        cls.dec = bytes(RS.read_slot(gamedata.default_roster()).dec)

    def jersey(self, team, variant, **k):
        return {"team": team, "style": 2, "design": 7, "variant": variant, "tie": False, "font": 3, "sock": 1, "pant": 2, "light": False, "colours": {p: [0x112233, 0xFFFFFF] for p in JB.PARTS}, **k}

    def test_options(self):
        self.assertEqual({k: len(v) for k, v in self.o.items()}, {"designs": 89, "fonts": 43, "socks": 32, "pants": 20, "logos": 1087})

    def test_cloth(self):
        with GameFiles(GAME) as g:
            for cut, n in ((2, 7), (1, 4)):
                self.assertEqual([C.folds(g, cut)[0] >= 1024, C.shadows(g, cut)[:2], C.seams(g, cut, n)[:2]], [True, (512, 512), (2048, 2048)])
                at = C.View(K.mesh(g, cut), 0).places(100, 64)
                self.assertTrue(4000 < sum(i != 64 * 64 for i in at) < 9000)

    def test_roster(self):
        free = JB.numbers(self.dec, 15, 15)
        a, b, c = self.jersey(15, free[0]), self.jersey(15, free[1], style=1, design=4), self.jersey(0, free[0])
        got = JB.apply(self.dec, [a, b, c])
        self.assertEqual((JB.wrong(got, [a, b, c]), tdb.crcs_ok(got)), ([], True))
        self.assertEqual(set(JU.lines(got)) - set(JU.lines(self.dec)), {(j["team"], JB.address(j)) for j in (a, b, c)})
        new = {**a, "font": 9, "colours": {**a["colours"], "gloves": [5, 6]}}
        self.assertEqual(JB.wrong(got, [new]), [JB.address(a)])
        two = JB.apply(got, [new])
        self.assertEqual((JB.wrong(two, [new, b, c]), len(JU.lines(two))), ([], len(JU.lines(got))))
        out = JB.apply(two, [], [(j["team"], JB.address(j)) for j in (a, b, c)])
        for table in (JU.TABLE, RT.GEAR):                                     # every row of the game's own as before
            t, u = (tdb.TDB(x).table(table) for x in (self.dec, out))
            self.assertEqual([t.record_bytes(i) for i in range(t.cur_records)], [u.record_bytes(i) for i in range(u.cur_records)])
        self.assertRaises(ValueError, JB.apply, self.dec, [a, {**b, "variant": a["variant"]}])
        self.assertRaises(ValueError, JB.apply, self.dec, [self.jersey(15, 2)])
        self.assertNotIn((2, 7), JB.designs(got, [(j["team"], JB.address(j)) for j in (a, b, c)]) - JB.designs(self.dec))

    def test_game_folder(self):
        data = P.encode1(K.SIZE, K.SIZE, bytes((200, 20, 40, 255)) * K.SIZE ** 2)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "second" / "game"
            about = F.make(GAME, folder, None, "", jerseys={(2, 7): data, (1, 3): data})
            self.assertEqual((about["jerseys"], F.state(folder)["old"]), ([(1, 3), (2, 7)], False))
            with GameFiles(folder) as g, GameFiles(GAME) as own:
                for cut, n in ((2, 7), (1, 3)):
                    made = K._picture(g, f"{K._folder('jersey', cut, n)}_recolor1_player_team_brt")
                    self.assertEqual((made[0][0x0C], made[1] == data), (P.BC1_COLOUR, True))
                self.assertEqual(K._picture(g, f"{K._folder('jersey', 2, 8)}_recolor1_player_team_brt"), K._picture(own, f"{K._folder('jersey', 2, 8)}_recolor1_player_team_brt"))
            F.remove(folder)


if __name__ == "__main__":
    unittest.main()
