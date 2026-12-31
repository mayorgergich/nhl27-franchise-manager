"""Smart search (advice only): one-click player searches built from verified save data.

Presets are plain predicates over per-player facts (facts()); the context (context()) holds the league-wide parts
read once per load. Sources: player record bytes (projected copy +0x1cc, ceiling +0x1cf, tier +0x1d5, confidence
+0x1d2), contracts (frontoffice.contract), the game's trade value (trades), point streaks (TDB kxPF, real = stored -
128), the AI trading blocks (TDB ICxh player items), the
rookie store and the club's scouting reports (scouting). Presets marked hidden use values the game does not show
(they belong to the TRUE VALUES view once the manager has one shared view mode).
"""
from __future__ import annotations

import statistics
from collections import defaultdict

from . import frontoffice as fo
from . import scouting as SC
from .franchise import FranchiseSave, Player

HOT, COLD = 4, -8            # point streak cut-offs (hot >= +4 is about 3 % of skaters)

# key, label, hidden (needs true values), definition shown to the player
PRESETS = [
    ("hot", "HOT", False, "On a point streak of 4+ games."),
    ("cold", "COLD", False, "8+ games without a point."),
    ("breakouts", "BREAKOUTS", True, "Under 24, LOW confidence, ceiling 80+ and 8+ above his overall."),
    ("safe", "SAFE BETS", True, "25 or under, HIGH confidence, ceiling 85+."),
    ("growing", "GROWING NEXT SEASON", True, "Next season's rating at least 3 above today's."),
    ("decline", "DECLINE WATCH", True, "NHL, 30 or older, next season's rating below today's."),
    ("gems", "HIDDEN GEMS", True, "Central scouting ranks him 25+ places below his true rank."),
    ("unscouted", "NOT SCOUTED", False, "Undrafted prospect in central scouting's list your scouts have not reported on."),
    ("block", "ON AN AI BLOCK", False, "On another club's trading block."),
    ("sellhigh", "SELL HIGH", False, "Your club, 29 or older, trade value 20 %+."),
    ("bargains", "BARGAINS", False, "NHL, overall 80+, cap hit at most half the usual for his overall."),
    ("expiring", "EXPIRING", False, "NHL or AHL-affiliate contract that ends after this season (UFA at 27+, else RFA)."),
    ("callup", "READY FOR CALL-UP", True, "AHL player whose next-season rating beats the weakest NHL player at his position on the parent club."),
]
LABELS = {k: lab for k, lab, _, _ in PRESETS}
BY_LABEL = {lab: k for k, lab, _, _ in PRESETS}


def _group(p: Player) -> str:
    return "G" if p.kind == "goalie" else ("D" if p.pos == "D" else "F")


def streaks(fs: FranchiseSave) -> dict[int, dict]:
    """player id -> {'points', 'goals'}: the current streaks (+ games with, - games without). Values beyond a season's
    length are unused rows and skipped."""
    out: dict[int, dict] = {}
    try:
        t = fs.db.table("kxPF")
    except KeyError:
        return out
    for i in range(t.cur_records):
        pid, pts, gls = t.get(i, "XWot"), t.get(i, "gOSE") - 128, t.get(i, "CzCs") - 128
        if abs(pts) <= 90 and abs(gls) <= 90 and pid not in out:
            out[pid] = {"points": pts, "goals": gls}
    return out


def block_players(fs: FranchiseSave) -> dict[int, int]:
    """player id -> club row for the players on clubs' trading blocks (ICxh items of kind 2 with a player id;
    negative ids are draft picks). Values carry a +32768 bias."""
    items: dict = defaultdict(dict)
    try:
        t = fs.db.table("ICxh")
    except KeyError:
        return {}
    for i in range(t.cur_records):
        team, item, slot, val = (t.get(i, c) for c in ("gXCm", "eLrB", "wYJW", "XfbS"))
        items[(team, item)][slot] = val - 32768
    return {d[1]: team for (team, _), d in items.items() if d.get(0) == 2 and d.get(1, 0) > 0}


def context(fs: FranchiseSave) -> dict:
    """League-wide parts of the presets, read once per load."""
    mine = fs.controlled_team()
    store, _ = fo.scouting_for(fs)
    nhl_rows = set(range(fs.db.table("xLuM").cur_records))
    hits = defaultdict(list)
    for p in fs.players:
        if p.team_row in nhl_rows:
            hits[fo.byte(fs, p, 0x1C3)].append(fo.contract(fs, p)["capHit"])
    sb = fs.db.table("sbGR")
    parent = {}
    weakest = {}
    for row in nhl_rows:
        aff = sb.get(row, "TxsC") - 1 if "TxsC" in sb.f else -1
        if aff >= 0:
            parent[aff] = row
    for p in fs.players:
        if p.team_row in nhl_rows:
            k = (p.team_row, _group(p))
            o = fo.byte(fs, p, 0x1C3)
            weakest[k] = min(weakest.get(k, 99), o)
    return {"mine": mine.row if mine else None, "streaks": streaks(fs), "block": block_players(fs),
            "store": store, "reports": SC.scout_reports(fs),
            "median": {o: statistics.median(v) for o, v in hits.items() if len(v) >= 3},
            "parent": parent, "weakest": weakest, "nhl": nhl_rows}


def form(ctx: dict, p: Player) -> str:
    s = ctx["streaks"].get(p.pid)
    if not s or p.kind != "skater":
        return ""
    return "HOT" if s["points"] >= HOT else ("COLD" if s["points"] <= COLD else "")


def matches(fs: FranchiseSave, ctx: dict, p: Player, ovr: int, tv: int) -> list[str]:
    """The preset keys this player meets, with his live (possibly edited) overall and trade value."""
    age = p.age(fs.date) if fs.date else None
    proj, ceil = fo.byte(fs, p, 0x1CC), fo.byte(fs, p, fo.CEILING)
    tier, acc = fo.byte(fs, p, fo.TIER), fo.byte(fs, p, fo.ACCURACY)
    c = fo.contract(fs, p)
    st = ctx["store"].get(p.pid)
    out = []
    f = form(ctx, p)
    if f == "HOT":
        out.append("hot")
    elif f == "COLD":
        out.append("cold")
    if age is not None:
        if age < 24 and acc >= 4 and ceil >= 80 and ceil - ovr >= 8:
            out.append("breakouts")
        if age <= 25 and acc == 0 and ceil >= 85:
            out.append("safe")
        if age >= 30 and proj and proj < ovr and p.team_row in ctx["nhl"]:
            out.append("decline")
        if ctx["mine"] is not None and p.team_row == ctx["mine"] and age >= 29 and tv >= 20:
            out.append("sellhigh")
    if proj and proj >= ovr + 3:
        out.append("growing")
    if st is not None:
        if st["gap"] >= 25:
            out.append("gems")
        if p.pid not in ctx["reports"] and p.team_row is None and not fo.draft_info(fs, p):
            out.append("unscouted")
    club = ctx["block"].get(p.pid)
    if club is not None and club != ctx["mine"]:
        out.append("block")
    if p.team_row in ctx["nhl"] and ovr >= 80:
        med = ctx["median"].get(ovr)
        if med and c["capHit"] <= med / 2:
            out.append("bargains")
    if (p.team_row in ctx["nhl"] or p.team_row in ctx["parent"]) and c["years"] == 1:
        out.append("expiring")
    par = ctx["parent"].get(p.team_row)
    if par is not None and proj and proj > ctx["weakest"].get((par, _group(p)), 99):
        out.append("callup")
    return out
