"""Line scores, line bands and game grades.

A pro has a score of 0-10,000 for his line and for each special-teams unit; the save stores them. The band a score falls in
is his line, and below a cut (forwards 5,000, defense 5,500, goalies 5,000) he plays in the AHL. The bands come from the
game's table. Coach Feedback gives a letter for a score of -1 to +1; the letter multiplies the game's EXP."""
from __future__ import annotations

from .. import gamedata
from .data import load

NAMES = {"F": ["LINE 1", "LINE 2", "LINE 3", "LINE 4", "SCRATCHED", "AHL LINE 1", "AHL LINE 2", "AHL LINE 3", "AHL LINE 4"],
         "D": ["PAIR 1", "PAIR 2", "PAIR 3", "EXTRA D", "AHL PAIR 1", "AHL PAIR 2", "AHL PAIR 3"],
         "G": ["STARTER", "BACKUP", "AHL STARTER", "AHL BACKUP"]}
DEFAULT_SCORE = 8000
UNITS = [("PP", "POWER PLAY", "pp"), ("PK", "PENALTY KILL", "pk"), ("EA", "EXTRA ATTACKER", "ea")]
GOOD_GAME_EXP = 120                            # about what a good game gives (an estimate)
POS = {"c": "C", "lw": "LW", "rw": "RW", "ld": "LD", "rd": "RD"}


def bands(kind: str) -> list[tuple]:
    """[(name, lowest score, highest score)] best line first."""
    return [(n, lo, hi) for n, (lo, hi) in zip(NAMES[kind], load("lines")["bands"][kind])]


def nhl_cut(kind: str) -> int:
    return min(lo for n, lo, _hi in bands(kind) if not n.startswith("AHL"))


def kind_of(pos: str) -> str:
    return "G" if pos == "G" else "D" if pos in ("D", "LD", "RD") else "F"


def slot_label(s: str) -> str:
    """Roster slot field -> readable (l2c = LINE 2 C, pp_2c = PP UNIT 2 C)."""
    if s.startswith("l") and len(s) >= 3 and s[1].isdigit():
        return f"LINE {s[1]} {POS.get(s[2:], s[2:].upper())}"
    if s.startswith("pp_") or s.startswith("pk") or s.startswith("pp4") or s.startswith("ev"):
        head, _, tail = s.partition("_")
        kind = {"pp": "PP", "pp4": "PP 4-ON-3", "pk3": "PK 3-MAN", "pk4": "PK 4-MAN", "ev3": "3-ON-3",
                "ev4": "4-ON-4"}.get(head, head.upper())
        return f"{kind} UNIT {tail[:1]} {POS.get(tail[1:], tail[1:].upper())}"
    if s.startswith("three_"):
        return f"THREES {s[6:].upper()}"
    if s[:1] == "s" and s[1:].isdigit():
        return f"SHOOTOUT #{s[1:]}"
    if s[:1] == "x" and s[1:].isdigit():
        return f"EXTRA ATTACKER {s[1:]}"
    if s[:1] == "g" and s[1:].isdigit():
        return f"GOALIE {s[1:]}"
    return s.upper()


def units(pro: dict) -> list[dict]:
    """The special-teams units a skater's own scores give: [{key, name, score, unit (1, 2 or 0 = none), gap to the next}]."""
    sc = (pro.get("store") or {}).get("scores") or {}
    if kind_of(pro["player"]["pos"]) == "G":
        return []
    first, second = (lo for lo, _hi in load("lines")["units"][:2])
    out = []
    for key, name, k in UNITS:
        v = sc.get(k)
        if v is None:
            continue
        u = 1 if v >= first else 2 if v >= second else 0
        out.append({"key": key, "name": name, "score": v, "unit": u, "gap": 0 if u == 1 else (first if u == 2 else second) - v})
    return out


def line_state(pro: dict, score: int | None = None) -> dict:
    """Current line, its band, the score (from the save when it is there: `exact`) and the gaps. With the saved score the
    band is the score's own: the save's line number counts from 0 in the NHL and in the AHL alike; -1 = no line."""
    kind = kind_of(pro["player"]["pos"])
    bs, cut = bands(kind), nhl_cut(kind)
    lid = pro.get("line")
    if score is None:
        score = ((pro.get("store") or {}).get("scores") or {}).get("primary")
    if score is not None and lid is not None and lid >= 0:
        lid = next((i for i, b in enumerate(bs) if b[1] <= score <= b[2]), lid)
    cur = bs[lid] if lid is not None and 0 <= lid < len(bs) else None
    exact = score is not None
    if score is None:
        score = DEFAULT_SCORE if (lid == 1 and kind == "F") else ((cur[1] + cur[2]) // 2 if cur else DEFAULT_SCORE)
    nxt = bs[lid - 1] if cur and lid > 0 else None
    if cur and nxt and cur[0].startswith("AHL") and not nxt[0].startswith("AHL"):
        nxt = ("THE NHL", cut, 10000)                                    # past the top AHL line the goal is the call-up
    low = bs[lid + 1] if cur and lid + 1 < len(bs) else None
    key = (pro.get("archetype") or {}).get("key")
    return {"kind": kind, "bands": [{"name": n, "lo": lo, "hi": hi, "current": cur is not None and n == cur[0]}
                                    for n, lo, hi in bs],
            "current": cur and {"name": cur[0], "lo": cur[1], "hi": cur[2]}, "score": score, "exact": exact,
            "next": nxt and {"name": nxt[0], "at": nxt[1], "gap": max(0, nxt[1] - score)},
            "below": low and {"name": low[0], "under": cur[1], "cushion": score - cur[1] + 1},
            "nhlCut": cut, "aboveCut": score >= cut, "start": load("lines")["start"][key] if key is not None else None,
            "slots": [slot_label(s) for s in (pro.get("roster") or {}).get("slots", [])]}


def letters() -> list[dict]:
    """[{letter, min, mult, exp}] best first; exp = a good game's EXP x the letter's multiplier."""
    return [{"letter": n, "min": lo, "mult": m, "exp": round(GOOD_GAME_EXP * m)} for n, lo, m in gamedata.load("beapro_coach.json")["letters"]]


def targets(level: str = "NHL") -> list[list]:
    """[offense, defense, team play] the coach adds to his targets, per line 1-4."""
    return gamedata.load("beapro_coach.json")["targets"].get(level, [])
