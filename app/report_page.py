"""REPORT A PROBLEM in the NHL27 menu: the DEBUG LOG switch, and a report that the player reads before it is saved.

The app sends nothing. SAVE AND OPEN GITHUB writes the text on the screen into a file, shows its folder and opens GitHub's form in
the browser, with the versions filled in. The player drags the file in and presses Submit there (nhl27core.debuglog, privacy)."""
from __future__ import annotations

import threading

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication

from nhl27core import debuglog, faceoff as FO, privacy, rosters
from nhl27core.debuglog import LOG


class ReportBoard(QObject):
    changed = Signal()

    def __init__(self, backend, presets, music, scorebug):
        super().__init__(backend)
        self.b, self.presets, self.music, self.scorebug = backend, presets, music, scorebug
        self._shown, self._report, self._chosen, self._said, self._bad, self.win = False, None, set(), "", False, None
        self._last: dict[str, str] = {}
        LOG.open(backend.home.root, bool(backend.home.settings().get("debug_log")))
        backend.toast.connect(lambda text, kind: LOG.say("shows", f"{kind}: {text}"))

    def watch(self, win):
        """What is open, by the names the program gives its pages."""
        self.win = win
        QTimer.singleShot(5000, self, lambda: threading.Thread(target=privacy.vocabulary, daemon=True).start())      # most of a second, once: not while the window opens, nor while somebody clicks
        win.pageChanged.connect(lambda: LOG.say("page", win.property("page")))
        win.modeChanged.connect(lambda: LOG.say("mode", win.property("mode")))
        LOG.say("system", "\n".join(f"{k}: {v}" for k, v in self._facts()))
        self.presets.changed.connect(lambda: self._news("game", self._game))
        self.music.changed.connect(lambda: self._news("music", self._heard))

    def _game(self) -> str:
        p = self.presets
        return f"{'running' if p._running else 'closed'}, start: {p._state or 'not pressed'}" + (f", error: {p._start_error}" if p._start_error else "")

    def _heard(self) -> str:
        v = self.music._view
        return ("the game is connected" if v.get("connected") else "the game is not connected") + (f", error: {v['error']}" if v.get("error") else "")

    def _news(self, kind, get):
        """Only when it is something else than last time: these signals come every second."""
        if LOG.on:
            try:
                now = get()
            except Exception as e:                            # noqa: BLE001
                now = type(e).__name__
            if self._last.get(kind) != now:
                self._last[kind] = now
                LOG.say(kind, now)

    # ------------------------------------------------------------------ what the report says about the computer
    def _versions(self) -> list[tuple[str, str]]:
        """The few lines that go into GitHub's form."""
        fo = self.presets.faceoff()
        return [("NHL 27 Manager", f"{debuglog._version()} ({debuglog.package()})"), ("System", privacy.system()),
                ("Faceoff", "not found" if not fo else "0.73 or later" if FO.takes_several(fo) else "before 0.73")]

    def _facts(self) -> list[tuple[str, str]]:
        out = self._versions()
        tries = [("Window", lambda: f"{self.win.width()}x{self.win.height()}, scale {self.win.devicePixelRatio():.2f}"),
                 ("Mode and page", lambda: f"{self.win.property('mode')}, {self.win.property('page')}"),
                 ("Presets on", lambda: str(len(self.presets._on()))), ("Own music", lambda: "on" if self.presets._music() else "off"),
                 ("Online play", lambda: "on" if self.presets._online() else "off"), ("In the game folder", lambda: ", ".join(self.scorebug.changes()) or "nothing changed"),
                 ("NHL 27", lambda: "running" if self.presets._running else "closed")]
        for name, get in tries:
            try:
                out.append((name, get()))
            except Exception as e:                            # noqa: BLE001  one line less, never no report
                out.append((name, type(e).__name__))
        return out

    # ------------------------------------------------------------------ the window
    def _make(self):
        self._report = debuglog.Report(self.b.home.root, self._facts(), self.music.folder, self._names())

    def _names(self) -> list[str]:
        """What the player called rosters and presets."""
        out = []
        for get in (lambda: [x["title"] for x in rosters.read_library(self.b.folder, self.b.home) if x["title"] not in (x.get("game"), "Default Roster")],
                    lambda: [p["name"] for p in self.presets._rows() if str(p.get("key", "")).startswith("my/")]):
            try:
                out += get()
            except Exception:                                 # noqa: BLE001  the words of the names are still masked
                pass
        return out

    @Slot()
    def open(self):
        self._make()
        self._chosen = {k for k, _, on in self._report.parts if on}
        self._shown, self._said, self._bad = True, "", False
        self.changed.emit()

    @Slot()
    def close(self):
        self._shown, self._report = False, None
        self.changed.emit()

    @Slot(str)
    def toggle(self, part):
        self._chosen ^= {part}
        self._said = ""
        self.changed.emit()

    @Slot()
    def toggleLog(self):
        on = not LOG.on
        self.b.home.save_settings(debug_log=on)
        LOG.switch(on)
        if on:
            LOG.say("system", "\n".join(f"{k}: {v}" for k, v in self._facts()))
        self._make()
        self._chosen |= {"DEBUG LOG"} if on else set()
        self._said = ""
        self.changed.emit()

    @Slot()
    def copy(self):
        QGuiApplication.clipboard().setText(self._text())
        self._tell("COPIED")

    @Slot()
    def deleteLogs(self):
        try:
            LOG.delete()
        except OSError:
            return self._tell("NOT ALL OF IT COULD BE DELETED", True)
        self._make()
        self._tell("DELETED")

    @Slot()
    def send(self):
        """Saves exactly the text on the screen, then opens its folder and GitHub's form."""
        try:
            path = self._report.save(self.b.home.root, self._chosen)
        except OSError:
            return self._tell("THE FILE COULD NOT BE WRITTEN", True)
        self._tell("SAVED. NOW DRAG THE FILE INTO THE FORM ON GITHUB")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
        short = [(k, v) for k, v in self._report.facts[:len(self._versions())]]
        QTimer.singleShot(600, lambda: QDesktopServices.openUrl(QUrl(debuglog.issue_address(short))))      # the browser comes last, in front

    def _tell(self, text, bad=False):
        self._said, self._bad = text, bad
        self.changed.emit()

    def _text(self) -> str:
        return self._report.text(self._chosen) if self._report else ""

    def _info(self):
        parts = self._report.parts if self._report else []
        return {"shown": self._shown, "log": LOG.on, "parts": [{"key": k, "on": k in self._chosen, "size": f"{max(1, round(len(t) / 1000))} KB"} for k, t, _ in parts],
                "text": self._text(), "said": self._said, "bad": self._bad, "can": bool(self._chosen & {k for k, *_ in parts})}

    info = Property("QVariantMap", _info, notify=changed)
