"""Folders, the running-game check, packing, folder swaps and pictures: no game and no save needed. python -m unittest"""
import datetime
import importlib
import json
import os
import random
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nhl27core import container as C, emulator as E, gamedata, places, store  # noqa: E402


class Tmp(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name).resolve()

    def make(self, *names, text=""):
        for n in names:
            p = self.d / n
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")


class Places(Tmp):
    def setUp(self):
        super().setUp()
        self.make("Faceoff/Faceoff.exe", "Faceoff/builds/rc18/kyty_emulator.exe", "Faceoff/_SaveData/PPSA34063/BeAGM0/DATA",
                  "Faceoff/_SaveData/PPSA00001/other/DATA", "Games/NHL/Data/layout.toc", "Games/NHL/Patch/layout.toc")
        self.make("Faceoff/game_path.txt", text=str(self.d / "Games/NHL") + "\r\n")
        self.saves = self.d / "Faceoff/_SaveData/PPSA34063"

    def test_any_folder_of_the_setup_leads_to_the_saves(self):
        for sub in ("Faceoff", "Faceoff/_SaveData", "Faceoff/_SaveData/PPSA34063", "Faceoff/_SaveData/PPSA34063/BeAGM0",
                    "Faceoff/builds/rc18"):
            self.assertEqual(places.saves_in(self.d / sub), self.saves, sub)
        self.assertIsNone(places.saves_in(self.d / "Games"))

    def test_a_folder_with_rosters_only_opens_the_rosters(self):
        self.make("saves/RosterDownload0/DATA", "saves/Profile0/DATA")
        self.assertTrue(places.only_rosters(self.d / "saves"))
        self.assertFalse(places.only_careers(self.d / "saves"))
        self.make("saves/BeAGM0/DATA")
        self.assertFalse(places.only_rosters(self.d / "saves"))

    def test_a_folder_with_careers_only_opens_be_a_pro(self):
        self.assertFalse(places.only_careers(self.saves))
        self.make("a/BeAPro0/DATA", "a/RosterCustom0/DATA", "b/BeAPro0/DATA", "b/BeAGM3/DATA", "c/RosterCustom0/DATA")
        self.assertEqual([places.only_careers(self.d / x) for x in ("a", "b", "c", "none")], [True, False, False, False])

    def test_game(self):
        for sub in ("Games/NHL", "Games/NHL/Data", "Games", "Faceoff", "Faceoff/_SaveData"):
            self.assertEqual(places.game_in(self.d / sub), self.d / "Games/NHL", sub)
        self.assertIsNone(places.game_in(self.d / "Faceoff/builds/rc18/none"))

    def test_guess(self):
        with mock.patch.object(places, "_bases", lambda: [self.d]):
            self.assertEqual(places.guess(), (self.saves, self.d / "Games/NHL"))


class Running(Tmp):
    def lock(self, *emus):
        return E.lock_state(self.d / "Faceoff/_SaveData/PPSA34063", list(emus))

    def emu(self, exe, cwd=None, sure=True):
        exe, cwd = exe and Path(exe), cwd and Path(cwd)
        return E.Emulator(7, exe, cwd, E._roots(exe, cwd), sure)

    def test_faceoff_build_folder_owns_the_shared_saves(self):
        st = self.lock(self.emu(self.d / "Faceoff/builds/rc18/kyty_emulator.exe", sure=False))
        self.assertTrue(st.blocked and st.owner)

    def test_working_folder(self):
        self.assertTrue(self.lock(self.emu("/opt/emu/kyty_emulator", self.d / "Faceoff")).blocked)

    def test_another_emulator_with_its_own_saves(self):
        (self.d / "Other/_SaveData").mkdir(parents=True)
        st = self.lock(self.emu(self.d / "Other/kyty_emulator.exe", sure=False))
        self.assertFalse(st.blocked)
        self.assertEqual(len(st.others), 1)

    def test_unknown_counts_as_running(self):
        self.assertTrue(self.lock(self.emu(self.d / "Elsewhere/kyty_emulator.exe", sure=False)).blocked)
        self.assertTrue(self.lock(self.emu(None)).blocked)
        self.assertFalse(self.lock().blocked)

    @unittest.skipUnless(sys.platform == "win32", "Windows only")
    def test_windows_process_list(self):
        with mock.patch.object(E, "NAME", Path(sys.executable).stem.lower()):
            found = E._windows()
        self.assertIn(os.getpid(), [e.pid for e in found])
        self.assertTrue(all(e.exe is None or e.exe.is_file() for e in found))


class Packing(unittest.TestCase):
    def test_every_encoder_gives_the_same_bytes(self):
        rnd = random.Random(27)
        words = [bytes(rnd.randbytes(rnd.randint(2, 12))) for _ in range(300)]
        for data in (b"", b"a", bytes(200_000), rnd.randbytes(150_000), b"".join(rnd.choices(words, k=60_000))):
            out = {f.__name__: f(data) for f in (C._lz4_module, C._lz4_library, C._lz4_command)}
            out = {k: v for k, v in out.items() if v is not None}
            self.assertTrue(out, "no LZ4 found")
            self.assertEqual(len(set(out.values())), 1, sorted(out))
            frame = C.lz4_compress(data)
            self.assertEqual((frame[4], frame[5]), (0x64, 0x40))
            self.assertEqual(C.lz4_frame_decompress(frame)[0], data)

    def test_checksums(self):
        self.assertEqual(C.crc_mpeg2(b"123456789"), 0x0376E6E7)
        self.assertEqual(C.xxh32(b""), 0x02CC5D05)


