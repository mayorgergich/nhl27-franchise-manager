"""Jerseys built from the game's create-a-team parts, put into a club's jersey menu through a custom roster.

Two tables of the roster hold such a jersey: its line in the menu (stockteamjerseys, club picture number 1000: nhl27core.jerseyunlock) with its cut,
design, letters, socks and pants, and a colour row of 15 zones for each part of it (stockteamequipmenttable), found by team and variant. Played on
2027-01-01 in Play Now, a match and a new franchise. Gloves and helmet without a row take the colours of another built jersey of the club, so each jersey
gets one. The logos lie in the jersey's picture (nhl27core.gamefiles.jerseykit), not in the roster, so a club can have any number of them
and a franchise that is there already shows them too.

A jersey here is {"team", "style" (cut), "design" (the one its picture takes the place of), "variant", "tie", "font", "sock", "pant", "light",
"colours": {part: up to 15 of 0xRRGGBB}}; its address is "style_1000_variant"."""
from __future__ import annotations

import struct

from . import jerseyunlock as JU, rostertables as RT
from . import tdb as T
from .gamefiles.jerseykit import ART, PURE

PARTS = {"gloves": RT.GLOVES, "socks": 5, "pants": 6, "helmet": RT.HELMET, "jersey": 8, "text": 9}      # kinds of colour rows
FIELDS = {"design": "jerseyback", "tie": "hastie", "font": "font", "sock": "sockstyle", "pant": "pantsstyle", "light": "islightcolor"}
FREE = range(30, 256)                                       # variants: the game's own built jerseys use the numbers below
BARE = {f"{n}logotype": -1 for n in ("front", "jerseyleftshoulder", "jerseyrightshoulder", "pantsleft", "pantsright", "helmet")} | {"helmetnumbers": 1}


def address(j: dict) -> str:
    return f"{j['style']}_{ART}_{j['variant']}"


def numbers(dec, team: int, art: int) -> list[int]:
    """The variants a new jersey of a team can take: no line of its menu and no colours of it or of its own jerseys have them."""
    db = T.TDB(bytes(dec))
    t, c, g, gc, low = db.table(JU.TABLE), JU._codes(), db.table(RT.GEAR), RT.codes(RT.GEAR), RT.lowest(RT.GEAR)
    used = {t.get(i, c["variant"]) for i in range(t.cur_records) if t.get(i, c["teamid"]) == team or t.get(i, c["teamartid"]) == art}
    used |= {RT.read(g, gc, i, "variant", low) for i in range(g.cur_records) if RT.read(g, gc, i, "team", low) == team}
    return [v for v in FREE if v not in used]


def designs(dec, without=()) -> set[tuple[int, int]]:
    """The designs {(cut, design)} that jerseys of the roster itself are built from: their pictures are not free. without: lines of the app."""
    db, c, skip = T.TDB(bytes(dec)), JU._codes(), set(without)
    t = db.table(JU.TABLE)
    return {(t.get(i, c["style"]), t.get(i, c["jerseyback"])) for i, line in enumerate(JU._keys(t, c)) if t.get(i, c["teamartid"]) == ART and line not in skip}


def _rows(j: dict) -> dict[int, list[int]]:
    """{kind of gear: its 15 colours}; the jersey's are those that leave its picture as it is."""
    out = {kind: ([*j["colours"].get(part, ())] + 15 * [0])[:15] for part, kind in PARTS.items()}
    return {**out, PARTS["jersey"]: list(PURE)}


def there(dec) -> dict[tuple[int, str], dict]:
    """{(team row, address): the jersey as the roster has it} of every jersey of this module's numbers, without "colours": {"jersey"}."""
    db = T.TDB(bytes(dec))
    t, c, out = db.table(JU.TABLE), JU._codes(), {}
    for i, (team, key) in enumerate(JU._keys(t, c)):
        style, art, variant = (int(x) for x in key.split("_"))
        if art == ART and variant in FREE:
            out[team, key] = {"team": team, "style": style, "variant": variant, "colours": {}, **{n: t.get(i, c[f]) for n, f in FIELDS.items()}}
    if out:
        g, gc, low = db.table(RT.GEAR), RT.codes(RT.GEAR), RT.lowest(RT.GEAR)
        mine, parts = {(j["team"], j["variant"]): j for j in out.values()}, {k: p for p, k in PARTS.items() if p != "jersey"}
        for i in range(g.cur_records):
            j = mine.get((RT.read(g, gc, i, "team", low), RT.read(g, gc, i, "variant", low)))
            kind = RT.read(g, gc, i, "equipment", low) if j else None
            if kind in parts:
                j["colours"][parts[kind]] = [RT.read(g, gc, i, f"zone{z}", low) for z in range(1, 16)]
    return out


