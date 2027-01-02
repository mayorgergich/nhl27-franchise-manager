"""The Roster Manager. Most of it needs no game: a small made-up roster (invented players and clubs) goes through the same code
as the game's. With NHL27FM_TEST_GAME set to a game folder, also the default roster of that game. python -m unittest"""
import csv
import datetime
import hashlib
import io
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

from nhl27core import container as C, emulator, places, store, tdb  # noqa: E402
from nhl27core.gamefiles import build, rosters as GR                # noqa: E402

TEXT, NUMBER = 0, 3
RATINGS = """iCvN ujcW oRUd YqXz ShqX VlLd fRaZ KQBB DCvJ ObeE Hvje OTvp KrwV zRrS TUty ckxF pyYq YqOX kIjD bEdA oskO oisw seUB gUBy POYr
fdgB Nhuq nMNR DTrq ejux vcIl mshm UqhP LMNx SiKH oLxj miXH iGzh uvqy iRWs LERV hmtT fzEr eBkv IJhd FSSN""".split()
CARD = [("game_id", "zIBw", 16), ("ptype", "sFgQ", 4), ("skill_overall", "FLFh", 7), ("c_overall", "covr", 7), ("growthtier", "AMoQ", 4),
        ("growthletter", "feBm", 3), ("growthspeed", "EsZw", 3), ("playerstyle", "styl", 4)] + [(c, c, 7) for c in RATINGS]
SPOTS = [("l1c", "sp1c"), ("l1lw", "sp1l"), ("d1ld", "sp1d"), ("g1", "sp_g"), ("pp1c", "sppp")]
# table -> [(name, code, bits)]; more than 16 bits = text
SCHEMA = {
    "cPbu": [("game_id", "zIBw", 16), ("firstname", "PedH", 160), ("lastname", "RMbQ", 240), ("position", "aljv", 3), ("team", "BSXd", 10),
             ("jersey", "jrsy", 7), ("proteam", "prot", 7), ("hasportrait", "port", 1), ("year", "dnFq", 8), ("month", "pLKJ", 4),
             ("day", "iwsK", 5), ("draftround", "Ujcc", 4), ("draftyear", "WzKY", 8), ("contractclause0", "clau", 3), ("cupswon", "cups", 4)],
    "yvSd": CARD, "yuHm": CARD, "ajmx": [("game_id", "zIBw", 16)], "lVMf": [("game_id", "zIBw", 16)],
    "ulGe": [("team", "BSXd", 10), ("key", "kkey", 16), ("playerindex", "TWSX", 16), ("jersey", "jrsy", 7), ("captain", "capt", 2),
             ("playerstyle", "styl", 4), ("rosterstatus", "rsta", 1)] + [(n, c, 1) for n, c in SPOTS],
    "caBZ": [("index", "qEfv", 16), ("playerid", "qFky", 16), ("table", "tabl", 2)], "QEoV": [("playerindex", "TWSX", 16)],
    "LScw": [("team", "BSXd", 10), ("jerseynumber", "jrsy", 7)], "sayM": [("playerid", "qFky", 16)],
    "ttOk": [("index", "qEfv", 10), ("nickname", "nHXc", 160), ("cityname", "city", 160), ("artabbr", "abbr", 40), ("ahlaffiliate", "affi", 8), ("active", "actv", 1)]}
CLUBS = {0: "Alba Owls", 1: "Bree Foxes", 36: "Alba Owlets", 37: "Bree Cubs", 100: "Norrby IF", 101: "Tavla HK", 200: "Westland"}
POOL_ID, POOL_ENTRY = 57010, 56600                       # a custom player of the game: numbers of its special range


def database(rows: dict[str, list[dict]]) -> bytes:
    """A database with the tables of SCHEMA; every table has room for eight more rows."""
    body, index = bytearray(), b""
    for name, fields in SCHEMA.items():
        texts, bit, defs, at = [f for f in fields if f[2] > 16], 0, b"", {}
        for n, code, bits in texts + [f for f in fields if f[2] <= 16]:              # texts first: they start on a byte
            defs += struct.pack("<II4sI", TEXT if bits > 16 else NUMBER, bit, code[::-1].encode(), bits)
            at[n], bit = (bit, bits), bit + bits
        size, recs = (bit + 7) // 8, bytearray()
        for row in rows[name]:
            v = 0
            for n, x in row.items():
                v |= (int.from_bytes(x.encode(), "little") if isinstance(x, str) else x) << at[n][0]
            recs += v.to_bytes(size, "little")
        index += name[::-1].encode() + struct.pack("<I", len(body))
        n = len(rows[name])
        body += struct.pack("<IIIIHHIBBHII", 2, size, bit - 1, 0, n + 8, n, 0, len(fields), 0, 0, 0, 0) + defs + recs + bytes(8 * size + 4)
    out = bytearray(struct.pack("<2sHIIIII", b"DB", 0x800, 0, 28 + len(index) + len(body), 0, len(SCHEMA), 0) + index + bytes(4) + body)
    tdb.fix_crcs(out)
    return bytes(out)


def made_up_roster() -> bytes:
    """Six clubs with 24 players each (20 dress), a national team with players of the first, one free agent, one custom player."""
    from nhl27core import ratings as R
    rows = {n: [] for n in SCHEMA}
    for t in [*range(68), 100, 101, 200]:
        rows["ttOk"].append({"index": t, "nickname": CLUBS.get(t, f"Club {t}"), "cityname": CLUBS.get(t, f"Club {t}").split()[0],
                             "artabbr": f"C{t}", "ahlaffiliate": t + 37 if t < 32 else 0, "active": 1})

    def player(pid, club, n, pos):
        goalie = pos == 4
        # name as the game stores it: UTF-8
        rows["cPbu"].append({"game_id": pid, "firstname": f"Åke{n}", "lastname": f"Test{pid}", "position": pos, "team": club + 1 if club is not None else 0,
                             "jersey": n + 1, "proteam": {0: 1, 36: 1, 1: 2, 37: 2}.get(club, 0), "year": 100, "month": 3, "day": 9, "draftyear": 255,
                             "contractclause0": 2})
        kind, ptype = ("goalie", 1) if goalie else ("skater", 4 if pos == 3 else 6)
        own = dict.fromkeys(R.inputs(kind), 60 + n)
        calc = R.compute(kind, ptype, own)
        rows["yuHm" if goalie else "yvSd"].append({"game_id": pid, "ptype": ptype, "growthtier": 4, "growthletter": 3, "growthspeed": 3, **own,
                                                   **{c: calc[c] for c in R.composites(kind)}, "skill_overall": calc["FLFh"], "c_overall": calc["FLFh"]})
        rows["lVMf" if goalie else "ajmx"].append({"game_id": pid})

    def entry(pid, kind=0):
        rows["caBZ"].append({"index": len(rows["caBZ"]) + 1, "playerid": pid, "table": kind})
        return len(rows["caBZ"])

    def on_team(club, slot, pid):
        spots = {n: 1 for i, (n, _) in enumerate(SPOTS) if [0, 1, 12, 18, 0][i] == slot}
        rows["ulGe"].append({"team": club, "key": club * 40 + slot, "playerindex": entry(pid), "jersey": slot + 1, "captain": {0: 1, 1: 2, 2: 2}.get(slot, 0),
                             "rosterstatus": int(slot < 20), **spots})
    pid = 100
    for club in (0, 1, 36, 37, 100, 101):
        for n in range(24):
            player(pid, club, n, 4 if n in (18, 19, 23) else 3 if 12 <= n < 18 or n == 22 else n % 3)
            on_team(club, n, pid)
            pid += 1
    for slot in range(20):
        on_team(200, slot, 100 + slot)
    player(pid, None, 5, 0)                                  # the free agent
    rows["QEoV"].append({"playerindex": entry(pid)})
    player(POOL_ID, None, 6, 0)
    rows["caBZ"].append({"index": POOL_ENTRY, "playerid": POOL_ID, "table": 1})
    rows["sayM"].append({"playerid": POOL_ID})
    rows["LScw"].append({"team": 1, "jerseynumber": 99})
    return database(rows)


