"""The jerseys for the pages. `club`: one club's, those in its jersey menu in the game, in that order, then those in no menu.
`every`: all of the game's, by league and club, also those of clubs the game no longer has.

The list is jerseys.json in the game data (nhl27core.gamefiles.jerseys); the pictures are the game's own menu pictures."""
from __future__ import annotations

import functools

from . import gamedata, media
from .gamefiles.jerseys import CUTS as FOLDER_CUTS, VARIANTS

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


def _jersey(key, kind, cut, variant) -> dict:
    """What a page shows of one. `marks` = its labels, by name (app/qml/JerseyMarks.qml has their look)."""
    return {"key": key, "name": _data()["names"].get(key, "").upper() or KINDS.get(kind) or _variant(variant),
            "cut": CUTS.get(cut, ""), "hidden": kind is None, "marks": ["HIDDEN"] if kind is None else []}


def club(name) -> list[dict]:
    """The jerseys of the club with that full name; [] when the game has none under it."""
    found = _data()["clubs"].get(media.norm(name))
    if not found:
        return []
    out = []
    for key, kind in [*found["menu"], *((k, None) for k in found["hidden"])]:
        cut, _club, variant = key.split("_", 2)
        out.append(_jersey(key, kind, int(cut), variant))
    return out


# the league folders in the order of the page; one that is not here comes last under its own name
LEAGUES = {"nhl": "NHL", "vast": "NHL DIVISION ALL-STARS", "ahl": "AHL", "echl": "ECHL", "pwhl": "PWHL", "chl": "CANADIAN JUNIORS",
           "champions": "CHAMPIONS LEAGUE", "elite_swedish": "SWEDEN", "elite_finnish": "FINLAND", "elite_german": "GERMANY",
           "elite_czech": "CZECHIA", "elite_swiss": "SWITZERLAND", "ebel": "ICE HOCKEY LEAGUE", "norway": "NORWAY",
           "spengler": "SPENGLER CUP", "international": "NATIONAL TEAMS", "it": "NATIONAL TEAMS (IT)", "fn": "NATIONAL TEAMS (FN)",
           "wc": "WORLD CUP", "vanity": "MASCOTS & SPECIALS"}
PREFIX = ("special_", "spengler_", "vast_", "wc_", "it_", "fn_")


WORDS = {"czechrepublic": "czech republic", "northamerica": "north america", "billynumb": "billy numb", "curlyjohnson": "curly johnson",
         "goldenknight": "golden knight", "iceguardian": "ice guardian", "icequeen": "ice queen", "ladyliberty": "lady liberty",
         "locallegends": "local legends", "mariolemieux": "mario lemieux", "polarbear": "polar bear", "seagod": "sea god",
         "stbernard": "st. bernard", "stjohns": "st. john's", "vintagegoalie": "vintage goalie", "vintageskater": "vintage skater",
         "wildbeast": "wild beast", "usa": "USA"}


def _plain(folder: str) -> str:
    """A club folder as a name, for clubs the game's team list does not have."""
    start = next((p for p in PREFIX if folder.startswith(p)), "")
    rest = folder[len(start):]
    return (WORDS.get(rest, rest) if not rest.isdigit() else "TEAM " + rest).replace("_", " ").strip().upper()


@functools.cache
def every() -> list[dict]:
    """[{"key", "name", "clubs": [{"key", "name", "jerseys": [...]}]}] of every league; each jersey has an `id` of its own."""
    found, order, out = _data().get("leagues", {}), list(LEAGUES), []
    for league in sorted(found, key=lambda k: (order.index(k) if k in LEAGUES else len(order), k)):
        clubs = []
        for folder, c in found[league].items():
            name = c["name"].upper() or _plain(folder)
            if league not in ("nhl", "chl"):                        # "China - Womens Worlds": the folder is the whole country's
                name = name.split(" - ")[0]
            clubs.append({"key": f"{league}/{folder}", "name": name,
                          "jerseys": [{**_jersey(key, kind, FOLDER_CUTS.get(cut, -1), str(VARIANTS.get(v, v))), "id": f"{league}/{folder}/{cut}/{v}"}
                                      for key, kind, cut, v in c["jerseys"]]})
        clubs.sort(key=lambda c: media.plain(c["name"]))
        out.append({"key": league, "name": LEAGUES.get(league) or league.replace("_", " ").upper(), "clubs": clubs})
    return out
