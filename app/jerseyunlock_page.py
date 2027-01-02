"""UNLOCK on the JERSEYS page: hidden jerseys into a team's jersey menu, saved as a NEW custom roster or over the chosen one.

What is chosen here is only a list until SAVE; nhl27core.rosters has the safety rules (a backup before anything is
replaced, nothing while the game runs), nhl27core.jerseyunlock and nhl27core.rostertables the format. MENU ORDER sorts a team's menu; its first two are home and away. No franchise is touched. Registered in QML as `Unlock`."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from nhl27core import jerseys as JE
from nhl27core import jerseyunlock as JU
from nhl27core import media as MD
from nhl27core import rosters as RS
from nhl27core import rostertables as RT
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
        self._room, self._team_room = 0, {}                  # free rows of the table, and free numbers per team
        self._saved = ""                                     # the roster saved last, as the game calls it, until something is changed
        self._add: list[tuple[int, str]] = []
        self._out: list[tuple[int, str]] = []
        self._order: dict[int, list[str]] = {}               # team: its menu in the new order
        self._view, self._menu_team, self._menus = "unlock", ("", -1), {}      # _menus: as the roster has them
        self._team = -1                                      # the team the player chose last
        self._picked = ("", -1)                              # jersey, and the team chosen for it
        self._msg, self._ok, self._saving, self._blocked = "", True, False, None
        self._names_kept = self._teams_kept = None
        self.maker = None                                    # app.jerseydesign_page: own jerseys that are saved with the rest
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
        if e is None or (key, e["stamp"]) != (self._key, self._stamp):
            self._order, self._menus = {}, {}
        if e is None:
            self._key, self._stamp, self._dec, self._lines, self._owners = "", None, b"", set(), {}
        elif (key, e["stamp"]) != (self._key, self._stamp) or not self._dec:
            try:
                dec = bytes(read_slot(Path(e["path"])).dec)
                self._lines, self._owners = set(JU.lines(dec)), JU.owners(dec)
                self._room, self._team_room = JU.room(dec), JU.team_room(dec)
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
            self._names_kept = {j["key"]: {"name": j["name"], "club": c["name"], "at": c["key"]} for lg in JE.every() for c in lg["clubs"]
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
        """The team for the picked jersey: chosen for it, else a team that has it, else its own club, else the last one chosen;
        -1: its club is not in the game and none was chosen yet."""
        if self._picked[0] == address and self._picked[1] >= 0:
            return self._picked[1]
        have = next((row for row, a in self._now() if a == address), None)
        own = self._owners.get(int(address.split("_")[1]))
        return next((x for x in (have, own, self._team) if x is not None and x in self._teams()), -1)

    def _club(self, address, team) -> tuple[list[str], list[str]]:
        """The hidden jerseys of the picked jersey's club: (not yet in `team`'s menu, in it)."""
        club, now = self._hidden()[address]["at"], {a for row, a in self._now() if row == team}
        mine = [a for a, j in self._hidden().items() if j["at"] == club]
        return [a for a in mine if a not in now], [a for a in mine if a in now]

    def _built(self, team=None) -> int:
        """How many lines more the jerseys of the DESIGN page need."""
        return self.maker.extra(team) if self.maker else 0

    def _fits(self, add: list[tuple[int, str]]) -> str:
        """"" when the lines still fit, else what to say."""
        left = self._room + len(self._out) - len(self._add) - self._built()
        if len(add) > left:
            return f"THE ROSTER IS FULL: ROOM FOR {left} MORE" if left else "THE ROSTER IS FULL"
        team = add[0][0]
        left = self._team_room.get(team, 0) - sum(row == team for row, _ in self._add) - self._built(team)
        return "" if len(add) <= left else f"{self._teams()[team].split(' · ')[0]}: ROOM FOR {left} MORE"

    # ------------------------------------------------------------------ the order of a menu
    def _menu(self, team) -> list[str]:
        """The jerseys of a team's menu as they would be saved."""
        if team not in self._menus:
            self._menus[team] = RT.menu(self._dec, team) if self._dec else []
        now = [x["key"] for x in self._menus[team] if (team, x["key"]) not in self._out] + [a for row, a in self._add if row == team]
        if self.maker:
            now = self.maker.menu(team, now)
        order = self._order.get(team, [])
        return [a for a in order if a in now] + [a for a in now if a not in order]

    def _can_order(self, team) -> bool:
        self._menu(team)
        m = self._menus[team]
        return len({x["key"] for x in m}) == len(m) and [sum(x[k] for x in m) for k in ("home", "away")] == [1, 1]

    def _sorted(self) -> dict[int, list[str]]:
        """{team: new order} of the menus that are really in another order than before."""
        out = {}
        for team, order in self._order.items():
            now, plain = self._menu(team), [x["key"] for x in self._menus[team] if (team, x["key"]) not in self._out]
            if [a for a in now if a in plain] != plain or now[:len(plain)] != plain:
                out[team] = now
        return out

    def _order_team(self) -> int:
        if self._menu_team[1] in self._teams() and self._menu_team[0] == self.jerseys.jersey.get("club"):
            return self._menu_team[1]                        # chosen here; the list on the left with another team takes over again
        address = self.jerseys.jersey.get("key", "")
        own = self._owners.get(int(address.split("_")[1])) if JU.ADDRESS.fullmatch(address or "") else None
        return own if own in self._teams() else next(iter(self._teams()), -1)

    def _order_info(self) -> dict:
        team = self._order_team()
        if self._view != "order" or not self._dec or team < 0:
            return {"order": [], "orderTeam": self._teams().get(team, "") if self._dec else "", "orderCan": False}
        if not getattr(self, "_all", None):
            self._all = {j["key"]: j["name"] for lg in JE.every() for c in lg["clubs"] for j in c["jerseys"]}
        m = self._menu(team)
        own = {a: self.maker.shown(team, a) for a in m} if self.maker else {}
        return {"order": [{"key": a, "name": (own.get(a) or {}).get("name") or self._all.get(a, a), "pic": (own.get(a) or {}).get("pic") or MD.jersey_url(a), "mark": ("HOME", "AWAY")[i] if i < 2 else "", "first": i == 0, "last": i == len(m) - 1} for i, a in enumerate(m)],
                "orderTeam": self._teams()[team], "orderCan": self._can_order(team)}

    @Slot(str)
    def setView(self, view):
        self._view = view
        self.changed.emit()

    @Slot(str)
    def setOrderTeam(self, label):
        row = next((r for r, name in self._teams().items() if name == label), None)
        if row is not None:
            self._menu_team = (self.jerseys.jersey.get("club"), row)
        self.changed.emit()

    @Slot(str, int)
    def place(self, address, at):
        """One jersey of the shown menu to another place: 0 = home, 1 = away."""
        team = self._order_team()
        m = self._menu(team)
        if address in m and self._can_order(team):
            m.remove(address)
            m.insert(max(0, min(at, len(m))), address)
            self._order[team], self._msg, self._saved = m, "", ""
            self.changed.emit()

    # ------------------------------------------------------------------ what the page shows
    def _get_info(self) -> dict:
        j, lock = self.jerseys.jersey, self.b._lock
        address, can = j.get("key", ""), bool(self._dec) and j.get("key") in self._hidden()
        team = self._target(address) if can else -1
        cur = next((x for x in self._lib if x["key"] == self._key), None)
        slot = RS.next_free(self.b.save_dir) if self._lib else None
        n, rows = len(self._add) + len(self._out) + len(self._sorted()) + (self.maker.pending() if self.maker else 0), []
        more, there = self._club(address, team) if can else ([], [])
        every = "" if len(more) + len(there) < 2 else f"UNLOCK ALL  ·  {len(more)}" if more else f"TAKE ALL OUT  ·  {len(there)}"
        for row, a in self._now() + self._out:
            state = "new" if (row, a) in self._add else "out" if (row, a) in self._out else ""
            rows.append({"team": row, "key": a, "name": self._hidden()[a]["name"], "club": self._hidden()[a]["club"], "to": self._teams()[row], "state": state})
        return {**self._order_info(), "tabs": [{"key": k, "label": t, "on": k == self._view} for k, t in (("unlock", "UNLOCK"), ("order", "MENU ORDER"))],
                "view": self._view, "ready": bool(self._dec), "rosters": [x["title"] + (f" · {x['game']}" if x["game"] and x["game"] != x["title"] else "") for x in self._lib],
                "roster": (cur["title"] + (f" · {cur['game']}" if cur["game"] and cur["game"] != cur["title"] else "")) if cur else "NONE",
                "can": can, "why": "" if can or not j else "NO MENU CAN SHOW IT" if j.get("hidden") else "IN THE GAME'S MENU",
                "teams": list(self._teams().values()) if self._dec else [], "team": self._teams().get(team, ""), "every": every, "everyOf": self._hidden()[address]["club"] if can else "", "has": can and (team, address) in self._now(),
                "rows": rows, "count": len(self._now()), "room": self._room - len(self._add) + len(self._out) - self._built(), "pending": n, "unlocked": {a: True for _, a in self._now()},
                "target": slot[1].upper() if slot else "", "locked": lock.blocked,
                "canSave": bool(n and slot and not lock.blocked and not self._saving), "msg": self._msg, "ok": self._ok,
                "over": cur["game"] if cur else "", "overName": cur["title"] if cur else "",
                "canOver": bool(n and cur and cur["game"] and not lock.blocked and not self._saving),
                "step": f"IN THE GAME: CUSTOMIZE > ACTIVE ROSTER > {self._saved}" if self._saved and not n else ""}

    info = Property("QVariantMap", _get_info, notify=changed)

    # ------------------------------------------------------------------ slots
    @Slot(str)
    def setRoster(self, label):
        names = self._get_info()["rosters"]
        if label in names:
            self._msg = self._saved = ""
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
        if self._dec and address in self._hidden() and self._target(address) >= 0:
            self.flip(self._target(address), address)

    @Slot()
    def toggleAll(self):
        """Every hidden jersey of the picked one's club into the chosen team's menu; out of it when all of them are in."""
        address = self.jerseys.jersey.get("key", "")
        team = self._target(address) if self._dec and address in self._hidden() else -1
        if team < 0:
            return
        more, there = self._club(address, team)
        full = self._fits([(team, a) for a in more if (team, a) not in self._out]) if any((team, a) not in self._out for a in more) else ""
        if full:
            self._msg, self._ok = full, False
            self.changed.emit()
            return
        for a in more or there:
            self._flip(team, a)
        self.changed.emit()

    @Slot(int, str)
    def flip(self, team, address):
        self._flip(team, address)
        self.changed.emit()

    def _flip(self, team, address):
        line, self._msg, self._saved = (team, address), "", ""
        if line in self._add:
            self._add.remove(line)
        elif line in self._out:
            self._out.remove(line)
        elif line in self._lines:
            self._out.append(line)
        elif full := self._fits([line]):
            self._msg, self._ok = full, False
        else:
            self._add.append(line)

    @Slot()
    def save(self):
        if self._get_info()["canSave"]:
            self._soon(False)

    @Slot()
    def saveOver(self):
        """Over the chosen custom roster, which is backed up first (the page has asked)."""
        if self._get_info()["canOver"]:
            self._soon(True)

    def _soon(self, over):
        self._saving, self._msg, self._ok = True, "SAVING…", True
        self.changed.emit()
        QTimer.singleShot(50, lambda: self._save(over))      # a few seconds of work: show that first

    def _save(self, over=False):
        self._saving = False
        e = next(x for x in self._lib if x["key"] == self._key)
        name = "" if over else e["title"] if e["title"].endswith(ADDED) else e["title"][:50] + ADDED
        try:
            out = (RS.save_over if over else RS.save_new)(RS.Roster(Path(e["path"])), self.b.folder, self.b.home, name, {}, jerseys=(tuple(self._add), tuple(self._out)), menus=self._sorted(),
                                                           built=self.maker.changes() if self.maker else ((), ()))
        except (store.SafetyError, OSError, ValueError, KeyError) as ex:
            self._msg, self._ok = f"NOT SAVED: {ex}".upper(), False
            self.changed.emit()
            return
        if self.maker:
            self.maker.saved()
        self._add, self._out, self._order, self._key = [], [], {}, out["slot"]
        self._saved, self._msg, self._ok = RS.game_label(out["slot"]).upper(), "SAVED", True
        self.refresh()                                       # goes on from what was just saved
