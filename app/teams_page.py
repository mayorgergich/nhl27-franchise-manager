"""ROSTERS > TEAMS: the colours, gear, arena and rivals of a club, and its names.

Colours, helmets, gloves, arena and rivals lie in the roster: they are pending edits of the open one (rosters_page `_cells`) and go into
the new roster with SAVE. The names the game shows come from its language files: they are kept in the settings as team_names
{club: {"row", "art", "city", "nickname", "name", "abbr"}} (only what was changed) and go into the game's second folder (app.scorebug_page).
Gear is a list of colours for a jersey or for all without one of their own; a helmet uses the first three (shell, trim, the maker's
logo), gloves twelve whose places differ from model to model, so a colour is replaced wherever the piece of the chosen jersey has it;
`gearToAll` gives the changed places of it to every other set. The pictures are image://gear/... (app.gearview).
Registered in QML as `TeamEdit`."""
from __future__ import annotations

import hashlib
import json
import re
import threading
import zlib

from PySide6.QtCore import Property, QObject, Signal, Slot

from app import gearview
from nhl27core import faceoff as FO, jerseys as JE, media as MD, rostertables as RT
from nhl27core.gamefiles import clockswitch, gamefolder as GF, texts as TX
from nhl27core.gamefiles.archive import GameFiles, GameFilesError
from nhl27core.gamefiles.tables import read_strings

COLOURS = [("MENUS", ("feprimarycolor", "fesecondarycolor", "fetertiarycolor")), ("BROADCAST", ("presprimarycolor", "pressecondarycolor", "prestertiarycolor")),
           ("OVERLAY", ("overlayprimarycolor", "overlaysecondarycolor", "overlaytertiarycolor")), ("GOAL POSTS", ("goalpostcolor",)), ("STANCHIONS", ("stanchioncolor",))]
LIGHTS, ARENA_NAME, HORN = "crowdlightcolor", "arenaname", "goalhorn"
GEAR = {"helmet": (RT.HELMET, 3), "gloves": (RT.GLOVES, 12)}         # kind, the zones the game uses: the others hold leftovers
PALETTE = ["#FFFFFF", "#C8C8C8", "#7A7F87", "#202020", "#000000", "#C8102E", "#7C2529", "#FF4C00", "#F47A38", "#FFB81C", "#B9975B", "#FCF200",
           "#00843D", "#154734", "#006D75", "#99D9D9", "#6CACE4", "#0038A8", "#041E42", "#253B73", "#5F259F", "#8000FF", "#F4B6C8", "#FF2FA0"]
NAMES = {"city": 24, "nickname": 24, "name": 40, "abbr": 4}          # how long each may be
OWN, NONE = "OWN", "NONE"


def colour(v: int) -> str:
    return f"#{v & 0xFFFFFF:06X}"


def number(text: str) -> int | None:
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", text.strip())
    return int(m[1], 16) if m else None


