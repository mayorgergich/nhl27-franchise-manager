"""The free-agent contract ask (advice only): what a player without a contract asks for.

Port of the game's ask rule (VERIFIED-consistent: 160 of 161 dated CPU signings of Jul 7 - Sep 13 2027 sit
inside ask x 71-171 %, 159 inside 76-142 %, median offer 88 % of the ask; years 213 of 214 inside the possible
lengths). The game's integer arithmetic throughout ((x / 100) x pct with truncating division, the $25k floor after
every step, the exact interpolation 0x038C3220).
1 role: worth (position overall x 10, unrounded) -> role 0-24 by the save's kLjp cut-offs (0x038F1610 / 0x038F1850);
2 base salary per year: age bracket shares of the league min-max range placed by worth inside the role band;
3 year 0 x calendar % (100 % Jul 1-5, 80 % Jul 24, 60 % Aug 15, 50 % Sep 28; 65 / 55 / 50 -> 93 % in season)
  x scarcity % (scarce top roles only); later years spread by player id; AAV clamped to the league min / max;
4 x performance % (points per 100 games against the role's band; 100 % in a franchise's first season under 40 GP);
5 years: entry-level 3 / 2 / 1 by age; prove-it 1-2 years below 95 % performance (85 for unsigned UFAs), else the
  role's length table (the most likely is shown); max 6 (7 in the re-sign phase); from Jul 24 a multi-year ask
  becomes 1 year.
Max rule input = save +0x158, the patience counter (in-memory +0x160 by the -8 mapping,
CONSISTENT; 1 = not interested in an extension, 2 never seen), so it fires for those players.
It is an "about" figure: the game re-asks only on the player's decision days (every 10-30 days) and the random
length moves the AAV by 1-2 %. Two guesses remain: the scarcity pool is every player without a club,
ranked by worth; later years keep today's worth; ELC potential = max(projected overall, stored ceiling).
"""
from __future__ import annotations

import datetime
import json
import struct
from pathlib import Path

from . import gamedata, ratings as R
from . import trades
from .franchise import FranchiseSave, Player

_D = gamedata.load("contract_ask.json")
E74, E77, E79, E60_1 = _D["e74"], {int(k): v for k, v in _D["e77"].items()}, _D["e79"], _D["e60_1"]
L46, L73 = _D["l46"], _D["l73"]
SHEET_BASE = _D["sheetBase"]
SHEET_PICKS = ["", "3RD", "2ND", "1ST + 3RD", "1ST + 2ND + 3RD", "TWO 1STS + 2ND + 3RD", "FOUR 1STS"]
CPU_OFFER = (76, 142, 88)            # CPU offers as % of the ask: usual low, usual high, median (Jul-Sep 2027)
SK_ORDER = ["OVR", "ckxF", "oskO", "pyYq", "YqOX", "oisw", "OTvp", "iCvN", "ShqX", "seUB", "kIjD", "KrwV", "gUBy",
            "ujcW", "VlLd", "oRUd", "fRaZ", "YqXz", "zRrS", "KQBB", "DCvJ", "bEdA", "TUty", "POYr", "ObeE", "Hvje"]
COMP6 = ["uvqy", "iRWs", "LERV", "iGzh", "hmtT", "fzEr"]
ROLE_NAMES = ["1st line F", "2nd line F", "3rd line scoring F", "3rd line checking F", "4th line F", "depth F",
              "minor scorer F", "minor checker F", "minor 4th F", "other F", "top-2 D", "top-4 D", "top-6 D",
              "depth D", "minor D", "minor D", "minor D", "minor D", "other D", "elite G", "starter G", "1B G",
              "backup G", "minor G", "other G"]
STATS_CHUNK = 0x1F5B3F0C


# ---------------------------------------------------------------------------------------------- game arithmetic
def _f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


