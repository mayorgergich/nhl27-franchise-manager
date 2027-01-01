"""Awards screen backend (advice only, never writes).

AwardsBoard follows the main Backend like the other boards: on every slot load it computes the live award races
(nhl27core.awards.races, the game's formulas, VERIFIED 13/13 against the stored winners)
and reads the stored winners (TDB IALy). Calder needs the rookie flag, which the game
clears at the June rollover, so it can be empty in the offseason. Registered in QML as the singleton `Awards`."""
from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from nhl27core import awards as AW

TITLES = {"art_ross": "ART ROSS TROPHY", "rocket_richard": "ROCKET RICHARD TROPHY", "hart": "HART TROPHY",
          "ted_lindsay": "TED LINDSAY AWARD", "norris": "NORRIS TROPHY", "lady_byng": "LADY BYNG TROPHY",
          "calder": "CALDER TROPHY", "vezina": "VEZINA TROPHY", "selke": "SELKE TROPHY",
          "masterton": "MASTERTON TROPHY", "conn_smythe": "CONN SMYTHE TROPHY", "jennings": "JENNINGS TROPHY",
          "presidents": "PRESIDENTS' TROPHY", "jack_adams": "JACK ADAMS AWARD",
          "ahl_points": "AHL POINTS", "ahl_mvp": "AHL MVP", "ahl_goals": "AHL GOALS", "ahl_rookie": "AHL ROOKIE",
          "ahl_defenseman": "AHL DEFENSEMAN", "ahl_goalie": "AHL GOALIE", "ahl_playoff_mvp": "AHL PLAYOFF MVP",
          "ahl_sportsmanship": "AHL SPORTSMANSHIP", "ahl_masterton": "AHL MASTERTON",
          "ahl_goaltending": "AHL GOALTENDING"}
TERMS = {"points": "PTS", "goals": "G", "assists": "A", "plus_minus": "+/-", "gp": "GP", "gaa": "GAA", "sv": "SV%",
         "wins": "W", "w": "W", "row": "ROW", "age": "AGE", "club_ga": "CLUB GA", "pim": "PIM", "shots_against": "SA",
         "ga": "GA", "factor": "GP FACTOR"}


def _terms(t: dict) -> str:
    out = []
    for k, v in (t or {}).items():
        if k == "sv" and isinstance(v, float):
            v = f"{v:.3f}".lstrip("0")
        elif isinstance(v, float):
            v = f"{v:g}"
        elif k == "plus_minus" and isinstance(v, int) and v > 0:
            v = f"+{v}"
        out.append(f"{TERMS.get(k, k.replace('_', ' ').upper())} {v}")
    return "  ·  ".join(out)


def _score(v, award="") -> str:
    if award == "jennings" and isinstance(v, (int, float)):  # goals against: the formula counts them as minus
        v = abs(v)
    return f"{v:g}" if isinstance(v, float) else str(v)


def season_label(year: int) -> str:
    """IALy year 0 = 2026-27 (the game's first season)."""
    return f"{2026 + year}-{(2027 + year) % 100:02d}"


