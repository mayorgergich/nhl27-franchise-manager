"""The app's folder and its settings. Needs nothing of the game, so the start program can use it before the game's data exists."""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import gamedata


def fsync_dir(d: Path):
    try:
        fd = os.open(d, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass


def atomic_write_json(path: Path, obj) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1, ensure_ascii=False)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
    fsync_dir(path.parent)


class Settings:
    def __init__(self, root: Path | None = None):
        self.root = Path(root or gamedata.user_dir())

    def settings(self) -> dict:
        try:
            return json.loads((self.root / "settings.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def save_settings(self, **kw) -> dict:
        s = self.settings()
        s.update(kw)
        atomic_write_json(self.root / "settings.json", s)
        return s
