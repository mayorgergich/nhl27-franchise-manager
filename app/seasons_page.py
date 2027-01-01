"""History screens backend: the franchise's past seasons (advice only, never writes a save).

SeasonsBoard shows one season as a book (Cup winners, final, division winners, the user's club, awards) with its final
standings, then all seasons of the user's club, all Cup winners, a season's awards, the draft classes with what became
of them, and the trades. nhl27core.seasons reads the first five from the open save, whatever its age; trades older than
the save's own log come from the manager's record. A season still being played shows its leaders and the live award races.
Registered in QML as `Seasons`."""
from __future__ import annotations

import datetime

import re

from PySide6.QtCore import Property, QObject, Signal, Slot

from nhl27core import frontoffice as FO
from nhl27core import media as MD
from nhl27core import palette
from nhl27core import roster as RO
from nhl27core import seasons as SE
from app.awards_page import TITLES
from app.home_page import ordinal
from app.league_page import _v

TABS = ("book", "standings", "mine", "cups", "awards", "drafts", "trades")
BOOK_AWARDS = ("hart", "art_ross", "conn_smythe", "norris", "vezina", "calder", "rocket_richard", "selke", "jack_adams")
ALL_AWARDS = BOOK_AWARDS + ("ted_lindsay", "lady_byng", "masterton", "jennings")
BEST_NOW = 12


def record_text(r) -> str:
    return f"{r['w']}-{r['l']}-{r['otl']}" if r else ""


def line_text(x: dict) -> str:
    if not x:
        return ""
    if x["kind"] == "goalie":
        return "  ·  ".join([f"{x['w']} W"] + ([f"{x['sv']:.3f}".lstrip("0")] if x["sv"] is not None else [])
                            + ([f"{x['gaa']:.2f} GAA"] if x["gaa"] is not None else []))
    return f"{x['g']} G  ·  {x['a']} A  ·  {x['pts']} PTS"


