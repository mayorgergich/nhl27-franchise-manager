"""nhl27core.awards: live award races + the stored award winners (the game's formulas, verified 13/13 against the
stored winners).

  races(fs, award=None, top=10, rookies_from=None) -> {award: [row, ...]}
  winners(fs) -> [dict, ...]                                                  the stored IALy rows, readable keys

Season stats: save chunk 0x1F5B3F0C (52-byte skater / 48-byte goalie records, found by scanning for a plausible year).
Names of the TDB fields come from data/tdb-meta-names.tsv; a stored integer + the field's rangelow = the real value.
"""
from __future__ import annotations

import datetime
import json
import struct
from pathlib import Path
from . import gamedata

STATS_CHUNK = 0x1F5B3F0C
SEASON_GAMES = 84      # league rule 0x2A (franchise default)
AWARDS = ["art_ross", "rocket_richard", "hart", "ted_lindsay", "norris", "lady_byng", "calder", "vezina",
          "selke", "masterton", "conn_smythe", "jennings", "presidents"]
IDS = dict(art_ross=34, rocket_richard=46, hart=35, ted_lindsay=45, norris=36, lady_byng=37, calder=38, vezina=40,
           selke=44, masterton=42, conn_smythe=39, jennings=41, presidents=1)
# AHL awards (ids 47-56, clubs 36-63): 47, 48, 49, 51, 52, 54, 55
# reproduced; 50 = the rookie (not matched), 53 = the playoffs' best player, 56 = goalies of the best-defence AHL club.
AHL_IDS = {47: "ahl_points", 48: "ahl_mvp", 49: "ahl_goals", 50: "ahl_rookie", 51: "ahl_defenseman",
           52: "ahl_goalie", 53: "ahl_playoff_mvp", 54: "ahl_sportsmanship", 55: "ahl_masterton",
           56: "ahl_goaltending"}
# id 43 is the only gap between 34 and 46: the Jack Adams (its row holds a coach: playerid is a coach id, not a player id).
# Ids 0 and 8-19 (club rows: divisions, conferences, Stanley Cup, AHL club trophies) are not named: award None.
AWARD_NAMES = {**{v: k for k, v in IDS.items()}, 43: "jack_adams", **AHL_IDS}

_META: dict = {}

# save offset -> (name, in-memory offset, size); size 2 = signed u16, 1 = byte (the in-memory offset is documentation)
SK = [(0x0C, 'a', 0x00, 2), (0x0E, 'x0e', 0xE0, 2), (0x10, 'fo', 0xE4, 2), (0x12, 'fow', 0xE8, 2),
      (0x14, 'x14', 0xEC, 2), (0x16, 'g', 0x18, 2), (0x18, 'x18', 0xF0, 2), (0x1A, 'pim', 0x20, 2),
      (0x1C, 'pm', 0xF8, 2), (0x1E, 'pts', None, 2), (0x20, 'x20', 0x104, 2), (0x22, 'x22', 0x108, 2),
      (0x24, 'sog', 0x114, 2), (0x26, 'x26', 0x28, 2), (0x28, 'b28', 0x08, 1), (0x29, 'gp', 0x14, 1),
      (0x2A, 'b2a', 0x0C, 1), (0x2B, 'b2b', 0x10, 1), (0x2C, 'b2c', 0x1C, 1), (0x2D, 'b2d', 0xFC, 1),
      (0x2E, 'b2e', 0x100, 1), (0x2F, 'b2f', 0x10C, 1), (0x30, 'b30', 0x110, 1), (0x31, 'b31', 0x24, 1),
      (0x32, 'b32', 0x118, 1)]
GK = [(0x0C, 'g0c', 0x00, 2), (0x0E, 'gp', 0x13C, 2), (0x10, 'g10', 0x18, 2), (0x12, 'ga', 0x144, 2),
      (0x14, 'g14', 0x150, 2), (0x16, 'w1', 0x154, 2), (0x18, 'pim', 0x20, 2), (0x1C, 'g1c', 0x158, 2),
      (0x1E, 'g1e', 0x15C, 2), (0x20, 'g20', 0x160, 2), (0x22, 'w2', 0x164, 2), (0x24, 'sa', 0x168, 2),
      (0x26, 'g26', 0x08, 1), (0x27, 'gp14', 0x14, 1), (0x28, 'g28', 0x140, 1), (0x29, 'g29', 0x1C, 1),
      (0x2A, 'g2a', 0x14C, 1), (0x2B, 'g2b', 0x16C, 1), (0x2C, 'g2c', 0x24, 1), (0x2D, 'g2d', 0x170, 1),
      (0x2E, 'w3', 0x174, 1)]


