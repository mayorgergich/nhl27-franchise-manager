"""Test driver: renders the app's screens to pictures, checks their layout and clicks through them (`--shot`)."""
from __future__ import annotations

import csv
import io
import sys
import time
from pathlib import Path

from PySide6.QtCore import Q_ARG, QMetaObject, QObject, QTimer

from nhl27core import ratings as R


if sys.stdout:
    sys.stdout.reconfigure(errors="backslashreplace")       # a Windows console without our signs


class ShotRunner(QObject):
    """Drives the window through the screens and saves window grabs (offscreen tests)."""

    def _menu(self, key):
        bar = self.win.findChild(QObject, "topBar")
        bar.setProperty("open", key)

    def _home_steps(self, nav):
        """The redesigned Home: every tab, another day of scores, the menus."""
        hb = getattr(self, "homeboard", None)
        if hb is None:
            return []
        return [("home", lambda: nav("dashboard")),
                ("home-goals-gaa", lambda: (hb.setTab("skaters", "goals"), hb.setTab("goalies", "gaa"), hb.setTab("news", "trades"))),
                ("home-assists-wins", lambda: (hb.setTab("skaters", "assists"), hb.setTab("goalies", "wins"), hb.setTab("news", "signings"))),
                ("home-moves-day-before", lambda: (hb.setTab("news", "moves"), hb.stepDay(-1))),
                ("home-menu-team", lambda: (hb.setTab("skaters", "points"), hb.setTab("goalies", "sv_pct"),
                                            hb.setTab("news", "injuries"), hb.stepDay(1), self._menu("team"))),
                ("home-menu-club", lambda: self._menu("club")), ("home-menu-mode", lambda: self._menu("mode")),
                (".home-menu-closed", lambda: self._menu(""))]

    def _fogged(self, on):
        """Fog of war on for the next steps, whatever the save's own setting is (display only)."""
        from nhl27core import fog as FOG
        vm = self.view
        if on:
            self._fog_was = (FOG.status, vm._game)
            FOG.status = lambda fs: {"on": True, "show": {k: False for k in FOG.SHOW}}
        vm._save = None
        if on:
            vm._ensure()
            vm.setGame(True)
        else:
            FOG.status, vm._game = self._fog_was
            vm._ensure()
        vm.changed.emit()

    def _player_steps(self, nav):
        """The player page: every tab for your best player, then a goalie, a scouted player and the longest name."""
        pb, b = getattr(self, "player", None), self.b
        if pb is None:
            return []
        s, own = b.save, b.save.controlled_team()
        mine = sorted((r for r in b.rows.values() if own is not None and r["team"] == own.name), key=lambda r: -r["ovr"])
        sk = next((r for r in mine if r["kind"] == "skater"), None)
        gk = next((r for r in b.rows.values() if r["kind"] == "goalie" and r["league"] == "NHL"), None)
        them = next((r for r in sorted(b.rows.values(), key=lambda r: -r["ovr"])
                     if r["league"] == "NHL" and (own is None or r["team"] != own.name)), None)
        longest = max((r for r in b.rows.values() if r["league"] == "NHL"), key=lambda r: (len(r["last"]), len(r["name"])))
        fogged = self._fogged
        free = next((r for r in sorted(b.rows.values(), key=lambda r: -r["ovr"]) if not r["league"] and not r["rights"]), None)
        tabs = ("ratings", "stats", "growth", "contract", "lines", "morale")

        def show(r, tab="overview"):
            return lambda: (pb.setTab(tab), b.showPlayer(r["rec"]))
        steps = []
        if sk:
            def edit():
                show(sk, "ratings")()
                b.setRating(b.cardLayout["blocks"][0]["items"][0]["code"], 70)
            steps += [("player-edited", edit), ("player-edited-overview", lambda: pb.setTab("overview")),
                      (".player-reverted", lambda: b.revertPlayer(sk["rec"])), ("player", show(sk))] + [(f"player-{t}", (lambda t: lambda: pb.setTab(t))(t)) for t in tabs]
        steps += [("player-goalie", show(gk)), ("player-goalie-ratings", lambda: pb.setTab("ratings")),
                  ("player-goalie-stats", lambda: pb.setTab("stats")), ("player-goalie-lines", lambda: pb.setTab("lines")),
                  ("player-other-club", show(them)), ("player-other-club-contract", lambda: pb.setTab("contract")),
                  ("player-other-club-lines", lambda: pb.setTab("lines")),
                  (".player-game-on", lambda: fogged(True)),
                  ("player-game-overview", show(them)), ("player-game-ratings", lambda: pb.setTab("ratings")),
                  ("player-game-growth", lambda: pb.setTab("growth")),
                  ("player-longest-name", show(longest)), ("player-longest-lines", lambda: pb.setTab("lines")),
                  ("player-game-stats", lambda: pb.setTab("stats")), ("player-game-contract", lambda: pb.setTab("contract")),
                  (".player-game-off", lambda: fogged(False))]
        if free:
            steps += [("player-free-agent", show(free)), ("player-free-agent-contract", lambda: pb.setTab("contract")),
                      ("player-free-agent-stats", lambda: pb.setTab("stats")), ("player-free-agent-lines", lambda: pb.setTab("lines"))]
        return steps + [(".player-reset", lambda: pb.setTab("overview"))]

    def _history_steps(self, nav):
        """The franchise's past seasons: every tab, the season before, another draft year, all clubs' trades."""
        sb = getattr(self, "seasons", None)
        if sb is None:
            return []
        steps = [("history", lambda: (sb.setTab("book"), nav("history")))]
        steps += [(f"history-{t}", (lambda t: lambda: (sb.setTab(t), nav("history")))(t)) for t in ("standings", "mine", "cups", "awards", "drafts", "trades")]
        return steps + [("history-trades-all", lambda: sb.setMineOnly(False)),
                        ("history-drafts-before", lambda: (sb.setMineOnly(True), sb.setTab("drafts"), sb.stepDraft(-1))),
                        ("history-other-season", lambda: (sb.setTab("book"), sb.step(1), sb.step(-1) if not sb.info["next"] and sb.info["prev"] and sb.info["done"] else None)),
                        ("history-other-awards", lambda: sb.setTab("awards")), ("history-other-standings", lambda: sb.setTab("standings")),
                        (".history-reset", lambda: sb.setTab("book"))]

    def _team_steps(self, nav):
        """The team page: every tab and unit for the user's club, then the other clubs (each one's widest names)."""
        tb = getattr(self, "team", None)
        if tb is None or self.b.save.controlled_team() is None:
            return []
        from nhl27core import frontoffice as FO
        s = self.b.save
        own = s.controlled_team().row
        other = next(t.row for t in s.teams[:32] if t.abbr == "NYR")
        last = max((t for t in s.teams[:32] if t.row != own), key=lambda t: len(t.full_name)).row

        def want(what, got, expected):
            print(f"TEAM {'ok  ' if got == expected else 'FAIL'} {what}" + ("" if got == expected else f": {got!r}, expected {expected!r}"), flush=True)

        def every():
            """All clubs through its tabs, their numbers against the League and Lines boards (a broken list prints
            `team <name>: ...`)."""
            n, recs, bad = 0, tb.h._records(), []
            for t in s.teams[:tb._n()]:
                tb.select(t.row)
                r, stats = recs.get(t.row), {x["k"]: x["v"] for x in tb.hero["stats"]}
                if r and r["gp"] and (stats["GOALS FOR"], stats["AGAINST"], tb.schedule["record"]) != \
                        (str(r["gf"]), str(r["ga"]), f"{r['w']}-{r['l']}-{r['otl']}"):
                    bad.append((t.abbr, "record"))
                self.lines.setClub(t.full_name.upper())
                chem = {x["line"]: str(x["chem"]) if x["full"] else "–" for x in self.lines._all_rows()}
                for u in ("F", "D", "PP", "PK", "G"):
                    tb.setUnit(u)
                    n += len(tb.lines["rows"])
                    if u != "G" and {x["line"]: x["chem"] for x in tb.lines["rows"]} != {k: v for k, v in chem.items() if k[:-1] == u}:
                        bad.append((t.abbr, u))
                for lg in ("RIGHTS", "AHL", "NHL"):
                    tb.setLeague(lg)
                    n += sum(len(tb.roster[k]) for k in ("forwards", "defense", "goalies"))
                if sum(len(tb.roster[k]) for k in ("forwards", "defense", "goalies")) != sum(p.team_row == t.row for p in s.players):
                    bad.append((t.abbr, "roster"))
                if not tb.jerseys["rows"]:
                    bad.append((t.abbr, "jerseys"))
                if len(tb.hero["rings"]) != 3 or len(tb.hero["facts"]) != 6:
                    bad.append((t.abbr, "banner"))
                n += len(tb.scorers["rows"]) + len(tb.last["rows"]) + len(tb.next) + len(tb.prospects) + len(tb.picks)
            self.lines.mine()
            want("every club against the League and Lines pages", bad, [])
            want("no broken list", sorted(k for d in (tb._per_save, tb._cache) for k, v in d.items() if v is None), [])
            year = str(tb._next_draft())
            count = sum(len(tb._picks(int(year))) for t in s.teams[:tb._n()] if tb.select(t.row) is None)
            want("every pick of the next draft has one owner", count, FO.draft_size(s))
            print(f"team page: {tb._n()} clubs, {n} rows", flush=True)
            tb.setUnit("F")
            tb.select(own)

        def scouted():
            """Fog of war: another club's overalls are the scouts' and its morale is hidden; your own stay exact."""
            rows = self.b.rows
            shown = [x for k in ("forwards", "defense", "goalies") for x in tb.roster[k]]
            want("fog: the scouts' overalls", [x["ovr"] for x in shown], [rows[x["rec"]]["ovrShown"] for x in shown])
            want("fog: marked as scouted", all(rows[x["rec"]]["gv"] for x in shown), True)
            want("fog: morale hidden", [x["k"] for x in tb.hero["stats"] if x["k"] == "MORALE"], [])
            tb.select(own)
            want("fog: your own morale", [x["k"] for x in tb.hero["stats"] if x["k"] == "MORALE"], ["MORALE"])
            tb.select(last)
        return [("team", lambda: (tb.select(own), tb.setTab("overview"), tb.setUnit("F"), nav("team"))),
                ("team-defense", lambda: tb.setUnit("D")), ("team-power-play", lambda: tb.setUnit("PP")),
                ("team-penalty-kill", lambda: tb.setUnit("PK")), ("team-goalies", lambda: tb.setUnit("G")),
                ("team-roster", lambda: (tb.setUnit("F"), tb.setLeague("NHL"), tb.setTab("roster"))),
                ("team-roster-ahl", lambda: tb.setLeague("AHL")),
                ("team-schedule", lambda: (tb.setLeague("NHL"), tb.setTab("schedule"))),
                ("team-prospects", lambda: tb.setTab("prospects")),
                ("team-jerseys", lambda: tb.setTab("jerseys")), ("team-jerseys-pick", lambda: tb.pickJersey(tb.jerseys["rows"][-1]["key"])),
                ("team-jerseys-hidden", lambda: tb.setJerseyShow("hidden")), ("team-jerseys-no-picture", lambda: tb.select(next(t.row for t in s.teams[:32] if t.abbr == "PIT"))),
                ("team-jerseys-none", lambda: tb.select(next(t.row for t in s.teams[:32] if t.abbr == "VGK"))),
                ("team-jerseys-farm", lambda: (tb.select(own), tb.setJerseyShow("all"), tb.setJerseyClub("AHL"))),
                (".team-jerseys-back", lambda: tb.setJerseyClub("NHL")),
                ("team-rangers", lambda: (tb.select(other), tb.setTab("overview"))),
                ("team-longest-club", lambda: tb.select(last)),
                ("team-longest-prospects", lambda: tb.setTab("prospects")),
                ("team-longest-roster", lambda: tb.setTab("roster")),
                ("team-longest-schedule", lambda: tb.setTab("schedule")), ("team-longest-jerseys", lambda: tb.setTab("jerseys")),
                ("team-scouted", lambda: (tb.setTab("roster"), self._fogged(True))), ("team-scouted-check", scouted),
                ("team-scouted-lines", lambda: tb.setTab("overview")),
                ("team-scouted-prospects", lambda: tb.setTab("prospects")), (".team-fog-off", lambda: self._fogged(False)),
                (".team-every-club", lambda: (tb.setTab("overview"), every()))]

    def _mouse(self):
        """(at, move, click, want): find a text on screen, point at it, click it with a real mouse, print the check."""
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        w = self.win

        def items(root):
            for c in root.childItems():
                if c.isVisible():
                    yield c
                    yield from items(c)

        def at(text, nth=0, inside=None, ymin=0, ymax=1e9, xmin=0):
            """The window point of the nth visible text item that reads `text`, top to bottom."""
            found = []
            for it in items(inside or w.contentItem()):
                if str(it.property("text") or "") == text and it.width() > 0:
                    c = it.mapToScene(it.boundingRect().center())
                    if ymin <= c.y() / self.k() <= ymax and c.x() / self.k() >= xmin:
                        found.append((round(c.y()), round(c.x())))
            if len(found) <= nth:
                raise AssertionError(f"no {text!r} on screen (page {w.property('page')})")
            y, x = sorted(found)[nth]
            return QPoint(x, y)

        def move(pt):
            QTest.mouseMove(w, pt - QPoint(3, 0))
            QTest.mouseMove(w, pt)

        def click(*a, **kw):
            pt = at(*a, **kw)
            move(pt)
            QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pt)

        def want(what, got, expected):
            ok = got == expected
            print(f"CLICK {'ok  ' if ok else 'FAIL'} {what}: {got!r}" + ("" if ok else f", expected {expected!r}"), flush=True)
        return at, move, click, want

    def _rating_steps(self, where, edits, search, to, undo=None):
        """Esc in a rating box puts the old number back and keeps the page; / opens the search on page `to`. `edits` returns the
        pending changes, `search` the text searched for. With `undo` a number is typed before the /: it has to count."""
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        w, (_at, move, _click, want), keep = self.win, self._mouse(), {}

        def boxes(root):
            for c in root.childItems():
                if c.isVisible():
                    if c.property("maximumLength") == 2 and c.property("readOnly") is False and 200 < c.mapToScene(c.boundingRect().center()).y() / self.k() < 940:
                        yield c
                    yield from boxes(c)

        def type_in():
            box = next(boxes(w.contentItem()))
            keep.update(box=box, was=box.property("text"), page=w.property("page"), edits=repr(edits()))
            pt = box.mapToScene(box.boundingRect().center()).toPoint()
            move(pt)
            QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(pt))
            keep["new"] = "41" if keep["was"] != "41" else "42"
            for c in keep["new"]:
                QTest.keyClick(w, c)

        def state():
            return w.property("page"), keep["box"].property("text") if w.property("page") == keep["page"] else "", repr(edits()) == keep["edits"]
        return [(".r", type_in), (".r", lambda: want(f"{where}: a rating is typed", state(), (keep["page"], keep["new"], True))),
                (".r", lambda: QTest.keyClick(w, Qt.Key.Key_Escape)),
                (".r", lambda: want(f"{where}: Esc puts the rating back", state(), (keep["page"], keep["was"], True))),
                *([(".r", type_in)] if undo else []), (".r", lambda: QTest.keyClick(w, Qt.Key.Key_Slash)), (".r", lambda: None),
                (".r", lambda: [QTest.keyClick(w, c) for c in "mc"]),
                (".r", lambda: want(f"{where}: / opens the search", (w.property("page"), search(), repr(edits()) != keep["edits"]), (to, "mc", bool(undo)))),
                (".r", lambda: QTest.keyClick(w, Qt.Key.Key_Escape)), (".r", lambda: undo and undo()),
                (".r", lambda: want(f"{where}: Esc clears it again", (w.property("page"), search(), repr(edits()) == keep["edits"]), (to, "", True)))]

    def _dialog_steps(self):
        """Esc on the Players page closes the dialog that is open and keeps the page; a save being written stays open."""
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        w, b, eb, (_at, _move, click, want) = self.win, self.b, self.events, self._mouse()

        def esc():
            QTest.keyClick(w, Qt.Key.Key_Escape)

        def tx(state):
            b._tx = dict(b._tx, state=state)
            b.txChanged.emit()

        def shown():
            return [w.property("page"), *(n for n, on in (("identity", w.property("identityRec") >= 0), ("save", b.txInfo["state"] != "idle"),
                                                          ("apply", b.applyInfo["state"] != "idle"), ("event", bool(eb.info["show"]))) if on)]
        out = []
        for name, key, start in (("the identity dialog", "identity", lambda: click("IDENTITY…")),
                                 ("the save dialog", "save", lambda: b.txIdentity({"rec": b._sel, "edit": {"jersey": 98}})),
                                 ("the apply dialog", "apply", b.prepareApply), ("the event card", "event", lambda: eb.preview("deadline"))):
            out += [(".d", start), (".d", lambda n=name, k=key: want(f"{n} is open", shown(), ["players", k])), (".d", esc),
                    (".d", lambda n=name: want(f"Esc closes {n}", shown(), ["players"]))]
            if key == "save":                                            # the same dialog while it writes
                out += [(".d", lambda: tx("working")), (".d", esc), (".d", lambda: want("Esc waits for a save", shown(), ["players", "save"])), (".d", lambda: tx("idle"))]
        return [*out, (".d", lambda: click("SMART")), (".d", esc), (".d", lambda: want("Esc closes an open list", shown(), ["players"]))]

    def _trade_click_steps(self, nav):
        """The Trades page with a real mouse. It writes a trade into a new slot: only for a folder of copies, a save in season."""
        from nhl27core import txwrite as TX
        at, move, click, want = self._mouse()
        tb, keep, b = self.trades, {}, self.b
        left, mid, right = dict(xmin=90, ymin=330), dict(xmin=640, ymin=240, ymax=600), dict(xmin=1400, ymin=330)

        def cards(side):
            return [x["name"] for x in tb.table[side]["cards"]]

        def pair():
            """A one-for-one swap the writer takes, between players the lists show without scrolling."""
            for p in tb.mineRows[:14]:
                for q in tb.partnerRows[:14]:
                    ids = [b.save.by_rec[x["rec"]].pid for x in (p, q)]
                    if TX.preflight(b.save, {"kind": "trade", "a": ids[:1], "b": ids[1:], "picks": []})["ok"]:
                        keep.update(p=p, q=q)
                        return
            raise AssertionError("no swap the writer takes")

        def group(word, side, **where):
            return [(f".g{side}{word}", lambda: click(word, ymin=265, ymax=305, **where)),
                    (f".h{side}{word}", lambda: want(f"{side} {word}", tb.info[f"{side}Mode"], {"BUY OUT": "buyout"}.get(word, word.lower())))]
        return [
            (".a", lambda: nav("trades")), (".b", pair), (".c", lambda: None),
            (".d", lambda: want("an empty table", (cards("mine"), cards("partner"), tb.stops), ([], [], []))),
            (".e", lambda: click("MAKE THE TRADE")), (".f", lambda: want("the button sleeps without a trade", b.txInfo["state"], "idle")),
            (".g", lambda: click(keep["p"]["name"], **left)), (".h", lambda: want("a player of yours", cards("mine"), [keep["p"]["name"]])),
            (".i", lambda: want("one side alone", tb.stops, ["A PLAYER ON EACH SIDE IS NEEDED"])),
            (".j", lambda: click(keep["q"]["name"], **right)), ("tradeclicks-swap", lambda: want("one of theirs", (cards("partner"), tb.stops), ([keep["q"]["name"]], []))),
            (".k", lambda: click("KEEP 0 %")), (".l", lambda: want("keep 25 %", tb.table["mine"]["cards"][0]["retain"], 25)),
            (".m", lambda: click("KEEP 25 %")), (".n", lambda: click("KEEP 50 %")), (".o", lambda: want("and back to 0 %", tb.table["mine"]["cards"][0]["retain"], 0)),
            *group("PICKS", "mine"), (".p", lambda: (keep.update(k=tb.mineRows[0]["name"]), click(keep["k"], **left))),
            (".q", lambda: want("a draft pick", cards("mine"), [keep["p"]["name"], keep["k"]])),
            (".r", lambda: click("✕", ymin=300, ymax=370)),
            (".s", lambda: want("✕ takes it out", cards("mine"), [keep["p"]["name"]])),
            *group("BUY OUT", "mine"), *group("RIGHTS", "mine"), *group("FARM", "mine"),
            (".t", lambda: click(tb.mineRows[0]["name"], **left)),
            ("tradeclicks-farm", lambda: want("a farm player cannot be written", tb.stops, [f"{tb.mineRows[0]['name']} IS ON THE FARM TEAM"])),
            (".u", lambda: click("MAKE THE TRADE")), (".v", lambda: want("the button sleeps", b.txInfo["state"], "idle")),
            (".w", lambda: click(tb.mineRows[0]["name"], **left)), *group("NHL", "mine"),
            *group("PICKS", "partner", xmin=1350), *group("FARM", "partner", xmin=1350), *group("RIGHTS", "partner", xmin=1350), *group("NHL", "partner", xmin=1350),
            (".x", lambda: click("OFFERS RECEIVED (" + str(tb.info["offerCount"]) + ")")), (".y", lambda: want("OFFERS RECEIVED", tb.info["mode"], "offers")),
            (".z", lambda: click("BUILD A TRADE")), (".za", lambda: want("the trade is still there", (tb.info["mode"], cards("mine"), cards("partner")), ("build", [keep["p"]["name"]], [keep["q"]["name"]]))),
            (".zb", lambda: click("MAKE THE TRADE")), ("tradeclicks-ask", lambda: want("the question before writing", b.txInfo["state"], "confirm")),
            (".zc", lambda: b.txConfirm()), *[(f".wait{i}", lambda: None) for i in range(12)],
            ("tradeclicks-done", lambda: want("written into a new slot", b.txInfo["state"], "done")),
            (".zd", lambda: b.txClose()), (".ze", lambda: click("CLEAR")), (".zf", lambda: want("CLEAR", (cards("mine"), cards("partner")), ([], []))),
            (".zg", lambda: click(tb.info["partner"], xmin=1400, ymax=260)), (".zh", lambda: None), ("tradeclicks-clubs", lambda: click("BOSTON BRUINS", xmin=1400, ymin=250)),
            (".zi", lambda: want("another club", tb.info["partner"], "BOSTON BRUINS")),
            (".zj", lambda: (tb.setLeft("CALGARY FLAMES"), tb.toggle(tb.mineRows[0]["rec"]))),
            ("tradeclicks-others", lambda: want("two other clubs: no YOU", [x["label"] for x in tb.result["capRows"]], ["CGY", "BOS"]))]

    def _click_steps(self, nav):
        """The menu, Home and the player page driven with a real mouse: every click is checked for where it leads."""
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        w, bar = self.win, self.win.findChild(QObject, "topBar")
        at, move, click, want = self._mouse()

        def page():
            return w.property("page")
        pb, hb, tb, b = self.player, self.homeboard, self.team, self.b
        keep = {}

        def strip(n, press=True):
            """The nth club of the team page's strip: point at it, or click it."""
            h = w.height() / self.k() - 64
            pt = QPoint(round(27 * self.k()), round((64 + (n + 0.5) * h / len(tb.info["clubs"])) * self.k()))
            move(pt)
            if press:
                QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pt)

        def first(rows):
            return next(r for r in rows if r.get("rec", -1) >= 0)
        return [
            (".home", lambda: nav("dashboard")),
            (".rest", lambda: QTest.mouseMove(w, QPoint(600, 700))),
            (".a", lambda: want("nothing open at rest", bar.property("open"), "")),
            (".b", lambda: move(at("TEAM", ymax=60))), ("clicks-team-open", lambda: want("hover TEAM", bar.property("open"), "team")),
            (".c", lambda: click("LINES", ymin=64, ymax=700)), (".d", lambda: want("TEAM > LINES", (page(), bar.property("open")), ("lines", ""))),
            (".e", lambda: click("STAFF", ymax=110, ymin=64)), (".f", lambda: want("tab row STAFF", page(), "staff")),
            (".g", lambda: click("LEAGUE", ymax=60)), (".h", lambda: want("click LEAGUE", page(), "league")),
            (".h2", lambda: QTest.mouseMove(w, QPoint(900, 900))), (".h3", lambda: None),
            (".i", lambda: want("list closes when the mouse leaves", bar.property("open"), "")),
            (".j", lambda: click("INJURIES", ymax=110, ymin=64)), (".k", lambda: want("tab row INJURIES", self.league.info["tab"], "injuries")),
            (".l", lambda: click("HOME", ymax=60)), (".m", lambda: want("click HOME", page(), "dashboard")),
            # before the first game there are no leaders: the box then shows the best skaters by overall, without tabs
            (".n", lambda: hb.skaters["tabs"] and click("GOALS", ymin=140)),
            (".o", lambda: want("leaders tab GOALS", hb.info["skaters"], "goals") if hb.skaters["tabs"] else
             want("no game played: the best skaters", (hb.skaters["title"], len(hb.skaters["rows"])), ("TOP SKATERS", 10))),
            (".p", lambda: (keep.update(r=first(hb.skaters["rows"])), click(keep["r"]["name"], xmin=40, ymin=140))),
            ("clicks-player", lambda: want("click a leader", (page(), pb.info["rec"]), ("player", keep["r"]["rec"]))),
            (".q", lambda: click("RATINGS", ymin=350, ymax=410)), (".r", lambda: want("player tab RATINGS", pb.info["tab"], "ratings")),
            (".r1", lambda: click("CONFIDENCE", ymin=900)), (".r2", lambda: None),
            ("clicks-list-at-the-bottom", lambda: want("the whole list is in the window", 0 < at("0 · HIGH", ymin=420).y() < at("5 · LOW", ymin=420).y() < w.height() - 17 * self.k(), True)),
            (".r3", lambda: QTest.keyClick(w, Qt.Key.Key_Escape)), (".r4", lambda: want("Esc closes the list only", (page(), pb.info["tab"]), ("player", "ratings"))),
            (".s", lambda: (keep.update(was=pb.info["rec"], n=pb.info["next"]), click("›" if keep["n"] else "‹", ymin=350, ymax=410))),
            (".t", lambda: want("the arrow goes to another player", pb.info["rec"] != keep["was"], True)),
            (".u", lambda: click("ALL PLAYERS", ymin=350, ymax=410)), (".v", lambda: want("ALL PLAYERS", page(), "players")),
            (".w", lambda: click("PLAYER PAGE  ›")), (".x", lambda: want("back to the player page", page(), "player")),
            (".y", lambda: QTest.keyClick(w, Qt.Key.Key_Escape)), (".z", lambda: want("Esc goes back", page(), "players")),
            (".z1", lambda: (keep.update(n=b.filters["count"]), QTest.keyClick(w, Qt.Key.Key_Slash))), (".z2", lambda: [QTest.keyClick(w, c) for c in "mc"]),
            (".z3", lambda: want("the search takes the letters", (b.filters["search"], b.filters["count"] != keep["n"]), ("mc", True))),
            (".z4", lambda: QTest.keyClick(w, Qt.Key.Key_Escape)), (".z5", lambda: want("Esc clears the search", (page(), b.filters["search"], b.filters["count"]), ("players", "", keep["n"]))),
            (".z6", lambda: want("the search field is empty", bool(at("⌕  SEARCH ALL PLAYERS")), True)),
            (".z7", lambda: QTest.keyClick(w, Qt.Key.Key_Escape)), (".z8", lambda: want("Esc in an empty search goes back", page(), "player")),
            *self._rating_steps("player page", lambda: b.draft.changes, lambda: b.filters["search"], "players", lambda: b.revertPlayer(pb.info["rec"])),
            (".z9", lambda: nav("players")), *self._rating_steps("Players", lambda: b.draft.changes, lambda: b.filters["search"], "players"), *self._dialog_steps(),
            (".za0", lambda: QTest.keyClick(w, Qt.Key.Key_Escape)), (".za1", lambda: want("the next Esc goes back", page() != "players", True)),
            (".za", lambda: (nav("team"), tb.setTab("overview"))), (".zb", lambda: click("GOALIES", ymin=430, ymax=470)),
            (".zc", lambda: want("line tab GOALIES", next(t["key"] for t in tb.lines["tabs"] if t["on"]), "G")),
            (".zd", lambda: (keep.update(p=tb.scorers["rows"][0]), click(keep["p"]["name"], xmin=1400, ymin=430))),
            (".ze", lambda: want("a scorer opens his page", (page(), pb.info["rec"]), ("player", keep["p"]["rec"]))),
            (".zf", lambda: (keep.update(own=tb._row), tb.select((tb._row + 1) % 32), click(pb.info["team"], ymin=240, ymax=300))),
            (".zg", lambda: want("his club opens the team page", (page(), tb._row), ("team", pb.info["club"]))),
            (".zh", lambda: click("ROSTER", ymin=316, ymax=370)), (".zi", lambda: want("team tab ROSTER", tb.info["tab"], "roster")),
            (".zj0", lambda: strip(2, press=False)), ("clicks-strip-tip", lambda: None), (".zj", lambda: strip(5)), (".zk", lambda: want("the club strip", tb._row, tb.info["clubs"][5]["row"])),
            (".zl", lambda: click("YOUR CLUB  ›", ymin=316, ymax=370)), ("clicks-team", lambda: want("YOUR CLUB", tb._row, tb.info["own"])),
            (".zl1", lambda: click("JERSEYS", ymin=316, ymax=370)), (".zl2", lambda: want("team tab JERSEYS", tb.info["tab"], "jerseys")),
            (".zl3", lambda: click("AWAY", ymin=560)), ("clicks-team-jersey", lambda: want("a jersey", tb.jersey.get("name"), "AWAY")),
            (".zl4", lambda: click(f"HIDDEN  ·  {sum(j['hidden'] for j in tb.jerseys['rows'])}", ymin=470, ymax=520)),
            (".zl6", lambda: click("ALL TEAMS  ›", ymin=440)),
            ("clicks-all-jerseys", lambda: want("the same jersey among all teams", (w.property("mode"), w.property("page"), self.jerseys.info["title"], self.jerseys.jersey["key"]),
                                                ("mods", "jerseys", tb.jerseys["club"].upper(), tb.jersey["key"]))),
            (".zl7", lambda: QTest.keyClick(w, Qt.Key.Key_Escape)), (".zl8", lambda: want("Esc: back at the team", (w.property("mode"), w.property("page"), tb.info["tab"]), ("franchise", "team", "jerseys"))),
            (".zl5", lambda: want("only the hidden jerseys", all(j["hidden"] for j in tb.jerseys["rows"]), True)),
            (".zm", lambda: click("STAFF  ›", ymin=316, ymax=370)), (".zn", lambda: want("STAFF from the team page", page(), "staff")),
            (".zo", lambda: (self.league.setTab("standings"), nav("league"))), (".zp", lambda: None),
            (".zq", lambda: click("BOSTON BRUINS", ymin=150)), (".zr", lambda: want("a club of the standings", (page(), tb.info["name"]), ("team", "BOSTON BRUINS"))),
            (".aa", lambda: nav("dashboard")),
            (".ab", lambda: (keep.update(a=hb.alerts[0]), click(keep["a"]["name"], ymin=500))),
            (".ac", lambda: want("click an alert", page(), keep["a"]["page"] or "player")),
            (".ad", lambda: (nav("dashboard"), self._menu("club"))), (".ae", lambda: click("SWITCH FRANCHISE")), (".ae2", lambda: None),
            (".af", lambda: want("SWITCH FRANCHISE", page(), "picker")),
            (".ag", lambda: QTest.keyClick(w, Qt.Key.Key_Escape)), (".ah", lambda: want("Esc leaves the picker", page(), "dashboard")),
            (".ah2", lambda: (b.toast.connect(lambda t, kind: keep.update(toast=t)), nav("saves"), w.askRestore("BeAGM0", "/no/such/copy", "A TEST"))),
            ("clicks-restore", lambda: click("RESTORE  ⟶")), (".ah3", lambda: want("the restore dialog restores", keep.get("toast"), "that copy is gone")), (".ah4", lambda: nav("dashboard")),
            (".ai", lambda: click("FRANCHISE", ymax=60)), (".aj", lambda: want("the mode list opens", bar.property("open"), "mode")),
            (".ak", lambda: click("ROSTERS", ymin=64, ymax=220)), ("clicks-rosters", lambda: want("ROSTERS mode", (w.property("mode"), page()), ("rosters", "rlibrary"))),
            (".al", lambda: (click("ROSTERS", ymax=60))), (".am", lambda: click("FRANCHISE", ymin=64, ymax=220)),
            (".an", lambda: want("back to FRANCHISE", (w.property("mode"), page()), ("franchise", "dashboard")))]

    def _history_click_steps(self, nav):
        """The History menu driven with a real mouse, on a save with a finished season and one just begun."""
        w, bar = self.win, self.win.findChild(QObject, "topBar")
        at, move, click, want = self._mouse()
        sb, pb, tb, sel = self.seasons, self.player, self.team, {}

        def page():
            return w.property("page")

        def shown():
            return page(), sb.info["tab"], sb.info["label"]
        return [
            (".a", lambda: nav("dashboard")), (".b", lambda: move(at("HISTORY", ymax=60))),
            ("histclicks-open", lambda: want("hover HISTORY", bar.property("open"), "history")),
            (".c", lambda: click("MY SEASONS", ymin=64, ymax=360)), (".d", lambda: want("MY SEASONS from the menu", shown()[:2], ("history", "mine"))),
            (".e", lambda: click("2026-27", ymin=230)), (".f", lambda: want("a season opens its book", shown(), ("history", "book", "2026-27"))),
            (".g", lambda: click("›", ymin=118, ymax=174)), ("histclicks-next", lambda: want("the next season", shown(), ("history", "book", "2027-28"))),
            (".h", lambda: click("‹", ymin=118, ymax=174)), (".i", lambda: want("the season before", shown(), ("history", "book", "2026-27"))),
            (".j", lambda: click("STANDINGS  ›", ymin=300)), (".k", lambda: want("STANDINGS", shown(), ("history", "standings", "2026-27"))),
            (".l", lambda: click("ISLANDERS", ymin=174)), (".m", lambda: want("a club of the old standings", (page(), tb.info["name"]), ("team", "NEW YORK ISLANDERS"))),
            (".n", lambda: (sb.setTab("book"), nav("history"))), (".o", lambda: click("ALL AWARDS  ›", ymin=118, ymax=174)),
            (".p", lambda: want("ALL AWARDS", shown(), ("history", "awards", "2026-27"))),
            (".q", lambda: (sel.update(a=sb.awards["nhl"][4]), click(sb.awards["nhl"][4]["name"], ymin=174))),
            (".r", lambda: want("an award winner opens his page", (page(), pb.info["rec"]), ("player", sel["a"]["rec"]))),
            (".s", lambda: nav("history")), (".t", lambda: click("CUP WINNERS", ymin=64, ymax=108)), (".u", lambda: want("CUP WINNERS tab", shown()[1], "cups")),
            (".v", lambda: click("EDMONTON OILERS", ymin=118)), (".w", lambda: want("a Cup winner opens his season", shown(), ("history", "book", "2026-27"))),
            (".x", lambda: click("DRAFT CLASSES", ymin=64, ymax=108)), (".y", lambda: (sel.update(y=sb.drafts["label"]), click("‹", ymin=118, ymax=174))),
            (".z", lambda: want("the draft before", (sel["y"], sb.drafts["label"]), ("2027", "2026"))),
            (".za", lambda: click("TRADES", ymin=64, ymax=108)), (".zb", lambda: click(f"ALL CLUBS  ·  {sb.trades['all']}", ymin=118, ymax=174)),
            ("histclicks-trades", lambda: want("ALL CLUBS", (sb.trades["mine"], len(sb.trades["rows"])), (False, sb.trades["all"])))]

    def k(self):
        return self.win.width() / 1920

    def _jersey_steps(self, nav):
        """The JERSEYS page with a real mouse and keyboard, with no franchise open: the lists, the filter, the search, long and empty ones."""
        from PySide6.QtCore import QCoreApplication, QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtTest import QTest
        w, je = self.win, self.jerseys

        def items():
            todo = [w.contentItem()]
            while todo:
                x = todo.pop()
                if x.isVisible():
                    yield x
                    todo += x.childItems()

        def click(text, xmin=0, xmax=1920, name=False, ymin=64):
            k = w.property("k")
            for it in items():
                if (it.objectName() if name else it.property("text")) != text:
                    continue
                at = it.mapToScene(QPointF(it.width() / 2, it.height() / 2))
                if xmin * k <= at.x() <= xmax * k and ymin * k < at.y() < w.height() or (text in ("JERSEYS", "FILES", "SCOREBUG", "DESIGN") and not xmin and at.y() < 64 * k):
                    # through the event queue, as a real mouse: QTest.mouseClick keeps Python locked meanwhile, and the first
                    # picture's thread needs Python too (the page would never open)
                    for what, down in ((QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton), (QEvent.Type.MouseButtonRelease, Qt.MouseButton.NoButton)):
                        QCoreApplication.postEvent(w, QMouseEvent(what, at, at, at, Qt.MouseButton.LeftButton, down, Qt.KeyboardModifier.NoModifier))
                    return
            print(f"JERSEYS FAIL nothing to click: {text}", flush=True)

        def keys(text):
            for c in text:
                QTest.keyClick(w, c)

        def want(what, got, expected):
            print(f"JERSEYS {'ok  ' if got == expected else 'FAIL'} {what}" + ("" if got == expected else f": {got!r}, expected {expected!r}"), flush=True)

        def line(name):
            return next(t for t in je.tree if t["name"] == name)

        def scroll(part, name="jerseyGrid"):
            g = next(it for it in items() if it.objectName() == name)
            g.setProperty("contentY", part * (g.property("contentHeight") - g.height()))
        left = {"xmax": 440}
        if self.script == "unlock":
            return self._unlock_steps(click, want, keys, left)
        if self.script == "files":
            return self._files_steps(click, want, keys, left)
        if self.script in ("ownbug", "placebug", "clubbug"):
            return self._own_scorebug_steps(click, want)
        if self.script == "scorebug":
            return self._scorebug_steps(click, want)
        if self.script == "design":
            return self._design_steps(click, want, keys, items)
        return [
            (".ja", lambda: click("JERSEYS")),
            ("jerseys-nhl", lambda: want("the page without a franchise", (w.property("page"), self.b.header["ready"], je.info["title"]), ("jerseys", False, "NHL"))),
            (".jb", lambda: want("the line's numbers are the lists'", [t for t in je.tree if t["kind"] == "all"][0]["count"], sum(t["count"] for t in je.tree if t["kind"] == "league"))),
            (".jb2", lambda: scroll(0.6, "jerseyTree")), (".jc", lambda: click("TORONTO MAPLE LEAFS", **left)),
            ("jerseys-toronto", lambda: want("one team", (je.info["title"], len(je.rows), {j["club"] for j in je.rows}), ("TORONTO MAPLE LEAFS", line("TORONTO MAPLE LEAFS")["count"], {"TORONTO MAPLE LEAFS"}))),
            (".jd", lambda: click("AWAY", xmin=450, xmax=1430)), (".je", lambda: want("a picked jersey", je.jersey["name"], "AWAY")),
            (".jf", lambda: click(je.info["tabs"][2]["label"])),
            ("jerseys-toronto-hidden", lambda: want("only hidden ones", (all(j["hidden"] for j in je.rows), len(je.rows)), (True, line("TORONTO MAPLE LEAFS")["hidden"]))),
            (".jg0", lambda: scroll(0, "jerseyTree")), (".jg", lambda: click("ALL LEAGUES", **left)),
            ("jerseys-all-hidden", lambda: want("every hidden one", len(je.rows), line("ALL LEAGUES")["hidden"])),
            (".jh", lambda: click(je.info["tabs"][0]["label"])), ("jerseys-all", lambda: want("every jersey", len(je.rows), line("ALL LEAGUES")["count"])),
            ("jerseys-all-middle", lambda: scroll(0.5)), ("jerseys-all-end", lambda: scroll(1)),
            (".ji", lambda: click("NHL", **left)), (".jj", lambda: want("a league opens", (je.info["title"], any(t["kind"] == "team" for t in je.tree)), ("NHL", True))),
            (".jk", lambda: click("NHL", **left)), ("jerseys-closed", lambda: want("and closes", any(t["kind"] == "team" for t in je.tree), False)),
            (".jl", lambda: click("MASCOTS & SPECIALS", **left)), ("jerseys-mascots", lambda: want("mascots", {j["league"] for j in je.rows}, {"MASCOTS & SPECIALS"})),
            (".jm", lambda: je.choose("champions")), ("jerseys-champions", lambda: None),
            (".jn", lambda: je.choose("ahl")), ("jerseys-ahl", lambda: None),
            (".jo", lambda: (keys("/"), keys("malmo"))),
            ("jerseys-search", lambda: want("a search without accents, from any league", (je.info["query"], len(je.rows) > 0, all("REDHAWKS" in j["club"] for j in je.rows)), ("malmo", True, True))),
            (".jp", lambda: QTest.keyClick(w, Qt.Key.Key_Escape)), (".jq", lambda: want("Esc clears the search", (je.info["query"], w.property("page")), ("", "jerseys"))),
            (".jr", lambda: keys("toronto away")), ("jerseys-search-two", lambda: want("team and jersey", len(je.rows) > 0 and all("TORONTO" in j["club"] and "AWAY" in j["name"] for j in je.rows), True)),
            (".js", lambda: click("×", **left)), (".jt", lambda: keys("zzz")), ("jerseys-none", lambda: want("nothing found", (len(je.rows), je.jersey), (0, {}))),
            (".ju", lambda: QTest.keyClick(w, Qt.Key.Key_Escape)),
            (".jv", lambda: je.choose(max((c["key"] for lg in self._every_league() for c in lg["clubs"]), key=lambda k: len(next(c["name"] for lg in self._every_league() for c in lg["clubs"] if c["key"] == k))))),
            ("jerseys-longest", lambda: None),
            (".jw", lambda: (je.show("Winnipeg Jets"), QTimer.singleShot(0, lambda: w.setProperty("page", "tuning")))), (".jx", lambda: click("JERSEYS")),
            ("jerseys-far-down", lambda: want("a team far down the list is in view", any(it.property("text") == "WINNIPEG JETS" and it.mapToScene(QPointF(0, 0)).x() < 440 * w.property("k")
                                                                                       and 160 * w.property("k") < it.mapToScene(QPointF(0, 0)).y() < w.height() - 20 for it in items()), True)),
        ]

    def _design_steps(self, click, want, keys, items):
        """DESIGN with a real mouse, from a new jersey into a roster and the second game folder: for copies of the saves and a folder of its own."""
        import os
        from pathlib import Path
        from PySide6.QtCore import QPoint, QPointF, Qt
        from PySide6.QtTest import QTest
        from nhl27core import faceoff as FO
        from nhl27core import emulator, jerseybuild as JB, jerseyunlock as JU
        from nhl27core.container import read_slot
        from nhl27core.gamefiles import gamefolder as GF
        emulator.find_emulators = lambda *a: []              # the owner may be playing: nothing of that game is touched here
        w, mk, un, sb, keep = self.win, self.maker, self.unlock, self.scorebug, {}
        idle = [(".zz", lambda: None)] * 2
        own = lambda: mk._j()                                # noqa: E731

        def spot(x, y):
            st = next(it for it in items() if it.objectName() == "designStage")
            p = st.mapToScene(QPointF(x * st.width(), y * st.height()))
            return QPoint(round(p.x()), round(p.y()))

        def pull(a, b):
            QTest.mousePress(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, spot(*a))
            for k in (0.3, 0.6, 1):
                QTest.mouseMove(w, spot(a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k))
                mk.drag(a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
            QTest.mouseRelease(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, spot(*b))

        def built():
            return JB.there(read_slot(Path(self.b.save_dir) / un._key).dec)

        def tile(n):
            return lambda: click(f"tile{n}", name=True)

        def one():
            l = own()["logos"][mk._logo]
            return round(l["x"], 2), round(l["y"], 2), round(l["turn"])
        return [
            (".a", lambda: click("DESIGN")), *idle, ("design-empty", lambda: want("read, nothing there", (mk.info["ready"], mk.info["has"], w.property("page")), (True, False, "design"))),
            (".b", lambda: click("designNew", name=True)), *idle, ("design-new", lambda: want("a first jersey", (own()["name"], own()["design"] == own()["slot"], own()["variant"], mk.info["inRoster"]), ("MY JERSEY", True, 30, False))),
            (".c", lambda: mk.setTeam(next(t for t in mk.info["teams"] if t.startswith("MONTREAL CANADIENS")))), (".c2", lambda: click("designTeamColours", name=True)),
            (".d", tile(16)), *idle, ("design-other", lambda: want("another design", (own()["design"], own()["slot"]), (16, 16))),
            (".d2", lambda: click("view-back", name=True)), *idle, ("design-back", lambda: None), (".d3", lambda: click("view-left", name=True)), *idle, ("design-left", lambda: None),
            (".d4", lambda: click("view-flat", name=True)), *idle, ("design-flat", lambda: None), (".d5", lambda: click("view-front", name=True)),
            (".e", lambda: click("sw0", name=True)), (".e2", lambda: keys("123456")), (".e3", lambda: self._key_return()), ("design-colour", lambda: want("a typed colour", own()["colours"]["jersey"][0], 0x123456)),
            (".f", lambda: click("NUMBERS")), ("design-numbers", lambda: None), (".f2", tile(4)), *idle, ("design-font", lambda: want("another font", own()["font"], 4)),
            (".g", lambda: click("SOCKS")), (".g2", tile(3)), ("design-socks", lambda: want("socks", own()["sock"], 3)), (".g3", lambda: click("PANTS")), (".g4", tile(2)), ("design-pants", lambda: want("pants", own()["pant"], 2)),
            (".h", lambda: click("GEAR")), *idle, ("design-gear", lambda: want("helmet and gloves are drawn", len(mk.info["gear"]), 2)),
            (".i", lambda: click("LOGOS")), ("design-logos", lambda: None), (".i2", lambda: mk.addPicture(os.environ["NHL27FM_TEST_LOGO"])), *idle,
            ("design-own-logo", lambda: want("an own picture on the chest", (len(own()["logos"]), one()), (1, (.5, .74, 0)))),
            (".j", lambda: pull((.5, .4), (.5, .55))), ("design-moved", lambda: want("pulled down", one()[1] > .78 and len(own()["logos"]) == 1, True)),
            (".j2", lambda: click("UNDO" if False else "designUndo", name=True)), (".j3", lambda: want("undone in one step", one(), (.5, .74, 0))),
            (".k", lambda: click("logoSearch", name=True)), (".k2", lambda: keys("rhino")), *idle, *idle, ("design-search", lambda: want("found", 0 < len(mk.tiles) < 10, True)),
            (".k3", lambda: click("view-right", name=True)), *idle, (".k4", lambda: click(f"tile{mk.tiles[0]['id']}", name=True)), *idle, ("design-sleeve", lambda: want("on the sleeve, upright", one(), (.12, .5, 90))),
            (".l", lambda: click("logoCopy", name=True)), (".l2", lambda: click("logoOther", name=True)), (".l3", lambda: click("view-left", name=True)), *idle, ("design-other-side", lambda: want("copied to the other sleeve", (len(own()["logos"]), one()[2]), (4, -90))),
            (".l4", lambda: click("logoSw0", name=True)), (".l5", lambda: keys("00FF00")), (".l6", lambda: self._key_return()), *idle, ("design-logo-colour", lambda: want("its colour", own()["logos"][3]["colours"][0], 0x00FF00)),
            (".l7", lambda: click("logoRemove", name=True)), (".l8", lambda: want("removed", len(own()["logos"]), 3)),
            (".m", lambda: click("designAdd", name=True)), (".m2", lambda: keep.update(names=[p.name for p in Path(self.b.save_dir).iterdir()])), ("design-added", lambda: want("waits to be saved", (mk.info["inRoster"], un.info["pending"], un.info["canSave"]), (True, 1, True))),
            (".n", lambda: click("designSave", name=True)), *idle, *idle, ("design-saved", lambda: want("in a new roster and in the game folder", (un.info["msg"], un.info["pending"], mk.info["inGame"], mk.info["rows"][0]["state"], GF.state(sb.folder())["jerseys"], (sb.root() == sb.folder()) != FO.WINDOWS, len(built())),
                                                                                                  ("SAVED", 0, True, "IN ROSTER", [[own()["cut"], own()["slot"]]], True, 1))),
            (".o", lambda: click("view-front", name=True)), (".o2", lambda: mk.pickLogo(0)), (".o3", lambda: mk.zoom(1.3)), *idle, ("design-stale", lambda: want("only the picture changed", (un.info["pending"], mk.info["inGame"]), (0, False))),
            (".o4", lambda: click("designToGame", name=True)), *idle, (".o5", lambda: want("in the game again", mk.info["inGame"], True)),
            (".p", lambda: click("designCopy", name=True)), *idle, ("design-copy", lambda: want("another number and another picture", (len(mk._all), len({d["variant"] for d in mk._all.values()}), len({(d["cut"], d["slot"]) for d in mk._all.values()}), len({d["design"] for d in mk._all.values()})), (2, 2, 2, 1))),
            (".p2", lambda: mk.setCut("CLASSIC")), *idle, ("design-classic", lambda: want("the other cut", own()["cut"], 1)), (".p3", lambda: click("designShuffle", name=True)),
            (".p4", lambda: click("designAdd", name=True)), (".p5", lambda: un.saveOver()), *idle, *idle, ("design-two", lambda: want("both in the roster", (un.info["msg"], len(built()), len(GF.state(sb.folder())["jerseys"])), ("SAVED", 2, 2))),
            (".q", lambda: click("JERSEYS")), (".q2", lambda: click("MENU ORDER")), (".q3", lambda: un.setOrderTeam(next(t for t in un.info["teams"] if t.startswith("MONTREAL CANADIENS")))),
            ("design-order", lambda: want("they are in the menu by name", [x["name"] for x in un.info["order"]][-2:], ["MY JERSEY", "MY JERSEY 2"])), (".q4", lambda: click("DESIGN")),
            (".r", lambda: click("designAdd", name=True)), (".r1", lambda: un.saveOver()), *idle, *idle, (".r2", lambda: want("taken out", len(built()), 1)), (".r3", lambda: mk.remove()), *idle, ("design-removed", lambda: want("one left", (len(mk._all), mk.info["inGame"]), (1, False))),
            (".s", lambda: w.setProperty("page", "jerseys")),
        ]

    def _files_steps(self, click, want, keys, left):
        """FILES with a real mouse: every list, a search, and one of each saved (into NHL27FM_CSV_DIR)."""
        from pathlib import Path
        fb, out = self.files, []
        idle = [(".fw", lambda: None)]                       # the runner waits while the page reads

        def saved(end):
            got = [p for p in Path(fb._folder).glob("*") if p.suffix == end] if fb._folder else []
            return fb.info["ok"], fb.info["msg"][:5], len(got) > 0 and got[0].stat().st_size > 100
        for kind, place, name, end in (("pictures", "common/teamlogos/large", "common/teamlogos/large/t27", ".png"), ("sounds", "sfx_fb/arena/goalhorn", "", ".wav"),
                                       ("videos", "", "", ".webm"), ("tables", "nhl_game", "nhl_game/exhibitionteams", ".csv")):
            out += [(f".fa-{kind}", lambda kind=kind: click("FILES") if kind == "pictures" else click(kind.upper(), **left)), *idle]
            out += [(f"files-{kind}", lambda kind=kind: want(f"the list of {kind}", (fb.info["kind"], len(fb.info["rows"]) > 0, fb.info["busy"]), (kind, True, "")))]
            if place:
                out += [(f".fb-{kind}", lambda place=place: fb.choose(place))]
            out += [(f".fc-{kind}", lambda name=name: fb.pick(name or fb.info["rows"][0]["id"])), *idle, (f"files-{kind}-one", lambda: None),
                    (f".fd-{kind}", lambda kind=kind: click("filesSave", name=True) if kind != "sounds" else fb.save(0)), *idle,
                    (f"files-{kind}-saved", lambda kind=kind, end=end: want(f"{kind}: saved", saved(end), (True, "SAVED", True)))]
        return [*out, (".fe", lambda: click("PICTURES", **left)), (".ff", lambda: (keys("/"), keys("teamlogos large t27"))), *idle,
                ("files-search", lambda: want("a search", any(r["id"] == "common/teamlogos/large/t27" for r in fb.info["rows"]), True)),
                (".fg", lambda: (fb.search(""), keys("zzzz"))), *idle, ("files-none", lambda: want("nothing found", len(fb.info["rows"]), 0))]

    def _scorebug_steps(self, click, want):
        """SCOREBUG with a real mouse: NHL27FM_TEST_CLOCK is a changed score clock. For a game on a drive where a folder beside it may be made."""
        import os
        from nhl27core import emulator, faceoff as FO
        from nhl27core.gamefiles import gamefolder as GF, scorebug as SB
        emulator.find_emulators = lambda *a: []              # the owner may be playing: nothing of that game is touched here
        sb, pr, clock, went, real = self.scorebug, self.presets, os.environ["NHL27FM_TEST_CLOCK"], [], FO.start
        idle = [(".sw", lambda: None)]                       # the runner waits while the page works
        own = sb.game()

        def state():
            i = sb.info
            return i["name"], i["inUse"], i["ok"], i["msg"]

        def start():
            FO.start, pr.allow_start = lambda fo, game, patch: went.append(game), True
            click("scorebugStart", name=True)
        return [
            (".sa", lambda: click("SCOREBUG")), ("scorebug-empty", lambda: want("the game's own", (state()[:2], len(sb.info["rows"]), sb.root()), (("NHL 27", True), 1, own))),
            (".sb", lambda: sb.importFile(__file__)), *idle, ("scorebug-refused", lambda: want("another file is refused", (sb.info["ok"], len(sb.info["rows"])), (False, 1))),
            (".sc", lambda: sb.importFile(clock)), *idle, ("scorebug-imported", lambda: want("imported, not used yet", (state()[1:], len(sb.info["rows"]), sb.root()), ((False, True, "IMPORTED"), 2, own))),
            (".sd", lambda: sb.importFile(clock)), *idle, (".se", lambda: want("the same once more", (state()[3], len(sb.info["rows"])), ("ALREADY HERE", 2))),
            (".sf", lambda: click("scorebugUse", name=True)), *idle,
            ("scorebug-used", lambda: want("in use, in its own folder", (state()[1:], sb.root() == (own if FO.WINDOWS else sb.folder()), sb.folder() != own, SB.unpack(SB.original(sb.folder()))[1] != SB.unpack(SB.original(own))[1]), ((True, True, ""), True, True, True))),
            (".sg", lambda: pr.refresh()), *idle, (".sg2", start), (".sg3", lambda: None), (".sg4", lambda: None),
            ("scorebug-start", lambda: want("the folder to choose in Faceoff", sb.info["told"], False) if FO.WINDOWS else want("START starts that folder", went, [sb.folder()])),
            (".sh", lambda: (setattr(FO, "start", real), setattr(pr, "allow_start", False))),
            (".si", lambda: click("NHL 27", ymin=130, xmax=600)), (".sj", lambda: click("scorebugUse", name=True)), *idle,
            ("scorebug-back", lambda: want("the game's own back, the folder gone", (state()[:2], sb.root(), GF.state(sb.folder()), sb.folder().parent.exists()), (("NHL 27", True), own, None, False))),
            (".sk", lambda: sb.pick(sb.info["rows"][1]["key"])), (".sl", lambda: click("scorebugRemove", name=True)),
            ("scorebug-removed", lambda: want("removed", (len(sb.info["rows"]), state()[3]), (1, "REMOVED"))),
        ]

    def _guide_steps(self, nav):
        """The pictures of docs/SCOREBUG.md, docs/HEADSHOTS.md and the jersey in docs/MODS.md. NHL27FM_TEST_LOGO, NHL27FM_TEST_PHOTO: made-up ones, these pictures are public."""
        import os
        from PySide6.QtQuick import QQuickItem
        from nhl27core import emulator
        emulator.find_emulators = lambda *a: []
        sb, rm, h, idle = self.scorebug, self.rosters, self.heads, [(".gw", lambda: None)]

        def page(name):
            self.win.setProperty("page", name)

        def sets(**kw):
            for k, v in kw.items():
                sb.set(k, v)
        if self.script == "guidebug":
            return [(".ga", lambda: page("scorebug")), *idle, (".gb", lambda: sb.new()), *idle,
                    (".gc", lambda: (sets(name="FRIDAY NIGHT", clubs=False, left="FRIDAY NIGHT HOCKEY", right="GAME 1", strip="#14305C", box="#0E0F12"), page("presets"))), (".gc2", lambda: page("scorebug")),
                    ("guide-start", lambda: None), (".gd", lambda: sb.logo(os.environ["NHL27FM_TEST_LOGO"])), ("guide-rows", lambda: None),
                    (".ge", lambda: sets(strip="#F2B705", box="#0E1E3C", solid=85, corner=14, team="fade")), ("guide-look", lambda: None),
                    (".gf", lambda: sb.new()), *idle, (".gg", lambda: (sets(name="ONE LINE", layout="line", strip="#B9BEC6", box="#0E0F12", solid=100, corner=5, team="full", score="gold", frame=False), page("presets"))), (".gg2", lambda: page("scorebug")),
                    ("guide-line", lambda: None), (".gh", lambda: sb.use()), *idle, *idle, ("guide-used", lambda: None),
                    (".gi", lambda: sb.new()), *idle, (".gj", lambda: (sets(name="FULL BAR", clubs=False, strip="#14305C", place="full", shots=True, light=True, joined=True, left="FRIDAY NIGHT HOCKEY", right="GAME 1"), sb.logo(os.environ["NHL27FM_TEST_LOGO"]), page("presets"))), (".gj2", lambda: page("scorebug")),
                    *idle, *idle, *idle, *idle, ("guide-bar", lambda: None),
                    (".gk", lambda: (sb.club("NJD"), sb.club("SEA"))), (".gl", lambda: next(x for x in self.win.findChildren(QQuickItem) if x.objectName() == "scorebugClubsOf").clicked.emit()), (".gm", lambda: sb.use()), *idle, *idle, *idle, *idle, ("guide-clubs", lambda: None)]
        if self.script == "guidejersey":
            mk = self.maker
            navy, teal, sand, white = 0x12213F, 0x1E8C93, 0xE9D9B0, 0xFFFFFF

            def look():
                d = mk._j()
                d["colours"]["jersey"] = [navy, teal, sand, navy, sand, teal, navy, teal, sand, navy, sand, white, navy, teal, sand]
                d["colours"]["text"] = [white, teal, navy] * 5
                mk.changed.emit()
                mk._redraw()
            return [(".ga", lambda: page("design")), *idle, (".gb", lambda: mk.create()), *idle, (".gc", lambda: (mk.rename("FRIDAY NIGHT"), mk.setDesign(2, 20))), *idle, (".gd", look), *idle,
                    (".ge", lambda: (mk.addPicture("file://" + os.environ["NHL27FM_TEST_LOGO"]), mk.setSize(0.17), mk.nudge(0, 24))), *idle, (".gf", lambda: mk.setTab("design")), *idle, *idle, ("guide-jersey", lambda: None)]
        return [(".ga", lambda: (rm.refresh(), rm.openRoster("base"), nav("rplayers"))), *idle,
                (".gb", lambda: (rm.selectName("Cole Caufield"), rm.setTab("new"), rm.setNew("first", "Sam"), rm.setNew("last", "Skaterson"), rm.setNew("team", "NEW JERSEY DEVILS · NHL"))), (".gc", lambda: rm.addNew()),
                (".gd", lambda: rm.setName("My players")), (".gd2", lambda: rm.save()), *idle, *idle, (".ge", lambda: (rm.setTab("ratings"), rm.setSearch("skaterson"), rm.selectName("Sam Skaterson"))), ("guide-card", lambda: None),
                (".gf", lambda: h.open(rm._sel)), (".gg", lambda: h.choose(os.environ["NHL27FM_TEST_PHOTO"])), *idle, ("guide-head", lambda: None), (".gh", lambda: h.close()), ("guide-card-after", lambda: None),
                (".gi", lambda: nav("rsave")), (".gj", lambda: rm.save()), *idle, *idle, ("guide-saved", lambda: None)]

    def _head_steps(self, nav):
        """A headshot with a real mouse: the photo NHL27FM_TEST_PHOTO for a player of a custom roster, saved, and into the second folder, there also beside a scorebug."""
        import os
        from pathlib import Path
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        from nhl27core import emulator, faceoff as FO, rosters as RS
        from nhl27core.gamefiles import gamefolder as GF, pictures as P
        from nhl27core.gamefiles.archive import GameFiles, decompress, zstd
        emulator.find_emulators = lambda *a: []              # the owner may be playing: nothing of that game is touched here
        h, rm, sb, w, keep, idle = self.heads, self.rosters, self.scorebug, self.win, {}, [(".hw", lambda: None)]
        _at, move, _click, want = self._mouse()

        def named(root, name):
            for c in root.childItems():
                if c.isVisible():
                    if c.objectName() == name:
                        return c
                    got = named(c, name)
                    if got:
                        return got

        def click(name):
            it = named(w.contentItem(), name)
            pt = it.mapToScene(it.boundingRect().center()).toPoint()
            move(pt)
            QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pt)
        photo, who, own = os.environ["NHL27FM_TEST_PHOTO"], os.environ.get("NHL27FM_TEST_PLAYER", "Michael Hage"), sb.game()

        def faces(root):
            with GameFiles(root) as g:
                return [P.image(*(decompress(g._range(x), zstd()) for x in locs[-2:]))[2] for _, locs in g.bundles("ui", f"ui/textures/common/playerportraits/p{keep['n']}_") if len(locs) == P.PARTS]

        def place():
            d = h._mine()
            return d and (round(d["size"], 3), round(d["x"]), round(d["y"]))

        def drag():
            keep["place"] = place()
            k = self.k()
            a, b = QPoint(round(700 * k), round(450 * k)), QPoint(round(760 * k), round(455 * k))
            QTest.mousePress(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, a)
            QTest.mouseMove(w, b)
            QTest.mouseRelease(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, b)

        def edits():
            return {k.split(".")[1]: v for k, v in rm._edits.get(rm._sel, {}).items()}

        def album():
            top = Path(os.environ["NHL27FM_CSV_DIR"]) / "photos é"
            top.mkdir(parents=True, exist_ok=True)
            names = [p.name for p in rm._r.players]
            pick = [p for p in rm._r.players if names.count(p.name) == 1 and p.team and p.name != who and "'" not in p.name][40:43]
            keep["pids"] = [p.pid for p in pick]
            for n in (pick[0].name.upper(), f"{pick[1].name} {pick[1].pid}", str(pick[2].pid), "Nobody Here"):
                (top / f"{n}.png").write_bytes(Path(photo).read_bytes())
            (top / "broken.jpg").write_bytes(b"no picture")
            h.importFolder(str(top))

        def written():
            r = RS.Roster(Path(rm.info["saveDir"]) / rm._key)
            return r.db.table("cPbu").get(r._bio_row(keep["pid"]), "rnOl"), r.db.table("cPbu").get(r._bio_row(keep["pid"]), "LcvS")
        return [
            (".ha", lambda: rm.openRoster(os.environ.get("NHL27FM_TEST_ROSTER", "RosterCustom2"))), (".hb", lambda: (nav("rplayers"), rm.selectName(who))), (".hb2", lambda: keep.update(pid=rm._sel)),
            ("heads-none", lambda: want("no picture yet", (rm.card["name"], rm.card["face"]), (who.upper(), ""))),
            (".hc", lambda: click("cardPicture")), ("heads-empty", lambda: want("the picture opens", (h.info["name"], h.info["own"]), (who.upper(), False))),
            (".hd", lambda: h.choose(__file__)), ("heads-refused", lambda: want("no picture: refused", (bool(h.info["msg"]), edits()), (True, {}))),
            (".he", lambda: h.choose(photo)), *idle, (".he2", lambda: keep.update(n=edits().get("rnOl"), place=place())),
            ("heads-chosen", lambda: want("cut out, his own folder, pending", (h.info["own"], h.info["plain"], edits() == {"rnOl": keep["n"], "LcvS": 1}, sorted(p.name for p in h._mine()["dir"].iterdir()), h._mine()["dir"].name),
                                          (True, True, True, ["headshot.json", "photo.png", "portrait.png"], f"{who} {keep['pid']}"))),
            (".hf", drag), (".hf2", lambda: want("dragged", (place()[1] - keep["place"][1] > 20, place()[0]), (True, keep["place"][0]))),
            (".hg", lambda: click("headBigger")), (".hg2", lambda: want("bigger", place()[0] > keep["place"][0], True)),
            (".hh", lambda: click("headCut")), ("heads-whole", lambda: want("with its background", h.info["cut"], False)), (".hh2", lambda: click("headCut")),
            (".hi", lambda: click("headRemove")), ("heads-removed", lambda: want("as before", (edits(), h.info["own"]), ({}, False))),
            (".hj", lambda: h.choose(photo)), *idle, (".hj2", lambda: want("the same number and place again", (edits().get("rnOl"), place()), (keep["n"], keep["place"]))),
            (".hk", lambda: QTest.keyClick(w, Qt.Key.Key_Escape)), ("heads-card", lambda: want("Esc closes it, the card shows him", (h.info["pid"], w.property("page"), rm.card["face"][:14]), (-1, "rplayers", "image://heads/"))),
            (".hl", lambda: nav("rsave")), ("heads-pending", lambda: want("one change: the picture", [c["text"] for c in rm.changes], ["PICTURE"])),
            (".hm", lambda: rm.save()), *idle, (".hm2", lambda: None), *idle,
            ("heads-saved", lambda: want("in the roster and in the game", (rm.info["msgOk"], written(), h.info["inGame"], sb.root() == (own if FO.WINDOWS else sb.folder()), len(faces(sb.folder())), len(set(faces(sb.folder()))), faces(sb.folder())[0] != faces(own)[0]),
                                         (True, (keep["n"], 1), True, True, 3, 1, True))),
            (".hn", lambda: sb.new()), *idle, (".hn1", lambda: sb.use()), *idle, (".hn2", lambda: want("with a scorebug beside it", (len(GF.state(sb.folder())["pictures"]) > 1, h.info["inGame"], faces(sb.folder())[0] != faces(own)[0]), (True, True, True))),
            (".ho", lambda: sb.pick("")), (".ho2", lambda: sb.use()), *idle, (".ho3", lambda: want("the scorebug goes, the headshot stays", (GF.state(sb.folder())["pictures"], sb.info["inUse"]), ([f"common/playerportraits/p{keep['n']}"], True))),
            (".hp", lambda: (nav("rplayers"), rm.selectName(who))), (".hp2", lambda: click("cardPicture")), ("heads-again", lambda: want("still there to change", (h.info["own"], place()), (True, keep["place"]))),
            (".hq", lambda: click("headRemove")), (".hq2", lambda: want("taken off again", edits().get("LcvS"), 0)),
            (".hr", lambda: QTest.keyClick(w, Qt.Key.Key_Escape)), (".hr1", lambda: (rm.discard(), nav("rsave"))), (".hr2", lambda: want("the button is there", (named(w.contentItem(), "headsImport").property("enabled_"), rm.info["pending"]), (True, False))),
            (".hs", album), *idle, *idle, ("heads-folder", lambda: want("a folder of photos", (h.info["import"]["msg"], h.info["import"]["left"], sorted(rm._edits) == sorted(keep["pids"]), len({e["cPbu.rnOl"] for e in rm._edits.values()}), len(rm.changes)),
                                                                        ("3 PHOTOS ADDED · 2 LEFT OUT", "broken: no such player\nNobody Here: no such player", True, 3, 3))),
            (".ht", lambda: rm.save()), *idle, *idle, (".ht1", lambda: None), *idle, ("heads-folder-saved", lambda: want("saved, and all in the game", (rm.info["msgOk"], h.info["inGame"], len(GF.state(sb.folder())["pictures"])), (True, True, len(h._all)))),
        ]

    def _teamedit_steps(self, nav):
        """ROSTERS > TEAMS with a real mouse: names, colours, gear and arena of Montreal; saved, and the names in the second folder."""
        from pathlib import Path
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from nhl27core import emulator, faceoff as FO, rosters as RS, rostertables as RT
        from nhl27core.gamefiles.archive import GameFiles
        from nhl27core.gamefiles.tables import read_strings
        emulator.find_emulators = lambda *a: []              # the owner may be playing: nothing of that game is touched here
        te, rm, sb, w, idle = self.scorebug.names, self.rosters, self.scorebug, self.win, [(".tw", lambda: None)]
        _at, move, _click, want = self._mouse()

        def named(name, root=None):
            for c in (root or w.contentItem()).childItems():
                if c.isVisible():
                    got = c if c.objectName() == name else named(name, c)
                    if got:
                        return got

        def press(pt):
            move(pt)
            QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pt)

        def click(name):
            it = named(name)
            press(it.mapToScene(it.boundingRect().center()).toPoint())

        def write(name, text):
            click(name)
            QTest.keyClick(w, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
            for c in text:
                QTest.keyClick(w, c)
            QTest.keyClick(w, Qt.Key.Key_Return)

        def typed(text):                                     # into the palette's field, which has the focus
            for c in text:
                QTest.keyClick(w, c)
            QTest.keyClick(w, Qt.Key.Key_Return)

        def club():
            return te.info["club"]

        def first():
            return club()["colours"][0]["items"][0]["value"]

        def names():
            return [x["value"] for x in club()["names"]]

        def purple():
            c = te.picture.now["helmet"].pixelColor(200, 150)
            return c.blue() > 2 * c.green() and c.red() > 2 * c.green()

        def written():
            r = RS.Roster(Path(rm.info["saveDir"]) / rm._key)
            t, c = r.db.table(RT.TEAM), RT.codes(RT.TEAM)
            row = RT.rows(t, c)[15]
            hats, menu = RT.gear(r.db.table(RT.GEAR), 15), RT.menu(r.db.table(RT.JERSEY), 15)
            shell = lambda key: RT.worn(hats, RT.HELMET, int(key.split("_")[0]), int(key.split("_")[2]))["zones"][0]                             # noqa: E731
            return RT.read(t, c, row, "feprimarycolor"), *(shell(next(x["key"] for x in menu if x[k])) == 0x8000FF for k in ("home", "away"))

        def worn(what):
            return {te._now(RT.GEAR, te._worn(15, what, j)["row"], "zone1") for j in te._jerseys(15).values()}

        def texts(root):
            out = []
            for lang in ("eng_us", "fre_fr"):
                with GameFiles(root) as g:
                    t = {k.lower(): v for k, v in read_strings(g.read(g.find(f"loc/{lang}.db"))).items()}
                out += [t["nhlteamname_mtl"], t["nhlteamname_abbr3_mtl"], t["teamline2_mtl"], t["nhlteamname_tor"]]
            return out
        new = ["Testville Bears", "TST", "Bears", "Toronto Maple Leafs"]
        return [
            (".ta", lambda: (rm.refresh(), rm.openRoster("base"))), *idle, (".tb", lambda: nav("rteams")), ("teams-open", lambda: want("Montreal, nothing pending", (club()["name"], names(), rm.info["pending"]), ("MONTREAL CANADIENS", ["Montreal", "Canadiens", "Montreal Canadiens", "MTL"], False))),
            (".tb1", lambda: te.setLeague("World Juniors")), (".tb2", lambda: te.select(342)), (".tb3", lambda: (te.rename("city", "No"), te.setLink("arena", "EDMONTON OILERS"))),
            ("teams-national", lambda: want("Canada's juniors in Edmonton, no names to change", (club()["name"], club()["arena"], club()["names"], len(te.info["clubs"]), [x["text"] for x in te.changes()]), ("CANADA - MENS JUNIORS", "EDMONTON OILERS", [], 10, ["HOME ARENA"]))),
            (".tb4", lambda: (te.setLink("arena", "OWN"), te.setLink("horn", "EDMONTON OILERS"))), ("teams-national-horn", lambda: want("Edmonton's horn in its own arena", (club()["ownArena"], club()["horn"]), (True, "EDMONTON OILERS"))),
            (".tb5", lambda: te.revert()), (".tb6", lambda: (te.select(15), want("back, nothing pending", (club()["name"], rm.info["pending"]), ("MONTREAL CANADIENS", False)))),
            (".tc", lambda: click("feprimarycolor")), ("teams-palette", lambda: typed("00c040")),
            (".tc1", lambda: click("feprimarycolor")), (".tc2", lambda: click("pick3")), (".tc3", lambda: want("a colour of the palette", (first(), named("palette")), (te.info["palette"][3], None))),
            (".tc4", lambda: click("feprimarycolor")), (".tc5", lambda: click("pickBack")), (".tc6", lambda: want("back to the old one", rm.info["editedTeams"], 0)), (".tc7", lambda: click("feprimarycolor")), (".tc8", lambda: typed("00c040")),
            ("teams-colour", lambda: want("menu colour", (club()["colours"][0]["items"][0]["value"], rm.info["editedTeams"]), ("#00C040", 1))),
            (".td", lambda: click("helmet_2440051")), (".td1", lambda: typed("#8000FF")), ("teams-helmet", lambda: want("helmet colour", [x["value"] for x in club()["gear"][0]["items"] if x["key"] == "2440051"], ["#8000FF"])), ("teams-helmet-drawn", lambda: want("the picture is that colour", (sorted(club()["pictures"]), purple()), (["gloves", "helmet"], True))),
            (".te", lambda: click("gloves_2440051")), (".te1", lambda: typed("zzz")), (".te2", lambda: want("no colour: nothing", [x["text"] for x in te.changes()], ["MENUS · HELMET"])), (".te3", lambda: [QTest.keyClick(w, Qt.Key.Key_Escape) for _ in range(2)]), (".te4", lambda: want("Esc empties, then closes the palette", w.property("page"), "rteams")),
            (".tf", lambda: te.setJersey("AWAY")), ("teams-away", lambda: want("the away helmet is its own", (club()["jersey"], club()["gear"][0]["items"][0]["value"] != "#8000FF", "helmet" in club()["pictures"]), ("AWAY", True, True))),
            (".tf1", lambda: click("gearJersey")), (".tf1a", lambda: [QTest.keyClick(w, k) for k in (*[Qt.Key.Key_Up] * 30, Qt.Key.Key_Return)]), (".tf1b", lambda: want("HOME from the list, its helmet not yet on all", (club()["jersey"], club()["toAll"]), ("HOME", "wait"))),
            (".tf2", lambda: click("gloves_2440051")), (".tf3", lambda: typed("00FF00")), (".tf4", lambda: want("one set's gloves", len(worn("gloves")) > 1, True)), (".tf5", lambda: click("gearToAll")),
            ("teams-all", lambda: want("every jersey, coloured before", (worn("gloves"), worn("helmet"), club()["toAll"]), ({0x00FF00}, {0x8000FF}, "done"))), (".tf6", lambda: te.setJersey("AWAY")), ("teams-all-away", lambda: want("the away set shows it", club()["gear"][0]["items"][0]["value"], "#8000FF")),
            (".tg", lambda: (te.setLink("horn", "TORONTO MAPLE LEAFS"), te.setArenaName("Test Arena"))),
            ("teams-links", lambda: want("horn, arena name", (club()["horn"], club()["arenaName"]), ("TORONTO MAPLE LEAFS", "Test Arena"))),
            (".th", lambda: te.setLink("arena", "TORONTO MAPLE LEAFS")), ("teams-arena", lambda: want("another club's arena", (club()["arena"], club()["ownArena"]), ("TORONTO MAPLE LEAFS", False))), (".th1", lambda: te.setLink("arena", "OWN")),
            (".ti", lambda: write("name_city", "Testville")), (".ti1", lambda: write("name_nickname", "Bears")), (".ti2", lambda: write("name_abbr", "tor")),
            ("teams-taken", lambda: want("TOR is taken, the full name follows", (names(), te.info["names"]["error"]), (["Testville", "Bears", "Testville Bears", "MTL"], "TOR IS TORONTO MAPLE LEAFS"))),
            (".tj", lambda: write("name_abbr", "tst")), ("teams-names", lambda: want("names wait", (names()[3], te.info["names"]["wait"]), ("TST", True))),
            (".tk", lambda: click("namesToGame")), *idle, *idle, ("teams-in-game", lambda: want("in the game's second folder, in every language", (te.info["names"]["inGame"], texts(sb.folder()), sb.root() == (sb.game() if FO.WINDOWS else sb.folder())), (True, new * 2, True))),
            (".tl", lambda: nav("rsave")), ("teams-pending", lambda: want("one team on the SAVE page", [(x["name"], x["text"]) for x in rm.changes], [("MONTREAL CANADIENS", "MENUS · HELMET · GLOVES · GOAL HORN · ARENA NAME")])),
            (".tm", lambda: rm.save()), *idle, *idle, ("teams-saved", lambda: want("in the new roster", (rm.info["msgOk"], written(), rm.info["pending"]), (True, (0x00C040, True, True), False))),
            (".tn", lambda: nav("rteams")), ("teams-again", lambda: want("opened again", (club()["colours"][0]["items"][0]["value"], names()[2]), ("#00C040", "Testville Bears"))),
            (".to", lambda: click("teamRevert")), (".to1", lambda: want("names undone, the roster's stay", (names()[2], te.info["names"]["wait"]), ("Montreal Canadiens", True))),
            (".tp", lambda: click("namesToGame")), *idle, *idle, ("teams-back", lambda: want("no second folder left", (sb.folder().exists(), te.info["names"]["wait"]), (False, False))),
            (".tq", lambda: te.search("marl")), ("teams-search", lambda: want("found", [x["name"] for x in te.info["clubs"]], ["TORONTO MARLIES"])), (".tq1", lambda: click("team63")), ("teams-ahl", lambda: want("an AHL club", (club()["name"], te.info["league"]), ("TORONTO MARLIES", "AHL"))),
        ]

    def _own_scorebug_steps(self, click, want):
        """One made from NHL27FM_TEST_LOGO: every control with a real mouse, into the second folder, out as a PNG and in again."""
        import os
        import re
        from pathlib import Path
        from PySide6.QtGui import QImage
        from PySide6.QtTest import QTest
        from nhl27core import emulator
        from nhl27core.gamefiles import clockskin as C, gamefolder as GF, pictures as P, scorebug as SB
        from nhl27core.gamefiles.archive import GameFiles, decompress, zstd
        emulator.find_emulators = lambda *a: []              # the owner may be playing: nothing of that game is touched here
        sb, w, was, idle = self.scorebug, self.win, [], [(".tw0", lambda: None)]
        own = sb.game()

        def made():
            """The folder a match is played from; on Windows the player picks it in Faceoff, and START knows only the game's own."""
            return sb.folder() if GF.state(sb.folder()) else sb.root()

        def keys(text):
            for c in text:
                QTest.keyClick(w, c)

        def design():
            return sb.info["design"]

        def front(root):
            with GameFiles(root) as g:
                locs = [x for _, x in g.bundles("ui", "ui/textures/" + C.FRONT[0] + "_")][-1]
                return P.image(*(decompress(g._range(x), zstd()) for x in locs[-2:]))[2]

        def spot():
            with GameFiles(made(), SB.COLLECTOR) as g:
                return tuple(int(x) for x in re.search(rb'"x": (\d+)\.0,\s+"y": (\d+)\.0', g.read(SB.LAYOUT)[g.read(SB.LAYOUT).index(b"NewScoreClock"):]).groups())

        def saved():
            return Path(sb.info["saved"]) / "MY-SCOREBUG-TNT.png"
        if self.script == "clubbug":                         # scorebugs that belong to clubs: a walk of its own
            def copies():
                """How many whole score clocks the game folder holds beside the game's own."""
                with GameFiles(made(), SB.COLLECTOR) as g:
                    body = SB.unpack(g.read(SB.NAME))[1]
                return sum(f"widgets/scorecloc{i}/ScoreclockWdgt\0".encode() in body for i in range(1, 10))

            def team(club):
                return next((t["mine"], t["other"]) for t in sb.info["teams"] if t["club"] == club)

            def subs():
                return {r["name"]: (r["sub"], r["on"]) for r in sb.info["rows"] if r["key"]}
            return [
                (".c", lambda: click("SCOREBUG")), (".c1", lambda: click("scorebugNew", name=True)), *idle, (".c2", lambda: sb.set("name", "ONE")), (".c3", lambda: click("scorebugClubsOf", name=True)),
                ("scorebug-clubs", lambda: want("every club, none chosen", (len(sb.info["teams"]), any(t["mine"] or t["other"] for t in sb.info["teams"]), sb.info["stale"]), (32, False, False))),
                (".c4", lambda: click("scorebugClub-BOS", name=True)), (".c5", lambda: click("scorebugClub-TBL", name=True)), (".c6", lambda: click("scorebugClub-MTL", name=True)), (".c7", lambda: click("scorebugClub-MTL", name=True)),
                (".c8", lambda: want("two clubs, a third taken back", (team("BOS"), team("TBL"), team("MTL"), subs()["ONE"]), ((True, ""), (True, ""), (False, ""), ("BOS TBL", False)))),
                (".c9", lambda: click("scorebugUse", name=True)), *idle, ("scorebug-clubs-used", lambda: want("beside the game's own", (copies(), sb.info["inUse"], sb.info["default"], sb.info["can"], sb.info["rows"][0]["on"], subs()["ONE"]), (2, True, False, False, True, ("BOS TBL", True)))),
                (".d", lambda: click("scorebugClubsOf", name=True)), (".d1", lambda: want("the game's own logo stays for the others", C.LOGO in GF.state(sb.folder())["pictures"], False)),
                (".d2", lambda: click("scorebugNew", name=True)), *idle, (".d3", lambda: sb.set("name", "SECOND WITH A LONG NAME")), (".d3b", lambda: click("swatch#C8102E", name=True)), (".d4", lambda: click("scorebugClubsOf", name=True)), (".d5", lambda: click("scorebugClub-BOS", name=True)), (".d6", lambda: click("scorebugClub-BOS", name=True)),
                (".d7", lambda: want("a club taken over, then left", (team("BOS"), team("TBL"), sb.info["stale"]), ((False, ""), (False, "ONE"), False))),
                (".d8", lambda: click("scorebugUse", name=True)), *idle, ("scorebug-clubs-other", lambda: want("this one for all others", (copies(), sb.info["default"], sb.info["stale"], C.LOGO in GF.state(sb.folder())["pictures"], subs()), (2, True, False, True, {"ONE": ("TBL", True), "SECOND WITH A LONG NAME": ("ALL OTHERS", True)}))),
                (".e", lambda: sb.pick("ONE")), (".e1", lambda: sb.set("box", "#0E1E3C")), ("scorebug-clubs-changed", lambda: want("a change waits", (sb.info["stale"], sb.info["can"], subs()["ONE"][1]), (True, True, False))),
                (".e2", lambda: click("scorebugUse", name=True)), *idle, (".e3", lambda: want("and goes in; the other one stays in use", (sb.info["stale"], sb._used()), (False, "SECOND WITH A LONG NAME"))),
                (".e4", lambda: sb.set("name", "RENAMED")), (".e5", lambda: sb.pick("SECOND WITH A LONG NAME")), (".e6", lambda: want("its clubs follow its name", subs().get("RENAMED"), ("TBL", True))),
                (".e7", lambda: sb.pick("RENAMED")), (".e8", lambda: click("scorebugRemove", name=True)), (".e9", lambda: sb.pick("SECOND WITH A LONG NAME")), ("scorebug-clubs-removed", lambda: want("removed: its clubs are free", (sb.info["stale"], sb._clubs()), (True, {}))),
                (".f", lambda: click("scorebugUse", name=True)), *idle, (".f1", lambda: want("one alone again", (copies(), sb.info["stale"]), (0, False))),
                (".f2", lambda: sb.pick("")), (".f3", lambda: click("scorebugUse", name=True)), *idle, (".f4", lambda: want("the game's own back", (sb.root(), GF.state(sb.folder())), (own, None))),
            ]
        if self.script == "placebug":                        # where on the screen it lies: a walk of its own
            return [
                (".w", lambda: click("SCOREBUG")), (".wa", lambda: click("scorebugNew", name=True)), *idle, (".wb", lambda: sb.set("name", "MY SCOREBUG TNT")), (".wc", lambda: sb.logo(os.environ["NHL27FM_TEST_LOGO"])),
                (".w1", lambda: click("scorebug-place-full", name=True)), (".w1b", lambda: click("scorebugLeft", name=True)), (".w1c", lambda: keys("hockey night")),
                ("scorebug-full", lambda: want("a bar over the whole screen", ([design()[k] for k in ("place", "layout")], sb.info["stale"]), (["full", "line"], False))),
                (".w2", lambda: click("scorebugUse", name=True)), *idle, ("scorebug-full-used", lambda: want("it lies at the lower edge, in pictures of its own", (sb.info["stale"], spot(), C.WIDE_FRONT[0] in GF.state(sb.folder())["pictures"]), (False, (0, 1034), True))),
                (".w3", lambda: click("scorebugPng", name=True)), (".w3b", lambda: want("saved as wide as the screen", QImage(str(saved())).width(), 2 * C.WIDE[0])), (".w3c", lambda: sb.importFile(str(saved()))), *idle,
                ("scorebug-full-whole", lambda: want("a finished long bar", [design()[k] for k in ("whole", "place", "layout")], [True, "full", "line"])),
                (".w4", lambda: (sb.set("place", "top"), want("stays long", design()["place"], "full"), sb.remove(), sb.pick("MY SCOREBUG TNT"))), *idle,
                (".w5", lambda: click("scorebug-place-bottom", name=True)), (".w6", lambda: click("scorebugUse", name=True)), *idle, ("scorebug-bottom-used", lambda: want("lower left", (spot(), design()["layout"]), ((290, 900), "line"))),
                (".v6", lambda: click("scorebug-layout-rows", name=True)), (".v6b", lambda: click("scorebugUse", name=True)), *idle, ("scorebug-bottom-rows", lambda: want("two rows there", (spot(), design()["layout"]), ((290, 930), "rows"))),
                (".v6c", lambda: click("scorebug-place-top", name=True)), (".v6d", lambda: click("scorebugUse", name=True)), *idle, (".v7", lambda: want("and back", (spot(), design()["layout"], design()["place"]), ((40, 36), "rows", "top"))),
                (".x1", lambda: click("scorebugEarly", name=True)), (".x1b", lambda: click("scorebugLight", name=True)), ("scorebug-time-first", lambda: want("the time first, a light box for the logo", [design()[k] for k in ("early", "light", "layout")], [True, True, "rows"])),
                (".x2", lambda: click("scorebug-layout-line", name=True)), (".x3", lambda: click("scorebugShots", name=True)), (".x4", lambda: click("scorebugJoined", name=True)),
                ("scorebug-shots", lambda: want("shots, the score in the club's colour", [design()[k] for k in ("shots", "joined", "early", "light")], [True] * 4)),
                (".x5", lambda: click("scorebugUse", name=True)), *idle, ("scorebug-shots-used", lambda: want("in the wide pictures, at its usual place", (spot(), C.WIDE_FRONT[0] in GF.state(sb.folder())["pictures"]), ((40, 36), True))),
                (".y1", lambda: click("scorebugExport", name=True)), *idle, ("scorebug-export", lambda: want("one file for others", (sb.info["ok"], Path(sb.info["saved"], "MY SCOREBUG TNT.nhlmbug").is_file()), (True, True))),
                (".y2", lambda: click("scorebugNew", name=True)), *idle, (".y2b", lambda: sb.set("name", "SECOND")), (".y3", lambda: click("scorebugExportAll", name=True)), *idle, (".y3b", lambda: was.append(Path(sb.info["msg"][7:]).name)),
                (".y4", lambda: sb.importFile(str(next(f for f in Path(sb.info["saved"]).glob("*.nhlmbug") if f.name.upper() == was[-1])))), *idle, (".y4b", lambda: want("nothing twice", (sb.info["msg"], sb.info["owns"]), ("ALREADY HERE", 2))),
                (".y5", lambda: sb.pick(next(r["key"] for r in sb.info["rows"] if r["name"] == "SECOND"))), (".y5b", lambda: click("scorebugRemove", name=True)), (".y5c", lambda: want("gone", sb.info["owns"], 1)),
                (".y6", lambda: sb.importFile(str(next(f for f in Path(os.environ["NHL27FM_CSV_DIR"]).rglob("*.nhlmbug") if f.name.upper() == was[-1])))), *idle, ("scorebug-pack", lambda: want("only the missing one comes back", (sb.info["name"], sb.info["msg"], sb.info["owns"], bool(design()["picture"])), ("SECOND", "IMPORTED", 2, True))),
                (".y7", lambda: click("scorebugRemove", name=True)),
                (".wx", lambda: sb.pick("")), (".wy", lambda: click("scorebugUse", name=True)), *idle, (".wz", lambda: want("the game's own back", (sb.root(), GF.state(sb.folder())), (own, None))),
            ]
        return [
            (".t0", lambda: click("SCOREBUG")), (".ta", lambda: click("scorebugNew", name=True)), *idle, ("scorebug-new", lambda: want("a new one", (sb.info["name"], design()["art"], bool(design()["picture"])), ("MY SCOREBUG", False, True))),
            (".tb", lambda: sb.logo(__file__)), (".tb2", lambda: want("no picture: refused", (sb.info["ok"], design()["art"]), (False, False))),
            (".tc", lambda: sb.logo(os.environ["NHL27FM_TEST_LOGO"])), (".td", lambda: click("scorebugName", name=True)), (".te", lambda: keys(" tnt")),
            (".tf", lambda: click("scorebugRight", name=True)), (".tg", lambda: keys("game 1")),
            ("scorebug-design", lambda: want("name, logo and text", (sb.info["name"], design()["art"], design()["right"]), ("MY SCOREBUG TNT", True, "GAME 1"))),
            (".th", lambda: click("swatch#C8102E", name=True)), (".ti", lambda: click("swatch#0E1E3C", name=True)), (".tj", lambda: click("scorebugClubs", name=True)), (".tj2", lambda: click("scorebugCut", name=True)),
            ("scorebug-design-other", lambda: want("colours and switches", [design()[k] for k in ("strip", "box", "clubs", "cut")], ["#C8102E", "#0E1E3C", False, False])),
            (".u1", lambda: click("scorebug-corner-14", name=True)), (".u2", lambda: click("scorebug-solid-65", name=True)), (".u3", lambda: click("scorebug-team-bar", name=True)),
            ("scorebug-design-shape", lambda: want("corners, glass, bar", [design()[k] for k in ("corner", "solid", "team")], [14, 65, "bar"])),
            (".tk", lambda: click("scorebugTop", name=True)), ("scorebug-design-low", lambda: want("no strip", design()["top"], False)),
            (".tl", lambda: (click("scorebugTop", name=True))), (".tl2", lambda: click("scorebugCut", name=True)), (".tl3", lambda: click("scorebugClubs", name=True)),
            (".tm", lambda: click("scorebugUse", name=True)), *idle,
            ("scorebug-own-used", lambda: (was.append(front(made())), want("in the second folder", (sb.info["inUse"], sb.info["stale"], made() == sb.folder(), was[0] != front(own)), (True, False, True, True)))),
            (".tn", lambda: click("swatch#1E7A46", name=True)), ("scorebug-own-changed", lambda: want("a change waits", sb.info["stale"], True)),
            (".to", lambda: click("scorebugUse", name=True)), *idle, (".tp", lambda: want("and goes in", (sb.info["stale"], front(made()) != was[0]), (False, True))),
            (".tq", lambda: click("scorebugPng", name=True)), ("scorebug-png", lambda: want("saved as a PNG", (QImage(str(saved())).width(), sb.info["ok"]), (2 * C.SIZE[0], True))),
            (".tr", lambda: sb.importFile(str(saved()))), *idle, ("scorebug-whole", lambda: want("a finished picture", (sb.info["name"], design()["whole"], design()["art"]), ("MY-SCOREBUG-TNT", True, True))),
            (".ts", lambda: sb.importFile(os.environ["NHL27FM_TEST_LOGO"])), (".tt", lambda: want("another size is refused", sb.info["ok"], False)),
            (".tu", lambda: (was.append(front(made())), click("scorebugUse", name=True))), *idle,
            ("scorebug-whole-used", lambda: want("the same picture comes out", max(abs(a - b) for a, b in zip(front(made())[3::4], was[1][3::4])) < 40, True)),
            (".v1", lambda: sb.pick("MY SCOREBUG TNT")), (".v2", lambda: click("scorebug-layout-line", name=True)), (".v3", lambda: click("scorebugGold", name=True)), (".v4", lambda: click("scorebug-team-full", name=True)), (".v4b", lambda: click("scorebugFrame", name=True)),
            ("scorebug-line", lambda: want("one line, gold score", [design()[k] for k in ("layout", "score", "team", "frame")], ["line", "gold", "full", False])),
            (".v5", lambda: click("scorebugUse", name=True)), *idle, ("scorebug-line-used", lambda: want("one line in the second folder", (sb.info["inUse"], sb.info["stale"], len(GF.state(sb.folder())["pictures"]) if "pictures" in GF.state(sb.folder()) else 6), (True, False, 6))),
            (".v6", lambda: click("scorebug-layout-rows", name=True)), (".v7", lambda: want("and back", design()["layout"], "rows")),
            (".tv", lambda: sb.pick("")), (".tw", lambda: click("scorebugUse", name=True)), *idle, (".tx", lambda: want("the game's own back", (sb.root(), GF.state(sb.folder())), (own, None))),
        ]

    def _unlock_steps(self, click, want, keys, left):
        """UNLOCK with a real mouse, and SAVE: for copies of the saves only."""
        from nhl27core import faceoff as FO
        from pathlib import Path
        from nhl27core import jerseyunlock as JU
        from nhl27core.container import read_slot
        w, je, un, keep = self.win, self.jerseys, self.unlock, {}
        right = {"xmin": 1440}

        def files():
            return {p.name: (p / "DATA").read_bytes() for p in Path(self.b.save_dir).iterdir() if (p / "DATA").is_file()}

        def saved():
            new = [n for n in files() if n not in keep["files"]]
            return JU.lines(read_slot(Path(self.b.save_dir) / new[0]).dec) if len(new) == 1 else []

        def pick(jersey):
            je.show(jersey[0])
            je.pick(next(j["id"] for j in je.rows if j["key"] == jersey[1]))
        digital, allstar, sabres = "2_15_3", "1_31_2", "0_3_3"
        return [
            (".ua", lambda: click("JERSEYS")), (".ub", lambda: keep.update(files=files())), (".ub2", lambda: None),
            (".uc", lambda: want("the roster the game loads is chosen", (un.info["ready"], un.info["pending"], un.info["canSave"]), (True, 0, False))),
            (".uc2", lambda: (je.choose("nhl"), je.pick(next(j["id"] for j in je.rows if j["key"] == allstar)))), (".uc3", lambda: click("UNLOCK", ymin=780, **right)),
            ("unlock-no-club", lambda: want("a club that is gone: a team has to be chosen first", (un.info["can"], un.info["team"], un.info["count"]), (True, "", 0))),
            (".ud", lambda: pick(("Montreal Canadiens", digital))),
            ("unlock-hidden", lambda: want("its own club is offered", (un.info["can"], un.info["team"], un.info["has"]), (True, "MONTREAL CANADIENS · NHL", False))),
            (".ue", lambda: click("UNLOCK", ymin=780, **right)),
            ("unlock-one", lambda: want("unlocked, not saved yet", ([(r["to"], r["state"]) for r in un.info["rows"]], un.info["has"], un.info["canSave"], files() == keep["files"]),
                                       ([("MONTREAL CANADIENS · NHL", "new")], True, True, True))),
            (".uf", lambda: pick(("Buffalo Sabres", sabres))), (".ug", lambda: click("BUFFALO SABRES · NHL", **right)), (".ug2", lambda: keys("montreal")),
            ("unlock-teams", lambda: None), (".ug3", lambda: self._key_return()),
            (".uh", lambda: want("another team by typing", un.info["team"], "MONTREAL CANADIENS · NHL")), (".ui", lambda: click("UNLOCK", ymin=780, **right)),
            (".uj", lambda: je.choose("nhl")), (".uj2", lambda: je.pick(next(j["id"] for j in je.rows if j["key"] == allstar))),
            (".uk", lambda: want("a club that is gone: the team chosen last", un.info["team"], "MONTREAL CANADIENS · NHL")), (".ul", lambda: click("UNLOCK", ymin=780, **right)),
            ("unlock-three", lambda: want("three", (un.info["count"], un.info["pending"]), (3, 3))),
            (".um", lambda: click("TAKE OUT", **right)), (".un", lambda: want("and out again", un.info["count"], 2)), (".uo", lambda: click("UNLOCK", ymin=780, **right)),
            (".up", lambda: click("SAVE NEW ROSTER  ⟶", **right)), (".up2", lambda: None), (".up3", lambda: None), (".up4", lambda: None),
            ("unlock-saved", lambda: want("saved as a new roster, every other file as it was", (un.info["ok"], un.info["msg"], un.info["step"][:45], un.info["pending"], un.info["count"],
                                          {k: v for k, v in files().items() if k in keep["files"]} == keep["files"], [x for x in saved() if x[0] == 15][-3:]),
                                          (True, "SAVED", "IN THE GAME: CUSTOMIZE > ACTIVE ROSTER > CUST", 0, 3, True, [(15, digital), (15, sabres), (15, allstar)]))),
            (".uq", lambda: want("the saved roster is open", un.info["roster"].startswith(tuple(x for x in un.info["rosters"] if "+ JERSEYS" in x)), True)),
            (".ur", lambda: pick(("Montreal Canadiens", digital))), (".us", lambda: click("TAKE OUT", **right)),
            ("unlock-out", lambda: want("marked to be taken out", [(r["key"], r["state"]) for r in un.info["rows"] if r["state"]], [(digital, "out")])),
            (".us2", lambda: (keep.update(names=sorted({n.split("/")[0] for n in files()}), over=un._key), click("SAVE OVER", **right))), ("unlock-over-ask", lambda: want("it asks first", un.info["pending"], 1)),
            (".us3", lambda: click("SAVE OVER  ⟶")), *[(".us4", lambda: None)] * 4,
            ("unlock-over", lambda: want("saved over, no new roster", (un.info["ok"], un.info["msg"], un.info["pending"], un.info["count"], un._key == keep["over"], sorted({n.split("/")[0] for n in files()}) == keep["names"]),
                                         (True, "SAVED", 0, 2, True, True))),
            (".ut", lambda: pick(("Montreal Canadiens", "2_15_0"))), ("unlock-in-menu", lambda: want("one of the game's own menu", (un.info["can"], un.info["why"]), (False, "IN THE GAME'S MENU"))),
            (".uv", lambda: (je.setShow("hidden"), je.choose(""))), (".uw", lambda: je.pick(next(j["id"] for j in je.rows if not JU.ADDRESS.fullmatch(j["key"])))),
            ("unlock-cannot", lambda: want("no menu can show it", (un.info["can"], un.info["why"]), (False, "NO MENU CAN SHOW IT"))),
            (".va", lambda: (un.setRoster(next(x for x in un.info["rosters"] if x.startswith("DEFAULT"))), pick(("Toronto Maple Leafs", "2_27_5")), keep.update(files=files()))),
            (".vb", lambda: click(un.info["every"], **right)),
            ("unlock-all", lambda: want("all hidden ones of a team", ({r["key"] for r in un.info["rows"]} == {j["key"] for j in je.rows if j["hidden"]}, un.info["count"] > 1, un.info["every"][:12]), (True, True, "TAKE ALL OUT"))),
            (".vc", lambda: click(un.info["every"], **right)), (".vd", lambda: want("and all out", (un.info["count"], un.info["pending"]), (0, 0))),
            (".ve", lambda: click(un.info["every"], **right)), (".vf", lambda: click("SAVE NEW ROSTER  ⟶", **right)), (".vf2", lambda: None), (".vf3", lambda: None), (".vf4", lambda: None),
            ("unlock-from-default", lambda: want("from the game's default roster", (un.info["msg"], un.info["roster"].startswith("DEFAULT ROSTER + JERSEYS"), sum(a in un._hidden() for _, a in saved()) == un.info["count"] > 1),
                                                 ("SAVED", True, True))),
            (".vg", lambda: click(un.info["every"], **right)), (".vg2", lambda: self._fill_rosters()), (".vg3", lambda: un.refresh()),
            ("unlock-no-place", lambda: want("all eleven places used", (un.info["pending"] > 1, un.info["target"], un.info["canSave"]), (True, "", False))),
            (".vh", lambda: click(un.info["every"], **right)),
            (".ux", lambda: [un.flip(row, a) for row, a in zip((t["row"] for t in JU.teams() for _ in range(3)), un._hidden())]),
            ("unlock-many", lambda: want("a long list", un.info["count"] > 400, True)),
            (".vi", lambda: [un.flip(t["row"], a) for t in JU.teams()[200:] for a in list(un._hidden())[:3] if un.info["room"]]),
            (".vj", lambda: pick(("Buffalo Sabres", sabres))), (".vj2", lambda: un.setTeam("VEGAS GOLDEN KNIGHTS · NHL")), (".vk", lambda: click("UNLOCK", ymin=780, **right)),
            ("unlock-full", lambda: want("no room left", (un.info["room"], un.info["msg"], un.info["ok"]), (0, "THE ROSTER IS FULL", False))),
            (".wa", lambda: (un.refresh(), un._open(next(x["key"] for x in un._lib if x["game"])), un.refresh())), (".wb", lambda: click("MENU ORDER", **right)), (".wc", lambda: un.setOrderTeam(next(t for t in un.info["teams"] if t.startswith("TORONTO MAPLE LEAFS")))),
            (".wc2", lambda: want("the chosen team's menu", un.info["orderTeam"].startswith("TORONTO MAPLE LEAFS"), True)),
            (".wc3", lambda: self.jerseys.show("Boston Bruins")), ("unlock-order-follows", lambda: want("another team in the list: its menu", un.info["orderTeam"].startswith("BOSTON BRUINS"), True)),
            (".wc4", lambda: self.jerseys.show("Toronto Maple Leafs")),
            (".wd", lambda: keep.update(order=[x["key"] for x in un.info["order"]])), (".we", lambda: un.place(keep["order"][4], 0)),
            ("unlock-order", lambda: want("another home jersey", ([x["key"] for x in un.info["order"]][:3], [x["mark"] for x in un.info["order"]][:3], un.info["pending"]),
                                          ([keep["order"][4], *keep["order"][:2]], ["HOME", "AWAY", ""], un.info["pending"] or 1))),
            (".wf", lambda: [un.place(a, i) for i, a in enumerate(keep["order"])]), (".wg", lambda: want("back in its order: nothing to save for it", un._sorted(), {})),
            (".xa", lambda: (keep.update(n=un.info["pending"]), click("SCOREBUG LOGO", **right))), *[(".xa1", lambda: None)] * 6,
            ("logos-menu", lambda: want("the older logos are known", (un.info["view"], un.info["fit"][:13], un.info["pending"]), ("logos", "FIT ALL TEAMS", keep["n"]))),
            (".xb", lambda: click(un.info["order"][1]["name"], **right)), (".xb1", lambda: None),
            ("logos-pick", lambda: want("the logos, the club's first and then its own older ones", (un.info["logoOf"], [m["n"] for m in un.info["marks"]][0], {5012, 5014} <= {m["n"] for m in un.info["marks"][1:4]}), (un.info["order"][1]["key"], -1, True))),
            (".xc", lambda: un.setLogo(5014)), ("logos-one", lambda: want("one chosen", (un.info["logoOf"], un.info["order"][1]["logo"], un.info["pending"] - keep["n"]), ("", 5014, 1))),
            (".xd", lambda: click("logoFit", name=True)), ("logos-fitted", lambda: want("all teams", (un.info["pending"] > keep["n"] + 50, un.info["fit"]), (True, ""))),
            (".xe", lambda: keep.update(logos=un._chosen())), (".xe1", lambda: click("logoPause", name=True)), *[(".xe2", lambda: None)] * 30,
            ("logos-pause", lambda: want("the pause menu in the second game folder", (un.info["pause"], un.maker.sb.changes(), (un.maker.sb.root() == un.maker.sb.folder()) != FO.WINDOWS), (True, [] if FO.WINDOWS else ["PAUSE MENU"], True))),
            (".xf", lambda: click("SAVE OVER", **right)), (".xf1", lambda: None), (".xf2", lambda: click("SAVE OVER  ⟶")), *[(".xf3", lambda: None)] * 6,
            ("logos-saved", lambda: want("in the roster", (un.info["msg"], un.info["pending"], {k: v for k, v in un._logos_now.items() if v != -1} == keep["logos"]), ("SAVED", 0, True))),
            (".xg", lambda: click("logoPause", name=True)), *[(".xg1", lambda: None)] * 12,
            (".xg2", lambda: want("the pause menu as it was, the folder gone", (un.info["pause"], un.maker.sb.changes(), un.maker.sb.folder().exists()), (False, [], False))),
                    ]

    def _fill_rosters(self):
        """Every custom roster place of this COPY of the saves used."""
        import shutil
        from pathlib import Path
        at = Path(self.b.save_dir)
        one = next(at.glob("RosterCustom*"))
        for n in range(11):
            if not (at / f"RosterCustom{n}").exists():
                shutil.copytree(one, at / f"RosterCustom{n}")

    def _key_return(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        QTest.keyClick(self.win, Qt.Key.Key_Return)

    @staticmethod
    def _every_league():
        from nhl27core import jerseys
        return jerseys.every()

    def _report_steps(self):
        """REPORT A PROBLEM with a real mouse. Names that are made up lie in every log: none may get out."""
        from urllib.parse import unquote_plus
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtTest import QTest
        from app import report_page
        w, rp, root, opened, keep = self.win, self.report, self.b.home.root, [], {}
        _at, _move, click, want = self._mouse()
        secret = ("sarah", "opa", "hochzeit", "smith", "555")
        report_page.QDesktopServices = type("Opened", (), {"openUrl": staticmethod(lambda u: opened.append(u.toString()))})      # no test opens a browser
        bad = ["PermissionError: [Errno 13] Permission denied: '/home/sarah k/Opa/Hochzeit.mp3'", "scorer: Sarah Smith", "+1 (604) 555-0199"]
        (root / "app.log").write_text("\n".join(bad * 30), encoding="utf-8")
        logs = rp.music.folder / "match-logs"; logs.mkdir(parents=True, exist_ok=True)
        (logs / "match-2027-01-01_21-03-04.txt").write_text("NHL 27 Manager 0.18.0, match log of 2027-01-01\n" + "\n".join("21:03:04  P1 19:58    " + x for x in ["WHISTLE", *bad]), encoding="utf-8")

        def press(name):
            todo, it = [w.contentItem()], None
            while todo and it is None:
                x = todo.pop()
                it = x if x.objectName() == name and x.isVisible() else None
                todo += x.childItems()
            if it is None:
                return print(f"CLICK FAIL no {name}", flush=True)
            QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, it.mapToScene(QPointF(it.width() / 2, it.height() / 2)).toPoint())

        def leaks(text):
            return [x for x in secret if x in text.lower()]

        def parts():
            return [(p["key"], p["on"]) for p in rp.info["parts"]]

        def disk():
            return "".join(f.read_text(encoding="utf-8") for d in ("debug", "reports") if (root / d).is_dir() for f in (root / d).iterdir())
        file = root / "reports/nhl27-manager-report.txt"
        return [
            (".a", lambda: want("off at first", (rp.info["log"], rp.info["shown"], (root / "debug").exists()), (False, False, False))),
            (".b", lambda: click("MODS", ymax=60)), ("report-menu", lambda: None), (".c", lambda: click("REPORT A PROBLEM")),
            ("report-open", lambda: want("the music log only when asked for", (rp.info["shown"], parts()), (True, [("SYSTEM", True), ("ERRORS", True), ("MUSIC LOG", False)]))),
            (".d", lambda: want("no name on the screen", leaks(rp.info["text"]), [])), (".e", lambda: press("partMUSIC LOG")),
            ("report-music", lambda: want("with the music log, no name either", (parts()[2], "WHISTLE" in rp.info["text"], leaks(rp.info["text"])), (("MUSIC LOG", True), True, []))),
            (".f", lambda: press("partERRORS")), (".g", lambda: want("one part out", ("=== ERRORS" in rp.info["text"], parts()[1]), (False, ("ERRORS", False)))), (".h", lambda: press("partERRORS")),
            (".i", lambda: press("debugLog")), (".j", lambda: want("the debug log is on, and stays on", (rp.info["log"], self.b.home.settings()["debug_log"], ("DEBUG LOG", True) in parts()), (True, True, True))),
            (".k", lambda: press("reportClose")), (".l", lambda: click("TUNING")), (".m", lambda: self.b.toast.emit("NOT SAVED: /home/sarah k/Opa.txt", "error")), (".n", lambda: click("PRESETS")),
            (".o", lambda: click("MODS", ymax=60)), ("report-log-on", lambda: None), (".p", lambda: click("REPORT A PROBLEM")),
            ("report-log", lambda: want("pages and messages, no names", ("page     tuning" in rp.info["text"], "error: NOT SAVED: <folder>" in rp.info["text"], leaks(rp.info["text"]), leaks(disk())), (True, True, [], []))),
            (".q", lambda: (keep.update(text=rp.info["text"]), press("reportCopy"))), (".r", lambda: want("copied as it is on the screen", QGuiApplication.clipboard().text() == keep["text"], True)),
            (".s", lambda: (keep.update(text=rp.info["text"]), press("reportSend"))), *[(".s2", lambda: None)] * 4,
            ("report-saved", lambda: want("the file is the text on the screen; then the folder and GitHub", (file.read_bytes() == keep["text"].encode(), len(opened), opened[1].split("?")[0], leaks(unquote_plus(opened[1])), leaks(file.read_text(encoding="utf-8"))),
                                          (True, 2, "https://github.com/mayorgergich/nhl27-franchise-manager/issues/new", [], []))),
            (".t", lambda: want("no log in the address", "===" in unquote_plus(opened[1]) or len(opened[1]) > 2500, False)),
            (".u", lambda: press("deleteLogs")), ("report-deleted", lambda: want("deleted", (rp.info["said"], file.exists(), (root / "app.log").exists()), ("DELETED", False, False))),
            (".v", lambda: press("debugLog")), (".w", lambda: want("off again", (rp.info["log"], self.b.home.settings()["debug_log"]), (False, False))),
            (".x", lambda: QTest.keyClick(w, Qt.Key.Key_Escape)), (".y", lambda: want("Esc closes it", (rp.info["shown"], w.property("page")), (False, "presets"))),
        ]

    def _preset_steps(self, nav):
        """The MODS mode with a real mouse: into it from the mode menu, every switch, a conflict, a preset that does not fit."""
        import json
        from PySide6.QtCore import QPoint, QPointF, Qt
        from PySide6.QtTest import QTest
        from app import presets_page
        from nhl27core import faceoff as FO, gamepatch as GP
        w, pr, seen = self.win, self.presets, {}
        presets_page.emulator.find_emulators = lambda: []            # a game that runs on this computer is none of the test's business
        fo = self.b.home.root / "Faceoff"                            # an empty stand-in
        (fo / "builds/rc1").mkdir(parents=True, exist_ok=True)
        for name in ("Faceoff.exe", "builds/rc1/kyty_emulator.exe") if FO.WINDOWS else ("kyty_emulator", "nhl27.env"):
            (fo / name).write_bytes(b"")
        pr.chooseFaceoff(str(fo))

        def click(name):
            todo, it = [w.contentItem()], None
            while todo and it is None:
                x = todo.pop()
                it = x if x.objectName() == name else None
                todo += x.childItems()
            pt = it.mapToScene(QPointF(it.width() / 2, it.height() / 2)).toPoint()
            QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pt)

        def want(what, got, expected):
            print(f"PRESETS {'ok  ' if got == expected else 'FAIL'} {what}" + ("" if got == expected else f": {got!r}, expected {expected!r}"), flush=True)

        def on():
            return [r["key"] for r in pr._rows() if r["on"]]

        def write(name, **kw):
            d = json.loads((GP.BUILT_IN / "bounce-only.nhl27preset").read_text())
            d.update(name=name, **{k: v for k, v in kw.items() if k != "value"})
            d["changes"][0]["value"] = kw.get("value", 0.5)
            folder = self.b.home.root / "presets"
            folder.mkdir(exist_ok=True)
            (folder / (name.split()[0].lower() + ".nhl27preset")).write_text(json.dumps(d))

        def running(state, active=None):
            pr._timer.stop()
            pr._running, pr._seen, pr._active = state, True, active
            pr.changed.emit()
        def found(n):
            ch = [{"name": f"gValue{i}", "label": f"Value {i} With A Rather Long Name For A Gameplay Setting Of The Game", "was": 0.35 + i, "value": i + 0.12345} for i in range(n)]
            pr._import = {"state": "reading"}
            pr._on_compared({"changes": ch + [{"name": "gPuckCoefRest", "label": "Puck Coef Rest", "was": 0.35, "value": 0.6}, {"name": "gCFEnableEASHLInstruction", "label": "CF Enable EASHL Instruction", "was": True, "value": False}],
                             "refused": ["gFar: 2 is outside 0 to 1"] * 3, "other": 4, "game": "PPSA34063", "version": "01.003.001"})

        tu, out = self.tuning, self.b.home.root / "shared.nhl27preset"

        def typing(text):
            for c in text:
                QTest.keyClick(w, c)

        def drag(name, a, b):
            todo, it = [w.contentItem()], None
            while todo and it is None:
                x = todo.pop()
                it = x if x.objectName() == name else None
                todo += x.childItems()
            p = [it.mapToScene(QPointF(8 + 196 * t, 14)).toPoint() for t in (a, (a + b) / 2, b)]
            QTest.mousePress(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p[0])
            QTest.mouseMove(w, p[1])
            QTest.mouseMove(w, p[2])
            QTest.mouseRelease(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p[2])

        def stars():
            return next(x["count"] for x in tu.info["areas"] if x["key"] == "*fav")

        def many():
            for n in [n for n in tu._s if tu._s[n][0].type == "float"][:40]:
                tu.setValue(n, "123456.789")

        def mine():
            return sorted(r["key"] for r in pr._rows() if r["mine"])
        went, real, keep_changes = [], FO.start, []
        from PySide6.QtQuick import QQuickItem

        def ask():
            """The question before an offline start; on Windows by pressing START with an online ID in the folder. Nothing is started."""
            pr._go, FO.start = lambda without=False: went.append("online" if without else "presets"), lambda *a: went.append(a[2])
            if not FO.WINDOWS:
                pr._state = "ask"
                pr.changed.emit()
                return
            (fo / FO.ONLINE_ID).write_text("x", encoding="utf-8")
            pr.b.home.save_settings(presets_on=["bouncy-puck"])
            pr.allow_start = True
            pr.start()

        def answered():
            pr.__dict__.pop("_go", None)
            FO.start, pr.allow_start = real, False
            (fo / FO.ONLINE_ID).unlink(missing_ok=True)

        return [("presets-menu", lambda: self._menu("mode")), (".a", lambda: self._menu("")),
                ("presets", lambda: want("page", (w.property("mode"), w.property("page"), on()), ("mods", "presets", []))),
                (".b", lambda: click("switch-bouncy-puck")), ("presets-one-on", lambda: want("switch on", (on(), pr.info["canStart"]), (["bouncy-puck"], True))),
                (".c", lambda: (seen.update(m=pr.info["music"]), click("switch-music"))), (".d", lambda: want("music switch", pr.info["music"], not seen["m"])),
                (".e", lambda: click("startGame")), (".f", lambda: want("a shot run never starts the game", pr._state, "")),
                (".g", lambda: (write("Milder bounce with a very long name that somebody typed without thinking about it"), write("Old version preset", game_version="01.000.000"), pr.refresh())),
                (".h", lambda: click("switch-my/milder")), ("presets-conflict", lambda: want("conflict stops the start", (sorted(on()), pr.info["canStart"]), (["bouncy-puck", "my/milder"], False))),
                (".i", lambda: click("switch-my/old")), (".j", lambda: want("a preset that does not fit stays off", "my/old" in on(), False)),
                (".k", lambda: click("switch-my/milder")), (".l", lambda: want("switch off", on(), ["bouncy-puck"])),
                ("presets-import-many", lambda: found(20)), (".m", lambda: click("importCancel")), (".n", lambda: want("cancel", (pr.importInfo["state"], mine()), ("", ["my/milder", "my/old"]))),
                (".o", lambda: found(0)), (".p", lambda: click("importSave")), (".q", lambda: want("no name, no preset", pr.importInfo["state"], "found")),
                (".r", lambda: [QTest.keyClick(w, c) for c in "My tuning"]), ("presets-import", lambda: None), (".s", lambda: click("importSave")),
                ("presets-imported", lambda: want("saved and fits", (mine(), [r["error"] for r in pr._rows() if r["key"] == "my/my-tuning"]), (["my/milder", "my/my-tuning", "my/old"], [""]))),
                (".t", lambda: click("remove-my/my-tuning")), (".u", lambda: want("removed", mine(), ["my/milder", "my/old"])),
                ("presets-import-error", lambda: (pr._import.update(state="reading"), pr._on_compared("the tuned copy is another version of the game"))), (".v", lambda: click("importCancel")),
                # the editor: a new preset from a search, a wrong number, save, export, the same file looked at again
                (".ta", lambda: click("newPreset")), ("tuning", lambda: want("editor opens with BASICS", (w.property("page"), tu.info["state"], tu.info["total"] > 15000, tu.info["area"], tu.info["shown"]), ("tuning", "ready", True, "*basics", 256))),
                (".taa", lambda: click("area-=Puck")), ("tuning-group", lambda: want("a group of BASICS", (tu.info["area"], tu.list.names[0]), ("=Puck", "gPuckCoefRest"))), (".tt1", lambda: QTest.mouseMove(w, QPoint(497, 325))), (".tt2", lambda: QTest.mouseMove(w, QPoint(500, 325))), ("tuning-tip", lambda: None), (".tt3", lambda: QTest.mouseMove(w, QPoint(900, 1060))),
                (".tab", lambda: click("area-*basics")),
                (".tac", lambda: click("area-")), ("tuning-all", lambda: want("all settings", (tu.info["wide"], tu.info["shown"] + tu.info["sides"]), (True, tu.info["total"]))),
                (".tb", lambda: (click("tuningSearch"), typing("puck coef rest"))), (".tc", lambda: click("value-gPuckCoefRest")), (".td", lambda: typing("7")),
                ("tuning-wrong", lambda: want("out of range stops the save", (tu.draft["canSave"], "OUTSIDE" in tu.draft["problem"]), (False, True))),
                (".te", lambda: (QTest.keyClick(w, Qt.Key.Key_Backspace), typing("0,6"))), (".tf", lambda: click("fav-gPuckCoefRest")),
                (".tg", lambda: (click("tuningSearch"), QTest.keyClick(w, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier), typing("EASHL instruction"))), ("tuning-hidden", lambda: want("not match play", (tu.list.names, tu.info["sides"]), ([], 1))),
                (".tga", lambda: click("tuningMore")), (".th", lambda: click("flip-gCFEnableEASHLInstruction")), (".tha", lambda: click("tuningMore")),
                (".ti", lambda: (click("draft-name"), typing("My <b>new</b> preset"))), (".tj", lambda: (click("draft-author"), typing("Somebody"))), (".tk", lambda: click("draftTested")),
                ("tuning-filled", lambda: want("draft", ([(r["to"], r["error"]) for r in tu.draft["rows"]], tu.draft["canSave"], tu.draft["tested"]), ([("0.6", ""), ("OFF", "")], True, True))),
                (".tl", lambda: click("area-*fav")), ("tuning-favourites", lambda: want("favourites", tu.list.names, [])), (".tm", lambda: tu.search("")), (".tn", lambda: click("area-*fav")), (".to", lambda: want("favourite", tu.list.names, ["gPuckCoefRest"])),
                (".tp", lambda: click("draftSave")), ("tuning-saved", lambda: want("saved", (w.property("page"), [(r["about"], r["tested"], r["error"], [v["to"] for v in r["values"]]) for r in pr._rows() if r["key"] == "my/my-b-new-b-preset"]), ("presets", [("BY SOMEBODY  ·  V1.0", True, "", ["0.6", "OFF"])]))),
                (".tq", lambda: pr.exportFile("my/my-b-new-b-preset", str(out))), (".tr", lambda: want("export", out.is_file(), True)), (".ts", lambda: pr.openFile(str(out))),
                ("presets-file-there", lambda: want("the same file is not added twice", pr.importInfo["there"], True)), (".tt", lambda: click("importCancel")),
                (".tu", lambda: click("remove-my/my-b-new-b-preset")), (".tv", lambda: pr.openFile(str(out))), ("presets-file", lambda: want("file shown", (pr.importInfo["state"], pr.importInfo["note"]), ("file", ""))),
                (".tw", lambda: click("fileAdd")), (".tx", lambda: want("added, switched off", [r["on"] for r in pr._rows() if r["key"] == "my/my-b-new-b-preset"], [False])),
                (".ty", lambda: click("edit-my/my-b-new-b-preset")), ("tuning-edit", lambda: want("edit", (tu.draft["editing"], tu.draft["name"], tu.draft["dirty"]), (True, "My \u2039b\u203anew\u2039/b\u203a preset", False))),
                (".tz", lambda: click("drop-gCFEnableEASHLInstruction")), (".ua", lambda: click("draftNew")), ("tuning-ask", lambda: want("asks first", tu.draft["ask"], True)), (".ub", lambda: click("askKeep")),
                (".uc", lambda: want("kept, no longer tested", (len(tu.draft["rows"]), tu.draft["tested"]), (1, False))), (".ud", lambda: click("draftNew")), (".ue", lambda: click("askDiscard")), (".uf", lambda: want("discarded", tu.draft["rows"], [])),
                # the slider, the way back to the game's own value, favourites, saving switched on
                (".xa", lambda: tu.setArea("=Puck")), (".xb", lambda: drag("slide-gPuckCoefRest", .5, .75)), ("tuning-slid", lambda: want("dragged", ([(r["to"], r["by"]) for r in tu.draft["rows"]], tu.field("gPuckCoefRest", "mid")), ([("0.675", "+93 %")], .5))),
                (".xc", lambda: drag("slide-gPuckCoefRest", .75, .5)), (".xd", lambda: want("dragged back to the middle: no change", tu.draft["rows"], [])),
                (".xe", lambda: (click("value-gPuckCoefRest"), typing("0.35"))), (".xf", lambda: want("the game's own value is no change", (tu.draft["problem"], tu.draft["canSave"]), ("NO VALUE CHANGED YET", False))),
                (".xg", lambda: QTest.keyClick(w, Qt.Key.Key_Return)), (".xh", lambda: want("ENTER: cleared, on to the next field", (tu.draft["rows"], w.activeFocusItem().objectName()), ([], "value-gPuckAngularDampingIce"))),
                (".xi", lambda: QTest.keyClick(w, Qt.Key.Key_Up)), (".xj", lambda: want("arrow up", [float(r["to"]) > .1 for r in tu.draft["rows"]], [True])), (".xk", lambda: click("area-*draft")), (".xl", lambda: click("drop-gPuckAngularDampingIce")),
                (".xm", lambda: want("out of both lists", (tu.list.names, tu.draft["rows"]), ([], []))),
                (".xn", lambda: tu.setArea("*fav")), (".xo", lambda: want("one favourite", stars(), 1)), (".xp", lambda: click("fav-gPuckCoefRest")), (".xq", lambda: want("star off: gone at once", (stars(), tu.list.names), (0, []))),
                (".xr", lambda: (tu.setArea("*basics"), tu.search("heavy goalie"))), (".xs", lambda: want("a search finds words of the tip", "gGoalieMassMultiplier" in tu.list.names, True)),
                (".xta", lambda: tu.search("puck hops")), (".xtb", lambda: click("flip-gDoPuckHops")), ("tuning-hops", lambda: want("a switch that is off goes on", ([(r["was"], r["to"]) for r in tu.draft["rows"]], tu.field("gDoPuckHops", "label")), ([("OFF", "ON")], "Puck hops"))),
                (".xtc", lambda: click("flip-gDoPuckHops")), (".xtd", lambda: want("and off again: no change", tu.draft["rows"], [])), (".xt", lambda: tu.search("")),
                (".xu", lambda: tu.setArea("=Net and posts")), ("tuning-flip", lambda: None), (".xv", lambda: tu.slide(tu.list.names[0], .9)), (".xw", lambda: (click("draft-name"), typing("Slid"))), (".xx", lambda: click("draftSaveOn")),
                ("presets-saved-on", lambda: want("saved and on", (w.property("page"), "my/slid" in on()), ("presets", True))), (".xy", lambda: click("copy-my/slid")), (".xz", lambda: want("a copy of one's own", (tu.draft["name"], tu.draft["editing"]), ("Slid copy", False))),
                (".ya", lambda: (tu.new(), QMetaObject.invokeMethod(w, "go", Q_ARG("QVariant", "presets")))), (".yb", lambda: click("remove-my/slid")), (".yc", lambda: want("removed", "my/slid" in mine(), False)), (".yd", lambda: QMetaObject.invokeMethod(w, "go", Q_ARG("QVariant", "tuning"))),
                (".ug", lambda: many()), ("tuning-many", lambda: None), (".uh", lambda: (tu.new(), tu.discard(True), QMetaObject.invokeMethod(w, "go", Q_ARG("QVariant", "presets")))),
                ("presets-press-play", lambda: (setattr(pr, "_state", "play"), pr.changed.emit())), (".va", lambda: click("cancelPlay")), (".vb", lambda: want("cancel waiting", (pr._state, pr.info["canStart"]), ("", True))),
                (".vba", lambda: ask()), ("presets-offline-ask", lambda: want("asks before presets", (pr.info["ask"], pr.info["canStart"]), (True, False))),
                (".vbz", lambda: QTest.keyClick(w, Qt.Key.Key_Escape)), (".vby", lambda: want("Esc closes the question", (pr._state, w.property("page")), ("", "presets"))), (".vbx", lambda: ask()),
                (".vbb", lambda: click("askCancel")), (".vbc", lambda: want("cancel the question", (pr._state, pr.info["canStart"], went), ("", True, []))),
                (".vbd", lambda: ask()), (".vbe", lambda: click("askOffline")), (".vbf", lambda: want("play offline", (pr._state, went), ("", ["presets"]))),
                (".vbg", lambda: ask()), (".vbh", lambda: click("askOnline")), (".vbi", lambda: want("Faceoff without presets", (pr._state, went), ("", ["presets", None if FO.WINDOWS else "online"]))),
                (".vbi1", lambda: (keep_changes.append(pr.game_changes), setattr(pr, "game_changes", lambda: ["SCOREBUG", "HEADSHOTS", "TEAM NAMES"]), ask())),
                ("presets-ask-folder", lambda: want("asks for a changed game folder", (pr.info["gameChanges"], *(next(x for x in w.findChildren(QQuickItem) if x.objectName() == n).isVisible() for n in ("askOnline", "askChoose"))),
                                                    (["SCOREBUG", "HEADSHOTS", "TEAM NAMES"], not FO.WINDOWS, FO.WINDOWS))),
                (".vbi2", lambda: click("askCancel")), (".vbi3", lambda: (want("nothing was started", (pr._state, len(went)), ("", 2)), setattr(pr, "game_changes", keep_changes.pop()))),
                (".vbj", lambda: answered()), ("presets-online-now", lambda: (setattr(pr, "_start_error", "FACEOFF HAS AN ONLINE ID NOW: PRESS START AGAIN"), pr.changed.emit())), (".vbk", lambda: (setattr(pr, "_start_error", ""), pr.changed.emit())),
                (".vc", lambda: pr.chooseFaceoff(str(self.out))), ("presets-no-faceoff", lambda: want("wrong folder", (pr.info["error"], pr.info["canStart"]), ("NO FACEOFF IN THIS FOLDER", True))), (".vd", lambda: pr.chooseFaceoff(str(fo))),
                ("presets-running", lambda: running(True, ["Presets: Bouncy puck", "Music Manager"])),
                ("presets-nothing-loaded", lambda: running(False, []))]

    def _music_steps(self, nav):
        """The MUSIC mode with a real mouse and a real engine of its own, without a game, a player or the speakers."""
        import json
        import shutil
        import struct
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtTest import QTest
        from app import presets_page
        from nhl27core import faceoff as FO
        w, mu, pr = self.win, self.music, self.presets
        presets_page.emulator.find_emulators = lambda: []
        fo = self.b.home.root / "Faceoff"
        (fo / "builds/rc1").mkdir(parents=True, exist_ok=True)
        for name in ("Faceoff.exe", "builds/rc1/kyty_emulator.exe") if FO.WINDOWS else ("kyty_emulator", "nhl27.env"):
            (fo / name).write_bytes(b"")
        pr.chooseFaceoff(str(fo))
        songs = self.b.home.root / "songs"
        songs.mkdir(exist_ok=True)
        tone = b"".join(struct.pack("<h", 9000 if n // 50 % 2 else -9000) for n in range(48000))
        for name in ("My goal song", "Another one with a name that is far too long for the line it stands in, really"):
            (songs / (name + ".wav")).write_bytes(b"RIFF" + struct.pack("<I", 36 + len(tone)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 48000, 96000, 2, 16) + b"data" + struct.pack("<I", len(tone)) + tone)

        def item(name):
            todo = [w.contentItem()]
            while todo:
                x = todo.pop()
                if x.objectName() == name and x.isVisible():
                    return x
                todo += x.childItems()

        def click(name, at=.5):
            it = item(name)
            QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, it.mapToScene(QPointF(it.width() * at, it.height() / 2)).toPoint())

        def row(key):
            """The line, on its tab."""
            team = ":" in key and not key.startswith("player-goal")
            mu.openTab(next(g["name"] for g in (mu._team_groups if team else mu._groups) if key in g["keys"]), team)
            self.app.processEvents() if hasattr(self, "app") else QGuiApplication.processEvents()
            click("music-" + key)

        def want(what, got, expected):
            print(f"MUSIC {'ok  ' if got == expected else 'FAIL'} {what}" + ("" if got == expected else f": {got!r}, expected {expected!r}"), flush=True)

        def line(key, *names):
            return tuple(mu._lines.get(key, {}).get(n) for n in names)

        def saved():
            try:
                return json.loads((mu.folder / "config.json").read_text(encoding="utf-8"))["events"]
            except OSError:
                return None

        def typed():
            click("musicStart")
            QTest.keyClick(w, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
            for c in "1:05":
                QTest.keyClick(w, c)
            QTest.keyClick(w, Qt.Key.Key_Return)

        def keys(text):
            for c in text:
                QTest.keyClick(w, c)

        def lost(way, state, text):
            mu._view = {**mu._view, "missing": ["FFmpeg"], "ffmpeg": {"way": way, "state": state, "text": text, "command": "sudo pacman -S ffmpeg", "page": ""}}
            mu.changed.emit()

        def page(name):
            QMetaObject.invokeMethod(w, "go", Q_ARG("QVariant", name))
        file, folder = str(songs / "My goal song.wav"), str(songs)
        wait = [(f".w{n}", lambda: None) for n in range(12)]
        return [("music-begin", lambda: want("page", (w.property("mode"), w.property("page")), ("music", "mteams"))), *wait,
                ("music-first", lambda: want("it opens with a team", (mu.teamInfo["name"], len(mu.teamRows) > 50, mu.info["note"], line("goal-horn:anaheim", "source", "shows")), ("ANAHEIM", True, "", ("same", "game")))),
                (".a0", lambda: page("soundtrack")), (".a1", lambda: None),
                ("soundtrack", lambda: want("songs of the game", (mu.info["ready"], mu.info["note"], line("win", "what"), line("organ", "what")), (True, "", ("24 GAME SONGS",), ("6 GAME SOUNDS",)))),
                (".a", lambda: row("organ")), (".b", lambda: click("source-silent")), (".b2", lambda: None),
                ("line-silent", lambda: want("silence", (mu.selected, line("organ", "source", "what")), ("organ", ("silent", "SILENCE")))),
                (".c", lambda: click("source-player")), (".c2", lambda: None), (".d", lambda: want("no player for a sound", line("organ", "source"), ("silent",))),
                (".e", lambda: row("stoppage")), (".f", lambda: click("source-player")), (".f2", lambda: None), (".g", lambda: click("musicFresh")), (".g2", lambda: None), (".h", lambda: click("musicVolume", .1)), (".h2", lambda: None),
                ("line-player", lambda: want("player", (line("stoppage", "source", "fresh", "volume"), item("musicVolume").property("value")), (("player", False, 25), 25))),
                (".i", lambda: row("win")), (".j", lambda: mu.choose("song", file)), (".j2", lambda: None), (".k", lambda: typed()), (".k2", lambda: None),
                ("line-file", lambda: want("file", line("win", "source", "file", "start", "at"), ("song", "My goal song.wav", 65, "1:05"))),
                (".l", lambda: click("source-silent")), (".l2", lambda: None), (".m", lambda: click("source-song")), (".m2", lambda: None), (".n", lambda: want("the file is not asked for again", line("win", "source", "start"), ("song", 65))),
                (".o", lambda: row("goal-home")), (".p", lambda: mu.choose("list", folder)), (".p2", lambda: None), (".q", lambda: click("musicShuffle")), (".q2", lambda: None),
                ("line-folder", lambda: want("folder", line("goal-home", "source", "own_songs", "shuffle", "problem"), ("list", 2, True, "" if shutil.which("ffmpeg") else "FFMPEG IS MISSING"))),
                (".r", lambda: mu.plays("EVERY 2ND TIME")), (".r2", lambda: None), (".s", lambda: want("share", line("goal-home", "share", "plays"), (.5, "EVERY 2ND TIME"))),
                (".t", lambda: mu.choose("song", folder)), (".t2", lambda: None), ("line-refused", lambda: want("a folder is no song", (line("goal-home", "source"), mu.info["note"].split("  ·  ")[-1]), (("list",), "NOT A SONG FILE"))),
                (".ha", lambda: row("goal-horn")), (".hb", lambda: want("no switch for the game's own", item("musicGoalSong") is None, True)), (".hc", lambda: mu.choose("song", file)), (".hc2", lambda: None), (".hd", lambda: click("musicGoalSong")), (".hd2", lambda: None),
                ("line-horn", lambda: want("horn and goal song in one", (line("goal-horn", "source", "goal_song"), item("musicGoalSong").property("on")), (("song", True), True))),
                (".hg", lambda: click("musicIntroVolume", .1)), (".hg2", lambda: None), ("line-intro-volume", lambda: want("the intro horn is softer", int(line("goal-horn", "intro_volume")[0].split()[0]) < 100, True)),
                (".hh", lambda: click("musicIntroHorn")), (".hh2", lambda: None), ("line-intro-horn", lambda: want("no horn in the team intro", (line("goal-horn", "no_intro_horn"), item("musicIntroHorn").property("on"), item("musicIntroVolume") is None), ((True,), True, True))),
                (".hi", lambda: click("musicIntroHorn")), (".hi2", lambda: None),
                (".ia", lambda: row("horn-final")), ("line-horn-part", lambda: want("the final horn is as the goal horn", (line("horn-final", "source", "shows", "what"), item("musicHorn").property("on"), item("musicIntroHorn") is None), (("same", "song", "AS GOAL HORN"), True, True))),
                (".ib", lambda: click("musicHorn")), (".ib2", lambda: None), ("line-horn-off", lambda: want("the final horn is off", (line("horn-final", "source", "what"), item("musicHorn").property("on"), line("goal-horn", "source")), (("silent", "SILENCE"), False, ("song",)))),
                (".ic", lambda: click("musicHorn")), (".ic2", lambda: None), (".ic3", lambda: want("on again, as before", (line("horn-final", "source"), item("musicHorn").property("on")), (("same",), True))),
                (".id", lambda: mu.choose("song", file)), (".id2", lambda: None), (".id3", lambda: click("musicHorn")), (".id4", lambda: None), (".id5", lambda: click("musicHorn")), (".id6", lambda: None),
                ("line-horn-own", lambda: want("off and on keeps its file", line("horn-final", "source", "file"), ("song", "My goal song.wav"))), (".ie", lambda: click("source-same")), (".ie2", lambda: None),
                (".if", lambda: row("goal-horn")), (".if2", lambda: click("source-silent")), (".if3", lambda: None), (".if4", lambda: row("horn-away")), ("line-horn-follows", lambda: want("no goal horn, no horn for the visitors", item("musicHorn").property("on"), False)),
                (".ig", lambda: click("musicHorn")), (".ig2", lambda: None), (".ig3", lambda: want("but this one on", (line("horn-away", "source"), item("musicHorn").property("on")), (("game",), True))), (".ig4", lambda: click("source-same")), (".ig5", lambda: None),
                (".ih", lambda: row("goal-horn")), (".ih2", lambda: click("source-song")), (".ih3", lambda: None), (".he", lambda: click("source-game")), (".he2", lambda: None), (".hf", lambda: row("goal-home")),
                (".fa", lambda: click("musicFadeIn", .2)), (".fa2", lambda: None), (".fb", lambda: click("musicFadeOut", .5)), (".fb2", lambda: None),
                ("line-fades", lambda: want("fades", (line("goal-home", "fade_in", "fade_out", "soft"), item("musicUnderHorn") is None), ((1.0, 3.0, "IN 1 S  OUT 3 S"), True))),
                (".fc", lambda: click("tab-play")), (".fd", lambda: want("the tab has the line of before", mu.selected, "stoppage")), (".fe", lambda: row("power-play")), ("line-moment", lambda: want("a moment", line("power-play", "source", "what"), ("same", "AS WHISTLES"))),
                (".ff", lambda: mu.choose("song", file)), (".ff2", lambda: None), ("line-moment-own", lambda: want("with its own", line("power-play", "source", "shows", "fade_out"), ("song", "song", 1.5))), (".fg", lambda: click("source-same")), (".fg2", lambda: None), (".fg3", lambda: want("and as before", line("power-play", "source"), ("same",))),
                (".fh", lambda: row("team-intro")), (".fi", lambda: click("source-player")), (".fi2", lambda: None), ("line-intro", lambda: want("the horn in the intro", (line("team-intro", "under_horn"), item("musicUnderHorn").property("value")), ((.7,), 70))), (".fj", lambda: click("source-game")), (".fj2", lambda: None),
                (".fk", lambda: click("switch-log")), (".fk2", lambda: None), (".fk3", lambda: None), ("line-log", lambda: want("the match log is on", (mu.info["log"], json.loads((mu.folder / "config.json").read_text(encoding="utf-8")).get("match_log"), (mu.folder / "match-logs").exists()), (True, True, False))),
                (".fl", lambda: click("switch-log")), (".fl2", lambda: None), (".fl3", lambda: None), (".fl4", lambda: want("and off", mu.info["log"], False)),
                (".fm", lambda: (self.presets._timer.stop(), setattr(self.presets, "_running", True), setattr(mu, "_alone", time.monotonic() - 1000), mu.changed.emit())),
                ("not-ours", lambda: want("a game without the music part", (mu.info["title"], mu.info["sub"]), ("NO MUSIC IN THIS GAME", "CLOSE IT AND PRESS START NHL 27"))),
                (".fn", lambda: (setattr(self.presets, "_running", False), setattr(mu, "_alone", 0.0), self.presets._timer.start(), mu.changed.emit())),
                (".u", lambda: click("musicMine")), (".u2", lambda: None), ("everywhere", lambda: want("my player everywhere", (line("menu", "source"), line("loss", "source"), line("goal-home", "source"), mu.info["undo"]), (("player",), ("player",), ("list",), True))),
                (".v", lambda: click("musicUndo")), (".v2", lambda: None), (".w", lambda: want("undo", (line("menu", "source"), mu.info["undo"]), (("game",), False))), (".w0", lambda: None),
                (".x", lambda: want("saved", saved(), {"organ": {"source": "silent"}, "stoppage": {"source": "player", "go_on": True, "volume": .25}, "win": {"source": "song", "path": file, "start": 65.0}, "goal-home": {"source": "list", "path": folder, "shuffle": True, "share": .5, "fade_in": 1.0, "fade_out": 3.0}})),
                # TEAMS
                (".ta", lambda: page("mteams")), *[(f".tb{n}", lambda: None) for n in range(4)], ("teams", lambda: want("first team", (mu.teamInfo["name"], len(mu.teamRows) > 50, line("goal-horn:anaheim", "source", "shows")), ("ANAHEIM", True, ("same", "game")))),
                (".tc", lambda: click("findTeam")), (".td", lambda: keys("vancou")), ("teams-found", lambda: want("search", next(r["key"] for r in mu.teamRows if r["key"]), "vancouver")),
                (".te", lambda: QTest.keyClick(w, Qt.Key.Key_Return)), (".te2", lambda: None), (".te3", lambda: want("ENTER takes it", mu.teamInfo["name"], "VANCOUVER")), (".te4", lambda: QTest.keyClick(w, Qt.Key.Key_Escape)), (".te5", lambda: None), ("teams-chosen", lambda: want("the team is in view", item("team-vancouver") is not None and 0 < item("team-vancouver").mapToItem(item("findTeam"), QPointF(0, 0)).y() < 770, True)),
                (".tf", lambda: row("goal-home:vancouver")), (".tf2", lambda: want("as all teams", (mu._key(), line("goal-home:vancouver", "source", "shows", "what")), ("goal-home:vancouver", ("same", "list", "SONGS · 2 SONGS")))),
                (".tg", lambda: mu.choose("song", file)), (".tg2", lambda: None), (".th", lambda: row("loss:vancouver")), (".th2", lambda: click("source-silent")), (".th3", lambda: None),
                ("team-own", lambda: want("its own", (line("goal-home:vancouver", "source", "file"), line("loss:vancouver", "source"), line("goal-home", "source", "owns"), mu.teamInfo["sub"]), (("song", "My goal song.wav"), ("silent",), ("list", "VANCOUVER"), "NHL  ·  HOME ARENA  ·  2 OF 34 ARE ITS OWN"))),
                (".ti", lambda: click("source-same")), (".ti2", lambda: None), (".ti3", lambda: want("back to all teams", line("loss:vancouver", "source"), ("same",))),
                (".tj", lambda: click("musicMine")), (".tj2", lambda: None), (".tj3", lambda: want("my player in this arena", (line("loss:vancouver", "source"), line("loss", "source"), line("goal-home:vancouver", "source")), (("player",), ("game",), ("song",)))), (".tk", lambda: click("musicUndo")), (".tk2", lambda: None),
                (".tl0", lambda: item("teamList").setProperty("contentY", item("teamList").property("originY"))), (".tl", lambda: click("league-NHL")), ("teams-closed", lambda: want("league closed", [r["own"] for r in mu.teamRows if r["league"] == "NHL"], [1])), (".tm", lambda: click("league-PWHL")), (".tm2", lambda: click("league-NHL")), ("teams-two-open", lambda: None),
                # PLAYERS
                (".pa", lambda: page("mplayers")), ("players", lambda: want("my pro is there", (mu._key(), mu.menKeys), ("my-goal", []))),
                (".pb", lambda: click("findMan")), (".pc", lambda: keys("petterss")), ("players-found", lambda: want("found without accents", any("Pettersson" in m["name"] for m in mu.menFound), True)),
                (".pd", lambda: (QTest.keyClick(w, Qt.Key.Key_Escape), keys("zed nobody"))), (".pe", lambda: want("a name of one's own", mu.menFound, [{"name": "zed nobody", "team": ""}])), (".pf", lambda: QTest.keyClick(w, Qt.Key.Key_Escape)),
                (".pg", lambda: (mu.addMan("Elias Pettersson", file), mu.addMan("Auston Matthews", str(songs / "Another one with a name that is far too long for the line it stands in, really.wav")))), (".pg2", lambda: None), (".pg3", lambda: None),
                (".ph", lambda: click("man-player-goal:Elias Pettersson", .2)), ("players-two", lambda: want("added", (mu.menKeys, mu._key(), line("player-goal:Elias Pettersson", "source", "sources"), bool(mu.menTeams["player-goal:Auston Matthews"])), (["player-goal:Auston Matthews", "player-goal:Elias Pettersson"], "player-goal:Elias Pettersson", ("song", ["song", "list", "silent", "game"]), True))),
                (".pi", lambda: click("remove-player-goal:Elias Pettersson")), (".pi2", lambda: None), (".pi3", lambda: want("removed", (mu.menKeys, mu._key()), (["player-goal:Auston Matthews"], "my-goal"))), (".pj", lambda: click("musicUndo")), (".pj2", lambda: None), (".pj3", lambda: want("and back", len(mu.menKeys), 2)),
                # GAME SONGS
                (".sa", lambda: page("soundtrack")), (".sb", lambda: row("stoppage")), (".sc", lambda: click("toSongs")), (".sd", lambda: None), (".sd2", lambda: None),
                ("songs", lambda: want("songs of the line", (w.property("page"), mu.songInfo["title"], mu.songCount, len(mu.songRows)), ("msongs", "WHISTLES", "209 OF 209 ON", 209))),
                (".se", lambda: click("switch-1")), (".se2", lambda: click("switch-3")), (".se3", lambda: None), ("songs-off", lambda: want("two off", (mu.songCount, line("stoppage", "off", "place"), mu.info["off"]), ("207 OF 209 ON", (2, "207 OF 209"), 2))),
                (".sf", lambda: click("songs-")), (".sf2", lambda: None), (".sf3", lambda: None), ("songs-all", lambda: want("all songs", (mu.songInfo["title"], len(mu.songRows) > 1000, len(mu.songRows) == mu.songLines[0]["songs"]), ("ALL SONGS", True, True))),
                (".sg", lambda: click("findSong")), (".sh", lambda: keys("horn 1")), (".sh2", lambda: click("songsOff")), (".sh3", lambda: None), (".sh4", lambda: want("only those that are shown", mu.info["off"], 2 + len(mu.songRows))), ("songs-found", lambda: click("songsOn")), (".sh5", lambda: None), (".sh6", lambda: want("on again", mu.info["off"], 2)),
                (".si", lambda: mu.showSongs("goal-home", False)), (".si2", lambda: None), (".sj", lambda: click("songsMine")), (".sj2", lambda: None), ("songs-mine", lambda: want("my files", (mu.songInfo["title"], [r["title"][:12] for r in mu.songRows]), ("GOAL SONG", ["ANOTHER ONE ", "MY GOAL SONG"]))),
                (".sk", lambda: click("switch-0")), (".sk2", lambda: None), (".sk3", lambda: want("one of mine is off", line("goal-home", "mine"), ("1 OF 2",))), (".sl0", lambda: setattr(mu, "_active", False)), *[(f".sl{n}", lambda: None) for n in (1, 2, 3)], (".sl", lambda: (setattr(mu, "_view", {**mu._view, "heard_song": {"title": "A song", "artist": "Somebody", "at": 21.4, "seconds": 76}, "listening": folder}), mu.changed.emit())), ("songs-listening", lambda: want("what is heard", (item("heardTitle").property("text"), mu.info["heard"]["at"], mu.info["heard"]["long"]), ("A SONG", "0:21", "1:16"))), (".slx", lambda: setattr(mu, "_active", True)),
                (".sm", lambda: (mu._do("set", key="goal-home:vancouver", source="same"), mu._do("set", key="player-goal:Elias Pettersson", source="same"), mu._do("set", key="player-goal:Auston Matthews", source="same"))), (".sn", lambda: page("soundtrack")), (".sn2", lambda: None),
                (".y", lambda: want("START takes the music", [m["name"] for m in json.loads(pr.build([], True).read_text())["mods"]] != [], True)),
                (".z", lambda: click("toPresets")), ("to-presets", lambda: want("to the presets", w.property("page"), "presets")), (".za", lambda: self._menu("mode")), ("menu", lambda: None),
                (".zb", lambda: QMetaObject.invokeMethod(w, "setMode", Q_ARG("QVariant", "music"))), (".zc", lambda: want("and back", w.property("page"), "mteams")),
                ("starting-with-error", lambda: (setattr(pr, "_start_error", "FACEOFF HAS AN ONLINE ID NOW: PRESS START AGAIN"), pr.changed.emit())),
                ("play-in-faceoff", lambda: (setattr(pr, "_start_error", ""), setattr(pr, "_state", "play"), pr.changed.emit())), ("offline-ask", lambda: (setattr(pr, "_state", "ask"), pr.changed.emit())), (".zd0", lambda: want("the question names the music", item("askOn").property("text"), "ON: OWN MUSIC")),
                (".zd", lambda: click("askCancel")), (".ze", lambda: want("question closed", pr._state, "")), (".zf0", lambda: setattr(mu, "_active", False)), *[(f".zf{k}", lambda: None) for k in (1, 2, 3)],
                (".zg", lambda: lost("winget", "", "")), ("ffmpeg-install", lambda: want("FFmpeg button", (item("getFfmpeg").property("text"), mu.info["note"]), ("INSTALL FFMPEG", "FFMPEG IS MISSING"))),
                (".zh", lambda: lost("winget", "running", "")), ("ffmpeg-running", lambda: want("it installs", (item("getFfmpeg").property("text"), item("getFfmpeg").property("enabled_"), mu.info["note"]), ("INSTALLING…", False, "INSTALLING FFMPEG"))),
                (".zi", lambda: lost("winget", "failed", "FFmpeg could not be downloaded: is the Internet there?")), ("ffmpeg-failed", lambda: want("it says why not", item("getFfmpeg").property("text"), "TRY AGAIN")),
                (".zj", lambda: (lost("copy", "", ""), click("getFfmpeg"))), ("ffmpeg-copy", lambda: want("Linux: the command is copied", (QGuiApplication.clipboard().text(), item("getFfmpeg").property("text"), mu.info["note"]), ("sudo pacman -S ffmpeg", "COPIED", "PASTE IN A TERMINAL: SUDO PACMAN -S FFMPEG"))),
                (".zk", lambda: mu.link.ask("end"))]

    def _league_steps(self, nav):
        lb = getattr(self, "league", None)
        if lb is None:
            return []
        return [("league", lambda: (lb.setTab("standings"), nav("league"))),
                ("league-ahl", lambda: lb.setLeague("ahl")),
                ("league-leaders", lambda: (lb.setLeague("nhl"), lb.setTab("leaders"))),
                ("league-transactions", lambda: lb.setTab("transactions")),
                ("league-trades-only", lambda: lb.setTx("trades")),
                ("league-injuries", lambda: (lb.setTx("all"), lb.setTab("injuries"))),
                ("league-injuries-mine", lambda: lb.setInj("mine")),
                (".league-reset", lambda: (lb.setInj("all"), lb.setTab("standings")))]

    def _awards_steps(self, nav):
        ab, lb = getattr(self, "awards", None), getattr(self, "league", None)
        if ab is None:
            return []
        return [("awards", lambda: (lb.setTab("awards"), nav("league")) if lb is not None else nav("awards")),
                ("awards-calder", lambda: ab.setAward("calder")),
                ("awards-presidents", lambda: ab.setAward("presidents")),
                ("awards-selke", lambda: ab.setAward("selke")),
                ("awards-winners", lambda: ab.setTab("winners")),
                (".awards-reset", lambda: (ab.setTab("races"), ab.setAward("hart")))]

    def _rules_steps(self, nav):
        rb = getattr(self, "rules", None)
        if rb is None:
            return []
        return [("rules", lambda: nav("rules")),
                ("rules-preview-floor", lambda: rb.usePreset("MY ORGANISATION: FLOOR AT 70")),
                ("rules-preview-cap", lambda: rb.usePreset("CAP EVERY PLAYER AT 95")),
                ("rules-raise-prospects", lambda: rb.usePreset("MY PROSPECTS 22 AND UNDER: +3")),
                (".rules-reset", lambda: rb.setScope("MY ORGANISATION"))]

    def _event_steps(self, nav):
        eb = getattr(self, "events", None)
        if eb is None:
            return []
        wait = (".event-wait", lambda: None)
        return [("event-deadline", lambda: (nav("dashboard"), eb.preview("deadline"))),
                ("event-freeagency", lambda: eb.preview("freeagency")), wait, wait,
                ("event-draft", lambda: eb.preview("draft")),
                (".event-close", lambda: eb.close())]

    def _identity_steps(self, nav):
        b = self.b

        def preview():
            self.win.setProperty("identityRec", -1)
            b.txIdentity({"rec": b._sel, "edit": {"jersey": 98, "born": "1998-08-10"}})
        return [("identity-editor", lambda: (nav("players"), self.win.setProperty("identityRec", b._sel))),
                ("identity-preview", preview),
                (".identity-close", lambda: b.txClose())]

    def _expansion_steps(self, nav):
        xb = getattr(self, "expansion", None)
        if xb is None:
            return []
        return [("expansion", lambda: nav("expansion")),
                ("expansion-exposed", lambda: xb.setSide("exposed")),
                ("expansion-other-club", lambda: (xb.setSide("all"), xb.setClub("SEA"))),
                (".expansion-reset", lambda: xb.mine())]

    def _owner_steps(self, nav):
        if getattr(self, "owner", None) is None:
            return []
        return [("owner", lambda: nav("owner"))]

    def _staff_steps(self, nav):
        sb = getattr(self, "staff", None)
        if sb is None:
            return []
        return [("staff", lambda: nav("staff")),
                ("staff-second-coach", lambda: sb.select(1)),
                ("staff-affiliate", lambda: sb.setScope("aff")),
                ("staff-free-agents", lambda: sb.setTab("market")),
                (".staff-reset", lambda: (sb.setTab("staff"), sb.setScope("club"), sb.select(0)))]

    def _settings_steps(self, nav):
        """The header settings strip and the page flag with the save at values nobody has proven (display only)."""
        from nhl27core import gamesettings as GS
        b = self.b
        keep = {}

        def unproven():
            keep["values"] = GS.values
            real = GS.values(b.save)
            GS.values = lambda fs: {**real, 220: 2, 78: 0, 80: 85, 432: 2, 433: 0}
            b._gs_for = None
            b.headerChanged.emit()
            nav("trades")

        def reset():
            GS.values = keep.pop("values", GS.values)
            b._gs_for = None
            b.headerChanged.emit()
            nav("dashboard")
        return [("settings-unproven-trades", unproven),
                ("settings-unproven-roster", lambda: nav("roster")),
                ("settings-unproven-draft", lambda: nav("draft")),
                (".settings-reset", reset)]

    def __init__(self, app, win, backend, out: Path, script: str, delay: int, check_layout: bool = False, part=""):
        super().__init__()
        self.app, self.win, self.b, self.out, self.delay = app, win, backend, out, delay
        self.out.mkdir(parents=True, exist_ok=True)
        self.started = False
        self.script = script
        self._first_sel = ""
        self.check_layout = check_layout
        self.problems = 0
        if check_layout:
            (self.out / "layout.txt").write_text("", encoding="utf-8")
        b = backend
        nav = backend.navigate.emit

        def edit():
            # example edit: Suzuki Passing 97 + Poise 93, Dach Speed 94 (on the copy's draft)
            s = b.save
            for name, changes in (("Nick Suzuki", {"oRUd": 97, "fRaZ": 93}), ("Kirby Dach", {"bEdA": 94})):
                p = next((p for p in s.players if p.name == name and p.league == "NHL"), None)
                if p:
                    for code, v in changes.items():
                        b._set_rating(p.rec, code, v)
            suz = next((p for p in s.players if p.name == "Nick Suzuki" and p.league == "NHL"), None)
            if suz:
                b.editPlayer(suz.rec)

        tour = [("dashboard", lambda: nav("dashboard")),
                ("players", lambda: nav("players")),
                ("players-edited", edit),
                ("players-goalies", lambda: b.setFilter("pos", "GOALIES")),
                ("teams", lambda: (b.setFilter("pos", "SKATERS"), nav("teams"))),
                ("review", lambda: nav("review")),
                ("apply-dialog", lambda: b.prepareApply()),
                ("saves", lambda: (b.closeApply(), nav("saves"))),
                ("dashboard-edited", lambda: nav("dashboard"))]
        rail = ["dashboard", "players", "teams", "roster", "morale", "lines", "staff", "owner", "talks", "calendar",
                "draft", "contracts", "trades", "freeagents", "rules", "league", "expansion", "review", "saves"]
        pages_script = [(pg, (lambda pg=pg: nav(pg))) for pg in rail]      # one shot per franchise page
        pages_script += [("talks-players", lambda: (self.talks.setTab("players"), nav("talks"))),
                         ("talks-coach", lambda: self.talks.setTab("coach")),
                         (".talks-reset", lambda: self.talks.setTab("tactics")),
                         ("league-again", lambda: nav("league"))]             # the League page loads in the background
        apply_script = [("before", edit),
                        ("review", lambda: nav("review")),
                        ("dialog", lambda: b.prepareApply()),
                        ("applying", lambda: b.applyChanges("inplace")),
                        ("applied", lambda: None),
                        ("dashboard-after", lambda: (b.closeApply(), nav("dashboard"))),
                        ("saves-after", lambda: nav("saves"))]
        def show_locked():
            mine = b._team.name if b._team else None
            recs = [r for r, why in b.problem.items() if why and b.rows[r]["team"] == mine] or \
                   [r for r, why in b.problem.items() if why]
            if recs:
                b.editPlayer(max(recs, key=lambda r: b.rows[r]["ovr"]))
        locked = [("dashboard", lambda: nav("dashboard")), ("players-locked", show_locked)]

        def prog_edit():
            # testing mode: +5 on the controlled team's rating with the most growth still to come (a copy only)
            b.setEditMode("progression")
            s = b.save
            mine = b._team.name if b._team else None
            best = None                      # biggest growth still to come (projected - live) on the team
            for p in s.players:
                if p.team != mine or not s.split(p, True):
                    continue
                live, proj = s.copy_ratings(p, "live", True), s.copy_ratings(p, "proj", True)
                for c in live:
                    if live[c] <= 94 and (best is None or proj[c] - live[c] > best[0]):
                        best = (proj[c] - live[c], p, c, live[c])
            if best:
                _, p, code, v = best
                b._set_rating(p.rec, code, v + 5)
                b.editPlayer(p.rec)
        progression = [("players-locked-current-mode", show_locked),
                       ("players-progression-edit", prog_edit),
                       ("review", lambda: nav("review")),
                       ("dialog", lambda: b.prepareApply()),
                       ("applying", lambda: b.applyChanges("newslot")),
                       ("applied", lambda: None),
                       ("saves-after", lambda: (b.closeApply(), nav("saves")))]
        def proj_edit():
            # projection editing on a copy: a keep-progress rating edit + a set growth target on the controlled
            # team's youngest skater with room to grow, and a goalie's potential label + confidence
            s = b.save
            mine = b._team.name if b._team else None
            sk = sorted((p for p in s.players if p.team == mine and p.kind == "skater" and p.ptype in R.PARAMS
                         and s.projected_overall(p) <= 92), key=lambda p: (p.age(s.date) or 99, p.rec))
            g = next(p for p in s.players if p.team == mine and p.kind == "goalie")
            if sk:
                p = sk[0]
                live = s.copy_ratings(p, "live", True)
                code = max((c for c in R.inputs("skater") if live[c] <= 95),
                           key=lambda c: dict(R.levers(p.kind, p.ptype, live, top=30)).get(c, 0))
                b._set_rating(p.rec, code, live[code] + 2)
                b.editPlayer(p.rec)
                gr = b._card_values.get("growth") or {}
                b._set_extra(p.rec, "@target", min(99, gr.get("target", 0) + 2))
            b._set_extra(g.rec, "@tier", (s.extra_value(g, "@tier") + 1) % 10)
            b._set_extra(g.rec, "@acc", (s.extra_value(g, "@acc") + 1) % 6)
            if sk:
                b.editPlayer(sk[0].rec)
        projection = [("players-projection-edit", proj_edit),
                      ("review", lambda: nav("review")),
                      ("dialog", lambda: b.prepareApply()),
                      ("applying", lambda: b.applyChanges("newslot")),
                      ("applied", lambda: None),
                      ("saves-after", lambda: (b.closeApply(), nav("saves")))]
        # the layout script needs the loaded save: built in maybe_start
        def dr():
            return getattr(self, "draft", None)
        draft = [(".draft-open", lambda: nav("draft")), (".draft-wait", lambda: None),   # the board builds in ~5 s
                 (".draft-wait2", lambda: None), (".draft-wait3", lambda: None),
                 ("draft", lambda: None),
                 ("draft-steals", lambda: dr().setFocus("steals")),
                 ("draft-next", lambda: dr().setFocus("next")),
                 ("draft-card", lambda: (dr().setFocus("all"), dr().select(dr()._rows[3]["rec"]) if dr()._rows else None)),
                 ("draft-goalies", lambda: dr().setGroup("G")),
                 ("draft-sort-steal", lambda: (dr().setGroup("ALL"), dr().sortBy("steal"))),
                 ("draft-lottery", lambda: dr().setSide("lottery")),
                 (".draft-plan", lambda: dr().setSide("plan"))]
        def free_edit():
            # +1 Speed on two players of the controlled team the edit mode allows (no lock warnings)
            mine = b._team.name if b._team else None
            recs = [r for r, row in b.rows.items() if row["team"] == mine and not b.problem.get(r)][:2]
            for r in recs:
                b._set_rating(r, "bEdA", min(99, b.base_r[r]["bEdA"] + 1), quiet=True)
            b.headerChanged.emit()
            if recs:
                b.editPlayer(recs[0])

        def pick_state(state):
            def go():
                e = next((x for x in self._picker_entries() if x.get("state") == state), None)
                if e:
                    b.selectPick(e["slot"])
            return go
        picker = [("picker", lambda: None),
                  ("picker-next", lambda: b.movePick(1)),
                  ("picker-reused", pick_state("new")),
                  ("picker-pool", lambda: (b.togglePickerPool(), b.selectPick(b._picker["pool"][0]["slot"])
                                           if b._picker.get("pool") else None)),
                  (".pick", lambda: b.pickFranchise(self._first_sel)),
                  ("dashboard-after-pick", lambda: None),
                  ("players-edited", free_edit),
                  ("picker-switch", lambda: b.showPicker()),
                  ("dashboard-stayed", lambda: (b.closePicker(), nav("dashboard")))]
        self.steps = {"tour": tour, "pages": pages_script, "apply": apply_script, "locked": locked, "progression": progression, "projection": projection,
                      "draft": draft, "picker": picker, "layout": None, "history": None, "histclicks": None, "tradeclicks": None, "settings": None, "staff": None, "owner": None, "awards": None, "expansion": None, "events": None, "rules": None, "league": None, "identity": None, "lines": None, "home": None, "player": None, "team": None, "clicks": None,
                      "beapro": None, "bapclicks": None, "editclicks": None, "rosters": None, "rosterclicks": None, "squads": None, "teamedit": None, "presets": None, "report": None, "jerseys": None, "unlock": None, "files": None, "scorebug": None, "ownbug": None, "placebug": None, "clubbug": None, "design": None, "heads": None, "guidebug": None, "guidejersey": None, "guideheads": None, "music": None}[script]
        self._late = (lambda: self._layout_script(nav, edit, show_locked)) if script == "layout" else \
            (lambda: self._settings_steps(nav)) if script == "settings" else \
            (lambda: self._staff_steps(nav)) if script == "staff" else \
            (lambda: self._owner_steps(nav)) if script == "owner" else \
            (lambda: self._awards_steps(nav)) if script == "awards" else \
            (lambda: self._expansion_steps(nav)) if script == "expansion" else \
            (lambda: self._event_steps(nav)) if script == "events" else \
            (lambda: self._rules_steps(nav)) if script == "rules" else \
            (lambda: self._league_steps(nav)) if script == "league" else \
            (lambda: self._identity_steps(nav)) if script == "identity" else \
            (lambda: self._lines_steps(nav)) if script == "lines" else \
            (lambda: self._home_steps(nav)) if script == "home" else \
            (lambda: self._player_steps(nav)) if script == "player" else \
            (lambda: self._team_steps(nav)) if script == "team" else \
            (lambda: self._history_steps(nav)) if script == "history" else \
            (lambda: self._history_click_steps(nav)) if script == "histclicks" else \
            (lambda: self._trade_click_steps(nav)) if script == "tradeclicks" else \
            (lambda: self._beapro_script(nav)) if script == "beapro" else \
            (lambda: self._bap_click_steps(nav)) if script == "bapclicks" else \
            (lambda: self._edit_click_steps(nav)) if script == "editclicks" else \
            (lambda: self._roster_steps(nav)) if script == "rosters" else \
            (lambda: self._roster_click_steps(nav)) if script == "rosterclicks" else \
            (lambda: self._squad_steps(nav)) if script == "squads" else \
            (lambda: self._head_steps(nav)) if script == "heads" else \
            (lambda: self._teamedit_steps(nav)) if script == "teamedit" else \
            (lambda: self._guide_steps(nav)) if script in ("guidebug", "guidejersey", "guideheads") else \
            (lambda: self._preset_steps(nav)) if script == "presets" else \
            (lambda: self._report_steps()) if script == "report" else \
            (lambda: self._music_steps(nav)) if script == "music" else \
            (lambda: self._jersey_steps(nav)) if script in ("jerseys", "unlock", "files", "scorebug", "ownbug", "placebug", "clubbug", "design") else \
            (lambda: self._click_steps(nav)) if script == "clicks" else None
        self.i = 0
        self.part = tuple(int(x) for x in part.split("/")) if part else (1, 1)

    def _in_part(self, i) -> bool:
        k, n = self.part
        size = -(-len(self.steps) // n)
        return (k - 1) * size <= i < k * size

    def _lines_steps(self, nav):
        """The Lines page: club, unit groups, best lines, scheme fit, strategy."""
        steps = []
        lb = getattr(self, "lines", None)                     # lines & chemistry
        if lb is not None:
            def lines_club(word):
                return lambda: lb.setClub(next(n for n in lb.info["clubs"] if word in n))
            steps += [("lines", lambda: nav("lines")),
                      ("lines-chicago", lines_club("CHICAGO")),
                      ("lines-longest-club", lambda: lb.setClub(max(lb.info["clubs"], key=len))),
                      ("lines-edmonton", lines_club("EDMONTON")),
                      (".lines-mine", lambda: lb.mine()),
                      ("lines-defense", lambda: lb.setGroup("def")),
                      ("lines-pp", lambda: lb.setGroup("pp")),
                      ("lines-pk", lambda: lb.setGroup("pk")),
                      (".lines-fwd", lambda: lb.setGroup("fwd")),
                      ("lines-best-tiers", lambda: (lb.setOptMode("tiers"), lb.setView("best"), lb.optimizeNow())),
                      ("lines-best-slots", lambda: (lb.setOptMode("slots"), lb.optimizeNow())),
                      ("lines-best-open", lambda: (lb.setOptMode("open"), lb.optimizeNow())),
                      ("lines-best-pp", lambda: lb.setGroup("pp")),
                      ("lines-best-def", lambda: lb.setGroup("def")),
                      (".lines-best-fwd", lambda: lb.setGroup("fwd")),
                      ("lines-best-chicago", lambda: (lines_club("CHICAGO")(), lb.optimizeNow())),
                      (".lines-best-off", lambda: (lb.mine(), lb.setView("set"), lb.setOptMode("tiers"))),
                      ("lines-scheme", lambda: lb.setTab("scheme")),
                      ("lines-scheme-chicago", lines_club("CHICAGO")),
                      ("lines-scheme-longest-club", lambda: lb.setClub(max(lb.info["clubs"], key=len))),
                      (".lines-scheme-off", lambda: (lb.mine(), lb.setTab("lines"))),
                      ("lines-strategy", lambda: lb.setTab("strategy")),
                      ("lines-strategy-boston", lines_club("BOSTON")),
                      ("lines-strategy-longest-club", lambda: lb.setClub(max(lb.info["clubs"], key=len))),
                      (".lines-strategy-off", lambda: (lb.mine(), lb.setTab("lines")))]
        return steps

    def _layout_script(self, nav, edit, show_locked):
        """States that stress the layout: longest names, two-digit ranks, every club, long filters, many edits,
        conflicts, notices, toasts, every apply-dialog state. Steps named with a leading '.' are checked, not shot."""
        b = self.b
        s = b.save
        vw = getattr(self, "view", None)                      # the manager-wide view
        nhl = [p for p in s.players if p.league == "NHL"]
        longest = max(nhl, key=lambda p: len(p.name))
        goalies = [p for p in s.players if p.kind == "goalie"]
        longest_g = max(goalies, key=lambda p: len(p.name))
        approx = next((p for p in s.players if p.kind == "skater" and p.ptype == 3 and not b.problem.get(p.rec)),
                      next((p for p in s.players if p.kind == "skater" and p.ptype == 3), None))
        teams = sorted(s.teams, key=lambda t: -len(t.name))

        def every_team(league):
            def go():
                b.setTeamsLeague(league)
                nav("teams")
            out = [(f"teams-{league.lower()}", go)]
            for t in [t for t in s.teams if t.league == league]:
                out.append((f".team-{t.abbr or t.row}", lambda t=t: b.selectTeam(t.row)))
            return out

        def many_edits():
            mine = b._team.name if b._team else None
            done = 0
            for p in sorted((p for p in s.players if p.team == mine), key=lambda p: -len(p.name)):
                if b.problem.get(p.rec):
                    continue
                cur = s.get_ratings(p)
                for code in list(cur)[:9 if done == 0 else 3]:
                    b._set_rating(p.rec, code, max(1, min(99, cur[code] + (3 if cur[code] < 90 else -3))), quiet=True)
                done += 1
                if done >= 9:
                    break
            nav("review")

        def conflicts():
            rec = next(r for r, c in b.draft.changes.items() if c.get("ratings"))
            c = b.draft.changes[rec]
            code = next(iter(c["ratings"]))
            name = max((p.name for p in nhl), key=len)
            b.conflicts = [{"rec": rec, "name": name, "code": code, "label": "Defensive Awareness", "from": 88,
                            "to": 93, "game": 90, "kind": "changed"},
                           {"rec": rec, "name": name, "code": None, "kind": "missing"}] * 3
            b.reviewChanged.emit()

        def clear_conflicts():
            b.conflicts = []
            b.reviewChanged.emit()

        def long_team_filter():
            b.setFilter("league", teams[0].league)
            b.setFilter("team", teams[0].name)
            b.setFilter("type", max(b._get_filters()["options"]["type"], key=len))
            b.setFilter("age", max(b._get_filters()["options"]["age"], key=len))
            nav("players")

        def search():
            b.clearFilters()
            b.setFilter("search", longest.last[:4])

        def notices():
            b._notices = ["the game saved this franchise while the manager was open: reloaded, your 12 pending "
                          "changes were kept and checked again",
                          "a half-finished apply from 2026-11-12 14:03 was completed (journal recovered)"]
            b.savesChanged.emit()
            nav("saves")

        def toasts():
            for k in ("ok", "warn", "error"):
                b.toast.emit("applied 27 changes to Franchise Mode 9 (BeAGM8): backup verified, new file read back "
                             "and verified, every record consistent", k)

        from nhl27core import emulator as E
        real_lock = b.folder.lock
        long_cwd = Path.home() / "Games/a rather long folder name for a test/another long one/PPSA34063-copy"

        def fake_lock(blocked):
            def go():
                emus = [E.Emulator(400000 + i, Path.home() / "Games/Faceoff/builds/test/kyty_emulator",
                                   long_cwd) for i in range(2)]
                st = E.LockState(True, emus[0], emus[1:], []) if blocked else E.LockState(False, None, emus, [])
                b.folder.lock = lambda: st
                b._poll()
                b.headerChanged.emit()
                b.reviewChanged.emit()
                nav("review")
            return go

        def real_lock_back():
            b.folder.lock = real_lock
            b._poll()
            b.headerChanged.emit()
            b.reviewChanged.emit()

        steps = [("dashboard", lambda: nav("dashboard")),
                 ("players", lambda: nav("players")),
                 ("players-longest-name", lambda: b.editPlayer(longest.rec)),
                 ("players-goalie-longest", lambda: (b.setFilter("pos", "GOALIES"), b.editPlayer(longest_g.rec))),
                 ("players-locked", lambda: (b.clearFilters(), show_locked())),
                 ("players-edited", edit),
                 ("players-by-trade-value", lambda: b.sortBy("tv")),
                 ("players-smart-hot", lambda: b.setFilter("smart", "HOT")),
                 ("players-smart-block", lambda: b.setFilter("smart", "ON AN AI BLOCK")),
                 ("players-smart-callup", lambda: b.setFilter("smart", "READY FOR CALL-UP")),
                 ("players-fit-poor-cold", lambda: (b.clearFilters(), b.setFilter("smart", "COLD"), b.setFilter("fit", "POOR"))),
                 ("players-fit-good-by-fit", lambda: (b.clearFilters(), b.setFilter("league", "NHL"), b.setFilter("fit", "GOOD"),
                                                      b.sortBy("fit"))),
                 ("players-smart-cleared", lambda: b.clearFilters())]
        if approx:
            steps.append(("players-approx-type-edited", lambda: (b._set_rating(approx.rec, next(iter(s.get_ratings(approx))),
                          min(99, s.get_ratings(approx)[next(iter(s.get_ratings(approx)))] + 1)), b.editPlayer(approx.rec))))
        steps += [("players-long-filters", long_team_filter),
                  ("players-search", search),
                  # the list's column views (OVERVIEW is the default every other state uses)
                  ("players-view-ratings", lambda: (b.clearFilters(), nav("players"), b.setFilter("preset", "ratings"))),
                  ("players-view-ratings-goalies", lambda: b.setFilter("pos", "GOALIES")),
                  ("players-view-contract", lambda: (b.setFilter("pos", "SKATERS"), b.setFilter("preset", "contract"))),
                  ("players-view-development", lambda: b.setFilter("preset", "development")),
                  ("players-view-overview", lambda: b.setFilter("preset", "overview"))]
        other = next((t for t in s.teams if t.league == "NHL" and (b._team is None or t.row != b._team.row)), None)
        if vw is not None and other is not None:     # another club as the scouts see it, then true
            steps += [("players-game-other-club", lambda: (vw.setGame(True), b.clearFilters(), b.setFilter("league", "NHL"),
                                                           b.setFilter("team", other.name), nav("players"))),
                      ("players-game-ratings", lambda: b.setFilter("preset", "ratings")),
                      ("players-game-goalies", lambda: b.setFilter("pos", "GOALIES")),
                      ("players-game-development", lambda: (b.setFilter("pos", "SKATERS"), b.setFilter("preset", "development"))),
                      ("players-game-by-value", lambda: (b.setFilter("preset", "overview"), b.sortBy("tv"))),
                      ("teams-game-other-club", lambda: (b.setTeamsLeague("NHL"), b.selectTeam(other.row), nav("teams"))),
                      ("players-true-other-club", lambda: (vw.setGame(False), nav("players"))),
                      (".players-game-again", lambda: (vw.setGame(True), b.clearFilters()))]

        def rights(page):
            """An unsigned rights player (RFA first) on his club: Players filtered to it, or its Teams roster."""
            def go():
                rs = sorted((r for r in b.rows.values() if r.get("rights")), key=lambda r: (r["rights"] != "RFA", -r["ovr"]))
                if not rs:
                    return
                club = next(t for t in s.teams if t.name == rs[0]["rightsTeam"])
                if page == "players":
                    b.clearFilters()
                    b.setFilter("league", club.league)
                    b.setFilter("team", club.name)
                    nav("players")
                    b.editPlayer(rs[0]["rec"])
                else:
                    b.setTeamsLeague(club.league)
                    b.selectTeam(club.row)
                    nav("teams")
            return go
        steps += [("players-rights-on-club", rights("players")), ("teams-rights-section", rights("teams"))]

        def growth(goalie=False):
            """Projection editing: a set growth target (+3 over what the edits give) and both labels changed."""
            def go():
                b.clearFilters()
                pool = [p for p in s.players if p.league == "NHL" and (p.kind == "goalie") == goalie
                        and (p.kind == "goalie" or p.ptype in R.PARAMS)]
                p = max(pool, key=lambda p: len(p.name))
                b.editPlayer(p.rec)
                g = b._card_values.get("growth") or {}
                if g.get("available"):
                    b._set_extra(p.rec, "@target", min(99, g["target"] + 3))
                b._set_extra(p.rec, "@tier", (s.extra_value(p, "@tier") + 1) % 10)
                b._set_extra(p.rec, "@acc", (s.extra_value(p, "@acc") + 1) % 6)
            return go
        steps += [("players-growth-target", growth()),
                  ("players-growth-goalie", growth(goalie=True))]
        steps += every_team("NHL") + every_team("AHL")
        steps += [("dashboard-edited", lambda: (b.clearFilters(), nav("dashboard"))),
                  ("review-many", many_edits),
                  ("review-conflicts", conflicts),
                  ("review-progression", lambda: (clear_conflicts(), b.setEditMode("progression"))),
                  ("review-lock-others", fake_lock(False)),
                  ("review-game-running", fake_lock(True)),
                  ("apply-dialog-running", lambda: b.prepareApply()),  # APPLY TO SAVE: NHL 27 at its main menu
                  ("apply-dialog-running-confirmed", lambda: b.confirmMainMenu(True)),
                  (".apply-dialog-running-off", lambda: b.closeApply()),
                  ("saves-game-running", lambda: nav("saves")),
                  ("apply-dialog-progression", lambda: (real_lock_back(), nav("review"), b.prepareApply())),
                  ("apply-dialog-current", lambda: (b.closeApply(), b.setEditMode("current"), b.prepareApply())),
                  ("apply-failed", lambda: (setattr(b, "_apply", {"state": "failed", "lines": [
                      "verify failed: record 1234 (Maximilian Kiesewetter-Albrechtsen) changed outside the edited bytes",
                      "nothing in the save folder was changed"], "changed": False}), b.applyChanged.emit())),
                  ("saves", lambda: (b.closeApply(), notices())),
                  ("toasts", toasts),
                  ("dashboard-toasts", lambda: nav("dashboard"))]
        steps += self._picker_stress(nav)
        d = getattr(self, "draft", None)                    # the Draft board, set by main()
        if d is not None:
            # draft_* names: the lambdas above read `longest` etc. when they run, so this block must not rebind them
            def draft_sel(pred):
                return lambda: d.select(next((r["rec"] for r in d._rows if pred(r)), -1))

            def draft_longest():
                if d._rows:
                    d.select(max(d._rows, key=lambda r: len(r["name"]))["rec"])
            draft_wait = (".draft-wait", lambda: None)      # the board rebuilds in a worker thread (~2 s)
            steps += [(".draft-open", lambda: (vw.setGame(True) if vw else None, nav("draft"))), draft_wait, draft_wait,
                      ("draft-next", lambda: None),                       # default view: as in game
                      ("draft-unlocked", lambda: d.toggleView()),
                      ("draft-goalie", draft_sel(lambda r: r["group"] == "G")),
                      ("draft-longest-name", draft_longest),
                      ("draft-last-pick", lambda: d.bumpPick(300)),
                      ("draft-d-by-curve", lambda: (d.setGroup("D"), d.sortBy("curve"))),
                      ("draft-menu-open", lambda: self._menu("office")),      # an open menu sits above every page
                      (".draft-menu-closed", lambda: self._menu("")),
                      (".draft-year", lambda: (d.setGroup("ALL"), d.setYear(2027))), draft_wait, draft_wait,
                      ("draft-done", lambda: None),
                      ("draft-done-longest-name", draft_longest),
                      ("draft-done-by-gap", lambda: d.sortBy("gap")),
                      ("draft-done-by-csr", lambda: d.sortBy("csr")),
                      ("draft-done-game", lambda: d.toggleView()),
                      ("draft-done-game-longest-name", draft_longest),
                      (".draft-year2", lambda: d.setYear(2028)), draft_wait, draft_wait,
                      ("draft-game-next", lambda: None),
                      ("draft-game-scouted", draft_sel(lambda r: bool(r.get("report")))),
                      ("draft-game-by-spot", lambda: d.sortBy("spot")),
                      ("draft-game-character", draft_sel(lambda r: bool((r.get("report") or {}).get("trait"))
                                                         and bool((r.get("report") or {}).get("skills")))),
                      ("draft-game-by-style", lambda: d.sortBy("style")),
                      ("draft-game-by-fit", lambda: d.sortBy("fit")),
                      ("draft-game-last-pick", lambda: d.bumpPick(-300)),
                      ("draft-unlocked-again", lambda: d.toggleView()),
                      ("draft-unlocked-by-fit", lambda: d.sortBy("fit")),
                      ("draft-lottery", lambda: d.setSide("lottery")),
                      ("draft-card-again", lambda: d.setSide("card"))]
        rb = getattr(self, "roster", None)                    # roster alerts + injuries
        if rb is not None:
            steps += [("roster", lambda: nav("roster")),
                      ("roster-league-injuries", lambda: rb.setScope("league")),
                      (".roster-own-injuries", lambda: rb.setScope("org")),
                      ("dashboard-roster-alerts", lambda: nav("dashboard"))]
        cb = getattr(self, "contracts", None)                 # contracts & cap
        if cb is not None:
            steps += [("contracts", lambda: nav("contracts")),
                      ("contracts-by-years", lambda: cb.sortBy("years")),
                      ("contracts-chicago", lambda: cb.setClub(next(n for n in cb.info["clubs"] if "CHICAGO" in n))),
                      ("contracts-longest-club", lambda: cb.setClub(max(cb.info["clubs"], key=len))),
                      (".contracts-mine", lambda: cb.setClub(next(n for n in cb.info["clubs"] if "MONTREAL" in n))),
                      ("contracts-buyout-longest", lambda: (cb.select(max(cb.rows, key=lambda r: r["years"])["rec"]),
                                                            cb.setTool("buyout"))),
                      ("contracts-retain", lambda: (cb.setTool("retain"), cb.setRetain(25))),
                      ("contracts-tool-no-player", lambda: (cb.select(-1), cb.setTool("buyout"))),
                      ("contracts-summary-again", lambda: cb.setTool("summary"))]
        tb = getattr(self, "trades", None)                    # trade builder
        if tb is not None:
            def tb_pick(rows, n):
                return lambda: [tb.toggle(r["rec"]) for r in rows()[:n]]
            steps += [("trades", lambda: (vw.setGame(False) if vw else None, nav("trades"))),
                      ("trades-chicago", lambda: tb.setPartner(next(n for n in tb.info["clubs"] if "CHICAGO" in n))),
                      ("trades-send-two", tb_pick(lambda: tb.mineRows[10:], 2)),
                      ("trades-get-block", lambda: tb.toggle(next((r["rec"] for r in tb.partnerRows if r["block"]), tb.partnerRows[0]["rec"]))),
                      ("trades-five-a-side", lambda: ([tb.toggle(r["rec"]) for r in tb.mineRows[:3]],
                                                      [tb.toggle(r["rec"]) for r in tb.partnerRows[:4]])),
                      # trade builder: picks both sides, salary kept, buyouts, multi-season cap
                      ("trades-picks-mine", lambda: (tb.clear(), tb.setSideMode("mine", "picks"))),
                      ("trades-pick-two", lambda: [tb.click(r["rec"], False) for r in tb.mineRows[:2]]),
                      ("trades-partner-picks", lambda: (tb.setSideMode("partner", "picks"),
                                                        [tb.click(r["rec"], True) for r in tb.partnerRows[:2]])),
                      ("trades-picks-and-players", lambda: (tb.setSideMode("mine", "nhl"), tb.setSideMode("partner", "nhl"),
                                                            [tb.toggle(r["rec"]) for r in tb.mineRows[:2]],
                                                            tb.toggle(tb.partnerRows[0]["rec"]))),
                      ("trades-retain", lambda: [tb.setRetain(x["rec"], 50) for x in tb.result["send"][:2]]),
                      ("trades-buyout-list", lambda: tb.setSideMode("mine", "buyout")),
                      ("trades-buyout", lambda: tb.click(tb.mineRows[0]["rec"], False)),
                      ("trades-over-cap", lambda: (tb.clear(), tb.setSideMode("mine", "nhl"),
                                                   [tb.toggle(r["rec"]) for r in tb.partnerRows[:5]])),
                      (".trades-reset", lambda: (tb.clear(), tb.setSideMode("mine", "nhl"), tb.setSideMode("partner", "nhl"))),
                      ("trades-longest-club", lambda: tb.setPartner(max(tb.info["clubs"], key=len))),
                      ("trades-cleared", lambda: tb.clear()),
                      ("trades-offers", lambda: tb.setMode("offers")),
                      ("trades-offer-in-builder", lambda: tb.openOfferInBuilder()),
                      ("trades-offers-again", lambda: tb.setMode("offers")),
                      ("trades-offers-game", lambda: vw.setGame(True) if vw else None),       # as the scouts see it
                      ("trades-game-five-a-side", lambda: (tb.setMode("build"), tb.clear(),
                                                           tb.setPartner(next(n for n in tb.info["clubs"] if "CHICAGO" in n)),
                                                           [tb.toggle(r["rec"]) for r in tb.mineRows[:3]],
                                                           [tb.toggle(r["rec"]) for r in tb.partnerRows[:4]])),
                      (".trades-true", lambda: (tb.clear(), vw.setGame(False) if vw else None)),
                      ("trades-cpu-pair", lambda: (tb.setMode("build"), tb.clear(),
                                                   tb.setLeft(next(n for n in tb.info["leftClubs"] if "CALGARY" in n)),
                                                   tb.setPartner(next(n for n in tb.info["clubs"] if "PHILADELPHIA" in n)),
                                                   tb.toggle(next((r["rec"] for r in tb.mineRows if r["name"] == "ZACH WHITECLOUD"),
                                                                  tb.mineRows[0]["rec"])),
                                                   tb.toggle(next((r["rec"] for r in tb.partnerRows if r["name"] == "NICK SEELER"),
                                                                  tb.partnerRows[0]["rec"])))),
                      ("trades-cpu-apply", lambda: tb.applyNewSlot()),
                      (".trades-cpu-apply-close", lambda: self.b.txClose()),
                      ("trades-own-again", lambda: (tb.clear(), tb.setLeft(next(n for n in tb.info["leftClubs"]
                                                                                  if n == self.b.save.controlled_team().full_name.upper())),
                                                    tb.toggle(tb.mineRows[0]["rec"]), tb.toggle(tb.partnerRows[0]["rec"]))),
                      (".trades-own-cleared", lambda: tb.clear())]
        mb = getattr(self, "morale", None)                    # morale & chemistry
        if mb is not None:
            def morale_pick(scope, key):
                def f():
                    mb.setScope(scope)
                    if mb.players:
                        mb.select(key(mb.players)["rec"])
                return f
            steps += [("morale", lambda: nav("morale")),
                      ("morale-longest-name", morale_pick("club", lambda ps: max(ps, key=lambda r: len(r["short"])))),
                      ("morale-happiest", morale_pick("club", lambda ps: ps[-1])),
                      ("morale-levers", lambda: mb.setSide("levers")),
                      ("morale-affiliate", morale_pick("aff", lambda ps: ps[0])),
                      (".morale-reset", lambda: (mb.setSide("lines"), morale_pick("club", lambda ps: ps[0])()))]
        steps += self._lines_steps(nav)
        steps += self._staff_steps(nav)                        # staff & coaches
        steps += self._owner_steps(nav)                        # owner mode & finances
        steps += self._awards_steps(nav)                       # awards & races
        steps += self._league_steps(nav)                       # watch the league
        steps += self._identity_steps(nav)                     # identity editor
        steps += self._expansion_steps(nav)                    # expansion draft planner
        steps += self._event_steps(nav)                        # event cards
        steps += self._rules_steps(nav)                        # league rules
        steps += [("trends", lambda: nav("trends")),
                  ("trends-season-end", lambda: self.win.setProperty("dashMode", "watch")),   # breakout watch
                  ("players-development-watch", lambda: (self.win.setProperty("dashMode", "proj"), b.clearFilters(),
                                                         b.setFilter("preset", "watch"), b.sortBy("watch"),
                                                         nav("players"))),
                  ("players-development-by-gain", lambda: b.sortBy("fc")),
                  ("players-retire", lambda: (b.clearFilters(), b.setFilter("pos", "SKATERS"),                 # 23
                                              b.setFilter("preset", "retire"),
                                              b.sortBy("retire"))),
                  (".players-development-off", lambda: (b.setFilter("preset", "overview"), b.sortBy("ovr")))]
        steps += [("talks", lambda: nav("talks"))]           # tactics talks
        tk = getattr(self, "talks", None)                     # player + coach talks
        if tk is not None:
            def talks_pick(key):
                def go():
                    tk.setTab("players")
                    ps = tk.players
                    if ps:
                        tk.select(key(ps)["rec"])
                return go

            def busiest(ps):
                def n(r):
                    tk.select(r["rec"])
                    d = tk.player
                    return sum(len(d.get(k, [])) for k in ("onice", "styles", "positions", "clause", "injury",
                                                               "offseason"))
                return max(ps, key=n)
            steps += [("talks-players", talks_pick(lambda ps: ps[0])),
                      ("talks-players-busiest", talks_pick(busiest)),
                      ("talks-players-goalie", talks_pick(lambda ps: next((r for r in ps if r["pos"] == "G"), ps[-1]))),
                      ("talks-players-hurt", talks_pick(lambda ps: next((r for r in ps if r["hurt"]), ps[0]))),
                      ("talks-coach", lambda: tk.setTab("coach")),
                      (".talks-reset", lambda: tk.setTab("tactics"))]
        steps += self._home_steps(nav)
        steps += self._player_steps(nav)
        steps += self._team_steps(nav)
        steps += self._history_steps(nav)
        steps += self._settings_steps(nav)                     # settings strip at unproven values
        cal = getattr(self, "calendar", None)                 # Calendar
        if cal is not None:
            steps += [("calendar", lambda: nav("calendar")),
                      ("calendar-all-games", lambda: cal.setScope("all")),
                      ("calendar-chicago", lambda: cal.setClub(next(n for n in cal.info["clubs"] if "CHICAGO" in n))),
                      ("calendar-day-back", lambda: [cal.stepDay(-1) for _ in range(3)]),
                      (".calendar-mine", lambda: (cal.mine(), cal.setScope("remaining"), cal.stepDay(0)))]
        steps += self._roster_steps(nav)                      # Roster Manager: the ROSTERS mode
        steps += [(".rosters-off", lambda: self.win.setProperty("mode", "franchise")), (".rosters-gone", lambda: nav("dashboard"))]
        fb = getattr(self, "freeagents", None)                # free agents
        if fb is not None:
            steps += [("freeagents", lambda: (vw.setGame(False) if vw else None, nav("freeagents"))),
                      ("freeagents-first", lambda: fb.select(fb.rows[0]["rec"]) if fb.rows else None),
                      ("freeagents-by-upgrade-d", lambda: (fb.setGroup("D"), fb.sortBy("up"))),
                      ("freeagents-by-ask", lambda: (fb.setGroup("ALL"), fb.sortBy("ask"),
                                                     fb.select(fb.rows[0]["rec"]) if fb.rows else None)),
                      ("freeagents-most-bids", lambda: (fb.setGroup("ALL"), fb.sortBy("bids") if fb.info.get("sort") != "bids" else None,
                                                        fb.select(fb.rows[0]["rec"]) if fb.rows else None)),
                      ("freeagents-resign", lambda: (fb.setMode("resign"), fb.select(fb.rows[0]["rec"]) if fb.rows else None)),
                      ("freeagents-resign-by-lowest", lambda: (fb.sortBy("low"), fb.select(fb.rows[-1]["rec"]) if fb.rows else None)),
                      ("freeagents-resign-longest-name", lambda: fb.select(max(fb.rows, key=lambda r: len(r["name"]))["rec"])
                                                                if fb.rows else None),
                      ("freeagents-resign-by-fit", lambda: fb.sortBy("fit")),
                      ("freeagents-ufa-good-fit", lambda: (fb.setMode("ufa"), fb.setFit("GOOD"), fb.sortBy("fit"),
                                                           fb.select(fb.rows[0]["rec"]) if fb.rows else None)),
                      ("freeagents-ufa-fit-cleared", lambda: fb.setFit("ALL")),
                      ("freeagents-sign-dialog", lambda: (fb.setMode("ufa"), fb.select(fb.rows[0]["rec"]) if fb.rows else None,
                                                          self.b.txSign(fb.card["rec"], fb.card.get("signYears", 1),
                                                                        fb.card.get("signCap", 0)) if fb.rows else None)),
                      ("freeagents-sign-dialog-longer", lambda: self.b.txTerms(8, (self.b.txInfo.get("cap") or 0) + 50_000)),
                      ("freeagents-sign-refused", lambda: (self.b.txClose(),
                                                           self.b.txSign(next((p.rec for p in self.b.save.players
                                                                               if p.team_row is not None), -1), 2, 1_000_000))),
                      (".freeagents-sign-close", lambda: self.b.txClose()),
                      ("freeagents-rfa", lambda: (fb.setGroup("ALL"), fb.setMode("rfa"))),
                      ("freeagents-rfa-first", lambda: fb.select(fb.rows[0]["rec"]) if fb.rows else None),
                      ("freeagents-longest-name", lambda: (fb.setMode("ufa"),
                                                           fb.select(max(fb.rows, key=lambda r: len(r["name"]))["rec"])
                                                           if fb.rows else None)),
                      ("freeagents-game", lambda: (vw.setGame(True) if vw else None, fb.setGroup("ALL"), fb.sortBy("ovr"),
                                                   fb.select(fb.rows[0]["rec"]) if fb.rows else None)),
                      ("freeagents-game-by-value", lambda: fb.sortBy("tv")),
                      ("freeagents-game-rfa", lambda: (fb.setMode("rfa"), fb.select(fb.rows[0]["rec"]) if fb.rows else None)),
                      ("freeagents-game-longest-name", lambda: (fb.setMode("ufa"),
                                                                fb.select(max(fb.rows, key=lambda r: len(r["name"]))["rec"])
                                                                if fb.rows else None))]
        return steps

    def _picker_entries(self):
        p = self.b._picker
        return [e for g in p.get("groups", []) for e in [g["lead"], *g["older"]]] + p.get("pool", [])

    def _picker_stress(self, nav):
        """Franchise picker states: 12 slots with the longest team names, titles and GM, one team + GM with 4
        checkpoints, the restored-copy flag, long histories and pending notes,
        the backup pool open; then the real picker of this save folder."""
        from nhl27core import palette
        b = self.b
        teams = sorted((t for t in palette.fallback_teams() if t.get("league") == "NHL"), key=lambda t: -len(t["name"]))
        gm = "MAXIMILIAN-ALEXANDER"
        flags = [("", "", "", ""),
                 ("RESTORED COPY", "RESTORED", "info", "BeAGM2 HOLDS COLUMBUS BLUE JACKETS · " + gm + " · SEPT 30, 2027 "
                  "AGAIN: ITS OWN HISTORY COMES BACK."),
                 ("", "", "", ""), ("", "", "", "")]

        def entry(n, team, title, i, group="franchise"):
            pal = palette.team_palette(team["primary"], team["secondary"])
            f = flags[i % len(flags)]
            return {"slot": f"BeAGM{n}", "group": group, "title": title, "team": team["name"].upper(),
                    "teamName": team["name"], "gm": gm, "abbr": team["abbr"], "fill": pal["badge"],
                    "ring": pal["badgeRing"], "accent": pal["accent"], "date": "SEPT 30, 2027",
                    "dateIso": f"2027-09-{30 - i:02d}", "mtime": 1_800_000_000 - n, "time": "SEPT 30  23:59",
                    "open": n == 8, "state": ["new", "restored", "same", "same"][i % 4],
                    "history": "128 SNAPSHOTS · 64 BACKUPS",
                    "pending": "188 PENDING EDITS OF AN EARLIER FRANCHISE: PARKED WHEN OPENED · 240 PARKED EDITS "
                               "COME BACK WHEN OPENED",
                    "flag": f[0], "flagShort": f[1], "flagKind": f[2], "detail": f[3]}
        long_title = "TEST PROJECTION · POTENTIAL MARKER COPY OF FRANCHISE MODE 9 (BEAGM8) FOR THE IN-GAME CHECK"
        entries = [entry(n, teams[0], long_title if n == 0 else f"FRANCHISE MODE {n + 1}", n) for n in range(4)]
        entries += [entry(n, teams[n - 3], long_title if n == 11 else f"FRANCHISE MODE {n + 1}", n) for n in range(4, 12)]
        pool = [entry(n, teams[n - 11], f"(FRANCHISE MODE 12 BACKUP) FRANCHISE MODE {n + 1}", n, "backup-pool")
                for n in range(12, 15)]

        def fake(sel, pool_open=False):
            def go():
                p = b._build_picker(entries, pool, sel, pool_open)
                p.update({"state": "ready", "open": True, "count": len(entries),
                          "pending": "YOUR 188 PENDING CHANGES FOR " + long_title + " (BeAGM11) STAY SAVED AS A DRAFT",
                          "current": "BeAGM11", "currentTitle": long_title})
                b._picker = p
                b.pickerChanged.emit()
                nav("picker")
            return go

        def close():
            b.closePicker()
            nav("dashboard")
        return [("picker-stress-reused", fake("BeAGM0")),
                ("picker-stress-restored", fake("BeAGM1")),
                ("picker-stress-older", fake("BeAGM3")),
                ("picker-stress-last", fake("BeAGM11")),
                ("picker-stress-pool", fake("BeAGM14", True)),
                ("picker-real", lambda: b.showPicker()),
                ("dashboard-after-picker", close)]

    def _roster_steps(self, nav):
        """Every Roster Manager page and its states, on the default roster of the player's game; nothing is saved. Without a
        default roster only the states that need none."""
        from nhl27core import rosters as RS
        rm = self.rosters

        def pick(group, key):
            def go():
                rm.setGroup(group)
                if rm.rows:
                    rm.select(key(rm.rows)["pid"])
            return go

        def full():
            """A full library: 11 long names, the active one, one that can't be read, a downloaded one."""
            word = "MY SEASON WITH EVERY SUMMER SIGNING AND THE NEW DRAFT CLASS, SECOND TRY"
            rm._lib = [{"key": f"RosterCustom{n}", "slot": f"RosterCustom{n}", "title": f"{n} {word}", "game": f"CUSTOM ROSTER {n + 1}",
                        "path": "", "base": False, "locked": n == 4, "online": False, "stamp": None, "when": "SAVED SEP 28 23:58"} for n in range(11)]
            rm._lib += [{**rm._lib[0], "key": f"RosterDownload{n}", "slot": f"RosterDownload{n}", "title": word, "game": "", "locked": True,
                         "online": True} for n in range(2)]
            active("Custom", "RosterCustom9")

        def active(kind, slot):
            rm._active = {"ok": True, "type": kind, "slot": 0, "name": slot, "title": ""}
            rm.changed.emit()

        def empty():
            rm._lib, rm._r, rm._key, rm._active = [], None, "", {"ok": False}
            rm.changed.emit()
            rm.cardChanged.emit()

        def most_rights():
            best = max((t for t in rm.info["teams"] if t != "ALL TEAMS"),
                       key=lambda t: (rm.setTeam(t), len(rm.org["cols"][2]["players"]) if rm.org.get("ready") else -1)[1])
            rm.setTeam(best)

        def on_team(name, dst, swap=None):
            def go():
                rm.selectName(name)
                rm.setTab("team")
                rm.setDst(next((o for o in rm.card["teamOpts"] if o.startswith(dst)), ""))
                if swap:
                    rm.setSwap(next((s for s in rm.card["swapOpts"] if swap in s), ""))
            return go
        none = [("rosters", lambda: (rm.refresh(), rm.openRoster("base"), self.win.setProperty("mode", "rosters"), nav("rlibrary"))),
                ("rosters-library-full", full), ("rosters-library-download-active", lambda: active("Download", "RosterDownload0")),
                ("rosters-library-empty", empty), ("rosters-players-empty", lambda: nav("rplayers")),
                *[(f"rosters-empty-{t}", lambda t=t: rm.setTab(t)) for t in ("team", "new", "fields", "ratings")],
                ("rosters-save-empty", lambda: nav("rsave")), (".rosters-back", lambda: rm.refresh())]
        if not RS.has_default():
            return none
        return [*none,
                ("rosters-players", lambda: (rm.refresh(), nav("rplayers"))),
                ("rosters-edited", lambda: (rm.setGroup("ALL"), rm.selectName("Leo Carlsson"), rm.setRating("oRUd", 70), rm.setTier(1), rm.setConf(5))),
                ("rosters-goalie", pick("G", lambda rs: rs[0])),
                ("rosters-longest-name", pick("ALL", lambda rs: max(rs, key=lambda r: len(r["name"])))),
                ("rosters-overall-up", lambda: (rm.selectName("Leo Carlsson"), rm.bumpOverall(3))),
                ("rosters-overall-cant", lambda: (rm.select(min(rm.rows, key=lambda r: r["ovr"])["pid"]), rm.setOverall(99))),
                ("rosters-growth-target", lambda: (rm.selectName("Ivan Demidov"), rm.bumpGrowth(1))),
                ("rosters-growth-far", lambda: rm.bumpGrowth(9)),
                ("rosters-growth-none", lambda: rm.selectName("Connor McDavid")),
                ("rosters-org", lambda: (rm.setTeam("MONTREAL CANADIENS"), rm.setView("org"))),
                ("rosters-org-pick", lambda: rm.select(rm.org["cols"][2]["players"][0]["pid"]) if rm.org.get("ready") and rm.org["cols"][2]["players"] else None),
                ("rosters-org-most-rights", most_rights), ("rosters-org-list", lambda: rm.setView("list")),
                (".rosters-org-off", lambda: (rm.setView("org"), rm.setTeam("ALL TEAMS"), rm.setGroup("ALL"))),
                ("rosters-team-tab", on_team("Connor Hellebuyck", "NEW JERSEY DEVILS · NHL", "JAKE ALLEN")),
                ("rosters-team-added", lambda: rm.addMove()),
                ("rosters-team-free-agent", lambda: (rm.setSearch(""), rm.select(next(p.pid for p in rm._r.players if not p.team and not rm._can_move(p))))),
                ("rosters-new-tab", lambda: (rm.selectName("Cole Caufield"), rm.setTab("new"), rm.setNew("first", "Test"),
                                             rm.setNew("last", "Skaterson"), rm.setNew("team", "NEW JERSEY DEVILS · NHL"))),
                ("rosters-new-clear-xf", lambda: rm.setNew("clearXf", "1")),
                ("rosters-new-added", lambda: rm.addNew()),
                ("rosters-league", lambda: (rm.setTab("ratings"), rm.setLeague("SHL (SWEDEN)"))),
                ("rosters-fields", lambda: (rm.setLeague("ALL LEAGUES"), rm.selectName("Connor McDavid"), rm.setTab("fields"))),
                ("rosters-fields-find", lambda: rm.setFieldFilter("contract")),
                ("rosters-fields-edited", lambda: (rm.setFieldFilter(""), rm.setField(next(f["key"] for f in rm.card["fields"] if f["name"] == "CUPSWON"), "3"))),
                ("rosters-euro-move", on_team("Jake Allen", "VÄXJÖ LAKERS")), ("rosters-euro-added", lambda: rm.addMove()),
                ("rosters-save", lambda: (rm.setTab("ratings"), nav("rsave"))),
                ("rosters-save-message", lambda: (rm.__dict__.update(_msg="NOT SAVED: " + "NHL 27 IS RUNNING. QUIT THE GAME FIRST " * 3, _msg_ok=False),
                                                  rm.changed.emit())),
                (".rosters-csv-exporting", lambda: rm.exportCsv()), ("rosters-csv-exported", lambda: None),
                ("rosters-csv-notes", lambda: (rm._csv.update(msg="12 CHANGED VALUES · 3 TEAM CHANGES · 2 NEW PLAYERS: ADDED TO THE PENDING EDITS", notes=[
                    f"default-roster-20261231-120000-skaters.csv line {n}: Connor McDavid-Testerson, Slap Shot Accuracy: 120 is not possible (0 to 99)" for n in range(2, 30)]),
                    rm.changed.emit())),
                ("rosters-csv-library", lambda: nav("rlibrary")), (".rosters-csv-back", lambda: nav("rsave")),
                (".rosters-discard", lambda: (rm.discard(), rm.setGroup("ALL")))]

    def _squad_steps(self, nav):
        """National teams in ROSTERS with a real mouse: the whole squad is listed, somebody takes a place, joins, leaves. Saves a new roster: copies only."""
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        w, rm, keep, team = self.win, self.rosters, {}, "USA - MENS JUNIORS"
        at, move, click, want = self._mouse()

        def pick(text):
            """The option of the open drop-down that starts with `text`."""
            for c in text:
                QTest.keyClick(w, c)
            QTest.keyClick(w, Qt.Key.Key_Return)

        def squad():
            return {p.pid for p in rm._r.players if rm._nation(team)["row"] in rm._squads_of(p.pid)}

        def star(n):
            """A good forward of an NHL club who is not on the team, found by name."""
            on = squad()
            p = sorted((p for p in rm._r.players if p.league == "NHL" and p.group == "F" and p.pid not in on), key=lambda p: (-rm._r.overall(p), p.pid))[n]
            rm.showLeague("ALL LEAGUES")
            rm.setSearch(p.name.strip())
            keep[n] = p

        def choose(n):
            return [(".a", lambda: star(n)), (".a", lambda: click(keep[n].name.strip().upper(), ymin=270, xmin=90)), (".a", lambda: click("TEAM", ymin=290, ymax=340)),
                    (".a", lambda: click("CHOOSE A NATIONAL TEAM")), (".a", lambda: pick("usa - mens jun")), (".a", lambda: want("typing finds the team", rm.card["nat"].split(" · ")[0], team))]
        return [(".l", lambda: nav("rlibrary")), ("squads-library", lambda: click("WORLD JUNIORS", xmin=1000)),
                (".l", lambda: want("the league leads to all of its players", (w.property("page"), rm.info["matches"]), ("rplayers", next(x["count"] for x in rm.leagues if x["name"] == "WORLD JUNIORS")))),
                (".l", lambda: click("ALL TEAMS")), (".l", lambda: pick("usa")),
                ("squads-team", lambda: (keep.update(was=squad()), want("the whole squad", (rm.info["matches"], rm.info["matches"] > 20), (len(keep["was"]), True)))),
                *choose(0), (".s", lambda: click(rm.AS_SPARE)), ("squads-places", lambda: pick(rm.card["natOutOpts"][1])),
                ("squads-chosen", lambda: (keep.update(out=rm._nat_out), want("in place of", rm.card["natOut"], rm.card["natOutOpts"][1]))),
                (".s", lambda: click("ADD TO SQUAD")), ("squads-swapped", lambda: want("the place is taken", (rm.info["opOk"], squad()), (True, keep["was"] - {keep["out"]} | {keep[0].pid}))),
                *choose(1), (".j", lambda: click("ADD TO SQUAD")), (".j", lambda: want("one more as a spare", len(squad()), len(keep["was"]) + 1)),
                (".u", lambda: click("UNDO")), (".u", lambda: want("undone", len(rm._ops), 1)),
                *choose(1), (".j", lambda: click("ADD TO SQUAD")),
                (".r", lambda: rm.select(next(p.pid for p in sorted((rm._player(x) for x in squad() if rm._player(x).group == "F"), key=lambda p: (rm._r.overall(p), p.pid)) if p.pid not in (keep[0].pid, keep[1].pid)))),
                (".r", lambda: (keep.update(off=rm._sel), click("REMOVE"))), ("squads-removed", lambda: want("removed", (rm.info["opOk"], keep["off"] in squad(), len(rm._ops)), (True, False, 3))),
                (".v", lambda: nav("rsave")), ("squads-save", lambda: want("three edits listed", [x["text"].startswith(("TO " + team, "OFF " + team)) for x in rm.changes], [True] * 3)),
                (".v", lambda: (keep.update(now=squad()), click("SAVE NEW ROSTER  ⟶"))), (".v", lambda: None), (".v", lambda: None),
                ("squads-saved", lambda: want("saved and read back", (rm.info["msgOk"], rm._ops, squad() == keep["now"]), (True, [], True))),
                (".e", lambda: nav("rlibrary")), (".e", lambda: click("WORLD JUNIORS", xmin=1000)), (".e", lambda: click("ALL TEAMS")), (".e", lambda: pick("usa")),
                ("squads-after", lambda: want("the new squad is listed", ({x["pid"] for x in rm.rows}, rm.card != {}), (keep["now"], True)))]

    def _roster_click_steps(self, nav):
        """A roster edited and saved with a real mouse and keyboard. Writes a new roster into the save folder: copies only."""
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        w, rm, keep = self.win, self.rosters, {}
        at, move, click, want = self._mouse()

        def key(k, mod=Qt.KeyboardModifier.NoModifier):
            QTest.keyClick(w, k, mod)

        def typed(text):
            for c in text:
                QTest.keyClick(w, c)

        def page():
            return w.property("page")

        def slots():
            return sorted(p.name for p in Path(rm.info["saveDir"]).iterdir() if p.name.startswith("RosterCustom"))

        def best(n):
            return rm.rows[n]
        from nhl27core import rostercsv as RC

        def to_csv():
            """The file just exported, edited like in a spreadsheet: a rating, a team, a row without an ID."""
            f = max(Path(rm.csv["folder"]).glob("*-skaters.csv"), key=lambda p: p.stat().st_mtime)
            rows = list(csv.DictReader(io.StringIO(f.read_text(encoding="utf-8-sig"))))
            a, b = rows[0], next(x for x in rows if x["Team"] == RC.FREE)
            a["Passing"] = str(int(a["Passing"]) - 1)
            b["Team"] = "Toronto Maple Leafs"
            new = {**dict.fromkeys(a, ""), "First": "Csv", "Last": "Rookie", "Pos": "LW", "Team": a["Team"]}
            with open(f, "w", newline="", encoding="utf-8") as fh:
                w_ = csv.DictWriter(fh, a.keys())
                w_.writeheader()
                w_.writerows([*rows, new])
            keep["csv"] = str(f)
        return [("rosterclicks-library", lambda: (keep.update(open=rm.info["key"]), want("opens on the library", (page(), rm.info["ready"]), ("rlibrary", True)))),
                (".l", lambda: click("✓ OPEN")), (".l", lambda: want("the open roster leads to its players", (page(), rm.info["key"]), ("rplayers", keep["open"]))),
                (".l", lambda: click("ROSTERS", ymax=60, nth=1)), (".l", lambda: want("back to the library", page(), "rlibrary")),
                (".l", lambda: [click(x["title"], ymin=200, xmin=90) for x in rm.library if x["locked"]][:1]),
                (".l", lambda: want("an encrypted roster does not open", rm.info["key"], keep["open"])),
                (".p", lambda: click("PLAYERS", ymax=60)), (".p", lambda: want("menu PLAYERS", page(), "rplayers")),
                (".p", lambda: (keep.update(p=best(1), was=slots()), click(keep["p"]["name"], ymin=270, xmin=90))),
                (".p", lambda: want("a player of the list", rm.card["pid"], keep["p"]["pid"])),
                (".o", lambda: click("−", ymin=340, ymax=390)), (".o", lambda: want("overall -1", rm.card["ovr"], keep["p"]["ovr"] - 1)),
                (".s", lambda: key(Qt.Key.Key_Slash)), (".s", lambda: typed("connor m")), (".s", lambda: want("the search takes a space", rm.info["search"], "connor m")),
                (".s", lambda: key(Qt.Key.Key_Escape)), (".s", lambda: want("Esc clears the search", rm.info["search"], "")),
                *self._rating_steps("Rosters", lambda: rm._edits, lambda: rm.info["search"], "rplayers"),
                (".t", lambda: (keep.update(m=best(3)), click(keep["m"]["name"], ymin=270, xmin=90))), (".t", lambda: click("TEAM", ymin=290, ymax=340)),
                (".t", lambda: click("CHOOSE A TEAM")), (".t", lambda: typed("new j")), (".t", lambda: key(Qt.Key.Key_Return)),
                (".t", lambda: (keep.update(dst=rm.card["dst"]), want("typing finds the team", keep["dst"], "NEW JERSEY DEVILS · NHL"))),
                (".t", lambda: click("ADD MOVE")), ("rosterclicks-move", lambda: want("the move is pending", rm.card["moved"], True)),
                (".n", lambda: click("COPY TO A NEW PLAYER")), (".n", lambda: click("FIRST NAME")), (".n", lambda: typed("Test")),
                (".n", lambda: click("LAST NAME")), (".n", lambda: typed("Van Skater")), (".n", lambda: want("a name with a space", rm.card["newLast"], "Van Skater")),
                (".n", lambda: click("ADD NEW PLAYER")), ("rosterclicks-new", lambda: want("three edited", rm.info["editedPlayers"], 3)),
                (".l", lambda: click("ROSTERS", ymax=60, nth=1)), (".l", lambda: want("menu ROSTERS", page(), "rlibrary")),
                (".g", lambda: click("AHL", xmin=1000)), (".g", lambda: want("a league leads to its players", (page(), rm.info["league"], rm.info["matches"]), ("rplayers", "AHL", next(x["count"] for x in rm.leagues if x["name"] == "AHL")))),
                (".g", lambda: want("clubs have their logos", all(r["logo"] for r in rm.rows), True)), (".g", lambda: (rm.setLeague("ALL LEAGUES"), nav("rlibrary"))),
                (".c", lambda: click("SORTED BY", ymin=400)), (".c", lambda: click("NAME A TO Z", ymin=400)), (".c", lambda: want("sorted by name", rm.csv["order"], "NAME A TO Z")),
                (".c", lambda: click("EXPORT CSV")), *[(".c", lambda: None)] * 12, ("rosterclicks-csv", lambda: want("exported", (rm.csv["ok"], rm.csv["exported"]), (True, True))),
                (".c", lambda: to_csv()), (".c", lambda: rm.importCsv([keep["csv"]])), *[(".c", lambda: None)] * 16,
                ("rosterclicks-csv-read", lambda: want("the import shows its edits", (page(), rm.csv["msg"], rm.info["editedPlayers"]),
                                                       ("rsave", "3 CHANGED VALUES · 1 TEAM CHANGE · 1 NEW PLAYER: ADDED TO THE PENDING EDITS", 6))),
                (".l", lambda: nav("rlibrary")),
                (".v", lambda: key(Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)), (".v", lambda: want("Ctrl+S", page(), "rsave")),
                (".v", lambda: click(rm.info["defaultName"], xmin=1200)), (".v", lambda: typed("My first roster")),
                (".v", lambda: want("the roster's name", rm.info["name"], "My first roster")), ("rosterclicks-save", lambda: click("SAVE NEW ROSTER  ⟶")),
                ("rosterclicks-saved", lambda: want("saved as one new roster", (rm.info["msgOk"], len(slots()) - len(keep["was"]), rm.info["title"],
                                                                                 rm.info["editedPlayers"]), (True, 1, "MY FIRST ROSTER", 0))),
                (".e", lambda: (nav("rplayers"), rm.setSearch("van skater"))), (".e", lambda: want("the new player is in it", len(rm.rows), 1)),
                (".e", lambda: (rm.setSearch(""), rm.select(keep["m"]["pid"]))),
                (".e", lambda: want("the moved player is on the new team", rm.card["team"], keep["dst"].split(" · ")[0])),
                (".w", lambda: (keep.update(n=slots(), ovr=rm.card["ovr"], over=rm.info["over"]), rm.bumpOverall(-1), rm.bumpOverall(-1), nav("rsave"))),
                ("rosterclicks-over", lambda: click("SAVE OVER " + keep["over"])), ("rosterclicks-over-ask", lambda: want("it asks first", (rm.info["pending"], rm.info["canUndo"]), (True, False))),
                (".w", lambda: click("CANCEL")), ("rosterclicks-over-cancel", lambda: want("cancelled: nothing saved", (rm.info["pending"], rm.info["msg"]), (True, ""))),
                (".w", lambda: click("SAVE OVER " + keep["over"])), (".w", lambda: click("SAVE OVER  ⟶")), *[(".w", lambda: None)] * 4,
                ("rosterclicks-over-saved", lambda: want("saved over, no new roster", (rm.info["msgOk"], slots() == keep["n"], rm.info["title"], rm.info["pending"], rm.info["canUndo"]), (True, True, "MY FIRST ROSTER", False, True))),
                (".w", lambda: (rm.select(keep["m"]["pid"]), want("with the edit in it", rm.card["ovr"], keep["ovr"] - 2))),
                (".w", lambda: click("PUT BACK THE ROSTER FROM BEFORE")), *[(".w", lambda: None)] * 4,
                ("rosterclicks-put-back", lambda: (rm.select(keep["m"]["pid"]), want("the roster from before", (rm.info["msgOk"], slots() == keep["n"], rm.info["title"], rm.info["canUndo"], rm.card["ovr"]), (True, True, "MY FIRST ROSTER", False, keep["ovr"])))),
                ("rosterclicks-library-after", lambda: nav("rlibrary")), (".z", lambda: click("DEFAULT ROSTER", ymin=200, xmin=90)),
                (".z", lambda: want("another roster opens here", (page(), rm.info["key"]), ("rlibrary", "base")))]

    def _bap_click_steps(self, nav):
        """The Be a Pro home driven with a real mouse: every link, the menu, and the plan it shares with the Energy page."""
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        w, bp = self.win, self.beapro
        at, move, click, want = self._mouse()

        def page():
            return w.property("page")

        def link(text, target):
            return [(".l", lambda: click(text + "  ›")), (".l", lambda: want(text, page(), target)),
                    (".l", lambda: click("HOME", ymax=60)), (".l", lambda: want("menu HOME", page(), "bhome"))]
        def key(k, target):
            return [(".k", lambda: QTest.keyClick(w, k, Qt.KeyboardModifier.ControlModifier)), (".k", lambda: want(f"Ctrl+{k.name[-1]}", page(), target))]

        def check(label, target):                                                          # a tile of SIM CHECK opens the page that settles it
            return [*key(Qt.Key.Key_8, "bsim"), (".s", lambda: click(label, ymin=200, ymax=330)), (".s", lambda: want("check " + label, page(), target))]
        from app import updates_page as UP
        up, opened, answers = self.updates, [], [{"state": "failed", "version": ""}, {"state": "current", "version": self.updates.version}, {"state": "newer", "version": "99.10.12"}]

        def fake():                                                                        # no test goes online or opens a browser
            UP.updates.check = lambda now: answers.pop(0)
            up._kind = ""                                                                  # a copy that can't replace itself
            UP.QDesktopServices = type("Opened", (), {"openUrl": staticmethod(lambda u: opened.append(u.toString()))})

        def press(name, label, state, after):
            return [(".u", lambda: click(label)), (name, lambda: want("update check " + state, (up.state, up.label), (state, after)))]
        update = [(".u", fake), (".u", lambda: click("BE A PRO", ymax=60)), ("bapclicks-update-menu", lambda: want("nothing asked by itself", (up.state, len(answers)), ("", 3))),
                  *press("bapclicks-update-failed", "CHECK FOR UPDATES", "failed", "TRY AGAIN"), *press("bapclicks-update-current", "TRY AGAIN", "current", "UP TO DATE"),
                  *press("bapclicks-update-newer", "UP TO DATE", "newer", "GET VERSION 99.10.12"), (".u", lambda: click("GET VERSION 99.10.12")),
                  (".u", lambda: want("opens the download page", opened, [UP.updates.page("99.10.12")])),
                  (".u", lambda: (setattr(up, "_kind", "linux"), setattr(up, "_fetch", lambda *a: None), setattr(up, "_waits", lambda: "close NHL 27 first"), up.changed.emit())),
                  (".u", lambda: click("UPDATE TO 99.10.12")), (".u", lambda: up._on_step("loading", 45)),
                  ("bapclicks-update-loading", lambda: want("downloading", (up.label, up.small), ("DOWNLOADING 45 %", f"{up.version}  →  99.10.12  ·  45 %"))),
                  (".u", lambda: click("WHAT'S NEW")), (".u", lambda: want("what is new", len(opened), 2)), (".u", lambda: click("BE A PRO", ymax=60)),
                  (".u", lambda: click("DOWNLOADING 45 %")), (".u", lambda: want("a click stops it", up._stop.is_set(), True)),
                  (".u", lambda: up._on_end("stopped")), (".u", lambda: want("stopped", up.state, "newer")),
                  (".u", lambda: up._on_end("")), ("bapclicks-update-ready", lambda: want("ready, but the game runs", (up.state, up.label), ("ready", "RESTART TO UPDATE"))),
                  (".u", lambda: (up._on_end("stopped"), setattr(up, "_state", "current"), up.changed.emit())), (".u", lambda: move(at("CLOSEST TO +1")))]
        return [("bapclicks-home", lambda: want("opens on HOME", page(), "bhome")), *update,
                *link("SKILL POINTS", "bskill"), *link("LINE & GRADES", "bline"), *link("ALL RATINGS", "bpro"), *link("PLAN", "benergy"),
                (".c", lambda: click(bp.home["next"][1]["label"], ymin=344)), (".c", lambda: want("a trait card", page(), "bskill")),
                *key(Qt.Key.Key_7, "benergy"),
                *[(".p", lambda: click("+", nth=2))] * 4,                                  # X-Factor training, four uses a week
                (".p", lambda: want("X-Factor uses planned", [a["n"] for a in bp.energyPlan["alloc"]], [2, 4, 0, 0, 0, 0])),
                *key(Qt.Key.Key_1, "bhome"),
                ("bapclicks-plan", lambda: want("HOME shows the plan's points", (bp.home["week"]["tp"], bp.home["week"]["xfp"]),
                                                (bp.energyPlan["res"]["tp"], bp.energyPlan["res"]["xfp"]))),
                *check("ENERGY", "benergy"), *check("TRAIT POINTS", "bskill"), *check("HEALTH", "benergy"), *check("COACH'S GOAL", "bcareer"),
                ("bapclicks-career", lambda: want("the career's days", len(bp.career["points"]) >= 1 and not bp.reading, True)),
                *key(Qt.Key.Key_9, "bcareer"), *key(Qt.Key.Key_1, "bhome"),
                (".h", lambda: move(at("CLOSEST TO +1"))), (".r", lambda: click("REFRESH", ymax=60)), (".r", lambda: want("REFRESH keeps the page", page(), "bhome"))]

    def _edit_click_steps(self, nav):
        """EDIT PRO driven with a real mouse, saved and undone. WRITES the save folder: give it a copy."""
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        from nhl27core import store
        from nhl27core.beapro import save
        w, bp, pe = self.win, self.beapro, self.pro_edit
        at, move, click, want = self._mouse()
        had = {}

        def disk():
            return save.read_pro(bp.save_dir / bp.info["slot"])

        def row(name):
            return next(r for g in pe.info["groups"] for r in g["rows"] if r["name"] == name)

        def near(name, text):
            """the button `text` of this rating's row"""
            p, k = at(name), self.k()
            x0 = p.x() / k
            col = 65 + int((x0 - 65) // 390) * 390
            c = [q for n in range(60) for q in [_at(text, n)] if q and abs(q.y() / k - p.y() / k - 14) < 16 and col <= q.x() / k < col + 370]
            move(c[0])
            QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, c[0])

        def _at(text, n):
            try:
                return at(text, nth=n)
            except AssertionError:
                return None

        def bar(name, share):
            p, k = at(name), self.k()
            x = 65 + int((p.x() / k - 65) // 390) * 390 + 20 + 196 * share
            QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(round(x * k), round((p.y() / k + 21) * k)))

        def start():
            nav("bedit")
            had.update(hash=store.slot_hash(bp.save_dir / bp.info["slot"]), pro=disk(), slap=row("SLAP POWER")["now"], pas=row("PASSING")["now"],
                       tp=pe.info["points"][0]["now"], xf=[x["name"] for x in pe.info["xf"]])
        return [("editclicks-open", start), (".a", lambda: want("nothing to save yet", pe.info["count"], 0)),
                *[(".b", lambda: near("SLAP POWER", "+"))] * 3, (".b", lambda: want("slap power +3", row("SLAP POWER")["now"], had["slap"] + 3)),
                (".b", lambda: near("PASSING", "−")), (".b", lambda: want("passing -1", row("PASSING")["now"], had["pas"] - 1)),
                (".b", lambda: near("PASSING", "+")), (".b", lambda: want("and back: one change left", pe.info["count"], 1)),
                (".b", lambda: bar("DEKING", 0.9)), (".b", lambda: want("the bar sets a rating", row("DEKING")["now"] >= 85, True)),
                (".c", lambda: click("+", nth=0, xmin=1230, ymin=430)), (".c", lambda: want("a trait point", pe.info["points"][0]["now"], had["tp"] + 1)),
                (".d", lambda: click("ELITE", ymin=200, xmin=1230)), (".d", lambda: want("first X-Factor elite", pe.info["xf"][0]["tier"], 3)),
                (".d", lambda: pe.pickXFactor(2, "WHEELS")), (".d", lambda: want("a third X-Factor", "WHEELS" in [x["name"] for x in pe.info["xf"]], True)),
                (".e", lambda: click("ADD", ymin=540)), (".e", lambda: want("a trait node", sum(n["added"] for n in pe.info["nodes"]), 1)),
                ("editclicks-edited", lambda: want("changes", pe.info["count"], len(had["xf"]) and 6)),
                (".f", lambda: click("SAVE 6 CHANGES")), ("editclicks-ask", lambda: want("the dialog", pe.info["save"]["state"], "ask")),
                (".f", lambda: want("still nothing written", store.slot_hash(bp.save_dir / bp.info["slot"]), had["hash"])),
                (".g", lambda: click("SAVE", ymin=300)), (".g", lambda: None),
                ("editclicks-saved", lambda: want("saved", pe.info["save"]["state"], "done")),
                (".h", lambda: want("in the save", [next(r["live"] for r in disk()["ratings"] if r["name"] == "slap shot power"), disk()["logic"]["tp"],
                                                    len(disk()["store"]["xfactors"]), len(disk()["logic"]["nodes"]) - len(had["pro"]["logic"]["nodes"])],
                                    [had["slap"] + 3, had["tp"] + 1, min(3, len(had["pro"]["store"]["xfactors"]) + 1), 1])),
                (".i", lambda: click("DONE")), (".i", lambda: click("UNDO LAST SAVE")), ("editclicks-undo", lambda: click("PUT IT BACK")), (".i", lambda: None),
                (".i", lambda: want("put back", store.slot_hash(bp.save_dir / bp.info["slot"]), had["hash"])),
                (".i", lambda: click("DONE")), (".i", lambda: want("no undo left", pe.info["undo"], False))]

    def _beapro_script(self, nav):
        """Every Be a Pro page and its states, on every BeAPro slot of the save folder."""
        bp = self.beapro

        def talk(sp, pick):
            def go():
                bp.setSpeaker(sp)
                ts = bp.conv.get("talks", [])
                if ts:
                    bp.selectTalk(pick(ts)["block"])
            return go

        def longest_line(ts):
            return max(ts, key=lambda t: len(t["line"]))

        def most_answers(ts):
            return max(ts, key=lambda t: t["answers"])

        steps = [("bap-home", lambda: nav("bhome")),
                 ("bap-pro", lambda: nav("bpro")),
                 ("bap-edit", lambda: nav("bedit")),
                 ("bap-skill", lambda: nav("bskill")),
                 ("bap-skill-plan-3", lambda: bp.setBudget(3)),
                 ("bap-skill-plan-40", lambda: bp.setBudget(40)),
                 (".bap-skill-plan-6", lambda: bp.setBudget(6)),
                 ("bap-convo", lambda: nav("bconvo")),
                 ("bap-convo-coach-most", talk("Coach", most_answers)),
                 ("bap-convo-gm", talk("GM", lambda ts: ts[0])),
                 ("bap-convo-agent-longest", talk("Agent", longest_line)),
                 ("bap-convo-media-most", talk("Media", most_answers)),
                 ("bap-convo-teammate", talk("Teammate", lambda ts: ts[0])),
                 ("bap-convo-oneoffs", talk("OneOffs", longest_line)),
                 (".bap-convo-back", talk("Coach", lambda ts: ts[0])),
                 ("bap-line", lambda: nav("bline")),
                 ("bap-energy", lambda: nav("benergy")),
                 ("bap-energy-max", lambda: ([bp.stepAlloc(k, 12) for k in ("skill", "xfactor", "health", "brand",
                                                                            "management", "teammate")],
                                             bp.setWeeks(52), bp.stepTrades(3))),
                 ("bap-energy-zero", lambda: ([bp.stepAlloc(k, -12) for k in ("skill", "xfactor", "health", "brand",
                                                                             "management", "teammate")],
                                              bp.setWeeks(1), bp.stepTrades(-3))),
                 (".bap-energy-reset", lambda: (bp.stepAlloc("skill", 2), bp.setWeeks(4))),
                 ("bap-sim", lambda: nav("bsim")),
                 ("bap-career", lambda: nav("bcareer"))]

        def mode(m):
            return lambda: QMetaObject.invokeMethod(self.win, "setMode", Q_ARG("QVariant", m))
        steps += [("bap-switch-franchise", mode("franchise")),
                  ("bap-switch-back", mode("beapro"))]
        for lb in [s for s in bp.info.get("slots", []) if not s.startswith(bp.info["slot"] + " ")]:      # other stages of a career
            n = lb.split(" ")[0]
            steps += [(f"bap-home-{n}", lambda lb=lb: (bp.setSlot(lb), nav("bhome"))),
                      (f"bap-pro-{n}", lambda: nav("bpro")), (f"bap-skill-{n}", lambda: nav("bskill")), (f"bap-line-{n}", lambda: nav("bline")),
                      (f"bap-energy-{n}", lambda: nav("benergy")), (f"bap-convo-{n}", lambda: nav("bconvo")),
                      (f"bap-sim-{n}", lambda: nav("bsim")), (f"bap-career-{n}", lambda: nav("bcareer"))]
        first = next((s for s in bp.info.get("slots", []) if s.startswith(bp.info["slot"] + " ")), "")
        steps += [(".bap-first-slot", lambda: bp.setSlot(first))]
        return steps

    def _check(self, name):
        from app import layoutcheck
        w, h = self.win.width(), self.win.height()
        sh = float(self.win.property("stageH") or 1080)
        k = min(w / 1920, h / sh)
        try:
            probs = layoutcheck.check(self.win, k, ((w - 1920 * k) / 2, (h - sh * k) / 2), (1920, sh))
        except Exception:                                        # noqa: BLE001
            import traceback
            probs = ["CHECK FAILED: " + traceback.format_exc().replace("\n", "\n    ")]
        self.problems += len(probs)
        with open(self.out / "layout.txt", "a", encoding="utf-8") as fh:
            fh.write(f"## {name}: {len(probs)} problem{'s' if len(probs) != 1 else ''}\n")
            for p in probs:
                fh.write("  " + p + "\n")
        if probs:
            print(f"layout {name}: {len(probs)} problem(s)", flush=True)

    def maybe_start(self):
        ready = self.b.save is not None or (self.script == "picker" and self.b._picker.get("state") == "ready") or \
            (self.script in ("beapro", "bapclicks", "editclicks") and self.beapro.loaded) or \
            (self.script in ("rosters", "rosterclicks", "squads", "heads", "guideheads", "teamedit") and self.win.property("mode") == "rosters") or \
            (self.script in ("presets", "report", "jerseys", "unlock", "files", "scorebug", "ownbug", "placebug", "clubbug", "guidebug", "guidejersey", "design") and self.win.property("mode") == "mods") or \
            (self.script == "music" and self.win.property("mode") == "music")
        if self.started or self.b._get_loading()["on"] or not ready:
            return
        self.started = True
        self._first_sel = self.b._picker.get("sel", "")
        if self._late:
            self.steps = self._late()
        QTimer.singleShot(self.delay, self.step)

    def _songs_due(self) -> bool:
        """The music walk looks at a folder it has just chosen, or at the settings file after UNDO: its songs are counted and the file is written by
        now, or ten looks were not enough."""
        name = self.steps[self.i][0] if self.i < len(self.steps) else ""
        if name == "line-folder":
            due = not self.music._lines.get("goal-home", {}).get("own_songs")
        elif name == ".x":
            due = '"menu"' in (self.music.folder / "config.json").read_text(encoding="utf-8")
        else:
            return False
        self._looks = {name: getattr(self, "_looks", {}).get(name, 0) + 1}
        return due and self._looks[name] <= 10

    def step(self):
        if self.b._busy or self.b._get_loading()["on"] or self.b._picker.get("state") == "loading" or self.beapro._busy or \
                (self.script == "editclicks" and self.pro_edit.info["save"]["state"] == "working") or \
                getattr(getattr(self, "expansion", None), "_state", "") == "loading" or \
                getattr(getattr(self, "rules", None), "_state", "") == "working" or \
                getattr(getattr(self, "league", None), "_state", "") == "loading" or \
                (self.script == "music" and self.music._view.get("reading") is not None) or \
                (self.script == "music" and self._songs_due()) or \
                (self.script == "files" and self.files._busy) or (self.script in ("design", "guidejersey") and bool(self.maker.busy() or self.scorebug._busy or self.unlock._saving)) or (self.script in ("heads", "guidebug", "guideheads", "teamedit") and bool(self.heads._busy or self.heads._import["busy"] or self.scorebug._busy or self.rosters._saving)) or (self.script in ("scorebug", "ownbug", "placebug", "clubbug") and (self.scorebug._busy or self.presets._state == "checking")) or \
                (self.script == "presets" and (self.presets._state == "checking" or self.presets._import["state"] == "reading" or self.tuning._state == "reading")):
            self._waited = True
            QTimer.singleShot(500, self.step)
            return
        if getattr(self, "_waited", False):                  # let the page settle after a load before checking it
            self._waited = False
            QTimer.singleShot(self.delay, self.step)
            return
        shown = self.i > 0 and self._in_part(self.i - 1)
        if shown:
            name = self.steps[self.i - 1][0]
            img = self.win.grabWindow()                      # also arranges the page, which the layout check needs
            if self.check_layout:
                self._check(name)
        if shown and not name.startswith("."):
            path = self.out / f"{self.i:02d}-{name}.png"
            img.save(str(path))
            scr = self.win.screen()
            print(f"shot {path} {img.width()}x{img.height()} dpr={self.win.devicePixelRatio():.2f} "
                  f"window={self.win.width()}x{self.win.height()} screen={scr.name() if scr else '?'} "
                  f"{scr.geometry().width() if scr else 0}x{scr.geometry().height() if scr else 0} "
                  f"platform={self.app.platformName()}", flush=True)
        if self.i >= len(self.steps) or (shown and not self._in_part(self.i)):
            if self.check_layout:
                print(f"layout check: {self.problems} problem(s) in {len(self.steps)} states "
                      f"(window {self.win.width()}x{self.win.height()}) -> {self.out / 'layout.txt'}", flush=True)
            QTimer.singleShot(200, self.app.quit)
            return
        try:
            self.steps[self.i][1]()
        except Exception:                                        # noqa: BLE001
            import traceback
            msg = f"STEP {self.steps[self.i][0]} FAILED: " + traceback.format_exc()
            print(msg, file=sys.stderr, flush=True)
            with open(self.out / "steps-failed.txt", "a", encoding="utf-8") as fh:
                fh.write(msg + "\n")
        self.i += 1
        nxt = self.steps[self.i - 1][0]
        QTimer.singleShot(30 if not self._in_part(self.i - 1) else 120 if self.script == "design" and nxt.startswith(".") else 250 if nxt.startswith(".") else self.delay, self.step)
