"""League rules backend (rule builder; writes only through pending changes).

RulesBoard runs one rule over the loaded save: a scope (league / club / my organisation, position group, age and
overall ranges) and an action (SET the overall to X, RAISE it by N, CAP it at X, FLOOR it at X). Each player in scope
is solved with nhl27core.projection.solve_target (the overall formula is exact for verified types; the biggest
levers for his type move first, spread with diminishing returns) from his current ratings incl. pending edits. The
preview runs in a worker thread; ADD puts every rating change into the pending changes as ordinary keep-progress
rating edits (the write path proven in-game), so Review / Apply / revert work as for hand edits.
"After each season" runs are not built: whether an edited target survives the July 1 rollover is still open. Registered in
QML as the singleton `Rules`."""
from __future__ import annotations

import threading

from PySide6.QtCore import Property, QObject, Signal, Slot

from nhl27core import projection as PJ
from nhl27core import ratings as R
from nhl27core import roster as RO

ACTIONS = {"set": "SET OVERALL TO", "raise": "RAISE OVERALL BY", "cap": "CAP OVERALL AT", "floor": "FLOOR OVERALL AT"}
SCOPES = ["NHL", "AHL", "NHL + AHL", "MY ORGANISATION"]
GROUPS = ["ALL", "F", "D", "G"]
PRESETS = [
    {"name": "CAP EVERY PLAYER AT 95", "scope": "NHL + AHL", "group": "ALL", "action": "cap", "value": 95},
    {"name": "MY ORGANISATION: FLOOR AT 70", "scope": "MY ORGANISATION", "group": "ALL", "action": "floor", "value": 70},
    {"name": "MY PROSPECTS 22 AND UNDER: +3", "scope": "MY ORGANISATION", "group": "ALL", "action": "raise", "value": 3,
     "ageMax": 22},
    {"name": "AHL: CAP AT 80", "scope": "AHL", "group": "ALL", "action": "cap", "value": 80},
]
LIMIT = 2000


def _group(p) -> str:
    return "G" if p.kind == "goalie" else ("D" if p.pos == "D" else "F")


