"""Front office, advice only: contracts, draft history and the draft board (development model v1).

Nothing in this module writes a save.

Draft board model v1 ("peak, then ahead-of-curve", using everything the save holds):
  PEAK  = median overall of prime-age players (25-31) in this save with the same potential tier and position group,
          shifted by the accuracy effect measured the same way (pooled over tiers).
  CURVE = the player's overall minus the median overall of his tier and group at his age (whole league).
  AI    = the AI's draft order, a linear score fitted on the 2027 draft (data/draft_ai_model.json)
          and calibrated with that draft's real picks (nearest neighbours on the score).
"""
from __future__ import annotations

import datetime
import json
import statistics
import struct
from bisect import bisect_left
from dataclasses import dataclass
from pathlib import Path

from . import gamedata, ratings as R
from . import lottery as LT
from . import potential as PT
from . import scouting as RS
from .franchise import GC, SC, FranchiseSave, Player


# ---- player record
CAP_HIT, CAP_UNIT = 0xA0, 5000      # u16 x $5,000 (verified on real contracts)
YEARS = 0x14C                       # contract years left incl. this season (verified)
CLAUSE_TYPE, CLAUSE_TEAMS, CLAUSE_SLOTS = 0x137, 0x141, 10      # per contract year (plausible)
CLAUSE_NAMES = {1: "M-NTC", 2: "M-NMC?", 3: "NTC", 4: "NMC"}
DRAFT_PICK, DRAFT_ROUND, DRAFT_TEAM, DRAFT_YEAR = 0xA4, 0x152, 0x153, 0x154    # verified (u16, u8, sbGR row, -1900)
HEIGHT, HEIGHT_BASE = 0x160, 54     # inches - 54 (plausible)
TIER, ACCURACY = 0x1D5, 0x1D2       # potential tier (0 best) and accuracy (0 most certain)
CEILING = 0x1CF                     # stored potential ceiling (8th slot of the projected copy), VERIFIED rule:
                                    # max(band(tier, confidence), projected overall) for ages <= 26, = overall from 27
                                    # (projection.ceiling_for)
BURIAL_OVER_MIN = 375_000           # an AHL player buries up to league minimum + $375k (NHL rule): $1.225M with the
                                    # $850k minimum (32/32 clubs at 2026-09-14), $1.275M with $900k (31/32 at 2027-07-07)

# Potential label + confidence as the game words them: nhl27core.potential (the game's strings for every tier, SEEN marks
# the ones read off its screens). Players 26+ show a label that follows their current overall instead, and players
# with +0x1d1 != 0 (27+) show "Exact" confidence: see projection.label_visibility().
TIER_LABELS = {t: {g: PT.tier_name(t, g) for g in "FDG" if PT.tier_seen(t, g)} for t in range(10)}    # seen only
ACC_LABELS = {a: PT.conf_name(a) for a in range(6)}

PRIME = (25, 31)
CURVE_MIN_N = 8
PEAK_MIN_N = 8
ACC_SHIFT_MIN_N = 10
RANK_WINDOW = 0.2


CEILING_MOD = 0x1D3                  # signed ceiling modifier: true growth ceiling = band + this (only falls)
CURVE_TYPE = 0x1D4                   # hidden growth curve: 0 very early .. 4 very late bloomer


def u16(fs: FranchiseSave, p: Player, off: int) -> int:
    return struct.unpack_from("<H", fs.orig_body, p.off + off)[0]


def byte(fs: FranchiseSave, p: Player, off: int) -> int:
    return fs.orig_body[p.off + off]


def group(p: Player) -> str:
    return "G" if p.kind == "goalie" else ("D" if p.pos == "D" else "F")


def tier_text(t: int, g: str = "F") -> str:
    return PT.tier_name(t, g)


def tier_known(t: int, g: str) -> bool:
    return PT.tier_seen(t, g)


def acc_text(a: int) -> str:
    return PT.conf_name(a)


def height_text(inches: int) -> str:
    return f"{inches // 12}'{inches % 12}\""


# ---------------------------------------------------------------------------------------------- contracts
def contract(fs: FranchiseSave, p: Player) -> dict:
    years = byte(fs, p, YEARS)
    clauses = []
    for i in range(CLAUSE_SLOTS):
        t, n = byte(fs, p, CLAUSE_TYPE + i), byte(fs, p, CLAUSE_TEAMS + i)
        if t or n:
            clauses.append({"year": i, "type": t, "name": CLAUSE_NAMES.get(t, f"type {t}"), "teams": n})
    return {"capHit": u16(fs, p, CAP_HIT) * CAP_UNIT, "years": years, "clauses": clauses}


SALARY_TYPES = {27: "minimum", 28: "playerMax", 29: "rookieMax", 30: "floor", 31: "cap"}
CAP_SCHEDULE = [104_000_000, 112_500_000, 122_000_000]     # legacybrkfeatureskernel T0, then +$1.5M a season
CAP_STEP_AFTER = 1_500_000


