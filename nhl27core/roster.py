"""Roster alerts (advice only: reads the save, never writes).

Ports of the game's rules:
- injuries: type +0x169 (1-44), severity +0x168 (1-4), days left +0x162, length +0x166, trainer evaluating +0x163,
  injury / return dates +0x0D2 / +0x0D4 (days since 1900-01-01, the game's calendar); day-to-day = days left <=
  MaxDaysForPlayable of the
  type (enhancedkernel T109 / T111). VERIFIED bytes; the left / right side is always left in NHL 27 (not shown).
- waivers (VERIFIED 29/29 send-downs): required unless no pro year (+0x128 < 0), no eligible year (+0x12C < 0) or the
  eligible year is after the league year; a recent clear (+0x126 set, +0x1B8 + today - +0x124 < 31) needs 10+ NHL
  games since (+0x1B9 > 9). Eligible year 0x03D421C0 incl. the 11-game rule (VERIFIED 119/119 where recomputed):
  the game recomputes it at the player's next NHL game, so the stored year is what it tests now.
- send-downs (VERIFIED-consistent 113/130): the lowest keep score goes down first (rating x a cut below 80, steeper
  when waiver-exempt; x position depth; x few-veterans bonus for waiver-required players). Age has no effect.
- call-ups (VERIFIED-consistent 76/85): the best-rated healthy AHL player of the missing group (F / D / G).
- claims (CODE; VERIFIED-consistent with the 2 claims and 34 clears in real saves): a CPU club claims a
  waived player when his raw trade value V >= R, R = 30 for a club whose need he fully fits; so V >= 30 = likely
  claimed, below = likely clears.
The game dresses the first 12 healthy F, 6 healthy D and 2 healthy G (T17 row 0); the NHL roster maximum is 23 healthy
players (in 5 saves no club has more than 23 healthy; every club above 23 carries injured players)."""
from __future__ import annotations

import datetime
import json
import struct
from collections import Counter
from pathlib import Path

from . import gamedata, asks as A
from . import fog
from . import frontoffice as fo
from . import smart
from . import trades
from .franchise import FranchiseSave, Player

EPOCH = A.GAME_EPOCH                       # days since 1900-01-01
_DATA = gamedata.load("injury.json")

# detailed type id (+0x169) 1-44 -> the injury as the game's loc keys name it (side dropped: always left in NHL 27)
NAMES = ["ABS", "RIBS", "BACK", "SHOULDER", "SHOULDER", "NECK", "CONCUSSION", "NOSE", "JAW", "FLU", "FOOT", "FOOT",
         "ANKLE", "ANKLE", "KNEE", "KNEE", "LEG", "LEG", "GROIN", "HIP", "HIP", "ARM", "ARM", "WRIST", "WRIST",
         "ELBOW", "ELBOW", "HAND", "HAND",
         "GROIN", "HIP", "COLLARBONE", "BACK", "CONCUSSION", "SHOULDER", "KNEE", "ANKLE", "TOE", "FOOT", "HAMSTRING",
         "FINGER", "WRIST", "THUMB", "HAND"]
SEVERITY = {1: "MINOR", 2: "MODERATE", 3: "SERIOUS", 4: "SEVERE"}      # manager words for 1-4, not the game's text

NHL_MAX = 23
DRESS = {"F": 12, "D": 6, "G": 2}
CLAIM_BAR = 30                       # R for a claiming club whose need he fully fits (difficulty table row 9)

GROUP = {0: "F", 1: "F", 2: "F", 3: "D", 4: "G"}        # +0x1AC: 0 C, 1 LW, 2 RW, 3 D, 4 G
POS4 = {0: 0, 1: 1, 2: 1, 3: 2, 4: 3}                    # C / W / D / G (keep-score depth rows)
DEPTH = {0: ([1, 2, 4, 7, 9], [150, 120, 100, 100, 100]), 1: ([2, 4, 8, 12, 16], [150, 120, 100, 100, 100]),
         2: ([2, 4, 6, 7, 10], [150, 120, 100, 100, 80]), 3: ([1, 2, 3, 4], [150, 100, 80, 70])}
# waiver exemption table (rodata 0x0DFDA080 skaters / 0x0DFD9FE0 goalies): age at signing -> (years, games)
EXEMPT = {False: {18: (5, 160), 19: (4, 160), 20: (3, 160), 21: (3, 80), 22: (3, 70), 23: (3, 60), 24: (2, 60),
                  25: (1, 1000)},
          True: {18: (6, 80), 19: (5, 80), 20: (4, 80), 21: (4, 60), 22: (4, 60), 23: (3, 60), 24: (2, 60),
                 25: (1, 1000)}}


def _s16(r: bytes, o: int) -> int:
    return struct.unpack_from("<h", r, o)[0]


def _u16(r: bytes, o: int) -> int:
    return struct.unpack_from("<H", r, o)[0]


def _date(v: int) -> datetime.date | None:
    return EPOCH + datetime.timedelta(days=v) if v else None


def today(fs: FranchiseSave) -> datetime.date:
    """The league date (WRGI type 0), the date the game's own rules use."""
    return A.league(fs)["date"]


