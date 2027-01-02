"""The MUSIC mode: what plays at each moment of a game. The work is done by the music engine (music/engine.py), a program of its own;
this is its window. Nothing runs, and nothing is asked, before the mode is opened or the game is started with music.

settings: presets_music (OWN MUSIC, the same switch as in MODS)."""
from __future__ import annotations

import math
import json
import queue
import sys
import threading
import time
import unicodedata
from pathlib import Path

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication

from nhl27core import faceoff as FO, gamepatch as GP, media, musiclink as ML

PLAYS = (("ALWAYS", 1.0), ("EVERY 2ND TIME", 0.5), ("EVERY 3RD TIME", 0.34), ("EVERY 4TH TIME", 0.25), ("EVERY 10TH TIME", 0.1))
OPEN = "The Music Manager is open"              # how the engine's answer begins while the old program has the game's port
NOT_OURS = 180                                  # seconds a game runs without its music part before the page says so; it connects while it loads


def clock(s: float) -> str:
    return f"{int(s // 60)}:{s % 60:04.1f}".removesuffix(".0")


def seconds(text: str) -> float | None:
    """'1:05.5' -> 65.5; None = no time"""
    try:
        out = 0.0
        for part in text.strip().replace(",", ".").split(":"):
            out = out * 60 + float(part or 0)
    except ValueError:
        return None
    return out if math.isfinite(out) and 0 <= out < 36000 else None


def plain(text: str) -> str:
    """'J.T. Räsänen' -> 'jt rasanen': for searching"""
    return "".join(c for c in unicodedata.normalize("NFKD", text).casefold() if c.isalnum() or c == " ")


def fits(text: str, words: str) -> bool:
    text = plain(text)
    return all(w in text for w in plain(words).split())


def length(s: float) -> str:
    return f"{int(round(s)) // 60}:{int(round(s)) % 60:02d}" if s else ""


def _path(url: str) -> str:
    return QUrl(url).toLocalFile() if url.startswith("file:") else url


def what(x: dict, everyone: dict | None = None) -> str:
    """One line in a few words: where its sound comes from."""
    kind, n = x["source"], x["songs"]
    if kind == "same" and everyone and everyone["source"] not in ("game", "same"):
        return what(everyone)
    if kind == "same" and x.get("part"):
        return "As " + x["part_of"][0].lower()
    if kind == "song":
        return x["file"]
    if kind == "list":
        return f"{x['file']} · {x['own_songs']} song{'s' * (x['own_songs'] != 1)}"
    if kind == "player":
        return "My player"
    if kind == "silent":
        return "Silence"
    if x["team"] and x.get("changed"):
        return "Changed by another mod"
    if x["moment"] == "goal-horn":
        return "The arena's own" if x["team"] else "Each arena's own"
    if x["moment"] == "my-goal":
        return "As the goal song"
    if x["moment"] == "player-goal":
        return "The game's goal song"
    return f"{n} game {x['thing']}{'s' * (n != 1)}" if n else "Game sound" if x["thing"] == "sound" else "Game music"


def leagues(got):
    """Each team as [key, name, full name]. The engine of an older version, still at work for a running game, sends no full name."""
    return [{**g, "teams": [[*t, ""][:3] for t in g["teams"]]} for g in got]


