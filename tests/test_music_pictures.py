"""Logos and faces on the MUSIC pages: found by name, and nothing wrong shown when there is no picture."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nhl27core import media                                                     # noqa: E402


class Pictures(unittest.TestCase):
    def setUp(self):
        cat = {"clubs": {"anaheim ducks": 0, "no logo": 7}, "logo": {"0": []}, "mark": {}, "face": {"12": [], "13": []}}
        p = mock.patch.dict(media._STATE, {"cat": cat, "game": Path("/game"), "cache": Path("/nowhere")}, clear=True)
        p.start()
        self.addCleanup(p.stop)

    def test_logo(self):
        self.assertEqual(media.club_logo("Anaheim Ducks").split(":"), ["club", "", "", "", "0"])
        self.assertEqual([media.club_logo(x) for x in ("No Logo", "Somebody Else", "")], ["", "", ""])

    def test_face(self):
        known = {"aapeli rasanen": [12], "two men": [12, 13], "none": [99]}
        self.assertEqual(media.portrait_url(known, "Aapeli Räsänen"), "image://game/face/12")
        self.assertEqual([media.portrait_url(known, x) for x in ("Two Men", "None", "Nobody")], ["", "", ""])     # two share a name: no face

    def test_engine_of_an_older_version(self):
        from app.music_page import leagues
        self.assertEqual(leagues([{"name": "NHL", "teams": [["utah", "Utah"], ["boston", "Boston", "Boston Bruins"]]}]),
                         [{"name": "NHL", "teams": [["utah", "Utah", ""], ["boston", "Boston", "Boston Bruins"]]}])

    def test_no_roster(self):
        with mock.patch.object(media.gamedata, "default_roster", return_value=Path("/nonexistent")):
            self.assertEqual(media.portraits(), {})


if __name__ == "__main__":
    unittest.main()
