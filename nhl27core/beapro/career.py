"""The pro's career over all his saves. The game log in a save starts again every season and the game's own backups roll over,
so the manager leaves one small file per in-game date of every Be a Pro save it reads:
<home>/beapro/career/<pro>/<YYYY-MM-DD>.json. Only the manager's own folder is written, never a save.

Two careers can carry the same name: the folder's name holds the birth date, height, archetype byte and
record number too, and a file that cannot be the open save's past (`fits`: a run that was started again from an older save)
is left out."""
from __future__ import annotations

import json
import os
import re
import struct
from pathlib import Path

PHYSICAL = ["acceleration", "agility", "durability", "endurance", "speed", "strength"]       # the six that follow Health
_DAY = re.compile(r"^\d{4}-\d\d-\d\d$")


def read_seasons(body: bytes, pidx: int, goalie: bool = False) -> list[dict]:
    """The pro's own season totals, one row per club, season and type (0 regular, 9 preseason, 6 / 7 World Juniors), in the
    order the save holds them. After the nine blocks and a length come four tables, each a count, a zero and its rows: goalies
    of the World Juniors, goalies, skaters of the World Juniors, skaters. A skater's row has 52 bytes (checked on 29 saves:
    ice time and faceoffs add up to the game log's), a goalie's 48 (checked on the league's goalies)."""
    out, o = [], 4

    def u32(at):
        return struct.unpack_from("<I", body, at)[0]

    def u16(row, at):
        return struct.unpack_from("<H", row, at)[0]
    try:
        for _ in range(9):
            o += 4 + u32(o)
        o += 4
        for size in (48, 48, 52, 52):
            n, o = u32(o), o + 8
            for k in range(n if (size == 48) == goalie else 0):
                e = body[o + k * size:o + (k + 1) * size]
                if len(e) < size:
                    return out
                if u16(e, 0) != pidx:
                    continue
                r = {"team": u16(e, 2), "year": u16(e, 4), "type": e[6], "tier": e[7], "toi": struct.unpack_from("<I", e, 8)[0]}      # tier: 0 NHL, 1 AHL, 2 Europe, 6 juniors
                if goalie:
                    r.update(gp=e[0x27], ga=u16(e, 0x12), sa=u16(e, 0x24), w=u16(e, 0x16) + u16(e, 0x22) + e[0x2E])
                else:
                    r.update(gp=e[0x29], a=u16(e, 0x0C), g=u16(e, 0x16), pim=u16(e, 0x1A), pm=struct.unpack_from("<h", e, 0x1C)[0],
                             pts=u16(e, 0x1E), shots=u16(e, 0x24), foTaken=u16(e, 0x10), foWon=u16(e, 0x12))
                out.append(r)
            o += n * size
    except struct.error:                                       # shorter than its own counts say
        pass
    return out


def level_run(games: list[dict]) -> list[dict]:
    """The games since the last one numbered 1: the count restarts at every new level (and the coach's windows with it)."""
    start = 0
    for k, g in enumerate(games):
        if g["no"] == 1:
            start = k
    return games[start:]


def key(pro: dict) -> str:
    p = pro["player"]
    parts = (p["last"], p["first"], p["born"].replace("-", ""), p["heightIn"], p["ptype"], p["index"])
    return re.sub(r"[^A-Za-z0-9_-]", "_", "-".join(str(x) for x in parts)).lower()


def _team(t: dict | None) -> dict | None:
    return t and {k: t[k] for k in ("row", "name", "abbr", "league", "fullName", "primary", "secondary")}


def day(pro: dict, mtime: float = 0) -> dict:
    """What one save says about its day."""
    st = pro["store"]
    exp = {r["name"]: r["exp"] for r in pro["ratings"][1:]}
    return {"date": pro["date"], "mtime": mtime, "overall": pro["player"]["overall"], "team": _team(pro["teams"]["current"]),
            "tp": pro["logic"]["tp"], "nodes": sorted(pro["logic"]["nodes"]), "xfp": st["xfp"], "energy": st["energy"],
            "health": st["health"], "xfactors": [[x["id"], x["tier"]] for x in st["xfactors"]],
            "physical": {a: exp[a] for a in PHYSICAL if a in exp},
            "games": [dict(g, team=_team(g["team"]), opp=_team(g["opp"])) for g in pro["games"]],
            "totals": [dict(r, team=_team(r["team"])) for r in pro["totals"]]}


def folder(home: Path, pro: dict) -> Path:
    return Path(home) / "beapro" / "career" / key(pro)


def record(home: Path, pro: dict, mtime: float = 0) -> bool:
    """Write the save's day; of two saves on one in-game date the later one stays. True when the file changed."""
    if not _DAY.match(pro["date"] or ""):
        return False
    f = folder(home, pro) / f"{pro['date']}.json"
    old = _read(f)
    if old and old.get("mtime", 0) >= mtime:
        return False
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f.name + ".tmp")
    tmp.write_text(json.dumps(day(pro, mtime), separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, f)
    return True


def _read(f: Path) -> dict | None:
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) and "overall" in d and "games" in d else None


def known(home: Path, pro: dict) -> dict[str, float]:
    """{in-game date: the time of the save recorded for it}"""
    d = folder(home, pro)
    return {f.stem: (_read(f) or {}).get("mtime", 0) for f in d.glob("*.json") if _DAY.match(f.stem)} if d.is_dir() else {}


def fits(old: dict, pro: dict) -> bool:
    """Can `old` be a day in the open save's past? Its trait nodes are still owned, its season totals have not shrunk, and
    where both game logs cover a day they agree."""
    if old["date"] >= pro["date"] or not set(old["nodes"]) <= set(pro["logic"]["nodes"]):
        return False
    row = lambda r: ((r["team"] or {}).get("row"), r["year"], r["type"])
    now = {row(r): r["gp"] for r in pro["totals"]}
    if any(now.get(row(r), 0) < r["gp"] for r in old["totals"]):
        return False
    a, b = old["games"], pro["games"]
    if not b:
        return True
    start = max(b[0]["date"], a[0]["date"] if a else "")
    sig = lambda gs: {(g["date"], g["form"], g["toi"]) for g in gs}
    return sig(g for g in a if g["date"] >= start) <= sig(b) and \
        sig(g for g in b if start <= g["date"] < old["date"]) <= sig(a)


def past(home: Path, pro: dict) -> list[dict]:
    """The recorded days before the open save's, oldest first, and the open save itself as the last one."""
    d = folder(home, pro)
    days = [x for f in sorted(d.glob("*.json")) if _DAY.match(f.stem) and (x := _read(f))] if d.is_dir() else []
    return [x for x in days if fits(x, pro)] + [day(pro)]


def games(days: list[dict]) -> list[dict]:
    """Every known game of the career, oldest first."""
    out = {}
    for x in days:
        for g in x["games"]:
            out[(g["date"], g["level"], g["no"])] = g
    return [out[k] for k in sorted(out, key=lambda k: (k[0], k[2]))]
