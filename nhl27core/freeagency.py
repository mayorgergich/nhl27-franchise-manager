"""Free agency (advice only): the free-agent pool, the RFAs other clubs hold (offer-sheet targets) and
what each would do for the club.

The pool is every player with no club, no rights holder (frontoffice.rights_club) and not in central scouting's
draft-eligible list (scouting.rookie_store); the record still carries his last contract's cap hit (+0xA0), shown as
a reference. The contract ask is the game's (nhl27core.asks, an exact port: 0 differences
over 9,358 asks on 7 saves and dates); CPU clubs usually offer 76-142 % of it.
Upgrade = his overall (or next season's, the projected copy +0x1CC) minus the weakest NHL player at his position
group on the club.
GAME VIEW (game=True): with fog of war on, overall, potential and trade value are what the club's
pro scouting reports show (nhl27core.fog, with the doubt tag), next season's rating is hidden, and the pool's 70+ cut
uses the reported overall (unscouted players are counted, not listed).
"""
from __future__ import annotations

from . import asks as AK
from . import fog as FOG
from . import frontoffice as fo
from . import scouting as RS
from . import trades
from .franchise import FranchiseSave, Player

NHL_READY = 70          # default pool cut: overall 70+
UNDRAFTED_MIN_AGE = 20  # younger undrafted players are still draft prospects (later classes are not in the store yet)


def group(p: Player) -> str:
    return "G" if p.kind == "goalie" else ("D" if p.pos == "D" else "F")


def needs(fs: FranchiseSave, club: int) -> dict:
    """The club's NHL roster by group (count, weakest overall and who), and its cap room this season and next."""
    out = {g: {"count": 0, "weakest": None, "weakestName": ""} for g in ("F", "D", "G")}
    for p in fs.players:
        if p.team_row != club:
            continue
        g = out[group(p)]
        g["count"] += 1
        o = fo.byte(fs, p, 0x1C3)
        if g["weakest"] is None or o < g["weakest"]:
            g["weakest"], g["weakestName"] = o, p.name
    cs = fo.cap_sheet(fs, club, 2)
    seasons = cs["seasons"]
    cnt, capn = cs.get("counted"), (seasons[0]["cap"] if seasons else None)
    now = (capn - cnt["counted"]) if cnt is not None and capn is not None else (seasons[0]["space"] if seasons else None)
    return {"groups": out, "spaceNow": now,
            "spaceNext": seasons[1]["space"] if len(seasons) > 1 else None,
            "capNow": seasons[0]["cap"] if seasons else None, "nhl": cs["roster"]["nhl"],
            "contracts": sum(1 for r in cs["players"] if r["league"] in ("NHL", "AHL")),
            "minimum": fo.league_minimum(fs)}


def _row(fs: FranchiseSave, p: Player, nd: dict, rights: int | None = None, game: bool = False) -> dict:
    o = fo.byte(fs, p, 0x1C3)
    proj = fo.byte(fs, p, 0x1CC)
    g = group(p)
    weakest = nd["groups"][g]["weakest"]
    a = AK.ask(fs, p)
    row = {"rec": p.rec, "name": p.name, "pos": p.pos, "group": g, "age": p.age(fs.date),
           "lastHit": fo.contract(fs, p)["capHit"], "rightsClub": rights, "ask": a["aav"], "askYears": a["years"],
           "askInfo": a}
    if game:
        gv = FOG.game_view(fs, p)
        ov, t, c, w = gv["overall"], gv["tier"], gv["conf"], gv.get("worth")
        shown = ov["v"] if ov["tag"] != 3 else -1
        tv = trades.bar_percent(w["v"]) if w and w["tag"] != 3 else None
        row.update({"ovr": shown, "ovrMark": FOG.MARK[ov["tag"]], "next": None,
                    "upgrade": (shown - weakest) if weakest is not None and shown >= 0 else None, "upgradeNext": None,
                    "tv": tv, "tvMark": FOG.MARK[w["tag"]] if w else "",
                    "potential": ("?" if t["tag"] == 3 else
                                  f"{fo.tier_text(t['v'], g)}{FOG.MARK[t['tag']]} · {fo.acc_text(c['v'])}"),
                    "fogged": gv["fogged"]})
        return row
    tier, acc = fo.byte(fs, p, fo.TIER), fo.byte(fs, p, fo.ACCURACY)
    row.update({"ovr": o, "ovrMark": "", "next": proj or o,
                "upgrade": (o - weakest) if weakest is not None else None,
                "upgradeNext": ((proj or o) - weakest) if weakest is not None else None,
                "tv": trades.player_value(fs, p)["percent"], "tvMark": "",
                "potential": f"{fo.tier_text(tier, g)} · {fo.acc_text(acc)}", "fogged": False})
    return row


