"""The MUSIC mode: what plays at each moment of a game. The work is done by the music engine (music/engine.py), a program of its own;
this is its window. Nothing runs, and nothing is asked, before the mode is opened or the game is started with music.

settings: presets_music (OWN MUSIC, the same switch as in MODS)."""
from __future__ import annotations

import math
import queue
import threading
from pathlib import Path

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot

from nhl27core import faceoff as FO, gamepatch as GP, musiclink as ML

PLAYS = (("ALWAYS", 1.0), ("EVERY 2ND TIME", 0.5), ("EVERY 3RD TIME", 0.34), ("EVERY 4TH TIME", 0.25), ("EVERY 10TH TIME", 0.1))
OPEN = "The Music Manager is open"              # how the engine's answer begins while the old program has the game's port


def clock(s: float) -> str:
    return f"{int(s // 60)}:{s % 60:04.1f}".removesuffix(".0")


def seconds(text: str) -> float | None:
    """'1:05.5' -> 65.5; None = no time"""
    try:
        out = 0.0
        for part in text.strip().replace(",", ".").split(":"):
            out = out * 60 + float(part or 0)
    except ValueError:
        return None
    return out if math.isfinite(out) and 0 <= out < 36000 else None


def _path(url: str) -> str:
    return QUrl(url).toLocalFile() if url.startswith("file:") else url


def what(x: dict, everyone: dict | None = None) -> str:
    """One line in a few words: where its sound comes from."""
    kind, n = x["source"], x["songs"]
    if kind == "same" and everyone:
        return what(everyone)
    if kind == "song":
        return x["file"]
    if kind == "list":
        return f"{x['file']} · {x['own_songs']} song{'s' * (x['own_songs'] != 1)}"
    if kind == "player":
        return "My player"
    if kind == "silent":
        return "Silence"
    if x["moment"] in ("goal-horn", "my-goal"):
        return "Each arena's own" if x["moment"] == "goal-horn" else "As the goal song"
    return f"{n} game {x['thing']}{'s' * (n != 1)}" if n else "Game sound" if x["thing"] == "sound" else "Game music"


