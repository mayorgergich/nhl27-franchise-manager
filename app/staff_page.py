"""Staff screen backend (advice only, never writes).

StaffBoard follows the main Backend like the other boards: on every slot load it reads the controlled club's coaches and
its AHL affiliate's (nhl27core.staff):
each coach's six attribute levels with the XP to the next level, vacancies, the end-of-playoffs XP forecast (the staff
score's four ranked team stats + the playoff case), each coach's year-end potential nudges on young players (and
veterans), the free-agent coach pool, the hot-seat keep chance and the tuned-out limits. Registered in QML as the singleton
`Staff`."""
from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from nhl27core import frontoffice as FO
from nhl27core import roster as RO
from nhl27core import staff as ST

ATTR_SHORT = {"Offense": "OFF", "Defense": "DEF", "PowerPlay": "PP", "PenaltyKill": "PK", "Teaching": "TCH",
              "Influence": "INF"}
ROLE_SHORT = {"head coach": "HEAD", "assistant 1": "ASST 1", "assistant 2": "ASST 2", "goalie coach": "GOALIE"}
STAT_NAMES = {"gf": "GOALS FOR", "ga": "GOALS AGAINST", "ppgf": "PP GOALS FOR", "ppga": "PP GOALS AGAINST"}
CASES = [("missed", "MISSED PLAYOFFS"), ("first_round_exit", "ROUND 1 EXIT"), ("champion", "STANLEY CUP")]
CAT = {"F": "F", "D": "D", "G": "G", "forwards": "F", "defense": "D", "goalies": "G"}


def _signed(v) -> str:
    return f"+{v}" if v > 0 else str(v)


def _group(pos: str) -> str:
    return "G" if pos == "G" else "D" if pos == "D" else "F"


