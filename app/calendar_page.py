"""Calendar screen backend (advice only, never writes).

CalendarBoard follows the main Backend like the other boards: on every slot load it reads the season's schedule, the
results so far and the milestones (nhl27core.schedule: games, record and the
standings check equal on three saves) for the user's club or any NHL club, with countdowns from the save's league date,
back-to-backs, a league view of one game day, and links from milestones to the pages they matter for. Registered in QML
as the singleton `Calendar` (module Nhl27)."""
from __future__ import annotations

import datetime

from PySide6.QtCore import Property, QObject, Signal, Slot

from nhl27core import roster as RO
from nhl27core import schedule as SC

DOW = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")


def _d(d: datetime.date) -> str:
    return f"{DOW[d.weekday()]} {RO.date_text(d)}"


def _until(today: datetime.date, d: datetime.date, end: datetime.date | None) -> tuple[str, str]:
    """(text, state: past / now / soon / later)"""
    if end and d <= today <= end:
        return "NOW", "now"
    last = end or d
    if last < today:
        return "DONE", "past"
    n = (d - today).days
    if n == 0:
        return "TODAY", "now"
    return (f"IN {n} DAY{'S' if n != 1 else ''}", "soon" if n <= 14 else "later")


class CalendarBoard(QObject):
    changed = Signal()

    def __init__(self, backend):
        super().__init__()
        self.b = backend
        self._save = None
        self._club = None
        self._scope = "remaining"            # remaining | all
        self._left = None                    # games are left to play
        self._day = None                     # league view: a game day
        self._data: dict = {}
        backend.teamsChanged.connect(self._on_save)

    def _on_save(self):
        s = self.b.save
        if s is None or s is self._save:
            return
        self._save = s
        own, _ = RO.org(s)
        if self._club is None or self._club >= 32:
            self._club = own if own is not None else 0
        self._day = None
        self._build()

    def _build(self):
        s = self._save
        try:
            d = SC.build(s, self._club)
            days = SC.game_days(s)
            if self._day is None:                             # the next game day from today (or the last one)
                self._day = next((x for x in days if x >= d["today"]), days[-1] if days else d["today"])
            self._data = {"cal": d, "days": days}
            left = any(not g["played"] and g["status"] != 2 for g in d["games"])
            if self._left is not left:                        # a season played out opens with its results
                self._left, self._scope = left, "remaining" if left else "all"
        except Exception as e:                               # noqa: BLE001 (shown on the page)
            self._data = {"error": f"{type(e).__name__}: {e}"}
        self.changed.emit()

    def _abbr(self, row) -> str:
        return self._save.teams[row].abbr if row is not None and row < len(self._save.teams) else "?"

    def _name(self, row) -> str:
        return self._save.teams[row].full_name.upper() if row is not None and row < len(self._save.teams) else "?"

    # ------------------------------------------------------------------ properties
    def _get_info(self):
        d = self._data
        if not d or "error" in d:
            return {"ready": False, "error": d.get("error", "")}
        c = d["cal"]
        own, _ = RO.org(self._save)
        r = c["record"]
        nxt = next((g for g in c["games"] if not g["played"] and g["status"] != 2 and g["date"] >= c["today"]), None)
        left = sum(1 for g in c["games"] if not g["played"] and g["status"] != 2)
        ms = next((m for m in c["milestones"] if (m["end"] or m["date"]) >= c["today"]), None)
        chk = c["check"]
        return {
            "ready": True, "club": self._name(self._club), "mine": self._club == own,
            "clubs": [self._name(i) for i in range(32)], "today": _d(c["today"]), "season": c["season"],
            "scope": self._scope,
            "record": (f"{r.get('W', 0)}-{r.get('L', 0)}-{r.get('OTL', 0)}" if r else "NO GAMES PLAYED YET"),
            "goals": f"GF {r.get('GF', 0)} · GA {r.get('GA', 0)}" if r else "",
            "stage": chk["stage"] if chk else "",
            "check": ("✓ STANDINGS" if chk and chk["match"] else "≠ STANDINGS" if chk else ""),
            "next": (f"NEXT GAME {_d(nxt['date'])} {'VS' if nxt['home'] else '@'} {self._abbr(nxt['opp'])}"
                     if nxt else "NO GAMES LEFT ON THE SCHEDULE"),
            "left": left,
            "nextMilestone": f"{ms['name']} · {_until(c['today'], ms['date'], ms['end'])[0]}" if ms else "",
            "day": _d(self._day) if self._day else "",
        }

    info = Property("QVariantMap", _get_info, notify=changed)

    def _get_games(self):
        d = self._data
        if not d or "error" in d:
            return []
        c = d["cal"]
        out = []
        prev = None
        for g in c["games"]:
            if g["status"] == 2 and not g["played"]:
                continue                                         # "not needed" playoff games
            if self._scope == "remaining" and (g["played"] or g["date"] < c["today"]):
                prev = g
                continue
            rest = (g["date"] - prev["date"]).days - 1 if prev else None
            out.append({"date": _d(g["date"]), "stage": g["stage"], "where": "VS" if g["home"] else "@",
                        "opp": self._abbr(g["opp"]), "oppName": self._name(g["opp"]), "result": g["result"],
                        "played": g["played"], "win": bool(g["win"]), "b2b": g["b2b"],
                        "today": g["date"] == c["today"], "rest": "" if rest is None or rest < 0 else
                        ("BACK-TO-BACK" if g["b2b"] and rest == 0 else f"{rest} DAY{'S' if rest != 1 else ''} REST")})
            prev = g
        return out

    games = Property("QVariantList", _get_games, notify=changed)

    def _get_milestones(self):
        d = self._data
        if not d or "error" in d:
            return []
        c = d["cal"]
        out = []
        for m in c["milestones"]:
            txt, state = _until(c["today"], m["date"], m["end"])
            out.append({"date": RO.date_text(m["date"]) + (f" – {RO.date_text(m['end'])}" if m["end"] else ""),
                        "name": m["name"], "source": m["source"], "status": m["status"], "until": txt,
                        "state": state, "page": m["page"]})
        return out

    milestones = Property("QVariantList", _get_milestones, notify=changed)

    def _get_day(self):
        d = self._data
        if not d or "error" in d or self._day is None:
            return []
        return [{"away": self._abbr(g["away"]), "home": self._abbr(g["home"]),
                 "score": (f"{g['ag']}-{g['hg']}{' SO' if g['so'] else ' OT' if g['ot'] else ''}" if g["played"] else ""),
                 "result": g["result"],
                 "played": g["played"], "stage": g["stage"],
                 "mine": self._club in (g["home"], g["away"])} for g in SC.league_day(self._save, self._day)]

    day = Property("QVariantList", _get_day, notify=changed)

    # ------------------------------------------------------------------ slots
    @Slot(str)
    def setClub(self, name):
        for i in range(32):
            if self._name(i) == name and i != self._club:
                self._club = i
                self._build()
                return

    @Slot()
    def mine(self):
        own, _ = RO.org(self._save)
        if own is not None and own != self._club:
            self._club = own
            self._build()

    @Slot(str)
    def setScope(self, scope):
        if scope in ("remaining", "all") and scope != self._scope:
            self._scope = scope
            self.changed.emit()

    @Slot(int)
    def stepDay(self, k):
        """League view: the previous (-1) / next (+1) game day; 0 = the first game day from today."""
        days = self._data.get("days") or []
        if not days:
            return
        if k == 0:
            today = self._data["cal"]["today"]
            self._day = next((x for x in days if x >= today), days[-1])
        else:
            i = days.index(self._day) if self._day in days else 0
            self._day = days[max(0, min(len(days) - 1, i + k))]
        self.changed.emit()

    @Slot(str)
    def openPage(self, page):
        if page:
            self.b.navigate.emit(page)
