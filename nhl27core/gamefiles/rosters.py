"""The default roster, its teams and its fields, read from the player's own game.

The game keeps its default roster in `t3db/nhl_game.db`, together with tables a custom roster does not have. `database`
puts the 59 roster tables together as the game does when the default roster is saved unchanged: the result is byte for
byte the database of such a save. `slot` wraps it like a RosterCustom slot, so the Roster Manager opens it as any other
(read only, in the app's own folder; the game never sees it).
"""
from __future__ import annotations

import json
import struct
import time
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

from .. import tdb
from ..container import lz4_compress

NAME = "RosterCustom0"
# the tables of a custom roster, in the order of a game-made one (the order differs from save to save)
TABLES = """ajmx yvSd cPbu vbHh wgjx gDry YzeG LlVk oqXN MqdK NDEo RBQQ vteG xFhE nrBC yuHm Njxh ihmS OEtS sayM eUgM zENB inlv VMGp
IIYm XNSm ulGe caBZ RzQW hcSD Iwiq ttOk Gouf LsGe QEoV waJT AJKN nAUy RJvy LScw GYmv IiAd KEcc tSnW LmeT YpCH oYeE kTZD kQeB uiEj
lVMf HlFf ySfc vaHq EZEI fqsU xieT cTuP EDvS""".split()
MARKED = ("EZEI", "fqsU")                   # the game sets one more flag (4) on these two when it saves
PLAYER_TABLES = ("cPbu", "yvSd", "ajmx", "yuHm", "lVMf")
EDIT_TABLES = (*PLAYER_TABLES, "ulGe", "caBZ", "QEoV", "LScw", "sayM", "ttOk")
VERSION = struct.pack("<d64s", 71.0, b"1.031")          # of the game's RosterCustom slots
# what the game writes for its default roster. It does not check it when it loads a roster (tested): edited ones keep it
CONTENT_MARK = "1c0xR71LoeHZ1GRNK50IWT8o2X3oaY4W2vSb3AjDuL4SM7TM3RWBGq"
BLOCKS = 80                                 # room of the slot: 80 x 32 KiB


def _source(g) -> tdb.TDB:
    raw = g.files.read(g.files.find("t3db/nhl_game.db"))
    if not tdb.crcs_ok(raw):
        raise ValueError("the checksums of the default roster do not verify")
    return tdb.TDB(raw)


def database(src: tdb.TDB) -> bytes:
    body, index = bytearray(), bytearray()
    for name in TABLES:
        t = src.table(name)
        index += name[::-1].encode("latin-1") + struct.pack("<I", len(body))
        at = len(body)
        body += src.data[t.start:t.data_crc_off + 4]
        if name in MARKED:
            struct.pack_into("<I", body, at, t.flags | 4)
    size = 24 + len(index) + 4 + len(body)
    out = bytearray(struct.pack("<2sHIIIII", b"DB", 0x800, 0, size, 0, len(TABLES), 0) + index + bytes(4) + body)
    tdb.fix_crcs(out)
    return bytes(out) + struct.pack("<4IH", 0x58B72ED9, 0, size, 0, 1)       # the directory of the one part it has


def slot(dec: bytes, title: str, detail: str, when: int) -> dict[str, bytes]:
    """{path: content} of a RosterCustom slot with the database `dec`. `when` (seconds since 1970) dates it."""
    def part(content):
        return struct.pack("<QQ", len(content), when * 10**9) + content
    date = time.strftime("%Y%m%d%H%M%S", time.gmtime(when))
    meta = {"FileType": "roster_h2h", "FileDescription": title, "CRCValue": CONTENT_MARK, "FileModifiedDate": date,
            "FileCreateDate": date, "FileDisplayName": title}
    text = "{\n" + ",\n".join(f"{json.dumps(k)}:{json.dumps(v)}" for k, v in meta.items()) + "\n}"
    data, index = bytearray(), bytearray()
    for name, content in (("__SaveLoadFileInfo", b'{\n"IsBackup":false\n}'),
                          (NAME, b"\x01" + lz4_compress(dec) + struct.pack("<I", len(dec))),
                          ("__SaveLoadMetaData", text.encode()), ("__SaveloadVer", VERSION)):
        blob, at = part(content), len(data)
        data += blob
        index += struct.pack("<32sQQQQQQ", name.encode(), 1, len(blob), at, at + len(blob), 0, 0)
    param = struct.pack("<128s128s1024s48x", f"{title} 1".encode(), title.encode(), detail.encode())
    return {"DATA": bytes(data), "INDEX": bytes(index), "NAME": NAME.encode(), "sce_sys/param.bin": param,
            "sce_sys/blocks.bin": struct.pack("<Q", BLOCKS)}


