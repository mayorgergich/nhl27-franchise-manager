"""What the game's auto line builder would put on a club's lines and special units (read-only advice).

Port of the game's builder (LinesMgr DoBestLines 0x03D11A50 for even strength, 0x03D146C0 for PP / PK units).

Default path (what CPU clubs run): the coach helper = the 24-feature coachingkernel model (0x03C863B0) on the block
T74-T79 chosen from the head coach's scheme, the league season stage (WRGI type 193) and the club's standings rank;
even-strength candidates sorted by attribute 0x5E (overall in tenths of rating copy 2), slots filled strongest first;
PP / PK units fill per group in key order.

Accuracy label: EXACT for CPU clubs at fresh saves (32/32 clubs on the season-start save), 95-99 % of slots
in-season (injuries, hot lines and the user's own edits are not modelled; the PK forward factor reads the club's
CURRENT even-strength line of each skater).

auto_lines(fs, club) -> {slot name: player id or None}; current_lines(fs, club) -> same shape from the rgQY bits.
Slot names are the rgQY field names: l1c..l4rw, l1ld..l3rd, pp_1c..pp_2rd, pp4_1c..pp4_2rd (no rw),
pk4_1c..pk4_3rd (no rw), pk3_1c..pk3_3rd (c, ld, rd). Kernel tables: data/autolines.json.
"""
from __future__ import annotations

import json
import struct
from functools import lru_cache
from pathlib import Path

from . import gamedata, asks
from . import chemistry as CH
from . import growth as GR
from . import lottery
from . import ratings as RT
from .franchise import FranchiseSave

_D = gamedata.load("autolines.json")
CK = {int(k): v for k, v in _D["coachingkernel"].items()}
EK = {int(k): v for k, v in _D["enhancedkernel"].items()}
LB = {int(k): v for k, v in _D["legacybrkfeatureskernel"].items()}
XK = {int(k): v for k, v in _D["xfactorskernel"].items()}

# ---- player record rating maps: current copy 1, later copy 2
A1 = {0x1be: "oskO", 0x1bf: "pyYq", 0x1c0: "seUB", 0x1c1: "kIjD", 0x1c3: "FLFh", 0x1c4: "oRUd", 0x1c5: "fRaZ", 0x1c7: "bEdA"}
_LAY9 = ["oskO", "pyYq", "seUB", "kIjD", "FLFh", "oRUd", "fRaZ", None, "bEdA"]
A2 = {0x1e9 + i: k for i, k in enumerate(_LAY9) if k}
_B_ORDER = ["ckxF", "YqOX", "oisw", "OTvp", "iCvN", "ShqX", "KrwV", "gUBy", "ujcW", "VlLd", "YqXz",
            "zRrS", "KQBB", "DCvJ", "TUty", "POYr", "ObeE", "Hvje"]
B1 = {0x21a + i: k for i, k in enumerate(_B_ORDER)}
B2 = {0x269 + i: k for i, k in enumerate(_B_ORDER)}
SK_ORDER = ["OVR", "ckxF", "oskO", "pyYq", "YqOX", "oisw", "OTvp", "iCvN", "ShqX", "seUB", "kIjD", "KrwV", "gUBy",
            "ujcW", "VlLd", "oRUd", "fRaZ", "YqXz", "zRrS", "KQBB", "DCvJ", "bEdA", "TUty", "POYr", "ObeE", "Hvje"]
CAT_OFF = [None, 0x28F, 0x28D, 0x28E, 0x290, 0x28C, 0x28B]      # category byte k -> save offset
AGE_MIN, AGE_MAX = 14, 90
F0_OFF = 0x1ED
A5E_COPY = 2
T15 = LB[15]
T14R19 = LB[14][19]
GROUP = {0: 0, 1: 1, 2: 1, 3: 2}                                # save position +0x1AC -> slot group C / W / D
SLOTGRP = {0: 0, 1: 1, 2: 1, 3: 2, 4: 2}
SL = ["c", "lw", "rw", "ld", "rd"]
LAYOUT = {7: [0, 1, 2, 3, 4], 8: [0, 1, 2, 3, 4], 9: [0, 1, 3, 4], 10: [0, 1, 3, 4],
          11: [0, 1, 3, 4], 12: [0, 1, 3, 4], 13: [0, 1, 3, 4], 14: [0, 3, 4], 15: [0, 3, 4], 16: [0, 3, 4]}
FIELDS = {7: "pp_1", 8: "pp_2", 9: "pp4_1", 10: "pp4_2", 11: "pk4_1", 12: "pk4_2", 13: "pk4_3",
          14: "pk3_1", 15: "pk3_2", 16: "pk3_3"}
