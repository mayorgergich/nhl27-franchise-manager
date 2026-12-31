"""Team logos and player faces (read-only).

The images are an export of the game's own textures: media/ in the app's data folder, with logos/<team index>.png (512x512),
faces/<player id>.png (512x340)
and index.json. Those keys are the game's roster database ids (ttOk.qEfv, cPbu.zIBw), not the franchise save's:
  - logos: a franchise club row is not the logo index (row 32 = Abbotsford, logo 32 = an All-Star squad), so clubs are
    matched by full name (all 64 NHL + AHL clubs match on the real saves);
  - faces: the franchise record keeps the roster id at +0x80 (u32, = cPbu.zIBw = the face file's key) and the portrait
    art id at +0x9C (u16, = cPbu.rnOl), VERIFIED 4,275 / 4,275 on a Jan 6 save. Game-generated players (draft classes) have
    +0x80 = 0xFFFFFFFF but an art id: their face is the exported
    texture with that art id when there is one.
Everything returns "" when the cache, the index or the file is missing; the app then shows the abbreviation / no face.
NHL27FM_MEDIA overrides the folder."""
from __future__ import annotations

import json
import os
import unicodedata
from pathlib import Path

from . import gamedata

_STATE: dict = {}


def media_dir() -> Path:
    return Path(os.environ.get("NHL27FM_MEDIA") or gamedata.user_dir() / "media")


def _norm(s) -> str:
    return unicodedata.normalize("NFC", (s or "").strip().lower())


def _index() -> dict:
    d = media_dir()
    if _STATE.get("dir") == d:
        return _STATE
    _STATE.clear()
    _STATE["dir"] = d
    logos, faces = {}, {}
    try:
        idx = json.loads((d / "index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        idx = {}
    for k, v in (idx.get("logos") or {}).items():
        if v.get("status") == "ok" and v.get("team"):
            logos.setdefault(_norm(v["team"]), v["file"])
    by_art: dict = {}
    for k, v in (idx.get("faces") or {}).items():
        if v.get("status") == "ok":
            faces[str(k)] = v["file"]
            if v.get("artid") is not None:
                by_art.setdefault(int(v["artid"]), v["file"])
    _STATE.update(logos=logos, faces=faces, by_art=by_art)
    return _STATE


def _url(rel: str | None) -> str:
    if not rel:
        return ""
    p = media_dir() / rel
    return p.as_uri() if p.is_file() else ""


def logo_url(team) -> str:
    """file:// URL of the club's logo, or ""."""
    if team is None:
        return ""
    return _url(_index()["logos"].get(_norm(getattr(team, "full_name", ""))))


ROSTER_ID, ART_ID = 0x80, 0x9C


def face_url(fs, player) -> str:
    """file:// URL of the player's face: by his roster id (+0x80), else (generated players) by his art id (+0x9C);
    "" when the export has neither."""
    if fs is None or player is None:
        return ""
    try:
        rec = fs.rec_bytes(player, original=True)
    except Exception:                                   # noqa: BLE001
        return ""
    ix = _index()
    rid = int.from_bytes(rec[ROSTER_ID:ROSTER_ID + 4], "little")
    if rid != 0xFFFFFFFF and str(rid) in ix["faces"]:
        return _url(ix["faces"][str(rid)])
    art = int.from_bytes(rec[ART_ID:ART_ID + 2], "little")
    return _url(ix["by_art"].get(art))
