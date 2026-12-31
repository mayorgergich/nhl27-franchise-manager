"""Staff page data (read-only): coaches per club with levels, the end-of-playoffs XP forecast, and the coach
development forecast (who each coach can move at year end).

Save inputs: staffing chunk 0x1B9A22BB leaf 5.2 (coach attribute records, 44 B) and 5.4 (bios, 80 B); sbGR (clubs),
PjQY (regular-season team stats), rgQY (rosters) in the TDB; the player records.  Tables: data/staff.json
(coachingkernel.brk).  Quirk: staff() takes player ages as
2027 - birth year (a fixed year), coach_dev() as of May 29 of the season year (or `asof`).
"""
from __future__ import annotations

import collections
import datetime
import json
import struct
from pathlib import Path

from . import gamedata, scouting as SC
from .franchise import FranchiseSave

STAFF_CHUNK = 0x1B9A22BB
_K = gamedata.load("staff.json")["tables"]


def _row(t: int, r: int) -> list:
    return _K[str(t)][str(r)]


R75 = _row(0, 75)
T9R0, T9R1 = _row(9, 0), _row(9, 1)
T13R0, T13R1 = _row(13, 0), _row(13, 1)
T15 = [_row(15, r) for r in range(17)]
T19 = [_row(19, r) for r in range(11)]
T21 = [_row(21, r) for r in range(26)]
T25 = [_row(25, r) for r in range(121)]
T70 = [_row(70, r) for r in range(23, 30)]      # tuned-out thresholds, personality type k = row 23 + k

ROLE = ["head coach", "assistant 1", "assistant 2", "goalie coach"]   # NAME-BASED
ATTR_FULL = ["Offense", "Defense", "PowerPlay", "PenaltyKill", "Teaching", "Influence"]
AGE_YOUNG_MAX, AGE_VET_MIN = 26, 30
STAFF_YEAR = 2027

WHEN = ("end of the playoffs (the same batch as the coach XP update, which runs after it); the saves bracket it between "
        "Apr 12 / May 2 and Jun 22 / Jun 24; nothing happens at Jul 1 or the September rollover")
CAT_NAME = {0: "defencemen", 1: "forwards", 2: "all skaters + goalies (weak curve)", 3: "goalies", 4: "veterans (peak age)"}


# ------------------------------------------------------------------------------------------------ small helpers
def s16(v: int) -> int:
    return v - 65536 if v > 32767 else v