def date_text(d: datetime.date | None) -> str:
    return d.strftime("%b %d").upper().replace(" 0", " ") if d else "–"


def group(p: Player) -> str:
    return "G" if p.kind == "goalie" else ("D" if p.pos == "D" else "F")


def short_name(p: Player) -> str:
    return f"{p.first[:1]}. {p.last}".upper()


# ------------------------------------------------------------------------------------------------ injuries
def injury(fs: FranchiseSave, p: Player, on: datetime.date | None = None) -> dict | None:
    """The player's current injury, or None."""
    r = fs.rec_bytes(p, original=True)
    det, left = r[0x169], r[0x162]
    if not det or not left:
        return None
    ti = _DATA["detailedToType"][det - 1] if 1 <= det <= len(_DATA["detailedToType"]) else None
    t = _DATA["types"].get(str(ti)) if ti else None
    playable = t["playable"] if t else 0
    on = on or today(fs)
    back = _date(_u16(r, 0xD4)) or on + datetime.timedelta(days=left)
    return {"type": det, "name": NAMES[det - 1] if 1 <= det <= len(NAMES) else "INJURY",
            "severity": r[0x168], "sevText": SEVERITY.get(r[0x168], ""), "daysLeft": left, "length": r[0x166],
            "dayToDay": left <= playable, "evaluating": r[0x163] > 0, "hurt": _date(_u16(r, 0xD2)), "back": back}


def injury_text(inj: dict) -> str:
    """'CONCUSSION · SEVERE · OUT 48 DAYS · BACK MAY 28' / 'KNEE · MINOR · DAY-TO-DAY'"""
    parts = [inj["name"], inj["sevText"]]
    if inj["dayToDay"]:
        parts.append(f"DAY-TO-DAY ({inj['daysLeft']} DAY{'S' if inj['daysLeft'] != 1 else ''})")
    else:
        parts += [f"OUT {inj['daysLeft']} DAY{'S' if inj['daysLeft'] != 1 else ''}", "BACK " + date_text(inj["back"])]
    if inj["evaluating"]:
        parts.append("TRAINER STILL EVALUATING")
    return " · ".join(x for x in parts if x)


def healthy(inj: dict | None) -> bool:
    """Available to dress: not injured, or day-to-day."""
    return inj is None or inj["dayToDay"]


# ------------------------------------------------------------------------------------------------ waivers
def eligible_year(r: bytes, year: int) -> tuple[int | None, str]:
    """0x03D421C0 as the game recomputes it at the player's next pro game: min(computed, stored)."""
    st = _s16(r, 0x12C)
    stored = None if st == -1 else st + 1900
    if stored is not None and stored <= year:
        return stored, "stored"
    g = r[0x1AC] == 4
    sy = r[0x154] + 1900 if r[0x154] != 0xFF else _s16(r, 0x12A) + 1900
    if r[0x170]:
        sy = 2026
    b = r[0x135] + 1900
    yrs, gms = EXEMPT[g][min(max(sy - b, 18), 25)]
    if _u16(r, 0x10C) > gms:
        v, how = year, "games"
    else:
        v, how = sy + yrs, "years"
    if v > year:
        this, last, two, three = r[0x197] + r[0x198], r[0x196], r[0x19A], r[0x199]
        age = year - b
        u9 = u7 = None
        if age < 19:
            u9, u7 = three + this + two + last, 0
        elif age == 19:
            u9, u7 = three + two + last, this
        elif age == 20:
            u9, u7 = three + two, last
        elif age == 21:
            u9, u7 = three, two
        elif age == 22:
            u9, u7 = 0, three
        if u9 is not None:
            if u9 >= 11:
                v, how = b + 21 + g, "11 games at 18"
            elif u7 > 10:
                v, how = b + 22 + g, "11 games at 19"
    if stored is not None and stored < v:
        return stored, how + " (stored)"
    return v, how


def waiver(fs: FranchiseSave, p: Player, year: int | None = None, day: int | None = None) -> dict:
    """Would he need waivers to be sent down today (0x03AA40A0)? {'required', 'why', 'from' (season start year he
    needs waivers from, when exempt by year), 'next' (the year the game sets at his next NHL game, when earlier)}"""
    r = fs.rec_bytes(p, original=True)
    lg = A.league(fs)
    year = lg["year"] if year is None else year
    day = (lg["date"] - EPOCH).days if day is None else day
    first, elig = _s16(r, 0x128), _s16(r, 0x12C)
    out = {"required": False, "why": "", "from": None, "next": None}
    if first < 0 or elig < 0:
        out["why"] = "NO PRO YEAR YET" if first < 0 else "NO ELIGIBLE YEAR SET"
        return out
    if elig + 1900 > year:
        out.update(why="EXEMPT", **{"from": elig + 1900})
        nxt, _ = eligible_year(r, year)
        if nxt is not None and nxt < elig + 1900:
            out["next"] = nxt
        return out
    stamp, cleared = struct.unpack_from("<HH", r, 0x124)
    if cleared != 0 and r[0x1B8] + day - stamp < 31:
        req = r[0x1B9] > 9
        out.update(required=req, why="CLEARED IN THE LAST 30 DAYS" + (" BUT 10+ NHL GAMES SINCE" if req else ""))
        return out
    out.update(required=True, why="NEEDS WAIVERS")
    return out


