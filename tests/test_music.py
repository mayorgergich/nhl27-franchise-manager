"""The music engine as a program of its own (music/engine.py) and the way to it (nhl27core/musiclink.py). Its own folders and ports, a
stand-in game, and never a music player or the speakers."""
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.append(str(Path(__file__).resolve().parents[1] / "music"))

from nhl27core import musiclink as ML  # noqa: E402

GAME = os.environ.get("NHL27FM_TEST_GAME", "")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def until(what, sec=20):
    end = time.time() + sec
    while time.time() < end:
        if got := what():
            return got
        time.sleep(.05)
    raise AssertionError("waited too long")


class StandIn:
    """As much of the game as is needed: it connects and hears which songs are replaced."""

    def __init__(self, port):
        self.s = until(lambda: self.reach(port))
        self.s.settimeout(20)
        self.s.sendall(b"NHLMUSIC" + struct.pack("<I", 1))
        assert self.get(12)[:8] == b"NHLMUSIC"
        self.rules = {}

    @staticmethod
    def reach(port):
        try:
            return socket.create_connection(("127.0.0.1", port), 2)
        except OSError:
            return None

    def get(self, n):
        out = b""
        while len(out) < n:
            part = self.s.recv(n - len(out))
            if not part:
                raise ConnectionError
            out += part
        return out

    def until_rules(self, good, sec=20):
        end = time.time() + sec
        while time.time() < end:
            size, kind = struct.unpack("<IB", self.get(5))
            data = self.get(size - 1)
            if kind == 2:
                self.rules = {song: act for song, act, _cue in struct.iter_unpack("<III", data)}
                if good(self.rules):
                    return self.rules
        raise AssertionError(self.rules)


