"""Player screen backend: one player on a page of his own (advice only, never writes a save).

PlayerBoard shows the main Backend's selected player: the banner, his growth over the franchise (nhl27core.growthlog: the
overall and projected overall of every save the manager has opened, one point per in-game date), season statistics, the
contract, his lines and fit, and morale for the user's own organisation. Editing stays in the Backend: the page's rating
boxes, growth target and potential call it directly. GAME VIEW: a fogged player's banner carries the scouts' report and
his growth, statistics rank and exact values stay hidden. Registered in QML as `Player`."""
from __future__ import annotations

import datetime
import threading

from PySide6.QtCore import Property, QObject, Signal, Slot

from nhl27core import chemistry as CH
from nhl27core import frontoffice as FO
from nhl27core import growthlog as GL
from nhl27core import league as LG
from nhl27core import media as MD
from nhl27core import morale as MO
from nhl27core import palette
from nhl27core import ratings as R
from nhl27core import roster as RO
from nhl27core import schedule as SC
from nhl27core import tacfit as TF
from app.backend import CATS
from app.contracts import CLAUSE_SHORT, money
from app.home_page import ordinal
from app.league_page import _table, _v
from app.lines_page import chem_color
from app.morale_page import BAND_COLOR

TABS = [("overview", "OVERVIEW"), ("ratings", "RATINGS"), ("stats", "STATISTICS"), ("growth", "GROWTH"),
        ("contract", "CONTRACT"), ("lines", "LINES & FIT"), ("morale", "MORALE")]
MARKS = {"REGULAR SEASON STARTS": "SEASON", "TRADE DEADLINE": "DEADLINE", "PLAYOFFS START": "PLAYOFFS",
         "NHL ENTRY DRAFT": "DRAFT"}
SKATER_COLS = [("gp", "GP"), ("g", "G"), ("a", "A"), ("p", "PTS"), ("pm", "+/-"), ("pim", "PIM"), ("sog", "SHOTS"),
               ("sh_pct", "SH %"), ("toi_gp", "TOI / GP"), ("fo_pct", "FO %")]
GOALIE_COLS = [("gp", "GP"), ("w", "W"), ("l", "L"), ("otl", "OTL"), ("so", "SO"), ("sa", "SHOTS"), ("ga", "GA"),
               ("sv_pct", "SV %"), ("gaa", "GAA")]
RANKS = {"skater": [("p", "POINTS", True), ("g", "GOALS", True), ("a", "ASSISTS", True), ("pm", "PLUS / MINUS", True),
                    ("sog", "SHOTS", True), ("toi_gp", "ICE TIME", True)],
         "goalie": [("w", "WINS", True), ("sv_pct", "SAVE %", True), ("gaa", "GAA", False), ("so", "SHUTOUTS", True)]}


def month(d: str) -> str:
    x = datetime.date.fromisoformat(d)
    return f"{RO.date_text(x).split()[0]} {x.year}"


def signed(v: int) -> str:
    return f"+{v}" if v > 0 else str(v)


def stat_text(key, v) -> str:
    if v is None:
        return "–"
    if key == "toi_gp":
        return f"{v // 60}:{v % 60:02d}"
    if key == "sv_pct":
        return f"{v:.3f}".lstrip("0") if v < 1 else "1.000"
    if key == "gaa":
        return f"{v:.2f}"
    if key in ("sh_pct", "fo_pct"):
        return f"{v:.1f}"
    return signed(v) if key == "pm" else str(v)