class Swaps(Tmp):
    """A save is replaced as a whole or not at all."""

    def setUp(self):
        super().setUp()
        self.make("saves/_SaveData/PPSA34063/BeAGM0/DATA", text="old")
        self.make("saves/_SaveData/PPSA34063/BeAGM0/sce_sys/param.bin", text="p")
        self.live = self.d / "saves/_SaveData/PPSA34063/BeAGM0"
        self.folder = store.SaveFolder(store.Home(self.d / "home"), self.live.parent, lock=lambda: E.LockState(False, None, [], []))
        self.stage = self.folder.staging("test")
        self.new = self.stage / "new/BeAGM0"
        self.new.parent.mkdir()
        store.write_tree({"DATA": b"new", "sce_sys/param.bin": b"p"}, self.new)
        self.old_hash, self.new_hash = store.slot_hash(self.live), store.slot_hash(self.new)

    def swap(self):
        self.folder._swap(self.stage, "BeAGM0", self.new, self.old_hash, self.new_hash, {})

    def state(self):
        return json.loads((self.stage / "journal.json").read_text(encoding="utf-8"))["state"]

    def test_names_have_forward_slashes(self):
        self.assertEqual(sorted(store.read_tree(self.live)), ["DATA", "sce_sys/param.bin"])

    def test_swap(self):
        self.swap()
        self.assertEqual((self.live / "DATA").read_bytes(), b"new")
        self.assertEqual((self.stage / "old/BeAGM0/DATA").read_bytes(), b"old")
        self.assertEqual(self.state(), "done")

    def test_the_old_save_comes_back_when_the_new_one_cannot_move_in(self):
        real = os.rename

        def rename(a, b):
            if Path(a) == self.new:
                raise PermissionError("in use")
            return real(a, b)
        with mock.patch.object(store.os, "rename", rename), self.assertRaises(store.SafetyError):
            self.swap()
        self.assertEqual(store.slot_hash(self.live), self.old_hash)
        self.assertEqual(self.state(), "rolled-back")

    def test_a_crash_between_the_two_moves_is_repaired_at_the_next_start(self):
        real, n = store.move, []

        def move(a, b):
            n.append(a)
            if len(n) == 2:
                raise KeyboardInterrupt
            return real(a, b)
        with mock.patch.object(store, "move", move), self.assertRaises(KeyboardInterrupt):
            self.swap()
        self.assertFalse(self.live.exists())
        self.assertEqual(len(self.folder.recover()), 1)
        self.assertEqual(store.slot_hash(self.live), self.new_hash)

    def test_running_game_blocks(self):
        self.folder._lock = lambda: E.LockState(True, E.Emulator(1, None, None), [], [])
        with self.assertRaises(store.SafetyError):
            self.swap()
        self.assertEqual(store.slot_hash(self.live), self.old_hash)

    def test_another_drive(self):
        """The app's folder on another drive: the new save is prepared next to _SaveData instead."""
        real, own = os.stat, self.folder.home.sub("staging")

        def stat(p, *a, **k):
            st = real(p, *a, **k)
            return mock.Mock(wraps=st, st_dev=st.st_dev + 1, st_mode=st.st_mode) if Path(p) == own else st
        with mock.patch.object(store.os, "stat", stat):
            self.assertEqual(self.folder.staging_dir(), self.d / "saves" / store.STAGING_NAME)


