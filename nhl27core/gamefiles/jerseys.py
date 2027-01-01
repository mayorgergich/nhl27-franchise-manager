"""Every club's jerseys: the ones its jersey menu offers and the ones that are in the game but in no menu. Read from the
player's copy of NHL 27 into jerseys.json; nothing here writes to the game.

A jersey has an address of three numbers, "style_club_variant": the cut (0 = the nineties, 1 = Reebok, 2 = the newest), the
club's picture number and the variant (0 home, 1 away, 2 two ...). Three places of the game are put together:
  - the database's table stockteamjerseys: one row for every line of a club's jersey menu;
  - the archives: a folder league/club/cut/variant for every jersey that exists;
  - team_name_mapping: which club folder belongs to a picture number.
"""
from __future__ import annotations

import re
import struct

from .archive import GameFilesError

FOLDER = "content/character/skater/league/"
CUTS = {"nineties": 0, "rbk": 1, "adidas": 2}
VARIANTS = {w: i for i, w in enumerate(
    "home away two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen "
    "nineteen twenty twentyone twentytwo twentythree twentyfour twentyfive".split())}
PART = re.compile(r"_player_(team|vanity)_brt$")
NAMED = re.compile(r"vintage_(\d+_\d+_\d+)$")
# the fields of stockteamjerseys by their names in the game's field list
FIELDS = ("teamid", "style", "teamartid", "variant", "locstring", "orderid", "active")


def folder_names(ebx: bytes) -> dict[int, str]:
    """{picture number: club folder} of team_name_mapping: a count, then pairs (distance to the name, number)."""
    for p in range(0x40, min(0x100, len(ebx) - 64), 4):
        count, at = struct.unpack_from("<I", ebx, p)[0], (p + 11) // 8 * 8
        if 2 < count < 5000 and at + 16 * count <= len(ebx) and [struct.unpack_from("<Q", ebx, at + 16 * i + 8)[0] for i in range(3)] == [0, 1, 2]:
            break
    else:
        raise GameFilesError("the list of club folders has an unknown layout")
    out = {}
    for i in range(count):
        here = at + 16 * i
        distance, number = struct.unpack_from("<QQ", ebx, here)
        start = here + distance
        out[number] = ebx[start:ebx.index(b"\0", start)].decode("ascii")
    return out


def folders(files) -> dict[str, set]:
    """{club folder: {(cut, variant)}} of every jersey in the archives: a folder counts when it holds the jersey itself."""
    out = {}
    for name in files.names_of("contentsb", FOLDER):
        p = name[len(FOLDER):].split("/")
        if len(p) != 5:
            continue
        _league, club, cut, variant, part = p
        jersey = f"jersey_{cut}_{club}_{variant}"
        if cut in CUTS and PART.sub("", part) in (jersey, jersey + "_base"):
            out.setdefault(club, set()).add((cut, variant))
    return out


def menus(files, meta, tdb) -> dict[int, list]:
    """{club's row: [(address, type)]} in the order of the game's jersey menu."""
    fields = {fn: (t, f, low) for t, f, tn, fn, low in meta if tn == "stockteamjerseys"}
    if any(n not in fields for n in FIELDS):
        raise GameFilesError("the game's list of jerseys has an unknown layout")
    table, rows = tdb.table(fields["teamid"][0]), []
    for i in range(table.cur_records):
        r = {n: table.get(i, fields[n][1]) + fields[n][2] for n in FIELDS}
        if r["active"]:
            rows.append((r["teamid"], r["orderid"], i, f"{r['style']}_{r['teamartid']}_{r['variant']}", r["locstring"]))
    out = {}
    for team, _order, _i, key, kind in sorted(rows):
        out.setdefault(team, []).append((key, kind))
    return out


def catalog(files, meta, loc, tdb, norm) -> dict:
    """{"clubs": {name: {"menu": [[address, type]], "hidden": [address]}}, "names": {address: the game's name}}"""
    art, found, menu = folder_names(files.ebx("globalsfull", "/team_name_mapping")), folders(files), menus(files, meta, tdb)
    if not found or not menu:
        raise GameFilesError("the jerseys were not found in this game folder")
    offered = {key for rows in menu.values() for key, _kind in rows}
    same = {}                                                       # a club folder can have several numbers
    for number, folder in art.items():
        same.setdefault(folder, []).append(number)
    teams, clubs = tdb.table("ttOk"), {}
    for i in range(teams.cur_records):
        name, number = norm(teams.text(i, "nHXc")), teams.get(i, "rnOl")
        team = teams.get(i, "qEfv")
        hidden = []
        for cut, variant in found.get(art.get(number), ()):
            n = VARIANTS.get(variant)
            if not any(f"{CUTS[cut]}_{a}_{n}" in offered for a in same[art[number]]):
                hidden.append((-CUTS[cut], n if n is not None else 999, variant, f"{CUTS[cut]}_{number}_{variant if n is None else n}"))
        rows = menu.get(team, [])
        if name and (rows or hidden):
            clubs.setdefault(name, {"menu": [list(r) for r in rows], "hidden": [h[3] for h in sorted(hidden)]})
    shown = offered | {k for c in clubs.values() for k in c["hidden"]}
    names = {m[1]: text for k, text in loc.items() if (m := NAMED.match(k.lower())) and m[1] in shown}
    return {"clubs": clubs, "names": names}
