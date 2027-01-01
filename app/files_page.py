"""FILES page (MODS mode): the pictures, sounds, videos and tables of the player's own game, to look at and to save.

The game is only read (nhl27core.gamefiles.browse). One thread does all the reading, in the order it was asked. What is saved goes
into the "NHL 27 Manager" folder of the player's documents. Registered in QML as `Files`, the open table as `Files.table`."""
from __future__ import annotations

import importlib.util
import queue
import re
import shutil
import subprocess
import sys
import threading
import zlib
from pathlib import Path

from PySide6.QtCore import Property, QAbstractTableModel, QModelIndex, QObject, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from nhl27core import gamedata, media as MD
from nhl27core.gamefiles import browse as BR, pictures
from nhl27core.gamefiles.archive import GameFilesError

KINDS = (("pictures", "PICTURES"), ("sounds", "SOUNDS"), ("videos", "VIDEOS"), ("tables", "TABLES"))
MOST = 2000                                                  # lines shown at once; the search finds the others
ERRORS = (OSError, ValueError, LookupError, GameFilesError, zlib.error, subprocess.SubprocessError)


def length(s: float) -> str:
    return f"{int(s // 60)}:{int(s % 60):02d}" if s >= 10 else f"{s:.1f} S"


def filename(name: str) -> str:
    return re.sub(r"[^\w.-]+", "-", name).strip("-.") or "file"


def convert(data: bytes, source: Path, target: Path) -> None:
    """Through FFmpeg, from a file (some formats can't be read from a pipe). `target` appears only when it is whole."""
    spec = importlib.util.spec_from_file_location("files_ffmpeg", Path(__file__).resolve().parents[1] / "music" / "ffmpeg.py")
    ffmpeg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ffmpeg)
    tool = ffmpeg.there() and shutil.which("ffmpeg")         # Windows: also beside the program and right after MUSIC installed it
    if not tool:
        raise GameFilesError("FFmpeg is missing: MUSIC can install it")
    source.write_bytes(data)
    half = target.with_name("part-" + target.name)
    try:
        r = subprocess.run([tool, "-nostdin", "-v", "error", "-y", "-i", str(source), *(["-pix_fmt", "yuv420p"] if target.suffix == ".mp4" else []), str(half)],
                           capture_output=True, timeout=600, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode:
            raise GameFilesError("FFmpeg could not read it")
        half.replace(target)
    finally:
        source.unlink(missing_ok=True)
        half.unlink(missing_ok=True)


class TableModel(QAbstractTableModel):
    def __init__(self, parent):
        super().__init__(parent)
        self.heads, self.rows, self.wide = [], [], []

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.heads)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        return str(self.rows[index.row()][index.column()]) if index.isValid() and role == Qt.ItemDataRole.DisplayRole else None

    def headerData(self, n, way, role=Qt.ItemDataRole.DisplayRole):
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        return self.heads[n] if way == Qt.Orientation.Horizontal else str(n)

    def show(self, heads, rows):
        self.beginResetModel()
        self.heads, self.rows = heads, rows
        self.wide = [min(420, 26 + 9 * max([len(h), *(len(str(r[i])) for r in rows[:200])])) for i, h in enumerate(heads)]
        self.endResetModel()

    @Slot(int, result=int)
    def width(self, n):
        return self.wide[n] if 0 <= n < len(self.wide) else 80