def interp(xs, ys, x, clamp=True):
    """exact 0x038C3220: first segment holding x (ends inclusive); dx > 100 in float32."""
    for k in range(len(xs) - 1):
        a, b = xs[k], xs[k + 1]
        lo, hi = (a, b) if a <= b else (b, a)
        if not lo <= x <= hi:
            continue
        ylo, yhi = (ys[k], ys[k + 1]) if a <= b else (ys[k + 1], ys[k])
        dx, ymin, ymax, span = hi - lo, min(ylo, yhi), max(ylo, yhi), abs(ylo - yhi) + 1
        if dx > 100:
            fv = _f32(_f32(_f32(x - lo) * 100.0) / dx)
            if ylo != yhi and yhi <= ylo:
                fv = _f32(100.0 - fv)
            fv = _f32(_f32(fv * span) / 100.0)
            return max(ymin, min(ymax, int(fv) + ymin))
        pct = (x - lo) * 100 // dx if dx else 0
        q = pct if ylo <= yhi else 100 - pct
        if q <= 0:
            return ymin
        if q >= 100:
            return ymax
        return max(ymin, min(ymax, ymin + q * span // 100))
    if clamp:
        x0, x1, y0, y1 = xs[0], xs[-1], ys[0], ys[-1]
        if x1 < x0:
            x0, x1, y0, y1 = x1, x0, y1, y0
        if x >= x1:
            return y1
        if x <= x0:
            return y0
    return ys[0]


def _bracket(v, x, clamp=True):
    """0x038C3130"""
    if clamp:
        lo, hi = min(v[0], v[-1]), max(v[0], v[-1])
        x = max(lo, min(hi, x))
    for i in range(len(v) // 2):
        a, b = v[2 * i], v[2 * i + 1]
        if (a < b and a <= x <= b) or (a >= b and b <= x <= a):
            return i
    return 0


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


def f25(v):
    return int(v / 25000) * 25000 if v >= 0 else -int(-v / 25000) * 25000


def f5(v):
    return int(v / 5000) * 5000 if v >= 0 else -int(-v / 5000) * 5000


def cdiv(a, b):
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def _s8(b):
    return b - 256 if b > 127 else b


# ---------------------------------------------------------------------------------------------- league state
GAME_EPOCH = datetime.date(1900, 1, 1)     # the game's day counts (0x037B86E0)


def league(fs: FranchiseSave) -> dict:
    """WRGI leaguestates (tier 0): 0 league date, 25 league (stats) year, 27 min, 28 player max, 29 rookie max, 152 the offer-sheet
    scale; season index = league year - 2026 (0x03ADA490). Cached on the save."""
    cached = getattr(fs, "_ask_league", None)
    if cached is not None:
        return cached
    v = {}
    try:
        t = fs.db.table("WRGI")
        for i in range(t.cur_records):
            if t.get(i, "IjBZ") == 0:
                v.setdefault(t.get(i, "zXpZ"), t.get(i, "XfbS") - 2 ** 31)
    except (KeyError, ValueError, AttributeError):
        pass
    # the league date (type 0): days since 1900-01-01, the game's calendar (VERIFIED: it
    # equals the save header's date; the Excel epoch 1899-12-30 would read every date 2 days early)
    d = (GAME_EPOCH + datetime.timedelta(days=v[0])) if v.get(0) else (fs.date or datetime.date(2027, 7, 1))
    year = v.get(25, d.year if d.month >= 7 else d.year - 1)
    out = {"year": year, "seasonIdx": year - 2026, "min": v.get(27, 900_000), "max": v.get(28, 22_500_000),
           "rookieMax": v.get(29, 1_075_000), "sheetScale": v.get(152), "date": d}
    fs._ask_league = out
    return out


def kljp(fs: FranchiseSave) -> list[int]:
    return trades._thresholds(fs)


# ---------------------------------------------------------------------------------------------- calendar
def date_code(d: datetime.date) -> int:
    """legacy T46 via 0x03D00BF0: 0 (Oct 1) .. 1000; day 0-based (a guess)"""
    days, start = L46[0], L46[1]
    m, day = d.month - 1, min(d.day - 1, 30)
    pct = day * 100 // days[m] if day < days[m] else 100
    a, b = start[m], start[m + 1] or 1000
    return max(0, min(1000, (b - a) * pct // 100 + a))


def cal_x(d):
    return date_code(d) // 10


def cal_pct(role, x):
    """0x038F28C0: interp(T74 row 46 -> row 47 + row 45[role], x)"""
    return interp(E74[46], E74[47 + E74[45][role]], x, False)


def one_year_switch(role, x):
    """0x038F3E60: a 2+ year ask becomes 1 year once the calendar % <= T74 row 53[row 45[role]]"""
    return cal_pct(role, x) <= E74[53][E74[45][role]]


# ---------------------------------------------------------------------------------------------- the player
def _fwd_profile(att, k):
    """0x038F1490 forward profile k (enhancedkernel T79)"""
    w, ids = E79[2 * k + 1], E79[2 * k + 2]
    lo, hi = E79[0][2 * k], E79[0][2 * k + 1]
    s = W = 0
    for wi, ri in zip(w, ids):
        if ri:
            W += wi
            s += att[SK_ORDER[ri]] * wi
    s = max(lo * W, min(hi * W, s))
    return min(999, max(0, (s - lo * W) * 1000 // max(1, hi * W - lo * W))) * 0x199a >> 16


def _off_score(comp):
    """attribute 0x3D (enhancedkernel T60 row 1)"""
    return sum(w * comp[k] for w, k in zip(E60_1, COMP6)) // 100


def role_grade(posg, worth, T, comp=None, att=None):
    """0x038F1610 / 0x038F1850 (VERIFIED by the June fit)"""
    if posg == 1:
        th = T[8:16]
        for k in range(6):
            if worth >= th[k]:
                return 10 + k
        return 16 if worth >= th[6] else 17 if worth >= th[7] else 18
    if posg == 2:
        th = T[18:23]
        for k in range(3):
            if worth >= th[k]:
                return 19 + k
        return 22 if worth >= th[3] else 23 if worth >= th[4] else 24
    tier = next((k + 1 for k in range(5) if worth >= T[1 + k]), 6)
    if comp is None:
        return {1: 0, 2: 1, 3: 2, 4: 4, 5: 6, 6: 9}[tier]
    a3d = _off_score(comp)
    if tier == 1:
        return 0 if a3d >= T[45] else 1
    if tier in (2, 3):
        if tier == 2 and a3d >= T[46]:
            return 1
        return 2 if a3d >= T[47] else 3
    if tier == 4:
        return 5 if (comp["fzEr"] < a3d and _fwd_profile(att, 1) < a3d) else 4
    if tier == 5:
        return 6 if (comp["fzEr"] <= a3d and _fwd_profile(att, 1) <= a3d) else 7
    return 9


def worth_role(fs: FranchiseSave, p: Player) -> tuple[int, int, int, int]:
    """(worth, role, position group 0 F / 1 D / 2 G, overall), cached per player."""
    cache = fs.__dict__.setdefault("_ask_role", {})
    if p.rec in cache:
        return cache[p.rec]
    rec = fs.rec_bytes(p, original=True)
    att = fs.get_ratings(p, True)
    pos = rec[0x1ac]
    posg = 2 if pos == 4 else 1 if pos == 3 else 0
    try:
        res = R.compute(p.kind, p.ptype, att)
        prm = R.PARAMS[p.ptype]["overall"] if p.kind == "skater" else R.GOALIE["overall"]
        worth = min(999, sum(res["raw"][c] * prm[c] for c in res["raw"]) // 100)
        role = role_grade(posg, worth, kljp(fs), res if p.kind == "skater" else None, att)
        ovr = res["FLFh"]
    except (KeyError, TypeError):
        worth, ovr = 10 * rec[0x1C3] + 5, rec[0x1C3]
        role = role_grade(posg, worth, kljp(fs))
    cache[p.rec] = out = (worth, role, posg, ovr)
    return out


# ---------------------------------------------------------------------------------------------- salary model
def _shares(age, role):
    br = E74[0]
    a = max(min(br[0], br[-1]), min(max(br[0], br[-1]), age))
    k = next((i for i in range(len(br) // 2) if br[2 * i] <= a <= br[2 * i + 1]), 0)
    row = E74[1 + k]
    return row[2 * role], row[2 * role + 1]


def _band(role, T):
    k = {0: 0, 1: 1, 2: 2, 3: 2, 4: 3, 5: 3, 6: 4, 7: 4, 8: 4, 9: 5}.get(role)
    if k is None:
        k = role - 3 if 10 <= role <= 18 else role - 2 if 19 <= role <= 24 else None
    if k is None:
        return 999, 0
    return T[k], T[k + 1]


def year_salary(age, role, worth, mn, mx, T):
    """0x038F3030: one contract year's salary before the year-0 / spread multipliers"""
    sa, sb = _shares(age, role)
    rng = mx // 10 - mn // 10
    A = ((sa * rng) & 0xffffffff) // 100 + mn
    B = ((rng * sb) & 0xffffffff) // 100 + mn
    hi, lo = _band(role, T)
    hi -= 1
    span = abs(hi - lo) or 1
    base = lo if (hi - lo != 0 and lo <= hi) else hi
    hi = max(hi, lo)
    w = max(base, min(hi, worth))
    pct = (w - base) * 100 // span
    c = E74[5][role]
    y = interp(E74[6 + 2 * c], E74[7 + 2 * c], pct, False)
    r = y if B <= A else 100 - y
    lo2, hi2 = min(A, B), max(A, B)
    if 1 <= r <= 99:
        d = abs(A - B) + 1
        u = r * d // 100 if d < 1000000 else r * (d // 100)
        sal = max(lo2, min(hi2, lo2 + u))
    elif r == 0:
        sal = lo2
    else:
        sal = hi2
    return f25(sal)


def _spread_pct(pid, y):
    row = E74[26]
    s = row[min(y, len(row) - 1)]
    if s == 0:
        return 0
    k = pid % 100
    if s < 0:
        k = 100 - k
    a = abs(s)
    if 1 <= k <= 99:
        u = k * (2 * a + 1) // 100 if a < 500000 else k * (a // 50)
        return max(-a, min(a, u - a))
    return a if k != 0 else -a


def scarcity(role, pool, pid):
    """0x03A5D920: roles with T74 row 34 != 0 only; pool = [(role, worth, pid)] including the player (pid)."""
    r34 = E74[34]
    if r34[role] == 0:
        return 100
    a, b = E74[4][2 * role], E74[4][2 * role + 1]
    compat = set(range(role + a, role + b + 1)) if a <= b else set()
    demand = sum(r34[k] for k in compat if 0 <= k < 25)
    members = sorted((x for x in pool if x[0] in compat), key=lambda x: -x[1])
    count = len(members)
    rank = next((i for i, x in enumerate(members) if x[2] == pid), 0)
    rank_pct = rank * 100 // (count - 1) if count > 1 else 0
    rows = (39, 40) if role >= 19 else (37, 38) if role > 9 else (35, 36)
    sup = interp(E74[rows[0]], E74[rows[1]], count * 100 // max(1, demand), True)
    w = E74[41][role]
    top = interp(E74[42], E74[43], rank_pct, True) * w // 100 if w else 0
    return sup + top


def _aav(pid, age, role, worth, d, years, mn, mx, T, pool):
    """0x03A5D170 -> 0x038F2890 -> 0x038F28C0 for `years` years, before the performance %"""
    cal = cal_pct(role, cal_x(d))
    dem = scarcity(role, pool, pid) if pool is not None else 100
    tot = 0
    for y in range(years):
        sal = year_salary(age, role, worth, mn, mx, T)
        if y == 0:
            sal = cdiv(sal, 100) * cal
            if dem != 100:
                sal = cdiv(sal, 100) * dem
        else:
            sp = _spread_pct(pid, y)
            if sp:
                sal = (sp + 100) * cdiv(sal, 100)
        sal = max(mn, min(mx, sal))
        tot += f25(sal)
        if age < E74[28][0]:                     # the player is aged one year per contract year (under 31)
            age += 1
    return max(mn, min(mx, f25(tot // years)))


# ---------------------------------------------------------------------------------------------- stats and perf %
def stats(fs: FranchiseSave) -> dict:
    """pid -> [gp this, gp last, rate this, rate last] (points x 100 / GP; goalies (SA - GA) x 1000 / SA) for the
    league year and, past the first season, the year before (0x039991C0). Cached."""
    cached = getattr(fs, "_ask_stats", None)
    if cached is not None:
        return cached
    lg = league(fs)
    ch = next((c for c in fs.chunks if c["id"] == STATS_CHUNK), None)
    b = bytes(ch["body"]) if ch is not None else b""
    kind = {p.pid: p.kind for p in fs.players}

    def season(year):
        y = struct.pack("<H", year)
        sk, gl, seen = {}, {}, set()
        i = b.find(y)
        while i >= 0:
            o = i - 4
            if o >= 0 and o not in seen and b[i + 2] == 0:
                pid, club = struct.unpack_from("<HH", b, o)
                k = kind.get(pid)
                if club < 32 and k:
                    if k == "skater" and o + 52 <= len(b):
                        gp = b[o + 0x29]
                        if 0 < gp <= 90:
                            dd = sk.setdefault(pid, {"gp": 0, "pts": 0})
                            dd["gp"] += gp
                            dd["pts"] += struct.unpack_from("<h", b, o + 0x16)[0] + struct.unpack_from("<h", b, o + 0x0C)[0]
                            seen.add(o)
                    elif k == "goalie" and o + 48 <= len(b):
                        gp = struct.unpack_from("<H", b, o + 0x0E)[0]
                        if 0 < gp <= 90:
                            dd = gl.setdefault(pid, {"gp": 0, "ga": 0, "sa": 0})
                            dd["gp"] += gp
                            dd["ga"] += struct.unpack_from("<H", b, o + 0x12)[0]
                            dd["sa"] += struct.unpack_from("<H", b, o + 0x24)[0]
                            seen.add(o)
            i = b.find(y, i + 1)
        return sk, gl

    out: dict = {}
    seasons = [season(lg["year"]), season(lg["year"] - 1) if lg["seasonIdx"] > 0 else ({}, {})]
    for k, (s_, g_) in enumerate(seasons):
        for pid, v in s_.items():
            o = out.setdefault(pid, [0, 0, 0, 0])
            o[k], o[2 + k] = v["gp"], v["pts"] * 100 // v["gp"] if v["gp"] else 0
        for pid, v in g_.items():
            o = out.setdefault(pid, [0, 0, 0, 0])
            o[k] = v["gp"]
            o[2 + k] = (v["sa"] - v["ga"]) * 1000 // v["sa"] if v["sa"] > 0 and v["sa"] >= v["ga"] else 0
    fs._ask_stats = out
    return out


def perf_pct(role, ptype, gp_this, gp_last, r_this, r_last, season_idx):
    """0x03D01810 in ask mode (rows 5/6 below the band, 7/8 above; goalie axes 199/200), clamped 0..1000 %"""
    T = L73
    blo, bhi = T[0][2 * role], T[0][2 * role + 1]
    lo_axis, hi_axis = (199, 200) if ptype == 2 else (5, 7)
    above, below = 8, 6
    if gp_this < T[10][ptype]:
        if season_idx < 1:
            return 100
        games = gp_this + gp_last
        w = 0 if games <= 0 else (gp_last * r_last * 100 // games + r_this * gp_this * 100 // games) // 100
        blk = T[9][role] * 14
        gi = _bracket(T[11 + blk], games, clamp=False)
        pi = _bracket(T[12 + blk], w, clamp=True)
        code = T[13 + blk + gi][pi]
        if code == 1:
            return 100
        if code in (0, 2):
            r = above if code == 2 else below
            return max(0, min(1000, _place_pct(T[r][2 * role], T[r][2 * role + 1], T[19 + blk + gi][pi])))
        x = w
    else:
        x = r_this
    if x < blo:
        if blo < 1:
            return 100
        pct = _pct_between(T[lo_axis][0], T[lo_axis][1], x * 100 // blo)
        r = below
    else:
        if bhi < 1 or x <= bhi:
            return 100
        pct = _pct_between(T[hi_axis][0], T[hi_axis][1], x * 100 // bhi)
        r = above
    return max(0, min(1000, _place_pct(T[r][2 * role], T[r][2 * role + 1], pct)))


def _max_rule(aav, mn, mx):
    """0x038F32B0 (attr 0x73 in {1, 2})"""
    x = int(_f32(_f32(_f32(aav) / _f32(mx)) * 100.0))
    pct = interp(E77[8], E77[9], x, True)
    return max(mn, min(mx, f25((pct + 100) * cdiv(aav, 100))))


# ---------------------------------------------------------------------------------------------- years
def years_dist(age, role):
    """0x038F2650: T74 row 17 age pairs -> row 18 + k, max [2r], min [2r+1]; weights row 20 + min(max - min, 5)"""
    br = E74[17]
    a = max(min(br[0], br[-1]), min(max(br[0], br[-1]), age))
    k = next((i for i in range(len(br) // 2) if br[2 * i] <= a <= br[2 * i + 1]), 0)
    row = E74[18 + k]
    hi, lo = row[2 * role], row[2 * role + 1]
    d = hi - lo
    if d == 0:
        return {hi: 100}
    w = E74[20 + min(d, 5)]
    return {hi - i: wi for i, wi in enumerate(w)}


def _prove_it(perf, status):
    thr = L73[195 if status in (-1, 5) else 194][0]
    n = L73[196][0]
    return perf < thr, ({1 + i: 100 // n for i in range(n)} if n else {1: 100}), thr


def _elc(fs, p, d, lg, ovr):
    rec = fs.rec_bytes(p, original=True)
    m = max(ovr, max(ovr, rec[0x1cc], rec[0x1cf]))
    if m >= 79:
        v = lg["rookieMax"]
    elif m > 72:
        v = int(_f32(_f32(m - 72) / 7.0) * _f32(lg["rookieMax"] - lg["min"])) + lg["min"]
    else:
        v = lg["min"]
    v = max(lg["min"], min(lg["rookieMax"], f5(v)))
    age = p.age(d) or 0
    return max(lg["min"], v), (3 if age <= 21 else (2 if age < 25 else 1))


# ---------------------------------------------------------------------------------------------- the ask
def pool(fs: FranchiseSave) -> list[tuple]:
    """A guess: every player without a club, as (role, worth, pid). Cached."""
    cached = getattr(fs, "_ask_pool", None)
    if cached is None:
        cached = []
        for p in fs.players:
            if p.team_row is None:
                w, r, _, _ = worth_role(fs, p)
                cached.append((r, w, p.pid))
        fs._ask_pool = cached
        fs._ask_pool_pids = {x[2] for x in cached}
    return cached


def ask(fs: FranchiseSave, p: Player, d: datetime.date | None = None, years: int | None = None,
        resign_phase: bool = False) -> dict:
    """{'path' ELC | FA, 'aav', 'years', 'yearsDist', 'perf', 'proveIt', 'oneYear', 'calPct', 'role', 'roleName'}"""
    lg = league(fs)
    d = d or lg["date"]
    rec = fs.rec_bytes(p, original=True)
    worth, role, posg, ovr = worth_role(fs, p)
    status = _s8(rec[0x14d])
    age = p.age(d) or 0
    out = {"role": role, "roleName": ROLE_NAMES[role], "worth": worth, "age": age, "status": status,
           "date": d.isoformat()}
    if status == 1 or rec[0x14f] == 1 or (p.team_row is None and status == 0 and age <= 20):
        sal, yrs = _elc(fs, p, d, lg, ovr)
        out.update(path="ELC", aav=sal, years=min(8, years or yrs), yearsDist={yrs: 100}, perf=100, proveIt=False,
                   oneYear=False, calPct=100)
        return out
    st = stats(fs).get(p.pid, [0, 0, 0, 0])
    ptype = 2 if p.kind == "goalie" else (1 if posg == 1 else 0)
    perf = perf_pct(role, ptype, st[0], st[1], st[2], st[3], lg["seasonIdx"])
    short, pdist, _thr = _prove_it(perf, status)
    dist = pdist if short else years_dist(min(50, max(18, age)), role)
    x = cal_x(d)
    switch = one_year_switch(role, x)
    if years is None:
        yrs = min(max(dist, key=lambda k: (dist[k], k)), 7 if resign_phase else 6)
        if yrs >= 2 and switch:
            yrs = 1
    else:
        yrs = years
    pl = pool(fs)
    if p.pid not in fs._ask_pool_pids:                   # a player with a club (re-sign ask): counted in the pool
        pl = pl + [(role, worth, p.pid)]
    aav = _aav(p.pid, age, role, worth, d, yrs, lg["min"], lg["max"], kljp(fs), pl)
    if perf != 100:
        aav = max(lg["min"], min(lg["max"], f25(cdiv(aav, 100) * perf)))
    if rec[0x158] in (1, 2):
        aav = _max_rule(aav, lg["min"], lg["max"])
    out.update(path="FA", aav=aav, years=yrs, yearsDist=dist, perf=perf, proveIt=short, oneYear=switch,
               calPct=cal_pct(role, x))
    return out


# ---------------------------------------------------------------------------------------------- offer sheets
def sheet_tiers(fs: FranchiseSave) -> list[int] | None:
    """The six offer-sheet compensation thresholds (AAV) for this season: static table x WRGI type 152 / 1,000,000
    (float32). Whether a tier starts at >= or > is not read. None without type 152."""
    sc = league(fs)["sheetScale"]
    if not sc:
        return None
    k = _f32(sc / 1_000_000)
    return [int(_f32(b * k)) for b in SHEET_BASE[1:]]


def sheet_cost(fs: FranchiseSave, aav: int, years: int) -> str:
    """The picks an offer sheet of `aav` x `years` costs (deals over 5 years count years x AAV / 5)."""
    tiers = sheet_tiers(fs)
    if not tiers:
        return ""
    v = aav * years // 5 if years > 5 else aav
    n = sum(1 for t in tiers if v >= t)
    return SHEET_PICKS[n] or "NO PICKS"
