"""The ratings in the order Be a Pro stores them, and the loader for its data files."""
from __future__ import annotations

import functools

from .. import gamedata


@functools.lru_cache(maxsize=None)
def load(name: str):
    return gamedata.load(f"beapro_{name}.json")


# index 0 = overall; the codes are the rating fields of a player record in the same order
ATTRS = ["overall", "acceleration", "aggressiveness", "agility", "balance", "body checking", "defensive awareness",
         "deking", "discipline", "durability", "endurance", "faceoffs", "fighting skill", "hand-eye",
         "offensive awareness", "passing", "poise", "puck control", "shot blocking", "slap shot accuracy",
         "slap shot power", "speed", "stick checking", "strength", "wrist shot accuracy", "wrist shot power"]
CODES = ["FLFh", "ckxF", "oskO", "pyYq", "YqOX", "oisw", "OTvp", "iCvN", "ShqX", "seUB", "kIjD", "KrwV", "gUBy", "ujcW",
         "VlLd", "oRUd", "fRaZ", "YqXz", "zRrS", "KQBB", "DCvJ", "bEdA", "TUty", "POYr", "ObeE", "Hvje"]
GOALIE_ATTRS = ["overall", "agility", "aggressiveness", "positioning", "breakaway", "durability", "endurance", "five hole",
                "glove high", "glove low", "passing", "poise", "poke check", "puck playing", "rebound control", "recover",
                "speed", "stick high", "stick low", "vision"]
GOALIE_CODES = ["FLFh", "pyYq", "oskO", "fdgB", "Nhuq", "seUB", "kIjD", "nMNR", "DTrq", "ejux", "oRUd", "fRaZ", "UqhP", "LMNx",
                "SiKH", "oLxj", "bEdA", "vcIl", "mshm", "miXH"]
_SHORT = {"defensive awareness": "DEF. AWARENESS", "offensive awareness": "OFF. AWARENESS", "slap shot accuracy": "SLAP ACCURACY",
          "slap shot power": "SLAP POWER", "wrist shot accuracy": "WRIST ACCURACY", "wrist shot power": "WRIST POWER"}
NO_XFACTOR = frozenset({10, 14, 20})       # in the game's table, held by nobody
SHORT = {a: _SHORT.get(a, a.upper()) for a in ATTRS + GOALIE_ATTRS}


def needs(xid: int, tier: int) -> list[list]:
    """[rating, least value] the game asks for this tier; below it the X-Factor is owned but not equipped. Born Leader
    asks for something else, not decoded."""
    return load("xfactors")["needs"].get(str(xid), {}).get(str(tier), [])