def league_salary(fs: FranchiseSave) -> dict | None:
    """This season's salary rules from TDB WRGI (leaguestates; real = stored - 2^31; VERIFIED on
    two saves): types 27-31 = minimum, player maximum, rookie maximum, floor, cap (tier 0 rows = the current season;
    the other tiers and types 32-36 keep the franchise's original values); type 38 = cap growth on. 2027-28:
    $900k / $22.5M / $1.075M / $85.3M / $112.5M. None when the table has no such rows. Cached on the save."""
    cached = getattr(fs, "_league_salary", False)
    if cached is not False:
        return cached
    out: dict = {}
    try:
        t = fs.db.table("WRGI")
        for i in range(t.cur_records):
            ty = t.get(i, "zXpZ")
            if t.get(i, "IjBZ") != 0:
                continue
            if ty in SALARY_TYPES:
                out[SALARY_TYPES[ty]] = t.get(i, "XfbS") - 2 ** 31
            elif ty == 38:
                out["growth"] = t.get(i, "XfbS") - 2 ** 31 == 1
    except (KeyError, ValueError, AttributeError):
        out = {}
    res = out if all(k in out for k in SALARY_TYPES.values()) else None
    fs._league_salary = res
    return res


def cap_projection(fs: FranchiseSave, seasons: int = 5) -> list[dict]:
    """[{season (start year), cap}] from this season on: the T0 growth schedule ($104.0M -> $112.5M -> $122.0M, then
    +$1.5M a season) when cap growth is on, else a flat cap. Future seasons are the schedule, not stored values."""
    ls = league_salary(fs)
    if not ls:
        return []
    start = fs.date.year if fs.date.month >= 7 else fs.date.year - 1
    caps, cap = [], ls["cap"]
    for i in range(seasons):
        caps.append({"season": start + i, "cap": cap, "stored": i == 0})
        if not ls.get("growth"):
            continue
        if cap in CAP_SCHEDULE[:-1]:
            cap = CAP_SCHEDULE[CAP_SCHEDULE.index(cap) + 1]
        else:
            cap += CAP_STEP_AFTER
    return caps


# leaguegmdata (xLuM) dead-cap arrays, per season index (0 = the franchise's first season; they never roll over:
# identical Feb -> Sept 2027). Codes from the game dictionary: data/leaguegmdata_codes.json.


def _gm_codes(fs: FranchiseSave) -> dict:
    """{'retained': [codes per season], 'cba': [...]} for xLuM, read from the table's own field names when the TDB
    exposes them, else from the dictionary order below."""
    cached = getattr(fs, "_gm_codes", None)
    if cached is not None:
        return cached
    meta = gamedata.path("leaguegmdata_codes.json")
    codes = json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else {}
    fs._gm_codes = codes
    return codes


def season_index(fs: FranchiseSave) -> int:
    """Which slot of the 25-season dead-cap arrays is the current cap season: the number of T0 cap-growth steps from
    the franchise's original cap (WRGI type 35/36 originals) to today's cap. July 7 2027: 1 (2027-28), which makes
    Chicago's $90.61M roster + $2.5M retained = the trade screen's $93.110M and Montreal's year-0-only $3.25M drop out
    ($109.985M on screen)."""
    ls = league_salary(fs)
    if not ls or not ls.get("growth"):
        return 0
    try:
        t = fs.db.table("WRGI")
        orig = next(t.get(i, "XfbS") - 2 ** 31 for i in range(t.cur_records)
                    if t.get(i, "zXpZ") == 36 and t.get(i, "IjBZ") == 0)
    except (StopIteration, KeyError, AttributeError):
        return 0
    cap, n = orig, 0
    while cap < ls["cap"] and n < 25:
        cap = CAP_SCHEDULE[CAP_SCHEDULE.index(cap) + 1] if cap in CAP_SCHEDULE[:-1] else cap + CAP_STEP_AFTER
        n += 1
    return n if cap == ls["cap"] else 0


def dead_cap(fs: FranchiseSave, team_row: int, seasons: int = 5) -> list[dict]:
    """[{retained, buyouts}] for this cap season and the next ones (xLuM retainedtradesalaryyearN = salary this club
    retains on players it traded away; cbaexpenseyearN = buyout and other CBA charges)."""
    codes = _gm_codes(fs)
    x = fs.db.table("xLuM")
    i0 = season_index(fs)
    out = []
    for k in range(seasons):
        i = i0 + k
        ret = x.get(team_row, codes["retained"][i]) if codes and i < len(codes.get("retained", [])) else 0
        cba = x.get(team_row, codes["cba"][i]) if codes and i < len(codes.get("cba", [])) else 0
        out.append({"retained": ret or 0, "buyouts": cba or 0})
    return out


SEASON_DAYS = 195                       # the in-season pro-rating of xLuM.salary (VERIFIED)
XLUM_CAP = {"salary": "GnPf", "todate": "XYHm", "retained0": "bIgw", "cba0": "TJIC", "misc": "hner"}


