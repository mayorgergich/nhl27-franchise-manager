"""Edited score clocks: made-up files, and with NHL27FM_TEST_GAME set to a game folder (not packed) also that game's own clock, in a
second folder beside a made-up copy of nothing: the game is only read. python -m unittest"""
import io
import json
import os
import random
import struct
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nhl27core.gamefiles import gamefolder as F, scorebug as S        # noqa: E402

GAME = os.environ.get("NHL27FM_TEST_GAME")
TEXT = b"ScoreclockWdgt"
CODE = (struct.pack("<HH", 16, 46) + b"\x02\x07" + b"\0\0" + b"\x02" + bytes([len(TEXT)]) + TEXT + b"\x02\x16\x01" + b"\0" + b"\x02\x07\x01\x01"
        + b"\x01\x00\x00\x01\x00" + b"\0" + b"\0" + b"\x01\x00\x00" + b"\x01\x00\x01\x01\x00\x01\x01\x47\x00\x00")


def tag(kind, data):
    return struct.pack("<HI", kind << 6 | 63, len(data)) + data


def swf(*more, code=CODE, version=14, packed=True):
    body = b"\x08\x00\x00\x3c\x01\x00" + tag(77, b"who made it" * 9) + tag(82, b"\1\0\0\0clock\0" + code) + b"".join(more) + b"\0\0"
    head = struct.pack("<I", len(body) + 8)
    return (b"CWS" + bytes([version]) + head + zlib.compress(body)) if packed else b"FWS" + bytes([version]) + head + body


def noise(n):
    return random.Random(n).randbytes(n)


class Place(unittest.TestCase):
    SPOT = b'{\n        "name": "NewScoreClock",\n        "x": 40.0,\n        "y": 36.0\n}'
    FADE = b'{"overlayName": "GameClock", "entityOverlap": {"hitBox": {"x": 0.0237, "y": 0.0617, "width": 0.3, "height": 0.2}}}, {"overlayName": "Other", "entityOverlap": {"hitBox": {"x": 0.5000}}}'

    def test_moved(self):
        new = S._spot(self.SPOT, 0, 1034)
        self.assertEqual((len(new), json.loads(new)), (len(self.SPOT), {"name": "NewScoreClock", "x": 0.0, "y": 1034.0}))
        fade = S._fading(self.FADE, (2, 2, 0, 0))
        self.assertEqual(len(fade), len(self.FADE))
        one, two = json.loads(b"[" + fade + b"]")
        self.assertEqual((one["entityOverlap"]["hitBox"], two["entityOverlap"]["hitBox"]), ({"x": 2, "y": 2, "width": 0, "height": 0}, {"x": .5}))

    def test_unknown(self):
        for f, *a in ((S._spot, b"{}", 0, 0), (S._spot, self.SPOT * 2, 0, 0), (S._fading, b"{}", (0, 0, 0, 0)), (S._fading, self.FADE.replace(b'"height": 0.2', b""), (0, 0, 0, 0))):
            self.assertRaises(S.ScorebugError, f, *a)


class Files(unittest.TestCase):
    def test_good(self):
        for packed in (True, False):
            self.assertEqual(S.check(swf(packed=packed), swf()), {"version": 14, "code": 1, "changed": 0})
        other = CODE.replace(b"\x02\x07\0\0", b"\x02\x09\0\0", 1)
        self.assertEqual(S.check(swf(code=other), swf())["changed"], 1)

    def test_refused(self):
        good = swf()
        bad = {"no swf": b"PNG" + good[3:], "empty": b"", "cut off": good[:-9], "wrong length": good[:4] + struct.pack("<I", 99) + good[8:],
               "another game": swf(version=10), "no clock": swf(code=CODE.replace(TEXT, b"SomethingOther")), "code cut": swf(code=CODE[:-1]), "code longer": swf(code=CODE + b"\0"),
               "text number": swf(code=CODE.replace(b"\x02\x16\x01", b"\x02\x16\x05")), "garbage": swf(code=noise(300)), "huge": good[:4] + struct.pack("<I", 1 << 30) + good[8:]}
        for name, data in bad.items():
            with self.subTest(name), self.assertRaises(S.ScorebugError):
                S.check(data, good)

    def test_exact_size(self):
        version, body = S.unpack(swf(tag(700, noise(5000))))
        least = len(S.pack(version, body))
        done = 0
        for size in range(least + 1, least + 60):
            got = S.fit(swf(tag(700, noise(5000))), size)
            if got is not None:
                self.assertEqual((len(got), S.unpack(got)[0]), (size, version))
                self.assertIn(S.unpack(got)[1], (body, S.smaller(body)))
                done += 1
        self.assertGreater(done, 50)
        self.assertIsNone(S.fit(swf(tag(700, noise(5000))), 2000))

    def test_filler(self):
        for n in [0, 5, 6, 7, *range(9, 300)]:
            c = zlib.compressobj()
            data = c.compress(b"abc") + c.flush(zlib.Z_FULL_FLUSH) + S._filler(n) + b"\x03\0" + struct.pack(">I", zlib.adler32(b"abc"))
            self.assertEqual((len(S._filler(n)), zlib.decompress(data)), (n, b"abc"))
        self.assertEqual([n for n in range(1, 40) if S._filler(n) is None], [1, 2, 3, 4, 8])

    def test_pictures_stay(self):
        picture = b"\1\0\5\x08\0\x08\0" + zlib.compress(bytes(range(256)), 1)
        body = S.unpack(swf(tag(36, picture)))[1]
        small = S.smaller(body)
        self.assertLess(len(small), len(body))
        kinds = {k: small[a:b] for k, _, a, b in S.parts(small)}
        self.assertEqual(zlib.decompress(kinds[36][7:]), bytes(range(256)))
        self.assertNotIn(77, kinds)

    def test_packs(self):
        def pack(items, files):
            b = io.BytesIO()
            with zipfile.ZipFile(b, "w") as z:
                z.writestr("manifest.json", json.dumps({"Format": 1, "Items": items}))
                for n, d in files.items():
                    z.writestr(n, d)
            return b.getvalue()
        item = {"Kind": "legacy", "Name": S.NAME, "File": "items/001.swf"}
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "x.nhl27mod"
            for data in (swf(), pack([{"Kind": "texture", "Name": "a", "File": "b"}, item], {"items/001.swf": swf()})):
                p.write_bytes(data)
                self.assertEqual(S.load(p), swf())
            for data in (pack([], {}), pack([item], {}), b"PK\3\4nothing", pack({"no": 1}, {})):
                p.write_bytes(data)
                with self.assertRaises(S.ScorebugError):
                    S.load(p)

    def test_only_its_own_folder(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t) / "mine"
            d.mkdir()
            (d / "keep.txt").write_text("x")
            with self.assertRaises(F.FolderError):
                F.remove(d)
            self.assertTrue((d / "keep.txt").is_file())
            self.assertIsNone(F.state(d))
            for bad in (d, d / "in", Path(t)):
                with self.assertRaises(F.FolderError):
                    F.make(d, bad, swf())


