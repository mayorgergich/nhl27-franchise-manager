"""Reads a Be a Pro slot (BeAPro<n>); never writes one.

The slot is a franchise-style store: the pro is a normal player record and his career lives in one chunk (LOGIC), the raw
image of the game's own buffer:
  +0x000 u32 his record number        +0x1356 i8 stage of the career     +0x135D/E/F u8 club, farm club, NHL club
  +0x17A8 u32 EXP per attribute       +0x182C u8 rating per attribute    +0x1846 u8 progress in the bracket, percent
  +0x18EC i32 EXP gained in play      +0x1960 i32 the same in total      +0x1978 overall at the last reward
  +0x197C u16 trait points            +0x1980 one bit per bought trait node, bit = family x 20 + index - 1
Two more chunks hold what changes between games: STATE (X-Factor points, Energy, Health, the line scores, owned
X-Factors) and STATS (the season's games, 62 bytes each, with the form score). Likeability is in none of them.
Known from saved careers of forwards; a goalie's attributes are read by the same rules, from the game's code."""
from __future__ import annotations

import datetime
import json
import struct
from pathlib import Path

from ..chemistry import RGQY
from ..container import read_chunks, read_param, read_slot
from ..franchise import COMP, LIVE_MAPS, PROJ_MAPS, START_MAPS, FranchiseSave
from ..tdb import TDB
from . import xp
from .data import ATTRS, CODES, GOALIE_ATTRS, GOALIE_CODES, load

LOGIC = 0xC0F3C086
FEEDBACK = 0x0799DA33
STATE = 0x1B9A22BB
STATS = 0x1F5B3F0C
KEYS = {"xfp": 0xEB, "health": 0xF1, "energy": 0xF2}
LINE_KEYS = {"primary": 18, "pp": 19, "pk": 20, "ea": 21, "so": 22}      # 0-10,000; +10 = the line / unit it gives (0-based)
TYPE_KEY = {"skater": {5: 0, 6: 1, 7: 2, 8: 3, 9: 4, 10: 5, 1: 6, 2: 7, 3: 8, 4: 9},      # record type byte -> curve key
            "goalie": {0: 10, 1: 11, 2: 12}}
DAY0 = datetime.date(1900, 1, 1)
GAME = 62
TDB_CHUNK = 0x423A2DAC
SEASON_ROW0, SEASON_STRIDE, SEASON_ROWS = 0xFA, 0xBC, 25


def _u16(b, o):
    return struct.unpack_from("<H", b, o)[0]


def _u32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def _i32(b, o):
    return struct.unpack_from("<i", b, o)[0]



def _by_code(maps: list) -> dict:
    return {c: o for m in maps for o, c in m.items()}


def _meta(sd) -> dict:
    raw = sd.vfile("__SaveLoadMetaData")
    if not raw:
        return {}
    try:
        plen = struct.unpack_from("<Q", raw, 0)[0]
        return json.loads(raw[16:16 + plen].split(b"\0")[0].decode("utf-8", "replace"))
    except (ValueError, struct.error):
        return {}


def is_pro_slot(name: str) -> bool:
    return name.startswith("BeAPro") and name[6:].isdigit()


def list_slots(save_dir: Path) -> list[dict]:
    """Every BeAPro<n> slot in the save folder with its metadata (read without decoding the payload)."""
    out = []
    for d in sorted(Path(save_dir).glob("BeAPro*")):
        if not (d.is_dir() and is_pro_slot(d.name) and (d / "DATA").is_file()):
            continue
        try:
            sd = read_slot(d)
            meta = _meta(sd)
            param = read_param(d)
        except (OSError, ValueError, struct.error):
            continue
        out.append({"slot": d.name, "backup": bool(meta.get("IsBackup")), "meta": meta, "title": param.get("title", ""),
                    "detail": param.get("detail", ""), "mtime": (d / "DATA").stat().st_mtime})
    return out


def default_slot(slots: list[dict]) -> str | None:
    mains = [s for s in slots if not s["backup"]] or slots
    return max(mains, key=lambda s: s["mtime"])["slot"] if mains else None


def archetypes() -> list[dict]:
    return load("archetypes")


def blocks(b: bytes) -> list[bytes]:
    """The length-prefixed blocks of a state chunk (u32 total, then u32 length + body each)."""
    p, out = 4, []
    while p + 4 <= len(b):
        n = _u32(b, p)
        if p + 4 + n > len(b):
            break
        out.append(b[p + 4:p + 4 + n])
        p += 4 + n
    return out


