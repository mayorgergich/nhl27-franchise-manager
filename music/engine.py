"""The music of NHL 27 Manager as a program of its own, without a window (music_manager.py does the work, everything beside it is as in
the NHL 27 Music Manager). It goes on while a game runs, also when the Manager is closed, and ends by itself soon after both are gone.

usage: engine.py --folder FOLDER [--port PORT]

FOLDER holds config.json, songs.json and state/ as in the Music Manager, and engine.json: {"pid", "port", "token"} of the engine that
runs. The Manager talks to it there, on this computer only (127.0.0.1): one JSON object per line, {"token": ..., "do": NAME, ...}, and one
line back, {"ok": true, ...} or {"ok": false, "error": TEXT}. What can be done: the methods of Engine that begin with do_."""
import argparse, json, os, random, secrets, shutil, socket, socketserver, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import game_patch, game_songs, music_manager, player
from events import ARENA, GO_ON, GROUPS, LABELS, TRIGGERS, label, team_name
from sources import AUDIO, FRAME, RATE, Deck, find_tracks
from speakers import Speakers

OWN = ("player", "song", "list")                # sources with settings of their own
SOURCES, FILES = ("player", "song", "list", "silent", "game"), ("song", "list", "silent", "game")
LISTS = (".m3u", ".m3u8", ".pls")
ALONE = 20                                      # seconds without the Manager and without a game: the end
STARTED = 300                                   # seconds a game may take after START (on Windows PLAY is pressed in Faceoff first)
FIELDS = ("source", "path", "start", "shuffle", "go_on", "share", "volume")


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

    def play(self, key, process):
        self.stop()
        with self.lock:
            self.key, self.stopped = key, threading.Event()
        threading.Thread(target=self.run, args=(process, self.stopped), daemon=True).start()

    def run(self, process, stopped):
        sink = None
        try:
            sink = Speakers().start()
            while not stopped.is_set() and (data := process.stdout.read(RATE // 10 * FRAME)):
                while sink.bytesFree() < len(data) and not stopped.wait(.02):
                    pass
                if not stopped.is_set():
                    sink.write(data)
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
        self.events, self.off = dict(self.m.conf["events"]), set(self.m.conf.get("off", []))
        self.lock, self.work, self.listen = threading.RLock(), threading.Event(), Listen()
        self.before = None                      # the settings before one of the two big buttons
        self.players, self.windows, self.seen, self.expected = [], 0, time.monotonic(), 0
        self.counts, self.counted = {}, None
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
                if self.windows or self.m.conn or self.m.reading is not None or time.monotonic() < self.expected:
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
        self.listen.stop(); self.flush(); self.m.reset()          # the player goes back to the speakers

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
                self.m.serve()
            time.sleep(2)

    def look(self):
        """The music players that are open. Asked beside everything else, because it can take a moment."""
        b = player.backend()
        while b:
            if self.windows:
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
                self.events = {k: c for k, c in self.events.items() if c.get("source", "game") != "game" or ":" in k}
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
        kind = c.get("source", "game") if c else "same" if team else "game"
        c, songs, off = c or {}, *self.count(key)
        out = dict(key=key, moment=moment, team=team, name=LABELS[moment], source=kind, path=c.get("path", ""), file=os.path.basename(c.get("path", "").rstrip("/\\")),
                   start=float(c.get("start", 0)), shuffle=bool(c.get("shuffle")), fresh=not c.get("go_on", moment in GO_ON), share=float(c.get("share", 1)), volume=round(100 * float(c.get("volume", 1))),
                   songs=songs, off=off, thing="horn" if moment == "goal-horn" else "sound" if moment in ("organ", "x-factor", "hut") else "song", sources=list(FILES if moment in TRIGGERS else SOURCES),
                   teams=sorted((k.split(":")[1] for k in self.events if k.startswith(key + ":")), key=team_name) if not team else [], problem=m.problems.get(key, ""), own_songs=0)
        out["teams"] = [team_name(t) for t in out["teams"]]
        if kind == "list":
            found = m.found.get(out["path"]) or []
            lost = len(m.left_out.get(out["path"], []))
            out["own_songs"] = len(found)
            if lost and not out["problem"]:
                out["problem"] = f"{lost} song{'s' * (lost > 1)} of the playlist not found"
        return out

    def do_view(self, team=""):
        """Everything one page shows."""
        m, playing = self.m, self.m.playing
        now = None
        if playing:
            key, title, own = playing
            now = dict(key=key, line=label(key), title=title or "", own=bool(own))
        p = m.player
        state = (p.state if p else None) or next((x for x in self.players if m.conf["player"] in ("auto", x["id"]) and x["status"] == "Playing"), None) or {}
        with self.lock:
            groups = [dict(name=g, lines=[self.line(f"{e}:{team}" if team else e) for e in events if not team or e in ARENA]) for g, events in GROUPS.items()]
            return dict(groups=[g for g in groups if g["lines"]], error=m.error, connected=bool(m.conn), playing=now, reading=m.reading, songs=len(m.songs), root=m.root,
                        list_problem=m.list_problem, missing=list(m.missing), home=team_name(m.home) if m.home else "", players=[dict(id=x["id"], name=x["name"]) for x in self.players],
                        player=m.conf["player"], heard=state.get("title", ""), undo=self.before is not None, listening=self.listen.key, used=self.used(), took_over=self.old)

    def used(self):
        return bool(self.off) or any(c.get("source", "game") != "game" for c in self.events.values())

    # --- what the Manager changes

    def free(self):
        self.tried.wait(5)
        if self.m.error:
            raise Refused("The Music Manager is open: close it first")

    def check(self, key):
        moment, colon, team = key.partition(":")
        if moment not in LABELS or colon and (not team or moment not in (*ARENA, "player-goal")):
            raise Refused("There is no such line")
        return moment

    def do_set(self, key, **c):
        """A line: source and the settings that belong to it. source "same" = as set for all teams."""
        self.free()
        moment = self.check(key)
        with self.lock:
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
            if kind in OWN and not .999 < (share := max(.01, min(1.0, float(new.get("share", 1))))):
                out["share"] = share
            if kind in OWN and (volume := max(.1, min(1.5, round(float(new.get("volume", 1)), 2)))) != 1:
                out["volume"] = volume
            self.before = None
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
                elif key.partition(":")[0] not in TRIGGERS and self.events.get(key, {}).get("source") != "player":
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
        try:
            got = Deck(self.m.library, [track], start=c.get("start", 0)).begin(track)
        except OSError:
            got = None
        if not got:
            raise Refused("FFmpeg is missing" if not music_manager.has_ffmpeg() else "This song cannot be played")
        self.listen.play(key, got[0])

    def do_game(self, root, again=False):
        """The player's copy of the game. Its songs are listed when that was not done yet, or for another game."""
        m = self.m
        if m.reading is None and (again or m.list_problem or os.path.realpath(m.root) != os.path.realpath(root)):
            threading.Thread(target=m.read_game, args=(root,), daemon=True).start()

    def do_patch(self, root):
        """Before the game is started: what has to be put into it. No path: the player uses no music of their own."""
        self.free()
        self.flush()
        if not self.used():
            return dict(path="")
        path = os.path.join(self.folder, "nhl27-music.json")
        game_patch.update(root, path, self.m.conf["port"])
        self.expected = time.monotonic() + STARTED
        return dict(path=path)

    def do_here(self):
        return dict(pid=os.getpid())

    def do_end(self):
        self.ended.set()


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--folder", required=True); a.add_argument("--port", type=int)
    a = a.parse_args(argv)
    if sys.stdout is None:                      # Windows without a console
        sys.stdout = sys.stderr = open(os.devnull, "w")
    if alive(os.path.abspath(a.folder)):
        return 0
    Engine(os.path.abspath(a.folder), a.port).run()
    return 0


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    os._exit(code)                              # threads that wait for a song or the game do not hold it up
