"""The match log of the Music mode (music/match_log.py): a file only while the switch is on, no folder names in it, and no way for it to
disturb the music."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "music"))

import engine  # noqa: E402
import match_log  # noqa: E402

sys.path.remove(str(ROOT / "music"))
sys.modules.pop("packed", None)                              # nhl27core has one of the same name, which test_packed wants

FACTS = dict(event="facts", type=1, started=1, teams=[1, 2], score=[0, 0], scorer=-1, scorer_name="")


class MatchLog(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name) / "secret-folder"
        self.d.mkdir()
        song = dict(id=7, title="Lookalike Night", places=["sound/music_fb/arena/stoppage/x_wave#0"], keys=[], blocks=10)
        (self.d / "songs.json").write_text(json.dumps(dict(songs=[song], root="", teams=[dict(id=1, key="tampabay", name="x", league=""), dict(id=2, key="boston", name="x", league="")])))
        (self.d / "config.json").write_text(json.dumps(dict(events={"penalty-away": dict(source="song", path=str(self.d / "horn.mp3"))}, volumes=2)))
        self.e = engine.Engine(str(self.d))
        self.e.tried.set()
        self.addCleanup(self.e.m.notes.close)

    def files(self):
        self.e.m.notes.lines.join()
        return sorted((self.d / "match-logs").glob("*")) if (self.d / "match-logs").is_dir() else []

    def match(self):
        m = self.e.m
        m.event(event="connected"); m.event(**FACTS)
        m.event(event="start", voice=3, song=7, name="x", key="stoppage", line="stoppage", ours=None, own=None, off=False, action=0, total=5000)
        m.event(event="start", voice=4, song=7, name="x", key="penalty-away", line="penalty-away", ours="penalty-away", own=r"C:\secret-folder\horn.mp3", off=False, action=1, total=5000)
        m.event(event="happens", what="1d6b475f", more=[])
        m.event(event="end", voice=3, blocks=1, played=1, missing=0, ms=9000)
        m.event(**{**FACTS, "score": [1, 0], "scorer": 4, "scorer_name": "A. Player"})

    def test_off_writes_nothing(self):
        self.assertFalse(self.e.do_view()["match_log"])
        self.match(); self.e.m.event(event="gone")
        self.assertEqual(self.files(), [])

    def test_on_tells_what_was_heard_and_why(self):
        self.e.do_log(True)
        self.assertTrue(self.e.do_view()["match_log"])
        self.assertEqual(self.files(), [])                   # no game yet: no file
        self.match(); self.e.m.event(event="gone")
        one, = self.files()
        text = one.read_text(encoding="utf-8")
        for x in ("Away penalty: file horn.mp3", "MATCH: Boston at Tampa Bay", "Lookalike Night", "THE GAME'S OWN, nothing set for it", "YOURS: horn.mp3", "PUCK DROPPED", "9.0 s", "GOAL: Tampa Bay 1, Boston 0",
                  "scorer: A. Player", "the game is gone"):
            self.assertIn(x, text)
        self.assertNotIn("not written", text)
        self.assertNotIn("secret-folder", text)
        self.assertEqual(text.count("SETTINGS"), 1)

    def test_a_moment_that_is_set_to_the_game(self):
        self.e.do_log(True)
        m = self.e.m; m.conf["events"]["power-play"] = dict(source="game")
        m.now = dict(Game_Clock=100, Team_OnPowerPlay=[1, 0]); self.match()
        self.assertIn("THE GAME'S OWN, as set for Home power play", self.files()[0].read_text(encoding="utf-8"))

    def test_a_penalty_is_named_and_a_name_that_cannot_be_read_is_not(self):
        m = self.e.m
        self.e.do_log(True)
        m.event(event="connected"); m.event(**FACTS)
        m.event(event="called", line="penalty-away"); m.event(event="called", line="penalty-home")
        for name in ("\ufffd?A@", "\x01abc", "A@"):         # not every version of the game tells it: seen in a user's log
            m.event(**{**FACTS, "scorer": 4, "scorer_name": name})
        text = self.files()[0].read_text(encoding="utf-8")
        self.assertIn("PENALTY: the visitors", text)
        self.assertIn("PENALTY: the home team", text)
        self.assertNotIn("scorer:", text)

    def test_the_switch_is_kept_and_works_in_a_game(self):
        self.e.do_log(True)
        self.assertTrue(json.loads((self.d / "config.json").read_text())["match_log"])
        self.match(); self.e.do_log(False); size = self.files()[0].stat().st_size
        self.match()
        self.assertEqual([f.stat().st_size for f in self.files()], [size])
        self.assertFalse(json.loads((self.d / "config.json").read_text())["match_log"])

    def test_trouble_never_reaches_the_music(self):
        self.e.do_log(True)
        self.e.m.event(event="start"); self.e.m.event(event="facts"); self.e.m.event(event="something-new", x=1)
        self.assertEqual(self.files()[0].read_text(encoding="utf-8").count("not written"), 2)
        self.e.do_log(False)
        self.files()[0].unlink(); (self.d / "match-logs").rmdir(); (self.d / "match-logs").write_text("a file where the folder should be")
        self.e.do_log(True); self.match(); self.e.m.notes.lines.join()

    def test_the_last_ones_are_kept_and_nothing_else_is_touched(self):
        logs = self.d / "match-logs"; logs.mkdir()
        for n in range(25):
            (logs / f"match-2026-01-{n + 1:02d}_10-00-00.txt").write_text("x")
        (logs / "my notes.txt").write_text("mine")
        self.e.do_log(True); self.match()
        names = [f.name for f in self.files()]
        self.assertEqual((len(names), "my notes.txt" in names, names[0]), (match_log.KEEP + 1, True, "match-2026-01-07_10-00-00.txt"))

    def test_it_does_not_grow_for_ever(self):
        self.e.do_log(True); self.match(); limit, match_log.LIMIT = match_log.LIMIT, 3000
        self.addCleanup(setattr, match_log, "LIMIT", limit)
        for _ in range(200):
            self.match()
        text = self.files()[0].read_text(encoding="utf-8")
        self.assertLess(len(text), 3500)
        self.assertTrue(text.endswith("The log is full.\n"))


if __name__ == "__main__":
    unittest.main()
