"""The logo of a jersey in the scorebug and in the pause menu. With NHL27FM_TEST_GAME set to a game folder also against the real files."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from nhl27core import gamedata, jerseylogos as JL, jerseyunlock as JU, tdb
from nhl27core.gamefiles import gamefolder as F, pausemenu as P, scorebug as S
from nhl27core.gamefiles.archive import GameFiles

GAME = os.environ.get("NHL27FM_TEST_GAME", "")
SCRIPT = ("-- a note\r\nlocal a = 1\r\n" + "-- words nobody reads, for the room\r\n" * 120 + P.START.replace("\n", "\r\n") + "if not EA_FINAL then\r\n    print(\"x\")\r\nend\r\n"
          + P.PANEL.replace("\n", "\r\n") + "    return { id = payload.teamPerformance.Teams.HomeTeam.TeamAssetId,\r\n id    = payload.teamPerformance.Teams.AwayTeam.TeamAssetId,\r\n}\r\nend\r\n").encode()


class ScriptTests(unittest.TestCase):
    def test_same_length(self):
        new = P.changed(SCRIPT)
        self.assertEqual(len(new), len(SCRIPT))
        self.assertNotIn(b"words nobody", new)
        self.assertNotIn(b"EA_FINAL", new)
        self.assertEqual(new.count(b"\n"), new.count(b"\r\n"))
        self.assertIn(b'self:_WornLogo("Home", payload.teamPerformance.Teams.HomeTeam),', new)

    def test_refused(self):
        for bad in (b"", SCRIPT.replace(b"HomeTeam.TeamAssetId", b"HomeTeam.Logo"), SCRIPT + b"--[[ long note ]]", SCRIPT.replace(b"-- words nobody reads, for the room\r\n", b""), b"\xff\xfe"):
            with self.assertRaises(S.ScorebugError):
                P.changed(bad)


class FittingTests(unittest.TestCase):
    def test_fitting(self):
        def team(**v):
            return "\n".join(f'"{k}": {n},' for k, n in {"JerseyFit": 0, "JerseyArt": 27, "JerseyVariant": 4, "ScoreClockLogo": 5012, "Art": 27, **v}.items()).encode()
        files = {JL.FILES + "a.team": team(), JL.FILES + "b.team": team(JerseyVariant=5, ScoreClockLogo=27), JL.FILES + "c.team": team(JerseyVariant=6, ScoreClockLogo=-1),
                 JL.FILES + "d.team": b"{}", "other/e.team": team(JerseyVariant=7)}

        class Files:
            names, read = files.keys, files.__getitem__
        self.assertEqual(JL.fitting(Files), {"0_27_4": 5012})


@unittest.skipUnless(GAME, "set NHL27FM_TEST_GAME to the game folder")
class GameTests(unittest.TestCase):
    def test_roster(self):
        from nhl27core.container import read_slot
        dec = bytes(read_slot(gamedata.default_roster()).dec)
        with GameFiles(GAME) as g:
            fits = JL.fitting(g)
        self.assertEqual(len(fits), 58)
        now = JL.there(dec)
        self.assertEqual(set(now.values()), {JL.CLUB})
        want = {line: fits[line[1]] for line in now if line[1] in fits}
        self.assertGreater(len(want), 50)
        new = JL.apply(dec, want)
        self.assertEqual((JL.wrong(new, want), tdb.crcs_ok(new), len(new)), ([], True, len(dec)))
        self.assertEqual(sum(n != JL.CLUB for n in JL.there(new).values()), len(want))
        self.assertEqual(JL.apply(new, dict.fromkeys(want, JL.CLUB)), dec)                     # and back, byte for byte
        self.assertRaises(ValueError, JL.apply, dec, {(15, "9_9_9"): 5012})
        line = next(iter(want))
        more = JU.apply(new, [(line[0], "1_31_2")])                                            # an unlocked one never takes over a logo
        self.assertEqual(JL.there(more)[line[0], "1_31_2"], JL.CLUB)

    def test_pause_menu(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("NHL27FM_TEST_ROOM")) as t:
            out = Path(t) / "game"
            info = F.make(GAME, out, pause=True)
            self.assertEqual((info["pause"], len(info["files"])), (True, 1))
            with GameFiles(GAME, S.COLLECTOR) as g, GameFiles(out, S.COLLECTOR) as n:
                new = n.read(P.NAME)
                self.assertEqual((g._files[P.NAME], new), (n._files[P.NAME], P.changed(g.read(P.NAME))))
                guid = g._files[P.NAME][0]
                self.assertFalse([x for x in g._files if x != P.NAME and "/debug/" not in x and g._files[x][0] == guid and g.read(x) != n.read(x)])
            lua = shutil.which("luajit") or shutil.which("lua5.1")
            if lua:
                (Path(t) / "new.lua").write_bytes(new)
                got = subprocess.run([lua, str(Path(__file__).with_name("pausemenu.lua")), str(Path(t) / "new.lua")], capture_output=True, text=True)
                self.assertEqual(got.stdout.strip(), "script behaves", got.stderr)
            F.remove(out)


if __name__ == "__main__":
    unittest.main()
