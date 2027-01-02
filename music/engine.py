"""The music of NHL 27 Manager as a program of its own, without a window (music_manager.py does the work, everything beside it is as in
the NHL 27 Music Manager). It goes on while a game runs, also when the Manager is closed, and ends by itself soon after both are gone.

usage: engine.py --folder FOLDER [--port PORT]

FOLDER holds config.json, songs.json and state/ as in the Music Manager, and engine.json: {"pid", "port", "token"} of the engine that
runs. The Manager talks to it there, on this computer only (127.0.0.1): one JSON object per line, {"token": ..., "do": NAME, ...}, and one
line back, {"ok": true, ...} or {"ok": false, "error": TEXT}. What can be done: the methods of Engine that begin with do_."""
import argparse, json, os, random, secrets, shutil, socket, socketserver, sys, threading, time, traceback
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ffmpeg, game_patch, game_songs, match_log, music_manager, player
from events import ARENA, GO_ON, GROUPS, HINTS, HORNS, LABELS, LINE_OF, TRIGGERS, label, team_name
from sources import AUDIO, FRAME, RATE, Deck, GameDeck, find_tracks, title_and_artist
from speakers import Speakers

OWN = ("player", "song", "list")                # sources with settings of their own
SOURCES, FILES = ("player", "song", "list", "silent", "game"), ("song", "list", "silent", "game")
LISTS = (".m3u", ".m3u8", ".pls")
GOAL_SONG = ("goal-horn", "horn-overtime", "horn-shootout")       # one file with horn and goal song: where a goal song of the home team follows
ALONE = 20                                      # seconds without the Manager and without a game: the end
STARTED = 1800                                  # seconds a game may take after START (on Windows PLAY is pressed in Faceoff first)
FIELDS = ("source", "path", "start", "shuffle", "go_on", "share", "volume", "fade_in", "fade_out", "under_horn", "goal_song")


class Refused(Exception):
    """Said to the player as it is."""


def take_over(folder, old=None):
    """The first time: the settings of the Music Manager, which keeps its own. True: there were some."""
    old, config = old or music_manager.config_folder(), os.path.join(folder, "config.json")
    if os.path.exists(config) or os.path.abspath(old) == os.path.abspath(folder):
        return False
    try:
        with open(os.path.join(old, "config.json"), encoding="utf-8") as f:
            conf = json.load(f)
        events = {k: dict(c) for k, c in conf.get("events", {}).items()}
    except (OSError, ValueError, TypeError, AttributeError):
        return False
    whole = lambda p: os.path.join(old, os.path.expanduser(p))
    for c in events.values():
        if c.get("path"):
            c["path"] = whole(c["path"])
    conf["events"], conf["off"] = events, [whole(p) if os.path.splitext(p)[1].lower() in AUDIO else p for p in conf.get("off", [])]
    for name, there, here in ((conf.pop("songs", "songs.json"), "", "songs.json"), (conf.pop("state", "state"), "loudness.json", "state/loudness.json")):
        source, target = os.path.join(whole(name), there) if there else whole(name), os.path.join(folder, here)
        if os.path.isfile(source):
            os.makedirs(os.path.dirname(target), exist_ok=True); shutil.copyfile(source, target)
    write(config, conf)
    return True


def alive(folder):
    """Is there an engine for this folder already?"""
    try:
        with open(os.path.join(folder, "engine.json"), encoding="utf-8") as f:
            note = json.load(f)
        with socket.create_connection(("127.0.0.1", int(note["port"])), 2) as s:
            s.settimeout(5); s.sendall(json.dumps(dict(token=note["token"], do="here")).encode() + b"\n")
            return bool(json.loads(s.makefile("rb").readline())["ok"])
    except (OSError, ValueError, KeyError, TypeError):
        return False


def write(path, d, mode=0o666):
    tmp = f"{path}.{os.getpid()}.tmp"
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode), "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)