def days_left(fs: FranchiseSave) -> int | None:
    """L = regular-season days left including today (96 on Jan 6 2027), derived from the
    stored xLuM.salary = payroll x L / 195 (VERIFIED 32/32 clubs, +-$2). None in the offseason (no pro-rating)."""
    if hasattr(fs, "_days_left"):
        return fs._days_left
    if fs.date is not None and 5 <= fs.date.month <= 9:       # after the regular season / preseason: the stored salary
        fs._days_left = None                                    # equals the full payroll (no pro-rating)
        return None
    from collections import Counter
    x = fs.db.table("xLuM")
    mn = league_minimum(fs)
    ls = Counter()
    for c in range(x.cur_records):
        pay = payroll(fs, c, mn)["players"]
        if pay:
            v = x.get(c, XLUM_CAP["salary"]) * SEASON_DAYS / pay
            if abs(v - round(v)) < 0.01:
                ls[round(v)] += 1
    L = None
    if ls:
        k, n = ls.most_common(1)[0]
        L = k if n >= 24 and 0 < k <= SEASON_DAYS else None
    fs._days_left = L
    return L


def counted_payroll(fs: FranchiseSave, team_row: int, players: int | None = None) -> dict | None:
    """What the game's cap screen shows in season (reproduced to the dollar on 3 screens):
    paid to date (xLuM.salarytodate, history) + payroll x L / 195 (the rest of the season) + retained this season +
    buyouts this season + misc. players = the payroll model (NHL cap hits + buried AHL overage), default the current
    one; a trade or signing changes only that part. None in the offseason."""
    L = days_left(fs)
    x = fs.db.table("xLuM")
    if L is None or team_row >= x.cur_records:
        return None
    pay = payroll(fs, team_row)["players"] if players is None else players
    g = {k: x.get(team_row, c) for k, c in XLUM_CAP.items()}
    future = round(pay * L / SEASON_DAYS)
    return {"counted": g["todate"] + future + g["retained0"] + g["cba0"] + g["misc"], "todate": g["todate"],
            "future": future, "retained": g["retained0"], "buyouts": g["cba0"], "misc": g["misc"], "days": L,
            "players": pay}


def cap_legal(fs: FranchiseSave, team_row: int, players_before: int, players_after: int) -> bool | None:
    """The game's in-season rule (CODE 0x03A49EE0): illegal when the payroll rises AND (counted > cap + $4,000 OR
    payroll > cap + $3,004,000); a club over the cap may still deal if its payroll does not rise. None offseason."""
    c = counted_payroll(fs, team_row, players_after)
    ls = league_salary(fs)
    if c is None or not ls:
        return None
    cap = ls["cap"]
    return not (players_after > players_before and (c["counted"] > cap + 4_000 or players_after > cap + 3_004_000))


def cap_sheet(fs: FranchiseSave, team_row: int, seasons: int = 5) -> dict:
    """The club's contracts and its cap outlook (advice only).
    players: NHL roster + AHL affiliate with cap hit, years left (incl. this season), clauses, cap charge (AHL: above
    the burial allowance), share of the cap, expiring flag. seasons: per cap season from this one, the committed
    charge (contracts still running that season + retained + buyouts; future AHL burial at today's allowance) against
    the projected cap (T0 schedule). Contracts not yet signed (re-signings, free agents) are not in it."""
    s = fs.db.table("sbGR")
    aff = s.get(team_row, "TxsC") - 1 if "TxsC" in s.f else -1
    pay = payroll(fs, team_row)
    burial = pay["burial"]
    caps = cap_projection(fs, seasons)
    dead = dead_cap(fs, team_row, seasons)
    players = []
    for p in fs.players:
        if p.team_row not in (team_row, aff) or aff < 0 and p.team_row != team_row:
            continue
        c = contract(fs, p)
        nhl = p.team_row == team_row
        charge = c["capHit"] if nhl else max(0, c["capHit"] - burial)
        players.append({"rec": p.rec, "name": p.name, "pos": p.pos, "kind": p.kind, "age": p.age(fs.date),
                        "league": "NHL" if nhl else "AHL", "capHit": c["capHit"], "years": c["years"],
                        "clauses": c["clauses"], "charge": charge,
                        "share": round(100 * charge / pay["cap"], 1) if pay["cap"] else None,
                        "expiring": c["years"] == 1})
    for p in fs.players:                           # unsigned players whose rights the club holds: no cap charge
        if rights_club(fs, p) == team_row:
            players.append({"rec": p.rec, "name": p.name, "pos": p.pos, "kind": p.kind, "age": p.age(fs.date),
                            "league": "RIGHTS", "rights": rights_kind(fs, p), "capHit": 0, "years": 0,
                            "clauses": [], "charge": 0, "share": None, "expiring": False})
    players.sort(key=lambda r: ({"NHL": 0, "AHL": 1}.get(r["league"], 2), -r["charge"], -r["capHit"]))
    out = []
    for k in range(seasons):
        committed = sum(r["charge"] for r in players if r["years"] > k) + dead[k]["retained"] + dead[k]["buyouts"]
        cap = caps[k]["cap"] if k < len(caps) else None
        out.append({"season": caps[k]["season"] if k < len(caps) else None, "cap": cap, "committed": committed,
                    "contracts": sum(1 for r in players if r["years"] > k),
                    "nhlContracts": sum(1 for r in players if r["years"] > k and r["league"] == "NHL"),
                    "retained": dead[k]["retained"], "buyouts": dead[k]["buyouts"],
                    "space": cap - committed if cap is not None else None, "projected": k > 0})
    nhl = [r for r in players if r["league"] == "NHL"]
    return {"payroll": pay, "players": players, "seasons": out, "counted": counted_payroll(fs, team_row),
            "roster": {"nhl": len(nhl), "skaters": sum(1 for r in nhl if r["kind"] == "skater"),
                       "goalies": sum(1 for r in nhl if r["kind"] == "goalie"),
                       "ahl": sum(1 for r in players if r["league"] == "AHL"),
                       "rights": sum(1 for r in players if r["league"] == "RIGHTS")}}


