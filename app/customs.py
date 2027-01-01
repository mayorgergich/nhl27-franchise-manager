"""Where the player's own things live: <home>/custom/<kind>/<name>/, one folder for each with everything that belongs to it
(a scorebug: design.json and its logo, or clock.swf; a headshot: the photo, the finished portrait, headshot.json)."""
from __future__ import annotations

import re
import shutil
from pathlib import Path

RESERVED = {"con", "prn", "aux", "nul", *(f"{d}{n}" for d in ("com", "lpt") for n in range(1, 10))}        # Windows


def place(home, kind) -> Path:
    return Path(home.root) / "custom" / kind


def clean(name) -> str:
    """The name as a folder name on every system."""
    s = re.sub(r'[\x00-\x1f<>:"/\\|?*]+', " ", str(name))
    s = re.sub(r"\s+", " ", s).strip(" .")[:60].strip(" .") or "no name"
    return f"{s} 1" if s.lower().split(".")[0] in RESERVED else s


def free(top: Path, name) -> str:
    """The name of a folder that is not there yet."""
    base = clean(name)
    taken = {p.name.lower() for p in top.iterdir()} if top.is_dir() else set()
    got, n = base, 1
    while got.lower() in taken:
        n += 1
        got = f"{base} {n}"
    return got


def make(top: Path, name) -> Path:
    p = top / free(top, name)
    p.mkdir(parents=True)
    return p


def rename(p: Path, name) -> Path:
    """The folder under its asset's new name; where that can't be done it keeps the old one."""
    if clean(name) == p.name or re.fullmatch(re.escape(clean(name)) + r" \d+", p.name):
        return p
    new = p.with_name(free(p.parent, name))
    try:
        p.rename(new)
    except OSError:
        return p
    return new


def remove(p: Path) -> None:
    """One asset's folder away: only a folder straight inside custom/<kind>."""
    if p.parent.parent.name == "custom" and p.is_dir() and not p.is_symlink():
        shutil.rmtree(p)
