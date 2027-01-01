"""Finding the two folders the app needs: the game (Data/, Patch/) and the save folder of the PS5 emulator.

A player points at any folder that belongs to their setup (the Faceoff folder, `_SaveData`, the save folder itself or
the game folder); `saves_in` / `game_in` work out the right one. `guess` looks in the usual places, never deeper than two
levels.
"""
from __future__ import annotations

import os
import re
import string
import sys
from pathlib import Path

from nhl27core.gamefiles import packed

TITLE = re.compile(r"PPSA\d{5}$")
ROSTER = re.compile(r"(UGC)?Roster(Custom|Download|Online|Save)\d+$")
SLOT = re.compile(rf"(BeAGM|BeAPro)\d+$|Profile0$|{ROSTER.pattern}")


def _dirs(p: Path) -> list[Path]:
    try:
        return sorted(d for d in p.iterdir() if d.is_dir())
    except OSError:
        return []


def _is_save(p: Path) -> bool:
    return any(SLOT.match(d.name) for d in _dirs(p))


def only_careers(folder) -> bool:
    """Be a Pro saves and no franchise."""
    names = {d.name.rstrip("0123456789") for d in _dirs(Path(folder))}
    return "BeAPro" in names and "BeAGM" not in names


def only_rosters(folder) -> bool:
    """Rosters, and neither a franchise nor a career."""
    names = [d.name for d in _dirs(Path(folder))]
    return any(map(ROSTER.match, names)) and not any(n.startswith(("BeAGM", "BeAPro")) for n in names)


def saves_in(folder) -> Path | None:
    """The folder with the save slots (BeAGM0 …) that belongs to `folder`."""
    p = Path(folder)
    if _is_save(p):
        return p
    if SLOT.match(p.name) and _is_save(p.parent):
        return p.parent
    for root in (p, p / "_SaveData", p.parent / "_SaveData", p.parent.parent / "_SaveData"):
        found = [d for d in _dirs(root) if TITLE.match(d.name)] if root.name == "_SaveData" else []
        best = [d for d in found if _is_save(d)] or found
        if best:
            return max(best, key=lambda d: d.stat().st_mtime)
    return None


def game_in(folder) -> Path | None:
    """The game folder that is, holds, or is named by `folder` (Faceoff writes the game's path into game_path.txt)."""
    p = Path(folder)
    for d in (p, p.parent, *_dirs(p)):
        if packed.is_file(d / "Data" / "layout.toc"):
            return d
    for d in (p, p.parent, p.parent.parent):
        try:
            named = Path((d / "game_path.txt").read_text(encoding="utf-8-sig").strip())
        except (OSError, ValueError):
            continue
        if packed.is_file(named / "Data" / "layout.toc"):
            return named
    return None


def _bases() -> list[Path]:
    home = Path.home()
    out = [home, *(home / n for n in ("Applications", "Games", "Downloads", "Desktop", "Documents", ".local/share"))]
    if sys.platform == "win32":
        for letter in string.ascii_uppercase:
            root = Path(f"{letter}:\\")
            if root.exists():
                out += [root, root / "Games", root / "Emulators"]
    return [p for p in out if p.is_dir()]


def guess() -> tuple[Path | None, Path | None]:
    """(save folder, game folder) from the usual places; None for what was not found."""
    saves = game = None
    for base in _bases():
        for d in _dirs(base):
            for cand in (d, d / "app"):
                if not saves and (cand / "_SaveData").is_dir():
                    saves = saves_in(cand)
                    game = game or (game_in(cand) if saves else None)
            if not game and packed.is_file(d / "Data" / "layout.toc") and (d / "eboot.bin").is_file():
                game = d
        if saves and game:
            break
    return saves, game


def writable(folder) -> bool:
    return os.access(folder, os.W_OK)