RIGHTS_CLUB = 0x1AF                  # club row; for a player with no club it is the club holding his rights
RFA_AGE = 21                         # rights players this old are RFAs; younger ones are unsigned draft picks


def rights_club(fs: FranchiseSave, p: Player) -> int | None:
    """The NHL club holding an unsigned player's rights (an RFA or an unsigned draft pick), else None. VERIFIED on a
    Sept 16 2026 franchise start: Fantilli -> CBJ, Gauthier ->
    ANA, Edvinsson -> DET, none on a roster (rgQY); only drafted players carry one (193, no undrafted free agent)."""
    if p.team_row is not None:
        return None
    v = byte(fs, p, RIGHTS_CLUB)
    return v if v < fs.db.table("xLuM").cur_records else None


def rights_kind(fs: FranchiseSave, p: Player) -> str:
    """'RFA' or 'DRAFT' for a rights player (by age)."""
    age = p.age(fs.date) if fs.date else None
    return "RFA" if age is not None and age >= RFA_AGE else "DRAFT"


def league_minimum(fs: FranchiseSave) -> int:
    """The league minimum salary: WRGI type 27 when present, else the placeholder cap hit most club-less players
    carry ($850k in 2026-27, $900k
    from the 2027 offseason)."""
    ls = league_salary(fs)
    if ls:
        return ls["minimum"]
    hits = [contract(fs, p)["capHit"] for p in fs.players if p.team_row is None]
    return statistics.mode(hits) if hits else 850_000


def payroll(fs: FranchiseSave, team_row: int, minimum: int | None = None) -> dict:
    """The club's cap payroll as the game's screens count it: NHL roster cap hits + the AHL affiliate's cap hits above
    the burial allowance (league minimum + $375k) + this season's retained salary and buyouts (dead_cap). 'stored'
    is the game's own roster figure (xLuM.GnPf) for comparison. Exact for 32/32 clubs at
    season start and 31/32 on 2027-07-07; between the end of the playoffs and July 1 the game's figure lags."""
    s = fs.db.table("sbGR")
    aff = s.get(team_row, "TxsC") - 1 if "TxsC" in s.f else -1
    burial = (minimum if minimum is not None else league_minimum(fs)) + BURIAL_OVER_MIN
    roster = sum(contract(fs, p)["capHit"] for p in fs.players if p.team_row == team_row)
    buried = sum(max(0, contract(fs, p)["capHit"] - burial) for p in fs.players if aff >= 0 and p.team_row == aff)
    x = fs.db.table("xLuM")
    stored = x.get(team_row, "GnPf") if team_row < x.cur_records else None
    ls = league_salary(fs)
    cap = ls["cap"] if ls else None
    dc = dead_cap(fs, team_row, 1)[0] if team_row < x.cur_records else {"retained": 0, "buyouts": 0}
    total = roster + buried + dc["retained"] + dc["buyouts"]
    return {"roster": roster, "buried": buried, "players": roster + buried,     # players = the game's GnPf figure
            "retained": dc["retained"], "buyouts": dc["buyouts"], "total": total,
            "stored": stored, "burial": burial, "cap": cap, "floor": ls["floor"] if ls else None,
            "space": cap - total if cap is not None else None}


# ---------------------------------------------------------------------------------------------- draft history
def draft_info(fs: FranchiseSave, p: Player) -> dict | None:
    """The player's own draft record: None when undrafted (pick 0)."""
    pick = u16(fs, p, DRAFT_PICK)
    if not pick:
        return None
    row = byte(fs, p, DRAFT_TEAM)
    team = fs.teams[row] if row < len(fs.teams) else None
    return {"year": 1900 + byte(fs, p, DRAFT_YEAR), "round": byte(fs, p, DRAFT_ROUND), "pick": pick,
            "teamRow": row, "team": team.abbr if team else "", "teamName": team.name if team else ""}


