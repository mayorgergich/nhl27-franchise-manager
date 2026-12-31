"""Owner mode & finances screen backend (advice only, never writes).

OwnerBoard follows the main Backend like the other boards: on every slot load it reads the controlled club's owner side
(nhl27core.owner): the owner goals with the actual now
and the grade they would get today, the job score and the season-books preview (cash needed for +N), the finances
(cash = profit so far), the fans, the price map against the defaults, the amenities and relocation. Every value carries
a status: VERIFIED / CODE / ESTIMATE (shown as a leading "≈").
Registered in QML as the singleton `Owner`."""
from __future__ import annotations

import datetime
import re

from PySide6.QtCore import Property, QObject, Signal, Slot

from nhl27core import frontoffice as FO
from nhl27core import owner as OW

MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUNE", "JULY", "AUG", "SEPT", "OCT", "NOV", "DEC"]
STATE = {"met": ("MET", "#3DDC5A"), "missed": ("MISSED", "#FF5A5A"), "pending": ("PENDING", "#FFB547")}


def _v(x):
    return x.get("v") if isinstance(x, dict) else x


def _est(x) -> bool:
    return isinstance(x, dict) and x.get("s") == "ESTIMATE"


def money(v, est=False) -> str:
    if v is None:
        return "–"
    a = abs(v)
    t = f"${a / 1e6:.1f}M" if a >= 1e6 else f"${a / 1e3:.0f}K" if a >= 1e3 else f"${a}"
    return ("≈" if est else "") + ("-" if v < 0 else "") + t


def day(iso) -> str:
    try:
        d = datetime.date.fromisoformat(str(iso))
    except ValueError:
        return str(iso or "").upper()
    return f"{MONTHS[d.month - 1]} {d.day}, {d.year}"


def item_name(family: str, item: str) -> str:
    """'FountainPop' -> 'FOUNTAIN POP', 'SmStarJersey2' -> 'SM STAR JERSEY 2', '_Default' -> '<FAMILY> · DEFAULT'."""
    if item.startswith("_"):
        return f"{family.upper()} · {item.strip('_').upper()}"
    return re.sub(r"(?<=[a-z])(?=[A-Z0-9])|(?<=[0-9])(?=[A-Z])", " ", item).upper()


def _num(x, suffix="") -> str:
    v = _v(x)
    if v is None:
        return "–"
    return ("≈" if _est(x) else "") + f"{v}{suffix}"