class MusicBoard(QObject):
    changed = Signal()
    linesChanged = Signal()
    selectedChanged = Signal()
    teamsChanged = Signal()
    teamChanged = Signal()
    menChanged = Signal()
    songsChanged = Signal()
    _got = Signal(object, object, str, object)
    _faces = Signal(object)

    def __init__(self, backend, presets, port=None):
        super().__init__()
        self.b, self.presets, self.folder = backend, presets, backend.home.root / "music"
        self.link = ML.Link(self.folder, port)
        self._view, self._lines, self._groups = {}, {}, []
        self._error, self._problem = "", ""
        self._section, self._chosen = "soundtrack", {"soundtrack": "broadcast", "teams": "goal-home:", "players": "my-goal"}       # the page, and its line
        self._last = {}                                # (page, tab) -> the line that was selected there
        self._copied = False                           # the command that installs FFmpeg
        self._new_man = ""                             # a player who was just added
        self._where: dict[str, str] = {}
        self._list, self._leagues, self._men, self._team = None, [], [], ""          # every team and player of the game
        self._open, self._find, self._find_man, self._team_groups, self._men_keys = {"NHL"}, "", "", [], []
        self._song_key, self._mine, self._songs, self._off, self._find_song = "stoppage", False, [], set(), ""
        self._files: dict[str, tuple] = {}            # the file a line had: it is still known after SILENCE or MY PLAYER
        self._active, self._ended = False, False
        self._alone = 0.0                              # since when a game runs that has not connected
        self._jobs: queue.Queue = queue.Queue()
        self._thread = None
        self._got.connect(self._on_got)
        self._portraits = None                         # of the players in the game's own rosters
        self._faces.connect(self._on_faces)
        presets.music_part, presets.music_used, presets.music_keep = self.part, self.used, self.keep

    # ------------------------------------------------------------------ beside the window
    def _work(self):
        while not self._ended:
            try:
                job = self._jobs.get(timeout=.5 if self._active else 5)
            except queue.Empty:
                job = None
            if self._ended:
                break
            if job is None and not self._active:
                continue
            said, lost, answer = "", "", None
            if job:
                try:
                    answer = (*job, self.link.ask(job[0], **job[1]))
                except (ML.Problem, OSError) as e:
                    said = str(e)
            view = None
            try:
                view = self.link.ask("page", team=self._team)
            except (ML.Problem, OSError) as e:
                lost = str(e)
            if not self._ended:
                self._got.emit(view, said if job and (said or job[0] not in ("teams", "songs")) else None, lost, answer)
            if lost:
                threading.Event().wait(2)
        self.link.close()

    def _do(self, name, **more):
        if self._thread is None:
            self._thread = threading.Thread(target=self._work, daemon=True)
            self._thread.start()
        self._jobs.put((name, more))

    @Slot(object, object, str, object)
    def _on_got(self, view, said, lost, answer):
        if said is not None:
            self._error = said
            if said and self._section == "songs":              # a switch that was refused: what is really on?
                self._ask_songs()
        self._problem = lost
        if view:
            pick = lambda groups: [{"name": "MORE" if g["lines"][0]["team"] and g["name"] == "Menus and more" else g["name"].upper(), "keys": [x["key"] for x in g["lines"]]} for g in groups]       # noqa: E731
            groups, team, men = view.pop("groups"), view.pop("team"), sorted(view.pop("men"), key=lambda x: plain(x["name"]))
            raw = {x["key"]: x for x in [x for g in groups + team for x in g["lines"]] + men}
            lines = {k: self._line(x, raw.get(x["moment"])) for k, x in raw.items()}
            for x in lines.values():
                if x.get("can_switch") and x["source"] == "same":       # is this horn heard? As the line that it follows says
                    x["shows"] = self._inherited(x, lines)
            shown = (pick(groups), pick(team) if team and team[0]["lines"][0]["team"] == self._team else self._team_groups, [x["key"] for x in men])
            self._files.update({k: (x["path"], x["start"]) for k, x in lines.items() if x["path"]})
            before, self._view = self._view, view
            if shown != (self._groups, self._team_groups, self._men_keys) or lines != self._lines:
                self._groups, self._team_groups, self._men_keys = shown
                self._lines = lines
                if self._new_man in lines:
                    self._chosen["players"], self._new_man = self._new_man, ""
                    self.selectedChanged.emit()
                if self._chosen["players"] not in lines:       # the player was taken off the list
                    self._chosen["players"] = "my-goal"
                    self.selectedChanged.emit()
                self.linesChanged.emit()
                self.menChanged.emit()
                self.teamChanged.emit()
            elif view.get("off") != before.get("off"):
                self.linesChanged.emit()
            own = view.get("own") != before.get("own")
            if view["list"] != self._list and view.get("reading") is None:
                self._list = view["list"]
                self._do("teams")
                if self._section == "songs":
                    self._ask_songs()
            if own:
                self.teamChanged.emit()
                self.teamsChanged.emit()
        if answer and answer[0] == "teams":
            self._leagues, self._men = leagues(answer[2]["leagues"]), [(n, t, plain(n)) for n, t in answer[2]["men"]]
            self._where = {}
            for n, t, p in self._men:
                self._where.setdefault(p, t)
            if self._team not in {k for g in self._leagues for k, *_ in g["teams"]}:
                self.team(self._view.get("home_key") or next((g["teams"][0][0] for g in self._leagues), ""))
            self.teamsChanged.emit()
            self.teamChanged.emit()
            self.menChanged.emit()
        elif answer and answer[0] == "songs" and answer[1] == {"key": self._song_key, "mine": self._mine}:
            self._songs = answer[2]["list"]
            self._off = {x[0] for x in self._songs if not x[4]}
            self.songsChanged.emit()
            self.switchesChanged.emit()
        self.changed.emit()

    @staticmethod
    def _line(x, everyone=None):
        shows = (everyone or x)["source"] if x["source"] == "same" else x["source"]
        soft = [f"{n} {x[k]:g} S" for n, k in (("IN", "fade_in"), ("OUT", "fade_out")) if x.get(k)] if x["source"] in ("player", "song", "list") and x.get("can_fade") else []
        return {**x, "name": x["name"].upper(), "what": what(x, everyone).upper(), "shows": "game" if shows == "same" else shows, "soft": "  ".join(soft), "file": x["file"], "at": clock(x["start"]), "problem": x["problem"].upper(),
                "plays": min(PLAYS, key=lambda p: abs(p[1] - x["share"]))[0],
                "place": f"{x['songs'] - x['off']} OF {x['songs']}" if x["off"] else str(x["songs"]),
                "mine": f"{x['own_songs'] - x['own_off']} OF {x['own_songs']}" if x["own_off"] else str(x["own_songs"]), "owns": " AND ".join([", ".join(t[:-1]), t[-1]] if len(t := x["teams"]) > 1 else t).upper() if len(x["teams"]) < 4 else f"{len(x['teams'])} TEAMS"}

    # ------------------------------------------------------------------ what the page shows
    def _info(self):
        v, now = self._view, self._view.get("playing")
        notes = []
        if self._problem:
            notes.append(self._problem)
        if v.get("error"):
            notes.append(OPEN + ": close it")
        if v.get("reading") is not None and v:
            notes.append(f"Reading the game's songs: {v['reading']:.0%}")
        elif v.get("list_problem"):
            notes.append(v["list_problem"])
        if v and self.link.old:
            notes.append("Updated: the new music part starts when the game is closed")
        get = self._ffmpeg()
        notes += [get["about"] if x == "FFmpeg" and get else f"{x} is missing" for x in v.get("missing", [])]
        if self._error:
            notes.append(self._error)
        if now:
            title = now["title"] if now["own"] and now["title"] else "Silence" if now["own"] else "Game music"
            sub = now["line"] + (f"  ·  {v['home']}" if v.get("home") else "")
        else:
            title, sub = ("Game connected", "") if v.get("connected") else ("Waiting for the game", "")
            if v.get("connected") or not v.get("used") or not self.presets.running():
                self._alone = 0.0
            elif not self._alone:
                self._alone = time.monotonic()
            elif time.monotonic() - self._alone > NOT_OURS:     # the music part is not in this game: started in Faceoff, or once more without START
                title, sub = "No music in this game", "Close it and start it again" if self.presets.kept() else "Close it and press START NHL 27"
        names = {p["id"]: p["name"] for p in v.get("players", [])}
        chosen = v.get("player", "auto")
        if chosen != "auto" and chosen not in names:
            names[chosen] = chosen.split(".")[0].capitalize()
        heard = v.get("heard_song") or {}
        return {"get": get, "heard": {"title": heard.get("title", "").upper(), "artist": heard.get("artist", "").upper(), "at": clock(int(heard.get("at", 0))), "long": length(heard.get("seconds", 0)),
                          "part": min(1, heard["at"] / heard["seconds"]) if heard.get("seconds") else 0} if heard else {},
                "home": v.get("home", "").upper() if v.get("home_key") and v["home_key"] != self._team else "", "songs": v.get("songs", 0), "off": v.get("off", 0),
                "ready": bool(v), "note": "  ·  ".join(notes).upper(), "title": title.upper(), "sub": sub.upper(), "connected": bool(v.get("connected")), "mine": bool(now and now["own"]),
                "log": bool(v.get("match_log")), "canLog": "match_log" in v and not v.get("error"),          # the engine of an older version has none
                "undo": bool(v.get("undo")), "listening": v.get("listening", ""), "used": bool(v.get("used")), "can": bool(v) and not v.get("error"),
                "players": ["AUTOMATIC", *(n.upper() for n in names.values())], "player": "AUTOMATIC" if chosen == "auto" else names[chosen].upper(), "plays": [p[0] for p in PLAYS]}

    def _ffmpeg(self):
        """The button beside "FFmpeg is missing"."""
        f = self._view.get("ffmpeg")
        if not f:
            return {}
        way, busy, text = f["way"], f["state"] == "running", f["text"].replace("the Music Manager", "this app")
        return {"button": "INSTALLING…" if busy else {"winget": "TRY AGAIN" if text else "INSTALL FFMPEG", "copy": "COPIED" if self._copied else "COPY THE INSTALL COMMAND"}.get(way, "OPEN THE FFMPEG PAGE"),
                "can": not busy, "about": "Installing FFmpeg" if busy else text or (f"Paste in a terminal: {f['command']}" if self._copied and way == "copy" else "FFmpeg is missing"),
                "tip": {"winget": "Windows' own installer (winget) downloads FFmpeg, free software by other people. A click accepts its licence (GPL 3) and the terms of winget.",
                        "copy": "Paste it in a terminal: " + f["command"]}.get(way, "Put ffmpeg.exe next to NHL 27 Manager.exe" if sys.platform == "win32" else "Install the package ffmpeg of your system")}

    @Slot()
    def getFfmpeg(self):
        f = self._view.get("ffmpeg")
        if not f:
            return
        if f["way"] == "winget":
            self._do("install")
        elif f["way"] == "copy":
            QGuiApplication.clipboard().setText(f["command"])
            self._copied = True
            self.changed.emit()
        else:
            QDesktopServices.openUrl(QUrl(f["page"]))

    info = Property("QVariantMap", _info, notify=changed)
    lines = Property("QVariantMap", lambda self: self._lines, notify=linesChanged)
    groups = Property("QVariantList", lambda self: self._groups, notify=linesChanged)
    selected = Property(str, lambda self: self._key(), notify=selectedChanged)

    def _key(self):
        key = self._chosen.get(self._section, "")
        return key + self._team if self._section == "teams" and key else key

    @Slot(str)
    def openPage(self, section):
        """soundtrack | teams | players | songs: each has a line of its own that is selected."""
        if section != self._section:
            self._section, self._error = section, ""
            self.selectedChanged.emit()
        if section == "songs":
            self._ask_songs()

    # ------------------------------------------------------------------ teams
    def _team_rows(self):
        out = []
        for g in self._leagues:
            teams = [t for t in g["teams"] if not self._find or fits(f"{t[1]} {g['name']}", self._find)]
            if teams:
                is_open = bool(self._find) or g["name"] in self._open
                own = self._view.get("own", {})
                out.append({"league": g["name"], "name": g["name"].upper(), "key": "", "count": len(teams), "open": is_open, "own": 0 if is_open else sum(own.get(t[0], 0) for t in teams)})
                out += [{"league": "", "name": t[1].upper(), "key": t[0], "logo": media.club_logo(t[2]), "count": 0, "open": False, "own": own.get(t[0], 0)} for t in teams] if is_open else []
        return out

    def _team_info(self):
        name, league, full = next(((t[1], g["name"], t[2]) for g in self._leagues for t in g["teams"] if t[0] == self._team), ("", "", ""))
        n, total = self._view.get("own", {}).get(self._team, 0), sum(len(g["keys"]) for g in self._team_groups)
        return {"key": self._team, "logo": media.club_logo(full), "name": name.upper(), "sub": f"{league}  ·  HOME ARENA  ·  {n} OF {total} {'IS' if n == 1 else 'ARE'} ITS OWN".upper() if name else ""}

    teamRows = Property("QVariantList", _team_rows, notify=teamsChanged)
    teamInfo = Property("QVariantMap", _team_info, notify=teamChanged)
    @Slot(str, bool)
    def openTab(self, name, team):
        """A part of the evening: the line that was selected in it last, or its first one."""
        keys = next((g["keys"] for g in (self._team_groups if team else self._groups) if g["name"] == name), [])
        if keys and self._key() not in keys:
            last = self._last.get((self._section, name), "") + (":" + self._team if team else "")
            self.select(last if last in keys else keys[0])

    teamGroups = Property("QVariantList", lambda self: self._team_groups, notify=linesChanged)

    @Slot(str)
    def findTeam(self, words):
        self._find = words
        self.teamsChanged.emit()

    @Slot()
    def firstTeam(self):
        """ENTER in the search"""
        first = next((r["key"] for r in self._team_rows() if r["key"]), "")
        if self._find and first:
            self.team(first)

    @Slot(str)
    def toggleLeague(self, name):
        self._open.symmetric_difference_update({name})
        self.teamsChanged.emit()

    @Slot(str)
    def team(self, key):
        """"" = the arena one plays in"""
        key = key or self._view.get("home_key", "")
        if key and key != self._team:
            self._team = key
            self._open.update(g["name"] for g in self._leagues if any(t[0] == key for t in g["teams"]))
            self.teamsChanged.emit()
            self.teamChanged.emit()
            self.selectedChanged.emit()
            self._do("here")                           # the lines of this team now, not at the next look

    @Slot(str, str)
    def showTeam(self, key, moment):
        """From the line for all teams to one of those that have their own."""
        self._chosen["teams"] = moment + ":"
        self.team(key)

    # ------------------------------------------------------------------ players
    def _found_men(self):
        words = self._find_man
        if len(plain(words).strip()) < 2:
            return []
        want = plain(words).split()
        hits = [(n, t) for n, t, p in self._men if all(w in p for w in want)][:8]
        typed = " ".join(words.split())
        if " " in typed and ":" not in typed and not any(plain(n) == plain(typed) for n, _ in hits):
            hits = [*hits[:7], (typed, "")]            # somebody who is in no roster: the name as it was typed
        return [{"name": n, "team": t} for n, t in hits]

    menKeys = Property("QVariantList", lambda self: self._men_keys, notify=linesChanged)
    menFound = Property("QVariantList", _found_men, notify=menChanged)
    menTeams = Property("QVariantMap", lambda self: {k: self._where.get(plain(k.partition(":")[2]), "") for k in self._men_keys} if self._men else {}, notify=menChanged)

    def _men_faces(self):
        """{line: address of the face}; empty until the game's own rosters are read, which is done once, beside the window."""
        if self._portraits is None and self._men_keys:
            self._portraits = {}
            threading.Thread(target=lambda: self._faces.emit(media.portraits()), daemon=True).start()
        return {k: url for k in self._men_keys if (url := media.portrait_url(self._portraits or {}, k.partition(":")[2]))}

    @Slot(object)
    def _on_faces(self, got):
        self._portraits = got
        self.menChanged.emit()

    menFaces = Property("QVariantMap", _men_faces, notify=menChanged)

    @Slot(str)
    def findMan(self, words):
        self._find_man = words
        self.menChanged.emit()

    @Slot(str, result=bool)
    def knowsMan(self, name):
        """He is on the list already: then he is selected."""
        key = next((k for k in self._men_keys if plain(k.partition(":")[2]) == plain(name)), "")
        if key:
            self.select(key)
        return bool(key)

    @Slot(str, str)
    def addMan(self, name, url):
        if name and url:
            key = f"player-goal:{name}"
            self._new_man = key                        # selected as soon as the engine has it
            self._do("set", key=key, source="song", path=_path(url))

    @Slot(str)
    def removeMan(self, key):
        self._do("set", key=key, source="same")

    # ------------------------------------------------------------------ songs of the game, and of a folder
    def _ask_songs(self):
        self._do("songs", key=self._song_key, mine=self._mine)

    def _found_songs(self):
        return [x for x in self._songs if not self._find_song or fits(f"{x[1]} {x[2]}", self._find_song)]

    def _song_rows(self):
        return [{"place": x[0], "title": x[1].upper(), "artist": x[2].upper(), "long": length(x[3]), "seconds": x[3]} for x in self._found_songs()]

    def _song_info(self):
        x = self._lines.get(self._song_key, {})
        name = next((t[1] for g in self._leagues for t in g["teams"] if t[0] == x.get("team")), "") if x.get("moment") != "player-goal" else ""
        return {"key": self._song_key, "mine": self._mine, "folder": x.get("source") == "list" or self._mine, "title": "  ·  ".join(t for t in (x.get("name") or "ALL SONGS", name.upper()) if t),
                "count": f"{len(self._songs) - len(self._off)} OF {len(self._songs)} ON", "find": self._find_song}

    def _song_lines(self):
        v, out = self._view, [{"key": "", "name": "ALL SONGS", "songs": self._view.get("all", 0), "off": self._view.get("off", 0), "part": False}]
        return out + [{k: self._lines[key][k] for k in ("key", "name", "songs", "off", "part")} for g in self._groups for key in g["keys"] if key != "my-goal"] if v else []

    songRows = Property("QVariantList", _song_rows, notify=songsChanged)
    songLines = Property("QVariantList", _song_lines, notify=linesChanged)
    songInfo = Property("QVariantMap", _song_info, notify=songsChanged)
    switchesChanged = Signal()
    songsOff = Property("QVariantMap", lambda self: {p: True for p in self._off}, notify=switchesChanged)
    songCount = Property(str, lambda self: self._song_info()["count"], notify=switchesChanged)

    @Slot(str, bool)
    def showSongs(self, key, mine):
        if (key, mine) != (self._song_key, self._mine):
            self._song_key, self._mine, self._songs, self._off, self._find_song = key, mine, [], set(), ""
            self.songsChanged.emit()
            self.switchesChanged.emit()
        self._ask_songs()

    @Slot(str)
    def findSong(self, words):
        self._find_song = words
        self.songsChanged.emit()

    def _switch(self, places, on):
        (self._off.difference_update if on else self._off.update)(places)
        self.switchesChanged.emit()
        self._do("switch", places=places, on=on)

    @Slot(str)
    def toggleSong(self, place):
        self._switch([place], place in self._off)

    @Slot(bool)
    def switchAll(self, on):
        """The songs that are shown."""
        if places := [x[0] for x in self._found_songs()]:
            self._switch(places, on)

    @Slot(str)
    def hear(self, place):
        x = next((x for x in self._songs if x[0] == place), None)
        if x:
            self._do("hear", place=place, title=x[1], artist=x[2], seconds=x[3])

    # ------------------------------------------------------------------ what the player does
    @Slot()
    def enter(self):
        """The mode is opened: the engine starts, and lists the songs of the game the first time."""
        self._active = True
        self._do("game", root=str(self.presets.root()))

    @Slot()
    def leave(self):
        if self._active:
            self._active = False
            self._do("listen")

    def close(self):
        """The window closes. Music in a game that runs goes on."""
        self._ended = True
        if self._thread:
            self._jobs.put(None)
            self._thread.join(3)
        else:
            self.link.close()

    @Slot(str)
    def select(self, key):
        if key in self._lines and key != self._key():
            self._chosen[self._section] = key.partition(":")[0] + ":" if self._section == "teams" else key
            for g in self._team_groups if self._section == "teams" else self._groups:
                if key in g["keys"]:
                    self._last[self._section, g["name"]] = key.partition(":")[0]
            self.selectedChanged.emit()

    def _set(self, **more):
        self._do("set", key=self._key(), **more)

    @Slot(str, result=bool)
    def source(self, kind):
        """False: a file or folder has to be chosen first."""
        file, start = self._files.get(self._key(), ("", 0))
        if kind in ("song", "list"):
            path = Path(file)
            is_list = path.is_dir() or path.suffix.lower() in (".m3u", ".m3u8", ".pls")
            if not file or is_list != (kind == "list") or not path.exists():
                return False
            self._set(source=kind, path=file, **({"start": start} if kind == "song" else {}))
            return True
        self._set(source=kind)
        return True

    @Slot(str, str)
    def choose(self, kind, url):
        """A song file, a folder or a playlist file."""
        path = _path(url)
        if path:
            self._set(source=kind, path=path, **({"start": 0} if kind == "song" and path != self._lines.get(self._key(), {}).get("path") else {}))

    @Slot(str)
    def startAt(self, text):
        s = seconds(text)
        if s is not None and s != self._lines.get(self._key(), {}).get("start"):
            self._set(start=s)
        else:
            self.linesChanged.emit()                   # the old time again

    @Slot(int)
    def volume(self, percent):
        self._set(volume=max(10, min(150, percent)) / 100)

    @Slot(str, float)
    def fine(self, name, value):
        """fade_in, fade_out (seconds) or under_horn (1 = as loud as always)"""
        if name in ("fade_in", "fade_out", "under_horn"):
            self._set(**{name: round(value, 2)})

    @Slot(str)
    def plays(self, text):
        self._set(share=dict(PLAYS).get(text, 1.0))

    @Slot()
    def toggleShuffle(self):
        self._set(shuffle=not self._lines[self._key()]["shuffle"])

    @Slot()
    def toggleFresh(self):
        self._set(go_on=self._lines[self._key()]["fresh"])

    @Slot()
    def toggleGoalSong(self):
        self._set(goal_song=not self._lines[self._key()]["goal_song"])

    @Slot()
    def toggleHorn(self):
        """One moment of the horn on or off. On again: the file that it had, or as the goal horn."""
        x = self._lines[self._key()]
        if x["shows"] != "silent":
            self._set(source="silent")
        elif not self.source("song"):
            self._set(source="same" if self._inherited(x, self._lines) != "silent" else "game")

    @staticmethod
    def _inherited(x, lines):
        """What this line has when nothing is set for it: a moment for one team as for all teams, and that as the goal horn."""
        for key in ([x["moment"]] if x["team"] else []) + ([f"goal-horn:{x['team']}"] if x["team"] else []) + ["goal-horn"]:
            if (kind := lines.get(key, {}).get("source", "same")) != "same":
                return kind
        return "game"

    @Slot(str)
    def introVolume(self, text):
        self._set(intro_volume=int(text.split()[0]) / 100)

    @Slot()
    def toggleIntroHorn(self):
        self._set(no_intro_horn=not self._lines[self._key()]["no_intro_horn"])

    @Slot(str)
    def player(self, name):
        self._do("player", id=next((p["id"] for p in self._view.get("players", []) if p["name"].upper() == name), "auto"))

    @Slot()
    def toggleLog(self):
        self._do("log", on=not self._view.get("match_log"))

    @Slot()
    def openLogs(self):
        folder = self.folder / "match-logs"
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    @Slot()
    def listen(self):
        self._do("listen", key=self._key())

    @Slot(str)
    def listenTo(self, key):
        self._do("listen", key=key)

    @Slot(bool)
    def everywhere(self, mine):
        self._do("all", mine=mine, team=self._team if self._section == "teams" else "")

    @Slot()
    def undo(self):
        self._do("undo")

    # ------------------------------------------------------------------ START
    def used(self) -> bool:
        """Music of the player's own, as the settings on the disk say; before the first start of this mode those of the Music Manager.
        Also while the Music Manager is open: then START takes its music."""
        mine = self.folder / "config.json"
        try:
            d = json.loads((mine if mine.is_file() else FO.music_settings()).read_text(encoding="utf-8"))
            if d.get("off") or any(d.get("intro_horn_off", {}).values()) or any(c.get("source", "game") != "game" for c in d.get("events", {}).values()):
                return True
        except (OSError, ValueError, AttributeError):
            pass
        return bool(self._view.get("used")) or self._error.startswith(OPEN)

    def part(self, root: Path, title: str) -> Path | None:
        """The music's part of the patch file, for START (not in the window's thread); None = no music of one's own."""
        if not (self.folder / "config.json").is_file() and not FO.music_settings().is_file():
            return None
        try:
            path = self.link.ask("patch", root=str(root))["path"]
        except ML.Problem as e:
            if str(e).startswith(OPEN):                # it has the game's port, so it makes the music
                return FO.music_patch(self.presets.faceoff(), title)
            raise GP.Refused(str(e)) from e
        return Path(path) if path else None

    def keep(self, root: Path, start=False) -> Path | None:
        """The same for a game that may be started in Faceoff at any time. start: one was started now. None also while the Music Manager is open, which does this itself."""
        if not (self.folder / "config.json").is_file() and not FO.music_settings().is_file():
            return None
        try:
            path = self.link.ask("patch", root=str(root), start=start)["path"]
        except ML.Problem as e:
            if str(e).startswith(OPEN):
                return None
            raise GP.Refused(str(e)) from e
        return Path(path) if path else None
