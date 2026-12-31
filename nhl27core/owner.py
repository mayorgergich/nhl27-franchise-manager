"""nhl27core.owner: owner mode and finances of a franchise save (read-only).

owner(fs, team=None, cap=None) -> dict. Every scalar is {"v", "s"} with s = VERIFIED / CODE / ESTIMATE. `team` = a club
abbreviation (default = the user's
club; goals and fan happiness exist for the user's club only); `cap` = salary cap in dollars for the season-books preview
(default $104M). The game tables are in data/owner.json.

Data: the staffing chunk 0x1B9A22BB (block 1.0 price map, 1.1 owner goal set, 1.5 the 32 x 340 B owner records, the goal
snapshot block), the settings chunk 0x5858B61E, the runtime DB (team status), TDB sbGR / PjQY / PSFv."""
from __future__ import annotations

import json
import struct
from pathlib import Path

from . import gamedata, runtimedb
from .scouting import _blocks

STAFF_CHUNK = 0x1B9A22BB
SETTINGS_CHUNK = 0x5858B61E
GAMES = 84                      # regular-season games per club 2026-27
CAP = 104_000_000
STATE = {2: "pending", 1: "met", 0: "missed"}
CITIES = ["Baltimore", "Cincinnati", "Cleveland", "Halifax", "Hamilton", "Hartford", "Houston", "Indianapolis",
          "Kansas City", "Las Vegas", "Milwaukee", "New Orleans", "Oklahoma City", "Portland", "Quebec City",
          "Salt Lake City", "San Diego", "Saskatoon", "Seattle", "Atlanta", "Birmingham", "Markham", "Miami",
          "Regina", "Sacramento", "San Francisco"]
CAT9 = ["SeasonTix", "GameDayTix", "Concession", "TeamStore", "Parkade", "Bathroom", "SeatMtnc", "ArenaUpgrd",
        "category 9 (unnamed)"]
# (name, kind, level offset, condition offset, table index of the facility, snapshot.levels index)
FACILITIES = [("concessions", "revenue", 0x104, 0x106, 10, 0), ("seating", "revenue", 0x139, 0x13b, 73, 3),
              ("team store", "revenue", 0x148, 0x14a, 83, 2), ("parking", "revenue", 0x125, 0x127, 49, 1),
              ("gym", "amenity", 0x112, 0x114, 1, None), ("locker room", "amenity", 0x119, 0x11b, 2, None),
              ("practice rink", "amenity", 0x134, 0x136, 4, None), ("team plane", "amenity", 0x12f, 0x131, 3, None)]
NAMES_KIND = {0: "retain picks", 1: "acquire picks", 2: "playoff rounds", 3: "win Cup", 4: "league rank",
              5: "division rank", 6: "conference rank", 7: "sponsors", 8: "season tix %", 9: "suites %",
              10: "team salary change", 11: "gold sponsors", 12: "platinum sponsors", 13: "concession happiness",
              14: "playoff home games", 15: "fan happiness gain", 16: "concession level", 17: "parking level",
              18: "2nd parkade", 19: "store level", 20: "club seats level", 21: "win 1st home game",
              22: "win 1st rival game", 23: "cash % of profit base", 24: "top-6 F gain", 25: "top-4 D gain",
              26: "goalie gain", 27: "sell-outs", 28: "chemistry gain", 29: "total wins", 30: "away wins",
              31: "home wins"}
FAMN = ["concessions", "parking", "merchandise", "game tickets", "season tickets"]
FAMT = [9, 48, 85, 25, 68]                      # family -> item table (family 0 = concessions)
STEP = [5, 10, 25, 50, 100, 200, 500, 1000, 2000, 2500, 5000, 10000, 25000, 50000]          # cents
UNIT = [0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 20, 25, 50, 100, 250, 500]
INFUNIT = [100, 250, 500, 1000, 2500, 5000, 10000, 25000, 50000, 100000, 250000, 500000, 1000000]
MULT = [1000, 100000, 1000000]
GOALT = {0: 44, 1: 42, 2: 41}

_D = gamedata.load("owner.json")
_TB = {int(k): v for k, v in _D["tables"].items()}
_N = _D["tdb"]


def _cells(i):
    return _TB[i]["cells"]


def _cols(i):
    t = _TB[i]
    R, cells = t["rows"], t["cells"]
    names = t["columns"] or ["-"]
    return {n: cells[c * R:(c + 1) * R] for c, n in enumerate(names)}, names


def _rows(i):
    return _cols(i)[0]["-"]


def _books_rows(i):
    return _TB[i]["cells"][:_TB[i]["rows"]]


_GT = {i: _cols(i) for i in (41, 42, 44)}
T27, T28, T30, T36 = _rows(27), _rows(28), _rows(30), _rows(36)
T59, T39 = _books_rows(59), _books_rows(39)
T58 = _cells(58)
T13 = _cells(13)
_T43 = _cells(43)
ITEMS = {}
for _f in range(5):
    _t = _TB[FAMT[_f]]
    ITEMS[_f] = [dict(id=c, name=_t["columns"][c], rows=_t["cells"][c * 13:(c + 1) * 13]) for c in range(len(_t["columns"]))]


