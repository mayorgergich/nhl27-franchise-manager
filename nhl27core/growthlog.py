"""Ratings over a franchise's life, for the player page's growth chart.

The save keeps no past ratings, so the manager writes one small file per in-game date of the franchise it opens:
<home>/growth/<franchise id>/<YYYY-MM-DD>.json = {"date", "hash", "marks": [[date, word]], "players": {key: [overall,
projected, cat1..cat6]}} for every NHL and AHL player; marks = the season's dates the chart draws (season, deadline,
playoffs, draft). A later save on the same in-game date replaces the file. Player keys are history.player_key joined
with "|" (a record's position in the save is reused between seasons, that key is not). Only the manager's own folder is
written, never a save."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .franchise import FranchiseSave
from .history import player_key

_DAY = re.compile(r"^\d{4}-\d\d-\d\d$")


def key(p) -> str:
    return "|".join(player_key(p))


def folder(home: Path, fid: str) -> Path | None:
    fid = re.sub(r"[^A-Za-z0-9_.-]", "_", str(fid or ""))
    return Path(home) / "growth" / fid if fid.strip("._") else None


def _days(home: Path, fid: str):
    """The recorded days, oldest first."""
    d = folder(home, fid)
    for f in sorted(d.glob("*.json")) if d and d.is_dir() else ():
        if not _DAY.match(f.stem):
            continue
        try:
            day = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(day, dict):
            yield f.stem, day


def known(home: Path, fid: str) -> set[str]:
    """The save hashes already recorded."""
    return {day.get("hash") for _, day in _days(home, fid)}


def record(home: Path, fid: str, s: FranchiseSave, h: str, cats: dict, marks=(), calc=None) -> Path | None:
    """Write the save's day. cats = the category codes per kind, calc(p) = his computed ratings (default: from the save).
    None when that very save is recorded already or has no date."""
    d = folder(home, fid)
    if d is None or s.date is None:
        return None
    f = d / f"{s.date.isoformat()}.json"
    try:
        if json.loads(f.read_text(encoding="utf-8")).get("hash") == h:
            return None
    except (OSError, ValueError, AttributeError):
        pass
    calc = calc or s.calc
    out = {}
    for p in s.players:
        if p.league in ("NHL", "AHL"):
            c = calc(p)
            out[key(p)] = [int(c["FLFh"]), int(s.projected_overall(p))] + [int(c[k]) for k in cats[p.kind]]
    d.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f.name + ".tmp")
    tmp.write_text(json.dumps({"date": s.date.isoformat(), "hash": h, "marks": [list(m) for m in marks], "players": out},
                              separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, f)
    return f


def load(home: Path, fid: str, until: str = "") -> dict:
    """{"players": {key: [[date, overall, projected, cat1..], ...] oldest first}, "marks": [[date, word], ...]}.
    until = the open save's in-game date: a restored older save doesn't show the seasons played after it."""
    players: dict[str, list[list]] = {}
    marks: dict[tuple, None] = {}
    for date, day in _days(home, fid):
        if until and date > until:
            continue
        for k, v in (day.get("players") or {}).items():
            players.setdefault(k, []).append([date] + v)
        for m in day.get("marks") or []:
            marks[tuple(m)] = None
    return {"players": players, "marks": [list(m) for m in sorted(marks)]}
