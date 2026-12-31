"""Draft-pick trade value (advice only).

Port of the game's code (CODE): HockeyTeam 0x03987470 -> 0x039886A0 -> 0x03CF9120 / 0x03CBFD10 / 0x03CC01E0; tables
enhancedkernel T97
PICKTRADEVAL (a value per overall pick: 1 -> 351, 10 -> 152, 32 -> 69, 64 -> 32, 224 -> 11), T90 CURRYEARATV and
gmbrain TradingData rows 46-49 (data/pick_value.json).
- future drafts (and this year's pick in October): by the ORIGINAL club's team status (0 rebuild .. 3 champ), the
  mean of T97 at two slots from TradingData row 48 (row 49 three or more drafts ahead);
- this year's pick from Dec 12 to the draft: by the original club's standings rank (T90);
- Oct 31 - Dec 11: the mean of the two; once the draft order exists: the exact pick's T97.
The original club's team status is the one the game stored (nhl27core.runtimedb.team_status, VERIFIED
382/384); only a save without those records falls back to a standings proxy (best 8 = champ, next 8 contend, next 8
hopeful, worst 8 rebuild). pick_estimate() also reports the min-max over the four statuses. Rule B treats a pick like
a player value.
"""
from __future__ import annotations

import datetime
import json
from pathlib import Path

from . import gamedata, lottery as LT
from . import runtimedb as RD
from .franchise import FranchiseSave

_D = gamedata.load("pick_value.json")
T97, T90, TD = _D["t97"], _D["t90"], {int(k): v for k, v in _D["td"].items()}
FLAT = [v for r in T97[:11] for v in r]
STATUS = ("rebuild", "hopeful", "contend", "champ")


def _cdiv(a, b):
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def _pair_at(a, b, pct):
    lo, hi = min(a, b), max(a, b)
    if pct <= 0:
        return lo
    if pct >= 100:
        return hi
    return max(lo, min(hi, lo + (hi - lo + 1) * pct // 100))


def _interp(xs, ys, x):
    if x <= xs[0]:
        return ys[0]
    for (x0, y0), (x1, y1) in zip(zip(xs, ys), zip(xs[1:], ys[1:])):
        if x0 <= x <= x1 and x1 != x0:
            pct = (x - x0) * 100 // (x1 - x0)
            if y1 < y0:
                pct = 100 - pct
            return _pair_at(y0, y1, pct)
    return ys[-1]


def _band(v, x):
    for i in range(0, len(v) - 1, 2):
        a, b = sorted((v[i], v[i + 1]))
        if a <= x <= b:
            return i // 2
    return 0


def _clamp(x, a, b):
    return max(a, min(b, x))


def slot_value(rnd: int, slot: int, n: int = 32, quality: int = 0) -> int:
    v = FLAT[(rnd - 1) * n + slot - 1]
    m = T97[11 + _clamp(quality, 0, 2)][rnd - 1]
    if m != 100:
        v = _cdiv(v * m, 100)
    return _clamp(v, -100, 1000)


def season_left_pct(date_code: int) -> int:
    return _clamp(_interp(TD[46], TD[47], date_code), 0, 100)


def _curr_year_value(rnd, slot, pct, n=32, quality=0):
    b = _band(T90[0], pct)
    k = _band(T90[1], slot)
    lo, hi = T90[1][2 * k], T90[1][2 * k + 1]
    m = T97[11 + _clamp(quality, 0, 2)][rnd - 1]
    s = 0
    for sl in range(lo, hi + 1):
        v = FLAT[n * (rnd - 1) + sl - 1]
        s += v if m == 100 else _cdiv(v * m, 100)
    return _clamp(_cdiv(_cdiv(s * T90[1 + rnd + 7 * b][k], hi - lo + 1), 100), -100, 1000)


def pick_value(rnd: int, years_ahead: int, status: int, rank: int | None = None, date_code: int | None = None,
               exact_slot: int | None = None, n: int = 32, quality: int = 0) -> int:
    """The game's value of one pick (0x039886A0 / 0x03CF9120)."""
    rnd = _clamp(rnd, 1, 7)
    if years_ahead == 0 and exact_slot is not None:
        return slot_value(rnd, _clamp(exact_slot, 1, 48), n, quality)
    cy = None
    if years_ahead == 0 and rank is not None and date_code is not None:
        pct = season_left_pct(date_code)
        b = _band(T90[0], pct)
        slot = _clamp(n - rank + 1, 1, 48)
        if b >= 2:
            return _curr_year_value(rnd, slot, pct, n, quality)
        if b == 1:
            cy = _curr_year_value(rnd, slot, 30, n, quality)
    r = TD[49] if years_ahead >= 3 else TD[48]
    lo, hi = _clamp(r[2 * status], 1, 48), _clamp(r[2 * status + 1], 1, 48)
    v = _cdiv(slot_value(rnd, lo, n, quality) + slot_value(rnd, hi, n, quality), 2)
    return v if cy is None else _cdiv(cy + v, 2)


# ---------------------------------------------------------------------------------------------- save inputs
def date_code(d: datetime.date) -> int:
    """legacybrkfeatures T46 date code: 0 = Oct 1 .. 1000 = Sep 30."""
    start = datetime.date(d.year if d.month >= 10 else d.year - 1, 10, 1)
    days = (datetime.date(start.year + 1, 10, 1) - start).days
    return (d - start).days * 1000 // days


def ranks(fs: FranchiseSave) -> dict[int, int]:
    """League standings rank per club, 1 = best (points %, then regulation wins, then ROW)."""
    T = LT.standings(fs)
    order = sorted(T, key=lambda c: (T[c]["pts"] / max(1, 2 * T[c]["gp"]), T[c]["rw"], T[c]["row"], T[c]["w"]),
                   reverse=True)
    return {c: i + 1 for i, c in enumerate(order)}


def status_proxy(rank: int, n: int = 32) -> int:
    """Team status from the standings while the save's own value is not decoded: best quarter champ .. worst rebuild."""
    q = (rank - 1) * 4 // max(1, n)
    return 3 - min(3, q)


def pick_estimate(fs: FranchiseSave, year: int, rnd: int, club: int, next_draft: int,
                  rank_map: dict | None = None) -> dict:
    """{'value', 'low', 'high', 'basis'} for the pick (year, round) originally owned by `club`."""
    rank_map = rank_map if rank_map is not None else ranks(fs)
    n = len(rank_map) or 32
    rank = rank_map.get(club, n // 2)
    ahead = max(0, year - next_draft)
    dc = date_code(fs.date) if fs.date else None
    stored = RD.team_status(fs)
    st = stored[club] if club in stored else status_proxy(rank, n)
    v = pick_value(rnd, ahead, st, rank, dc, n=n)
    vals = [pick_value(rnd, ahead, s, rank, dc, n=n) for s in range(4)]
    return {"value": v, "low": min(vals), "high": max(vals), "status": STATUS[st], "rank": rank, "ahead": ahead,
            "basis": "stored" if club in stored else "standings"}