def same(j: dict, have: dict) -> bool:
    """The roster has the jersey as it is now."""
    rows = _rows(j)
    return all(int(j[n]) == have[n] for n in FIELDS) and all(have["colours"].get(p) == rows[k] for p, k in PARTS.items() if p != "jersey")


def apply(dec: bytes, add=(), remove=()) -> bytes:
    """The roster with the jerseys `add`, each in the place of its older self when it is there, and without the lines `remove` [(team row, address)]
    and their colours. Every other row keeps its values; the colour rows are numbered anew, as the game numbers them by their place."""
    now, lines = set(JU.lines(dec)), {(j["team"], address(j)): j for j in add}
    if len({(j["team"], j["variant"]) for j in add}) != len(add) or any(j["variant"] not in FREE for j in add):
        raise ValueError("two jerseys have the same number")
    dec = JU.apply(dec, [x for x in lines if x not in now], [x for x in dict.fromkeys(remove) if x not in lines])
    buf, db = bytearray(dec), T.TDB(dec)
    t, c, low = db.table(JU.TABLE), JU._codes(), RT.lowest(JU.TABLE)
    for i, line in enumerate(JU._keys(t, c)):
        if line in lines:
            j = lines[line]
            for name, v in {**BARE, **{f: int(j[n]) for n, f in FIELDS.items()}}.items():
                RT._write(buf, t, i, t.f[c[name]], v - low.get(name, 0), name)
    _gear(buf, db.table(RT.GEAR), lines, set(remove), {x for x in lines if x not in now})
    T.fix_crcs(buf)
    return bytes(buf)


def _gear(buf: bytearray, t: T.Table, lines: dict, gone: set, new: set) -> None:
    c, low = RT.codes(RT.GEAR), RT.lowest(RT.GEAR)
    drop = {(team, int(key.split("_")[2])) for team, key in {*lines, *gone} if key.split("_")[1] == str(ART) and int(key.split("_")[2]) in FREE}
    first, rows, numbers = {(team, int(key.split("_")[2])) for team, key in new}, [], []
    for i in range(t.cur_records):
        team = RT.read(t, c, i, "team", low)
        numbers.append(RT.read(t, c, i, "index", low))
        who = team, RT.read(t, c, i, "variant", low)
        if who in first:
            raise ValueError("another jersey of this team has colours with this number")
        if who not in drop:
            rows.append((team, bytearray(t.record_bytes(i))))
    if numbers != list(range(len(numbers))):
        raise ValueError("the colours of this roster are in an unknown order")

    def put(row, name, v):
        f = t.f[c[name]]
        if not 0 <= v - low.get(name, 0) < 1 << f["bits"]:
            raise ValueError(f"{name}: {v} does not fit")
        T.set_bits(row, 0, len(row), f["bit"], f["bits"], v - low.get(name, 0))
    for (team, _), j in lines.items():
        at = max((i for i, (x, _) in enumerate(rows) if x == team), default=max((i for i, (x, _) in enumerate(rows) if x < team), default=-1)) + 1
        new = []
        for kind, zones in _rows(j).items():
            row = bytearray(t.rec_bytes)
            for name, v in {"team": team, "equipment": kind, "variant": j["variant"], "brand": -1, "era": -1, "jerseyartid": -1, **{f"zone{n}": v for n, v in enumerate(zones, 1)}}.items():
                put(row, name, v)
            new.append((team, row))
        rows[at:at] = new
    if len(rows) > t.max_records:
        raise ValueError("the roster has no room for the colours of another jersey")
    for i, (_, row) in enumerate(rows):
        put(row, "index", i)
    size = max(len(rows), t.cur_records) * t.rec_bytes
    buf[t.records_start:t.records_start + size] = b"".join(r for _, r in rows).ljust(size, b"\0")
    struct.pack_into("<H", buf, t.start + 18, len(rows))


def wrong(dec: bytes, add=(), remove=()) -> list[str]:
    """What of `add` and `remove` does not read back as chosen."""
    have = there(dec)
    return [address(j) for j in add if (j["team"], address(j)) not in have or not same(j, have[j["team"], address(j)])] + [key for team, key in remove if (team, key) in have]
