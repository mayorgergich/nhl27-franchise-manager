"""Faceoff's folder, its settings file on Windows and the start on Linux (nhl27core/faceoff.py): stand-ins only, nothing of Faceoff is needed."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nhl27core import faceoff as FO  # noqa: E402

TITLE = "PPSA34063"


class Tmp(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name).resolve()

    def make(self, *names, text=""):
        for n in names:
            (self.d / n).parent.mkdir(parents=True, exist_ok=True)
            (self.d / n).write_text(text, encoding="utf-8")


class Windows(Tmp):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(FO, "WINDOWS", True)
        p.start()
        self.addCleanup(p.stop)
        self.make("F/Faceoff.exe", "F/builds/rc9/kyty_emulator.exe", "F/builds/rc21/kyty_emulator.exe", "F/builds/rc22/readme.txt", "F/_SaveData/PPSA34063/BeAGM0/DATA")
        self.fo, self.note, self.patch = self.d / "F", self.d / "note.json", self.d / "F" / FO.PATCH
        self.cfg = self.fo / f"builds/rc21/cfg{TITLE}.json"
        self.make("F/builds/rc21/cfgGlobal.json", text=json.dumps({"version": 3, "emu": {"env": {"A": "1"}, "extra_args": "--redzone"}}))

    def args(self):
        return json.loads(self.cfg.read_text())["emu"].get("extra_args")

    def test_folder_build_and_game(self):
        for sub in (".", "builds", "builds/rc21", "_SaveData", "_SaveData/PPSA34063"):
            self.assertEqual(FO.find(self.fo / sub), self.fo, sub)
        self.assertEqual(FO.find(self.d), None)
        self.assertEqual(FO.build_folder(self.fo).name, "rc21")
        self.make("F/faceoff.json", text='{"build": "rc9"}')
        self.assertEqual(FO.build_folder(self.fo).name, "rc9")
        self.make("F/faceoff.json", text='{"build": "rc22"}')                # has no emulator
        self.assertEqual(FO.build_folder(self.fo).name, "rc21")
        self.make("G/eboot.bin", "H/eboot.bin")
        self.make("F/game_path.txt", text="\ufeff" + str(self.d / "G") + "\r\n")
        self.assertEqual(FO.game_folder(self.fo, self.d / "H"), self.d / "G")
        self.make("F/game_path.txt", text=str(self.d / "gone"))
        self.assertEqual(FO.game_folder(self.fo, self.d / "H"), self.d / "H")

    def test_option_in_and_out(self):
        FO.arm(self.fo, TITLE, self.patch, self.note)
        self.assertEqual(self.args(), f'--game-patch "{self.patch.as_posix()}"')
        self.assertEqual(json.loads(self.cfg.read_text())["version"], 3)
        self.cfg.read_bytes().decode("ascii")
        FO.arm(self.fo, TITLE, self.patch, self.note)                        # twice: still one option, and the note is right
        self.assertEqual(self.args().count("--game-patch"), 1)
        FO.disarm(self.note)
        self.assertEqual((self.cfg.exists(), self.note.exists()), (False, False))
        FO.disarm(self.note)                                                 # nothing to do

    def test_what_was_there_comes_back(self):
        mine = {"emu": {"env": {"B": "2"}, "extra_args": "--fast 1", "fullscreen_enabled": True}, "x": 1}
        self.cfg.write_text(json.dumps(mine))
        FO.arm(self.fo, TITLE, self.patch, self.note)
        self.assertTrue(self.args().startswith("--fast 1 --game-patch "))
        FO.disarm(self.note)
        self.assertEqual(json.loads(self.cfg.read_text()), mine)
        d = {"emu": {"env": {"B": "2"}}}                                     # a file without options
        self.cfg.write_text(json.dumps(d))
        FO.arm(self.fo, TITLE, self.patch, self.note)
        FO.disarm(self.note)
        self.assertEqual(json.loads(self.cfg.read_text()), d)

    def test_other_patch_files(self):
        self.make("F/nhl27-music.json", "my cheats.json")
        music, other = (self.fo / "nhl27-music.json").as_posix(), (self.d / "my cheats.json").as_posix()
        self.cfg.write_text(json.dumps({"emu": {"env": {}, "extra_args": f"--game-patch {music}"}}))
        self.assertEqual(FO.music_patch(self.fo, TITLE), Path(music))
        FO.arm(self.fo, TITLE, self.patch, self.note)
        self.assertEqual(self.args().count("--game-patch"), 1)
        self.assertIsNone(FO.music_patch(self.fo, TITLE))
        FO.disarm(self.note)
        self.assertIsNone(self.args())                                       # the Music Manager puts its own back
        self.cfg.write_text(json.dumps({"emu": {"env": {}, "extra_args": f'--game-patch "{other}" --z'}}))
        self.assertEqual(FO.other_patch(self.fo, TITLE), Path(other))
        self.assertIsNone(FO.music_patch(self.fo, TITLE))
        FO.arm(self.fo, TITLE, self.patch, self.note)
        FO.disarm(self.note)
        self.assertEqual(FO.named_patch(self.args()), Path(other))
        self.assertIn("--z", self.args())

    def test_leftovers_without_a_note(self):
        mine = {"emu": {"env": {}, "extra_args": "--fast 1"}}
        for name, again in ((n, a) for n in FO.OURS for a in (False, True)):  # the note is gone; then a new start on top of it
            self.cfg.write_text(json.dumps(mine))
            FO.arm(self.fo, TITLE, self.fo / name, self.note)
            self.make("F/" + name)
            self.assertTrue(FO.armed(self.fo, TITLE, self.fo / name))
            self.note.unlink()
            if again:
                FO.arm(self.fo, TITLE, self.patch, self.note)
                self.assertEqual(self.args().count("--game-patch"), 1)
                FO.disarm(self.note)
            else:
                old = self.fo / f"builds/rc9/cfg{TITLE}.json"                # and a copy in another build
                old.write_bytes(self.cfg.read_bytes())
                self.make("F/builds/rc9/cfgGlobal.json", text="{broken")
                other = self.fo / "builds/rc9/cfgOTHER.json"
                other.write_text('{"emu": {"extra_args": "--game-patch C:/x.json"}}')
                FO.sweep(self.fo)
                self.assertEqual(json.loads(old.read_text()), mine)
                self.assertIn("C:/x.json", other.read_text())
            self.assertEqual(json.loads(self.cfg.read_text()), mine)

    def test_somebody_changed_it_meanwhile(self):
        FO.arm(self.fo, TITLE, self.patch, self.note)
        theirs = {"emu": {"env": {}, "extra_args": "--game-patch C:/x.json"}}
        self.cfg.write_text(json.dumps(theirs))
        FO.disarm(self.note)
        self.assertEqual(json.loads(self.cfg.read_text()), theirs)

    def test_problems(self):
        self.make("F/builds/rc21/cfgGlobal.json", text='{"emu": {"extra_args": "--game-patch a.json"}}')
        with self.assertRaises(FO.Problem):
            FO.arm(self.fo, TITLE, self.patch, self.note)
        self.assertFalse(self.cfg.exists() or self.note.exists())
        self.make("F/builds/rc21/cfgGlobal.json", text="{broken")
        with self.assertRaises(FO.Problem):
            FO.arm(self.fo, TITLE, self.patch, self.note)
        for b in ("rc9", "rc21"):
            (self.fo / f"builds/{b}/kyty_emulator.exe").unlink()
        with self.assertRaises(FO.Problem):
            FO.arm(self.fo, TITLE, self.patch, self.note)


@unittest.skipIf(sys.platform == "win32", "Linux")
class Linux(Tmp):
    def test_start_and_log(self):
        self.make("F/kyty_emulator", text='#!/bin/sh\necho "$KEY|$SCREEN|$*"\necho "Successfully applied cheat: Presets: x"\necho oops >&2\n')
        os.chmod(self.d / "F/kyty_emulator", 0o755)
        self.make("F/nhl27.env", text="# a comment\nKEY=a b\nSCREEN=1920x1080\n")
        self.make("F/my.env", text="SCREEN=2560x1440\r\nkey=no\n")
        self.make("F/play_log.txt", text="old")
        fo = FO.find(self.d / "F")
        began = time.time()
        self.assertEqual(FO.start(fo, Path("/the game"), Path("/a b.json")).wait(20), 0)
        log = (fo / "play_log.txt").read_text()
        self.assertEqual(log.splitlines()[0], "a b||--game /the game --screen-width 2560 --screen-height 1440 --game-patch /a b.json")
        self.assertEqual(((fo / "play_log_previous.txt").read_text(), (fo / "play_log_errors.txt").read_text()), ("old", "oops\n"))
        self.assertEqual(FO.loaded(fo, began), ["Presets: x"])
        self.assertIsNone(FO.loaded(fo, time.time() + 60))                   # the log of an earlier game
        (fo / "play_log.txt").write_text("Game cheat: waiting for the matching module\n")
        self.assertEqual(FO.loaded(fo, began), [])
        os.chmod(fo / "kyty_emulator", 0o644)
        with self.assertRaises(FO.Problem):
            FO.start(fo, Path("/x"), None)

    def test_music_manager_open_or_not(self):
        import socket
        with mock.patch.dict(os.environ, XDG_CONFIG_HOME=str(self.d)), socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
            self.make("nhl27-music-manager/config.json", text=json.dumps({"port": port}))
            self.make("nhl27-music-manager/nhl27-music.json", text='{"mods": []}')
            self.assertIsNone(FO.music_patch(self.d, TITLE))
            s.listen()
            self.assertEqual(FO.music_patch(self.d, TITLE).name, FO.MUSIC)


if __name__ == "__main__":
    unittest.main()
