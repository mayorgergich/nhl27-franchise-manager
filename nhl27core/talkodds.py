"""Strategy ("tactics") talk accept odds per player (advice only, never writes).
The decision trees are exact kernel DATA in data/talk_trees.json.

talk_odds(fs, club_row, phase=None, clubfit=None, nobuy=False) -> [one dict per player of the club], in save order:
  pid, name, pos, line (label: "F2", "D1", "- (shown as F1)" for a player on no dressed line), buyin
  (None or {A, B, C} record values), leader ("C"/"A" or None),
  inputs  keys (status in brackets):
    S267.68 age [C+V]; S267.74 indiv. morale = int8 +0x18D [C+V offset, C use]; S267.76 overall morale = int8 +0x18B [C+V];
    S267.84 potential tier = byte +0x1D5 [C]; S267.97 scheme fit = chemistry.fit_f/fit_d on the player's current line
    (100 after a buy-in; goalies 0; None when the player is in no rgQY row) [C]; S267.173 role = asks.role_grade on the pre-review ratings [C];
    S267.223 on my club (always 1) [C+V]; S227.0 context from the phase [C]; S267.178 contract query
    (0, CODE-partial); S267.62/63/64 "F/D/G"; S267.228-230 leader; S267.232-235 pairA (buy-in line); S362.180 club fit
    (None unless clubfit given; not stored in the save, OPEN)
  options [{node, opt, label, gate, accept, offered}]: node 2 opt 0 = the opener ("Scheme Fit"); node 21 opt 0-2 = "adapt to
    <teammate>" (gate needs S228.518-520, not mapped: offered None); opt 3-6 / 7-9 = buy-in for line 1-4 (pair A / B),
    10 PP, 11 PK, 12-17 the second record group. gate is a text ("offered", "blocked(code)", "needs S..");
    offered is True / False / None (unknown). accept is a percent (int), None (no reply tree), the two branches
    {"S362.180>=65": hi, "S362.180<65": lo} while S362.180 is unknown, or "needs Sxxx.y" when another input is missing.
  Extra convenience keys: morale, fit, tier, role, age, group ("F"/"D"/"G"), phase, bought_in (line index 0-3 or None).
Phase: league phase 1-11 (arg, or estimated from the date and the schedule); S227.0 follows
(1 -> 0, 2 -> 1 assumed, 3-4 -> 3, 5 -> 4, 6+ -> 6). Clubs are identified by sbGR row, never by abbreviation."""
from __future__ import annotations

import datetime
import json
import re
import struct
from pathlib import Path

from . import gamedata, asks as A
from . import chemistry as CH
from . import fog
from . import roster as RO
from . import ratings as R
from . import runtimedb as RD
from .franchise import FranchiseSave, _B_ORDER, _G_LAY13, _LAY9

_D = gamedata.load("talk_trees.json")
OPTIONS = _D["options"]
OPS = {0: lambda a, b: a == b, -1: lambda a, b: a == b, 1: lambda a, b: a >= b, 2: lambda a, b: a > b,
       3: lambda a, b: a <= b, 4: lambda a, b: a < b, 5: lambda a, b: a != b}
T365 = {int(k): v for k, v in _D["T365"].items()}
T366 = {int(k): v for k, v in _D["T366"].items()}
BRANCHES = ((80, "S362.180>=65"), (40, "S362.180<65"))
SCHEME_FIT_TRACKING = 25
X_A, X_B, X_G = 0x1D6, 0x241, 0x236                  # in-season rating modifiers (live - X = the ratings before the review)


class Missing(Exception):
    pass