def read_store(body: bytes) -> dict:
    """{'energy', 'health', 'xfp', 'scores': {kind: 0-10,000}, 'units': {kind: 0-based}, 'xfactors': [{id, tier}]};
    a value the save does not hold is None."""
    bl = blocks(body) if body else []
    kv = {}
    if bl and len(bl[0]) >= 8:
        n = struct.unpack_from("<Q", bl[0], 0)[0]
        if 8 + 8 * n <= len(bl[0]):
            kv = dict(struct.unpack_from("<Ii", bl[0], 8 + 8 * i) for i in range(n))
    xf = []
    if len(bl) > 1 and len(bl[1]) >= 8:
        n = struct.unpack_from("<Q", bl[1], 0)[0]
        if len(bl[1]) == 8 + 4 * n:
            xf = [{"id": bl[1][10 + 4 * i], "tier": bl[1][11 + 4 * i]} for i in range(n)]
    d = {k: kv.get(c) for k, c in KEYS.items()}
    d.update(scores={k: kv.get(c) for k, c in LINE_KEYS.items()}, units={k: kv.get(c + 10) for k, c in LINE_KEYS.items()},
             xfactors=xf)
    return d


def read_games(body: bytes) -> list[dict]:
    """The season's games, oldest first: date, team and opponent rows, level byte, seconds on ice, form score, points."""
    bl = blocks(body) if body else []
    if len(bl) < 2 or len(bl[1]) < 8:
        return []
    b = bl[1]
    n = struct.unpack_from("<Q", b, 0)[0]
    if len(b) != 8 + GAME * n:
        return []
    out = []
    for i in range(n):
        e = b[8 + GAME * i:8 + GAME * (i + 1)]
        out.append({"date": (DAY0 + datetime.timedelta(days=_u16(e, 0))).isoformat(), "team": _u16(e, 4), "opp": _u16(e, 6),
                    "toi": _u16(e, 8), "level": e[14], "form": e[22], "no": e[23], "a": e[26], "g": e[28],
                    "pm": struct.unpack_from("<b", e, 38)[0], "shots": e[45]})
    return out


def level_run(games: list[dict]) -> list[dict]:
    """The games since the last one numbered 1: the count restarts at every new level (and the coach's windows with it)."""
    start = 0
    for k, g in enumerate(games):
        if g["no"] == 1:
            start = k
    return games[start:]


def archetype_of(p, base: dict) -> dict | None:
    """The pro's archetype from the record's type byte. The starting ratings alone mislead: a new pro can carry another
    type's template, and every season start overwrites them. They are the fall-back for a type byte not known here."""
    key = TYPE_KEY[p.kind].get(p.ptype)
    return next((a for a in archetypes() if a["key"] == key), None) or match_archetype(base, p.kind == "goalie")


def match_archetype(base: dict, goalie: bool = False) -> dict | None:
    """The archetype whose starting ratings fit the base copy on every rating."""
    for a in archetypes():
        if (a["key"] >= 10) == goalie and all(lo <= base[n] <= hi for n, (lo, hi) in a["start"].items()):
            return a
    return None


def _pro(fs, number: int):
    """The pro's record: his number is a player id, which is also the record's place until players retire."""
    named = (fs.meta.get("PlayerFirstName"), fs.meta.get("PlayerLastName"))
    found = [p for p in fs.players if p.pid == number] + [p for p in [fs.by_rec.get(number)] if p]
    return next((p for p in found if (p.first, p.last) == named), found[0])


