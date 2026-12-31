"""Morale (advice only, never writes).

- The four parts (player record, signed bytes; VERIFIED): +0x18C team results 30 %, +0x18D his own play 45 %,
  +0x18E teammates 5 %, +0x18F management 20 % (+0x190 amenities, weight 0, always 0); overall = sum of
  trunc(part x weight / 100) (trades.morale_value; VERIFIED on every player of 15 saves).
- What morale does to ratings (CODE, moralekernel T25; sign VERIFIED on 96 % of stored rating differences): overall
  change = interp(morale) -8 ... +3, scaled by his overall (negatives x 50-100 %, positives x 75 % from overall 70).
- Per-game team results (VERIFIED, playermorale T38): win / loss / OT-SO loss by the "drive to win" trait
  +0x19F; there is no log row for these.
- Trade demands: roster.morale_flags (wants out +0x191 = 199 VERIFIED; the demand rule CODE).
- Team morale = floor(mean overall morale of the club's players) (VERIFIED as sbGR.sppJ - 1 at its last refresh).
- Personality +0x1A5: the game's seven templates (names NAME-BASED from TXT_PERSONALITY_TYPE_SUMMARY_*).
- The morale log (jtRu, roster.morale_log): the user's org only, a 500-row ring. Friend links are the log rows that
  name a friend (reasons 34-51): the game's friendship list itself is not decoded."""
from __future__ import annotations

import json
import math
import struct
from pathlib import Path

from . import gamedata, roster as RO
from . import trades
from .franchise import FranchiseSave, Player

_D = gamedata.load("morale.json")
T25 = _D["t25"]
GAMES = _D["games"]
PARTS = (("TEAM RESULTS", 0x18C, 30), ("HIS OWN PLAY", 0x18D, 45), ("TEAMMATES", 0x18E, 5), ("MANAGEMENT", 0x18F, 20))
PERSONALITY = ("LEADER", "PROFESSIONAL", "PASSIONATE", "WELL-ROUNDED", "CAREFREE", "EMOTIONAL", "OUTSPOKEN")
WITHDRAW = RO.DEMAND_WITHDRAW            # 60
BANDS = ((70, "HAPPY"), (50, "OK"), (36, "UNHAPPY"), (0, "ANGRY"))   # manager words: 50-70 costs nothing, <= 35 demand line


def band(m: int) -> str:
    return next(w for lo, w in BANDS if m >= lo)


def parts(r: bytes) -> list[dict]:
    """[{name, value 0-99, weight, points}] of one record; points add up to the overall."""
    v = struct.unpack_from("<4b", r, 0x18C)
    return [{"name": n, "value": x, "weight": w, "points": int(x * w / 100)} for (n, _, w), x in zip(PARTS, v)]


def rating_effect(morale: int, ovr: int) -> int:
    """Overall points morale adds or takes (moralekernel T25, 0x03D20110; CODE, about)."""
    mod = trades._interp(T25["morale"], T25["change"], max(0, min(100, morale)), clamp=True)
    if mod == 0:
        return 0
    scale = trades._interp(T25["ovr"], T25["neg"] if mod < 0 else T25["pos"], max(0, min(100, ovr)), clamp=True)
    return int(mod * scale / 100)


def per_game(trait1: int, status: int = 0) -> dict:
    """What one game's result does to the team-results part of a player with this "drive to win" trait (+0x19F,
    1-10): regular season and playoffs (playermorale T38 events 14-16 / 4-6)."""
    t = max(1, min(10, trait1)) - 1
    s = max(0, min(3, status))
    return {k: int(e["base"][s] * e["mult"][t] / 100) for k, e in GAMES.items()}


def team_morale(fs: FranchiseSave) -> dict[int, int]:
    """club row -> floor(mean overall morale of its players) (the game's team morale at a refresh), cached."""
    cached = getattr(fs, "_team_morale", None)
    if cached is not None:
        return cached
    tot: dict[int, list[int]] = {}
    for p in fs.players:
        if p.team_row is not None:
            tot.setdefault(p.team_row, []).append(trades.morale_value(fs.rec_bytes(p, original=True)))
    fs._team_morale = out = {t: math.floor(sum(v) / len(v)) for t, v in tot.items() if v}
    return out


def stored_team_morale(fs: FranchiseSave) -> dict[int, int]:
    """club row -> the game's own team morale (sbGR.sppJ - 1) as of its last refresh."""
    t = fs.db.table("sbGR")
    return {i: t.get(i, "sppJ") - 1 for i in range(t.cur_records)}


def league_rank(fs: FranchiseSave, club: int) -> tuple[int, int]:
    """(rank 1 = happiest, of n NHL clubs) by team morale."""
    n = fs.db.table("xLuM").cur_records
    tm = team_morale(fs)
    vals = sorted((v for t, v in tm.items() if t < n), reverse=True)
    mine = tm.get(club)
    return (vals.index(mine) + 1 if mine is not None else 0), len(vals)


def demand(fs: FranchiseSave, p: Player) -> dict:
    """{state: wantsout | risk | close | eligible | no, text, line, morale}"""
    f = RO.morale_flags(fs, p)
    m, line = f["morale"], f["line"]
    if f["wantsOut"]:
        st, txt = "wantsout", f"WANTS OUT · UNTIL HIS MORALE IS BACK TO {WITHDRAW}"
    elif not f["canDemand"]:
        st, txt = "no", "CAN'T DEMAND IN HIS ROLE"
    elif m <= line:
        st, txt = "risk", f"AT HIS DEMAND LINE ({line}): LIKELY TO DEMAND AT THE NEXT CHECK"
    elif m <= line + 10:
        st, txt = "close", f"{m - line} ABOVE HIS DEMAND LINE ({line})"
    else:
        st, txt = "eligible", f"DEMANDS AT MORALE {line} OR LOWER"
    return {"state": st, "text": txt, "line": line, "morale": m}