class StaffBoard(QObject):
    changed = Signal()

    def __init__(self, backend):
        super().__init__()
        self.b = backend
        self._save = None
        self._data: dict = {}
        self._scope = "club"              # club | aff
        self._tab = "staff"               # staff | market
        self._sel = 0                     # coach index in the scope
        backend.teamsChanged.connect(self._on_save)          # emitted on every slot load

    def _on_save(self):
        s = self.b.save
        if s is None or s is self._save:
            return
        self._save = s
        self._build()

    def _build(self):
        s = self._save
        try:
            club, aff = RO.org(s)
            if club is None or club >= 32 or club >= len(s.teams):
                self._data = {"error": "NO CONTROLLED NHL CLUB IN THIS SAVE"}
            else:
                code = s.teams[club].abbr if hasattr(s.teams[club], "abbr") else None
                st = ST.staff(s)
                cd = ST.coach_dev(s)
                mine = next((c for c in st["clubs"] if c["groups"] and c["groups"][0]["team"] == club), None)
                dev = next((c for c in cd["clubs"] if c["groups"] and c["groups"][0]["team"] == club), None)
                if mine is None:
                    self._data = {"error": "NO STAFF RECORDS FOR YOUR CLUB"}
                else:
                    self._data = {"club": club, "aff": aff, "st": st, "cd": cd, "mine": mine, "dev": dev,
                                  "code": code}
        except Exception as e:                               # noqa: BLE001 (shown on the page)
            self._data = {"error": f"{type(e).__name__}: {e}"}
        self._sel = 0
        self.changed.emit()

    # ------------------------------------------------------------------ helpers
    def _groups(self):
        d = self._data
        g = d["mine"]["groups"]
        return g[0], (g[1] if len(g) > 1 else None)

    def _dev_group(self, code: str):
        d = self._data.get("dev")
        return next((g for g in (d or {}).get("groups", []) if g["code"] == code), None)

    def _coach_rows(self, grp) -> list[dict]:
        if grp is None:
            return []
        dev = self._dev_group(grp["code"])
        by_name = {c["name"]: c for c in (dev or {}).get("coaches", [])}
        rows = []
        for i, c in enumerate(grp["coaches"]):
            lv = []
            for x in c["levels"]:
                nxt = x["to_next"]
                lv.append({"attr": ATTR_SHORT.get(x["attr"], x["attr"][:3].upper()), "name": x["attr"].upper(),
                           "level": x["level"], "xp": x["xp"], "toNext": nxt if nxt is not None else 0,
                           "max": nxt is None, "pct": 100 if nxt is None else max(0, min(100, 100 - nxt // 10))})
            dv = by_name.get(c["name"], {})
            n_up = sum(1 for p in dv.get("prospects", []) if p.get("raise_pct", 0) > 0)
            n_dn = sum(1 for p in dv.get("prospects", []) + dv.get("veterans", []) if p.get("drop_pct", 0) > 0)
            rows.append({"i": i, "name": c["name"].upper(), "role": ROLE_SHORT.get(c["role"], c["role"].upper()),
                         "levels": lv, "cat": (dv.get("category_name") or "").upper(), "up": n_up, "down": n_dn,
                         "sel": i == self._sel})
        return rows

    # ------------------------------------------------------------------ properties
    def _get_info(self):
        d = self._data
        if not d or "error" in d:
            return {"ready": False, "error": d.get("error", "")}
        s = self._save
        club_g, aff_g = self._groups()
        grp = aff_g if self._scope == "aff" and aff_g else club_g
        fc = grp.get("forecast") or {}
        stats = [{"name": STAT_NAMES[k], "value": v[0], "rank": v[1], "term": _signed(v[2])}
                 for k, v in (fc.get("stats") or {}).items()]
        cases = []
        for key, name in CASES:
            c = (fc.get("cases") or {}).get(key)
            if not c:
                continue
            names = [ROLE_SHORT.get(x["role"], x["role"].upper()) for x in grp["coaches"]]
            rows = [{"who": names[i] if i < len(names) else str(i + 1),
                     "deltas": [_signed(x) for x in r]} for i, r in enumerate(c["deltas"])]
            cases.append({"name": name, "score": c["S"], "rows": rows, "unverified": key == "champion"})
        fas = [{"name": f["name"].upper(), "role": ROLE_SHORT.get(f["role"], f["role"].upper()),
                "levels": f["levels"]} for f in d["st"].get("free_agents", [])]
        tuned = [{"who": k.split(" ")[0].replace("personality_", "PERSONALITY "), "by": v}
                 for k, v in d["st"].get("tuned_out_thresholds", {}).items()]
        return {"ready": True, "scope": self._scope, "tab": self._tab, "club": s.teams[d["club"]].full_name.upper(),
                "abbr": club_g["code"], "affAbbr": aff_g["code"] if aff_g else "", "date": str(s.date or "").upper(),
                "vacancies": grp["vacancies"], "coaches": self._coach_rows(grp), "rankTerms": fc.get("rank_terms"),
                "points": fc.get("points"), "stats": stats, "cases": cases, "hasForecast": bool(fc),
                "freeAgents": fas, "nFree": len(fas), "hotSeat": [{"score": a, "keep": b} for a, b in
                                                                d["st"].get("hot_seat_keep_chance", [])],
                "tuned": tuned, "when": d["cd"].get("when", ""), "asof": d["cd"].get("asof", "")}

    info = Property("QVariantMap", _get_info, notify=changed)

    def _get_sel(self):
        d = self._data
        if not d or "error" in d:
            return {}
        club_g, aff_g = self._groups()
        grp = aff_g if self._scope == "aff" and aff_g else club_g
        if not grp or not grp["coaches"]:
            return {}
        c = grp["coaches"][min(self._sel, len(grp["coaches"]) - 1)]
        dv = next((x for x in (self._dev_group(grp["code"]) or {}).get("coaches", []) if x["name"] == c["name"]), {})

        def row(p, vet=False):
            g = _group(p.get("pos", "F"))
            return {"name": p["name"].upper(), "age": p.get("age", ""), "pos": p.get("pos", ""),
                    "label": FO.tier_text(p.get("tier", 0), g).upper(), "sure": FO.acc_text(p.get("conf", 0)).upper(),
                    "up": p.get("raise_pct", 0), "upSteps": p.get("raise_steps", 0),
                    "down": p.get("drop_pct", 0), "downSteps": p.get("drop_steps", 0), "vet": vet}
        rows = [row(p) for p in dv.get("prospects", [])] + [row(p, True) for p in dv.get("veterans", [])]
        rows.sort(key=lambda r: -(r["up"] + r["down"]))
        return {"name": c["name"].upper(), "role": ROLE_SHORT.get(c["role"], c["role"].upper()),
                "teaching": dv.get("teaching_level", ""), "cat": (dv.get("category_name") or "").upper(),
                "effect": (dv.get("effect") or "").upper(), "rows": rows,
                "anyChance": any(r["up"] or r["down"] for r in rows)}

    sel = Property("QVariantMap", _get_sel, notify=changed)

    # ------------------------------------------------------------------ slots
    @Slot(str)
    def setScope(self, scope):
        if scope in ("club", "aff") and scope != self._scope:
            self._scope, self._sel = scope, 0
            self.changed.emit()

    @Slot(str)
    def setTab(self, tab):
        if tab in ("staff", "market") and tab != self._tab:
            self._tab = tab
            self.changed.emit()

    @Slot(int)
    def select(self, i):
        self._sel = max(0, int(i))
        self.changed.emit()
