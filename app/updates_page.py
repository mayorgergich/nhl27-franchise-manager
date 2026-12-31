"""CHECK FOR UPDATES in the NHL27 menu: asks once when pressed, then offers the download page. Installs nothing."""
from __future__ import annotations

import threading

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from nhl27core import updates
from nhl27core.store import APP_VERSION


class UpdateBoard(QObject):
    changed = Signal()
    _done = Signal(dict)

    def __init__(self, backend):
        super().__init__(backend)
        self.backend = backend
        self._state, self._new = "", ""                        # "" | checking | current | newer | failed
        self._done.connect(self._on_done)

    @Slot()
    def press(self):
        if self._state == "checking":
            return
        if self._state == "newer":
            QDesktopServices.openUrl(QUrl(updates.page(self._new)))
            return
        self._state = "checking"
        self.changed.emit()
        threading.Thread(target=lambda: self._done.emit(updates.check(APP_VERSION)), daemon=True).start()

    @Slot(dict)
    def _on_done(self, res):
        self._state, self._new = res["state"], res["version"]
        self.changed.emit()
        text, kind = {"newer": (f"version {self._new} is out: open the NHL27 menu to get it", "info"),
                      "current": (f"you have the newest version, {APP_VERSION}", "info"),
                      "failed": ("the update check did not get through to GitHub", "error")}[self._state]
        self.backend.toast.emit(text, kind)

    def _label(self) -> str:
        return {"checking": "CHECKING…", "current": "UP TO DATE", "newer": f"GET VERSION {self._new}",
                "failed": "TRY AGAIN"}.get(self._state, "CHECK FOR UPDATES")

    label = Property(str, _label, notify=changed)
    state = Property(str, lambda self: self._state, notify=changed)
    version = Property(str, lambda self: APP_VERSION, constant=True)
