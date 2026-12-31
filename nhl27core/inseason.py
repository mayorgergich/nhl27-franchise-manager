"""In-season growth forecast ("breakout watch"): who the game's in-season rating progress will move, and by how much,
by a chosen date. Read-only.

Game code: 0x03A1B4E0 / 0x038BE650 / 0x038C15A0 / 0x038C1300, VERIFIED on save pairs:
  live rating = season-start rating + trunc(pct' x (projected - season-start) / 100) + modifier, never backwards,
  pct' = floor(curve(progress x, category) x ice-time multiplier / 100); category = curve byte +0x1d4 (0, 1, 2+);
  x = the season's progress number for the date (measured, x_of_day; the game's own source of x is open).
Per player: live / season-start / projected overall, pct now and at the date, predicted overall at the date (ice time
held at today's level; the modifier block, which the game clears at season end, is held too), breakout flag.
The ice-time multiplier needs the player's role grade (0-24), derived from the save's league-worth thresholds (kLjp)
and the ratings at review (live minus the modifier block).
Tables: data/inseason.json.
"""
from __future__ import annotations

import datetime
import json
import struct
from pathlib import Path

from . import gamedata, franchise as FR
from . import ratings as RT

_T = gamedata.load("inseason.json")
T9 = {r: row for r, row in enumerate(_T["T9"])}
T79 = {int(k): v for k, v in _T["T79"].items()}
T60_1 = _T["T60_1"]

EPOCH = datetime.date(1900, 1, 1)
POS = {0: "C", 1: "LW", 2: "RW", 3: "D", 4: "G"}
G_LAY13 = FR._G_LAY13
B_ORDER = FR._B_ORDER
LAY9 = FR._LAY9
CAT, STAT_G1, STAT_G2 = 0x1d4, 0x19c, 0x131


def _s8(x):
    return x - 256 if x > 127 else x


def _maps(kind):
    cur = {c: o for o, c in {**FR.A1, **(FR.B1 if kind == "skater" else FR.G1)}.items() if c != "FLFh"}
    pro = {c: o for o, c in {**FR.AP, **(FR.BP if kind == "skater" else FR.GP)}.items() if c != "FLFh"}
    st = {c: o for o, c in {**FR.A2, **(FR.B2 if kind == "skater" else FR.G2)}.items() if c != "FLFh"}
    return cur, pro, st


def _mod_offsets(kind):
    m = {c: 0x1d6 + i for i, c in enumerate(LAY9) if c and c != "FLFh"}
    if kind == "skater":
        m.update({c: 0x241 + i for i, c in enumerate(B_ORDER)})
    else:
        m.update({c: 0x236 + i for i, c in enumerate(G_LAY13) if c})
    return m


def _trunc_div(a, b):
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


# ---------------------------------------------------------------- progress curve
XS = [0, 16, 30, 42, 53, 60, 68, 72, 95, 100]
CURVES = {0: [0, 42, 91, 92, 93, 94, 95, 98, 99, 100],
          1: [0, 42, 85, 92, 93, 94, 95, 98, 99, 100],
          2: [0, 30, 45, 60, 75, 90, 95, 98, 99, 100]}


def _interp_seg(x, x0, x1, y0, y1):
    """game helper 0x038C3220 on one segment (x0<=x<=x1)"""
    span = x1 - x0
    if span == 0:
        return y0
    pct = (x - x0) * 100 // span
    if pct >= 100:
        return max(y0, y1)
    if pct <= 0:
        return min(y0, y1)
    return min(y0, y1) + (abs(y1 - y0) + 1) * pct // 100 if y1 >= y0 else max(y0, y1) - (abs(y1 - y0) + 1) * pct // 100


def _curve_pct(x, cat):
    ys = CURVES[min(cat, 2) if cat >= 2 else cat]
    if x <= 0:
        return ys[0]
    if x >= 100:
        return ys[-1]
    for i in range(len(XS) - 1):
        if XS[i] <= x <= XS[i + 1]:
            return _interp_seg(x, XS[i], XS[i + 1], ys[i], ys[i + 1])


