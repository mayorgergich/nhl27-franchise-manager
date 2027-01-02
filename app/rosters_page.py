"""Roster Manager backend (WRITES new RosterCustom slots, never overwrites one).

The ROSTERS side of the app: the library (the default roster from the player's own game, read-only; the custom rosters of
the save folder; downloaded ones, which are encrypted and only listed), which roster the game loads at every boot, one
open roster with pending edits (ratings with overall recalculated, potential, team moves, new players, single fields), and
"save as a new custom roster" under a name of the player's choosing (nhl27core.rosters.save_new has the safety rules and
the module the format notes). Registered in QML as the singleton `Rosters` (module Nhl27)."""
from __future__ import annotations

import re
import time
from collections import Counter
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot

from nhl27core import chemistry as CH
from nhl27core import gamedata
from nhl27core import media as MD
from nhl27core import potential as PT
from nhl27core import projection as PJ
from nhl27core import rostergrowth as RG
from nhl27core import ratings as R
from nhl27core import rostermoves as RM
from nhl27core import rostercsv as RC
from nhl27core import rosters as RS
from nhl27core import store

GROUPS = ("ALL", "F", "D", "G")
SORTS = ("ovr", "name", "team", "tier")
MAX_ROWS = 600                           # list rows shown (search narrows it)
BASE_KEY = "base"
ART, HAS = "cPbu.rnOl", "cPbu.LcvS"      # which portrait a player has, and that he has one