def default_slot(g, when: int) -> dict[str, bytes]:
    return slot(database(_source(g)), g.loc["TXT_SAVE_SUBTITLE_ROSTERCUSTOM"], g.loc["TXT_SAVE_DESCRIPTION_ROSTERCUSTOM"], when)


# ------------------------------------------------------------------------------------------------ teams and fields
def _meta_fields(g) -> dict:
    """{table: {code: attributes}}: names and value ranges; codes as the saves store them."""
    root = ET.fromstring(g.files.read(g.files.find("nhl_game-meta.xml")))
    return {t.get("shortname")[::-1]: {f.get("shortname")[::-1]: f.attrib for f in t.iter("field")} for t in root.iter("table")}


def _constant(t) -> set:
    """The fields that have one value in the whole table."""
    recs = [int.from_bytes(t.record_bytes(i), "little") for i in range(t.cur_records)]
    seen = 0
    for r in recs:
        seen |= r ^ recs[0]
    return {f["name"] for f in t.fields if not seen >> f["bit"] & (1 << f["bits"]) - 1}


def _sheets(db, code) -> dict[int, str]:
    """{team: how complete its lineup is}: "full" = every place is held by one player and 20 dress."""
    t, dressed = db.table("ulGe"), code("ulGe", "rosterstatus")
    places = [f["name"] for f in t.fields if f["bits"] == 1 and f["name"] != dressed]
    held = defaultdict(lambda: dict.fromkeys((*places, dressed), 0))
    for i in range(t.cur_records):
        team = held[t.get(i, code("ulGe", "team"))]
        for f in team:
            team[f] += t.get(i, f)
    out = {}
    for team, n in held.items():
        once = all(n[f] == 1 for f in places)
        out[team] = ("full" if n[dressed] == 20 else "compact") if once else "partial" if any(n[f] for f in places) else "none"
    return out


def world(g) -> dict:
    """roster_world.json. teams: number -> name, abbreviation, league, kind of league, lineup; fields of the player tables:
    code -> name, range, whether its meaning was checked in the game, whether everyone has the same value."""
    notes = json.loads((Path(__file__).resolve().parents[1] / "data" / "roster_notes.json").read_text(encoding="utf-8"))
    db, meta = _source(g), _meta_fields(g)

    def code(table, name):
        return next(c for c, a in meta[table].items() if a["name"] == name)
    t, ids = db.table("KLsf"), {n: code("KLsf", n) for n in ("leagueid", "name")}
    leagues = {}
    for i in range(t.cur_records):
        number, key = t.get(i, ids["leagueid"]), t.text(i, ids["name"])
        leagues[number] = notes["leagues"].get(str(number)) or [g.loc.get(key, key), "special"]        # a new league: listed only
    t, ids = db.table("ttOk"), {n: code("ttOk", n) for n in ("index", "teamname", "abbrname", "league")}
    sheets, teams = _sheets(db, code), {}
    for i in range(t.cur_records):
        number, league = t.get(i, ids["index"]), t.get(i, ids["league"])
        name, kind = leagues.get(league, ["", "special"])
        teams[str(number)] = {"name": t.text(i, ids["teamname"]), "abbr": t.text(i, ids["abbrname"]), "league": league,
                              "leagueName": name, "category": kind, "sheet": sheets.get(number)}
    fields = {}
    for tn in PLAYER_TABLES:
        same, checked = _constant(db.table(tn)), set(notes["verified"].get(tn, "").split())
        fields[tn] = {c: {"name": a["name"], "type": "string" if a["type"].endswith("STRING") else "int", "lo": a["rangelow"],
                          "hi": a["rangehigh"], "status": "VERIFIED" if c in checked else "NAME-BASED", "constant": c in same}
                      for c, a in meta[tn].items()}
    return {"teams": teams, "fields": fields}


def moves(g) -> dict:
    """rostermoves.json. tables: field name -> [code, bits]; sids: every table with a player id -> the code of that id."""
    db, meta = _source(g), _meta_fields(g)
    return {"tables": {tn: {a["name"]: [c, db.table(tn).f[c]["bits"]] for c, a in meta[tn].items()} for tn in EDIT_TABLES},
            "sids": {tn: c for tn in TABLES for c, a in meta[tn].items() if a["name"] == "game_id"}}


FILES = {"roster_world.json": world, "rostermoves.json": moves}