class FilesBoard(QObject):
    changed = Signal()
    _done = Signal(object)                                   # from the reading thread: something to do in the window's

    def __init__(self, backend, game_dir):
        super().__init__()
        self.b, self.root = backend, game_dir
        self._kind, self._at, self._text, self._pick = "pictures", "", "", ""
        self._names: dict[str, list[str]] = {}
        self._takes: list[dict] = []
        self._msg, self._ok, self._busy, self._folder = "", True, "", ""
        self._stop = False
        self._work: queue.Queue | None = None
        self._lock, self._br = threading.Lock(), None        # the pictures are asked for by a thread of Qt's
        self.grid = TableModel(self)
        self._done.connect(lambda f: f())
        MD.reader(self.picture)

    # ------------------------------------------------------------ the reading thread
    def _browser(self) -> BR.Browser:
        if self._br is None:
            if not self.root:
                raise GameFilesError("choose the folder of the game first")
            self._br = BR.Browser(self.root)
        return self._br

    def _later(self, text, work, after):
        """work(browser) in the thread, then after(its result) in the window."""
        if self._work is None:
            self._work = queue.Queue()
            threading.Thread(target=self._run, daemon=True).start()
        self._busy = text
        self._work.put((work, after))
        self.changed.emit()

    def _run(self):
        while True:
            work, after = self._work.get()
            try:
                with self._lock:
                    got = work(self._browser())
            except ERRORS as e:
                self._done.emit(lambda e=e: self._end(f"NOT DONE: {e}", False))
            else:
                self._done.emit(lambda: (after(got), self._end()))

    def _end(self, msg=None, ok=True):
        self._busy = "" if self._work.empty() else self._busy
        if msg is not None:
            self._msg, self._ok = str(msg).upper(), ok
        self.changed.emit()

    def picture(self, name):
        """For the tiles: (width, height, pixels), or None."""
        with self._lock:
            return self._browser().picture(name)

    # ------------------------------------------------------------ lists
    @Slot()
    def open(self):
        kind = self._kind
        if kind in self._names or self._busy:
            return

        def done(names):
            self._names[kind] = names
        self._later("READING…", lambda b: list(getattr(b, kind)()), done)

    def _found(self) -> list[str]:
        words = MD.plain(self._text).split()
        return [n for n in self._names.get(self._kind, ()) if all(w in n for w in words)] if words else self._names.get(self._kind, [])

    @staticmethod
    def _place(name):
        return name.rsplit("/", 1)[0] if "/" in name else "other"

    def _get_info(self) -> dict:
        found, places = self._found(), {}
        for n in found:
            places[self._place(n)] = places.get(self._place(n), 0) + 1
        at = self._at if self._at in places else next(iter(places), "") if not self._text else ""
        mine = [n for n in found if self._place(n) == at] if at else found
        tree = [{"key": "", "name": "ALL RESULTS", "count": len(found), "on": not at}] if self._text else []
        tree += [{"key": p, "name": p.removeprefix("common/"), "count": c, "on": p == at} for p, c in places.items()]
        rows = [{"id": n, "name": n.rsplit("/", 1)[-1], "sub": "" if at else self._place(n), "marks": [], "cut": "",
                 "pic": f"{MD.URL}any/{n}" if self._kind == "pictures" else ""} for n in mine[:MOST]]
        pick = self._pick
        return {"kind": self._kind, "tabs": [{"key": k, "label": t, "on": k == self._kind} for k, t in KINDS], "tree": tree, "rows": rows,
                "title": at.removeprefix("common/").upper() or ("RESULTS" if self._text else ""), "at": at, "query": self._text, "more": len(mine) > MOST,
                "shown": f"{len(mine):,}" + (f"  ·  FIRST {MOST:,}" if len(mine) > MOST else ""), "count": len(mine), "pick": pick,
                "pickName": pick.rsplit("/", 1)[-1], "pickPlace": self._place(pick), "pic": f"{MD.URL}any/{pick}" if pick and self._kind == "pictures" else "",
                "takes": [{"n": i, "name": f"{i + 1}", "length": length(t["seconds"])} for i, t in enumerate(self._takes)],
                "busy": self._busy, "msg": self._msg, "ok": self._ok, "saved": self._folder,
                "size": f"{len(self.grid.rows):,} × {len(self.grid.heads):,}" if self._kind == "tables" and pick else ""}

    info = Property("QVariantMap", _get_info, notify=changed)
    table = Property(QObject, lambda self: self.grid, constant=True)

    def _clear(self):
        self._pick, self._takes, self._msg = "", [], ""
        self.grid.show([], [])

    @Slot(str)
    def setKind(self, kind):
        if kind in dict(KINDS) and kind != self._kind and not self._busy:
            self._kind, self._at, self._text = kind, "", ""
            self._clear()
            self.changed.emit()
            self.open()

    @Slot(str)
    def choose(self, place):
        self._at = place
        self._clear()
        self.changed.emit()

    @Slot(str)
    def search(self, text):
        self._text, self._at = text.strip(), ""
        self._clear()
        self.changed.emit()

    @Slot(str)
    def pick(self, name):
        if name not in self._names.get(self._kind, ()):
            return
        self._pick, self._msg, self._takes = name, "", []
        self.changed.emit()

        def still(f):
            return lambda got: f(got) if self._pick == name else None
        if self._kind == "sounds":
            self._later("READING…", lambda b: b.takes(name), still(lambda got: setattr(self, "_takes", got)))
        elif self._kind == "tables":
            self._later("READING…", lambda b: b.table(name), still(lambda got: self.grid.show(*got)))

    # ------------------------------------------------------------ files
    def _write(self, b, kind, name, folder: Path, take=None) -> Path:
        """One picture, sound, video or table as a file in `folder`."""
        folder.mkdir(parents=True, exist_ok=True)
        base = filename(name.rsplit("/", 1)[-1])
        if kind == "pictures":
            got = b.picture(name)
            if got is None:
                raise GameFilesError("this picture has a format the app does not know")
            out, data = folder / f"{base}.png", pictures.png(*got)
        elif kind == "tables":
            out, data = folder / f"{base}.csv", BR.to_csv(*b.table(name))
        elif kind == "videos":
            end, data = b.video(name)
            out = folder / f"{base}{'.mp4' if end == '.vp6' else end}"
            if end == ".vp6":
                convert(data, folder / f"{base}.vp6", out)
                return out
        else:
            end, data = b.sound(take)
            out = folder / f"{base}{'.ogg' if end == '.ogg' else '.wav'}"
            if end == ".wav":
                convert(data, folder / f"{base}.at9.wav", out)
                return out
        out.write_bytes(data)
        return out

    def _files(self, b, kind, name):
        """[(name of the file, take)] that one entry makes."""
        if kind != "sounds":
            return [(name, None)]
        takes = b.takes(name)
        return [(name if len(takes) == 1 else f"{name}-{i + 1}", t) for i, t in enumerate(takes)]

    def _out(self, kind, place="") -> Path:
        return self.b.csv_dir() / "Game files" / kind.capitalize() / Path(*[filename(x) for x in place.split("/") if x])

    @Slot()
    @Slot(int)
    def save(self, take=-1):
        kind, name = self._kind, self._pick
        if not name or self._busy:
            return
        folder = self._out(kind, self._place(name))

        def work(b):
            files = self._files(b, kind, name)
            return [self._write(b, kind, n if kind == "sounds" else name, folder, t) for i, (n, t) in enumerate(files) if take in (-1, i)]

        def done(out):
            self._folder = str(folder)
            self._end(f"SAVED: {out[0].name}" + (f" + {len(out) - 1}" if len(out) > 1 else "") if out else "NO SOUND IN IT", bool(out))
        self._later("SAVING…", work, done)

    @Slot()
    def saveAll(self):
        """Everything that is listed: the chosen folder, or what the search found."""
        kind, info = self._kind, self._get_info()
        at, found = info["at"], self._found()
        names = [n for n in found if self._place(n) == at] if at else list(found)
        if not names or self._busy:
            return
        self._stop, left = False, []
        top = self._out(kind)

        def work(b):
            n = 0
            for i, name in enumerate(names):
                if self._stop:
                    break
                try:
                    for file, take in self._files(b, kind, name):
                        self._write(b, kind, file if kind == "sounds" else name, self._out(kind, self._place(name)), take)
                    n += 1
                except ERRORS as e:
                    if isinstance(e, OSError) or "FFmpeg is missing" in str(e):
                        raise
                    left.append(name)
                if i % 5 == 0:
                    self._done.emit(lambda i=i: self._progress(f"SAVING {i + 1:,} OF {len(names):,}"))
            return n

        def done(n):
            self._folder = str(self._out(kind, at) if at else top)
            self._end(f"SAVED: {n:,} OF {len(names):,}" + (f"  ·  {len(left)} CAN'T BE READ" if left else ""), not left)
        self._later(f"SAVING 1 OF {len(names):,}", work, done)

    def _progress(self, text):
        if self._busy:
            self._busy = text
            self.changed.emit()

    @Slot()
    def stop(self):
        self._stop = True

    @Slot()
    @Slot(int)
    def play(self, take=0):
        """In the player's own program for sounds or videos."""
        kind, name = self._kind, self._pick
        if not name or self._busy or kind not in ("sounds", "videos"):
            return
        folder = gamedata.user_dir("cache") / "play"

        def work(b):
            shutil.rmtree(folder, ignore_errors=True)        # only what was played last stays
            file, t = self._files(b, kind, name)[take]
            return self._write(b, kind, file, folder, t)
        self._later("OPENING…", work, lambda out: self._show(out))

    @staticmethod
    def _show(path):
        if "pytest" not in sys.modules:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
