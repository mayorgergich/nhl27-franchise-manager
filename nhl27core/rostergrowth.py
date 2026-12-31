"""Next season's overall for a CUSTOM-ROSTER player.

No roster field holds the projected copy: a new franchise rolls ONE growth year per player at creation (the rollover
roll, nhl27core.growth.year_step) from the roster overall and its three growth fields, growthtier -> +0x1d5,
growthletter -> +0x1d2, growthspeed -> curve +0x1d4 (VERIFIED carried exactly for every player under 27, three
franchises), modifier and peak 0, the global RNG. growthmod / growthage / c_potential / c_overall are not read. So a
roster sets the ODDS of next season's overall, not the value; an exact target needs APPLY TO SAVE after creation.

Levers, cheapest first (solve): the curve (never shown in-game; moves growth between years, same ceiling), the
confidence inside the same shown word (MED 1/3 2/3 3/3, LOW 1/2 2/2), then HIGH/MED/LOW and the tier (shown; they also
move the long-run ceiling: offered only as an explicit choice). No lever for ages 26+ (none / decline), 17 (no growth
at creation), 16 and under (junior path not decoded) and the undrafted 2024/2025 classes (fixed growth by overall).

PROVEN = False until an in-game proof passes: the editor
shows the odds and the solver's choice, the write stays locked."""
from __future__ import annotations

import collections

from . import growth as GR

PROVEN = False
SEASON = 2026
CONF_SHOWN = ["HIGH", "MED", "MED", "MED", "LOW", "LOW"]
CURVES = ["VERY EARLY", "EARLY", "NORMAL", "LATE", "VERY LATE"]
YEAR_CAP = {18: 23, 19: 22, 20: 5, 21: 5, 22: 5, 23: 4, 24: 3, 25: 1}       # the most one roll can add


class _Draw:
    """The first draw is the growth roll r; later draws (modifier drift) do not change the overall."""

    def __init__(self, r):
        self.r, self.first = r, True

    def randrange(self, n):
        if self.first:
            self.first = False
            return self.r
        return 99


def is_pool(draftround: int, draftyear: int | None, season: int = SEASON) -> bool:
    """Undrafted 2024 / 2025 class (roster draftround 0, draft year 124 / 125): fixed growth by overall, no draw."""
    return draftround == 0 and draftyear is not None and 1900 + draftyear in (season - 2, season - 1)


def odds(age, ovr, tier, conf, curve, pool=False, season=SEASON) -> dict | None:
    """{projected overall: chance %} of the creation-time roll (tier / conf / curve 0-based, the franchise values);
    None outside the growth path (27+, under 17)."""
    if age is None or age >= 27 or age < 17:
        return None
    out = collections.Counter()
    for r in range(100):
        st = dict(age=age, ovr=ovr, tier=tier, conf=conf, curve=curve, mod=0, peak=0, pool=pool,
                  draft_year=season - 1 if pool else season + 5, season_year=season)
        out[GR.year_step(st, _Draw(r))] += 1
    return dict(out)


def why_not(age, pool) -> str:
    """'' when a target can be steered, else the short reason."""
    if age is None:
        return "NO BIRTH DATE"
    if age >= 26:
        return "26+: NO GROWTH ROLL"
    if age == 17:
        return "17: NO GROWTH AT CREATION"
    if age < 17:
        return "UNDER 17: JUNIOR GROWTH NOT DECODED"
    if pool:
        return "UNDRAFTED CLASS: FIXED GROWTH"
    return ""


def solve(age, ovr, tier, conf, curve, target, pool=False, season=SEASON) -> list[tuple]:
    """Choices that make `target` the likeliest projected overall, fewest visible changes first: cost 0 = curve only,
    1 = + confidence inside the shown word, 2 = + shown confidence, 3 = + tier.
    [(cost, P(target) %, P(>= target) %, tier, conf, curve)]."""
    res = []
    if why_not(age, pool):
        return res
    for t in range(10):
        for c in range(6):
            for v in range(5):
                o = odds(age, ovr, t, c, v, pool, season)
                p = o.get(target, 0)
                if p == 0 or max(o, key=o.get) != target:
                    continue
                cost = 3 if t != tier else 2 if CONF_SHOWN[c] != CONF_SHOWN[conf] else 1 if c != conf else 0
                res.append((cost, p, sum(n for k, n in o.items() if k >= target), t, c, v))
    res.sort(key=lambda x: (x[0], -x[1], abs(x[3] - tier), abs(x[4] - conf), abs(x[5] - curve)))
    return res


def summary(o: dict) -> dict:
    """{likely, p, lo, hi} of an odds table."""
    k = max(o, key=o.get)
    return {"likely": k, "p": o[k], "lo": min(o), "hi": max(o)}
