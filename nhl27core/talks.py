"""Tactics talks (advice only, never writes): for every player of the user's club, his tactics
fit, whether he has bought in, and the accept odds of each tactics-talk option, per player, exactly as the game's talk
tables compute them (nhl27core.talkodds).

Inputs: the "form" of the talk tables is the player's INDIVIDUAL morale (+0x18D): at 60 or below the
opener is far more likely to be accepted; the second score is the tactics fit (100 after a buy-in); the line gates use
the growth tier and age; the phase comes from the calendar (the 1 % opener only very early in the preseason). The 2nd-4th
line persuasion depends on the club interest the game shows during the talk (not stored): both branches are shown."""
from __future__ import annotations

from . import talkodds as TO
from .franchise import FranchiseSave

GOOD, OKAY = 91, 51
MORALE_BAR = 60                     # the opener's bar: individual morale above it -> the hard branch


def fit_label(fit: int) -> str:
    return "GOOD" if fit >= GOOD else "OKAY" if fit >= OKAY else "POOR"


def _accept(o) -> tuple[int, int] | None:
    """(low, high) % of an option; None when it has no roll (accepted when offered) or needs an unmapped input."""
    a = o["accept"]
    if isinstance(a, int):
        return a, a
    if isinstance(a, dict):
        v = sorted(a.values())
        return v[0], v[-1]
    return None


def _line_odds(opts: list[dict], label: str) -> dict:
    """The offered variant of a line option (the game has two mirrored gates per line)."""
    cand = [o for o in opts if o["node"] == 21 and o["label"] == label and o["accept"] is not None]
    off = [o for o in cand if o["offered"]]
    if off:
        return {"offered": True, "odds": _accept(off[0])}
    return {"offered": False if cand and all(o["offered"] is False for o in cand) else None, "odds": None}


def club_talks(fs: FranchiseSave, club: int) -> list[dict]:
    """[{rec, name, short, pos, group, age, line, morale, fit, label, boughtIn, opener, line1..line4, pp, pk, hint}],
    players to talk to first."""
    by_pid = {p.pid: p for p in fs.players}
    rows = []
    for r in TO.talk_odds(fs, club):
        p = by_pid.get(r["pid"])
        if p is None or r["group"] == "G":
            continue
        opts = r["options"]
        opener = next((_accept(o) for o in opts if o["node"] == 2 and o["opt"] == 0), None)
        lines = {n: _line_odds(opts, f"Line {n}") for n in (1, 2, 3, 4)}
        pp = any(o["label"] == "Powerplay" and o["offered"] for o in opts)
        pk = any(o["label"] == "Penalty Kill" and o["offered"] for o in opts)
        fit = r["fit"] if isinstance(r["fit"], int) else 0
        lab = fit_label(fit)
        if r["bought_in"] is not None:
            hint = "BOUGHT IN"
        elif lab == "GOOD":
            hint = "FITS ALREADY"
        elif opener and opener[1] <= 1 and r["inputs"].get("S227.0 context") == 0:
            hint = "WAIT: TOO EARLY"                 # engine context 0 = very early preseason: 1 % for everyone
        elif opener and opener[1] <= 10 and r["morale"] > MORALE_BAR and not r["leader"]:
            hint = f"WAIT: MORALE ≤ {MORALE_BAR}"
        elif opener and opener[1] <= 10:
            hint = "HARD: LEADER" if r["leader"] else "HARD"   # a letter (C/A) can drop the opener to 1 %
        else:
            hint = "TALK NOW"
        from .roster import short_name
        rows.append({"rec": p.rec, "name": p.name.upper(), "short": short_name(p), "pos": r["pos"],
                     "group": r["group"], "age": r["age"], "line": "SPARE" if not r["line"] or r["line"].startswith("-") else r["line"], "morale": r["morale"],
                     "fit": fit, "label": lab, "boughtIn": r["bought_in"], "opener": opener, "lines": lines,
                     "pp": pp, "pk": pk, "hint": hint, "phase": r["phase"]})
    order = {"TALK NOW": 0, "WAIT: MORALE ≤ 60": 1, "WAIT: TOO EARLY": 2, "HARD": 3, "HARD: LEADER": 3,
             "FITS ALREADY": 4, "BOUGHT IN": 5}
    rows.sort(key=lambda x: (order.get(x["hint"], 5), x["fit"]))
    return rows