def read_pro(slot: Path, fs: FranchiseSave | None = None) -> dict:
    slot = Path(slot)
    fs = fs or FranchiseSave(slot)
    ch = {c["id"]: c["body"] for c in fs.chunks}
    b = ch[LOGIC]
    meta = fs.meta
    pidx = _u32(b, 0)
    p = _pro(fs, pidx)
    rec = fs.rec_bytes(p, original=True)
    goalie = p.kind == "goalie"
    names, codes = (GOALIE_ATTRS, GOALIE_CODES) if goalie else (ATTRS, CODES)
    live, base, proj = (_by_code(m[p.kind]) for m in (LIVE_MAPS, START_MAPS, PROJ_MAPS))
    base_vals = {n: rec[base[c]] for n, c in zip(names, codes)}
    arch = archetype_of(p, base_vals)
    key = arch["key"] if arch else None
    ratings = []
    for i, (name, code) in enumerate(zip(names, codes)):
        e = _u32(b, 0x17A8 + 4 * i)
        r = {"attr": i, "name": name, "code": code, "live": rec[live[code]], "base": rec[base[code]],
             "start": arch["start"][name][0] if arch and name in arch["start"] else rec[base[code]],
             "proj": rec[proj[code]], "chunk": b[0x182C + i], "exp": e, "gained": _i32(b, 0x18EC + 4 * i),
             "progress": b[0x1846 + i] if i else None}
        if i and key is not None:
            r.update(progress=xp.progress(key, i, e),        # the saved percentage above lags behind the EXP at times
                     curve=xp.curve_of(key, i), fromExp=xp.rating(key, i, e), toNext=xp.exp_to_next(key, i, e),
                     pointCost=xp.point_cost(key, i, xp.rating(key, i, e)))
        ratings.append(r)
    db = fs.db if fs.db else TDB(ch[TDB_CHUNK])

    def team(n):
        if n is None or n >= len(fs.teams):
            return None
        t = fs.teams[n]
        return {"row": t.row, "name": t.name, "abbr": t.abbr, "league": t.league,
                "primary": t.primary, "secondary": t.secondary, "fullName": t.full_name}
    seasons = [k for k in range(SEASON_ROWS)
               if any(b[SEASON_ROW0 + k * SEASON_STRIDE + j] not in (0, 0xFF) for j in range(0xAC))]
    from . import traits                                     # the bitset runs on into other flags: known nodes only
    known = traits.tree(goalie)
    bought = []
    for bit in range(8 * (0x1AA8 - 0x1980)):
        if b[0x1980 + bit // 8] >> (bit % 8) & 1:
            f, n = divmod(bit, 20)
            if 20001 + f * 100 + n in known:
                bought.append(20001 + f * 100 + n)
    logic = {"stage": struct.unpack_from("<b", b, 0x1356)[0], "team": b[0x135D], "orgB": b[0x135E], "orgC": b[0x135F],
             "seasons": seasons, "lastOverall": b[0x1978], "tp": _u16(b, 0x197C), "expGained": _i32(b, 0x1960), "nodes": bought}
    # his line: his row of the roster table
    rg = db.table("rgQY")
    rows = [i for i in range(rg.cur_records) if rg.get(i, RGQY["playerindex"]) == pidx]
    live_rows = [i for i in rows if rg.get(i, RGQY["key"]) // 40 == rg.get(i, RGQY["team"])]
    row = (live_rows or rows or [None])[0]
    roster = None
    if row is not None:
        slots = sorted(n for n, c in RGQY.items()
                       if n not in ("key", "team", "playerindex", "jersey", "rosterstatus", "playerstyle")
                       and rg.get(row, c))
        roster = {"row": row, "team": rg.get(row, RGQY["team"]), "jersey": rg.get(row, RGQY["jersey"]),
                  "status": rg.get(row, RGQY["rosterstatus"]), "style": rg.get(row, RGQY["playerstyle"]),
                  "slots": slots}
    # the club: the roster row (the logic chunk's own team byte stays on the junior club after the draft, then turns 0xFF)
    here = team(roster["team"]) if roster else team(logic["team"])
    games = read_games(ch.get(STATS, b""))
    for g in games:
        g["team"], g["opp"] = team(g["team"]), team(g["opp"])
    fb = ch.get(FEEDBACK, b"")
    pos = [i for i in range(len(fb) - 8) if fb[i:i + 8] == b"\xff\xff\xff\xff\xba\0\0\0"]
    empty = fb[pos[0]:pos[0] + 212] if pos else b""
    born = p.born
    on = fs.date or datetime.date.today()
    return {
        "slot": slot.name, "title": fs.param.get("title", ""), "detail": fs.param.get("detail", ""), "meta": meta,
        "date": fs.date.isoformat() if fs.date else "", "backup": bool(meta.get("IsBackup")),
        "player": {"index": pidx, "first": p.first, "last": p.last, "pos": meta.get("PositionString") or p.pos,
                   "kind": p.kind, "ptype": p.ptype, "born": born.isoformat() if born else "",
                   "age": p.age(on) if born else None, "heightIn": rec[0x160] + 54,
                   "jersey": roster["jersey"] if roster else p.jersey,
                   "overall": rec[0x1C3], "overallBase": rec[0x1ED], "overallProj": rec[0x1CC],
                   "draftPick": _u16(rec, 0xA4), "draftRound": rec[0x152], "draftedBy": rec[0x153],
                   "categories": {c: rec[o] for o, c in COMP[p.kind].items()}},
        "archetype": arch and {"index": arch["index"], "name": arch["name"], "key": arch["key"],
                               "summary": arch["summary"]},
        "ratings": ratings, "logic": logic,
        "teams": {"current": here, "orgB": team(logic["orgB"]), "orgC": team(logic["orgC"])},
        "roster": roster, "store": read_store(ch.get(STATE, b"")), "games": games,
        "line": meta.get("LineId"), "injured": bool(meta.get("IsPlayerInjured")),
        "feedback": {"entries": len(pos), "used": sum(1 for q in pos if fb[q:q + 212] != empty)},
    }