def tree(folder: Path) -> dict:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(Path(folder).rglob("*")) if p.is_file()}


def slot(folder: Path, name: str, dec: bytes, title="Custom Roster") -> Path:
    """A roster slot `name` with the database `dec`, wrapped as the default roster is."""
    with mock.patch.object(GR, "NAME", name):
        store.write_tree(GR.slot(dec, title, "", 1790000000), folder / name)
    return folder / name


def fresh_game_data(cls):
    """Modules keep the game data they were loaded with. What other tests have loaded is put aside for this class and comes back
    afterwards; what this file itself has imported, and all that those modules use, stays."""
    ours = {n: m for n, m in sys.modules.items() if n.split(".")[0] in ("nhl27core", "app") and not hasattr(m, "__path__")}
    stay, new = set(), {m.__name__ for m in (C, emulator, places, store, tdb, build, GR)}
    while new:
        stay |= new
        used = [x for n in new for x in list(vars(ours[n]).values())]
        new = {getattr(x, "__name__" if isinstance(x, type(sys)) else "__module__", None) for x in used} & set(ours) - stay
    aside = set(ours) - stay

    def put(there):
        for n in [n for n in sys.modules if n in aside]:
            del sys.modules[n]
        for n in aside:
            package, _, name = n.rpartition(".")
            vars(sys.modules[package]).pop(name, None)
            if there:
                sys.modules[n] = ours[n]
                setattr(sys.modules[package], name, ours[n])
    put(False)
    cls.addClassCleanup(put, True)


