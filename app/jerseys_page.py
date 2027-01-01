"""JERSEYS page (MODS mode): every jersey of the game, by league and team. Needs no save and writes nothing
(UNLOCK is app/jerseyunlock_page.py).

The list on the left opens one league at a time; ALL, a league or a team decides what the tiles show. The search goes
through all leagues: every word has to be in the jersey's name, its team or its league. Registered in QML as `Jerseys`."""
from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from nhl27core import jerseys as JE
from nhl27core import media as MD

SHOWS = (("all", "ALL"), ("menu", "IN THE GAME'S MENU"), ("hidden", "HIDDEN"))


class JerseysBoard(QObject):
    changed = Signal()                          # what is listed
    jerseyChanged = Signal()                    # only the one shown large

    def __init__(self, parent=None):
        super().__init__(parent)
        self._show, self._text = "all", ""
        self._at, self._open = "nhl", "nhl"     # "" = every league, "nhl" = a league, "nhl/toronto" = a team
        self._jersey = ""
        self._kept = None
        self.changed.connect(self.jerseyChanged)

    # ------------------------------------------------------------------ what fits
    def _found(self) -> list[tuple[dict, list[tuple[dict, list]]]]:
        """[(league, [(team, its jerseys that fit)])]: what the filter and the search leave."""
        words, out = MD.plain(self._text).split(), []
        for league in JE.every():
            clubs = []
            for club in league["clubs"]:
                rows = [j for j in club["jerseys"] if self._show == "all" or j["hidden"] == (self._show == "hidden")]
                if words:
                    place = MD.plain(f"{club['name']} {league['name']}")
                    left = [w for w in words if w not in place]
                    rows = [j for j in rows if all(w in MD.plain(j["name"]) for w in left)]
                if rows:
                    clubs.append((club, rows))
            if clubs:
                out.append((league, clubs))
        return out

    def _make(self) -> dict:
        if self._kept is not None:
            return self._kept
        found = self._found()
        places = {""} | {lg["key"] for lg, _ in found} | {c["key"] for _, clubs in found for c, _ in clubs}
        names = {c["key"]: c["name"] for lg in JE.every() for c in (lg, *lg["clubs"])}
        at = self._at if self._at in places or (self._at in names and not self._text.strip()) else ""     # a team without hidden ones stays picked
        tree, rows = [], []

        def line(kind, key, name, jerseys):
            tree.append({"kind": kind, "key": key, "name": name, "count": len(jerseys), "hidden": sum(j["hidden"] for j in jerseys),
                         "on": key == at, "open": kind == "league" and key == self._open})
        line("all", "", "ALL LEAGUES", [j for _, clubs in found for _, js in clubs for j in js])
        for league, clubs in found:
            line("league", league["key"], league["name"], [j for _, js in clubs for j in js])
            for club, js in clubs:
                if league["key"] == self._open:
                    line("team", club["key"], club["name"], js)
                if at in ("", league["key"], club["key"]):
                    rows += [{**j, "pic": MD.jersey_url(j["key"]), "sub": "" if at == club["key"] else club["name"],
                              "club": club["name"], "league": league["name"]} for j in js]
        every = [j for lg in JE.every() for c in lg["clubs"] if at in ("", lg["key"], c["key"]) for j in c["jerseys"]]
        counts = {"all": len(every), "hidden": sum(j["hidden"] for j in every)}
        counts["menu"] = counts["all"] - counts["hidden"]
        title = names.get(at, "ALL LEAGUES")
        self._kept = {"tree": tree, "rows": rows, "title": title, "query": self._text, "shown": f"{len(rows):,}",
                      "tabs": [{"key": k, "label": f"{n}  ·  {counts[k]:,}", "on": k == self._show} for k, n in SHOWS]}
        return self._kept

    info = Property("QVariantMap", lambda self: {k: v for k, v in self._make().items() if k not in ("tree", "rows")}, notify=changed)
    tree = Property("QVariantList", lambda self: self._make()["tree"], notify=changed)
    rows = Property("QVariantList", lambda self: self._make()["rows"], notify=changed)

    def _get_jersey(self) -> dict:
        """The picked jersey, or the first of the list."""
        rows = self._make()["rows"]
        at = next((i for i, j in enumerate(rows) if j["id"] == self._jersey), 0)
        return {**rows[at], "big": MD.jersey_url(rows[at]["key"], True), "count": f"{at + 1:,} / {len(rows):,}"} if rows else {}

    jersey = Property("QVariantMap", _get_jersey, notify=jerseyChanged)

    # ------------------------------------------------------------------ slots
    def _again(self):
        self._kept = None
        self.changed.emit()

    @Slot(str)
    def setShow(self, which):
        if which in dict(SHOWS) and which != self._show:
            self._show = which
            self._again()

    @Slot(str)
    def search(self, text):
        if text != self._text:
            if text.strip() and not self._text.strip():
                self._at = ""                   # a new search looks everywhere
            self._text = text
            self._again()

    @Slot(str)
    def choose(self, key):
        """A line of the list; a league opens its teams, and closes them when it is chosen already."""
        league = key.split("/")[0]
        self._open = "" if key and key == self._at and self._open == key else league or self._open
        self._at = key
        self._again()

    @Slot(str)
    def pick(self, jersey):
        self._jersey = jersey
        self.jerseyChanged.emit()

    @Slot(str, str)
    def show(self, name, jersey_key=""):
        """From a team page: that club, and the jersey that was shown there."""
        for league in JE.every():
            for club in league["clubs"]:
                if MD.plain(club["name"]) == MD.plain(name):
                    self._show, self._text, self._at, self._open = "all", "", club["key"], league["key"]
                    self._jersey = next((j["id"] for j in club["jerseys"] if j["key"] == jersey_key), "")
                    return self._again()