class Remove(unittest.TestCase):
    def test_a_file_in_use(self):
        """Windows does not delete a file that is open: the folder still goes as a whole, and the rest the next time."""
        with tempfile.TemporaryDirectory() as t:
            f, unlink = Path(t) / "game", Path.unlink

            def fill(text):
                (f / "Data").mkdir(parents=True)
                for n in ("a", "Data/b", F.MARK):
                    (f / n).write_text(text)
            fill("1")
            with mock.patch.object(Path, "unlink", lambda p, *a, **k: (_ for _ in ()).throw(PermissionError("in use")) if p.name == "a" else unlink(p, *a, **k)):
                F.remove(f)
                self.assertFalse(f.exists())
                fill("2")                                   # the next one has its place at once
                F.remove(f)
                self.assertFalse(f.exists())
                self.assertEqual(len(list(Path(t).iterdir())), 2)
                self.assertTrue(all((p / F.MARK).is_file() for p in Path(t).iterdir()))
            (Path(t) / "game.old9").mkdir()                 # not made by this app
            F.remove(f)
            self.assertEqual([p.name for p in Path(t).iterdir()], ["game.old9"])
            fill("3")
            with mock.patch.object(Path, "rename", side_effect=PermissionError("in use")), self.assertRaises(F.FolderError):
                F.remove(f)
            self.assertEqual((f / "a").read_text(), "3")    # nothing lost


@unittest.skipUnless(GAME and (Path(GAME) / "Patch/Ps5").is_dir(), "set NHL27FM_TEST_GAME to an unpacked game folder")
class RealGame(unittest.TestCase):
    def test_second_folder(self):
        clock = S.original(GAME)
        self.assertGreater(S.check(clock, clock)["code"], 400)
        version, body = S.unpack(clock)
        end = S.parts(body)[-1][1]
        big = S.pack(version, body[:end] + tag(777, noise(4000)) + body[end:])
        before = F.signature(GAME)
        with tempfile.TemporaryDirectory(dir=os.environ.get("NHL27FM_TEST_ROOM")) as t:
            out = Path(t) / "game"
            for data, archives in ((S.pack(version, body), 1), (big, 2)):
                info = F.make(GAME, out, data, "test")
                self.assertEqual((len(info["files"]), F.state(out)["old"]), (archives, False))
                self.assertIn(S.unpack(S.original(out))[1], (S.unpack(data)[1], S.smaller(S.unpack(data)[1])))
                for a in info["files"]:
                    self.assertFalse((out / a).is_symlink())
                    self.assertNotEqual((out / a).stat().st_ino, (Path(GAME) / a).stat().st_ino)
                with S.GameFiles(GAME, S.COLLECTOR) as g, S.GameFiles(out, S.COLLECTOR) as n:        # every other file of the list is as it was
                    self.assertEqual(list(g._files), list(n._files))
                    moved = [x for x in g._files if g._files[x] != n._files[x]]
                    self.assertEqual(moved, [S.NAME] if archives == 2 else [])
                    same = [x for x in g._files if "/debug/" not in x and x != S.NAME and g._files[x][0] == g._files[S.NAME][0]]
                    self.assertFalse([x for x in same if g.read(x) != n.read(x)])
            F.remove(out)
            self.assertFalse(out.exists())
        self.assertEqual((S.original(GAME), F.signature(GAME)), (clock, before))


if __name__ == "__main__":
    unittest.main()
