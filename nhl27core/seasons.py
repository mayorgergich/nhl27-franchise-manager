"""The franchise's past seasons, read from one save (advice only; the save itself is never written).

The game keeps, for every season of a franchise: each club's record (table PjQY leagueteamstats: one row per club,
season, league and stage), every trophy and award winner (IALy) and every player's statistics (the stats chunk). The
schedule and its results are only the running season's. Season index 0 = 2026-27.

PjQY's key = 728 x club + 28 x (season + 1) + 4 x league + stage (stage 0 regular season, 1 playoffs); checked on five
saves of three franchises. A best-of-seven round is won with four wins, so a club's playoff wins say how far it went:
wins // 4 rounds won, wins % 4 wins in the last one (the Cup final's loser: 14 = lost it 2-4).

The transaction log holds only the last 500 moves (about three months), so trades are also kept in the manager's own
folder, <home>/trades/<franchise id>.json, and read back for the time before the log starts."""
from __future__ import annotations

import datetime
import json
import os
import re
from pathlib import Path

from . import awards as AW
from . import league as LG
from .franchise import FranchiseSave

FIRST_YEAR = 2026
KEY_CLUB, KEY_SEASON, KEY_LEAGUE = 728, 28, 4
REGULAR, PLAYOFFS = 0, 1
CUP, PRESIDENTS, WEST, EAST = 0, 1, 8, 9                 # club trophies in IALy
AHL_CUP, AHL_FINALISTS = 10, (18, 19)
ROUND_NAMES = ["FIRST ROUND", "SECOND ROUND", "CONFERENCE FINAL", "STANLEY CUP FINAL"]
TIEBREAKERS = LG.DEFAULT_FORMAT["tiebreakers"]
MIN_AGE = 17                                             # a player record younger than that is not the one who played


def label(year: int) -> str:
    return f"{FIRST_YEAR + year}-{(FIRST_YEAR + 1 + year) % 100:02d}"


def _rows(fs: FranchiseSave, code: str) -> list[dict]:
    store = fs.__dict__.setdefault("_season_rows", {})
    if code not in store:
        store[code] = AW.rows(fs.db, code)
    return store[code]


def clubs(fs: FranchiseSave) -> int:
    """NHL clubs in the franchise (32, 33 with an expansion club); they come first in the club table."""
    return fs.db.table("xLuM").cur_records


def _record(r: dict) -> dict:
    w, l, ot = (r["reg_w"] + r["reg_otw"] + r["reg_sow"], r["reg_l"], r["reg_otl"] + r["reg_sol"])
    pct = lambda a, b: round(100 * a / b, 1) if b else None                                            # noqa: E731
    return {"club": r["teamid"], "gp": w + l + ot, "w": w, "l": l, "otl": ot, "pts": 2 * w + ot, "rw": r["reg_w"],
            "row": r["reg_w"] + r["reg_otw"], "gf": r["reg_gf"], "ga": r["reg_ga"], "diff": r["reg_gf"] - r["reg_ga"],
            "pp": pct(r["reg_ppgf"], r["reg_ppt"]), "pk": pct(r["reg_tsh"] - r["reg_ppga"], r["reg_tsh"]),
            "streak": r["longestwinningstreak"]}


def records(fs: FranchiseSave, year: int, stage: int = REGULAR, league: int = 0) -> dict:
    """club -> its record in that season and stage."""
    out = {}
    for r in _rows(fs, "PjQY"):
        k = r["key"] - KEY_CLUB * r["teamid"]
        if r["year"] == year and r["league"] == league and k == KEY_SEASON * (year + 1) + KEY_LEAGUE * league + stage:
            rec = _record(r)
            if rec["gp"]:
                out[r["teamid"]] = rec
    return out


def _winners(fs) -> list[dict]:
    store = fs.__dict__.setdefault("_season_rows", {})
    if "winners" not in store:
        store["winners"] = AW.winners(fs)
    return store["winners"]


def winners(fs: FranchiseSave, year: int) -> list[dict]:
    return [w for w in _winners(fs) if w["year"] == year]


def _trophy(fs, year, award) -> int | None:
    return next((w["team"] for w in winners(fs, year) if w["awardid"] == award), None)


def seasons(fs: FranchiseSave) -> list[dict]:
    """[{year, label, done}], oldest first: every season with a game played or a trophy won. done = the Cup is won."""
    years = {w["year"] for w in _winners(fs)} | {r["year"] for r in _rows(fs, "PjQY") if r["league"] == 0}
    return [{"year": y, "label": label(y), "done": _trophy(fs, y, CUP) is not None} for y in sorted(years)
            if records(fs, y) or _trophy(fs, y, CUP) is not None]