def _free(fs: FranchiseSave, p: Player, eligible) -> bool:
    return (p.team_row is None and fo.rights_club(fs, p) is None and p.pid not in eligible
            and not (fo.draft_info(fs, p) is None and (p.age(fs.date) or 0) < UNDRAFTED_MIN_AGE))


def pool(fs: FranchiseSave, club: int, min_ovr: int = NHL_READY, game: bool = False) -> list[dict]:
    """Unrestricted free agents (no club, no rights holder) at or above min_ovr, best overall first. game=True: as the
    game shows them (the cut on the reported overall; unscouted players left out, see unscouted())."""
    nd = needs(fs, club)
    eligible = RS.rookie_store(fs)                    # draft-eligible prospects are not free agents
    if game:
        rows = [_row(fs, p, nd, game=True) for p in fs.players if _free(fs, p, eligible)]
        rows = [r for r in rows if r["ovr"] >= min_ovr]
    else:
        rows = [_row(fs, p, nd) for p in fs.players if _free(fs, p, eligible) and fo.byte(fs, p, 0x1C3) >= min_ovr]
    return sorted(rows, key=lambda r: (-r["ovr"], r["age"] or 99))


def unscouted(fs: FranchiseSave) -> int:
    """Free agents the club's pro scouting has no overall for (fog of war on)."""
    eligible = RS.rookie_store(fs)
    return sum(1 for p in fs.players if _free(fs, p, eligible) and FOG.game_view(fs, p)["overall"]["tag"] == 3)


def offer_sheet_targets(fs: FranchiseSave, club: int, game: bool = False) -> list[dict]:
    """RFAs whose rights another club holds (an offer sheet makes their club match or take compensation)."""
    nd = needs(fs, club)
    rows = []
    for p in fs.players:
        rc = fo.rights_club(fs, p)
        if rc is not None and rc != club and fo.rights_kind(fs, p) == "RFA":
            rows.append(_row(fs, p, nd, rights=rc, game=game))
    return sorted(rows, key=lambda r: (-r["ovr"], r["age"] or 99))


def later_asks(fs: FranchiseSave, p: Player) -> list[dict]:
    """The ask on the next price-drop dates of this free-agent period: Jul 24 (multi-year
    asks turn into 1 year), Aug 15, Sep 28 in the summer; Dec 1, Mar 19, Jun 22 in the season."""
    import datetime
    d0 = AK.league(fs)["date"]
    if d0.month >= 7 and d0.month <= 9:
        dates = [datetime.date(d0.year, 7, 24), datetime.date(d0.year, 8, 15), datetime.date(d0.year, 9, 28)]
    else:
        y = d0.year if d0.month >= 10 else d0.year - 1
        dates = [datetime.date(y, 12, 1), datetime.date(y + 1, 3, 19), datetime.date(y + 1, 6, 22)]
    out = []
    for d in dates:
        if d > d0:
            a = AK.ask(fs, p, d)
            out.append({"date": d, "aav": a["aav"], "years": a["years"], "calPct": a["calPct"]})
    return out