class Listen:
    """One song on the computer's own speakers, to hear it before the game does."""

    def __init__(self):
        self.key, self.stopped, self.lock = "", threading.Event(), threading.Lock()
        self.song, self.at = {}, 0.0            # what is heard, and how many seconds of it

    def play(self, key, process, song):
        self.stop()
        with self.lock:
            self.key, self.stopped, self.song, self.at = key, threading.Event(), song, 0.0
        threading.Thread(target=self.run, args=(process, self.stopped), daemon=True).start()

    def run(self, process, stopped):
        sink, sent = None, 0
        try:
            sink = Speakers().start()
            while not stopped.is_set() and (data := process.stdout.read(RATE // 10 * FRAME)):
                while sink.bytesFree() < len(data) and not stopped.wait(.02):
                    pass
                if not stopped.is_set():
                    sink.write(data); sent += len(data)
                    self.at = max(0, sent - sink.bufferSize() + sink.bytesFree()) / FRAME / RATE
            while not stopped.wait(.05) and sink.bytesFree() < sink.bufferSize():
                pass
        except (OSError, ValueError):           # no speakers
            pass
        finally:
            process.kill(); process.wait()
            if sink:
                sink.stop()
            with self.lock:
                if self.stopped is stopped:
                    self.key = ""

    def stop(self):
        self.stopped.set()
        self.key = ""


class Engine:
    def __init__(self, folder, port=None):
        self.folder = folder
        os.makedirs(folder, exist_ok=True)
        self.old = take_over(folder)
        self.m = music_manager.Manager(os.path.join(folder, "config.json"))
        if port:
            self.m.conf["port"] = port
        self.m.notes = match_log.MatchLog(os.path.join(folder, "match-logs"), self.m)
        self.m.notes.switch(self.m.conf.get("match_log", False))
        self.events, self.off = dict(self.m.conf["events"]), set(self.m.conf.get("off", []))
        self.lock, self.work, self.listen = threading.RLock(), threading.Event(), Listen()
        self.before = None                      # the settings before one of the two big buttons
        self.players, self.windows, self.seen, self.expected = [], 0, time.monotonic(), 0
        self.counts, self.counted, self.installer = {}, None, ffmpeg.Installer()
        self.token, self.server, self.ended, self.tried = secrets.token_hex(16), None, threading.Event(), threading.Event()

    # --- running

    def run(self):
        engine = self

        class Talk(socketserver.StreamRequestHandler):
            def handle(self):
                with engine.lock:
                    engine.windows += 1
                try:
                    while line := self.rfile.readline(1 << 20):
                        self.wfile.write(json.dumps(engine.answer(line), ensure_ascii=False).encode() + b"\n")
                except OSError:
                    pass
                finally:
                    with engine.lock:
                        engine.windows -= 1; engine.seen = time.monotonic()

        class Server(socketserver.ThreadingTCPServer):
            daemon_threads = True

        self.server = Server(("127.0.0.1", 0), Talk)
        note = os.path.join(self.folder, "engine.json")
        write(note, dict(pid=os.getpid(), port=self.server.server_address[1], token=self.token), 0o600)
        for job in (self.server.serve_forever, self.serve_game, self.apply_changes, self.look):
            threading.Thread(target=job, daemon=True).start()
        try:
            while not self.ended.wait(1):
                if self.needed():
                    self.seen = time.monotonic()
                elif time.monotonic() > self.seen + ALONE:
                    break
        except KeyboardInterrupt:
            pass
        try:
            with open(note, encoding="utf-8") as f:
                mine = json.load(f)["token"] == self.token
            if mine:                            # after the file is closed: Windows deletes no open file
                os.remove(note)
        except (OSError, ValueError, KeyError):
            pass
        self.listen.stop(); self.flush(); self.m.reset(); self.m.notes.close()          # the player goes back to the speakers

    def needed(self):
        """Is there a Manager or a game? A game that was started may take long, but once it has come nothing more is waited for after it."""
        if self.m.conn:
            self.expected = 0
        return bool(self.windows or self.m.conn or self.m.reading is not None or time.monotonic() < self.expected)

    def serve_game(self):
        while True:                             # the port can be taken by the Music Manager: again when that is closed
            with socket.socket() as s:
                if sys.platform != "win32":
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                try:
                    s.bind(("127.0.0.1", int(self.m.conf["port"]))); self.m.error = ""
                except OSError:
                    self.m.error = "The port is in use"
            self.tried.set()
            if not self.m.error:
                try:
                    self.m.serve()
                except Exception:               # noqa: BLE001  without this nothing would listen for the game any more
                    traceback.print_exc()
            time.sleep(2)

    def look(self):
        """The music players that are open. Asked beside everything else, because it can take a moment."""
        b = player.backend()
        while True:
            if "FFmpeg" in self.m.missing and not self.m.error and self.installer.state != "running" and ffmpeg.there():
                self.m.apply()                  # it is there now: the player's own files play
            if b and self.windows:
                try:
                    self.players = b.players()
                except Exception:               # noqa: BLE001  a player that just closes must not end this
                    self.players = []
            time.sleep(1.5)

    def change(self):
        self.work.set()

    def apply_changes(self):
        while True:
            self.work.wait(); time.sleep(.3)    # several changes in a row are one
            self.flush()

    def flush(self):
        with self.m.applying:
            pass                                # one that runs now finishes first
        if self.work.is_set():
            self.work.clear()
            with self.lock:
                self.events = {k: c for k, c in self.events.items() if c.get("source", "game") != "game" or ":" in k or k in LINE_OF}
                events, off = dict(self.events), sorted(self.off)
            self.m.apply(None, events, off)

    def answer(self, line):
        try:
            d = json.loads(line)
            if not secrets.compare_digest(str(d.pop("token", "")), self.token):
                return dict(ok=False, error="not allowed")
            job = getattr(self, "do_" + str(d.pop("do", "")), None)
            return dict(ok=True, **(job(**d) or {})) if job else dict(ok=False, error="unknown")
        except (Refused, game_patch.PatchError) as e:
            return dict(ok=False, error=str(e))
        except (ValueError, TypeError, KeyError, AttributeError, OSError) as e:
            return dict(ok=False, error=f"{type(e).__name__}: {e}")

    # --- what the Manager sees

    def count(self, key):
        """(songs of the game on this line, those of them that are off)"""
        m = self.m
        if self.counted is not m.songs:
            self.counts, self.counted = {}, m.songs
        if key not in self.counts:
            self.counts[key] = [s["places"][0] for s in m.in_game(key)]
        songs = self.counts[key]
        return len(songs), sum(s in self.off for s in songs)

    def line(self, key):
        m, (moment, _, team) = self.m, key.partition(":")
        c = self.events.get(key)
        kind = c.get("source", "game") if c else "same" if team or moment in LINE_OF else "game"
        c, songs, off = c or {}, *self.count(key)
        out = dict(key=key, moment=moment, team=team, name=team if moment == "player-goal" else LABELS[moment], source=kind, path=c.get("path", ""), file=os.path.basename(c.get("path", "").rstrip("/\\")),
                   start=float(c.get("start", 0)), shuffle=bool(c.get("shuffle")), fresh=not c.get("go_on", moment in GO_ON), share=float(c.get("share", 1)), volume=round(100 * float(c.get("volume", 1))),
                   songs=songs, off=off, thing="horn" if moment in ("goal-horn", *HORNS) else "sound" if moment in ("organ", "x-factor", "hut") else "song", sources=list(FILES if moment in TRIGGERS else SOURCES),
                   teams=sorted((k.split(":")[1] for k in self.events if k.startswith(key + ":")), key=team_name) if not team else [], problem=m.problems.get(key, ""), own_songs=0, own_off=0)
        out["changed"] = m.changed.get(key, 0)
        line = LINE_OF.get(moment, (moment,))[0]
        out.update(fade_in=float(c.get("fade_in", 0)), fade_out=float(c.get("fade_out", music_manager.usual_fade(moment))), under_horn=float(c.get("under_horn", music_manager.DIP)),
                   can_fade=music_manager.usual_fade(moment) > 0, can_dip=line in music_manager.OPENING, goal_song=bool(c.get("goal_song")), no_intro_horn=bool(m.conf.get("intro_horn_off", {}).get(team, m.conf.get("intro_horn_off", {}).get("", False))), can_quiet_intro=moment == "goal-horn", intro_volume="%d %%" % round(100 * m.conf.get("intro_horn_volume", {}).get(team, m.conf.get("intro_horn_volume", {}).get("", 1))), can_goal_song=moment in GOAL_SONG and kind in ("song", "list"), part=moment in LINE_OF, can_switch=moment in HORNS, part_of=[LABELS[x] for x in LINE_OF.get(moment, ())], hint=HINTS.get(moment, ""))
        out["team_keys"], out["teams"] = out["teams"], [team_name(t) for t in out["teams"]]
        if kind == "list":
            found = m.found.get(out["path"]) or []
            lost = len(m.left_out.get(out["path"], []))
            out["own_songs"], out["own_off"] = len(found), sum(t in self.off for t in found)
            if lost and not out["problem"]:
                out["problem"] = f"{lost} song{'s' * (lost > 1)} of the playlist not found"
        return out

    def lines(self, team=""):
        groups = [dict(name=g, lines=[self.line(f"{e}:{team}" if team else e) for e in events if not team or e in ARENA]) for g, events in GROUPS.items()]
        return [g for g in groups if g["lines"]]

    def do_page(self, team=""):
        """What the pages of the Manager show: do_view, the lines of one team, and those of single players."""
        with self.lock:
            out, own = self.do_view(), {}
            for k in self.events:
                moment, _, t = k.partition(":")
                if t and moment != "player-goal":
                    own[t] = own.get(t, 0) + 1
            i = self.installer
            out["ffmpeg"] = dict(way=i.way, state=i.state, text=i.text, command=ffmpeg.command() if i.way == "copy" else "", page=ffmpeg.PAGE) if "FFmpeg" in self.m.missing else {}
            return dict(out, team=self.lines(team) if team else [], men=[self.line(k) for k in self.events if k.startswith("player-goal:")], own=own, all=sum(bool(self.m.keys[s["id"]]) for s in self.m.songs), off=sum(s["places"][0] in self.off for s in self.m.songs if self.m.keys[s["id"]]))

    def do_teams(self):
        """Every team of the game by league, and the names of its players. Long, so it is asked for only when "list" in do_page is new."""
        m, leagues, own = self.m, {}, {}
        full = {t["key"]: t["name"] for t in m.teams}          # as the game has it: the window finds the logo by it
        for t in m.teams:
            leagues.setdefault(t["league"], []).append(t["key"])
        if not leagues:                         # a list without teams: the clubs with a goal song and an intro
            for keys in m.keys.values():
                for k in keys[:-1]:
                    own.setdefault(k.split(":")[1], set()).add(k.split(":")[0])
            leagues["NHL"] = sorted((t for t, e in own.items() if len(e) > 1), key=team_name)
        return dict(leagues=[dict(name=n, teams=[[t, team_name(t), full.get(t, "")] for t in teams]) for n, teams in leagues.items() if teams], men=[x for x in m.men if not x[0].startswith("SDB_")])

    def do_songs(self, key="", mine=False):
        """The songs of a line: [place or path, title, artist, seconds, is on]. mine: of the folder or playlist that plays there. No key: all of the game."""
        m = self.m
        if key:
            self.check(key)
        if mine:
            self.flush()
            path, out = self.events.get(key, {}).get("path", ""), []
            for t in find_tracks(m.at(path)) if path else []:
                if info := m.library.info(t):
                    out.append([t, *title_and_artist(info), info.get("seconds", 0), t not in self.off])
            return dict(list=out)
        out = []
        for s in m.in_game(key) if key else [s for s in m.songs if m.keys[s["id"]]]:
            title, _, artist = m.title(s).partition(" - ")
            out.append([s["places"][0], title, artist, s.get("seconds", 0), s["places"][0] not in self.off])
        return dict(list=out)

    def do_switch(self, places, on):
        """Single songs on or off, of the game or the player's own."""
        self.free()
        if not isinstance(places, list) or not all(isinstance(p, str) for p in places):
            raise Refused("There is no such song")
        with self.lock:
            (self.off.difference_update if on else self.off.update)(places); self.change()

    def do_view(self, team=""):
        """What plays when, for all teams or for one."""
        m, playing = self.m, self.m.playing
        now = None
        if playing:
            key, title, own = playing
            now = dict(key=key, line=label(key), title=title or "", own=bool(own))
        p = m.player
        state = (p.state if p else None) or next((x for x in self.players if m.conf["player"] in ("auto", x["id"]) and x["status"] == "Playing"), None) or {}
        with self.lock:
            return dict(groups=self.lines(team), list=id(m.songs), home_key=m.home or "", heard_song=dict(self.listen.song, at=round(self.listen.at, 1)) if self.listen.key else {}, error=m.error, connected=bool(m.conn), playing=now, reading=m.reading, songs=len(m.songs), root=m.root,
                        list_problem=m.list_problem, missing=list(m.missing), home=team_name(m.home) if m.home else "", players=[dict(id=x["id"], name=x["name"]) for x in self.players],
                        player=m.conf["player"], heard=state.get("title", ""), undo=self.before is not None, listening=self.listen.key, used=self.used(), took_over=self.old,
                        match_log=self.m.notes.on)

    def used(self):
        return bool(self.off) or any(self.m.conf.get("intro_horn_off", {}).values()) or any(c.get("source", "game") != "game" for c in self.events.values())

    # --- what the Manager changes

    def free(self):
        self.tried.wait(5)
        if self.m.error:
            raise Refused("The Music Manager is open: close it first")

    def check(self, key):
        moment, colon, team = key.partition(":")
        if moment == "player-goal":             # first and last name, as the game has them
            if " " not in team.strip() or ":" in team:
                raise Refused("First and last name")
        elif moment not in LABELS or colon and (not team or moment not in ARENA):
            raise Refused("There is no such line")
        return moment

    def choice(self, name, team, value, usual):
        """One more choice for a team, "" = for all. The same as without it: the team has none of its own, and follows the one for all again."""
        had = {k: v for k, v in self.m.conf.get(name, {}).items() if k != team}
        return had if value == (had.get("", usual) if team else usual) else {**had, team: value}

    def do_set(self, key, **c):
        """A line: source and the settings that belong to it. source "same" = as set for all teams."""
        self.free()
        moment = self.check(key)
        with self.lock:
            if moment == "goal-horn" and "no_intro_horn" in c:   # each team's own choice; "" = all teams without one
                team = key.partition(":")[2]
                self.m.conf["intro_horn_off"] = self.choice("intro_horn_off", team, bool(c["no_intro_horn"]), False)
                self.change()
                return
            if moment == "goal-horn" and "intro_volume" in c:
                team = key.partition(":")[2]
                self.m.conf["intro_horn_volume"] = self.choice("intro_horn_volume", team, max(.5, min(2.0, float(c["intro_volume"]))), 1)
                self.m.save()
                return
            old = self.events.get(key, {})
            new = {**old, **{k: v for k, v in c.items() if k in FIELDS}}
            kind = new.get("source", "game")
            if kind not in ("same", *(FILES if moment in TRIGGERS else SOURCES)):
                raise Refused("This line cannot have that")
            if kind in ("song", "list"):
                path = new.get("path", "")
                is_list = os.path.isdir(path) or os.path.splitext(path)[1].lower() in LISTS
                if not path or is_list != (kind == "list") or kind == "song" and os.path.splitext(path)[1].lower() not in AUDIO:
                    raise Refused("Not a folder or playlist" if kind == "list" else "Not a song file")
            out = dict(source=kind)
            if kind in ("song", "list"):
                out["path"] = new["path"]
            if kind == "song" and float(new.get("start", 0)) > 0:
                out["start"] = float(new["start"])
            if kind == "list" and new.get("shuffle"):
                out["shuffle"] = True
            if kind == "player" and "go_on" in new and bool(new["go_on"]) != (moment in GO_ON):
                out["go_on"] = bool(new["go_on"])
            if kind in ("song", "list") and moment in GOAL_SONG and new.get("goal_song"):
                out["goal_song"] = True         # horn and goal song in one file
            if kind in OWN and not .999 < (share := max(.01, min(1.0, float(new.get("share", 1))))):
                out["share"] = share
            if kind in OWN and (volume := max(.1, min(1.5, round(float(new.get("volume", 1)), 2)))) != 1:
                out["volume"] = volume
            if kind in OWN:
                for name, usual, most in (("fade_in", 0, 5), ("fade_out", music_manager.usual_fade(moment), 5), ("under_horn", music_manager.DIP, 1)):
                    if name in new and (x := max(0.0, min(most, round(float(new[name]), 2)))) != usual:
                        out[name] = x
            self.before = None
            if kind == "same" and key.startswith("player-goal:"):
                self.before = dict(self.events)         # a player is taken off the list: can be undone
            if kind == "same":
                self.events.pop(key, None)
            else:
                self.events[key] = out
            self.change()

    def do_all(self, mine, team=""):
        """The player on every line for music, or everything as the game has it."""
        self.free()
        with self.lock:
            before = dict(self.events)
            for key in (f"{e}:{team}" if team else e for events in GROUPS.values() for e in events if not team or e in ARENA):
                if not mine:
                    self.events.pop(key, None)
                elif key.partition(":")[0] not in (*TRIGGERS, *LINE_OF) and self.events.get(key, {}).get("source") != "player":
                    self.events[key] = dict(source="player")
            if self.events != before:
                self.before = before; self.change()

    def do_undo(self):
        self.free()
        with self.lock:
            if self.before is not None:
                self.events, self.before = self.before, None; self.change()

    def do_player(self, id):
        self.free()
        self.m.apply(str(id))

    def do_log(self, on):
        """The match log, on or off: from now on, also in the middle of a game."""
        self.free()
        with self.m.lock:
            self.m.conf["match_log"] = bool(on)
            self.m.notes.switch(on)
        self.m.save()

    def do_hear(self, place, title="", artist="", seconds=0):
        """One song of a song list. The same once more: stop."""
        again = self.listen.key == place
        self.listen.stop()
        if again:
            return
        mine = os.path.isabs(place)
        self.hear(place, Deck(self.m.library, [place]) if mine else GameDeck(self.m.root, {place: s for s in self.m.songs if s["places"][0] == place}), place, title, artist, seconds)

    def hear(self, key, deck, track, title, artist, seconds):
        try:
            got = deck.begin(track)
        except OSError:
            got = None
        if not got:
            raise Refused("FFmpeg is missing" if not ffmpeg.there() else "This song cannot be played")
        self.listen.play(key, got[0], dict(title=title, artist=artist, seconds=seconds))

    def do_listen(self, key=""):
        """The file of a line, or a song of its folder. Without a line, or the same once more: stop."""
        again = not key or self.listen.key == key
        self.listen.stop()
        c = {} if again else self.events.get(key, {})
        if c.get("source") not in ("song", "list"):
            return
        tracks = [t for t in find_tracks(self.m.at(c["path"])) if c["source"] == "song" or t not in self.off]
        if not tracks:
            raise Refused("No playable file")
        track = random.choice(tracks) if c.get("shuffle") else tracks[0]
        self.flush(); self.m.library.wait(5)    # just chosen: how loud is it?
        info = self.m.library.info(track) or dict(name=os.path.basename(track))
        self.hear(key, Deck(self.m.library, [track], start=c.get("start", 0)), track, *title_and_artist(info), max(0, info.get("seconds", 0) - c.get("start", 0)))

    def do_game(self, root, again=False):
        """The player's copy of the game. Its songs are listed when that was not done yet, or for another game."""
        m = self.m
        if m.reading is None and (again or m.list_problem or os.path.realpath(m.root) != os.path.realpath(root)):
            threading.Thread(target=m.read_game, args=(root,), daemon=True).start()

    def do_patch(self, root, start=True):
        """What has to be put into the game. No path: the player uses no music of their own. start: a game is started now."""
        self.free()
        self.flush()
        if not self.used():
            return dict(path="")
        path = os.path.join(self.folder, "nhl27-music.json")
        game_patch.update(root, path, self.m.conf["port"])
        if start:
            self.expected = time.monotonic() + STARTED
        return dict(path=path)

    def do_install(self):
        """Windows: FFmpeg by winget, after a click. do_page says how it goes."""
        if self.installer.way == "winget":
            self.installer.start()

    def do_here(self):
        return dict(pid=os.getpid(), version=self.m.notes.version)

    def do_end(self):
        self.ended.set()


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--folder", required=True); a.add_argument("--port", type=int)
    a = a.parse_args(argv)
    if sys.stdout is None:                      # Windows without a console
        sys.stdout = sys.stderr = open(os.devnull, "w")
    for out in (sys.stdout, sys.stderr):        # engine.log. Windows would write it in an old character set, and a title with a letter that is not in there would end the music
        if hasattr(out, "reconfigure"):
            out.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    if alive(os.path.abspath(a.folder)):
        return 0
    os.environ["NHL27_MUSIC_FOLDER"] = os.path.abspath(a.folder)       # for the helper that hears the player on Windows
    Engine(os.path.abspath(a.folder), a.port).run()
    return 0


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    os._exit(code)                              # threads that wait for a song or the game do not hold it up