# ---------------------------------------------------------------------------------------------- TDB rows
def _meta() -> dict:
    if not _META:
        for table, fields in gamedata.load("field_names.json").items():
            _META.update({(table, f): (name, low) for f, (name, low) in fields.items()})
    return _META


def rows(db, code: str) -> list[dict]:
    """Every row of a table as {meta field name: value}; integers are stored + rangelow."""
    t = db.table(code)
    meta = _meta()
    out = []
    for i in range(t.cur_records):
        d = {}
        for x in t.fields:
            name, lo = meta.get((code, x["name"]), (x["name"], 0))
            v = t.get(i, x)
            if isinstance(v, int):
                v += lo
            d[name] = v
        out.append(d)
    return out


def standings(db) -> dict:
    """Regular-season records per club from the schedule (yvnq) and game results (kPYO)."""
    sch = {r["index"]: r for r in rows(db, "yvnq")}
    gs = {r["index"]: r for r in rows(db, "kPYO")}
    T = {}

    def t(x):
        return T.setdefault(x, dict(gp=0, w=0, l=0, otl=0, sol=0, rw=0, row=0, gf=0, ga=0, pts=0, so_w=0, ot_w=0))
    for i, g in sch.items():
        if g["league"] != 0 or g["round"] != 0 or i not in gs:
            continue
        s = gs[i]
        if g["status"] == 0 and s["scorehome"] == 0 and s["scoreaway"] == 0:
            continue
        h, a = g["home"], g["away"]
        hs, as_ = s["scorehome"], s["scoreaway"]
        so, ot = s["shootout"], s["otgame"]
        for me, mf, ma in ((h, hs, as_), (a, as_, hs)):
            r = t(me)
            r["gp"] += 1
            r["gf"] += mf
            r["ga"] += ma
        win, lose = (h, a) if hs > as_ else (a, h)
        W, L = t(win), t(lose)
        W["w"] += 1
        W["pts"] += 2
        if so:
            W["so_w"] += 1
            L["sol"] += 1
            L["pts"] += 1
        elif ot:
            W["ot_w"] += 1
            W["row"] += 1
            L["otl"] += 1
            L["pts"] += 1
        else:
            W["rw"] += 1
            W["row"] += 1
            L["l"] += 1
    return T


# ---------------------------------------------------------------------------------------------- stats chunk
def _runs(c: bytes):
    def ok(o, st):
        return o + st <= len(c) and 2000 <= struct.unpack_from("<H", c, o + 4)[0] <= 2040
    o = 0
    out = []
    while o < len(c):
        for st in (52, 48):
            n = 0
            p = o
            while ok(p, st):
                n += 1
                p += st
            if n >= 3:
                out.append((o, st, n))
                o = p
                break
        else:
            o += 1
    return out


def _parse(fs):
    """-> ({(pid, year, type): [club record dicts]} skaters, same for goalies)"""
    c = bytes(next(c for c in fs.chunks if c["id"] == STATS_CHUNK)["body"])
    sk, gk = {}, {}
    for o, st, n in _runs(c):
        if st == 52 and n > 100:
            out = sk
        elif st == 48 and n > 100:
            out = gk
        else:
            continue
        for i in range(n):
            r = c[o + i * st:o + i * st + st]
            pid, club, yr, ty = struct.unpack_from("<HHHB", r, 0)
            d = dict(pid=pid, club=club, year=yr, type=ty, toi=struct.unpack_from("<I", r, 8)[0])
            for off, name, _mem, sz in (SK if st == 52 else GK):
                d[name] = struct.unpack_from("<h" if sz == 2 else "<B", r, off)[0]
            out.setdefault((pid, yr, ty), []).append(d)
    return sk, gk


def _total(recs):
    rs = [r for r in recs if r["club"] < 32]
    if not rs:
        return None
    d = dict(rs[0])
    d["clubs"] = [r["club"] for r in rs]
    for r in rs[1:]:
        for k, v in r.items():
            if k not in ("pid", "club", "year", "type"):
                d[k] += v
    return d


def _players(fs) -> dict:
    out = {}
    for p in fs.players:
        rec = fs.orig_body[p.off:p.off + p.size]
        out[p.pid] = dict(name=p.name, pos=p.pos, team=p.team, born=p.born, rookie=rec[0x172])
    return out


def season_year(fs) -> int:
    """The stats season the races use: the latest year with regular-season stats (2026 = 2026-27)."""
    sk, _ = _parse(fs)
    if not sk:
        raise ValueError("no season stats in this save yet (pre-season)")
    return max(k[1] for k in sk)


