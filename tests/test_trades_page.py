"""The Trades page without a save: its lists, why a trade cannot be written, and that nothing old stays on the page."""
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import trades_page as TP                             # noqa: E402

ROWS = [{"rec": 1, "name": "A", "league": "NHL"}, {"rec": 2, "name": "B", "league": "AHL"}, {"rec": 3, "name": "C", "league": "RIGHTS"}]


def board(**kw):
    b = types.SimpleNamespace(_save=types.SimpleNamespace(by_rec={r: types.SimpleNamespace(pid=100 + r) for r in (1, 2, 3, 4)}), _mine=0, _partner=1, _give=[1], _get=[4],
                              _give_picks=[], _get_picks=[], _retain={}, _buyouts=[])
    b._org = lambda club: [{"rec": 4, "name": "D", "league": "NHL"}] if club else ROWS
    b._pick_by_code = lambda club, code: {"year": 2027, "round": code, "orig": 7}
    b._spec = lambda: TP.TradeBoard._spec(b)
    b.__dict__.update(kw)
    return b


class Trades(unittest.TestCase):
    def stops(self, left=90, reasons=(), **kw):
        with mock.patch.object(TP.fo, "days_left", lambda s: left), mock.patch.object(TP.TX, "preflight", return_value={"reasons": list(reasons)}) as pre:
            return TP.TradeBoard._work_stops(board(**kw)), pre

    def test_groups(self):
        got = {m: [r["name"] for r in TP.TradeBoard._group(ROWS, m)] for m in ("nhl", "farm", "rights")}
        self.assertEqual(got, {"nhl": ["A"], "farm": ["B"], "rights": ["C"]})

    def test_a_trade_the_writer_takes(self):
        out, pre = self.stops(_get_picks=[3])
        self.assertEqual(out, [])
        self.assertEqual(pre.call_args[0][1], {"kind": "trade", "a": [101], "b": [104], "picks": [(2027, 3, 7, 1)]})

    def test_the_writers_own_reasons(self):
        self.assertEqual(self.stops(reasons=["D is injured"])[0], ["D IS INJURED"])

    def test_what_is_not_written_yet(self):
        for want, kw in ((["OFFSEASON TRADES"], {"left": None}), (["B IS ON THE FARM TEAM", "C IS UNSIGNED"], {"_give": [1, 2, 3]}), (["A PLAYER ON EACH SIDE IS NEEDED"], {"_get": []}),
                         (["KEPT SALARY", "BUYOUTS"], {"_retain": {1: 25}, "_buyouts": [9]}), ([], {"_give": [], "_get": []})):
            out, pre = self.stops(**kw)
            self.assertEqual(out, want)
            pre.assert_not_called()

    def test_old_values_go_before_the_page_reads(self):
        seen = []
        b = types.SimpleNamespace(_memo={"table": "old"})
        b.changed = types.SimpleNamespace(emit=lambda: seen.append(dict(b._memo)))
        TP.TradeBoard._touch(b)
        self.assertEqual(seen, [{}])


if __name__ == "__main__":
    unittest.main()
