"""Lines screen backend (advice only, never writes).

LinesBoard follows the main Backend like the other boards: on every slot load it reads a club's lines as the game has
them set (rgQY), their chemistry (nhl27core.chemistry: even strength, PP and PK), what the CPU coach's auto builder would
set instead (nhl27core.autolines: exact for CPU
clubs on fresh saves, 95-99 % of slots in-season), the goalies and who is out of the lineup, and the best single
changes for chemistry. Chemistry is a fit hint for the user's own club (no in-game effect found);
for a CPU club the game adds the boost to its players' skills in simulated games.
Registered in QML as the singleton `Lines` (module Nhl27)."""
from __future__ import annotations

import threading

from PySide6.QtCore import Property, QObject, Signal, Slot

from nhl27core import autolines as AL
from nhl27core import chemistry as CH
from nhl27core import lineopt as LO
from nhl27core import roster as RO
from nhl27core import strategy as SG
from nhl27core import tacsuggest as TS

POS = ["C", "LW", "RW", "LD", "RD"]
# The game's lineup screen order: wingers either side of the centre (LW · C · RW), LD · RD. Each cell carries its place
# on a 6-column grid (gx, gw) and its box row (gy), so forwards take a third of the row each and a pair half of it.
EV = [(f"F{n}", [(p, f"l{n}{p.lower()}") for p in ("LW", "C", "RW")]) for n in (1, 2, 3, 4)] + \
     [(f"D{n}", [(p, f"l{n}{p.lower()}") for p in ("LD", "RD")]) for n in (1, 2, 3)]
ST = [(f"PP{n}", [(p, f"pp_{n}{p.lower()}") for p in ("LW", "C", "RW", "LD", "RD")]) for n in (1, 2)] + \
     [(f"PK{n}", [(p, f"pk4_{n}{p.lower()}") for p in ("C", "LW", "LD", "RD")]) for n in (1, 2)]
GRID = {3: [(0, 2, 0), (2, 2, 0), (4, 2, 0)], 2: [(0, 3, 0), (3, 3, 0)],
        5: [(0, 2, 0), (2, 2, 0), (4, 2, 0), (0, 2, 1), (4, 2, 1)], 4: [(0, 3, 0), (3, 3, 0), (0, 3, 1), (3, 3, 1)]}
GROUPS = {"fwd": ("FORWARDS", "F"), "def": ("DEFENSE", "D"), "pp": ("POWER PLAY", "PP"), "pk": ("PENALTY KILL", "PK")}
CPU_EFFECT = ("FOR A CPU CLUB THE SCREEN NUMBER IS ADDED TO ITS PLAYERS' SKILLS WHEN YOUR GAME AGAINST IT IS "
              "SIMULATED (CODE).")
MOVES = 9
OPT_MODES = {"slots": "SAME LINES", "tiers": "BY TIER", "open": "OPEN"}
OPT_TIP = {"slots": "Same players on every line, pair and unit: only their slots change.",
           "tiers": "Top 6 forwards stay on lines 1-2, the next 6 on lines 3-4; top 4 D on pairs 1-2. PP / PK from "
                    "their current players. The best possible inside these limits.",
           "open": "Any healthy skater of the roster in any even-strength slot (scratches included); a swap search, "
                   "so the best found, not proven best."}
SLOT_NAME = {0: "C", 1: "LW", 2: "RW", 3: "LD", 4: "RD"}


def chem_color(c: int) -> str:
    return "#3DDC5A" if c >= 70 else "#EDEDED" if c >= 50 else "#FFB547" if c >= 30 else "#FF5A5A"


def _signed(v: int) -> str:
    return f"+{v}" if v > 0 else str(v)