class RosterManagerBoard(QObject):
    changed = Signal()
    cardChanged = Signal()
    CSV_ORDERS = ["LEAGUE AND TEAM", "NAME A TO Z"]
    CHANGES_MAX = 300                        # pending edits the SAVE page lists
    saved = Signal()                         # a roster was written
    imported = Signal()                      # a CSV import added edits: the SAVE page shows them

    def __init__(self, backend):
        super().__init__()
        self.b = backend
        self._r: RS.Roster | None = None
        self._key = ""
        self._edits: dict[int, dict] = {}
        self._ops: list[dict] = []           # team moves and new players, in order
        self._cells: dict[tuple, object] = {}        # values of teams, arenas and gear (app.teams_page): {(table, row, field): value}
        self._teams: list[dict] = []         # NHL + AHL teams of the open roster (rostermoves.teams)
        self._tab = "ratings"                # card: ratings | team | new
        self._dst = -1                       # TEAM tab: destination team number
        self._swap = None                    # TEAM tab: swap partner pid (None = a spare / call-up takes the place)
        self._nations: list[dict] = []       # the national teams of the open roster (rostermoves.national_teams)
        self._nat, self._nat_out = -1, None  # TEAM tab: the national team to join, and in whose place (None = as a spare)
        self._places = None                  # who is where, with the pending edits of national teams (_where)
        self._base = None                    # (roster, the same without pending edits)
        self._new = {"first": "", "last": "", "team": None, "clearXf": False}
        self._op_msg = ""
        self._op_ok = True
        self._search = ""
        self._league = "ALL LEAGUES"
        self._ffilter = ""                   # ALL FIELDS tab: search text
        self._team = "ALL TEAMS"
        self._group = "ALL"
        self._sort = "ovr"
        self._sel = -1
        self._name = ""
        self._msg = ""
        self._msg_ok = True
        self._csv = {"msg": "", "ok": True, "notes": [], "exported": False, "league": "ALL LEAGUES", "order": self.CSV_ORDERS[0], "busy": False}
        self._lib: list[dict] = []
        self._active: dict = {}
        self._error = ""
        self._rows_cache = None
        self._view = "org"                   # list panel: org (an NHL team picked) | list
        self._ovr_msg = ""                   # card: the overall edit's 'can't reach' note
        self._gt: dict[int, int] = {}        # card: next-season targets the player set (pid -> overall)
        self._org_cache = None
        self.team_changes = list             # app.teams_page: what `_cells` says, for the SAVE page
        self._seen: dict[str, tuple] = {}    # slot -> (its files' stamp, content hash, a roster that opens)
        self._stamp = None                   # of the open roster when it was opened
        self._blocked = None
        self._saving = False
        backend.headerChanged.connect(self._on_lock)

    def _on_lock(self):
        if self._r and self.b._lock.blocked != self._blocked:           # the game was started or closed
            self._blocked = self.b._lock.blocked
            self.changed.emit()

    # ------------------------------------------------------------------ library
    def _home(self):
        return self.b.home

    def _dir(self):
        return self.b.save_dir

    def _look(self, s, mine) -> tuple[bool, bool]:
        """(opens, still what the manager wrote) of a slot; its content is read only when its files changed."""
        stamp, path = (s["mtime"], s["size"]), self._dir() / s["slot"]
        if self._seen.get(s["slot"], ("",))[0] != stamp:
            self._seen[s["slot"]] = (stamp, None, RS.opens(path))
        _, h, opens = self._seen[s["slot"]]
        if mine and opens and h is None:
            try:
                h = RS.db_hash(path)
            except (OSError, ValueError):
                h = ""
            self._seen[s["slot"]] = (stamp, h, opens)
        return opens, bool(mine) and h == mine.get("hash")

    def read_library(self) -> list[dict]:
        """The rosters there are: the default one, then those of the save folder."""
        lib = []
        if RS.has_default():
            lib.append({"key": BASE_KEY, "slot": "", "title": "DEFAULT ROSTER", "path": str(gamedata.default_roster()), "game": "",
                        "when": "FROM YOUR COPY OF THE GAME", "base": True, "locked": False, "stamp": None})
        names = RS.manager_names(self._home().root)
        for s in store.list_slots(self._dir()):
            if s["group"] not in ("roster", "online-roster"):
                continue
            custom = s["group"] == "roster"
            mine = names.get(s["slot"]) if custom else None
            opens, same = self._look(s, mine)
            title = mine["name"] if mine and same else (s["title"] or s["slot"])      # changed since: the slot may hold another roster
            lib.append({"key": s["slot"], "slot": s["slot"], "title": title.upper(), "path": str(self._dir() / s["slot"]),
                        "game": RS.game_label(s["slot"]).upper() if custom else "", "base": False, "locked": not opens,
                        "online": not custom, "stamp": (s["mtime"], s["size"]),
                        "before": RS.before_over(self._home().root, s["slot"]) if same else "",      # what SAVE OVER replaced
                        "when": time.strftime("SAVED %b %d %H:%M", time.localtime(s["mtime"])).upper()})
        return lib

    @Slot()
    def refresh(self):
        self._lib = lib = self.read_library()
        self._active = RS.active_roster(self._dir())
        cur = next((x for x in lib if x["key"] == self._key), None)
        if self._r and not self.pending() and (cur is None or cur["stamp"] != self._stamp):
            self._r = None                                    # deleted, or saved again in the game
        if not self._r:
            can = [x["key"] for x in lib if not x["locked"]]
            want = next((k for k in (self._key, self._active.get("name")) if k in can), can[0] if can else None)
            if want:
                self._open(want)
                return
        self.changed.emit()
        self.cardChanged.emit()

    @Slot(str)
    def openRoster(self, key):
        if key == self._key and self._r:
            return
        if self.pending():
            n = self._get_info()["editedPlayers"]
            self.b.toast.emit(f"save or discard your {n} edited player{'s' if n != 1 else ''} first" if n else "save or discard your edited teams first", "error")
            return
        self._open(key)

    def _open(self, key):
        e = next((x for x in self._lib if x["key"] == key and not x["locked"]), None)
        if e is None:
            return
        try:
            self._r = RS.Roster(Path(e["path"]))
            self._stamp = e["stamp"]
            self._key = key
            self._edits = {}
            self._ops = []
            self._cells = {}
            self._teams = RM.movable_teams(self._r.sd.dec)     # every real club (316), not only NHL / AHL
            self._nations = sorted(RM.national_teams(self._r.sd.dec), key=lambda x: x["fullName"])
            self._places, self._nat, self._nat_out = None, -1, None
            self._op_msg = ""
            self._sel = -1
            self._rows_cache = None
            self._org_cache = None
            self._gt = {}
            self._error = ""
            self._name = ""
            self._csv.update(msg="", notes=[], exported=False)
            self._msg = ""
            rows = self._rows()
            self._sel = rows[0]["pid"] if rows else -1
        except (OSError, ValueError, KeyError) as ex:
            self._r, self._key, self._error = None, "", f"{e['title']}: {ex}"
        self.changed.emit()
        self.cardChanged.emit()

    # ------------------------------------------------------------------ helpers
    def _player(self, pid):
        return self._r.by_pid.get(pid) if self._r else None

    def _type(self, p) -> int:
        return self._edits.get(p.pid, {}).get(f"{self._r.table(p).name}.sFgQ", p.ptype)

    def _posn(self, p) -> str:
        return RS.POS.get(self._edits.get(p.pid, {}).get(f"cPbu.{RS.code_of('cPbu', 'position')}"), p.pos)

    def _ratings(self, p) -> dict:
        return {**self._r.ratings(p), **{k: v for k, v in self._edits.get(p.pid, {}).items() if k not in (RS.TIER, RS.CONF)}}

    def _ovr(self, p) -> int:
        ed = self._edits.get(p.pid)
        if not ed or not any(k not in (RS.TIER, RS.CONF) for k in ed):
            return self._r.overall(p)
        return R.compute(p.kind, self._type(p), self._ratings(p))["FLFh"]

    def _pot(self, p):
        base = self._r.potential(p)
        if base is None:
            return None
        ed = self._edits.get(p.pid, {})
        return ed.get(RS.TIER, base[0]), ed.get(RS.CONF, base[1])

    def _pot_view(self, p) -> dict:
        """The stored potential in the game's words, confidence first ('MED TOP 9 F', as Edit Players shows it), whether
        those names were seen on the game's screens, and for 26+ what a new franchise shows instead
        (nhl27core.potential.roster_view: band of his overall, EXACT from 27; 'potFr' only when it differs, with
        'MAY DROP' from 30 and 'BAND EDGE' where the two candidate band tables disagree)."""
        pot = self._pot(p)
        if pot is None:
            return {"pot": "–", "potSeen": True, "potFr": "", "potFrNote": ""}
        t, c = pot
        stored = f"{RS.conf_label(c)} {RS.tier_label(t, p.group)}"
        v = PT.roster_view(self._r.age(p), self._ovr(p), t - 1, c - 1, p.group)
        differs = v["byBand"] and v["text"] != stored
        note = " · ".join(x for x, on in (("MAY DROP", v["mayDrop"]), ("BAND EDGE", v["unsure"])) if on)
        return {"pot": stored, "potSeen": RS.tier_seen(t, p.group) and RS.conf_seen(c),
                "potFr": v["text"] if differs else "", "potFrNote": note if differs else ""}

    def _rows(self) -> list[dict]:
        if not self._r:
            return []
        if self._rows_cache is not None:
            return self._rows_cache
        q = self._search.casefold().strip()
        out, where, picked = [], self._where()["of"], {x for o in self._ops for x in (o.get("pid"), o.get("out")) if o["op"] in ("join", "leave")}
        for p in self._r.players:
            if self._group != "ALL" and p.group != self._group:
                continue
            if (self._league != "ALL LEAGUES" or self._team != "ALL TEAMS") and not any(
                    self._league in ("ALL LEAGUES", lg) and self._team in ("ALL TEAMS", tm) for lg, tm in where[p.pid]):
                continue
            if q and q not in p.name.casefold() and q not in p.team.casefold():
                continue
            if p.first.startswith("SDB_CLASS"):                # create-a-player class templates, not players
                continue
            pot = self._pot(p)
            mv = self._move_of(p.pid)
            out.append({"pid": p.pid, "name": p.name.strip().upper(),
                        "team": ("→ " + self._team_name(mv["dst"])) if mv else p.team.upper(), "league": p.league,
                        "pos": self._posn(p), "ovr": self._ovr(p), "tier": pot[0] if pot else 99,
                        "edited": p.pid in self._edits or bool(mv) or p.pid in picked,
                        "type": R.type_name(p.kind, self._type(p)).upper(), **self._pot_view(p)})
        key = {"ovr": lambda r: (-r["ovr"], r["name"]), "name": lambda r: r["name"],
               "team": lambda r: (r["team"] == "", r["team"], -r["ovr"]), "tier": lambda r: (r["tier"], -r["ovr"])}
        out.sort(key=key[self._sort])
        self._rows_cache = out
        return out

    def _where(self) -> dict:
        """Every team a player is on, not only the club: {"of": {pid: {(league, team)}}, "teams": {league: its teams}, "count":
        {league: players}}, in capitals, with the pending changes of national teams. The roster itself is read once."""
        if self._places is not None:
            return self._places
        world = RS._world()["teams"]

        def places(p, national):
            """The club as the list has it, then the teams of sheets; the national ones as given."""
            own = (p.extra.get("leagueName", "").upper(), p.team.upper())
            on = [t for t in self._r.teams_of(p) if t not in nations and t not in RM.ALLSTAR] + list(national)
            return ({own} if self._nation(own[1]) is None else set()) | {
                (w["leagueName"].upper(), w["name"].upper()) for t in on if (w := world.get(str(t))) and w.get("category") not in ("custom", "special")}
        nations = {x["row"] for x in self._nations}
        if self._base is None or self._base[0] is not self._r:
            of = {p.pid: places(p, self._r.teams_of(p) & nations) for p in self._r.players}
            shown = [of[p.pid] for p in self._r.players if not p.first.startswith("SDB_CLASS")]
            teams = {}
            for lg, tm in {x for on in shown for x in on if x[1]}:
                teams.setdefault(lg, set()).add(tm)
            self._base = self._r, {"of": of, "teams": teams, "count": Counter(lg for on in shown for lg in {lg for lg, _ in on} if lg)}
        b = self._base[1]
        touched = {x for o in self._ops if o["op"] in ("join", "leave") for x in (o["pid"], o.get("out")) if x is not None}
        if touched:
            b = {"of": dict(b["of"]), "teams": {k: set(v) for k, v in b["teams"].items()}, "count": Counter(b["count"])}
            for pid in touched:
                new = places(self._player(pid), self._squads_of(pid))
                b["count"].subtract({lg for lg, _ in b["of"][pid] if lg})
                b["count"].update({lg for lg, _ in new if lg})
                b["of"][pid] = new
                for lg, tm in new:
                    b["teams"].setdefault(lg, set()).add(tm)
        self._places = b
        return b

    def _nation(self, name):
        """The national team of this name (or number), or None."""
        return next((x for x in self._nations if name in (x["row"], x["fullName"].upper())), None)

    def _squads_of(self, pid) -> list[int]:
        on = {x["row"] for x in self._nations} & self._r.teams_of(self._player(pid))
        for o in self._ops:
            if o["op"] == "join":
                on = on | {o["dst"]} if o["pid"] == pid else on - {o["dst"]} if o["out"] == pid else on
            elif o["op"] == "leave" and o["pid"] == pid:
                on = on - {o["src"]}
        return sorted(on)

    def _team_name(self, row) -> str:
        if row is None:
            return "FREE AGENT"
        return next((x["fullName"].upper() for x in (*self._teams, *self._nations) if x["row"] == row), f"TEAM {row}")

    def _team_label(self, x) -> str:
        lg = x["league"] if x["league"] in ("NHL", "AHL") else x["leagueName"].upper()
        return f"{x['fullName'].upper()} · {lg}"

    def _primary(self, pid):
        p = self._player(pid)
        return next((m["team"] for m in self._r.memberships(p) if m["primary"]), None) if p else None

    def _move_of(self, pid):
        return next((o for o in self._ops if o["op"] == "move" and o["pid"] == pid), None)

    def portrait(self, p) -> tuple[int, int]:
        """(number, shown 0/1) of the player's portrait in the opened roster, without the pending edits."""
        t, row = self._r.db.table("cPbu"), self._r._bio_row(p.pid)
        if row is None or ART[5:] not in t.f or HAS[5:] not in t.f:
            return 0, 0
        return t.get(row, ART[5:]), t.get(row, HAS[5:])

    def set_portrait(self, pid, art, has):
        """A pending edit: this portrait for the player."""
        self.set_portraits({pid: (art, has)})

    def set_portraits(self, them):
        for pid, want in them.items():
            ed = self._edits.setdefault(pid, {})
            for key, v, old in zip((ART, HAS), want, self.portrait(self._player(pid))):
                ed.pop(key, None)
                if v != old:
                    ed[key] = v
            if not ed:
                self._edits.pop(pid, None)
        self._msg = ""
        self._dirty()

    def _try_ops(self, ops) -> str:
        """'' when the edits + these operations build a consistent roster, else the reason."""
        try:
            self._r.build_db(self._edits, [dict(o) for o in ops])
            return ""
        except (ValueError, KeyError) as e:
            return str(e)

    def pending(self) -> bool:
        return bool(self._edits or self._ops or self._cells)

    def _dirty(self):
        self._rows_cache = self._places = None
        self._org_cache = None
        self.changed.emit()
        self.cardChanged.emit()

    # ------------------------------------------------------------------ properties
    def _get_info(self):
        a = self._active
        r = self._r
        lock = self.b._lock                                   # polled by the backend; save() looks again itself
        nxt = RS.next_free(self._dir())
        n_fields = sum(len(v) for v in self._edits.values()) + len(self._ops)
        teams = self.team_changes()
        cur = next((x for x in self._lib if x["key"] == self._key), None)
        # creating a franchise asks Default or Custom; Custom copies the active custom roster
        mine = next((x for x in self._lib if x["slot"] and x["slot"] == a.get("name")), None)
        if a.get("ok") and a.get("type") == "Custom" and a.get("name"):
            label = RS.game_label(a["name"]).upper()
            act = label + ("" if mine is None or mine["title"] == label else f" · {mine['title']}")
            act_warn = f"NEW FRANCHISE → CUSTOM = {label}" if mine else "NOT IN THE SAVE FOLDER"
        elif a.get("ok") and a.get("name"):
            act, act_warn = "DOWNLOADED ROSTER", (mine["title"] if mine else a["name"])
        elif a.get("ok"):
            act, act_warn = "DEFAULT ROSTER", "NO CUSTOM ROSTER ACTIVE"
        else:
            act, act_warn = "NOT KNOWN", "THE GAME HAS NOT SAVED A PROFILE HERE YET"
        return {
            "ready": r is not None, "error": self._error, "key": self._key,
            "title": cur["title"] if cur else "", "isBase": bool(cur and cur["base"]),
            "players": sum(not p.first.startswith("SDB_CLASS") for p in r.players) if r else 0, "shown": min(len(self._rows()), MAX_ROWS), "matches": len(self._rows()),
            "active": act, "activeWarn": act_warn, "activeSlot": a.get("name", ""),
            "baseMissing": not RS.has_default(),
            "search": self._search, "team": self._team, "group": self._group, "sort": self._sort,
            "teams": ["ALL TEAMS"] + sorted({t for lg, ts in self._where()["teams"].items() if self._league in ("ALL LEAGUES", lg) for t in ts}) if r else ["ALL TEAMS"],
            "league": self._league, "fieldFilter": self._ffilter,
            "leagues": self._leagues(),
            "editedPlayers": len(set(self._edits) | {o["pid"] for o in self._ops if o["op"] != "create"})
                             + sum(1 for o in self._ops if o["op"] == "create"), "editedFields": n_fields,
            "editedTeams": len(teams), "pending": self.pending(),
            "tab": self._tab, "opMsg": self._op_msg, "opOk": self._op_ok,
            "orgAvail": self._org_team() is not None, "view": self._view,
            "locked": lock.blocked, "lockText": lock.text.upper() if lock.blocked else "",
            "target": nxt[0] if nxt else "", "targetGame": nxt[1].upper() if nxt else "",
            "defaultName": nxt[1] if nxt else "", "name": self._name, "game": cur["game"] if cur else "",
            "canSave": bool(r and self.pending() and nxt and not lock.blocked and not self._saving),
            # over itself: a custom roster of this folder, as the game calls it ("" for the default and for downloads)
            "over": cur["game"] if cur else "", "overName": self._name.strip().upper() or (cur["title"] if cur else ""),
            "canOver": bool(r and self.pending() and cur and cur["game"] and not lock.blocked and not self._saving),
            "canUndo": bool(r and not self.pending() and cur and cur.get("before") and not lock.blocked and not self._saving),
            "msg": self._msg, "msgOk": self._msg_ok, "saveDir": str(self._dir()),
        }

    info = Property("QVariantMap", _get_info, notify=changed)

    def _leagues(self) -> list[str]:
        return ["ALL LEAGUES", *sorted(self._where()["count"] if self._r else ())]

    def _league_counts(self) -> list[dict]:
        """The open roster's leagues, NHL and AHL first, then the biggest."""
        n = self._where()["count"] if self._r else {}
        first = {"NHL": 0, "AHL": 1}
        return [{"name": k, "count": v} for k, v in sorted(n.items(), key=lambda kv: (first.get(kv[0], 2), -kv[1], kv[0]))]

    leagues = Property("QVariantList", _league_counts, notify=changed)

    @Slot(str)
    def showLeague(self, name):
        """All players of a league, whatever was looked for before."""
        self._search, self._group, self._league, self._team = "", "ALL", name, "ALL TEAMS"
        self._rows_cache = None
        self.changed.emit()

    def _get_library(self):
        a = self._active.get("name", "")
        return [{**{k: v for k, v in x.items() if k != "stamp"}, "active": bool(a) and x["slot"] == a,
                 "open": x["key"] == self._key} for x in self._lib]

    library = Property("QVariantList", _get_library, notify=changed)

    def _get_rows(self):
        return [{**r, "sel": r["pid"] == self._sel, "logo": MD.club_logo(r["team"].removeprefix("→ "))} for r in self._rows()[:MAX_ROWS]]

    rows = Property("QVariantList", _get_rows, notify=changed)

    def _get_card(self):
        p = self._player(self._sel)
        if p is None:
            return {}
        r = self._r
        base = r.ratings(p)
        cur = self._ratings(p)
        calc = R.compute(p.kind, self._type(p), cur)
        pot0 = r.potential(p)
        pot = self._pot(p)
        groups = []
        for cat, codes in R.CARD[p.kind]:
            groups.append({"label": R.label(p.kind, cat).upper(), "value": calc[cat],
                           "rows": [{"code": c, "label": R.label(p.kind, c).upper(), "value": cur[c],
                                     "d": cur[c] - base[c]} for c in codes]})
        g = p.group
        sh = PT.shown(r.age(p))
        ok = self._overall_ok(p)
        lev = R.levers(p.kind, self._type(p), cur) if ok and (R.type_exact(p.kind, self._type(p)) or self._type(p) in R.PARAMS) else []
        ed = self._edits.get(p.pid, {})
        art, has = (ed.get(k, v) for k, v in zip((ART, HAS), self.portrait(p)))
        return {
            "face": MD.face(art) if has else "",
            "pid": p.pid, "name": p.name.strip().upper(), "team": (p.team or "NO TEAM").upper(), "pos": self._posn(p),
            "age": r.age(p) if r.age(p) is not None else "", "ovrOk": ok, "ovrMsg": self._ovr_msg,
            "levers": [{"label": R.label(p.kind, k).upper(), "gain": f"+{v:.2f}"} for k, v in lev],
            "tierShown": sh["tier"], "confShown": sh["acc"], **{k: v for k, v in self._pot_view(p).items()},
            "growth": self._growth_view(p),
            "type": R.type_name(p.kind, self._type(p)).upper(), "kind": p.kind,
            "ovr": calc["FLFh"], "ovr0": r.overall(p), "groups": groups,
            "hasPot": pot is not None,
            "tier": pot[0] if pot else 0, "tier0": pot0[0] if pot0 else 0,
            "conf": pot[1] if pot else 0, "conf0": pot0[1] if pot0 else 0,
            "tierLabel": RS.tier_label(pot[0], g) if pot else "", "confLabel": RS.conf_label(pot[1]) if pot else "",
            "tierText": self._tier_opt(pot[0], g) if pot else "", "confText": self._conf_opt(pot[1]) if pot else "",
            "tierText0": self._tier_opt(pot0[0], g) if pot0 else "", "confText0": self._conf_opt(pot0[1]) if pot0 else "",
            "tiers": [self._tier_opt(t, g) for t in RS.TIERS],
            "confs": [self._conf_opt(c) for c in RS.CONFS],
            "edited": p.pid in self._edits,
            "teamsLine": self._teams_line(p),
            "fields": self._field_rows(p) if self._tab == "fields" else [],
            "nowTeam": (p.team or "NO TEAM").upper(), "canMove": self._can_move(p), "moved": self._move_of(p.pid) is not None,
            "moveText": self._move_text(self._move_of(p.pid)) if self._move_of(p.pid) else "",
            "teamOpts": [self._team_label(x) for x in self._teams if x["name"].upper() != (p.team or "").upper()],
            "dst": self._team_label(next(x for x in self._teams if x["row"] == self._dst)) if self._dst >= 0 else "",
            "newXf": "  ·  ".join(f"{CH.XF_NAMES.get(x, f'X-FACTOR {x}')} (TIER {tier})" for x, tier in RS.xfactors(self._r, p))
                     or "NONE", "clearXf": self._new["clearXf"],
            "swapOpts": self._swap_opts(p), "swap": self._swap_label(),
            **self._squad_card(p),
            "newFirst": self._new["first"], "newLast": self._new["last"],
            "newTeam": self._team_name(self._new["team"]) if self._new["team"] is not None else "FREE AGENT",
            "newTeamOpts": ["FREE AGENT"] + [self._team_label(x) for x in self._teams],
        }

    card = Property("QVariantMap", _get_card, notify=cardChanged)

    # potential choices in the game's words: the tier names are unique per group; the game shows one word for
    # confidence 2-4 (MED) and 5-6 (LOW), so the step within it is added. * = name not yet seen on a player in-game
    @staticmethod
    def _tier_opt(t, g):
        return RS.tier_label(t, g) + ("" if RS.tier_seen(t, g) else " *")

    @staticmethod
    def _conf_opt(c):
        word = RS.conf_label(c)
        same = [x for x in RS.CONFS if RS.conf_label(x) == word]
        return word + (f" {same.index(c) + 1}/{len(same)}" if len(same) > 1 else "")

    def _overall_ok(self, p) -> bool:
        """An overall can be solved into ratings (projection.solve_target) for goalies and the skater types whose
        formula is known."""
        return p.kind == "goalie" or self._type(p) in R.PARAMS

    # ------------------------------------------------------------------ next season (rolled at franchise creation)
    def _curve(self, p) -> int:
        v = self._edits.get(p.pid, {}).get(f"{self._r.table(p).name}.EsZw")
        return self._r.curve(p) if v is None else v

    def _growth_state(self, p):
        pot = self._pot(p)
        if pot is None:
            return None
        rnd, yr = self._r.draft(p)
        return {"age": self._r.age(p), "ovr": self._ovr(p), "tier": pot[0] - 1, "conf": pot[1] - 1,
                "curve": self._curve(p), "pool": RG.is_pool(rnd, yr)}

    def _growth_change(self, p, st, x) -> str:
        _, _, _, t, c, v = x
        parts = []
        if t != st["tier"]:
            parts.append(f"POT. {RS.tier_label(t + 1, p.group)}")
        if c != st["conf"]:
            parts.append(f"CONF. {self._conf_opt(c + 1)}")
        if v != st["curve"]:
            parts.append(f"CURVE {RG.CURVES[v]}")
        return " · ".join(parts) or "NO CHANGE"

    def _growth_view(self, p) -> dict:
        """Next season's overall as a new franchise rolls it (nhl27core.rostergrowth): the odds now, and for a target
        the player sets the cheapest hidden change (curve, confidence inside the shown word) and the cheapest shown one
        (HIGH / tier), each with its chance. The write stays locked until the in-game proof (RG.PROVEN)."""
        st = self._growth_state(p)
        if st is None:
            return {"ok": False, "why": "NO POTENTIAL FIELDS"}
        curve_ok = 0 <= st["curve"] <= 4
        why = RG.why_not(st["age"], st["pool"]) or ("" if curve_ok else "NO CURVE: THE GAME ROLLS ONE")
        base = {"curve": RG.CURVES[st["curve"]] if curve_ok else "ROLLED", "locked": not RG.PROVEN,
                "lockText": "Shown only: writing it has not been tried in the game yet."}
        if why:
            fixed = None
            if st["pool"] and st["age"] is not None and 17 <= st["age"] < 27:
                fixed = RG.summary(RG.odds(st["age"], st["ovr"], st["tier"], st["conf"], max(0, st["curve"]),
                                           True))["likely"]
            return {**base, "ok": False, "why": why + (f" · {fixed}" if fixed is not None else "")}
        now = RG.summary(RG.odds(st["age"], st["ovr"], st["tier"], st["conf"], st["curve"]))
        tgt = self._gt.get(p.pid)
        out = {**base, "ok": True, "why": "", "now": now, "target": now["likely"] if tgt is None else tgt,
               "explicit": tgt is not None, "picks": [], "reach": True,
               "cap": RG.YEAR_CAP.get(st["age"], 0)}
        if tgt is not None and tgt != now["likely"]:
            sol = RG.solve(st["age"], st["ovr"], st["tier"], st["conf"], st["curve"], tgt)
            out["reach"] = bool(sol)
            for i, x in enumerate(sol):
                if (x[0] <= 1 and not out["picks"]) or (x[0] >= 2 and all(q["cost"] < 2 for q in out["picks"])):
                    out["picks"].append({"i": i, "cost": x[0], "p": x[1], "text": self._growth_change(p, st, x),
                                         "shown": x[0] >= 2})
                if len(out["picks"]) == 2:
                    break
        return out

    # ------------------------------------------------------------------ organisation panel (an NHL team picked)
    def _org_team(self):
        if not self._r or self._team == "ALL TEAMS":
            return None
        return next((int(k) for k, v in RS._world()["teams"].items()
                     if v["leagueName"] == "NHL" and v["category"] == "pro" and v["name"].upper() == self._team), None)

    @staticmethod
    def _short(league: str) -> str:
        return league.split(" (")[0].upper()

    def _get_org(self):
        o = self._org_team()
        if o is None:
            return {"ready": False}
        if self._org_cache is None or self._org_cache[0] != (self._key, o):
            try:
                self._org_cache = ((self._key, o), self._r.organization(o))
            except ValueError:
                return {"ready": False}
        d = self._org_cache[1]

        def ent(e):
            p = self._player(e["pid"])
            mv = self._move_of(e["pid"])
            return {"pid": e["pid"], "pos": e["pos"], "group": e["group"], "name": e["name"].strip().upper(),
                    "ovr": self._ovr(p), "age": e["age"] if e["age"] is not None else "", "signed": e["signed"],
                    "sel": e["pid"] == self._sel, "edited": e["pid"] in self._edits or bool(mv),
                    "moved": self._team_name(mv["dst"]) if mv else "", "pot": self._pot_view(p)["pot"],
                    "club": e["club"].upper(), "league": self._short(e["league"])}

        cols = []
        for key, title in (("nhl", d["name"]), ("ahl", d["ahlName"] or "AHL"), ("rights", "RIGHTS ELSEWHERE")):
            pl = [ent(e) for e in d[key]]
            cols.append({"key": key, "title": title.upper(), "n": len(pl), "players": pl, "logo": MD.club_logo(title),
                         "counts": {g: sum(1 for e in pl if e["group"] == g) for g in "FDG"}})
        return {"ready": True, "name": d["name"].upper(), "abbr": d["abbr"], "contracts": d["contracts"],
                "max": d["max"], "cols": cols}

    org = Property("QVariantMap", _get_org, notify=changed)

    def _teams_line(self, p) -> str:
        ms = [m for m in self._r.memberships(p) if m["category"] != "custom"]          # not the game's filler teams
        if not ms:
            return "NONE"
        return "  ·  ".join(m["name"].upper() + (" (PRIMARY)" if m["primary"] else "") for m in ms)

    def _field_rows(self, p) -> list[dict]:
        q = self._ffilter.casefold().strip()
        ed = self._edits.get(p.pid, {})
        out = []
        for f in self._r.field_rows(p):
            if q and q not in f["name"].casefold() and q not in f["code"].casefold():
                continue
            key = f"{f['table']}.{f['code']}"
            rating = f["table"] in ("yvSd", "yuHm") and (f["code"] in R.inputs(p.kind) or f["code"] in (RS.TIER, RS.CONF))
            cur = ed.get(f["code"] if rating else key)
            if rating and cur is not None and f["code"] in (RS.TIER, RS.CONF):
                cur = cur + RS._num(f["lo"])
            out.append({"key": key, "table": {"cPbu": "BIO", "yvSd": "RATINGS", "yuHm": "RATINGS"}.get(f["table"], "EQUIPMENT"),
                        "name": f["name"], "value": str(f["value"] if cur is None else cur), "edited": cur is not None,
                        "range": "TEXT" if f["type"] == "string" else f"{f['lo']} TO {f['hi']}",
                        "status": f["status"], "constant": f["constant"], "locked": f["locked"]})
        return out

    NO_SWAP = "NOBODY: A SPARE OR CALL-UP TAKES THE PLACE"

    def _can_move(self, p) -> bool:
        """Free agents and players on a national team only have no place a move could start from."""
        return RM.club(self._r.memberships(p)) is not None

    def _swap_cands(self, p):
        if self._dst < 0:
            return []
        name = self._team_name(self._dst)
        return sorted((q for q in self._r.players if q.team.upper() == name and q.group == p.group),
                      key=lambda q: -self._r.overall(q))

    def _swap_opts(self, p):
        return [self.NO_SWAP] + [f"{q.pos} · {q.name.upper()} · {self._r.overall(q)}" for q in self._swap_cands(p)]

    def _swap_label(self):
        q = self._player(self._swap) if self._swap is not None else None
        return f"{q.pos} · {q.name.upper()} · {self._r.overall(q)}" if q else self.NO_SWAP

    AS_SPARE = "NOBODY: AS A SPARE"

    def _squad_cands(self, p):
        """Who could make room for p on the chosen national team: everybody there who plays the same position."""
        if self._nat < 0:
            return []
        return sorted((q for q in self._r.players if q.group == p.group and q.pid != p.pid and self._nat in self._squads_of(q.pid)), key=lambda q: -self._r.overall(q))

    def _squad_label(self, q) -> str:
        return f"{q.pos} · {q.name.strip().upper()} · {self._r.overall(q)}"

    def _squad_card(self, p) -> dict:
        on, out = self._squads_of(p.pid), self._player(self._nat_out) if self._nat_out is not None else None
        new = {o["dst"] for o in self._ops if o["op"] == "join" and o["pid"] == p.pid}
        gone = [(t, n) for t, n in self._squads_gone(p.pid)]
        return {"squads": [{"row": t, "name": self._team_name(t), "state": "NEW" if t in new else "", "undo": t in new} for t in on]
                          + [{"row": t, "name": self._team_name(t), "state": why, "undo": True} for t, why in gone],
                "nat": self._team_label(self._nation(self._nat)) if self._nat >= 0 else "",
                "natOpts": [self._team_label(x) for x in self._nations if x["row"] not in on],
                "natOut": self._squad_label(out) if out else self.AS_SPARE,
                "natOutOpts": [self.AS_SPARE] + [self._squad_label(q) for q in self._squad_cands(p)]}

    def _squads_gone(self, pid) -> list[tuple]:
        """The national teams the pending edits take the player off: (team, how)."""
        on = self._squads_of(pid)
        return [(t, "REMOVED" if o["op"] == "leave" else f"REPLACED BY {self._player(o['pid']).name.strip().upper()}") for o in self._ops
                for t in [o["src"] if o["op"] == "leave" and o["pid"] == pid else o["dst"] if o["op"] == "join" and o["out"] == pid else None]
                if t is not None and t not in on]

    def _move_text(self, o) -> str:
        p = self._player(o["pid"])
        s = f"MOVE TO {self._team_name(o['dst'])}"
        if o.get("swap") is not None:
            q = self._player(o["swap"])
            s += f" · SWAP WITH {q.name.upper() if q else o['swap']}"
        return s

    def _get_changes(self):
        out = []
        shown = sorted(self._edits, key=lambda x: p.name.strip().upper() if (p := self._player(x)) else "")[:self.CHANGES_MAX]
        for pid, ch in ((x, self._edits[x]) for x in shown):
            p = self._player(pid)
            if p is None:
                continue
            base = {**self._r.ratings(p)}
            pot0 = self._r.potential(p) or (0, 0)
            parts, fields = [], None
            if ART in ch or HAS in ch:
                parts.append("PICTURE")
            for k, v in ch.items():
                if k in (ART, HAS):
                    continue
                if "." in k:
                    fields = fields or {f"{x['table']}.{x['code']}": x["value"] for x in self._r.field_rows(p)}
                    parts.append(RC.describe(self._r, p, k, fields.get(k, "?"), v))
                elif k == RS.TIER:
                    parts.append(f"POTENTIAL {RS.tier_label(pot0[0], p.group)} → {RS.tier_label(v, p.group)}")
                elif k == RS.CONF:
                    parts.append(f"CONFIDENCE {RS.conf_label(pot0[1])} → {RS.conf_label(v)}")
                else:
                    parts.append(f"{R.label(p.kind, k).upper()} {base[k]} → {v}")
            o0, o1 = self._r.overall(p), self._ovr(p)
            out.append({"pid": pid, "name": p.name.strip().upper(), "team": p.team.upper(), "logo": MD.club_logo(p.team),
                        "ovr": f"{o0} → {o1}" if o0 != o1 else str(o1), "text": " · ".join([x for x in parts if x][:40]) + (f" · AND {len(parts) - 40} MORE" if len(parts) > 40 else "")})
        for i, o in enumerate(self._ops[:self.CHANGES_MAX]):
            if o.get("fields") is not None:
                kind = self._player(o["template"]).kind
                typ = o["fields"].get(f"{'yvSd' if kind == 'skater' else 'yuHm'}.sFgQ", self._player(o["template"]).ptype)
                out.append({"pid": o["template"], "name": f"{o['first']} {o['last']}".upper(), "team": "NEW PLAYER", "ovr": str(o["ovr"]), "op": i,
                            "text": f"{o['pos']} · {R.type_name(kind, typ).upper()} · {self._team_name(o.get('team'))}"})
            elif o["op"] in ("join", "leave"):
                p, q = self._player(o["pid"]), self._player(o.get("out"))
                out.append({"pid": o["pid"], "name": p.name.strip().upper(), "team": p.team.upper(), "logo": MD.club_logo(p.team), "ovr": "", "op": i,
                            "text": f"OFF {self._team_name(o['src'])}" if o["op"] == "leave" else f"TO {self._team_name(o['dst'])}"
                                    + (f" · IN PLACE OF {q.name.strip().upper()}" if q else " · AS A SPARE")})
            elif o["op"] == "move":
                p = self._player(o["pid"])
                out.append({"pid": o["pid"], "name": p.name.strip().upper() if p else str(o["pid"]), "team": p.team.upper() if p else "", "logo": MD.club_logo(p.team) if p else "",
                            "ovr": "", "text": self._move_text(o), "op": i})
            else:
                tp = self._player(o["template"])
                out.append({"pid": o["template"], "name": f"{o['first']} {o['last']}".upper(), "team": "NEW PLAYER",
                            "ovr": str(self._r.overall(tp)) if tp else "", "op": i,
                            "text": f"COPY OF {tp.name.strip().upper() if tp else '?'} · "
                                    + self._team_name(o.get("team"))
                                    + (" · X-FACTORS CLEARED" if o.get("clearXf") else "")})
        out.sort(key=lambda x: (x.get("op", -1) >= 0, x["name"]))
        more = max(0, len(self._edits) - self.CHANGES_MAX) + max(0, len(self._ops) - self.CHANGES_MAX)
        return self.team_changes() + out + ([{"pid": -1, "name": f"AND {more} MORE", "team": "", "ovr": "", "text": ""}] if more else [])

    changes = Property("QVariantList", _get_changes, notify=changed)

    # ------------------------------------------------------------------ list slots
    @Slot(str)
    def setSearch(self, text):
        if text != self._search:
            self._search = text
            self._rows_cache = None
            self.changed.emit()

    @Slot(str)
    def setTeam(self, name):
        if name != self._team:
            self._team = name
            self._rows_cache = None
            self.changed.emit()

    @Slot(str)
    def setGroup(self, g):
        if g in GROUPS and g != self._group:
            self._group = g
            self._rows_cache = None
            self.changed.emit()

    @Slot(str)
    def sortBy(self, key):
        if key in SORTS and key != self._sort:
            self._sort = key
            self._rows_cache = None
            self.changed.emit()

    @Slot(int)
    def select(self, pid):
        if pid != self._sel:
            self._sel = pid
            self._ovr_msg = self._op_msg = ""
            self._dst, self._swap = -1, None
            self._nat, self._nat_out = -1, None
            self.changed.emit()
            self.cardChanged.emit()

    @Slot(str)
    def selectName(self, name):
        """Select the first player whose name contains `name` (layout scripts)."""
        p = next((p for p in (self._r.players if self._r else []) if name.casefold() in p.name.casefold()), None)
        if p:
            self.select(p.pid)

    # ------------------------------------------------------------------ edit slots
    def _set(self, code, value):
        p = self._player(self._sel)
        if p is None:
            return
        if code == RS.TIER or code == RS.CONF:
            pot0 = self._r.potential(p)
            if pot0 is None:
                return
            base = pot0[0] if code == RS.TIER else pot0[1]
        else:
            if code not in R.inputs(p.kind):
                return
            value = max(0, min(99, int(value)))
            base = self._r.ratings(p)[code]
        ed = self._edits.setdefault(p.pid, {})
        if value == base:
            ed.pop(code, None)
        else:
            ed[code] = value
        if not ed:
            self._edits.pop(p.pid, None)
        self._msg = ""
        self._dirty()

    @Slot(str, int)
    def setRating(self, code, value):
        self._set(code, value)

    @Slot(str, int)
    def bumpRating(self, code, d):
        p = self._player(self._sel)
        if p is not None and code in R.inputs(p.kind):
            self._set(code, self._ratings(p)[code] + d)

    @Slot(str)
    def revertRating(self, code):
        p = self._player(self._sel)
        if p is not None and code in R.inputs(p.kind):
            self._set(code, self._r.ratings(p)[code])

    @Slot(int)
    def setTier(self, t):
        if t in RS.TIERS:
            self._set(RS.TIER, t)

    @Slot(int)
    def setConf(self, c):
        if c in RS.CONFS:
            self._set(RS.CONF, c)

    @Slot(str)
    def setTierText(self, text):
        p = self._player(self._sel)
        t = next((t for t in RS.TIERS if p and self._tier_opt(t, p.group) == text), None)
        if t is not None:
            self._set(RS.TIER, t)

    @Slot(str)
    def setConfText(self, text):
        c = next((c for c in RS.CONFS if self._conf_opt(c) == text), None)
        if c is not None:
            self._set(RS.CONF, c)

    @Slot(int)
    def bumpOverall(self, d):
        p = self._player(self._sel)
        if p is not None:
            self._solve_overall(p, self._ovr(p) + int(d))

    @Slot(int)
    def setOverall(self, v):
        p = self._player(self._sel)
        if p is not None:
            self._solve_overall(p, int(v))

    def _solve_overall(self, p, target):
        """Set his overall: the ratings that move it most for his type are raised (lowered) with diminishing returns
        (projection.solve_target, the franchise card's growth solver), starting from his current ratings + edits."""
        if not self._overall_ok(p):
            return
        target = max(0, min(99, target))
        res = PJ.solve_target(p.kind, self._type(p), self._ratings(p), target)
        base = self._r.ratings(p)
        ed = self._edits.setdefault(p.pid, {})
        for k, v in res["ratings"].items():
            if v == base[k]:
                ed.pop(k, None)
            else:
                ed[k] = v
        if not ed:
            self._edits.pop(p.pid, None)
        self._ovr_msg = "" if res["reached"] else f"CAN'T REACH {target} · CLOSEST {res['overall']}"
        self._msg = ""
        self._dirty()

    @Slot(int)
    def bumpGrowth(self, d):
        p = self._player(self._sel)
        g = self._growth_view(p) if p is not None else {}
        if g.get("ok"):
            self._gt[p.pid] = max(g["now"]["lo"], min(99, g["target"] + int(d)))
            if self._gt[p.pid] == g["now"]["likely"]:
                self._gt.pop(p.pid)
            self.cardChanged.emit()

    @Slot()
    def clearGrowth(self):
        if self._gt.pop(self._sel, None) is not None:
            self.cardChanged.emit()

    @Slot(int)
    def applyGrowth(self, i):
        """Write the solver's choice i (tier, confidence, curve) as edits; refused while RG.PROVEN is False."""
        p = self._player(self._sel)
        if p is None or not RG.PROVEN or p.pid not in self._gt:
            return
        st = self._growth_state(p)
        sol = RG.solve(st["age"], st["ovr"], st["tier"], st["conf"], st["curve"], self._gt[p.pid])
        if not 0 <= i < len(sol):
            return
        _, _, _, t, c, v = sol[i]
        ed = self._edits.setdefault(p.pid, {})
        base = self._r.potential(p)
        for k, val, b in ((RS.TIER, t + 1, base[0]), (RS.CONF, c + 1, base[1]),
                          (f"{self._r.table(p).name}.EsZw", v, self._r.curve(p))):
            if val == b:
                ed.pop(k, None)
            else:
                ed[k] = val
        if not ed:
            self._edits.pop(p.pid, None)
        self._gt.pop(p.pid, None)
        self._dirty()

    @Slot(str)
    def setView(self, v):
        if v in ("org", "list") and v != self._view:
            self._view = v
            self.changed.emit()

    @Slot(str)
    def setLeague(self, name):
        if name != self._league:
            self._league, self._team = name, "ALL TEAMS"
            self._rows_cache = None
            self.changed.emit()

    @Slot(str)
    def setFieldFilter(self, text):
        if text != self._ffilter:
            self._ffilter = text
            self.cardChanged.emit()

    @Slot(str, str)
    def setField(self, key, text):
        """ALL FIELDS tab: one field of the selected player (real units / text). Ratings and potential go through the
        rating path (overall recalculated); every other field is range-checked when it is written."""
        p = self._player(self._sel)
        if p is None:
            return
        tn, code = key.split(".", 1)
        f = next((x for x in self._r.field_rows(p) if x["table"] == tn and x["code"] == code), None)
        if f is None or f["locked"]:
            return
        self._op_msg = ""
        try:
            if tn in ("yvSd", "yuHm") and (code in R.inputs(p.kind) or code in (RS.TIER, RS.CONF)):
                v = int(text) - RS._num(f["lo"])
                self._set(code, v)
                return
            if f["type"] == "string":
                v = text
                same = text == f["value"]
            else:
                v = int(text)
                same = v == f["value"]
            ed = self._edits.setdefault(p.pid, {})
            if same:
                ed.pop(key, None)
            else:
                self._r.build_db({p.pid: {key: v}})        # range / size check now, not at save time
                ed[key] = v
            if not ed:
                self._edits.pop(p.pid, None)
        except ValueError as e:
            self._op_msg, self._op_ok = f"NOT CHANGED: {e}".upper(), False
        self._dirty()

    @Slot(str)
    def setTab(self, tab):
        if tab in ("ratings", "team", "new", "fields") and tab != self._tab:
            self._tab = tab
            self._op_msg = ""
            self.changed.emit()
            self.cardChanged.emit()

    @Slot(str)
    def setDst(self, label):
        row = next((x["row"] for x in self._teams if self._team_label(x) == label), -1)
        self._dst, self._swap, self._op_msg = row, None, ""
        self.changed.emit()
        self.cardChanged.emit()

    @Slot(str)
    def setSwap(self, label):
        p = self._player(self._sel)
        self._swap = next((q.pid for q in (self._swap_cands(p) if p else [])
                           if f"{q.pos} · {q.name.upper()} · {self._r.overall(q)}" == label), None)
        self.cardChanged.emit()

    @Slot()
    def addMove(self):
        p = self._player(self._sel)
        if p is None or self._dst < 0:
            return
        ops = [o for o in self._ops if not (o["op"] == "move" and o["pid"] == p.pid)]
        ops.append({"op": "move", "pid": p.pid, "dst": self._dst, "swap": self._swap})
        err = self._try_ops(ops)
        if err:
            self._op_msg, self._op_ok = f"NOT POSSIBLE: {err}".upper(), False
        else:
            self._ops, self._op_msg, self._op_ok = ops, "MOVE ADDED", True
            self._dst, self._swap = -1, None
        self._dirty()

    @Slot()
    def undoMove(self):
        n = len(self._ops)
        self._ops = [o for o in self._ops if not (o["op"] == "move" and o["pid"] == self._sel)]
        if len(self._ops) != n:
            self._op_msg = ""
            self._dirty()

    # ------------------------------------------------------------------ national teams
    @Slot(str)
    def setNation(self, label):
        self._nat = next((x["row"] for x in self._nations if self._team_label(x) == label), -1)
        self._nat_out, self._op_msg = None, ""
        self.changed.emit()
        self.cardChanged.emit()

    @Slot(str)
    def setNationOut(self, label):
        p = self._player(self._sel)
        self._nat_out = next((q.pid for q in (self._squad_cands(p) if p else []) if self._squad_label(q) == label), None)
        self.cardChanged.emit()

    def _squad_ops(self, ops, done) -> None:
        err = self._try_ops(ops)
        if err:
            self._op_msg, self._op_ok = f"NOT POSSIBLE: {err}".upper(), False
        else:
            self._ops, self._op_msg, self._op_ok = ops, done, True
            self._nat, self._nat_out = -1, None
        self._dirty()

    @Slot()
    def joinNation(self):
        p = self._player(self._sel)
        if p is None or self._nat < 0:
            return
        self._squad_ops([*self._ops, {"op": "join", "pid": p.pid, "dst": self._nat, "out": self._nat_out}], f"ADDED TO {self._team_name(self._nat)}")

    @Slot(int)
    def leaveNation(self, team):
        p = self._player(self._sel)
        if p is not None and team in self._squads_of(p.pid):
            self._squad_ops([*self._ops, {"op": "leave", "pid": p.pid, "src": team}], f"REMOVED FROM {self._team_name(team)}")

    @Slot(int)
    def undoNation(self, team):
        """Take back the last pending edit that put the player on this national team or took him off."""
        i = next((i for i, o in reversed(list(enumerate(self._ops))) if o["op"] == "join" and o["dst"] == team and self._sel in (o["pid"], o["out"])
                  or o["op"] == "leave" and o["src"] == team and o["pid"] == self._sel), None)
        if i is not None:
            self._drop_op(i)

    def _drop_op(self, i):
        """One pending operation less; later ones may need it (somebody put in the place of a player it added)."""
        ops = self._ops[:i] + self._ops[i + 1:]
        if self._ops[i]["op"] in ("join", "leave") and ops:
            return self._squad_ops(ops, "")
        self._ops, self._op_msg = ops, ""
        self._dirty()

    @Slot(str, str)
    def setNew(self, key, value):
        if key in ("first", "last"):
            self._new[key] = value[:30]
        elif key == "team":
            self._new["team"] = next((x["row"] for x in self._teams if self._team_label(x) == value), None)
        elif key == "clearXf":
            self._new["clearXf"] = value == "1"
        self.cardChanged.emit()

    @Slot()
    def addNew(self):
        p = self._player(self._sel)
        first, last = self._new["first"].strip(), self._new["last"].strip()
        if p is None or not first or not last:
            self._op_msg, self._op_ok = "GIVE THE NEW PLAYER A FIRST AND LAST NAME", False
            self.changed.emit()
            return
        op = {"op": "create", "first": first, "last": last, "template": p.pid,
              "team": self._new["team"], "clearXf": self._new["clearXf"]}
        err = self._try_ops(self._ops + [op])
        if err:
            self._op_msg, self._op_ok = f"NOT POSSIBLE: {err}".upper(), False
        else:
            self._ops.append(op)
            self._op_msg, self._op_ok = f"{op['first']} {op['last']} ADDED".upper(), True
            self._new = {"first": "", "last": "", "team": None, "clearXf": False}
        self._dirty()

    @Slot(int)
    def removeOp(self, i):
        if 0 <= i < len(self._ops):
            self._drop_op(i)
            if not self._op_ok and self._op_msg:
                self.b.toast.emit(self._op_msg.capitalize(), "error")

    @Slot()
    def revertPlayer(self):
        if self._edits.pop(self._sel, None) is not None:
            self._dirty()

    @Slot()
    def discard(self):
        if self.pending() or self._gt:
            self._edits = {}
            self._cells = {}
            self._ops = []
            self._gt = {}
            self._msg = ""
            self._dirty()

    @Slot(str)
    def setName(self, text):
        self._name = text[:60]
        self.changed.emit()

    # ------------------------------------------------------------------ spreadsheets
    def _get_csv(self):
        c = self._csv
        return {**c, "can": self._r is not None and not c["busy"], "folder": str(self.b.csv_dir()), "orders": self.CSV_ORDERS,
                "leagues": self._leagues(), "folderUrl": QUrl.fromLocalFile(str(self.b.csv_dir())).toString()}

    csv = Property("QVariantMap", _get_csv, notify=changed)

    def _csv_run(self, text, work):
        if self._r is None or self._csv["busy"]:
            return
        r = self._r

        def run():
            self._csv["busy"] = False
            try:
                if self._r is r:
                    work()
            except (OSError, ValueError, KeyError) as e:
                self._csv.update(msg=f"NOT DONE: {e}".upper(), ok=False)
            self._dirty()
        self._csv.update(busy=True, msg=text, ok=True, notes=[], exported=False)
        self.changed.emit()
        QTimer.singleShot(50, run)                            # a few seconds of work: show that first

    @Slot(str, str)
    def setCsv(self, key, value):
        if key in ("league", "order"):
            self._csv[key] = value
            self.changed.emit()

    @Slot()
    def exportCsv(self):
        def work():
            c, all_ = self._csv, self._csv["league"] == "ALL LEAGUES"
            title = next((x["title"] for x in self._lib if x["key"] == self._key), "roster") + ("" if all_ else " " + c["league"])
            safe = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60] or "roster"
            files = RC.export(self._r, self.b.csv_dir(create=True) / f"{safe}-{time.strftime('%Y%m%d-%H%M%S')}", self._edits, self._ops,
                              by_name=c["order"] == self.CSV_ORDERS[1], league="" if all_ else c["league"])
            new = sum(o["op"] == "create" for o in self._ops)
            c.update(msg=f"EXPORTED {sum(k for _, k in files)} PLAYERS: {files[0][0].name}, {files[1][0].name}", exported=True,
                     notes=[f"{new} new player{'s are' if new != 1 else ' is'} not in the files yet: save the roster first."] if new else [])
        self._csv_run("EXPORTING…", work)

    @Slot("QVariantList")
    def importCsv(self, urls):
        paths = [QUrl(u).toLocalFile() if str(u).startswith("file:") else str(u.toLocalFile() if isinstance(u, QUrl) else u) for u in urls]

        def work():
            got = RC.read(self._r, paths, self._edits, self._ops)
            self._edits, self._ops = got["edits"], got["ops"]
            parts = [f"{got[k]} {w}{'S' if got[k] != 1 else ''}" for k, w in (("values", "CHANGED VALUE"), ("moved", "TEAM CHANGE"), ("created", "NEW PLAYER")) if got[k]]
            more = len(got["notes"]) - 200
            self._csv.update(msg=" · ".join(parts) + ": ADDED TO THE PENDING EDITS" if parts else "NOTHING CHANGED IN THE FILES" if got["rows"] else "NOTHING IMPORTED",
                             ok=bool(parts or got["rows"]), notes=got["notes"][:200] + ([f"… and {more} more"] if more > 0 else []))
            self._msg = ""
            if parts:
                self.imported.emit()
        self._csv_run("IMPORTING…", work)

    # ------------------------------------------------------------------ save
    @Slot()
    def save(self):
        """Write the open roster + edits as a NEW custom roster (next free RosterCustom<n>) under the chosen name."""
        if self._r:
            self._soon("SAVING…", self._save)

    @Slot()
    def saveOver(self):
        """Write the edits over the open custom roster, which is backed up first (the page has asked)."""
        if self._get_info()["canOver"]:
            self._soon("SAVING…", lambda: self._save(over=True))

    @Slot()
    def undoOver(self):
        """Put back the roster that SAVE OVER replaced."""
        if self._get_info()["canUndo"]:
            self._soon("PUTTING IT BACK…", self._undo_over)

    def _soon(self, text, work):
        if self._saving:
            return
        self._saving, self._msg, self._msg_ok = True, text, True
        self.changed.emit()
        QTimer.singleShot(50, work)                           # a few seconds of work: show that first

    def _undo_over(self):
        self._saving = False
        try:
            out = RS.undo_over(self.b.folder, self._home(), self._key)
        except (store.SafetyError, OSError, ValueError, KeyError) as e:
            self._msg, self._msg_ok = f"NOT PUT BACK: {e}".upper(), False
            self.refresh()
            return
        self._r = None
        self._seen.pop(out["slot"], None)
        self.refresh()
        self._msg, self._msg_ok = f"PUT BACK: {out['title']} · {RS.game_label(out['slot'])}".upper(), True
        self.changed.emit()
        self.saved.emit()

    def _save(self, over=False):
        self._saving = False
        try:
            out = (RS.save_over if over else RS.save_new)(self._r, self.b.folder, self._home(), self._name.strip(), self._edits, self._ops, cells=dict(self._cells))
        except (store.SafetyError, OSError, ValueError, KeyError) as e:
            self._msg, self._msg_ok = f"NOT SAVED: {e}".upper(), False
            self.refresh()
            return
        self._edits, self._ops, self._cells, self._r, self._key = {}, [], {}, None, out["slot"]
        self._seen.pop(out["slot"], None)
        self.refresh()                                        # opens what was just saved: keep editing on top of it
        n = out["players"]
        self._msg, self._msg_ok = (f"SAVED: {out['title']} · {n} PLAYER{'S' if n != 1 else ''} · IN THE GAME IT IS "
                                   f"{RS.game_label(out['slot'])}").upper(), True
        self.changed.emit()
        self.saved.emit()
