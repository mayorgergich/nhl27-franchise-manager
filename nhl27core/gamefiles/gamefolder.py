"""A second game folder with changed files: links to the installed game, and real copies of only the archives that change.

The installed game is never written to. Only a folder made here (it holds MARK) is ever replaced or taken away."""
from __future__ import annotations

import glob
import json
import os
import shutil
from pathlib import Path

from . import jerseykit, packed, pausemenu, pictures as pics, scorebug, texts as words
from .archive import GameFiles

MARK = "nhl27-manager-folder.json"                          # only a folder with this file in it is ever replaced or removed


class FolderError(ValueError):
    """The folder can't be made; the message is for the player."""


def _own(folder: Path) -> bool:
    return folder.is_dir() and not folder.is_symlink() and (folder / MARK).is_file()


def _clear(folder: Path) -> None:
    """All of a folder made here, its mark last: what is left after an error is still known as made here."""
    for p in list(folder.iterdir()):
        if p.name != MARK:
            shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()
    shutil.rmtree(folder)


def _sweep(folder: Path) -> None:
    """Folders put aside by `remove`. Windows keeps a file that another program reads, the game's too as they are linked: then the next time."""
    for p in folder.parent.glob(glob.escape(folder.name) + ".old*"):
        if _own(p):
            try:
                _clear(p)
            except OSError:
                pass


def remove(folder) -> None:
    """Takes a folder made here away, whole or not at all; the installed game is only linked to and stays."""
    folder = Path(folder)
    _sweep(folder)
    if not os.path.lexists(folder):
        return
    if not _own(folder):
        raise FolderError(f"{folder.name} was not made by this app: not touched")
    n = 1
    while os.path.lexists(aside := folder.with_name(f"{folder.name}.old{n}")):
        n += 1
    try:
        folder.rename(aside)
    except PermissionError as e:
        raise FolderError("the second game folder is in use: close Faceoff and NHL 27 first") from e
    _sweep(folder)


def _link(src: Path, dst: Path) -> None:
    if os.name == "nt":
        try:
            os.link(src, dst)                               # needs no special rights, but the same drive
        except OSError as e:
            raise FolderError("the folder must be on the same drive as the game") from e
    else:
        os.symlink(src, dst)


def _copy(root: Path, name: str, dst: Path) -> None:
    src = root / name
    if src.is_file():
        try:
            import fcntl
            with open(src, "rb") as a, open(dst, "xb") as b:
                fcntl.ioctl(b.fileno(), 0x40049409, a.fileno())        # shares the space where the drive can do that
            return
        except (ImportError, OSError):
            dst.unlink(missing_ok=True)
    with packed.open_file(src) as a, open(dst, "xb") as b:              # also out of a packed game
        while piece := a.read(1 << 22):
            b.write(piece)


def signature(root) -> list:
    st = os.stat(Path(root) / "eboot.bin")
    return [str(Path(root).resolve()), st.st_size, st.st_mtime_ns]


def state(folder) -> dict | None:
    """What `make` wrote down: {"game", "name", "changed", ...}; None when there is no such folder, "old" when the game changed since."""
    try:
        d = json.loads((Path(folder) / MARK).read_text(encoding="utf-8"))
        return {**d, "old": d["game"] != signature(d["game"][0])}
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None


def make(root, folder, swf: bytes | None = None, name: str = "", texts: dict[str, str] | None = None, language: str | tuple = "eng_us",
         pictures: dict[str, bytes] | None = None, place: tuple | None = None, jerseys: dict[tuple[int, int], bytes] | None = None,
         pause: bool = False) -> dict:
    """The second game folder with the score clock `swf`, the texts {id: text} and the pictures {name: RGBA pixels} in it, in place of one made before.
    language: the language file the texts go into, or several. place: (where the score clock goes, where it fades), see `scorebug.move`; only with `swf`. The game must not
    be running from it. jerseys: {(cut, design): finished jersey picture}, see `jerseykit.plan`.
    pause: the pause menu with the logos of the jerseys that are worn, see `pausemenu`."""
    root, folder = Path(root).resolve(), Path(os.path.abspath(folder))
    if folder == root or root in folder.parents or folder in root.parents:
        raise FolderError("the folder must lie beside the game, not inside it")
    if os.path.lexists(folder) and not _own(folder):
        raise FolderError(f"{folder.name} is there already and was not made by this app")
    if swf is None and not texts and not pictures and not jerseys and not pause:
        raise FolderError("nothing to change")
    about, writes, want = {}, [], []                                         # want: [(list of files, file, what it must hold)]
    if swf is not None:
        with GameFiles(root, scorebug.COLLECTOR) as g:
            about = scorebug.check(swf, g.read(scorebug.NAME) if scorebug.NAME in g._files else None)
            put, data = scorebug.plan(g, swf)
            writes += put
            want.append((scorebug.COLLECTOR, scorebug.NAME, data))
            if place:
                put, moved = scorebug.move(g, *place)
                writes += put
                want += [(scorebug.COLLECTOR, k, v) for k, v in moved.items()]
    if pause:
        with GameFiles(root, scorebug.COLLECTOR) as g:
            put, data = pausemenu.plan(g)
            writes += put
            want.append((scorebug.COLLECTOR, pausemenu.NAME, data))
    if texts:
        with GameFiles(root) as g:
            hints = []
            for one in (language,) if isinstance(language, str) else language:
                put, file, data = words.plan(g, texts, one, hints)
                writes += put
                want.append((None, file, data))
    spots = []                                                               # [(location in the archives, what it must hold)]
    if pictures or jerseys:
        with GameFiles(root) as g:
            for (cut, design), data in (jerseys or {}).items():
                put, there = jerseykit.plan(g, cut, design, data)
                writes += put
                spots += there
            for picture, rgba in (pictures or {}).items():
                put, there = pics.plan(g, picture, rgba)
                writes += put
                spots += there
    new = folder.with_name(folder.name + ".new")
    remove(new)
    new.mkdir(parents=True)
    info = {"game": signature(root), "name": name, "texts": texts or {}, "pictures": sorted(pictures or {}), "jerseys": sorted(jerseys or {}), "pause": pause, **about, "files": sorted({a for a, _, _ in writes})}
    (new / MARK).write_text(json.dumps(info), encoding="utf-8")
    try:
        for d, _, files in os.walk(root):
            rel = Path(d).relative_to(root)
            (new / rel).mkdir(exist_ok=True)
            for f in files:
                if (rel / f).as_posix() not in info["files"]:
                    _link(Path(d) / f, new / rel / f)
        for a in info["files"]:
            (new / a).parent.mkdir(parents=True, exist_ok=True)
            _copy(root, a, new / a)
            os.chmod(new / a, 0o644)
        for a, offset, data in writes:
            target = new / a
            if target.is_symlink() or target.stat().st_nlink != 1:
                raise FolderError("the copy is still tied to the installed game: nothing was written")
            with open(target, "r+b") as f:
                f.seek(offset)
                f.write(data)
        for files, name, data in want:
            with GameFiles(new, *([files] if files else [])) as g:
                if g.read(name) != data:
                    raise FolderError("reading the new files back gave something else")
        if spots:
            with GameFiles(new) as g:
                if any(g._range(loc) != data for loc, data in spots):
                    raise FolderError("reading the new pictures back gave something else")
        remove(folder)
        new.rename(folder)
    except BaseException:
        remove(new)
        raise
    return info
