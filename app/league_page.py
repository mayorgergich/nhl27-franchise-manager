"""League screen backend (watch the league; advice only, never writes).

LeagueBoard follows the main Backend like the other boards. On the first visit after a slot load it reads the league
(nhl27core.league) in a worker thread: the
game's standings with divisions, conferences and the playoff line (top 3 per division + 2 wild cards; the 16 computed
qualifiers equal the game's own first-round pairs on a real save), season stats and leaders, the transaction log
(ubnj, trades paired) and every club's injuries. The AWARDS page is one of its tabs. Registered in QML as `League`."""
from __future__ import annotations

import datetime
import threading

from PySide6.QtCore import Property, QObject, Signal, Slot

from nhl27core import league as LG
from nhl27core import media as MD
from nhl27core import roster as RO
from nhl27core import schedule as SC

TABS = ("standings", "leaders", "transactions", "injuries", "awards")
TX_FILTERS = {"all": None, "trades": {0}, "signings": {1, 2, 3}, "moves": {4, 5, 6, 7}, "injuries": {8, 16}}
SKATER_LEADERS = [("points", "POINTS"), ("goals", "GOALS"), ("assists", "ASSISTS"), ("plus_minus", "PLUS / MINUS"),
                  ("pim", "PENALTY MINUTES")]
GOALIE_LEADERS = [("gaa", "GOALS AGAINST AVG"), ("sv_pct", "SAVE %"), ("wins", "WINS"), ("shutouts", "SHUTOUTS")]
SILENT = {9, 10, 11, 14, 18, 19}              # rows without a player or a known meaning, and empty ones
PLAYOFF_TIP = "The game's playoff format: top 3 of each division + 2 wild cards per conference. Tie order ≈."


def _v(x):
    return x["v"] if isinstance(x, dict) and "v" in x else x


def _table(t) -> list[dict]:
    if not t:
        return []
    cols = t["columns"]
    return [dict(zip(cols, r)) for r in t["rows"]]


def _date(s) -> str:
    try:
        return RO.date_text(datetime.date.fromisoformat(s))
    except (TypeError, ValueError):
        return s or ""


def _value(key, v) -> str:
    if v is None:
        return "–"
    if key == "sv_pct":
        return f"{v:.3f}".lstrip("0")
    if key == "gaa":
        return f"{v:.2f}"
    if key == "plus_minus" and v > 0:
        return f"+{v}"
    return str(v)


def _plain(det) -> str:
    """{"days": 49} -> 49 DAYS, {"years": 2} -> 2 YEARS."""
    if isinstance(det, dict) and len(det) == 1:
        k, v = next(iter(det.items()))
        if k in ("days", "years") and isinstance(v, int):
            return f"{v} {k.upper() if v != 1 else k[:-1].upper()}"
    return ""