class OwnerBoard(QObject):
    changed = Signal()

    def __init__(self, backend):
        super().__init__()
        self.b = backend
        self._save = None
        self._data: dict = {}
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
            ct = s.controlled_team()
            if ct is None or ct.row >= 32:
                self._data = {"error": "NO CONTROLLED NHL CLUB IN THIS SAVE"}
            else:
                ls = FO.league_salary(s) or {}
                self._data = {"o": OW.owner(s, cap=ls.get("cap")), "club": ct.full_name.upper()}
        except Exception as e:                               # noqa: BLE001 (shown on the page)
            self._data = {"error": f"{type(e).__name__}: {e}"}
        self.changed.emit()

    # ------------------------------------------------------------------ properties
    def _get_info(self):
        d = self._data
        if not d or "error" in d:
            return {"ready": False, "error": d.get("error", "")}
        o = d["o"]
        st = o.get("settings", {})
        tags = [("OWNER MODE", "owner_mode"), ("GM FIRING", "owner_evaluation"), ("AUTO FINANCES", "auto_finances"),
                ("AUTO OWNER", "auto_owner"), ("AUTO ARENA", "auto_arena_maintenance"), ("AUTO STAFF", "auto_staff")]
        settings = [{"text": f"{n} {'ON' if _v(st.get(k)) else 'OFF'}", "on": bool(_v(st.get(k)))} for n, k in tags
                    if k in st]
        g = o.get("goals", {})
        goals = []
        for x in g.get("goals", []):
            stt, col = STATE.get(x.get("state"), (str(x.get("state", "")).upper(), "#B9B9C0"))
            act = x.get("actual")
            if act is None and x.get("actual_at_grading") is not None:
                act = x["actual_at_grading"]
            grade = x.get("grade_today")
            goals.append({"name": str(x.get("kind_name", x.get("name", ""))).upper(), "code": x.get("name", ""),
                          "target": x.get("target"), "deadline": day(x.get("deadline")), "state": stt, "color": col,
                          "actual": "–" if act is None else (" / ".join(map(str, act)) if isinstance(act, list) else str(act)),
                          "actualEst": x.get("actual_status") == "ESTIMATE",
                          "grade": "–" if grade is None else (f"+{grade}" if grade > 0 else str(grade)),
                          "gradeEst": x.get("grade_status") not in (None, "VERIFIED"),
                          "range": x.get("job_range") or [], "reward": money(x.get("cash_reward"))})
        j = o.get("job_score", {})
        bk = j.get("books", {})
        need = [{"n": f"+{r['n']}", "cash": money(r["cash"]), "pct": f"{r['cash_pct']} %", "score": r["new_score"]}
                for r in (_v(j.get("cash_needed_for_term")) or [])]
        f = o.get("finances", {})

        def row(label, x, kind="money"):
            if isinstance(x, dict) and "v" in x:
                val = money(_v(x), _est(x)) if kind == "money" else _num(x, " %" if kind == "pct" else "")
            else:
                val = "–"
            return {"label": label, "value": val}
        fin = [row("PROFIT SO FAR", f.get("cash")), row("REVENUE", f.get("revenue")),
               row("SEASON TICKETS (GROSS)", f.get("season_ticket_gross")), row("SEASON TICKETS (NET)", f.get("season_ticket_net")),
               row("LAST SEASON'S REVENUE", f.get("last_season_revenue")), row("PAYROLL SO FAR", f.get("payroll_accrual")),
               row("PROJECTED PROFIT", f.get("projected_profit")), row("PROFIT TARGET", f.get("profit_target")),
               row("CASH % OF TARGET", f.get("cash_pct"), "pct")]
        budgets = []
        for label, k, a, b in (("STAFF / OPS (A)", "budget_A", "left", "spent"), ("ARENA (B)", "budget_B_arena", "left", "spent"),
                               ("AVAILABLE (C)", "budget_C_available", "funds", "spent")):
            x = f.get(k) or {}
            budgets.append({"label": label, "left": money(_v(x.get(a)), _est(x.get(a))), "spent": money(_v(x.get(b)), _est(x.get(b)))})
        fa = o.get("fans", {})
        fans = [{"label": "LOCAL POPULARITY", "value": _num(fa.get("local_popularity"), " / 1000")},
                {"label": "NATIONAL POPULARITY", "value": _num(fa.get("national_popularity"), " / 1000")},
                {"label": "PRESTIGE", "value": _num(fa.get("prestige"), " / 1000")},
                {"label": "FAN HAPPINESS", "value": _num(fa.get("fan_happiness"), " / 100")
                 + (f"  ·  LEVEL {_v(fa.get('fan_happiness_level'))}" if fa.get("fan_happiness_level") else "")},
                {"label": "SELL-OUT STREAK", "value": _num(fa.get("sellout_streak"))}]
        pr = o.get("prices", {})
        items = [{"family": str(x.get("family", "")).upper(), "item": item_name(str(x.get("family", "")), str(x.get("item", ""))),
                  "saved": f"${x['saved']:.2f}" if isinstance(x.get("saved"), (int, float)) else "–",
                  "default": f"${x['default']:.2f}" if isinstance(x.get("default"), (int, float)) else "–",
                  "index": x.get("price_index"), "band": (f"${x['band_low']:.2f}–{x['band_high']:.2f}"
                                                         if x.get("band_low") is not None else "–"),
                  "inBand": x.get("in_band") is not False} for x in pr.get("items", [])]
        am = o.get("amenities", {})
        facs = []
        for x in am.get("facilities", []):
            nx = x.get("next") or {}
            rng = nx.get("build_cost_range") or []
            facs.append({"name": str(x.get("name", "")).upper(), "kind": str(x.get("kind", "")).upper(),
                         "level": x.get("level"), "condition": x.get("condition"),
                         "next": f"L{nx['level']} · {rng[0]}–{rng[1]}" if nx.get("level") and len(rng) == 2 else "–"})
        rl = o.get("relocation", {})
        return {"ready": True, "club": d["club"], "date": day((o.get("save") or {}).get("date")),
                "ownerOn": bool(_v(o.get("owner_mode_on"))) if "owner_mode_on" in o else bool(_v(st.get("owner_mode"))),
                "settings": settings, "goals": goals, "nGoals": len(goals),
                "job": _num(j.get("now")), "trust": _num(j.get("trust")), "booksNote": str(j.get("note") or "").upper(),
                "books": [{"label": "PROFIT TARGET", "value": money(_v(bk.get("profit_target")))},
                          {"label": "CASH", "value": money(_v(bk.get("cash")))},
                          {"label": "CASH % OF TARGET", "value": _num(bk.get("cash_pct"), " %")},
                          {"label": "BOOKS TERM", "value": _num(bk.get("term"))},
                          {"label": "SCORE AFTER THE BOOKS", "value": _num(bk.get("new_score"))},
                          {"label": "BUDGET BONUS", "value": _num(bk.get("budget_bonus_pct"), " %")}],
                "need": need, "finances": fin, "budgets": budgets, "fans": fans,
                "autoFinances": bool(_v(pr.get("auto_finances"))), "pricesNote": str(pr.get("note") or "").upper(),
                "prices": items, "nPrices": len(items), "facilities": facs,
                "amenitiesNote": str(am.get("note") or "").upper(),
                "relocated": bool(_v(rl.get("relocated"))), "leaseYears": _num(rl.get("lease_years"))}

    info = Property("QVariantMap", _get_info, notify=changed)

    @Slot()
    def reload(self):
        self._build()