RECORD_DRAFT_YEARS = 3       # finished drafts kept from the player records once sDbJ has rolled them over


def _record_drafts(fs: FranchiseSave) -> dict:
    """year -> players drafted that year, from the players' own draft fields (they survive the sDbJ rollover)."""
    out: dict = {}
    for p in fs.players:
        if u16(fs, p, DRAFT_PICK):
            out.setdefault(1900 + byte(fs, p, DRAFT_YEAR), []).append(p)
    return out


def draft_years(fs: FranchiseSave) -> list[dict]:
    """Drafts the board can show. sDbJ years: done = at least one pick holds a player (playerindex = player id + 1).
    sDbJ only keeps the next six drafts: around July 1 the finished year's rows are reused for a new future year
    (seen on 2027-07-05), so the latest RECORD_DRAFT_YEARS finished drafts are added from the player records."""
    s = fs.db.table("sDbJ")
    years = {}
    for i in range(s.cur_records):
        y = 1900 + s.get(i, "dnFq")
        d = years.setdefault(y, {"year": y, "picks": 0, "used": 0, "source": "sDbJ"})
        d["picks"] += 1
        d["used"] += 1 if s.get(i, "TWSX") else 0
    for d in years.values():
        d["done"] = d["used"] > 0
    first = min(years) if years else 9999
    rec = _record_drafts(fs)
    for y in sorted((y for y in rec if y < first and y not in years), reverse=True)[:RECORD_DRAFT_YEARS]:
        years[y] = {"year": y, "picks": len(rec[y]), "used": len(rec[y]), "done": True, "source": "records"}
    return [years[y] for y in sorted(years)]


DRAFT_ROUNDS = 7


def draft_clubs(fs: FranchiseSave) -> int:
    """Clubs in the draft = picks per year / 7 rounds: 32, or 33 in an expansion franchise (231 picks a year)."""
    s = fs.db.table("sDbJ")
    per_year = {}
    for i in range(s.cur_records):
        per_year[s.get(i, "dnFq")] = per_year.get(s.get(i, "dnFq"), 0) + 1
    return max(per_year.values()) // DRAFT_ROUNDS if per_year else 32


def draft_size(fs: FranchiseSave) -> int:
    return draft_clubs(fs) * DRAFT_ROUNDS


def team_picks(fs: FranchiseSave, team_row: int, year: int) -> list[dict]:
    """The club's picks in a draft. Before the draft the game keeps placeholder numbers (round x 32 + original
    club, 32 or 33 clubs); it writes the real order at the draft (verified on 2027). Drafts that sDbJ no longer holds come from the
    drafted players' records (the club that made the pick)."""
    s = fs.db.table("sDbJ")
    info = next((d for d in draft_years(fs) if d["year"] == year), None)
    if info and info["source"] == "records":
        return sorted(({"round": byte(fs, p, DRAFT_ROUND), "pick": u16(fs, p, DRAFT_PICK), "final": True, "from": "",
                        "pid": p.pid} for p in _record_drafts(fs).get(year, []) if byte(fs, p, DRAFT_TEAM) == team_row),
                      key=lambda d: d["pick"])
    done = bool(info and info["done"])
    clubs = draft_clubs(fs)
    out = []
    for i in range(s.cur_records):
        if 1900 + s.get(i, "dnFq") != year or s.get(i, "bdwU") - 1 != team_row:
            continue
        pk, orig = s.get(i, "yeCo"), s.get(i, "gcFG") - 1
        pid = s.get(i, "TWSX") - 1
        out.append({"round": pk // clubs + 1, "pick": pk + 1, "final": done,
                    "from": fs.teams[orig].abbr if orig != team_row and 0 <= orig < len(fs.teams) else "",
                    "orig": orig,               # the original club's row (abbreviations repeat: CHI = Blackhawks + Wolves)
                    "pid": pid if pid >= 0 else None})
    return sorted(out, key=lambda d: d["pick"])


def projected_picks(fs: FranchiseSave, team_row: int, year: int) -> tuple[list[dict], dict | None]:
    """The club's picks with projected numbers while the order is not set yet (if the season ended today, with the
    fixed lottery; nhl27core.lottery). Final picks are returned as they are. Returns (picks, the projection)."""
    picks = team_picks(fs, team_row, year)
    if not picks or all(p["final"] for p in picks):
        return picks, None
    try:
        proj = LT.projected_order(fs, year)
    except (KeyError, ValueError):
        return picks, None
    clubs = draft_clubs(fs)
    out = []
    for p in picks:
        if p["final"]:
            out.append(p)
            continue
        orig = p.get("orig", team_row)
        order = proj["round1"] if p["round"] == 1 else proj["later"]
        if orig in order:
            out.append(dict(p, pick=(p["round"] - 1) * clubs + order.index(orig) + 1, projected=True))
        else:
            out.append(p)
    return sorted(out, key=lambda d: d["pick"]), proj


