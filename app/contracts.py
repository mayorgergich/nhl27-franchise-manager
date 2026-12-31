"""Contracts & cap screen backend (advice only: reads the loaded save, never writes).

ContractsBoard follows the main Backend like DraftBoard: on every slot load it builds the controlled club's cap sheet
(nhl27core.frontoffice.cap_sheet: exact payroll incl. retained salary and buyouts, the club's NHL + AHL contracts,
the committed charge per season against the projected cap). Any NHL club can be picked. Registered in QML as the
singleton `Contracts` (module Nhl27).
"""
from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from nhl27core import captools as CT
from nhl27core import frontoffice as fo

CLAUSE_SHORT = {1: "M-NTC", 3: "NTC", 4: "NMC"}
SORTS = {   # key -> (row value, descending first)
    "name": (lambda r: r["name"], False),
    "pos": (lambda r: r["pos"], False),
    "age": (lambda r: r["age"] if r["age"] is not None else 99, False),
    "league": (lambda r: r["league"], False),
    "hit": (lambda r: r["capHit"], True),
    "years": (lambda r: r["years"], True),
    "charge": (lambda r: (r["league"] == "NHL", r["charge"], r["capHit"]), True),
}


def money(v) -> str:
    """$9.500M / $900K, as the game writes it."""
    if v is None:
        return "–"
    sign = "-" if v < 0 else ""
    v = abs(v)
    return f"{sign}${v / 1e6:.3f}M" if v >= 1_000_000 else f"{sign}${v // 1000}K"