def season_text(y: int) -> str:
    return f"{y}-{(y + 1) % 100:02d}"


def keep_score(ovr: int, w: bool, pos4: int, pos_count: int, nwaiv: int) -> int:
    """0x03D176D0 slot 3: rating x rating cut (steeper below 80 for exempt players) x position
    depth x, for waiver-required players, a bonus when the roster has few of them."""
    v = ovr
    p = A.interp([36, 70, 79, 80, 99], [50, 70, 75, 100, 100] if w else [45, 55, 70, 100, 100], v)
    v = p * v // 100
    xs, ys = DEPTH[pos4]
    p = A.interp(xs, ys, pos_count)
    if p != 100:
        v = p * v // 100
    if w:
        p = A.interp([10, 14, 19, 23, 25], [150, 120, 100, 100, 100], nwaiv)
        if p != 100:
            v = p * v // 100
    return v


def claim(fs: FranchiseSave, p: Player) -> dict:
    """If waived: his raw trade value and whether a CPU club would likely claim him (V >= 30)."""
    v = trades.player_value(fs, p)["raw"]
    return {"value": v, "likely": v >= CLAIM_BAR}


# ------------------------------------------------------------------------------------------------ the club
def org(fs: FranchiseSave) -> tuple[int | None, int | None]:
    """(NHL club row, AHL affiliate row) of the user's club."""
    me = fs.controlled_team()
    if me is None:
        return None, None
    aff = [r for r in fog.own_org(fs) if r != me.row]
    return me.row, (aff[0] if aff else None)


def send_downs(fs: FranchiseSave, club: int, extra: list[Player] | None = None) -> list[dict]:
    """The NHL roster in the game's send-down order (lowest keep score first; ties: lower rating, higher cap hit).
    extra: players about to join it (the game's call-ups), scored as if already there."""
    lg = A.league(fs)
    day = (lg["date"] - EPOCH).days
    on = lg["date"]
    roster = [p for p in fs.players if p.team_row == club] + list(extra or [])
    recs = {p.rec: fs.rec_bytes(p, original=True) for p in roster}
    pc = Counter(POS4.get(recs[p.rec][0x1AC], 0) for p in roster)
    wv = {p.rec: waiver(fs, p, lg["year"], day) for p in roster}
    nw = sum(1 for w in wv.values() if w["required"])
    rows = []
    for p in roster:
        r = recs[p.rec]
        pos4 = POS4.get(r[0x1AC], 0)
        ovr = r[0x1C3]
        w = wv[p.rec]
        inj = injury(fs, p, on)
        row = {"rec": p.rec, "name": p.name.upper(), "short": short_name(p), "pos": p.pos, "group": group(p),
               "ovr": ovr, "age": p.age(on), "keep": keep_score(ovr, w["required"], pos4, pc[pos4], nw),
               "capHit": fo.contract(fs, p)["capHit"], "waiver": w, "injury": inj, "claim": None, "next": False}
        if w["required"]:
            row["claim"] = claim(fs, p)
        rows.append(row)
    rows.sort(key=lambda x: (x["keep"], x["ovr"], -x["capHit"]))
    seen = set()
    for x in rows:
        if x["group"] not in seen:
            seen.add(x["group"])
            x["next"] = True
    return rows


def callups(fs: FranchiseSave, affiliate: int | None) -> dict[str, list[dict]]:
    """The affiliate's healthy players per group, best rating first (the game's call-up order)."""
    out: dict[str, list[dict]] = {"F": [], "D": [], "G": []}
    if affiliate is None:
        return out
    on = today(fs)
    for p in fs.players:
        if p.team_row != affiliate:
            continue
        inj = injury(fs, p, on)
        if not healthy(inj):
            continue
        out[group(p)].append({"rec": p.rec, "name": p.name.upper(), "short": short_name(p), "pos": p.pos,
                              "ovr": fs.rec_bytes(p, original=True)[0x1C3], "age": p.age(on)})
    for g in out:
        out[g].sort(key=lambda x: -x["ovr"])
    return out


def injuries(fs: FranchiseSave, rows: set[int] | None = None) -> list[dict]:
    """Injured players (of the given club rows, or league-wide), longest out first."""
    on = today(fs)
    out = []
    for p in fs.players:
        if p.team_row is None or (rows is not None and p.team_row not in rows):
            continue
        inj = injury(fs, p, on)
        if inj:
            t = fs.teams[p.team_row] if p.team_row < len(fs.teams) else None
            out.append({**inj, "injury": inj["name"], "rec": p.rec, "name": p.name.upper(), "short": short_name(p),
                        "pos": p.pos, "abbr": t.abbr if t else "", "teamRow": p.team_row, "league": p.league})
    out.sort(key=lambda x: (-x["daysLeft"], x["name"]))
    return out


