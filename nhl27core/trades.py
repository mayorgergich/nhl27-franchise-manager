"""Trades: the game's per-player trade value, as the trade screen's meter shows it.

Port of the game's code (fits 35 of the 36 measured points, mean bar error 0.14). Game code 0x0397CEB0 (inputs) ->
0x03D022A0 (value) -> 0x03D01580 (bar). Tables: legacybrkfeatureskernel T74
(data/trade_value_t74.json) and T73, moralekernel T19, the X-Factor bonus map (data/trade_value_extra.json).

value = base(rating, position) + performance (capped) + morale (capped); + contract term (salary as a share of the
league PLAYER MAX, spread over extension years) and the age curve; clamp; prospect blend (tier x confidence);
+ X-Factor bonus; clamp -500..1500. Not modelled yet: goalie performance (0), the blended
performance branch once the stats season moves on (season counter >= 1), the in-season expiring-contract multiplier
and the deadline market %; the forward role split uses the offensive-sense composite as a proxy.
"""
from __future__ import annotations

import json
import struct
from pathlib import Path

from . import gamedata, ratings as R
from .franchise import FranchiseSave, Player
from .frontoffice import ACCURACY, CAP_HIT, CAP_UNIT, TIER, YEARS, league_salary, season_index

_T74 = gamedata.load("trade_value_t74.json")["rows"]
_X = gamedata.load("trade_value_extra.json")
_T73, _T19, _XF = _X["t73"], _X["t19"], {int(k): v for k, v in _X["xf"].items()}
POS_GROUP = {0: 0, 1: 1, 2: 1, 3: 2, 4: 3}     # record +0x1ac (C, LW, RW, D, G) -> C 0 / W 1 / D 2 / G 3
DEFAULT_PLAYER_MAX = 22_500_000                 # WRGI type 28 in 2027-28, when the save has no WRGI rows
EXT_YEARS = 0x157                               # extension years already signed (spread the salary over them)
MORALE = 0x18C                                  # five signed morale components; +0x1A5 = the morale weight set
LERV = 0x28E                                    # offensive-sense composite: proxy for the forward role split
STATS_CHUNK = 0x1F5B3F0C                        # season stats, 52-byte skater records
FIRST_SEASON_FALLBACK = 2026


def _row(r: int) -> list[int]:
    return _T74[r]


