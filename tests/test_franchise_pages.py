"""The Franchise pages without a save: what the League and Awards pages make of a log row, a score and a decided season."""
import datetime
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class Pages(unittest.TestCase):
    def test_detail_of_a_log_row(self):
        from app.league_page import _plain
        self.assertEqual([_plain({"days": 49}), _plain({"days": 1}), _plain({"years": 2}), _plain({"raw": 3}), _plain(None)], ["49 DAYS", "1 DAY", "2 YEARS", "", ""])

    def test_goals_against_have_no_minus(self):
        from app.awards_page import _score
        self.assertEqual((_score(-209, "jennings"), _score(-3, "hart"), _score(5.5)), ("209", "-3", "5.5"))

    def test_a_decided_season(self):
        from app.awards_page import AwardsBoard
        d = {"winners": [{"award": "calder", "player": "A B", "year": 0}, {"award": "rocket_richard", "player": "C", "year": 0}, {"award": "rocket_richard", "player": "D", "year": 0}]}
        won = lambda *day: AwardsBoard._won(types.SimpleNamespace(_save=types.SimpleNamespace(date=datetime.date(*day))), d)      # noqa: E731
        self.assertEqual(won(2027, 6, 22), {"calder": ["A B"], "rocket_richard": ["C", "D"]})
        self.assertEqual(won(2027, 7, 7), won(2027, 6, 22))
        self.assertEqual(won(2027, 10, 1), {})                # the next season: its races are open


if __name__ == "__main__":
    unittest.main()
