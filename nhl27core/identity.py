"""Which franchise a slot holds. The game reuses slot names (BeAGM0-11): a franchise deleted or archived frees its
name, and the next new franchise gets it. The manager's history (snapshots, backups, pending changes, overall
history) must not mix two franchises that used the same slot name.

Identity = what the save already gives, read without decoding the main file:
  team  the controlled team, `__SaveLoadMetaData` TeamFullName (what FranchiseSave.controlled_team() matches)
  gm    the GM name, `__SaveLoadMetaData` UserName
  date  the in-game date, param.bin detail ("June 24, 2027"; SeasonYear when the detail has none)

The rule (decide): the slot holds the same franchise as before when its content equals one of the manager's
copies of it (a restore, an unchanged slot), or when team and GM are the same and the in-game date did not go
back. A different team or GM, a date earlier than the slot's last known state with no matching copy, a slot that
was missing when the manager last looked, or a slot the manager itself created in a free name start a new
franchise history. Same team + same GM + a later date can't be told apart from the same franchise played on.
"""
from __future__ import annotations

import datetime
import json
import struct
from pathlib import Path

from .container import parse_index, read_vfile
from .franchise import parse_date

FIELDS = ("team", "gm", "date")


def _meta(raw: bytes) -> dict:
    try:
        plen = struct.unpack_from("<Q", raw, 0)[0]
        return json.loads(raw[16:16 + plen].split(b"\0")[0].decode("utf-8", "replace"))
    except (ValueError, struct.error):
        return {}


def _meta_from_files(slot: Path) -> dict:
    """__SaveLoadMetaData of a slot folder: INDEX, then only that virtual file's extents of DATA."""
    for e in parse_index((slot / "INDEX").read_bytes()):
        if e["name"] == "__SaveLoadMetaData":
            parts = []
            with open(slot / "DATA", "rb") as fh:
                for start, end, _, _ in e["extents"]:
                    fh.seek(start)
                    parts.append(fh.read(end - start))
            return _meta(b"".join(parts))
    return {}


def _from(meta: dict, param: bytes, title_too: bool) -> dict:
    detail = param[256:1280].split(b"\0")[0].decode("utf-8", "replace")
    date = parse_date(detail)
    if date is None:
        v = str(meta.get("SeasonYear", ""))
        try:
            date = datetime.date(int(v[:4]), int(v[4:6]), int(v[6:8]))
        except ValueError:
            date = None
    out = {"team": str(meta.get("TeamFullName", "")), "gm": str(meta.get("UserName", "")),
           "date": date.isoformat() if date else ""}
    if title_too:
        out["title"] = param[0:128].split(b"\0")[0].decode("utf-8", "replace")
    return out


def identity_of(slot: Path | None = None, content: dict | None = None, title: bool = True) -> dict:
    """{team, gm, date (ISO or ""), title} of a slot folder or of its content ({relpath: bytes}, store.read_tree).
    title is for display only; it is not part of the identity (a reused name gets the same title)."""
    if content is not None:
        meta = {}
        for e in parse_index(content["INDEX"]):
            if e["name"] == "__SaveLoadMetaData":
                meta = _meta(read_vfile(content["DATA"], e))
                break
        return _from(meta, content["sce_sys/param.bin"], title)
    slot = Path(slot)
    return _from(_meta_from_files(slot), (slot / "sce_sys" / "param.bin").read_bytes(), title)


def identity_of_save(save) -> dict:
    """The same identity from a parsed FranchiseSave (controlled_team(), gm, date)."""
    t = save.controlled_team()
    return {"team": t.name if t else save.meta.get("TeamFullName", ""), "gm": save.gm,
            "date": save.date.isoformat() if save.date else "", "title": save.title}


def _norm(s) -> str:
    return " ".join(str(s or "").split()).casefold()


def same_people(a: dict, b: dict) -> bool:
    """Same controlled team and same GM name."""
    return _norm(a.get("team")) == _norm(b.get("team")) and _norm(a.get("gm")) == _norm(b.get("gm"))


def date_went_back(now: dict, ref: dict) -> bool:
    return bool(now.get("date") and ref.get("date") and now["date"] < ref["date"])


def label(ident: dict) -> str:
    """'Montreal Canadiens · NAME · 2027-06-24' for messages."""
    return " · ".join(x for x in (ident.get("team") or "no team", ident.get("gm") or "no GM name",
                                  ident.get("date") or "no date"))


def decide(ident: dict, h: str, current: dict | None, copies: list[dict], new_id: str,
           gone: str | None = None, force_new: str | None = None) -> dict:
    """Which franchise a slot holds now.
    ident, h: the slot's identity and content hash now.
    current: the slot's last known state {id, team, gm, date, hash} (None = no history at all).
    copies: the manager's copies of this slot, newest first, each {id, team, gm, date, hash, time}.
    new_id: the id to use if this is a new franchise. gone: when the slot was seen missing (time) or None.
    force_new: a reason that makes it a new franchise (the manager created the slot in a free name).
    Returns {id, change (first | same | restored | new), reason}."""
    def out(fid, change, reason=""):
        return {"id": fid, "change": change, "reason": reason}

    if current is not None and current.get("hash") == h and not force_new:
        return out(current["id"], "same")
    hit = next((c for c in copies if c.get("hash") == h), None)
    if hit is not None and not force_new:
        if current is not None and hit["id"] == current["id"]:
            return out(hit["id"], "same", f"the save equals the manager's copy of {hit.get('time', '?')}")
        return out(hit["id"], "restored", f"the save equals the manager's copy of {hit.get('time', '?')} "
                                          f"({label(hit)})")
    if current is None:
        return out(new_id, "first")
    if force_new:
        return out(new_id, "new", force_new)
    if gone:
        return out(new_id, "new", f"the slot was empty when the manager looked at {gone}; it was created again")
    if not same_people(ident, current):
        return out(new_id, "new", f"another team or GM: {label(current)} before, {label(ident)} now")
    if date_went_back(ident, current):
        return out(new_id, "new", f"the in-game date went back from {current['date']} to {ident['date']} and the "
                                  f"save equals none of the manager's copies")
    return out(current["id"], "same")
