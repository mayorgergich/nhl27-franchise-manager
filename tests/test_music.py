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
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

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
        (self.folder / "songs.json").write_text(json.dumps(dict(root=str(self.d), version=4, game="", players=[], teams=[dict(id=1, key="vancouver", name="Vancouver", league="NHL")],
            songs=[dict(id=i, places=[p], title="", artist="", keys=[["%016x" % (i + 1), 1, 0]], blocks=3) for i, p in enumerate(places)])))

    def line(self, key):
        team = key.partition(":")[2]
        return next(x for g in self.link.ask("view", team=team)["groups"] for x in g["lines"] if x["key"] == key)

    def saved(self):
        return json.loads((self.folder / "config.json").read_text(encoding="utf-8"))["events"]

    def test_lines_are_set_and_saved(self):
        v = self.link.ask("view")
        self.assertEqual([g["name"] for g in v["groups"]], ["Before the game", "During play", "Goals", "After", "More"])
        self.assertEqual((v["connected"], v["used"], v["error"], v["took_over"], sum(len(g["lines"]) for g in v["groups"])), (False, False, "", False, 25))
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


if __name__ == "__main__":
    unittest.main()
