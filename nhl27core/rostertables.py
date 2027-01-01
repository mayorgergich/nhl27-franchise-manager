"""Team, arena, gear and jersey-menu values of a custom roster: read them, and put changes into a copy of its database.

A roster save holds these tables whole, for every team of the game. Only values of rows that are there are changed, never the
number of rows, and every other bit stays. Jersey menus go through `menu` and `arrange`, the other tables through `cells`.
Jerseys added to this table work in the game (played 2026-12-31). So do the colours of a team (2027-01-01);
its names do not: the game shows those of its language files (nhl27core.gamefiles.texts). `nhl27core.rosters.save_new` writes a NEW roster only."""
from __future__ import annotations

from . import gamedata, jerseyunlock as JU
from . import tdb as T

TEAM, ARENA, GEAR, JERSEY = "ttOk", "OEtS", "vbHh", JU.TABLE         # exhibitionteams, exhibitionarena, stockteamequipmenttable, stockteamjerseys
HOME, AWAY, ALTERNATE = 0, 1, JU.KIND                                # what a menu line is called in the game
# (table, field, what the player reads, kind) in the order of the page; an arena belongs to the team through arenaid
TEAM_FIELDS = [
    (TEAM, "cityname", "City", "text"), (TEAM, "teamname", "Team name", "text"), (TEAM, "nickname", "Nickname", "text"), (TEAM, "abbrname", "Abbreviation", "text"),
    (TEAM, "feprimarycolor", "Menus 1", "color"), (TEAM, "fesecondarycolor", "Menus 2", "color"), (TEAM, "fetertiarycolor", "Menus 3", "color"),
    (TEAM, "presprimarycolor", "Broadcast 1", "color"), (TEAM, "pressecondarycolor", "Broadcast 2", "color"), (TEAM, "prestertiarycolor", "Broadcast 3", "color"),
    (TEAM, "overlayprimarycolor", "Overlay 1", "color"), (TEAM, "overlaysecondarycolor", "Overlay 2", "color"), (TEAM, "overlaytertiarycolor", "Overlay 3", "color"),
    (TEAM, "goalpostcolor", "Goal posts", "color"), (TEAM, "stanchioncolor", "Stanchions", "color"),
    (TEAM, "rivalteam", "Rival", "team"), (TEAM, "rivalteam2", "Second rival", "team"), (TEAM, "ahlaffiliate", "Affiliate", "team"),
    (TEAM, "goalsongid", "Goal song", "number"), (TEAM, "powerplaysongid", "Power play song", "number"), (TEAM, "winsongid", "Win song", "number"),
    (TEAM, "arenaid", "Arena", "arena"),
    (ARENA, "arenaname", "Arena name", "text"), (ARENA, "cityname", "Arena city", "text"), (ARENA, "maxattendance", "Seats", "number"),
    (ARENA, "yearopened", "Opened", "number"), (ARENA, "goalhorn", "Goal horn", "number"), (ARENA, "crowdlightcolor", "Crowd lights", "color")]


def codes(table: str) -> dict[str, str]:
    """{field name: stored code} of a table."""
    return {name: code for code, (name, _low) in gamedata.load("field_names.json").get(table, {}).items()}


def lowest(table: str) -> dict[str, int]:
    """{field name: the value a stored 0 stands for}: -1 (nothing) for many of them."""
    return {name: low for name, low in gamedata.load("field_names.json").get(table, {}).values()}


def read(t: T.Table, c: dict, row: int, name: str, low: dict | None = None):
    """low: `lowest` of the table, for many reads in a row."""
    f = t.f[c[name]]
    return t.text(row, f) if f["type"] == 0 else t.get(row, f) + (lowest(t.name) if low is None else low).get(name, 0)


def rows(t: T.Table, c: dict, name: str = "index") -> dict[int, int]:
    """{number: row}. The number of a team or arena is a field of its own, not the place of the row."""
    return {t.get(i, c[name]): i for i in range(t.cur_records)}


def _write(buf: bytearray, t: T.Table, row: int, f: dict, value, name: str) -> None:
    start = t.records_start + row * t.rec_bytes
    if f["type"] == 0:
        raw, size = str(value).encode("utf-8"), f["bits"] // 8
        if not raw.strip() or b"\0" in raw or any(x < 32 for x in raw):
            raise ValueError(f"{name}: not a text the game can show")
        if len(raw) >= size:                                         # the last byte ends the text
            raise ValueError(f"{name}: too long ({len(raw)} of {size - 1} bytes)")
        at = start + f["bit"] // 8
        buf[at:at + size] = raw.ljust(size, b"\0")
        return
    low, high = (-(1 << f["bits"] - 1), (1 << f["bits"] - 1) - 1) if f["type"] == 2 else (0, (1 << f["bits"]) - 1)
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(f"{name}: {value} is outside {low} to {high}")
    T.set_bits(buf, start, t.rec_bytes, f["bit"], f["bits"], value & (1 << f["bits"]) - 1)