def walk(G, grp, vals, limit=40):
    """Walk a reply (T365) or gate (T366) tree: ('roll', percent, {...}), ('say', line), ('gate', code, arg), ('code', ..)."""
    node = 0
    for _ in range(limit):
        rs = [r for r in G.get(grp, []) if r[0] == node]
        if not rs:
            return ("end", node)
        n, kind, i, op1, op2, v1, v2, comb, cf, ct, af, at, chance = rs[0]
        if (kind, i) == (102, 1):
            return ("roll", chance, {"yes": at, "no": af})
        v = vals.get((kind, i))
        if v is None:
            raise Missing(f"S{kind}.{i}")
        ok = OPS[op1](v, v1)
        if comb != -1 and op2 != -1:
            if comb == 6:
                ok = ok and OPS[op2](v, v2)
            elif comb == 8:                       # conversation memory (days since the last answer), not in the save
                if ok:
                    raise Missing("days-since(S189.0)")
            else:
                raise Missing(f"comb{comb}")
        code, arg = (ct, at) if ok else (cf, af)
        if code in (1, 2):
            node = arg
        elif code == 21:
            return ("say", arg)
        elif code in (5, 7):
            return ("gate", code, arg)
        else:
            return ("code", code, arg)
    return ("loop",)


def s227_0(ph: int) -> int:
    """0x03F10D50 case 0: league phase -> engine context (CODE)."""
    if ph == 1:
        return 0
    if ph == 2:
        return 1
    if ph in (3, 4):
        return 3
    return 4 if ph == 5 else 6


def estimate_phase(fs: FranchiseSave) -> int:
    """Phase 1-6 from the date and the schedule (yvnq rounds, HUMb task 2 start = season year)."""
    today = RO.today(fs)
    db = fs.db
    y, h = db.table("yvnq"), db.table("HUMb")
    ys = [(y.get(i, "pLKJ"), y.get(i, "iwsK"), y.get(i, "XpWK")) for i in range(y.cur_records) if y.get(i, "jjMx") == 0]
    h2 = next((h.get(i, "ZhHv") for i in range(h.cur_records) if h.get(i, "zXpZ") == 2 and h.get(i, "IjBZ") == 0), None)
    epoch = datetime.date(1900, 1, 1)
    sy = (epoch + datetime.timedelta(days=h2)).year if h2 is not None else today.year

    def gd(m, d):
        return datetime.date(sy + (0 if m >= 8 else 1), m + 1, d + 1)
    reg = [gd(m, d) for m, d, x in ys if x == 0]
    po = [gd(m, d) for m, d, x in ys if x in (4, 5, 6, 7)]
    if today < datetime.date(sy, 9, 17):
        return 1
    if reg and today < min(reg):
        return 2
    if reg and today <= max(reg):
        return 3
    if po and today <= max(po):
        return 5
    return 6


def _s8(b):
    return b - 256 if b > 127 else b


