"""Line chemistry (advice only, never writes).

Port of the game's GetRosterLineChemistry 0x03F360E0 (CODE; inputs are
VERIFIED save fields, the numbers are not yet checked against the game screen). Per unit (forward line 0x03C73F60,
D pair 0x03C73430; member term 0x03C8E380):
  c_i = floor((floor(W0*R/100) + floor(W1*P/100) + floor(W2*S/100) + floor(W3*X/100)) * f_slot / 100), clamp 0..99
  unit = clamp(sum c_i, 0, 99) when every slot is filled, else -1
  R = personality (player-type) match, P = position fit, S = scheme-fit curve, X = X-Factor synergy.
Boost = interp(T82 r86 -> r87), clamped -6..6 (0x03C74710; an interpolation, not bands).
Inputs: lines from rgQY (rows whose key // 40 = team; stale rows skipped), the head coach's style (staffing chunk
0x1B9A22BB block 5.2, 44-byte coach records: +0x04 team, +0x28 role 0 = head coach, +0x2A style), tactics buy-ins
(runtime DB type 25 COACH_SCHEME_FIT_TRACKING: key = player id, field 5901 set, line = field 5202), player record
+0x118 style id, +0x19E adaptability, +0x1AC / +0x1DF type, +0x1AD line position, +0x2E8 X-Factors.

In-game effect (CODE): the game adds chemistry and
coach boosts only to CPU-controlled clubs, and only the sim engine uses them. So for the player's own club no effect was
found: show chemistry as a fit hint, never as an overall or win-chance change."""
from __future__ import annotations

import json
import struct
from pathlib import Path

from . import gamedata, runtimedb as RD
from . import scouting as SC
from .franchise import FranchiseSave, Player