class LinesBoard(QObject):
    changed = Signal()
    _opt_ready = Signal(object)

    def __init__(self, backend):
        super().__init__()
        self.b = backend
        self._save = None
        self._club = None
        self._data: dict = {}
        self._view = "set"                   # set | best (optimizer)
        self._tab = "lines"                  # lines | scheme (scheme fit suggestions)
        self._scheme: dict = {}              # club -> tacsuggest.suggest
        self._opt_mode = "tiers"
        self._group = "fwd"                  # fwd | def | pp | pk: the unit group the lineup panel shows
        self._opt: dict = {}                 # (club, mode) -> lineopt.optimize result, or "working" / {"error"}
        self._opt_ready.connect(self._on_opt)
        backend.teamsChanged.connect(self._on_save)          # emitted on every slot load

    def _on_save(self):
        s = self.b.save
        if s is None or s is self._save:
            return
        self._save = s
        self._opt = {}
        self._scheme = {}
        own, _ = RO.org(s)
        if self._club is None or self._club >= self._n_nhl():
            self._club = own if own is not None else 0
        self._build()

    def _n_nhl(self) -> int:
        return self._save.db.table("xLuM").cur_records

    def _build(self):
        s, club = self._save, self._club
        try:
            own, _ = RO.org(s)
            ev, st = CH.club_lines(s, club), CH.club_units(s, club)
            cur, auto = AL.current_lines(s, club), AL.auto_lines(s, club)
            moves = self._moves(CH.suggest_lines(s, club) + CH.suggest_units(s, club))
            self._data = {"own": own, "ev": ev, "st": st, "cur": cur, "auto": auto, "moves": moves}
        except Exception as e:                               # noqa: BLE001 (shown on the page)
            self._data = {"error": f"{type(e).__name__}: {e}"}
        self.changed.emit()

    def _short(self, rec) -> str:
        return RO.short_name(self._save.players[rec]) if rec is not None and rec >= 0 else ""

    def _moves(self, cands: list[dict]) -> list[dict]:
        """Positive changes, best net first: the best one per unit (or unit pair for a swap) and kind, never bringing
        in an injured player (the chemistry search itself does not filter injuries)."""
        s = self._save
        seen, out = set(), []
        for c in sorted(cands, key=lambda c: (-c["net"], -c["gain"])):
            if c["net"] <= 0 or (c["in"] is not None and not RO.healthy(RO.injury(s, s.players[c["in"]]))):
                continue
            units = frozenset([c["unit"]] + ([c["other"]["unit"]] if c["other"] else []))
            key = (c["kind"], units)
            if key in seen:
                continue
            seen.add(key)
            out.append(c)
        return out[:MOVES]

    # ------------------------------------------------------------------ the best-chemistry lines (nhl27core.lineopt)
    def _opt_key(self):
        return (self._club, self._opt_mode)

    @staticmethod
    def _compute_opt(s, club, mode):
        try:
            return LO.optimize(s, club, mode)
        except Exception as e:                               # noqa: BLE001 (shown on the page)
            return {"error": f"{type(e).__name__}: {e}"}

    def _start_opt(self, sync: bool = False):
        key = self._opt_key()
        if key in self._opt or self._save is None:
            return
        s = self._save
        if sync:
            self._opt[key] = self._compute_opt(s, *key)
            return
        self._opt[key] = "working"

        def work():
            self._opt_ready.emit((s, key, self._compute_opt(s, *key)))
        threading.Thread(target=work, daemon=True).start()

    @Slot(object)
    def _on_opt(self, out):
        s, key, res = out
        if s is self._save:
            self._opt[key] = res
            self.changed.emit()

    def _best(self):
        r = self._opt.get(self._opt_key()) if self._view == "best" else None
        return r if isinstance(r, dict) and "error" not in r else None

    def _best_units(self, res) -> tuple[list, list]:
        """The proposed lines as club_lines / club_units entries (chemistry of every unit from the game's model)."""
        s = self._save
        csid, buy = CH.coach_style(s, self._club), CH.buyins(s)
        by = {p.pid: p for p in s.players}
        ev, st = [], []
        for lab, pids in res["best"]["ev"].items():
            unit, line = (0 if lab[0] == "F" else 1), int(lab[1]) - 1
            slots = LO.F_SLOTS if unit == 0 else LO.D_SLOTS
            ms = [CH.member(s, by[p], sl, buy) for p, sl in zip(pids, slots) if p in by]
            chem, det = CH.unit_chem(ms, unit, line, csid)
            ev.append({"line": lab, "unit": unit, "index": line, "chem": chem,
                       "boost": CH.impact(chem) if chem >= 0 else None, "members": det})
        for lab, pids in res["best"]["st"].items():
            kind, u = lab[:2].lower(), int(lab[2]) - 1
            slots = LO.PP_SLOTS if kind == "pp" else LO.PK_SLOTS
            ms = [CH.member(s, by[p], sl, buy) for p, sl in zip(pids, slots) if p in by]
            chem, det = CH.st_unit_chem(ms, kind, u, csid, len(slots))
            st.append({"unit": lab, "kind": kind, "index": u, "chem": chem,
                       "boost": CH.impact(chem) if chem >= 0 else None,
                       "capped": chem >= 0 and sum(m["raw"] for m in det) > 99, "members": det})
        return ev, st

    # ------------------------------------------------------------------ properties
    def _clubs(self):
        return [(i, self._save.teams[i]) for i in range(self._n_nhl())]

    def _get_info(self):
        d = self._data
        if not d or "error" in d:
            return {"ready": False, "error": d.get("error", "")}
        t = self._save.teams[self._club]
        mine = self._club == d["own"]
        nd = {k: sum(1 for _, slots in grp for _, f in slots if f and d["cur"].get(f) != d["auto"].get(f))
              for k, grp in (("ev", EV), ("st", ST))}
        return {"ready": True, "club": t.full_name.upper(), "abbr": t.abbr, "mine": mine,
                "clubs": [x.full_name.upper() for _, x in self._clubs()],
                "date": RO.date_text(RO.today(self._save)),
                "effect": CH.EFFECT if mine else CPU_EFFECT,
                "autoEv": nd["ev"], "autoSt": nd["st"],
                "autoNote": ("AUTO = WHAT THE CPU COACH'S BUILDER WOULD SET (EXACT FOR CPU CLUBS AFTER A RESET; YOUR "
                             "OWN AUTO BUTTON MAY DIFFER)") if mine else
                            "AUTO = WHAT THE GAME'S BUILDER SETS AT ITS NEXT RESET (EXACT ON FRESH SAVES)",
                "goalies": self._goalies(), "out": self._out(), **self._opt_info()}

    def _opt_info(self) -> dict:
        r = self._opt.get(self._opt_key())
        state = ("idle" if self._view != "best" else "working" if r == "working" or r is None
                 else "error" if isinstance(r, dict) and "error" in r else "ready")
        gain = r["gain"] if state == "ready" else 0
        nmoved = len(r["moves"]) if state == "ready" else 0
        return {"group": self._group, "moved": nmoved,
                "chemBefore": sum(max(0, b) for b, _ in r["chem"].values()) if state == "ready" else 0,
                "chemAfter": sum(max(0, a) for _, a in r["chem"].values()) if state == "ready" else 0,
                "tab": self._tab, "view": self._view, "optMode": self._opt_mode, "optState": state,
                "optError": r.get("error", "") if state == "error" else "",
                "optModes": [{"key": k, "label": v, "tip": OPT_TIP[k]} for k, v in OPT_MODES.items()],
                "optTip": OPT_TIP[self._opt_mode], "gain": (f"+{gain}" if gain > 0 else str(gain)),
                "altLabel": "NOW" if self._view == "best" else "AUTO"}

    info = Property("QVariantMap", _get_info, notify=changed)

    def _goalies(self) -> str:
        s = self._save
        by = {p.pid: p for p in s.players}
        rows = CH.roster_rows(s, self._club)
        g = [(lab, next((by[r["playerindex"]] for r in rows if r.get(f) == 1 and r["playerindex"] in by), None))
             for lab, f in (("STARTER", "g1"), ("BACKUP", "g2"))]
        return "  ·  ".join(f"{lab} {RO.short_name(p)}" for lab, p in g if p) or "NO GOALIES SET"

    def _out(self) -> str:
        """Club skaters on no even-strength line: injured or scratched."""
        s, d = self._save, self._data
        on = {pid for pid in d["cur"].values() if pid is not None}
        hurt, scratched = [], []
        for p in s.players:
            if p.team_row != self._club or p.pid in on or RO.group(p) == "G":
                continue
            (scratched if RO.healthy(RO.injury(s, p)) else hurt).append(RO.short_name(p))
        parts = []
        if scratched:
            parts.append("SCRATCHED: " + ", ".join(scratched))
        if hurt:
            parts.append("INJURED: " + ", ".join(hurt))
        return "  ·  ".join(parts) or "EVERY SKATER IS ON A LINE"

    def _cells(self, unit: dict, slots: list, cur: dict | None = None, alt: dict | None = None) -> list[dict]:
        d = self._data
        cur = d["cur"] if cur is None else cur
        alt = d["auto"] if alt is None else alt
        by_pid = {m["pid"]: m for m in unit["members"]}
        weak = CH.weakest(unit["members"]) if 0 <= unit["chem"] < 99 else None
        cells = []
        s = self._save
        pl = {p.pid: p for p in s.players}
        grid = GRID.get(len(slots), [(2 * i, 2, 0) for i in range(len(slots))])
        for (pos, f), (gx, gw, gy) in zip(slots, grid):
            pid, apid = cur.get(f), alt.get(f)
            m = by_pid.get(pid)
            p = pl.get(pid) if pid is not None else None
            rec = p.rec if p is not None else -1
            arec = pl[apid].rec if apid in pl else -1
            xf = []
            if p is not None:
                xf = [{"name": CH.XF_NAMES.get(x, f"X-FACTOR {x}"), "tier": t}
                      for x, t in AL.xfactors(s.rec_bytes(p, original=True))]
            is_weak = bool(m and weak and m["pid"] == weak["pid"])
            cells.append({"pos": pos, "rec": rec, "short": self._short(rec) if rec >= 0 else "EMPTY",
                          "ovr": m["ovr"] if m else "", "share": m["c"] if m else 0,
                          "type": CH.TYPE_NAMES[m["type"]] if m and 0 <= m["type"] < len(CH.TYPE_NAMES) else "",
                          "xf": xf, "weak": is_weak, "weakWhy": CH.part_words(m) if is_weak else "",
                          "offPos": bool(m and m["P"] < 100 and not unit.get("kind") == "pp"),
                          "gx": gx, "gw": gw, "gy": gy,
                          "auto": self._short(arec) if apid != pid and arec >= 0 else ("–" if apid != pid else "")})
        return cells

    def _unit_rows(self, units: list[dict], layout: list, key: str, cur=None, alt=None, before=None) -> list[dict]:
        out = []
        by = {u[key]: u for u in units}
        for lab, slots in layout:
            u = by.get(lab)
            if u is None:
                continue
            w = CH.weakest(u["members"]) if 0 <= u["chem"] < 99 else None
            out.append({"line": lab, "chem": max(0, u["chem"]), "full": u["chem"] >= 0,
                        "color": chem_color(u["chem"]) if u["chem"] >= 0 else "#80FFFFFF",
                        "boost": (_signed(u["boost"]) if u["boost"] else "0") if u["boost"] is not None else "",
                        "capped": bool(u.get("capped")),
                        "weak": (f"WEAKEST: {self._short(w['rec'])}, {CH.part_words(w)}" if w else
                                 ("A SLOT IS EMPTY" if u["chem"] < 0 else "MAXED OUT")),
                        "boostNum": u["boost"] or 0,
                        "cells": self._cells(u, slots, cur, alt),
                        "boxRows": 2 if len(slots) > 3 else 1,
                        "before": -1 if before is None else max(-1, before.get(lab, -1)),
                        "gain": 0 if before is None or before.get(lab, -1) < 0 or u["chem"] < 0
                                else u["chem"] - before[lab],
                        "was": "" if before is None or before.get(lab, -1) < 0 or before.get(lab) == u["chem"]
                               else f"WAS {before[lab]}"})
        return out

    def _all_rows(self) -> list[dict]:
        """Every unit row (F1-F4, D1-D3, PP1-2, PK1-2): as set, or the best-lines proposal with NOW = who is there now."""
        d = self._data
        if not d or "error" in d:
            return []
        best = self._best()
        if best:
            ev, st = self._best_units(best)
            before = {k: v[0] for k, v in best["chem"].items()}
            cur, alt = LO.field_map(best["best"]), LO.field_map(best["current"])
            return (self._unit_rows(ev, EV, "line", cur, alt, before) +
                    self._unit_rows(st, ST, "unit", cur, alt, before))
        return self._unit_rows(d["ev"], EV, "line") + self._unit_rows(d["st"], ST, "unit")

    def _get_rows(self):
        pre = GROUPS[self._group][1]
        return [r for r in self._all_rows() if r["line"].rstrip("0123456789") == pre]

    rows = Property("QVariantList", _get_rows, notify=changed)

    def _get_groups(self):
        """The four unit groups for the lineup switch: in the best view, each one's chemistry gain and moved slots."""
        rows = self._all_rows()
        out = []
        for key, (label, pre) in GROUPS.items():
            rs = [r for r in rows if r["line"].rstrip("0123456789") == pre]
            out.append({"key": key, "label": label, "on": key == self._group,
                        "gain": sum(r["gain"] for r in rs),
                        "moved": sum(1 for r in rs for c in r["cells"] if c["auto"] != "")})
        return out

    groups = Property("QVariantList", _get_groups, notify=changed)

    def _best_moves(self, res) -> list[dict]:
        """Every player whose slot changes in the proposal (and, in OPEN mode, who leaves the lines)."""
        s = self._save
        rec = {p.pid: p.rec for p in s.players}
        out = []
        for m in res["moves"]:
            lab, sl = m["to"]
            frm = m["from"]
            out.append({"unit": f"{lab} {SLOT_NAME.get(sl, '')}",
                        "net": "", "color": "#EDEDED",
                        "text": f"{self._short(rec.get(m['pid']))} " + (f"FROM {frm[0]} {SLOT_NAME.get(frm[1], '')}"
                                                                         if frm else "FROM THE BENCH")})
        on_best = {p for pids in res["best"]["ev"].values() for p in pids}
        for pids in res["current"]["ev"].values():
            for p in pids:
                if p not in on_best:
                    out.append({"unit": "BENCH", "net": "", "color": "#FFB547",
                                "text": f"{self._short(rec.get(p))} LEAVES THE LINES"})
        order = {lab: i for i, lab in enumerate([x for x, _ in EV] + [x for x, _ in ST] + ["PK3", "BENCH"])}
        out.sort(key=lambda r: (order.get(r["unit"].split()[0], 99), r["unit"]))
        return out

    def _get_moves(self):
        d = self._data
        if not d or "error" in d:
            return []
        if self._view == "best":
            best = self._best()
            return self._best_moves(best) if best else []
        out = []
        for c in d["moves"]:
            if c["kind"] == "buyin":
                text = f"TALK: {self._short(c['out'])} BUYS IN"
            elif c["kind"] == "swap":
                o = c["other"]
                text = (f"SWAP {self._short(c['in'])} AND {self._short(c['out'])} "
                        f"({o['unit']} {o['before']} → {o['after']})")
            else:
                text = f"{self._short(c['in'])} IN FOR {self._short(c['out'])}"
            out.append({"unit": f"{c['unit']} {c['before']} → {c['after']}", "net": _signed(c["net"]), "text": text,
                        "color": chem_color(c["after"])})
        return out

    moves = Property("QVariantList", _get_moves, notify=changed)

    # ------------------------------------------------------------------ slots
    @Slot(str)
    def setClub(self, name):
        for i, t in self._clubs():
            if t.full_name.upper() == name.upper() and i != self._club:
                self._club = i
                self._build()
                if self._view == "best":
                    self._start_opt()
                return

    # ------------------------------------------------------------------ scheme fit (nhl27core.tacsuggest)
    def _get_scheme(self):
        if self._tab != "scheme" or self._save is None or self._club is None:
            return {}
        if self._club not in self._scheme:
            try:
                self._scheme[self._club] = TS.suggest(self._save, self._club)
            except Exception as e:                           # noqa: BLE001 (shown on the page)
                self._scheme[self._club] = {"error": f"{type(e).__name__}: {e}"}
        r = self._scheme[self._club]
        if "error" in r:
            return {"error": r["error"]}
        cur = r["current"]
        teams = self._save.teams
        return {"error": "", "coach": (r["coach"] or "HEAD COACH").upper(),
                "style": f"STYLE {cur['style']} · {cur['group']}", "mean": cur["mean"],
                "counts": f"{cur['good']} GOOD · {cur['okay']} OKAY · {cur['poor']} POOR",
                "skaters": r["skaters"],
                "groups": [{"group": g["group"], "ids": f"{g['ids'][0]}-{g['ids'][1]}", "expected": g["expected"],
                            "best": f"{g['bestId']} · {g['best']}", "worst": f"{g['worstId']} · {g['worst']}",
                            "good": f"{g['shareGood']} %", "up": g["expected"] > cur["mean"]} for g in r["groups"]],
                "top": [{"style": t["style"], "group": t["group"], "mean": t["mean"],
                         "counts": f"{t['good']} / {t['okay']} / {t['poor']}"} for t in r["top"]],
                "heads": [{"name": h["name"].upper(), "team": teams[h["team"]].abbr if h["team"] < len(teams) else "",
                           "style": f"{h['style']} · {h['group']}", "mean": h["mean"]} for h in r["heads"]],
                "ideal": [{"line": lab, "mean": v["lineMean"],
                           "dims": [{"dim": d["dim"], "best": d["best"], "v": d["bestValue"],
                                     "tip": " · ".join(f"{k} {x}" for k, x in d["scores"].items())} for d in v["dims"]]}
                          for lab, v in r["ideal"].items()]}

    scheme = Property("QVariantMap", _get_scheme, notify=changed)

    def _get_strategy(self):
        """The club's stored playbook, line strategies, sliders (with what the AI does) and team options."""
        if self._tab != "strategy" or self._save is None or self._club is None:
            return {}
        try:
            return SG.club_strategy(self._save, self._club)
        except Exception as e:                               # noqa: BLE001 (shown on the page)
            return {"error": f"{type(e).__name__}: {e}"}

    strategy = Property("QVariantMap", _get_strategy, notify=changed)

    @Slot(str)
    def setTab(self, tab):
        if tab in ("lines", "scheme", "strategy") and tab != self._tab:
            self._tab = tab
            self.changed.emit()

    @Slot(str)
    def setGroup(self, group):
        if group in GROUPS and group != self._group:
            self._group = group
            self.changed.emit()

    @Slot(str)
    def setView(self, view):
        """'set' = the lines as the game has them, 'best' = the best-chemistry proposal (computed in the background)."""
        if view in ("set", "best") and view != self._view:
            self._view = view
            if view == "best":
                self._start_opt()
            self.changed.emit()

    @Slot(str)
    def setOptMode(self, mode):
        if mode in OPT_MODES and mode != self._opt_mode:
            self._opt_mode = mode
            if self._view == "best":
                self._start_opt()
            self.changed.emit()

    @Slot()
    def optimizeNow(self):
        """Synchronous variant for the shot scripts (deterministic screenshots)."""
        if self._view == "best":
            if self._opt.get(self._opt_key()) == "working":
                self._opt.pop(self._opt_key(), None)
            self._start_opt(sync=True)
            self.changed.emit()

    @Slot()
    def mine(self):
        own, _ = RO.org(self._save)
        if own is not None and own != self._club:
            self._club = own
            self._build()
            if self._view == "best":
                self._start_opt()

    @Slot(int)
    def openPlayer(self, rec):
        if rec >= 0:
            self.b.showPlayer(rec)