def _interp_row(xs, ys, x):
    """port of 0x038C3220 for ascending x rows"""
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    for i in range(len(xs) - 1):
        if xs[i] <= x <= xs[i + 1]:
            return _interp_seg(x, xs[i], xs[i + 1], ys[i], ys[i + 1])


def _M(role, row, flag, league1, gp, toi, ratio):
    """0x038C1300: ice-time multiplier (percent) for one league"""
    if gp == 0:
        return 0
    a, b, c, d = T9[row][:4]
    if b == 0:
        return 0
    level = T9[1][role]
    tpg = toi // gp
    lo = 73 + 2 * flag
    if tpg < a:
        res = T9[lo][level]
    elif tpg > d:
        res = T9[lo + 1][level]
    else:
        ax = 56 if flag else 52
        if tpg < b:
            pct = ((tpg - a) * 100) // max(b - a, 1) - 100
            res = _interp_row(T9[ax], T9[ax + 1 + level], pct)
        elif tpg <= c:
            res = 100
        else:
            pct = ((tpg - c) * 100) // max(d - c, 1)
            res = _interp_row(T9[ax], T9[ax + 1 + level], pct)
    if ratio != 100:
        base = 60 if league1 else 64
        if gp >= T9[base][0]:
            res = (_interp_row(T9[base + 1], T9[base + 2 + flag], ratio) * res) // 100
    return res


def _mult(rec, role):
    """0x038C15A0 (players with games); rec = save record"""
    g1c = rec[0x19c] - 256 if rec[0x19c] > 127 else rec[0x19c]
    g2c = rec[0x131] - 256 if rec[0x131] > 127 else rec[0x131]
    gp1, gp2 = rec[0x198], rec[0x12f]
    toi1 = struct.unpack_from("<H", rec, 0x110)[0]
    toi2 = struct.unpack_from("<H", rec, 0x9a)[0]
    if g1c == 0 and g2c == 0:
        return 100
    w1 = gp1 * 100 // g1c if g1c else 100
    w2 = gp2 * 100 // g2c if g2c else 100
    flag = 1 if role > 18 else 0
    m1 = _M(role, role + 2, flag, 1, gp1, toi1, w1)
    m2 = _M(role, role + 27, flag, 0, gp2, toi2, w2)
    sh = 100 if g2c == 0 else g1c * 100 // (g2c + g1c)
    return ((100 - sh) * m2) // 100 + (m1 * sh) // 100


def _pct_for(x, cat, m):
    p = _curve_pct(x, cat)
    return p if m == 100 else (p * m) // 100


def _predict_cell(start, proj, cur, p, pd=None):
    """one rating: start/proj/cur are live-without-modifier values; p = integer pct' (0..100)"""
    gap = proj - start
    if gap == 0:
        return cur
    if gap < 0 and pd is not None:
        p = pd          # drops use RtgDropVal (T14): slow curve for every category
    new = _trunc_div(p * gap, 100) + start
    new = max(new, cur) if gap > 0 else min(new, cur)
    return max(0, min(99, new))


# ---------------------------------------------------------------- progress x of a date
XPTS = [(46279, 0.0), (46440, 34.0), (46445, 35.0), (46487, 43.0), (46507, 46.0)]


def x_of_day(day):
    if day <= XPTS[0][0]:
        return 0
    for (d0, x0), (d1, x1) in zip(XPTS, XPTS[1:]):
        if d0 <= day <= d1:
            return int(round(x0 + (x1 - x0) * (day - d0) / (d1 - d0)))
    return int(round(XPTS[-1][1] + 0.12 * (day - XPTS[-1][0])))


def _eff_role(role, league2_only):
    if not league2_only:
        return role
    return max(role, 5) if role < 10 else max(role, 14) if role < 19 else max(role, 22)


