"""Cap tools (advice only): what a buyout or a salary retention would do to a club's cap, by the
game's own rules (CODE: decoded from the game,
not yet seen in an in-franchise buyout). NHL 27 franchise has NO long-term injured reserve: injured players count in
full against the cap. Inputs are the save's verified contract data (frontoffice.contract: cap hit, years left incl.
this season) and the club's xLuM dead-cap arrays. Pure functions.
"""
from __future__ import annotations

import datetime
import struct

from . import frontoffice as fo
from .franchise import FranchiseSave, Player

BASIS = "the game's own rule (decoded from its code; no in-franchise buyout seen in a save yet)"
BUYOUT_YOUNG_AGE = 26        # under 26: a sixth of the cap hit a season, else a third, for twice the years left
BUYOUT_LIMIT_PCT = 10        # this season's buyout charges may not pass 10 % of the cap (TOO_MANY_BUYOUTS)
RETAIN_MAX_PCT = 50          # at most half of the cap hit
RETAIN_MAX_CONTRACTS = 3     # retained contracts a club may carry in a season
RETAIN_MAX_TOTAL_PCT = 15    # the club's retained total must stay below 15 % of the cap (this and next season)
RETAIN_PLAYER_MAX = 2        # a player may be retained on twice per contract (count at record +0x1B2)
RETAIN_GAP_DAYS = 75         # days between two retained trades of the same player (date at record +0x116)
LAST_RETAINED, RETAINED_COUNT = 0x116, 0x1B2
NO_LTIR = "No LTIR in NHL 27 franchise: injured players count in full against the cap."


def _seasons(fs: FranchiseSave, n: int) -> list[int]:
    caps = fo.cap_projection(fs, n)
    start = caps[0]["season"] if caps else (fs.date.year if fs.date.month >= 7 else fs.date.year - 1)
    return [start + k for k in range(n)]


def _dead(fs: FranchiseSave, club: int, key: str, offset: int = 0) -> int:
    """This club's retained salary ('retained'), retained-contract count ('nretained') or buyout charges ('cba') in
    the cap season `offset` seasons from now."""
    codes = fo._gm_codes(fs)
    i = fo.season_index(fs) + offset
    if not codes or club is None or club >= fs.db.table("xLuM").cur_records or i >= len(codes.get(key, [])):
        return 0
    return fs.db.table("xLuM").get(club, codes[key][i]) or 0


def _offseason(fs: FranchiseSave) -> bool:
    return fs.date is not None and 7 <= fs.date.month <= 9


def buyout(fs: FranchiseSave, p: Player, club: int | None = None) -> dict:
    """Buying the player out now: C = cap hit // 6 (under 26) or // 3, charged flat in each of twice the remaining
    seasons; this season's saving = cap hit - C. Refused when this season's buyout charges would pass 10 % of the cap
    or the club would be over the cap afterwards."""
    c = fo.contract(fs, p)
    years, hit = c["years"], c["capHit"]
    age = p.age(fs.date) if fs.date else None
    club = p.team_row if club is None else club
    if years < 1 or hit <= 0 or p.team_row is None:
        return {"possible": False, "why": "no contract to buy out", "basis": BASIS}
    young = age is not None and age < BUYOUT_YOUNG_AGE
    charge = hit // 6 if young else hit // 3
    rows = []
    for k, season in enumerate(_seasons(fs, 2 * years)):
        before = hit if k < years else 0
        rows.append({"season": season, "before": before, "charge": charge, "saving": before - charge})
    refusals = []
    pay = fo.payroll(fs, club) if club is not None else None
    if pay and pay["cap"]:
        if _dead(fs, club, "cba") + charge > pay["cap"] // 100 * BUYOUT_LIMIT_PCT:
            refusals.append("this season's buyouts would pass 10 % of the cap")
        nhl = sum(1 for x in fs.players if x.team_row == club)
        after = pay["total"] - (hit if p.team_row == club else max(0, hit - pay["burial"])) + charge
        if _offseason(fs) and p.team_row == club:
            ls = fo.league_salary(fs) or {}
            after += ls.get("rookieMax", 0) * max(0, 22 - (nhl - 1))
        if after > pay["cap"] + 4_000:
            refusals.append("the club would be over the cap afterwards")
    return {"possible": True, "basis": BASIS, "aav": hit, "years": years, "age": age,
            "fraction": "1/6" if young else "1/3", "payment": charge, "total": charge * 2 * years,
            "seasons": rows, "saving": hit - charge, "refusals": refusals, "allowed": not refusals}


def retention(fs: FranchiseSave, p: Player, pct: int, club: int | None = None) -> dict:
    """Trading the player while keeping pct % of his cap hit: what we keep each remaining season, what the other
    club takes on, and the game's refusals (half the cap hit at most; twice per contract; 3 retained contracts a
    club; the retained total below 15 % of the cap this and next season; 75 days between retained trades)."""
    c = fo.contract(fs, p)
    hit, years = c["capHit"], c["years"]
    pct = max(0, min(100, int(pct)))
    kept = hit * pct // 100
    club = p.team_row if club is None else club          # the NHL club (an AHL player belongs to his parent)
    r = fs.rec_bytes(p, original=True)
    used = _dead(fs, club, "nretained")
    refusals = []
    if pct > RETAIN_MAX_PCT:
        refusals.append("more than half of his cap hit")
    if r[RETAINED_COUNT] >= RETAIN_PLAYER_MAX:
        refusals.append("already traded twice with salary kept on this contract")
    if used + 1 > RETAIN_MAX_CONTRACTS:
        refusals.append(f"the club already carries {used} retained contracts")
    caps = fo.cap_projection(fs, 2)
    if caps:
        if _dead(fs, club, "retained") + kept >= caps[0]["cap"] * RETAIN_MAX_TOTAL_PCT // 100:
            refusals.append("retained salary this season would reach 15 % of the cap")
        if years > 1 and len(caps) > 1 and _dead(fs, club, "retained", 1) + kept >= caps[1]["cap"] * RETAIN_MAX_TOTAL_PCT // 100:
            refusals.append("retained salary next season would reach 15 % of the cap")
    last = struct.unpack_from("<H", r, LAST_RETAINED)[0]
    if last not in (0, 0xFFFF) and fs.date:                # u16 date, days since 1900 (assumed, as the report dates)
        since = (fs.date - (datetime.date(1900, 1, 1) + datetime.timedelta(days=last))).days
        if 0 <= since < RETAIN_GAP_DAYS:
            refusals.append(f"traded with salary kept {since} days ago (75 needed)")
    return {"basis": BASIS, "pct": pct, "aav": hit, "years": years, "kept": kept, "theirs": hit - kept,
            "seasons": _seasons(fs, max(1, years)), "contractsUsed": used, "contractsMax": RETAIN_MAX_CONTRACTS,
            "playerCount": r[RETAINED_COUNT], "refusals": refusals, "allowed": not refusals and years >= 1}
