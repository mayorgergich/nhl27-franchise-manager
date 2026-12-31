"""Player growth outlook (advice only): what the game's yearly growth roll makes of a player over the
next seasons, as a range.

Port of the game's growth rule (VERIFIED against a season rollover: next season
= the projected copy +0x1CC, exact). At each rollover the game rolls ONE growth year from the projected overall:
growing players (under 27, below their ceiling = band(tier, confidence) + modifier +0x1D3) move toward the ceiling
by a random share shaped by the hidden curve +0x1D4 and the confidence; a short year can lower the modifier; from the
peak age (+0x1D1, rolled 30-35 at 27) veterans are re-rated and decline. NOT modelled: the June stat review (the
only route above the label) and the in-season split of the target. Tables: data/growth_tables.json.
outlook() runs a seeded Monte Carlo so the same save always shows the same range.
"""
from __future__ import annotations

import datetime
import json
import random
from pathlib import Path

from . import gamedata
from .franchise import FranchiseSave, Player

_T = gamedata.load("growth_tables.json")
GD, DV = _T["GD"], _T["DV"]
TIER, CONF, MOD, CURVE, PEAK = 0x1D5, 0x1D2, 0x1D3, 0x1D4, 0x1D1
PROJ_OVR, POOL_FLAG, DRAFTED_BY = 0x1CC, 0x16E, 0x153


def _s8(b):
    return b - 256 if b > 127 else b


