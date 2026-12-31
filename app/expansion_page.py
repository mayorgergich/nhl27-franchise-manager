"""Expansion screen backend (advice only, never writes).

ExpansionBoard follows the main Backend like the other boards. On the first visit after a slot load it runs the
expansion-draft planner (nhl27core.expansion)
in a worker thread:
  - 32 clubs: WHAT-IF, the CPU's protection for every club if an expansion draft ran today, and the likely picks;
  - 33 clubs before the draft: the game's own lists (player +0x155: 0 exempt, 1 must protect, 2 protected,
    3 exposed) next to the model's likely picks;
  - right after the draft: the players taken (+0x155 = 4);
  - later: the expansion franchise's milestones only (the game resets +0x155 by the new season).
Protection is VERIFIED against the save (988/992 players, 29/31 clubs); the picks are PARTLY (right clubs and position
split, 18/31 players exact), so the page calls them "likely". Registered in QML as the singleton `Expansion`."""
from __future__ import annotations

import threading

from PySide6.QtCore import Property, QObject, Signal, Slot

from app.contracts import money
from nhl27core import expansion as AX
from nhl27core import frontoffice as FO
from nhl27core import owner as OW
from nhl27core import roster as RO
from nhl27core import schedule as SC

GREEN, AMBER, RED, GREY, DIM = "#3DDC5A", "#FFB547", "#FF5A5A", "#B9B9C0", "#80FFFFFF"
STATUS = {0: ("EXEMPT", DIM), 1: ("MUST PROTECT", GREEN), 2: ("PROTECTED", GREEN), 3: ("EXPOSED", AMBER),
          4: ("TAKEN", RED)}
STATUS_TIP = {0: "Exempt: not part of this expansion draft (unsigned, junior, or too young).",
              1: "Must protect: a no-movement clause.",
              2: "Protected", 3: "Exposed: the expansion club may take him", 4: "Taken in the expansion draft"}
POS_ORDER = {"C": 0, "LW": 1, "RW": 2, "D": 3, "G": 4}
SCHEME = {"A": "7 F + 3 D + 1 G", "B": "8 SKATERS + 1 G"}
TASKS = {47: "EXPANSION DRAFT SETUP", 48: "EXPANSION DRAFT", 51: "AFTER THE EXPANSION DRAFT"}
SIDES = ("all", "protected", "exposed")


def _arena(fs, row) -> tuple[str, int | None]:
    """The club's arena name and capacity (sbGR arenaid -> PSFv), as the owner page reads them."""
    t, a = fs.db.table("sbGR"), fs.db.table("PSFv")
    N = OW._N
    if row >= t.cur_records:
        return "", None
    aid = t.get(row, t.f[N["sbGR.arenaid"]])
    j = next((k for k in range(a.cur_records) if a.get(k, a.f[N["PSFv.index"]]) == aid), None)
    if j is None:
        return "", None
    name = a.get(j, a.f[N["PSFv.arenaname"]]) or ""
    try:
        name = name.encode("latin-1").decode("utf-8")
    except Exception:                                    # noqa: BLE001
        pass
    return name, a.get(j, a.f[N["PSFv.maxattendance"]])


def _status_byte(fs, p) -> int:
    v = fs.rec_bytes(p, original=True)[0x155]
    return v - 256 if v > 127 else v