class GameData(Tmp):
    def test_shipped_files_hold_no_game_text(self):
        """Texts of the game are references ("@loc:ID@"), filled in from the player's own copy."""
        text = (gamedata.SHIPPED / "strategy.json").read_text(encoding="utf-8")
        self.assertGreater(text.count("@loc:"), 80)

    def test_shipped_files_hold_no_game_tables(self):
        """Playbooks, field codes, teams and rosters come from the player's own game (nhl27core.gamefiles)."""
        shipped = json.loads((gamedata.SHIPPED / "strategy.json").read_text(encoding="utf-8"))
        self.assertFalse({"playbooks", "qfuj", "teams", "fields"} & set(shipped))
        for n in ("roster_world.json", "rostermoves.json"):
            self.assertFalse((gamedata.SHIPPED / n).exists(), n)

    def test_ready_needs_every_file_of_this_version(self):
        from nhl27core.gamefiles import build as B
        with mock.patch.dict(os.environ, {"NHL27FM_GAMEDATA": str(self.d)}):
            self.assertFalse(gamedata.ready())
            for n in B.BUILDERS:
                self.make(n, text="{}")
            self.make("built.json", text=json.dumps({"format": B.FORMAT, "signature": []}))
            self.assertTrue(gamedata.ready())
            self.make("game/Data/layout.toc", text="x")
            self.assertFalse(gamedata.ready(self.d / "game"))            # the game was updated since
            self.assertTrue(gamedata.ready(self.d / "not plugged in"))


    def test_two_first_starts_at_the_same_time(self):
        """Both build the game's data into the same folder; on Windows a file in use can't be replaced at once."""
        from nhl27core.gamefiles import build as B
        code = ("import sys; sys.path.insert(0, sys.argv[1])\nfrom nhl27core.gamefiles import build as B\n"
                "class G:\n    def __init__(self, folder): self.files = self\n    def close(self): pass\n"
                "B.Game = G\nB.BUILDERS.clear()\nB.rosters.default_slot = lambda g, when: {'DATA': bytes(200000), 'sce_sys/param.bin': b'1'}\n"
                "B.BUILDERS.update({f'{i}.json': (lambda g, i=i: [i] * 20000) for i in range(12)})\n"
                "print('ready', flush=True); input()\n"
                "[B.build('no game', sys.argv[2]) for _ in range(15)]")
        runs = [subprocess.Popen([sys.executable, "-c", code, str(ROOT), str(self.d)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True) for _ in range(4)]
        for r in runs:
            r.stdout.readline()
        for r in runs:                                       # all four are up: now at the same moment
            r.stdin.write("\n")
            r.stdin.flush()
        for r in runs:
            err = r.communicate(timeout=120)[1]
            self.assertEqual(r.returncode, 0, err)
        self.assertEqual(sorted(p.name for p in self.d.iterdir()), sorted([f"{i}.json" for i in range(12)] + ["built.json", "default_roster"]))
        self.assertEqual(json.loads((self.d / "7.json").read_text(encoding="utf-8")), [7] * 20000)
        self.assertEqual((self.d / B.ROSTER / "DATA").read_bytes(), bytes(200000))

    def test_the_start_program_loads_nothing_of_the_game(self):
        """It runs before the player's game has been read: anything loaded then would keep its placeholders."""
        code = "import sys, app.main; from nhl27core import gamedata as g; print(sorted(g.unresolved), 'nhl27core.ratings' in sys.modules)"
        out = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(ROOT)!r}); {code}"], capture_output=True, text=True,
                             env={**os.environ, "NHL27FM_GAMEDATA": str(self.d)})
        self.assertEqual(out.stdout.strip(), "[] False", out.stderr)


class Careers(unittest.TestCase):
    """The Be a Pro numbers that need no game: a rating's place on its EXP curve, line bands, the names of lineup places."""
    CURVE = [[i * 800, i * 800 + 799] for i in range(63)] + [[50400, 55000]]

    def test_ratings_from_exp(self):
        from nhl27core.beapro import xp
        with mock.patch.object(xp, "load", lambda name: {"curveOf": [[0, 0]], "curves": [self.CURVE]}):
            for r in (36, 70, 98, 99):
                lo, hi = xp.exp_range(0, 1, r)
                self.assertEqual((xp.rating(0, 1, lo), xp.rating(0, 1, hi)), (r, r))
            self.assertEqual(xp.exp_to_next(0, 1, 800 * 34 + 100), 700)
            self.assertIsNone(xp.exp_to_next(0, 1, 60000))
            self.assertEqual(xp.progress(0, 1, 800 * 34 + 400), 50)

    def test_line_from_the_score(self):
        from nhl27core.beapro import lines
        table = {"bands": {"G": [[7500, 10000], [5000, 7499], [2500, 4999], [0, 2499]]}, "start": [{"new": 8000}] * 13}
        pro = {"player": {"pos": "G"}, "line": 0, "store": {"scores": {"primary": 5200}}, "archetype": {"key": 11}, "roster": {"slots": ["g2"]}}
        with mock.patch.object(lines, "load", lambda name: table):
            st = lines.line_state(pro)
            self.assertEqual((st["current"]["name"], st["next"]["gap"], st["below"]["cushion"]), ("BACKUP", 2300, 201))
            self.assertEqual((st["nhlCut"], st["aboveCut"], st["slots"]), (5000, True, ["GOALIE 2"]))
            pro["archetype"] = None                          # a type the app does not know
            self.assertIsNone(lines.line_state(pro)["start"])

    def test_lineup_names(self):
        from nhl27core.beapro.lines import slot_label
        self.assertEqual([slot_label(s) for s in ("l2c", "pp_1lw", "pk3_2rd", "ev3_1c", "three_g1", "s4", "x1")],
                         ["LINE 2 C", "PP UNIT 1 LW", "PK 3-MAN UNIT 2 RD", "3-ON-3 UNIT 1 C", "THREES G1", "SHOOTOUT #4", "EXTRA ATTACKER 1"])

    def test_letters_and_targets(self):
        from nhl27core.beapro import lines
        mins = [x["min"] for x in lines.letters()]
        self.assertEqual(mins, sorted(mins, reverse=True))
        self.assertEqual([len(lines.targets(x)) for x in ("NHL", "AHL", "CHL", "?")], [4, 4, 4, 0])