# ------------------------------------------------------------------------------------------------ alerts
# kind -> (feed order, tag)
KINDS = {"short": (0, "SHORT"), "roster": (1, "ROSTER"), "cap": (2, "CAP"), "wantsout": (3, "WANTS OUT"),
         "demand": (4, "DEMAND RISK"), "injury": (5, "INJURY"), "return": (6, "BACK"), "move": (7, "MOVE"),
         "morale": (8, "MORALE"), "hot": (9, "HOT"), "cold": (10, "COLD"), "contract": (11, "CONTRACT")}
TOP = ("short", "roster", "cap", "wantsout")       # always first: the dashboard shows only the top rows

# trade demands: the wants-out flag +0x191 = 199 while a player demands a trade (VERIFIED;
# withdrawn once morale reaches 60, CODE). Only the top two role grades can demand (F 0-1, D 10-11, G 19-20: the
# role grade of 0x038F1610, as the contract ask reads it), with a 99 % chance per monthly check (Oct-Mar) once morale
# is at or below 35, 30 or 25 for trait +0x1A2 values 7-8 / 9-10 (CODE).
WANTS_OUT, DEMAND_ROLES, DEMAND_WITHDRAW, DEMAND_NEAR = 199, {0, 1, 10, 11, 19, 20}, 60, 10


# the morale log (TDB jtRu = leagueplayermoralelog; VERIFIED reason names): the
# user's club and affiliate only, the last 500 changes in a ring. Fields: qFky player id, gXCm club, cfBH date (days
# since 1900-01-01), PEAs reason (pointer table 0x0EF591A0), FwUC part (0 team performance, 1 individual, 2 teammates,
# 3 management), qCLu change + 128, IOsJ friend id + 1. Per-game team-performance updates are not logged.
REASONS = ("NHL_CALL_UP AHL_SEND_DOWN DRESSED SCRATCHED JOIN_VIA_TRADE JOIN_FREE_AGENT MEETING_RESULT "
           "PLAYER_CONVERSATION MPG_UPDATE STAT_UPDATE CALL_UP_JITTERS NEW_TEAM_ANXIETY INJURED HEALED TEAM_MATES "
           "FRIENDSHIPS_NEW CALDER_CUP_WON CALDER_CUP_FAIL STANLEY_CUP_WON STANLEY_CUP_FAIL CALDER_CUP_FINALS_MADE "
           "STANLEY_CUP_FINALS_MADE PLAYOFF_ELIMINATION PLAYOFFS_QUALIFY PLAYOFFS_FAIL PRESIDENTS_TROPHY "
           "CONFERENCE_RANK_FIRST CONFERENCE_RANK_LAST DIVISION_RANK_LAST STANDINGS_RANK_LAST MADE_TEAM_CAPTAIN "
           "LOST_TEAM_CAPTAIN MADE_ASST_CAPTAIN LOST_ASST_CAPTAIN FRIEND_MOD_FA_OFFER_BOOST FRIEND_MOD_FA_OFFER_SUCCESS "
           "FRIEND_MOD_FA_OFFER_PENALTY FRIEND_MOD_RESIGN_OFFER_BOOST FRIEND_MOD_RESIGN_OFFER_SUCCESS "
           "FRIEND_MOD_RESIGN_OFFER_PENALTY FRIEND_MOD_RESIGN_PHASE_EXPIRE FRIEND_MOD_QUALIFY_OFFER_BOOST "
           "FRIEND_MOD_QUALIFY_PHASE_EXPIRE FRIEND_MOD_CUTTING_FRIEND_PENALTY FRIEND_MOD_TRADE_OFFER_ASK_FAIR "
           "FRIEND_MOD_TRADE_OFFER_ARRIVE FRIEND_MOD_TRADE_OFFER_DEPART FRIEND_MOD_TRADE_OFFER_ASK_PENALTY "
           "FRIEND_MOD_TRADE_OFFER_GIVE_PENALTY FRIEND_MOD_FRIEND_ARRIVE_ORG_BOOST FRIEND_MOD_FRIEND_LEAVE_ORG_PENALTY "
           "FRIEND_MOD_CONTRACT_EXTEND_BOOST MGMT_MOD_TEAM_SIGN_STAR_FA MGMT_MOD_TEAM_SIGN_QUALIGY_FA "
           "MGMT_MOD_TEAM_TRADE_AWAY_STAR MGMT_MOD_TEAM_TRADE_AWAY_QUALITY MGMT_MOD_TEAM_TRADE_FOR_STAR "
           "MGMT_MOD_TEAM_TRADE_FOR_QUALITY MGMT_MOD_TEAM_OFFER_SHEET_STAR MGMT_MOD_TEAM_OFFER_SHEET_QUALITY "
           "MGMT_MOD_TEAM_DID_DO_NOT_TRADE MGMT_MOD_TEAM_BAD_TEAM_CAPT_PENALTY MGMT_MOD_PLYR_RENEWAL_OFFER "
           "MGMT_MOD_PLYR_RENEWAL_COMPLETE MGMT_MOD_PLYR_PUT_ON_BLOCK MGMT_MOD_PLYR_TAKE_OFF_BLOCK "
           "MGMT_MOD_PLYR_SAME_ROLE_FWD MGMT_MOD_PLYR_SAME_ROLE_DEF MGMT_MOD_PLYR_SAME_ROLE_GOAL TEAM_CHEMISTRY").split()
