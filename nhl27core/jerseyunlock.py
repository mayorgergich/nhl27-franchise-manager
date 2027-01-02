"""Jerseys that are in no menu of the game, put into a club's jersey menu through a custom roster.

A roster save holds the jersey menus of all teams (table stockteamjerseys): one row per line of a menu, the rows of a team
together. An added row makes the jersey selectable in Play Now and in franchises; franchises follow the roster that is
loaded in the game and keep no list of their own (played on 2026-12-31). Nothing here touches a franchise, and
`nhl27core.rosters.save_new` writes a NEW roster only.

A jersey is named by its address "style_club_variant", as in nhl27core.gamefiles.jerseys."""
from __future__ import annotations

import re
import struct

from . import gamedata
from . import tdb as T

TABLE = "wgjx"                                                       # stockteamjerseys
TEAMS = ("pro", "europe", "junior", "alumni", "national")            # roster_world categories that have a menu to add to
KIND = 2                                                             # the type of an added line: ALTERNATE
ADDRESS = re.compile(r"\d+_\d+_\d+")


def _codes() -> dict[str, str]:
    """{field name: stored code} of the table."""
    return {name: code for code, (name, _low) in gamedata.load("field_names.json")[TABLE].items()}


def teams() -> list[dict]:
    """[{"row", "label"}]: who can get a jersey, the NHL first."""
    out, leagues = [], []
    for row, w in sorted(gamedata.load("roster_world.json")["teams"].items(), key=lambda x: int(x[0])):
        if w["category"] in TEAMS:
            league = w.get("leagueName", "")
            leagues += [league] if league not in leagues else []
            out.append((int(row) > 31, leagues.index(league), {"row": int(row), "label": " · ".join(x for x in (w["name"], league) if x).upper()}))
    return [x for *_, x in sorted(out, key=lambda o: (*o[:2], o[2]["label"]))]


def _table(dec):
    return T.TDB(bytes(dec)).table(TABLE)


def _keys(t, c) -> list[tuple[int, str]]:
    return [(t.get(i, c["teamid"]), f"{t.get(i, c['style'])}_{t.get(i, c['teamartid'])}_{t.get(i, c['variant'])}") for i in range(t.cur_records)]


def lines(dec) -> list[tuple[int, str]]:
    """[(team row, address)] of every line of every menu."""
    return _keys(_table(dec), _codes())


def owners(dec) -> dict[int, int]:
    """{club's picture number: team row}: the first team that wears the number and has a menu to add to."""
    t, can, out = T.TDB(bytes(dec)).table("ttOk"), {x["row"] for x in teams()}, {}
    for row, number in sorted((t.get(i, "qEfv"), t.get(i, "rnOl")) for i in range(t.cur_records)):
        if row in can:
            out.setdefault(number, row)
    return out


def room(dec) -> int:
    t = _table(dec)
    return t.max_records - t.cur_records


def team_room(dec) -> dict[int, int]:
    """{team row: how many more lines its menu can number}."""
    t, c, last = _table(dec), _codes(), {}
    top = min((1 << t.f[c[n]]["bits"]) - 1 for n in ("jerseyindex", "orderid"))
    for i in range(t.cur_records):
        team = t.get(i, c["teamid"])
        last[team] = max(last.get(team, 0), t.get(i, c["jerseyindex"]), t.get(i, c["orderid"]))
    return {team: max(0, top - n) for team, n in last.items()}


def _put(row: bytearray, field: dict, value: int, name: str) -> None:
    if not 0 <= value < 1 << field["bits"]:
        raise ValueError(f"no room for another jersey in this team's menu ({name})")
    T.set_bits(row, 0, len(row), field["bit"], field["bits"], value)


def apply(dec: bytes, add=(), remove=()) -> bytes:
    """The roster database with the lines `add` at the end of their teams' menus and without the lines `remove`; both are
    [(team row, address)]. Every other line keeps its bytes."""
    buf, c = bytearray(dec), _codes()
    t = _table(dec)
    rows = list(zip(_keys(t, c), (t.record_bytes(i) for i in range(t.cur_records))))
    gone = set(remove)
    if gone - {k for k, _ in rows}:
        raise ValueError("a jersey to take out is not in this roster")
    rows = [(k, b) for k, b in rows if k not in gone]

    def value(b, name):
        f = t.f[c[name]]
        return int.from_bytes(b, "little") >> f["bit"] & (1 << f["bits"]) - 1
    for team, address in dict.fromkeys(add):
        if not ADDRESS.fullmatch(address):
            raise ValueError("no menu of the game can point to this jersey")
        if (team, address) in {k for k, _ in rows}:
            raise ValueError("this jersey is in that team's menu already")
        mine = [i for i, (k, _) in enumerate(rows) if k[0] == team]
        if not mine:
            raise ValueError("this team has no jersey menu in the roster")
        style, club, variant = (int(x) for x in address.split("_"))

        def like(wanted):
            return next((b for k, b in rows if wanted(k) and k[1].startswith(f"{style}_") and not value(b, "isdefault")), None)
        # the rest of the line (helmet, gloves, numbers ...) as the team's own jersey of that cut; else the jersey's club's, else any
        source = like(lambda k: k[0] == team) or like(lambda k: k[1].split("_")[1] == str(club)) or like(lambda k: True)
        if source is None:
            raise ValueError("the roster has no jersey of this cut")
        new, own = bytearray(source), [rows[i][1] for i in mine]
        values = {"teamid": team, "jerseyindex": max(value(b, "jerseyindex") for b in own) + 1, "orderid": max(value(b, "orderid") for b in own) + 1,
                  "style": style, "teamartid": club, "variant": variant, "fevariant": variant, "variantleadingscorer": variant, "variantlegend": 0,
                  "isdefault": 0, "active": 1, "islockable": 0, "ischampionsleague": 0, "locstring": KIND, "yearstart": 0, "yearend": 0,
                  "scoreclockcolor": value(own[0], "scoreclockcolor")}
        if variant < 2:
            values["islightcolor"] = variant                          # home is the dark one, away the light one, as in most menus
        if "scoreclocklogo" in c:
            values["scoreclocklogo"] = 0                              # the club's own logo in the scorebug, whatever the line it comes from has
        for name, v in values.items():
            _put(new, t.f[c[name]], v, name)
        rows.insert(mine[-1] + 1, ((team, address), bytes(new)))
    if len(rows) > t.max_records:
        raise ValueError(f"the roster has room for {t.max_records - t.cur_records + len(gone)} more jerseys")
    size = max(len(rows), t.cur_records) * t.rec_bytes
    buf[t.records_start:t.records_start + size] = b"".join(b for _, b in rows).ljust(size, b"\0")
    struct.pack_into("<H", buf, t.start + 18, len(rows))
    T.fix_crcs(buf)
    return bytes(buf)
