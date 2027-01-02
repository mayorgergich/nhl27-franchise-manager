"""Club logos, player faces and jerseys: the game's own pictures, read from the player's copy of NHL 27 when a page needs one.

The app ships none. pictures.json in the game data (nhl27core.gamefiles.pictures) says where each one is; `load` reads it,
and app/pictures.py keeps what was read in the cache folder. The keys:
  - logos: a franchise club row is not the logo's number, so clubs are matched by full name in the game's roster database;
  - faces: the franchise record has the portrait's number at +0x9C (u16). Players the game generated have a number too, but
    no picture.
Without a picture the pages show the club's letters in its colours and a plain silhouette. NHL27FM_PICTURES=0 turns all
pictures off."""
from __future__ import annotations

import json
import os
import shutil
import unicodedata
import zlib
from pathlib import Path

from . import gamedata, palette
from .gamefiles import pictures
from .gamefiles.archive import GameFilesError

ART_ID = 0x9C
URL = "image://game/"
_STATE: dict = {}
_ANY: dict = {}
own_face = None                              # number -> the address of the player's own headshot for it, or "" (app.headshots)


def norm(s) -> str:
    return unicodedata.normalize("NFC", (s or "").strip().lower())


LETTERS = str.maketrans({"\u043e": "o", "ø": "o", "ł": "l", "æ": "ae", "ß": "ss"})     # the first is a Cyrillic o: the game's Malmö has one


def plain(s) -> str:
    """For sorting and searching: lower case, without accents."""
    return "".join(c for c in unicodedata.normalize("NFD", norm(s)) if not unicodedata.combining(c)).translate(LETTERS)


def open_game(folder) -> None:
    """The game folder the pictures come from; None = only the ones that are in the cache already."""
    _STATE.clear()
    try:
        raw = b"" if os.environ.get("NHL27FM_PICTURES") == "0" else gamedata.path("pictures.json").read_bytes()
        cat = json.loads(raw)
    except (OSError, ValueError):
        raw, cat = b"", {}
    top = gamedata.user_dir("cache") / "pictures"
    _STATE.update(cat=cat, game=Path(folder) if folder else None, cache=top / f"{zlib.crc32(raw):08x}")
    if raw and top.is_dir():                                # the game was updated: its pictures are read again
        for old in top.iterdir():
            if old != _STATE["cache"]:
                shutil.rmtree(old, ignore_errors=True)


def _has(kind, number) -> bool:
    if str(number) not in _STATE.get("cat", {}).get(kind, ()):
        return False
    return _STATE["game"] is not None or cached(kind, number).is_file()


def reader(read) -> None:
    """read(name) -> (width, height, pixels): for the pictures of the FILES page, filed under "any"."""
    _ANY["read"] = read


def cached(kind, number) -> Path:
    return _STATE["cache"] / f"{kind}-{number}.png"


def load(kind, number):
    """(width, height, RGBA bytes) from the game folder, or None."""
    if kind == "any":
        try:
            return _ANY["read"](number)
        except (OSError, ValueError, LookupError, GameFilesError, zlib.error):
            return None
    if not _STATE.get("cat") or _STATE["game"] is None:
        return None
    if kind == "mark" and str(number) not in _STATE["cat"][kind]:       # one club has no small logo
        kind = "logo"
    try:
        return pictures.read(_STATE["game"], _STATE["cat"], kind, number)
    except (OSError, ValueError, LookupError, GameFilesError, zlib.error):      # the game is being updated, a drive is gone
        return None


def club_mark(team) -> str:
    """What the pages show for a club (Logo.qml): "club:<letters>:<colour>:<ring>:<the logo's number, or nothing>"."""
    if team is None:
        return ""
    pal = palette.team_palette(team.primary, team.secondary)
    art = _STATE.get("cat", {}).get("clubs", {}).get(norm(team.full_name))
    return f"club:{team.abbr}:{pal['badge']}:{pal['badgeRing']}:{art if art is not None and _has('logo', art) else ''}"


def jersey_url(key, big=False) -> str:
    """The address of a jersey's menu picture for the pages (`key` = cut_club_variant), or ""."""
    for kind in ("jerseyxl", "jersey") if big else ("jersey", "jerseyxl"):
        if _has(kind, key):
            return f"{URL}{kind}/{key}"
    return ""


def face_url(fs, player) -> str:
    """The address of the player's face for the pages, or ""."""
    if fs is None or player is None or not _STATE.get("cat"):
        return ""
    try:
        rec = fs.rec_bytes(player, original=True)
    except Exception:                                   # noqa: BLE001
        return ""
    art = int.from_bytes(rec[ART_ID:ART_ID + 2], "little")
    return face(art)


def face(art) -> str:
    """The address of the portrait with this number, the player's own headshot first; "" without one (0 = the game's own silhouette)."""
    return own_face and own_face(art) or (f"{URL}face/{art}" if art and _has("face", art) else "")


def faces() -> list[int]:
    """The numbers of every portrait the game has."""
    return numbers("face")


def club_logo(full_name) -> str:
    """A club's logo by its full name, for Logo.qml; "" without a picture."""
    art = _STATE.get("cat", {}).get("clubs", {}).get(norm(full_name))
    return f"club::::{art}" if art is not None and _has("logo", art) else ""


def numbers(kind) -> list[int]:
    """The numbers of every picture of a kind that the game has."""
    return [int(n) for n in _STATE.get("cat", {}).get(kind, ())]


def portraits() -> dict:
    """{plain name: [the portraits' numbers]} of the players in the game's default roster; {} without one."""
    from . import tdb
    from .container import read_slot
    try:
        bio = tdb.TDB(read_slot(gamedata.default_roster()).dec).table("cPbu")
        out: dict = {}
        for i in range(bio.cur_records):
            if bio.get(i, "LcvS"):                                         # has a portrait
                name = f"{bio.text(i, 'PedH')} {bio.text(i, 'RMbQ')}".replace("\0", "")
                out.setdefault(plain(name), []).append(bio.get(i, "rnOl"))
        return out
    except Exception:                                                       # noqa: BLE001  (no roster: the pages show initials)
        return {}


def portrait_url(known: dict, name: str) -> str:
    """The face of a player by name; "" when several share the name."""
    arts = {a for a in known.get(plain(name), ()) if _has("face", a)}
    return f"{URL}face/{arts.pop()}" if len(arts) == 1 else ""