class ExpansionBoard(QObject):
    changed = Signal()
    _ready = Signal(object)

    def __init__(self, backend):
        super().__init__()
        self.b = backend
        self._save = None
        self._state = "none"            # none | loading | ready | error
        self._data: dict = {}
        self._club = None
        self._side = "all"
        self._gen = 0
        self._ready.connect(self._on_ready)
        backend.teamsChanged.connect(self._on_save)          # emitted on every slot load

    # ------------------------------------------------------------------ compute (first read after a load)
    def _on_save(self):
        s = self.b.save
        if s is None or s is self._save:
            return
        self._save, self._data, self._state, self._side = s, {}, "none", "all"
        ct = s.controlled_team()
        self._club = ct.row if ct is not None and ct.row < 33 else 0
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
                out = {"gen": gen, "save": s, "data": self._compute(s)}
            except Exception as e:                       # noqa: BLE001 (shown on the page)
                out = {"gen": gen, "save": s, "error": f"{type(e).__name__}: {e}"}
            self._ready.emit(out)
        threading.Thread(target=work, daemon=True).start()

    @staticmethod
    def _compute(s) -> dict:
        nclubs = sum(1 for t in s.teams if t.league == "NHL")
        taken = [p for p in s.players if _status_byte(s, p) == 4]
        today = RO.today(s)
        tasks = {}
        for r in SC._rows(s.db, "HUMb"):
            if r["zXpZ"] in TASKS:
                tasks.setdefault(r["zXpZ"], SC._dt(r["ZhHv"]))
        draft_day = tasks.get(48)
        if taken:
            mode = "taken"
        elif nclubs >= 33 and draft_day is not None and today > draft_day:
            mode = "done"
        elif nclubs >= 33:
            mode = "pending"
        else:
            mode = "whatif"
        plan = AX.build(s) if mode in ("pending", "whatif") else None
        franchise = None
        if nclubs >= 33:
            arena, cap = _arena(s, AX.EXP_CLUB)
            drafts = []
            for y in FO.draft_years(s):
                if not y.get("done"):
                    continue
                pk = FO.team_picks(s, AX.EXP_CLUB, y["year"])
                if pk:
                    drafts.append({"year": y["year"], "picks": pk})
            franchise = {"arena": arena, "capacity": cap, "drafts": drafts[-3:]}
        hits = {}
        if taken:
            try:
                hits = {r["rec"]: r for r in FO.cap_sheet(s, AX.EXP_CLUB)["players"]}
            except Exception:                            # noqa: BLE001
                hits = {}
        return {"mode": mode, "nclubs": nclubs, "taken": taken, "tasks": tasks, "plan": plan, "today": today,
                "franchise": franchise, "hits": hits}

    @Slot(object)
    def _on_ready(self, out):
        if out["gen"] != self._gen or out["save"] is not self._save:
            return
        if "error" in out:
            self._state, self._data = "error", {"error": out["error"]}
        else:
            self._state, self._data = "ready", out["data"]
        self.changed.emit()

    # ------------------------------------------------------------------ helpers
    def _abbr(self, c) -> str:
        s = self._save
        return s.teams[c].abbr if s is not None and c is not None and 0 <= c < len(s.teams) else ""

    def _clubs(self) -> list:
        d = self._data
        plan = d.get("plan") or {}
        return [c for c in plan.get("clubs", [])]

    def _likely(self) -> dict:
        """pid -> pick number of the model's likely selection."""
        plan = self._data.get("plan") or {}
        return {x["pid"]: x["n"] for x in plan.get("selection", [])}

    # ------------------------------------------------------------------ properties
    def _get_info(self):
        if self._state == "none":
            self._start()
        if self._state != "ready":
            return {"state": self._state, "error": self._data.get("error", "") if self._state == "error" else ""}
        d, s = self._data, self._save
        mode = d["mode"]
        ct = s.controlled_team()
        mine = ct.row if ct is not None else None
        exp = s.teams[32].full_name.upper() if d["nclubs"] >= 33 and len(s.teams) > 32 else ""
        out = {"state": "ready", "mode": mode, "side": self._side, "expClub": exp,
               "mineIsExp": mine == AX.EXP_CLUB and d["nclubs"] >= 33,
               "milestones": self._milestones(),
               "tasks": [{"name": TASKS[k], "date": RO.date_text(v), "past": v < d["today"]}
                         for k, v in sorted(d["tasks"].items(), key=lambda kv: kv[1])] if d["nclubs"] >= 33 else [],
               "rules": "14-18 F · 9-13 D · 3-6 G · 1 PER CLUB · SEATTLE EXEMPT"}
        if mode in ("pending", "whatif"):
            clubs = self._clubs()
            names = [f"{self._abbr(c['club'])}  {s.teams[c['club']].full_name.upper()}" for c in clubs]
            cur = next((c for c in clubs if c["club"] == self._club), clubs[0] if clubs else None)
            if cur is not None:
                self._club = cur["club"]
            likely = self._likely()
            game = mode == "pending"
            exempt = bool(cur and cur["exempt"])
            rows = []
            for p in (cur or {}).get("players", []):
                st = 0 if exempt else (p["status_in"] if game else p["status_out"])
                if self._side == "protected" and st not in (1, 2) or self._side == "exposed" and st != 3:
                    continue
                lab, col = STATUS.get(st, ("?", GREY))
                n = likely.get(p["pid"])
                rows.append({"name": (p["name"] or "").upper(), "pos": p["pos"], "age": p["age"],
                             "hit": f"{money(p['cap_hit'])} × {p['years']}" if p["years"] else money(p["cap_hit"]),
                             "tv": p["trade_value"], "status": lab, "statusColor": col, "statusTip": STATUS_TIP.get(st, ""),
                             "keep": "" if p["keep1"] is None or p["keep1"] >= 1500 else str(p["keep1"]),
                             "likely": f"LIKELY PICK #{n}" if n else "",
                             "differs": game and not exempt and p["status_out"] != p["status_in"]})
            sts = [] if exempt else [p["status_in"] if game else p["status_out"] for p in (cur or {}).get("players", [])]
            prot, expo = sum(1 for v in sts if v in (1, 2)), sum(1 for v in sts if v == 3)
            sel = next((x for x in (d["plan"] or {}).get("selection", []) if cur is not None and x["club"] == cur["club"]), None)
            out.update({"clubs": names, "club": names[clubs.index(cur)] if cur in clubs else "",
                        "loss": f"LIKELY PICK #{sel['n']}: {(sel['name'] or '').upper()}" if sel else "",
                        "mine": cur is not None and cur["club"] == mine, "exempt": bool(cur and cur["exempt"]),
                        "scheme": SCHEME.get((cur or {}).get("scheme"), "") if cur and not cur["exempt"] else "",
                        "payroll": money((cur or {}).get("payroll")) if cur and cur.get("payroll") else "",
                        "nProtected": prot, "nExposed": expo, "rows": rows,
                        "picks": self._picks(mine)})
        elif mode == "taken":
            rows = []
            for p in sorted(d["taken"], key=lambda p: (POS_ORDER.get(p.pos, 9), p.name)):
                h = d["hits"].get(p.rec)
                rows.append({"name": p.name.upper(), "pos": p.pos, "age": p.age(s.date),
                             "hit": (f"{money(h['capHit'])} × {h['years']}" if h and h["years"] else
                                     money(h["capHit"]) if h else "")})
            by = {}
            for p in d["taken"]:
                by[p.pos] = by.get(p.pos, 0) + 1
            total = sum(h["capHit"] for h in (d["hits"].get(p.rec) for p in d["taken"]) if h)
            out.update({"taken": rows, "nTaken": len(rows),
                        "takenSummary": "  ·  ".join(f"{k} {by[k]}" for k in POS_ORDER if k in by)
                                        + (f"  ·  CAP HITS {money(total)}" if total else "")})
        return out

    info = Property("QVariantMap", _get_info, notify=changed)

    def _milestones(self) -> list:
        """The expansion franchise's log: arena and the club's place in each finished entry draft."""
        fr = self._data.get("franchise")
        if not fr:
            return []
        out = []
        if fr["arena"]:
            out.append({"label": "ARENA", "value": fr["arena"].upper()
                        + (f" · {fr['capacity']:,} SEATS" if fr["capacity"] else "")})
        clubs = FO.draft_clubs(self._save)
        for dr in fr["drafts"]:
            byround = {}
            for p in dr["picks"]:
                byround.setdefault(p["round"], []).append((p["pick"] - 1) % clubs + 1)
            out.append({"label": f"{dr['year']} ENTRY DRAFT",
                        "value": "  ".join(f"R{r} #{'/'.join(map(str, v))}" for r, v in sorted(byround.items()))})
        return out

    def _picks(self, mine) -> list:
        plan = self._data.get("plan") or {}
        out = []
        for x in plan.get("selection", []):
            out.append({"n": x["n"], "club": self._abbr(x["club"]), "name": (x["name"] or "").upper(),
                        "pos": AX.POS[x["pos"]] if isinstance(x["pos"], int) else x["pos"],
                        "mine": x["club"] == mine, "extra": bool(x.get("beyond_total"))})
        return out

    # ------------------------------------------------------------------ slots
    @Slot(str)
    def setClub(self, label):
        abbr = (label or "").split("  ")[0]
        for c in self._clubs():
            if self._abbr(c["club"]) == abbr and c["club"] != self._club:
                self._club = c["club"]
                self.changed.emit()
                return

    @Slot()
    def mine(self):
        ct = self._save.controlled_team() if self._save is not None else None
        if ct is not None and ct.row != self._club:
            self._club = ct.row
            self.changed.emit()

    @Slot(str)
    def setSide(self, side):
        if side in SIDES and side != self._side:
            self._side = side
            self.changed.emit()
