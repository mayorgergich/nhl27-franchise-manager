"""CHECK FOR UPDATES in the NHL27 menu: asks once when pressed, then offers to install the newer version (nhl27core.selfupdate).

One click downloads it, tries it and starts the app again. Nothing is replaced while the game runs, a save is being written or an
edit would be lost: RESTART TO UPDATE waits then. A copy that can't replace itself opens the download page, as WHAT'S NEW does."""
from __future__ import annotations

import sys
import threading

from PySide6.QtCore import Property, QCoreApplication, QObject, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from nhl27core import emulator, selfupdate as SU, updates
from nhl27core.store import APP_VERSION


class UpdateBoard(QObject):
    changed = Signal()
    _done = Signal(dict)
    _step = Signal(str, int)
    _end = Signal(str)
    _close = Signal()

    def __init__(self, backend, unsaved=lambda: "", mode=lambda: ""):
        super().__init__(backend)
        self.backend, self._unsaved, self._mode = backend, unsaved, mode
        self._state, self._new, self._percent = "", "", 0      # "" | checking | current | newer | failed | loading | trying | ready | starting
        self._stop = threading.Event()
        self._kind = SU.kind()
        self._done.connect(self._on_done)
        self._step.connect(self._on_step)
        self._end.connect(self._on_end)
        self._close.connect(QCoreApplication.quit, Qt.ConnectionType.QueuedConnection)       # from the window's own thread

    @Slot()
    def press(self):
        if self._state in ("checking", "trying", "starting"):
            return
        if self._state == "loading":
            self._stop.set()
        elif self._state == "ready":
            self._restart()
        elif self._state == "newer":
            if not self._kind:
                return self.news()
            self._stop.clear()
            self._on_step("loading", 0)
            threading.Thread(target=self._fetch, args=(self._kind, self._new), daemon=True).start()
        else:
            self._state = "checking"
            self.changed.emit()
            threading.Thread(target=lambda: self._done.emit(updates.check(APP_VERSION)), daemon=True).start()

    @Slot()
    def news(self):
        QDesktopServices.openUrl(QUrl(updates.page(self._new)))

    @Slot(dict)
    def _on_done(self, res):
        self._state, self._new = res["state"], res["version"]
        self.changed.emit()
        text, kind = {"newer": (f"version {self._new} is out: open the NHL27 menu to get it", "info"),
                      "current": (f"you have the newest version, {APP_VERSION}", "info"),
                      "failed": ("the update check did not get through to GitHub", "error")}[self._state]
        self.backend.toast.emit(text, kind)

    # ------------------------------------------------------------------ download and try: a thread of its own
    def _fetch(self, kind, version):
        why = ""
        try:
            name, to = SU.FILES[kind].format(version), SU.target(kind)
            size, sha = updates.package(version, name)
            with updates.open_file(version, name) as r:
                SU.download(r, to, size, sha, lambda done: self._step.emit("loading", done * 100 // size), self._stop.is_set)
            self._step.emit("trying", 100)
            SU.prepare(kind, version, to)
        except SU.Stopped:
            why = "stopped"
        except SU.UpdateError as e:
            why = str(e)
        except Exception as e:                                 # noqa: BLE001  no connection, a full drive ...: the old version stays
            print(f"update: {type(e).__name__}: {e}", file=sys.stderr)
            why = "the download did not get through"
        if why:
            try:
                SU.clean(kind)
            except OSError:
                pass
        self._end.emit(why)

    @Slot(str, int)
    def _on_step(self, state, percent):
        if (state, percent) != (self._state, self._percent):
            self._state, self._percent = state, percent
            self.changed.emit()

    @Slot(str)
    def _on_end(self, why):
        self._state = "newer" if why else "ready"
        self.changed.emit()
        if why:
            self.backend.toast.emit("update stopped" if why == "stopped" else f"not updated: {why}", "info" if why == "stopped" else "error")
        else:
            self._restart()

    # ------------------------------------------------------------------ swap
    def _waits(self) -> str:
        """Why the app may not close now."""
        return "close NHL 27 first" if emulator.find_emulators() else self._unsaved()

    def _args(self) -> list[str]:
        out, skip, mode = [], False, self._mode()
        for a in sys.argv[1:]:
            if skip or a in ("--setup", "--maximized") or a.startswith("--mode="):
                skip = False
            elif a == "--mode":
                skip = True
            else:
                out.append(a)
        return [*out, *(["--mode", mode] if mode else [])]

    def _restart(self):
        why = self._waits()
        if why:
            self.backend.toast.emit(f"version {self._new} is ready: {why}", "info")
            return
        self._state = "starting"
        self.changed.emit()
        if self._kind == "windows":
            try:
                SU.hand_over(self._args())
            except OSError as e:
                print(f"update: {e}", file=sys.stderr)
                return self._on_end("the files could not be written")
            QCoreApplication.quit()
        else:
            threading.Thread(target=self._swap, args=(self._args(),), daemon=True).start()

    def _swap(self, args):
        try:
            ok = SU.swap_linux(args)
        except OSError as e:
            print(f"update: {e}", file=sys.stderr)
            return self._end.emit("the files could not be written")
        if ok:
            self._close.emit()
        else:
            self._end.emit("the new version does not start here, yours is back")

    # ------------------------------------------------------------------ what the menu shows
    def _label(self) -> str:
        return {"checking": "CHECKING…", "current": "UP TO DATE", "newer": f"{'UPDATE TO' if self._kind else 'GET VERSION'} {self._new}", "failed": "TRY AGAIN",
                "loading": f"DOWNLOADING {self._percent} %", "trying": "INSTALLING…", "ready": "RESTART TO UPDATE", "starting": "STARTING…"}.get(self._state, "CHECK FOR UPDATES")

    def _small(self) -> str:
        """Under the name, also with the menu closed."""
        return {"loading": f"{APP_VERSION}  →  {self._new}  ·  {self._percent} %", "trying": f"{APP_VERSION}  →  {self._new}", "ready": f"{APP_VERSION}  →  {self._new}",
                "starting": f"{APP_VERSION}  →  {self._new}"}.get(self._state, APP_VERSION)

    label = Property(str, _label, notify=changed)
    small = Property(str, _small, notify=changed)
    state = Property(str, lambda self: self._state, notify=changed)
    known = Property(bool, lambda self: bool(self._new) and self._state not in ("", "checking", "current", "failed"), notify=changed)
    version = Property(str, lambda self: APP_VERSION, constant=True)