UNIT_GROUPS = [(7, 8), (9, 10), (11, 13), (14, 16)]


def slot_names() -> list[str]:
    """Every slot the builder fills, in a stable order."""
    out = []
    for line in range(4):
        out += [f"l{line + 1}{SL[s]}" for s in ([0, 1, 2] + ([3, 4] if line < 3 else []))]
    for line, pos in LAYOUT.items():
        out += [FIELDS[line] + SL[s] for s in pos]
    return out


SLOTS = slot_names()


# ------------------------------------------------------------------------------------------------ game arithmetic
def interp(xs, ys, x):
    """0x038C3220."""
    if x <= xs[0]:
        return ys[0]
    for (x0, y0), (x1, y1) in zip(zip(xs, ys), zip(xs[1:], ys[1:])):
        if x0 <= x <= x1 and x1 != x0:
            pct = (x - x0) * 100 // (x1 - x0)
            if y1 < y0:
                pct = 100 - pct
            lo, hi = min(y0, y1), max(y0, y1)
            if pct <= 0:
                return lo
            if pct >= 100:
                return hi
            return max(lo, min(hi, lo + (hi - lo + 1) * pct // 100))
    return ys[-1]


def interp_any(xs, ys, x):
    if xs[0] > xs[-1]:
        xs, ys = xs[::-1], ys[::-1]
    return interp(xs, ys, x)


def bracket(row, x):
    for k in range(len(row) // 2):
        if row[2 * k] <= x <= row[2 * k + 1]:
            return k
    return 0 if x < row[0] else len(row) // 2 - 1


def clamp100(v):
    return 0 if v < 0 else (100 if v > 99 else v)



def factor(prim, sec, slot, off=32):
    """0x03D14C40 slot factor: T15 primary rows off+prim, secondary off+5+sec, centre rule row 44."""
    pf = T15[off + prim][slot]
    if sec == -1:
        return pf
    sf = T15[off + 5 + sec][slot]
    best = max(pf, sf)
    if prim == 0 and slot != 0 and pf > sf and T15[44][0 if sec == 1 else 1] < pf - sf:
        return sf
    return best


# ------------------------------------------------------------------------------------------------ helper model
def type_index(rec):
    """in-memory +0x2D0 (0x03979A70): F Grinder 0 .. Enforcer F 5, D Defensive 6 .. Two-Way D 9."""
    pos, t = rec[0x1AC], rec[0x1DF]
    if pos == 3:
        return 6 + (t - 1 if 2 <= t <= 4 else 0)
    return t - 5 if 6 <= t <= 10 else 0


def rating_ids(rec, copy=1):
    A, B = (A1, B1) if copy == 1 else (A2, B2)
    att = {k: rec[o] for o, k in A.items()}
    att.update({k: rec[o] for o, k in B.items()})
    return [att.get(k, 0) for k in SK_ORDER]


def profile(r, table, k):
    """0x038F1490 profile k of enhancedkernel table."""
    T = EK[table]
    w, ids = T[2 * k + 1], T[2 * k + 2]
    lo, hi = T[0][2 * k], T[0][2 * k + 1]
    s = W = 0
    for wi, ri in zip(w, ids):
        if ri:
            W += wi
            s += r[ri] * wi
    s = max(lo * W, min(hi * W, s))
    return min(999, max(0, (s - lo * W) * 1000 // max(1, hi * W - lo * W))) * 0x199a >> 16


def _build_xf_lists():
    lists = []
    for k in range(7):
        pairs = XK[2][3 * k]
        lists.append({pairs[2 * i + 1]: (XK[2][3 * k + 1][i], XK[2][3 * k + 2][i])
                      for i in range(len(pairs) // 2) if pairs[2 * i + 1] != -1})
    return lists


XF_LISTS = _build_xf_lists()


def xfactors(rec):
    if rec[0x1AC] == 4 or len(rec) < 0x2E8 + 24:
        return []
    v = struct.unpack_from("<6i", rec, 0x2E8)
    return [(v[i], v[3 + i]) for i in range(3) if 0 <= v[i] <= 30]


def xf_features(rec, block_v=0):
    xf = xfactors(rec)
    out = []
    for k in range(7):
        v = 0
        for i, _t in xf[:3]:
            if i in XF_LISTS[k]:
                val, fi = XF_LISTS[k][i]
                if fi != -1:
                    val = val * XK[3][fi][block_v] // 100
                v += val
        out.append(v)
    return out


@lru_cache(maxsize=None)
def style_desc(style):
    """0x03C73A50: coachingkernel T7 style description (4 elements)."""
    T7, T20 = CK[7], CK[20]
    r0 = T7[0]
    i = next((k for k in range(len(r0) // 2) if r0[2 * k] <= style <= r0[2 * k + 1]), 0)
    b = 6 * i
    out = []
    for j in range(4):
        comps = []
        for m in range(4):
            v = T7[b + 1 + j][m]
            comps.append((max(0, min(10, v)), max(0, min(11, T20[4 + 2 * m][v] + 3 * m)), max(0, min(4, T20[5 + 2 * m][v]))))
        out.append((comps, max(0, min(3, T7[b + 5][j])), max(0, min(4, T7[b + 6][j]))))
    return out


def style_fit(a1c, pe, ce):
    """0x03C79DC0: fit of a player style element to a coach style element (0-100)."""
    T37 = CK[37]
    yrow = T37[167 + bracket(T37[165], a1c)]
    xrow = T37[166]
    s = 0
    for m in range(4):
        _, pcol, ptyp = pe[0][m]
        ccol = ce[0][m][1]
        val = T37[32 + 13 * m + 3 * ptyp + pcol][ccol - 3 * m]
        s += interp(xrow, yrow, val)
    pt, ps = pe[1], pe[2]
    row = 183 + ps if pt == 3 else 96 + pt + 3 * ps
    s += interp(xrow, yrow, T37[row][ce[1]])
    return s // 5


@lru_cache(maxsize=None)
def scheme_fit(player_style, a1c, coach_style, elem=0):
    """0x03C867B0: (f15, f16) = fit to coach elements 0-1 and 2-3."""
    pe = style_desc(max(0, min(232, player_style)))[max(0, min(3, elem))]
    cd = style_desc(max(0, min(232, coach_style)))
    o = [min(100, max(0, style_fit(max(1, min(10, a1c)), pe, ce))) for ce in cd]
    return min(100, (o[0] + o[1]) // 2), min(100, (o[2] + o[3]) // 2)


def features(rec, coach_style=None):
    """The 24 helper features (rating copy 1, overall byte +0x1ED)."""
    is_d = rec[0x1AC] == 3
    r = rating_ids(rec, 1)
    cat = [rec[F0_OFF]] + [rec[CAT_OFF[k]] for k in range(1, 7)]
    ct = EK[66 if is_d else 60]
    a3d = min(99, max(0, sum(w * c for w, c in zip(ct[1], cat[1:7])) // 100))
    a3e = min(99, max(0, sum(w * c for w, c in zip(ct[2], cat[1:7])) // 100))
    prof = ([profile(r, 75, k) for k in range(3)] + [0]) if is_d else [profile(r, 79, k) for k in range(4)]
    a43 = profile(r, 83, 0)
    ceil = GR.eff_ceiling(rec[0x1D5], rec[0x1D2], GR._s8(rec[0x1D3]))
    sf = [0, 0]
    if coach_style is not None and not is_d:
        sf = list(scheme_fit(struct.unpack_from("<h", rec, 0x118)[0], rec[0x19E], coach_style))
    f = [rec[F0_OFF]] + cat[1:7] + [a3d, a3e] + prof + [a43, ceil] + sf + xf_features(rec)
    return [clamp100(v) for v in f]


def model(f, ptype, age, block):
    """0x03C863B0 on coachingkernel T(block) (74..79): 7 helper rating types."""
    B = CK[block]
    out = []
    for k in range(7):
        g, c = (0, k) if k < 3 else ((1, k - 3) if k < 6 else (2, 0))
        v = 0
        for fid, w in zip(B[2 * k], B[2 * k + 1]):
            if fid > 23:
                break
            v += f[fid] * w // 100
        tf = B[17 + g][c]
        if tf != -1:
            v = v * B[14 + tf][ptype] // 100
        ag = B[21 + g][c]
        if ag != -1:
            v = interp(B[24], B[25 + ag], max(AGE_MIN, min(AGE_MAX, age))) * v // 100
        out.append(clamp100(v))
    return out


def ovr10(rec, copy=A5E_COPY):
    """Overall in tenths (attr 0x5E on rating copy 2) from the skater overall formula."""
    A, B = (A1, B1) if copy == 1 else (A2, B2)
    att = {k: rec[o] for o, k in A.items() if k != "FLFh"}
    att.update({k: rec[o] for o, k in B.items()})
    pt = rec[0x1DF]
    if pt not in RT.PARAMS:
        return rec[0x1C3] * 10
    res = RT.compute("skater", pt, att)
    return min(999, sum(res["raw"][c] * RT.PARAMS[pt]["overall"][c] for c in RT.COMPOSITES) // 100)


# ------------------------------------------------------------------------------------------------ block per club
def _scheme(style):
    T13 = CK[13]
    r0 = T13[0]
    for k in range(len(r0) // 2):
        if r0[2 * k] <= style <= r0[2 * k + 1]:
            return max(0, min(4, T13[1][k]))
    return max(0, min(4, T13[1][0]))


def _band(c, rank, size=32):
    T73 = CK[73]
    x = rank * 100 // max(5, min(48, size))
    r = T73[6 * c]
    for k in range(len(r) // 2):
        if r[2 * k] <= x <= r[2 * k + 1]:
            return k
    return 0


def _block_for(c, s, b):
    v = CK[73][6 * c + 1 + s][b]
    return 74 + v if 1 <= v <= 5 else 74


def _c_from_state(v):
    if v == 0:
        return 0
    if 1 <= v <= 3:
        return v
    if v in (4, 5):
        return 3
    return 1 if v == 6 else 2


def league_state(fs: FranchiseSave, key: int = 193) -> int:
    t = fs.db.table("WRGI")
    for i in range(t.cur_records):
        if t.get(i, "zXpZ") == key and t.get(i, "IjBZ") == 0:
            return t.get(i, "XfbS") - 2 ** 31
    return 0


def standings_rank(fs: FranchiseSave) -> dict[int, int]:
    T = lottery.standings(fs)

    def g(t, k):
        return T.get(t, {}).get(k, 0)
    order = sorted(range(32), key=lambda t: (-g(t, "pts"), -g(t, "rw"), -g(t, "row"), -g(t, "w"), t))
    return {t: i + 1 for i, t in enumerate(order)}


def _head_styles(fs: FranchiseSave) -> dict[int, int]:
    out = {}
    for c in CH.coaches(fs):          # the last head coach of a club is kept
        if c["role"] == 0 and c["team"] < 32:
            out[c["team"]] = c["style"]
    return out


def coach_blocks(fs: FranchiseSave) -> dict[int, int]:
    """club -> coachingkernel block 74-79 (cached on the save)."""
    cache = fs.__dict__.get("_autolines_blocks")
    if cache is not None:
        return cache
    c = _c_from_state(league_state(fs))
    ranks = standings_rank(fs)
    hc = _head_styles(fs)
    out = {}
    for team in range(32):
        if team not in hc:
            out[team] = _block_for(2, 0, _band(2, ranks.get(team, 1)))
        else:
            out[team] = _block_for(c, _scheme(hc[team]), _band(c, ranks.get(team, 1)))
    fs.__dict__["_autolines_blocks"] = out
    return out


# ------------------------------------------------------------------------------------------------ club inputs
def _rows(fs: FranchiseSave, club: int) -> list[dict]:
    """The club's rgQY rows in key order (stale rows skipped)."""
    t = fs.db.table("rgQY")
    names = list(CH.RGQY.items())
    rows = []
    for i in range(t.cur_records):
        if t.get(i, CH.RGQY["team"]) == club and t.get(i, CH.RGQY["key"]) // 40 == club:
            rows.append({n: t.get(i, c) for n, c in names})
    rows.sort(key=lambda r: r["key"])
    return rows


def _by_pid(fs: FranchiseSave) -> dict:
    cache = fs.__dict__.get("_autolines_pid")
    if cache is None:
        cache = {p.pid: p for p in fs.players}        # a later record wins
        fs.__dict__["_autolines_pid"] = cache
    return cache


def _club_players(fs: FranchiseSave, club: int, rows: list[dict]) -> list[dict]:
    by = _by_pid(fs)
    date = asks.league(fs)["date"]
    block = coach_blocks(fs)[club]
    cs = _head_styles(fs).get(club)
    pl = []
    for r in rows:
        p = by.get(r["playerindex"])
        if p is None or r["rosterstatus"] != 1:
            continue
        rec = fs.rec_bytes(p, original=True)
        if rec[0x1AC] == 4:
            continue
        f = features(rec, cs)
        age = (date.year - p.born.year - ((date.month, date.day) < (p.born.month, p.born.day))) if p.born else 25
        ht = model(f, type_index(rec), age, block)
        fl = next((n for n in range(4) for k in ("c", "lw", "rw") if r.get(f"l{n + 1}{k}") == 1), None)
        pl.append(dict(id=r["playerindex"], grp=GROUP[rec[0x1AC]], prim=struct.unpack_from("b", rec, 0x1AD)[0],
                       sec=struct.unpack_from("b", rec, 0x1AE)[0], ovr=rec[0x1C3], fline=fl, ht=ht, f=f,
                       o10=ovr10(rec)))
    return pl


# ------------------------------------------------------------------------------------------------ builders
def fo_bonus(p, slot, row):
    """winger at C with a secondary position: interp(attr 0x42, T15 row -> row + 1)."""
    if p["grp"] == 1 and slot == 0 and p["sec"] != 0:
        return interp_any(T15[row], T15[row + 1], p["f"][12])
    return 0


def ev_rating(p, slot, line):
    ht = p["ht"]
    if slot >= 3:
        return ht[6] if p["grp"] == 2 else (ht[1] or p["ovr"])
    if p["grp"] == 2:
        return ht[6]
    return ht[0 if line < 2 else 1] or p["ovr"]


def ev_build(players: list[dict]) -> dict[str, int]:
    players = sorted(players, key=lambda p: -p["o10"])          # stable: equal values keep roster order
    used = set()
    out = {}
    for line in range(4):
        slots = [0, 1, 2] + ([3, 4] if line < 3 else [])
        sc = {s: {} for s in slots}
        for i, p in enumerate(players):
            if p["id"] in used:
                continue
            for s in slots:
                fac = factor(p["prim"], p["sec"], s) + fo_bonus(p, s, 42)
                sc[s][i] = ev_rating(p, s, line) * fac // 100
        for group in ([0, 1, 2], [3, 4]):
            todo = [s for s in group if s in slots]
            taken = set()
            while todo:
                best = None
                for s in todo:
                    vals = [(v, i) for i, v in sc[s].items() if i not in taken and v > 0]
                    if not vals:
                        continue
                    m = max(v for v, _ in vals)
                    n = sum(1 for v, _ in vals if v == m)
                    first = min(i for v, i in vals if v == m)
                    if best is None or m > best[0] or (m == best[0] and n < best[1]):
                        best = (m, n, s, first)
                if best is None:
                    break
                _m, _n, s, i = best
                taken.add(i)
                used.add(players[i]["id"])
                todo.remove(s)
                out[f"l{line + 1}{SL[s]}"] = players[i]["id"]
    return out


def st_rating(p, kind, g):
    ht = p["ht"]
    if kind == "pp":
        return ht[3] if g == 2 else ht[2]
    v = ht[4]
    if g < 2 and p.get("fline") is not None:
        v = v * T14R19[p["fline"]] // 100
    return v


def st_build(players: list[dict]) -> dict[str, int]:
    out = {}
    for first, last in UNIT_GROUPS:
        used = set()
        for line in range(first, last + 1):
            kind, off = ("pp", 12) if line <= 10 else ("pk", 22)
            for pos in LAYOUT[line]:
                g = SLOTGRP[pos]
                best, bi = 0, -1
                for i, p in enumerate(players):
                    if p["id"] in used:
                        continue
                    fac = factor(p["prim"], p["sec"], pos, off) + fo_bonus(p, pos, 10)
                    sc = st_rating(p, kind, g) * fac // 100
                    if sc > best or (sc == best and p["grp"] == g):
                        best, bi = sc, i
                if bi >= 0:
                    used.add(players[bi]["id"])
                    out[FIELDS[line] + SL[pos]] = players[bi]["id"]
    return out


# ------------------------------------------------------------------------------------------------ public
def auto_lines(fs: FranchiseSave, club: int) -> dict[str, int | None]:
    """Slot name -> player id the auto builder would use (None = left empty). Cached per club on the save."""
    cache = fs.__dict__.setdefault("_autolines", {})
    if club not in cache:
        pl = _club_players(fs, club, _rows(fs, club))
        got = {**ev_build(pl), **st_build(pl)}
        cache[club] = {s: got.get(s) for s in SLOTS}
    return cache[club]


def current_lines(fs: FranchiseSave, club: int) -> dict[str, int | None]:
    """Slot name -> player id read from the rgQY bits as the save has them now (first flagged row in key order)."""
    cache = fs.__dict__.setdefault("_autolines_cur", {})
    if club not in cache:
        rows = _rows(fs, club)
        cache[club] = {s: next((r["playerindex"] for r in rows if r.get(s) == 1), None) for s in SLOTS}
    return cache[club]


def diff(fs: FranchiseSave, club: int) -> dict[str, tuple[int | None, int | None]]:
    """{slot: (current, auto)} where the two differ."""
    a, c = auto_lines(fs, club), current_lines(fs, club)
    return {s: (c[s], a[s]) for s in SLOTS if c[s] != a[s]}
