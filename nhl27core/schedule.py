"""The franchise calendar (Calendar tab; advice only, never writes). Not "calendar.py": that name
would shadow Python's own module.

Tables:
- yvnq = the schedule (qkhY home, rOMv away = sbGR rows, jjMx league 0 NHL / 1 AHL, pLKJ month and iwsK day 0-based,
  XpWK round: 0 regular season, 9 preseason, 4-7 playoff rounds; fdgg 0 normal, 1 "if necessary", 2 "not needed").
  No year field: the season starts in the year of HUMb type 2 tier 0; months 8-11 are that year, 0-7 the next.
- kPYO = one row per PLAYED game, qEfv = the yvnq index (rows out of order: map by value); OTmz home / PFHk away goals
  (the stored score includes the shootout goal), UcZh overtime, EgBC shootout. VERIFIED: every club's record rebuilt
  from the games equals the standings (PjQY, highest dnFq).
- HUMb = the game's task calendar (zXpZ type, IjBZ tier, ZhHv / XUPZ start / end, days since 1900-01-01); the types
  the user sees are named below.
- Rule dates (not stored in the save; from the decoded rules, labelled so): the CPU free-agent bid window, the
  minimum-salary fill wave, owner-goal grading."""
from __future__ import annotations

import datetime
from collections import Counter

from . import roster as RO
from .franchise import FranchiseSave

E = datetime.date(1900, 1, 1)
ROUND = {0: "REGULAR SEASON", 9: "PRESEASON", 4: "ROUND 1", 5: "ROUND 2", 6: "CONFERENCE FINAL", 7: "STANLEY CUP FINAL"}
# HUMb types the game shows the user: name, status, page to open
VISIBLE = {5: ("FREE AGENCY OPENS", "VERIFIED", "freeagents"), 8: ("DRAFT LOTTERY AND DRAFT ORDER", "CODE", "draft"),
           14: ("REGULAR SEASON OVER", "VERIFIED", "roster"), 19: ("PLAYOFFS OVER", "VERIFIED", ""),
           20: ("TRADE DEADLINE", "VERIFIED", "trades"), 21: ("TRADE DEADLINE IN 2 DAYS", "NAME-BASED", "trades"),
           23: ("NHL ENTRY DRAFT", "VERIFIED", "draft"), 34: ("END-OF-SEASON REVIEW: RATINGS UPDATE", "VERIFIED", "players"),
           45: ("RETIREMENTS", "VERIFIED", "players"),
           46: ("CONTRACT INTEREST REFRESHED (EXTENSION TALKS)", "CODE", "contracts")}


def _dt(v: int) -> datetime.date:
    return E + datetime.timedelta(days=v)


def _rows(db, code: str) -> list[dict]:
    t = db.table(code)
    names = [f["name"] for f in t.fields]
    return [{k: t.get(i, k) for k in names} for i in range(t.cur_records)]


def season_start_year(fs: FranchiseSave) -> int:
    h2 = next((r for r in _rows(fs.db, "HUMb") if r["zXpZ"] == 2 and r["IjBZ"] == 0), None)
    return _dt(h2["ZhHv"]).year if h2 else RO.today(fs).year


def build(fs: FranchiseSave, club: int) -> dict:
    """{today, season, club, league, games [...], record, check, milestones [...]}, cached per club."""
    cache = fs.__dict__.setdefault("_schedule", {})
    if club in cache:
        return cache[club]
    db = fs.db
    today = RO.today(fs)
    sy = season_start_year(fs)
    Y = _rows(db, "yvnq")
    K = {k["qEfv"]: k for k in _rows(db, "kPYO")}

    def gdate(y):
        return datetime.date(sy + (0 if y["pLKJ"] >= 8 else 1), y["pLKJ"] + 1, y["iwsK"] + 1)

    league = 0 if club < 32 else 1
    games = []
    for y in Y:
        if y["jjMx"] != league or club not in (y["qkhY"], y["rOMv"]):
            continue
        home = y["qkhY"] == club
        g = _game(y, gdate(y), K.get(y["qEfv"]), home, y["rOMv"] if home else y["qkhY"])
        games.append(g)
    games.sort(key=lambda g: (g["date"], g["index"]))
    for a, b in zip(games, games[1:]):                           # back-to-backs: games on consecutive days
        if (b["date"] - a["date"]).days == 1 and b["status"] != 2:
            a["b2b"] = b["b2b"] = True

    rec = Counter()
    stage = 0 if any(g["round"] == 0 and g["played"] for g in games) else 9
    for g in games:
        if g["round"] != stage or not g["played"]:
            continue
        gf, ga = g["gf"], g["ga"]
        if g["so"]:
            if g["win"]:
                gf -= 1
            else:
                ga -= 1
        rec["GP"] += 1
        rec["GF"] += gf
        rec["GA"] += ga
        rec["W" if g["win"] else "OTL" if g["ot"] or g["so"] else "L"] += 1
    check = _check(fs, club, league, stage, rec)

    out = {"today": today, "season": f"{sy}-{(sy + 1) % 100:02d}", "seasonYear": sy, "club": club,
           "league": "NHL" if league == 0 else "AHL", "games": games, "record": dict(rec), "check": check,
           "milestones": milestones(fs, sy, Y, gdate)}
    cache[club] = out
    return out


