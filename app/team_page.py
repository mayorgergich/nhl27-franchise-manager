"""Team screen backend: one club on a page of its own (advice only, never writes a save).

TeamBoard shows any NHL club, the user's own to begin with: the banner (record, unit strengths, cap, picks), its lines
with their chemistry, top scorers, results and next games, the NHL and AHL rosters with this season's statistics, the
whole schedule by month, its prospects and draft picks, and its jerseys, also those the game's menu leaves out. It reads the save once per club and reuses the Home board's
club helpers and the League board's standings. GAME VIEW: other clubs' players carry the scouts' report, and another
club's morale stays hidden. Registered in QML as `Team`."""
from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from nhl27core import autolines as AL
from nhl27core import chemistry as CH
from nhl27core import frontoffice as FO
from nhl27core import jerseys as JE
from nhl27core import league as LG
from nhl27core import media as MD
from nhl27core import morale as MO
from nhl27core import palette
from nhl27core import roster as RO
from nhl27core import schedule as SC
from app.contracts import ContractsBoard, money
from app.home_page import ordinal
from app.league_page import _v
from app.lines_page import chem_color
from app.player_page import signed, stat_text, stat_values

TABS = [("overview", "OVERVIEW"), ("roster", "ROSTER"), ("schedule", "SCHEDULE"), ("prospects", "PROSPECTS & PICKS"), ("jerseys", "JERSEYS")]
UNITS = [("F", "FORWARDS"), ("D", "DEFENSE"), ("PP", "POWER PLAY"), ("PK", "PENALTY KILL"), ("G", "GOALIES")]
# a unit's players on a 6-column grid, (column, width, box row): wingers either side of the centre, as the game shows them
LAYOUT = {"F": [("LW", 0, 2, 0), ("C", 2, 2, 0), ("RW", 4, 2, 0)],
          "D": [("LD", 0, 3, 0), ("RD", 3, 3, 0)],
          "PP": [("LW", 0, 2, 0), ("C", 2, 2, 0), ("RW", 4, 2, 0), ("LD", 0, 3, 1), ("RD", 3, 3, 1)],
          "PK": [("C", 0, 3, 0), ("LW", 3, 3, 0), ("LD", 0, 3, 1), ("RD", 3, 3, 1)]}
SLOT = ["C", "LW", "RW", "LD", "RD"]                             # chemistry's member slot -> position
PROSPECT_AGE = 23
STAGE_TAG = {"PRESEASON": "PRE", "REGULAR SEASON": "", "ROUND 1": "R1", "ROUND 2": "R2", "CONFERENCE FINAL": "CF", "STANLEY CUP FINAL": "SCF"}