def first_round_slot(fs: FranchiseSave, team_row: int) -> int | None:
    """The club's first-round pick number in the latest draft it picked in round 1 (default for 'my pick'), from
    the drafted players' records, which survive the sDbJ rollover."""
    best = None
    for p in fs.players:
        if u16(fs, p, DRAFT_PICK) and byte(fs, p, DRAFT_TEAM) == team_row and byte(fs, p, DRAFT_ROUND) == 1:
            k = (byte(fs, p, DRAFT_YEAR), -u16(fs, p, DRAFT_PICK))
            best = max(best, k) if best else k
    return -best[1] if best else None


# ---------------------------------------------------------------------------------------------- development model
@dataclass
class Peak:
    median: float
    low: int
    high: int
    n: int


def _pct(vals, q):
    s = sorted(vals)
    return s[min(len(s) - 1, int(q * len(s)))]


class DevModel:
    """Tier ceilings, accuracy shift and age curves measured on one save (its whole league)."""

    def __init__(self, fs: FranchiseSave, today: datetime.date | None = None):
        self.today = today or fs.date or datetime.date.today()
        self._prime: dict = {}
        self._age: dict = {}
        for p in fs.players:
            a = p.age(self.today)
            if a is None:
                continue
            t, acc, ovr, g = byte(fs, p, TIER), byte(fs, p, ACCURACY), byte(fs, p, 0x1C3), group(p)
            if PRIME[0] <= a <= PRIME[1]:
                self._prime.setdefault((g, t), []).append((acc, ovr))
            self._age.setdefault((g, t, a), []).append(ovr)
        self.acc_shift = self._acc_shift()

    def _prime_vals(self, g, t):
        vals = [o for _, o in self._prime.get((g, t), [])]
        if len(vals) < PEAK_MIN_N and g != "G":
            vals = [o for gg in ("F", "D") for _, o in self._prime.get((gg, t), [])]
        if len(vals) < PEAK_MIN_N:
            vals = [o for (gg, tt), v in self._prime.items() if tt == t for _, o in v]
        return vals

    def _acc_shift(self) -> dict:
        """accuracy -> weighted mean of (median of tier+accuracy - median of tier) over tiers, cells with n >= 10."""
        num, den = {}, {}
        tiers = {t for _, t in self._prime}
        for t in tiers:
            rows = [r for (g, tt), v in self._prime.items() if tt == t for r in v]
            if len(rows) < ACC_SHIFT_MIN_N:
                continue
            base = statistics.median(o for _, o in rows)
            for a in {a for a, _ in rows}:
                cell = [o for aa, o in rows if aa == a]
                if len(cell) >= ACC_SHIFT_MIN_N:
                    num[a] = num.get(a, 0) + len(cell) * (statistics.median(cell) - base)
                    den[a] = den.get(a, 0) + len(cell)
        return {a: round(num[a] / den[a], 1) for a in num}

    def peak(self, g: str, tier: int, acc: int) -> Peak | None:
        vals = self._prime_vals(g, tier)
        if not vals:
            return None
        sh = self.acc_shift.get(acc, 0.0)
        return Peak(round(statistics.median(vals) + sh, 1), round(_pct(vals, 0.25) + sh), round(_pct(vals, 0.75) + sh),
                    len(vals))

    def curve_median(self, g: str, tier: int, age: int) -> float | None:
        for groups, ages in (((g,), (age,)), (("F", "D") if g != "G" else (g,), (age,)),
                             (("F", "D") if g != "G" else (g,), (age - 1, age, age + 1))):
            vals = [o for gg in groups for a in ages for o in self._age.get((gg, tier, a), [])]
            if len(vals) >= CURVE_MIN_N:
                return statistics.median(vals)
        return None