def _game(y: dict, date: datetime.date, k: dict | None, home: bool, opp: int) -> dict:
    g = {"index": y["qEfv"], "date": date, "round": y["XpWK"], "stage": ROUND.get(y["XpWK"], f"ROUND {y['XpWK']}"),
         "home": home, "opp": opp, "status": y["fdgg"], "b2b": False}
    if k:
        sf, sa = (k["OTmz"], k["PFHk"]) if home else (k["PFHk"], k["OTmz"])
        so, ot = bool(k["EgBC"]), bool(k["UcZh"]) and not k["EgBC"]
        g.update(played=True, gf=sf, ga=sa, win=sf > sa, so=so, ot=ot,
                 result=f"{'W' if sf > sa else 'L'} {sf}-{sa}{' SO' if so else ' OT' if ot else ''}")
    else:
        g.update(played=False, gf=None, ga=None, win=None, so=False, ot=False,
                 result={0: "", 1: "IF NECESSARY", 2: "NOT NEEDED"}.get(y["fdgg"], "?"))
    return g


def _check(fs, club, league, stage, rec) -> dict | None:
    """The record from the games vs the stored standings (PjQY: one stat period, the newest season first)."""
    sb = fs.db.table("sbGR")
    tid = sb.get(club, "gXCm")
    for p in sorted(_rows(fs.db, "PjQY"), key=lambda p: -p["dnFq"]):
        if p["gXCm"] == tid and p["jjMx"] == league and p["MCpc"] == 0:
            st = {"GP": p["TQqF"] + p["LtDj"] + p["Qlzu"] + p["wguM"] + p["WVow"] + p["mctK"] + p["VtzU"],
                  "W": p["TQqF"] + p["wguM"] + p["WVow"], "L": p["LtDj"], "OTL": p["Qlzu"] + p["mctK"],
                  "GF": p["pwHO"], "GA": p["ipTo"]}
            return {"stage": ROUND[stage], "stored": st, "match": all(rec.get(k, 0) == v for k, v in st.items())}
    return None


def milestones(fs: FranchiseSave, sy: int, Y: list[dict], gdate) -> list[dict]:
    """The season's milestones the user sees: the game's tasks (HUMb), the first preseason / regular-season / playoff
    game, and the rule dates of the decoded rules. [{date, end, name, source, status, page}] by date."""
    lo, hi = datetime.date(sy, 8, 31), datetime.date(sy + 1, 9, 30)
    nhl = [y for y in Y if y["jjMx"] == 0]
    po = [gdate(y) for y in nhl if y["XpWK"] == 4]
    out, seen = [], set()
    for r in _rows(fs.db, "HUMb"):
        d = _dt(r["ZhHv"])
        if r["zXpZ"] not in VISIBLE or r["IjBZ"] != 0 or not lo <= d <= hi or (r["zXpZ"], d) in seen:
            continue
        seen.add((r["zXpZ"], d))
        if r["zXpZ"] == 19 and (not po or d <= min(po)):        # a placeholder until the playoffs are under way
            continue
        nm, st, page = VISIBLE[r["zXpZ"]]
        d2 = _dt(r["XUPZ"])
        out.append({"date": d, "end": d2 if d2 > d else None, "name": nm, "source": "IN THE SAVE", "status": st,
                    "page": page})
    for nm, rd in (("PRESEASON STARTS", 9), ("REGULAR SEASON STARTS", 0), ("PLAYOFFS START", 4),
                   ("STANLEY CUP FINAL STARTS", 7)):
        v = [gdate(y) for y in nhl if y["XpWK"] == rd]
        if v:
            out.append({"date": min(v), "end": None, "name": nm, "source": "SCHEDULE", "status": "VERIFIED", "page": ""})
    # rule dates (free agency, owner goals); the season of sy
    n = sy + 1
    for d, end, nm, page in ((datetime.date(n, 4, 11), None, "OWNER GOALS GRADED (REGULAR SEASON)", ""),
                             (datetime.date(n, 6, 18), datetime.date(n, 6, 19), "OWNER GOALS GRADED (SEASON)", ""),
                             (datetime.date(n, 6, 30), datetime.date(n, 9, 18), "CPU CLUBS BID ON FREE AGENTS",
                              "freeagents"),
                             (datetime.date(n, 9, 24), datetime.date(n, 10, 3), "MINIMUM-SALARY SIGNING WAVE",
                              "freeagents"),
                             (datetime.date(n, 7, 8), datetime.date(n, 9, 13),
                              "SEASON ROLLOVER: NEXT SEASON'S SCHEDULE AND DATES APPEAR", "")):
        out.append({"date": d, "end": end, "name": nm, "source": "RULE", "status": "CODE", "page": page})
    out.sort(key=lambda m: (m["date"], m["name"]))
    return out


def league_day(fs: FranchiseSave, day: datetime.date, league: int = 0) -> list[dict]:
    """Every game of one day in the league: [{home, away, result, stage, played}]."""
    sy = season_start_year(fs)
    K = {k["qEfv"]: k for k in _rows(fs.db, "kPYO")}
    out = []
    for y in _rows(fs.db, "yvnq"):
        if y["jjMx"] != league:
            continue
        d = datetime.date(sy + (0 if y["pLKJ"] >= 8 else 1), y["pLKJ"] + 1, y["iwsK"] + 1)
        if d != day or y["fdgg"] == 2:
            continue
        g = _game(y, d, K.get(y["qEfv"]), True, y["rOMv"])
        out.append({"home": y["qkhY"], "away": y["rOMv"], "result": g["result"], "stage": g["stage"],
                    "played": g["played"], "hg": g["gf"], "ag": g["ga"], "ot": g["ot"], "so": g["so"]})
    return out


def game_days(fs: FranchiseSave, league: int = 0) -> list[datetime.date]:
    sy = season_start_year(fs)
    return sorted({datetime.date(sy + (0 if y["pLKJ"] >= 8 else 1), y["pLKJ"] + 1, y["iwsK"] + 1)
                   for y in _rows(fs.db, "yvnq") if y["jjMx"] == league and y["fdgg"] != 2})