class PlayerBoard(QObject):
    changed = Signal()
    logReady = Signal(object)

    def __init__(self, backend, league):
        super().__init__()
        self.b, self.lg = backend, league
        self._save = None
        self._tab = "overview"
        self._cache: dict = {}
        self._per_save: dict = {}
        self._log: dict = {"players": {}, "marks": []}
        self.logReady.connect(self._on_log)
        backend.teamsChanged.connect(self._on_save)              # emitted on every slot load
        backend.cardLayoutChanged.connect(self._refresh)
        backend.cardValuesChanged.connect(self._refresh)
        league.changed.connect(self._refresh)

    # ------------------------------------------------------------------ load
    def _on_save(self):
        s = self.b.save
        if s is None:
            return
        if s is not self._save:
            self._save, self._per_save, self._log = s, {}, {"players": {}, "marks": []}
            args = (s, self.b.home, self.b.franchise.get("id", ""), self.b.slot, self.b.save_dir, self.b.base_hash,
                    self.b.base_c)
            threading.Thread(target=self._log_worker, args=args, daemon=True).start()
        self._refresh()

    def _marks(self, s) -> list:
        own, _ = RO.org(s)
        return [(m["date"].isoformat(), MARKS[m["name"]]) for m in SC.build(s, own if own is not None else 0)["milestones"]
                if m["name"] in MARKS]

    def _log_worker(self, s, home, fid, slot, save_dir, h, base):
        """Add this save (and the franchise's snapshots not added yet) to the growth log, then read it."""
        try:
            have = GL.known(home.root, fid)
            for m in reversed(home.copies("snapshots", slot, save_dir, franchise=fid)):          # oldest first
                if m.get("hash") and m["hash"] not in have and m["hash"] != h:
                    try:
                        old = type(s)(home_path(m, slot))
                        GL.record(home.root, fid, old, m["hash"], CATS, self._marks(old))
                    except Exception:                            # noqa: BLE001 (a damaged copy never stops the rest)
                        continue
            GL.record(home.root, fid, s, h, CATS, self._marks(s), calc=lambda p: base[p.rec])
            out = GL.load(home.root, fid, s.date.isoformat() if s.date else "")
        except Exception as e:                                   # noqa: BLE001 (no history is no reason to fail a load)
            print(f"growth log: {type(e).__name__}: {e}")
            out = {"players": {}, "marks": []}
        self.logReady.emit((s, out))

    @Slot(object)
    def _on_log(self, payload):
        s, out = payload
        if s is self._save:
            self._log = out
            self._refresh()

    def _refresh(self):
        self._cache = {}
        self.changed.emit()

    def _keep(self, name, make, store=None):
        store = self._cache if store is None else store
        if name not in store:
            try:
                store[name] = make()
            except Exception as e:                               # noqa: BLE001 (one broken part never blanks the page)
                store[name] = None
                print(f"player {name}: {type(e).__name__}: {e}")
        return store[name]

    @property
    def _p(self):
        s = self._save
        return s.by_rec.get(self.b._sel) if s is not None and s is self.b.save and self.b._sel in self.b.rows else None

    # ------------------------------------------------------------------ shared lookups
    def _own(self, p) -> bool:
        return p.team_row is not None and p.team_row in set(RO.org(self._save))

    def _club_page(self, t) -> int:
        """The NHL club whose team page shows this club: itself, or an AHL club's parent (-1 for no club)."""
        if t is None:
            return -1
        sb, n = self._save.db.table("sbGR"), self._save.db.table("xLuM").cur_records
        return t.row if t.row < n else next((i for i in range(n) if sb.get(i, "TxsC") - 1 == t.row), -1)

    def _units(self, club) -> list[dict]:
        """The club's lines and special-teams units (NHL clubs only), once per save."""
        s = self._save
        if club is None or club >= 32:
            return []
        return self._keep(f"units-{club}", lambda: CH.club_lines(s, club) + CH.club_units(s, club), self._per_save) or []

    @staticmethod
    def _unit_word(u: dict) -> str:
        w = u.get("line") or u.get("unit")
        return {"F": "LINE", "D": "PAIR"}[w[0]] if w[:1] in "FD" else w

    def _history(self, p) -> list[list]:
        """[[date, overall, projected, cat1..], ...] with the shown save's (and the pending edits') values last."""
        rows = list(self._log["players"].get(GL.key(p)) or [])
        if self._save.date is not None:
            c = self.b.eff_c[p.rec]
            g = (self.b.cardValues or {}).get("growth") or {}
            proj = g["target"] if g.get("available") else self._save.projected_overall(p)
            now = [self._save.date.isoformat(), c["FLFh"], proj] + [c[k] for k in CATS[p.kind]]
            rows = [r for r in rows if r[0] < now[0]] + [now]
        return rows

    # ------------------------------------------------------------------ banner
    def _make_info(self):
        p = self._p
        if p is None:
            return {"ready": False}
        s, r, cv = self._save, self.b.rows[p.rec], self.b.cardValues or {}
        gv = cv.get("gv") or {}
        t = s.teams[p.team_row] if p.team_row is not None else None
        rc = FO.rights_club(s, p) if t is None else None
        shown = t or (s.teams[rc] if rc is not None else None)
        bits = [f"#{p.jersey}" if p.jersey else "", p.pos, f"AGE {r['age']}" if r["age"] is not None else "", r["type"]]
        ev = next((u for u in self._units(p.team_row) if u.get("line") and any(m["rec"] == p.rec for m in u["members"])), None)
        if ev:
            bits.append(f"{ordinal(ev['index'] + 1)} {self._unit_word(ev)}" + (f" · CHEM {ev['chem']}" if ev["chem"] >= 0 else ""))
        tags = []
        inj = RO.injury(s, p)
        if not RO.healthy(inj):
            tags.append({"text": f"{inj['name']} · BACK {RO.date_text(inj['back'])}" if inj.get("back") else inj["name"],
                         "color": "#FF5A5A"})
        form = self.b._form_text(p)
        if form:
            tags.append({"text": form, "color": "#FF8A3D" if form.startswith("HOT") else "#5AB8FF"})
        if r["rights"]:
            tags.append({"text": f"{r['rights']} RIGHTS", "color": "#C9A0FF"})
        if not gv and r["retire"] >= 1:
            tags.append({"text": f"MAY RETIRE {r['retire']} %", "color": "#FFB547"})
        hist = self._history(p)
        since = {}
        if not gv and len(hist) > 1:
            since = {"d": cv["ovr"] - hist[0][1], "when": month(hist[0][0])}
        ceil = s.ceiling_now(p) if not gv else None
        facts = [["POTENTIAL", r["tierShown"] or r["tierText"]], ["CONFIDENCE", r["accShown"] or r["accText"]],
                 ["TRADE VALUE", gv["tv"] if gv else str(r["tv"])], ["CEILING", "?" if gv else str(ceil) if ceil else "–"],
                 ["CAP HIT", r["capText"]], ["TERM", f"{r['yrs']} YEAR{'S' if r['yrs'] != 1 else ''}" if r["yrs"] else "–"]]
        recs = self.b.model.recs
        at = recs.index(p.rec) if p.rec in recs else -1
        own = self._own(p)
        return {"ready": True, "rec": p.rec, "first": p.first.upper(), "last": p.last.upper(), "jersey": str(p.jersey or ""),
                "face": MD.face_url(s, p), "team": shown.full_name.upper() if shown else "NO CLUB", "club": self._club_page(shown), "logo": MD.club_mark(shown),
                "colors": palette.banner(shown.primary, shown.secondary) if shown else palette.banner("#2B3140", "#1A1E28"),
                "bits": [b for b in bits if b], "tags": tags, "ovr": gv.get("ovr") or str(cv.get("ovr", "")),
                "d": 0 if gv else cv.get("d", 0), "old": cv.get("old", 0), "since": since, "facts": facts, "gv": bool(gv),
                "own": own, "kind": p.kind, "tab": self._tab, "pending": bool(cv.get("pending")),
                "place": f"{at + 1} OF {len(recs)}" if at >= 0 else "", "prev": at > 0, "next": 0 <= at < len(recs) - 1,
                "tabs": [{"key": k, "label": n, "on": k == self._tab} for k, n in TABS if k != "morale" or own]}

    info = Property("QVariantMap", lambda self: self._keep("info", self._make_info) or {"ready": False}, notify=changed)

    # ------------------------------------------------------------------ growth
    def _make_growth(self):
        p = self._p
        gv = (self.b.cardValues or {}).get("gv") or {}
        if p is None or gv:                                      # fogged: only the scouts' star grades
            cells = gv.get("v") or {}
            return {"hidden": p is not None, "points": [], "rows": [], "names": [],
                    "cats": [{"name": R.label(p.kind, k).upper(), "value": cells[k]["bar"], "was": cells[k]["bar"], "d": 0,
                              "text": cells[k]["text"] + (" ★" if cells[k]["text"] != "?" else "")}
                             for k in CATS[p.kind] if k in cells] if p is not None else []}
        hist = self._history(p)
        d0, d1 = (datetime.date.fromisoformat(hist[i][0]) for i in (0, -1)) if hist else (None, None)
        if not hist:
            return {"hidden": False, "points": [], "rows": [], "cats": []}
        lo_d, span = d0, max(1, (d1 - d0).days)
        pts = [{"t": (datetime.date.fromisoformat(h[0]) - lo_d).days / span if len(hist) > 1 else 0.5, "ovr": h[1],
                "proj": h[2], "date": RO.date_text(datetime.date.fromisoformat(h[0])) + f", {h[0][:4]}"} for h in hist]
        vals = [v for h in hist for v in h[1:3]]
        lo, hi = min(vals) - 1, max(vals) + 2
        step = max(1, -(-(hi - lo) // 5))
        lo -= (lo % step) if step > 1 else 0
        hi = lo + step * -(-(hi - lo) // step)
        marks = [{"t": (datetime.date.fromisoformat(d) - lo_d).days / span, "text": w} for d, w in self._log["marks"]
                 if len(hist) > 1 and hist[0][0] <= d <= hist[-1][0]]
        names = [R.label(p.kind, k).upper() for k in CATS[p.kind]]
        first, last = hist[0], hist[-1]
        cats = [{"name": n, "text": str(last[3 + i]), "value": last[3 + i], "was": first[3 + i], "d": last[3 + i] - first[3 + i]}
                for i, n in enumerate(names)]
        rows = []
        for i in range(len(hist) - 1, -1, -1):                   # newest first, each with its change from the one before
            h, q = hist[i], hist[i - 1] if i else None
            rows.append({"date": pts[i]["date"], "cells": [{"v": v, "d": v - q[1 + j] if q else 0} for j, v in enumerate(h[1:])]})
        return {"hidden": False, "points": pts, "marks": marks, "lo": lo, "hi": hi, "step": step, "cats": cats,
                "since": month(first[0]) if len(hist) > 1 else "", "names": names, "rows": rows}

    growth = Property("QVariantMap", lambda self: self._keep("growth", self._make_growth) or {}, notify=changed)

    def _make_outlook(self):
        """What comes next for him: the season-end forecast and the June review (the game's own rules, estimates)."""
        p = self._p
        if p is None or (self.b.cardValues or {}).get("gv"):
            return []
        s, r = self._save, self.b.rows[p.rec]
        out = [{"k": "PROJECTED", "v": str(r["proj"]), "sub": ""}]
        if r["fc"] >= 0:
            out.append({"k": "SEASON END", "v": str(r["fc"]), "d": r["fcGain"], "sub": r["fcFlag"], "est": True})
        c = s.ceiling_now(p)
        out.append({"k": "CEILING", "v": str(c) if c else "–", "sub": ""})
        if r["retire"] >= 1:
            out.append({"k": "MAY RETIRE", "v": f"{r['retire']} %", "sub": "", "est": True})
        return out

    outlook = Property("QVariantList", lambda self: self._keep("outlook", self._make_outlook) or [], notify=changed)

    # ------------------------------------------------------------------ statistics
    def _lines_of(self, p) -> list[dict]:
        """His seasons in the save, newest first: one row per season, club and stage."""
        s = self._save
        sk, gk = self._keep("parsed", lambda: LG._parse(s), self._per_save) or ({}, {})
        src, cols = (gk, GOALIE_COLS) if p.kind == "goalie" else (sk, SKATER_COLS)
        groups: dict[tuple, list] = {}
        for (pid, year, ty), recs in src.items():
            if pid != p.pid or not (ty == 0 or 4 <= ty <= 7):
                continue
            for rec in recs:
                groups.setdefault((year, ty != 0, rec["club"]), []).append(rec)
        out = []
        for (year, po, club), recs in sorted(groups.items(), key=lambda x: (-x[0][0], x[0][1], -sum(r["gp"] for r in x[1]))):
            v = stat_values(p.kind, recs)
            if not v["gp"]:
                continue
            t = s.teams[club] if 0 <= club < len(s.teams) else None
            out.append({"season": RO.season_text(year), "year": year, "po": po, "stage": "PLAYOFFS" if po else "REGULAR SEASON",
                        "abbr": t.abbr if t else "", "logo": MD.club_mark(t), "league": t.league if t else "", "raw": v,
                        "cells": [stat_text(k, v[k]) for k, _ in cols]})
        return out

    def _make_stats(self):
        p = self._p
        if p is None:
            return {"rows": [], "cols": [], "boxes": [], "ranks": []}
        rows = self._lines_of(p)
        out = {"cols": [n for _, n in (GOALIE_COLS if p.kind == "goalie" else SKATER_COLS)], "boxes": [], "ranks": [],
               "season": ""}
        reg = [r for r in rows if not r["po"]]
        if reg:                                                  # the overview strip: his latest regular season
            y, lg = reg[0]["year"], reg[0]["league"]
            v = reg[0]["raw"]
            same = [r for r in reg if r["year"] == y and r["league"] == lg]
            if len(same) > 1:                                    # traded: both clubs together
                v = combine(p.kind, [r["raw"] for r in same])
            out["season"] = reg[0]["season"]
            sub = "REGULAR SEASON" if lg == "NHL" else f"{lg} REGULAR SEASON"
            if p.kind == "goalie":
                keys = [("w", "WINS"), ("l", "LOSSES"), ("sv_pct", "SAVE %"), ("gaa", "GAA"), ("so", "SHUTOUTS"), ("sa", "SHOTS")]
            else:
                keys = [("g", "GOALS"), ("a", "ASSISTS"), ("p", "POINTS"), ("pm", "+/-"), ("sog", "SHOTS"), ("toi_gp", "TOI / GP")]
            out["boxes"] = [{"k": out["season"], "v": f"{v['gp']} GP", "sub": sub, "good": 0}] + [
                {"k": n, "v": stat_text(k, v[k]), "good": (v[k] > 0) - (v[k] < 0) if k == "pm" else 0,
                 "sub": f"{v['sh_pct']:.1f} %" if k == "sog" and v.get("sh_pct") is not None else ""} for k, n in keys]
        for r in rows:
            r.pop("raw")
        out["rows"] = rows
        out["ranks"] = self._ranks(p)
        return out

    def _ranks(self, p) -> list[dict]:
        """Where he stands in the NHL's regular season (the League board's statistics)."""
        d = self.lg._data if self.lg._state == "ready" and self.lg._save is self._save else {}
        reg = _v(d["stats"]["regular"]) if d else None
        if not reg:
            return []
        pool = _table(reg["goalies" if p.kind == "goalie" else "skaters"])
        if p.kind == "goalie":
            need = _v(reg["minimum_gp_goalie_leaders"])
            pool = [r for r in pool if r["gp"] >= need or r["pid"] == p.pid]
        me = next((r for r in pool if r["pid"] == p.pid), None)
        if me is None:
            return []
        out = []
        for k, name, desc in RANKS[p.kind]:
            if me[k] is None:
                continue
            better = sum(1 for r in pool if r[k] is not None and (r[k] > me[k] if desc else r[k] < me[k]))
            out.append({"name": name, "value": stat_text(k, me[k]), "rank": better + 1, "of": len(pool),
                        "bar": 1 - better / max(1, len(pool))})
        return out

    stats = Property("QVariantMap", lambda self: self._keep("stats", self._make_stats) or {}, notify=changed)

    # ------------------------------------------------------------------ contract
    def _make_contract(self):
        p = self._p
        if p is None:
            return {}
        s = self._save
        r = self.b.rows[p.rec]
        ct = FO.contract(s, p)
        signed_ = r["cap"] > 0 or (p.team_row is not None and ct["years"])
        year = SC.season_start_year(s)
        age = r["age"]
        seasons = []
        for i in range(ct["years"] if signed_ else 0):
            c = next((c for c in ct["clauses"] if c["year"] == i), None)
            seasons.append({"season": RO.season_text(year + i), "age": f"AGE {age + i}" if age is not None else "",
                            "hit": money(ct["capHit"]),
                            "clause": CLAUSE_SHORT.get(c["type"], c["name"]).rstrip("?") if c else "",
                            "teams": f"{c['teams']} TEAMS" if c and c["teams"] else ""})
        w = RO.waiver(s, p)
        wt, sub = ("REQUIRED", "") if w["required"] else ("EXEMPT", "")
        if w["why"] == "EXEMPT" and w["from"]:
            sub = "UNTIL " + RO.season_text(w["from"])
        elif not w["required"]:
            sub = w["why"]
        facts = [{"k": "CAP HIT", "v": money(ct["capHit"]) if signed_ else "UNSIGNED", "sub": ""},
                 {"k": "TERM", "v": f"{ct['years']} YEAR{'S' if ct['years'] != 1 else ''}" if signed_ else "–",
                  "sub": f"THROUGH {RO.season_text(year + ct['years'] - 1)}" if signed_ and ct["years"] else ""},
                 {"k": "TOTAL", "v": money(ct["capHit"] * ct["years"]) if signed_ else "–", "sub": ""},
                 {"k": "WAIVERS", "v": wt, "sub": sub}]
        gv = (self.b.cardValues or {}).get("gv") or {}
        facts.append({"k": "TRADE VALUE", "v": gv["tv"] if gv else f"{r['tv']} %", "sub": ""})
        return {"seasons": seasons, "facts": facts, "own": self._own(p), "nhl": p.league == "NHL"}

    contract = Property("QVariantMap", lambda self: self._keep("contract", self._make_contract) or {}, notify=changed)

    # ------------------------------------------------------------------ lines & fit
    def _make_lines(self):
        p = self._p
        if p is None:
            return {"units": [], "dims": []}
        s = self._save
        units = []
        for u in self._units(p.team_row):
            if not any(m["rec"] == p.rec for m in u["members"]):
                continue
            w = u.get("line") or u.get("unit")
            name = f"{ordinal(u['index'] + 1)} {self._unit_word(u)}" if w[0] in "FD" else \
                f"{'POWER PLAY' if w.startswith('PP') else 'PENALTY KILL'} {u['index'] + 1}"
            units.append({"name": name, "chem": str(u["chem"]) if u["chem"] >= 0 else "–",
                          "color": chem_color(u["chem"]) if u["chem"] >= 0 else "#8D95A6",
                          "boost": f"{signed(u['boost'])} OVR" if u.get("boost") else "",
                          "mates": [{"rec": m["rec"], "name": RO.short_name(s.players[m["rec"]]), "ovr": self.b.rows[m["rec"]]["ovrShown"] or str(m["ovr"]),
                                     "face": MD.face_url(s, s.players[m["rec"]]), "me": m["rec"] == p.rec, "share": m["c"]}
                                    for m in u["members"]]})
        out = {"units": units, "dims": [], "fit": {}, "xf": []}
        club = RO.org(s)[0]
        if not self.b.rows[p.rec]["fitHidden"] and club is not None:
            f = TF.player_fit(s, p, club, True)
            if f:
                out["fit"] = {"value": f["fit"], "label": f["label"], "line": f["short"],
                              "byLine": [{"line": f"L{i + 1}", "v": v, "on": f["short"] == f"L{i + 1}"}
                                         for i, v in enumerate(f["byLine"])] if len(set(f["byLine"])) > 1 else []}
                out["dims"] = [{"dim": d["dim"], "player": d["player"], "coach": d["coach"], "value": d["value"],
                                "color": {"GOOD": "#3DDC7A", "OKAY": "#FFB547"}.get(d["label"], "#FF5A5A")} for d in f["dims"]]
        return out

    lines = Property("QVariantMap", lambda self: self._keep("lines", self._make_lines) or {}, notify=changed)

    # ------------------------------------------------------------------ morale (your organisation only)
    def _make_morale(self):
        p = self._p
        if p is None or not self._own(p):
            return {}
        s = self._save
        x = MO.player(s, p)
        g = x["games"]
        return {"rec": p.rec, "morale": x["morale"], "band": x["band"], "color": BAND_COLOR[x["band"]],
                "effect": f"{signed(x['effect'])} OVERALL" if x["effect"] else "", "bad": x["effect"] < 0,
                "parts": [{"name": q["name"], "value": q["value"], "weight": f"{q['weight']} %"} for q in x["parts"]],
                "personality": x["personality"], "demand": x["demand"]["text"], "asked": x["demand"]["state"] not in ("eligible", "no"),
                "games": [["WIN", signed(g["win"])], ["LOSS", signed(g["loss"])], ["OT LOSS", signed(g["otl"])]],
                "nhl": p.league == "NHL",
                "log": [{"date": e["date"], "text": e["text"] + (f" ({e['friend']})" if e["friend"] else ""), "part": e["part"],
                         "delta": signed(e["delta"]), "down": e["delta"] < 0} for e in MO.log_rows(s, p.pid)],
                "friends": [f"{f['short']} ({f['team']})" if f["team"] else f["short"] for f in MO.friends(s, p.pid)]}

    morale = Property("QVariantMap", lambda self: self._keep("morale", self._make_morale) or {}, notify=changed)

    # ------------------------------------------------------------------ slots
    @Slot(str)
    def setTab(self, tab):
        if tab in [k for k, _ in TABS] and tab != self._tab:
            self._tab = tab
            self._refresh()

    @Slot(int)
    def step(self, d):
        """The previous / next player of the Players list."""
        recs = self.b.model.recs
        if self.b._sel in recs:
            i = recs.index(self.b._sel) + d
            if 0 <= i < len(recs):
                self.b.selectPlayer(recs[i])
                self._leave_morale()

    def _leave_morale(self):
        p = self._p
        if self._tab == "morale" and p is not None and not self._own(p):
            self.setTab("overview")


def home_path(man: dict, slot: str):
    from pathlib import Path
    return Path(man["path"]) / slot


def stat_values(kind: str, recs: list[dict]) -> dict:
    n = lambda k: sum(r[k] for r in recs)                         # noqa: E731
    if kind == "goalie":
        v = {"gp": n("gp"), "w": n("w1") + n("w2") + n("w3"), "l": n("g2a"), "otl": n("g14") + n("g1e"), "so": n("g2b"),
             "sa": n("sa"), "ga": n("ga"), "toi": n("toi")}
    else:
        v = {"gp": n("gp"), "g": n("g"), "a": n("a"), "pm": n("pm"), "pim": n("pim"), "sog": n("sog"), "toi": n("toi"),
             "fo": n("fo"), "fow": n("fow")}
    return rates(kind, v)


def rates(kind: str, v: dict) -> dict:
    if kind == "goalie":
        v["sv_pct"] = round((v["sa"] - v["ga"]) / v["sa"], 3) if v["sa"] else None
        v["gaa"] = round(v["ga"] * 3600 / v["toi"], 2) if v["toi"] else None
    else:
        v["p"] = v["g"] + v["a"]
        v["sh_pct"] = round(100 * v["g"] / v["sog"], 1) if v["sog"] else None
        v["fo_pct"] = round(100 * v["fow"] / v["fo"], 1) if v["fo"] else None
        v["toi_gp"] = v["toi"] // v["gp"] if v["gp"] else None
    return v


def combine(kind: str, vals: list[dict]) -> dict:
    keys = ("gp", "w", "l", "otl", "so", "sa", "ga", "toi") if kind == "goalie" else \
        ("gp", "g", "a", "pm", "pim", "sog", "toi", "fo", "fow")
    return rates(kind, {k: sum(v[k] for v in vals) for k in keys})
