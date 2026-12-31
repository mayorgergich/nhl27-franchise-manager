"""AI trade offers the player's club receives (advice only).

The save keeps them in TDB ZCdB (leaguetradeoffers, at most 10 rows; field codes
from the game dictionary): kFQG proposing club, hwpg receiving club, fdgg status (0-3), QfbC time accepted, five
assets per side (lWFR/Tbww/NfrP/GOnN/MekS = the proposer's, nIUa/thNr/DdOk/Mgeq/uQlZ = the receiver's), each
stored + 32768: a player id, a draft pick as -(year digit x 1000 + round x 100 + original club), or -1 for none.
Seen on a real save (Apr 12 2027): Anaheim offered Kreider, Boyd and its 3rd-round pick for two
Montreal 2nds; the picks' clubs put each side's assets with its own club. Picks are valued by the game's decoded
rule (nhl27core.picks; the original club's stored team status).
"""
from __future__ import annotations

from . import frontoffice as fo
from . import picks as PK
from . import trades
from . import tradebuilder as TB
from .franchise import FranchiseSave, Player

PRO = ("lWFR", "Tbww", "NfrP", "GOnN", "MekS")
REC = ("nIUa", "thNr", "DdOk", "Mgeq", "uQlZ")
BIAS = 32768


def _first_season(fs: FranchiseSave) -> int:
    """The franchise's first season (start year): today's cap season minus the cap-season index."""
    if fs.date is None:
        return 2026
    cap_season = fs.date.year if fs.date.month >= 7 else fs.date.year - 1
    return cap_season - fo.season_index(fs)


def _pick(fs: FranchiseSave, code: int) -> dict:
    """code = -((year - first season) x 1000 + round x 100 + original club): the year digit is absolute
    (CONFIRMED: 1 = 2027 in a franchise that started in 2026)."""
    c = -code
    ydigit, rnd, club = c // 1000, (c // 100) % 10, c % 100
    year = _first_season(fs) + ydigit
    team = fs.teams[club] if club < len(fs.teams) else None
    return {"kind": "pick", "code": code, "year": year, "round": rnd, "club": club,
            "text": f"{year} ROUND {rnd} PICK ({team.abbr if team else club})"}


def _asset(fs: FranchiseSave, by_pid: dict, stored: int):
    v = stored - BIAS
    if v == -1:                                  # an empty asset slot
        return None
    if v < -1:
        return _pick(fs, v)
    p = by_pid.get(v)
    return {"kind": "player", "player": p, "pid": v} if p else {"kind": "unknown", "pid": v}


def read_offers(fs: FranchiseSave) -> list[dict]:
    """Every offer in the save: proposer, receiver, status and both sides' assets."""
    try:
        t = fs.db.table("ZCdB")
    except KeyError:
        return []
    by_pid = {p.pid: p for p in fs.players}
    out = []
    for i in range(t.cur_records):
        side = {}
        for name, codes in (("pro", PRO), ("rec", REC)):
            side[name] = [a for a in (_asset(fs, by_pid, t.get(i, c)) for c in codes) if a]
        out.append({"index": t.get(i, "qEfv"), "from": t.get(i, "kFQG"), "to": t.get(i, "hwpg"),
                    "status": t.get(i, "fdgg"), "time": t.get(i, "QfbC"), "theyGive": side["pro"],
                    "theyAsk": side["rec"]})
    return out


def advise(fs: FranchiseSave, offer: dict) -> dict:
    """For the receiving club: the players' trade values both ways, both clubs' cap check if accepted, and a plain
    verdict on the player values (picks are listed without a value until their rule is decoded)."""
    mine, theirs = offer["to"], offer["from"]
    get = [a["player"] for a in offer["theyGive"] if a["kind"] == "player"]
    give = [a["player"] for a in offer["theyAsk"] if a["kind"] == "player"]
    val = {p.rec: trades.player_value(fs, p) for p in get + give}
    got = sum(val[p.rec]["raw"] for p in get)
    gave = sum(val[p.rec]["raw"] for p in give)
    picks_in = [a for a in offer["theyGive"] if a["kind"] == "pick"]
    picks_out = [a for a in offer["theyAsk"] if a["kind"] == "pick"]
    cap_mine = TB.cap_check(fs, mine, give, get)
    cap_theirs = TB.cap_check(fs, theirs, get, give)
    nxt = next((d["year"] for d in fo.draft_years(fs) if not d["done"]), fs.date.year if fs.date else 0)
    rank_map = PK.ranks(fs)
    for a in picks_in + picks_out:                        # the game's pick value (picks.py, stored team status)
        a["est"] = PK.pick_estimate(fs, a["year"], a["round"], a["club"], nxt, rank_map)
    got_picks = sum(a["est"]["value"] for a in picks_in)
    gave_picks = sum(a["est"]["value"] for a in picks_out)
    return {"values": val, "getRaw": got, "giveRaw": gave, "picksIn": picks_in, "picksOut": picks_out,
            "getTotal": got + got_picks, "giveTotal": gave + gave_picks,
            "capMine": cap_mine, "capTheirs": cap_theirs,
            "contracts": {p.rec: fo.contract(fs, p) for p in get + give}}