def role(fs: FranchiseSave, p) -> int:
    """S267.173 role 0-24: asks.role_grade on the ratings
    BEFORE the review = live rating minus the X modifier (+0x1D6.., +0x241 skaters B, +0x236 goalies), unclamped."""
    cache = fs.__dict__.setdefault("_talk_role", {})
    if p.rec in cache:
        return cache[p.rec]
    rec = fs.rec_bytes(p, original=True)
    att = fs.get_ratings(p, True)
    x = {k: _s8(rec[X_A + i]) for i, k in enumerate(_LAY9) if k and k != "FLFh"}
    if p.kind == "skater":
        x.update({k: _s8(rec[X_B + i]) for i, k in enumerate(_B_ORDER)})
    else:
        x.update({k: _s8(rec[X_G + i]) for i, k in enumerate(_G_LAY13) if k})
    att = {k: v - x.get(k, 0) for k, v in att.items()}
    pos = rec[0x1AC]
    posg = 2 if pos == 4 else 1 if pos == 3 else 0
    try:
        res = R.compute(p.kind, p.ptype, att)
        prm = R.PARAMS[p.ptype]["overall"] if p.kind == "skater" else R.GOALIE["overall"]
        worth = min(999, sum(res["raw"][c] * prm[c] for c in res["raw"]) // 100)
        out = A.role_grade(posg, worth, A.kljp(fs), res if p.kind == "skater" and posg == 0 else None, att)
    except (KeyError, TypeError):
        out = None
    cache[p.rec] = out
    return out


def _pair_records(fs: FranchiseSave) -> dict[int, dict]:
    out = {}
    for w in RD.records(fs):
        t, _, key = RD.header(w[0])
        if t == SCHEME_FIT_TRACKING:
            out[key] = {"A": RD.field(w, 5202) if RD.field(w, 5901) else None,
                        "B": RD.field(w, 5402) if RD.field(w, 5701) else None,
                        "C": RD.field(w, 5601) if RD.field(w, 5801) else None}
    return out


def _leaders(fs: FranchiseSave, club: int) -> dict[int, str]:
    t = fs.db.table("rgQY")
    out = {}
    for i in range(t.cur_records):
        if t.get(i, "BSXd") == club and t.get(i, "lcCm") != 0:
            out[t.get(i, "TWSX") - 1] = {1: "C", 2: "A"}.get(t.get(i, "lcCm"), "?")
    return out


def _line_map(fs: FranchiseSave, club: int) -> dict[int, tuple[str, int]]:
    return {m["pid"]: ("F" if unit == 0 else "D", line) for _, unit, line, ms in CH.lines(fs, club) for m in ms}


def _fit(fs, p, rec, csid, lm, rows_pids, buy, nobuy):
    """(fit, line label): players of the club's rgQY rows, goalies excluded."""
    if p.pid not in rows_pids or rec[0x1AC] == 4 or len(rec) < 0x2A0:
        return None, None
    m = CH.member(fs, p, 0, buy)
    unit, line = lm.get(p.pid, ("D" if rec[0x1AC] == 3 else "F", 0))
    a = -1 if nobuy else m["A"]
    if unit == "F":
        v = CH.fit_f(m["adapt"], m["style"], a if 0 <= a <= 3 else 0, csid, min(line, 3))
    else:
        v = CH.fit_d(m["adapt"], m["style"], a if 0 <= a <= 2 else 0, csid, min(line, 2))
    return v, (f"{unit}{line + 1}" if p.pid in lm else f"- (shown as {unit}1)")


def player_stats(fs: FranchiseSave, club_row: int, phase: int | None = None, clubfit: int | None = None,
                 nobuy: bool = False) -> list[dict]:
    """The talk inputs of every player of the club, in save order: {p, rec, pid, sv (stat key -> value), inputs, ...}.
    Shared by talk_odds and nhl27core.convos (the other conversations)."""
    ph = phase or estimate_phase(fs)
    ctx0 = s227_0(ph)
    try:
        ownermode = int(fog.settings(fs).get(278, 0) == 1)
    except Exception:                                             # a missing settings run is tolerated
        ownermode = None
    on = RO.today(fs)
    pairs = _pair_records(fs)
    leaders = _leaders(fs, club_row)
    csid = CH.coach_style(fs, club_row)
    buy = CH.buyins(fs)
    lm = _line_map(fs, club_row)
    rows_pids = {r["playerindex"] for r in CH.roster_rows(fs, club_row)}
    out = []
    for p in fs.players:
        r = fs.rec_bytes(p, original=True)
        if struct.unpack_from("<h", r, 0x11A)[0] != club_row:
            continue
        pid = struct.unpack_from("<H", r, 0x8C)[0]
        try:
            b = datetime.date(1900 + r[0x135], r[0x133] + 1, r[0x132] + 1)
            age = on.year - b.year - ((on.month, on.day) < (b.month, b.day))
        except ValueError:
            age = None
        grp = r[0x1AC]
        sb = lambda o: struct.unpack_from("<b", r, o)[0]
        fit, line = _fit(fs, p, r, csid, lm, rows_pids, buy, nobuy)
        sv = {(267, 68): age, (267, 74): sb(0x18D), (267, 76): sb(0x18B), (267, 84): r[0x1D5], (267, 223): 1,
              (267, 178): 0, (227, 0): ctx0, (189, 0): -1, (418, 0): -1}
        if fit is not None:
            sv[(267, 97)] = fit
        elif grp == 4:
            sv[(267, 97)] = 0                                    # goalies: no fit model
        rl = role(fs, p)
        if rl is not None:
            sv[(267, 173)] = rl
        for k, g in ((62, grp < 3), (63, grp == 3), (64, grp == 4)):
            sv[(267, k)] = int(g)
        ld = leaders.get(pid)
        for k in (228, 229, 230):
            sv[(267, k)] = 1 if ld else 0
        k = pairs.get(pid)
        pa = pb = pc = None
        if k and not nobuy:
            pa, pb, pc = k["A"], k["B"], k["C"]
        for kk in range(232, 236):
            sv[(267, kk)] = int(pa is not None and pa == kk - 232)
        sv[(267, 242)] = int(pa is not None)
        for kk in (237, 238, 239):
            sv[(267, kk)] = int(pb is not None and pb == kk - 237)
        sv[(267, 243)] = int(pb is not None)
        for kk in (240, 241):
            sv[(267, kk)] = int(pc is not None and pc == kk - 240)
        sv[(267, 244)] = int(pc is not None)
        if ownermode is not None:
            sv[(227, 521)] = ownermode
        if clubfit is not None:
            sv[(362, 180)] = clubfit
        inputs = {"S267.68 age": sv[(267, 68)], "S267.74 indiv. morale": sv[(267, 74)],
                  "S267.76 overall morale": sv[(267, 76)], "S267.84 potential tier": sv[(267, 84)],
                  "S267.97 scheme fit": sv.get((267, 97)), "S267.173 role": sv.get((267, 173)),
                  "S267.223 on my club": 1, "S227.0 context": ctx0, "S267.178 contract query": 0,
                  "S267.62/63/64 F/D/G": "%d/%d/%d" % (sv[(267, 62)], sv[(267, 63)], sv[(267, 64)]),
                  "S267.228-230 leader": ld or 0, "S267.232-235 pairA": pa, "S362.180 club fit": clubfit}
        out.append({"p": p, "rec": r, "pid": pid, "sv": sv, "inputs": inputs, "buyin": k, "leader": ld, "line": line,
                    "age": age, "grp": grp, "phase": ph, "pa": pa})
    return out


def talk_odds(fs: FranchiseSave, club_row: int, phase: int | None = None, clubfit: int | None = None,
              nobuy: bool = False) -> list[dict]:
    """See the module docstring. club_row = sbGR row of the club (NHL 0-31)."""
    out = []
    for x in player_stats(fs, club_row, phase, clubfit, nobuy):
        p, pid, sv, inputs, k, ld, line = x["p"], x["pid"], x["sv"], x["inputs"], x["buyin"], x["leader"], x["line"]
        age, grp, ph, pa = x["age"], x["grp"], x["phase"], x["pa"]
        opts = []
        for o in OPTIONS:
            row = {"node": o["node"], "opt": o["opt"], "label": o["label"]}
            g3 = o["gate3"]
            try:
                g = walk(T366, g3, sv) if g3 not in (None, -1) else ("gate", 7, 0)
                row["gate"] = "offered" if g[1] == 7 else f"blocked({g[2]})"
                row["offered"] = g[1] == 7
            except Missing as e:
                row["gate"], row["offered"] = "needs " + str(e), None
            try:
                w = walk(T365, o["reply"], sv) if o["reply"] and o["reply"] > 0 else None
                row["accept"] = None if w is None else (w[1] if w[0] == "roll" else list(w))
            except Missing as e:
                if str(e) == "S362.180":
                    row["accept"] = {}
                    for cf, nm in BRANCHES:
                        sv[(362, 180)] = cf
                        try:
                            row["accept"][nm] = walk(T365, o["reply"], sv)[1]
                        except Missing as e2:
                            row["accept"] = "needs " + str(e2)
                            break
                    sv.pop((362, 180), None)
                else:
                    row["accept"] = "needs " + str(e)
            opts.append(row)
        out.append({"pid": pid, "name": p.name, "pos": p.pos, "inputs": inputs, "options": opts, "buyin": k,
                    "leader": ld, "line": line, "morale": sv[(267, 74)], "fit": sv.get((267, 97)),
                    "tier": sv[(267, 84)], "role": sv.get((267, 173)), "age": age,
                    "group": "F" if grp < 3 else "D" if grp == 3 else "G", "phase": ph, "bought_in": pa})
    return out