# ---------------------------------------------------------------- role grade
_SK_ORDER = ["OVR", "ckxF", "oskO", "pyYq", "YqOX", "oisw", "OTvp", "iCvN", "ShqX", "seUB", "kIjD", "KrwV", "gUBy",
             "ujcW", "VlLd", "oRUd", "fRaZ", "YqXz", "zRrS", "KQBB", "DCvJ", "bEdA", "TUty", "POYr", "ObeE", "Hvje"]
_COMP6 = ["uvqy", "iRWs", "LERV", "iGzh", "hmtT", "fzEr"]


def _thresholds(fs):
    t = fs.db.table("kLjp")
    f = {x["name"]: x for x in t.fields}
    v = [0] * 48
    for i in range(t.cur_records):
        v[t.get(i, f["XWot"])] = t.get(i, f["XfbS"])
    return v


def _fwd_profile1(att):
    """forward profile 1 (0x038F1490): T79 rows 3 (weights) / 4 (rating ids), normalised on row 0 pair 1 -> 0..99"""
    w, ids = T79[3], T79[4]
    lo, hi = T79[0][2], T79[0][3]
    s = W = 0
    for wi, ri in zip(w, ids):
        if ri:
            W += wi
            s += att[_SK_ORDER[ri]] * wi
    s = max(lo * W, min(hi * W, s))
    v = (s - lo * W) * 1000 // max(1, hi * W - lo * W)
    return min(999, max(0, v)) * 0x199a >> 16


def _off_score(comp):
    return sum(w * comp[k] for w, k in zip(T60_1, _COMP6)) // 100


def _role_grade(posg, worth, T, comp=None, att=None):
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
    th = T[1:6]
    tier = next((k + 1 for k in range(5) if worth >= th[k]), 6)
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
        return 5 if (comp["fzEr"] < a3d and _fwd_profile1(att) < a3d) else 4
    if tier == 5:
        return 6 if (comp["fzEr"] <= a3d and _fwd_profile1(att) <= a3d) else 7
    return 9


def _review_ratings(rec, kind):
    """ratings at the review: live - modifier block (+0x1d6.., cleared by the review), no clamp"""
    live = {k: rec[o] for o, k in FR.A1.items() if k != "FLFh"}
    live.update({k: rec[o] for o, k in (FR.B1 if kind == "skater" else FR.G1).items()})
    x = {k: _s8(rec[0x1d6 + i]) for i, k in enumerate(LAY9) if k and k != "FLFh"}
    if kind == "skater":
        x.update({k: _s8(rec[0x241 + i]) for i, k in enumerate(B_ORDER)})
    else:
        x.update({k: _s8(rec[0x236 + i]) for i, k in enumerate(G_LAY13) if k})
    return {k: v - x.get(k, 0) for k, v in live.items()}


