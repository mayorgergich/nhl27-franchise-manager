"""New names for clubs in the game's language files and their short names on the clock. NHL27FM_TEST_GAME: also with the real files. python -m unittest"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nhl27core.gamefiles import gamefolder as F, gear as G, texts as X          # noqa: E402
from nhl27core.gamefiles.archive import GameFiles                    # noqa: E402
from nhl27core.gamefiles.tables import read_strings                  # noqa: E402

GAME = os.environ.get("NHL27FM_TEST_GAME")


class ByShortName(unittest.TestCase):
    OLD = {"NHLTeamName_1": "Winnipeg Jets", "NHLTeamName_Abbr3_1": "ATL", "NHLTeamName_WPG": "Winnipeg Jets", "NHLTeamName_Abbr3_WPG": "WPG", "X_XLA_TEAM_WPG": "WPG",
           "Teamline1_WPG": "Winnipeg", "NHLTeamName_LAV": "Laval Rocket", "TEAMLINE2_LAV": "Rocket"}

    def test_old_number(self):                               # ATL is not this club's: it stays
        self.assertEqual(X.team(self.OLD, 1, "WPG", {"name": "Foo", "abbr": "FOO", "city": "Bar"}, full="Winnipeg Jets"), {
            "nhlteamname_wpg": "Foo", "nhlteamname_1": "Foo", "nhlteamname_abbr3_wpg": "FOO", "x_xla_team_wpg": "FOO", "teamline1_wpg": "Bar"})

    def test_without_number(self):
        self.assertEqual(X.team(self.OLD, 49, "LAV", {"name": "Foo", "nickname": "Bar"}, full="Laval Rocket"), {"nhlteamname_lav": "Foo", "teamline2_lav": "Bar"})

    def test_short_name_of_another(self):
        self.assertEqual(X.team(self.OLD, 7, "LAV", {"name": "Foo"}, full="Lavender"), {})

    def test_spellings(self):
        for a, b in (("Québec Remparts", "Quebec Remparts"), ("Sault Ste. Marie Greyhounds", "Soo Greyhounds"), ("TPS Turku", "Turku TPS"), ("Visby/Roma HK", "Visby Roma Hockey"), ("Orebro Hockey", "Örebro Hockey")):
            self.assertTrue(X.alike(a, b), a)
        for a, b in (("Laval Rocket", "Lavender"), ("Winnipeg Jets", ""), ("Anaheim Ducks", "Boston Bruins")):
            self.assertFalse(X.alike(a, b), a)


@unittest.skipUnless(GAME and (Path(GAME) / "Patch/Ps5").is_dir(), "set NHL27FM_TEST_GAME to an unpacked game folder")
class RealGame(unittest.TestCase):
    def test_every_language(self):
        def strings(root, lang):
            with GameFiles(root) as g:
                return {k.lower(): v for k, v in read_strings(g.read(g.find(f"loc/{lang}.db"))).items()}
        new = X.team(strings(GAME, "eng_us"), 1, "WPG", {"name": "Québec Bears", "abbr": "QBC"}, full="Winnipeg Jets")
        langs = ("eng_us", "fre_fr", "swe_se")               # the first is read whole, the others lean on it
        with tempfile.TemporaryDirectory(dir=os.environ.get("NHL27FM_TEST_ROOM")) as t:
            out = Path(t) / "game"
            F.make(GAME, out, texts=new, language=langs)
            for lang in langs[1:]:
                old, got = strings(GAME, lang), strings(out, lang)
                self.assertEqual({k: v for k, v in got.items() if old[k] != v and "patch" not in k}, new)
                self.assertEqual(list(got), list(old))
            F.remove(out)

    def test_gear(self):
        """Every pixel of the pieces has a colour share or a detail, and the helmet is mostly shell."""
        with GameFiles(GAME) as g:
            for piece, colours in (("helmet", 3), ("gloves", 12)):
                x = G.layers(g, piece, 60, 80)
                self.assertEqual((len(x["shares"]), {len(v) for v in (*x["shares"], x["light"], x["cover"])}, len(x["details"])), (colours, {4800}, 19200))
                self.assertGreater(sum(map(bool, x["cover"])), 1000)
                if piece == "helmet":
                    self.assertGreater(sum(x["shares"][0]), 5 * sum(x["shares"][2]))


if __name__ == "__main__":
    unittest.main()
