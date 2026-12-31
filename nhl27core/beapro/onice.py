"""What a rating point does in a played game.

The game reads every rating as eff = (rating - 36) / 63 at the default Attribute Effects slider (5). `strength(name, r)`
is how much of a mechanic's range rating r gives (0 at 36, 1 where it stops improving), so the difference between two
ratings is the share those points buy:
  wrist and slap power    eff squared: the top ratings pay most
  wrist accuracy          full at rating 94
  slap accuracy           linear to 99
  passing                 nearly all of it by rating 67
  endurance               small: energy drain x1.25 down to x0.9
  stick checking          nothing up to 74, then linear to 99
  faceoffs                0.15 of the faceoff score
  everything else         taken as linear: no curve known
All from the game's code; none measured in a played game. The weight of an attribute for a build is the coach's own
weight of its category for the archetype and the position."""
from __future__ import annotations

from .. import gamedata

PASS_ERR = [1.0, 0.6, 0.3, 0.13, 0.055, 0.03, 0.02, 0.015, 0.01, 0.005, 0.0]
DRAIN_X = [0.0, 0.25, 0.5, 0.75, 1.0]
DRAIN_Y = [1.25, 1.125, 1.0, 0.95, 0.9]
WRIST_ACC_CAP = 94


def eff(r: float) -> float:
    return (max(36.0, min(99.0, float(r))) - 36.0) / 63.0


def _interp(xs, ys, x):
    if x <= xs[0]:
        return ys[0]
    for i in range(1, len(xs)):
        if x <= xs[i]:
            t = (x - xs[i - 1]) / (xs[i] - xs[i - 1])
            return ys[i - 1] + t * (ys[i] - ys[i - 1])
    return ys[-1]


CURVES = {
    "wrist shot power": ("CONVEX", "0.65 + 0.35·eff²", lambda e: e * e),
    "slap shot power": ("CONVEX", "0.60 + 0.40·eff²", lambda e: e * e),
    "wrist shot accuracy": ("CAP 94", "0.40 + 0.65·eff, full at rating 94", lambda e: min(1.0, (0.40 + 0.65 * e - 0.40) / 0.60)),
    "slap shot accuracy": ("LINEAR", "0.30 + 0.70·eff, linear to 99", lambda e: e),
    "passing": ("~MAX 65", "pass angle error 1.0 → 0.03 by rating 67", lambda e: 1.0 - _interp([i / 10 for i in range(11)], PASS_ERR, e)),
    "endurance": ("FLAT", "energy drain ×1.25 → ×0.9", lambda e: (1.25 - _interp(DRAIN_X, DRAIN_Y, e)) / 0.35),
    "stick checking": ("FROM 74", "poke aim error worst ≤ 74, best at 99", lambda e: min(1.0, max(0.0, (e - 0.6) / 0.4))),
    "faceoffs": ("×0.15", "rating = 0.15·eff of the faceoff score", lambda e: e),
}
SHARE = {"faceoffs": 0.15}

# attribute -> the coach's category
CATEGORY = {
    "wrist shot power": "Shooting", "wrist shot accuracy": "Shooting", "slap shot power": "Shooting",
    "slap shot accuracy": "Shooting", "passing": "Passing", "hand-eye": "Deking", "deking": "Deking",
    "puck control": "Deking", "speed": "Skating", "acceleration": "Skating", "agility": "Skating",
    "balance": "Skating", "endurance": "Skating", "offensive awareness": "Offense", "poise": "Offense",
    "defensive awareness": "Defense", "shot blocking": "Defense", "stick checking": "Defense",
    "body checking": "Checking", "strength": "Physical", "durability": "Physical", "aggressiveness": "Physical",
    "fighting skill": "Fighting", "faceoffs": "Faceoffs", "discipline": "Misc",
}
TYPE_KEY = {"Sniper": "Sniper", "Playmaker": "Playmaker", "Power Forward": "PowerForward", "Grinder": "Grinder",
            "Two-Way Forward": "TwoWayForward", "Enforcer Forward": "EnforcerForward"}
POS_KEY = {"C": "Center", "LW": "Winger", "RW": "Winger", "D": "Defense", "LD": "Defense", "RD": "Defense"}


def strength(name: str, r: float) -> float:
    f = CURVES.get(name, (None, None, lambda e: e))[2]
    return max(0.0, min(1.0, f(eff(r))))


def gain(name: str, r0: int, r1: int) -> float:
    """Share (0..1) of the mechanic's range bought between r0 and r1, times the mechanic's share for faceoffs."""
    return (strength(name, r1) - strength(name, r0)) * SHARE.get(name, 1.0)


def shape(name: str) -> tuple[str, str]:
    """(badge, formula) for the page."""
    c = CURVES.get(name)
    return (c[0], c[1]) if c else ("LINEAR?", "no curve known: taken as linear")


def weights(archetype: str, pos: str) -> dict:
    """{attribute: weight} from the coach's category weights for this build x position (1.0 = full)."""
    w = gamedata.load("beapro_coach.json")["weights"]
    who = [k for k in (TYPE_KEY.get(archetype), POS_KEY.get(pos)) if k]
    out = {}
    for a, cat in CATEGORY.items():
        v = 1.0
        for k in who:
            v *= w.get(cat, {}).get(k, 1.0)
        out[a] = round(v, 3)
    return out