class MusicBoard(QObject):
    changed = Signal()
    linesChanged = Signal()
    selectedChanged = Signal()
    _got = Signal(object, object, str)

    def __init__(self, backend, presets, port=None):
        super().__init__()
        self.b, self.presets, self.folder = backend, presets, backend.home.root / "music"
        self.link = ML.Link(self.folder, port)
        self._view, self._lines, self._groups = {}, {}, []
        self._selected, self._error, self._problem = "menu", "", ""
        self._files: dict[str, tuple] = {}            # the file a line had: it is still known after SILENCE or MY PLAYER
        self._active, self._ended = False, False
        self._jobs: queue.Queue = queue.Queue()
        self._thread = None
        self._got.connect(self._on_got)
        presets.music_part = self.part

    # ------------------------------------------------------------------ beside the window
    def _work(self):
        while not self._ended:
            try:
                job = self._jobs.get(timeout=.5 if self._active else 5)
            except queue.Empty:
                job = None
            if self._ended:
                break
            if job is None and not self._active:
                continue
            said, lost = "", ""
            if job:
                try:
                    self.link.ask(job[0], **job[1])
                except (ML.Problem, OSError) as e:
                    said = str(e)
            view = None
            try:
                view = self.link.ask("view")
            except (ML.Problem, OSError) as e:
                lost = str(e)
            if not self._ended:
                self._got.emit(view, said if job else None, lost)
            if lost:
                threading.Event().wait(2)
        self.link.close()

    def _do(self, name, **more):
        if self._thread is None:
            self._thread = threading.Thread(target=self._work, daemon=True)
            self._thread.start()
        self._jobs.put((name, more))

    @Slot(object, object, str)
    def _on_got(self, view, said, lost):
        if said is not None:
            self._error = said
        self._problem = lost
        if view:
            groups = [{"name": g["name"].upper(), "keys": [x["key"] for x in g["lines"]]} for g in view["groups"]]
            lines = {x["key"]: self._line(x) for g in view.pop("groups") for x in g["lines"]}
            self._files.update({k: (x["path"], x["start"]) for k, x in lines.items() if x["path"]})
            if groups != self._groups or lines != self._lines:
                self._groups, self._lines = groups, lines
                self.linesChanged.emit()
            self._view = view
        self.changed.emit()

    @staticmethod
    def _line(x):
        return {**x, "name": x["name"].upper(), "what": what(x).upper(), "file": x["file"], "at": clock(x["start"]), "problem": x["problem"].upper(),
                "plays": min(PLAYS, key=lambda p: abs(p[1] - x["share"]))[0],
                "place": f"{x['songs'] - x['off']} OF {x['songs']}" if x["off"] else str(x["songs"])}

    # ------------------------------------------------------------------ what the page shows
    def _info(self):
        v, now = self._view, self._view.get("playing")
        notes = []
        if self._problem:
            notes.append(self._problem)
        if v.get("error"):
            notes.append(OPEN + ": close it")
        if v.get("reading") is not None and v:
            notes.append(f"Reading the game's songs: {v['reading']:.0%}")
        elif v.get("list_problem"):
            notes.append(v["list_problem"])
        notes += [f"{x} is missing" for x in v.get("missing", [])]
        if self._error:
            notes.append(self._error)
        if now:
            title = now["title"] if now["own"] and now["title"] else "Silence" if now["own"] else "Game music"
            sub = now["line"] + (f"  ·  {v['home']}" if v.get("home") else "")
        else:
            title, sub = ("Game connected", "") if v.get("connected") else ("Waiting for the game", "")
        names = {p["id"]: p["name"] for p in v.get("players", [])}
        chosen = v.get("player", "auto")
        if chosen != "auto" and chosen not in names:
            names[chosen] = chosen.split(".")[0].capitalize()
        return {"ready": bool(v), "note": "  ·  ".join(notes).upper(), "title": title.upper(), "sub": sub.upper(), "connected": bool(v.get("connected")), "mine": bool(now and now["own"]),
                "undo": bool(v.get("undo")), "listening": v.get("listening", ""), "used": bool(v.get("used")), "can": bool(v) and not v.get("error"),
                "players": ["AUTOMATIC", *(n.upper() for n in names.values())], "player": "AUTOMATIC" if chosen == "auto" else names[chosen].upper(), "plays": [p[0] for p in PLAYS]}

    info = Property("QVariantMap", _info, notify=changed)
    lines = Property("QVariantMap", lambda self: self._lines, notify=linesChanged)
    groups = Property("QVariantList", lambda self: self._groups, notify=linesChanged)
    selected = Property(str, lambda self: self._selected, notify=selectedChanged)

    # ------------------------------------------------------------------ what the player does
    @Slot()
    def enter(self):
        """The mode is opened: the engine starts, and lists the songs of the game the first time."""
        self._active = True
        self._do("game", root=str(self.presets.root()))

    @Slot()
    def leave(self):
        if self._active:
            self._active = False
            self._do("listen")

    def close(self):
        """The window closes. Music in a game that runs goes on."""
        self._ended = True
        if self._thread:
            self._jobs.put(None)
            self._thread.join(3)
        else:
            self.link.close()

    @Slot(str)
    def select(self, key):
        if key in self._lines and key != self._selected:
            self._selected = key
            self.selectedChanged.emit()

    def _set(self, **more):
        self._do("set", key=self._selected, **more)

    @Slot(str, result=bool)
    def source(self, kind):
        """False: a file or folder has to be chosen first."""
        file, start = self._files.get(self._selected, ("", 0))
        if kind in ("song", "list"):
            path = Path(file)
            is_list = path.is_dir() or path.suffix.lower() in (".m3u", ".m3u8", ".pls")
            if not file or is_list != (kind == "list") or not path.exists():
                return False
            self._set(source=kind, path=file, **({"start": start} if kind == "song" else {}))
            return True
        self._set(source=kind)
        return True

    @Slot(str, str)
    def choose(self, kind, url):
        """A song file, a folder or a playlist file."""
        path = _path(url)
        if path:
            self._set(source=kind, path=path, **({"start": 0} if kind == "song" and path != self._lines.get(self._selected, {}).get("path") else {}))

    @Slot(str)
    def startAt(self, text):
        s = seconds(text)
        if s is not None and s != self._lines.get(self._selected, {}).get("start"):
            self._set(start=s)
        else:
            self.linesChanged.emit()                   # the old time again

    @Slot(int)
    def volume(self, percent):
        self._set(volume=max(10, min(150, percent)) / 100)

    @Slot(str)
    def plays(self, text):
        self._set(share=dict(PLAYS).get(text, 1.0))

    @Slot()
    def toggleShuffle(self):
        self._set(shuffle=not self._lines[self._selected]["shuffle"])

    @Slot()
    def toggleFresh(self):
        self._set(go_on=self._lines[self._selected]["fresh"])

    @Slot(str)
    def player(self, name):
        self._do("player", id=next((p["id"] for p in self._view.get("players", []) if p["name"].upper() == name), "auto"))

    @Slot()
    def listen(self):
        self._do("listen", key=self._selected)

    @Slot(bool)
    def everywhere(self, mine):
        self._do("all", mine=mine)

    @Slot()
    def undo(self):
        self._do("undo")

    # ------------------------------------------------------------------ START
    def part(self, root: Path, title: str) -> Path | None:
        """The music's part of the patch file, for START (not in the window's thread); None = no music of one's own."""
        if not (self.folder / "config.json").is_file() and not FO.music_settings().is_file():
            return None
        try:
            path = self.link.ask("patch", root=str(root))["path"]
        except ML.Problem as e:
            if str(e).startswith(OPEN):                # it has the game's port, so it makes the music
                return FO.music_patch(self.presets.faceoff(), title)
            raise GP.Refused(str(e)) from e
        return Path(path) if path else None