def standings(fs: FranchiseSave, year: int) -> list[dict]:
    """The season's final (or current) table, best club first: the record + rank, division, conference and their ranks.
    Clubs are in today's divisions."""
    recs, sb, n = records(fs, year), _rows(fs, "sbGR"), clubs(fs)
    out, seen = [], {}
    for r in sorted((r for r in recs.values() if r["club"] < n), key=lambda r: LG.tb_key(r, TIEBREAKERS, r["club"])):
        div, conf = sb[r["club"]]["divisiongroup"], sb[r["club"]]["conferencegroup"]
        seen[div], seen[conf] = seen.get(div, 0) + 1, seen.get(conf, 0) + 1
        out.append({**r, "rank": len(out) + 1, "division": div, "divisionName": LG.DIV_NAMES.get(div, ("", ""))[0],
                    "conference": conf, "conferenceName": LG.CONF_NAMES.get(conf, ("", ""))[0],
                    "rankDivision": seen[div], "rankConference": seen[conf]})
    return out


def playoff_run(fs: FranchiseSave, year: int, club: int) -> dict:
    """How the club's playoffs went. state: champion | lost (round, series 'W-L') | playing | missed | "" (not known yet)."""
    recs = records(fs, year, PLAYOFFS)
    cup = _trophy(fs, year, CUP)
    r = recs.get(club)
    if r is None:
        return {"state": "missed" if recs and cup is not None else "", "text": "MISSED PLAYOFFS" if recs else ""}
    if cup == club:
        return {"state": "champion", "round": 4, "record": f"{r['w']}-{r['l']}", "text": "STANLEY CUP CHAMPIONS"}
    if cup is None:
        return {"state": "playing", "record": f"{r['w']}-{r['l']}", "text": f"PLAYOFFS {r['w']}-{r['l']}"}
    rnd = min(3, r["w"] // 4)
    series = f"{r['w'] - 4 * rnd}-4"
    return {"state": "lost", "round": rnd + 1, "series": series, "record": f"{r['w']}-{r['l']}",
            "text": f"LOST {ROUND_NAMES[rnd]} {series}"}


def final(fs: FranchiseSave, year: int) -> dict | None:
    """{winner, loser, score} of the Cup final. The conference trophies name both clubs."""
    cup = _trophy(fs, year, CUP)
    if cup is None:
        return None
    loser = next((c for c in (_trophy(fs, year, WEST), _trophy(fs, year, EAST)) if c is not None and c != cup), None)
    r = records(fs, year, PLAYOFFS).get(loser)
    won = r["w"] - 12 if r else None
    return {"winner": cup, "loser": loser, "score": f"4-{won}" if won is not None and 0 <= won < 4 else ""}


def ahl_final(fs: FranchiseSave, year: int) -> dict | None:
    cup = _trophy(fs, year, AHL_CUP)
    if cup is None:
        return None
    return {"winner": cup, "loser": next((c for c in (_trophy(fs, year, a) for a in AHL_FINALISTS) if c not in (None, cup)), None)}


# ---------------------------------------------------------------------------------------------- players
def _stats(fs):
    store = fs.__dict__.setdefault("_season_rows", {})
    if "stats" not in store:
        store["stats"] = AW._parse(fs)
    return store["stats"]


def _was_there(p, year: int) -> bool:
    """Old enough to have played that season (a record can be handed to a new player once its owner is gone)."""
    return p is not None and (p.born is None or FIRST_YEAR + year - p.born.year >= MIN_AGE)


def skater_line(recs: list[dict]) -> dict:
    s = lambda k: sum(r[k] for r in recs)                                                              # noqa: E731
    return {"gp": s("gp"), "g": s("g"), "a": s("a"), "pts": s("g") + s("a"), "pm": s("pm")}


def goalie_line(recs: list[dict]) -> dict:
    s = lambda k: sum(r[k] for r in recs)                                                              # noqa: E731
    sa, ga, toi = s("sa"), s("ga"), s("toi")
    return {"gp": s("gp"), "w": s("w1") + s("w2") + s("w3"), "sv": (sa - ga) / sa if sa else None,
            "gaa": ga * 3600 / toi if toi else None, "so": s("g2b")}


def line(fs: FranchiseSave, pid: int, year: int, playoffs: bool = False, club: int | None = None) -> dict:
    """The player's NHL totals that season ({} when he has none), with one club or all of them."""
    n = clubs(fs)
    for kind, table, make in zip(("skater", "goalie"), _stats(fs), (skater_line, goalie_line)):
        recs = [r for t in ((4, 5, 6, 7) if playoffs else (0,)) for r in table.get((pid, FIRST_YEAR + year, t), [])
                if (r["club"] == club if club is not None else r["club"] < n)]
        if recs and sum(r["gp"] for r in recs):
            return {"kind": kind, **make(recs)}
    return {}


def scorers(fs: FranchiseSave, year: int, club: int, top: int = 3) -> list[dict]:
    """The club's leading scorers of that season: points, then goals, then fewer games."""
    by = {p.pid: p for p in fs.players}
    out = []
    for (pid, y, t), recs in _stats(fs)[0].items():
        if y == FIRST_YEAR + year and t == 0 and _was_there(by.get(pid), year):
            mine = [r for r in recs if r["club"] == club]
            if mine:
                out.append({"pid": pid, **skater_line(mine)})
    return sorted(out, key=lambda r: (-r["pts"], -r["g"], r["gp"], r["pid"]))[:top]


def top_goalie(fs: FranchiseSave, year: int, club: int) -> dict | None:
    """The club's goalie with the most games that season."""
    by = {p.pid: p for p in fs.players}
    out = [{"pid": pid, **goalie_line([r for r in recs if r["club"] == club])}
           for (pid, y, t), recs in _stats(fs)[1].items()
           if y == FIRST_YEAR + year and t == 0 and _was_there(by.get(pid), year) and any(r["club"] == club for r in recs)]
    return max(out, key=lambda r: (r["gp"], r["w"]), default=None)


def winner_player(fs: FranchiseSave, w: dict):
    """The award winner's player record, or None: a coach, a club, or a record that belongs to somebody else by now."""
    if w["award"] == "jack_adams" or w["playerid"] < 0:
        return None
    p = next((p for p in fs.players if p.pid == w["playerid"]), None)
    return p if p is not None and p.name.strip().lower() == w["player"].strip().lower() else None


# ---------------------------------------------------------------------------------------------- draft classes
def draft_classes(fs: FranchiseSave, least: int = 20) -> dict:
    """draft year -> the players taken who are in the save, in pick order; years with fewer than `least` are left out."""
    from . import frontoffice as FO
    out = {}
    for y, ps in FO._record_drafts(fs).items():
        if len(ps) >= least:
            out[y] = sorted(ps, key=lambda p: FO.u16(fs, p, FO.DRAFT_PICK))
    return out


# ---------------------------------------------------------------------------------------------- trades
def _trades_file(home, fid) -> Path | None:
    fid = re.sub(r"[^A-Za-z0-9_.-]", "_", str(fid or ""))
    return Path(home) / "trades" / f"{fid}.json" if fid.strip("._") else None


def _good(t) -> bool:
    try:
        datetime.date.fromisoformat(t["date"])
        return all(isinstance(t[s]["club"], int) and isinstance(t[s]["received"], list)
                   and all(isinstance(x, dict) for x in t[s]["received"]) for s in ("a", "b"))
    except (KeyError, TypeError, ValueError):
        return False


def _same(t) -> str:
    return json.dumps([t["date"], sorted([[t[s]["club"], t[s]["received"]] for s in ("a", "b")], key=str)], sort_keys=True)


def log_start(fs: FranchiseSave) -> str:
    """The first day the save's own log still covers completely ("" = it holds everything since the franchise began)."""
    log = [r["date"] for r in _rows(fs, "ubnj") if r["transaction"] != 19]
    cap = len(_rows(fs, "ubnj"))
    if not log or len(log) < cap:
        return ""
    return (LG.EPOCH + datetime.timedelta(days=min(log) + 1)).isoformat()


def trades(home, fid: str, fs: FranchiseSave, now: list[dict]) -> list[dict]:
    """Every trade known up to the save's day, newest first; `now` = the ones in the save's log (league.build_transactions).
    New ones are added to the manager's record. The save's own log always wins for the days it covers: a franchise can
    be continued from an older save, and then the trades of the abandoned days never happened."""
    now = [{"date": str(t["date"])[:10], **{s: {"club": t[s]["club"], "received": [dict(x) for x in t[s]["received"]]}
                                            for s in ("a", "b")}} for t in now if t["date"]]
    f, start = _trades_file(home, fid), log_start(fs)
    kept = []
    if f is not None:
        try:
            kept = [t for t in json.loads(f.read_text(encoding="utf-8")) if _good(t)]
        except (OSError, ValueError, TypeError):
            kept = []
    old = [t for t in kept if start and t["date"] < start]
    seen = {_same(t) for t in old}
    out = old + [t for t in now if _same(t) not in seen]
    if f is not None:
        have = {_same(t) for t in kept}
        add = [t for t in now if _same(t) not in have]
        if add:
            f.parent.mkdir(parents=True, exist_ok=True)
            tmp = f.with_name(f.name + ".tmp")
            tmp.write_text(json.dumps(sorted(kept + add, key=lambda t: t["date"]), ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, f)
    day = fs.date.isoformat() if fs.date else "9999"
    return sorted((t for t in out if t["date"] <= day), key=lambda t: t["date"], reverse=True)