class AwardsBoard(QObject):
    changed = Signal()

    def __init__(self, backend):
        super().__init__()
        self.b = backend
        self._save = None
        self._data: dict = {}
        self._tab = "races"               # races | winners
        self._award = "hart"
        backend.teamsChanged.connect(self._on_save)          # emitted on every slot load

    def _on_save(self):
        s = self.b.save
        if s is None or s is self._save:
            return
        self._save = s
        self._build()

    def _build(self):
        s = self._save
        d = {"mine": "", "races": {}, "racesError": "", "winners": []}
        try:
            ct = s.controlled_team()
            d["mine"] = ct.abbr if ct is not None else ""
        except Exception:                                    # noqa: BLE001
            pass
        try:
            d["races"] = AW.races(s, top=10)
        except Exception as e:                               # noqa: BLE001 (pre-season: no stats yet)
            d["racesError"] = str(e).upper() if isinstance(e, ValueError) else f"{type(e).__name__}: {e}"
        try:
            d["winners"] = AW.winners(s)
        except Exception:                                    # noqa: BLE001
            d["winners"] = []
        d["won"] = self._won(d) if d["races"] else {}
        if bool(d["won"]) != bool(self._data.get("won")):    # the season was decided, or another franchise
            self._tab = "winners" if d["won"] else "races"
        self._data = d
        self.changed.emit()

    def _won(self, d) -> dict:
        """award -> its winners, once the season of these stats is decided (the game hands the awards out in June)."""
        day = self._save.date
        season = None if day is None else day.year - 2026 - (day.month < 9)
        out: dict = {}
        for w in d["winners"]:
            if w.get("award") and w.get("player") and w.get("year", 0) == season:
                out.setdefault(w["award"], []).append(w["player"])
        return out

    # ------------------------------------------------------------------ properties
    def _get_info(self):
        d = self._data
        if not d:
            return {"ready": False}
        races = d["races"]
        rows = []
        for key in AW.AWARDS:
            lst = races.get(key) or []
            lead = lst[0] if lst else None
            won = d["won"].get(key) if key != "presidents" else None
            if won and (not lead or lead["name"] not in won):       # the Calder after the rollover: the rookie flags are gone
                lst = [{"name": won[0], "club": "", "score": None}]
                lead = lst[0]
            gap = (lead["score"] - lst[1]["score"]) if len(lst) > 1 and isinstance(lead["score"], (int, float)) else None
            rows.append({"key": key, "title": TITLES.get(key, key.upper()),
                         "leader": (lead["name"] or "").upper() if lead else "–", "club": lead["club"] if lead else "",
                         "score": _score(lead["score"], key) if lead and lead["score"] is not None else "", "gap": _score(round(gap, 2)) if gap is not None else "",
                         "mine": bool(lead) and lead.get("club") == d["mine"], "sel": key == self._award,
                         "empty": not lst})
        wins = []
        for w in sorted(d["winners"], key=lambda x: (-x.get("year", 0), x.get("league", 0), x.get("awardid", 0))):
            if not w.get("award"):
                continue
            wins.append({"season": season_label(w.get("year", 0)), "title": TITLES.get(w["award"], w["award"].upper()),
                         "winner": (w.get("player") or "").upper(), "ahl": w["award"].startswith("ahl_"),
                         "coach": w["award"] == "jack_adams"})
        return {"ready": True, "tab": self._tab, "rows": rows, "error": d["racesError"], "mine": d["mine"],
                "winners": wins, "nWinners": len(wins), "decided": bool(d["won"])}

    info = Property("QVariantMap", _get_info, notify=changed)

    def _get_race(self):
        d = self._data
        if not d:
            return {}
        lst = (d["races"] or {}).get(self._award) or []
        won = d["won"].get(self._award) if self._award != "presidents" else None
        gone = bool(won) and (not lst or lst[0]["name"] not in won)
        if gone:
            lst = []
        return {"key": self._award, "title": TITLES.get(self._award, self._award.upper()),
                "rows": [{"rank": i + 1, "name": (x["name"] or "").upper(), "pos": x.get("pos") or "", "club": x.get("club") or "",
                          "score": _score(x["score"], self._award), "terms": _terms(x.get("terms")), "mine": x.get("club") == d["mine"]}
                         for i, x in enumerate(lst)],
                "note": "WON BY " + won[0].upper() if gone else "NO ROOKIE FLAGS AFTER THE JUNE ROLLOVER" if self._award == "calder" and not lst
                        else "PLAYOFFS ONLY" if self._award == "conn_smythe" and not lst else ""}

    race = Property("QVariantMap", _get_race, notify=changed)

    @Slot(str)
    def setAward(self, key):
        if key in AW.AWARDS and key != self._award:
            self._award = key
            self.changed.emit()

    @Slot(str)
    def setTab(self, tab):
        if tab in ("races", "winners") and tab != self._tab:
            self._tab = tab
            self.changed.emit()