_D = gamedata.load("chemistry.json")
T6, T7, T20, T37, T82, T83, T84, XF0 = (_D[k] for k in ("T6", "T7", "T20", "T37", "T82", "T83", "T84", "XF0"))
RGQY = _D["rgQY"]                                  # field name -> TDB code
XF_BLOCK = {XF0[14 * b][0]: 14 * b for b in range(len(XF0) // 14)}      # X-Factor id (r0) -> block base row
XF_NAMES = {0: "WHEELS", 1: "ELITE EDGES", 2: "SECOND WIND", 3: "ROCKET", 4: "QUICK RELEASE", 5: "ONE T",
            6: "PRESSURE+", 7: "BACKHAND BEAUTY", 8: "SEND IT", 9: "TAPE TO TAPE", 10: "THIRD EYE",
            11: "ANKLE BREAKER", 12: "BIG RIG", 13: "UNSTOPPABLE", 14: "MAGNETIC", 15: "BIG TIPPER",
            16: "QUICK DRAW", 17: "BORN LEADER", 18: "TRUCULENCE", 19: "SPARK PLUG", 20: "JACKED UP",
            21: "HIPSTER", 22: "STICK 'EM UP", 23: "QUICK PICK", 24: "NO CONTEST", 25: "WARRIOR",
            # goalies, by the game's text order (NAME-BASED); 0-25 VERIFIED against the rating ids
            26: "POST TO POST", 27: "SPONGE", 28: "DIALED IN", 29: "SHOW STOPPER", 30: "ENERGIZER 2.0"}
TYPE_NAMES = ["GRINDER", "PLAYMAKER", "SNIPER", "POWER FWD", "TWO-WAY F", "ENFORCER",
              "DEFENSIVE D", "OFFENSIVE D", "ENFORCER D", "TWO-WAY D", "G", "G", "G"]
POS = ["C", "LW", "RW", "LD", "RD", "G"]
STAFF_CHUNK = 0x1B9A22BB
SCHEME_FIT = 25                                     # runtime DB COACH_SCHEME_FIT_TRACKING
EFFECT = "IN-GAME EFFECT: NONE FOUND FOR YOUR OWN CLUB; CHEMISTRY IS A FIT HINT."
FSLOTS = [("c", 0), ("lw", 1), ("rw", 2)]
DSLOTS = [("ld", 3), ("rd", 4)]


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
                return lo if y1 >= y0 else hi
            if pct >= 100:
                return hi if y1 >= y0 else lo
            return max(lo, min(hi, lo + (hi - lo + 1) * pct // 100))
    return ys[-1]


def bracket(row, x):
    """0x038C3130: index of the (lo, hi) pair holding x"""
    for k in range(len(row) // 2):
        if row[2 * k] <= x <= row[2 * k + 1]:
            return k
    return 0 if x < row[0] else len(row) // 2 - 1


def type_index(pos_code, ptype):
    """0x03979A70: the player type index 0-12 (forward types 0-5, defence 6-9, goalies 10-12)."""
    if pos_code == 4:
        return 10 + (ptype if ptype in (1, 2) else 0)
    if pos_code == 3:
        return 6 + (ptype - 1 if 1 <= ptype <= 4 else 0)
    return ptype - 5 if 6 <= ptype <= 10 else 0


# ------------------------------------------------------------------------------------------------ scheme fit
def _template(table, per, sid):
    r0 = table[0]
    for k in range(len(r0) // 2):
        if r0[2 * k] <= sid <= r0[2 * k + 1]:
            return 1 + per * k
    return 1


def _adj(fit, adapt):
    band = bracket(T37[165], max(1, min(10, adapt)))
    return interp(T37[166], T37[167 + band], fit)


def _f_entry(sid, e):
    b = _template(T7, 6, sid)
    sl = T7[b + e]
    dims = [(T20[4 + 2 * k][sl[k]], T20[5 + 2 * k][sl[k]]) for k in range(4)]
    return dims, (T7[b + 4][e], T7[b + 5][e])


def _d_entry(sid, e):
    b = _template(T6, 3, sid)
    sl = T6[b + e]
    return [(T20[2 * k][sl[k]], T20[2 * k + 1][sl[k]]) for k in range(2)]


def fit_f(adapt, psid, pe, csid, ce):
    """0x03C79DC0: a forward's fit to the coach's line style, (sum of 4 adjusted dims + adjusted 5th) // 5"""
    pd, (pa0, pa4) = _f_entry(psid, pe)
    cd, (ca0, _) = _f_entry(csid, ce)
    parts = [_adj(T37[32 + 16 * k + 3 * pd[k][1] + pd[k][0]][cd[k][0]], adapt) for k in range(4)]
    row = 183 + pa4 if pa0 == 3 else 96 + 3 * pa4 + pa0
    parts.append(_adj(T37[row][ca0], adapt))
    return sum(parts) // 5


def fit_d(adapt, psid, pe, csid, ce):
    """0x03C7A1C0: a defenceman's fit, (adjusted dim 0 + adjusted dim 1) // 2"""
    pd, cd = _d_entry(psid, pe), _d_entry(csid, ce)
    return sum(_adj(T37[16 * k + 3 * pd[k][1] + pd[k][0]][cd[k][0]], adapt) for k in range(2)) // 2


def fit_detail(unit, adapt, psid, pe, csid, ce):
    """(fit, per-setting values, player options, coach options):
    forwards five settings (four dims + the line strategy), defence two."""
    if unit == "F":
        pd, (pa0, pa4) = _f_entry(psid, pe)
        cd, (ca0, _) = _f_entry(csid, ce)
        parts = [_adj(T37[32 + 16 * k + 3 * pd[k][1] + pd[k][0]][cd[k][0]], adapt) for k in range(4)]
        row = 183 + pa4 if pa0 == 3 else 96 + 3 * pa4 + pa0
        parts.append(_adj(T37[row][ca0], adapt))
        return sum(parts) // 5, parts, [d[0] for d in pd] + [pa0], [d[0] for d in cd] + [ca0]
    pd, cd = _d_entry(psid, pe), _d_entry(csid, ce)
    parts = [_adj(T37[16 * k + 3 * pd[k][1] + pd[k][0]][cd[k][0]], adapt) for k in range(2)]
    return sum(parts) // 2, parts, [d[0] for d in pd], [d[0] for d in cd]


# ------------------------------------------------------------------------------------------------ X-Factor synergy
def _xf_role(xfs, unit):
    best, bv = -1, None
    for x in xfs[:3]:
        if x not in XF_BLOCK:
            continue
        v = XF0[XF_BLOCK[x] + 3][unit]
        if bv is None:
            bv = v
            best = x if v >= 0 else -1
        elif v > max(bv, -1):
            best, bv = x, v
    return best


def _xf_scores(members, unit):
    out = []
    for i, m in enumerate(members):
        r = _xf_role(m["xf"], unit)
        if r < 0:
            out.append((r, 0))
            continue
        b = XF_BLOCK[r]
        partners = XF0[b + 4]
        s = 0
        for j, o in enumerate(members):
            if j == i:
                continue
            if not o["xf"]:
                s += XF0[b + 11][unit]
            else:
                for x in o["xf"][:3]:
                    for k, pid in enumerate(partners):
                        if pid == x:
                            s += XF0[b + 5 + k][unit]
        out.append((r, max(-100, min(3000, s))))
    return out


# ------------------------------------------------------------------------------------------------ unit chemistry
def unit_chem(members: list[dict], unit: int, line: int, csid: int, buyin: bool = True) -> tuple[int, list[dict]]:
    """members: dicts with type, pos (+0x1AD), slot, adapt, style, xf, A. unit 0 = forward line, 1 = D pair.
    -> (chemistry 0-99 or -1 when a slot is empty, members with R / P / fit / S / X / c)."""
    base = 0 if unit == 0 else 21
    need = 3 if unit == 0 else 2
    xs = _xf_scores(members, unit)
    total, rows = 0, []
    for i, m in enumerate(members):
        mates = [o["type"] for j, o in enumerate(members) if j != i and o["type"] < 10]
        R = 0 if m["type"] >= 10 else (sum(T82[base + m["type"]][t] for t in mates) // max(1, len(mates)))
        slot = m["slot"]
        prow, srow = (10, 88) if unit == 0 else (31, 93)
        P = max(T82[prow + max(0, min(4, m["pos"]))][slot], T82[srow + 0][slot])     # secondary stays 0 (= C)
        A = m["A"] if buyin else -1
        if unit == 0:
            pe = A if 0 <= A <= 3 else 0
            fit = fit_f(m["adapt"], m["style"], pe, csid, min(line, 3))
        else:
            pe = A if 0 <= A <= 2 else 0
            fit = fit_d(m["adapt"], m["style"], pe, csid, min(line, 2))
        S = interp(T82[base + 15], T82[base + 16], max(0, min(100, fit)))
        X = xs[i][1]
        s2 = slot if unit == 0 else int(slot != 3)
        W = T82[base + 18 + s2]
        f = T82[base + 17][s2]
        raw = W[0] * R // 100 + W[1] * P // 100 + W[2] * S // 100 + W[3] * X // 100
        c = max(0, min(99, raw * f // 100))
        rows.append(dict(m, R=R, P=P, fit=fit, S=S, X=X, xrole=xs[i][0], c=c, pe=pe))
        total += c
    chem = max(0, min(99, total)) if len(members) >= need else -1
    return chem, rows


def impact(chem: int) -> int:
    """T82 r86 -> r87 boost (0x03C74710), clamped -6..6: what the game's line-chemistry screen shows."""
    return max(-6, min(6, interp(T82[86], T82[87], chem)))


# ------------------------------------------------------------------------------------------------ save inputs
def coaches(fs: FranchiseSave) -> list[dict]:
    """Coach attribute records [{id, team, role, style, xp}] (staffing block 5.2; xp = 6 x s16 Offense, Defense, PP,
    PK, Teaching, Influence), cached on the save."""
    cached = getattr(fs, "_coaches", None)
    if cached is not None:
        return cached
    out = []
    ch = next((c for c in fs.chunks if c["id"] == STAFF_CHUNK), None)
    if ch is not None:
        body = bytes(ch["body"])
        names = {}
        bios = SC._blocks(body).get("5.4")                 # coach bios (80 B): +0 id, +8 first, +0x22 last name
        if bios:
            blo, bn = bios
            bc = struct.unpack_from("<I", body, blo)[0]
            for i in range(bc if 8 + 80 * bc <= bn else 0):
                r = body[blo + 8 + 80 * i: blo + 8 + 80 * (i + 1)]
                first = r[8:0x22].split(b"\0")[0].decode("latin-1")
                last = r[0x22:0x40].split(b"\0")[0].decode("latin-1")
                names[struct.unpack_from("<I", r, 0)[0]] = (first + " " + last).strip()
        blk = SC._blocks(body).get("5.2")
        if blk:
            lo, n = blk
            cnt = struct.unpack_from("<I", body, lo)[0]
            if 8 + 44 * cnt <= n:
                for i in range(cnt):
                    r = body[lo + 8 + 44 * i: lo + 8 + 44 * (i + 1)]
                    cid, team = struct.unpack_from("<II", r, 0)
                    out.append({"id": cid, "team": team, "role": r[0x28], "style": r[0x2A],
                                "xp": list(struct.unpack_from("<6h", r, 8)), "name": names.get(cid, "")})
    fs._coaches = out
    return out


def coach_style(fs: FranchiseSave, club: int) -> int:
    hc = [c for c in coaches(fs) if c["team"] == club and c["role"] == 0]
    return hc[0]["style"] if hc else 0


def buyins(fs: FranchiseSave) -> dict[int, int]:
    """player id -> the line his accepted tactics talk was for (0-3), cached on the save."""
    cached = getattr(fs, "_buyins", None)
    if cached is not None:
        return cached
    out = {}
    try:
        for w in RD.records(fs):
            t, _, key = RD.header(w[0])
            if t == SCHEME_FIT and RD.field(w, 5901):
                out[key] = min(3, RD.field(w, 5202))
    except (struct.error, IndexError):
        out = {}
    fs._buyins = out
    return out


def roster_rows(fs: FranchiseSave, club: int) -> list[dict]:
    """The club's rgQY rows as {name: value} (line / PP / PK flags, playerindex); stale rows (key // 40 != team)
    skipped. Duplicate rows of one player are kept once (rgQY can repeat a player)."""
    t = fs.db.table("rgQY")
    names = list(RGQY.items())
    out, seen = [], set()
    for i in range(t.cur_records):
        if t.get(i, RGQY["team"]) != club or t.get(i, RGQY["key"]) // 40 != club:
            continue
        row = {n: t.get(i, c) for n, c in names}
        if row["playerindex"] in seen:
            continue
        seen.add(row["playerindex"])
        out.append(row)
    return out


def member(fs: FranchiseSave, p: Player, slot: int, buy: dict[int, int]) -> dict:
    rec = fs.rec_bytes(p, original=True)
    xf = []
    if len(rec) >= 0x2F4:
        for k in range(3):
            v = struct.unpack_from("<I", rec, 0x2E8 + 4 * k)[0]
            if v != 0xFFFFFFFF:
                xf.append(v)
    return {"pid": p.pid, "rec": p.rec, "name": p.name, "type": type_index(rec[0x1AC], rec[0x1DF]),
            "pos": struct.unpack_from("b", rec, 0x1AD)[0], "pos2": struct.unpack_from("b", rec, 0x1AE)[0],
            "slot": slot, "adapt": max(1, min(10, rec[0x19E])),
            "style": max(0, min(232, struct.unpack_from("<h", rec, 0x118)[0])), "xf": xf, "A": buy.get(p.pid, -1),
            "ovr": rec[0x1C3]}


def lines(fs: FranchiseSave, club: int) -> list[tuple[str, int, int, list[dict]]]:
    """[(label F1..F4 / D1..D3, unit 0 F / 1 D, line index, members)] as the game has them set now."""
    by = {p.pid: p for p in fs.players}
    rows = [r for r in roster_rows(fs, club) if r["playerindex"] in by]
    buy = buyins(fs)
    out = []
    for n in range(1, 5):
        ms = [member(fs, by[r["playerindex"]], sl, buy) for k, sl in FSLOTS for r in rows if r.get(f"l{n}{k}") == 1]
        out.append((f"F{n}", 0, n - 1, ms))
    for n in range(1, 4):
        ms = [member(fs, by[r["playerindex"]], sl, buy) for k, sl in DSLOTS for r in rows if r.get(f"l{n}{k}") == 1]
        out.append((f"D{n}", 1, n - 1, ms))
    return out


def club_lines(fs: FranchiseSave, club: int) -> list[dict]:
    """[{line, unit, chem (-1 = a slot empty), boost, members [... R, P, fit, S, X, c]}] for the club's current lines,
    cached per club."""
    cache = fs.__dict__.setdefault("_club_lines", {})
    if club in cache:
        return cache[club]
    csid = coach_style(fs, club)
    out = []
    for lab, unit, line, ms in lines(fs, club):
        chem, det = unit_chem(ms, unit, line, csid)
        out.append({"line": lab, "unit": unit, "index": line, "chem": chem,
                    "boost": impact(chem) if chem >= 0 else None, "members": det})
    cache[club] = out
    return out


def weakest(members: list[dict]) -> dict | None:
    """The member who adds the least to his unit."""
    return min(members, key=lambda m: (m["c"], m["ovr"])) if members else None


def part_words(m: dict) -> str:
    """Which part holds a member back, in words (the weakest of personality match, position fit, scheme fit)."""
    parts = [("PERSONALITY MATCH", m["R"]), ("POSITION FIT", m["P"]), ("SCHEME FIT", m["S"])]
    n, v = min(parts, key=lambda x: x[1])
    return f"{n} {v}"


# ------------------------------------------------------------------------------------------------ PP / PK units
# Port of the game's code (CODE; PP 0x03C76C60, PK 0x03C771E0, member
# term 0x03C8E380 with unit type 2 / 3): the same four parts, PP weights 25 / 10 /
# 25 / 40 (X-Factor synergy most), slot factor 20 x 5; PK 25 each, factor 25 x 4. The player uses entry 0 of his
# style's template, the head coach the entry of the unit; P also takes the secondary line position (+0x1AE).
SL = {"c": 0, "lw": 1, "rw": 2, "ld": 3, "rd": 4}
UNITS = ([(f"PP{n}", "pp", n - 1, [(f"pp_{n}{k}", SL[k]) for k in ("c", "lw", "rw", "ld", "rd")]) for n in (1, 2)] +
         [(f"PK{n}", "pk", n - 1, [(f"pk4_{n}{k}", SL[k]) for k in ("c", "lw", "ld", "rd")]) for n in (1, 2, 3)])


def _pp_entry(sid, e):
    base = _template(T83, 3, sid)
    a = max(0, min(10, T83[base][e]))
    b = max(0, min(3, T83[base + 1][e]))
    c = max(0, min(4, T83[base + 2][e]))
    return {"o": max(0, min(2, T20[12][a])), "i": max(0, min(4, T20[13][a])), "b": b, "c": c}


def _pk_entry(sid, e):
    base = _template(T84, 2, sid)
    return {"o": max(0, min(3, T84[base][e])), "i": max(0, min(4, T84[base + 1][e]))}


def fit_pp(adapt, psid, csid, unit):
    """0x03C78E10: player entry 0, coach entry = PP unit (0/1)"""
    p, c = _pp_entry(psid, 0), _pp_entry(csid, unit)
    d1 = _adj(T37[112 + p["o"] + 3 * p["i"]][c["o"]], adapt)
    d2 = _adj(T37[128 + p["b"] + 4 * p["c"]][c["b"]], adapt)
    return (d1 + d2) // 2


def fit_pk(adapt, psid, csid, unit):
    """0x03C78610: one dimension; player entry 0, coach entry = PK unit (0-2)"""
    p, c = _pk_entry(psid, 0), _pk_entry(csid, unit)
    return _adj(T37[149 + p["o"] + 3 * p["i"]][c["o"]], adapt)


def st_unit_chem(members: list[dict], kind: str, unit: int, csid: int, need: int) -> tuple[int, list[dict]]:
    """members: member() dicts; kind 'pp' / 'pk'; unit = index within the kind (the coach's entry).
    -> (chemistry 0-99 or -1 when a slot is empty, members with R / P / fit / S / X / c)."""
    pp = kind == "pp"
    base = 41 if pp else 64
    xs = _xf_scores(members, 2 if pp else 3)
    total, rows = 0, []
    for i, m in enumerate(members):
        mates = [o["type"] for j, o in enumerate(members) if j != i and o["type"] < 10]
        R = 0 if m["type"] >= 10 else sum(T82[base + m["type"]][t] for t in mates) // max(1, len(mates))
        slot = m["slot"]
        prow, srow = (51, 98) if pp else (74, 103)
        sec = m["pos2"] if m["pos2"] >= 0 else 0
        P = max(T82[prow + max(0, min(4, m["pos"]))][slot], T82[srow + max(0, min(4, sec))][slot])
        fit = (fit_pp if pp else fit_pk)(m["adapt"], m["style"], csid, unit)
        S = interp(T82[base + 15], T82[base + 16], max(0, min(100, fit)))
        X = xs[i][1]
        s2 = slot if pp else slot - (slot > 1)
        W = T82[base + 18 + s2]
        f = T82[base + 17][s2]
        raw = W[0] * R // 100 + W[1] * P // 100 + W[2] * S // 100 + W[3] * X // 100
        c = max(0, min(99, raw * f // 100)) if len(members) >= need else 0
        rows.append(dict(m, R=R, P=P, fit=fit, S=S, X=X, xrole=xs[i][0], c=c, raw=raw * f // 100))
        total += c
    chem = max(0, min(99, total)) if len(members) >= need else -1
    return chem, rows


def units(fs: FranchiseSave, club: int) -> list[tuple[str, str, int, int, list[dict]]]:
    """[(label PP1 / PP2 / PK1-3, kind, unit index, slots, members)] as the game has them set now."""
    by = {p.pid: p for p in fs.players}
    rows = [r for r in roster_rows(fs, club) if r["playerindex"] in by]
    buy = buyins(fs)
    out = []
    for lab, kind, u, slots in UNITS:
        ms = [member(fs, by[r["playerindex"]], sl, buy) for fld, sl in slots for r in rows if r.get(fld) == 1]
        out.append((lab, kind, u, len(slots), ms))
    return out


def club_units(fs: FranchiseSave, club: int) -> list[dict]:
    """[{unit, kind, chem (-1 = a slot empty), boost, capped (synergy above 99 wasted), members}], cached per club."""
    cache = fs.__dict__.setdefault("_club_units", {})
    if club in cache:
        return cache[club]
    csid = coach_style(fs, club)
    out = []
    for lab, kind, u, need, ms in units(fs, club):
        chem, det = st_unit_chem(ms, kind, u, csid, need)
        out.append({"unit": lab, "kind": kind, "index": u, "chem": chem,
                    "boost": impact(chem) if chem >= 0 else None,
                    "capped": chem >= 0 and sum(m["raw"] for m in det) > 99, "members": det})
    cache[club] = out
    return out


# ------------------------------------------------------------------------------------------------ best single changes
def _change(unit, before, after, net, kind, who_in=None, who_out=None, other=None):
    return {"unit": unit, "before": before, "after": after, "gain": after - before, "net": net, "kind": kind,
            "in": who_in, "out": who_out, "other": other}


def suggest_lines(fs: FranchiseSave, club: int, top: int = 3) -> list[dict]:
    """Best single changes per even-strength unit: any club skater of the unit's kind into one slot
    (when he plays on another unit, both are re-scored and the net counts both), or a buy-in for one member (style
    id := the head coach's, line := this line, as an accepted tactics talk writes). Best first per unit."""
    csid = coach_style(fs, club)
    by = {p.pid: p for p in fs.players}
    buy = buyins(fs)
    L = lines(fs, club)
    base = [unit_chem(ms, u, ln, csid)[0] for _, u, ln, ms in L]
    where = {m["pid"]: (i, k) for i, (_, _, _, ms) in enumerate(L) for k, m in enumerate(ms)}
    pool = [r["playerindex"] for r in roster_rows(fs, club) if r["playerindex"] in by
            and fs.rec_bytes(by[r["playerindex"]], original=True)[0x1AC] != 4]
    out = []
    for i, (lab, u, ln, ms) in enumerate(L):
        if len(ms) < (3 if u == 0 else 2):
            continue
        cand = []
        for k, m in enumerate(ms):
            b = dict(m, style=csid, A=ln)
            v = unit_chem(ms[:k] + [b] + ms[k + 1:], u, ln, csid)[0]
            cand.append(_change(lab, base[i], v, v - base[i], "buyin", who_out=m["rec"]))
            for q in pool:
                qr = fs.rec_bytes(by[q], original=True)
                if q == m["pid"] or (qr[0x1AC] == 3) != (u == 1):
                    continue
                nq = member(fs, by[q], m["slot"], buy)
                v = unit_chem(ms[:k] + [nq] + ms[k + 1:], u, ln, csid)[0]
                d2, other = 0, None
                if q in where:
                    j, kk = where[q]
                    if j == i:
                        continue
                    lab2, u2, ln2, ms2 = L[j]
                    nm = member(fs, by[m["pid"]], ms2[kk]["slot"], buy)
                    v2 = unit_chem(ms2[:kk] + [nm] + ms2[kk + 1:], u2, ln2, csid)[0]
                    d2, other = v2 - base[j], {"unit": lab2, "before": base[j], "after": v2}
                cand.append(_change(lab, base[i], v, v - base[i] + d2, "swap" if other else "in", nq["rec"], m["rec"],
                                    other))
        cand.sort(key=lambda c: (-c["net"], -c["gain"]))
        out += cand[:top]
    return out


def suggest_units(fs: FranchiseSave, club: int, top: int = 3) -> list[dict]:
    """Best single changes per PP / PK unit: any dressed club skater into one slot (PK: forwards
    at forward slots, D at D slots; a skater on another unit of the same kind is swapped and both re-scored), or a
    buy-in for one member (style := the head coach's). Best first per unit."""
    csid = coach_style(fs, club)
    by = {p.pid: p for p in fs.players}
    buy = buyins(fs)
    L = units(fs, club)
    base = [st_unit_chem(ms, k, u, csid, need)[0] for _, k, u, need, ms in L]
    pool = [r["playerindex"] for r in roster_rows(fs, club) if r["playerindex"] in by
            and fs.rec_bytes(by[r["playerindex"]], original=True)[0x1AC] != 4 and r.get("rosterstatus") == 1]
    out = []
    for i, (lab, kind, u, need, ms) in enumerate(L):
        if len(ms) < need:
            continue
        where = {m["pid"]: (j, k) for j, (_, k2, _, _, ms2) in enumerate(L) if k2 == kind for k, m in enumerate(ms2)}
        cand = []
        for k, m in enumerate(ms):
            b = dict(m, style=csid)
            v = st_unit_chem(ms[:k] + [b] + ms[k + 1:], kind, u, csid, need)[0]
            cand.append(_change(lab, base[i], v, v - base[i], "buyin", who_out=m["rec"]))
            for q in pool:
                if q == m["pid"] or any(o["pid"] == q for o in ms):
                    continue
                if kind == "pk" and (fs.rec_bytes(by[q], original=True)[0x1AC] == 3) != (m["slot"] >= 3):
                    continue
                nq = member(fs, by[q], m["slot"], buy)
                v = st_unit_chem(ms[:k] + [nq] + ms[k + 1:], kind, u, csid, need)[0]
                d2, other = 0, None
                if q in where:
                    j, kk = where[q]
                    lab2, k2, u2, need2, ms2 = L[j]
                    nm = member(fs, by[m["pid"]], ms2[kk]["slot"], buy)
                    v2 = st_unit_chem(ms2[:kk] + [nm] + ms2[kk + 1:], k2, u2, csid, need2)[0]
                    d2, other = v2 - base[j], {"unit": lab2, "before": base[j], "after": v2}
                cand.append(_change(lab, base[i], v, v - base[i] + d2, "swap" if other else "in", nq["rec"], m["rec"],
                                    other))
        cand.sort(key=lambda c: (-c["net"], -c["gain"]))
        out += cand[:top]
    return out