# ------------------------------------------------------------------ interpolation helpers
def pair_at(a, b, pct):
    lo, hi = min(a, b), max(a, b)
    p = pct if a <= b else 100 - pct
    if p <= 0:
        return lo
    if p >= 100:
        return hi
    return max(lo, min(hi, lo + (hi - lo + 1) * p // 100))


def interp(xs, ys, x):
    if x <= xs[0]:
        return ys[0]
    for i in range(len(xs) - 1):
        x0, x1 = xs[i], xs[i + 1]
        if x0 <= x <= x1 and x1 != x0:
            return pair_at(ys[i], ys[i + 1], (x - x0) * 100 // (x1 - x0))
    return ys[-1]


def pct_in(a, b, x):
    lo, hi = min(a, b), max(a, b)
    x = max(lo, min(hi, x))
    return (x - lo) * 100 // ((hi - lo) or 1)


def goal_target(code, ent, games):
    cat = code // 500
    cm, names = _GT[GOALT[cat]]
    nm = names[code % 500]
    r = cm[nm]
    lo, hi = r[5][0], r[5][1]
    if 1 <= r[7][0] <= 3:
        lo, hi = lo * MULT[r[7][0] - 1], hi * MULT[r[7][0] - 1]
    tg = hi if lo == hi else pair_at(lo, hi, pct_in(r[2][0], r[2][1], ent[cat]))
    if r[9][0] in (27, 29, 30, 31):
        s = interp(T36[0], T36[1], games)
        tg = max(2, s * tg // 1000 if tg < 1000000 else s * (tg // 1000))
    return dict(cat=cat, name=nm, kind=r[9][0], target=tg, cls=r[1][0], cmp=r[6][0], rng=tuple(r[8][:2]),
                w=r[11][:3], thr=r[12][0], allornot=r[13][0], enabled=r[14][0], cash=r[15][0] * 1000, when=r[10][0],
                band=tuple(r[2][:2]))


def goal_grade(g, actual, mods):
    tg = g["target"]
    ratio = 1000 if tg == 0 else max(500, min(1500, actual * 1000 // tg))
    if g["cmp"] == 0:
        ratio = 2000 - ratio
    elif g["cmp"] == 1 and ratio != 1000:
        ratio = 500
    base = interp(T28[0], T28[1], ratio)
    s = 0
    for k, (rx, ry) in enumerate(((20, 21), (23, 24), (26, 27))):
        if g["w"][k]:
            s += (interp(T28[rx], T28[ry], mods[k]) * base // 100) * g["w"][k] // 100
    p = interp(T28[29], T28[30 + g["cls"]], s)
    if ratio >= 1000:
        p = max(100, p)
    mn, mx = g["rng"]
    d = (mx - mn) * p // 100 + mn
    met = g["thr"] * mx // 100 <= d
    return (d if (met or not g["allornot"]) else mn), met, ratio, base, s, p


# ------------------------------------------------------------------ season books
def _bracket(r, x):
    pr = list(zip(r[0::2], r[1::2]))
    for i, (lo, hi) in enumerate(pr):
        if lo <= x <= hi:
            return i
    return 0 if x < pr[0][0] else len(pr) - 1


def _twod(xr, pr, c0, a, b, T):
    P = T[pr]
    if b <= P[0]:
        return interp(T[xr], T[c0], a)
    if b >= P[-1]:
        return interp(T[xr], T[c0 + len(P) - 1], a)
    for i in range(len(P) - 1):
        if P[i] <= b <= P[i + 1]:
            y0, y1 = interp(T[xr], T[c0 + i], a), interp(T[xr], T[c0 + i + 1], a)
            return pair_at(y0, y1, (b - P[i]) * 100 // ((P[i + 1] - P[i]) or 1))


def books(rec, cap, cash=None):
    m = min(rec[0x11e], 2)
    base = struct.unpack_from("<i", rec, 0x78)[0]
    cash = struct.unpack_from("<i", rec, 0xd8)[0] if cash is None else cash
    cpct = cash // (base // 100)
    bpct = base // (cap // 100)
    b = _bracket(T59[22 + 6 * m], bpct)
    y = interp(T59[40], T59[23 + 6 * m + b], cpct)
    mult = interp(T59[41], T59[42 if y < 0 else 43], rec[0x123]) if y else 0
    term = int(mult * y / 100) if y else 0
    bonus = max(0, _twod(10, 9, 11, rec[0x123], cpct, T39) + T39[18][m])
    return dict(m=m, base=base, cash=cash, cash_pct=cpct, base_pct=bpct, bracket=b, y=y, mult=mult, term=term,
                score=rec[0x121], new=max(0, min(99, rec[0x121] + term)), bonus=bonus)


# ------------------------------------------------------------------ price model
def _f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


def inflation_default(delta=32_620_000):
    out = []
    for f in range(8):
        def r(k):
            return T58[20 * f + k]
        base, r12, un, mul, ex = r(11)[0], r(12)[0], INFUNIT[r(13)[0]], r(14)[0], r(15)[0]
        n = delta // un
        m = n * mul if n > 0 else 0
        add = (m if ex == 0 else 0)
        big = {0: 0, 1: m, 2: m * 100, 3: m * 1000}.get(ex, 0) if n > 0 else 0
        out.append(float(_f32(big + base + (add + r12 * 25) / 100.0)))
    return out


def _terms(f, team, cls, dayc=0, rnd=50):
    def r(k):
        return T58[20 * f + k]
    return [interp(r(0), r(1), team["prestige"]),
            r(2)[min(team["market"], len(r(2)) - 1)],
            r(3)[max(0, min(team["avg_level"] - 1, len(r(3)) - 1))],
            interp(r(5), r(6), team["pop"]),
            r(4)[min(cls, len(r(4)) - 1)],
            interp(r(7), r(8), team["prestige"]),
            interp(r(9), r(10), rnd),
            r(17)[min(dayc, len(r(17)) - 1)] if len(r(17)) > 1 else 0]


def _price(f, it, infl, team, cls=2, dayc=0, rnd=50):
    rows = it["rows"]
    w = rows[6]
    row5 = rows[5][0]
    base = row5 / 100.0 * infl
    r12 = rows[12]
    mult = r12[0] + (r12[1] - r12[0] + 1) * 50 // 100 if len(r12) > 1 else r12[0]
    second = base * (mult / 100.0)
    v = _terms(f, team, cls, dayc, rnd)
    acc = base
    for k, wk in enumerate(w[:8]):
        if k < 8 and wk:
            acc = _f32(acc + infl * (int(v[k] * wk / 100) / 100.0))
    floor_pct = T58[20 * f + 18][0]
    x = max(infl * floor_pct / 100.0, acc)
    step = STEP[T58[20 * f + 16][0]]
    c = int(x * 100)
    return (c - c % step) / 100.0, second


def _items_at_level(f, level):
    return [it for it in ITEMS[f] if it["rows"][0][0] <= level <= it["rows"][0][-1]]


def _i32c(x):
    x &= 0xFFFFFFFF
    return x - (1 << 32) if x & 0x80000000 else x


def _pair(row, pct):
    a, b = row[0], row[1]
    lo, hi = min(a, b), max(a, b)
    if pct == 0:
        return a
    if not (1 <= pct <= 99):
        return hi
    return max(lo, min(hi, lo + ((hi - lo + 1) * pct) // 100))


def _place(lo, hi, pct):
    n = (hi - lo + 1) & 0xFFFFFFFF
    p = pct & 0xFFFFFFFF
    u = (n * p & 0xFFFFFFFF) // 100 if n < 1_000_000 else ((n // 100) * p) & 0xFFFFFFFF
    v = _i32c(u + lo)
    return min(hi, max(lo, v))


def _fair_band(f, it, base, team):
    r = it["rows"]
    T = r[8][0] * UNIT[r[9][0]]
    lo_c, hi_c = int(_f32(100.0 * _f32(base - T))), int(_f32(100.0 * _f32(base + T)))
    S = team + 3 + it["id"] + f
    h1 = (0x8b89 // S) % 100
    k = 0
    if h1 >= T13[11][0]:
        x = h1 - T13[11][0]
        k = 0
        for i, w in enumerate(T13[11][1:], 1):
            x -= w
            if x < 0:
                k = i
                break
    h2 = max(0, (0xa773 // S) % 100)
    pct = _pair(T13[12 + k], h2)
    c = _place(lo_c, hi_c, pct)
    step = STEP[T58[20 * f + 16][0]]
    fair = (c - c % step) / 100.0
    low, high = fair - T, fair + T
    floor_c = int(_f32(T58[20 * f + 19][-1] * base))
    floor = (floor_c - floor_c % step) / 100.0
    return fair, max(low, floor), high, T


def _price_index(f, it, price, base):
    t = it["rows"][10][0] * UNIT[it["rows"][11][0]]
    if price >= base - t:
        return int(price / (base + t) * 100) if price > base + t else 100
    return max(int(price / (base - t) * 100), T58[20 * f + 19][0])


# ------------------------------------------------------------------ save readers
def _body(fs):
    return bytes(next(c for c in fs.chunks if c["id"] == STAFF_CHUNK)["body"])


def _walk2(body):
    """leaf blocks of the staffing chunk at depth 2: path -> (offset, length)"""
    def split(lo, hi):
        parts, p = [], lo
        while p < hi:
            if p + 4 > hi:
                return None
            n = struct.unpack_from("<I", body, p)[0]
            if n == 0 or p + 4 + n > hi:
                return None
            parts.append((p, n))
            p += 4 + n
        return parts if p == hi else None

    out = {}

    def walk(lo, hi, depth, path):
        parts = split(lo, hi) if depth < 2 else None
        if parts is None:
            out[".".join(map(str, path))] = (lo, hi - lo)
            return
        for i, (p, n) in enumerate(parts):
            walk(p + 4, p + 4 + n, depth + 1, path + [i])
    walk(0, len(body), 0, [])
    return out


def _records(fs, body):
    lo = _blocks(body)["1.5"][0]
    cnt = struct.unpack_from("<I", body, lo)[0]
    return [body[lo + 8 + i * 340: lo + 8 + (i + 1) * 340] for i in range(cnt)]


def _goal_set(body):
    lo, _ = _blocks(body)["1.1"]
    c = struct.unpack_from("<Q", body, lo)[0]
    return [struct.unpack_from("<HHBb", body, lo + 8 + 6 * i) for i in range(c)]


def _snapshot(body, rec):
    i = body.find(rec[0x8c:0x90] + b"\xff\xff")
    if i < 0:
        return None
    b = body
    ent = struct.unpack_from("<3I", b, i - 12)
    return dict(off=i, ent=ent, salary0=struct.unpack_from("<I", b, i)[0], first_home=struct.unpack_from("<H", b, i + 4)[0],
                rival_game=struct.unpack_from("<H", b, i + 6)[0], lines=struct.unpack_from("<3H", b, i + 8),
                picks_got=b[i + 14], conc_happy=b[i + 15], fan_happy=b[i + 16], levels=tuple(b[i + 17:i + 21]),
                po_home=struct.unpack_from("<H", b, i + 21)[0], rival=b[i + 23], sellouts=b[i + 24], chem=b[i + 25],
                after=struct.unpack_from("<9H", b, i + 28))


def _settings(fs):
    b = next(c for c in fs.chunks if c["id"] == SETTINGS_CHUNK)["body"]
    d = {}
    for o in range(0, len(b) - 7, 8):
        i, v = struct.unpack_from("<Ii", b, o)
        d[i] = v
    return d


def _stored_status(fs):
    out = {}
    for w in runtimedb.records(fs):
        t, _sub, key = runtimedb.header(w[0])
        if t == 9:
            out[key] = runtimedb.field(w, runtimedb.STATUS_FIELD)
    return out


def _price_map(body):
    lo, ln = _walk2(body)["1.0"]
    blk = body[lo:lo + ln]
    n = struct.unpack_from("<Q", blk, 0)[0]
    if 8 + 12 * n != ln:
        return []
    return [dict(price=e[0], cost=e[1], item=e[2], family=e[3], flag=e[4])
            for e in (struct.unpack_from("<ffBBH", blk, 8 + 12 * i) for i in range(n))]


def _meta(fs):
    m = fs.meta or {}
    if "TeamFullName" not in m or "SeasonYear" not in m:
        return ("?", 0)
    return (m["TeamFullName"], int(m["SeasonYear"]))


def u16(r, o):
    return struct.unpack_from("<H", r, o)[0]


def u32(r, o):
    return struct.unpack_from("<I", r, o)[0]


def i32(r, o):
    return struct.unpack_from("<i", r, o)[0]


def V(v, s):
    return {"v": v, "s": s}


# ------------------------------------------------------------------ finances
def _team_inputs(r):
    park = max(r[0x125], r[0x12c])
    lv = dict(conc=r[0x104], seat=r[0x139], store=r[0x148], park=park)
    avg = (lv["conc"] + lv["seat"] + lv["store"] + lv["park"]) >> 2
    return lv, dict(prestige=u16(r, 0xf2), pop=u16(r, 0xe8), market=min(r[0x11e], 2), avg_level=avg)


def _club_items(lv, team, status, infl, idx):
    famlv = [lv["conc"], lv["park"], lv["store"], lv["seat"], lv["seat"]]
    out = []
    for f in range(5):
        for it in _items_at_level(f, famlv[f]):
            base, unit_cost = _price(f, it, infl[f], team, cls=status)
            fair, lo, hi, T = _fair_band(f, it, base, idx)
            out.append(dict(family=f, family_name=FAMN[f], item=it["id"], name=it["name"], default=base,
                            unit_cost=round(unit_cost, 3), fair=fair, band_low=lo, band_high=hi, half_width=T))
    return out


def _load(fs, body, recs, settings, cap):
    t = fs.db.table("sbGR")
    a = fs.db.table("PSFv")
    st = _stored_status(fs)
    FT, FA = t.f, a.f
    amap = {a.get(j, FA[_N["PSFv.index"]]): j for j in range(a.cur_records)}
    pm = _price_map(body)
    infl = inflation_default()
    clubs = []
    user = None
    best = -1
    for i, r in enumerate(recs):
        lv, team = _team_inputs(r)
        status = st.get(i, 1)
        items = _club_items(lv, team, status, infl, i)
        abbr = t.get(i, FT["nnsx"]) if i < t.cur_records else str(i)
        aid = t.get(i, FT[_N["sbGR.arenaid"]]) if i < t.cur_records else None
        j = amap.get(aid)
        cap_t = a.get(j, FA[_N["PSFv.maxattendance"]]) if j is not None else None
        arena = a.get(j, FA[_N["PSFv.arenaname"]]) if j is not None else None
        try:
            arena = arena.encode("latin-1").decode("utf-8")
        except Exception:
            pass
        bk = books(r, cap)
        c = dict(index=i, abbr=abbr, status=status, levels=lv, inputs=team, items=items, arena=arena, capacity=cap_t,
                 attendance_last=u16(r, 0xe6), sellout_streak=u16(r, 0xf4),
                 books=dict(revenue=i32(r, 0xdc), cash=i32(r, 0xd8), season_ticket_gross=i32(r, 0x94),
                            season_ticket_net=i32(r, 0x90), payroll_accrual=i32(r, 0x88), last_season_revenue=i32(r, 0x98),
                            target=i32(r, 0x78), budgetA_left=i32(r, 0x38), budgetA_spent=i32(r, 0x44),
                            budgetB_left=i32(r, 0x48), budgetB_spent=i32(r, 0x54), budgetC_left=i32(r, 0x58),
                            budgetC_spent=i32(r, 0x68), accrual_a8=i32(r, 0xa8), accrual_b8=i32(r, 0xb8),
                            accrual_c8=i32(r, 0xc8),
                            projected_profit=i32(r, 0x58) + i32(r, 0xdc) - (i32(r, 0x88) + i32(r, 0x44) + i32(r, 0x54) + i32(r, 0x68)),
                            cash_pct=bk["cash_pct"], job_score=r[0x121], job_score_after_books=bk["new"],
                            budget_bonus_pct=bk["bonus"]))
        match = sum(1 for e in pm for x in items
                    if x["family"] == e["family"] and x["item"] == e["item"] and abs(x["default"] - e["price"]) < 0.005) if pm else 0
        if pm and match > best and len(items) == len(pm):
            best, user = match, i
        clubs.append(c)
    if user is not None:
        for e in pm:
            for x in clubs[user]["items"]:
                if x["family"] == e["family"] and x["item"] == e["item"]:
                    it = ITEMS[e["family"]][e["item"]]
                    x["saved"] = e["price"]
                    x["saved_unit_cost"] = round(e["cost"], 3)
                    x["price_index"] = _price_index(e["family"], it, e["price"], x["default"])
                    x["in_band"] = x["band_low"] <= e["price"] <= x["band_high"]
    return dict(user_club=user, clubs=clubs)


# ------------------------------------------------------------------ standings
def _standings(fs):
    t = fs.db.table("PjQY")
    f = t.f
    reg = {}
    for i in range(t.cur_records):
        tm = t.get(i, f["gXCm"])
        if tm in reg or tm > 31:
            continue
        reg[tm] = dict(w=t.get(i, f["TQqF"]), l=t.get(i, f["LtDj"]), otl=t.get(i, f["Qlzu"]), sol=t.get(i, f["mctK"]),
                       hw=t.get(i, f["ixuR"]) if "ixuR" in f else None)
    tt = fs.db.table("sbGR")
    g = tt.f
    conf, div = {}, {}
    for i in range(tt.cur_records):
        tid = tt.get(i, g["TGID"]) if "TGID" in g else i
        conf[tid] = tt.get(i, g["uTwO"])
        div[tid] = tt.get(i, g["KMGC"])
    return reg, conf, div


def _find_user(fs, body, recs, fin):
    hits = [i for i, r in enumerate(recs) if _snapshot(body, r)]
    if len(hits) == 1:
        return hits[0]
    if fin["user_club"] is not None:
        return fin["user_club"]
    t = fs.db.table("sbGR")
    full = _meta(fs)[0]
    for i in range(min(32, t.cur_records)):
        if t.get(i, "vsUA") == full:
            return i
    return None


def _rank_of(reg, conf, div, t):
    pts = {x: 2 * r["w"] + r["otl"] + r["sol"] for x, r in reg.items()}

    def key(x):
        return (-pts[x], -reg[x]["w"])
    lg = sorted(reg, key=key)
    c = sorted([x for x in reg if conf.get(x) == conf.get(t)], key=key)
    d = sorted([x for x in reg if div.get(x) == div.get(t)], key=key)
    return dict(league=lg.index(t) + 1, conference=c.index(t) + 1, division=d.index(t) + 1, points=pts[t])


def _actual_now(kind, rec, sn, st, cash_pct, team):
    if sn is None:
        return None, None, "no snapshot"
    lv = sn["levels"]
    reg, conf, div = st
    rk = _rank_of(reg, conf, div, team) if team in reg else None
    if kind == 27: return sn["sellouts"], "VERIFIED", "sell-out counter (snapshot block)"
    if kind == 14: return sn["po_home"], "VERIFIED", "playoff home games counter (snapshot block)"
    if kind == 15: return rec[0x110] - sn["fan_happy"], "VERIFIED", "fan happiness +0x110 minus snapshot"
    if kind == 16: return rec[0x104] - lv[0], "CODE", "concessions level minus snapshot"
    if kind == 17: return rec[0x125], "ESTIMATE", "parking level (the game passes the new level; not confirmed)"
    if kind == 19: return rec[0x148] - lv[2], "CODE", "team store level minus snapshot"
    if kind == 20: return rec[0x139] - lv[3], "CODE", "club seats level minus snapshot"
    if kind == 23: return cash_pct, "ESTIMATE", "cash % of profit base (books_predict cash_pct)"
    if kind == 10: return i32(rec, 0x7c) - sn["salary0"], "ESTIMATE", "record +0x7C minus salary snapshot (+0x7C meaning GUESS)"
    if rk and kind == 4: return rk["league"], "ESTIMATE", "league rank (tie-break not decoded)"
    if rk and kind == 5: return rk["division"], "ESTIMATE", "division rank (tie-break not decoded)"
    if rk and kind == 6: return rk["conference"], "ESTIMATE", "conference rank (tie-break not decoded)"
    if team in reg and kind == 29: return reg[team]["w"], "ESTIMATE", "regular-season wins (PjQY)"
    if team in reg and kind == 31 and reg[team].get("hw") is not None: return reg[team]["hw"], "ESTIMATE", "home wins (PjQY ixuR)"
    if team in reg and kind == 30 and reg[team].get("hw") is not None: return reg[team]["w"] - reg[team]["hw"], "ESTIMATE", "away wins = wins - home wins"
    return None, None, "not in the save"


# ------------------------------------------------------------------ sections
def _goals_section(fs, body, rec, team, owner_on):
    sn = _snapshot(body, rec)
    out = dict(status=dict(entitlements="ESTIMATE", name="VERIFIED", deadline="VERIFIED", target="CODE", state="VERIFIED",
                           saved_grade="VERIFIED", actual="per row", grade_today="CODE"),
               entitlements=None, snapshot=None, goals=[])
    gs = _goal_set(body)
    if not owner_on or sn is None:
        out["note"] = "owner mode off: no goal set (count %d), the snapshot block holds placeholders" % len(gs)
        return out
    mods = (rec[0x123], rec[0x124], rec[0x122])
    ent = sn["ent"]
    out["entitlements"] = dict(perf=ent[0], fin=ent[1], dev=ent[2])
    out["snapshot"] = dict(sellouts=sn["sellouts"], fan_happiness_at_start=sn["fan_happy"], playoff_home_games=sn["po_home"],
                           salary0=sn["salary0"], levels_at_start=dict(zip(("concessions", "parking", "store", "seating"), sn["levels"])))
    st = _standings(fs)
    cash_pct = books(rec, CAP)["cash_pct"]
    import datetime
    for dl, code, state, gr in gs:
        g = goal_target(code, ent, GAMES)
        row = dict(code=code, name=g["name"], kind=g["kind"], kind_name=NAMES_KIND.get(g["kind"], "?"),
                   deadline=str(datetime.date(1900, 1, 1) + datetime.timedelta(days=dl)),
                   target=g["target"], band=list(g["band"]), job_range=list(g["rng"]), all_or_nothing=g["allornot"],
                   cash_reward=g["cash"], state=STATE.get(state, str(state)), saved_grade=gr if state != 2 else None)
        if state != 2:
            fits = [x for x in range(0, 3 * max(1, g["target"]) + 3) if goal_grade(g, x, mods)[0] == gr]
            row["actual"] = None
            row["actual_status"] = None
            row["actual_source"] = "graded; see actual_at_grading"
            row["actual_at_grading"] = [fits[0], fits[-1]] if fits else None
            row["actual_at_grading_status"] = "VERIFIED" if fits else None
            row["grade_today"] = gr
            row["grade_status"] = "VERIFIED"
            row["met_today"] = state == 1
        else:
            act, ast, src = _actual_now(g["kind"], rec, sn, st, cash_pct, team)
            row["actual"] = act
            row["actual_status"] = ast
            row["actual_source"] = src
            row["actual_at_grading"] = None
            row["actual_at_grading_status"] = None
            if act is not None:
                d, met, _ratio, _base, _s, _p = goal_grade(g, act, mods)
                row["grade_today"] = d
                row["met_today"] = met
                row["grade_status"] = "ESTIMATE" if ast == "ESTIMATE" else "CODE"
            else:
                row["grade_today"] = None
                row["met_today"] = None
                row["grade_status"] = None
        out["goals"].append(row)
    return out


def _cash_needed(rec, cap, n_list):
    base = i32(rec, 0x78)
    res = []
    for n in n_list:
        hit = None
        for pct in range(-100, 401):
            b = books(rec, cap, pct * (base // 100))
            if b["cash_pct"] == pct and b["term"] >= n:
                hit = dict(n=n, cash=pct * (base // 100), cash_pct=pct, term=b["term"], new_score=b["new"])
                break
        res.append(hit if hit else dict(n=n, cash=None, cash_pct=None, term=None, new_score=None))
    return res


def _jobscore_section(rec, cap):
    b = books(rec, cap)
    out = dict(status=dict(job_score="VERIFIED", trust="VERIFIED", owner_bytes="VERIFIED", books="CODE", cash_needed="CODE"))
    out["now"] = V(rec[0x121], "VERIFIED")
    out["trust"] = V(rec[0x122], "VERIFIED")
    out["owner_byte_123_fin"] = V(rec[0x123], "VERIFIED")
    out["owner_byte_124_perf"] = V(rec[0x124], "VERIFIED")
    out["books"] = dict(cap=cap, market=b["m"], profit_target=V(b["base"], "CODE"), cash=V(b["cash"], "CODE"),
                        cash_pct=V(b["cash_pct"], "CODE"), base_pct_of_cap=V(b["base_pct"], "CODE"), curve_y=V(b["y"], "CODE"),
                        multiplier_pct=V(b["mult"], "CODE"), term=V(b["term"], "CODE"), new_score=V(b["new"], "CODE"),
                        budget_bonus_pct=V(b["bonus"], "CODE"))
    to99 = max(0, 99 - rec[0x121])
    ns = sorted({5, 10, 20, 30, 40, 50} | ({to99} if to99 else set()))
    out["cash_needed_for_term"] = V(_cash_needed(rec, cap, ns), "CODE")
    out["note"] = "season books run after the playoffs (summer); status CODE until a post-books save confirms"
    return out


def _finances_section(c):
    b = c["books"]
    return dict(status=dict(cash="VERIFIED", revenue="VERIFIED", season_ticket_gross="ESTIMATE", season_ticket_net="ESTIMATE",
                            last_season_revenue="ESTIMATE", payroll_accrual="ESTIMATE", budget_A="CODE", budget_B="VERIFIED",
                            budget_C="CODE", weekly_accruals="ESTIMATE", projected_profit="CODE", profit_target="CODE", cash_pct="CODE"),
                label_cash="profit so far, not bank money",
                cash=V(b["cash"], "VERIFIED"), revenue=V(b["revenue"], "VERIFIED"),
                season_ticket_gross=V(b["season_ticket_gross"], "ESTIMATE"), season_ticket_net=V(b["season_ticket_net"], "ESTIMATE"),
                last_season_revenue=V(b["last_season_revenue"], "ESTIMATE"), payroll_accrual=V(b["payroll_accrual"], "ESTIMATE"),
                budget_A=dict(left=V(b["budgetA_left"], "CODE"), spent=V(b["budgetA_spent"], "CODE")),
                budget_B_arena=dict(left=V(b["budgetB_left"], "VERIFIED"), spent=V(b["budgetB_spent"], "VERIFIED")),
                budget_C_available=dict(funds=V(b["budgetC_left"], "CODE"), spent=V(b["budgetC_spent"], "CODE")),
                weekly_accruals=dict(a8=V(b["accrual_a8"], "ESTIMATE"), b8=V(b["accrual_b8"], "ESTIMATE"), c8=V(b["accrual_c8"], "ESTIMATE")),
                projected_profit=V(b["projected_profit"], "CODE"), profit_target=V(b["target"], "CODE"), cash_pct=V(b["cash_pct"], "CODE"),
                attendance=dict(last=V(c["attendance_last"], "CODE"), capacity=V(c["capacity"], "CODE"),
                                sellout_streak=V(c["sellout_streak"], "VERIFIED"), arena=c["arena"]))


def _fans_section(rec, is_user, sn, owner_on):
    out = dict(status=dict(local_popularity="CODE", national_popularity="CODE", prestige="CODE", fan_happiness="VERIFIED",
                           fan_happiness_level="CODE", categories="ESTIMATE"),
               local_popularity=V(u16(rec, 0xe8), "CODE"), national_popularity=V(u16(rec, 0xec), "CODE"),
               prestige=V(u16(rec, 0xf2), "CODE"), market=V(rec[0x11e], "CODE"),
               popularity_class_local=V(rec[0x117], "CODE"), popularity_class_national=V(rec[0x11f], "CODE"),
               low_turnout_streak=V(u16(rec, 0xea), "CODE"), sellout_streak=V(u16(rec, 0xf4), "VERIFIED"))
    if is_user:
        out["fan_happiness"] = V(rec[0x110], "VERIFIED")
        out["fan_happiness_level"] = V(rec[0x10f], "CODE")
        if sn and owner_on:
            out["fan_happiness_at_goal_start"] = V(sn["fan_happy"], "VERIFIED")
            out["categories"] = V(dict(zip(CAT9, sn["after"])), "ESTIMATE")
    else:
        out["fan_happiness"] = V(None, "CODE")
        out["fan_happiness_level"] = V(None, "CODE")
        out["note"] = "fan happiness is computed for the user club only (CPU clubs keep level 2 / value 0)"
    return out


def _prices_section(c, is_user, settings):
    auto = settings.get(279)
    out = dict(status=dict(saved="VERIFIED", default="VERIFIED", price_index="CODE", band="CODE", unit_cost="CODE", auto_finances="VERIFIED"),
               auto_finances=V(auto, "VERIFIED"), auto_owner=V(settings.get(423), "VERIFIED"),
               team_status=V(c["status"], "CODE"), items=[])
    if not is_user:
        out["note"] = "CPU club: default prices computed, no saved price map"
    elif auto == 1:
        out["note"] = "ignored: Auto Finances is on (setting 279); the CPU charges the default"
    for x in c["items"]:
        out["items"].append(dict(family=x["family_name"], item=x["name"], saved=x.get("saved"), default=x["default"],
                                 price_index=x.get("price_index"), band_low=x["band_low"], band_high=x["band_high"],
                                 in_band=x.get("in_band"), fair=x["fair"], unit_cost=x["unit_cost"]))
    return out


def _amenities_section(rec, sn):
    maxlv = _T43[6][0]
    out = dict(status=dict(level="VERIFIED", condition="CODE", next_cost="CODE", effect="CODE"), max_level=maxlv, facilities=[],
               note="gym, locker room, practice rink and plane: no effect on players, never wear; only owner goals and cost")
    for name, kind, lo, co, ti, si in FACILITIES:
        lvl = rec[lo]
        R = _TB[ti]["rows"]
        rows = _cells(ti)
        nxt = None
        if lvl < maxlv:
            col = [rows[lvl * R + k] for k in range(R)]
            nxt = dict(level=lvl + 1, build_cost_range=col[1], repair_cost_range=col[7], build_days_by_condition=col[4],
                       unit="table units (T31 inflation not applied)")
        f = dict(name=name, kind=kind, level=lvl, condition=rec[co], next=nxt,
                 level_at_goal_start=(sn["levels"][si] if (sn and si is not None) else None))
        out["facilities"].append(f)
    out["seat_zone_conditions"] = dict(zone2=rec[0x13e], zone3=rec[0x141], zone4=rec[0x144])
    out["second_parkade_level"] = V(rec[0x12c], "ESTIMATE")
    return out


def _relocation_section(rec, recs, settings):
    c = rec[0x14f]
    return dict(status=dict(city="VERIFIED", lease="CODE", shares="CODE", settings="VERIFIED", interest="ESTIMATE"),
                relocated=V(c < 26, "VERIFIED"),
                city_index=V(c, "VERIFIED"), city=V(CITIES[c] if c < 26 else None, "VERIFIED"),
                lease_years=V(rec[0x147], "CODE"),
                revenue_shares_pct=dict(concessions=rec[0x108], tickets=rec[0x111], parking=rec[0x129], store=rec[0x150]),
                stadium_total_owed=V(u32(rec, 0x00), "ESTIMATE"), stadium_instalment=V(u32(rec, 0x0c), "ESTIMATE"),
                clubs_relocated_in_league=V(sum(1 for r in recs if r[0x14f] < 26), "VERIFIED"),
                auto_accept_relocation_349=V(settings.get(349), "VERIFIED"),
                interest=V(None, "ESTIMATE"),
                note="interest % needs the arena year (outside the 340-byte record): not computed; CPU clubs never relocate")


def _clean(x):
    if isinstance(x, float):
        r = round(x, 3)
        return 0.0 if r == 0 else r
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    return x


def owner(fs, team: str | None = None, cap: int | None = None) -> dict:
    """Owner mode and finances of `fs` for club `team` (abbreviation; None = the user's club) with salary cap `cap`
    (None = $104M). Raises ValueError when no user club is found (owner mode off and no price map) or the abbreviation
    is unknown."""
    cap = CAP if cap is None else int(cap)
    body = _body(fs)
    recs = _records(fs, body)
    settings = _settings(fs)
    fin = _load(fs, body, recs, settings, cap)
    user = _find_user(fs, body, recs, fin)
    if team is None:
        if user is None:
            raise ValueError("no user club found; pass a club abbreviation")
        club = fin["clubs"][user]
    else:
        club = next((c for c in fin["clubs"] if c["abbr"] == team), None)
        if club is None:
            raise ValueError("unknown club %s" % team)
    idx = club["index"]
    rec = recs[idx]
    is_user = idx == user
    owner_on = settings.get(278) == 1
    sn = _snapshot(body, rec) if is_user else None
    p = Path(fs.slot)
    m = _meta(fs)
    d = dict(slot=p.parent.name + "/" + p.name, save=dict(team=m[0], date=m[1]),
             club=dict(abbr=club["abbr"], index=idx, is_user_club=is_user),
             settings=dict(owner_mode=V(settings.get(278), "VERIFIED"), owner_evaluation=V(settings.get(280), "VERIFIED"),
                           auto_finances=V(settings.get(279), "VERIFIED"), auto_owner=V(settings.get(423), "VERIFIED"),
                           auto_arena_maintenance=V(settings.get(420), "VERIFIED"), auto_staff=V(settings.get(415), "VERIFIED"),
                           auto_accept_relocation=V(settings.get(349), "VERIFIED")),
             owner_mode_on=owner_on)
    d["goals"] = _goals_section(fs, body, rec, idx, owner_on) if is_user else dict(note="owner goals are saved for the user club only")
    d["job_score"] = _jobscore_section(rec, cap)
    if not is_user:
        d["job_score"]["note"] = "CPU club: the GM score of a CPU club is set elsewhere and never used; books figures are the same model"
    d["finances"] = _finances_section(club)
    d["fans"] = _fans_section(rec, is_user, sn, owner_on)
    d["prices"] = _prices_section(club, is_user, settings)
    d["amenities"] = _amenities_section(rec, sn)
    d["relocation"] = _relocation_section(rec, recs, settings)
    return _clean(d)