class PastSeasons(Tmp):
    """The History pages' rules, on a made-up league of six clubs with one finished season and one being played."""
    @classmethod
    def setUpClass(cls):
        """The league rules load a table of the player's own game on import: an empty one here, and nobody else sees it."""
        import nhl27core
        names = ("league", "seasons")
        before = {m: getattr(nhl27core, m) for m in names if hasattr(nhl27core, m)}
        with mock.patch.dict(sys.modules), mock.patch.object(gamedata, "load", return_value=mock.MagicMock()):
            for m in names:
                sys.modules.pop("nhl27core." + m, None)
            cls.S = importlib.import_module("nhl27core.seasons")
        for m in names:
            delattr(nhl27core, m)
            if m in before:
                setattr(nhl27core, m, before[m])

    WON = {0: (3, 1), 1: (2, 2), 2: (2, 2), 3: (1, 3), 4: (1, 3), 5: (0, 4)}                  # club -> wins, losses

    def club(self, c, w, l, year=0, stage=0, league=0, **kw):
        r = dict.fromkeys(("reg_w", "reg_otw", "reg_sow", "reg_l", "reg_otl", "reg_sol", "reg_gf", "reg_ga", "reg_ppgf", "reg_ppt",
                           "reg_tsh", "reg_ppga", "longestwinningstreak"), 0)
        return {**r, "reg_w": w, "reg_l": l, "reg_gf": 3 * w, "reg_ga": 3 * l, "teamid": c, "year": year, "league": league,
                "key": 728 * c + 28 * (year + 1) + 4 * league + stage, **kw}

    def league(self, cup=True, playoffs=((0, 16, 5), (1, 14, 8), (2, 6, 7), (3, 1, 4))):
        rows = [self.club(c, w, l) for c, (w, l) in self.WON.items()]
        rows += [self.club(c, w, l, stage=1) for c, w, l in playoffs] + [self.club(c, 1 - c % 2, c % 2, year=1) for c in range(6)]
        rows += [self.club(40, 9, 0, league=1)]
        won = [(0, 0), (1, 0), (8, 0), (9, 1)] if cup else []
        win = [{"year": 0, "awardid": a, "award": None, "team": c, "playerid": -1, "player": ""} for a, c in won]
        goals = {(7, 2026, 0): [{"club": 1, "gp": 4, "g": 2, "a": 3, "pm": 1}, {"club": 3, "gp": 1, "g": 9, "a": 0, "pm": 0}],
                 (8, 2026, 0): [{"club": 1, "gp": 4, "g": 3, "a": 2, "pm": 1}], (9, 2026, 0): [{"club": 1, "gp": 4, "g": 9, "a": 9, "pm": 1}]}
        kid = datetime.date(2011, 5, 5)                                                       # too young to have been there
        men = [mock.Mock(pid=p, born=b) for p, b in ((7, datetime.date(1999, 1, 1)), (8, datetime.date(2000, 1, 1)), (9, kid))]
        fs = mock.Mock(players=men, date=datetime.date(2027, 10, 9))
        fs.db.table.return_value.cur_records = 6
        fs.__dict__["_season_rows"] = {"PjQY": rows, "winners": win, "stats": (goals, {}), "ubnj": [],
                                       "sbGR": [{"divisiongroup": 8 + c % 2, "conferencegroup": 6} for c in range(6)]}
        return fs

    def test_book(self):
        S = self.S
        fs = self.league()
        self.assertEqual([(s["label"], s["done"]) for s in S.seasons(fs)], [("2026-27", True), ("2027-28", False)])
        table = S.standings(fs, 0)
        self.assertEqual([r["club"] for r in table], [0, 1, 2, 3, 4, 5])
        self.assertEqual([r["club"] for r in table if r["rankDivision"] == 1], [0, 1])
        self.assertEqual(S.final(fs, 0), {"winner": 0, "loser": 1, "score": "4-2"})
        self.assertEqual([S.playoff_run(fs, 0, c)["text"] for c in range(5)],
                         ["STANLEY CUP CHAMPIONS", "LOST STANLEY CUP FINAL 2-4", "LOST SECOND ROUND 2-4", "LOST FIRST ROUND 1-4", "MISSED PLAYOFFS"])
        self.assertEqual([(r["pid"], r["pts"]) for r in S.scorers(fs, 0, 1)], [(8, 5), (7, 5)])
        self.assertIsNone(S.final(fs, 1))

    def test_playoffs_under_way(self):
        S = self.S
        fs = self.league(cup=False)
        self.assertFalse(S.seasons(fs)[0]["done"])
        self.assertEqual([S.playoff_run(fs, 0, c)["state"] for c in (0, 4)], ["playing", ""])

    def test_trades(self):
        S = self.S
        fs = self.league()
        deal = lambda day, who: {"date": day, "a": {"club": 1, "received": [{"pid": 7, "player": who}]},                    # noqa: E731
                                 "b": {"club": 2, "received": [{"year": 2028, "round": 1, "club": 1}]}}
        full = [{"date": 46600 + i, "transaction": 0} for i in range(3)]                                                  # a full log: 2027-08
        fs.__dict__["_season_rows"]["ubnj"] = full
        start = S.log_start(fs)
        self.assertEqual([t["date"] for t in S.trades(self.d, "BeAGM2@x", fs, [deal("2027-09-01", "Zoë Ünal")])], ["2027-09-01"])
        f = self.d / "trades" / "BeAGM2_x.json"
        kept = json.loads(f.read_text(encoding="utf-8"))
        self.assertEqual(kept[0]["a"]["received"][0]["player"], "Zoë Ünal")
        f.write_text(json.dumps(kept + [deal("2027-01-05", "Old"), deal(start, "From abandoned days"), 5]), encoding="utf-8")
        self.assertEqual([t["date"] for t in S.trades(self.d, "BeAGM2@x", fs, [deal("2027-09-01", "Zoë Ünal")])], ["2027-09-01", "2027-01-05"])
        fs.__dict__["_season_rows"]["ubnj"] = full + [{"date": 0, "transaction": 19}]                                    # the log still has room
        self.assertEqual(len(S.trades(self.d, "BeAGM2@x", fs, [deal("2027-09-01", "Zoë Ünal")])), 1)
        self.assertEqual(S.trades("", "", fs, []), [])