def cells(dec: bytes, changes: dict[tuple[str, int, str], object]) -> bytes:
    """The database with {(table, row, field name): value} set. Only the tables of this module, and no row's own number."""
    buf, db = bytearray(dec), T.TDB(bytes(dec))
    for (table, row, name), value in changes.items():
        c = codes(table)
        if table not in (TEAM, ARENA, GEAR) or name not in c or name == "index":
            raise ValueError(f"{name} can't be changed here")
        t = db.table(table)
        if not 0 <= row < t.cur_records:
            raise ValueError(f"{name}: no such row")
        if isinstance(value, int) and not isinstance(value, bool):
            value -= lowest(table).get(name, 0)
        _write(buf, t, row, t.f[c[name]], value, name)
    T.fix_crcs(buf)
    return bytes(buf)


def wrong(dec: bytes, changes: dict) -> list[str]:
    """The fields of `changes` that do not read back as chosen."""
    db = T.TDB(bytes(dec))
    return [name for (table, row, name), value in changes.items() if read(db.table(table), codes(table), row, name) != value]


# ---------------------------------------------------------------- a team's jersey menu
GLOVES, HELMET = 4, 7                                                # kinds of gear whose colours show in the game (2027-01-01)


def gear(dec, team: int) -> list[dict]:
    """The colour rows of a team's gear: [{"row", "kind", "brand", "era", "variant", "zones": [15 colours]}]; -1 = for all the others.
    dec: a database, or its open gear table."""
    t, c = dec if isinstance(dec, T.Table) else T.TDB(bytes(dec)).table(GEAR), codes(GEAR)
    low = lowest(GEAR)
    return [{"row": i, **{k: read(t, c, i, n, low) for k, n in (("kind", "equipment"), ("brand", "brand"), ("era", "era"), ("variant", "variant"))},
             "zones": [read(t, c, i, f"zone{z}", low) for z in range(1, 16)]}
            for i in range(t.cur_records) if read(t, c, i, "team", low) == team and read(t, c, i, "equipment", low) >= 0]


def worn(pieces: list[dict], kind: int, era: int, variant: int) -> dict | None:
    """The row of `gear` the game takes for a helmet or gloves with a jersey: its number counts more than its era, the first two numbers of
    its address (era_club_number)."""
    fit = [x for x in pieces if x["kind"] == kind and x["brand"] == -1 and x["era"] in (-1, era) and x["variant"] in (-1, variant)]
    return max(fit, key=lambda x: (x["variant"] == variant, x["era"] == era), default=None)


def menu(dec, team: int) -> list[dict]:
    """The lines of a team's menu as the game shows them: [{"key": address, "home", "away", "light"}]. dec: a database, or its open table."""
    t, c = dec if isinstance(dec, T.Table) else JU._table(dec), JU._codes()
    mine = [i for i, (row, _) in enumerate(JU._keys(t, c)) if row == team]
    keys = JU._keys(t, c)
    mine.sort(key=lambda i: t.get(i, c["orderid"]))
    spots = [i for i in mine if t.get(i, c["isdefault"])]                   # the home jersey, then the away jersey, whatever they are called
    return [{"key": keys[i][1], "home": i in spots[:1], "away": i in spots[1:], "light": bool(t.get(i, c["islightcolor"]))} for i in mine]


def arrange(dec: bytes, team: int, order: list[str]) -> bytes:
    """A team's menu in the order of `order` (every address of it, each once). The first two become the home and the away jersey, as in
    every menu of the game. A jersey with a name of its own keeps it there, as the jerseys of some teams of the game do; one that is
    only called ALTERNATE becomes HOME or AWAY, and a HOME or AWAY that leaves its place ALTERNATE."""
    t, c = JU._table(dec), JU._codes()
    now = {}
    for i, (row, key) in enumerate(JU._keys(t, c)):
        if row == team:
            if key in now:
                raise ValueError("this menu shows one jersey twice: it can't be sorted")
            now[key] = i
    if len(now) < 2 or sorted(order) != sorted(now):
        raise ValueError("the list is not this team's jersey menu")
    was = sorted((i for i in now.values() if t.get(i, c["isdefault"])), key=lambda i: t.get(i, c["orderid"]))
    if len(was) != 2:
        raise ValueError("this team has no normal home and away jersey: its menu can't be sorted")
    buf = bytearray(dec)
    for place, key in enumerate(order):
        i, kind = now[key], {0: HOME, 1: AWAY}.get(place)
        values = {"orderid": place, "isdefault": int(kind is not None)}
        if (was.index(i) if i in was else None) != kind and t.get(i, c["locstring"]) in ((HOME, AWAY) if kind is None else (HOME, AWAY, ALTERNATE)):
            values["locstring"] = ALTERNATE if kind is None else kind
        for name, v in values.items():
            _write(buf, t, i, t.f[c[name]], v, name)
    T.fix_crcs(buf)
    return bytes(buf)