class ContractsBoard(QObject):
    changed = Signal()
    toolChanged = Signal()          # selection / tool only: the list model is not rebuilt

    def __init__(self, backend):
        super().__init__()
        self.b = backend
        self._save = None
        self._club = None
        self._sheet: dict = {}
        self._sort, self._desc = "charge", True
        self._sel = -1                  # selected player (rec) for the cap tools
        self._tool = "summary"          # summary | buyout | retain (no LTIR in NHL 27 franchise)
        self._retain = 50
        backend.teamsChanged.connect(self._on_save)          # emitted on every slot load

    def _on_save(self):
        s = self.b.save
        if s is None or s is self._save:
            return
        self._save = s
        t = s.controlled_team()
        self._club = t.row if t else 0
        self._build()

    def _clubs(self) -> list:
        s = self._save
        n = s.db.table("xLuM").cur_records if s else 0
        return [(i, s.teams[i]) for i in range(min(n, len(s.teams)))] if s else []

    def _build(self):
        self._sel = -1
        try:
            self._sheet = fo.cap_sheet(self._save, self._club) if self._save else {}
        except Exception as e:                               # noqa: BLE001 (shown on the page)
            self._sheet = {"error": f"{type(e).__name__}: {e}"}
        self.changed.emit()
        self.toolChanged.emit()

    @staticmethod
    def _cap_now(sh) -> dict:
        """Payroll and space as the game's cap screen shows them: in season the counted payroll (paid to date +
        the rest of the season at today's roster + retained + buyouts; to the dollar), offseason the
        full-season payroll."""
        pay, c = sh["payroll"], sh.get("counted")
        if c is None or pay["cap"] is None:
            return {"payLabel": "PAYROLL", "payroll": money(pay["total"]), "space": money(pay["space"]),
                    "spaceNeg": (pay["space"] or 0) < 0,
                    "parts": [{"label": "PLAYERS (NHL ROSTER)", "v": money(pay["roster"])},
                              {"label": "BURIED AHL CONTRACTS", "v": money(pay["buried"])},
                              {"label": "RETAINED SALARY", "v": money(pay["retained"])},
                              {"label": "BUYOUTS", "v": money(pay["buyouts"])}]}
        space = pay["cap"] - c["counted"]
        parts = [{"label": "PAID TO DATE", "v": money(c["todate"])},
                 {"label": f"REST OF SEASON · {c['days']} DAYS", "v": money(c["future"])},
                 {"label": "RETAINED SALARY", "v": money(c["retained"])},
                 {"label": "BUYOUTS", "v": money(c["buyouts"])}]
        if c["misc"]:
            parts.append({"label": "OTHER", "v": money(c["misc"])})
        return {"payLabel": "PAYROLL (CAP SCREEN)", "payroll": money(c["counted"]), "space": money(space),
                "spaceNeg": space < 0, "parts": parts}

    # ------------------------------------------------------------------ properties
    def _get_info(self):
        sh = self._sheet
        if not sh or "error" in sh:
            return {"ready": False, "error": sh.get("error", "")}
        pay, ro = sh["payroll"], sh["roster"]
        clubs = self._clubs()
        name = next((t.full_name for i, t in clubs if i == self._club), "")
        mine = self._save.controlled_team()
        return {
            "ready": True, "club": name.upper(), "mine": bool(mine and mine.row == self._club),
            "clubs": [t.full_name.upper() for _, t in clubs], "sort": self._sort, "desc": self._desc,
            "cap": money(pay["cap"]), "floor": money(pay["floor"]),
            **self._cap_now(sh),
            "roster": f"{ro['nhl']} NHL ({ro['skaters']} SKATERS, {ro['goalies']} G) · {ro['ahl']} AHL"
                      + (f" · {ro['rights']} UNSIGNED RIGHTS" if ro.get("rights") else ""),
            "seasons": [{"season": f"{x['season']}-{(x['season'] + 1) % 100:02d}", "cap": money(x["cap"]),
                         "committed": money(x["committed"]), "space": money(x["space"]),
                         "spaceNeg": (x["space"] or 0) < 0, "contracts": x["contracts"],
                         "projected": x["projected"]} for x in sh["seasons"]],
            "count": len(sh["players"]),
        }

    info = Property("QVariantMap", _get_info, notify=changed)

    def _get_rows(self):
        sh = self._sheet
        if not sh or "error" in sh:
            return []
        fn, _ = SORTS.get(self._sort, SORTS["charge"])
        rows = sorted(sh["players"], key=lambda r: r["name"])
        rows = sorted(rows, key=fn, reverse=self._desc)
        out = []
        for r in rows:
            now = [c for c in r["clauses"] if c["year"] == 0]
            later = [c for c in r["clauses"] if c["year"] > 0]
            clause = CLAUSE_SHORT.get(now[0]["type"], now[0]["name"]) if now else (
                f"{CLAUSE_SHORT.get(later[0]['type'], later[0]['name'])} FROM Y{later[0]['year'] + 1}" if later else "")
            rights = r["league"] == "RIGHTS"                 # unsigned: the club holds his rights
            out.append({"rec": r["rec"], "name": r["name"].upper(), "pos": r["pos"], "age": r["age"] or 0,
                        "league": "RIGHTS" if rights else r["league"],
                        "hit": (r["rights"] + " RIGHTS") if rights else money(r["capHit"]),
                        "years": r["years"], "clause": clause,
                        "charge": money(r["charge"]) if r["charge"] or r["league"] == "NHL" else "–",
                        "share": f"{r['share']:.1f} %" if r["share"] and r["charge"] else "",
                        "expiring": r["expiring"]})
        return out

    rows = Property("QVariantList", _get_rows, notify=changed)

    def _get_tool(self):
        """The cap-tool view for the selected player (the game's own rules, nhl27core.captools)."""
        s = self._save
        out = {"tool": self._tool, "retainPct": self._retain, "noLtir": CT.NO_LTIR.upper()}
        if s is None or self._tool == "summary":
            return out
        p = s.by_rec.get(self._sel) if self._sel >= 0 else None
        if p is None:
            out["empty"] = "PICK A PLAYER IN THE LIST"
            return out
        out.update(name=p.name.upper(), basis=CT.BASIS.upper())
        season = lambda y: f"{y}-{(y + 1) % 100:02d}"  # noqa: E731
        if self._tool == "buyout":
            b = CT.buyout(s, p, self._club)
            if not b["possible"]:
                out["empty"] = b["why"].upper()
                return out
            out["line"] = (f"AGE {b['age']} · {money(b['aav'])} × {b['years']} · {b['fraction']} OF HIS CAP HIT, "
                           f"{money(b['payment'])} A SEASON FOR {2 * b['years']} SEASONS = {money(b['total'])}")
            out["rows"] = [{"season": season(r["season"]), "before": money(r["before"]), "after": money(r["charge"]),
                            "saving": money(r["saving"]), "neg": r["saving"] < 0} for r in b["seasons"]]
            out["sum"] = (f"THIS SEASON: {money(b['saving'])} OF CAP SPACE FREED" if b["allowed"] else
                          "THE GAME WOULD REFUSE: " + "; ".join(b["refusals"]).upper())
            out["ok"] = b["allowed"]
        elif self._tool == "retain":
            r = CT.retention(s, p, self._retain, self._club)
            out["line"] = (f"WE KEEP {money(r['kept'])} ({r['pct']} %) A SEASON FOR {r['years']} SEASON"
                           f"{'S' if r['years'] != 1 else ''}; THE OTHER CLUB TAKES ON {money(r['theirs'])}")
            out["rows"] = [{"season": season(y), "before": money(r["aav"]), "after": money(r["kept"]),
                            "saving": money(r["aav"] - r["kept"]), "neg": False} for y in r["seasons"]]
            out["sum"] = (f"ALLOWED · RETAINED CONTRACTS THIS SEASON: {r['contractsUsed']} OF {r['contractsMax']}"
                          if r["allowed"] else "THE GAME WOULD REFUSE: " + "; ".join(r["refusals"]).upper())
            out["ok"] = r["allowed"]
        return out

    tool = Property("QVariantMap", _get_tool, notify=toolChanged)

    # ------------------------------------------------------------------ actions
    @Slot(str)
    def setClub(self, name):
        for i, t in self._clubs():
            if t.full_name.upper() == name.upper():
                self._club = i
                self._build()
                return

    @Slot(str)
    def sortBy(self, key):
        if key not in SORTS:
            return
        if key == self._sort:
            self._desc = not self._desc
        else:
            self._sort, self._desc = key, SORTS[key][1]
        self.changed.emit()

    @Slot(int)
    def select(self, rec):
        if rec != self._sel:
            self._sel = rec
            self.toolChanged.emit()

    @Slot(str)
    def setTool(self, name):
        if name in ("summary", "buyout", "retain") and name != self._tool:
            self._tool = name
            self.toolChanged.emit()

    @Slot(int)
    def setRetain(self, pct):
        self._retain = max(0, min(CT.RETAIN_MAX_PCT, int(pct)))
        self.toolChanged.emit()

    @Slot(int)
    def openPlayer(self, rec):
        self.b.showPlayer(rec)
