"""Attribute EXP -> rating.

Each attribute has an EXP total (at most 55,000). One of the game's four curves cuts that range into 64 brackets: the
rating is 36 + the number of the bracket the EXP falls in. The curve of an attribute depends on the archetype's key
(0-5 forwards, 6-9 defense, 10-12 goalies). Checked on saved careers of two forward archetypes: 25 of 25 ratings."""
from __future__ import annotations

from .data import load

CAP = 55000


def curve_of(key: int, attr: int) -> int:
    return load("xp")["curveOf"][key][attr]


def _curve(key: int, attr: int):
    return load("xp")["curves"][curve_of(key, attr)]


def rating(key: int, attr: int, exp: int) -> int:
    exp = max(0, min(CAP, int(exp)))
    for i, (lo, hi) in enumerate(_curve(key, attr)):
        if lo <= exp <= hi:
            return 36 + i
    return 99


def exp_range(key: int, attr: int, r: int) -> tuple[int, int]:
    r = max(36, min(99, r))
    lo, hi = _curve(key, attr)[r - 36]
    return lo, hi


def exp_to_next(key: int, attr: int, exp: int) -> int | None:
    r = rating(key, attr, exp)
    return None if r >= 99 else exp_range(key, attr, r + 1)[0] - exp


def point_cost(key: int, attr: int, r: int) -> int | None:
    """EXP width of the bracket of rating r (what one point costs there)."""
    if r >= 99:
        return None
    lo, hi = exp_range(key, attr, r)
    return hi - lo + 1


def progress(key: int, attr: int, exp: int) -> int:
    """Percent of the way through the current bracket: floor((EXP - lo) x 100 / (hi - lo)). The save holds the same number,
    but the game does not renew it with every change of the EXP."""
    r = rating(key, attr, exp)
    if r >= 99:
        return 100
    lo, hi = exp_range(key, attr, r)
    return (exp - lo) * 100 // max(1, hi - lo)


def frac_rating(key: int, attr: int, exp: int) -> float:
    """Rating with the position inside its bracket as a fraction (79.19 = rating 79, 19 % to 80)."""
    r = rating(key, attr, exp)
    if r >= 99:
        return 99.0
    lo, hi = exp_range(key, attr, r)
    return r + (max(lo, exp) - lo) / (hi - lo + 1)


def cost_to(key: int, attr: int, exp: int, target: int) -> int:
    """EXP still needed to reach rating `target` (0 when already there)."""
    if rating(key, attr, exp) >= target:
        return 0
    return exp_range(key, attr, target)[0] - exp