def _friend_name(by_pid: dict, fid: int) -> str:
    p = by_pid.get(fid)
    return RO.short_name(p) if p else f"PLAYER {fid}"


def log_rows(fs: FranchiseSave, pid: int, limit: int = 40) -> list[dict]:
    """His morale-log rows, newest first: {date, text, part, delta, friend}."""
    by = {p.pid: p for p in fs.players}
    rows = sorted((e for e in RO.morale_log(fs) if e["pid"] == pid), key=lambda e: (-e["day"], -e["slot"]))[:limit]
    return [{"date": RO.date_text(RO._date(e["day"])), "day": e["day"], "text": e["text"],
             "part": PARTS[e["part"]][0] if 0 <= e["part"] < 4 else "", "delta": e["delta"],
             "friend": _friend_name(by, e["friend"]) if e["friend"] >= 0 else ""} for e in rows]


def friends(fs: FranchiseSave, pid: int) -> list[dict]:
    """Friend links seen in the morale log (rows naming a friend, both ways): [{rec, short, team, why, date}]."""
    by = {p.pid: p for p in fs.players}
    out: dict[int, dict] = {}
    for e in sorted(RO.morale_log(fs), key=lambda e: e["day"]):
        if e["friend"] < 0:
            continue
        other = e["friend"] if e["pid"] == pid else e["pid"] if e["friend"] == pid else None
        if other is None or other == pid:
            continue
        p = by.get(other)
        t = fs.teams[p.team_row] if p and p.team_row is not None and p.team_row < len(fs.teams) else None
        out[other] = {"rec": p.rec if p else -1, "short": RO.short_name(p) if p else f"PLAYER {other}",
                      "team": t.abbr if t else "", "why": e["text"], "date": RO.date_text(RO._date(e["day"]))}
    return list(out.values())


def player(fs: FranchiseSave, p: Player) -> dict:
    """Everything the morale page shows for one player."""
    r = fs.rec_bytes(p, original=True)
    m = trades.morale_value(r)
    ovr = r[0x1C3]
    pers = r[0x1A5]
    t1 = max(1, min(10, r[0x19F]))
    return {"rec": p.rec, "pid": p.pid, "name": p.name.upper(), "short": RO.short_name(p), "pos": p.pos, "ovr": ovr,
            "morale": m, "band": band(m), "parts": parts(r), "effect": rating_effect(m, ovr),
            "personality": PERSONALITY[pers] if 0 <= pers < len(PERSONALITY) else "?", "drive": t1,
            "loyalty": r[0x1A2], "games": per_game(t1), "demand": demand(fs, p)}


def club(fs: FranchiseSave, rows: set[int]) -> list[dict]:
    """The players of these club rows, unhappiest first."""
    out = []
    for p in fs.players:
        if p.team_row in rows:
            d = player(fs, p)
            d["teamRow"] = p.team_row
            out.append(d)
    out.sort(key=lambda d: (d["morale"], -d["ovr"]))
    return out


def summary(rows: list[dict]) -> dict:
    """Counts by band and the mean of each part over the given players."""
    n = len(rows) or 1
    return {"n": len(rows), "bands": {w: sum(1 for d in rows if d["band"] == w) for _, w in BANDS},
            "wantsOut": sum(1 for d in rows if d["demand"]["state"] == "wantsout"),
            "atRisk": sum(1 for d in rows if d["demand"]["state"] in ("risk", "close")),
            "losing": sum(1 for d in rows if d["effect"] < 0),
            "parts": [{"name": n_, "weight": w, "mean": round(sum(d["parts"][i]["value"] for d in rows) / n)}
                      for i, (n_, _, w) in enumerate(PARTS)]}


# what moves morale (sizes CODE unless said): the plain-language guide
LEVERS = (
    ("WIN GAMES", "EACH REGULAR-SEASON WIN +1 TO +3, EACH LOSS -1 (-3 FOR \"DRIVE TO WIN\" 8-10) · TEAM RESULTS 30 %"),
    ("THE PLAYOFFS", "QUALIFYING +10 TO +25 (LESS FOR A CONTENDER); ELIMINATION OR MISSING -5 TO -15 · NO SUMMER RESET"),
    ("HIS ROLE'S POINTS", "EVERY 5 GAMES: ABOVE WHAT HIS ROLE EXPECTS UP TO +5, BELOW UP TO -5 · HIS OWN PLAY 45 %"),
    ("ICE TIME AND DRESSING", "BELOW HIS ROLE'S MINUTES -1 TO -5 EVERY FEW GAMES · SCRATCHED -25, DRESSED AGAIN +18"),
    ("INJURIES", "INJURED -7 (1 DAY) TO -22 (60+ DAYS); HEALED +5 TO +15"),
    ("CONTRACTS", "RENEWAL OFFER +1, SIGNED +5 · A SIGNING FOR HIS JOB -5 · TRADE BLOCK -3, OFF IT +3"),
    ("STARS IN AND OUT", "SIGN OR TRADE FOR A STAR +5 (QUALITY +3) · TRADE A STAR AWAY -5 (QUALITY -3)"),
    ("FRIENDS (VERIFIED)", "A FRIEND ARRIVES BY TRADE +5, TRADED AWAY -5, CUT -5, RE-SIGNED +3, LEAVES THE ORG -3"),
    ("YOUNG PLAYERS", "A TRADE OR CALL-UP MAKES YOUNG LOW-ADAPTABILITY PLAYERS NERVOUS: -10 TO -18"),
)