# ---------------------------------------------------------------------------------------------- races
def goalie_score(d, frac):
    """GoalieScore 0x037EE670: f * floor((int((2*SV% - 1) * (3 - GAA) * SA) + 4*W) / 10)"""
    if not d["sa"] or not d["toi"]:
        return None, {}
    gaa = d["ga"] * 3600 / d["toi"]
    sv = (d["sa"] - d["ga"]) / d["sa"]
    W = d["w1"] + d["w2"] + d["w3"]
    X = frac * SEASON_GAMES
    gp = d["gp14"]
    f = 1.0 if gp > .6 * X else .9 if gp > .5 * X else .75 if gp > .4 * X else .5 if gp > .35 * X else .25
    v = f * ((int((2 * sv - 1) * (3 - gaa) * d["sa"]) + 4 * W) // 10)
    return v, dict(gp=gp, gaa=round(gaa, 2), sv=round(sv, 4), wins=W, factor=f, shots_against=d["sa"], ga=d["ga"])


def _build(fs, rookies_from=None):
    sk, gk = _parse(fs)
    pl = _players(fs)
    rk = _players(rookies_from) if rookies_from else pl
    if not sk:
        raise ValueError("no season stats in this save yet (pre-season)")
    year = max(k[1] for k in sk)
    db = fs.db
    tm = {r["index"]: r["abbrname"] for r in rows(db, "sbGR")}
    st = standings(db)
    games = sorted(r["gp"] for k, r in st.items() if k < 32 and r["gp"])
    frac = min(1.0, (games[len(games) // 2] if games else 0) / SEASON_GAMES)
    S, G = {}, {}
    for (pid, y, t), v in sk.items():
        if y == year and t == 0:
            d = _total(v)
            if d and d["gp"] > 0 and pid in pl:
                S[pid] = d
    for (pid, y, t), v in gk.items():
        if y == year and t == 0:
            d = _total(v)
            if d and d["gp"] > 0 and pid in pl:
                G[pid] = d
    PO = {}   # playoffs: sum of rounds 1-4 (types 4-7) per player, last club
    for (pid, y, t), v in sk.items():
        if y == year and t in (4, 5, 6, 7):
            for r in v:
                if r["club"] < 32 and pid in pl:
                    o = PO.setdefault(pid, {k: 0 for k in r})
                    o["club"] = r["club"]
                    o["rounds"] = o.get("rounds", 0) + 1
                    for k, x in r.items():
                        if k not in ("pid", "club", "year", "type"):
                            o[k] += x
    return dict(db=db, S=S, G=G, PO=PO, pl=pl, rk=rk, tm=tm, st=st, frac=frac, year=year)


def _champion(B):
    """finalists = clubs with round-4 playoff stats; the champion = the one with more round-4 wins (kPYO/yvnq)"""
    sch = {r["index"]: r for r in rows(B["db"], "yvnq")}
    gs = {r["index"]: r for r in rows(B["db"], "kPYO")}
    wins = {}
    for i, g in sch.items():
        if g["league"] != 0 or g["round"] != 4 or i not in gs:
            continue
        sc = gs[i]
        if sc["scorehome"] == sc["scoreaway"]:
            continue
        w = g["home"] if sc["scorehome"] > sc["scoreaway"] else g["away"]
        wins[w] = wins.get(w, 0) + 1
    return max(wins, key=wins.get) if wins else None


def _age_on(b, y):
    d = datetime.date(y, 10, 1)
    return (d - b).days / 365.25 if b else 99


def _race(B, award):
    S, G, pl, rk, tm = B["S"], B["G"], B["pl"], B["rk"], B["tm"]
    out = []

    def nm(p):
        return pl[p]["name"]

    def add(pid, score, terms, tie=()):
        tie = tie + (pid,)   # equal scores: higher player id first (one observed case, Ted Lindsay; unverified)
        out.append(dict(pid=pid, name=nm(pid), pos=pl[pid]["pos"], club=tm.get((S.get(pid) or G.get(pid) or {}).get("club")),
                        score=score, terms=terms, _tie=tie))

    def hart_terms(pid):
        if pid in S:
            d = S[pid]
            P = d["a"] + d["g"]
            return 2 * P + d["pm"], dict(points=P, plus_minus=d["pm"])
        return goalie_score(G[pid], B["frac"])
    if award == "art_ross":
        for p, d in S.items():
            add(p, d["a"] + d["g"], dict(goals=d["g"], assists=d["a"], gp=d["gp"]), (d["g"], -d["gp"]))
    elif award == "rocket_richard":
        for p, d in S.items():
            add(p, d["g"], dict(points=d["a"] + d["g"]), (d["a"] + d["g"],))
    elif award in ("hart", "ted_lindsay", "calder"):
        for p in list(S) + list(G):
            v, t = hart_terms(p)
            if v is None:
                continue
            if award == "ted_lindsay":
                x = (S.get(p) or G.get(p))["b31"] if p in S else G[p]["g2c"]
                t = dict(t, **{"3x_b31": 3 * x})
                v += 3 * x
            if award == "calder":
                if _age_on(pl[p]["born"], B["year"]) >= 27 or not rk.get(p, {}).get("rookie"):
                    continue
                t = dict(t, age=round(_age_on(pl[p]["born"], B["year"]), 1))
            add(p, v, t)
    elif award == "norris":
        for p, d in S.items():
            if pl[p]["pos"] == "D":
                add(p, d["a"] + d["g"] + d["pm"] / 2, dict(points=d["a"] + d["g"], plus_minus=d["pm"]))
    elif award == "lady_byng":
        for p, d in S.items():
            add(p, d["a"] + d["g"] - d["pim"], dict(points=d["a"] + d["g"], pim=d["pim"]))
    elif award == "vezina":
        for p, d in G.items():
            v, t = goalie_score(d, B["frac"])
            if v is not None:
                add(p, v, t)
    elif award == "selke":
        for p, d in S.items():
            if pl[p]["pos"] in ("C", "LW", "RW"):
                add(p, 3 * d["b30"] + d["fow"] / 2 - d["fo"] / 4 + d["x26"] + d["x0e"],
                    dict(b30_x3=3 * d["b30"], fo_won_half=d["fow"] / 2, fo_taken_quarter=-d["fo"] / 4,
                         x26=d["x26"], x0e=d["x0e"]))
    elif award == "masterton":
        for p, d in S.items():
            add(p, d["x0e"] + d["x14"] + d["x20"], dict(x0e=d["x0e"], x14=d["x14"], x20=d["x20"]))
    elif award == "conn_smythe":
        ch = _champion(B)
        fin = {p for p, d in B["PO"].items() if ch is None or d["club"] == ch}
        for p in fin:
            d = B["PO"][p]
            P = d["a"] + d["g"]
            add(p, 2 * P + d["pm"], dict(playoff_points=P, plus_minus=d["pm"], gp=d["gp"], rounds=d["rounds"]))
    elif award == "jennings":
        ga = {}
        for p, d in G.items():
            ga.setdefault(d["club"], []).append(p)
        best = sorted(((B["st"][c]["ga"], c) for c in ga if c in B["st"]))
        for gaf, c in best[:3]:
            for p in sorted(ga[c], key=lambda p: -G[p]["gp"])[:2]:
                add(p, -gaf, dict(club_ga=gaf, gp=G[p]["gp"]))
    elif award == "presidents":
        for c, r in B["st"].items():
            if c < 32 and r["gp"]:
                out.append(dict(pid=None, name=tm.get(c), pos="", club=tm.get(c), score=r["pts"],
                                terms=dict(gp=r["gp"], row=r["row"], w=r["w"]), _tie=(r["row"], r["w"])))
    out.sort(key=lambda r: (-r["score"],) + tuple(-x for x in r["_tie"]))
    for r in out:
        r.pop("_tie", None)
    return out


def races(fs, award: str | None = None, top: int = 10, rookies_from=None) -> dict:
    """{award: top rows} (rows {pid, name, pos, club, score, terms}). award: one of AWARDS or
    None for all thirteen. rookies_from: another FranchiseSave of the same franchise whose rookie flags still stand
    (the game clears them at rollover); Calder is empty without a flag source after that. ValueError pre-season."""
    if award is not None and award not in AWARDS:
        raise ValueError(f"unknown award {award!r}")
    B = _build(fs, rookies_from)
    res = {aw: _race(B, aw)[:top] for aw in ([award] if award else AWARDS)}
    return json.loads(json.dumps(res, default=str))


# ---------------------------------------------------------------------------------------------- stored winners
def winners(fs) -> list[dict]:
    """The stored winners (table IALy leagueawardstable), one dict per row, in table order. Keys = the meta field names
    (playerartid, team, firstname, lastname, year, awardid, jerseynumber, league, index, playerid; integers are stored +
    rangelow, so playerid / playerartid / jerseynumber -1 = none; year 0 = 2026-27) + "award" (key name of AWARDS or AHL_IDS,
    None for an unknown id; the Presidents' Trophy row is a team: playerid -1) + "player" (first + last)."""
    out = []
    for r in rows(fs.db, "IALy"):
        r["award"] = AWARD_NAMES.get(r["awardid"])
        r["player"] = f"{r['firstname']} {r['lastname']}".strip()
        out.append(r)
    return out