# ---------------------------------------------------------------------------------------------- AI draft model
class AiModel:
    """pick-number score = coef . [1, tier, overall, age on Sept 15 of the draft year, accuracy] (2027 fit), turned
    into an expected pick and an availability with the 2027 draft's real outcome of the prospects ranked nearby."""

    def __init__(self, path: Path = gamedata.path("draft_ai_model.json")):
        d = json.loads(path.read_text(encoding="utf-8"))
        self.coef = d["coef"]
        self.source = d.get("source", "")
        self.rho = d.get("spearman")
        pairs = sorted((s, pk) for s, pk in d["calibration"])
        self.scores = [s for s, _ in pairs]
        self.picks = [pk for _, pk in pairs]           # 0 = undrafted

    @staticmethod
    def features(tier, ovr, age_years, acc):
        return [1.0, float(tier), float(ovr), float(age_years), float(acc)]

    def score(self, tier, ovr, age_years, acc) -> float:
        return sum(c * x for c, x in zip(self.coef, self.features(tier, ovr, age_years, acc)))

    def rank_2027(self, s: float) -> int:
        """Where this score would have ranked in the calibration pool (1 = the AI's first choice)."""
        return bisect_left(self.scores, s) + 1

    def _neighbours(self, s: float) -> list[int]:
        """Calibration prospects ranked near this score; the window narrows towards the top of the draft
        (rank k: k +- max(2, k/5)), where the AI's order is tight."""
        k = self.rank_2027(s)
        w = max(2, round(k * RANK_WINDOW))
        lo, hi = max(1, k - w), min(len(self.scores), k + w)
        return self.picks[lo - 1:hi]

    def expected_pick(self, s: float) -> int | None:
        """Median real pick of the nearest 2027 prospects; None when most of them went undrafted."""
        nb = self._neighbours(s)
        drafted = sorted(pk for pk in nb if pk)
        if len(drafted) * 2 < len(nb):
            return None
        return int(statistics.median(drafted + [999] * (len(nb) - len(drafted))))

    def available(self, s: float, pick_no: int) -> float:
        """Share of the nearest 2027 prospects still on the board at pick_no (taken at or after it, or never)."""
        nb = self._neighbours(s)
        return sum(1 for pk in nb if pk == 0 or pk >= pick_no) / len(nb)


def avail_text(p: float) -> str:
    return "likely there" if p >= 0.75 else ("coin flip" if p >= 0.25 else "gone")


# ---------------------------------------------------------------------------------------------- draft board
def draft_age(born: datetime.date, year: int) -> float:
    return (datetime.date(year, 9, 15) - born).days / 365.25


def class_bounds(year: int) -> tuple[datetime.date, datetime.date]:
    """First-year draft class of `year`: 18 on Sept 15 of the draft year."""
    return datetime.date(year - 19, 9, 16), datetime.date(year - 18, 9, 15)


def pool(fs: FranchiseSave, year: int) -> list[Player]:
    """Eligible for an upcoming draft: no NHL/AHL club, never drafted, 18-21 on Sept 15 of the draft year (the 2027
    draft took all 224 picks from exactly this pool)."""
    out = []
    for p in fs.players:
        if p.team_row is not None or not p.born or u16(fs, p, DRAFT_PICK):
            continue
        if 18 <= draft_age(p.born, year) < 22:
            out.append(p)
    return out


def drafted_in(fs: FranchiseSave, year: int) -> list[Player]:
    return [p for p in fs.players if u16(fs, p, DRAFT_PICK) and 1900 + byte(fs, p, DRAFT_YEAR) == year]


def scouting_for(fs: FranchiseSave, years: list[dict] | None = None) -> tuple[dict, int | None]:
    """(rookie store by player id, the draft year it belongs to). The store holds one class: until the rollover after
    a draft it is still that draft's class (the players taken are in it), otherwise it is the next draft's."""
    store = RS.rookie_store(fs)
    if not store:
        return store, None
    years = years if years is not None else draft_years(fs)
    for d in reversed(years):
        if d["done"] and sum(1 for p in drafted_in(fs, d["year"]) if p.pid in store) >= 50:
            return store, d["year"]
    return store, next((d["year"] for d in years if not d["done"]), None)


def _lottery_info(fs: FranchiseSave, year: int, team_row, proj, done: bool) -> dict:
    """For the Draft page's LOTTERY view: the fixed lottery outlook (3 drafts) and, before the draft, the order if
    the season ended today with the club's place."""
    try:
        out = {"outlook": LT.outlook(fs, year, 3), "lotteryClubs": max(0, LT.nhl_clubs(fs) - LT.PLAYOFF_CLUBS)}
    except (KeyError, ValueError):
        return {}
    if proj and not done:
        abbr = lambda c: fs.teams[c].abbr if 0 <= c < len(fs.teams) else str(c)  # noqa: E731
        st = proj["standings"]
        out["games"] = proj["games"]
        out["pre"] = [{"pos": i + 1, "club": abbr(c), "mine": c == team_row, "pts": st[c]["pts"], "gp": st[c]["gp"]}
                      for i, c in enumerate(proj["pre"])]
        out["after"] = [{"pick": i + 1, "club": abbr(c), "mine": c == team_row,
                         "moved": (proj["pre"].index(c) + 1) if c in proj["pre"] and proj["pre"].index(c) != i else 0}
                        for i, c in enumerate(proj["round1"][:len(proj["pre"])])]
        out["draws"] = [{"draw": k, "pos": d, "club": abbr(t)} for k, d, t in proj["draws"]]
    return out


def board_key(r: dict):
    """Peak (high first), then curve (ahead of the label's age curve first), then certainty, then overall."""
    return (-(r["peak"] if r["peak"] is not None else -1), -(r["curve"] if r["curve"] is not None else -99),
            r["acc"], -r["overall"])


