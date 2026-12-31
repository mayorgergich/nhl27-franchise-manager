"""Home screen backend: the whole franchise at a glance (advice only, never writes).

HomeBoard follows the main Backend and reuses what the other boards already read: the League board's standings, leaders
and transaction log, the Awards board's races and the Roster board's alerts, plus the season schedule of the user's club
(nhl27core.schedule). Every list is empty in the pre-season of a new franchise; the page says so. Registered in QML as
`Home`."""
from __future__ import annotations

import datetime

from PySide6.QtCore import Property, QObject, Signal, Slot

from nhl27core import awards as AW
from nhl27core import media as MD
from nhl27core import palette
from nhl27core import roster as RO
from nhl27core import schedule as SC
from app.awards_page import season_label
from app.league_page import _date, _table, _v, _value

SKATERS = [("points", "POINTS"), ("goals", "GOALS"), ("assists", "ASSISTS")]
GOALIES = [("sv_pct", "SV %"), ("gaa", "GAA"), ("wins", "WINS")]
RACES = [("hart", "HART"), ("norris", "NORRIS"), ("vezina", "VEZINA"), ("calder", "CALDER"),
         ("rocket_richard", "ROCKET RICHARD"), ("art_ross", "ART ROSS"), ("selke", "SELKE")]
NEWS = [("injuries", "INJURIES"), ("trades", "TRADES"), ("signings", "SIGNINGS"), ("moves", "MOVES")]
MOVE_WORD = {4: "PLACED ON WAIVERS", 5: "CLAIMED OFF WAIVERS", 6: "CALLED UP", 7: "SENT DOWN"}
# where an alert leads: (page, the word on the row)
ALERT_GO = {"short": ("roster", "ROSTER"), "roster": ("roster", "ROSTER"), "injury": ("roster", "INJURIES"),
            "return": ("roster", "ROSTER"), "move": ("roster", "ROSTER"), "cap": ("contracts", "CAP"),
            "contract": ("contracts", "CONTRACTS"), "morale": ("morale", "MORALE"), "wantsout": ("morale", "MORALE"),
            "demand": ("morale", "MORALE")}
NICK = {"Maple Leafs", "Red Wings", "Blue Jackets", "Golden Knights"}


def ordinal(n: int) -> str:
    return f"{n}{'TH' if 10 <= n % 100 <= 20 else {1: 'ST', 2: 'ND', 3: 'RD'}.get(n % 10, 'TH')}"


def nickname(full: str) -> str:
    words = (full or "").split()
    return " ".join(words[-2:]) if " ".join(words[-2:]) in NICK else (words[-1] if words else "")


def day_text(d: datetime.date) -> str:
    return f"{('MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN')[d.weekday()]}, {RO.date_text(d)}"


