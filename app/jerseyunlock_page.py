"""UNLOCK on the JERSEYS page: hidden jerseys into a team's jersey menu, saved as a NEW custom roster.

What is chosen here is only a list until SAVE; nhl27core.rosters.save_new has the safety rules (never overwrites, refuses
while the game runs) and nhl27core.jerseyunlock the format. No franchise is touched. Registered in QML as `Unlock`."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from nhl27core import jerseys as JE
from nhl27core import jerseyunlock as JU
from nhl27core import rosters as RS
from nhl27core import store
from nhl27core.container import read_slot

ADDED = " + JERSEYS"                                         # behind the name of the roster it came from


class JerseyUnlock(QObject):
    changed = Signal()

    def __init__(self, backend, rosters, jerseys):
        super().__init__()
        self.b, self.rosters, self.jerseys = backend, rosters, jerseys
        self._lib: list[dict] = []
        self._key, self._stamp, self._dec = "", None, b""    # the roster it is built on
        self._lines: set = set()                             # every menu line of it
        self._owners: dict[int, int] = {}
        self._add: list[tuple[int, str]] = []
        self._out: list[tuple[int, str]] = []
        self._team = -1                                      # the team the player chose last
        self._picked = ("", -1)                              # jersey, and the team chosen for it
        self._msg, self._ok, self._saving, self._blocked = "", True, False, None
        self._names_kept = self._teams_kept = None
        jerseys.jerseyChanged.connect(self.changed)
        backend.headerChanged.connect(self._on_lock)

    def _on_lock(self):
        if self._lib and self.b._lock.blocked != self._blocked:
            self._blocked = self.b._lock.blocked
            self.changed.emit()

    # ------------------------------------------------------------------ the roster it is built on
    @Slot()
    def refresh(self):
        """The save folder again; the roster stays the chosen one, at first the one the game loads."""
        self._lib = [x for x in self.rosters.read_library() if not x["locked"]]
        keys = [x["key"] for x in self._lib]
        active = RS.active_roster(self.b.save_dir).get("name")
        want = next((k for k in (self._key, active) if k in keys), keys[0] if keys else "")
        self._open(want)

    def _open(self, key):
        e = next((x for x in self._lib if x["key"] == key), None)
        if e is None:
            self._key, self._stamp, self._dec, self._lines, self._owners = "", None, b"", set(), {}
        elif (key, e["stamp"]) != (self._key, self._stamp) or not self._dec:
            try:
                dec = bytes(read_slot(Path(e["path"])).dec)
                self._lines, self._owners = set(JU.lines(dec)), JU.owners(dec)
                self._key, self._stamp, self._dec = key, e["stamp"], dec
            except (OSError, ValueError, KeyError) as ex:
                self._key, self._stamp, self._dec, self._lines = "", None, b"", set()
                self._msg, self._ok = f"{e['title']}: {ex}".upper(), False
        self._add = [x for x in self._add if x not in self._lines]
        self._out = [x for x in self._out if x in self._lines]
        self.changed.emit()

    # ------------------------------------------------------------------ helpers
    def _hidden(self) -> dict[str, dict]:
        """{address: {"name", "club"}} of every jersey in no menu of the game."""
        if not self._names_kept:
            self._names_kept = {j["key"]: {"name": j["name"], "club": c["name"]} for lg in JE.every() for c in lg["clubs"]
                                for j in c["jerseys"] if j["hidden"] and JU.ADDRESS.fullmatch(j["key"])}
        return self._names_kept

    def _teams(self) -> dict[int, str]:
        if not self._teams_kept:
            self._teams_kept = {t["row"]: t["label"] for t in JU.teams()}
        return self._teams_kept

    def _now(self) -> list[tuple[int, str]]:
        """The unlocked lines as they would be saved: those of the roster, then the new ones."""
        hidden = self._hidden()
        return sorted(x for x in self._lines if x[1] in hidden and x[0] in self._teams() and x not in self._out) + self._add

    def _target(self, address) -> int:
        """The team for the picked jersey: chosen for it, else a team that has it, else its own club, else the last one chosen."""
        if self._picked[0] == address and self._picked[1] >= 0:
            return self._picked[1]
        have = next((row for row, a in self._now() if a == address), None)
        own = self._owners.get(int(address.split("_")[1]))
        return next((x for x in (have, own, self._team) if x is not None and x >= 0), next(iter(self._teams())))

    # ------------------------------------------------------------------ what the page shows
    def _get_info(self) -> dict:
        j, lock = self.jerseys.jersey, self.b._lock
        address, can = j.get("key", ""), bool(self._dec) and j.get("key") in self._hidden()
        team = self._target(address) if can else -1
        cur = next((x for x in self._lib if x["key"] == self._key), None)
        slot = RS.next_free(self.b.save_dir) if self._lib else None
        n, rows = len(self._add) + len(self._out), []
        for row, a in self._now() + self._out:
            state = "new" if (row, a) in self._add else "out" if (row, a) in self._out else ""
            rows.append({"team": row, "key": a, "name": self._hidden()[a]["name"], "club": self._hidden()[a]["club"], "to": self._teams()[row], "state": state})
        return {"ready": bool(self._dec), "rosters": [x["title"] + (f" · {x['game']}" if x["game"] and x["game"] != x["title"] else "") for x in self._lib],
                "roster": (cur["title"] + (f" · {cur['game']}" if cur["game"] and cur["game"] != cur["title"] else "")) if cur else "NONE",
                "can": can, "why": "" if can or not j else "NO MENU CAN SHOW IT" if j.get("hidden") else "IN THE GAME'S MENU",
                "teams": list(self._teams().values()) if self._dec else [], "team": self._teams().get(team, ""), "has": can and (team, address) in self._now(),
                "rows": rows, "count": len(self._now()), "pending": n, "unlocked": {a: True for _, a in self._now()},
                "target": slot[1].upper() if slot else "", "locked": lock.blocked,
                "canSave": bool(n and slot and not lock.blocked and not self._saving), "msg": self._msg, "ok": self._ok}

    info = Property("QVariantMap", _get_info, notify=changed)

    # ------------------------------------------------------------------ slots
    @Slot(str)
    def setRoster(self, label):
        names = self._get_info()["rosters"]
        if label in names:
            self._msg = ""
            self._open(self._lib[names.index(label)]["key"])

    @Slot(str)
    def setTeam(self, label):
        row = next((r for r, name in self._teams().items() if name == label), None)
        if row is not None:
            self._team, self._picked = row, (self.jerseys.jersey.get("key", ""), row)
            self.changed.emit()

    @Slot()
    def toggle(self):
        """The picked jersey into the chosen team's menu, or out of it."""
        address = self.jerseys.jersey.get("key", "")
        if self._dec and address in self._hidden():
            self.flip(self._target(address), address)

    @Slot(int, str)
    def flip(self, team, address):
        line, self._msg = (team, address), ""
        if line in self._add:
            self._add.remove(line)
        elif line in self._out:
            self._out.remove(line)
        elif line in self._lines:
            self._out.append(line)
        elif JU.room(self._dec) + len(self._out) <= len(self._add):
            self._msg, self._ok = "THE ROSTER IS FULL", False
        else:
            self._add.append(line)
        self.changed.emit()

    @Slot()
    def save(self):
        if not self._get_info()["canSave"]:
            return
        self._saving, self._msg, self._ok = True, "SAVING…", True
        self.changed.emit()
        QTimer.singleShot(50, self._save)                    # a few seconds of work: show that first

    def _save(self):
        self._saving = False
        e = next(x for x in self._lib if x["key"] == self._key)
        name = e["title"] if e["title"].endswith(ADDED) else e["title"][:50] + ADDED
        try:
            out = RS.save_new(RS.Roster(Path(e["path"])), self.b.folder, self.b.home, name, {}, jerseys=(tuple(self._add), tuple(self._out)))
        except (store.SafetyError, OSError, ValueError, KeyError) as ex:
            self._msg, self._ok = f"NOT SAVED: {ex}".upper(), False
            self.changed.emit()
            return
        self._add, self._out, self._key = [], [], out["slot"]
        self._msg, self._ok = f"SAVED: LOAD {RS.game_label(out['slot'])} IN THE GAME".upper(), True
        self.refresh()                                       # goes on from what was just saved