REASON_TEXT = {
    "NHL_CALL_UP": "CALLED UP", "AHL_SEND_DOWN": "SENT DOWN", "DRESSED": "DRESSED", "SCRATCHED": "SCRATCHED",
    "JOIN_VIA_TRADE": "TRADED HERE", "JOIN_FREE_AGENT": "SIGNED HERE", "MEETING_RESULT": "TEAM MEETING",
    "PLAYER_CONVERSATION": "YOUR TALK", "MPG_UPDATE": "ICE TIME", "STAT_UPDATE": "STATS VS HIS ROLE",
    "CALL_UP_JITTERS": "CALL-UP JITTERS", "NEW_TEAM_ANXIETY": "NEW-TEAM NERVES", "INJURED": "INJURED",
    "HEALED": "HEALED", "TEAM_MATES": "TEAMMATES", "FRIENDSHIPS_NEW": "NEW FRIEND",
    "PLAYOFF_ELIMINATION": "ELIMINATED", "PLAYOFFS_QUALIFY": "MADE THE PLAYOFFS", "PLAYOFFS_FAIL": "MISSED THE PLAYOFFS",
    "STANLEY_CUP_WON": "WON THE CUP", "STANLEY_CUP_FINALS_MADE": "MADE THE FINAL", "PRESIDENTS_TROPHY": "PRESIDENTS' TROPHY",
    "CONFERENCE_RANK_FIRST": "FIRST IN THE CONFERENCE", "CONFERENCE_RANK_LAST": "LAST IN THE CONFERENCE",
    "DIVISION_RANK_LAST": "LAST IN THE DIVISION", "STANDINGS_RANK_LAST": "LAST IN THE LEAGUE",
    "MADE_TEAM_CAPTAIN": "NAMED CAPTAIN", "LOST_TEAM_CAPTAIN": "LOST THE C", "MADE_ASST_CAPTAIN": "NAMED ALTERNATE",
    "LOST_ASST_CAPTAIN": "LOST THE A", "FRIEND_MOD_CUTTING_FRIEND_PENALTY": "A FRIEND WAS CUT",
    "FRIEND_MOD_FRIEND_LEAVE_ORG_PENALTY": "A FRIEND LEFT", "FRIEND_MOD_FRIEND_ARRIVE_ORG_BOOST": "A FRIEND ARRIVED",
    "FRIEND_MOD_TRADE_OFFER_DEPART": "A FRIEND WAS TRADED AWAY", "FRIEND_MOD_TRADE_OFFER_ARRIVE": "A FRIEND WAS TRADED IN",
    "FRIEND_MOD_RESIGN_PHASE_EXPIRE": "A FRIEND WASN'T RE-SIGNED", "FRIEND_MOD_QUALIFY_PHASE_EXPIRE": "A FRIEND WASN'T QUALIFIED",
    "MGMT_MOD_TEAM_TRADE_AWAY_STAR": "CLUB TRADED A STAR", "MGMT_MOD_TEAM_TRADE_AWAY_QUALITY": "CLUB TRADED A GOOD PLAYER",
    "MGMT_MOD_TEAM_TRADE_FOR_STAR": "CLUB TRADED FOR A STAR", "MGMT_MOD_TEAM_TRADE_FOR_QUALITY": "CLUB TRADED FOR A GOOD PLAYER",
    "MGMT_MOD_TEAM_SIGN_STAR_FA": "CLUB SIGNED A STAR", "MGMT_MOD_TEAM_SIGN_QUALIGY_FA": "CLUB SIGNED A GOOD FREE AGENT",
    "MGMT_MOD_TEAM_BAD_TEAM_CAPT_PENALTY": "CAPTAIN OF A LOSING TEAM", "MGMT_MOD_PLYR_RENEWAL_OFFER": "RENEWAL OFFER",
    "MGMT_MOD_PLYR_RENEWAL_COMPLETE": "RE-SIGNED", "MGMT_MOD_PLYR_PUT_ON_BLOCK": "PUT ON THE TRADE BLOCK",
    "MGMT_MOD_PLYR_TAKE_OFF_BLOCK": "TAKEN OFF THE BLOCK", "MGMT_MOD_PLYR_SAME_ROLE_FWD": "SAME-ROLE SIGNING",
    "MGMT_MOD_PLYR_SAME_ROLE_DEF": "SAME-ROLE SIGNING", "MGMT_MOD_PLYR_SAME_ROLE_GOAL": "SAME-ROLE SIGNING",
    "TEAM_CHEMISTRY": "TEAM CHEMISTRY"}
LOW_MORALE = 50                  # below 50 morale costs ratings (moralekernel T25: -3 overall at 45; CODE)
REASON_DAYS = 30


def reason_text(code: int) -> str:
    name = REASONS[code] if 0 <= code < len(REASONS) else f"REASON {code}"
    return REASON_TEXT.get(name, name.replace("FRIEND_MOD_", "FRIEND: ").replace("MGMT_MOD_TEAM_", "CLUB: ")
                           .replace("MGMT_MOD_PLYR_", "").replace("_", " "))