class Rosters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        t = tempfile.TemporaryDirectory()
        cls.addClassCleanup(t.cleanup)
        cls.game = Path(t.name).resolve()
        kinds = {**dict.fromkeys(range(32), ("NHL", "pro")), **dict.fromkeys(range(36, 68), ("AHL", "pro")), 100: ("Testligan", "europe"), 101: ("Testligan", "europe"),
                 200: ("National teams (men)", "national")}
        fields = {t: {c: {"name": n, "type": "string" if b > 16 else "int", "lo": "0", "hi": str(2 ** min(b, 16) - 1), "status": "NAME-BASED", "constant": False}
                      for n, c, b in SCHEMA[t]} for t in GR.PLAYER_TABLES}
        world = {"teams": {str(t): {"name": CLUBS.get(t, f"Club {t}"), "abbr": f"C{t}", "league": 0, "leagueName": k[0], "category": k[1], "sheet": "full"}
                           for t, k in kinds.items()}, "fields": fields}
        moves = {"tables": {t: {n: [c, b] for n, c, b in f} for t, f in SCHEMA.items()}, "sids": dict.fromkeys(GR.PLAYER_TABLES, "zIBw")}
        # what the pages load besides: made up as well
        chemistry = {**dict.fromkeys(("T6", "T7", "T20", "T37", "T82", "T83", "T84", "XF0"), []), "rgQY": {}}
        growth, words = {"GD": [[0] * 20] * 29, "DV": [[0] * 8] * 27}, {"tier": {g: [f"Tier {i}" for i in range(10)] for g in ("FWD", "DEF", "GOA")}, "unknown": "?"}
        for n, x in (("roster_world.json", world), ("rostermoves.json", moves), ("chemistry.json", chemistry), ("growth_tables.json", growth),
                     ("scouting_labels.json", words)):
            (cls.game / n).write_text(json.dumps(x), encoding="utf-8")
        p = mock.patch.dict(os.environ, {"NHL27FM_GAMEDATA": str(cls.game)})
        p.start()
        cls.addClassCleanup(p.stop)
        fresh_game_data(cls)
        global RS, RM
        from nhl27core import rostermoves as RM, rosters as RS
        cls.db = made_up_roster()
        (cls.game / build.ROSTER).parent.mkdir()
        slot((cls.game / build.ROSTER).parent, "RosterCustom0", cls.db, "Default")
        cls.default = RS.Roster(cls.game / build.ROSTER)

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name).resolve()
        self.saves = self.d / "saves"
        self.saves.mkdir()
        self.home = store.Home(self.d / "home")
        self.running = [False]                               # what each look at the emulator says; the last one stays
        self.folder = store.SaveFolder(self.home, self.saves, lock=self.look)

    def look(self):
        busy = self.running.pop(0) if len(self.running) > 1 else self.running[0]
        return emulator.LockState(busy, None, [], ["?"] if busy else [])

    def save(self, changes=None, ops=(), name="Mine", roster=None):
        return RS.save_new(roster or self.default, self.folder, self.home, name, {100: {"oRUd": 88}} if changes is None and not ops else changes or {}, ops)

    def nothing_written(self, before):
        self.assertEqual(tree(self.saves), before)
        self.assertEqual(list(self.folder.staging_dir().iterdir()), [])

    # ---------------------------------------------------------------- the made-up roster itself
    def test_the_made_up_roster_is_a_roster(self):
        self.assertTrue(tdb.crcs_ok(self.db))
        clubs = [b for b in RM.check(self.db) if any(b.startswith((f"team {t} ", f"team {t}:")) for t in (0, 1, 36, 37)) or not b.startswith("team")]
        self.assertEqual(clubs, [])
        p = self.default.by_pid[100]
        self.assertEqual((p.name, p.team, p.pos, len(self.default.players)), ("Åke0 Test100", "Alba Owls", "C", 146))

    # ---------------------------------------------------------------- saving
    def test_a_new_slot_with_every_edit_in_it(self):
        ops = [{"op": "move", "pid": 100, "dst": 1, "swap": 124}, {"op": "move", "pid": 200, "dst": 37, "swap": None},
               {"op": "move", "pid": 125, "dst": 100, "swap": None},
               {"op": "create", "first": "New", "last": "Van Skater", "template": 101, "team": 36, "clearXf": False},
               {"op": "create", "first": "New", "last": "Goalie", "template": 118, "team": None, "clearXf": False}]
        out = self.save({100: {"oRUd": 90, RS.TIER: 2, "cPbu.cups": 3}}, ops)
        self.assertEqual((out["slot"], out["title"]), ("RosterCustom0", "Mine"))
        r = RS.Roster(self.saves / "RosterCustom0")
        p, new, goalie = r.by_pid[100], *(next(p for p in r.players if p.last == n) for n in ("Van Skater", "Goalie"))
        self.assertEqual((p.team, r.ratings(p)["oRUd"], r.potential(p)[0]), ("Bree Foxes", 90, 2))
        self.assertEqual([r.by_pid[x].team for x in (124, 200, 125)], ["Alba Owls", "Bree Cubs", "Norrby IF"])
        self.assertEqual((new.team, r.ratings(new), goalie.team, goalie.kind), ("Alba Owlets", r.ratings(r.by_pid[101]), "", "goalie"))
        self.assertIn("Westland", [m["name"] for m in r.memberships(p)])                       # the national team stays
        self.assertEqual(RS.manager_names(self.home.root)["RosterCustom0"], {"name": "Mine", "hash": RS.db_hash(self.saves / "RosterCustom0")})
        self.assertEqual(RM.check_all(r.sd.dec, self.db), [])

    def test_never_overwrites(self):
        for n in (0, 1, 3):
            slot(self.saves, f"RosterCustom{n}", self.db)
        before = tree(self.saves)
        self.assertEqual(self.save()["slot"], "RosterCustom2")
        self.assertEqual({k: v for k, v in tree(self.saves).items() if not k.startswith("RosterCustom2/")}, before)

    # ---------------------------------------------------------------- saving over the open one
    def mine(self, name="Mine"):
        """A roster the app wrote, opened."""
        return RS.Roster(self.saves / self.save(name=name)["slot"])

    def over(self, r, value=91, name=""):
        return RS.save_over(r, self.folder, self.home, name, {100: {"oRUd": value}})

    def rating(self, slot="RosterCustom0"):
        r = RS.Roster(self.saves / slot)
        return r.ratings(r.by_pid[100])["oRUd"]

    def backups(self, slot="RosterCustom0"):
        return sorted(p for p in (self.home.root / "backups" / slot).glob("*") if p.is_dir())

    def test_over_itself_with_a_backup_and_back_again(self):
        for n in range(1, 11):                               # every place is used: over itself still works
            slot(self.saves, f"RosterCustom{n}", self.db)
        r, first = self.mine(), tree(self.saves)
        out = self.over(r)
        self.assertEqual((out, self.rating()), ({"slot": "RosterCustom0", "title": "Mine", "players": 1}, 91))
        second = tree(self.saves)
        self.assertEqual({k: v for k, v in second.items() if not k.startswith("RosterCustom0/")}, {k: v for k, v in first.items() if not k.startswith("RosterCustom0/")})
        self.assertEqual(tree(self.backups()[0] / "RosterCustom0"), {k[14:]: v for k, v in first.items() if k.startswith("RosterCustom0/")})
        self.over(RS.Roster(self.saves / "RosterCustom0"), 95, "Renamed")
        self.assertEqual((self.rating(), RS.manager_names(self.home.root)["RosterCustom0"]["name"]), (95, "Renamed"))
        for files, value in ((second, 91), (first, 88)):     # one step back at a time, byte for byte
            self.assertTrue(RS.before_over(self.home.root, "RosterCustom0"))
            self.assertEqual(RS.undo_over(self.folder, self.home, "RosterCustom0"), {"slot": "RosterCustom0", "title": "Mine"})
            self.assertEqual((tree(self.saves), self.rating()), (files, value))
        with self.assertRaisesRegex(ValueError, "no roster to put back"):
            RS.undo_over(self.folder, self.home, "RosterCustom0")
        self.assertEqual(len(self.backups()), 4)             # what an undo replaced is kept as well
        self.assertEqual(list(self.folder.staging_dir().iterdir()), [])

    def test_over_a_roster_made_in_the_game(self):
        r = RS.Roster(slot(self.saves, "RosterCustom4", self.db, "The game's"))
        before = tree(self.saves)
        self.assertEqual(self.over(r)["slot"], "RosterCustom4")
        RS.undo_over(self.folder, self.home, "RosterCustom4")
        self.assertEqual(tree(self.saves), before)
        self.assertNotIn("RosterCustom4", RS.manager_names(self.home.root))

    def test_over_is_refused(self):
        r = self.mine()
        before = tree(self.saves)
        for looks in ([True], [False, True], [False, False, True]):     # the game: from the start, while preparing, right before the swap
            with self.subTest(looks), self.assertRaises(store.SafetyError):
                self.running = list(looks)
                self.over(r)
            self.nothing_written(before)
        self.running, self.folder.menu_ok = [True], lambda: True        # at its main menu: a franchise may be written then, a roster not
        with self.assertRaises(store.SafetyError):
            self.folder.guard("RosterCustom0")
        self.running = [False]
        for other in (self.default, RS.Roster(slot(self.d, "RosterCustom0", self.db)), RS.Roster(slot(self.saves, "RosterDownload0", self.db))):
            with self.subTest(other.slot), self.assertRaisesRegex(ValueError, "only a custom roster"):
                self.over(other)
        with self.assertRaisesRegex(ValueError, "nothing to save"):
            RS.save_over(r, self.folder, self.home, "", {})
        with mock.patch.object(RS.Roster, "build_db", lambda r, c, o: r.sd.dec), self.assertRaisesRegex(ValueError, "verification"):
            self.over(r)
        self.over(RS.Roster(self.saves / "RosterCustom0"), 70)          # somebody else saved it meanwhile
        before = tree(self.saves)
        with self.assertRaisesRegex(store.SaveChanged, "changed since it was opened"):
            self.over(r)
        self.nothing_written(before)

    def test_over_changed_right_before_the_swap(self):
        r = self.mine()

        def swap(folder, *a, **kw):
            (self.saves / "RosterCustom0" / "NAME").write_bytes(b"the game was here")
            real(folder, *a, **kw)
        real = store.SaveFolder._swap
        with mock.patch.object(store.SaveFolder, "_swap", swap), self.assertRaises(store.SaveChanged):
            self.over(r)
        self.assertEqual(((self.saves / "RosterCustom0" / "NAME").read_bytes(), self.rating()), (b"the game was here", 88))

    def test_over_takes_a_failed_swap_back(self):
        r = self.mine()
        before = tree(self.saves)

        def move(a, b):
            if Path(b) == self.saves / "RosterCustom0" and "new" in Path(a).parts:
                raise OSError("disk")
            real(a, b)
        real = store.move
        with mock.patch.object(store, "move", move), self.assertRaisesRegex(store.SafetyError, "previous save is in place"):
            self.over(r)
        self.nothing_written(before)

    def test_over_cut_off_is_finished_at_the_next_start(self):
        for cut in (1, 2):                                   # power cut before / after the new roster came in
            with self.subTest(cut):
                r, n = self.mine(), [0]

                def move(a, b):
                    n[0] += 1
                    if n[0] > cut:
                        raise KeyboardInterrupt
                    real(a, b)
                    if n[0] == 2:
                        raise KeyboardInterrupt
                real = store.move
                with mock.patch.object(store, "move", move), self.assertRaises(KeyboardInterrupt):
                    RS.save_over(r, self.folder, self.home, "", {100: {"oRUd": 91}})
                self.assertEqual((self.saves / r.slot.name).exists(), cut == 2)
                self.assertEqual(len(self.folder.recover()), 1)
                self.assertEqual((self.rating(r.slot.name), self.folder.pending_journals()), (91, []))

    def test_undo_is_refused(self):
        self.over(self.mine())
        before = tree(self.saves)
        self.running = [True]
        with self.assertRaises(store.SafetyError):
            RS.undo_over(self.folder, self.home, "RosterCustom0")
        self.running = [False]
        f = self.backups()[0] / "RosterCustom0" / "DATA"
        good = f.read_bytes()
        f.write_bytes(good[:-1] + bytes([good[-1] ^ 1]))     # a damaged backup
        with self.assertRaises(store.SafetyError):
            RS.undo_over(self.folder, self.home, "RosterCustom0")
        f.write_bytes(good)
        self.nothing_written(before)
        h = RS.manager_names(self.home.root)["RosterCustom0"]
        RS.remember_name(self.home.root, "RosterCustom0", "Mine", "another", before=h["before"])        # saved in the game since
        with self.assertRaisesRegex(store.SaveChanged, "nothing was put back"):
            RS.undo_over(self.folder, self.home, "RosterCustom0")
        self.nothing_written(before)

    def test_pages_save_over_and_put_back(self):
        rm = self.board()
        rm.openRoster("base")
        rm.select(100)
        rm.bumpOverall(3)
        self.assertEqual((rm.info["over"], rm.info["canOver"], rm.info["canSave"]), ("", False, True))
        rm.setName("My roster")
        rm._save()
        self.assertEqual((rm.info["over"], rm.info["canOver"], rm.info["canUndo"]), ("CUSTOM ROSTER 1", False, False))
        rm.select(100)
        was = rm.card["ovr"]
        rm.bumpOverall(2)
        self.assertEqual((rm.info["canOver"], rm.info["overName"]), (True, "MY ROSTER"))
        rm._save(over=True)
        self.assertEqual((rm.info["msgOk"], rm.info["key"], rm.info["title"], rm.info["pending"], rm.info["canUndo"]), (True, "RosterCustom0", "MY ROSTER", False, True), rm.info["msg"])
        self.assertEqual(len([x for x in rm.library if x["slot"]]), 1)
        rm._undo_over()
        rm.select(100)
        self.assertEqual((rm.info["msgOk"], rm.info["title"], rm.info["canUndo"], rm.card["ovr"]), (True, "MY ROSTER", False, was), rm.info["msg"])

    def test_only_slots_0_to_10(self):
        for n in range(11):
            (self.saves / f"RosterCustom{n}").mkdir()
        with self.assertRaisesRegex(ValueError, "no free"):
            self.save()
        self.assertEqual(len(list(self.saves.iterdir())), 11)

    def test_a_slot_that_appears_meanwhile_is_left_alone(self):
        def write(r, out, *a, **kw):
            real(r, out, *a, **kw)
            slot(self.saves, "RosterCustom0", self.db, "The game's")
        real = RS.Roster.write_new
        with mock.patch.object(RS.Roster, "write_new", write), self.assertRaisesRegex(store.SafetyError, "appeared"):
            self.save()
        self.assertEqual(C.read_param(self.saves / "RosterCustom0")["title"], "The game's 1")
        self.assertEqual(list(self.folder.staging_dir().iterdir()), [])

    def test_refused_while_the_game_runs(self):
        for looks in ([True], [False, True]):                # from the start; started while the roster was being prepared
            with self.subTest(looks), self.assertRaises(store.SafetyError):
                self.running = list(looks)
                self.save()
            self.nothing_written({})

    def test_the_save_checks_itself(self):
        edit, move = {100: {"oRUd": 88}}, [{"op": "move", "pid": 100, "dst": 1, "swap": 124}]
        for changes, ops in ((edit, ()), ({}, move)):        # a writer that loses the edit
            with self.subTest(changes), mock.patch.object(RS.Roster, "build_db", lambda r, c, o: r.sd.dec), self.assertRaisesRegex(ValueError, "verification"):
                self.save(changes, ops)
            self.nothing_written({})
        with self.assertRaisesRegex(ValueError, "nothing to save"):
            self.save({}, ())

    def test_never_numbers_into_the_custom_players(self):
        """The game crashes on a new player or entry number in its special range; the ordinary ones go on after the highest."""
        one = [{"op": "create", "first": "New", "last": "Skater", "template": 100, "team": 0}]
        self.save({}, one)
        r = RS.Roster(self.saves / "RosterCustom0")
        entries = {r.db.table("caBZ").get(i, "qEfv") for i in range(r.db.table("caBZ").cur_records)}
        self.assertEqual({p.pid for p in r.players} - set(self.default.by_pid), {245})
        self.assertEqual(entries - set(range(1, 166)), {166, POOL_ENTRY})
        before = tree(self.saves)                             # a numbering that does it anyway is caught before anything is written
        with mock.patch.object(RM, "_free_id", lambda r, want=None: 57011), self.assertRaisesRegex(ValueError, "player id 57011 .* special range"):
            self.save({}, one)
        self.nothing_written(before)
        buf = bytearray(self.db)
        m = RM._R(buf)
        m.put_rows("caBZ", m.rows("caBZ") + [RM._edit_rec(m, "caBZ", m.rows("caBZ")[0], {"index": 56700})])
        self.assertIn("new roster entry 56700 is in the game's special range", " ".join(RM.check_all(buf, self.db)))
        with self.assertRaisesRegex(ValueError, "special range"):
            RM.create(bytearray(self.db), "New", "Skater", 100, 0, want_id=57011)

    def test_name_and_dates(self):
        long = "Ж" * 60 + "語" * 20
        out = self.save(name=long)
        param = C.read_param(self.saves / out["slot"])
        self.assertTrue(long.startswith(out["title"]) and len(out["title"].encode()) in range(120, 128))
        self.assertEqual((param["title"], param["subtitle"]), (out["title"], out["title"]))
        self.assertEqual((self.saves / out["slot"] / "sce_sys/param.bin").stat().st_size, 1328)
        meta = RS.Roster(self.saves / out["slot"]).meta
        self.assertEqual(meta["FileDisplayName"], out["title"])
        self.assertLess(abs(datetime.datetime.strptime(meta["FileModifiedDate"], "%Y%m%d%H%M%S") - datetime.datetime.now()), datetime.timedelta(minutes=5))
        self.assertEqual(self.save(name="")["title"], "Custom Roster 2")

    def test_the_same_edit_gives_the_same_bytes(self):
        when = datetime.datetime(2026, 10, 1, 12, 0, tzinfo=datetime.timezone.utc)
        for n in "ab":
            (self.d / n).mkdir()
            self.default.write_new(self.d / n / "RosterCustom4", "Same", {100: {"oRUd": 88}}, when=when)
        self.assertEqual(tree(self.d / "a"), tree(self.d / "b"))

    # ---------------------------------------------------------------- moves
    def test_the_club_a_move_starts_from(self):
        club = lambda *r: RM.club([{"team": t, "category": c, "primary": p} for t, c, p in r])      # noqa: E731
        self.assertEqual(club((0, "pro", True), (200, "national", False), (33, "pro", False)), 0)
        self.assertEqual(club((101, "europe", False), (100, "europe", True)), 100)
        self.assertIsNone(club((200, "national", True)))
        self.assertIsNone(club())

    def test_moves_that_cannot_be(self):
        with self.assertRaisesRegex(ValueError, "no spare goalie .* swap"):                     # two goalies left, both dress
            self.default.build_db({}, [{"op": "move", "pid": 100 + 96 + 23, "dst": 101}, {"op": "move", "pid": 100 + 96 + 18, "dst": 101}])
        with self.assertRaisesRegex(ValueError, "already"):
            self.default.build_db({}, [{"op": "move", "pid": 196, "dst": 100}])
        with self.assertRaisesRegex(ValueError, "on no club"):
            self.default.build_db({}, [{"op": "move", "pid": 244, "dst": None}])

    # ---------------------------------------------------------------- national teams
    def squad(self, db):
        """{player: sheet row} of the national team: everybody who dresses for Alba in the made-up roster."""
        m = RM._model(bytearray(db))
        return m, {m.pid(d): d for d in m.u if d[m.C["team"]] == 200}

    def test_a_player_takes_a_place_on_a_national_team(self):
        m0, was = self.squad(self.db)
        m, now = self.squad(self.default.build_db({}, [{"op": "join", "pid": 124, "dst": 200, "out": 100}]))
        self.assertEqual(set(now), set(was) - {100} | {124})
        a, b = was[100], now[124]
        self.assertEqual({m.xname[k] for k in a if a[k] != b[k]} - {"key", "playerindex", "playerstyle", "jersey"}, set())       # the lines and the letter
        self.assertEqual(sum(d[m.C["captain"]] == 1 for d in now.values()), 1)
        for pid in (100, 124):                               # clubs, numbers and the player records stay
            club = [d for d in m.u if m.pid(d) == pid and d[m.C["team"]] != 200]
            self.assertEqual([d[m.C["team"]] for d in club], [0 if pid == 100 else 1])
        self.assertEqual(m.r.rows("cPbu"), m0.r.rows("cPbu"))

    def test_spares_join_and_leave(self):
        ops = [{"op": "join", "pid": 124 + n, "dst": 200, "out": None} for n in range(8)]
        m, now = self.squad(self.default.build_db({}, ops))
        self.assertEqual((len(now), sum(d[m.C["rosterstatus"]] for d in now.values())), (28, 20))
        with self.assertRaisesRegex(ValueError, "full"):
            self.default.build_db({}, [*ops, {"op": "join", "pid": 132, "dst": 200, "out": None}])
        m, now = self.squad(self.default.build_db({}, [*ops, {"op": "leave", "pid": 100, "src": 200}]))                          # a spare takes the lines
        self.assertEqual((100 in now, len(now), sum(d[m.C["rosterstatus"]] for d in now.values())), (False, 27, 20))

    def test_national_teams_refuse(self):
        for op, why in (({"op": "leave", "pid": 100, "src": 200}, "no spare"), ({"op": "leave", "pid": 118, "src": 200}, "two goalies"),
                        ({"op": "join", "pid": 100, "dst": 200, "out": None}, "already"), ({"op": "join", "pid": 124, "dst": 200, "out": 118}, "another position"),
                        ({"op": "join", "pid": 124, "dst": 200, "out": 125}, "not on"), ({"op": "join", "pid": 124, "dst": 1, "out": None}, "not a national team"),
                        ({"op": "leave", "pid": 124, "src": 200}, "not on")):
            with self.assertRaisesRegex(ValueError, why):
                self.default.build_db({}, [op])

    def test_a_free_agent_on_a_national_team_only(self):
        """Main team = the national team, as in the game's own roster; off it again: a free agent as before."""
        there = self.save(ops=[{"op": "join", "pid": 244, "dst": 200, "out": None}])
        r = RS.Roster(self.saves / there["slot"])
        self.assertEqual([(m["team"], m["primary"]) for m in r.memberships(r.by_pid[244])], [(200, True)])
        m = RM._model(bytearray(r.build_db({}, [{"op": "leave", "pid": 244, "src": 200}])))
        self.assertEqual((m.r.g("cPbu", m.bio[244], "team"), m.r.n("QEoV")), (0, 1))

    def test_pages_show_and_change_a_national_team(self):
        rm = self.board()
        rm.openRoster("base")
        self.assertIn(("NATIONAL TEAMS (MEN)", 20), [(x["name"], x["count"]) for x in rm.leagues])
        rm.setLeague("NATIONAL TEAMS (MEN)")
        self.assertEqual((rm.info["teams"], rm.info["matches"]), (["ALL TEAMS", "WESTLAND"], 20))
        rm.setTeam("WESTLAND")
        self.assertEqual({x["team"] for x in rm.rows}, {"ALBA OWLS"})                                # on their clubs, and listed here
        rm.select(124)
        rm.setNation(rm.card["natOpts"][0])
        rm.setNationOut(next(x for x in rm.card["natOutOpts"] if "TEST100 " in x))
        rm.joinNation()
        self.assertTrue(rm.info["opOk"], rm.info["opMsg"])
        self.assertEqual((rm.info["matches"], [x["state"] for x in rm.card["squads"]]), (20, ["NEW"]))
        self.assertIn(124, [x["pid"] for x in rm.rows])
        self.assertEqual([x["text"] for x in rm.changes], ["TO WESTLAND · IN PLACE OF ÅKE0 TEST100"])
        rm.select(100)
        self.assertEqual([(x["state"], x["undo"]) for x in rm.card["squads"]], [("REPLACED BY ÅKE0 TEST124", True)])
        rm.undoNation(200)
        self.assertEqual((rm.info["pending"], [x["state"] for x in rm.card["squads"]]), (False, [""]))
        rm.leaveNation(200)
        self.assertFalse(rm.info["opOk"])                                                           # nobody to take the lines
        rm.select(124)
        rm.setNation(rm.card["natOpts"][0])
        rm.joinNation()
        rm.select(100)
        rm.leaveNation(200)
        self.assertEqual((len(rm._ops), rm.info["opOk"]), (2, True))
        rm.removeOp(0)                                                                               # the spare is needed
        self.assertEqual(len(rm._ops), 2)
        rm._save()
        self.assertTrue(rm.info["msgOk"], rm.info["msg"])
        rm.setLeague("NATIONAL TEAMS (MEN)")
        self.assertEqual((rm.info["matches"], {100, 124} & {x["pid"] for x in rm.rows}), (20, {124}))

    def test_csv_of_a_national_team_has_everybody(self):
        from nhl27core import rostercsv as RC
        op = {"op": "join", "pid": 124, "dst": 200, "out": 100}
        files = RC.export(self.default, self.d / "nat", league="NATIONAL TEAMS (MEN)")
        self.assertEqual(sum(n for _, n in files), 20)
        self.assertEqual(RC.read(self.default, [str(f) for f, _ in files], {}, [op])["ops"], [op])    # an import keeps the pending ones

    # ---------------------------------------------------------------- downloaded rosters
    def test_encrypted_and_broken_rosters_do_not_open(self):
        good = slot(self.saves, "RosterDownload0", self.db)
        self.assertTrue(RS.opens(good))
        self.assertEqual(C.peek(good, 4), self.db[:4])
        self.assertFalse(RS.opens(slot(self.saves, "RosterDownload1", random.Random(7).randbytes(300000))))
        (self.saves / "RosterCustom5").mkdir()
        (self.saves / "RosterCustom6").mkdir()
        for n in ("DATA", "INDEX"):
            (self.saves / "RosterCustom6" / n).write_bytes(b"\1\2\3")
        self.assertFalse(RS.opens(self.saves / "RosterCustom5") or RS.opens(self.saves / "RosterCustom6"))

    def test_a_download_is_saved_as_a_custom_roster(self):
        """Every kind of slot has its own version number: a new custom roster gets the one of custom rosters."""
        s = slot(self.saves, "RosterDownload0", self.db)
        data = (s / "DATA").read_bytes()
        self.assertEqual(data.count(GR.VERSION), 1)
        (s / "DATA").write_bytes(data.replace(GR.VERSION, struct.pack("<d64s", 99, b"other")))
        r = RS.Roster(s)
        with mock.patch.object(RS, "has_default", lambda: False), self.assertRaisesRegex(ValueError, "default roster"):
            self.save(roster=r)
        self.assertEqual(self.save(roster=r)["slot"], "RosterCustom0")
        self.assertEqual(C.read_slot(self.saves / "RosterCustom0").vfile("__SaveloadVer")[16:], GR.VERSION)

    def test_which_roster_the_game_uses(self):
        for kind, n, name in (("None", 0, ""), ("Custom", 3, "RosterCustom3"), ("Download", 0, "RosterDownload0"), ("Custom", -1, "")):
            with tempfile.TemporaryDirectory() as t:
                slot(Path(t), "Profile0", f'{{"Roster": {{"ActiveRosterType": "{kind}", "ActiveRosterSaveSlot": {n}}}}}'.encode())
                a = RS.active_roster(Path(t))
                self.assertEqual((a["ok"], a["type"], a["name"]), (True, kind, name))
        self.assertFalse(RS.active_roster(self.saves)["ok"])

    # ---------------------------------------------------------------- the save folder
    def test_a_folder_with_rosters_only(self):
        for n in ("RosterDownload0", "Profile0"):
            slot(self.saves, n, b"?" * 99)
        self.assertTrue(places.only_rosters(self.saves))
        self.assertEqual(places.saves_in(self.saves), self.saves)
        self.assertEqual([(s["slot"], s["group"]) for s in store.list_slots(self.saves)], [("RosterDownload0", "online-roster"), ("Profile0", "other")])
        (self.saves / "BeAPro0").mkdir()
        self.assertFalse(places.only_rosters(self.saves))

    # ---------------------------------------------------------------- the pages' side
    def board(self):
        from PySide6.QtCore import QObject, Signal

        from app.rosters_page import RosterManagerBoard

        class Backend(QObject):
            headerChanged, toast = Signal(), Signal(str, str)
        b = Backend()
        b.home, b.folder, b.save_dir, b._lock = self.home, self.folder, self.saves, self.look()
        b.csv_dir = lambda create=False: self.d
        board = RosterManagerBoard(b)
        board.refresh()
        return board

    def test_pages_without_any_roster(self):
        """A franchise, no roster slot, no Profile0, and a default roster that could not be read."""
        (self.saves / "BeAGM0").mkdir()
        with mock.patch.object(RS, "has_default", lambda: False):
            rm = self.board()
            for tab in ("ratings", "team", "new", "fields"):
                rm.setTab(tab)
                self.assertEqual((rm.info["ready"], rm.info["baseMissing"], rm.info["canSave"], rm.library, rm.rows, rm.card, rm.org["ready"], rm.changes),
                                 (False, True, False, [], [], {}, False, []))
            for do in (rm.addMove, rm.addNew, rm.undoMove, rm.revertPlayer, rm.discard, rm.save, lambda: rm.bumpOverall(1), lambda: rm.setGroup("G"),
                       lambda: rm.setNew("last", "Van"), lambda: rm.openRoster("base")):
                do()
            self.assertEqual((rm.info["active"], rm.info["error"]), ("NOT KNOWN", ""))
            self.assertNotRegex(rm.info["activeWarn"], "(?i)errno|profile0")
        self.nothing_written({})

    def test_pages_edit_and_save(self):
        slot(self.saves, "RosterDownload0", random.Random(7).randbytes(3000), "Online")
        rm = self.board()
        self.assertEqual([(x["key"], x["locked"]) for x in rm.library], [("base", False), ("RosterDownload0", True)])
        rm.openRoster("RosterDownload0")
        self.assertEqual((rm.info["key"], rm.info["players"]), ("base", 146))
        rm.select(244)
        self.assertFalse(rm.card["canMove"])                 # the free agent
        rm.select(100)
        rm.bumpOverall(3)
        rm.setNew("first", "New")
        for text in ("Van", "Van ", "Van S"):                 # typed: the space has to stay
            rm.setNew("last", text)
            self.assertEqual(rm.card["newLast"], text)
        rm.addNew()
        rm.setName("My roster")
        self.assertEqual((rm.info["editedPlayers"], rm.info["canSave"]), (2, True))
        rm.openRoster("RosterDownload0")
        self.assertEqual(rm.info["editedPlayers"], 2)        # another roster never drops the edits
        rm._save()
        self.assertEqual((rm.info["msgOk"], rm.info["key"], rm.info["title"], rm.info["editedPlayers"]), (True, "RosterCustom0", "MY ROSTER", 0), rm.info["msg"])

    # ---------------------------------------------------------------- a game whose default roster can't be read
    def test_the_rest_is_built_without_the_default_roster(self):
        def broken(g, when):
            raise ValueError("a version of the game that looks different")
        game = mock.Mock(return_value=mock.Mock())
        with mock.patch.multiple(build, Game=game, BUILDERS={"x.json": lambda g: [1]}), mock.patch.dict(os.environ, {"NHL27FM_GAMEDATA": str(self.d / "gd")}):
            from nhl27core import gamedata
            with mock.patch.object(GR, "default_slot", lambda g, when: {"DATA": b"1", "sce_sys/param.bin": b"2"}):
                build.build("no game", self.d / "gd")
            self.assertTrue(gamedata.ready() and RS.has_default())
            (gamedata.default_roster() / "DATA").unlink()
            self.assertFalse(gamedata.ready())               # it was there and is gone: build again
            with mock.patch.object(GR, "default_slot", broken):
                build.build("no game", self.d / "gd")
            self.assertTrue(gamedata.ready())
            self.assertFalse(RS.has_default() or gamedata.default_roster().exists())

    # ---------------------------------------------------------------- many at once
    def test_many_at_once_gives_what_one_by_one_gives(self):
        """rosterbatch against rostermoves' single functions, which were tested in the game."""
        one = bytearray(self.db)
        RM.move(one, 101, 1)
        RM.move_any(one, 200, 101, src_team=100)
        pid, _ = RM.create(one, "New", "Van", 105, team=36)
        fa, _ = RM.create(one, "Net", "Minder", 119, team=None)
        ops = [{"op": "move", "pid": 101, "dst": 1}, {"op": "move", "pid": 200, "dst": 101},
               {"op": "create", "first": "New", "last": "Van", "template": 105, "team": 36}, {"op": "create", "first": "Net", "last": "Minder", "template": 119, "team": None}]
        m, n = RM._model(one), RM._model(bytearray(self.default.build_db({}, ops)))
        self.assertEqual([o["newPid"] for o in ops[2:]], [pid, fa])
        for m_ in (m, n):                                    # the contract clauses and primary clubs are cleared / set on top
            for p in (101, 200, pid, fa):
                m_.r.setf("cPbu", m_.bio[p], "contractclause0", 0)
                m_.r.setf("cPbu", m_.bio[p], "team", 0)
        for t in SCHEMA:
            self.assertEqual(m.r.rows(t), n.r.rows(t), t)

    def test_numbers_can_be_swapped_and_taken_ones_are_refused(self):
        j = "cPbu.jrsy"
        r = self.reopen({100: {j: 2}, 101: {j: 1}})
        self.assertEqual([next(f["value"] for f in r.field_rows(r.by_pid[p]) if f["name"] == "JERSEY") for p in (100, 101)], [2, 1])
        with self.assertRaisesRegex(ValueError, "#3 is not free"):
            self.default.build_db({100: {j: 3}})

    def reopen(self, edits, ops=()):
        ops = [dict(o) for o in ops]
        out = RS.save_new(self.default, self.folder, self.home, "x", edits, ops)
        return RS.Roster(self.saves / out["slot"])

    # ---------------------------------------------------------------- spreadsheets
    @staticmethod
    def label(code):
        from nhl27core import ratings as R
        return R.label("skater", code)

    def sheet(self, r=None, **kw):
        """An export -> ((skaters' rows, goalies' rows), a function that writes rows to a file and imports it)."""
        from nhl27core import rostercsv as RC
        r = r or self.default
        files = [f for f, _ in RC.export(r, self.d / "x", **kw)]
        rows = [list(csv.DictReader(io.StringIO(f.read_text(encoding="utf-8-sig")))) for f in files]

        def read(sk, go=(), encoding="utf-8-sig", delimiter=",", **kw):
            paths = []
            for n, part in (("sk", sk), ("go", go)):
                if part:
                    paths.append(self.d / f"{n}.csv")
                    with open(paths[-1], "w", newline="", encoding=encoding) as fh:
                        w = csv.DictWriter(fh, part[0].keys(), delimiter=delimiter)
                        w.writeheader()
                        w.writerows(part)
            return RC.read(r, paths, **kw)
        return rows, read

    def test_csv_untouched_changes_nothing(self):
        (sk, go), read = self.sheet()
        for how in ({}, {"encoding": "cp1252", "delimiter": ";"}, {"encoding": "utf-16", "delimiter": "\t"}):
            got = read(sk, go, **how)
            self.assertEqual((got["edits"], got["ops"], got["notes"], got["rows"]), ({}, [], [], len(sk) + len(go)), how)
        for x in sk:                                          # a spreadsheet's 88.0
            x["Number"] += ".0"
        self.assertEqual(read(sk)["edits"], {})

    def test_csv_is_sorted_for_reading(self):
        (sk, _), _ = self.sheet()
        order = [(x["League"], x["Team"]) for x in sk]
        self.assertEqual(list(dict.fromkeys(order)), [("NHL", "Alba Owls"), ("NHL", "Bree Foxes"), ("AHL", "Alba Owlets"), ("AHL", "Bree Cubs"),
                                                      ("Testligan", "Norrby IF"), ("Testligan", "Tavla HK"), ("", ""), ("", "Free agent")])
        self.assertEqual(list(sk[0])[:8], ["ID", "First", "Last", "Team", "League", "Pos", "Number", "Type"])
        (sk, _), _ = self.sheet(by_name=True)
        self.assertEqual([x["Last"] for x in sk], sorted(x["Last"] for x in sk))
        (sk, go), _ = self.sheet(league="AHL")
        self.assertEqual({x["Team"] for x in sk + go}, {"Alba Owlets", "Bree Cubs"})
        self.assertIn("Number: 1 to 99", (self.d / "x-columns.txt").read_text(encoding="utf-8-sig"))

    def test_csv_edits_trades_and_new_players(self):
        (sk, go), read = self.sheet()
        by = {x["ID"]: x for x in sk + go}
        rating = self.label("oRUd")
        by["100"].update({"First": "Zoë", "Last": "Other", rating: "88", "Birth year": "2004"})
        by["101"]["Team"], by["125"]["Team"] = "Bree Foxes", "alba owls"                       # a trade
        by["102"]["Team"], by["244"]["Team"] = "Free agent", "Tavla HK"                        # a release, a signing
        by["113"].update({"Pos": "C", "Type": "Sniper"})
        new = [{**by["103"], "ID": "", "First": "Åsa", "Last": "New", "Number": "77", rating: "91"},
               {**dict.fromkeys(sk[0], ""), "First": "Only", "Last": "Few", "Pos": "D", "Team": "Norrby IF", "Birth year": "2007"}]
        net = {**dict.fromkeys(go[0], ""), "First": "Net", "Last": "Minder", "Pos": "G"}
        got = read(sk + new, [*go, net])
        self.assertEqual((got["notes"], got["moved"], got["created"]), ([], 4, 3))
        r = self.reopen(got["edits"], got["ops"])
        (sk2, go2), read2 = self.sheet(r)
        now = {x["ID"]: x for x in sk2 + go2}
        self.assertEqual([now["100"][h] for h in ("First", "Last", rating, "Birth year")], ["Zoë", "Other", "88", "2004"])
        self.assertEqual([now[p]["Team"] for p in ("101", "125", "102", "244")], ["Bree Foxes", "Alba Owls", "Free agent", "Tavla HK"])
        self.assertEqual((now["113"]["Pos"], now["113"]["Type"]), ("C", "Sniper"))
        added = {x["Last"]: x for x in sk2 + go2 if x["ID"] not in by}
        self.assertEqual({k: (x["First"], x["Team"], x["Pos"]) for k, x in added.items()},
                         {"New": ("Åsa", "Alba Owls", by["103"]["Pos"]), "Few": ("Only", "Norrby IF", "LD"), "Minder": ("Net", "Free agent", "G")})
        self.assertEqual((added["New"][rating], added["New"]["Number"], added["Few"]["Birth year"]), ("91", "77", "2007"))
        with mock.patch("nhl27core.rostercsv.LAST_OWN_ID", 245):
            again = read2(sk + new, [*go, net])              # the same file once more: nobody twice, nobody moves again
        self.assertEqual((again["ops"], set(again["edits"]) - {101, 125}), ([], set()))      # their old numbers may be free now

    def test_csv_bad_cells_are_named_and_left_out(self):
        (sk, go), read = self.sheet()
        by = {x["ID"]: x for x in sk}
        by["100"].update({self.label("oRUd"): "120", self.label("iCvN"): "fast", "Team": "Nowhere", "Birth month": "2", "Birth day": "31"})
        by["101"].update({"Number": by["102"]["Number"]})
        by["103"].update({"Pos": "G"})
        rows = [*sk, {**by["105"], "First": "Copied", "Last": "Row"}, {**dict.fromkeys(sk[0], ""), "First": "Half"}, {**by["106"], "ID": "x"}]
        got = read(rows)
        self.assertEqual((got["edits"], got["ops"]), ({}, []))
        text = "\n".join(got["notes"])
        for want in (": 120 is not possible", ": fast is not possible", "no club Nowhere", "is no date", "is not free", "Pos: G", "Empty the ID cell to add Copied Row",
                     "Half not added", "x is not a number"):
            self.assertIn(want, text)
        self.assertEqual(len(got["notes"]), 9, got["notes"])
        (self.d / "other.csv").write_text("Rec,Name\n1,A\n")
        from nhl27core import rostercsv as RC
        self.assertIn("franchise", RC.read(self.default, [self.d / "other.csv"])["notes"][0])

    def test_csv_from_the_pages(self):
        rm, went = self.board(), []
        rm.imported.connect(lambda: went.append(1))
        with mock.patch("app.rosters_page.QTimer.singleShot", lambda ms, f: f()):
            rm.openRoster("base")
            rm.exportCsv()
            self.assertTrue(rm.csv["ok"] and rm.csv["exported"], rm.csv["msg"])
            f = next(self.d.glob("*-skaters.csv"))
            rows = list(csv.reader(io.StringIO(f.read_text(encoding="utf-8-sig"))))
            rows[1][rows[0].index("Team")] = "Free agent"
            rows[2][rows[0].index(self.label("oRUd"))] = "12"
            rows.append([{"First": "Add", "Last": "Ed", "Pos": "LW"}.get(h, "") for h in rows[0]])
            with open(f, "w", newline="", encoding="utf-8") as fh:
                csv.writer(fh).writerows(rows)
            rm.importCsv([str(f)])
            self.assertEqual((rm.csv["msg"], went), ("1 CHANGED VALUE · 1 TEAM CHANGE · 1 NEW PLAYER: ADDED TO THE PENDING EDITS", [1]))
            self.assertEqual(len(rm.changes), 3)
            self.assertIn("LW", next(c for c in rm.changes if c["name"] == "ADD ED")["text"])
            rm.importCsv([str(f)])                            # once more: still one new player
            self.assertEqual((rm.csv["msg"], len(rm._ops)), ("1 NEW PLAYER: ADDED TO THE PENDING EDITS", 2))
            rm._save()
            self.assertTrue(rm.info["msgOk"], rm.info["msg"])