class SeasonsBoard(QObject):
    changed = Signal()

    def __init__(self, backend, league, home, awards):
        super().__init__()
        self.b, self.lg, self.h, self.aw = backend, league, home, awards
        self._save = None
        self._tab, self._year, self._draft, self._mine_only = "book", None, None, True
        self._cache: dict = {}
        backend.teamsChanged.connect(self._on_save)              # slot load, pending edits, GAME VIEW
        league.changed.connect(self._refresh)
        awards.changed.connect(self._refresh)

    # ------------------------------------------------------------------ load
    def _on_save(self):
        s = self.b.save
        if s is None:
            return
        if s is not self._save:
            self._save, self._year, self._draft = s, None, None
        self._refresh()

    def _refresh(self):
        self._cache = {}
        self.changed.emit()

    def _keep(self, name, make):
        if name not in self._cache:
            try:
                self._cache[name] = make() if self._save is not None else None
            except Exception as e:                               # noqa: BLE001 (one broken list never blanks the page)
                self._cache[name] = None
                print(f"history {name}: {type(e).__name__}: {e}")
        return self._cache[name]

    # ------------------------------------------------------------------ small helpers
    def _seasons(self) -> list:
        return self._keep("seasons", lambda: SE.seasons(self._save)) or []

    def _shown(self) -> dict | None:
        """The season in view: the picked one, else the last finished one, else the running one."""
        ss = self._seasons()
        return next((x for x in ss if x["year"] == self._year), None) or \
            next((x for x in reversed(ss) if x["done"]), None) or (ss[-1] if ss else None)

    def _own(self):
        return RO.org(self._save)[0]

    def _table(self, year) -> list:
        return self._keep(f"table-{year}", lambda: SE.standings(self._save, year)) or []

    def _club(self, row) -> dict:
        t = self.h._team(row)
        return {**self.h._club(row), "colors": palette.banner(t.primary, t.secondary) if t else {}, "mine": row == self._own()}

    def _side(self, row, table) -> dict:
        r = next((r for r in table if r["club"] == row), None)
        return {**self._club(row), "record": record_text(r), "pts": r["pts"] if r else 0}

    def _person(self, p, name="") -> dict:
        r = self.b.rows[p.rec] if p is not None else None
        return {"rec": p.rec if p is not None else -1, "face": MD.face_url(self._save, p) if p is not None else "",
                "name": (r["name"] if r else name or "").upper(), "pos": p.pos if p is not None else "",
                "short": RO.short_name(p) if p is not None else (name or "").upper()}

    def _by_pid(self) -> dict:
        return self._keep("by_pid", lambda: {p.pid: p for p in self._save.players if p.pid is not None}) or {}

    def _get_info(self):
        if self._save is None:
            return {"ready": False, "tab": self._tab, "label": "", "prev": False, "next": False}
        x, ss = self._shown(), self._seasons()
        i = next((i for i, s in enumerate(ss) if x and s["year"] == x["year"]), -1)
        return {"ready": True, "tab": self._tab, "label": x["label"] if x else "", "done": bool(x and x["done"]),
                "prev": i > 0, "next": 0 <= i < len(ss) - 1, "count": len(ss)}

    info = Property("QVariantMap", _get_info, notify=changed)

    # ------------------------------------------------------------------ season book
    def _awards(self, year, keys) -> list:
        """The season's winners; for the running season the leader of each race whose award is not given yet."""
        s, out = self._save, []
        won: dict = {}
        for w in SE.winners(s, year):
            if w["award"]:
                won.setdefault(w["award"], []).append(w)
        running = year == max((x["year"] for x in self._seasons()), default=None) and SE.final(s, year) is None
        races = (self.aw._data or {}).get("races") or {} if running and self.aw._save is s else {}
        for k in keys:
            title = TITLES.get(k, k.upper())
            for w in won.get(k, []):
                p = SE.winner_player(s, w)
                stat = line_text(SE.line(s, p.pid, year, k in ("conn_smythe", "ahl_playoff_mvp"), w["team"] if k.startswith("ahl_") else None)) if p else ""
                out.append({"key": k, "title": title, **self._person(p, w["player"]), "club": self._club(w["team"]),
                            "stat": stat or ("COACH" if k == "jack_adams" else ""), "race": False})
            if k not in won and races.get(k):
                x = races[k][0]
                p = self._by_pid().get(x["pid"])
                row = self.h._row_of(x.get("club"))
                out.append({"key": k, "title": title, **self._person(p, x["name"]), "club": self._club(row if row is not None else -1),
                            "stat": line_text(SE.line(s, p.pid, year)) if p else "", "race": True})
        return out

    def _make_book(self):
        x = self._shown()
        if x is None:
            return {"empty": True}
        s, y, table = self._save, x["year"], self._table(x["year"])
        own = self._own()
        f = SE.final(s, y)
        first = [r["club"] for r in table]
        out = {"empty": False, "done": x["done"]}
        lead = f["winner"] if f else first[0]
        side = self._side(lead, table)
        pres = SE._trophy(s, y, SE.PRESIDENTS)
        run = SE.playoff_run(s, y, lead)
        extra = "PRESIDENTS' TROPHY" if f and pres == lead else f"{run['record']} IN THE PLAYOFFS" if f and run.get("record") else ""
        out["banner"] = {**side, "title": "STANLEY CUP CHAMPIONS" if f else "LEADING THE LEAGUE",
                         "sub": "  ·  ".join(t for t in (f"{side['pts']} POINTS" if side["pts"] else "", extra) if t)}
        if f and f["loser"] is not None:
            a, b = self._side(f["winner"], table), self._side(f["loser"], table)
            out["final"] = {"label": "STANLEY CUP FINAL", "a": a, "b": b, "mid": "DEF.", "score": f["score"]}
        else:                                                    # still being played: the best club of each conference
            tops = [next((r for r in table if r["conference"] == c), None) for c in (6, 7)]
            if all(tops):
                a, b = (self._side(r["club"], table) for r in tops)
                out["final"] = {"label": "CONFERENCE LEADERS", "a": a, "b": b, "mid": "·", "score": "WEST  ·  EAST"}
        if out.get("final"):
            out["final"]["b"]["colors"] = palette.versus(out["final"]["a"]["colors"], out["final"]["b"]["colors"])
        out["divisions"] = [{**self._side(r["club"], table), "division": r["divisionName"].upper(), "cup": bool(f) and r["club"] == lead}
                            for r in table if r["rankDivision"] == 1]
        out["divisionTitle"] = "DIVISION WINNERS" if x["done"] or self._over(table) else "DIVISION LEADERS"
        out["mine"] = self._season_row(y, own, 3)
        out["awards"] = self._awards(y, BOOK_AWARDS)
        out["awardTitle"] = "SEASON AWARDS" if not any(a["race"] for a in out["awards"]) else "AWARD RACES"
        return out

    @staticmethod
    def _over(table) -> bool:
        return bool(table) and min(r["gp"] for r in table) >= 82

    def _season_row(self, year, club, top) -> dict | None:
        """One club's season: record, ranks, playoffs, its scorers and its goalie."""
        s, table = self._save, self._table(year)
        r = next((r for r in table if r["club"] == club), None)
        if r is None:
            return None
        run, by = SE.playoff_run(s, year, club), self._by_pid()
        out = {**self._side(club, table), "label": SE.label(year), "year": year, "rank": f"{ordinal(r['rankDivision'])} {r['divisionName'].upper()}",
               "league": ordinal(r["rank"]), "gf": r["gf"], "ga": r["ga"], "pp": f"{r['pp']:.1f}" if r["pp"] is not None else "–",
               "pk": f"{r['pk']:.1f}" if r["pk"] is not None else "–", "streak": r["streak"], "run": run["text"], "state": run["state"],
               "running": run["state"] in ("", "playing"),
               "scorers": [{**self._person(by[x["pid"]]), "stat": f"{x['pts']} PTS", "tip": f"{x['gp']} GP  ·  {x['g']} G  ·  {x['a']} A"}
                           for x in SE.scorers(s, year, club, top)]}
        g = SE.top_goalie(s, year, club)
        if g:
            out["goalie"] = {**self._person(by[g["pid"]]), "stat": f"{g['w']} W",
                             "tip": line_text({"kind": "goalie", **g}) + f"  ·  {g['gp']} GP"}
        return out

    book = Property("QVariantMap", lambda self: self._keep("book", self._make_book) or {"empty": True}, notify=changed)

    # ------------------------------------------------------------------ final standings of the season in view
    def _make_standings(self):
        x = self._shown()
        if x is None:
            return []
        s, y, table, own = self._save, x["year"], self._table(x["year"]), self._own()
        out = []
        for div in sorted({(r["conference"], r["division"], r["divisionName"]) for r in table}, key=lambda d: (-d[0], d[1])):
            rows = []
            for r in (r for r in table if r["division"] == div[1]):
                run = SE.playoff_run(s, y, r["club"])
                c = self._club(r["club"])
                rows.append({"row": r["club"], "logo": c["logo"], "name": c["nick"], "mine": r["club"] == own, "pos": r["rankDivision"],
                             "cells": [str(r["gp"]), str(r["w"]), str(r["l"]), str(r["otl"]), str(r["pts"]), str(r["gf"]), str(r["ga"]),
                                       f"{r['diff']:+d}"],
                             "state": run["state"], "mark": {"champion": "CUP", "lost": f"R{run.get('round')}", "playing": "IN"}.get(run["state"], ""),
                             "tip": "" if run["state"] == "missed" else run["text"]})
            out.append({"name": div[2].upper(), "rows": rows})
        return out

    standings = Property("QVariantList", lambda self: self._keep("standings", self._make_standings) or [], notify=changed)

    # ------------------------------------------------------------------ my seasons
    def _make_mine(self):
        own = self._own()
        rows = [r for r in (self._season_row(x["year"], own, 3) for x in reversed(self._seasons())) if r] if own is not None else []
        tot = [sum(int(r["record"].split("-")[i]) for r in rows) for i in range(3)]
        done = [r for r in rows if not r["running"]]
        facts = [["SEASONS", str(len(rows))], ["RECORD", "-".join(map(str, tot))],
                 ["PLAYOFFS", f"{sum(1 for r in done if r['state'] != 'missed')} OF {len(done)}"],
                 ["DIVISION TITLES", str(sum(1 for r in done if r["rank"].startswith("1ST")))],
                 ["STANLEY CUPS", str(sum(1 for r in done if r["state"] == "champion"))]] if rows else []
        return {"club": self._club(own if own is not None else -1), "facts": [{"k": k, "v": v} for k, v in facts], "rows": rows}

    mine = Property("QVariantMap", lambda self: self._keep("mine", self._make_mine) or {"rows": [], "facts": []}, notify=changed)

    # ------------------------------------------------------------------ cup winners
    def _make_cups(self):
        s, out = self._save, []
        for x in reversed(self._seasons()):
            f = SE.final(s, x["year"])
            if f is None:
                continue
            y, table = x["year"], self._table(x["year"])
            smythe = next(iter(self._awards(y, ("conn_smythe",))), None)
            if smythe:                                           # a narrow column: his points only, the rest in the tooltip
                smythe = {**smythe, "tip": smythe["stat"], "stat": smythe["stat"].split("  ·  ")[-1 if "PTS" in smythe["stat"] else 0]}
            pres, ahl = SE._trophy(s, y, SE.PRESIDENTS), SE.ahl_final(s, y)
            run = SE.playoff_run(s, y, f["winner"])
            row = {"year": y, "label": x["label"], "a": {**self._side(f["winner"], table), "run": run.get("record", "")}, "score": f["score"],
                   "b": self._side(f["loser"], table) if f["loser"] is not None else None, "smythe": smythe,
                   "presidents": self._side(pres, table) if pres is not None else None}
            if ahl:
                t = self.h._team(ahl["winner"])
                row["ahl"] = {**self._club(ahl["winner"]), "name": t.full_name.upper() if t else ""}
            out.append(row)
        return out

    cups = Property("QVariantList", lambda self: self._keep("cups", self._make_cups) or [], notify=changed)

    # ------------------------------------------------------------------ awards
    def _make_awards(self):
        x = self._shown()
        if x is None:
            return {"nhl": [], "ahl": []}
        ahl = [k for k in TITLES if k.startswith("ahl_")]
        nhl = self._awards(x["year"], ALL_AWARDS)
        return {"nhl": nhl, "ahl": self._awards(x["year"], ahl), "title": "AWARD RACES" if any(a["race"] for a in nhl) else "NHL AWARDS"}

    awards = Property("QVariantMap", lambda self: self._keep("awards", self._make_awards) or {"nhl": [], "ahl": []}, notify=changed)

    # ------------------------------------------------------------------ draft classes
    def _make_drafts(self):
        s, own = self._save, self._own()
        cl = SE.draft_classes(s)
        years = sorted(cl)
        if not years:
            return {"years": 0, "label": "", "first": [], "best": [], "mine": []}
        y = self._draft if self._draft in cl else next((v for v in reversed(years) if v > 2026), years[-1])
        i = years.index(y)

        def row(p):
            d, r = FO.draft_info(s, p), self.b.rows[p.rec]
            now = p.team_row if p.team_row is not None else FO.rights_club(s, p)
            ov = r["ovrShown"] or str(r["ovr"])
            return {**self._person(p), "pick": d["pick"], "round": d["round"], "by": self._club(d["teamRow"]), "mine": d["teamRow"] == own,
                    "now": self._club(now) if now is not None else None, "ovr": ov, "age": r["age"] if r["age"] is not None else "",
                    "n": r["ovr"]}
        rows = [row(p) for p in cl[y]]
        best = sorted(rows, key=lambda r: (-int(re.match(r"\d*", r["ovr"])[0] or 0), r["pick"]))[:BEST_NOW]
        return {"years": len(years), "label": str(y), "prev": i > 0, "next": i < len(years) - 1, "count": len(rows),
                "first": [r for r in rows if r["round"] == 1], "best": best, "mine": [r for r in rows if r["mine"]]}

    drafts = Property("QVariantMap", lambda self: self._keep("drafts", self._make_drafts) or {"first": [], "best": [], "mine": []},
                      notify=changed)

    # ------------------------------------------------------------------ trades
    def _make_trades(self):
        d = self.h._league
        if not d:
            return {"rows": [], "loading": self.lg._state == "loading", "mine": self._mine_only, "all": 0, "own": 0}
        s, own, aff = self._save, *RO.org(self._save)
        found = SE.trades(self.b.home.root, self.b.franchise.get("id", ""), s, _v(d["transactions"]["trades"]) or [])
        by = self._by_pid()

        def side(x):
            got = []
            for a in x["received"]:
                if "pid" in a:
                    p = by.get(a["pid"])
                    p = p if p is not None and p.name == a.get("player") else None
                    r = self.b.rows[p.rec] if p is not None else None
                    got.append({**self._person(p, a.get("player")), "ovr": (r["ovrShown"] or str(r["ovr"])) if r else "", "pick": False})
                else:
                    t = self.h._team(a.get("club"))
                    got.append({"rec": -1, "face": "", "name": f"{a.get('year')} ROUND {a.get('round')}", "pos": t.abbr if t else "", "ovr": "",
                                "logo": self.h._club(a.get("club"))["logo"], "pick": True})
            return {"club": self._club(x["club"]), "got": got, "mine": x["club"] in (own, aff)}
        def day(d):
            return f"{RO.date_text(d)}, {d.year}"
        rows = [{"date": day(datetime.date.fromisoformat(t["date"])), "a": side(t["a"]), "b": side(t["b"])} for t in found]
        for r in rows:
            if r["b"]["mine"] and not r["a"]["mine"]:
                r["a"], r["b"] = r["b"], r["a"]
            r["mine"], r["n"] = r["a"]["mine"], max(len(r["a"]["got"]), len(r["b"]["got"]))
        mine = [r for r in rows if r["mine"]]
        return {"rows": mine if self._mine_only else rows, "loading": False, "mine": self._mine_only, "all": len(rows), "own": len(mine)}

    trades = Property("QVariantMap", lambda self: self._keep("trades", self._make_trades) or {"rows": [], "all": 0, "own": 0}, notify=changed)

    # ------------------------------------------------------------------ actions
    @Slot(str)
    def setTab(self, tab):
        if tab in TABS and tab != self._tab:
            self._tab = tab
            self.changed.emit()

    @Slot(int)
    def step(self, d):
        x, ss = self._shown(), self._seasons()
        i = next((i for i, s in enumerate(ss) if x and s["year"] == x["year"]), -1) + d
        if x and 0 <= i < len(ss):
            self.pick(ss[i]["year"])

    @Slot(int)
    def pick(self, year):
        self._year = year
        for k in ("book", "standings", "awards"):
            self._cache.pop(k, None)
        self.changed.emit()

    @Slot(int, str)
    def open(self, year, tab):
        self.pick(year)
        self.setTab(tab)

    @Slot(int)
    def stepDraft(self, d):
        years = sorted(SE.draft_classes(self._save)) if self._save is not None else []
        now = self.drafts.get("label")
        i = next((i for i, y in enumerate(years) if str(y) == now), -1) + d
        if now and 0 <= i < len(years):
            self._draft = years[i]
            self._cache.pop("drafts", None)
            self.changed.emit()

    @Slot(bool)
    def setMineOnly(self, on):
        if on != self._mine_only:
            self._mine_only = on
            self._cache.pop("trades", None)
            self.changed.emit()