def morale_log(fs: FranchiseSave) -> list[dict]:
    """The morale log's entries [{pid, team, day, reason, text, part, delta, friend}], cached on the save."""
    cached = getattr(fs, "_morale_log", None)
    if cached is not None:
        return cached
    out = []
    try:
        t = fs.db.table("jtRu")
        for i in range(t.cur_records):
            day = t.get(i, "cfBH")
            if not day:
                continue
            code = t.get(i, "PEAs")
            out.append({"slot": t.get(i, "qEfv"), "pid": t.get(i, "qFky"), "team": t.get(i, "gXCm"), "day": day, "reason": code,
                        "text": reason_text(code), "part": t.get(i, "FwUC"), "delta": t.get(i, "qCLu") - 128,
                        "friend": t.get(i, "IOsJ") - 1})
    except (KeyError, ValueError):
        out = []
    fs._morale_log = out
    return out


def _key(e: dict) -> tuple:
    return e["slot"], e["pid"], e["day"], e["reason"], e["delta"]


def new_log_entries(cur: FranchiseSave, prev: FranchiseSave) -> list[dict] | None:
    """The log rows written since `prev` (same ring slot and content = the same row), or None when the two logs share
    no row (another franchise, or the ring has turned over completely): then use a date window."""
    old = {_key(e) for e in morale_log(prev)}
    now = morale_log(cur)
    fresh = [e for e in now if _key(e) not in old]
    return fresh if old and len(fresh) < len(now) else None


MORALE_PARTS = (("TEAM RESULTS", 30), ("HIS OWN PLAY", 45), ("TEAMMATES", 5), ("MANAGEMENT", 20))


def morale_parts(before: bytes, after: bytes) -> list[tuple[str, int]]:
    """How each weighted morale part (+0x18C.., VERIFIED) moved between two records; the biggest drops first."""
    a, b = struct.unpack_from("<4b", before, 0x18C), struct.unpack_from("<4b", after, 0x18C)
    d = [(n, int(y * w / 100) - int(x * w / 100)) for (n, w), x, y in zip(MORALE_PARTS, a, b)]
    return sorted((x for x in d if x[1] < 0), key=lambda x: x[1])


def morale_reasons(fs: FranchiseSave, pid: int, after_day: int | None = None, until_day: int | None = None,
                   top: int = 2, entries: list[dict] | None = None) -> list[tuple[str, int]]:
    """The logged changes of one player in (after_day, until_day] (or among `entries`), summed per reason; the biggest
    drops first."""
    tot: dict[str, int] = {}
    for e in (entries if entries is not None else morale_log(fs)):
        if e["pid"] != pid or (after_day is not None and e["day"] <= after_day) or \
                (until_day is not None and e["day"] > until_day):
            continue
        tot[e["text"]] = tot.get(e["text"], 0) + e["delta"]
    return sorted(((k, v) for k, v in tot.items() if v < 0), key=lambda x: x[1])[:top]


def reasons_text(rs: list[tuple[str, int]]) -> str:
    return ", ".join(f"{k} {v}" for k, v in rs)


def demand_line(r: bytes) -> int:
    t = r[0x1A2]
    return 25 if t >= 9 else 30 if t >= 7 else 35


def morale_flags(fs: FranchiseSave, p: Player) -> dict:
    """{'morale', 'wantsOut', 'canDemand' (top-two role grade), 'line' (his demand line)}"""
    r = fs.rec_bytes(p, original=True)
    return {"morale": trades.morale_value(r), "wantsOut": r[0x191] == WANTS_OUT,
            "canDemand": A.worth_role(fs, p)[1] in DEMAND_ROLES, "line": demand_line(r)}


def _alert(kind: str, p: Player | None, text: str, new: bool = False, sub: int = 0) -> dict:
    o, tag = KINDS[kind]
    return {"kind": kind, "tag": tag, "rec": p.rec if p else -1, "name": p.name.upper() if p else "",
            "short": short_name(p) if p else "", "text": text, "new": new,
            # short-handed / roster limit / cap / wants out first, then what is new
            "order": (0 if kind in TOP else (1 if new else 2), o, sub)}