# ==================================================================================================== a real game
def fixed_edit(out: Path) -> str:
    """One edit of the default roster with a fixed date; the digest of every byte of it is the same on every system."""
    from nhl27core import gamedata, rostermoves as RM, rosters as RS
    r = RS.Roster(gamedata.default_roster())
    nhl = [p for p in r.players if p.league == "NHL"]
    a = max(nhl, key=lambda p: (r.overall(p), p.pid))
    dst = next(x["row"] for x in RM.teams(r.sd.dec, ("NHL",)) if x["row"] not in [m["team"] for m in r.memberships(a)])
    ops = [{"op": "move", "pid": a.pid, "dst": dst, "swap": None},
           {"op": "create", "first": "Test", "last": "Skaterson", "template": a.pid, "team": dst, "clearXf": True}]
    r.write_new(out / "RosterCustom0", "Fixed Edit", {a.pid: {r_code: 77 for r_code in ("oRUd", "bEdA")}}, ops,
                when=datetime.datetime(2026, 10, 1, 12, 0, tzinfo=datetime.timezone.utc))
    return hashlib.sha256(b"".join(k.encode() + v for k, v in tree(out / "RosterCustom0").items())).hexdigest()


def real_checks(d: Path):
    """On the default roster of a real game: it opens, moves between leagues keep it consistent, a save comes back complete."""
    from nhl27core import gamedata, rostermoves as RM, rosters as RS
    t = unittest.TestCase()
    r = RS.Roster(gamedata.default_roster())
    t.assertEqual((len(r.db.tables), tdb.crcs_ok(r.sd.dec), RM.check(r.sd.dec, allow_default_quirks=True)), (59, True, []))
    t.assertGreater(len(r.players), 8000)
    teams = RM.movable_teams(r.sd.dec)
    kinds = {k: [x["row"] for x in teams if x["leagueName"] == k or x["category"] == k] for k in ("NHL", "AHL", "ECHL", "PWHL", "europe", "junior", "alumni")}
    t.assertEqual({k: len(v) >= 6 for k, v in kinds.items()}, dict.fromkeys(kinds, True))
    clubs = {}
    for p in r.players:
        clubs.setdefault(RM.club(r.memberships(p)), []).append(p)
    lineup, code = r.db.table("ulGe"), {n: c[0] for n, c in RM.NAMES["ulGe"].items()}
    entry = {r.db.table("caBZ").get(i, "qEfv"): r.db.table("caBZ").get(i, "qFky") for i in range(r.db.table("caBZ").cur_records)}
    spare = {lineup.get(i, code["team"]) for i in range(lineup.cur_records) if not lineup.get(i, code["rosterstatus"])
             and r.by_pid[entry[lineup.get(i, code["playerindex"])]].group == "F"}                    # clubs with a forward who does not dress
    rnd, ops, used, changes = random.Random(27), [], set(), {}
    several = next(p for p in r.players if sum(m["category"] in RM.MOVABLE_CATEGORIES for m in r.memberships(p)) > 1 and p.league != "NHL")
    for src, dst in (("NHL", "NHL"), ("NHL", "AHL"), ("AHL", "NHL"), ("europe", "junior"), ("ECHL", "europe"), ("PWHL", "PWHL"), ("junior", "NHL")):
        a, b = rnd.choice([x for x in kinds[src] if x in spare - used and any(p.group == "F" for p in clubs.get(x, []))]), None
        used.add(a)
        b = rnd.choice([x for x in kinds[dst] if x not in used])
        used.add(b)
        p = rnd.choice([p for p in clubs[a] if p.group == "F"])
        ops.append({"op": "move", "pid": p.pid, "dst": b, "swap": None})
        changes[p.pid] = {RS.TIER: 3, "bEdA": 71}
    ops.append({"op": "move", "pid": several.pid, "dst": next(x for x in kinds["europe"] if x not in used), "swap": None})
    goalie = next(p for p in r.players if p.kind == "goalie")
    ops += [{"op": "create", "first": "Test", "last": "Goalie", "template": goalie.pid, "team": None, "clearXf": True},
            {"op": "create", "first": "Test", "last": "Skaterson", "template": several.pid, "team": kinds["NHL"][0], "clearXf": False}]
    saves, home = d / "saves", store.Home(d / "home")
    saves.mkdir()
    out = RS.save_new(r, store.SaveFolder(home, saves, lock=lambda: emulator.LockState(False, None, [], [])), home, "Every league", changes, ops)
    n = RS.Roster(saves / out["slot"])
    t.assertEqual(len(n.players), len(r.players) + 2)
    new = [p for p in n.players if p.pid not in r.by_pid]
    t.assertTrue(all(p.pid < RM.SPECIAL_FROM for p in new) and {p.team for p in new} == {"", teams[0]["fullName"]}, new)
    whole = lambda x, db: db.data[db.table(x).start:db.table(x).data_crc_off]                         # noqa: E731
    t.assertEqual({x.name for x in r.db.tables if whole(x.name, r.db) != whole(x.name, n.db)}, {*GR.PLAYER_TABLES, "ulGe", "caBZ", "QEoV"})
    (d / "fixed").mkdir()
    print("ok", fixed_edit(d / "fixed"))


@unittest.skipUnless(os.environ.get("NHL27FM_TEST_GAME"), "NHL27FM_TEST_GAME is not set")
class RealGame(unittest.TestCase):
    def test_default_roster(self):
        with tempfile.TemporaryDirectory() as t:
            build.build(os.environ["NHL27FM_TEST_GAME"], Path(t) / "gd")
            code = f"import sys; from pathlib import Path; sys.path.insert(0, {str(ROOT)!r}); import tests.test_rosters as t; t.real_checks(Path(sys.argv[1]))"
            out = subprocess.run([sys.executable, "-c", code, t], capture_output=True, text=True, encoding="utf-8",
                                 env={**os.environ, "NHL27FM_GAMEDATA": str(Path(t) / "gd"), "PYTHONIOENCODING": "utf-8"})
        self.assertRegex(out.stdout, r"^ok [0-9a-f]{64}", out.stderr)
        print("fixed edit:", out.stdout.split()[1][:16])


if __name__ == "__main__":
    unittest.main()