class TeamBoard(QObject):
    changed = Signal()
    jerseysChanged = Signal()                                    # the list; a pick alone keeps it (and its scroll position)
    jerseyChanged = Signal()

    def __init__(self, backend, league, home):
        super().__init__()
        self.b, self.lg, self.h = backend, league, home
        self._save = None
        self._row, self._own_before = -1, None
        self._tab, self._unit, self._league = "overview", "F", "NHL"
        self._jclub, self._jshow, self._jersey = "NHL", "all", ""
        self._cache: dict = {}
        self._per_save: dict = {}
        backend.teamsChanged.connect(self._on_save)              # slot load, pending edits, GAME VIEW
        league.changed.connect(self._refresh)
        self.changed.connect(self.jerseysChanged)
        self.jerseysChanged.connect(self.jerseyChanged)

    # ------------------------------------------------------------------ load
    def _on_save(self):
        s = self.b.save
        if s is None:
            return
        if s is not self._save:
            self._save, self._per_save = s, {}
            own = RO.org(s)[0]
            if not 0 <= self._row < self._n() or own is None or self._own_before != own:
                self._row = own if own is not None else 0
            self._own_before = own
        self._refresh()

    def _refresh(self):
        self._cache = {}
        self.changed.emit()

    def _keep(self, name, make, store=None):
        store = self._cache if store is None else store
        if name not in store:
            try:
                store[name] = make()
            except Exception as e:                               # noqa: BLE001 (one broken list never blanks the page)
                store[name] = None
                print(f"team {name}: {type(e).__name__}: {e}")
        return store[name]

    # ------------------------------------------------------------------ small helpers
    def _n(self) -> int:
        return self._save.db.table("xLuM").cur_records

    @property
    def _t(self):
        return self._save.teams[self._row] if self._save is not None and 0 <= self._row < len(self._save.teams) else None

    def _mine(self) -> bool:
        return self._save is not None and self._row == RO.org(self._save)[0]

    def _aff(self) -> int | None:
        r = self._save.db.table("sbGR").get(self._row, "TxsC") - 1
        return r if 0 <= r < len(self._save.teams) else None

    def _fogged(self) -> bool:
        """GAME VIEW of another club: only what the game itself shows about it."""
        return bool(self.b.view is not None and self.b.view.fogged) and not self._mine()

    def _rights(self) -> list:
        """Unsigned players whose rights the club holds: restricted free agents and draft picks."""
        def make():
            return [p for p in self._save.players if p.team_row is None and FO.rights_club(self._save, p) == self._row]
        return self._keep(f"rights-{self._row}", make, self._per_save) or []

    def _shown_league(self) -> str:
        """The roster in view; a club without that list shows its NHL roster."""
        if self._league == "AHL" and self._aff() is None or self._league == "RIGHTS" and not self._rights():
            return "NHL"
        return self._league

    def _players(self, row) -> list:
        by = self._keep("by_team", self._group, self._per_save) or {}
        return by.get(row, [])

    def _group(self) -> dict:
        out: dict = {}
        for p in self._save.players:
            if p.team_row is not None:
                out.setdefault(p.team_row, []).append(p)
        return out

    def _sched(self) -> dict:
        return self._keep(f"sched-{self._row}", lambda: SC.build(self._save, self._row), self._per_save) or {}

    def _sheet(self) -> dict:
        return self._keep(f"cap-{self._row}", lambda: FO.cap_sheet(self._save, self._row), self._per_save) or {}

    def _ovr(self, rec) -> str:
        r = self.b.rows[rec]
        return r["ovrShown"] or str(r["ovr"])

    def _who(self, p) -> dict:
        r = self.b.rows[p.rec]
        return {"rec": p.rec, "face": MD.face_url(self._save, p), "name": r["name"], "short": RO.short_name(p), "pos": p.pos,
                "type": "GOALIE" if p.kind == "goalie" and not r["type"] else r["type"], "age": r["age"], "ovr": self._ovr(p.rec),
                "edited": r["dOvr"] != 0 and not r["gv"]}

    def _stats(self) -> tuple[dict, dict, int | None]:
        """(skater records, goalie records, season): this season's, or the last one's while no game has been played."""
        sk, gk = self._keep("parsed", lambda: LG._parse(self._save), self._per_save) or ({}, {})
        years = {k[1] for k in list(sk) + list(gk) if k[2] == 0}
        return sk, gk, max(years) if years else None

    def _line(self, p, clubs) -> dict | None:
        """The player's regular-season totals with the given clubs."""
        sk, gk, year = self._stats()
        recs = [r for r in (gk if p.kind == "goalie" else sk).get((p.pid, year, 0), []) if clubs(r["club"])]
        v = stat_values(p.kind, recs) if recs else None
        return v if v and v["gp"] else None

    # ------------------------------------------------------------------ page state
    def _get_info(self):
        if self._save is None or self._t is None:
            return {"ready": False}
        own = RO.org(self._save)[0]
        clubs = sorted((self._save.teams[i] for i in range(self._n())), key=lambda t: t.full_name)
        a = self._aff()
        tabs = [{"key": k, "label": n, "on": k == self._tab} for k, n in TABS]
        lg = [("NHL", "NHL ROSTER")] + ([("AHL", self._save.teams[a].full_name.upper())] if a is not None else [])
        n = len(self._rights())
        lg += [("RIGHTS", f"UNSIGNED  ·  {n}")] if n else []
        on = self._shown_league()
        return {"ready": True, "row": self._row, "mine": self._mine(), "own": own if own is not None else -1, "tab": self._tab,
                "name": self._t.full_name.upper(), "tabs": tabs,
                "leagues": [{"key": k, "label": w, "on": k == on} for k, w in lg],
                "clubs": [{"row": t.row, "abbr": t.abbr, "name": t.full_name.upper(), "logo": MD.club_mark(t),
                           "on": t.row == self._row, "mine": t.row == own} for t in clubs]}

    info = Property("QVariantMap", _get_info, notify=changed)

    # ------------------------------------------------------------------ banner
    def _make_hero(self):
        t = self._t
        if t is None:
            return {}
        s = self._save
        side = self.h._side(self._row, self.h._records())
        strength = self.b.dashboard.get("strength", [])
        x = next((x for x in strength if x["row"] == self._row), None)
        rings = [] if x is None else [
            {"label": n, "text": f"{x[k]:.0f}", "share": max(0.0, min(1.0, (x[k] - 60) / 40)), "rank": ordinal(x["r" + k]),
             "tip": f"{long}: {x[k]:.0f} overall, {ordinal(x['r' + k])} of {len(strength)} clubs."}
            for k, n, long in (("F", "FWD", "Top 12 forwards"), ("D", "DEF", "Top 6 defensemen"), ("G", "GOAL", "Starting goalie"))]
        rec = self._sched().get("record") or {}
        ages = [self.b.rows[p.rec]["age"] for p in self._players(self._row) if self.b.rows[p.rec]["age"] is not None]
        mor = MO.team_morale(s).get(self._row)
        stats = [{"k": "GOALS FOR", "v": str(rec["GF"])}, {"k": "AGAINST", "v": str(rec["GA"])}] if rec.get("GP") else []
        if mor is not None and not self._fogged():
            stats.append({"k": "MORALE", "v": str(mor)})
        if ages:
            stats.append({"k": "AVG AGE", "v": f"{sum(ages) / len(ages):.1f}"})
        bits = [side["record"], side.get("points", ""), side["rank"]] if side["record"] else [self._division()]
        sh = self._sheet()
        now = ContractsBoard._cap_now(sh)
        hurt = [p for p in self._players(self._row) if not RO.healthy(RO.injury(s, p))]
        nhl = [r for r in sh["players"] if r["league"] == "NHL"]
        end = [r for r in nhl if r["expiring"]]
        year = self._next_draft()
        picks = self._picks(year) if year else []
        words = [f"Round {q['round']}" + (f" ({q['from']})" if q["from"] else "") for q in picks]
        facts = [{"k": "CAP SPACE", "v": now["space"], "bad": now["spaceNeg"], "tip": ""},
                 {"k": "PAYROLL", "v": now["payroll"], "bad": False, "tip": ""},
                 {"k": "CAP", "v": money(sh["payroll"]["cap"]), "bad": False, "tip": ""},
                 {"k": "INJURED", "v": str(len(hurt)), "bad": False, "tip": ", ".join(p.name for p in hurt)},
                 {"k": "EXPIRING", "v": str(len(end)), "bad": False, "tip": ", ".join(r["name"] for r in end)}]
        if year:
            facts.append({"k": f"{year} PICKS", "v": str(len(picks)), "bad": False, "tip": ", ".join(words)})
        city = "NEW YORK" if side["city"].endswith(side["nick"]) else side["city"]
        return {"city": city, "nick": side["nick"], "logo": side["logo"],
                "colors": palette.banner(t.primary, t.secondary), "record": "  ·  ".join(b for b in bits if b),
                "rings": rings, "stats": stats, "facts": facts}

    def _division(self) -> str:
        r = self.h._records().get(self._row)
        if not r:
            return ""
        div = dict(_v(self.h._league["standings"]["groups"]["divisions"]) or []).get(r["division"], "")
        return f"{div.upper()} DIVISION" if div else ""

    hero = Property("QVariantMap", lambda self: self._keep("hero", self._make_hero) or {}, notify=changed)

    # ------------------------------------------------------------------ overview: lines
    def _units(self) -> list[dict]:
        s, r = self._save, self._row
        return self._keep(f"units-{r}", lambda: CH.club_lines(s, r) + CH.club_units(s, r), self._per_save) or []

    def _make_lines(self):
        if self._t is None:
            return {"tabs": [], "rows": []}
        s = self._save
        tabs = [{"key": k, "label": n, "on": k == self._unit} for k, n in UNITS]
        rows = []
        if self._unit == "G":
            by = {p.pid: p for p in self._players(self._row)}
            rq = CH.roster_rows(s, self._row)
            for lab, f in (("G1", "g1"), ("G2", "g2")):
                p = next((by[r["playerindex"]] for r in rq if r.get(f) == 1 and r["playerindex"] in by), None)
                if p is None:
                    continue
                v = self._line(p, lambda c: c < self._n())
                facts = [{"k": n, "v": stat_text(k, v[k])} for k, n in (("gp", "GP"), ("w", "WINS"), ("sv_pct", "SAVE %"),
                                                                       ("gaa", "GAA"), ("so", "SHUTOUTS"))] if v else []
                rows.append({"line": lab, "chem": "", "color": "", "share": 0, "boost": "", "deep": 1,
                             "cells": [{**self._who(p), "xf": self._xf(p), "gx": 0, "gw": 6, "gy": 0, "facts": facts}]})
            return {"tabs": tabs, "rows": rows, "slots": 4}
        for u in self._units():
            w = u.get("line") or u.get("unit")
            if w.rstrip("0123456789") != self._unit or (self._unit in ("PP", "PK") and u["index"] > 1):
                continue                                         # two of each, as on the Lines page
            at = {SLOT[m["slot"]]: m for m in u["members"] if 0 <= m.get("slot", -1) < 5}
            cells = []
            for pos, gx, gw, gy in LAYOUT[self._unit]:
                m = at.get(pos)
                p = s.by_rec.get(m["rec"]) if m else None
                cells.append({**(self._who(p) if p else {"rec": -1, "short": "EMPTY", "face": "", "type": "", "ovr": ""}),
                              "xf": self._xf(p) if p else [], "gx": gx, "gw": gw, "gy": gy, "facts": [], "pos": pos})
            full = u["chem"] >= 0
            rows.append({"line": w, "chem": str(u["chem"]) if full else "–", "color": chem_color(u["chem"]) if full else "#8D95A6",
                         "share": max(0, u["chem"]) / 99, "boost": f"{signed(u['boost'])} OVR" if u.get("boost") else "",
                         "deep": 1 + max(c["gy"] for c in cells), "cells": cells})
        return {"tabs": tabs, "rows": rows, "slots": 4}

    def _xf(self, p) -> list[dict]:
        return [{"name": CH.XF_NAMES.get(x, f"X-FACTOR {x}"), "tier": t}
                for x, t in AL.xfactors(self._save.rec_bytes(p, original=True))]

    lines = Property("QVariantMap", lambda self: self._keep("lines", self._make_lines) or {}, notify=changed)

    # ------------------------------------------------------------------ overview: scorers, results, next games
    def _make_scorers(self):
        if self._t is None:
            return {"title": "TOP SCORERS", "sub": "", "rows": []}
        s = self._save
        sk, _, year = self._stats()
        by = self._keep("by_pid", lambda: {p.pid: p for p in s.players if p.pid is not None}, self._per_save) or {}
        out = []
        for (pid, y, ty), recs in sk.items():
            here = [r for r in recs if r["club"] == self._row] if y == year and ty == 0 else []
            p = by.get(pid)
            if not here or p is None:
                continue
            v = stat_values("skater", here)
            if v["gp"]:
                out.append((-v["p"], -v["g"], v["gp"], p, v))
        out.sort(key=lambda x: (x[0], x[1], x[2], x[3].last))
        rows = [{**self._who(p), "rank": i + 1, "value": str(v["p"]), "sub": f"{v['gp']} GP  ·  {v['g']} G  ·  {v['a']} A",
                 "gone": "" if p.team_row == self._row else f"Now with {p.team}" if p.team else "No longer under contract"} for i, (_, _, _, p, v) in enumerate(out[:12])]
        if rows:
            now = SC.season_start_year(s)
            return {"title": "TOP SCORERS", "sub": "" if year == now else RO.season_text(year), "rows": rows}
        best = sorted((p for p in self._players(self._row) if p.kind == "skater"), key=lambda p: (-self.b.rows[p.rec]["ovrS"], p.last))
        return {"title": "TOP SKATERS", "sub": "OVERALL",
                "rows": [{**self._who(p), "rank": i + 1, "value": self._ovr(p.rec), "gone": "",
                          "sub": f"AGE {self.b.rows[p.rec]['age']}"} for i, p in enumerate(best[:12])]}

    scorers = Property("QVariantMap", lambda self: self._keep("scorers", self._make_scorers) or {}, notify=changed)

    def _opp(self, g) -> dict:
        t = self._save.teams[g["opp"]]
        return {"row": t.row, "logo": MD.club_mark(t), "abbr": t.abbr, "name": t.full_name.upper(), "at": "VS" if g["home"] else "@"}

    @staticmethod
    def _tally(games) -> str:
        w = sum(1 for g in games if g["win"])
        ot = sum(1 for g in games if not g["win"] and (g["ot"] or g["so"]))
        return f"{w}-{len(games) - w - ot}-{ot}" if games else ""

    def _make_last(self):
        games = [g for g in self._sched().get("games", []) if g["played"]]
        real = [g for g in games if g["stage"] != "PRESEASON"]
        games = (real or games)[-10:]
        return {"record": self._tally(games), "title": "LAST 10" if len(games) == 10 else "RESULTS", "rows": [
            {**self._opp(g), "score": f"{g['gf']}-{g['ga']}", "win": g["win"], "extra": "SO" if g["so"] else "OT" if g["ot"] else "",
             "date": RO.date_text(g["date"])} for g in games]}

    last = Property("QVariantMap", lambda self: self._keep("last", self._make_last) or {}, notify=changed)

    def _make_next(self):
        c = self._sched()
        today = c.get("today")
        recs = self.h._records()
        out = []
        for g in c.get("games", []):
            if g["played"] or g["status"] == 2 or g["date"] < today:
                continue
            r = recs.get(g["opp"])
            out.append({**self._opp(g), "day": f"{('MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN')[g['date'].weekday()]} {RO.date_text(g['date'])}",
                        "record": f"{r['w']}-{r['l']}-{r['otl']}" if r and r["gp"] else "", "tag": STAGE_TAG.get(g["stage"], g["stage"])})
            if len(out) == 8:
                break
        return out

    next = Property("QVariantList", lambda self: self._keep("next", self._make_next) or [], notify=changed)

    # ------------------------------------------------------------------ roster
    def _make_roster(self):
        if self._t is None:
            return {"skaters": [], "season": ""}
        s = self._save
        which = self._shown_league()
        ahl = which == "AHL"
        who = self._rights() if which == "RIGHTS" else self._players(self._aff() if ahl else self._row)
        n = self._n()
        inside = (lambda c: n <= c < 2 * n) if ahl else (lambda c: c < n)
        groups = {"F": [], "D": [], "G": []}
        for p in sorted(who, key=lambda p: (-self.b.rows[p.rec]["ovrS"], p.last)):
            r = self.b.rows[p.rec]
            v = self._line(p, inside) or {}
            inj = RO.injury(s, p)
            keys = ("gp", "w", "sv_pct", "gaa") if p.kind == "goalie" else ("gp", "g", "a", "p", "pm")
            groups[RO.group(p)].append({**self._who(p), "cells": [stat_text(k, v.get(k)) for k in keys], "cap": r["capText"],
                                        "yrs": str(r["yrs"] or "–"), "hurt": "" if RO.healthy(inj) else RO.injury_text(inj)})
        _, _, year = self._stats()
        return {"season": RO.season_text(year) if year is not None and year != SC.season_start_year(s) else "",
                "forwards": groups["F"], "defense": groups["D"], "goalies": groups["G"]}

    roster = Property("QVariantMap", lambda self: self._keep(f"roster-{self._league}", self._make_roster) or {}, notify=changed)

    # ------------------------------------------------------------------ schedule: one column a month
    def _make_schedule(self):
        c = self._sched()
        if not c:
            return {"months": [], "record": "", "most": 0}
        today, months, first = c["today"], [], True
        for g in c["games"]:
            if g["status"] == 2:                                 # a playoff game that was not needed
                continue
            key = (g["date"].year, g["date"].month)
            if not months or months[-1]["key"] != key:
                months.append({"key": key, "name": RO.date_text(g["date"]).split()[0], "all": [], "games": []})
            is_next = first and not g["played"] and g["date"] >= today
            first = first and not is_next
            months[-1]["all"].append(g)
            months[-1]["games"].append({
                **self._opp(g), "day": str(g["date"].day), "wd": ("MO", "TU", "WE", "TH", "FR", "SA", "SU")[g["date"].weekday()],
                "played": g["played"], "win": bool(g["win"]), "score": f"{g['gf']}-{g['ga']}" if g["played"] else "",
                "extra": "SO" if g["so"] else "OT" if g["ot"] else "", "next": is_next, "b2b": g["b2b"],
                "tag": STAGE_TAG.get(g["stage"], g["stage"])})
        out = [{"name": m["name"], "games": m["games"],
                "record": self._tally([g for g in m["all"] if g["played"] and g["stage"] != "PRESEASON"])} for m in months]
        r = c.get("record") or {}
        return {"months": out, "most": max((len(m["games"]) for m in out), default=0), "season": c["season"],
                "record": f"{r.get('W', 0)}-{r.get('L', 0)}-{r.get('OTL', 0)}" if r.get("GP") else ""}

    schedule = Property("QVariantMap", lambda self: self._keep("schedule", self._make_schedule) or {}, notify=changed)

    # ------------------------------------------------------------------ prospects and picks
    def _make_prospects(self):
        if self._t is None:
            return []
        s, aff = self._save, self._aff()
        out = []
        for p in s.players:
            r = self.b.rows[p.rec]
            rights = p.team_row is None and FO.rights_club(s, p) == self._row and FO.rights_kind(s, p) == "DRAFT"
            if not rights and not (aff is not None and p.team_row == aff and r["age"] is not None and r["age"] <= PROSPECT_AGE):
                continue
            d = FO.draft_info(s, p)
            out.append((-r["ovrS"], p.last, {
                **self._who(p), "where": "UNSIGNED" if rights else s.teams[aff].abbr, "unsigned": rights,
                "proj": "?" if r["gv"] else str(r["proj"]), "tier": r["tierShown"] or r["tierText"], "acc": r["accShown"] or r["accText"],
                "draft": f"{d['year']}  ·  ROUND {d['round']}  ·  #{d['pick']}" if d else "UNDRAFTED",
                "via": d["team"] if d and d["teamRow"] != self._row else ""}))
        out.sort(key=lambda x: (x[0], x[1]))
        return [x[2] for x in out]

    prospects = Property("QVariantList", lambda self: self._keep("prospects", self._make_prospects) or [], notify=changed)

    def _open_drafts(self) -> list[int]:
        return [d["year"] for d in self._keep("drafts", lambda: FO.draft_years(self._save), self._per_save) or [] if not d["done"]]

    def _next_draft(self) -> int | None:
        years = self._open_drafts()
        return years[0] if years else None

    def _picks(self, year) -> list[dict]:
        """The club's picks of that draft; the next one's numbers follow today's standings."""
        def make():
            if year == self._next_draft():
                return FO.projected_picks(self._save, self._row, year)[0]
            return FO.team_picks(self._save, self._row, year)
        return self._keep(f"picks-{self._row}-{year}", make, self._per_save) or []

    def _make_picks(self):
        if self._t is None:
            return []
        out = []
        for year in self._open_drafts():
            picks = self._picks(year)
            near = year == self._next_draft() and any(q.get("projected") or q.get("final") for q in picks)
            cells = []
            for rnd in range(1, FO.DRAFT_ROUNDS + 1):
                cells.append([{"logo": MD.club_mark(self._save.teams[q["orig"]]), "own": q["orig"] == self._row,
                               "num": f"#{q['pick']}" if near else ""} for q in picks if q["round"] == rnd])
            out.append({"year": str(year), "count": len(picks), "cells": cells})
        return out

    picks = Property("QVariantList", lambda self: self._keep("picks", self._make_picks) or [], notify=changed)

    # ------------------------------------------------------------------ jerseys
    def _make_jerseys(self):
        """The jerseys of the club or its farm club: in the game's menu, in no menu, or both."""
        if self._t is None:
            return {"rows": [], "clubs": [], "tabs": [], "club": ""}
        a = self._aff()
        teams = [("NHL", self._t)] + ([("AHL", self._save.teams[a])] if a is not None else [])
        lists = {k: JE.club(t.full_name) for k, t in teams}
        on = self._jclub if lists.get(self._jclub) else "NHL"
        every = lists[on]
        groups = {"all": every, "menu": [j for j in every if not j["hidden"]], "hidden": [j for j in every if j["hidden"]]}
        rows = [{**j, "id": j["key"], "pic": MD.jersey_url(j["key"])} for j in groups[self._jshow]]
        return {"clubs": [{"key": k, "label": t.full_name.upper(), "on": k == on} for k, t in teams if lists[k]],
                "tabs": [{"key": k, "label": f"{n}  ·  {len(groups[k])}", "on": k == self._jshow}
                         for k, n in (("all", "ALL"), ("menu", "IN THE GAME'S MENU"), ("hidden", "HIDDEN"))],
                "rows": rows, "club": dict(teams)[on].full_name}

    jerseys = Property("QVariantMap", lambda self: self._keep("jerseys", self._make_jerseys) or {}, notify=jerseysChanged)

    def _get_jersey(self):
        """The jersey shown large: the picked one, or the first of the list."""
        rows = self.jerseys.get("rows") or []
        at = next((i for i, j in enumerate(rows) if j["key"] == self._jersey), 0)
        return {**rows[at], "big": MD.jersey_url(rows[at]["key"], True), "count": f"{at + 1} / {len(rows)}"} if rows else {}

    jersey = Property("QVariantMap", _get_jersey, notify=jerseyChanged)

    # ------------------------------------------------------------------ slots
    @Slot(int)
    def select(self, row):
        if self._save is not None and 0 <= row < self._n() and row != self._row:
            self._row = row
            self._refresh()

    @Slot(str)
    def setTab(self, tab):
        if tab in [k for k, _ in TABS] and tab != self._tab:
            self._tab = tab
            self._refresh()

    @Slot(str)
    def setUnit(self, unit):
        if unit in [k for k, _ in UNITS] and unit != self._unit:
            self._unit = unit
            self._cache.pop("lines", None)
            self.changed.emit()

    @Slot(str)
    def setLeague(self, league):
        if league in ("NHL", "AHL", "RIGHTS") and league != self._league:
            self._league = league
            self.changed.emit()

    def _list_jerseys(self):
        self._cache.pop("jerseys", None)
        self.jerseysChanged.emit()

    @Slot(str)
    def setJerseyClub(self, league):
        if league in ("NHL", "AHL") and league != self._jclub:
            self._jclub = league
            self._list_jerseys()

    @Slot(str)
    def setJerseyShow(self, which):
        if which in ("all", "menu", "hidden") and which != self._jshow:
            self._jshow = which
            self._list_jerseys()

    @Slot(str)
    def pickJersey(self, key):
        self._jersey = key
        self.jerseyChanged.emit()