class LeagueBoard(QObject):
    changed = Signal()
    _ready = Signal(object)

    def __init__(self, backend):
        super().__init__()
        self.b = backend
        self._save = None
        self._state = "none"            # none | loading | ready | error
        self._data: dict = {}
        self._tab = "standings"
        self._league = "nhl"
        self._tx = "all"
        self._inj = "all"
        self._gen = 0
        self._ready.connect(self._on_ready)
        backend.teamsChanged.connect(self._on_save)          # emitted on every slot load

    # ------------------------------------------------------------------ compute (first read after a load)
    def _on_save(self):
        s = self.b.save
        if s is None or s is self._save:
            return
        self._save, self._data, self._state = s, {}, "none"
        self.changed.emit()

    def _start(self):
        s = self._save
        if s is None or self._state != "none":
            return
        self._gen += 1
        gen = self._gen
        self._state = "loading"

        def work():
            try:
                out = {"gen": gen, "save": s, "data": LG.build(s)}
            except Exception as e:                       # noqa: BLE001 (shown on the page)
                out = {"gen": gen, "save": s, "error": f"{type(e).__name__}: {e}"}
            self._ready.emit(out)
        threading.Thread(target=work, daemon=True).start()

    @Slot(object)
    def _on_ready(self, out):
        if out["gen"] != self._gen or out["save"] is not self._save:
            return
        if "error" in out:
            self._state, self._data = "error", {"error": out["error"]}
        else:
            self._state, self._data = "ready", out["data"]
        self.changed.emit()

    def _abbr(self, c) -> str:
        s = self._save
        return s.teams[c].abbr if s is not None and isinstance(c, int) and 0 <= c < len(s.teams) else ""

    def _mine(self) -> tuple:
        own, aff = RO.org(self._save) if self._save is not None else (None, None)
        return own, aff

    # ------------------------------------------------------------------ properties
    def _get_info(self):
        if self._tab != "awards" and self._state == "none":
            self._start()
        d = self._data
        out = {"state": self._state, "tab": self._tab, "league": self._league, "tx": self._tx, "inj": self._inj,
               "error": d.get("error", "") if self._state == "error" else "", "playoffTip": PLAYOFF_TIP, "stats": False}
        if self._state == "ready":
            out["date"] = _date(_v(d.get("game_date")))
            year = _v(d["stats"]["season_year"]) or SC.season_start_year(self._save)      # no statistics before the first game
            out["stats"] = bool(_v(d["stats"]["regular"]))
            out["season"] = f"{year}-{(year + 1) % 100:02d}"
            out["playoffLine"] = (_v(d["standings"]["playoff_line"]) or "").upper()
            out["injuries"] = _v(d["injuries"]["count"])
            out["transactions"] = len(self._get_transactions())
        return out

    info = Property("QVariantMap", _get_info, notify=changed)

    def _get_standings(self):
        """Per conference: rows of kind hdr (division / WILD CARD), club, cut (the playoff line)."""
        if self._state != "ready":
            return []
        st = self._data["standings"]
        own, aff = self._mine()
        if self._league == "nhl":
            rows, groups = _table(st["nhl"]), st["groups"]
        else:
            rows, groups = _table(st["ahl"]["table"]), st["ahl"]["groups"]
        divs = dict(_v(groups["divisions"]) or [])
        confs = _v(groups["conferences"]) or []

        teams = self._save.teams

        def club(r):
            t = teams[r["club"]] if isinstance(r["club"], int) and 0 <= r["club"] < len(teams) else None
            return {"kind": "club", "row": r["club"], "abbr": r["abbr"], "name": (r["name"] or "").upper(), "logo": MD.club_mark(t),
                    "gp": r["gp"], "w": r["w"],
                    "l": r["l"], "otl": r["otl"], "pts": r["pts"], "pct": f"{r['pct']:.3f}".lstrip("0") if r["pct"] is not None else "–",
                    "rw": r["rw"],                               # pct is None before the first game
                    "diff": f"{r['diff']:+d}" if r["diff"] else "0", "tag": r.get("playoff") or "",
                    "mine": r["club"] in (own, aff)}
        out = []
        for cid, cname in confs:
            cr = [r for r in rows if r["conference"] == cid]
            lines = []
            dids = [dv for dv in divs if any(r["division"] == dv for r in cr)]
            if self._league == "nhl" and any(r.get("playoff") for r in rows):          # nobody holds a spot before the first game
                for dv in dids:
                    lines.append({"kind": "hdr", "name": divs[dv].upper()})
                    lines += [club(r) for r in sorted((r for r in cr if r["division"] == dv and (r.get("playoff") or "").startswith("D")),
                                                      key=lambda r: r["rank_division"])]
                lines.append({"kind": "hdr", "name": "WILD CARD"})
                wc = sorted((r for r in cr if not (r.get("playoff") or "").startswith("D")), key=lambda r: r["rank_conference"])
                for r in wc:
                    lines.append(club(r))
                    if (r.get("playoff") or "") == "WC2":            # the playoff line
                        lines.append({"kind": "cut"})
            else:
                for dv in dids:
                    lines.append({"kind": "hdr", "name": divs[dv].upper()})
                    lines += [club(r) for r in sorted((r for r in cr if r["division"] == dv), key=lambda r: r["rank_division"])]
            out.append({"name": cname.upper(), "rows": lines})
        return out

    standings = Property("QVariantList", _get_standings, notify=changed)

    def _get_leaders(self):
        if self._state != "ready":
            return []
        reg = _v(self._data["stats"]["regular"])
        if not reg:                                                  # before the first game
            return []
        own, aff = self._mine()
        mine = {self._abbr(own), self._abbr(aff)} - {""}
        out = []
        for group, keys in (("skater_leaders", SKATER_LEADERS), ("goalie_leaders", GOALIE_LEADERS)):
            for key, title in keys:
                rows = _table(reg[group].get(key))[:5]
                out.append({"title": title, "rows": [{"rank": r["rank"], "name": (r["name"] or "").upper(), "club": r["club"] or "",
                                                       "value": _value(key, r["value"]), "mine": r["club"] in mine}
                                                      for r in rows]})
        return out

    leaders = Property("QVariantList", _get_leaders, notify=changed)

    def _get_transactions(self):
        if self._state != "ready":
            return []
        types = TX_FILTERS[self._tx]
        own, aff = self._mine()
        out = []
        for r in _table(self._data["transactions"].get("log")):
            if r["type"] in SILENT or (types is not None and r["type"] not in types):
                continue
            det = r.get("detail") or {}
            text = _plain(det) or "  ".join(f"{str(k).replace('_', ' ').upper()} {v}" for k, v in det.items()
                             if not isinstance(v, (dict, list))) if isinstance(det, dict) else str(det)
            out.append({"date": _date(r["date"]), "type": (r["name"] or "").upper(), "club": self._abbr(r["team"]),
                        "player": (r["player"] or "").upper(), "detail": text,
                        "mine": r["team"] in (own, aff) or r["team2"] in (own, aff)})
        return out

    transactions = Property("QVariantList", _get_transactions, notify=changed)

    def _get_trades(self):
        if self._state != "ready":
            return []
        own, aff = self._mine()

        def side(x):
            got = []
            for g in x["received"]:
                got.append((g.get("player") or "").upper() if "player" in g
                           else f"{g['year']} R{g['round']} ({self._abbr(g['club'])})")
            return f"{x['abbr']} GET " + ", ".join(got)
        return [{"date": _date(t["date"]), "a": side(t["a"]), "b": side(t["b"]),
                 "mine": t["a"]["club"] in (own, aff) or t["b"]["club"] in (own, aff)}
                for t in _v(self._data["transactions"]["trades"]) or []]

    trades = Property("QVariantList", _get_trades, notify=changed)

    def _get_injuries(self):
        if self._state != "ready":
            return []
        own, aff = self._mine()
        out = []
        for c in self._data["injuries"]["by_club"]:
            for r in _table(c["players"]):
                mine = r["org"] in (own, aff) or r["club"] in (own, aff)
                if self._inj == "mine" and not mine:
                    continue
                out.append({"club": c["abbr"] or "FA", "name": (r["name"] or "").upper(), "pos": r["pos"],
                            "type": (r["type"] or "").upper(), "severity": (r["severity_text"] or "").upper(),
                            "days": r["days_left"], "back": _date(r["return_date"]), "dtd": bool(r["day_to_day"]),
                            "mine": mine})
        out.sort(key=lambda r: (-r["days"], r["name"]))
        return out

    injuries = Property("QVariantList", _get_injuries, notify=changed)

    # ------------------------------------------------------------------ slots
    @Slot(str)
    def setTab(self, tab):
        if tab in TABS and tab != self._tab:
            self._tab = tab
            self.changed.emit()

    @Slot(str)
    def setLeague(self, lg):
        if lg in ("nhl", "ahl") and lg != self._league:
            self._league = lg
            self.changed.emit()

    @Slot(str)
    def setTx(self, f):
        if f in TX_FILTERS and f != self._tx:
            self._tx = f
            self.changed.emit()

    @Slot(str)
    def setInj(self, f):
        if f in ("all", "mine") and f != self._inj:
            self._inj = f
            self.changed.emit()