def alerts(fs: FranchiseSave) -> list[dict]:
    """What stands now on the user's club and affiliate: short-handed groups and the call-up the game makes, the
    23-man limit, the cap (this season and next), injuries, hot / cold skaters, final-year contracts."""
    club, aff = org(fs)
    if club is None:
        return []
    on = today(fs)
    out: list[dict] = []
    nhl = [p for p in fs.players if p.team_row == club]
    inj = {p.rec: injury(fs, p, on) for p in fs.players if p.team_row in (club, aff)}
    up = callups(fs, aff)
    by_rec = {p.rec: p for p in fs.players}
    called: list[Player] = []
    for g, need in DRESS.items():
        have = sum(1 for p in nhl if group(p) == g and healthy(inj.get(p.rec)))
        if have < need:
            word = {"F": "FORWARDS", "D": "DEFENSEMEN", "G": "GOALIES"}[g]
            nxt = up[g][:need - have] or (up["D" if g == "F" else "F"][:need - have] if g != "G" else [])
            called += [by_rec[x["rec"]] for x in nxt]
            who = ", ".join(f"{x['short']} ({x['pos']} {x['ovr']})" for x in nxt)
            out.append(_alert("short", None, f"{have} HEALTHY {word} ({need} DRESS)" +
                              (f": THE GAME CALLS UP {who}" if who else ": NOBODY HEALTHY ON THE AFFILIATE"), sub=need))
    # the 23 counts healthy players: in 5 saves no club ever has more than 23 healthy, and every club above 23 carries
    # injured players. So a send-down comes when the healthy count passes 23, e.g. when an injured player returns.
    # the call-ups above join the healthy count first.
    out_now = sorted(((inj[p.rec]["back"], p) for p in nhl if not healthy(inj.get(p.rec))), key=lambda x: (x[0], x[1].rec))
    fit = len(nhl) - len(out_now) + len(called)
    if fit > NHL_MAX or (out_now and fit + len(out_now) > NHL_MAX):
        order = send_downs(fs, club, called)
        n, when, back = fit, None, set()
        if fit <= NHL_MAX:                                   # the first return that takes the healthy count past 23
            for d, p in out_now:
                n += 1
                back.add(p.rec)
                if n > NHL_MAX:
                    when = (d, p)
                    break
        still_out = {p.rec for _, p in out_now} - back
        first = next((x for x in order if x["rec"] not in still_out), None)
        if when:
            txt = (f"WHEN {short_name(when[1])} RETURNS ({date_text(when[0])}) YOU HAVE {n} HEALTHY"
                   f"{' WITH THE CALL-UPS' if called else ''}, {n - NHL_MAX} OVER {NHL_MAX}")
        else:
            txt = f"{fit} HEALTHY ON THE NHL ROSTER{' WITH THE CALL-UPS' if called else ''}, {fit - NHL_MAX} OVER {NHL_MAX}"
        if first:
            txt += (f": THE GAME SENDS DOWN THE LOWEST KEEP SCORE, {first['short']} ({first['pos']} {first['ovr']}, "
                    + ("NEEDS WAIVERS" + (", LIKELY CLAIMED" if first["claim"] and first["claim"]["likely"] else ", LIKELY CLEARS")
                       if first["waiver"]["required"] else "NO WAIVERS") + ")")
        out.append(_alert("roster", None, txt))
    try:
        sh = fo.cap_sheet(fs, club)
        sp = sh["payroll"].get("space")
        if sp is not None and sp < 0:
            out.append(_alert("cap", None, f"OVER THE CAP BY {_money(-sp)}"))
        nxt = sh["seasons"][1] if len(sh.get("seasons", [])) > 1 else None
        if nxt and nxt.get("space") is not None and nxt["space"] < 0:
            out.append(_alert("cap", None, f"{season_text(nxt['season'])}: COMMITTED {_money(nxt['committed'])}, "
                                           f"{_money(-nxt['space'])} OVER THE CAP", sub=1))
    except Exception:                                        # noqa: BLE001 (alerts never block the page)
        pass
    for p in fs.players:
        if p.team_row in (club, aff) and inj.get(p.rec):
            i = inj[p.rec]
            where = "" if p.team_row == club else " (AHL)"
            out.append(_alert("injury", p, injury_text(i) + where, sub=-i["daysLeft"]))
    for p in nhl:
        m = morale_flags(fs, p)
        if m["wantsOut"]:
            out.append(_alert("wantsout", p, f"HAS DEMANDED A TRADE · MORALE {m['morale']} (THE DEMAND IS WITHDRAWN "
                                             f"AT {DEMAND_WITHDRAW})", sub=m["morale"]))
        elif m["canDemand"] and m["morale"] <= m["line"] + DEMAND_NEAR:
            txt = (f"MORALE {m['morale']}: AT HIS TRADE-DEMAND LINE ({m['line']}); THE GAME CHECKS MONTHLY, OCT-MAR"
                   if m["morale"] <= m["line"] else
                   f"MORALE {m['morale']}, {m['morale'] - m['line']} ABOVE HIS TRADE-DEMAND LINE ({m['line']})")
            out.append(_alert("demand", p, txt + " · TOP-ROLE PLAYERS ONLY", sub=m["morale"]))
    flagged = {a["rec"] for a in out if a["kind"] in ("wantsout", "demand")}
    today_no = (on - EPOCH).days
    for p in nhl:
        if p.rec in flagged:
            continue
        m = trades.morale_value(fs.rec_bytes(p, original=True))
        if m < LOW_MORALE:
            rs = morale_reasons(fs, p.pid, today_no - REASON_DAYS, today_no)
            out.append(_alert("morale", p, f"MORALE {m}, BELOW {LOW_MORALE} IT COSTS RATINGS · "
                                           + (f"LAST {REASON_DAYS} DAYS: {reasons_text(rs)}" if rs else
                                              f"NO LOGGED DROP IN {REASON_DAYS} DAYS"), sub=m))
    st = smart.streaks(fs)
    for p in nhl:
        s = st.get(p.pid)
        if p.kind == "skater" and s:
            if s["points"] >= smart.HOT:
                out.append(_alert("hot", p, f"POINT IN {s['points']} STRAIGHT GAMES", sub=-s["points"]))
            elif s["points"] <= smart.COLD:
                out.append(_alert("cold", p, f"{-s['points']} GAMES WITHOUT A POINT", sub=s["points"]))
    last = []
    for p in nhl:
        c = fo.contract(fs, p)
        if c["years"] == 1:
            r = fs.rec_bytes(p, original=True)
            last.append((-r[0x1C3], p))
            if r[0x158] in (1, 2):                           # patience counter (+0x158, last contract year only)
                out.append(_alert("contract", p, f"FINAL YEAR · {_money(c['capHit'])} · OUT OF PATIENCE: HIS REFUSALS "
                                                 "NOW SAY 'TEST FREE AGENCY'; A GOOD OFFER STILL SIGNS", sub=-r[0x1C3]))
    if last:
        last.sort(key=lambda x: (x[0], x[1].last))
        out.append(_alert("contract", None, f"{len(last)} NHL PLAYER{'S' if len(last) > 1 else ''} IN THE FINAL "
                                            f"CONTRACT YEAR: " + ", ".join(p.last.upper() for _, p in last), sub=1))
    out.sort(key=lambda a: a["order"])
    return out