def board(fs: FranchiseSave, year: int | None = None, team_row: int | None = None, my_pick: int | None = None,
          model: DevModel | None = None, ai: AiModel | None = None) -> dict:
    """The board for one draft. Upcoming draft: every eligible player, ranked by peak then curve. Finished draft:
    the players taken, in pick order, with today's values."""
    years = draft_years(fs)
    if year is None:
        year = next((d["year"] for d in years if not d["done"]), years[-1]["year"] if years else fs.date.year)
    done = next((d["done"] for d in years if d["year"] == year), False)
    model = model or DevModel(fs)
    ai = ai or AiModel()
    if team_row is None:
        t = fs.controlled_team()
        team_row = t.row if t else None
    next_year = next((d["year"] for d in years if not d["done"]), None)
    # only the next draft can be projected from this season's standings; later drafts show the fixed lottery only
    picks, order_proj = projected_picks(fs, team_row, year) if team_row is not None and year == next_year else (
        team_picks(fs, team_row, year) if team_row is not None else [], None)
    if my_pick is None:
        r1 = [p["pick"] for p in picks if p["round"] == 1 and (p["final"] or p.get("projected"))]
        my_pick = r1[0] if r1 else (first_round_slot(fs, team_row) if team_row is not None else None) or 16
    lo, hi = class_bounds(year)
    players = drafted_in(fs, year) if done else pool(fs, year)
    first_year = sum(1 for p in players if lo <= p.born <= hi)
    rows = []
    for p in players:
        g = group(p)
        tier, acc, ovr = byte(fs, p, TIER), byte(fs, p, ACCURACY), byte(fs, p, 0x1C3)
        proj = byte(fs, p, 0x1CC)
        age_now = p.age(model.today)
        pk = model.peak(g, tier, acc)
        cm = model.curve_median(g, tier, age_now) if age_now is not None else None
        dage = draft_age(p.born, year)
        s = ai.score(tier, ovr, dage, acc)
        exp = ai.expected_pick(s)
        av = ai.available(s, my_pick)
        rec = fs.rec_bytes(p, original=True)
        cats = {R.CAT_SHORT[k]: rec[o] for o, k in sorted((SC if p.kind == "skater" else GC).items())}
        h = byte(fs, p, HEIGHT) + HEIGHT_BASE
        di = draft_info(fs, p)
        rows.append({
            "rec": p.rec, "pid": p.pid, "name": p.name, "first": p.first, "last": p.last, "pos": p.pos, "group": g,
            "kind": p.kind, "type": p.type_name(), "born": p.born.isoformat(), "age": age_now,
            "draftAge": round(dage, 2), "firstYear": lo <= p.born <= hi,
            "heightIn": h, "height": height_text(h), "ceiling": byte(fs, p, CEILING),
            "overall": ovr, "projected": proj, "forecast": proj - ovr,
            "tier": tier, "acc": acc, "potential": f"{tier_text(tier, g)} · {acc_text(acc)}",
            "tierVerified": tier_known(tier, g), "accVerified": acc in ACC_LABELS,
            "peak": pk.median if pk else None, "peakLow": pk.low if pk else None, "peakHigh": pk.high if pk else None,
            "peakN": pk.n if pk else 0,
            "curve": round(ovr - cm) if cm is not None else None, "curveBase": cm,
            "aiScore": round(s, 1), "aiRank": ai.rank_2027(s), "aiPick": exp,
            "available": round(av, 2), "availText": avail_text(av),
            "categories": cats, "drafted": di,
            "ceilMod": struct.unpack_from("<b", rec, CEILING_MOD)[0], "curveType": rec[CURVE_TYPE],
            "trueEta": RS.eta_bracket(ovr),
        })
    store, store_year = scouting_for(fs, years)
    shown = store if store_year == year else {}
    reports = RS.scout_reports(fs)
    for r in rows:
        sc = shown.get(r["pid"])
        r.update(csr=sc["csr"] if sc else None, csrPrev=sc["prev"] if sc else None,
                 csrMove=sc["move"] if sc else None, trueRank=sc["true"] if sc else None,
                 rankGap=sc["gap"] if sc else None, report=reports.get(r["pid"]))
    rows.sort(key=board_key)
    for i, r in enumerate(rows):
        r["boardRank"] = i + 1
    if done:
        rows.sort(key=lambda r: (r["drafted"]["pick"] if r["drafted"] else 999))
    complete = done or first_year >= 300
    return {"year": year, "done": done, "years": years, "teamRow": team_row, "myPick": my_pick, "picks": picks,
            "draftSize": draft_size(fs), "csrYear": store_year, "csrCount": len(store),
            "lottery": _lottery_info(fs, year, team_row, order_proj, done),
            "rows": rows, "firstYear": first_year, "complete": complete,
            "accShift": model.acc_shift, "aiSource": ai.source, "aiRho": ai.rho,
            "note": ("" if complete else
                     f"The {year} class isn't generated yet: {first_year} first-year players so far (the 2027 class "
                     f"had 616). The game adds the rest later, probably at the season rollover.")}