def level(xp: int, row=R75) -> int:
    row = [s16(x) for x in row]
    for k in range(len(row) // 2):
        if row[2 * k] <= xp <= row[2 * k + 1]:
            return k + 1
    return 1 if xp < row[0] else len(row) // 2


def bracket(row, x):
    for k in range(len(row) // 2):
        if row[2 * k] <= x <= row[2 * k + 1]:
            return k
    return 0


def tdiv(a, b):
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


def interp_pct(x, xs, ys):
    """0x038C3220: pct = floor((x-x0)*100/(x1-x0)); y = y0 +/- (|dy|+1)*pct/100, clamped to the end values."""
    ys = [s16(v) for v in ys]
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    for i in range(len(xs) - 1):
        if xs[i] <= x <= xs[i + 1]:
            pct = (x - xs[i]) * 100 // (xs[i + 1] - xs[i])
            d = (abs(ys[i + 1] - ys[i]) + 1) * pct // 100
            return ys[i] + d if ys[i + 1] >= ys[i] else ys[i] - d
    return ys[-1]


def _pair_at(a, b, pct):
    lo, hi = min(a, b), max(a, b)
    if pct <= 0:
        return lo
    if pct >= 100:
        return hi
    return max(lo, min(hi, lo + (hi - lo + 1) * pct // 100))


def interp(xs, ys, x):
    """0x038C3220 / 0x038C3680: segment of x, integer percent, placed from y0's side."""
    if x <= xs[0]:
        return ys[0]
    for (x0, y0), (x1, y1) in zip(zip(xs, ys), zip(xs[1:], ys[1:])):
        if x0 <= x <= x1 and x1 != x0:
            pct = (x - x0) * 100 // (x1 - x0)
            if y1 < y0:
                pct = 100 - pct
            return _pair_at(y0, y1, pct)
    return ys[-1]


# ------------------------------------------------------------------------------------------------ save readers
def _coaches(fs: FranchiseSave) -> list[dict]:
    """Coach attribute records of the staffing chunk: id, team (staffing slot, 0-63; >= 64 =
    free agent / in transit), xp x6, lv x6, role, style, name ("?" when the bio is missing). Cached on the save."""
    cached = fs.__dict__.get("_staff_coaches")
    if cached is not None:
        return cached
    body = bytes(next(c for c in fs.chunks if c["id"] == STAFF_CHUNK)["body"])
    blocks = SC._blocks(body)
    lo, _ = blocks["5.2"]
    c = struct.unpack_from("<I", body, lo)[0]
    blo, _ = blocks["5.4"]
    bc = struct.unpack_from("<I", body, blo)[0]
    names = {}
    for i in range(bc):
        r = body[blo + 8 + 80 * i: blo + 8 + 80 * (i + 1)]
        cid = struct.unpack_from("<I", r, 0)[0]
        first = r[8:0x22].split(b"\0")[0].decode("latin-1")
        last = r[0x22:0x40].split(b"\0")[0].decode("latin-1")
        names[cid] = (first + " " + last).strip()
    out = []
    for i in range(c):
        r = body[lo + 8 + 44 * i: lo + 8 + 44 * (i + 1)]
        cid, team = struct.unpack_from("<II", r, 0)
        xp = list(struct.unpack_from("<6h", r, 8))
        out.append(dict(id=cid, team=team, xp=xp, lv=[level(x) for x in xp], role=r[0x28], style=r[0x2A],
                        name=names.get(cid, "?")))
    fs.__dict__["_staff_coaches"] = out
    return out


def _team_info(fs: FranchiseSave) -> dict:
    t = fs.db.table("sbGR")
    info = {}
    for i in range(min(64, t.cur_records)):
        info[i] = dict(code=t.get(i, "nnsx"), conf=t.get(i, "uTwO"), div=t.get(i, "KMGC"))
    return info


def _team_index(fs: FranchiseSave) -> dict:
    """player id -> team row (0-31 NHL, 32-63 AHL) from rgQY (key = team x 40 + slot); the first such row wins."""
    r = fs.db.table("rgQY")
    out = {}
    for i in range(r.cur_records):
        key, team = r.get(i, "XWot"), r.get(i, "BSXd")
        if key // 40 == team:
            out.setdefault(r.get(i, "TWSX"), team)
    return out


def _players(fs: FranchiseSave) -> dict:
    """player id -> {pid, name, born, pos, peak, conf, tier, team}; a later record with the same id wins,
    insertion order = first sighting. Cached on the save."""
    cached = fs.__dict__.get("_staff_players")
    if cached is not None:
        return cached
    ti = _team_index(fs)
    body = fs.orig_body
    out = {}
    for p in fs.players:
        r = body[p.off:p.off + p.size]
        pid = struct.unpack_from("<H", r, 0x8C)[0]
        out[pid] = dict(pid=pid, name=p.name, born=p.born, by=1900 + r[0x135], pos=r[0x1AC], peak=r[0x1D1],
                        conf=r[0x1D2], tier=r[0x1D5], team=ti.get(pid))
    fs.__dict__["_staff_players"] = out
    return out


def _affiliate(fs: FranchiseSave, t: int) -> int:
    return fs.db.table("sbGR").get(t, "TxsC") - 1


# ------------------------------------------------------------------------------------------------ staff
def xp_levels(xp):
    """(level, XP to the next level or None)"""
    r = [s16(v) for v in R75]
    k = bracket(r, xp) if xp >= r[0] else 0
    lv = k + 1
    return lv, (None if lv >= 10 else r[2 * k + 1] + 1 - xp)


def cat13(style):
    return T13R1[bracket(T13R0, style)]


def xp_forecast(S, staff):
    """CoachingKernel 0x03C83770: new XP (six values) for the staff list (slot order, head coach first)."""
    head = next((i for i, c in enumerate(staff) if c["role"] == 0), 0)
    hcat = cat13(staff[head]["style"])
    out = []
    for k, c in enumerate(staff[:4]):
        iv9 = tdiv(T15[16][min(c["role"], 3)] * S, 100)
        wh, wo = T15[12 + min(k, 3)]
        ccat = hcat if k == head else cat13(c["style"])
        new = []
        for a in range(6):
            d = tdiv(T15[ccat][a] * tdiv(iv9 * wo, 100), 100) + tdiv(T15[hcat][a] * tdiv(wh * iv9, 100), 100)
            new.append(max(-30, min(11000, c["xp"][a] + d)))
        out.append(new)
    return out


def _regular_rows(fs: FranchiseSave):
    t = fs.db.table("PjQY")
    nm = dict(team="gXCm", gf="pwHO", ga="ipTo", ppgf="oayU", ppga="vruu", w="TQqF", l="LtDj", otl="Qlzu", sol="mctK",
              otw="wguM", sow="WVow", tie="VtzU")
    first, second = {}, {}
    for i in range(t.cur_records):
        r = {k: t.get(i, v) for k, v in nm.items()}
        (second if r["team"] in first else first)[r["team"]] = r
    return first, second


def _rank_terms(first, info, league_teams, nhl):
    """sum of the four percentile terms per team (T19 r3/r5 NHL, r4/r6 AHL); ties kept in sheet order."""
    base = sorted(league_teams, key=lambda t: (info[t]["conf"], info[t]["div"], t))
    pos = {t: i for i, t in enumerate(base)}
    n = len(league_teams)
    xs = [s16(v) for v in T19[2]]
    rise, fall = (T19[3], T19[5]) if nhl else (T19[4], T19[6])
    out = {t: 0 for t in league_teams}
    detail = {t: {} for t in league_teams}
    for stat, tab in (("ga", rise), ("ppga", rise), ("gf", fall), ("ppgf", fall)):
        order = sorted(league_teams, key=lambda t: (-first[t][stat], pos[t]))
        for r, t in enumerate(order):
            v = interp_pct(r * 100 // n, xs, tab)
            out[t] += v
            detail[t][stat] = [first[t][stat], r, v]
    return out, detail


def keep_chance(score):
    """T68 r(13k+11): score [0,75,90,150,200,400] -> chance [0,0,100,100,100,100]."""
    return 0 if score <= 75 else 100 if score >= 90 else (score - 75) * 100 // 15


def _prospects(coach, players):
    """young players of the coach's club he can move at year end (CODE; coachingkernel 0x03C86EE0)."""
    cat = T9R1[bracket(T9R0, coach["style"])]
    if cat == 4:
        return cat, []
    b = 4 * cat
    flags = T21[b]
    lo, hi = T21[b + 1]
    curve = T21[b + 2]
    L = coach["lv"][4]
    good = T21[21][L - 1]
    poor = T21[22][L - 1]
    rolef = T21[25][min(coach["role"], 3)]
    out = []
    for p in players:
        pc = 0 if p["pos"] <= 2 else 1 if p["pos"] == 3 else 2     # F / D / G
        if not flags[pc] or not (lo <= p["age"] <= hi):
            continue
        agepct = (p["age"] - lo) * 100 // max(1, hi - lo)
        cv = interp_pct(agepct, [0, 16, 33, 50, 66, 83, 100], curve)
        pg = good * cv * rolef / 10000.0
        pb = poor * cv * rolef / 10000.0
        out.append(dict(name=p["name"], age=p["age"], pos="FDG"[pc], tier=p["tier"], conf=p["conf"],
                        up_pct=round(pg, 2), down_pct=round((1 - pg / 100) * pb, 2)))
    return cat, out


def staff(fs: FranchiseSave, only: str | None = None) -> dict:
    """Staff page data: {slot, clubs: [{team, code, groups: [NHL club, affiliate: coaches, vacancies, forecast]}],
    free_agents, hot_seat_keep_chance, tuned_out_thresholds}; `only` = one club's abbreviation."""
    info = _team_info(fs)
    cs = _coaches(fs)
    first, _second = _regular_rows(fs)
    nhl_t = [t for t in range(32) if t in first]
    ahl_t = [t for t in range(32, 64) if t in first]
    terms_n, det_n = _rank_terms(first, info, nhl_t, True) if len(nhl_t) == 32 else ({}, {})
    terms_a, det_a = _rank_terms(first, info, ahl_t, False) if len(ahl_t) == 32 else ({}, {})
    terms = {**terms_n, **terms_a}
    det = {**det_n, **det_a}
    byteam = collections.defaultdict(list)
    for p in _players(fs).values():
        if p["team"] is not None:
            q = dict(p)
            q["age"] = STAFF_YEAR - p["by"]
            byteam[p["team"]].append(q)
    by_staff = collections.defaultdict(list)
    away = []
    for c in sorted(cs, key=lambda c: c["id"]):
        (by_staff[c["team"]] if c["team"] < 64 else away).append(c)
    clubs = []
    for t in range(32):
        code = info[t]["code"]
        if only and code != only:
            continue
        club = dict(team=t, code=code, groups=[])
        aff = _affiliate(fs, t)
        for tid, nhl in ((t, True), (aff, False)):
            st = sorted(by_staff.get(tid, []), key=lambda c: (c["role"], c["id"]))
            g = dict(team=tid, code=info[tid]["code"] if tid in info else "?", nhl=nhl, vacancies=4 - len(st), coaches=[])
            S_base = terms.get(tid)
            for c in st:
                row = dict(id=c["id"], name=c["name"], role=ROLE[min(c["role"], 3)], style=c["style"],
                           dev_category=T9R1[bracket(T9R0, c["style"])], xp_category=cat13(c["style"]), levels=[])
                for a in range(6):
                    lv, nxt = xp_levels(c["xp"][a])
                    row["levels"].append(dict(attr=ATTR_FULL[a], xp=c["xp"][a], level=lv, to_next=nxt))
                cat, pr = _prospects(c, byteam.get(tid, []))
                row["prospects_category"] = cat
                row["prospects"] = pr
                g["coaches"].append(row)
            if S_base is not None and st:
                fc = {}
                brow = T19[0 if nhl else 1]
                for name, bonus in (("missed", brow[0]), ("first_round_exit", brow[3]), ("champion", brow[7])):
                    sb = s16(bonus) + S_base
                    new = xp_forecast(sb, st)
                    fc[name] = dict(S=sb, deltas=[[n - o for n, o in zip(nn, c["xp"])] for nn, c in zip(new, st)])
                g["forecast"] = dict(rank_terms=S_base, stats=det.get(tid), cases=fc,
                                     points=2 * first[tid]["w"] + first[tid]["otl"] + first[tid]["sol"] if tid in first else None)
            club["groups"].append(g)
        clubs.append(club)
    return dict(slot=fs.slot.name, clubs=clubs,
                free_agents=[dict(id=c["id"], name=c["name"], role=ROLE[min(c["role"], 3)], levels=c["lv"],
                                  team_field=c["team"]) for c in away],
                hot_seat_keep_chance=[[s, keep_chance(s)] for s in (60, 75, 80, 85, 90, 120)],
                tuned_out_thresholds={"personality_%d (by season phase 0-6, -1 = never)" % k: T70[k]
                                      for k in range(7)})


# ------------------------------------------------------------------------------------------------ coach development
def _pos_class(pos):
    return 0 if pos <= 2 else 1 if pos == 3 else 2       # F / D / G


def _age_pct(lo, hi, age):
    """0x038C14F0: clamp age into [lo, hi], percent of the way (integer)."""
    a = min(max(age, lo), hi)
    return (a - lo) * 100 // max(1, hi - lo)


def _young_chances(cat, lv, role, pos, age):
    """-> (good_pct, poor_pct_if_good_failed) as integer-truncated whole percents, or (0, 0)."""
    if cat == 4 or age > AGE_YOUNG_MAX:
        return 0, 0
    b = 4 * cat
    flags = T21[b]
    lo, hi = T21[b + 1]
    if not flags[_pos_class(pos)]:
        return 0, 0
    pct = _age_pct(lo, hi, age)
    xs = T21[20]
    role = min(role, 3)
    cg = interp(xs, T21[b + 2], pct)
    cp = interp(xs, T21[b + 3], pct)
    kg = T21[21][lv - 1] * T21[25][role] // 100
    kp = T21[22][lv - 1] * T21[25][role] // 100
    return cg * kg // 100, cp * kp // 100


def _vet_chances(lv, role, tier, peak):
    """-> (p_roll_pct, {delta: pct of rolls}) for a category-4 coach on a veteran (age >= 30)."""
    base = 12 * (lv - 1)
    xs, ys = T25[base], T25[base + 1 + tier]
    ch = interp(xs, ys, peak)
    if ch <= 0:
        return 0, {}
    roll = ch * T25[120][min(role, 3)] // 100
    dist = T25[base + 11]                   # weights for -3..+3, summing to 100
    return roll, {d - 3: w for d, w in enumerate(dist) if w}


def season_year(fs: FranchiseSave) -> int:
    """calendar year of this save's end-of-playoffs batch: the latest in-game date (xLuM.qZKv, days since 1900-01-01);
    Jul-Dec saves belong to the next spring."""
    t = fs.db.table("xLuM")
    d = datetime.date(1900, 1, 1) + datetime.timedelta(days=max(t.get(i, "qZKv") for i in range(t.cur_records)))
    return d.year if d.month <= 8 else d.year + 1


def _age_on(born: datetime.date, d: datetime.date) -> int:
    return d.year - born.year - ((d.month, d.day) < (born.month, born.day))


def coach_dev(fs: FranchiseSave, only: str | None = None, asof: datetime.date | None = None) -> dict:
    """Coach development per club: {slot, asof, when, clubs: [{team, code, groups: [{team, code, league, coaches:
    [{name, role, style, category, category_name, teaching_level, teaching_xp, prospects, veterans, effect}]}],
    expected_raises, expected_drops}]}; ages as of `asof` (default May 29 of the season year)."""
    asof = asof or datetime.date(season_year(fs), 5, 29)
    info = _team_info(fs)
    byteam = collections.defaultdict(list)
    for p in _players(fs).values():
        if p["team"] is not None:
            q = dict(p)
            q["age"] = _age_on(p["born"], asof)
            byteam[p["team"]].append(q)
    cs = collections.defaultdict(list)
    for c in _coaches(fs):
        cs[c["team"]].append(c)
    clubs = []
    for t in range(32):
        code = info[t]["code"]
        if only and code != only:
            continue
        aff = _affiliate(fs, t)
        club = dict(team=t, code=code, groups=[], expected_raises=0.0, expected_drops=0.0)
        for tid, nhl in ((t, True), (aff, False)):
            g = dict(team=tid, code=info[tid]["code"] if tid in info else "?", league="NHL" if nhl else "AHL", coaches=[])
            for c in sorted(cs.get(tid, []), key=lambda c: (c["role"], c["id"])):
                cat = T9R1[bracket(T9R0, c["style"])]
                lv = c["lv"][4]
                row = dict(name=c["name"], role=ROLE[min(c["role"], 3)], style=c["style"], category=cat,
                           category_name=CAT_NAME[cat], teaching_level=lv, teaching_xp=c["xp"][4], prospects=[], veterans=[])
                row["effect"] = ("raise" if lv >= 7 else "drop" if lv <= 4 else "none") if cat != 4 else "peak age"
                for p in byteam.get(tid, []):
                    if p["age"] <= AGE_YOUNG_MAX and cat != 4:
                        gd, pr = _young_chances(cat, lv, c["role"], p["pos"], p["age"])
                        up = gd / 100
                        dn = (1 - up) * pr / 100
                        if up or dn:
                            r23 = T21[23][p["conf"]]
                            r24 = T21[24][p["conf"]]
                            row["prospects"].append(dict(name=p["name"], age=p["age"], pos="FDG"[_pos_class(p["pos"])],
                                                         tier=p["tier"], conf=p["conf"],
                                                         raise_pct=round(up * 100, 2), raise_steps=-r23 if up else 0,
                                                         drop_pct=round(dn * 100, 2), drop_steps=r24 if dn else 0))
                            club["expected_raises"] += up
                            club["expected_drops"] += dn
                    elif p["age"] >= AGE_VET_MIN and cat == 4:
                        roll, dist = _vet_chances(lv, c["role"], p["tier"], p["peak"])
                        if roll:
                            row["veterans"].append(dict(name=p["name"], age=p["age"], peak=p["peak"], roll_pct=roll,
                                                        peak_change_pct={str(d): w for d, w in dist.items() if d}))
                g["coaches"].append(row)
            club["groups"].append(g)
        clubs.append(club)
    return dict(slot=fs.slot.name, asof=str(asof), when=WHEN, clubs=clubs)