class RulesBoard(QObject):
    changed = Signal()
    _ready = Signal(object)

    def __init__(self, backend):
        super().__init__()
        self.b = backend
        self._save = None
        self._rule = {"scope": "MY ORGANISATION", "club": "", "group": "ALL", "action": "set", "value": 80,
                      "ageMin": 16, "ageMax": 45, "ovrMin": 0, "ovrMax": 99}
        self._state = "idle"            # idle | working | ready | error
        self._rows: list = []
        self._skipped = 0
        self._gen = 0
        self._error = ""
        self._ready.connect(self._on_ready)
        backend.teamsChanged.connect(self._on_save)          # emitted on every slot load (and after edits)

    def _on_save(self):
        s = self.b.save
        if s is None or s is self._save:
            return
        self._save, self._rows, self._state = s, [], "idle"
        self.changed.emit()

    # ------------------------------------------------------------------ scope
    def _in_scope(self, p, own, aff) -> bool:
        r, s = self._rule, self._save
        if p.team_row is None:
            return False
        t = s.teams[p.team_row]
        sc = r["scope"]
        if sc == "MY ORGANISATION":
            if p.team_row not in (own, aff):
                return False
        elif sc == "NHL" and t.league != "NHL" or sc == "AHL" and t.league != "AHL" or \
                sc == "NHL + AHL" and t.league not in ("NHL", "AHL"):
            return False
        if r["club"] and t.name != r["club"]:
            return False
        if r["group"] != "ALL" and _group(p) != r["group"]:
            return False
        age = p.age(s.date)
        if age is not None and not r["ageMin"] <= age <= r["ageMax"]:
            return False
        return True

    def _target(self, cur: int) -> int | None:
        a, v = self._rule["action"], int(self._rule["value"])
        t = {"set": v, "raise": cur + v, "cap": min(cur, v), "floor": max(cur, v)}[a]
        t = max(0, min(99, t))
        return None if t == cur else t

    # ------------------------------------------------------------------ preview (worker)
    @Slot()
    def preview(self):
        s = self._save
        if s is None:
            return
        b = self.b
        own, aff = RO.org(s)
        work = []
        skipped = 0
        for p in s.players:
            if p.rec not in b.rows or not self._in_scope(p, own, aff):
                continue
            cur = b.eff_c[p.rec]["FLFh"]
            if not self._rule["ovrMin"] <= cur <= self._rule["ovrMax"]:
                continue
            tgt = self._target(cur)
            if tgt is None:
                continue
            if b.problem.get(p.rec) or not (p.kind == "goalie" or p.ptype in R.PARAMS):
                skipped += 1
                continue
            work.append((p, dict(b.effective(p.rec)), cur, tgt))
            if len(work) >= LIMIT:
                break
        self._gen += 1
        gen = self._gen
        self._state, self._rows, self._skipped = "working", [], skipped
        self.changed.emit()

        def run():
            try:
                rows = []
                for p, eff, cur, tgt in work:
                    sol = PJ.solve_target(p.kind, p.ptype, eff, tgt)
                    rows.append({"rec": p.rec, "cur": cur, "tgt": tgt, "after": sol["overall"], "reached": sol["reached"],
                                 "changes": sol["changes"], "exact": R.type_exact(p.kind, p.ptype)})
                out = {"gen": gen, "save": s, "rows": rows}
            except Exception as e:                       # noqa: BLE001 (shown on the page)
                out = {"gen": gen, "save": s, "error": f"{type(e).__name__}: {e}"}
            self._ready.emit(out)
        threading.Thread(target=run, daemon=True).start()

    @Slot(object)
    def _on_ready(self, out):
        if out["gen"] != self._gen or out["save"] is not self._save:
            return
        if "error" in out:
            self._state, self._error = "error", out["error"]
        else:
            self._state, self._rows = "ready", out["rows"]
        self.changed.emit()

    # ------------------------------------------------------------------ properties
    def _get_info(self):
        s, r = self._save, self._rule
        if s is None:
            return {"ready": False}
        clubs = [""] + sorted({t.name for t in s.teams if t.league in ("NHL", "AHL")})
        rows = self._rows
        moved = [x for x in rows if x["changes"]]
        return {"ready": True, "state": self._state, "error": self._error,
                "scope": r["scope"], "scopes": SCOPES, "club": r["club"] or "ALL CLUBS",
                "clubs": ["ALL CLUBS"] + clubs[1:], "group": r["group"], "groups": GROUPS,
                "action": r["action"], "actionText": ACTIONS[r["action"]], "actions": list(ACTIONS.values()),
                "value": int(r["value"]), "ageMin": r["ageMin"], "ageMax": r["ageMax"],
                "ovrMin": r["ovrMin"], "ovrMax": r["ovrMax"],
                "presets": [x["name"] for x in PRESETS],
                "count": len(moved), "skipped": self._skipped,
                "missed": sum(1 for x in rows if not x["reached"]),
                "ratings": sum(len(x["changes"]) for x in moved),
                "limit": len(rows) >= LIMIT}

    info = Property("QVariantMap", _get_info, notify=changed)

    def _get_rows(self):
        s = self._save
        out = []
        for x in sorted(self._rows, key=lambda x: (-abs(x["after"] - x["cur"]), x["rec"])):
            if not x["changes"]:
                continue
            p = s.by_rec[x["rec"]]
            t = s.teams[p.team_row] if p.team_row is not None else None
            top = list(x["changes"].items())[:3]
            out.append({"rec": x["rec"], "name": p.name.upper(), "club": t.abbr if t else "", "pos": p.pos,
                        "age": p.age(s.date) or 0, "cur": x["cur"], "after": x["after"], "reached": x["reached"],
                        "exact": x["exact"], "n": len(x["changes"]),
                        "top": "  ".join(f"{R.label(p.kind, k).upper()} {a}→{b2}" for k, (a, b2) in top)})
        return out

    rows = Property("QVariantList", _get_rows, notify=changed)

    # ------------------------------------------------------------------ slots
    def _set(self, **kw):
        self._rule.update(kw)
        self._rows, self._state = [], "idle"
        self.changed.emit()

    @Slot(str)
    def setScope(self, v):
        if v in SCOPES:
            self._set(scope=v, club="")

    @Slot(str)
    def setClub(self, v):
        self._set(club="" if v == "ALL CLUBS" else v)

    @Slot(str)
    def setGroup(self, v):
        if v in GROUPS:
            self._set(group=v)

    @Slot(str)
    def setAction(self, text):
        key = next((k for k, t in ACTIONS.items() if t == text or k == text), None)
        if key:
            self._set(action=key, value=3 if key == "raise" else (80 if self._rule["action"] == "raise" else self._rule["value"]))

    @Slot(int)
    def bumpValue(self, d):
        lo, hi = (-20, 20) if self._rule["action"] == "raise" else (40, 99)
        self._set(value=max(lo, min(hi, int(self._rule["value"]) + d)))

    @Slot(str, int)
    def bumpRange(self, key, d):
        lo, hi = (16, 45) if key.startswith("age") else (0, 99)
        if key in ("ageMin", "ageMax", "ovrMin", "ovrMax"):
            v = max(lo, min(hi, int(self._rule[key]) + d))
            mn, mx = ("ageMin", "ageMax") if key.startswith("age") else ("ovrMin", "ovrMax")
            if key == mn:
                v = min(v, self._rule[mx])
            else:
                v = max(v, self._rule[mn])
            self._set(**{key: v})

    @Slot(str)
    def usePreset(self, name):
        pr = next((x for x in PRESETS if x["name"] == name), None)
        if pr:
            self._set(scope=pr["scope"], club="", group=pr["group"], action=pr["action"], value=pr["value"],
                      ageMin=pr.get("ageMin", 16), ageMax=pr.get("ageMax", 45), ovrMin=0, ovrMax=99)
            self.preview()

    @Slot()
    def addToPending(self):
        """Every previewed rating change into the pending changes (keep-progress edits; Review / Apply as usual)."""
        if self._state != "ready" or not self._rows:
            return
        changes = [(x["rec"], code, new) for x in self._rows for code, (_, new) in x["changes"].items()]
        n = self.b.add_rating_changes(changes, "rule")
        self._rows, self._state = [], "idle"
        self.changed.emit()
        if n:
            self.b.toast.emit(f"rule: {n} rating change(s) added to pending changes", "ok")
