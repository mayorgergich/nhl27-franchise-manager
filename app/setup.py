"""The first-start window: the game folder, the save folder, and one pass over the game's files.

It also comes up by itself for a moment when the game was updated (the tables are read again), and from FOLDERS on the
franchise picker.
"""
from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import Property, QObject, Qt, QUrl, Signal, Slot
from PySide6.QtQml import QQmlApplicationEngine, qmlRegisterSingletonInstance

from nhl27core import gamedata, places
from nhl27core.gamefiles import packed
from nhl27core.gamefiles.archive import GameFilesError
from nhl27core.gamefiles.build import build


class SetupBoard(QObject):
    changed = Signal()
    finished = Signal()
    _progress = Signal(int, int)
    _ended = Signal(str)
    _guessed = Signal(object, object)

    def __init__(self, home, save_dir=None, game_dir=None):
        super().__init__()
        self.home = home
        self.save, self.game = save_dir, game_dir
        self._bad = {"game": "", "save": ""}
        self._run, self._pct, self._error, self._looking = False, 0, "", False
        self.ok = False
        self._progress.connect(self._on_progress, Qt.ConnectionType.QueuedConnection)
        self._ended.connect(self._on_ended, Qt.ConnectionType.QueuedConnection)
        self._guessed.connect(self._on_guessed, Qt.ConnectionType.QueuedConnection)

    def look(self):
        """Search the usual places for whatever is not known yet."""
        if self.save and self.game:
            return
        self._looking = True
        threading.Thread(target=lambda: self._guessed.emit(*places.guess()), daemon=True).start()

    def _on_guessed(self, save, game):
        self._looking = False
        self.save, self.game = self.save or save, self.game or game
        self.changed.emit()

    @Slot(str, str)
    def choose(self, which, url):
        p = Path(QUrl(url).toLocalFile() if url.startswith("file:") else url)
        found = places.game_in(p) if which == "game" else places.saves_in(p)
        self._bad[which] = "" if found else f"NOT FOUND IN  {p}"
        if found and which == "game":
            self.game = found
        elif found:
            self.save, self.game = found, self.game or places.game_in(p)
        self._error = ""
        self.changed.emit()

    @Slot()
    def begin(self):
        if self._run or not (self.save and self.game):
            return
        self._run, self._pct, self._error = True, 0, ""
        self.changed.emit()
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self):
        try:
            build(self.game, gamedata.built_dir(), lambda i, n, _name: self._progress.emit(i, n))
            self._ended.emit("")
        except GameFilesError as e:
            self._ended.emit(str(e))
        except OSError as e:
            self._ended.emit("this packed game is incomplete: ampr_zstd files are missing or damaged, copy it again"
                             if packed.is_packed(self.game) else f"{type(e).__name__}: {e}")
        except Exception as e:                                       # noqa: BLE001 (shown to the player)
            self._ended.emit(f"{type(e).__name__}: {e}")

    def _on_progress(self, i, n):
        self._pct = round(100 * i / n)
        self.changed.emit()

    def _on_ended(self, error):
        self._run, self._error = False, error
        if not error:
            self.home.save_settings(save_dir=str(self.save), game_dir=str(self.game))
            self.ok = True
            self.finished.emit()
        self.changed.emit()

    def _info(self):
        def row(which, path):
            return {"path": str(path) if path else "", "ok": bool(path) and not self._bad[which], "bad": self._bad[which]}
        return {"game": row("game", self.game), "save": row("save", self.save), "running": self._run, "pct": self._pct,
                "error": self._error, "looking": self._looking, "ready": bool(self.save and self.game) and not self._run}

    info = Property("QVariantMap", _info, notify=changed)


def run_setup(app, home, save_dir, game_dir, auto: bool = False, shot: Path | None = None) -> bool:
    """Show the window until the data is built (True) or it is closed (False). auto = both folders are known: begin."""
    board = SetupBoard(home, save_dir, game_dir)
    qmlRegisterSingletonInstance(SetupBoard, "Nhl27Setup", 1, 0, "Setup", board)
    engine = QQmlApplicationEngine()
    engine.load(QUrl.fromLocalFile(str(Path(__file__).resolve().parent / "qml" / "Setup.qml")))
    if not engine.rootObjects():
        raise SystemExit("QML failed to load")
    win = engine.rootObjects()[0]
    board.finished.connect(app.quit)
    board.look()
    if auto:
        board.begin()
    if shot:
        _pictures(app, win, board, shot)
    app.exec()
    win.close()
    engine.deleteLater()
    app.processEvents()
    return board.ok


def _pictures(app, win, board, out):
    """Tests: every state of the window as a picture, with folders that do not exist."""
    from PySide6.QtCore import QTimer
    out.mkdir(parents=True, exist_ok=True)
    long = Path("/home/player/Games/A long folder name for the emulator/Faceoff-0.70.3/_SaveData/PPSA34063")

    def state(save, game, **k):
        board.save, board.game, board._looking = save, game, False
        board._bad = {"game": k.get("bad", ""), "save": ""}
        board._run, board._pct, board._error = k.get("run", False), k.get("pct", 0), k.get("error", "")
        board.changed.emit()
    states = [("setup-empty", lambda: state(None, None)), ("setup-one", lambda: state(long, None)),
              ("setup-wrong", lambda: state(long, None, bad="NOT FOUND IN  /home/player/Downloads/some folder that is not the game at all")),
              ("setup-ready", lambda: state(long, Path("/home/player/Games/PPSA34063-app0"))),
              ("setup-running", lambda: state(long, Path("/home/player/Games/PPSA34063-app0"), run=True, pct=46)),
              ("setup-error", lambda: state(long, Path("/home/player/Games/PPSA34063-app0"),
                                            error="this version of the game stores its tables differently (chemistry.json: KeyError)"))]

    def step(i=0):
        if i == len(states):
            return app.quit()
        states[i][1]()
        QTimer.singleShot(400, lambda: (win.grabWindow().save(str(out / (states[i][0] + ".png"))), step(i + 1)))
    QTimer.singleShot(600, step)