class TeamsEditor(QObject):
    changed = Signal()
    _done = Signal(object)

    def __init__(self, backend, rosters, scorebug):
        super().__init__()
        self.b, self.r, self.sb = backend, rosters, scorebug
        self._for = None                                     # the roster the tables below were read from
        self._row, self._league, self._query, self._jersey, self._msg = 15, "NHL", "", "", ""
        self._texts = None, {}                               # the game's English texts, read once per game
        self.picture, self._layers, self._drawn, self._count, self._looking = gearview.GearPictures(), {}, None, 0, False
        self._done.connect(self._seen)
        self._called = None                                  # {address of a jersey: its name}
        scorebug.names, rosters.team_changes = self, self.changes
        rosters.changed.connect(self.changed)
        scorebug.changed.connect(self.changed)
        rosters.saved.connect(self._roster_saved)

    # ------------------------------------------------------------ the open roster
    def _ready(self) -> bool:
        r = self.r._r
        if r is None:
            return False
        if r is not self._for:
            self._t = {k: r.db.table(k) for k in (RT.TEAM, RT.ARENA, RT.GEAR, RT.JERSEY)}
            self._c = {k: RT.codes(k) for k in self._t}
            self._low = {k: RT.lowest(k) for k in self._t}
            self._at = {k: RT.rows(self._t[k], self._c[k]) for k in (RT.TEAM, RT.ARENA)}
            self._clubs = {x["row"]: x for x in self.r._teams if x["row"] in self._at[RT.TEAM]}
            self._owner = {self._was(RT.ARENA, self._arena_row(n), "index"): n for n in self._clubs if self._arena_row(n) is not None}
            self._gear, self._menus, self._for = {}, {}, r
        return True

    def _was(self, table, row, name):
        return RT.read(self._t[table], self._c[table], row, name, self._low[table])

    def _now(self, table, row, name):
        return self.r._cells.get((table, row, name), self._was(table, row, name))

    def _put(self, table, row, name, value):
        if value == self._was(table, row, name):
            self.r._cells.pop((table, row, name), None)
        else:
            self.r._cells[table, row, name] = value

    def _arena_row(self, club):
        """The row of the arena a club has in the opened roster."""
        return self._at[RT.ARENA].get(self._was(RT.TEAM, self._at[RT.TEAM][club], "arenaid"))

    def _pieces(self, club) -> list[dict]:
        if club not in self._gear:
            self._gear[club] = RT.gear(self._t[RT.GEAR], club)
        return self._gear[club]

    # ------------------------------------------------------------ gear
    def _jerseys(self, club) -> dict[str, tuple[int, int, str]]:
        """{name: (era, number, address)} of the club's jersey menu, home and away first."""
        if club not in self._menus:
            if self._called is None:
                self._called = {j["key"]: j["name"] for lg in JE.every() for c in lg["clubs"] for j in c["jerseys"]}
            out = {}
            for i, x in enumerate(RT.menu(self._t[RT.JERSEY], club)):
                era, _, number = x["key"].split("_")
                name = "HOME" if x["home"] else "AWAY" if x["away"] else self._called.get(x["key"]) or f"JERSEY {i + 1}"
                out[name if name not in out else f"{name} · {i + 1}"] = int(era), int(number), x["key"]
            self._menus[club] = out
        return self._menus[club]

    def _chosen(self, club) -> str:
        have = self._jerseys(club)
        return self._jersey if self._jersey in have else next(iter(have), "")

    def _shown(self, club) -> tuple[int, int, str]:
        have = self._jerseys(club)
        return have.get(self._chosen(club)) or next(iter(have.values()), (2, 0, ""))

    def _worn(self, club, what, jersey=None) -> dict | None:
        return RT.worn(self._pieces(club), GEAR[what][0], *(jersey or self._shown(club))[:2])

    def _colours_of(self, club, what) -> dict[int, list[str]]:
        """{a colour in the opened roster: [zone that has it]} of the chosen jersey's piece."""
        out = {}
        for i, z in enumerate((self._worn(club, what) or {"zones": []})["zones"][:GEAR[what][1]], 1):
            out.setdefault(z, []).append(f"zone{i}")
        return out

    def _with(self, club, what) -> list[str]:
        """The other jerseys with the very same piece: they change too."""
        mine, now = self._worn(club, what), self._chosen(club)
        return [n for n, j in self._jerseys(club).items() if n != now and self._worn(club, what, j) is mine] if mine else []

    def _spread(self, club) -> dict[tuple[int, str], int]:
        """{(row, zone): colour}: what was changed on the chosen jersey's helmet and gloves, for every set of the club."""
        out = {}
        for what, (kind, zones) in GEAR.items():
            mine = self._worn(club, what)
            for zone in (f"zone{i}" for i in range(1, zones + 1)) if mine else ():
                if (RT.GEAR, mine["row"], zone) in self.r._cells:
                    out.update({(x["row"], zone): self._now(RT.GEAR, mine["row"], zone) for x in self._pieces(club) if x["kind"] == kind and x["brand"] == -1})
        return out

    @Slot()
    def gearToAll(self):
        self._edit(lambda *_: [self._put(RT.GEAR, row, zone, v) for (row, zone), v in self._spread(self._row).items()])

    @Slot()
    def look(self):
        """The page is open: read the shapes of the helmet and the gloves, once."""
        if self._layers or self._looking:
            return
        self._looking, game, keep = True, self.sb.game(), self.b.home.root / "gear"

        def run():
            try:
                got = gearview.layers(game, keep)
            except (GameFilesError, OSError, ValueError, IndexError, zlib.error):
                got = {}                                     # no game here, or another version: no pictures
            self._done.emit(got)
        threading.Thread(target=run, daemon=True).start()

    def _seen(self, got):
        self._layers, self._looking = got, False
        self.changed.emit()

    def _pictures(self, club) -> dict[str, str]:
        if not self._layers:
            return {}
        want = {what: [self._now(RT.GEAR, x["row"], f"zone{i}") for i in range(1, GEAR[what][1] + 1)] if (x := self._worn(club, what)) else [] for what in GEAR}
        if want != self._drawn:
            self._drawn, self._count = want, self._count + 1
            self.picture.now = {what: gearview.mix(self._layers[what], c) for what, c in want.items() if c}
        return {what: f"image://gear/{what}/{self._count}" for what, c in want.items() if c}

    # ------------------------------------------------------------ names
    def _names(self) -> dict[str, dict]:
        have = self.b.home.settings().get("team_names")
        good = lambda d: isinstance(d, dict) and isinstance(d.get("row"), int) and isinstance(d.get("art"), str) and all(isinstance(d[k], str) for k in NAMES if k in d)       # noqa: E731
        return {c: d for c, d in have.items() if good(d)} if isinstance(have, dict) else {}

    def shorts(self) -> dict[str, str]:
        """{a club's short name in clockswitch.CLUBS: its new one}"""
        have = self._names()
        return {c[1]: have[c[0]]["abbr"] for c in clockswitch.CLUBS if have.get(c[0], {}).get("abbr")}

    def state(self) -> str:
        have = self._names()
        return hashlib.sha1(json.dumps(have, sort_keys=True).encode()).hexdigest() if have else ""

    def texts(self, game) -> dict[str, str]:
        """{text id: new text} for `gamefolder.make`. Called off the main thread."""
        key = str(game), tuple(GF.signature(game))
        if self._texts[0] != key:
            with GameFiles(game) as g:
                self._texts = key, read_strings(g.read(g.find("loc/eng_us.db")))
        out = {}
        for club, d in self._names().items():
            got = TX.team(self._texts[1], d["row"], d["art"], {k: d[k] for k in NAMES if k in d}, full=club)
            if not got:
                raise ValueError(f"the game has no text for {club}")
            out.update(got)
        return out

    def _in_game(self) -> bool:
        made = GF.state(self.sb.folder())
        return self.b.home.settings().get("names_made", "") == self.state() and (not self.state() or bool(made and not made["old"]))

    def _roster_saved(self):
        if self.state() and not self._in_game():
            self.toGame()

    @Slot()
    def toGame(self):
        self.sb.again(self.changed.emit)

    @Slot(str, str)
    def rename(self, what, text):
        if what not in NAMES or not self._ready() or self._row not in self._clubs:
            return
        club, all_ = self._clubs[self._row], self._names()
        text, was = " ".join(text.split())[:NAMES[what]], self._plain(self._row)
        text = text.upper() if what == "abbr" else text
        self._msg = ""
        if what == "abbr" and text and text != was["abbr"]:
            taken = {s: c[0] for c in clockswitch.CLUBS for s in c[1:]} | {d["abbr"]: c for c, d in all_.items() if d.get("abbr")}
            if not re.fullmatch(r"[A-Z0-9]{2,4}", text):
                self._msg = "2 TO 4 LETTERS OR DIGITS"
            elif taken.get(text, club["fullName"]) != club["fullName"]:
                self._msg = f"{text} IS {taken[text]}".upper()
        if not self._msg:
            d = {k: v for k, v in all_.get(club["fullName"], {}).items() if k in NAMES and k != what}
            if text and text != was[what]:
                d[what] = text
            if what in ("city", "nickname"):                 # the whole name follows, as long as it is not a name of its own
                old = all_.get(club["fullName"], {})
                if "name" not in old or old["name"] == self._whole(old, was):
                    d.pop("name", None)
                    if "city" in d or "nickname" in d:
                        d["name"] = self._whole(d, was)[:NAMES["name"]]
            all_.pop(club["fullName"], None)
            if d:
                art = self._was(RT.TEAM, self._at[RT.TEAM][self._row], "artabbr")
                all_[club["fullName"]] = {"row": self._row, "art": art, **d}
            self.b.home.save_settings(team_names=all_)
        self.changed.emit()

    @staticmethod
    def _whole(d, was) -> str:
        return f"{d.get('city', was['front'])} {d.get('nickname', was['nickname'])}".strip()

    def _plain(self, club) -> dict[str, str]:
        """What the game calls a club."""
        x, row = self._clubs[club], self._at[RT.TEAM][club]
        full, city = x["fullName"], self._was(RT.TEAM, row, "cityname")
        first = next((c for c in (city, {"NY Islanders": "New York", "NY Rangers": "New York"}.get(city, "")) if c and full.startswith(c + " ")), "")
        return {"city": city, "front": first or city, "nickname": full[len(first):].strip(), "name": full, "abbr": self._was(RT.TEAM, row, "abbrname")}

    # ------------------------------------------------------------ for the page
    def _near(self, club) -> list[int]:
        """The clubs to choose from for an arena, a horn or a rival: the league's, and the NHL's."""
        mine = self._clubs[club]["leagueName"]
        return sorted((n for n, x in self._clubs.items() if n != club and x["leagueName"] in ("NHL", mine)), key=lambda n: (self._clubs[n]["leagueName"] != "NHL", self._clubs[n]["fullName"]))

    def _club_named(self, text):
        return next((n for n, x in self._clubs.items() if x["fullName"].upper() == text.upper()), None)

    def _info(self):
        if not self._ready():
            return {"ready": False, "clubs": [], "leagues": [], "club": {}}
        names, q = self._names(), self._query.lower()
        edited = {x["row"] for x in self.changes()}
        show = [x for x in self._clubs.values() if (q in x["fullName"].lower() if q else x["leagueName"] == self._league)]
        return {"ready": True, "league": self._league, "query": self._query, "leagues": list(dict.fromkeys(["NHL", "AHL", *sorted({x["leagueName"] for x in self._clubs.values()})])),
                "clubs": [{"row": x["row"], "name": x["fullName"].upper(), "logo": MD.club_logo(x["fullName"]), "on": x["row"] == self._row, "edited": x["row"] in edited or x["fullName"] in names}
                          for x in sorted(show, key=lambda x: x["fullName"])],
                "palette": PALETTE, "club": self._club(self._row) if self._row in self._clubs else {}, "names": self._names_info()}

    def _names_info(self):
        busy, wait = self.sb._busy, not self._in_game()
        folder = "" if self.sb.info["told"] else str(self.sb.folder())
        return {"any": bool(self.state()), "wait": wait and not busy, "inGame": bool(self.state()) and not wait, "working": busy, "error": self._msg or ("" if self.sb._ok else self.sb._msg), "choose": folder if FO.WINDOWS else ""}

    def _club(self, n):
        row, x = self._at[RT.TEAM][n], self._clubs[n]
        swatch = lambda table, r, name: {"key": name, "value": colour(self._now(table, r, name)), "was": colour(self._was(table, r, name))}       # noqa: E731
        colours = [{"title": t, "items": [swatch(RT.TEAM, row, f) for f in fields]} for t, fields in COLOURS]
        arena, own = self._arena_row(n), self._now(RT.TEAM, row, "arenaid") == self._was(RT.TEAM, row, "arenaid")
        if arena is not None and own:
            colours.append({"title": "CROWD LIGHTS", "items": [swatch(RT.ARENA, arena, LIGHTS)]})
        plain, new = self._plain(n), self._names().get(x["fullName"], {})
        jerseys, spread = [*self._jerseys(n)], self._spread(n)
        near = [self._clubs[k]["fullName"].upper() for k in self._near(n)]
        gear = []
        for what in GEAR:
            slots, mine, also = self._colours_of(n, what), self._worn(n, what), self._with(n, what)
            gear.append({"key": what, "title": what.upper(), "also": ", ".join(also), "count": len(also),
                         "items": [{"key": str(z), "value": colour(self._now(RT.GEAR, mine["row"], at[0])), "was": colour(z)} for z, at in slots.items()]})
        rival = lambda f: self._clubs[v]["fullName"].upper() if (v := self._now(RT.TEAM, row, f)) in self._clubs else NONE       # noqa: E731
        return {"row": n, "name": x["fullName"].upper(), "league": x["leagueName"].upper(), "logo": MD.club_logo(x["fullName"]), "edited": any(c["row"] == n for c in self.changes()) or bool(new),
                "names": [{"key": k, "label": t, "value": new.get(k, plain[k]), "new": k in new, "max": NAMES[k]} for k, t in (("city", "CITY"), ("nickname", "NICKNAME"), ("name", "FULL NAME"), ("abbr", "SHORT NAME"))],
                "colours": colours, "gear": gear, "pictures": self._pictures(n), "looking": self._looking, "shirt": MD.jersey_url(self._shown(n)[2]), "jerseys": jerseys, "jersey": self._chosen(n), "toAll": "" if not spread else "done" if all(self._now(RT.GEAR, *at) == v for at, v in spread.items()) else "wait",
                "near": [OWN, *near], "rivals": [NONE, *near], "rival": rival("rivalteam"), "rival2": rival("rivalteam2"), "hasArena": arena is not None, "ownArena": own,
                "arena": OWN if own else self._owner_name(self._now(RT.TEAM, row, "arenaid")), "horn": self._horn(arena) if arena is not None else "",
                "arenaName": self._now(RT.ARENA, arena, ARENA_NAME) if arena is not None else ""}

    def _owner_name(self, arena) -> str:
        return self._clubs[self._owner[arena]]["fullName"].upper() if arena in self._owner else f"#{arena}"

    def _horn(self, arena) -> str:
        now = self._now(RT.ARENA, arena, HORN)
        if now == self._was(RT.ARENA, arena, HORN):
            return OWN
        return next((self._clubs[n]["fullName"].upper() for n in sorted(self._clubs) if (a := self._arena_row(n)) is not None and self._was(RT.ARENA, a, HORN) == now), f"#{now}")

    info = Property("QVariantMap", _info, notify=changed)

    def changes(self) -> list[dict]:
        """The edited clubs, for the SAVE page."""
        if not self.r._cells or not self._ready():
            return []
        teams, out = {r: n for n, r in self._at[RT.TEAM].items()}, {}
        arenas = {r: self._owner.get(n) for n, r in self._at[RT.ARENA].items()}
        words = {name: t for t, fields in COLOURS for name in fields} | {"rivalteam": "RIVAL", "rivalteam2": "SECOND RIVAL", "arenaid": "HOME ARENA", ARENA_NAME: "ARENA NAME", HORN: "GOAL HORN", LIGHTS: "CROWD LIGHTS"}
        kinds = {k: what.upper() for what, (k, _) in GEAR.items()}
        for (table, row, name) in self.r._cells:
            if table == RT.GEAR:
                club, word = self._was(table, row, "team"), kinds.get(self._was(table, row, "equipment"), "GEAR")
            else:
                club, word = (teams if table == RT.TEAM else arenas).get(row), words.get(name, name.upper())
            out.setdefault(club, {})[word] = 1
        return [{"pid": -1, "row": n, "name": self._clubs[n]["fullName"].upper(), "team": "TEAM", "logo": MD.club_logo(self._clubs[n]["fullName"]), "ovr": "", "text": " · ".join(w)}
                for n, w in sorted(out.items(), key=lambda x: self._clubs[x[0]]["fullName"] if x[0] in self._clubs else "") if n in self._clubs]

    # ------------------------------------------------------------ choosing
    @Slot(int)
    def select(self, row):
        self._row, self._jersey, self._msg = row, "", ""
        if self._ready() and row in self._clubs:
            self._league = self._clubs[row]["leagueName"]
        self.changed.emit()

    @Slot(str)
    def setLeague(self, name):
        self._league, self._query = name, ""
        self.changed.emit()

    @Slot(str)
    def search(self, text):
        self._query = text.strip()[:40]
        self.changed.emit()

    @Slot(str)
    def setJersey(self, name):
        self._jersey = name
        self.changed.emit()

    # ------------------------------------------------------------ changing the roster
    def _edit(self, work):
        if self._ready() and self._row in self._clubs and not self.r._saving:
            work(self._at[RT.TEAM][self._row], self._arena_row(self._row))
            self.r._msg = ""
            self.r.changed.emit()

    @Slot(str, str)
    def setColour(self, name, text):
        v = number(text)

        def work(team, arena):
            if name == LIGHTS and arena is not None:
                self._put(RT.ARENA, arena, name, v)
            elif any(name in f for _, f in COLOURS):
                self._put(RT.TEAM, team, name, v)
        if v is not None:
            self._edit(work)

    @Slot(str, str, str)
    def setGear(self, what, was, text):
        """Every zone of the chosen jersey's helmet or gloves that had the colour `was` in the opened roster."""
        v = number(text)

        def work(*_):
            mine = self._worn(self._row, what)
            for zone in self._colours_of(self._row, what).get(int(was), ()):
                self._put(RT.GEAR, mine["row"], zone, v)
        if v is not None and what in GEAR:
            self._edit(work)

    @Slot(str, str)
    def setLink(self, what, club):
        """what: rival, rival2, arena, horn; club: a name of the list, OWN or NONE."""
        n = self._club_named(club)

        def work(team, arena):
            if what in ("rival", "rival2") and (n is not None or club == NONE):
                self._put(RT.TEAM, team, {"rival": "rivalteam", "rival2": "rivalteam2"}[what], -1 if n is None else n)
            elif n is not None and self._arena_row(n) is None or n is None and club != OWN:
                return
            elif what == "arena":
                self._put(RT.TEAM, team, "arenaid", self._was(RT.TEAM, team if n is None else self._at[RT.TEAM][n], "arenaid"))
            elif what == "horn" and arena is not None:
                self._put(RT.ARENA, arena, HORN, self._was(RT.ARENA, arena if n is None else self._arena_row(n), HORN))
        self._edit(work)

    @Slot(str)
    def setArenaName(self, text):
        text = " ".join(text.split())

        def work(_, arena):
            if arena is None:
                return
            room = self._t[RT.ARENA].f[self._c[RT.ARENA][ARENA_NAME]]["bits"] // 8 - 1
            self._put(RT.ARENA, arena, ARENA_NAME, text.encode()[:room].decode(errors="ignore") or self._was(RT.ARENA, arena, ARENA_NAME))
        self._edit(work)

    @Slot()
    def revert(self):
        """The shown club as it was, its names too."""
        def work(team, arena):
            gear = {x["row"] for x in self._pieces(self._row)}
            mine = lambda t, r: r == team if t == RT.TEAM else r == arena if t == RT.ARENA else r in gear       # noqa: E731
            self.r._cells = {k: v for k, v in self.r._cells.items() if not mine(*k[:2])}
            names = self._names()
            if names.pop(self._clubs[self._row]["fullName"], None):
                self.b.home.save_settings(team_names=names)
            self._msg = ""
        self._edit(work)
