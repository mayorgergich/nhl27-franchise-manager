"""A club's jerseys for the pages: those in its jersey menu in the game, in that order, then those in no club's menu.

The list is jerseys.json in the game data (nhl27core.gamefiles.jerseys); the pictures are the game's own menu pictures."""
from __future__ import annotations

import functools

from . import gamedata, media

CUTS = {0: "1990S CUT", 1: "REEBOK CUT", 2: "NEWEST CUT"}
# the menu's type of a line; 3-5 are the nineties' and 10-12 the former home, away and alternate. Vintage ones have names.
KINDS = {0: "HOME", 1: "AWAY", 2: "ALTERNATE", 3: "1990S HOME", 4: "1990S AWAY", 5: "1990S ALTERNATE", 6: "VINTAGE",
         10: "FORMER HOME", 11: "FORMER AWAY", 12: "FORMER ALTERNATE"}


@functools.cache
def _data() -> dict:
    try:
        return gamedata.load("jerseys.json")
    except (OSError, ValueError):
        return {"clubs": {}, "names": {}}


def _variant(number: str) -> str:
    """What the variant says about a jersey that has neither a name nor a type."""
    return {"0": "HOME", "1": "AWAY"}.get(number) or (f"NO. {number}" if number.isdigit() else number.upper())


def club(name) -> list[dict]:
    """[{"key", "name", "cut", "hidden"}] of the club with that full name; [] when the game has none under it."""
    found = _data()["clubs"].get(media.norm(name))
    if not found:
        return []
    names, out = _data()["names"], []
    for key, kind in [*found["menu"], *((k, None) for k in found["hidden"])]:
        cut, _club, variant = key.split("_", 2)
        out.append({"key": key, "name": names.get(key, "").upper() or KINDS.get(kind) or _variant(variant),
                    "cut": CUTS.get(int(cut), ""), "hidden": kind is None})
    return out