class HomeBoard(QObject):
    changed = Signal()                  # everything the league/schedule data feeds
    alertsChanged = Signal()

    def __init__(self, backend, league, awards, roster):
        super().__init__()
        self.b, self.lg, self.aw, self.ro = backend, league, awards, roster
        self._save = None
        self._tabs = {"skaters": "points", "goalies": "sv_pct", "news": "injuries"}
        self._day = None                # the score strip's game day
        self._days: list = []
        self._cal: dict = {}
        self._by_pid: dict = {}
        self._cache: dict = {}
        backend.teamsChanged.connect(self._on_save)              # emitted on every slot load
        league.changed.connect(self._refresh)
        awards.changed.connect(self._refresh)
        backend.dashboardChanged.connect(self._refresh)          # pending edits move the strengths and overalls
        roster.changed.connect(self.alertsChanged)

    # ------------------------------------------------------------------ load
    def _on_save(self):
        s = self.b.save
        if s is None or s is self._save:
            return
        self._save, self._cache, self._cal, self._days, self._day = s, {}, {}, [], None
        self._by_pid = {p.pid: p for p in s.players if p.pid is not None}
        own, _ = RO.org(s)
        try:
            self._cal = SC.build(s, own if own is not None else 0)
            self._days = SC.game_days(s)
            done = [d for d in self._days if d < self._cal["today"]]
            self._day = done[-1] if done else (self._days[0] if self._days else None)
            today = self._cal["today"]                            # results of today's games count once they are played
            if today in self._days and any(g["played"] for g in SC.league_day(s, today)):
                self._day = today
        except Exception:                                        # noqa: BLE001 (the page shows its empty states)
            pass
        self.lg._start()                                         # the league data loads in the background
        self.changed.emit()
        self.alertsChanged.emit()

    def _refresh(self):
        self._cache = {}
        self.changed.emit()

    def _keep(self, name, make):
        """Each list is built once per load and tab, not on every binding."""
        if name not in self._cache:
            try:
                self._cache[name] = make()
            except Exception as e:                               # noqa: BLE001 (one broken list never blanks the page)
                self._cache[name] = None
                print(f"home {name}: {type(e).__name__}: {e}")
        return self._cache[name]

    @property
    def _league(self) -> dict:
        return self.lg._data if self.lg._state == "ready" and self.lg._save is self._save else {}

    # ------------------------------------------------------------------ small helpers
    def _team(self, row):
        t = self._save.teams
        return t[row] if isinstance(row, int) and 0 <= row < len(t) else None

    def _club(self, row) -> dict:
        t = self._team(row)
        return {"row": row, "abbr": t.abbr if t else "", "logo": MD.club_mark(t),
                "name": t.full_name.upper() if t else "", "city": self._city(t),
                "nick": nickname(t.full_name).upper() if t else ""}

    @staticmethod
    def _city(t) -> str:
        """The big name on the banner; the two New York clubs go by their nicknames."""
        c = (t.city or t.full_name).upper() if t else ""
        return nickname(t.full_name).upper() if c == "NEW YORK" else c

    def _row_of(self, abbr) -> int | None:
        return next((t.row for t in self._save.teams[:32] if t.abbr == abbr), None)

    def _person(self, pid) -> dict:
        p = self._by_pid.get(pid)
        return {"rec": p.rec if p else -1, "pos": p.pos if p else "", "face": MD.face_url(self._save, p) if p else ""}

    def _mine(self) -> int | None:
        return RO.org(self._save)[0] if self._save else None

    def _records(self) -> dict:
        d = self._league
        return {r["club"]: r for r in _table(d["standings"]["nhl"])} if d else {}

    # ------------------------------------------------------------------ properties
    def _get_info(self):
        s = self._save
        if s is None:
            return {"ready": False}
        d = self._league
        year = SC.season_start_year(s)
        stats = _v(d["stats"]["regular"]) if d else None
        return {"ready": True, "loading": self.lg._state == "loading", "season": f"{year}-{(year + 1) % 100:02d}",
                "stats": bool(stats), **{k: v for k, v in self._tabs.items()}}

    info = Property("QVariantMap", _get_info, notify=changed)

    def _make_scores(self):
        s, day = self._save, self._day
        if s is None or day is None:
            return {"games": [], "date": "", "label": "SCORES", "prev": False, "next": False}
        own = self._mine()
        out, played = [], False
        for g in SC.league_day(s, day):
            a, h = self._club(g["away"]), self._club(g["home"])
            a["score"], h["score"] = (str(g["ag"]), str(g["hg"])) if g["played"] else ("", "")
            a["lost"], h["lost"] = g["played"] and g["ag"] < g["hg"], g["played"] and g["hg"] < g["ag"]
            played |= g["played"]
            out.append({"away": a, "home": h, "tag": "SO" if g["so"] else "OT" if g["ot"] else "",
                        "mine": own in (g["away"], g["home"])})
        out.sort(key=lambda g: not g["mine"])
        i = self._days.index(day) if day in self._days else 0
        return {"games": out, "date": RO.date_text(day), "label": "SCORES" if played else "GAMES",
                "prev": i > 0, "next": i < len(self._days) - 1}

    scores = Property("QVariantMap", lambda self: self._keep("scores", self._make_scores) or {}, notify=changed)

    def _side(self, row, recs) -> dict:
        t = self._team(row)
        out = {**self._club(row), "colors": palette.banner(t.primary, t.secondary) if t else {}, "record": "", "rank": ""}
        r = recs.get(row)
        if r and r["gp"]:
            div = dict(_v(self._league["standings"]["groups"]["divisions"]) or []).get(r["division"], "")
            out.update(record=f"{r['w']}-{r['l']}-{r['otl']}", points=f"{r['pts']} PTS",
                       rank=f"{ordinal(r['rank_division'])} {div.upper()}")
        x = next((x for x in self.b.dashboard.get("strength", []) if x["row"] == row), None)
        if x:
            out["strength"] = {k: x[k] for k in ("F", "D", "G", "rank")}
        return out

    def _make_hero(self):
        """The big banner: the next game, or (no games left / not scheduled yet) the next date that matters."""
        s, c = self._save, self._cal
        if s is None:
            return {}
        own = self._mine()
        recs = self._records()
        us = self._side(own, recs)
        us["form"] = ["W" if g["win"] else "L" for g in c.get("games", []) if g["played"] and g["stage"] != "PRESEASON"][-5:]
        today = c.get("today")
        nxt = next((g for g in c.get("games", []) if not g["played"] and g["status"] != 2 and g["date"] >= today), None)
        if nxt:
            them = self._side(nxt["opp"], recs)
            them["colors"] = palette.versus(us["colors"], them["colors"])
            bars = []
            a, b = us.get("strength"), them.get("strength")
            for k, label in (("F", "FORWARDS"), ("D", "DEFENSE"), ("G", "GOALIE")) if a and b else ():
                fmt = (lambda v: f"{v:.0f}") if k == "G" else (lambda v: f"{v:.1f}")
                bars.append({"label": label, "a": fmt(a[k]), "b": fmt(b[k]),
                             "share": max(0.12, min(0.88, 0.5 + (a[k] - b[k]) * 0.09))})
            stage = "" if nxt["stage"] == "REGULAR SEASON" else nxt["stage"]
            return {"kind": "game", "us": us, "them": them, "bars": bars, "today": nxt["date"] == today, "stage": stage,
                    "when": f"{day_text(nxt['date'])}  ·  {'HOME' if nxt['home'] else 'AWAY'}"}
        ms = next((m for m in c.get("milestones", []) if (m["end"] or m["date"]) >= today), None) if c else None
        out = {"kind": "date", "us": us, "name": ms["name"] if ms else "", "page": ms["page"] if ms else "",
               "when": day_text(ms["date"]) if ms else "", "until": "", "champ": {}}
        if ms:
            n = (ms["date"] - today).days
            out["until"] = "TODAY" if n == 0 else "NOW" if n < 0 else f"IN {n} DAY{'S' if n != 1 else ''}"
        try:                                                     # this season's Stanley Cup winner (award id 0)
            wins = [w for w in AW.winners(s) if w["awardid"] == 0 and w["league"] == 0]
            w = max(wins, key=lambda w: w["year"]) if wins else None
            if w and season_label(w["year"]) == self.info["season"]:
                out["champ"] = self._club(w["team"])
        except Exception:                                        # noqa: BLE001
            pass
        return out

    hero = Property("QVariantMap", lambda self: self._keep("hero", self._make_hero) or {}, notify=changed)

    def _leaders(self, group, key, n):
        d = self._league
        reg = _v(d["stats"]["regular"]) if d else None
        if not reg:
            return []
        own = self._mine()
        mine = self._team(own).abbr if own is not None else ""
        return [{**self._person(r["pid"]), "rank": r["rank"], "name": (r["name"] or "").upper(), "club": r["club"] or "",
                 "value": _value(key, r["value"]), "mine": bool(mine) and r["club"] == mine}
                for r in _table(reg[group].get(key))[:n]]

    def _top_rated(self, kind):
        """The NHL's highest overalls as the current view shows them (before the first game there are no leaders)."""
        s, own = self._save, self._mine()
        if s is None:
            return []
        rows = sorted((r for r in self.b.rows.values() if r["league"] == "NHL" and r["kind"] == kind),
                      key=lambda r: (-r["ovrS"], r["last"], r["first"]))[:10]
        return [{**self._person(s.by_rec[r["rec"]].pid), "rank": i + 1, "name": r["name"], "club": r["abbr"],
                 "value": r["ovrShown"] or str(r["ovr"]), "mine": s.by_rec[r["rec"]].team_row == own}
                for i, r in enumerate(rows)]

    def _lead_list(self, which, group, tabs):
        key = self._tabs[which]
        rows = self._keep(f"{which}-{key}", lambda: self._leaders(group, key, 10)) or []
        if not rows and self.lg._state != "loading":
            rows = self._keep(f"{which}-top", lambda: self._top_rated("goalie" if which == "goalies" else "skater")) or []
            return {"title": "TOP GOALIES" if which == "goalies" else "TOP SKATERS", "sub": "OVERALL", "tabs": [], "rows": rows}
        return {"title": "GOALIE LEADERS" if which == "goalies" else "SCORING LEADERS", "sub": "", "rows": rows,
                "tabs": [{"key": k, "label": t, "on": k == key} for k, t in tabs]}

    skaters = Property("QVariantMap", lambda self: self._lead_list("skaters", "skater_leaders", SKATERS), notify=changed)
    goalies = Property("QVariantMap", lambda self: self._lead_list("goalies", "goalie_leaders", GOALIES), notify=changed)

    def _make_standings(self):
        recs, own = self._records(), self._mine()
        me = recs.get(own)
        if not me:
            return {"name": "STANDINGS", "rows": []}
        div = dict(_v(self._league["standings"]["groups"]["divisions"]) or []).get(me["division"], "")
        rows = sorted((r for r in recs.values() if r["division"] == me["division"]), key=lambda r: r["rank_division"])
        return {"name": div.upper(), "rows": [
            {**self._club(r["club"]), "rank": r["rank_division"], "gp": r["gp"], "rec": f"{r['w']}-{r['l']}-{r['otl']}",
             "pts": r["pts"], "mine": r["club"] == own, "cut": r["rank_division"] == 3} for r in rows]}

    standings = Property("QVariantMap", lambda self: self._keep("standings", self._make_standings) or {}, notify=changed)

    def _make_races(self):
        races = (self.aw._data or {}).get("races") or {} if self.aw._save is self._save else {}
        out = []
        for key, title in RACES:
            if races.get(key):
                x = races[key][0]
                row = self._row_of(x["club"])
                out.append({**self._person(x["pid"]), "key": key, "title": title, "name": x["name"].upper(),
                            "logo": MD.club_mark(self._team(row)) if row is not None else ""})
        return out

    def _make_dates(self):
        c = self._cal
        out = []
        for m in c.get("milestones", []):
            n = (m["date"] - c["today"]).days
            if n >= 0:
                out.append({"date": RO.date_text(m["date"]), "name": m["name"], "page": m["page"],
                            "until": "TODAY" if n == 0 else f"{n} DAY{'S' if n != 1 else ''}"})
        return out[:12]

    dates = Property("QVariantList", lambda self: self._keep("dates", self._make_dates) or [], notify=changed)

    races = Property("QVariantList", lambda self: self._keep("races", self._make_races) or [], notify=changed)

    def _make_news(self, tab):
        d = self._league
        if not d:
            return []
        own = set(RO.org(self._save))
        out = []
        if tab == "trades":
            for t in _v(d["transactions"]["trades"]) or []:
                for got, other in ((t["a"], t["b"]), (t["b"], t["a"])):
                    names = [(g.get("player") or "").upper() if "player" in g else f"{g['year']} ROUND {g['round']}"
                             for g in got["received"]]
                    first = next((g for g in got["received"] if "player" in g), {})
                    out.append({**self._person(first.get("pid")), "logo": self._club(got["club"])["logo"],
                                "name": ", ".join(names) or "–",
                                "sub": f"{got['abbr']} GET FROM {other['abbr']}", "date": _date(t["date"]),
                                "mine": got["club"] in own or other["club"] in own})
            return out[:20]
        if tab == "injuries":
            days = {r["pid"]: r for c in d["injuries"]["by_club"] for r in _table(c["players"]) if r.get("pid") is not None}
        want = {"injuries": {8, 16}, "signings": {1, 2, 3}, "moves": set(MOVE_WORD)}[tab]
        for r in _table(d["transactions"]["log"]):
            if r["type"] not in want or not r["player"]:
                continue
            det = r["detail"] if isinstance(r.get("detail"), dict) else {}
            if tab == "injuries":
                if r["type"] == 8:                               # under five days
                    continue
                now = days.get(r["pid"])
                kind = f"{(now['type'] or '').upper()} · " if now and now.get("type") else ""
                sub = f"{kind}OUT {det['days']} DAYS" if det.get("days") else f"{kind}OUT"
            elif tab == "signings":
                y = det.get("years")
                sub = f"SIGNED · {y} YEAR{'S' if y != 1 else ''}" if y else "SIGNED"
            else:
                sub = MOVE_WORD[r["type"]]
            out.append({**self._person(r["pid"]), "logo": self._club(r["team"])["logo"], "name": r["player"].upper(),
                        "sub": sub, "date": _date(r["date"]), "mine": r["team"] in own or r["team2"] in own})
            if len(out) >= 20:
                break
        return out

    def _get_news(self):
        tab = self._tabs["news"]
        return {"tabs": [{"key": k, "label": t, "on": k == tab} for k, t in NEWS],
                "rows": self._keep(f"news-{tab}", lambda: self._make_news(tab)) or []}

    news = Property("QVariantMap", _get_news, notify=changed)

    def _get_alerts(self):
        s = self._save
        if s is None or self.ro._save is not s:
            return []
        out = []
        for a in self.ro.alerts:
            page, word = ALERT_GO.get(a["kind"], ("", "PLAYER"))
            p = s.by_rec.get(a["rec"]) if a["rec"] >= 0 else None
            head, _, sub = (a["name"], "", a["text"]) if p else a["text"].partition(": ")
            out.append({"tag": a["tag"], "color": a["color"], "rec": a["rec"], "face": MD.face_url(s, p) if p else "",
                        "name": head, "sub": sub, "page": page, "go": word, "new": a["new"]})
        return out

    alerts = Property("QVariantList", _get_alerts, notify=alertsChanged)

    # ------------------------------------------------------------------ slots
    @Slot(str, str)
    def setTab(self, which, key):
        ok = {"skaters": SKATERS, "goalies": GOALIES, "news": NEWS}.get(which, [])
        if key in [k for k, _ in ok] and self._tabs[which] != key:
            self._tabs[which] = key
            self.changed.emit()

    @Slot(int)
    def stepDay(self, d):
        if self._day in self._days:
            i = max(0, min(len(self._days) - 1, self._days.index(self._day) + d))
            if self._days[i] != self._day:
                self._day = self._days[i]
                self._cache.pop("scores", None)
                self.changed.emit()
