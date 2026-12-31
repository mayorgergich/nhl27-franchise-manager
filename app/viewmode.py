"""The manager-wide GAME VIEW / TRUE VALUES setting.

GAME VIEW shows what the game shows the player: with fog of war on, other clubs' players carry the club's pro scouting
reports (nhl27core.fog: blurred overall, potential and ratings, with the game's doubt mark), and draft prospects carry
the amateur scouting reports. TRUE VALUES shows everything decoded. One setting for every page, remembered in the
manager's settings.json ("view": "game" | "true"); pages connect to `changed` and re-read.
QML: the `View` singleton (View.game, View.info, View.toggle()); Python: backend.view.game / .fogged / .player().
"""
from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from nhl27core import fog as FOG

MARK = FOG.MARK                                          # the game's doubt: exact, small, medium, large, unknown


def mark(cell: dict | None) -> str:
    return MARK.get((cell or {}).get("tag", 4), "")


def shown_text(cell: dict | None, unknown: str = "?") -> str:
    """'78', '78±±' or '?' for one game-view cell."""
    if not cell:
        return ""
    if cell.get("tag") == 3 or cell.get("v") is None:
        return unknown
    return f"{cell['v']}{mark(cell)}"


class ViewMode(QObject):
    changed = Signal()

    def __init__(self, backend):
        super().__init__()
        self.b = backend
        try:
            self._game = backend.home.settings().get("view", "game") != "true"
        except Exception:                                     # noqa: BLE001 (a missing or bad settings file)
            self._game = True
        self._status = {"on": False, "show": {}}
        self._own: set[int] = set()
        self._save = None               # the save the status was read from
        self._announced = None          # the save `changed` was last emitted for
        backend.view = self
        backend.teamsChanged.connect(self._on_save)           # emitted on every slot load
        self.changed.connect(getattr(backend, "_on_view_changed", lambda: None))

    def _ensure(self):
        """Read the fog settings of the loaded save (lazily: rows are built before the load signal)."""
        s = self.b.save
        if s is self._save:
            return
        self._save = s
        try:
            self._status = FOG.status(s) if s is not None else {"on": False, "show": {}}
            self._own = FOG.own_org(s) if s is not None else set()
        except Exception:                                     # noqa: BLE001
            self._status, self._own = {"on": False, "show": {}}, set()

    def _on_save(self):
        if self.b.save is self._announced:
            return
        self._ensure()
        self._announced = self.b.save
        self.changed.emit()

    # ------------------------------------------------------------------ python side
    @property
    def fogged(self) -> bool:
        """Game view of a fog-of-war franchise: other clubs' pros show their scouting reports."""
        self._ensure()
        return self._game and bool(self._status.get("on"))

    def player(self, fs, p, live_ovr: int | None = None) -> dict | None:
        """fog.game_view for one player while pros are fogged, else None (show the true values). The user's club
        and its affiliate are always true (the game keeps their reports exact)."""
        if not self.fogged or p.team_row in self._own:
            return None
        try:
            return FOG.game_view(fs, p, live_ovr)
        except Exception:                                     # noqa: BLE001
            return None

    # ------------------------------------------------------------------ QML side
    def _get_game(self):
        return self._game

    def _get_info(self):
        self._ensure()
        st = self._status
        return {"game": self._game, "fogOn": bool(st.get("on")), "fogged": self.fogged,
                "label": "GAME VIEW" if self._game else "TRUE VALUES",
                "hint": ("FOG OF WAR ON · OTHER CLUBS AS YOUR SCOUTS SEE THEM" if st.get("on")
                         else "FOG OF WAR OFF · PROS SHOW TRUE · PROSPECTS AS YOUR SCOUTS SEE THEM")
                        if self._game else "EVERYTHING DECODED, NOTHING HIDDEN"}

    game = Property(bool, _get_game, notify=changed)    # also plain attribute access from Python
    info = Property("QVariantMap", _get_info, notify=changed)

    @Slot(bool)
    def setGame(self, g: bool):
        if bool(g) == self._game:
            return
        self._game = bool(g)
        try:
            self.b.home.save_settings(view="game" if self._game else "true")
        except Exception:                                     # noqa: BLE001
            pass
        self.changed.emit()

    @Slot()
    def toggle(self):
        self.setGame(not self._game)