class UpdateCheck(unittest.TestCase):
    def ask(self, answer, current="0.4.0"):
        from nhl27core import updates as U
        kw = {"side_effect": answer} if isinstance(answer, Exception) else {"return_value": answer}
        with mock.patch.object(U, "fetch", **kw), mock.patch("sys.stderr"):
            return U.check(current)

    def test_versions(self):
        rel = lambda *tags: [{"tag_name": t, "prerelease": True} for t in tags]                                             # noqa: E731
        self.assertEqual(self.ask(rel("v0.4.0", "v0.3.1")), {"state": "current", "version": "0.4.0"})
        self.assertEqual(self.ask(rel("v0.9.0", "v0.10.0", "nightly")), {"state": "newer", "version": "0.10.0"})
        self.assertEqual(self.ask(rel("v0.3.1"))["state"], "current")                                                     # a build newer than GitHub's
        self.assertEqual(self.ask(rel("v0.4.0") + [{"tag_name": "v9.0.0", "draft": True}])["state"], "current")

    def test_no_answer(self):
        for bad in (OSError("offline"), ValueError("no JSON"), [], {"message": "limit"}, [{"tag_name": "x"}, 5]):
            self.assertEqual(self.ask(bad), {"state": "failed", "version": ""})

    def test_page_is_our_own(self):
        from nhl27core import updates as U
        self.assertEqual(U.page("0.5.0"), "https://github.com/mayorgergich/nhl27-franchise-manager/releases/tag/v0.5.0")
        self.assertEqual(U.page("../../evil"), U.PAGE)


class CareerRecord(unittest.TestCase):
    """The Career and Sim Check pages' rules, on a made-up career."""
    HOME = {"row": 1, "name": "Home", "abbr": "HOM", "league": "AHL", "fullName": "Home Club", "primary": 1, "secondary": 2}
    UP = {"row": 2, "name": "Up", "abbr": "UPC", "league": "NHL", "fullName": "Up Club", "primary": 3, "secondary": 4}

    def pro(self, date="2026-10-25", forms=(), level=14, club=None, start="2026-10-01", **kw):
        d0 = datetime.date.fromisoformat(start)
        club = club or self.HOME
        games = [{"date": (d0 + datetime.timedelta(days=2 * i)).isoformat(), "team": club, "opp": self.UP, "no": i + 1, "level": level, "form": f,
                  "toi": 900, "a": 0, "g": 0, "pm": 0, "shots": 1, "foTaken": 0, "foWon": 0} for i, f in enumerate(forms)]
        store = {"energy": 6, "health": 100, "xfp": 0, "xfactors": []}
        store.update(kw.pop("store", {}))
        p = {"date": date, "player": {"last": "Test", "first": "Pat", "born": "2007-01-02", "heightIn": 73, "ptype": 7, "index": 4000, "overall": 70},
             "teams": {"current": club}, "logic": {"tp": 0, "nodes": []}, "store": store, "games": games, "totals": [], "archetype": None,
             "ratings": [{"name": "overall", "live": 70}, {"name": "speed", "attr": 21, "live": 80, "exp": 900}]}
        p.update(kw)
        return p

    def test_goals(self):
        from nhl27core.beapro import guide
        g = guide.goals(self.pro(forms=[100, 40, 60, 50]))
        line, long = g["windows"]
        self.assertEqual([(b["status"], b["need"]) for b in line["bars"]], [("BEHIND", 68), ("BEHIND", 88)])        # (520 - 250) / 4, (600 - 250) / 4
        self.assertEqual((long["games"], long["bars"][0]["need"]), (4, 66))                                          # (1,300 - 250) / 16
        self.assertEqual([b["status"] for b in guide.goals(self.pro(forms=[70] * 9))["windows"][0]["bars"]], ["PASSED", "MISSED"])
        self.assertEqual(guide.goals(self.pro(forms=[0] * 7))["windows"][0]["bars"][0]["status"], "OUT OF REACH")
        pre = guide.goals(self.pro(forms=[72, 70], level=7, club=self.UP))
        self.assertEqual((pre["windows"], pre["preseason"]["status"], pre["inside"]), ([], "ON TRACK", True))
        down = self.pro(forms=[72, 60], level=7, club=self.UP)
        down["teams"] = {"current": self.HOME}                                                                       # sent down after the preseason
        self.assertEqual([w["games"] for w in guide.goals(down)["windows"]], [0, 0])

    def test_energy_lost_in_a_sim(self):
        from nhl27core.beapro import energy, guide
        with mock.patch.object(energy, "weekly_gain", lambda h: 6):
            self.assertEqual(guide.mondays("2026-01-04", "2026-01-05"), 1)
            self.assertEqual([guide.sim_loss(e, 100, "2026-01-23", 151)["lost"] for e in (12, 0)], [132, 120])
            for e in range(13):
                last = guide.safe_until(e, 100, "2026-03-03")
                n = (datetime.date.fromisoformat(last) - datetime.date(2026, 3, 3)).days
                self.assertEqual((guide.sim_loss(e, 100, "2026-03-03", n)["lost"], guide.sim_loss(e, 100, "2026-03-03", n + 1)["lost"] > 0), (0, True), e)

    def test_record(self):
        from nhl27core.beapro import career
        with tempfile.TemporaryDirectory() as t:
            home = Path(t)
            a, b = self.pro("2026-10-05", [50, 60]), self.pro("2026-10-25", [50, 60, 70])
            other = self.pro("2026-10-10", [50, 99])                                             # the same days played again another way
            twin = self.pro("2026-10-25", [10])
            twin["player"] = dict(twin["player"], born="2006-05-05")                             # another career under the same name
            for p in (b, a, other, twin):
                self.assertTrue(career.record(home, p, 5))
            self.assertFalse(career.record(home, a, 4))                                          # an older file of a day already known
            self.assertEqual([d["date"] for d in career.past(home, b)], ["2026-10-05", "2026-10-25"])
            self.assertEqual([d["date"] for d in career.past(home, a)], ["2026-10-05"])          # nothing from after the open save
            self.assertEqual([g["form"] for g in career.games(career.past(home, b))], [50, 60, 70])
            self.assertEqual(len(career.past(home, twin)), 1)
            (career.folder(home, b) / "2026-10-07.json").write_text("{", encoding="utf-8")       # a damaged file is no fault
            self.assertEqual(len(career.past(home, b)), 2)

    def test_season_rows(self):
        from nhl27core.beapro import career
        sk = bytearray(52)
        struct.pack_into("<HHHBBI", sk, 0, 4000, 7, 2026, 0, 1, 9000)
        sk[0x29], sk[0x16], sk[0x0C], sk[0x1E] = 8, 2, 3, 5
        go = bytearray(48)
        struct.pack_into("<HHHBBI", go, 0, 4000, 9, 2026, 0, 0, 7200)
        go[0x27], go[0x12], go[0x24], go[0x16] = 2, 5, 60, 1
        table = lambda rows: struct.pack("<II", len(rows), 0) + b"".join(rows)                   # noqa: E731
        body = bytes(4) + b"".join(struct.pack("<I", 4) + bytes(4) for _ in range(9)) + bytes(4) + table([]) + table([bytes(go)]) + table([]) + \
            table([bytes(52), bytes(sk)])
        got = career.read_seasons(body, 4000)
        self.assertEqual([(r["team"], r["year"], r["gp"], r["g"], r["a"], r["pts"], r["toi"]) for r in got], [(7, 2026, 8, 2, 3, 5, 9000)])
        got = career.read_seasons(body, 4000, True)
        self.assertEqual([(r["team"], r["gp"], r["ga"], r["sa"], r["w"]) for r in got], [(9, 2, 5, 60, 1)])
        for n in range(len(body)):                                                               # a body cut anywhere is no crash
            career.read_seasons(body[:n], 4000)