def _lerp(y0, y1, p):
    lo, hi = min(y0, y1), max(y0, y1)
    if p <= 0:
        return lo
    if p >= 100:
        return hi
    return max(lo, min(hi, lo + (hi - lo + 1) * p // 100))


def _interp(xr, yr, x):
    for k in range(len(xr) - 1):
        x0, x1 = xr[k], xr[k + 1]
        lo, hi = min(x0, x1), max(x0, x1)
        if lo <= x <= hi and x0 != x1:
            y0, y1 = (yr[k], yr[k + 1]) if x0 <= x1 else (yr[k + 1], yr[k])
            pct = (x - lo) * 100 // (hi - lo)
            return _lerp(y0, y1, pct if y0 <= y1 else 100 - pct)
    if x >= max(xr[0], xr[-1]):
        return yr[-1] if xr[-1] >= xr[0] else yr[0]
    return yr[0] if xr[-1] >= xr[0] else yr[-1]


def _cdiv(a, b):
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def band(tier, conf):
    if tier in (-1, 255) or conf in (-1, 255):
        return 50
    tier, conf = min(tier, 9), min(conf, 5)
    hi, lo = GD[0][2 * tier], GD[0][2 * tier + 1]
    raw = GD[15][conf]
    pct = max(0, min(100, raw))
    if 1 <= pct <= 99:
        return max(lo, min(hi, lo + (hi - lo + 1) * pct // 100))
    return lo if raw < 1 else hi


def eff_ceiling(tier, conf, mod):
    if tier in (-1, 255) or conf in (-1, 255):
        return 50
    return max(0, min(99, band(tier, conf) + mod))


def _blend(a, b, p):
    q = p if a >= b else 100 - p
    lo, hi = min(a, b), max(a, b)
    if 1 <= q <= 99:
        return lo + (q * (hi - lo + 1)) // 100
    return lo if q == 0 else hi


def _pairband(row, v):
    v = max(min(row), min(max(row), v))
    for k in range(len(row) // 2):
        if min(row[2 * k], row[2 * k + 1]) <= v <= max(row[2 * k], row[2 * k + 1]):
            return k
    return 0


def _pick(row, r):
    for k, w in enumerate(row):
        if r < w:
            return k
        r -= w
    return 0


def _roll(cur, tier, conf, curve, mod, x, r):
    a = _interp(GD[1], GD[2 + curve], x)
    cap_hi = _interp(GD[1], GD[7], x)
    b = _interp(GD[8], GD[9 + curve], x)
    cap_lo = _interp(GD[8], GD[14], x)
    p = _interp(GD[16], GD[17 + conf], r)
    pr = _blend(a, b, p)
    cap = _blend(cap_hi, cap_lo, p)
    gap = eff_ceiling(tier, conf, mod) - cur
    g1, g0 = _cdiv(pr * gap, 100), _cdiv(gap * a, 100)
    g, gref = (g1, g0) if cap == -1 else (min(g1, cap), min(g0, cap))
    return cur + g, g - gref


def _drift(delta, rng):
    n = min(5, abs(delta))
    ch = 0
    for k in range(n):
        if delta < 0:
            if rng.randrange(100) < GD[26][4 - k]:
                ch -= 1
        elif rng.randrange(100) < GD[26][6 + k]:
            ch += 1
    return ch


def _roll_peak(ovr, rng):
    idx = _pairband(GD[23], ovr)
    b = _pairband(DV[0], 10 - idx)
    return DV[14][0] + _pick(DV[15 + b], rng.randrange(100))


def _rerate(st, rng):
    idx = _pairband(GD[23], st["ovr"])
    b0 = _pairband(DV[0], 10 - idx)
    k = 1 + _pick(DV[1 + b0], rng.randrange(100))
    b = _pairband(DV[5], 10 - min(st["tier"], 9))
    st["conf"] = _pick(DV[6 + b], rng.randrange(100))
    st["curve"] = _pick(DV[10 + b], rng.randrange(100))
    st["tier"] = min(9, idx + k)


def year_step(st: dict, rng) -> int:
    """One season rollover for one player (state dict); returns the new projected overall."""
    age, ovr = st["age"], st["ovr"]
    ceil = eff_ceiling(st["tier"], st["conf"], st["mod"])
    state, dev = 1, 0
    if age < 27 and ovr < ceil:
        state, dev = 0, age - 18
    for n in (0, 1):
        a = age + n
        if state == 3:
            return ovr
        dev += n
        target = ovr
        if state == 0:
            if n == 0:
                continue
            if dev < 0:
                return ovr
            if dev < 9:
                if st["pool"] and st["draft_year"] - st["season_year"] in (-2, -1):
                    target = ovr + _interp(GD[27], GD[28], ovr)
                else:
                    target, delta = _roll(ovr, st["tier"], st["conf"], st["curve"], st["mod"],
                                          dev * 125 // 10, rng.randrange(100))
                    st["mod"] = max(-16, min(15, st["mod"] + _drift(delta, rng)))
                return max(target, ovr)
            state = 1
        if state == 1:
            if a > 26 and st["peak"] == 0:
                st["peak"] = max(_roll_peak(ovr, rng), a)
            if st["peak"] != 0 and st["peak"] <= a:
                state, dev = 2, a - st["peak"]
                if dev != 0:
                    _rerate(st, rng)
        if state == 2:
            if dev < 5:
                if n < 1:
                    continue
                if dev == 0:
                    _rerate(st, rng)
                c = max(0, min(99, band(st["tier"], st["conf"])))
                t = _cdiv((c - ovr) * DV[20 + st["curve"]][dev], 100) + ovr
                return t if t <= ovr else ovr
            state = 3
            t = min(99, max(ovr - DV[25][0], DV[26][0]))
            return t if t < ovr else ovr
    return ovr


def _age_on(born: datetime.date, d: datetime.date) -> int:
    return d.year - born.year - ((d.month, d.day) < (born.month, born.day))


def _draft_year(born: datetime.date) -> int:
    return born.year + 18 + (1 if (born.month, born.day) > (9, 15) else 0)


def next_roll_year(d: datetime.date) -> int:
    """The season whose rollover comes next: Jan-Aug -> this year's September; Sept-Dec -> next year's."""
    return d.year + (1 if d.month >= 9 else 0)


def state_of(fs: FranchiseSave, p: Player, roll_year: int) -> dict:
    r = fs.rec_bytes(p, original=True)
    return dict(age=_age_on(p.born, datetime.date(roll_year, 9, 15)), ovr=r[PROJ_OVR], tier=r[TIER], conf=r[CONF],
                curve=r[CURVE], mod=_s8(r[MOD]), peak=r[PEAK], pool=r[POOL_FLAG] == 1 and r[DRAFTED_BY] == 0xFF,
                draft_year=_draft_year(p.born), season_year=roll_year)


def outlook(fs: FranchiseSave, p: Player, years: int = 3, sims: int = 400, seed: int = 0) -> list[dict]:
    """[{season, p10, p50, p90}] for next season (= the projected copy, exact) and `years` more, from a seeded
    Monte Carlo of the game's roll. Empty without a birth date or save date."""
    if not p.born or not fs.date:
        return []
    roll_year = next_roll_year(fs.date)
    rng = random.Random(seed * 1_000_003 + p.pid)
    paths = []
    for _ in range(sims):
        st = state_of(fs, p, roll_year)
        path = [st["ovr"]]
        for y in range(years):
            st["season_year"] = roll_year + y
            new = year_step(st, rng)
            st["ovr"], st["age"] = new, st["age"] + 1
            path.append(new)
        paths.append(path)
    out = []
    for k in range(years + 1):
        vals = sorted(path[k] for path in paths)
        q = lambda f: vals[min(len(vals) - 1, int(f * len(vals)))]  # noqa: E731
        out.append({"season": roll_year + k, "p10": q(0.1), "p50": q(0.5), "p90": q(0.9)})
    return out
