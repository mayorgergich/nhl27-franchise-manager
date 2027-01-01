"""Where the app's data files are, and whether the game's part of them has been built.

Two folders: `nhl27core/data` (the app's own files, shipped) and the player's `gamedata` folder, which
nhl27core.gamefiles.build fills once from the player's own copy of NHL 27. A built file wins over a shipped one.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

SHIPPED = Path(__file__).resolve().parent / "data"
APP = "nhl27-franchise-manager"            # the first name of the app, kept: the folder with the settings and backups
unresolved: set[str] = set()                            # files loaded while the game's texts were still missing in them


def user_dir(kind: str = "data") -> Path:
    """The app's folder for this player: kind = "data" (settings, backups, game data) or "cache"."""
    if os.environ.get("NHL27FM_HOME"):
        return Path(os.environ["NHL27FM_HOME"]) / ("cache" if kind == "cache" else "")
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / APP
        return base / "cache" if kind == "cache" else base
    if sys.platform == "darwin":
        return Path.home() / "Library" / ("Caches" if kind == "cache" else "Application Support") / APP
    env, default = ("XDG_CACHE_HOME", ".cache") if kind == "cache" else ("XDG_DATA_HOME", ".local/share")
    return Path(os.environ.get(env) or Path.home() / default) / APP


def built_dir() -> Path:
    return Path(os.environ.get("NHL27FM_GAMEDATA") or user_dir() / "gamedata")


def default_roster() -> Path:
    """The game's default roster as a slot folder. It is not there when it could not be read from the player's version of the game."""
    from .gamefiles.build import ROSTER
    return built_dir() / ROSTER


def ready(game_dir=None) -> bool:
    """True when the game's data has been built by this version of the builders, from the game as it is now (a game folder
    that can't be reached, such as a drive that is not plugged in, is no reason to build again)."""
    from .gamefiles.build import BUILDERS, FORMAT, signature
    try:
        info = json.loads((built_dir() / "built.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    now = signature(game_dir) if game_dir else None
    return info.get("format") == FORMAT and (not now or now == info.get("signature")) \
        and all((built_dir() / n).is_file() for n in BUILDERS) and (not info.get("roster") or (default_roster() / "DATA").is_file())


def path(name: str) -> Path:
    built = built_dir() / name
    return built if built.is_file() else SHIPPED / name


def load(name: str):
    text = path(name).read_text(encoding="utf-8")
    if "@loc:" in text:
        unresolved.add(name)
    return json.loads(text)