class Fonts(unittest.TestCase):
    def test_every_symbol_on_the_pages_is_in_a_shipped_font(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtGui import QGuiApplication, QRawFont
        app = QGuiApplication.instance() or QGuiApplication([])          # noqa: F841 (fonts need it)
        fonts = [QRawFont(str(f), 20) for f in (ROOT / "app/fonts").glob("*.ttf")]
        self.assertTrue(fonts and all(f.isValid() for f in fonts))
        for p in sorted((ROOT / "app").rglob("*.qml")):
            missing = {c for c in p.read_text(encoding="utf-8") if ord(c) > 126 and not any(f.supportsCharacter(ord(c)) for f in fonts)}
            self.assertEqual(missing, set(), p.name)


class Tables(unittest.TestCase):
    def test_tuning_table(self):
        """One table with two rows of 16-bit numbers, written by hand."""
        from nhl27core.gamefiles.tables import read_brk, s16
        head = bytes([3, 0, 0]) + struct.pack("<h", 1)
        name = struct.pack("<II", 1, 0)                                 # 16-bit, no name
        body = bytes([5]) + name + struct.pack("<I", 2 | 3 << 8) + struct.pack("<2H", 0, 2) + struct.pack("<3H", 7, 65535, 9)
        t, = read_brk(bytes([3, 0, 1]) + head[3:] + body)
        self.assertEqual((t.index, t.rows, [s16(r[0]) for r in t.cells], t.spans()), (5, 2, [[7, -1], [9]], [[7, 65535], [9]]))


class Pictures(Tmp):
    """Logos and faces, with a picture and a game folder made by hand."""

    @staticmethod
    def block(alpha, a_bits, c0, c1, c_bits):
        return bytes(alpha) + a_bits.to_bytes(6, "little") + struct.pack("<HHI", c0, c1, c_bits)

    def game(self):
        """A 64 x 60 picture: blocks in one square of 16 x 16; block (0, 0) solid red, (column 1, row 0) red to blue per line
        with see-through ends, (column 0, row 1) solid blue, everything else clear."""
        blocks = [bytes(16)] * 256
        red, blue = 0xF800, 0x001F
        blocks[0] = self.block((255, 255), 0, red, blue, 0)
        blocks[4] = self.block((255, 0), sum(1 << 3 * i for i in (0, 4, 8, 12)), red, blue, 0b11111111_10101010_01010101_00000000)
        blocks[1] = self.block((255, 255), 0, blue, red, 0)
        info = bytearray(0xB8)
        info[0x0C] = 0x3C
        struct.pack_into("<HH", info, 0x16, 64, 60)
        pack = lambda b: struct.pack(">IBBH", len(b), 0, 0x70, len(b)) + b                            # stored, not compressed
        a, b = pack(bytes(info)), pack(b"".join(blocks))
        (self.d / "game/Data").mkdir(parents=True)
        (self.d / "game/Data/x.cas").write_bytes(b"...." + a + b)
        spot = [0, 4, len(a), 0, 4 + len(a), len(b)]
        return {"archives": ["Data/x.cas"], "logo": {"7": spot}, "mark": {}, "face": {"12": spot}, "clubs": {"testville bears": 7}}

    def test_decode(self):
        from nhl27core.gamefiles import pictures
        w, h, px = pictures.read(self.d / "game", cat := self.game(), "face", 12)
        at = lambda x, y: tuple(px[4 * (64 * y + x):4 * (64 * y + x) + 4])
        self.assertEqual((w, h, len(px)), (64, 60, 64 * 60 * 4))
        self.assertEqual([at(0, 0), at(3, 3), at(0, 4), at(8, 0)], [(255, 0, 0, 255)] * 2 + [(0, 0, 255, 255), (0, 0, 0, 0)])
        self.assertEqual([at(5, y) for y in range(4)], [(255, 0, 0, 255), (0, 0, 255, 255), (170, 0, 85, 255), (85, 0, 170, 255)])
        self.assertEqual([at(4, y)[3] for y in range(4)], [0, 0, 0, 0])
        self.assertIsNone(pictures.read(self.d / "game", cat, "face", 13))

    def test_pages(self):
        from nhl27core import media
        self.addCleanup(media._STATE.clear)
        team = mock.Mock(abbr="TVB", full_name="Testville Bears", primary=0xC8102E, secondary=0x192168)
        player, save = object(), mock.Mock()
        save.rec_bytes.return_value = bytes(media.ART_ID) + struct.pack("<H", 12) + bytes(9)
        env = {"NHL27FM_GAMEDATA": str(self.d), "NHL27FM_HOME": str(self.d / "home")}
        with mock.patch.dict(os.environ, env):
            media.open_game(None)
            self.assertEqual((media.club_mark(team).split(":")[1], media.club_mark(team)[-1], media.face_url(save, player)), ("TVB", ":", ""))
            self.make("pictures.json", text=json.dumps(self.game()))
            self.make("home/cache/pictures/0123abcd/face-12.png")                   # of the game before its update
            media.open_game(self.d / "game")
            self.assertFalse((self.d / "home/cache/pictures/0123abcd").exists())
            self.assertTrue(media.club_mark(team).endswith(":7"))
            self.assertEqual(media.face_url(save, player), "image://game/face/12")
            self.assertEqual(media.load("mark", "7"), media.load("logo", "7"))
            (self.d / "game/Data/x.cas").unlink()
            self.assertIsNone(media.load("face", "12"))
            media.open_game(None)
            self.assertEqual(media.face_url(save, player), "")                      # not read before, and no game to read it from
            with mock.patch.dict(os.environ, {"NHL27FM_PICTURES": "0"}):
                media.open_game(self.d / "game")
                self.assertEqual((media.club_mark(team)[-1], media.face_url(save, player)), (":", ""))

    def test_kept_after_the_first_time(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import QSize
        from app.pictures import GamePictures
        from nhl27core import media
        self.addCleanup(media._STATE.clear)
        self.make("pictures.json", text=json.dumps(self.game()))
        with mock.patch.dict(os.environ, {"NHL27FM_GAMEDATA": str(self.d), "NHL27FM_HOME": str(self.d / "home")}):
            media.open_game(self.d / "game")
            pictures, size = GamePictures(), QSize()
            first = pictures.requestImage("face/12", size, QSize(32, 30))
            self.assertEqual((size.width(), size.height(), first.width(), first.height()), (64, 60, 32, 30))
            (self.d / "game/Data/x.cas").unlink()
            again = pictures.requestImage("face/12", size, QSize())
            self.assertEqual((again.width(), again.pixelColor(0, 0).name(), again.pixelColor(20, 20).alpha()), (64, "#ff0000", 0))
            self.assertTrue(pictures.requestImage("logo/7", size, QSize()).isNull())
            self.assertEqual([p.name for p in media.cached("face", 12).parent.iterdir()], ["face-12.png"])

    def test_packed_names(self):
        """Names packed with the code a = 0, b = 10, end = 11 (lowest bit first)."""
        from nhl27core.gamefiles.archive import _Names
        end, a, b = -1, -1 - ord("a"), -1 - ord("b")
        tree = (b, end, a, 0)                                            # the last pair is the start
        bits, offsets = "", []
        for name in ("ab", "ba", "abba", ""):
            offsets.append(len(bits))
            bits += name.replace("b", "10").replace("a", "0") + "11"
        words = int(bits[::-1], 2).to_bytes(8, "little")
        toc = bytes(60) + struct.pack(">2I", *struct.unpack("<2I", words)) + struct.pack(">4i", *tree)
        h = (60, 0, 4, 0, 0, 0, 0, 0, 60, 0, 0, 4, 2, 4, 68)
        self.assertEqual(_Names(toc, h).starting(offsets, "ab"), [(0, "ab"), (2, "abba")])


@unittest.skipUnless(os.environ.get("NHL27FM_TEST_GAME"), "set NHL27FM_TEST_GAME to the game folder")
class RealGame(Tmp):
    def test_build(self):
        from nhl27core.gamefiles.build import BUILDERS, LOC, build
        build(os.environ["NHL27FM_TEST_GAME"], self.d)
        for n in BUILDERS:
            self.assertNotIn(LOC, (self.d / n).read_text(encoding="utf-8"), n)
        from nhl27core.gamefiles import pictures
        cat = json.loads((self.d / "pictures.json").read_text(encoding="utf-8"))
        for kind, number, size in (("logo", cat["clubs"]["edmonton oilers"], (512, 512)), ("mark", cat["clubs"]["boston bruins"], (128, 128)),
                                   ("face", next(iter(cat["face"])), (512, 340))):
            w, h, px = pictures.read(os.environ["NHL27FM_TEST_GAME"], cat, kind, number)
            self.assertEqual((w, h), size)
            self.assertTrue(0 in px[3::4] and 255 in px[3::4])
        for code in (self.CAREERS, self.NEW_FRANCHISE):
            out = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(ROOT)!r})\n{code}"], capture_output=True, text=True,
                                 encoding="utf-8", env={**os.environ, "NHL27FM_GAMEDATA": str(self.d), "PYTHONIOENCODING": "utf-8"})
            self.assertEqual(out.stdout.strip(), "ok", out.stderr)

    NEW_FRANCHISE = """
from unittest import mock
from PySide6.QtCore import QObject, Signal
from app import league_page as L
class Backend(QObject):
    teamsChanged = Signal()
none = {"v": None, "s": "V"}                                # a brand-new franchise has no season statistics yet
board = L.LeagueBoard(Backend())
board._state, board._save = "ready", object()
board._data = {"game_date": "2026-09-16", "stats": {"season_year": none, "regular": none, "playoffs": none},
               "standings": {"playoff_line": None}, "injuries": {"count": 0}, "transactions": {"rows": 0, "empty_rows": 0}}
with mock.patch.object(L.SC, "season_start_year", return_value=2026), mock.patch.object(board, "_mine", return_value=(None, None)):
    info = board._get_info()
    assert (info["season"], info["stats"], board._get_leaders()) == ("2026-27", False, []), info
    row = dict(abbr="", gp=0, w=0, l=0, otl=0, pts=0, pct=None, rw=0, diff=0, playoff=None, conference=0, rank_conference=1)
    clubs = [{**row, "club": i, "name": f"Club {i}", "division": i % 2, "rank_division": i // 2 + 1} for i in range(4)]
    board._save = mock.Mock(teams=[])
    board._data["standings"].update(nhl={"columns": list(clubs[0]), "rows": [list(c.values()) for c in clubs]},
                                    groups={"divisions": [[0, "North"], [1, "South"]], "conferences": [[0, "West"]]})
    shown = [r["name"] for r in board._get_standings()[0]["rows"]]
    assert shown == ["NORTH", "CLUB 0", "CLUB 2", "SOUTH", "CLUB 1", "CLUB 3"], shown
print("ok")
"""

    CAREERS = """
from nhl27core.beapro import convo, energy, lines, save, traits, xp
from nhl27core.beapro.data import ATTRS, GOALIE_ATTRS, load
import struct
assert sorted(a["key"] for a in save.archetypes()) == list(range(13))
for key in range(13):
    for i in range(1, len(GOALIE_ATTRS if key >= 10 else ATTRS)):
        for r in range(36, 100):
            lo, hi = xp.exp_range(key, i, r)
            assert xp.rating(key, i, lo) == xp.rating(key, i, hi) == r and (r == 36 or lo == last + 1), (key, i, r)
            last = hi
for goalie in (False, True):                                # every node can be reached
    tree, own = traits.tree(goalie), set()
    while new := {n["node"] for n in traits.frontier(own, goalie)}:
        own |= new
    assert own == set(tree), (goalie, len(own), len(tree))
    names = [x["name"] for x in energy.xfactor_prices(goalie)]
    assert len(names) >= 5 and all(names)
x = load("xfactors")
assert not {str(i) for i in x["skaterIds"] + x["goalieIds"]} - set(x["names"])
for kind in "FDG":
    b = lines.bands(kind)
    assert b[0][2] == 10000 and b[-1][1] == 0 and all(p[1] > q[1] and p[1] <= q[2] + 1 for p, q in zip(b, b[1:])), (kind, b)      # the game's own bands overlap by a point
assert len(load("lines")["start"]) == 13 and len(load("convo")["speakers"]) == 6
kv = struct.pack("<Q", 3) + b"".join(struct.pack("<Ii", *v) for v in ((0xF2, 6), (0xF1, 85), (18, 8000)))
xf = struct.pack("<QHBB", 1, 0, 7, 2)
st = save.read_store(struct.pack("<II", 0, len(kv)) + kv + struct.pack("<I", len(xf)) + xf)
assert (st["energy"], st["health"], st["xfp"], st["scores"]["primary"], st["xfactors"]) == (6, 85, None, 8000, [{"id": 7, "tier": 2}]), st
assert save.read_store(b"")["energy"] is None and save.read_games(b"") == []
print("ok")
"""


if __name__ == "__main__":
    unittest.main()