def changes(cur: FranchiseSave, prev: FranchiseSave) -> list[dict]:
    """What changed on the user's club and affiliate since an earlier save of the same franchise: new injuries,
    returns, players who joined or left (trades, signings, call-ups, send-downs, waivers), skaters who went hot or
    cold, morale drops of 10+."""
    club, aff = org(cur)
    if club is None:
        return []
    pclub, paff = org(prev)
    own, pown = {club, aff} - {None}, {pclub, paff} - {None}
    key = lambda p: (p.first, p.last, p.born.isoformat() if p.born else "", p.kind)    # noqa: E731 (history.player_key)
    pmap = {key(q): q for q in prev.players}
    on, pon = today(cur), today(prev)
    cst, pst = smart.streaks(cur), smart.streaks(prev)
    fresh = new_log_entries(cur, prev)
    out: list[dict] = []
    seen = set()
    for p in cur.players:
        k = key(p)
        q = pmap.get(k)
        seen.add(k)
        mine, was = p.team_row in own, q is not None and q.team_row in pown
        if not (mine or was):
            continue
        if mine and not was:
            src = (q.team or "FREE AGENCY").upper() if q is not None else "NEW TO THE LEAGUE"
            out.append(_alert("move", p, f"JOINED {cur.teams[p.team_row].abbr} FROM {src}", True))
        elif was and not mine:
            out.append(_alert("move", p, f"LEFT FOR {(p.team or 'FREE AGENCY').upper()}", True))
        elif p.team_row != q.team_row and q.team_row is not None:
            out.append(_alert("move", p, "CALLED UP" if p.team_row == club else "SENT DOWN TO THE AHL", True))
        if not mine:
            continue
        i = injury(cur, p, on)
        j = injury(prev, q, pon) if q is not None else None
        if i and (not j or i["hurt"] != j["hurt"]):
            out.append(_alert("injury", p, "NEW: " + injury_text(i), True, sub=-i["daysLeft"]))
        elif j and not i:
            out.append(_alert("return", p, f"BACK FROM HIS {j['name']} INJURY", True))
        if q is not None and p.kind == "skater" and p.team_row == club:
            a, b = cst.get(p.pid), pst.get(q.pid)
            if a and a["points"] >= smart.HOT and not (b and b["points"] >= smart.HOT):
                out.append(_alert("hot", p, f"NOW HOT: POINT IN {a['points']} STRAIGHT GAMES", True))
            elif a and a["points"] <= smart.COLD and not (b and b["points"] <= smart.COLD):
                out.append(_alert("cold", p, f"NOW COLD: {-a['points']} GAMES WITHOUT A POINT", True))
        if q is not None and p.team_row == club and cur.rec_bytes(p, original=True)[0x191] == WANTS_OUT \
                and prev.rec_bytes(q, original=True)[0x191] != WANTS_OUT:
            out.append(_alert("wantsout", p, "NEW: HE HAS DEMANDED A TRADE", True))
        if q is not None:
            m, n = trades.morale_value(cur.rec_bytes(p, original=True)), trades.morale_value(prev.rec_bytes(q, original=True))
            if n - m >= 10:
                rs = (morale_reasons(cur, p.pid, entries=fresh) if fresh is not None else
                      morale_reasons(cur, p.pid, (pon - EPOCH).days, (on - EPOCH).days))
                why = (reasons_text(rs) if rs else "BY PART: " + reasons_text(
                    morale_parts(prev.rec_bytes(q, original=True), cur.rec_bytes(p, original=True))[:2]))
                out.append(_alert("morale", p, f"MORALE DOWN {n} → {m}: {why}", True, sub=m - n))
    for k, q in pmap.items():
        if k not in seen and q.team_row in pown:
            out.append(_alert("move", None, f"{q.name.upper()} IS NO LONGER IN THE LEAGUE (RETIRED OR RELEASED)", True))
    out.sort(key=lambda a: a["order"])
    return out


def _money(v: int) -> str:
    return f"${v / 1e6:.3f}M" if abs(v) >= 1_000_000 else f"${v // 1000}K"
