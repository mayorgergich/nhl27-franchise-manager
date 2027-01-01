"""SCOREBUG page (MODS mode): finished score clocks brought into the game. There is no editor here.

IMPORT takes a .swf or a mod pack of HMS, checks it (nhl27core.gamefiles.scorebug) and keeps a copy in <home>/scorebugs. USE makes a
second game folder beside the game with it (nhl27core.gamefiles.gamefolder); the installed game is never written to. While one is in
use, every START of the app on Linux starts that folder (`Presets.root`); on Windows Faceoff starts the folder it was told, so the
player chooses it there once. After an update of the game the folder is out of date: it is not used until it is made again.
Registered in QML as `Scorebug`. settings: scorebug (the file in use, "" = the game's own)."""
from __future__ import annotations

import json
import threading
import zlib
from pathlib import Path

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot

from nhl27core import emulator, faceoff as FO, store
from nhl27core.gamefiles import gamefolder as GF, scorebug as SB
from nhl27core.gamefiles.archive import GameFilesError

ERRORS = (OSError, ValueError, LookupError, GameFilesError, zlib.error)
PLACE = "NHL 27 Manager game"                                # beside the game's folder: the same drive


class ScorebugBoard(QObject):
    changed = Signal()
    _done = Signal(object)

    def __init__(self, backend, presets):
        super().__init__()
        self.b, self._presets = backend, presets
        self._game = presets.root                            # the installed game
        self._pick, self._busy, self._msg, self._ok = "", "", "", True
        self._about: dict[str, dict] = {}
        self._done.connect(lambda f: f())
        presets.root = self.root
        presets.changed.connect(self.changed)

    # ------------------------------------------------------------ folders
    def _dir(self) -> Path:
        return self.b.home.root / "scorebugs"

    def _used(self) -> str:
        return self.b.home.settings().get("scorebug", "")

    def game(self) -> Path:
        """The installed game, also when Faceoff on Windows was told to start our folder."""
        root = self._game()
        made = GF.state(root)
        return Path(made["game"][0]) if made else root

    def folder(self) -> Path:
        game = self.game()
        return game.parent / PLACE / game.name

    def root(self) -> Path:
        """For START: the second folder while a score clock is in use and the folder fits the game."""
        if self._used() and not FO.WINDOWS:
            made = GF.state(self.folder())
            if made and not made["old"]:
                return self.folder()
        return self._game()

    # ------------------------------------------------------------ what the page shows
    def _files(self) -> list[Path]:
        return sorted(self._dir().glob("*.swf"), key=lambda p: p.name.lower())

    def _line(self, p: Path) -> dict:
        if p.name not in self._about:
            try:
                self._about[p.name] = json.loads(p.with_suffix(".json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self._about[p.name] = {}
        return self._about[p.name]

    def _info(self):
        used, made = self._used(), GF.state(self.folder())
        ready = bool(used and made and not made["old"])
        files = self._files()
        pick = self._pick if any(p.name == self._pick for p in files) else ""
        on = lambda key: key == used if ready else key == ""                             # noqa: E731
        rows = [{"key": "", "name": "NHL 27", "sub": "THE GAME'S OWN", "on": on(""), "picked": pick == ""}]
        rows += [{"key": p.name, "name": p.stem.upper(), "sub": "", "on": on(p.name), "picked": p.name == pick} for p in files]
        facts = []
        if pick:
            a = self._line(self._dir() / pick)
            facts = [{"label": "FROM", "value": a.get("from", "")}, {"label": "SIZE", "value": f"{(self._dir() / pick).stat().st_size / 1024:.0f} KB"},
                     {"label": "CHANGED CODE", "value": f"{a.get('changed', '?')} OF {a.get('code', '?')} PARTS"}]
            if a.get("others"):
                facts.append({"label": "LEFT OUT", "value": f"{a['others']} OTHER FILE{'S' if a['others'] > 1 else ''} OF THE MOD PACK"})
        start = self._presets.info
        return {"rows": rows, "pick": pick, "name": pick[:-4].upper() if pick else "NHL 27", "facts": facts, "inUse": on(pick), "busy": self._busy, "msg": self._msg, "ok": self._ok,
                "old": bool(used and made and made["old"]), "folder": str(self.folder()) if ready else "", "windows": FO.WINDOWS,
                "told": not FO.WINDOWS or self._game() == self.folder(), "running": start["running"], "canStart": start["canStart"] and not self._busy, "startText": start["error"] or start["text"],
                "startBad": bool(start["error"]) or start["bad"], "ask": start["ask"]}

    info = Property("QVariantMap", _info, notify=changed)

    def _say(self, text, ok=True):
        self._busy, self._msg, self._ok = "", str(text).upper(), ok
        self.changed.emit()

    @Slot(str)
    def pick(self, key):
        self._pick, self._msg = key, ""
        self.changed.emit()

    # ------------------------------------------------------------ changes
    def _later(self, text, work, after):
        if self._busy:
            return
        self._busy, self._msg = text, ""
        self.changed.emit()

        def run():
            try:
                got = work()
            except ERRORS as e:
                self._done.emit(lambda e=e: self._say(f"NOT DONE: {e}", False))
            else:
                self._done.emit(lambda: after(got))
        threading.Thread(target=run, daemon=True).start()

    @Slot(str)
    def importFile(self, url):
        path = Path(QUrl(url).toLocalFile() if url.startswith("file:") else url)

        def work():
            data = SB.load(path)
            about = {**SB.check(data, SB.original(self.game())), "from": path.name, "others": SB.others(path)}
            self._dir().mkdir(parents=True, exist_ok=True)
            for p in self._files():
                if p.read_bytes() == data:
                    return p.name, True
            name, n = path.stem, 1
            while (self._dir() / f"{name}.swf").exists():
                n += 1
                name = f"{path.stem} {n}"
            store.atomic_write_json(self._dir() / f"{name}.json", about)
            (self._dir() / f"{name}.swf").write_bytes(data)
            return f"{name}.swf", False

        def after(got):
            self._pick = got[0]
            self._say("ALREADY HERE" if got[1] else "IMPORTED")
        self._later("CHECKING…", work, after)

    @Slot()
    def use(self):
        """The picked one into the game's second folder, or the game's own back."""
        pick, game, folder = self._info()["pick"], self.game(), self.folder()

        def work():
            if emulator.find_emulators():
                raise ValueError("close NHL 27 first")
            if not pick:
                GF.remove(folder)
                if folder.parent.is_dir() and not any(folder.parent.iterdir()):
                    folder.parent.rmdir()
            else:
                GF.make(game, folder, (self._dir() / pick).read_bytes(), pick[:-4])

        def after(_):
            self.b.home.save_settings(scorebug=pick)
            self._say("")                                    # the list says what is in use
            self._presets.changed.emit()
        self._later("MAKING THE GAME FOLDER…" if pick else "PUTTING IT BACK…", work, after)

    @Slot()
    def remove(self):
        """The app's copy of the picked one away. The player's own file stays."""
        i = self._info()
        if i["pick"] and i["pick"] != self._used() and not self._busy:
            (self._dir() / i["pick"]).unlink(missing_ok=True)
            (self._dir() / i["pick"]).with_suffix(".json").unlink(missing_ok=True)
            self._about.pop(i["pick"], None)
            self._pick = ""
            self._say("REMOVED")