def _calc(kind, ptype, attrs):
    res = RT.compute(kind, ptype, attrs)
    prm = RT.PARAMS[ptype]["overall"] if kind == "skater" else RT.GOALIE["overall"]
    worth = min(999, sum(res["raw"][c] * prm[c] for c in res["raw"]) // 100)
    return res["FLFh"], worth


def _roles(recs, T):
    """role grade 0-24 per player key (None where the ratings cannot be evaluated)"""
    out = {}
    for key, kind, rec in recs:
        ptype = rec[FR.TYPE_OFFSET]
        pos = rec[0x1ac]
        posg = 2 if pos == 4 else 1 if pos == 3 else 0
        try:
            rva = _review_ratings(rec, kind)
            _, w = _calc(kind, ptype, rva)
            comp = RT.compute(kind, ptype, rva) if kind == "skater" and posg == 0 else None
            out[key] = _role_grade(posg, w, T, comp, rva)
        except Exception:  # noqa: BLE001
            out[key] = None
    return out


def season_end(d):
    """last regular-season day for the season that contains save date d"""
    y = d.year + 1 if d.month >= 8 else d.year
    return datetime.date(y, 4, 11)


def forecast(fs, date=None, team=None, top=40, all_players=False, min_gain=1):
    """The forecast dict (top does not limit it). date = forecast date
    (default: the last regular-season day, Apr 11); team = club code filter. Players with a gap between season-start and
    projected ratings only; the list is sorted by gain, then gap left, then name, and filtered unless
    all_players."""
    db = fs.db
    t = db.table("xLuM")
    f = next(x for x in t.fields if x["name"] == "qZKv")
    day = max(t.get(i, f) for i in range(t.cur_records))
    sb = db.table("sbGR")
    sf = {x["name"]: x for x in sb.fields}
    codes = [sb.get(i, sf["nnsx"]) for i in range(sb.cur_records)]
    today = EPOCH + datetime.timedelta(days=day)
    target = date or season_end(today)
    tday = (target - EPOCH).days
    x_now, x_then = x_of_day(day), x_of_day(tday)
    body = fs.orig_body
    recs = []
    for p in fs.players:
        rec = body[p.off:p.off + p.size]
        recs.append(((p.first, p.last, rec[0x135], rec[0x133], rec[0x132], rec[0x1ac]), p, rec))
    RL = _roles([(k, p.kind, rec) for k, p, rec in recs], _thresholds(fs))
    out = []
    for key, pl, rec in recs:
        kind = pl.kind
        if RL.get(key) is None:
            continue
        club = rec[0x1af]
        ab = codes[club] if club < len(codes) else "?"
        if team and ab.upper() != team.upper():
            continue
        cur, pro, st = _maps(kind)
        mo = _mod_offsets(kind)
        if all(rec[pro[c]] == rec[st[c]] for c in cur):
            continue
        role = RL[key]
        g1, g2 = rec[STAT_G1], rec[STAT_G2]
        role_eff = _eff_role(role, bool(g2 and not g1))
        m = _mult(rec, role_eff)
        cat = min(rec[CAT], 2)
        p_now, p_then = _pct_for(x_now, cat, m), _pct_for(x_then, cat, m)
        pd_then = _pct_for(x_then, 2, m)
        ptype = rec[FR.TYPE_OFFSET]
        live_r = {c: rec[cur[c]] for c in cur}
        pred_r = {c: _predict_cell(rec[st[c]], rec[pro[c]], rec[cur[c]] - _s8(rec[mo[c]]), p_then, pd_then)
                  + _s8(rec[mo[c]]) for c in cur}
        start_r = {c: rec[st[c]] for c in cur}

        def ov(r):
            return RT.compute(kind, ptype, r)["FLFh"]
        o_live, o_start, o_proj = rec[0x1c3], ov(start_r), rec[0x1cc]
        o_pred = ov(pred_r)
        b = rec[0x135]
        age = (today.year - (1900 + b)) - ((today.month, today.day) < (rec[0x133] + 1, rec[0x132] + 1))
        gap_left = o_proj - o_live
        gain = o_pred - o_live
        share = (o_live - o_start) / (o_proj - o_start) if o_proj != o_start else None
        flag = ""
        if gain >= 2 and gap_left >= 3:
            flag = "BREAKOUT"
        elif gap_left >= 3 and m <= 50:
            flag = "STALLED(ice time)"
        elif gap_left <= -3 and gain <= -2:
            flag = "SLIDE"
        out.append(dict(name=f"{pl.first} {pl.last}", team=ab, pos=POS[rec[0x1ac]], age=age, live=o_live, start=o_start,
                        proj=o_proj, share=None if share is None else round(share, 2), cat=rec[CAT], role=role_eff,
                        mult=m, pct_now=p_now, pct_then=p_then, pred=o_pred, gain=gain, gap_left=gap_left, flag=flag,
                        id=struct.unpack_from("<H", rec, 0x8c)[0]))
    pl = sorted(out, key=lambda p: (-p["gain"], -p["gap_left"], p["name"]))
    if not all_players:
        pl = [p for p in pl if abs(p["gain"]) >= min_gain or p["flag"]]
    return dict(slot=str(fs.slot), today=str(today), target=str(target), x_now=x_now, x_then=x_then, players=pl)
