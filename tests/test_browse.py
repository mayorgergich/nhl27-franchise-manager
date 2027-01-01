"""The sounds and pictures of the game: made-up ones, and with NHL27FM_TEST_GAME set to a game folder one of each list of that game.
python -m unittest"""
import os
import struct
import sys
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nhl27core import gamedata, rosterbatch                         # noqa: E402
from nhl27core.gamefiles import browse as B, pictures as P          # noqa: E402
from nhl27core.gamefiles.archive import GameFilesError              # noqa: E402
from unittest import mock                                           # noqa: E402

GAME = os.environ.get("NHL27FM_TEST_GAME")


def sound(codec, channels, packets, n):
    out = b"H" + (12).to_bytes(3, "big") + bytes([codec, channels - 1 << 2]) + struct.pack(">HI", 48000, 4 << 28 | n)
    for samples, p in packets:
        out += b"D" + (8 + len(p)).to_bytes(3, "big") + struct.pack(">I", samples) + p
    return out + b"E" + (8).to_bytes(3, "big") + bytes(4)


class Sounds(unittest.TestCase):
    def test_opus(self):
        packet = bytes([0x08]) + bytes(300)                                             # 20 ms
        s = sound(15, 1, [(648, packet), (960, packet)], 1608)
        found = B.streams(bytes(8) + s + s)
        self.assertEqual([(x["at"], x["size"], x["channels"], round(x["seconds"], 4)) for x in found], [(8, len(s), 1, 0.0335), (8 + len(s), len(s), 1, 0.0335)])
        end, ogg = B.wrap(s)
        self.assertEqual((end, ogg.count(b"OggS"), ogg[28:36], struct.unpack_from("<H", ogg, 38)[0]), (".ogg", 4, b"OpusHead", 312))
        last = ogg.rindex(b"OggS")
        self.assertEqual(struct.unpack_from("<q", ogg, last + 6)[0], 1608 + 312)

    def test_refused(self):
        for s in (sound(13, 1, [(256, b"\0\0" + bytes(50))], 256), sound(4, 1, [(1, b"x")], 1), sound(15, 1, [], 0)):
            with self.assertRaises(GameFilesError):
                B.wrap(s)
        self.assertEqual(B.streams(bytes(100)), [])


class Pictures(unittest.TestCase):
    def test_small_kind(self):
        """128 x 64, each block in one colour that says where it lies in the file."""
        info = bytearray(0xB8)
        info[0x0C] = P.BC1
        struct.pack_into("<HH", info, 0x16, 128, 64)
        red = lambda i: (i & 31) << 11                                                  # noqa: E731
        w, h, px = P.image(bytes(info), b"".join(struct.pack("<HHI", red(i), 0, 0) for i in range(512)))
        self.assertEqual((w, h, len(px)), (128, 64, 128 * 64 * 4))
        got = [px[4 * 4 * x] >> 3 for x in range(8)]
        self.assertEqual(got, [0, 1, 8, 9, 16, 17, 24, 25])                            # as the game stores the columns
        self.assertEqual(px[128 * 4 * 4] >> 3, 2)                                       # one block down

    def test_png(self):
        data = P.png(3, 2, bytes(range(32)) * 2)                                        # whole blocks are four wide
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        at = data.index(b"IDAT")
        raw = zlib.decompress(data[at + 4:at + 4 + struct.unpack_from(">I", data, at - 4)[0]])
        self.assertEqual((len(raw), raw[1:13]), (26, bytes(range(12))))

    def test_names(self):
        for n in ("t27_ui_textures_common_brt", "t27_arena_graphics_textures_brt", "t27_ui_realm_textures_team_logos_brt", "t27_arenagraphics"):
            self.assertEqual(B.SUFFIX.sub("", n), "t27")

    def test_csv(self):
        self.assertEqual(B.to_csv(["a", "b"], [["é", 'x"y']]), b'\xef\xbb\xbfa,b\r\n\xc3\xa9,"x""y"\r\n')


class Names(unittest.TestCase):
    def test_called(self):
        with mock.patch.object(gamedata, "load", lambda n: {"staal": [10762, 33469]}):
            self.assertEqual([rosterbatch.called(x) for x in (" STAAL", "Nobody")], [{"surnameid": 10762, "audioid": 33469}, {"surnameid": 1, "audioid": 0}])
        with mock.patch.object(gamedata, "load", side_effect=FileNotFoundError):
            self.assertEqual(rosterbatch.called("Staal"), {"surnameid": 1, "audioid": 0})


@unittest.skipUnless(GAME, "set NHL27FM_TEST_GAME to the game folder")
class RealGame(unittest.TestCase):
    def setUp(self):
        self.b = B.Browser(GAME)
        self.addCleanup(self.b.close)

    def test_lists(self):
        self.assertGreater(len(self.b.pictures()), 50000)
        self.assertEqual(self.b.picture("common/teamlogos/large/t27")[:2], (512, 512))
        self.assertGreater(len(self.b.videos()), 300)
        self.assertEqual(self.b.video(next(iter(self.b.videos())))[0], ".webm")

    def test_sounds(self):
        self.assertGreater(len(self.b.sounds()), 2000)
        horns = self.b.takes("sfx_fb/arena/goalhorn/nhl_audio_goalhorn_wave")
        self.assertGreater(len(horns), 20)
        self.assertEqual(self.b.sound(horns[0])[1][:4], b"RIFF")

    def test_tables(self):
        heads, rows = self.b.table("nhl_game/exhibitionteams")
        self.assertEqual(rows[27][heads.index("cityname")], "Toronto")
        self.assertTrue(all(len(r) == len(heads) for r in rows))


class FFmpegTests(unittest.TestCase):
    def test_beside_the_program_on_windows(self):
        """FILES finds an ffmpeg.exe beside the program without MUSIC having been opened first."""
        import tempfile
        from app import files_page as F
        real, seen = F.importlib.util.module_from_spec, []

        def module(spec):
            m = real(spec)
            run = spec.loader.exec_module
            spec.loader.exec_module = lambda x: (run(x), setattr(x, "there", lambda: seen.append(1) or True))
            return m
        with tempfile.TemporaryDirectory() as d, mock.patch.object(F.importlib.util, "module_from_spec", module), \
                mock.patch.object(F.shutil, "which", lambda n: "/nowhere/" + n):
            with self.assertRaises(FileNotFoundError):       # it went on to start that FFmpeg
                F.convert(b"x", Path(d) / "a", Path(d) / "b.wav")
        self.assertEqual(seen, [1])


if __name__ == "__main__":
    unittest.main()
