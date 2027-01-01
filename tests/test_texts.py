"""New names for a team: in a made-up language file, and with NHL27FM_TEST_GAME set to a game folder in a second game folder made from
that game (set NHL27FM_TEST_ROOM to a folder on the same drive). The game itself is only read.   python -m unittest"""
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nhl27core.container import crc_mpeg2                             # noqa: E402
from nhl27core import tdb                                              # noqa: E402
from nhl27core.gamefiles import gamefolder as F, texts as X            # noqa: E402
from nhl27core.gamefiles.archive import GameFiles                      # noqa: E402
from nhl27core.gamefiles.tables import read_strings                    # noqa: E402

GAME = os.environ.get("NHL27FM_TEST_GAME")


def part(words):
    """A table of texts whose code table gives each of 128 characters 7 bits."""
    nodes = b"".join(bytes([2 * i + 1, 0, 2 * i + 2, 0]) if i < 63 else bytes([0, 2 * (i - 63), 0, 2 * (i - 63) + 1]) for i in range(127))
    heap, recs = bytearray(nodes), b""

    def put(text, head):
        at, bits = len(heap), "".join(f"{b:07b}" for b in text.encode())
        bits += "0" * (-len(bits) % 8)
        heap.extend(len(text).to_bytes(head, "big") + (int(bits, 2).to_bytes(len(bits) // 8, "big") if bits else b""))
        return at
    for k, v in words.items():
        recs += struct.pack("<IIQ", put(k, 1), put(v, 2), 7)
    fields = b"".join(struct.pack("<II4sI", *f) for f in ((14, 0, b"ZbYb", 32), (3, 32, b"ZaYb", 32), (3, 64, b"jhKj", 64)))
    body = fields + recs + bytes(heap)
    return struct.pack("<IIIIHHIBBHII", 2, 16, 127, 0, len(words), len(words), 0, 3, 0, 0, 0, 0) + body + struct.pack("<I", crc_mpeg2(body))


def sums(data):
    """Is the checksum at the end of each table right?"""
    t = tdb.TDB(data).tables
    ends = [x.start for x in t[1:]] + [len(data)]
    return [struct.unpack_from("<I", data, e - 4)[0] == crc_mpeg2(data[x.fields_end - 16 * x.field_count:e - 4]) for x, e in zip(t, ends)]


def language(*tables):
    index, body = b"", b""
    for name, words in zip((b"ISMd", b"CXFg"), tables):
        index += name + struct.pack("<I", len(body))
        body += part(words)
    return struct.pack("<2sHIIIII", b"DB", 0x800, 0, 28 + len(index) + len(body), 0, len(tables), 0) + index + bytes(4) + body


A = {"NICKLINE2_15": "Canadiens", "X_XLA_TEAM_MTL": "MTL", "TXT_NHL16_PATCH_3_NOTES_GAMEPLAY": "old words " * 8, "OTHER": "stays"}
B = {"NHLTeamName_15": "Montreal Canadiens", "NHLTeamName_MTL": "Montreal Canadiens", "NHLTeamName_Abbr3_15": "MTL", "TEAMLINE1_MTL": "Montreal", "NHLCityName_15": "Montreal",
     "TXT_NHL16_PATCH_NOTES": "older words " * 9, "NHLTeamName_ABC": "Abbotsford", "NHLTeamName_7": "Alba Cats"}


class Small(unittest.TestCase):
    def setUp(self):
        self.data = language(A, B)
        self.old = {**A, **B}

    def test_made_up_file(self):
        self.assertEqual(read_strings(self.data), self.old)

    def test_change(self):
        words = {"NICKLINE2_15": "A much longer nickname", "nhlteamname_15": "Testville Bears", "NHLTeamName_MTL": "Testville Bears", "NHLTeamName_Abbr3_15": "TST"}
        got = X.apply(self.data, X.change(self.data, words))
        want = {**self.old, "NICKLINE2_15": "A much longer nickname", "NHLTeamName_15": "Testville Bears", "NHLTeamName_MTL": "Testville Bears", "NHLTeamName_Abbr3_15": "TST",
                "TXT_NHL16_PATCH_3_NOTES_GAMEPLAY": "", "TXT_NHL16_PATCH_NOTES": ""}
        self.assertEqual((len(got), read_strings(got)), (len(self.data), want))
        self.assertEqual(([t.cur_records for t in tdb.TDB(got).tables], sums(got)), ([4, 8], [True, True]))
        broken = self.data[:-1] + bytes([self.data[-1] ^ 1])
        with self.assertRaises(X.TextsError):
            X.change(broken, words)

    def test_refused(self):
        for words in ({"NO_SUCH_TEXT": "x"}, {"OTHER": "x" * 200}, {"OTHER": "\u00e9"}, {"OTHER": "a\nb"}):
            with self.assertRaises(X.TextsError):
                X.change(self.data, words)

    def test_team(self):
        new = {"name": "Testville Bears", "abbr": "TST", "city": "Testville", "nickname": "Bears"}
        self.assertEqual(X.team(self.old, 15, "MTL", new), {
            "nhlteamname_15": "Testville Bears", "nhlteamname_mtl": "Testville Bears", "nhlteamname_abbr3_15": "TST", "x_xla_team_mtl": "TST",
            "nhlcityname_15": "Testville", "teamline1_mtl": "Testville", "nickline2_15": "Bears"})
        self.assertEqual(X.team(self.old, 7, "ABC", {"name": "Foo"}), {"nhlteamname_7": "Foo"})         # ABC is another club


@unittest.skipUnless(GAME and (Path(GAME) / "Patch/Ps5").is_dir(), "set NHL27FM_TEST_GAME to an unpacked game folder")
class RealGame(unittest.TestCase):
    def test_second_folder(self):
        def strings(root):
            with GameFiles(root) as g:
                data = g.read(g.find("loc/eng_us.db"))
            self.assertEqual(sums(data), [True, True])
            return read_strings(data)
        old, before = strings(GAME), F.signature(GAME)
        new = X.team(old, 15, "MTL", {"name": "Testville Bears", "abbr": "TST", "city": "Testville", "nickname": "Bears"})
        with tempfile.TemporaryDirectory(dir=os.environ.get("NHL27FM_TEST_ROOM")) as t:
            out = Path(t) / "game"
            info = F.make(GAME, out, texts=new, name="names")
            self.assertEqual((len(info["files"]), F.state(out)["old"]), (1, False))
            self.assertFalse((out / info["files"][0]).is_symlink())
            got = strings(out)
            changed = {k.lower(): v for k, v in got.items() if old[k] != v}
            self.assertEqual(changed, {**new, "txt_nhl16_patch_notes": "", "txt_nhl16_patch_3_notes_gameplay": ""})
            self.assertEqual(list(got), list(old))
            F.remove(out)
        self.assertEqual((strings(GAME), F.signature(GAME)), (old, before))


if __name__ == "__main__":
    unittest.main()