class Engine(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name).resolve()
        old = {k: os.environ.get(k) for k in ("XDG_CONFIG_HOME", "APPDATA")}
        os.environ.update(XDG_CONFIG_HOME=str(self.d / "cfg"), APPDATA=str(self.d / "cfg"))       # never the player's own Music Manager
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.update({k: v}) for k, v in old.items()])
        self.port, self.folder = free_port(), self.d / "music"
        self.link = ML.Link(self.folder, self.port)
        self.addCleanup(self.end)
        (self.d / "horn.wav").write_bytes(b"RIFF" + struct.pack("<I", 36 + 96000) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 48000, 96000, 2, 16) + b"data" + struct.pack("<I", 96000) + bytes(
            b for i in range(24000) for b in struct.pack("<hh", 9000, -9000)))

    def end(self):
        try:
            if (self.folder / "engine.json").exists():
                self.link.ask("end")
                until(lambda: not (self.folder / "engine.json").exists())
                until(self.log_is_free)
        except ML.Problem:
            pass
        self.link.close()

    def log_is_free(self):
        """Windows deletes a file only when nobody has it open: the engine has really ended."""
        try:
            (self.folder / "engine.log").unlink(missing_ok=True)
            return True
        except PermissionError:
            return False

    def songs(self):
        """A song list as the engine makes it from the game, with a few songs."""
        self.folder.mkdir(exist_ok=True)
        places = ["sound/sfx_fb/arena/goalhorn/nhl_audio_goalhorn_wave#1", "sound/music_fb/be/gameendwin/a", "sound/music_fb/be/gameendwin/b", "sound/music_fb/be/offplayorgan/c"]
        (self.folder / "songs.json").write_text(json.dumps(dict(root=str(self.d), version=4, game="", players=[["Alex Example", "Vancouver"], ["SDB_CLASS 1", ""]], teams=[dict(id=1, key="vancouver", name="Vancouver", league="NHL")],
            songs=[dict(id=i, places=[p], title="", artist="", keys=[["%016x" % (i + 1), 1, 0]], blocks=3) for i, p in enumerate(places)])))

    def line(self, key):
        team = key.partition(":")[2]
        return next(x for g in self.link.ask("view", team=team)["groups"] for x in g["lines"] if x["key"] == key)

    def saved(self):
        return json.loads((self.folder / "config.json").read_text(encoding="utf-8"))["events"]

    def test_lines_are_set_and_saved(self):
        v = self.link.ask("view")
        self.assertEqual([g["name"] for g in v["groups"]], ["Introductions", "Play", "Penalties", "Goals for", "Goals against", "Breaks and end", "Menus and more"])
        self.assertEqual((v["connected"], v["used"], v["error"], v["took_over"], sum(len(g["lines"]) for g in v["groups"])), (False, False, "", False, 45))
        self.assertEqual(self.link.ask("patch", root=str(self.d))["path"], "")                     # nothing of one's own: the game stays as it is
        self.link.ask("set", key="organ", source="silent")
        self.link.ask("set", key="stoppage", source="player", share=.5, volume=1.2)
        self.link.ask("set", key="win", source="song", path=str(self.d / "horn.wav"), start=12.5)
        x = self.line("win")
        self.assertEqual((x["source"], x["file"], x["start"], x["volume"], x["share"]), ("song", "horn.wav", 12.5, 100, 1))
        want = {"organ": {"source": "silent"}, "stoppage": {"source": "player", "share": .5, "volume": 1.2}, "win": {"source": "song", "path": str(self.d / "horn.wav"), "start": 12.5}}
        until(lambda: (self.folder / "config.json").exists() and self.saved() == want)
        self.link.ask("set", key="win", start=0, volume=.8)                                        # one thing changes, the rest stays
        self.assertEqual((self.line("win")["start"], self.line("win")["volume"], self.line("win")["file"]), (0, 80, "horn.wav"))
        for bad in (dict(key="goal-horn", source="player"), dict(key="win", source="song", path=str(self.d)), dict(key="win", source="list", path=str(self.d / "horn.wav")),
                    dict(key="nothing", source="silent"), dict(key="menu:vancouver", source="silent")):
            with self.assertRaises(ML.Problem):
                self.link.ask("set", **bad)
        self.link.ask("set", key="win:vancouver", source="silent")
        self.assertEqual((self.line("win")["teams"], self.line("win:vancouver")["source"], self.line("loss:vancouver")["source"]), (["Vancouver"], "silent", "same"))

    def test_the_two_big_buttons_and_undo(self):
        self.link.ask("set", key="goal-horn", source="silent")
        self.link.ask("all", mine=True)
        self.assertEqual([self.line(k)["source"] for k in ("menu", "win", "goal-horn", "organ")], ["player", "player", "silent", "game"])
        self.link.ask("all", mine=False)
        self.assertFalse(self.link.ask("view")["used"])
        self.link.ask("undo")
        self.assertEqual(self.line("win")["source"], "player")
        self.assertFalse(self.link.ask("view")["undo"])

    def test_the_settings_of_the_music_manager_come_along(self):
        old = self.d / "cfg/nhl27-music-manager"
        (old / "state").mkdir(parents=True)
        (old / "mine").mkdir()
        conf = dict(port=self.port, player="auto", volumes=2, own_music=True, horns={"a": "boston"}, off=["sound/music_fb/x"], events={"win": {"source": "list", "path": "mine", "shuffle": True}})
        (old / "config.json").write_text(json.dumps(conf))
        (old / "songs.json").write_text('{"songs": []}')
        (old / "state/loudness.json").write_text("{}")
        before = {p: p.read_bytes() for p in old.rglob("*") if p.is_file()}
        self.assertTrue(self.link.ask("view")["took_over"])
        x = self.line("win")
        self.assertEqual((x["source"], Path(x["path"]), x["shuffle"]), ("list", old / "mine", True))
        now = json.loads((self.folder / "config.json").read_text())
        self.assertEqual((now["horns"], now["off"]), ({"a": "boston"}, ["sound/music_fb/x"]))
        self.assertTrue((self.folder / "songs.json").exists() and (self.folder / "state/loudness.json").exists())
        self.link.ask("set", key="win", source="silent")
        until(lambda: self.saved() == {"win": {"source": "silent"}})
        self.assertEqual({p: p.read_bytes() for p in old.rglob("*") if p.is_file()}, before)       # the old ones are as they were

    def test_fades_and_moments(self):
        song = str(self.d / "horn.wav")
        self.link.ask("set", key="goal-home", source="song", path=song, fade_in=1, fade_out=3)
        self.link.ask("set", key="team-intro", source="song", path=song, under_horn=.5, fade_out=1.5)
        x = self.line("power-play")
        self.assertEqual((x["source"], x["part"], x["part_of"][0], x["sources"][0]), ("same", True, "Whistles", "player"))
        self.assertEqual(self.line("goal-tying")["sources"][0], "song")                            # a goal: a file, never the player
        self.link.ask("set", key="goal-tying", source="game")                                      # the game's own, though the goal song is set
        self.link.ask("set", key="power-play:vancouver", source="silent")
        want = {"goal-home": {"source": "song", "path": song, "fade_in": 1.0, "fade_out": 3.0}, "team-intro": {"source": "song", "path": song, "under_horn": .5}, "goal-tying": {"source": "game"}, "power-play:vancouver": {"source": "silent"}}
        until(lambda: (self.folder / "config.json").exists() and self.saved() == want)
        self.assertEqual(self.saved(), want)
        self.assertEqual([self.line("goal-horn")[k] for k in ("can_fade", "can_dip", "fade_out")], [False, False, 0])
        self.assertFalse(self.line("goal-horn")["can_goal_song"])                                  # only a file or folder can be horn and goal song in one
        self.link.ask("set", key="goal-horn", source="song", path=song, goal_song=True)
        self.link.ask("set", key="goal-home", goal_song=True)
        self.assertEqual([self.line(k)[x] for k in ("goal-horn", "goal-home") for x in ("can_goal_song", "goal_song")], [True, True, False, False])
        self.link.ask("set", key="goal-horn", volume=.5)
        self.assertTrue(self.line("goal-horn")["goal_song"])
        self.link.ask("set", key="goal-horn", source="game")
        self.assertFalse(self.line("goal-horn")["goal_song"])
        for key in ("goal-tying", "power-play:vancouver"):
            self.link.ask("set", key=key, source="same")
        self.link.ask("set", key="goal-home", fade_in=99, fade_out=-4)
        x = self.line("goal-home")
        self.assertEqual((x["fade_in"], x["fade_out"]), (5, 0))
        self.assertEqual(self.line("goal-tying")["source"], "same")

    def test_the_horn_in_the_team_intro(self):
        file = self.folder / "config.json"
        conf = lambda: json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
        get = lambda key: [self.line(key)[k] for k in ("can_quiet_intro", "no_intro_horn", "intro_volume")]
        self.assertEqual(get("goal-horn"), [True, False, "100 %"])
        self.assertFalse(self.line("goal-home")["can_quiet_intro"])
        self.assertFalse(self.link.ask("view")["used"])
        self.link.ask("set", key="goal-horn", no_intro_horn=True)
        self.assertTrue(self.link.ask("view")["used"])                                             # START takes the music part along for the switch alone
        self.assertEqual(get("goal-horn:vancouver"), [True, True, "100 %"])
        self.link.ask("set", key="goal-horn:vancouver", no_intro_horn=False)
        until(lambda: conf().get("intro_horn_off") == {"": True, "vancouver": False})
        self.link.ask("set", key="goal-horn:vancouver", no_intro_horn=True)                        # as all teams again
        until(lambda: conf().get("intro_horn_off") == {"": True})
        self.link.ask("set", key="goal-horn", intro_volume=9)
        self.link.ask("set", key="goal-horn:vancouver", intro_volume=.75)
        self.assertEqual((get("goal-horn")[2], get("goal-horn:vancouver")[2]), ("200 %", "75 %"))
        self.link.ask("set", key="goal-horn", no_intro_horn=False)
        self.assertFalse(self.link.ask("view")["used"])

    def test_how_loud_each_horn_is(self):
        import struct
        from unittest import mock
        import game_songs as S
        table = struct.pack("<I", 0) + b"".join(struct.pack("<fI", *x) for x in ((4.5, 0), (-2, 1), (2, 2), (6, 3), (0, 0)))      # filled up with a horn that was there
        rows = [dict(index=i, goalhorn=horn + 1, arenaaudioid=sound) for i, horn, sound in ((0, 0, 0), (1, 1, 1), (2, 2, 2), (9, 2, 2), (40, 3, 0), (41, -1, 5), (42, 99, 6))]
        game = mock.Mock(stored=lambda where: table, read=lambda name: b"")
        with mock.patch.object(S, "unpack", lambda d: d), mock.patch.object(S, "rows", lambda *a: rows):
            self.assertEqual(S.horn_levels(game, "place"), {"0:0": 4.5, "0:40": 6, "1": -2, "2": 2})

    def test_each_horn_can_be_switched_off(self):
        song = str(self.d / "horn.wav")
        x = self.line("horn-final")
        self.assertEqual([x[k] for k in ("source", "part", "part_of", "can_switch", "can_goal_song", "can_fade", "thing")], ["same", True, ["Goal horn"], True, False, False, "horn"])
        self.assertEqual([self.line(k)["can_switch"] for k in ("goal-horn", "horn-away:vancouver")], [False, True])
        self.assertEqual(x["sources"], self.line("goal-horn")["sources"])                          # a file, never the player
        self.link.ask("set", key="horn-final", source="silent")
        self.link.ask("set", key="horn-overtime:vancouver", source="song", path=song, goal_song=True)
        self.link.ask("set", key="horn-away", source="song", path=song, goal_song=True)            # no goal song of the home team comes after it
        want = {"horn-final": {"source": "silent"}, "horn-overtime:vancouver": {"source": "song", "path": song, "goal_song": True}, "horn-away": {"source": "song", "path": song}}
        until(lambda: (self.folder / "config.json").exists() and self.saved() == want)
        self.assertEqual(self.saved(), want)

    def test_teams_players_and_single_songs(self):
        self.songs()
        ask, me = self.link.ask, "player-goal:Alex Example"
        self.assertEqual(ask("teams"), dict(ok=True, leagues=[dict(name="NHL", teams=[["vancouver", "Vancouver", "Vancouver"]])], men=[["Alex Example", "Vancouver"]]))
        ask("set", key=me, source="song", path=str(self.d / "horn.wav"), start=3)
        ask("set", key="win:vancouver", source="silent")
        p = ask("page", team="vancouver")
        self.assertEqual(([(m["name"], m["source"], m["start"]) for m in p["men"]], p["own"], sum(len(g["lines"]) for g in p["team"]), len(p["groups"])), ([("Alex Example", "song", 3)], {"vancouver": 1}, 34, 7))
        for bad in ("player-goal", "player-goal:Alex", "player-goal:Alex: Example"):
            with self.assertRaises(ML.Problem):
                ask("set", key=bad, source="silent")
        with self.assertRaises(ML.Problem):
            ask("set", key=me, source="player")
        ask("set", key=me, source="same")                                                          # off the list, and back
        self.assertEqual(ask("page")["men"], [])
        ask("undo")
        self.assertEqual(ask("page")["men"][0]["file"], "horn.wav")
        rows = ask("songs", key="win")["list"]
        self.assertEqual([(r[1], r[4]) for r in rows], [("Win 1", True), ("Win 2", True)])
        ask("switch", places=[rows[0][0]], on=False)
        self.assertEqual(([r[4] for r in ask("songs", key="win:vancouver")["list"]], self.line("win")["off"], ask("page")["off"], len(ask("songs")["list"])), ([False, True], 1, 1, 4))
        until(lambda: (self.folder / "config.json").exists() and json.loads((self.folder / "config.json").read_text(encoding="utf-8")).get("off") == [rows[0][0]])
        (self.d / "mine").mkdir()
        shutil.copy(self.d / "horn.wav", self.d / "mine/one.wav")
        shutil.copy(self.d / "horn.wav", self.d / "mine/two.wav")
        ask("set", key="loss", source="list", path=str(self.d / "mine"))
        mine = ask("songs", key="loss", mine=True)["list"]
        self.assertEqual([r[1] for r in mine], ["one", "two"])
        ask("switch", places=[mine[1][0]], on=False)
        until(lambda: (self.line("loss")["own_songs"], self.line("loss")["own_off"]) == (2, 1))
        ask("switch", places=[mine[1][0], rows[0][0]], on=True)
        self.assertEqual(ask("page")["off"], 0)

    @unittest.skipUnless(shutil.which("ffmpeg"), "no FFmpeg")
    def test_a_change_reaches_the_game_that_runs(self):
        self.songs()
        self.link.ask("set", key="organ", source="silent")
        game = StandIn(self.port)
        self.assertEqual(game.until_rules(lambda r: 3 in r), {3: 2})                               # silence for the organ, nothing else
        self.assertTrue(self.link.ask("view")["connected"])
        self.link.ask("set", key="win", source="song", path=str(self.d / "horn.wav"))
        self.assertEqual(game.until_rules(lambda r: 1 in r), {1: 1, 2: 1, 3: 2})
        self.link.close()                                                                          # the window is closed: the music goes on
        again = ML.Link(self.folder, self.port)
        pid = again.ask("here")["pid"]
        again.ask("set", key="win", source="game")
        self.assertEqual(game.until_rules(lambda r: 1 not in r), {3: 2})
        self.assertEqual(again.ask("here")["pid"], pid)
        again.close()
        game.s.close()
        until(lambda: not self.link.ask("view")["connected"])

    def test_any_letter_in_a_name(self):
        """On Windows the output of a program goes into a file in an old character set. A title with other letters once ended the music until the next start."""
        self.songs()
        old = os.environ.get("PYTHONIOENCODING")
        os.environ["PYTHONIOENCODING"] = "cp1252"
        self.addCleanup(lambda: os.environ.pop("PYTHONIOENCODING") if old is None else os.environ.update(PYTHONIOENCODING=old))
        song = self.d / "Pastr\u0148\u00e1k \u6e7e\u5cb8 \U0001f3b5.wav"
        song.write_bytes((self.d / "horn.wav").read_bytes())
        self.link.ask("set", key="player-goal:David Pastr\u0148\u00e1k", source="song", path=str(song))
        self.link.ask("set", key="win", source="song", path=str(song))
        for _ in range(2):                                                                         # the second game too
            game = StandIn(self.port)
            game.until_rules(lambda r: r.get(1) == 1)
            game.s.sendall(struct.pack("<IB8I", 33, 1, 1, 1, 0, 1, 0, 3, 900, 0))                 # the song begins: its name is written
            until(lambda: (self.link.ask("view").get("playing") or {}).get("own"))
            self.assertTrue(self.link.ask("view")["connected"])
            game.s.close()
            until(lambda: not self.link.ask("view")["connected"])
        self.assertIn(song.stem, (self.folder / "engine.log").read_text(encoding="utf-8"))

    def test_one_mistake_does_not_end_the_music(self):
        self.songs()
        self.link.ask("set", key="organ", source="silent")
        game = StandIn(self.port)
        game.until_rules(lambda r: 3 in r)
        for _ in range(3):
            game.s.sendall(struct.pack("<IB2I", 9, 1, 1, 1))                                       # a start without its other numbers
        self.link.ask("set", key="win", source="silent")
        self.assertEqual(game.until_rules(lambda r: 1 in r), {1: 2, 2: 2, 3: 2})
        self.assertTrue(self.link.ask("view")["connected"])
        self.assertEqual((self.folder / "engine.log").read_text(encoding="utf-8").count("Traceback"), 1)     # said once
        game.s.close()

    def test_it_does_not_wait_for_a_game_that_is_over(self):
        sys.path.insert(0, str(ROOT / "music")); self.addCleanup(sys.path.remove, str(ROOT / "music"))
        import engine
        e = types.SimpleNamespace(windows=0, m=types.SimpleNamespace(conn=None, reading=None), expected=time.monotonic() + engine.STARTED)
        self.assertTrue(engine.Engine.needed(e))                                                   # START was pressed
        e.m.conn = object()
        self.assertTrue(engine.Engine.needed(e))
        e.m.conn = None
        self.assertFalse(engine.Engine.needed(e))                                                  # it came, and was closed

    def test_a_game_that_may_be_started_any_time_is_not_waited_for(self):
        sys.path.insert(0, str(ROOT / "music")); self.addCleanup(sys.path.remove, str(ROOT / "music"))
        import engine
        e = types.SimpleNamespace(free=lambda: None, flush=lambda: None, used=lambda: True, folder=str(self.folder), m=types.SimpleNamespace(conf={"port": 1}), expected=0)
        with mock.patch.object(engine.game_patch, "update", lambda *a: True):
            self.assertTrue(engine.Engine.do_patch(e, "x", start=False)["path"])                   # the window is open: that is enough
            self.assertEqual(e.expected, 0)
            engine.Engine.do_patch(e, "x")
            self.assertGreater(e.expected, time.monotonic())

    def test_the_horn_goes_over_into_the_goal_song_without_a_hole(self):
        """What a song of the game that has just begun plays is heard LATE: until then the horn goes on, and the two make the file again."""
        sys.path.insert(0, str(ROOT / "music")); self.addCleanup(sys.path.remove, str(ROOT / "music"))
        import array
        import music_manager as M
        file = array.array("h", [int(9000 * ((i // 2 * 37 % 200) / 100 - 1)) for i in range(2 * 48000 * 3)]).tobytes()
        late, both = int(M.LATE * 48000) * 4, int(M.BLEND * 48000) * 4
        for name, lay in (("a second lies ready", 48000 * 4), ("the horn is nearly over", 4000 * 4)):
            sent, rest = [], [file[lay:]]
            def give_back(d):
                rest[0] = d + rest[0]
            def read(n):
                d, rest[0] = rest[0][:n * 4], rest[0][n * 4:]
                return d
            source = types.SimpleNamespace(voice=1, flow=0, name="x", cues={}, cue_data=b"", give_back=give_back, read=read)
            m = M.Manager.__new__(M.Manager)
            for quiet in ("drop_cues", "event", "send_rules", "send_popup"):
                setattr(m, quiet, lambda *a, **k: None)
            m.voices, m.shape, m.send = {}, lambda v, d: d, lambda kind, d: sent.append((kind, struct.unpack("<I", d[:4])[0], d[4:]))
            conf = types.SimpleNamespace(gain=1, source=source, key="goal-horn", base="goal-horn", decide=lambda: True)
            horn = M.Voice(conf, file[:lay])
            horn.left = lambda: file[:lay]
            m.voices[1] = horn
            m.move_horn(2, conf, horn, 0)
            (_, one, tail), (_, two, song) = sent
            self.assertEqual((one, two, len(song), source.voice, horn.have), (1, 2, 48000 * 4, 2, 0), name)
            if lay < late + both:                                                                  # too little to go on with: from the same place, as it was
                self.assertEqual((tail, song), (b"", file[:len(song)]), name)
                continue
            self.assertEqual(len(tail), late + both)
            whole = [x + y for x, y in zip(array.array("h", tail + bytes(len(song) + late - len(tail))), array.array("h", bytes(late) + song))]
            self.assertLessEqual(max(abs(x - y) for x, y in zip(whole, array.array("h", file[:len(song) + late]))), 2, name)

    def test_only_one_and_only_for_the_manager(self):
        pid = self.link.ask("here")["pid"]
        r = subprocess.run([*ML.command(), "--folder", str(self.folder), "--port", str(self.port)], timeout=30)
        self.assertEqual((r.returncode, self.link.ask("here")["pid"]), (0, pid))
        note = json.loads((self.folder / "engine.json").read_text())
        if sys.platform != "win32":
            self.assertEqual((self.folder / "engine.json").stat().st_mode & 0o77, 0)
        with socket.create_connection(("127.0.0.1", note["port"]), 5) as s:                        # without the word from the note: nothing
            s.sendall(b'{"do": "view"}\n{"token": "x", "do": "end"}\nnonsense\n')
            f = s.makefile("rb")
            self.assertEqual([json.loads(f.readline())["ok"] for _ in range(3)], [False] * 3)
        self.assertEqual(self.link.ask("here")["pid"], pid)
        self.link.ask("end")                                                                       # gone, or crashed: the next question starts it again
        until(lambda: not (self.folder / "engine.json").exists())
        self.assertNotEqual(self.link.ask("here")["pid"], pid)

    def older(self, version):
        """The engine of an older version of the app runs, as after an update."""
        app = self.d / "older"
        shutil.copytree(ROOT / "music", app / "music", ignore=shutil.ignore_patterns("__pycache__"))
        (app / "nhl27core").mkdir()
        (app / "nhl27core/store.py").write_text(f'APP_VERSION = "{version}"\n' if version else "")
        with mock.patch.object(ML, "command", lambda: [sys.executable, str(app / "music/engine.py")]):
            return self.link.ask("here")

    def test_after_an_update_the_old_engine_goes(self):
        self.songs()
        for version in ("0.1.0", ""):                        # "": does not say it
            with self.subTest(version):
                old = self.older(version)
                shutil.rmtree(self.d / "older", ignore_errors=True)
                self.link.close(); self.link = ML.Link(self.folder, self.port)
                self.link.ask("set", key="organ", source="silent")
                new = self.link.ask("here")
                self.assertEqual((new["pid"] != old["pid"], new["version"], self.link.old), (True, ML.APP_VERSION, False))
                self.assertEqual(self.link.ask("here")["pid"], new["pid"])           # once is enough
                self.link.ask("end"); until(lambda: not (self.folder / "engine.json").exists()); self.link.close()

    def test_an_update_waits_for_the_end_of_the_game(self):
        self.songs()
        old = self.older("0.1.0")
        game = StandIn(self.port)
        game.until_rules(lambda rules: True)
        self.link.close(); self.link = ML.Link(self.folder, self.port)
        self.assertEqual((self.link.ask("here")["pid"], self.link.old), (old["pid"], True))
        game.s.close()
        until(lambda: self.link.ask("here")["pid"] != old["pid"])
        self.assertFalse(self.link.old)

    def test_a_newer_engine_stays(self):
        self.songs()
        pid = self.older("99.0.0")["pid"]
        self.link.close(); self.link = ML.Link(self.folder, self.port)
        self.assertEqual((self.link.ask("here")["pid"], self.link.old), (pid, False))

    def test_while_the_music_manager_is_open(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", self.port))
            s.listen()
            until(lambda: self.link.ask("view")["error"])
            with self.assertRaisesRegex(ML.Problem, "close it first"):
                self.link.ask("set", key="organ", source="silent")
        until(lambda: not self.link.ask("view")["error"])                                          # closed: goes on by itself
        self.link.ask("set", key="organ", source="silent")

    @unittest.skipUnless(GAME, "no game")
    def test_the_real_game(self):
        self.link.ask("game", root=GAME)
        until(lambda: self.link.ask("view")["songs"] > 1000 and self.link.ask("view")["reading"] is None, 60)
        v = self.link.ask("view")
        self.assertEqual((v["list_problem"], self.line("win")["songs"], self.line("organ")["thing"]), ("", 24, "sound"))
        self.link.ask("set", key="organ", source="silent")
        p = Path(self.link.ask("patch", root=GAME)["path"])
        self.assertEqual(p.name, "nhl27-music.json")
        self.assertTrue(json.loads(p.read_text())["mods"][0]["memory"])


class WindowsHelper(unittest.TestCase):
    def test_it_writes_into_the_folder_of_its_program(self):
        import player_windows
        with mock.patch.dict(os.environ, APPDATA="x"):
            os.environ.pop("NHL27_MUSIC_FOLDER", None)
            self.assertEqual(player_windows.volume_file(), os.path.join("x", "nhl27-music-manager", "player-volume.json"))
            os.environ["NHL27_MUSIC_FOLDER"] = "mine"
            self.assertEqual(player_windows.volume_file(), os.path.join("mine", "player-volume.json"))


class ChangedGame(unittest.TestCase):
    """Another tool put its own sounds in the game: the clubs stay, and the lines say so. The game itself is only read."""
    GONE = ("calgary", "columbus", "detroit", "edmonton", "nashville", "newyorkrangers")

    def test_every_club_without_its_songs(self):
        import game_songs as S
        names = ["Anaheim Ducks", "Montréal Canadiens", "Los Angeles Kings", "Vegas Golden Knights", "New York Rangers", "Atlantic All-Stars"]
        tables = {"stockleagues": [dict(leagueid=0, orderid=1, name="n")], "exhibitionteams": [dict(index=i, teamname=n, league=0, active=1) for i, n in enumerate(names)]}
        with mock.patch.object(S, "rows", lambda data, meta, table, cols: tables[table]), mock.patch.object(S, "texts", lambda *a: {"n": "NHL"}):
            got = {t["name"]: (t["key"], t["league"]) for t in S.teams(mock.Mock())}
        self.assertEqual(got, dict(zip(names, [("anaheim", "NHL"), ("montreal", "NHL"), ("la", "NHL"), ("lasvegas", "NHL"), ("newyorkrangers", "NHL"), ("5", "NHL All-Stars")])))
        self.assertEqual(len(set(S.CLUBS)), 32)
        intro, goal = "sound/music_fb/be/intro/nhl27/nhl_music_be_intro_%s_wave#0", "sound/music_fb/be/goalhome/nhl_music_be_goalhome_%s_licensed_wave#0"
        from events import keys_of
        self.assertEqual((keys_of([intro % "utah"]), keys_of([goal % "utah"])), (["team-intro:utah", "team-intro"], ["goal-home:utah", "goal-home"]))
        songs = [dict(places=[p % c]) for c in S.CLUBS for p in (intro, goal) if (p, c) not in ((goal, "calgary"), (goal, "utah"), (intro, "utah"))]
        self.assertEqual(S.changed({S.NO_MUSIC[0]: 1, (goal % "calgary")[:-2]: 1}, songs),
                         {"goal-home": 2, "goal-home:calgary": 1, "goal-home:utah": 1, "team-intro": 1, "team-intro:utah": 1})

    @unittest.skipUnless(GAME, "no game")
    def test_a_changed_copy_of_the_game(self):
        import game_songs as S
        from game_archive import Game, unpack
        before, _ = S.make(str(GAME))
        self.assertEqual(before["changed"], {})
        self.assertEqual([before["horn_levels"][k] for k in ("2", "8", "19", "23")], [-2, 4, 2, 2.5])
        other = {}                                                             # chunk -> what the other tool put there, in the memory only
        with Game(str(GAME)) as g:
            for (kind, name), where in g.assets(S.BUNDLES).items():
                hit = kind == "ebx" and (any(f"goalhome_{c}_licensed_wave" in name for c in (*self.GONE, "utah")) or "intro_utah_" in name and name.startswith("sound/music_fb/") or name == S.HORNS)
                if hit:
                    b = unpack(g.stored(where))
                    found = list(dict.fromkeys(b[i:i + 16] for i in range(len(b) - 15) if b[i:i + 16] in g.chunks))
                    for c in found[7:8] if name == S.HORNS else found:
                        other[repr(g.chunks[c][1])] = name
        self.assertGreaterEqual(len(other), 9)
        real = Game.stored

        def stored(game, where):
            raw = real(game, where)
            return S_BLOCK if repr(where) in other else raw
        S_BLOCK = struct.pack(">I", 4) + b"\x00\x70" + struct.pack(">H", 4) + b"RIFF"       # a sound in another format
        with mock.patch.object(Game, "stored", stored):
            after, _ = S.make(str(GAME))
        self.assertEqual((after["teams"], after["players"]), (before["teams"], before["players"]))
        self.assertEqual({k for k in after["changed"] if ":" in k}, {f"goal-home:{c}" for c in (*self.GONE, "utah")} | {"team-intro:utah"})
        self.assertEqual((after["changed"]["goal-home"], after["changed"]["goal-horn"]), (7, 1))
        horns = lambda info: {p for s in info["songs"] for p in s["places"] if p.startswith(S.HORNS)}
        self.assertEqual(horns(before) - horns(after), {S.HORNS + "#7"})                  # the other horns keep their numbers
        self.assertFalse(horns(after) - horns(before))

    def test_an_old_list_is_read_again(self):
        import game_songs as S
        import music_manager as M
        with tempfile.TemporaryDirectory() as d:
            m = mock.Mock(conf={}, horns={}, at=lambda p: os.path.join(d, p))
            for version, want in ((S.VERSION - 1, S.UPDATED), (S.VERSION, "")):
                Path(d, "songs.json").write_text(json.dumps(dict(version=version, root=d, game="", songs=[dict(id=1, places=["sound/music_fb/be/gameendwin/a#0"])])))
                M.Manager.load_songs(m)
                self.assertEqual(m.list_problem, want)


class Used(unittest.TestCase):
    """Is there music of the player's own? Decides whether START asks about online play."""

    def test_what_the_settings_say(self):
        from types import SimpleNamespace
        from app import music_page
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, XDG_CONFIG_HOME=d, APPDATA=d):
            m = SimpleNamespace(folder=Path(d, "home/music"), _view={}, _error="")
            used = lambda: music_page.MusicBoard.used(m)
            old, new = Path(d, "nhl27-music-manager/config.json"), m.folder / "config.json"
            self.assertFalse(used())
            for file, text, want in ((old, {"events": {"win": {"source": "player"}}}, True), (new, {"events": {"win": {"source": "game"}}, "off": []}, False), (new, {"events": {}, "off": ["a#1"]}, True), (new, None, False)):
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(json.dumps(text) if text else "{broken", encoding="utf-8")
                self.assertEqual(used(), want, text)
            m._error = music_page.OPEN + ": close it first"                                       # then START takes its music
            self.assertTrue(used())


class FFmpeg(unittest.TestCase):
    """A computer without FFmpeg, and a stand-in for winget: nothing is downloaded or installed."""

    def test_it_is_fetched_and_noticed(self):
        sys.path.insert(0, str(ROOT / "music"))
        import engine
        ff = engine.ffmpeg
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, XDG_CONFIG_HOME=d, APPDATA=d), mock.patch.object(ff, "there", lambda: here), mock.patch.object(ff, "WINDOWS", True), \
                mock.patch.object(ff, "winget", lambda: "winget"), mock.patch.object(ff.subprocess, "run", lambda c, **k: (asked.append(c), time.sleep(.3), mock.Mock(returncode=code, stderr=b""))[2]):
            here, code, asked = False, -1978335224, []                                             # as Windows says 8A150008: no connection
            e = engine.Engine(os.path.join(d, "music"), free_port())
            e.tried.set()
            self.assertEqual(e.do_page()["ffmpeg"], {})                                            # no files of one's own: nothing is missing
            Path(d, "horn.wav").write_bytes(b"x")
            e.do_set("win", source="song", path=os.path.join(d, "horn.wav"))
            e.flush()
            f = e.do_page()["ffmpeg"]
            self.assertEqual((f["way"], f["state"], asked), ("winget", "", []))                    # nothing before the click
            e.do_install()
            self.assertEqual(e.do_page()["ffmpeg"]["state"], "running")
            until(lambda: e.installer.state == "failed")
            self.assertEqual((e.do_page()["ffmpeg"]["way"], "Internet" in e.do_page()["ffmpeg"]["text"]), ("winget", True))
            code = 0
            e.do_install()
            here = True
            until(lambda: e.installer.state == "done")
            threading.Thread(target=e.look, daemon=True).start()
            until(lambda: e.do_page()["ffmpeg"] == {})                                             # without a restart
            self.assertEqual((asked[1][:5], e.m.missing), (["winget", "install", "--id", "Gyan.FFmpeg", "--exact"], []))


class Listening(unittest.TestCase):
    """The engine inside the test: songs are heard with speakers that make no sound."""

    @unittest.skipUnless(GAME and shutil.which("ffmpeg"), "no game or FFmpeg")
    def test_a_song_of_the_game_and_a_file(self):
        sys.path.insert(0, str(ROOT / "music"))
        import engine
        heard = []

        class Silent:
            def start(self):
                self.end = time.monotonic()
                return self

            def bufferSize(self):
                return 96000

            def bytesFree(self):
                return max(0, 96000 - int(max(0, self.end - time.monotonic()) * 192000)) // 4 * 4

            def write(self, data):
                heard.append(data)
                self.end = max(self.end, time.monotonic()) + len(data) / 192000

            def stop(self):
                pass
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, XDG_CONFIG_HOME=d, APPDATA=d), mock.patch.object(engine, "Speakers", Silent):
            e = engine.Engine(os.path.join(d, "music"), free_port())
            e.tried.set()
            e.m.read_game(GAME)
            place, title, artist, sec, on = e.do_songs("win")["list"][0]
            e.do_hear(place, title, artist, sec)
            at = until(lambda: e.do_page()["heard_song"].get("at"))
            self.assertEqual((e.do_page()["listening"], e.do_page()["heard_song"]["title"], on, sec > 5), (place, title, True, True))
            time.sleep(1)
            self.assertTrue(.6 < e.do_page()["heard_song"]["at"] - at < 1.6)
            self.assertTrue(any(any(x) for x in heard))                                        # a sound, not only silence
            e.do_hear(place)                                                                   # once more: stop
            self.assertEqual((e.do_page()["listening"], e.do_page()["heard_song"]), ("", {}))
            wav = os.path.join(d, "Somebody - Short.wav")
            pcm = bytes(b for i in range(12000) for b in struct.pack("<hh", 9000, -9000))
            Path(wav).write_bytes(b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 48000, 96000, 2, 16) + b"data" + struct.pack("<I", len(pcm)) + pcm)
            e.do_set("win", source="song", path=wav)
            e.do_listen("win")
            song = e.do_page()["heard_song"]
            self.assertEqual((song["title"], song["artist"]), ("Short", "Somebody"))
            until(lambda: not e.do_page()["listening"])                                        # ends with the song
            with self.assertRaises(engine.Refused):
                e.do_hear(os.path.join(d, "gone.wav"))


if __name__ == "__main__":
    unittest.main()