# ---------------------------------------------------------------------------------------------- game arithmetic
def _cdiv(a: int, b: int) -> int:
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def _interp(xs, ys, x, clamp=False) -> int:
    """0x038C3220 exactly: the first segment holding x (the axis may run either way), placed toward the y end with
    the game's +1 rule; outside the axis the end value when clamp, else ys[0]."""
    n = len(xs)
    i0 = 0
    while i0 + 1 < n and xs[i0] == xs[i0 + 1]:
        i0 += 1
    desc = i0 + 1 < n and xs[i0 + 1] < xs[i0]
    for i in range(n - 1):
        lo, hi = (xs[i + 1], xs[i]) if desc else (xs[i], xs[i + 1])
        if lo <= x <= hi:
            ylo, yhi = (ys[i + 1], ys[i]) if desc else (ys[i], ys[i + 1])
            d = hi - lo
            ymin, ymax = min(ylo, yhi), max(ylo, yhi)
            if d > 100:
                f = (x - lo) * 100.0 / d
                if ylo != yhi and yhi <= ylo:
                    f = 100.0 - f
                f = f * (ymax - ymin + 1) / 100.0
                return max(ymin, min(ymax, int(f) + ymin))
            pct = (x - lo) * 100 // d
            p = pct if ylo <= yhi else 100 - pct
            if p <= 0:
                return ymin
            if p >= 100:
                return ymax
            return max(ymin, min(ymax, ymin + p * (ymax - ymin + 1) // 100))
    if clamp:
        a, b = xs[0], xs[-1]
        if b < a:
            if x >= a:
                return ys[0]
            if x <= b:
                return ys[-1]
        else:
            if x >= b:
                return ys[-1]
            if x <= a:
                return ys[0]
    return ys[0]


def _bracket(v, x, clamp=True) -> int:
    """0x038C3130: index of the (a, b) pair holding x, x clamped to the row's end values first."""
    if clamp:
        lo, hi = min(v[0], v[-1]), max(v[0], v[-1])
        x = max(lo, min(hi, x))
    for i in range(len(v) // 2):
        a, b = v[2 * i], v[2 * i + 1]
        if (a < b and a <= x <= b) or (a >= b and b <= x <= a):
            return i
    return 0


# ---------------------------------------------------------------------------------------------- terms
def _contract_term(s: int, base: int, salary: int, years: int, ext_years: int, player_max: int) -> int:
    """0x03CB7C20: salary bracket = salary / (player max / 100); a signed extension spreads it (extension salary 0)."""
    if ext_years >= 1 and years >= 1:
        salary = _cdiv(salary * years, ext_years + years)
        years = ext_years + years
    elif years < 1:
        return 0
    b1 = _bracket(_row(32 + 15 * s), base)
    b2 = _bracket(_row(33 + 15 * s), years)
    v1 = _row(34 + 15 * s + b2)[b1]
    b3 = _bracket(_row(39 + 15 * s), _cdiv(salary, max(1, min(player_max, 120_000_000) // 100)))
    v2 = _row(40 + 15 * s + b3)[b1]
    return v1 * v2


def _pct_between(a, b, x):
    lo, hi = min(a, b), max(a, b)
    d = hi - lo if hi != lo else 1
    x = max(lo, min(hi, x))
    return (x - lo) * 100 // d


def _place_pct(y0, y1, pct):
    p = pct if y0 <= y1 else 100 - pct
    lo, hi = min(y0, y1), max(y0, y1)
    if not 1 <= p <= 99:
        return lo if p == 0 else hi
    return max(lo, min(hi, lo + (hi - lo + 1) * p // 100))


def perf_term(role: int, ptype: int, gp_this: int, gp_last: int, ppg_this: int, ppg_last: int, season_idx: int) -> int:
    """0x03D01810: points per 100 games against the role's band (T73). ptype 0 F / 1 D / 2 G."""
    T = _T73
    band = T[0]
    blo, bhi = band[2 * role], band[2 * role + 1]
    lo_row, hi_row = (197, 198) if ptype == 2 else (1, 3)
    A, B = 4, 2
    if gp_this < T[10][ptype]:
        if season_idx < 1:
            return 0
        games = gp_this + gp_last
        w = 0 if games <= 0 else (_cdiv(gp_last * ppg_last * 100, games) + _cdiv(ppg_this * gp_this * 100, games)) // 100
        blk = T[9][role] * 14
        gi = _bracket(T[11 + blk], games, clamp=False)
        pi = _bracket(T[12 + blk], w)
        code = T[13 + blk + gi][pi]
        if code in (0, 2):
            pct = T[19 + blk + gi][pi]
            r = A if code == 2 else B
            return _place_pct(T[r][2 * role], T[r][2 * role + 1], pct)
        if code == 1:
            return 0
        x = w
    else:
        x = ppg_this
    if x < blo:
        if blo < 1:
            return 0
        pct = _pct_between(T[lo_row][0], T[lo_row][1], x * 100 // blo)
        r = B
    else:
        if bhi < 1 or x <= bhi:
            return 0
        pct = _pct_between(T[hi_row][0], T[hi_row][1], x * 100 // bhi)
        r = A
    return _place_pct(T[r][2 * role], T[r][2 * role + 1], pct)


def morale_value(rec: bytes) -> int:
    """The player's morale: the five components at +0x18C weighted 30/45/5/20/0 % (0x03D22B80)."""
    return sum(_cdiv(a * w, 100) for a, w in zip(struct.unpack_from("<5b", rec, MORALE), (30, 45, 5, 20, 0)))


def morale_term(morale: int, rating: int, wset: int = 0) -> int:
    """0x03D20680 (moralekernel T19)."""
    pct = _interp(_T19[4], _T19[5 + max(0, min(6, wset))], morale)
    if pct == 0:
        return 0
    v = _T19[1]
    bi = next((i for i in range(len(v) // 2) if (v[2 * i] < v[2 * i + 1] and v[2 * i] <= rating <= v[2 * i + 1])
               or (v[2 * i] >= v[2 * i + 1] and v[2 * i + 1] <= rating <= v[2 * i])), 0)
    k = _T19[2 if morale > 49 else 0][bi]
    return max(-500, min(500, _cdiv(pct * k, 100)))


def xf_bonus(rec: bytes) -> int:
    """X-Factor bonus: ability ids u32 at +0x2E8.., tiers at +0x2F4..; tiers 1-3 count; capped 0..500."""
    tot = 0
    for k in range(3):
        xid = struct.unpack_from("<i", rec, 0x2E8 + 4 * k)[0]
        tier = struct.unpack_from("<i", rec, 0x2F4 + 4 * k)[0]
        if xid >= 0 and 1 <= tier <= 3:
            tot += _XF.get(xid, 0)
    return max(0, min(500, tot))


def _capped(adj: int, base: int, pos_row: int, neg_row: int) -> int:
    """The evaluator's two signed adjustments, capped at a % of the base (T73 rows 201/202, 203/204)."""
    if adj > 0:
        p = _T73[pos_row][0]
        return adj if p >= 100 else (0 if base <= 0 else min(adj, p * base // 100))
    if adj < 0:
        p = _T73[neg_row][0]
        return adj if p > 99 else (0 if base <= 0 else min(0, max(adj, -(p * base // 100))))
    return 0


def raw_value(pos: int, rating: int, age: int, tier: int | None, acc: int | None, salary: int, years: int,
              player_max: int = DEFAULT_PLAYER_MAX, s: int = 1, ext_years: int = 0, perf: int = 0, morale: int = 0,
              xf: int = 0) -> int:
    """The game's raw trade value (-500..1500) for a position group (C 0 / W 1 / D 2 / G 3)."""
    base = _interp(_row(1), _row(6 + pos), rating)
    v = base + _capped(perf, base, 201, 202) + _capped(morale, base, 203, 204)
    c = _contract_term(s, base, salary, years, ext_years, player_max)
    ab = _bracket(_row(25), max(13, age))
    v = _interp(_row(26), _row(27 + ab), c + v, True) + c + v
    lo, hi = _row(23)[0], _row(23)[-1]
    w0 = max(lo, min(hi, v))
    v = w0
    if tier is not None and acc is not None and tier != -1 and acc != -1 and age < _row(22)[0]:
        pv = _row(14 + min(acc, 5))[min(tier, len(_row(14)) - 1)]
        if pos == 3:
            pv = _interp(_row(91), _row(92), pv)
        sc = _interp(_row(77), _row(78), rating)
        pv = min(hi, sc * pv // 100)
        if v < pv:
            w = _row(20)[max(0, min(len(_row(20)) - 1, age - _row(21)[0]))]
            v = (100 - w) * w0 // 100 + pv * w // 100
    v = max(lo, min(hi, v))
    if xf:
        v = max(lo, min(hi, v + min(500, xf)))
    return max(-500, min(1500, v))


def bar_percent(raw: int) -> int:
    """The trade screen's meter, 0-100 %."""
    return max(0, min(100, _interp(_row(23), _row(24), raw, True)))


# ---------------------------------------------------------------------------------------------- save inputs
def _thresholds(fs: FranchiseSave) -> list[int]:
    """The league's role thresholds (kLjp, re-read per save: they move every season)."""
    cached = getattr(fs, "_tv_thresholds", None)
    if cached is not None:
        return cached
    v = [0] * 48
    try:
        t = fs.db.table("kLjp")
        for i in range(t.cur_records):
            k = t.get(i, "XWot")
            if 0 <= k < 48:
                v[k] = t.get(i, "XfbS")
    except KeyError:
        pass
    fs._tv_thresholds = v
    return v


def _role(rec: bytes, ptype: int, worth: int, T: list[int]) -> int:
    if ptype == 1:
        th = T[8:16]
        for k in range(6):
            if worth >= th[k]:
                return 10 + k
        return 16 if worth >= th[6] else 17 if worth >= th[7] else 18
    if ptype == 2:
        th = T[18:23]
        for k in range(3):
            if worth >= th[k]:
                return 19 + k
        return 22 if worth >= th[3] else 23 if worth >= th[4] else 24
    a61 = rec[LERV]
    th = T[1:6]
    if worth >= th[0]:
        return 0 if a61 >= T[45] else 1
    if worth >= th[1]:
        return 1 if a61 >= T[46] else (2 if a61 >= T[47] else 3)
    if worth >= th[2]:
        return 2 if a61 >= T[47] else 3
    return 4


def _worth(fs: FranchiseSave, p: Player, rec: bytes) -> int:
    """Position overall x 10 without rounding (the role input); cached per player."""
    cache = fs.__dict__.setdefault("_tv_worth", {})
    if p.rec in cache:
        return cache[p.rec]
    try:
        res = R.compute(p.kind, p.ptype, fs.get_ratings(p, True))
        prm = R.PARAMS[p.ptype]["overall"] if p.kind == "skater" else R.GOALIE["overall"]
        w = min(999, sum(res["raw"][c] * prm[c] for c in res["raw"]) // 100)
    except (KeyError, TypeError):
        w = 10 * rec[0x1C3] + 5
    cache[p.rec] = w
    return w


def _find_skater_block(b: bytes, year: int):
    y = struct.pack("<H", year)
    starts = set()
    i = b.find(y)
    while i >= 0:
        if i >= 4 and i + 2 < len(b) and b[i + 2] in (0, 9):
            starts.add(i - 4)
        i = b.find(y, i + 1)
    best, best_n = None, 0
    for s in sorted(starts):
        if s - 52 in starts:
            continue
        n, o = 0, s
        while o in starts:
            n, o = n + 1, o + 52
        if n > best_n:
            best, best_n = s, n
    return best, best_n


def season_stats(fs: FranchiseSave) -> dict:
    """{'year', 'stats': {pid: {'gp','g','a'}}}: the regular season of the current stats season (the latest year with
    a skater block in chunk 0x1F5B3F0C), summed over NHL clubs. Cached on the save."""
    cached = getattr(fs, "_tv_stats", None)
    if cached is not None:
        return cached
    out = {"year": None, "stats": {}}
    ch = next((c for c in fs.chunks if c["id"] == STATS_CHUNK), None)
    if ch is not None:
        b = bytes(ch["body"])
        top = (fs.date.year if fs.date else 2030) + 1
        for year in range(top, 2019, -1):
            o, n = _find_skater_block(b, year)
            if o is None or n < 50:
                continue
            ytag = struct.pack("<H", year)
            st = {}
            while o + 52 <= len(b) and b[o + 4:o + 6] == ytag:
                pid, club, yr, ty = struct.unpack_from("<HHHB", b, o)
                if ty == 0 and club < 32:
                    d = st.setdefault(pid, {"gp": 0, "g": 0, "a": 0})
                    d["gp"] += b[o + 0x29]
                    d["g"] += struct.unpack_from("<h", b, o + 0x16)[0]
                    d["a"] += struct.unpack_from("<h", b, o + 0x0C)[0]
                o += 52
            out = {"year": year, "stats": st}
            break
    fs._tv_stats = out
    return out


def _season_counter(fs: FranchiseSave, stats_year) -> int:
    """Stats season minus the franchise's first season (0 in the first season: July 7 2027 is still 2026-27)."""
    if stats_year is None:
        return 0
    if league_salary(fs) and fs.date:
        cap_season = fs.date.year if fs.date.month >= 7 else fs.date.year - 1
        first = cap_season - season_index(fs)
    else:
        first = FIRST_SEASON_FALLBACK
    return max(0, stats_year - first)


def player_value(fs: FranchiseSave, p: Player, cap: int | None = None, rating: int | None = None,
                 tier: int | None = None, acc: int | None = None) -> dict:
    """{'raw', 'percent'} for one player of a loaded save (age in whole years of 365 days at the save's date).
    rating / tier / acc override the stored live overall and potential bytes (the manager's pending edits). `cap`
    overrides the league player maximum used by the contract term (default: the save's WRGI type 28)."""
    r = fs.rec_bytes(p, original=True)
    if cap is None:
        ls = league_salary(fs)
        cap = ls["playerMax"] if ls else DEFAULT_PLAYER_MAX
    age = (fs.date - p.born).days // 365 if p.born and fs.date else 25
    pos = POS_GROUP.get(r[0x1AC], 0)
    salary = struct.unpack_from("<H", r, CAP_HIT)[0] * CAP_UNIT
    ovr = r[0x1C3] if rating is None else rating
    ptype = {0: 0, 1: 0, 2: 1, 3: 2}[pos]
    perf = 0
    if ptype != 2:                                   # goalie save % is not decoded yet: 0 for goalies
        st = season_stats(fs)
        d = st["stats"].get(struct.unpack_from("<H", r, 0x8C)[0])
        if d and d["gp"]:
            worth = _worth(fs, p, r) if rating is None or rating == r[0x1C3] else 10 * ovr + 5
            role = _role(r, ptype, worth, _thresholds(fs))
            perf = perf_term(role, ptype, d["gp"], 0, (d["g"] + d["a"]) * 100 // d["gp"], 0,
                             _season_counter(fs, st["year"]))
    morale = morale_term(morale_value(r), ovr, r[0x1A5])
    raw = raw_value(pos, ovr, age, r[TIER] if tier is None else tier, r[ACCURACY] if acc is None else acc, salary,
                    r[YEARS], cap, ext_years=max(0, min(15, r[EXT_YEARS])), perf=perf, morale=morale,
                    xf=xf_bonus(r))
    return {"raw": raw, "percent": bar_percent(raw)}
